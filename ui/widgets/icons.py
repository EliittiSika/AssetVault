from pathlib import Path
import sys
import tkinter as tk
import customtkinter as ctk
from PIL import Image


def _resolve_icons_dir() -> Path:
    candidates: list[Path] = []

    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets" / "icons")
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "_internal" / "assets" / "icons")
        candidates.append(exe_dir / "assets" / "icons")

    # Kehitysversio: ui/widgets/icons.py -> projektin juuri / assets / icons
    project_root = Path(__file__).resolve().parent.parent.parent
    candidates.append(project_root / "assets" / "icons")
    candidates.append(Path("assets/icons"))

    for candidate in candidates:
        if candidate.is_dir():
            return candidate

    return candidates[0]


ICONS_DIR: Path = _resolve_icons_dir()

ICON_MAP: dict[str, str] = {
    "logo": "app_logo.png",
    "app_icon_src": "app_icon_src.png",
    "app_icon": "app.ico",
    "dashboard": "dashboard.png",
    "projects": "projects.png",
    "workspace": "workspace.png",
    "photo_album": "photo_album.png",
    "script_library": "script_library.png",
    "assets": "assets.png",
    "duplicates": "duplicates.png",
    "cleanup_view": "cleanup_view.png",
    "protected_folders": "protected_folders.png",
    "encrypted_vault": "encrypted_vault.png",
    "vault_explorer": "vault_explorer.png",
    "key_vault": "key_vault.png",
    "bulk_mover": "bulk_mover.png",
    "security_center": "security_center.png",
    "ai_hub": "ai_hub.png",
    "settings": "settings.png",
}

_ICON_CACHE: dict[tuple[str, int, int], ctk.CTkImage] = {}


def ensure_app_ico(force: bool = False) -> Path | None:
    """Palauttaa olemassa olevan app.ico-tiedoston tai luo sen tarvittaessa."""
    icons_dir = _resolve_icons_dir()
    ico_path = icons_dir / "app.ico"
    if ico_path.is_file() and not force:
        return ico_path

    candidates = (
        ICON_MAP.get("app_icon_src", "app_icon_src.png"),
        "asset_vault.png",
        "app_logo.png",
    )
    for candidate in candidates:
        src = icons_dir / candidate
        if src.is_file():
            try:
                with Image.open(src) as im:
                    im.convert("RGBA").save(
                        ico_path,
                        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
                    )
                return ico_path
            except Exception:
                return ico_path if ico_path.is_file() else None
    return ico_path if ico_path.is_file() else None


def get_icon_path(name: str) -> Path | None:
    global ICONS_DIR
    ICONS_DIR = _resolve_icons_dir()
    if name == "app_icon":
        return ensure_app_ico()
    filename = ICON_MAP.get(name)
    if not filename:
        return None
    p = ICONS_DIR / filename
    return p if p.is_file() else None


def load_icon(name: str, size: tuple[int, int] = (20, 20)) -> ctk.CTkImage | None:
    """Lataa PNG-kuvakkeen CTkImage-oliona välimuistista."""
    w, h = int(size[0]), int(size[1])
    key = (name, w, h)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    path = get_icon_path(name)
    if not path:
        return None

    try:
        with Image.open(path) as im:
            pil_copy = im.convert("RGBA")
        ctk_img = ctk.CTkImage(light_image=pil_copy, dark_image=pil_copy, size=(w, h))
        _ICON_CACHE[key] = ctk_img
        return ctk_img
    except Exception:
        return None


COLORS = {
    "bg": "#0f172a",
    "blue": "#3b82f6",
    "light_blue": "#60a5fa",
    "gold": "#d4a017",
    "green": "#16a34a",
    "red": "#dc2626",
    "white": "#ffffff",
}


