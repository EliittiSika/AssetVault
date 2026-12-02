from dataclasses import dataclass
from pathlib import Path
import re
import stat

from core.i18n import t

# --- TUNNISTUSSÄÄNNÖT ---

SENSITIVE_EXTENSIONS = {
    ".env", ".pem", ".key", ".p12", ".pfx", ".kdbx",
    ".coreftp", ".ppk", ".ovpn", ".asc", ".gpg",
}

SENSITIVE_NAME_PATTERNS = [
    r"api[_\-\s]?key",
    r"todennus",
    r"avain",
    r"auth",
    r"secret",
    r"token",
    r"salasana",
    r"password",
    r"passwd",
    r"cred(ential)?s?",
    r"private[_\-\s]?key",
    r"recovery",
    r"autocrypt",
]

SENSITIVE_CONTENT_PATTERNS = [
    (r"sk-[A-Za-z0-9\-_]{20,}", "classifier.content_openai_key"),
    (r"AIza[0-9A-Za-z\-_]{35}", "classifier.content_google_key"),
    (r"ghp_[A-Za-z0-9]{36}", "classifier.content_github_token"),
    (r"-----BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----", "classifier.content_private_key"),
    (
        r"(?i)(api[_\-]?key|secret|token|password|salasana|todennus|auth[_\-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-\./+=]{6,}",
        "classifier.content_key_pair",
    ),
]

_SENSITIVE_NAME_RE = [re.compile(p) for p in SENSITIVE_NAME_PATTERNS]
_SENSITIVE_CONTENT_RE = [(re.compile(p), label_key) for p, label_key in SENSITIVE_CONTENT_PATTERNS]

TEXT_SCAN_EXTENSIONS = {
    ".txt", ".env", ".json", ".ini", ".yaml", ".yml", ".cfg", ".conf", ".md", ".xml", ".csv"
}

WHATSAPP_PATTERNS = [
    r"^(img|vid)-\d{8}-wa\d+",
    r"whatsapp\s+(image|video|audio)",
    r"^ptt-\d{8}-wa\d+",
    r"^aud-\d{8}-wa\d+",
]
_WHATSAPP_RE = [re.compile(p) for p in WHATSAPP_PATTERNS]

SCREENSHOT_PATTERNS = [
    r"screenshot",
    r"näyttökuva",
    r"nayttokuva",
    r"kuvakaappaus",
    r"capture",
    r"snip",
    r"ruutukaappaus",
]
_SCREENSHOT_RE = [re.compile(p) for p in SCREENSHOT_PATTERNS]

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MAX_TEXT_SCAN_BYTES = 1_000_000  # 1 Mt


@dataclass
class ClassificationResult:
    path: Path
    category: str       # "SENSITIVE", "WHATSAPP", "SCREENSHOT", "PDF"
    reason: str
    size_bytes: int


def classify_file(file_path: Path) -> ClassificationResult | None:
    """Luokittelee yksittäisen tiedoston. Palauttaa None, jos ei osumaa."""
    try:
        st = file_path.stat()
    except OSError:
        return None

    if not stat.S_ISREG(st.st_mode):
        return None

    size_bytes = st.st_size
    name_lower = file_path.name.lower()
    ext = file_path.suffix.lower()

    # 1. Arkaluontoiset tiedostot (pääte tai nimi)
    if ext in SENSITIVE_EXTENSIONS:
        return ClassificationResult(
            file_path,
            "SENSITIVE",
            t("classifier.reason_ext", ext=ext),
            size_bytes,
        )

    for rx in _SENSITIVE_NAME_RE:
        if rx.search(name_lower):
            return ClassificationResult(
                file_path,
                "SENSITIVE",
                t("classifier.reason_name", pattern=rx.pattern),
                size_bytes,
            )

    # 2. Arkaluontoinen sisältö (pienet tekstitiedostot)
    if ext in TEXT_SCAN_EXTENSIONS and 0 < size_bytes <= MAX_TEXT_SCAN_BYTES:
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            for rx, label_key in _SENSITIVE_CONTENT_RE:
                if rx.search(content):
                    return ClassificationResult(
                        file_path,
                        "SENSITIVE",
                        t("classifier.reason_content", label=t(label_key)),
                        size_bytes,
                    )
        except OSError:
            pass

    # 3. WhatsApp-tiedostot
    for rx in _WHATSAPP_RE:
        if rx.search(name_lower):
            return ClassificationResult(
                file_path,
                "WHATSAPP",
                t("classifier.reason_whatsapp"),
                size_bytes,
            )

    # 4. Kuvakaappaukset
    if ext in IMAGE_EXTENSIONS:
        for rx in _SCREENSHOT_RE:
            if rx.search(name_lower):
                return ClassificationResult(
                    file_path,
                    "SCREENSHOT",
                    t("classifier.reason_screenshot"),
                    size_bytes,
                )

    # 5. PDF-tiedostot
    if ext == ".pdf":
        return ClassificationResult(
            file_path,
            "PDF",
            t("classifier.reason_pdf"),
            size_bytes,
        )

    return None


def scan_folder(folder: Path) -> tuple[list[ClassificationResult], list[Path]]:
    """Skannaa kansion tiedostot. Palauttaa (tunnistetut, muut_tiedostot)."""
    matched: list[ClassificationResult] = []
    unmatched: list[Path] = []

    if not folder.exists():
        return matched, unmatched

    for item in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        name_lower = item.name.lower()
        ext = item.suffix.lower()
        if name_lower == "desktop.ini" or ext == ".lnk":
            continue

        try:
            st = item.stat()
        except OSError:
            continue

        if not stat.S_ISREG(st.st_mode):
            continue

        result = classify_file(item)
        if result:
            matched.append(result)
        else:
            unmatched.append(item)

    return matched, unmatched


def get_desktop_paths() -> list[Path]:
    """Etsii sekä paikallisen että mahdollisen OneDrive-työpöydän."""
    candidates = [
        Path.home() / "Desktop",
        Path.home() / "OneDrive" / "Desktop",
    ]
    return [p for p in candidates if p.exists()]


if __name__ == "__main__":
    desktops = get_desktop_paths()
    if not desktops:
        print("Työpöytäkansiota ei löytynyt.")
        raise SystemExit(1)

    for desktop in desktops:
        print(f"\n=== Skannataan: {desktop} ===")
        matched, unmatched = scan_folder(desktop)

        if matched:
            print(f"\nTunnistetut ({len(matched)} kpl):")
            for r in matched:
                print(f"  [{r.category:<10}] {r.path.name}  -->  {r.reason}")
        else:
            print("\nEi tunnistettuja tiedostoja.")

        if unmatched:
            print(f"\nTunnistamattomat tiedostot ({len(unmatched)} kpl):")
            for p in unmatched:
                print(f"  [   ---    ] {p.name}")