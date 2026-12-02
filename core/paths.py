import os
import sys
from pathlib import Path

APP_NAME = "Asset Vault"


def get_app_data_dir() -> Path:
    """Palauttaa käyttäjäkohtaisen kirjoitettavan datakansion."""
    base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    app_dir = base / APP_NAME
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_resource_path(relative_path: str | Path) -> Path:
    """Palauttaa polun sovelluksen mukana pakattuihin tiedostoihin (esim. assets/)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_path = Path(sys._MEIPASS)
    else:
        # Kehitystilassa projektin juurikansio (core/.. -> juuri)
        base_path = Path(__file__).resolve().parent.parent
    return base_path / relative_path


APP_DATA_DIR = get_app_data_dir()
DATA_DIR = APP_DATA_DIR / "data"
LOG_DIR = APP_DATA_DIR / "logs"
CACHE_DIR = APP_DATA_DIR / "cache"
VAULT_DIR = DATA_DIR / "vault_storage"


def ensure_dirs() -> None:
    """Luo kaikki tarvittavat alikansiot kerralla sovelluksen käynnistyessä."""
    for directory in (DATA_DIR, LOG_DIR, CACHE_DIR, VAULT_DIR):
        directory.mkdir(parents=True, exist_ok=True)


ensure_dirs()