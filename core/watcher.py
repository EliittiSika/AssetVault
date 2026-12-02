import threading
import time
from pathlib import Path
from typing import Callable

from core.classifier import ClassificationResult, classify_file, get_desktop_paths
from core.vault_manager import VaultManager

IGNORED_SUFFIXES = {".tmp", ".part", ".crdownload", ".lnk"}


class DesktopWatcher:
    def __init__(
        self,
        vault_manager: VaultManager,
        folders: list[Path] | None = None,
        remove_original: bool = False,
        interval_sec: float = 1.5,
        scan_existing_on_start: bool = True,
        on_protected: Callable[[dict], None] | None = None,
        on_locked_detect: Callable[[ClassificationResult], None] | None = None,
    ):
        self.vm = vault_manager
        self.folders = folders if folders is not None else get_desktop_paths()
        self.remove_original = remove_original
        self.interval_sec = interval_sec
        self.scan_existing_on_start = scan_existing_on_start
        self.on_protected = on_protected
        self.on_locked_detect = on_locked_detect

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._seen: dict[str, float] = {}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        if not self.scan_existing_on_start:
            self._snapshot_existing()

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None

    def _snapshot_existing(self) -> None:
        for folder in self.folders:
            if not folder.exists():
                continue
            for item in folder.iterdir():
                if item.is_file():
                    try:
                        self._seen[str(item.resolve())] = item.stat().st_mtime
                    except OSError:
                        pass

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            for folder in self.folders:
                if not folder.exists():
                    continue
                try:
                    items = list(folder.iterdir())
                except OSError:
                    continue

                for item in items:
                    if not item.is_file():
                        continue
                    if item.name.lower() == "desktop.ini" or item.suffix.lower() in IGNORED_SUFFIXES:
                        continue

                    try:
                        key = str(item.resolve())
                        mtime = item.stat().st_mtime
                    except OSError:
                        continue

                    if self._seen.get(key) == mtime:
                        continue

                    self._seen[key] = mtime
                    self._handle_file(item)

            self._stop_event.wait(self.interval_sec)

    def _handle_file(self, file_path: Path) -> None:
        result = classify_file(file_path)
        if not result or result.category != "SENSITIVE":
            return

        if not self.vm.crypto.is_unlocked:
            if self.on_locked_detect:
                self.on_locked_detect(result)
            return

        try:
            file_id = self.vm.protect_file(
                file_path,
                category=result.category,
                reason=result.reason,
                remove_original=self.remove_original,
            )
            if self.on_protected:
                self.on_protected(
                    {
                        "id": file_id,
                        "name": file_path.name,
                        "reason": result.reason,
                        "removed_original": self.remove_original,
                    }
                )
        except Exception as err:
            print(f"[Watcher VIRHE] {file_path.name}: {type(err).__name__}: {err}", flush=True)


if __name__ == "__main__":
    vm = VaultManager("vault_storage")
    pw = input("Syötä Master Password (näkyy testissä): ").strip()

    if not vm.crypto.is_initialized:
        vm.crypto.initialize(pw)
        print("Uusi holvi alustettu.", flush=True)

    if not vm.crypto.unlock(pw):
        print("Väärä Master Password — lopetetaan.", flush=True)
        raise SystemExit(1)

    print("Holvi auki!", flush=True)

    def log_protected(info: dict) -> None:
        print(f"[SUOJATTU] #{info['id']} {info['name']}  -->  {info['reason']}", flush=True)

    watcher = DesktopWatcher(
        vault_manager=vm,
        folders=[Path.home() / "Desktop"],
        remove_original=False,
        scan_existing_on_start=True,
        on_protected=log_protected,
    )
    watcher.start()

    print(f"Valvotaan: {watcher.folders[0]} (1.5 s välein). Lopeta Ctrl+C.", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        watcher.stop()
        print("Valvonta pysäytetty.")