class VaultIcon(tk.Canvas):
    def __init__(self, parent, icon_name, size=64, **kwargs):
        super().__init__(
            parent,
            width=size,
            height=size,
            bg=COLORS["bg"],
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self.size = size
        icon_map = {
            "dashboard": self.draw_dashboard,
            "projects": self.draw_projects,
            "photo_album": self.draw_photo_album,
            "script_library": self.draw_script_library,
            "assets": self.draw_assets,
            "protected_folders": self.draw_protected_folders,
            "settings": self.draw_settings,
        }
        draw_func = icon_map.get(icon_name)
        if draw_func:
            draw_func()

    def s(self, value):
        return value * self.size / 100

    def draw_dashboard(self):
        s = self.s
        self.create_oval(s(10), s(10), s(90), s(90), outline=COLORS["blue"], width=3)
        bars = [
            (25, 60, 35, 80, COLORS["blue"]),
            (42, 50, 52, 80, COLORS["light_blue"]),
            (59, 40, 69, 80, "#93c5fd"),
            (76, 30, 86, 80, COLORS["gold"]),
        ]
        for x1, y1, x2, y2, color in bars:
            self.create_rectangle(s(x1), s(y1), s(x2), s(y2), fill=color, outline="")

    def draw_projects(self):
        s = self.s
        self.create_rectangle(s(15), s(20), s(85), s(80), outline=COLORS["blue"], width=2)
        for x in [30, 45, 60, 75]:
            self.create_line(s(x), s(20), s(x), s(80), fill=COLORS["light_blue"])
        self.create_polygon(
            s(70), s(12), s(88), s(30), s(78), s(42), s(60), s(24), fill=COLORS["gold"]
        )

    def draw_photo_album(self):
        s = self.s
        self.create_rectangle(s(18), s(28), s(58), s(78), fill="white", outline="")
        self.create_rectangle(s(38), s(18), s(78), s(68), fill="white", outline="")
        self.create_rectangle(s(42), s(22), s(74), s(48), fill=COLORS["light_blue"], outline="")
        self.create_oval(s(62), s(27), s(70), s(35), fill="#fbbf24", outline="")
        self.create_polygon(
            s(42), s(48), s(54), s(34), s(64), s(42), s(74), s(30), s(74), s(48),
            fill=COLORS["green"],
        )

    def draw_script_library(self):
        s = self.s
        self.create_rectangle(s(20), s(15), s(80), s(85), fill="#172554", outline="")
        self.create_line(s(32), s(15), s(32), s(85), fill=COLORS["blue"], width=4)
        self.create_text(
            s(55), s(50), text="</>", fill=COLORS["light_blue"],
            font=("Consolas", int(self.size / 6), "bold"),
        )

    def draw_assets(self):
        s = self.s
        self.create_oval(s(10), s(10), s(90), s(90), outline=COLORS["blue"], width=3)
        self.create_polygon(
            s(50), s(20), s(70), s(40), s(50), s(80), s(30), s(40),
            fill=COLORS["light_blue"], outline=COLORS["gold"], width=2,
        )

    def draw_protected_folders(self):
        s = self.s
        self.create_rectangle(s(15), s(40), s(85), s(78), fill="#1e40af", outline="")
        self.create_polygon(
            s(50), s(15), s(72), s(25), s(72), s(50), s(50), s(75), s(28), s(50), s(28), s(25),
            fill=COLORS["red"],
        )
        self.create_rectangle(s(42), s(35), s(58), s(50), fill="white", outline="")

    def draw_settings(self):
        s = self.s
        self.create_oval(s(28), s(28), s(72), s(72), outline=COLORS["blue"], width=4)
        self.create_oval(s(42), s(42), s(58), s(58), fill=COLORS["gold"], outline="")
        teeth = [
            (46, 8, 54, 22),
            (46, 78, 54, 92),
            (78, 46, 92, 54),
            (8, 46, 22, 54),
        ]
        for x1, y1, x2, y2 in teeth:
            self.create_rectangle(s(x1), s(y1), s(x2), s(y2), fill=COLORS["light_blue"], outline="")