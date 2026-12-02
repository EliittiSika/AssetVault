from pathlib import Path
import customtkinter as ctk

from core.database import Database
from core.i18n import t
from core.scheduler import load_schedule_settings
from ui.thumbnail_loader import get_row_thumbnail

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

PHOTO_PAGE_SIZE = 50


class PhotoAlbumPage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self.all_photos: list[dict[str, int | str]] = []
        self.selected_photo: dict[str, int | str] | None = None
        self._preview_ctk_image = None
        self._row_thumb_refs: list[ctk.CTkImage] = []
        self.visible_limit = PHOTO_PAGE_SIZE
        self._ext_all_label = t("photo_album.ext_all")

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(1, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(20, 10))

        self.title_label = ctk.CTkLabel(
            header,
            text=t("photo_album.title"),
            font=("Segoe UI", 24, "bold"),
        )
        self.title_label.pack(side="left")

        self.count_label = ctk.CTkLabel(
            header,
            text=t("photo_album.count", count=0),
            font=("Segoe UI", 14),
        )
        self.count_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        refresh_btn = ctk.CTkButton(
            header,
            text=t("photo_album.refresh"),
            width=100,
            command=self.load_photos,
        )
        refresh_btn.pack(side="right")

        # Vasen paneeli: haku + päätesuodatin + kuvalista
        left_panel = ctk.CTkFrame(self)
        left_panel.grid(row=1, column=0, sticky="nsew", padx=(20, 10), pady=(0, 20))
        left_panel.grid_columnconfigure(0, weight=1)
        left_panel.grid_rowconfigure(2, weight=1)

        filter_bar = ctk.CTkFrame(left_panel, fg_color="transparent")
        filter_bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        filter_bar.grid_columnconfigure(0, weight=1)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filters(reset_page=True))
        search_entry = ctk.CTkEntry(
            filter_bar,
            placeholder_text=t("photo_album.search_placeholder"),
            textvariable=self.search_var,
        )
        search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.ext_var = ctk.StringVar(value=self._ext_all_label)
        self.ext_menu = ctk.CTkOptionMenu(
            filter_bar,
            values=[self._ext_all_label],
            variable=self.ext_var,
            width=110,
            command=lambda *_: self._apply_filters(reset_page=True),
        )
        self.ext_menu.grid(row=0, column=1)

        self.list_info_label = ctk.CTkLabel(
            left_panel,
            text="",
            anchor="w",
            font=("Segoe UI", 12),
        )
        self.list_info_label.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))

        self.list_frame = ctk.CTkScrollableFrame(left_panel)
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.list_frame.grid_columnconfigure(0, weight=1)

        # Oikea paneeli: esikatselu ja tiedot
        right_panel = ctk.CTkFrame(self)
        right_panel.grid(row=1, column=1, sticky="nsew", padx=(10, 20), pady=(0, 20))
        right_panel.grid_columnconfigure(0, weight=1)
        right_panel.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            right_panel,
            text=t("photo_album.preview_details"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 8))

        self.preview_box = ctk.CTkFrame(right_panel)
        self.preview_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=8)
        self.preview_box.grid_columnconfigure(0, weight=1)
        self.preview_box.grid_rowconfigure(0, weight=1)

        self.preview_label = ctk.CTkLabel(
            self.preview_box,
            text=t("photo_album.select_hint"),
            font=("Segoe UI", 13),
        )
        self.preview_label.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        self.meta_label = ctk.CTkLabel(
            right_panel,
            text="",
            justify="left",
            anchor="w",
            font=("Segoe UI", 12),
        )
        self.meta_label.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 14))

        self.load_photos()

    def load_photos(self) -> None:
        self.visible_limit = PHOTO_PAGE_SIZE
        raw_photos = self.db.get_files_by_category("image")
        cfg = load_schedule_settings()
        skip_ph = bool(cfg.get("skip_cloud_placeholders", True))

        if skip_ph:
            self.all_photos = [
                item for item in raw_photos if not bool(item.get("is_placeholder", False))
            ]
        else:
            self.all_photos = raw_photos

        self.count_label.configure(text=t("photo_album.count", count=len(self.all_photos)))

        extensions = sorted(
            {
                str(item.get("ext", "")).lower()
                for item in self.all_photos
                if str(item.get("ext", "")).strip()
            }
        )
        menu_values = [self._ext_all_label] + extensions
        self.ext_menu.configure(values=menu_values)
        if self.ext_var.get() not in menu_values:
            self.ext_var.set(self._ext_all_label)

        self._apply_filters(reset_page=True)

    def _apply_filters(self, reset_page: bool = False) -> None:
        if reset_page:
            self.visible_limit = PHOTO_PAGE_SIZE

        query = self.search_var.get().strip().lower()
        selected_ext = self.ext_var.get().lower()
        all_lower = self._ext_all_label.lower()

        filtered: list[dict[str, int | str]] = []
        for item in self.all_photos:
            name = str(item.get("name", "")).lower()
            path = str(item.get("path", "")).lower()
            ext = str(item.get("ext", "")).lower()

            if selected_ext != all_lower and ext != selected_ext:
                continue
            if query and query not in name and query not in path:
                continue
            filtered.append(item)

        shown_count = min(len(filtered), self.visible_limit)
        self.list_info_label.configure(
            text=t(
                "photo_album.list_info",
                shown=shown_count,
                matching=len(filtered),
                total=len(self.all_photos),
            )
        )
        self._render_list(filtered)

    def _show_more_photos(self) -> None:
        self.visible_limit += PHOTO_PAGE_SIZE
        self._apply_filters(reset_page=False)

    def _render_list(self, items: list[dict[str, int | str]]) -> None:
        for widget in self.list_frame.winfo_children():
            widget.destroy()
        self._row_thumb_refs.clear()

        if not items:
            empty_msg = (
                t("photo_album.empty_db")
                if not self.all_photos
                else t("photo_album.empty_filter")
            )
            ctk.CTkLabel(
                self.list_frame,
                text=empty_msg,
                font=("Segoe UI", 13),
            ).grid(row=0, column=0, padx=10, pady=20, sticky="w")
            return

        shown = items[: self.visible_limit]
        row_num = 0

        for item in shown:
            name = str(item.get("name", "unknown"))
            size_kb = int(item.get("size", 0) or 0) / 1024
            folder = str(item.get("folder_path", ""))

            row_frame = ctk.CTkFrame(self.list_frame)
            row_frame.grid(row=row_num, column=0, sticky="ew", pady=3)
            row_frame.grid_columnconfigure(1, weight=1)
            row_num += 1

            thumb = get_row_thumbnail(item, size=(42, 42), generate_if_missing=True)
            if thumb is not None:
                self._row_thumb_refs.append(thumb)
                thumb_lbl = ctk.CTkLabel(row_frame, image=thumb, text="", width=46, height=46)
                thumb_lbl.grid(row=0, column=0, padx=(8, 4), pady=4, sticky="w")
                thumb_lbl.bind("<Button-1>", lambda _e, photo=item: self._select_photo(photo))
            else:
                fb_lbl = ctk.CTkLabel(
                    row_frame,
                    text="IMG",
                    font=("Consolas", 10, "bold"),
                    width=46,
                    height=46,
                )
                fb_lbl.grid(row=0, column=0, padx=(8, 4), pady=4, sticky="w")
                fb_lbl.bind("<Button-1>", lambda _e, photo=item: self._select_photo(photo))

            btn_text = f"{name}   ({size_kb:.1f} KB)"
            btn = ctk.CTkButton(
                row_frame,
                text=btn_text,
                anchor="w",
                fg_color="transparent",
                hover_color=("gray75", "gray25"),
                command=lambda photo=item: self._select_photo(photo),
            )
            btn.grid(row=0, column=1, sticky="ew", padx=(4, 4), pady=4)

            folder_lbl = ctk.CTkLabel(
                row_frame,
                text=folder,
                font=("Segoe UI", 11),
                anchor="e",
            )
            folder_lbl.grid(row=0, column=2, padx=(4, 10), pady=4)

        if len(items) > len(shown):
            remaining = len(items) - len(shown)
            more_btn = ctk.CTkButton(
                self.list_frame,
                text=t(
                    "photo_album.show_more",
                    next_count=min(PHOTO_PAGE_SIZE, remaining),
                    remaining=remaining,
                ),
                command=self._show_more_photos,
            )
            more_btn.grid(row=row_num, column=0, columnspan=2, pady=10)

    def _select_photo(self, photo: dict[str, int | str]) -> None:
        self.selected_photo = photo
        photo_path = Path(str(photo.get("path", "")))
        size_bytes = int(photo.get("size", 0) or 0)
        size_kb = size_bytes / 1024

        details = t(
            "photo_album.meta_details",
            name=photo.get("name", ""),
            ext=photo.get("ext", ""),
            size_kb=f"{size_kb:.1f}",
            size_bytes=f"{size_bytes:,}",
            folder=photo.get("folder_path", ""),
            path=photo.get("path", ""),
        )
        self.meta_label.configure(text=details)

        self._preview_ctk_image = None
        if not photo_path.exists():
            self.preview_label.configure(
                image=None,
                text=t("photo_album.file_not_found"),
            )
            return

        if not PIL_AVAILABLE:
            self.preview_label.configure(
                image=None,
                text=t("photo_album.pil_missing"),
            )
            return

        try:
            with Image.open(photo_path) as img:
                img.load()
                img_copy = img.copy()
                img_copy.thumbnail((420, 320))
                w, h = img_copy.size
                if w < 1 or h < 1:
                    self.preview_label.configure(
                        image=None,
                        text=t("photo_album.invalid_dims"),
                    )
                    return
                self._preview_ctk_image = ctk.CTkImage(
                    light_image=img_copy,
                    dark_image=img_copy,
                    size=(w, h),
                )
            self.preview_label.configure(image=self._preview_ctk_image, text="")
        except Exception as exc:
            self.preview_label.configure(
                image=None,
                text=t("photo_album.preview_error", exc=exc),
            )