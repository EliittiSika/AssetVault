import json
import shutil
from pathlib import Path
from core.paths import DATA_DIR

DEFAULT_MASTER_PATH = DATA_DIR / "master_folders.json"


def _normalize_path_str(path_value: str | Path) -> str:
    p = Path(path_value)
    try:
        return str(p.resolve())
    except OSError:
        return str(p)


def load_master_folders(path: str | Path = DEFAULT_MASTER_PATH) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    if isinstance(data, list):
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in data:
            if isinstance(item, str) and item.strip():
                norm = _normalize_path_str(item.strip())
                key = norm.lower()
                if key not in seen:
                    seen.add(key)
                    cleaned.append(norm)
        return cleaned
    return []


def save_master_folders(
    folders: list[str],
    path: str | Path = DEFAULT_MASTER_PATH,
) -> list[str]:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    cleaned: list[str] = []
    seen: set[str] = set()

    for f in folders:
        if not f or not str(f).strip():
            continue
        norm = _normalize_path_str(str(f).strip())
        key = norm.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(norm)

    p.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")
    return cleaned


def add_master_folder(
    folder: str | Path,
    path: str | Path = DEFAULT_MASTER_PATH,
) -> list[str]:
    folders = load_master_folders(path)
    target_key = _normalize_path_str(folder).lower()
    if all(_normalize_path_str(existing).lower() != target_key for existing in folders):
        folders.append(_normalize_path_str(folder))
        return save_master_folders(folders, path)
    return folders


def remove_master_folder(
    folder: str | Path,
    path: str | Path = DEFAULT_MASTER_PATH,
) -> list[str]:
    target_key = _normalize_path_str(folder).lower()
    folders = [
        existing
        for existing in load_master_folders(path)
        if _normalize_path_str(existing).lower() != target_key
    ]
    return save_master_folders(folders, path)


def is_in_master_folder(
    file_path: str | Path,
    master_folders: list[str] | None = None,
) -> bool:
    folders = master_folders if master_folders is not None else load_master_folders()
    if not folders:
        return False

    try:
        target = Path(file_path).resolve()
    except OSError:
        target = Path(file_path)

    for mf in folders:
        try:
            base = Path(mf).resolve()
        except OSError:
            base = Path(mf)
        if target == base or base in target.parents:
            return True
    return False


def move_file_to_master(
    file_path: str | Path,
    master_folder: str | Path,
    *,
    preserve_structure_from: str | Path | None = None,
) -> Path:
    """
    Siirtää tiedoston annettuun Master-kansioon ja palauttaa uuden polun.
    Jos tiedosto on jo kyseisessä Master-kansiossa, palauttaa nykyisen polun.
    """
    src = Path(file_path)
    if not src.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    master_root = Path(master_folder)
    master_root.mkdir(parents=True, exist_ok=True)

    try:
        src_resolved = src.resolve()
        master_resolved = master_root.resolve()
        if src_resolved.parent == master_resolved or master_resolved in src_resolved.parents:
            return src_resolved
    except OSError:
        pass

    target_dir = master_root
    if preserve_structure_from is not None:
        base_root = Path(preserve_structure_from)
        try:
            rel_parent = src.parent.resolve().relative_to(base_root.resolve())
            target_dir = master_root / rel_parent
            target_dir.mkdir(parents=True, exist_ok=True)
        except (ValueError, OSError):
            target_dir = master_root

    dest = target_dir / src.name
    if dest.exists() and dest != src:
        stem = src.stem
        suffix = src.suffix
        counter = 1
        while True:
            candidate = target_dir / f"{stem}_{counter}{suffix}"
            if not candidate.exists():
                dest = candidate
                break
            counter += 1

    shutil.move(str(src), str(dest))
    try:
        return dest.resolve()
    except OSError:
        return dest