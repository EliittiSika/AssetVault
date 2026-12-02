from pathlib import Path
import customtkinter as ctk

from core.database import Database
from core.i18n import t

MAX_PREVIEW_CHARS = 100_000
MAX_PREVIEW_LINES = 1_500
PAGE_SIZE = 150


class ScriptLibraryPage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self.all_scripts: list[dict[str, int | str]] = []
        self.filtered_scripts: list[dict[str, int | str]] = []
        self.visible_limit = PAGE_SIZE
        self.selected_script: dict[str, int | str] | None = None
        self._ext_all_label = t("script_library.ext_all")

        self.grid_columnconfigure(0, weight=2)
        self.grid_columnconfigure(1, weight=3)
        self.grid_rowconfigure(1, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(20, 10))

        self.title_label = ctk.CTkLabel(
            header,
            text=t("script_library.title"),
            font=("Segoe UI", 24, "bold"),
        )
        self.title_label.pack(side="left")

        self.count_label = ctk.CTkLabel(
            header,
            text=t("script_library.count", count=0),
            font=("Segoe UI", 14),
        )
        self.count_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        refresh_btn = ctk.CTkButton(
            header,
            text=t("script_library.refresh"),
            width=100,
            command=self.load_scripts,
        )
        refresh_btn.pack(side="right")

        # Vasen paneeli: haku + päätesuodatin + skriptilista
        left_panel = ctk.CTkFrame(self)
        left_panel.grid(row=1, column=0, sticky="nsew", padx=(20, 10), pady=(0, 20))
        left_panel.grid_columnconfigure(0, weight=1)
        left_panel.grid_rowconfigure(2, weight=1)

        filter_bar = ctk.CTkFrame(left_panel, fg_color="transparent")
        filter_bar.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        filter_bar.grid_columnconfigure(0, weight=1)

        self.search_entry = ctk.CTkEntry(
            filter_bar,
            placeholder_text=t("script_library.search_placeholder"),
        )
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.search_entry.bind("<Return>", lambda _e: self._apply_filters())

        search_btn = ctk.CTkButton(
            filter_bar,
            text=t("script_library.filter"),
            width=75,
            command=self._apply_filters,
        )
        search_btn.grid(row=0, column=1, padx=(0, 8))

        self.ext_var = ctk.StringVar(value=self._ext_all_label)
        self.ext_menu = ctk.CTkOptionMenu(
            filter_bar,
            values=[self._ext_all_label],
            variable=self.ext_var,
            width=100,
            command=lambda *_: self._apply_filters(),
        )
        self.ext_menu.grid(row=0, column=2)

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

        # Oikea paneeli: koodiesikatselu ja metatiedot
        right_panel = ctk.CTkFrame(self)
        right_panel.grid(row=1, column=1, sticky="nsew", padx=(10, 20), pady=(0, 20))
        right_panel.grid_columnconfigure(0, weight=1)
        right_panel.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            right_panel,
            text=t("script_library.preview_details"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 8))

        self.code_box = ctk.CTkTextbox(
            right_panel,
            font=("Consolas", 12),
            wrap="none",
        )
        self.code_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=8)
        self.code_box.insert("1.0", t("script_library.select_hint"))
        self.code_box.configure(state="disabled")

        self.meta_label = ctk.CTkLabel(
            right_panel,
            text="",
            justify="left",
            anchor="w",
            font=("Segoe UI", 12),
        )
        self.meta_label.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 14))

        self.load_scripts()

    def load_scripts(self) -> None:
        self.all_scripts = self.db.get_files_by_category("script")
        self.count_label.configure(text=t("script_library.count", count=len(self.all_scripts)))

        extensions = sorted(
            {
                str(item.get("ext", "")).lower()
                for item in self.all_scripts
                if str(item.get("ext", "")).strip()
            }
        )
        menu_values = [self._ext_all_label] + extensions
        self.ext_menu.configure(values=menu_values)
        if self.ext_var.get() not in menu_values:
            self.ext_var.set(self._ext_all_label)

        self._apply_filters()

    def _apply_filters(self) -> None:
        query = self.search_entry.get().strip().lower()
        selected_ext = self.ext_var.get().lower()
        all_lower = self._ext_all_label.lower()
        self.visible_limit = PAGE_SIZE

        filtered: list[dict[str, int | str]] = []
        for item in self.all_scripts:
            name = str(item.get("name", "")).lower()
            path = str(item.get("path", "")).lower()
            ext = str(item.get("ext", "")).lower()

            if selected_ext != all_lower and ext != selected_ext:
                continue
            if query and query not in name and query not in path:
                continue
            filtered.append(item)

        self.filtered_scripts = filtered
        self._render_list()

    def _show_more(self) -> None:
        self.visible_limit += PAGE_SIZE
        self._render_list()

    def _render_list(self) -> None:
        for widget in self.list_frame.winfo_children():
            widget.destroy()

        total_matched = len(self.filtered_scripts)
        shown_items = self.filtered_scripts[: self.visible_limit]

        self.list_info_label.configure(
            text=t(
                "script_library.list_info",
                shown=len(shown_items),
                matching=total_matched,
                total=len(self.all_scripts),
            )
        )

        if not shown_items:
            empty_msg = (
                t("script_library.empty_db")
                if not self.all_scripts
                else t("script_library.empty_filter")
            )
            ctk.CTkLabel(
                self.list_frame,
                text=empty_msg,
                font=("Segoe UI", 13),
            ).grid(row=0, column=0, padx=10, pady=20, sticky="w")
            return

        for idx, item in enumerate(shown_items):
            name = str(item.get("name", "unknown"))
            size_kb = int(item.get("size", 0)) / 1024
            folder = str(item.get("folder_path", ""))

            row_frame = ctk.CTkFrame(self.list_frame)
            row_frame.grid(row=idx, column=0, sticky="ew", pady=2)
            row_frame.grid_columnconfigure(0, weight=1)

            btn = ctk.CTkButton(
                row_frame,
                text=f"{name}   ({size_kb:.1f} KB)",
                anchor="w",
                fg_color="transparent",
                hover_color=("gray75", "gray25"),
                command=lambda script=item: self._select_script(script),
            )
            btn.grid(row=0, column=0, sticky="ew", padx=(6, 4), pady=2)

            folder_lbl = ctk.CTkLabel(
                row_frame,
                text=folder,
                font=("Segoe UI", 11),
                anchor="e",
            )
            folder_lbl.grid(row=0, column=1, padx=(4, 10), pady=2)

        if len(shown_items) < total_matched:
            more_btn = ctk.CTkButton(
                self.list_frame,
                text=t(
                    "script_library.show_more",
                    next_count=min(PAGE_SIZE, total_matched - len(shown_items)),
                ),
                command=self._show_more,
            )
            more_btn.grid(row=len(shown_items), column=0, pady=10)

    def _set_preview_text(self, text: str) -> None:
        self.code_box.configure(state="normal")
        self.code_box.delete("1.0", "end")
        self.code_box.insert("1.0", text)
        self.code_box.configure(state="disabled")

    def _read_script_preview(self, script_path: Path) -> str:
        if not script_path.exists():
            return t("script_library.file_not_found")

        try:
            raw_bytes = script_path.read_bytes()
        except (PermissionError, OSError) as exc:
            return t("script_library.read_error", exc=exc)

        if b"\x00" in raw_bytes[:4096]:
            return t("script_library.binary_skipped")

        text = raw_bytes.decode("utf-8", errors="replace")
        lines = text.splitlines()
        truncated = False

        if len(lines) > MAX_PREVIEW_LINES:
            lines = lines[:MAX_PREVIEW_LINES]
            truncated = True

        preview = "\n".join(lines)
        if len(preview) > MAX_PREVIEW_CHARS:
            preview = preview[:MAX_PREVIEW_CHARS]
            truncated = True

        if truncated:
            preview += t("script_library.truncated")

        return preview

    def _select_script(self, script: dict[str, int | str]) -> None:
        self.selected_script = script
        script_path = Path(str(script.get("path", "")))
        size_bytes = int(script.get("size", 0))
        size_kb = size_bytes / 1024

        details = t(
            "script_library.meta_details",
            name=script.get("name", ""),
            ext=script.get("ext", ""),
            size_kb=f"{size_kb:.1f}",
            size_bytes=f"{size_bytes:,}",
            folder=script.get("folder_path", ""),
            path=script.get("path", ""),
        )
        self.meta_label.configure(text=details)
        self._set_preview_text(self._read_script_preview(script_path))