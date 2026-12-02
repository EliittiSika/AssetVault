import hashlib
from pathlib import Path
from typing import Iterable
from core.paths import CACHE_DIR

try:
    from PIL import Image, ImageOps
except Exception:  # pragma: no cover
    Image = None
    ImageOps = None

DEFAULT_THUMBNAIL_DIR = CACHE_DIR / "thumbnails"
SUPPORTED_THUMB_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def build_thumbnail_key(image_path: str | Path, size_bytes: int = 0, mtime: float = 0.0) -> str:
    p = Path(image_path)
    if size_bytes == 0 and mtime == 0.0 and p.is_file():
        try:
            st = p.stat()
            size_bytes = int(st.st_size)
            mtime = float(st.st_mtime)
        except OSError:
            pass
    raw = f"{str(p).lower()}|{int(size_bytes)}|{float(mtime):.6f}"
    return hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest()[:24]


def get_thumbnail_path(
    image_path: str | Path,
    *,
    size_bytes: int = 0,
    mtime: float = 0.0,
    thumb_dir: str | Path = DEFAULT_THUMBNAIL_DIR,
) -> Path:
    key = build_thumbnail_key(image_path, size_bytes=size_bytes, mtime=mtime)
    return Path(thumb_dir) / f"{key}.webp"


def ensure_thumbnail(
    image_path: str | Path,
    *,
    size_bytes: int = 0,
    mtime: float = 0.0,
    thumb_dir: str | Path = DEFAULT_THUMBNAIL_DIR,
    thumb_size: tuple[int, int] = (256, 256),
    quality: int = 82,
) -> str:
    """Palauttaa valmiin WebP-pikkukuvan polun tai luo sen cache/thumbnails/-kansioon."""
    if Image is None:
        return ""

    src = Path(image_path)
    if src.suffix.lower() not in SUPPORTED_THUMB_EXTS or not src.is_file():
        return ""

    out_dir = Path(thumb_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = get_thumbnail_path(src, size_bytes=size_bytes, mtime=mtime, thumb_dir=out_dir)

    if out_file.is_file():
        return str(out_file)

    try:
        with Image.open(src) as img:
            if ImageOps is not None:
                img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            img.thumbnail(thumb_size, Image.Resampling.LANCZOS)
            img.save(out_file, format="WEBP", quality=int(quality), method=4)
        return str(out_file) if out_file.is_file() else ""
    except Exception:
        return ""


def cleanup_orphaned_thumbnails(
    active_thumb_paths: Iterable[str | Path],
    thumb_dir: str | Path = DEFAULT_THUMBNAIL_DIR,
) -> int:
    """Poistaa cache/thumbnails/-kansiosta ne .webp-tiedostot, joita ei enää listata."""
    out_dir = Path(thumb_dir)
    if not out_dir.is_dir():
        return 0

    keep = {str(Path(p).resolve()).lower() for p in active_thumb_paths if str(p).strip()}
    removed = 0
    for item in out_dir.glob("*.webp"):
        try:
            if str(item.resolve()).lower() not in keep:
                item.unlink()
                removed += 1
        except OSError:
            continue
    return removed