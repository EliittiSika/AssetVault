import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from core.paths import CACHE_DIR

try:
    from PIL import Image, ImageOps
except Exception:  # pragma: no cover
    Image = None
    ImageOps = None

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover
    try:
        from PyPDF2 import PdfReader  # type: ignore
    except Exception:
        PdfReader = None

IMAGE_EXTENSIONS: set[str] = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".ico",
    ".bmp",
}

SCRIPT_EXTENSIONS: set[str] = {
    ".py",
    ".ps1",
    ".sh",
    ".bat",
    ".cmd",
    ".js",
    ".ts",
}

TEXT_EXTENSIONS: set[str] = {
    ".txt",
    ".csv",
}

DOCUMENT_EXTENSIONS: set[str] = {
    ".pdf",
    ".doc",
    ".docx",
    ".odt",
    ".rtf",
    ".md",
    ".xlsx",
    ".xls",
    ".ods",
    ".pptx",
    ".ppt",
    ".odp",
}

DB_EXTENSIONS: set[str] = {
    ".db",
    ".sqlite",
    ".sqlite3",
}

SKIP_DIRS: set[str] = {
    ".git",
    "__pycache__",
    "venv",
    ".venv",
    "node_modules",
    "$RECYCLE.BIN",
    "System Volume Information",
    "Recovery",
    "Config.Msi",
    "Windows",
    "ProgramData",
    "vault_storage",
    "cache",
    ".mypy_cache",
    ".pytest_cache",
    ".vscode",
    ".idea",
}

MAX_INDEXED_CHARS = 4000
MAX_CONTENT_FILE_BYTES = 25 * 1024 * 1024  # 25 Mt raja tekstin/SQLite-purulle
MAX_THUMBNAIL_FILE_BYTES = 50 * 1024 * 1024  # 50 Mt raja esikatselukuville
DEFAULT_THUMBNAIL_DIR = CACHE_DIR / "thumbnails"


def _read_text_excerpt(path: Path, max_chars: int = MAX_INDEXED_CHARS) -> str:
    """Lukee tekstitiedoston alkua indeksointia ja hakua varten."""
    raw_text = ""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with path.open("r", encoding=encoding, errors="strict") as f:
                raw_text = f.read(max_chars * 2)
            break
        except UnicodeDecodeError:
            continue
        except (PermissionError, OSError):
            return ""

    if not raw_text:
        try:
            with path.open("r", encoding="utf-8", errors="replace") as f:
                raw_text = f.read(max_chars * 2)
        except (PermissionError, OSError):
            return ""

    normalized = " ".join(raw_text.split())
    return normalized[:max_chars]


def _read_ooxml_or_odf_excerpt(path: Path, suffix: str, max_chars: int = MAX_INDEXED_CHARS) -> str:
    """Lukee tekstiotteen .docx, .xlsx, .pptx, .odt, .ods ja .odp -tiedostoista ilman lisäkirjastoja."""
    parts: list[str] = []
    total_len = 0
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if suffix == ".docx":
                targets = [n for n in ("word/document.xml",) if n in names]
            elif suffix == ".xlsx":
                targets = [n for n in ("xl/sharedStrings.xml",) if n in names]
            elif suffix == ".pptx":
                targets = sorted(
                    n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")
                )[:30]
            elif suffix in {".odt", ".ods", ".odp"}:
                targets = [n for n in ("content.xml",) if n in names]
            else:
                targets = []

            for target in targets:
                try:
                    xml_bytes = zf.read(target)
                    root = ET.fromstring(xml_bytes)
                    for elem in root.iter():
                        if elem.text and elem.text.strip():
                            chunk = elem.text.strip()
                            parts.append(chunk)
                            total_len += len(chunk) + 1
                            if total_len >= max_chars * 2:
                                break
                except Exception:
                    continue
                if total_len >= max_chars * 2:
                    break
    except Exception:
        return ""

    normalized = " ".join(" ".join(parts).split())
    return normalized[:max_chars]


