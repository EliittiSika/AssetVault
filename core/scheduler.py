from datetime import datetime
import json
from pathlib import Path
import shutil
import threading
import time
from typing import Callable

from core.database import Database
from core.duplicates import find_duplicate_groups
from core.logger import get_logger
from core.paths import APP_DATA_DIR, DATA_DIR

logger = get_logger("Scheduler")

SCHEDULE_FILE = DATA_DIR / "schedule_settings.json"
BACKUP_ROOT = APP_DATA_DIR / "exports" / "backups"

DEFAULT_SCHEDULE_SETTINGS = {
    "weekly_enabled": False,
    "weekly_days": 7,
    "last_weekly_run": "",
    "active_project_enabled": False,
    "active_project_path": "",
    "active_project_interval_min": 5,
    "last_active_project_run": "",
    "background_duplicates_enabled": False,
    "skip_cloud_placeholders": True,
    "backup_enabled": True,
    "backup_keep_last": 10,
}


def load_schedule_settings(path: Path = SCHEDULE_FILE) -> dict:
    if not path.exists():
        return save_schedule_settings(dict(DEFAULT_SCHEDULE_SETTINGS), path)
    try:
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return save_schedule_settings(dict(DEFAULT_SCHEDULE_SETTINGS), path)
        data = json.loads(raw)
        if isinstance(data, dict):
            merged = dict(DEFAULT_SCHEDULE_SETTINGS)
            merged.update(data)
            return merged
    except Exception as exc:
        logger.warning(f"Failed to load schedule settings: {exc}")
    return dict(DEFAULT_SCHEDULE_SETTINGS)


def save_schedule_settings(settings: dict, path: Path = SCHEDULE_FILE) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = dict(DEFAULT_SCHEDULE_SETTINGS)
    merged.update(settings)
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    return merged


def run_vault_backup(keep_last: int = 10) -> Path | None:
    """Varmuuskopioi data/vault.db ja data/*.json aikaleimalliseen kansioon."""
    data_dir = DATA_DIR
    if not data_dir.exists():
        return None

    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = BACKUP_ROOT / f"backup_{stamp}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    copied = 0
    for item in data_dir.iterdir():
        if item.is_file() and (item.name == "vault.db" or item.suffix.lower() == ".json"):
            try:
                shutil.copy2(item, dest_dir / item.name)
                copied += 1
            except Exception as exc:
                logger.warning(f"Backup copy failed for {item}: {exc}")

    # Rajaa vanhojen varmuuskopioiden määrä
    if keep_last > 0:
        backups = sorted(
            [p for p in BACKUP_ROOT.iterdir() if p.is_dir() and p.name.startswith("backup_")],
            key=lambda p: p.name,
        )
        for old_dir in backups[:-keep_last]:
            try:
                shutil.rmtree(old_dir, ignore_errors=True)
            except Exception:
                pass

    logger.info(f"Vault backup completed ({copied} files) -> {dest_dir}")
    return dest_dir


def load_schedule_settings(path: Path = SCHEDULE_FILE) -> dict:
    if not path.exists():
        return save_schedule_settings(dict(DEFAULT_SCHEDULE_SETTINGS), path)
    try:
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return save_schedule_settings(dict(DEFAULT_SCHEDULE_SETTINGS), path)
        data = json.loads(raw)
        if isinstance(data, dict):
            merged = dict(DEFAULT_SCHEDULE_SETTINGS)
            merged.update(data)
            return merged
    except Exception as exc:
        logger.warning(f"Failed to load schedule settings: {exc}")
    return dict(DEFAULT_SCHEDULE_SETTINGS)


def save_schedule_settings(settings: dict, path: Path = SCHEDULE_FILE) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = dict(DEFAULT_SCHEDULE_SETTINGS)
    merged.update(settings)
    path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    return merged


