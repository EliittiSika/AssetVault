from pathlib import Path
from typing import Any


def group_entries(
    entries: list[dict[str, Any]],
    by: str = "folder_path",
) -> dict[str, list[dict[str, Any]]]:
    """
    Ryhmittelee tiedostot annetun kentän ('folder_path', 'ext', 'category') mukaan.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}

    for item in entries:
        if by == "folder_path":
            raw_key = str(item.get("folder_path") or Path(str(item.get("path", ""))).parent or "Unknown")
            key = str(Path(raw_key))
        elif by == "ext":
            raw_ext = str(item.get("ext", "")).strip().lower()
            key = raw_ext if raw_ext else "(no ext)"
        elif by == "category":
            key = str(item.get("category", "other")).strip().lower() or "other"
        else:
            key = str(item.get(by, "other"))

        grouped.setdefault(key, []).append(item)

    return dict(sorted(grouped.items(), key=lambda kv: kv[0].lower()))


def summarize_groups(
    grouped: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """
    Palauttaa ryhmäyhteenvedot: group, count, total_size, images, scripts.
    """
    summary: list[dict[str, Any]] = []

    for group_name, items in grouped.items():
        total_size = sum(int(i.get("size", 0) or 0) for i in items)
        images = sum(1 for i in items if str(i.get("category", "")).lower() == "image")
        scripts = sum(1 for i in items if str(i.get("category", "")).lower() == "script")

        summary.append(
            {
                "group": group_name,
                "count": len(items),
                "total_size": total_size,
                "images": images,
                "scripts": scripts,
            }
        )

    return summary