def _read_pdf_excerpt(path: Path, max_chars: int = MAX_INDEXED_CHARS) -> str:
    """Lukee PDF-tiedoston ensimmäisten sivujen tekstin, jos pypdf/PyPDF2 on asennettu."""
    if PdfReader is None:
        return ""
    parts: list[str] = []
    total_len = 0
    try:
        reader = PdfReader(str(path))
        for page in reader.pages[:15]:
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if text:
                parts.append(text)
                total_len += len(text)
                if total_len >= max_chars * 2:
                    break
    except Exception:
        return ""

    normalized = " ".join(" ".join(parts).split())
    return normalized[:max_chars]


def _read_document_excerpt(path: Path, suffix: str, max_chars: int = MAX_INDEXED_CHARS) -> str:
    if suffix == ".pdf":
        return _read_pdf_excerpt(path, max_chars=max_chars)
    if suffix in {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}:
        return _read_ooxml_or_odf_excerpt(path, suffix, max_chars=max_chars)
    if suffix in {".md", ".rtf"}:
        return _read_text_excerpt(path, max_chars=max_chars)
    # Vanhat binääriset .doc/.xls/.ppt indeksoidaan nimellä ja polulla
    return ""


def _read_sqlite_excerpt(path: Path, max_chars: int = MAX_INDEXED_CHARS) -> str:
    """Lukee SQLite-tiedoston taulu- ja sarakenimet sekä pienen rivinäytteen."""
    parts: list[str] = []
    try:
        uri = f"file:{path.resolve().as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            cur = conn.cursor()
            tables = [
                r[0]
                for r in cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            ]
            for tbl in tables[:25]:
                safe_tbl = str(tbl).replace('"', '""')
                try:
                    cols = [
                        str(c[1])
                        for c in cur.execute(f'PRAGMA table_info("{safe_tbl}")').fetchall()
                    ]
                    parts.append(f"TABLE {tbl} ({', '.join(cols)})")
                    sample = cur.execute(f'SELECT * FROM "{safe_tbl}" LIMIT 10').fetchall()
                    for row in sample:
                        line = " ".join(str(v) for v in row if v is not None)
                        if line:
                            parts.append(line[:200])
                except Exception:
                    parts.append(f"TABLE {tbl}")
        finally:
            conn.close()
    except Exception:
        return ""

    normalized = " ".join(" ".join(parts).split())
    return normalized[:max_chars]


def _read_json_excerpt(path: Path, max_chars: int = MAX_INDEXED_CHARS) -> str:
    """Lukee JSON-tiedoston avaimet ja alkusisällön hakua varten."""
    raw = _read_text_excerpt(path, max_chars=max_chars)
    if not raw:
        return ""
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            keys_str = " ".join(str(k) for k in list(parsed.keys())[:40])
            return f"KEYS: {keys_str} {raw}"[:max_chars]
    except Exception:
        pass
    return raw[:max_chars]


def _read_csv_excerpt(path: Path, max_chars: int = MAX_INDEXED_CHARS) -> str:
    """Lukee CSV-tiedoston rivit selkeänä tekstiotteena."""
    try:
        rows_out: list[str] = []
        with path.open("r", encoding="utf-8-sig", errors="ignore", newline="") as f:
            reader = csv.reader(f)
            for idx, row in enumerate(reader):
                if idx >= 80:
                    break
                if row:
                    rows_out.append(" | ".join(str(cell).strip() for cell in row))
        normalized = " ".join(" ".join(rows_out).split())
        return normalized[:max_chars]
    except Exception:
        return _read_text_excerpt(path, max_chars=max_chars)


