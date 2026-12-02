import logging
import os
from pathlib import Path
from core.paths import LOG_DIR

LOG_FILE = LOG_DIR / "asset_vault.log"

APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Asset Vault"
LOG_DIR = APP_DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "asset_vault.log"


def get_logger(name: str = "AssetVault") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    logger.propagate = False
    return logger