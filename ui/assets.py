from pathlib import Path
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image

from core.database import Database
from core.i18n import t
from ui.thumbnail_loader import get_row_thumbnail

MAX_DISPLAY_ROWS = 150
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp"}
TEXT_EXTS = {".txt", ".csv"}
CATEGORY_KEYS = ["all", "image", "script", "text", "database", "other"]


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def _read_fallback_text(file_path: str, limit: int = 4000) -> str:
    p = Path(file_path)
    if not p.exists() or not p.is_file():
        return ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            raw = p.read_text(encoding=enc, errors="strict")
            return " ".join(raw.split())[:limit]
        except UnicodeDecodeError:
            continue
        except OSError:
            return ""
    return ""


class AssetsPage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self._items: list[dict] = []
        self._current_ctk_image: ctk.CTkImage | None = None
        self._row_thumb_refs: list[ctk.CTkImage] = []

        self._cat_label_to_key = {t(f"assets.cat_{k}"): k for k in CATEGORY_KEYS}
        cat_labels = list(self._cat_label_to_key.keys())

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=t("assets.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.count_label = ctk.CTkLabel(
            header,
            text=t("assets.indexed_files", count=0),
            font=("Segoe UI", 13),
        )
        self.count_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        # Suodatin- ja hakupalkki
        controls = ctk.CTkFrame(self)
        controls.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        controls.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(controls, text=t("assets.category"), font=("Segoe UI", 12, "bold")).grid(
            row=0, column=0, padx=(12, 6), pady=8
        )

        self.category_var = ctk.StringVar(value=cat_labels[0])
        self.category_menu = ctk.CTkOptionMenu(
            controls,
            values=cat_labels,
            variable=self.category_var,
            width=130,
            command=lambda *_: self.refresh_assets(),
        )
        self.category_menu.grid(row=0, column=1, pady=8)

        ctk.CTkLabel(controls, text=t("assets.search"), font=("Segoe UI", 12, "bold")).grid(
            row=0, column=2, padx=(14, 6), pady=8
        )

        self.search_var = ctk.StringVar()
        search_entry = ctk.CTkEntry(
            controls,
            textvariable=self.search_var,
            placeholder_text=t("assets.search_placeholder"),
        )
        search_entry.grid(row=0, column=3, sticky="ew", padx=(0, 8), pady=8)
        search_entry.bind("<Return>", lambda *_: self.refresh_assets())

        ctk.CTkButton(
            controls,
            text=t("assets.filter"),
            width=90,
            command=self.refresh_assets,
        ).grid(row=0, column=4, padx=(0, 12), pady=8)

        # Pääalue: lista ylhäällä, esikatselu alhaalla
        main_pane = ctk.CTkFrame(self, fg_color="transparent")
        main_pane.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 20))
        main_pane.grid_columnconfigure(0, weight=1)
        main_pane.grid_rowconfigure(0, weight=2)
        main_pane.grid_rowconfigure(1, weight=2)

        self.scroll_frame = ctk.CTkScrollableFrame(main_pane)
        self.scroll_frame.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        self.scroll_frame.grid_columnconfigure(0, weight=1)

        preview_box = ctk.CTkFrame(main_pane)
        preview_box.grid(row=1, column=0, sticky="nsew")
        preview_box.grid_columnconfigure(0, weight=1)
        preview_box.grid_rowconfigure(1, weight=1)

        self.preview_title = ctk.CTkLabel(
            preview_box,
            text=t("assets.preview_hint"),
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        )
        self.preview_title.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 4))

        self.preview_body = ctk.CTkFrame(preview_box, fg_color="transparent")
        self.preview_body.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 10))
        self.preview_body.grid_columnconfigure(0, weight=1)
        self.preview_body.grid_rowconfigure(0, weight=1)

        self.preview_text = ctk.CTkTextbox(
            self.preview_body,
            height=150,
            font=("Consolas", 11),
        )
        self.preview_text.grid(row=0, column=0, sticky="nsew")
        self.preview_text.configure(state="disabled")

        self.preview_image_label = ctk.CTkLabel(
            self.preview_body,
            text="",
            anchor="center",
        )

        self.refresh_assets()

    def _show_text_preview(self, title: str, content: str) -> None:
        self._current_ctk_image = None
        self.preview_image_label.grid_forget()
        self.preview_image_label.configure(image=None, text="")

        self.preview_text.grid(row=0, column=0, sticky="nsew")
        self.preview_title.configure(text=title)
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", content)
        self.preview_text.configure(state="disabled")

    def _show_image_preview(self, item: dict) -> None:
        path_str = str(item.get("path", ""))
        name = str(item.get("name", ""))
        p = Path(path_str)

        if not p.exists() or not p.is_file():
            self._show_text_preview(
                t("assets.img_not_found_title", path=path_str),
                t("assets.file_not_found"),
            )
            return

        try:
            with Image.open(p) as img:
                orig_w, orig_h = img.size
                converted = img.convert("RGBA")
                max_w, max_h = 460, 180
                scale = min(max_w / max(orig_w, 1), max_h / max(orig_h, 1), 1.0)
                new_w = max(1, int(orig_w * scale))
                new_h = max(1, int(orig_h * scale))
                resized = converted.resize((new_w, new_h), Image.Resampling.LANCZOS)

                self._current_ctk_image = ctk.CTkImage(
                    light_image=resized,
                    dark_image=resized,
                    size=(new_w, new_h),
                )
        except Exception as exc:
            self._show_text_preview(
                t("assets.img_preview_err_title", name=name),
                t("assets.img_preview_err_msg", exc=exc),
            )
            return

        self.preview_text.grid_forget()
        self.preview_image_label.grid(row=0, column=0, sticky="nsew")
        self.preview_title.configure(
            text=t("assets.img_preview_title", name=name, w=orig_w, h=orig_h, path=path_str)
        )
        self.preview_image_label.configure(image=self._current_ctk_image, text="")

    def _preview_item(self, item: dict) -> None:
        cat = str(item.get("category", "other")).lower()
        ext = str(item.get("ext", "")).lower()
        path_str = str(item.get("path", ""))
        name = str(item.get("name", ""))
        content_str = str(item.get("content_text", "") or "")

        if cat == "image" or ext in IMAGE_EXTS:
            self._show_image_preview(item)
            return

        if not content_str and (cat == "text" or ext in TEXT_EXTS):
            content_str = _read_fallback_text(path_str)

        if content_str:
            self._show_text_preview(
                t("assets.indexed_content_title", path=path_str),
                content_str,
            )
        else:
            size_str = _format_size(int(item.get("size", 0) or 0))
            self._show_text_preview(
                t("assets.file_info_title", name=name),
                t(
                    "assets.file_info_body",
                    category=cat,
                    ext=ext or t("assets.none"),
                    size=size_str,
                    path=path_str,
                ),
            )

    def refresh_assets(self) -> None:
        category = self._cat_label_to_key.get(self.category_var.get(), "all")
        query = self.search_var.get()

        try:
            if query.strip() and hasattr(self.db, "search_fts"):
                self._items = self.db.search_fts(query=query, category=category, limit=500)
            elif hasattr(self.db, "search_files"):
                self._items = self.db.search_files(query=query, category=category)
            else:
                rows = self.db.get_all_files(category=category)
                q = query.strip().lower()
                if q:
                    self._items = [
                        r
                        for r in rows
                        if q in str(r.get("name", "")).lower()
                        or q in str(r.get("path", "")).lower()
                        or q in str(r.get("content_text", "")).lower()
                    ]
                else:
                    self._items = rows
        except Exception as exc:
            messagebox.showerror(t("assets.db_error_title"), str(exc))
            self._items = []

        self.count_label.configure(text=t("assets.matching_files", count=len(self._items)))
        self._render_list()

    def _render_list(self) -> None:
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()
        self._row_thumb_refs.clear()

        if not self._items:
            ctk.CTkLabel(
                self.scroll_frame,
                text=t("assets.empty_filter"),
                font=("Segoe UI", 13),
            ).grid(row=0, column=0, padx=12, pady=16, sticky="w")
            self._show_text_preview(t("assets.preview"), "")
            return

        shown = self._items[:MAX_DISPLAY_ROWS]
        for idx, item in enumerate(shown):
            row_frame = ctk.CTkFrame(self.scroll_frame)
            row_frame.grid(row=idx, column=0, sticky="ew", pady=3)
            row_frame.grid_columnconfigure(1, weight=1)

            cat = str(item.get("category", "other"))
            ext = str(item.get("ext", ""))
            size_str = _format_size(int(item.get("size", 0) or 0))
            name = str(item.get("name", ""))
            path_str = str(item.get("path", ""))

            thumb = get_row_thumbnail(item, size=(42, 42), generate_if_missing=True)
            if thumb is not None:
                self._row_thumb_refs.append(thumb)
                thumb_lbl = ctk.CTkLabel(row_frame, image=thumb, text="", width=46, height=46)
                thumb_lbl.grid(row=0, column=0, padx=(8, 4), pady=4, sticky="w")
                thumb_lbl.bind("<Button-1>", lambda _e, it=item: self._preview_item(it))
            else:
                badge_lbl = ctk.CTkLabel(
                    row_frame,
                    text=cat[:3].upper(),
                    font=("Consolas", 10, "bold"),
                    width=46,
                    height=46,
                )
                badge_lbl.grid(row=0, column=0, padx=(8, 4), pady=4, sticky="w")
                badge_lbl.bind("<Button-1>", lambda _e, it=item: self._preview_item(it))

            info = f"[{cat} {ext}]  {name}  ({size_str})  —  {path_str}"
            lbl = ctk.CTkLabel(
                row_frame,
                text=info,
                font=("Consolas", 11),
                anchor="w",
            )
            lbl.grid(row=0, column=1, sticky="ew", padx=(6, 10), pady=6)
            lbl.bind("<Button-1>", lambda _e, it=item: self._preview_item(it))
            row_frame.bind("<Button-1>", lambda _e, it=item: self._preview_item(it))

            ctk.CTkButton(
                row_frame,
                text=t("assets.preview"),
                width=90,
                height=24,
                command=lambda it=item: self._preview_item(it),
            ).grid(row=0, column=2, padx=(6, 10), pady=4)