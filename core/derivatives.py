from pathlib import Path
import re

DERIVATIVE_SUBFOLDERS = {
    "thumbnails",
    "thumb",
    "thumbs",
    "cache",
    "temp",
    "dist",
    "build",
    "exports",
    "backup",
    "backups",
    "minified",
}

DERIVATIVE_EXTS = {".pyc", ".pyo", ".bak", ".tmp", ".map", ".min"}

# Esim. _thumb, _small, _64px, _128x128, _v2, _copy, (1), .min
SUFFIX_PATTERN = re.compile(
    r"(?i)(?:[_-](?:thumb|thumbnail|small|medium|large|preview|copy|kopio|backup|bak|old|draft|v\d+|\d+px|\d+x\d+)|\.min|\s*\(\d+\))$"
)


def classify_derivative(file_entry: dict) -> dict | None:
    """
    Tunnistaa, onko tiedosto todennäköinen johdannainen (kopio, versio, pikkukuva, käännös).
    Palauttaa metatiedot tai None, jos tiedosto näyttää itsenäiseltä alkuperäiseltä.
    """
    path_str = str(file_entry.get("path", ""))
    if not path_str:
        return None

    p = Path(path_str)
    ext = p.suffix.lower()
    stem = p.stem
    parts_lower = [part.lower() for part in p.parent.parts]

    reasons: list[str] = []
    base_stem = stem

    if ext in DERIVATIVE_EXTS or p.name.lower().endswith((".min.js", ".min.css")):
        reasons.append("build/minified/temp extension")
        if p.name.lower().endswith(".min.js"):
            base_stem = p.name[:-7]
        elif p.name.lower().endswith(".min.css"):
            base_stem = p.name[:-8]

    matched_folder = next((part for part in parts_lower if part in DERIVATIVE_SUBFOLDERS), None)
    if matched_folder:
        reasons.append(f"in '{matched_folder}' folder")

    match = SUFFIX_PATTERN.search(stem)
    if match:
        reasons.append(f"suffix '{match.group(0)}'")
        base_stem = SUFFIX_PATTERN.sub("", stem)

    if not reasons:
        return None

    return {
        "path": path_str,
        "name": p.name,
        "ext": ext,
        "category": str(file_entry.get("category", "other")),
        "size": int(file_entry.get("size", 0) or 0),
        "base_stem": base_stem,
        "reasons": ", ".join(reasons),
    }


def find_project_derivatives(files: list[dict]) -> list[dict]:
    """
    Etsii tiedostolistasta johdannaiset ja yrittää yhdistää ne projektin kantatiedostoon.
    """
    by_stem: dict[str, list[dict]] = {}
    for f in files:
        p = Path(str(f.get("path", "")))
        key = p.stem.lower()
        by_stem.setdefault(key, []).append(f)

    derivatives: list[dict] = []
    for f in files:
        info = classify_derivative(f)
        if not info:
            continue

        base_key = info["base_stem"].lower()
        candidates = [
            c for c in by_stem.get(base_key, [])
            if str(c.get("path", "")) != info["path"]
        ]
        info["parent_path"] = str(candidates[0]["path"]) if candidates else ""
        derivatives.append(info)

    return sorted(derivatives, key=lambda d: d["name"].lower())