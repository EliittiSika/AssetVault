import sqlite3
from datetime import datetime
from pathlib import Path
from core.paths import VAULT_DIR

from core.classifier import classify_file
from core.vault_crypto import VaultCrypto


class VaultManager:
    def __init__(self, vault_dir: Path | str | None = None, db_path: Path | str | None = None):
        self.vault_dir = Path(vault_dir) if vault_dir is not None else VAULT_DIR
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(db_path) if db_path else self.vault_dir / "vault_index.db"
        self.crypto = VaultCrypto(self.vault_dir)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vault_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    original_name TEXT NOT NULL,
                    original_path TEXT NOT NULL,
                    vault_filename TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL,
                    reason TEXT,
                    size_bytes INTEGER NOT NULL,
                    added_at TEXT NOT NULL
                )
                """
            )

    def protect_file(
        self,
        file_path: Path,
        category: str = "SENSITIVE",
        reason: str = "Manuaalinen suojaus",
        remove_original: bool = False,
    ) -> int:
        """Salaa tiedoston holviin ja kirjaa sen SQLite-tietokantaan."""
        file_path = Path(file_path).resolve()
        size_bytes = file_path.stat().st_size

        vault_file = self.crypto.encrypt_file(file_path, remove_original=remove_original)

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO vault_files (
                    original_name, original_path, vault_filename,
                    category, reason, size_bytes, added_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    file_path.name,
                    str(file_path),
                    vault_file.name,
                    category,
                    reason,
                    size_bytes,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
            return int(cur.lastrowid)

    def auto_protect_folder(self, folder: Path, remove_original: bool = False) -> list[dict]:
        """Skannaa kansion ja suojaa kaikki SENSITIVE-osumat automaattisesti."""
        protected = []
        if not folder.exists():
            return protected

        for item in folder.iterdir():
            if not item.is_file():
                continue
            result = classify_file(item)
            if result and result.category == "SENSITIVE":
                file_id = self.protect_file(
                    item,
                    category=result.category,
                    reason=result.reason,
                    remove_original=remove_original,
                )
                protected.append({"id": file_id, "name": item.name, "reason": result.reason})
        return protected

    def list_files(self) -> list[dict]:
        """Palauttaa kaikki holvin hallinnassa olevat tiedostot."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM vault_files ORDER BY added_at DESC").fetchall()
            return [dict(row) for row in rows]

    def preview_file(self, file_id: int) -> tuple[str, bytes]:
        """Purkaa tiedoston sisällön pelkästään muistiin esikatselua varten."""
        row = self._get_row(file_id)
        vault_file = self.vault_dir / row["vault_filename"]
        return row["original_name"], self.crypto.decrypt_to_bytes(vault_file)

    def restore_file(self, file_id: int, dest_path: Path | None = None, remove_from_vault: bool = True) -> Path:
        """Palauttaa tiedoston alkuperäiseen polkuun (tai valittuun polkuun)."""
        row = self._get_row(file_id)
        vault_file = self.vault_dir / row["vault_filename"]
        target = Path(dest_path) if dest_path else Path(row["original_path"])

        self.crypto.decrypt_to_file(vault_file, target)

        if remove_from_vault:
            if vault_file.exists():
                vault_file.unlink()
            with self._connect() as conn:
                conn.execute("DELETE FROM vault_files WHERE id = ?", (file_id,))

        return target

    def delete_file(self, file_id: int) -> None:
        """Poistaa tiedoston pysyvästi holvista ja tietokannasta."""
        row = self._get_row(file_id)
        vault_file = self.vault_dir / row["vault_filename"]
        if vault_file.exists():
            vault_file.unlink()
        with self._connect() as conn:
            conn.execute("DELETE FROM vault_files WHERE id = ?", (file_id,))

    def _get_row(self, file_id: int) -> dict:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM vault_files WHERE id = ?", (file_id,)).fetchone()
            if not row:
                raise KeyError(f"Tiedostoa ID {file_id} ei löytynyt holvista.")
            return dict(row)


if __name__ == "__main__":
    # Turvallinen testi: remove_original=False (kopioi salatut versiot, ei poista työpöydältä)
    vm = VaultManager("vault_storage_test")
    if not vm.crypto.is_initialized:
        vm.crypto.initialize("testisalasana123")
    vm.crypto.unlock("testisalasana123")

    print("Holvin sisältö nyt:")
    for f in vm.list_files():
        print(f"  #{f['id']} | {f['original_name']} | {f['reason']} | {f['added_at']}")