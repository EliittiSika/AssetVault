import os
from pathlib import Path
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk

from core.database import Database
from core.derivatives import find_project_derivatives
from core.duplicates import delete_duplicate_files
from core.i18n import t

MAX_RENDER_ROWS = 150


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def _match_files_for_project(folder_path: str, all_files: list[dict]) -> list[dict]:
    if not folder_path:
        return []
    root_norm = os.path.normcase(os.path.normpath(folder_path))
    prefix = root_norm if root_norm.endswith(os.sep) else root_norm + os.sep
    matched: list[dict] = []
    for item in all_files:
        raw_path = str(item.get("path", ""))
        if not raw_path:
            continue
        p_norm = os.path.normcase(os.path.normpath(raw_path))
        if p_norm == root_norm or p_norm.startswith(prefix):
            matched.append(item)
    return matched


class ProjectsPage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self.selected_project: dict[str, str] | None = None
        self.show_derivatives_only = ctk.BooleanVar(value=True)

        self._row_vars: dict[str, ctk.BooleanVar] = {}
        self._select_all_syncing = False
        self.select_all_top_var = ctk.BooleanVar(value=False)
        self.select_all_bottom_var = ctk.BooleanVar(value=False)

        self._project_cache: dict[str, dict] = {}
        self._load_token = 0

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=t("projects.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.count_label = ctk.CTkLabel(
            header,
            text=t("projects.loading"),
            font=("Segoe UI", 13),
        )
        self.count_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        ctk.CTkButton(
            header,
            text=t("projects.add_project"),
            width=140,
            command=self._add_project_dialog,
        ).pack(side="right")

        # Projektikortit (yläosa)
        self.projects_scroll = ctk.CTkScrollableFrame(self, height=200)
        self.projects_scroll.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        self.projects_scroll.grid_columnconfigure(0, weight=1)

        # Valitun projektin tarkastelu & johdannaiset (alaosa)
        detail_box = ctk.CTkFrame(self)
        detail_box.grid(row=2, column=0, sticky="nsew", padx=20, pady=(0, 20))
        detail_box.grid_columnconfigure(0, weight=1)
        detail_box.grid_rowconfigure(1, weight=1)

        # Oikea yläkulma: otsikko + Derivatives Only + Select All + Clean Selected
        detail_top = ctk.CTkFrame(detail_box, fg_color="transparent")
        detail_top.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))
        detail_top.grid_columnconfigure(0, weight=1)

        self.detail_title = ctk.CTkLabel(
            detail_top,
            text=t("projects.select_hint"),
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        )
        self.detail_title.grid(row=0, column=0, sticky="ew")

        ctk.CTkCheckBox(
            detail_top,
            text=t("projects.derivatives_only"),
            variable=self.show_derivatives_only,
            command=self._render_project_details,
        ).grid(row=0, column=1, padx=(8, 10))

        self.select_all_top_chk = ctk.CTkCheckBox(
            detail_top,
            text=t("projects.select_all"),
            variable=self.select_all_top_var,
            command=lambda: self._on_select_all_toggled(self.select_all_top_var.get()),
        )
        self.select_all_top_chk.grid(row=0, column=2, padx=(4, 10))

        self.clean_selected_top_btn = ctk.CTkButton(
            detail_top,
            text=t("projects.clean_selected", count=0),
            width=140,
            height=26,
            fg_color="#8B2635",
            hover_color="#A83244",
            state="disabled",
            command=self._delete_selected_files,
        )
        self.clean_selected_top_btn.grid(row=0, column=3)

        # Tarkastelulista
        self.detail_scroll = ctk.CTkScrollableFrame(detail_box)
        self.detail_scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 6))
        self.detail_scroll.grid_columnconfigure(0, weight=1)

        # Oikea alakulma: valintojen tila + Select All + Clean Selected
        detail_bottom = ctk.CTkFrame(detail_box, fg_color="transparent")
        detail_bottom.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 10))
        detail_bottom.grid_columnconfigure(0, weight=1)

        self.selection_status_label = ctk.CTkLabel(
            detail_bottom,
            text=t("projects.zero_selected"),
            font=("Segoe UI", 12),
            anchor="w",
        )
        self.selection_status_label.grid(row=0, column=0, sticky="ew")

        self.select_all_bottom_chk = ctk.CTkCheckBox(
            detail_bottom,
            text=t("projects.select_all"),
            variable=self.select_all_bottom_var,
            command=lambda: self._on_select_all_toggled(self.select_all_bottom_var.get()),
        )
        self.select_all_bottom_chk.grid(row=0, column=1, padx=(8, 10))

        self.clean_selected_bottom_btn = ctk.CTkButton(
            detail_bottom,
            text=t("projects.clean_selected", count=0),
            width=140,
            height=26,
            fg_color="#8B2635",
            hover_color="#A83244",
            state="disabled",
            command=self._delete_selected_files,
        )
        self.clean_selected_bottom_btn.grid(row=0, column=2)

        self.refresh_projects()

    def _on_select_all_toggled(self, checked: bool) -> None:
        if self._select_all_syncing:
            return
        self._select_all_syncing = True
        try:
            self.select_all_top_var.set(bool(checked))
            self.select_all_bottom_var.set(bool(checked))
            for var in self._row_vars.values():
                var.set(bool(checked))
        finally:
            self._select_all_syncing = False
        self._update_selection_controls()

    def _on_row_checkbox_changed(self) -> None:
        if self._select_all_syncing:
            return
        total = len(self._row_vars)
        checked_count = sum(1 for v in self._row_vars.values() if v.get())
        all_checked = total > 0 and checked_count == total

        self._select_all_syncing = True
        try:
            self.select_all_top_var.set(all_checked)
            self.select_all_bottom_var.set(all_checked)
        finally:
            self._select_all_syncing = False
        self._update_selection_controls()

    def _get_selected_paths(self) -> list[str]:
        return [path for path, var in self._row_vars.items() if var.get()]

    def _update_selection_controls(self) -> None:
        selected = self._get_selected_paths()
        count = len(selected)
        total = len(self._row_vars)

        self.selection_status_label.configure(
            text=t("projects.selected_status", count=count, total=total)
        )
        btn_text = t("projects.clean_selected", count=count)
        btn_state = "normal" if count > 0 else "disabled"

        self.clean_selected_top_btn.configure(text=btn_text, state=btn_state)
        self.clean_selected_bottom_btn.configure(text=btn_text, state=btn_state)

        has_items = total > 0
        chk_state = "normal" if has_items else "disabled"
        self.select_all_top_chk.configure(state=chk_state)
        self.select_all_bottom_chk.configure(state=chk_state)

    def _add_project_dialog(self) -> None:
        selected = filedialog.askdirectory(title=t("projects.dialog_select_folder"))
        if not selected:
            return

        win = ctk.CTkToplevel(self)
        win.title(t("projects.dialog_add_title"))
        win.geometry("460x210")
        win.after(50, lambda: win.lift())
        win.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            win,
            text=t("projects.dialog_folder", path=selected),
            font=("Consolas", 11),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))

        name_var = ctk.StringVar(value=Path(selected).name)
        ctk.CTkEntry(
            win,
            textvariable=name_var,
            placeholder_text=t("projects.placeholder_name"),
        ).grid(row=1, column=0, sticky="ew", padx=16, pady=6)

        desc_var = ctk.StringVar()
        ctk.CTkEntry(
            win,
            textvariable=desc_var,
            placeholder_text=t("projects.placeholder_desc"),
        ).grid(row=2, column=0, sticky="ew", padx=16, pady=6)

        def save_and_close() -> None:
            entry = self.db.add_project(
                folder_path=selected,
                name=name_var.get(),
                description=desc_var.get(),
            )
            self.selected_project = entry
            win.destroy()
            self.refresh_projects()

        ctk.CTkButton(
            win,
            text=t("projects.save_project"),
            command=save_and_close,
        ).grid(row=3, column=0, pady=(10, 14))

    def _remove_project(self, folder_path: str) -> None:
        if not messagebox.askyesno(
            t("projects.confirm_remove_title"),
            t("projects.confirm_remove_msg", path=folder_path),
        ):
            return
        self.db.remove_project(folder_path)
        if self.selected_project and self.selected_project.get("path") == folder_path:
            self.selected_project = None
        self.refresh_projects()

    def _select_project(self, project: dict[str, str]) -> None:
        self.selected_project = project
        self._render_project_details()

    def refresh_projects(self) -> None:
        self._load_token += 1
        token = self._load_token

        for w in self.projects_scroll.winfo_children():
            w.destroy()
        ctk.CTkLabel(
            self.projects_scroll,
            text=t("projects.loading_projects"),
            font=("Segoe UI", 12),
        ).grid(row=0, column=0, padx=10, pady=16, sticky="w")
        self.count_label.configure(text=t("projects.loading"))

        threading.Thread(
            target=self._load_projects_worker,
            args=(token,),
            daemon=True,
        ).start()

    def _load_projects_worker(self, token: int) -> None:
        projects = self.db.load_projects()
        all_files = self.db.get_all_files() if projects else []

        cache: dict[str, dict] = {}
        for proj in projects:
            path_str = proj.get("path", "")
            proj_files = _match_files_for_project(path_str, all_files)
            derivs = find_project_derivatives(proj_files)
            cache[path_str] = {
                "files": proj_files,
                "derivs": derivs,
                "img_count": sum(1 for f in proj_files if f.get("category") == "image"),
                "scr_count": sum(1 for f in proj_files if f.get("category") == "script"),
                "txt_count": sum(1 for f in proj_files if f.get("category") == "text"),
            }

        if self.winfo_exists():
            try:
                self.after(0, lambda: self._apply_loaded_projects(token, projects, cache))
            except Exception:
                pass

    def _apply_loaded_projects(
        self,
        token: int,
        projects: list[dict],
        cache: dict[str, dict],
    ) -> None:
        if token != self._load_token or not self.winfo_exists():
            return

        self._project_cache = cache

        for w in self.projects_scroll.winfo_children():
            w.destroy()

        self.count_label.configure(text=t("projects.count", count=len(projects)))

        if not projects:
            ctk.CTkLabel(
                self.projects_scroll,
                text=t("projects.empty"),
                font=("Segoe UI", 12),
            ).grid(row=0, column=0, padx=10, pady=16, sticky="w")
            self.selected_project = None
            self._render_project_details()
            return

        if self.selected_project is None or not any(
            p.get("path") == self.selected_project.get("path") for p in projects
        ):
            self.selected_project = projects[0]

        for idx, proj in enumerate(projects):
            path_str = proj.get("path", "")
            name = proj.get("name", Path(path_str).name)
            desc = proj.get("description", "")

            info = self._project_cache.get(path_str, {})
            proj_files = info.get("files", [])
            derivs = info.get("derivs", [])
            img_count = info.get("img_count", 0)
            scr_count = info.get("scr_count", 0)
            txt_count = info.get("txt_count", 0)

            card = ctk.CTkFrame(self.projects_scroll)
            card.grid(row=idx, column=0, sticky="ew", pady=4)
            card.grid_columnconfigure(0, weight=1)

            title_line = f"📁 {name}" + (f"  —  {desc}" if desc else "")
            ctk.CTkLabel(
                card,
                text=title_line,
                font=("Segoe UI", 13, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 2))

            stats_line = t(
                "projects.stats_line",
                path=path_str,
                files=len(proj_files),
                images=img_count,
                scripts=scr_count,
                texts=txt_count,
                derivs=len(derivs),
            )
            ctk.CTkLabel(
                card,
                text=stats_line,
                font=("Consolas", 11),
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))

            btn_box = ctk.CTkFrame(card, fg_color="transparent")
            btn_box.grid(row=0, column=1, rowspan=2, padx=(6, 10), pady=6)

            ctk.CTkButton(
                btn_box,
                text=t("projects.inspect"),
                width=90,
                height=26,
                command=lambda p=proj: self._select_project(p),
            ).pack(side="left", padx=(0, 6))

            ctk.CTkButton(
                btn_box,
                text=t("projects.remove"),
                width=80,
                height=26,
                fg_color="#8B2635",
                hover_color="#A83244",
                command=lambda p_path=path_str: self._remove_project(p_path),
            ).pack(side="left")

        self._render_project_details()

    def _delete_derivative_file(self, file_path: str) -> None:
        if not messagebox.askyesno(
            t("projects.confirm_del_deriv_title"),
            t("projects.confirm_del_deriv_msg", path=file_path),
        ):
            return
        res = delete_duplicate_files([file_path], use_recycle_bin=True)
        if res["deleted"]:
            self.db.delete_files_by_paths(res["deleted"])
        if res["skipped_protected"]:
            messagebox.showinfo(t("projects.protected_title"), t("projects.protected_msg"))
        if res["errors"]:
            messagebox.showerror(
                t("projects.error_title"),
                "\n".join(e["error"] for e in res["errors"]),
            )
        self.refresh_projects()

    def _delete_selected_files(self) -> None:
        selected = self._get_selected_paths()
        if not selected:
            return
        if not messagebox.askyesno(
            t("projects.confirm_clean_title"),
            t("projects.confirm_clean_msg", count=len(selected)),
        ):
            return

        res = delete_duplicate_files(selected, use_recycle_bin=True)
        if res["deleted"]:
            self.db.delete_files_by_paths(res["deleted"])

        lines = [t("projects.cleanup_cleaned", count=len(res["deleted"]))]
        if res["skipped_protected"]:
            lines.append(t("projects.cleanup_skipped", count=len(res["skipped_protected"])))
        if res["errors"]:
            lines.append(t("projects.cleanup_errors", count=len(res["errors"])))

        messagebox.showinfo(t("projects.cleanup_result_title"), "\n".join(lines))
        self.refresh_projects()

    def _render_project_details(self) -> None:
        for w in self.detail_scroll.winfo_children():
            w.destroy()
        self._row_vars.clear()

        self._select_all_syncing = True
        try:
            self.select_all_top_var.set(False)
            self.select_all_bottom_var.set(False)
        finally:
            self._select_all_syncing = False

        if not self.selected_project:
            self.detail_title.configure(text=t("projects.select_hint"))
            self._update_selection_controls()
            return

        path_str = self.selected_project.get("path", "")
        name = self.selected_project.get("name", Path(path_str).name)
        info = self._project_cache.get(path_str, {})
        proj_files = info.get("files", [])
        derivs = info.get("derivs", [])

        if self.show_derivatives_only.get():
            shown_derivs = derivs[:MAX_RENDER_ROWS]
            extra_note = (
                t("projects.showing_first", limit=MAX_RENDER_ROWS)
                if len(derivs) > MAX_RENDER_ROWS
                else ""
            )
            self.detail_title.configure(
                text=t(
                    "projects.derived_header",
                    name=name,
                    count=len(derivs),
                    extra=extra_note,
                    total=len(proj_files),
                )
            )
            if not derivs:
                ctk.CTkLabel(
                    self.detail_scroll,
                    text=t("projects.no_derived"),
                    font=("Segoe UI", 12),
                ).grid(row=0, column=0, padx=8, pady=12, sticky="w")
                self._update_selection_controls()
                return

            for idx, d in enumerate(shown_derivs):
                row = ctk.CTkFrame(self.detail_scroll)
                row.grid(row=idx, column=0, sticky="ew", pady=3)
                row.grid_columnconfigure(1, weight=1)

                var = ctk.BooleanVar(value=False)
                self._row_vars[d["path"]] = var

                ctk.CTkCheckBox(
                    row,
                    text="",
                    width=24,
                    variable=var,
                    command=self._on_row_checkbox_changed,
                ).grid(row=0, column=0, padx=(8, 2), pady=6)

                parent_info = (
                    t("projects.derived_base", base=Path(d["parent_path"]).name)
                    if d.get("parent_path")
                    else ""
                )
                text = (
                    f"{t('projects.tag_derived')} {d['name']} ({_format_size(d['size'])})  •  "
                    f"{d['reasons']}{parent_info}\n    {d['path']}"
                )
                ctk.CTkLabel(
                    row,
                    text=text,
                    font=("Consolas", 11),
                    justify="left",
                    anchor="w",
                ).grid(row=0, column=1, sticky="ew", padx=6, pady=6)

                ctk.CTkButton(
                    row,
                    text=t("projects.clean"),
                    width=75,
                    height=24,
                    fg_color="#8B2635",
                    hover_color="#A83244",
                    command=lambda fp=d["path"]: self._delete_derivative_file(fp),
                ).grid(row=0, column=2, padx=(6, 10), pady=6)
        else:
            shown_files = proj_files[:MAX_RENDER_ROWS]
            extra_note = (
                t("projects.showing_first", limit=MAX_RENDER_ROWS)
                if len(proj_files) > MAX_RENDER_ROWS
                else ""
            )
            self.detail_title.configure(
                text=t(
                    "projects.all_files_header",
                    name=name,
                    count=len(proj_files),
                    extra=extra_note,
                )
            )
            if not proj_files:
                ctk.CTkLabel(
                    self.detail_scroll,
                    text=t("projects.no_files"),
                    font=("Segoe UI", 12),
                ).grid(row=0, column=0, padx=8, pady=12, sticky="w")
                self._update_selection_controls()
                return

            for idx, item in enumerate(shown_files):
                fpath = str(item.get("path", ""))
                row = ctk.CTkFrame(self.detail_scroll)
                row.grid(row=idx, column=0, sticky="ew", pady=2)
                row.grid_columnconfigure(1, weight=1)

                var = ctk.BooleanVar(value=False)
                self._row_vars[fpath] = var

                ctk.CTkCheckBox(
                    row,
                    text="",
                    width=24,
                    variable=var,
                    command=self._on_row_checkbox_changed,
                ).grid(row=0, column=0, padx=(8, 2), pady=5)

                info_text = (
                    f"[{item.get('category', 'other')} {item.get('ext', '')}]  "
                    f"{item.get('name', '')} ({_format_size(int(item.get('size', 0) or 0))})  —  "
                    f"{fpath}"
                )
                ctk.CTkLabel(
                    row,
                    text=info_text,
                    font=("Consolas", 11),
                    anchor="w",
                ).grid(row=0, column=1, sticky="ew", padx=6, pady=5)

        self._update_selection_controls()