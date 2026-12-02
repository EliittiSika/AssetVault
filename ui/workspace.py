from pathlib import Path
import shutil
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageOps

from core.database import Database
from core.encrypted_vault import (
    create_vault,
    is_project_locked,
    lock_project_folder,
    unlock_project_folder,
)
from core.i18n import t
from core.scanner import scan_folder_entries


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return f"{num_bytes / (1024 ** 3):.2f} GB"


SIZE_PRESETS: dict[str, tuple[int, int] | None] = {
    "Original": None,
    "1920 x 1080": (1920, 1080),
    "1280 x 720": (1280, 720),
    "1024 x 1024": (1024, 1024),
    "512 x 512": (512, 512),
    "256 x 256": (256, 256),
    "Custom": None,
}


class WorkspacePage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()

        self.projects: list[dict[str, str]] = []
        self.selected_project: dict[str, str] | None = None
        self.selected_file: dict | None = None
        self._preview_img: ctk.CTkImage | None = None

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(2, weight=1)

        # --- Yläpalkki: Otsikko + Master-kansio ---
        top_bar = ctk.CTkFrame(self)
        top_bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(16, 8))

        ctk.CTkLabel(
            top_bar,
            text=t("workspace.title"),
            font=("Segoe UI", 22, "bold"),
        ).pack(side="left", padx=14, pady=10)

        ctk.CTkButton(
            top_bar,
            text=t("workspace.set_master"),
            width=155,
            command=self._choose_master_folder,
        ).pack(side="right", padx=(6, 14), pady=10)

        ctk.CTkButton(
            top_bar,
            text=t("workspace.import_master"),
            width=140,
            command=self._import_to_master,
        ).pack(side="right", padx=6, pady=10)

        ctk.CTkButton(
            top_bar,
            text=t("workspace.rescan_master"),
            width=130,
            command=self._rescan_master,
        ).pack(side="right", padx=6, pady=10)

        # --- Projektipalkki ---
        proj_bar = ctk.CTkFrame(self)
        proj_bar.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 8))

        self.master_label = ctk.CTkLabel(
            proj_bar,
            text=t("workspace.master_not_set"),
            font=("Segoe UI", 12),
            anchor="w",
        )
        self.master_label.pack(side="left", padx=14, pady=8, fill="x", expand=True)

        ctk.CTkLabel(proj_bar, text=t("workspace.target_project"), font=("Segoe UI", 12, "bold")).pack(
            side="left", padx=(8, 6), pady=8
        )

        self.project_var = ctk.StringVar(value=t("workspace.no_projects"))
        self.project_menu = ctk.CTkOptionMenu(
            proj_bar,
            variable=self.project_var,
            values=[t("workspace.no_projects")],
            width=220,
            command=self._on_project_selected,
        )
        self.project_menu.pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkButton(
            proj_bar,
            text=t("workspace.new_project"),
            width=130,
            command=self._add_project_quick,
        ).pack(side="left", padx=(0, 8), pady=8)

        self.lock_toggle_btn = ctk.CTkButton(
            proj_bar,
            text=t("workspace.lock_project"),
            width=140,
            command=self._toggle_project_lock,
        )
        self.lock_toggle_btn.pack(side="left", padx=(0, 14), pady=8)

        # --- Vasen paneeli: Master-tiedostot ---
        left_panel = ctk.CTkFrame(self)
        left_panel.grid(row=2, column=0, sticky="nsew", padx=(16, 8), pady=(0, 16))
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        filter_row = ctk.CTkFrame(left_panel, fg_color="transparent")
        filter_row.grid(row=0, column=0, sticky="ew", padx=10, pady=10)

        self.search_entry = ctk.CTkEntry(
            filter_row,
            placeholder_text=t("workspace.search_placeholder"),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.search_entry.bind("<KeyRelease>", lambda _e: self._refresh_master_list())

        self.cat_var = ctk.StringVar(value="image")
        self.cat_menu = ctk.CTkOptionMenu(
            filter_row,
            variable=self.cat_var,
            values=["image", "document", "script", "all"],
            width=120,
            command=lambda _v: self._refresh_master_list(),
        )
        self.cat_menu.pack(side="right")

        self.file_list = ctk.CTkScrollableFrame(left_panel)
        self.file_list.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

        # --- Oikea paneeli: Esikatselu & Export to Project ---
        right_panel = ctk.CTkFrame(self)
        right_panel.grid(row=2, column=1, sticky="nsew", padx=(8, 16), pady=(0, 16))

        ctk.CTkLabel(
            right_panel,
            text=t("workspace.selected_master_file"),
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.preview_label = ctk.CTkLabel(
            right_panel,
            text=t("workspace.select_file_hint"),
            height=170,
            fg_color=("gray85", "gray17"),
            corner_radius=8,
        )
        self.preview_label.pack(fill="x", padx=14, pady=(4, 8))

        self.file_info_label = ctk.CTkLabel(
            right_panel,
            text="",
            font=("Consolas", 11),
            justify="left",
            anchor="w",
        )
        self.file_info_label.pack(fill="x", padx=14, pady=(0, 8))

        # Vientiasetukset
        form = ctk.CTkFrame(right_panel, fg_color="transparent")
        form.pack(fill="x", padx=14, pady=4)
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text=t("workspace.format")).grid(row=0, column=0, sticky="w", pady=4)
        self.format_var = ctk.StringVar(value="WEBP")
        self.format_menu = ctk.CTkOptionMenu(
            form,
            variable=self.format_var,
            values=["Original", "PNG", "JPG", "WEBP", "ICO"],
        )
        self.format_menu.grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=4)

        ctk.CTkLabel(form, text=t("workspace.size_preset")).grid(row=1, column=0, sticky="w", pady=4)
        self.preset_var = ctk.StringVar(value="Original")
        self.preset_menu = ctk.CTkOptionMenu(
            form,
            variable=self.preset_var,
            values=list(SIZE_PRESETS.keys()),
            command=self._on_preset_changed,
        )
        self.preset_menu.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=4)

        ctk.CTkLabel(form, text=t("workspace.width_x_height")).grid(row=2, column=0, sticky="w", pady=4)
        size_box = ctk.CTkFrame(form, fg_color="transparent")
        size_box.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=4)

        self.width_entry = ctk.CTkEntry(size_box, width=80, placeholder_text="W")
        self.width_entry.pack(side="left")
        ctk.CTkLabel(size_box, text=" x ").pack(side="left")
        self.height_entry = ctk.CTkEntry(size_box, width=80, placeholder_text="H")
        self.height_entry.pack(side="left")

        self.keep_aspect_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            form,
            text=t("workspace.keep_aspect"),
            variable=self.keep_aspect_var,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)

        ctk.CTkLabel(form, text=t("workspace.quality")).grid(row=4, column=0, sticky="w", pady=4)
        self.quality_entry = ctk.CTkEntry(form, width=80)
        self.quality_entry.insert(0, "90")
        self.quality_entry.grid(row=4, column=1, sticky="w", padx=(8, 0), pady=4)

        ctk.CTkLabel(form, text=t("workspace.subfolder")).grid(row=5, column=0, sticky="w", pady=4)
        self.subfolder_entry = ctk.CTkEntry(form, placeholder_text=t("workspace.subfolder_placeholder"))
        self.subfolder_entry.insert(0, "assets")
        self.subfolder_entry.grid(row=5, column=1, sticky="ew", padx=(8, 0), pady=4)

        ctk.CTkLabel(form, text=t("workspace.output_filename")).grid(row=6, column=0, sticky="w", pady=4)
        self.out_name_entry = ctk.CTkEntry(form, placeholder_text=t("workspace.output_filename_placeholder"))
        self.out_name_entry.grid(row=6, column=1, sticky="ew", padx=(8, 0), pady=4)

        self.export_btn = ctk.CTkButton(
            right_panel,
            text=t("workspace.export_btn"),
            height=38,
            font=("Segoe UI", 13, "bold"),
            command=self._export_to_project,
        )
        self.export_btn.pack(fill="x", padx=14, pady=(10, 6))

        self.status_label = ctk.CTkLabel(
            right_panel,
            text=t("workspace.status_untouched"),
            font=("Segoe UI", 11),
            anchor="w",
        )
        self.status_label.pack(fill="x", padx=14, pady=(0, 8))

        # Projektin linkitetyt kopiot
        ctk.CTkLabel(
            right_panel,
            text=t("workspace.recent_exports"),
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(6, 2))

        self.links_box = ctk.CTkTextbox(right_panel, height=110, font=("Consolas", 10))
        self.links_box.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.links_box.configure(state="disabled")

        self._load_initial_state()

    # --- Alustus & Master ---

    def _load_initial_state(self) -> None:
        master_dir = self.db.get_master_folder()
        self.master_label.configure(
            text=t("workspace.master_path", path=master_dir) if master_dir else t("workspace.master_not_set_hint")
        )
        self._reload_projects()
        self._refresh_master_list()

    def _reload_projects(self) -> None:
        self.projects = self.db.load_projects()
        if not self.projects:
            self.selected_project = None
            empty_txt = t("workspace.no_projects")
            self.project_menu.configure(values=[empty_txt])
            self.project_var.set(empty_txt)
        else:
            names = [p.get("name") or Path(p["path"]).name for p in self.projects]
            self.project_menu.configure(values=names)
            self.project_var.set(names[0])
            self.selected_project = self.projects[0]
        self._refresh_project_links()
        self._update_lock_button()

    def _on_project_selected(self, selected_name: str) -> None:
        for p in self.projects:
            if (p.get("name") or Path(p["path"]).name) == selected_name:
                self.selected_project = p
                break
        self._refresh_project_links()
        self._update_lock_button()

    def _add_project_quick(self) -> None:
        require_pwd = self.db.is_project_password_required()

        dialog = ctk.CTkToplevel(self)
        dialog.title(t("workspace.dlg_create_title"))
        dialog.geometry("460x360")
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()

        ctk.CTkLabel(dialog, text=t("workspace.dlg_new_project"), font=("Segoe UI", 18, "bold")).pack(
            anchor="w", padx=20, pady=(16, 10)
        )

        # Projektin nimi
        ctk.CTkLabel(dialog, text=t("workspace.dlg_proj_name"), font=("Segoe UI", 12, "bold")).pack(
            anchor="w", padx=20
        )
        name_entry = ctk.CTkEntry(dialog, placeholder_text=t("workspace.dlg_proj_name_ph"))
        name_entry.pack(fill="x", padx=20, pady=(4, 10))

        # Sijaintikansio
        ctk.CTkLabel(dialog, text=t("workspace.dlg_parent_folder"), font=("Segoe UI", 12, "bold")).pack(
            anchor="w", padx=20
        )
        dir_row = ctk.CTkFrame(dialog, fg_color="transparent")
        dir_row.pack(fill="x", padx=20, pady=(4, 10))

        dir_entry = ctk.CTkEntry(dir_row, placeholder_text=t("workspace.dlg_parent_folder_ph"))
        dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        def _browse_dir() -> None:
            chosen = filedialog.askdirectory(title=t("workspace.dlg_select_parent"))
            if chosen:
                dir_entry.delete(0, "end")
                dir_entry.insert(0, chosen)

        ctk.CTkButton(dir_row, text=t("workspace.browse"), width=80, command=_browse_dir).pack(side="right")

        # Salasana (pakollinen tai valinnainen asetuksen mukaan)
        pwd_label_text = t("workspace.dlg_pwd_req") if require_pwd else t("workspace.dlg_pwd_opt")
        ctk.CTkLabel(dialog, text=pwd_label_text, font=("Segoe UI", 12, "bold")).pack(
            anchor="w", padx=20
        )
        pwd_entry = ctk.CTkEntry(
            dialog,
            show="*",
            placeholder_text=t("workspace.dlg_pwd_req_ph") if require_pwd else t("workspace.dlg_pwd_opt_ph"),
        )
        pwd_entry.pack(fill="x", padx=20, pady=(4, 16))

        def _create() -> None:
            proj_name = name_entry.get().strip()
            parent_dir = dir_entry.get().strip()
            pwd = pwd_entry.get()

            if not proj_name:
                messagebox.showwarning(t("workspace.dlg_new_project"), t("workspace.err_no_name"), parent=dialog)
                return
            if not parent_dir or not Path(parent_dir).is_dir():
                messagebox.showwarning(t("workspace.dlg_new_project"), t("workspace.err_invalid_folder"), parent=dialog)
                return
            if require_pwd and len(pwd) < 4:
                messagebox.showwarning(
                    t("workspace.err_pwd_req_title"),
                    t("workspace.err_pwd_req_msg"),
                    parent=dialog,
                )
                return
            if pwd and len(pwd) < 4:
                messagebox.showwarning(
                    t("workspace.dlg_new_project"),
                    t("workspace.err_pwd_short"),
                    parent=dialog,
                )
                return

            project_dir = Path(parent_dir) / proj_name
            try:
                project_dir.mkdir(parents=True, exist_ok=True)
                (project_dir / "assets").mkdir(exist_ok=True)
            except OSError as exc:
                messagebox.showerror(
                    t("workspace.dlg_new_project"),
                    t("workspace.err_mkdir", exc=exc),
                    parent=dialog,
                )
                return

            vault_name = ""
            if pwd:
                try:
                    session = create_vault(proj_name, pwd)
                    vault_name = session.vault_name
                except FileExistsError:
                    messagebox.showwarning(
                        t("workspace.vault_title"),
                        t("workspace.warn_vault_exists", name=proj_name),
                        parent=dialog,
                    )
                except Exception as exc:
                    messagebox.showerror(
                        t("workspace.vault_title"),
                        t("workspace.err_vault_create", exc=exc),
                        parent=dialog,
                    )
                    return

            self.db.add_project(project_dir, name=proj_name, vault_name=vault_name)
            self._reload_projects()
            self.project_var.set(proj_name)
            self._on_project_selected(proj_name)
            lock_note = t("workspace.note_pwd_protected") if vault_name else ""
            self.status_label.configure(
                text=t("workspace.status_created_proj", name=proj_name, note=lock_note)
            )
            dialog.destroy()

        btn_row = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(4, 16))

        ctk.CTkButton(btn_row, text=t("workspace.cancel"), width=100, fg_color="gray40", command=dialog.destroy).pack(
            side="right", padx=(8, 0)
        )
        ctk.CTkButton(btn_row, text=t("workspace.create_project"), width=140, command=_create).pack(side="right")

    def _update_lock_button(self) -> None:
        if not self.selected_project:
            self.lock_toggle_btn.configure(text=t("workspace.lock_project"), state="disabled")
            return

        locked = is_project_locked(self.selected_project["path"])
        if locked:
            self.lock_toggle_btn.configure(
                text=t("workspace.unlock_project"),
                fg_color="#1f7a4c",
                hover_color="#165c38",
                state="normal",
            )
        else:
            self.lock_toggle_btn.configure(
                text=t("workspace.lock_project"),
                fg_color="#9e2a2b",
                hover_color="#781f20",
                state="normal",
            )

    def _toggle_project_lock(self) -> None:
        if not self.selected_project:
            return

        project_path = Path(self.selected_project["path"])
        project_name = self.selected_project.get("name") or project_path.name
        vault_name = self.selected_project.get("vault_name") or project_name
        locked = is_project_locked(project_path)

        action_title = t("workspace.dlg_unlock_title") if locked else t("workspace.dlg_lock_title")
        prompt_text = (
            t("workspace.dlg_unlock_prompt", name=project_name)
            if locked
            else t("workspace.dlg_lock_prompt", name=project_name)
        )
        pwd_dialog = ctk.CTkInputDialog(text=prompt_text, title=action_title)
        pwd = pwd_dialog.get_input() or ""
        if not pwd:
            return

        try:
            if locked:
                count = unlock_project_folder(project_path, vault_name, pwd)
                self.status_label.configure(
                    text=t("workspace.status_unlocked", name=project_name, count=count)
                )
            else:
                if not self.selected_project.get("vault_name"):
                    try:
                        session = create_vault(vault_name, pwd)
                        vault_name = session.vault_name
                    except FileExistsError:
                        pass
                    self.db.add_project(
                        project_path,
                        name=project_name,
                        description=self.selected_project.get("description", ""),
                        vault_name=vault_name,
                    )
                    self.selected_project["vault_name"] = vault_name

                count = lock_project_folder(project_path, vault_name, pwd)
                self.status_label.configure(
                    text=t("workspace.status_locked", name=project_name, count=count)
                )
            self._update_lock_button()
        except Exception as exc:
            messagebox.showerror(action_title, str(exc))

    def _choose_master_folder(self) -> None:
        folder = filedialog.askdirectory(title=t("workspace.dlg_select_master"))
        if not folder:
            return
        self.db.set_master_folder(folder)
        self.master_label.configure(text=t("workspace.master_path", path=folder))
        self._rescan_master()

    def _rescan_master(self) -> None:
        master_dir = self.db.get_master_folder()
        if not master_dir or not Path(master_dir).is_dir():
            messagebox.showinfo(t("workspace.master_folder_title"), t("workspace.msg_select_master_first"))
            return

        self.status_label.configure(text=t("workspace.status_scanning_master"))

        def _worker() -> None:
            stats, entries = scan_folder_entries(master_dir)
            self.db.save_scan_stats(master_dir, stats)
            self.db.save_scanned_files(master_dir, entries)
            if self.winfo_exists():
                self.after(0, lambda: self._on_master_scanned(len(entries)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_master_scanned(self, count: int) -> None:
        self.status_label.configure(text=t("workspace.status_master_indexed", count=count))
        self._refresh_master_list()

    def _import_to_master(self) -> None:
        master_dir = self.db.get_master_folder()
        if not master_dir or not Path(master_dir).is_dir():
            messagebox.showinfo(t("workspace.master_folder_title"), t("workspace.msg_select_master_first"))
            return

        files = filedialog.askopenfilenames(title=t("workspace.dlg_import_master"))
        if not files:
            return

        copied = 0
        master_path = Path(master_dir)
        for src_str in files:
            src = Path(src_str)
            if not src.is_file():
                continue
            dest = master_path / src.name
            if dest.exists():
                stem, suf = dest.stem, dest.suffix
                i = 1
                while (master_path / f"{stem}_{i}{suf}").exists():
                    i += 1
                dest = master_path / f"{stem}_{i}{suf}"
            shutil.copy2(src, dest)
            copied += 1

        if copied > 0:
            self.status_label.configure(text=t("workspace.status_imported", count=copied))
            self._rescan_master()

    # --- Master-lista & Esikatselu ---

    def _refresh_master_list(self) -> None:
        for child in self.file_list.winfo_children():
            child.destroy()

        master_dir = self.db.get_master_folder()
        if not master_dir:
            ctk.CTkLabel(
                self.file_list,
                text=t("workspace.set_master_hint"),
                font=("Segoe UI", 12),
            ).pack(pady=20)
            return

        files = self.db.get_master_files(
            category=self.cat_var.get(),
            query=self.search_entry.get(),
        )

        if not files:
            ctk.CTkLabel(
                self.file_list,
                text=t("workspace.no_matching_files"),
                font=("Segoe UI", 12),
            ).pack(pady=20)
            return

        for item in files[:250]:
            size_txt = _format_size(int(item.get("size", 0) or 0))
            label_txt = f"[{item.get('category', '').upper()}]  {item.get('name', '')}   ({size_txt})"
            btn = ctk.CTkButton(
                self.file_list,
                text=label_txt,
                anchor="w",
                fg_color="transparent",
                hover_color=("gray80", "gray25"),
                text_color=("gray10", "gray90"),
                height=30,
                command=lambda it=item: self._select_file(it),
            )
            btn.pack(fill="x", padx=4, pady=2)

    def _select_file(self, item: dict) -> None:
        self.selected_file = item
        p = Path(item["path"])
        self.out_name_entry.delete(0, "end")
        self.out_name_entry.insert(0, p.stem)

        info_lines = [
            t("workspace.info_name", name=p.name),
            t("workspace.info_size", size=_format_size(int(item.get("size", 0) or 0))),
            t("workspace.info_type", type=item.get("category", "other")),
        ]

        if item.get("category") == "image" and p.is_file():
            try:
                with Image.open(p) as im:
                    im = ImageOps.exif_transpose(im)
                    w, h = im.size
                    info_lines.append(t("workspace.info_dims", w=w, h=h))
                    preview = im.copy()
                    preview.thumbnail((280, 160), Image.Resampling.LANCZOS)
                    self._preview_img = ctk.CTkImage(
                        light_image=preview,
                        dark_image=preview,
                        size=preview.size,
                    )
                    self.preview_label.configure(image=self._preview_img, text="")
            except Exception:
                self._preview_img = None
                self.preview_label.configure(image=None, text=t("workspace.preview_unavailable"))
        else:
            self._preview_img = None
            self.preview_label.configure(
                image=None,
                text=t("workspace.file_type_label", ext=p.suffix.upper()),
            )

        self.file_info_label.configure(text="\n".join(info_lines))

    def _on_preset_changed(self, preset_name: str) -> None:
        dims = SIZE_PRESETS.get(preset_name)
        self.width_entry.delete(0, "end")
        self.height_entry.delete(0, "end")
        if dims:
            self.width_entry.insert(0, str(dims[0]))
            self.height_entry.insert(0, str(dims[1]))

    # --- Vienti projektiin ---

    def _export_to_project(self) -> None:
        if not self.selected_file:
            messagebox.showwarning(t("workspace.msg_title"), t("workspace.warn_select_file"))
            return
        if not self.selected_project:
            messagebox.showwarning(t("workspace.msg_title"), t("workspace.warn_select_project"))
            return
        if is_project_locked(self.selected_project["path"]):
            messagebox.showwarning(
                t("workspace.warn_locked_title"),
                t("workspace.warn_locked_msg"),
            )
            return

        src = Path(self.selected_file["path"])
        if not src.is_file():
            messagebox.showerror(
                t("workspace.msg_title"),
                t("workspace.err_file_missing", path=src),
            )
            return

        project_path = Path(self.selected_project["path"])
        project_name = self.selected_project.get("name") or project_path.name
        sub = self.subfolder_entry.get().strip().strip("/\\")
        target_dir = project_path / sub if sub else project_path
        target_dir.mkdir(parents=True, exist_ok=True)

        stem = self.out_name_entry.get().strip() or src.stem
        is_image = self.selected_file.get("category") == "image"
        fmt = self.format_var.get().upper()

        if not is_image or (fmt == "ORIGINAL" and self.preset_var.get() == "Original"):
            dest = target_dir / f"{stem}{src.suffix.lower()}"
            shutil.copy2(src, dest)
            self.db.add_workspace_link(
                master_path=src,
                project_name=project_name,
                project_path=project_path,
                derived_path=dest,
                export_format=src.suffix.lstrip(".").upper(),
            )
            self.status_label.configure(text=t("workspace.status_copied", name=dest.name))
            self._refresh_project_links()
            return

        # Kuvan muunnos ja skaalaus
        ext_map = {
            "ORIGINAL": src.suffix.lower() or ".png",
            "PNG": ".png",
            "JPG": ".jpg",
            "WEBP": ".webp",
            "ICO": ".ico",
        }
        out_ext = ext_map.get(fmt, ".png")
        dest = target_dir / f"{stem}{out_ext}"

        try:
            quality = max(1, min(100, int(self.quality_entry.get().strip() or "90")))
        except ValueError:
            quality = 90

        target_w = int(self.width_entry.get().strip()) if self.width_entry.get().strip().isdigit() else 0
        target_h = int(self.height_entry.get().strip()) if self.height_entry.get().strip().isdigit() else 0

        try:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im)

                if target_w > 0 and target_h > 0:
                    if self.keep_aspect_var.get():
                        im.thumbnail((target_w, target_h), Image.Resampling.LANCZOS)
                    else:
                        im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)

                out_w, out_h = im.size
                save_fmt = "JPEG" if out_ext in (".jpg", ".jpeg") else out_ext.lstrip(".").upper()

                if save_fmt == "JPEG":
                    if im.mode in ("RGBA", "LA", "P"):
                        im = im.convert("RGB")
                    im.save(dest, format="JPEG", quality=quality, optimize=True)
                elif save_fmt == "WEBP":
                    if im.mode not in ("RGB", "RGBA"):
                        im = im.convert("RGBA")
                    im.save(dest, format="WEBP", quality=quality, method=4)
                elif save_fmt == "ICO":
                    im.convert("RGBA").save(
                        dest,
                        format="ICO",
                        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
                    )
                else:
                    im.save(dest, format="PNG", optimize=True)

            self.db.add_workspace_link(
                master_path=src,
                project_name=project_name,
                project_path=project_path,
                derived_path=dest,
                export_format=save_fmt,
                width=out_w,
                height=out_h,
            )
            self.status_label.configure(
                text=t(
                    "workspace.status_exported",
                    name=dest.name,
                    w=out_w,
                    h=out_h,
                    fmt=save_fmt,
                    project=project_name,
                )
            )
            self._refresh_project_links()
        except Exception as exc:
            messagebox.showerror(
                t("workspace.err_export_title"),
                t("workspace.err_export_msg", exc=exc),
            )

    def _refresh_project_links(self) -> None:
        self.links_box.configure(state="normal")
        self.links_box.delete("1.0", "end")

        if not self.selected_project:
            self.links_box.insert("end", t("workspace.links_no_project"))
        else:
            links = self.db.get_workspace_links(project_path=self.selected_project["path"])
            if not links:
                self.links_box.insert("end", t("workspace.links_empty"))
            else:
                for row in links[:20]:
                    dims = f"{row['width']}x{row['height']}" if row["width"] else "orig"
                    line = (
                        f"[{row['created_at']}] {Path(row['master_path']).name} "
                        f"-> {Path(row['derived_path']).name} ({row['export_format']}, {dims})\n"
                    )
                    self.links_box.insert("end", line)

        self.links_box.configure(state="disabled")