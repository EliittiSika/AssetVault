from dataclasses import dataclass
from datetime import datetime
import getpass
import json
import os
from pathlib import Path
import secrets
from typing import Any


from cryptography.fernet import Fernet, InvalidToken

from core.encrypted_vault import derive_fernet_key
from core.paths import DATA_DIR

DEFAULT_PROFILE_PATH = DATA_DIR / "user_profile.json"
DEFAULT_PW_VAULT_PATH = DATA_DIR / "password_vault.enc"
DEFAULT_PW_SALT_PATH = DATA_DIR / "password_vault.salt"


def get_windows_username() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return "user"


def load_user_profile(profile_path: Path = DEFAULT_PROFILE_PATH) -> dict[str, Any]:
    default_profile = {
        "display_name": get_windows_username(),
        "email": "",
        "use_windows_username": True,
    }
    if not profile_path.exists():
        return default_profile
    try:
        raw = json.loads(profile_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            default_profile["display_name"] = str(raw.get("display_name") or default_profile["display_name"]).strip()
            default_profile["email"] = str(raw.get("email") or "").strip()
            default_profile["use_windows_username"] = bool(raw.get("use_windows_username", True))
    except (OSError, json.JSONDecodeError):
        pass
    return default_profile


def save_user_profile(
    display_name: str,
    email: str,
    use_windows_username: bool = True,
    profile_path: Path = DEFAULT_PROFILE_PATH,
) -> dict[str, Any]:
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    name = get_windows_username() if use_windows_username else (display_name.strip() or get_windows_username())
    payload = {
        "display_name": name,
        "email": email.strip(),
        "use_windows_username": bool(use_windows_username),
    }
    profile_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


@dataclass
class PasswordVaultSession:
    fernet: Fernet
    vault_path: Path = DEFAULT_PW_VAULT_PATH

    def load_entries(self) -> list[dict[str, str]]:
        if not self.vault_path.exists():
            return []
        try:
            plain = self.fernet.decrypt(self.vault_path.read_bytes())
            data = json.loads(plain.decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("entries"), list):
                return data["entries"]
        except InvalidToken as exc:
            raise ValueError("Väärä pääsalasana salasanaholviin.") from exc
        return []

    def save_entries(self, entries: list[dict[str, str]]) -> None:
        self.vault_path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps({"entries": entries}, indent=2, ensure_ascii=False).encode("utf-8")
        self.vault_path.write_bytes(self.fernet.encrypt(raw))

    def add_entry(self, title: str, username: str, password: str, notes: str = "") -> dict[str, str]:
        if not title.strip() or not password:
            raise ValueError("Otsikko ja salasana ovat pakollisia.")
        entries = self.load_entries()
        rec = {
            "id": secrets.token_hex(6),
            "title": title.strip(),
            "username": username.strip(),
            "password": password,
            "notes": notes.strip(),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        entries.append(rec)
        self.save_entries(entries)
        return rec

    def delete_entry(self, entry_id: str) -> bool:
        entries = self.load_entries()
        new_entries = [e for e in entries if e.get("id") != entry_id]
        if len(new_entries) == len(entries):
            return False
        self.save_entries(new_entries)
        return True


def unlock_password_vault(
    master_password: str,
    vault_path: Path = DEFAULT_PW_VAULT_PATH,
    salt_path: Path = DEFAULT_PW_SALT_PATH,
) -> PasswordVaultSession:
    if not master_password or len(master_password) < 4:
        raise ValueError("Pääsalasanan tulee olla vähintään 4 merkkiä.")

    salt_path.parent.mkdir(parents=True, exist_ok=True)
    if not salt_path.exists():
        salt = os.urandom(16)
        salt_path.write_bytes(salt)
    else:
        salt = salt_path.read_bytes()

    fernet = Fernet(derive_fernet_key(master_password, salt))
    session = PasswordVaultSession(fernet=fernet, vault_path=vault_path)

    if vault_path.exists():
        # Tarkistaa salasanan purkamalla olemassa olevan holvin
        session.load_entries()
    else:
        session.save_entries([])

    return session

def change_master_password(
    old_password: str,
    new_password: str,
    vault_path: Path = DEFAULT_PW_VAULT_PATH,
    salt_path: Path = DEFAULT_PW_SALT_PATH,
) -> PasswordVaultSession:
    if not new_password or len(new_password) < 4:
        raise ValueError("Uuden pääsalasanan tulee olla vähintään 4 merkkiä.")
    if not vault_path.exists():
        raise ValueError("Salasanaholvia ei ole vielä alustettu.")

    # 1. Varmista vanha salasana ja lue nykyiset merkinnät
    old_session = unlock_password_vault(old_password, vault_path=vault_path, salt_path=salt_path)
    entries = old_session.load_entries()

    # 2. Luo uusi suola ja salaa uudella salasanalla
    new_salt = os.urandom(16)
    new_fernet = Fernet(derive_fernet_key(new_password, new_salt))
    raw = json.dumps({"entries": entries}, indent=2, ensure_ascii=False).encode("utf-8")
    encrypted = new_fernet.encrypt(raw)

    # 3. Tallenna uusi suola ja salattu holvi
    salt_path.parent.mkdir(parents=True, exist_ok=True)
    vault_path.parent.mkdir(parents=True, exist_ok=True)
    salt_path.write_bytes(new_salt)
    vault_path.write_bytes(encrypted)

    return PasswordVaultSession(fernet=new_fernet, vault_path=vault_path)