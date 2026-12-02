from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Callable
from core.paths import DATA_DIR

from core.logger import get_logger

logger = get_logger("BulkMover")

MOVE_HISTORY_FILE = DATA_DIR / "move_history.json"


@dataclass
class MoveEntry:
    source: str
    destination: str
    status: str = "planned"  # planned | moved | moved_source_kept | skipped | error
    files_count: int = 0
    bytes_moved: int = 0
    error: str = ""


@dataclass
class BulkMovePlan:
    dest_root: str
    entries: list[MoveEntry] = field(default_factory=list)
    total_bytes: int = 0
    free_bytes: int = 0

    @property
    def has_enough_space(self) -> bool:
        return self.free_bytes >= self.total_bytes


def _folder_size_and_count(folder: Path) -> tuple[int, int]:
    total_bytes = 0
    file_count = 0
    try:
        for p in folder.rglob("*"):
            if p.is_file():
                file_count += 1
                try:
                    total_bytes += p.stat().st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total_bytes, file_count


def build_bulk_move_plan(sources: list[str | Path], dest_root: str | Path) -> BulkMovePlan:
    dst_base = Path(dest_root)
    plan = BulkMovePlan(dest_root=str(dst_base))

    try:
        probe = dst_base if dst_base.exists() else dst_base.anchor or Path.cwd()
        usage = shutil.disk_usage(probe)
        plan.free_bytes = int(usage.free)
    except OSError:
        plan.free_bytes = 0

    for raw_src in sources:
        src = Path(str(raw_src).strip().strip('"'))
        if not src.exists():
            plan.entries.append(
                MoveEntry(
                    source=str(src),
                    destination=str(dst_base / src.name),
                    status="skipped",
                    error="Source path does not exist",
                )
            )
            continue

        dst = dst_base / src.name
        if src.is_dir():
            sz, cnt = _folder_size_and_count(src)
        else:
            cnt = 1
            try:
                sz = src.stat().st_size
            except OSError:
                sz = 0

        plan.total_bytes += sz
        plan.entries.append(
            MoveEntry(
                source=str(src),
                destination=str(dst),
                status="planned",
                files_count=cnt,
                bytes_moved=0,
            )
        )

    return plan


