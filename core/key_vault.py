from __future__ import annotations
from core.paths import DATA_DIR

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import string
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

VAULT_MAGIC = b"AVKV1"
SALT_SIZE = 16
NONCE_SIZE = 12
PBKDF2_ITERATIONS = 600_000

CATEGORIES = [
    "API Keys",
    "Backup Codes",
    "Passwords",
    "Other",
]


def generate_password(length: int = 20, use_symbols: bool = True) -> str:
    alphabet = string.ascii_letters + string.digits
    if use_symbols:
        alphabet += "!@#$%^&*()-_=+[]{}:;,.?"
    return "".join(secrets.choice(alphabet) for _ in range(max(8, length)))


def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


class KeyVaultManager:
    def __init__(self, vault_path: str | Path | None = None) -> None:
        self.vault_path = (
            Path(vault_path) if vault_path is not None else DATA_DIR / "key_vault.enc"
        )
        self._key: bytes | None = None
        self._salt: bytes | None = None
        self._entries: list[dict] = []
        self._unlocked: bool = False

    @property
    def exists(self) -> bool:
        return self.vault_path.exists() and self.vault_path.stat().st_size > 0

    @property
    def is_unlocked(self) -> bool:
        return self._unlocked and self._key is not None

    def create_vault(self, master_password: str) -> None:
        if len(master_password) < 6:
            raise ValueError("Master password must be at least 6 characters.")
        self._salt = os.urandom(SALT_SIZE)
        self._key = _derive_key(master_password, self._salt)
        self._entries = []
        self._unlocked = True
        self._save()

    def unlock(self, master_password: str) -> bool:
        if not self.exists:
            return False
        raw = self.vault_path.read_bytes()
        min_len = len(VAULT_MAGIC) + SALT_SIZE + NONCE_SIZE + 16
        if len(raw) < min_len or not raw.startswith(VAULT_MAGIC):
            raise ValueError("Invalid or corrupted key vault file.")

        offset = len(VAULT_MAGIC)
        salt = raw[offset : offset + SALT_SIZE]
        offset += SALT_SIZE
        nonce = raw[offset : offset + NONCE_SIZE]
        ciphertext = raw[offset + NONCE_SIZE :]

        key = _derive_key(master_password, salt)
        try:
            plaintext = AESGCM(key).decrypt(nonce, ciphertext, VAULT_MAGIC)
        except InvalidTag:
            return False

        data = json.loads(plaintext.decode("utf-8"))
        self._salt = salt
        self._key = key
        self._entries = list(data.get("entries", []))
        self._unlocked = True
        return True

    def lock(self) -> None:
        self._key = None
        self._salt = None
        self._entries = []
        self._unlocked = False

    def _save(self) -> None:
        if not self.is_unlocked or self._key is None or self._salt is None:
            raise RuntimeError("Key Vault is locked.")
        self.vault_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"version": 1, "entries": self._entries}, ensure_ascii=False).encode("utf-8")
        nonce = os.urandom(NONCE_SIZE)
        ciphertext = AESGCM(self._key).encrypt(nonce, payload, VAULT_MAGIC)

        tmp_path = self.vault_path.with_suffix(".enc.tmp")
        tmp_path.write_bytes(VAULT_MAGIC + self._salt + nonce + ciphertext)
        tmp_path.replace(self.vault_path)

    def list_entries(self, category: str = "All", query: str = "") -> list[dict]:
        if not self.is_unlocked:
            return []
        q = query.strip().lower()
        result: list[dict] = []
        for entry in self._entries:
            if category != "All" and entry.get("category") != category:
                continue
            if q:
                haystack = " ".join(
                    str(entry.get(k, ""))
                    for k in (
                        "title",
                        "category",
                        "username",
                        "url",
                        "notes",
                    )
                ).lower()

                tags_text = " ".join(
                    entry.get("tags", [])
                ).lower()

                haystack = f"{haystack} {tags_text}"

                if q not in haystack:
                    continue
                
            result.append(entry)

        return sorted(
            result,
            key=lambda e: str(e.get("title", "")).lower()
        )    
                
                  

    def add_entry(
        self,
        *,
        category: str,
        title: str,
        username: str = "",
        secret: str = "",
        secondary_secret: str = "",
        url: str = "",
        notes: str = "",
        tags: list[str] | None = None,
    ) -> dict:
        if not self.is_unlocked:
            raise RuntimeError("Key Vault is locked.")
        now = datetime.now(timezone.utc).isoformat()
        entry = {
            "id": uuid.uuid4().hex,
            "category": category if category in CATEGORIES else "Other",
            "title": title.strip() or "Untitled",
            "username": username.strip(),
            "secret": secret,
            "secondary_secret": secondary_secret,
            "url": url.strip(),
            "notes": notes.strip(),
            "tags": tags or [],
            "created_at": now,
            "updated_at": now,
        }
        self._entries.append(entry)
        self._save()
        return entry

    def update_entry(self, entry_id: str, **fields) -> dict | None:
        if not self.is_unlocked:
            raise RuntimeError("Key Vault is locked.")
        for entry in self._entries:
            if entry.get("id") == entry_id:
                for key in ("category", "title", "username", "secret", "secondary_secret", "url", "notes", "tags"):
                    if key in fields:
                        entry[key] = fields[key]
                entry["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._save()
                return entry
        return None

    def delete_entry(self, entry_id: str) -> bool:
        if not self.is_unlocked:
            raise RuntimeError("Key Vault is locked.")
        before = len(self._entries)
        self._entries = [e for e in self._entries if e.get("id") != entry_id]
        if len(self._entries) != before:
            self._save()
            return True
        return False