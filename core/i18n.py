import json
from pathlib import Path
import sys

DEFAULT_LANG = "en"
LANG_ALIASES: dict[str, str] = {}

_current_lang: str = DEFAULT_LANG
_translations: dict[str, str] = {}
_fallback: dict[str, str] = {}


def _resolve_lang_dir() -> Path:
    candidates: list[Path] = []

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "language")
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "_internal" / "language")
        candidates.append(exe_dir / "language")

    # Kehitysversio: core/i18n.py -> projektin juuri / language
    project_root = Path(__file__).resolve().parent.parent
    candidates.append(project_root / "language")
    candidates.append(Path("language"))

    for candidate in candidates:
        if candidate.is_dir():
            return candidate

    return candidates[0]


LANG_DIR: Path = _resolve_lang_dir()


def _resolve_lang_file(lang: str) -> Path:
    code = LANG_ALIASES.get(lang.lower(), lang.lower())
    return _resolve_lang_dir() / f"{code}.json"


def _load_json(lang: str) -> dict[str, str]:
    path = _resolve_lang_file(lang)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def set_language(lang: str) -> None:
    global _current_lang, _translations, _fallback, LANG_DIR
    LANG_DIR = _resolve_lang_dir()
    _fallback = _load_json(DEFAULT_LANG)
    _current_lang = lang.lower() if _resolve_lang_file(lang).is_file() else DEFAULT_LANG
    _translations = _fallback if _current_lang == DEFAULT_LANG else _load_json(_current_lang)


def get_language() -> str:
    return _current_lang


def t(key: str, **kwargs) -> str:
    text = _translations.get(key) or _fallback.get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


# Ladataan oletuskieli heti moduulin tuonnissa
set_language(DEFAULT_LANG)