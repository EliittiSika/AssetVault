from pathlib import Path
from typing import Any


def filter_entries(
    entries: list[dict[str, Any]],
    *,
    query: str = "",
    category: str | None = None,
    ext: str | None = None,
    folder_path: str | Path | None = None,
    min_size: int | None = None,
) -> list[dict[str, Any]]:
    """
    Suodattaa tiedostolistan hakuehtojen perusteella.
    - query: etsii osumaa tiedoston nimestä tai polusta (case-insensitive)
    - category: 'image', 'script', 'other' tai None/'ALL'
    - ext: esim. '.py' tai '.png' (myös ilman pistettä 'py'), tai None/'ALL'
    - folder_path: rajaa kansion tai sen alikansioiden tiedostoihin
    - min_size: vähimmäiskoko tavuina
    """
    q = query.strip().lower()
    cat_filter = category.strip().lower() if isinstance(category, str) else ""
    ext_filter = ext.strip().lower() if isinstance(ext, str) else ""
    if ext_filter and not ext_filter.startswith(".") and ext_filter != "all":
        ext_filter = f".{ext_filter}"

    folder_filter = ""
    folder_prefix = ""
    if folder_path is not None and str(folder_path).strip():
        norm_folder = str(Path(folder_path)).lower().rstrip("\\/")
        folder_filter = norm_folder
        folder_prefix = f"{norm_folder}\\"

    results: list[dict[str, Any]] = []
    for item in entries:
        name = str(item.get("name", "")).lower()
        path = str(item.get("path", "")).lower()
        item_cat = str(item.get("category", "")).lower()
        item_ext = str(item.get("ext", "")).lower()
        item_folder = str(item.get("folder_path", "")).lower().rstrip("\\/")
        item_size = int(item.get("size", 0) or 0)

        if cat_filter and cat_filter != "all" and item_cat != cat_filter:
            continue

        if ext_filter and ext_filter != "all" and item_ext != ext_filter:
            continue

        if folder_filter:
            if item_folder != folder_filter and not item_folder.startswith(folder_prefix):
                continue

        if min_size is not None and item_size < int(min_size):
            continue

        if q and q not in name and q not in path:
            continue

        results.append(item)

    return results


def collect_extensions(entries: list[dict[str, Any]]) -> list[str]:
    """Palauttaa lajitellun listan uniikeista tiedostopäätteistä."""
    exts = {
        str(item.get("ext", "")).strip().lower()
        for item in entries
        if str(item.get("ext", "")).strip()
    }
    return sorted(exts)