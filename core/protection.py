import json

from core.paths import DATA_DIR

CONFIG_FILE = DATA_DIR / "protected_folders.json"


def load_protected_folders():
    if not CONFIG_FILE.exists():
        return []

    with open(CONFIG_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    return data.get("folders", [])


def save_protected_folders(folders):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as file:
        json.dump(
            {"folders": folders},
            file,
            indent=4,
            ensure_ascii=False,
        )


def add_protected_folder(path):
    folders = load_protected_folders()

    if path not in folders:
        folders.append(path)

    save_protected_folders(folders)


def remove_protected_folder(path):
    folders = load_protected_folders()

    if path in folders:
        folders.remove(path)

    save_protected_folders(folders)