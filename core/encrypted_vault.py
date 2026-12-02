import base64
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from core.logger import get_logger
from core.paths import DATA_DIR

logger = get_logger("EncryptedVault")

DEFAULT_VAULT_DIR = DATA_DIR / "encrypted_vault"
VAULTS_ROOT = DATA_DIR / "encrypted_vaults"
MANIFEST_FILE = "vault_manifest.json"
SALT_FILE = "vault.salt"
KEY_FILE = "vault.key"
VAULT_EXT = ".vaultaes"
LOCK_MARKER_FILE = ".vault_locked"
PBKDF2_ITERATIONS = 390_000
CHUNK_SIZE = 1024 * 1024  # 1 MB palat muistin säästämiseksi
MAGIC_HEADER = b"AVF1"  # Asset Vault Frame v1


def derive_fernet_key(password: str, salt: bytes, iterations: int = PBKDF2_ITERATIONS) -> bytes:
    if not password:
        raise ValueError("Salasana ei voi olla tyhjä.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    raw_key = kdf.derive(password.encode("utf-8"))
    return base64.urlsafe_b64encode(raw_key)


def sanitize_vault_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]", "_", (name or "").strip())
    return cleaned or "default"


def get_vault_dir(vault_name: str = "default") -> Path:
    safe = sanitize_vault_name(vault_name)
    if safe.lower() == "default":
        return DEFAULT_VAULT_DIR
    return VAULTS_ROOT / safe


def list_vaults() -> list[str]:
    names = ["default"]
    if VAULTS_ROOT.is_dir():
        for p in sorted(VAULTS_ROOT.iterdir()):
            if p.is_dir() and p.name.lower() != "default":
                names.append(p.name)
    return names