def _create_thumbnail_webp(
    image_path: Path,
    size_bytes: int,
    mtime: float,
    thumb_dir: Path = DEFAULT_THUMBNAIL_DIR,
    thumb_size: tuple[int, int] = (256, 256),
) -> str:
    """Luo pienen WebP-esikatselukuvan kansioon cache/thumbnails/."""
    if Image is None:
        return ""
    if image_path.suffix.lower() == ".ico":
        return ""

    out_dir = Path(thumb_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        seed = f"{image_path}|{size_bytes}|{mtime}"
        digest = hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest()[:24]
        out_path = out_dir / f"{digest}.webp"
        if out_path.exists():
            return str(out_path)

        with Image.open(image_path) as img:
            if ImageOps is not None:
                img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGB")
            img.thumbnail(thumb_size, Image.Resampling.LANCZOS)
            img.save(out_path, format="WEBP", quality=82, method=4)
        return str(out_path)
    except Exception:
        return ""


def scan_folder_entries(
    root_path: str | Path,
    *,
    image_extensions: set[str] | None = None,
    script_extensions: set[str] | None = None,
    text_extensions: set[str] | None = None,
    document_extensions: set[str] | None = None,
    skip_dirs: set[str] | None = None,
    max_content_chars: int = MAX_INDEXED_CHARS,
    generate_thumbnails: bool = True,
    thumbnail_dir: str | Path = DEFAULT_THUMBNAIL_DIR,
) -> tuple[dict[str, int], list[dict[str, int | float | str]]]:
    base = Path(root_path)
    img_exts = image_extensions if image_extensions is not None else IMAGE_EXTENSIONS
    scr_exts = script_extensions if script_extensions is not None else SCRIPT_EXTENSIONS
    txt_exts = text_extensions if text_extensions is not None else TEXT_EXTENSIONS
    doc_exts = document_extensions if document_extensions is not None else DOCUMENT_EXTENSIONS
    ignored_dirs = skip_dirs if skip_dirs is not None else SKIP_DIRS
    ignored_lower = {d.lower() for d in ignored_dirs}
    thumb_root = Path(thumbnail_dir)

    stats = {
        "files": 0,
        "folders": 0,
        "images": 0,
        "scripts": 0,
        "texts": 0,
        "documents": 0,
        "thumbnails": 0,
    }
    entries: list[dict[str, int | float | str]] = []

    if not base.exists() or not base.is_dir():
        return stats, entries

    def _walk(current: Path) -> None:
        try:
            children = list(current.iterdir())
        except (PermissionError, OSError):
            return

        for child in children:
            try:
                if child.is_symlink():
                    continue

                if child.is_dir():
                    if child.name.lower() in ignored_lower:
                        continue
                    stats["folders"] += 1
                    _walk(child)
                elif child.is_file():
                    st = child.stat()
                    size = int(st.st_size)
                    mtime = float(st.st_mtime)
                    suffix = child.suffix.lower()
                    content_text = ""
                    thumbnail_path = ""
                    can_read_content = 0 < size <= MAX_CONTENT_FILE_BYTES

                    if suffix in img_exts:
                        category = "image"
                        stats["images"] += 1
                        if generate_thumbnails and 0 < size <= MAX_THUMBNAIL_FILE_BYTES:
                            thumbnail_path = _create_thumbnail_webp(
                                child,
                                size_bytes=size,
                                mtime=mtime,
                                thumb_dir=thumb_root,
                            )
                            if thumbnail_path:
                                stats["thumbnails"] += 1
                    elif suffix in scr_exts:
                        category = "script"
                        stats["scripts"] += 1
                    elif suffix in doc_exts:
                        category = "document"
                        stats["documents"] += 1
                        if can_read_content:
                            content_text = _read_document_excerpt(child, suffix, max_content_chars)
                    elif suffix in txt_exts:
                        category = "text"
                        stats["texts"] += 1
                        if can_read_content:
                            if suffix == ".csv":
                                content_text = _read_csv_excerpt(child, max_content_chars)
                            else:
                                content_text = _read_text_excerpt(child, max_content_chars)
                    elif suffix == ".json":
                        category = "text"
                        stats["texts"] += 1
                        if can_read_content:
                            content_text = _read_json_excerpt(child, max_content_chars)
                    elif suffix in DB_EXTENSIONS:
                        category = "database"
                        if can_read_content:
                            content_text = _read_sqlite_excerpt(child, max_content_chars)
                    else:
                        category = "other"

                    stats["files"] += 1
                    entries.append(
                        {
                            "path": str(child),
                            "name": child.name,
                            "ext": suffix,
                            "category": category,
                            "size": size,
                            "mtime": mtime,
                            "folder_path": str(child.parent),
                            "content_text": content_text,
                            "thumbnail_path": thumbnail_path,
                        }
                    )
            except (PermissionError, OSError):
                continue

    _walk(base)
    return stats, entries