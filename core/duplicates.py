from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
from typing import Any

from core.protection import load_protected_folders

try:
    import send2trash
    SEND2TRASH_AVAILABLE = True
except ImportError:
    SEND2TRASH_AVAILABLE = False


def compute_sha256(file_path: str | Path, chunk_size: int = 131072) -> str | None:
    """Laskee tiedoston SHA-256-tiivisteen palasina."""
    p = Path(file_path)
    if not p.exists() or not p.is_file():
        return None

    hasher = hashlib.sha256()
    try:
        with p.open("rb") as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()
    except (PermissionError, OSError):
        return None


def _is_in_protected_folder(file_path: str | Path, protected_folders: list[str]) -> bool:
    target = Path(file_path).resolve()
    for folder in protected_folders:
        try:
            prot = Path(folder).resolve()
            if target == prot or prot in target.parents:
                return True
        except (PermissionError, OSError):
            continue
    return False


def _pick_original_index(group_items: list[dict[str, Any]], strategy: str = "oldest") -> int:
    """
    Valitsee ryhmästä alkuperäisen säilytettävän tiedoston indeksin:
    - 'oldest': vanhin muokkausaika (mtime), tasatilanteessa lyhin polku
    - 'newest': uusin muokkausaika (mtime)
    - 'shortest_path': lyhin kansiopolku / syvyys
    """
    def _mtime(item: dict[str, Any]) -> float:
        try:
            return Path(str(item.get("path", ""))).stat().st_mtime
        except (PermissionError, OSError):
            return float("inf")

    def _path_len(item: dict[str, Any]) -> int:
        return len(str(item.get("path", "")))

    if strategy == "newest":
        best_idx = max(range(len(group_items)), key=lambda i: (_mtime(group_items[i]), -_path_len(group_items[i])))
    elif strategy == "shortest_path":
        best_idx = min(range(len(group_items)), key=lambda i: (_path_len(group_items[i]), _mtime(group_items[i])))
    else:  # 'oldest'
        best_idx = min(range(len(group_items)), key=lambda i: (_mtime(group_items[i]), _path_len(group_items[i])))

    return best_idx


def find_duplicate_groups(
    entries: list[dict[str, Any]],
    *,
    keep_strategy: str = "oldest",
    protected_folders: list[str] | None = None,
    cached_hashes: dict[str, tuple[str, int, float]] | None = None,
    new_hashes_out: list[tuple[str, str, int, float]] | None = None,
    skip_placeholders: bool = True,
) -> list[dict[str, Any]]:
    """
    Etsii kaksoiskappaleet tiedostokoon ja SHA-256-tiivisteen perusteella.
    Hyödyntää valinnaista cached_hashes-välimuistia ({path: (sha256, size, mtime)})
    ja kerää uudet/päivitetyt tiivisteet new_hashes_out-listaan [(path, sha256, size, mtime)].
    """
    prot_list = protected_folders if protected_folders is not None else load_protected_folders()
    cache = cached_hashes or {}

    # 1. Ryhmittele koon mukaan (ohita 0-tavuiset ja haluttaessa pilvi-placeholderit)
    by_size: dict[int, list[dict[str, Any]]] = {}
    for item in entries:
        if skip_placeholders and bool(item.get("is_placeholder", False)):
            continue
        size = int(item.get("size", 0) or 0)
        if size <= 0:
            continue
        by_size.setdefault(size, []).append(item)

    # 2. Selvitä SHA-256 vain niille, joilla on samankokoinen pari
    by_hash: dict[str, list[dict[str, Any]]] = {}
    for size, size_items in by_size.items():
        if len(size_items) < 2:
            continue

        for item in size_items:
            file_str = str(item.get("path", ""))
            p = Path(file_str)
            try:
                st = p.stat()
            except (PermissionError, OSError):
                continue
            if not p.is_file():
                continue

            mtime = float(st.st_mtime)
            digest: str | None = None

            cached = cache.get(file_str)
            if cached:
                c_hash, c_size, c_mtime = cached
                if c_hash and int(c_size) == size and abs(float(c_mtime) - mtime) < 1e-6:
                    digest = c_hash

            if not digest:
                digest = compute_sha256(p)
                if digest and new_hashes_out is not None:
                    new_hashes_out.append((file_str, digest, size, mtime))

            if digest:
                enriched = dict(item)
                enriched["size"] = size
                enriched["hash"] = digest
                enriched["protected"] = _is_in_protected_folder(p, prot_list)
                by_hash.setdefault(digest, []).append(enriched)

    # 3. Muodosta duplikaattiryhmät (vähintään 2 olemassa olevaa kopiota)
    groups: list[dict[str, Any]] = []
    for digest, items in by_hash.items():
        if len(items) < 2:
            continue

        orig_idx = _pick_original_index(items, strategy=keep_strategy)
        reclaimable = 0

        for idx, entry in enumerate(items):
            is_orig = idx == orig_idx
            entry["is_original"] = is_orig
            if not is_orig and not entry.get("protected", False):
                reclaimable += int(entry.get("size", 0) or 0)

        groups.append(
            {
                "hash": digest,
                "size": int(items[0].get("size", 0) or 0),
                "original_index": orig_idx,
                "items": items,
                "reclaimable_bytes": reclaimable,
            }
        )

    groups.sort(key=lambda g: g["reclaimable_bytes"], reverse=True)
    return groups


def delete_duplicate_files(
    file_paths: list[str],
    *,
    use_recycle_bin: bool = True,
    protected_folders: list[str] | None = None,
) -> dict[str, Any]:
    """
    Poistaa annetut duplikaattitiedostopolut (oletuksena roskakoriin).
    Ohittaa suojatuissa kansioissa olevat tiedostot turvallisuussyistä.
    """
    prot_list = protected_folders if protected_folders is not None else load_protected_folders()
    deleted: list[str] = []
    skipped_protected: list[str] = []
    errors: list[dict[str, str]] = []

    for raw_path in file_paths:
        p = Path(raw_path)
        if _is_in_protected_folder(p, prot_list):
            skipped_protected.append(str(p))
            continue

        if not p.exists():
            continue

        try:
            if use_recycle_bin and SEND2TRASH_AVAILABLE and os.name == "nt":
                send2trash.send2trash(str(p))
            else:
                p.unlink()
            deleted.append(str(p))
        except (PermissionError, OSError) as exc:
            errors.append({"path": str(p), "error": str(exc)})

    return {
        "deleted": deleted,
        "skipped_protected": skipped_protected,
        "errors": errors,
        "used_recycle_bin": bool(use_recycle_bin and SEND2TRASH_AVAILABLE and os.name == "nt"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }