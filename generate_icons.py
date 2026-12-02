from pathlib import Path
import math
from PIL import Image, ImageDraw

OUT_DIR = Path("assets/icons")
OUT_DIR.mkdir(parents=True, exist_ok=True)

SIZE = 128      # Piirtokoko (4x supersampling)
FINAL = 48      # Tallennuskoko (terävä myös HiDPI-näytöillä)
W = 8           # Viivan paksuus
FG = (255, 255, 255, 255)


def new_canvas():
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def save_icon(name: str, img: Image.Image):
    resized = img.resize((FINAL, FINAL), Image.Resampling.LANCZOS)
    resized.save(OUT_DIR / f"{name}.png")


def draw_dashboard():
    img, d = new_canvas()
    r = 10
    d.rounded_rectangle((18, 18, 56, 56), radius=r, outline=FG, width=W)
    d.rounded_rectangle((72, 18, 110, 56), radius=r, outline=FG, width=W)
    d.rounded_rectangle((18, 72, 56, 110), radius=r, outline=FG, width=W)
    d.rounded_rectangle((72, 72, 110, 110), radius=r, outline=FG, width=W)
    save_icon("dashboard", img)


def draw_projects():
    img, d = new_canvas()
    d.rounded_rectangle((16, 36, 112, 106), radius=12, outline=FG, width=W)
    d.line([(16, 48), (16, 26), (52, 26), (62, 36)], fill=FG, width=W, joint="curve")
    save_icon("projects", img)


def draw_workspace():
    img, d = new_canvas()
    d.rounded_rectangle((16, 20, 112, 108), radius=12, outline=FG, width=W)
    d.line([(16, 44), (112, 44)], fill=FG, width=W)
    d.line([(48, 44), (48, 108)], fill=FG, width=W)
    save_icon("workspace", img)


def draw_photo_album():
    img, d = new_canvas()
    d.rounded_rectangle((16, 22, 112, 106), radius=12, outline=FG, width=W)
    d.ellipse((34, 38, 52, 56), outline=FG, width=W)
    d.line([(20, 96), (52, 66), (74, 86), (92, 68), (108, 86)], fill=FG, width=W, joint="curve")
    save_icon("photo_album", img)


def draw_script_library():
    img, d = new_canvas()
    d.line([(44, 34), (18, 64), (44, 94)], fill=FG, width=W, joint="curve")
    d.line([(84, 34), (110, 64), (84, 94)], fill=FG, width=W, joint="curve")
    d.line([(72, 26), (56, 102)], fill=FG, width=W)
    save_icon("script_library", img)


def draw_assets():
    img, d = new_canvas()
    d.polygon([(64, 18), (110, 44), (64, 70), (18, 44)], outline=FG, width=W)
    d.line([(18, 66), (64, 92), (110, 66)], fill=FG, width=W, joint="curve")
    d.line([(18, 86), (64, 112), (110, 86)], fill=FG, width=W, joint="curve")
    save_icon("assets", img)


def draw_duplicates():
    img, d = new_canvas()
    d.rounded_rectangle((44, 44, 108, 108), radius=12, outline=FG, width=W)
    d.line([(36, 84), (24, 84), (24, 24), (84, 24), (84, 36)], fill=FG, width=W, joint="curve")
    save_icon("duplicates", img)


def draw_cleanup_view():
    img, d = new_canvas()
    # Siivous / tagi + kipinä
    d.polygon([(22, 64), (66, 20), (108, 20), (108, 62), (64, 106)], outline=FG, width=W)
    d.ellipse((78, 36, 92, 50), fill=FG)
    save_icon("cleanup_view", img)


def draw_protected_folders():
    img, d = new_canvas()
    d.rounded_rectangle((16, 36, 112, 104), radius=12, outline=FG, width=W)
    d.line([(16, 48), (16, 26), (50, 26), (60, 36)], fill=FG, width=W, joint="curve")
    # Pieni kilpi keskellä
    d.polygon([(64, 52), (80, 58), (78, 76), (64, 88), (50, 76), (48, 58)], outline=FG, width=6)
    save_icon("protected_folders", img)


def draw_encrypted_vault():
    img, d = new_canvas()
    d.rounded_rectangle((24, 56, 104, 110), radius=12, outline=FG, width=W)
    d.arc((40, 18, 88, 74), start=180, end=360, fill=FG, width=W)
    d.line([(40, 46), (40, 56)], fill=FG, width=W)
    d.line([(88, 46), (88, 56)], fill=FG, width=W)
    d.ellipse((58, 74, 70, 86), fill=FG)
    save_icon("encrypted_vault", img)


def draw_vault_explorer():
    img, d = new_canvas()
    d.rounded_rectangle((20, 22, 108, 60), radius=10, outline=FG, width=W)
    d.rounded_rectangle((20, 68, 108, 106), radius=10, outline=FG, width=W)
    d.ellipse((34, 36, 44, 46), fill=FG)
    d.ellipse((34, 82, 44, 92), fill=FG)
    d.line([(56, 41), (92, 41)], fill=FG, width=6)
    d.line([(56, 87), (92, 87)], fill=FG, width=6)
    save_icon("vault_explorer", img)


def draw_key_vault():
    img, d = new_canvas()
    d.ellipse((20, 44, 60, 84), outline=FG, width=W)
    d.line([(60, 64), (110, 64)], fill=FG, width=W)
    d.line([(92, 64), (92, 82)], fill=FG, width=W)
    d.line([(106, 64), (106, 78)], fill=FG, width=W)
    save_icon("key_vault", img)


def draw_bulk_mover():
    img, d = new_canvas()
    # Siirtonuolet oikealle ja vasemmalle
    d.line([(20, 44), (106, 44)], fill=FG, width=W)
    d.line([(84, 24), (106, 44), (84, 64)], fill=FG, width=W, joint="curve")
    d.line([(108, 84), (22, 84)], fill=FG, width=W)
    d.line([(44, 64), (22, 84), (44, 104)], fill=FG, width=W, joint="curve")
    save_icon("bulk_mover", img)


def draw_security_center():
    img, d = new_canvas()
    d.polygon(
        [(64, 16), (106, 32), (102, 74), (64, 112), (26, 74), (22, 32)],
        outline=FG,
        width=W,
    )
    d.line([(44, 64), (58, 78), (86, 48)], fill=FG, width=W, joint="curve")
    save_icon("security_center", img)


def draw_ai_hub():
    img, d = new_canvas()
    # 4-sakarainen AI-kipinä + pikkukipinä
    d.polygon(
        [(60, 16), (72, 52), (108, 64), (72, 76), (60, 112), (48, 76), (12, 64), (48, 52)],
        outline=FG,
        width=W,
    )
    d.line([(96, 18), (96, 36)], fill=FG, width=6)
    d.line([(87, 27), (105, 27)], fill=FG, width=6)
    save_icon("ai_hub", img)


def draw_settings():
    img, d = new_canvas()
    cx, cy = 64, 64
    d.ellipse((44, 44, 84, 84), outline=FG, width=W)
    for angle in range(0, 360, 45):
        rad = math.radians(angle)
        x1 = cx + math.cos(rad) * 32
        y1 = cy + math.sin(rad) * 32
        x2 = cx + math.cos(rad) * 46
        y2 = cy + math.sin(rad) * 46
        d.line([(x1, y1), (x2, y2)], fill=FG, width=10)
    save_icon("settings", img)


if __name__ == "__main__":
    for fn in [
        draw_dashboard, draw_projects, draw_workspace, draw_photo_album,
        draw_script_library, draw_assets, draw_duplicates, draw_cleanup_view,
        draw_protected_folders, draw_encrypted_vault, draw_vault_explorer,
        draw_key_vault, draw_bulk_mover, draw_security_center, draw_ai_hub,
        draw_settings,
    ]:
        fn()
    print(f"Valmis! 16 ikonia luotu kansioon: {OUT_DIR.resolve()}")