def run_vault_backup(keep_last: int = 10) -> Path | None:
    """Varmuuskopioi data/vault.db ja data/*.json aikaleimalliseen kansioon."""
    data_dir = Path("data")
    if not data_dir.exists():
        return None

    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_dir = BACKUP_ROOT / f"backup_{stamp}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    copied = 0
    for item in data_dir.iterdir():
        if item.is_file() and (item.name == "vault.db" or item.suffix.lower() == ".json"):
            try:
                shutil.copy2(item, dest_dir / item.name)
                copied += 1
            except Exception as exc:
                logger.warning(f"Backup copy failed for {item}: {exc}")

    # Rajaa vanhojen varmuuskopioiden määrä
    if keep_last > 0:
        backups = sorted(
            [p for p in BACKUP_ROOT.iterdir() if p.is_dir() and p.name.startswith("backup_")],
            key=lambda p: p.name,
        )
        for old_dir in backups[:-keep_last]:
            try:
                shutil.rmtree(old_dir, ignore_errors=True)
            except Exception:
                pass

    logger.info(f"Vault backup completed ({copied} files) -> {dest_dir}")
    return dest_dir


class BackgroundTaskManager:
    def __init__(
        self,
        db: Database,
        on_status: Callable[[str, float, bool], None] | None = None,
    ):
        self.db = db
        self.on_status = on_status
        self._lock = threading.Lock()
        self._running_job: str | None = None
        self._stop_event = threading.Event()
        self._loop_thread: threading.Thread | None = None

    @property
    def is_busy(self) -> bool:
        with self._lock:
            return self._running_job is not None

    def _emit(self, text: str, progress: float, busy: bool) -> None:
        if self.on_status:
            try:
                self.on_status(text, max(0.0, min(1.0, progress)), busy)
            except Exception:
                pass

    def start_loop(self) -> None:
        if self._loop_thread and self._loop_thread.is_alive():
            return
        self._stop_event.clear()
        self._loop_thread = threading.Thread(target=self._tick_loop, daemon=True)
        self._loop_thread.start()
        logger.info("Background scheduler loop started.")

    def stop_loop(self) -> None:
        self._stop_event.set()

    def _tick_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._check_scheduled_tasks()
            except Exception as exc:
                logger.error(f"Scheduler loop error: {exc}")
            self._stop_event.wait(15.0)

    def _check_scheduled_tasks(self) -> None:
        if self.is_busy:
            return

        cfg = load_schedule_settings()
        now = datetime.now()

        # 1. Aktiivinen projekti (esim. 5-10 min välein)
        if cfg.get("active_project_enabled") and cfg.get("active_project_path"):
            interval_min = max(1, int(cfg.get("active_project_interval_min", 5) or 5))
            last_str = str(cfg.get("last_active_project_run", "") or "")
            due = True
            if last_str:
                try:
                    last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
                    due = (now - last_dt).total_seconds() >= interval_min * 60
                except ValueError:
                    due = True
            if due:
                cfg["last_active_project_run"] = now.strftime("%Y-%m-%d %H:%M:%S")
                save_schedule_settings(cfg)
                self.run_active_project_check(str(cfg["active_project_path"]), source="schedule_5_10m")
                return

        # 2. Viikkopäivitys (esim. kerran viikossa)
        if cfg.get("weekly_enabled"):
            days = max(1, int(cfg.get("weekly_days", 7) or 7))
            last_str = str(cfg.get("last_weekly_run", "") or "")
            due = True
            if last_str:
                try:
                    last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
                    due = (now - last_dt).total_seconds() >= days * 86400
                except ValueError:
                    due = True
            if due:
                cfg["last_weekly_run"] = now.strftime("%Y-%m-%d %H:%M:%S")
                save_schedule_settings(cfg)
                self.run_duplicates_async(source="weekly_schedule")

    def run_active_project_check(self, project_path: str, source: str = "active_project") -> None:
        with self._lock:
            if self._running_job is not None:
                return
            self._running_job = "active_project"

        def worker() -> None:
            t0 = time.monotonic()
            try:
                self._emit(f"Checking active project: {project_path}", 0.35, True)
                p = Path(project_path)
                file_count = sum(1 for f in p.rglob("*") if f.is_file()) if p.exists() else 0
                dt = time.monotonic() - t0
                logger.info(f"[{source}] Active project '{project_path}' checked: {file_count} files ({dt:.1f}s)")
                self._emit(f"Active project OK ({file_count} files)", 1.0, False)
            except Exception as exc:
                logger.error(f"[{source}] Active project check failed: {exc}")
                self._emit(f"Active project error: {exc}", 0.0, False)
            finally:
                with self._lock:
                    self._running_job = None

        threading.Thread(target=worker, daemon=True).start()

    def run_duplicates_async(
        self,
        *,
        strategy: str = "oldest",
        source: str = "background",
        on_done: Callable[[list[dict], float], None] | None = None,
    ) -> None:
        with self._lock:
            if self._running_job is not None:
                return
            self._running_job = "duplicates"

        def worker() -> None:
            t0 = time.monotonic()
            try:
                cfg = load_schedule_settings()
                if cfg.get("backup_enabled", True):
                    run_vault_backup(int(cfg.get("backup_keep_last", 10) or 10))

                skip_ph = bool(cfg.get("skip_cloud_placeholders", True))

                self._emit("Background duplicates scan: loading files & hash cache...", 0.1, True)
                try:
                    all_files = self.db.get_all_files(
                        include_content=False,
                        include_placeholders=not skip_ph,
                    )
                except TypeError:
                    all_files = self.db.get_all_files()

                cached_hashes = (
                    self.db.get_cached_hashes()
                    if hasattr(self.db, "get_cached_hashes")
                    else {}
                )
                new_hashes: list[tuple[str, str, int, float]] = []
                batch_saver = (
                    self.db.save_file_hashes
                    if hasattr(self.db, "save_file_hashes")
                    else None
                )

                def on_prog(cur: int, tot: int, fp: str = "") -> None:
                    ratio = 0.1 + 0.80 * (cur / tot) if tot > 0 else 0.5
                    short_p = fp if len(fp) <= 50 else "..." + fp[-47:]
                    self._emit(f"Duplicates ({source}): {cur}/{tot} {short_p}", ratio, True)

                try:
                    groups = find_duplicate_groups(
                        all_files,
                        keep_strategy=strategy,
                        cached_hashes=cached_hashes,
                        new_hashes_out=new_hashes,
                        skip_placeholders=skip_ph,
                        progress_callback=on_prog,
                        on_batch_hashes=batch_saver,
                    )
                except TypeError:
                    try:
                        groups = find_duplicate_groups(
                            all_files,
                            keep_strategy=strategy,
                            cached_hashes=cached_hashes,
                            new_hashes_out=new_hashes,
                            skip_placeholders=skip_ph,
                            progress_callback=on_prog,
                        )
                    except TypeError:
                        groups = find_duplicate_groups(
                            all_files,
                            keep_strategy=strategy,
                            cached_hashes=cached_hashes,
                            new_hashes_out=new_hashes,
                            skip_placeholders=skip_ph,
                        )

                if new_hashes and batch_saver is not None:
                    self._emit(f"Saving {len(new_hashes)} new hashes to vault.db...", 0.94, True)
                    batch_saver(new_hashes)

                dt = time.monotonic() - t0
                removable = sum(
                    1
                    for g in groups
                    for it in g.get("items", [])
                    if not it.get("is_original") and not it.get("protected")
                )
                reclaimable = sum(int(g.get("reclaimable_bytes", 0) or 0) for g in groups)

                self.db.update_latest_duplicates_count(removable)
                self.db.log_duplicate_run(
                    source=source,
                    strategy=strategy,
                    groups_count=len(groups),
                    removable_count=removable,
                    reclaimable_bytes=reclaimable,
                    duration_sec=dt,
                    status="ok",
                )
                logger.info(
                    f"[{source}] Duplicates done in {dt:.1f}s: {len(groups)} groups, {removable} removable "
                    f"(new hashes cached: {len(new_hashes)})"
                )
                self._emit(
                    f"Duplicates done ({len(groups)} groups, {removable} copies) in {dt:.1f}s",
                    1.0,
                    False,
                )
                if on_done:
                    on_done(groups, dt)
            except Exception as exc:
                dt = time.monotonic() - t0
                self.db.log_duplicate_run(
                    source=source,
                    strategy=strategy,
                    duration_sec=dt,
                    status="error",
                    notes=str(exc),
                )
                logger.error(f"[{source}] Duplicates scan failed: {exc}")
                self._emit(f"Duplicates error: {exc}", 0.0, False)
            finally:
                with self._lock:
                    self._running_job = None

        threading.Thread(target=worker, daemon=True).start()