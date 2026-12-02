from pathlib import Path
from typing import Any
import customtkinter as ctk
from PIL import Image

from core.thumbnails import ensure_thumbnail

_CTK_THUMB_CACHE: dict[tuple[str, int, int], ctk.CTkImage] = {}
_CTK_THUMB_REFS: list[ctk.CTkImage] = []


def load_ctk_thumbnail(
    image_path: str | Path,
    cached_thumb_path: str = "",
    size: tuple[int, int] = (120, 120),
    *,
    size_bytes: int = 0,
    mtime: float = 0.0,
    generate_if_missing: bool = True,
) -> ctk.CTkImage | None:
    """Lataa pikkukuvan CTkImage-oliona välimuistista tai cache/thumbnails/-kansiosta."""
    src_path = Path(image_path)
    if not src_path.is_file():
        return None

    w, h = int(size[0]), int(size[1])
    cache_key = (str(src_path).lower(), w, h)
    if cache_key in _CTK_THUMB_CACHE:
        return _CTK_THUMB_CACHE[cache_key]

    thumb_str = (cached_thumb_path or "").strip()
    if not thumb_str or not Path(thumb_str).is_file():
        if generate_if_missing:
            thumb_str = ensure_thumbnail(
                src_path,
                size_bytes=size_bytes,
                mtime=mtime,
                thumb_size=(max(256, w * 2), max(256, h * 2)),
            )

    target = Path(thumb_str) if thumb_str and Path(thumb_str).is_file() else src_path
    try:
        with Image.open(target) as im:
            pil_copy = im.copy()
        ctk_img = ctk.CTkImage(light_image=pil_copy, dark_image=pil_copy, size=(w, h))
        _CTK_THUMB_CACHE[cache_key] = ctk_img
        _CTK_THUMB_REFS.append(ctk_img)
        return ctk_img
    except Exception:
        return None


def get_row_thumbnail(
    item: dict[str, Any],
    size: tuple[int, int] = (96, 96),
    *,
    generate_if_missing: bool = True,
) -> ctk.CTkImage | None:
    """Kätevä apuri hakutuloksille, filtteröidyille listoille ja dashboard-korteille."""
    category = str(item.get("category", "")).lower()
    ext = str(item.get("ext", "")).lower()
    path_str = str(item.get("path", ""))
    if not path_str:
        return None

    if category != "image" and ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
        return None

    return load_ctk_thumbnail(
        path_str,
        cached_thumb_path=str(item.get("thumbnail_path", "") or ""),
        size=size,
        size_bytes=int(item.get("size", 0) or 0),
        mtime=float(item.get("mtime", 0.0) or 0.0),
        generate_if_missing=generate_if_missing,
    )


def clear_ctk_thumbnail_cache() -> None:
    """Tyhjentää UI-tason CTkImage-välimuistin tarvittaessa (esim. Asetuksista)."""
    _CTK_THUMB_CACHE.clear()
    _CTK_THUMB_REFS.clear()