def _save_move_log(record: dict[str, Any]) -> None:
    MOVE_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, Any]] = []
    if MOVE_HISTORY_FILE.exists():
        try:
            loaded = json.loads(MOVE_HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []
    history.append(record)
    MOVE_HISTORY_FILE.write_text(
        json.dumps(history, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _default_shortcut_dirs() -> list[Path]:
    dirs: list[Path] = []
    user_profile = os.environ.get("USERPROFILE", "")
    appdata = os.environ.get("APPDATA", "")
    programdata = os.environ.get("PROGRAMDATA", "")

    if user_profile:
        dirs.append(Path(user_profile) / "Desktop")
    if appdata:
        dirs.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    if programdata:
        dirs.append(Path(programdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")

    return [d for d in dirs if d.exists()]


def update_lnk_shortcuts(
    moved_pairs: list[tuple[str, str]],
    search_dirs: list[str | Path] | None = None,
) -> int:
    """Päivittää .lnk-pikakuvakkeiden TargetPath- ja WorkingDirectory-polut siirrettyjen parien mukaan."""
    if os.name != "nt" or not moved_pairs:
        return 0

    normalized_pairs: list[tuple[str, str]] = []
    for old_p, new_p in moved_pairs:
        old_norm = str(Path(old_p)).rstrip("\\/").lower()
        new_norm = str(Path(new_p)).rstrip("\\/")
        if old_norm and new_norm and old_norm != new_norm.lower():
            normalized_pairs.append((old_norm, new_norm))

    if not normalized_pairs:
        return 0

    roots = (
        [Path(d) for d in search_dirs if Path(d).exists()]
        if search_dirs is not None
        else _default_shortcut_dirs()
    )

    lnk_files: list[str] = []
    for root in roots:
        try:
            for lnk in root.rglob("*.lnk"):
                if lnk.is_file():
                    lnk_files.append(str(lnk))
        except OSError:
            pass

    if not lnk_files:
        return 0

    payload = {
        "pairs": [{"old": o, "new": n} for o, n in normalized_pairs],
        "shortcuts": lnk_files,
    }
    payload_json = json.dumps(payload, ensure_ascii=False)

    ps_script = r"""
$raw = [Console]::In.ReadToEnd()
$data = $raw | ConvertFrom-Json
$shell = New-Object -ComObject WScript.Shell
$updated = 0

foreach ($lnkPath in $data.shortcuts) {
    try {
        $sc = $shell.CreateShortcut($lnkPath)
        $changed = $false

        foreach ($p in $data.pairs) {
            $oldPrefix = $p.old
            $newPrefix = $p.new

            if ($sc.TargetPath -and $sc.TargetPath.ToLower().StartsWith($oldPrefix)) {
                $rest = $sc.TargetPath.Substring($oldPrefix.Length)
                $sc.TargetPath = $newPrefix + $rest
                $changed = $true
            }

            if ($sc.WorkingDirectory -and $sc.WorkingDirectory.ToLower().StartsWith($oldPrefix)) {
                $wrest = $sc.WorkingDirectory.Substring($oldPrefix.Length)
                $sc.WorkingDirectory = $newPrefix + $wrest
                $changed = $true
            }
        }

        if ($changed) {
            $sc.Save()
            $updated++
        }
    } catch {
        # Ohita suojatut tai vialliset pikakuvakkeet
    }
}

Write-Output $updated
"""

    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            input=payload_json,
            text=True,
            capture_output=True,
            timeout=30,
        )
        if proc.returncode == 0:
            out_lines = [line.strip() for line in proc.stdout.splitlines() if line.strip().isdigit()]
            if out_lines:
                count = int(out_lines[-1])
                logger.info(f"Updated {count} .lnk shortcut(s)")
                return count
    except Exception as exc:
        logger.warning(f".lnk shortcut update warning: {exc}")

    return 0


def update_db_paths(db: Any, moved_pairs: list[tuple[str, str]]) -> int:
    """Päivittää siirrettyjen polkujen etuliitteet vault.db-tauluissa, jos yhteys löytyy."""
    if db is None or not moved_pairs or not hasattr(db, "conn"):
        return 0

    updated_rows = 0
    try:
        cur = db.conn.cursor()
        for old_p, new_p in moved_pairs:
            old_norm = str(Path(old_p)).rstrip("\\/")
            new_norm = str(Path(new_p)).rstrip("\\/")
            if not old_norm or not new_norm or old_norm.lower() == new_norm.lower():
                continue

            tables = [
                r[0]
                for r in cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            ]
            for tbl in tables:
                cols = [c[1] for c in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
                for col in ("path", "folder_path", "root_path"):
                    if col in cols:
                        like_pat = old_norm.replace("'", "''") + "%"
                        rows = cur.execute(
                            f"SELECT rowid, {col} FROM {tbl} WHERE lower({col}) LIKE lower(?)",
                            (like_pat,),
                        ).fetchall()
                        for rowid, val in rows:
                            if isinstance(val, str) and val.lower().startswith(old_norm.lower()):
                                replaced = new_norm + val[len(old_norm) :]
                                cur.execute(
                                    f"UPDATE {tbl} SET {col} = ? WHERE rowid = ?",
                                    (replaced, rowid),
                                )
                                updated_rows += 1
        db.conn.commit()
    except Exception as exc:
        logger.warning(f"DB path update warning: {exc}")

    return updated_rows


def _remove_path_safe(target: Path) -> tuple[bool, str]:
    try:
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
        return True, ""
    except PermissionError as exc:
        return False, f"Source cleanup blocked ({exc})"
    except OSError as exc:
        return False, f"Source cleanup warning ({exc})"


def execute_bulk_move(
    plan: BulkMovePlan,
    *,
    db: Any = None,
    overwrite: bool = False,
    update_shortcuts: bool = True,
    on_progress: Callable[[str, int, int], None] | None = None,
) -> dict[str, Any]:
    dst_root = Path(plan.dest_root)
    dst_root.mkdir(parents=True, exist_ok=True)

    total_items = len(plan.entries)
    moved_pairs: list[tuple[str, str]] = []
    moved_count = 0
    error_count = 0

    for idx, entry in enumerate(plan.entries, start=1):
        if entry.status == "skipped":
            if on_progress:
                on_progress(f"Skipped: {entry.source}", idx, total_items)
            continue

        src = Path(entry.source)
        dst = Path(entry.destination)
        if on_progress:
            on_progress(f"Moving {src.name} -> {dst}", idx, total_items)

        try:
            if not src.exists():
                entry.status = "skipped"
                entry.error = "Missing before move"
                continue

            if dst.exists():
                if not overwrite:
                    entry.status = "skipped"
                    entry.error = "Destination already exists"
                    continue
                if dst.is_dir():
                    shutil.rmtree(dst)
                else:
                    dst.unlink()

            dst.parent.mkdir(parents=True, exist_ok=True)

            try:
                shutil.move(str(src), str(dst))
                entry.status = "moved"
                entry.bytes_moved = (
                    _folder_size_and_count(dst)[0] if dst.is_dir() else dst.stat().st_size
                )
                moved_count += 1
                moved_pairs.append((str(src), str(dst)))
                logger.info(f"BulkMoved '{src}' -> '{dst}'")
            except PermissionError:
                if dst.exists():
                    if src.is_dir():
                        shutil.copytree(src, dst, dirs_exist_ok=True)
                    else:
                        shutil.copy2(src, dst)
                    removed, cleanup_msg = _remove_path_safe(src)
                    entry.bytes_moved = (
                        _folder_size_and_count(dst)[0] if dst.is_dir() else dst.stat().st_size
                    )
                    moved_count += 1
                    moved_pairs.append((str(src), str(dst)))
                    if removed:
                        entry.status = "moved"
                        logger.info(f"BulkMoved (copied & cleaned) '{src}' -> '{dst}'")
                    else:
                        entry.status = "moved_source_kept"
                        entry.error = cleanup_msg
                        logger.warning(f"BulkMoved '{src}' -> '{dst}', but {cleanup_msg}")
                else:
                    raise
        except Exception as exc:
            entry.status = "error"
            entry.error = str(exc)
            error_count += 1
            logger.error(f"BulkMove error '{src}' -> '{dst}': {exc}")

    db_updated = update_db_paths(db, moved_pairs)
    shortcuts_updated = update_lnk_shortcuts(moved_pairs) if update_shortcuts else 0

    summary = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "dest_root": str(dst_root),
        "moved_count": moved_count,
        "error_count": error_count,
        "db_rows_updated": db_updated,
        "shortcuts_updated": shortcuts_updated,
        "entries": [entry.__dict__ for entry in plan.entries],
    }
    _save_move_log(summary)
    return summary