import base64
import json
import os
import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from core.paths import VAULT_DIR

CHECK_PLAINTEXT = b"ASSET_VAULT_OK_V1"
PBKDF2_ITERATIONS = 480_000


class VaultCrypto:
    def __init__(self, vault_dir: Path | str | None = None):
        self.vault_dir = Path(vault_dir) if vault_dir is not None else VAULT_DIR
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.vault_dir / "vault_config.json"
        self._fernet: Fernet | None = None

    @property
    def is_initialized(self) -> bool:
        return self.config_path.exists()

    @property
    def is_unlocked(self) -> bool:
        return self._fernet is not None

    @staticmethod
    def _derive_key(password: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
        )
        return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))

    def initialize(self, master_password: str) -> None:
        """Luo uuden holvin Master Passwordilla."""
        if not master_password or len(master_password) < 4:
            raise ValueError("Master Passwordin pitää olla vähintään 4 merkkiä.")

        salt = os.urandom(16)
        key = self._derive_key(master_password, salt, PBKDF2_ITERATIONS)
        fernet = Fernet(key)
        check_token = fernet.encrypt(CHECK_PLAINTEXT).decode("utf-8")

        config = {
            "salt": base64.b64encode(salt).decode("utf-8"),
            "check_token": check_token,
            "iterations": PBKDF2_ITERATIONS,
        }
        self.config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        self._fernet = fernet

    def unlock(self, master_password: str) -> bool:
        """Avaa holvin. Palauttaa True jos salasana on oikein."""
        if not self.is_initialized:
            raise RuntimeError("Holvia ei ole vielä alustettu. Kutsu initialize() ensin.")

        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        salt = base64.b64decode(config["salt"])
        iterations = config.get("iterations", PBKDF2_ITERATIONS)
        key = self._derive_key(master_password, salt, iterations)
        fernet = Fernet(key)

        try:
            decrypted = fernet.decrypt(config["check_token"].encode("utf-8"))
            if decrypted == CHECK_PLAINTEXT:
                self._fernet = fernet
                return True
        except InvalidToken:
            pass

        return False

    def lock(self) -> None:
        """Lukitsee holvin ja tyhjentää avaimen muistista."""
        self._fernet = None

    def _require_unlocked(self) -> Fernet:
        if self._fernet is None:
            raise PermissionError("Holvi on lukittu. Syötä Master Password ensin.")
        return self._fernet

    def encrypt_file(self, src_path: Path, remove_original: bool = False) -> Path:
        """Salaa tiedoston holvikansioon <uuid>.vault -nimellä."""
        fernet = self._require_unlocked()
        data = src_path.read_bytes()
        encrypted = fernet.encrypt(data)

        vault_file = self.vault_dir / f"{uuid.uuid4().hex}.vault"
        vault_file.write_bytes(encrypted)

        if remove_original:
            src_path.unlink()

        return vault_file

    def decrypt_to_bytes(self, vault_file: Path) -> bytes:
        """Purkaa tiedoston vain muistiin (turvallinen esikatselu)."""
        fernet = self._require_unlocked()
        return fernet.decrypt(vault_file.read_bytes())

    def decrypt_to_file(self, vault_file: Path, dest_path: Path) -> Path:
        """Palauttaa salatun tiedoston takaisin levylle."""
        plaintext = self.decrypt_to_bytes(vault_file)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(plaintext)
        return dest_path