@dataclass
class EncryptedVaultSession:
    fernet: Fernet
    vault_dir: Path = DEFAULT_VAULT_DIR
    vault_name: str = "default"

    def ensure_dirs(self) -> None:
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        (self.vault_dir / "blobs").mkdir(parents=True, exist_ok=True)

    def _manifest_path(self) -> Path:
        return self.vault_dir / MANIFEST_FILE

    def load_manifest(self) -> dict[str, Any]:
        self.ensure_dirs()
        mp = self._manifest_path()
        if not mp.exists():
            return {"items": []}
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except Exception as exc:
            logger.warning(f"Manifest load warning: {exc}")
        return {"items": []}

    def save_manifest(self, manifest: dict[str, Any]) -> None:
        self.ensure_dirs()
        self._manifest_path().write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def encrypt_file(
        self,
        source_file: str | Path,
        *,
        remove_original: bool = False,
        base_root: str | Path | None = None,
        _save_manifest: bool = True,
        _manifest: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        src = Path(source_file)
        if not src.is_file():
            raise FileNotFoundError(f"Tiedostoa ei löydy: {src}")

        self.ensure_dirs()
        hasher = hashlib.sha256()
        total_size = 0

        with src.open("rb") as fin:
            while True:
                chunk = fin.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_size += len(chunk)
                hasher.update(chunk)

        sha256_hex = hasher.hexdigest()
        uniq = secrets.token_hex(4)
        blob_id = f"{sha256_hex[:16]}_{int(datetime.now().timestamp() * 1000)}_{uniq}{VAULT_EXT}"
        blob_path = self.vault_dir / "blobs" / blob_id

        with src.open("rb") as fin, blob_path.open("wb") as fout:
            fout.write(MAGIC_HEADER)
            while True:
                chunk = fin.read(CHUNK_SIZE)
                if not chunk:
                    break
                token = self.fernet.encrypt(chunk)
                fout.write(struct.pack(">I", len(token)))
                fout.write(token)

        rel_name = src.name
        if base_root is not None:
            try:
                rel_name = str(src.resolve().relative_to(Path(base_root).resolve()))
            except ValueError:
                rel_name = src.name

        record = {
            "id": blob_id,
            "original_name": src.name,
            "relative_path": rel_name.replace("\\", "/"),
            "size": total_size,
            "sha256": sha256_hex,
            "format": "chunked_v1",
            "encrypted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        manifest = _manifest if _manifest is not None else self.load_manifest()
        manifest["items"].append(record)
        if _save_manifest:
            self.save_manifest(manifest)

        if remove_original:
            src.unlink()

        logger.info(f"[{self.vault_name}] Encrypted '{src}' -> '{blob_path}' ({total_size} B)")
        return record

    def encrypt_folder(
        self,
        folder_path: str | Path,
        *,
        remove_originals: bool = False,
        skip_dirs: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        root = Path(folder_path)
        if not root.is_dir():
            raise NotADirectoryError(f"Kansiota ei löydy: {root}")

        ignored = {d.lower() for d in (skip_dirs or {".git", "__pycache__", ".venv", "venv"})}
        files = [
            f for f in sorted(root.rglob("*"))
            if f.is_file() and not any(part.lower() in ignored for part in f.relative_to(root).parts[:-1])
        ]

        manifest = self.load_manifest()
        records: list[dict[str, Any]] = []
        for f in files:
            records.append(
                self.encrypt_file(
                    f,
                    remove_original=remove_originals,
                    base_root=root,
                    _save_manifest=False,
                    _manifest=manifest,
                )
            )
        self.save_manifest(manifest)

        if remove_originals:
            for sub in sorted(root.rglob("*"), reverse=True):
                if sub.is_dir():
                    try:
                        sub.rmdir()
                    except OSError:
                        pass
        return records

    def _decrypt_blob_to_file(self, blob_path: Path, dest_file: Path) -> None:
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        with blob_path.open("rb") as fin:
            magic = fin.read(len(MAGIC_HEADER))
            if magic == MAGIC_HEADER:
                with dest_file.open("wb") as fout:
                    while True:
                        len_bytes = fin.read(4)
                        if not len_bytes:
                            break
                        if len(len_bytes) < 4:
                            raise ValueError("Salattu säilötiedosto on katkennut.")
                        (frame_len,) = struct.unpack(">I", len_bytes)
                        token = fin.read(frame_len)
                        if len(token) != frame_len:
                            raise ValueError("Salattu kehys on puutteellinen.")
                        try:
                            plain_chunk = self.fernet.decrypt(token)
                        except InvalidToken as exc:
                            raise ValueError("Salasana on virheellinen tai data on muuttunut.") from exc
                        fout.write(plain_chunk)
            else:
                rest = magic + fin.read()
                try:
                    plain_bytes = self.fernet.decrypt(rest)
                except InvalidToken as exc:
                    raise ValueError("Salasana on virheellinen tai salattu tiedosto on vioittunut.") from exc
                dest_file.write_bytes(plain_bytes)

    def decrypt_item(self, item_id: str, output_dir: str | Path) -> Path:
        manifest = self.load_manifest()
        rec = next((it for it in manifest.get("items", []) if it.get("id") == item_id), None)
        if not rec:
            raise KeyError(f"Salattua kohdetta ei löytynyt manifestista: {item_id}")

        blob_path = self.vault_dir / "blobs" / str(rec["id"])
        if not blob_path.is_file():
            raise FileNotFoundError(f"Salattu säilötiedosto puuttuu: {blob_path}")

        out_root = Path(output_dir)
        rel_path = Path(str(rec.get("relative_path") or rec.get("original_name") or "restored.bin"))
        safe_parts = [part for part in rel_path.parts if part not in ("", ".", "..") and ":" not in part]
        dest_file = out_root.joinpath(*safe_parts) if safe_parts else out_root / "restored.bin"

        self._decrypt_blob_to_file(blob_path, dest_file)
        return dest_file

    def decrypt_all(self, output_dir: str | Path) -> list[Path]:
        manifest = self.load_manifest()
        restored: list[Path] = []
        for rec in manifest.get("items", []):
            restored.append(self.decrypt_item(str(rec["id"]), output_dir))
        return restored

    def delete_item(self, item_id: str) -> bool:
        manifest = self.load_manifest()
        items = manifest.get("items", [])
        new_items = [it for it in items if it.get("id") != item_id]
        if len(new_items) == len(items):
            return False
        blob_path = self.vault_dir / "blobs" / item_id
        if blob_path.is_file():
            blob_path.unlink()
        manifest["items"] = new_items
        self.save_manifest(manifest)
        return True


def _verify_legacy_key(fernet: Fernet, vault_dir: Path) -> None:
    """Tarkistaa vanhan (ilman vault.key-tiedostoa luodun) holvin avaimen ensimmäisestä ei-tyhjästä blobista."""
    mp = vault_dir / MANIFEST_FILE
    if not mp.exists():
        return
    try:
        items = json.loads(mp.read_text(encoding="utf-8")).get("items", [])
    except Exception:
        return

    for item in items:
        blob = vault_dir / "blobs" / str(item.get("id", ""))
        if not blob.is_file() or blob.stat().st_size <= len(MAGIC_HEADER):
            continue
        with blob.open("rb") as fin:
            magic = fin.read(len(MAGIC_HEADER))
            if magic == MAGIC_HEADER:
                len_bytes = fin.read(4)
                if len(len_bytes) == 4:
                    (frame_len,) = struct.unpack(">I", len_bytes)
                    token = fin.read(frame_len)
                    try:
                        fernet.decrypt(token)
                        return
                    except InvalidToken as exc:
                        raise ValueError("Väärä salasana salattuun kansioon.") from exc
            else:
                rest = magic + fin.read()
                try:
                    fernet.decrypt(rest)
                    return
                except InvalidToken as exc:
                    raise ValueError("Väärä salasana salattuun kansioon.") from exc


def unlock_vault(
    password: str,
    vault_dir: Path | None = None,
    *,
    vault_name: str = "default",
) -> EncryptedVaultSession:
    target_dir = Path(vault_dir) if vault_dir is not None else get_vault_dir(vault_name)
    target_dir.mkdir(parents=True, exist_ok=True)
    salt_path = target_dir / SALT_FILE
    key_path = target_dir / KEY_FILE

    if key_path.exists() and salt_path.exists():
        salt = salt_path.read_bytes()
        kek = Fernet(derive_fernet_key(password, salt))
        try:
            dek = kek.decrypt(key_path.read_bytes())
        except InvalidToken as exc:
            raise ValueError("Väärä salasana salattuun kansioon.") from exc
        return EncryptedVaultSession(fernet=Fernet(dek), vault_dir=target_dir, vault_name=vault_name)

    if salt_path.exists():
        salt = salt_path.read_bytes()
        legacy_key = derive_fernet_key(password, salt)
        legacy_fernet = Fernet(legacy_key)
        _verify_legacy_key(legacy_fernet, target_dir)
        kek = Fernet(legacy_key)
        key_path.write_bytes(kek.encrypt(legacy_key))
        return EncryptedVaultSession(fernet=legacy_fernet, vault_dir=target_dir, vault_name=vault_name)

    salt = os.urandom(16)
    salt_path.write_bytes(salt)
    kek = Fernet(derive_fernet_key(password, salt))
    dek = Fernet.generate_key()
    key_path.write_bytes(kek.encrypt(dek))
    return EncryptedVaultSession(fernet=Fernet(dek), vault_dir=target_dir, vault_name=vault_name)


def create_vault(vault_name: str, password: str) -> EncryptedVaultSession:
    safe = sanitize_vault_name(vault_name)
    target_dir = get_vault_dir(safe)
    if (target_dir / KEY_FILE).exists() or (target_dir / SALT_FILE).exists():
        raise FileExistsError(f"Holvi '{safe}' on jo olemassa.")
    return unlock_vault(password, vault_dir=target_dir, vault_name=safe)


def change_vault_password(
    old_password: str,
    new_password: str,
    *,
    vault_dir: Path | None = None,
    vault_name: str = "default",
) -> None:
    if not new_password or len(new_password) < 4:
        raise ValueError("Uuden salasanan tulee olla vähintään 4 merkkiä.")

    target_dir = Path(vault_dir) if vault_dir is not None else get_vault_dir(vault_name)
    session = unlock_vault(old_password, vault_dir=target_dir, vault_name=vault_name)

    old_salt = (target_dir / SALT_FILE).read_bytes()
    old_kek = Fernet(derive_fernet_key(old_password, old_salt))
    dek = old_kek.decrypt((target_dir / KEY_FILE).read_bytes())

    new_salt = os.urandom(16)
    new_kek = Fernet(derive_fernet_key(new_password, new_salt))
    (target_dir / SALT_FILE).write_bytes(new_salt)
    (target_dir / KEY_FILE).write_bytes(new_kek.encrypt(dek))
    logger.info(f"[{session.vault_name}] Vault password changed successfully.")


def purge_vault_dir(vault_dir: Path = DEFAULT_VAULT_DIR) -> None:
    p = Path(vault_dir)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


# --- Projektikansion täysi AES-lukitus & purku ---


def is_project_locked(project_dir: str | Path) -> bool:
    return (Path(project_dir) / LOCK_MARKER_FILE).is_file()


def lock_project_folder(
    project_dir: str | Path,
    vault_name: str,
    password: str,
    *,
    skip_dirs: set[str] | None = None,
) -> int:
    """Salaa projektikansion tiedostot projektin AES-holviin ja poistaa selkokieliset levyltä."""
    root = Path(project_dir)
    if not root.is_dir():
        raise NotADirectoryError(f"Projektikansiota ei löydy: {root}")
    if is_project_locked(root):
        raise ValueError("Projekti on jo lukittu.")

    session = unlock_vault(password, vault_name=vault_name)

    ignored = {d.lower() for d in (skip_dirs or {".git", "__pycache__", ".venv", "venv"})}
    files = [
        f
        for f in sorted(root.rglob("*"))
        if f.is_file()
        and f.name != LOCK_MARKER_FILE
        and not any(part.lower() in ignored for part in f.relative_to(root).parts[:-1])
    ]
    if not files:
        raise ValueError("Projektikansiossa ei ole salattavia tiedostoja.")

    old_ids = {str(it.get("id", "")) for it in session.load_manifest().get("items", [])}
    new_manifest: dict[str, Any] = {"items": []}

    # 1. Salaa kaikki tiedostot ensin koskematta alkuperäisiin
    for f in files:
        session.encrypt_file(
            f,
            remove_original=False,
            base_root=root,
            _save_manifest=False,
            _manifest=new_manifest,
        )

    session.save_manifest(new_manifest)

    # 2. Poista vanhan lukituksen ylimääräiset blobit
    new_ids = {str(it.get("id", "")) for it in new_manifest["items"]}
    for old_id in old_ids - new_ids:
        old_blob = session.vault_dir / "blobs" / old_id
        if old_blob.is_file():
            try:
                old_blob.unlink()
            except OSError:
                pass

    # 3. Poista selkokieliset alkuperäiset ja tyhjät alikansiot
    for f in files:
        if f.is_file():
            f.unlink()

    for sub in sorted(root.rglob("*"), reverse=True):
        if sub.is_dir():
            try:
                sub.rmdir()
            except OSError:
                pass

    # 4. Kirjoita lukitusmerkki kansioon
    (root / LOCK_MARKER_FILE).write_text(
        f"Locked by Asset Vault ({session.vault_name}) at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
        encoding="utf-8",
    )
    logger.info(f"[{session.vault_name}] Locked project folder '{root}' ({len(files)} files)")
    return len(files)


def unlock_project_folder(
    project_dir: str | Path,
    vault_name: str,
    password: str,
) -> int:
    """Purkaa lukitun projektin tiedostot takaisin projektikansioon salasanalla."""
    root = Path(project_dir)
    if not root.is_dir():
        raise NotADirectoryError(f"Projektikansiota ei löydy: {root}")

    session = unlock_vault(password, vault_name=vault_name)
    restored = session.decrypt_all(root)

    marker = root / LOCK_MARKER_FILE
    if marker.is_file():
        marker.unlink()

    logger.info(f"[{session.vault_name}] Unlocked project folder '{root}' ({len(restored)} files)")
    return len(restored)