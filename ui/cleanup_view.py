from pathlib import Path
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk
from send2trash import send2trash

from core.classifier import ClassificationResult, classify_file
from core.i18n import t

CLEANUP_CATEGORIES = {"WHATSAPP", "SCREENSHOT", "PDF"}
PAGE_SIZE = 100

CATEGORY_COLORS = {
    "WHATSAPP": "#1f8b4c",
    "SCREENSHOT": "#d97706",
    "PDF": "#2563eb",
}


def format_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "0 KB"
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{max(1, round(size_bytes / 1024))} KB"


class CleanupViewFrame(ctk.CTkFrame):
    def __init__(self, master, vault_manager=None, default_folder: Path | None = None, **kwargs):
        super().__init__(master, **kwargs)
        self.vm = vault_manager
        self.current_folder = default_folder or (Path.home() / "Downloads")
        self.recursive_var = ctk.BooleanVar(value=False)

        self._filter_label_to_key = {
            t("cleanup.filter_all"): "ALL",
            t("cleanup.cat_whatsapp"): "WHATSAPP",
            t("cleanup.cat_screenshot"): "SCREENSHOT",
            t("cleanup.cat_pdf"): "PDF",
        }
        self._category_labels = {
            "WHATSAPP": t("cleanup.cat_whatsapp"),
            "SCREENSHOT": t("cleanup.cat_screenshot"),
            "PDF": t("cleanup.cat_pdf"),
        }
        self.filter_var = ctk.StringVar(value=t("cleanup.filter_all"))

        self.results: list[ClassificationResult] = []
        self.check_vars: dict[Path, ctk.BooleanVar] = {}
        self.item_map: dict[Path, ClassificationResult] = {}
        self.visible_limit = PAGE_SIZE
        self._is_scanning = False
        self._scan_token = 0

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_ui()
        self.scan_current_folder()

    def _safe_ui(self, fn) -> None:
        if not self.winfo_exists():
            return
        try:
            self.after(0, lambda: fn() if self.winfo_exists() else None)
        except Exception:
            pass

    def _build_ui(self) -> None:
        # --- Yläpalkki: kansion valinta & skannaus ---
        top = ctk.CTkFrame(self)
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))

        ctk.CTkLabel(top, text=t("cleanup.title"), font=ctk.CTkFont(size=18, weight="bold")).pack(
            side="left", padx=12, pady=10
        )

        self.folder_label = ctk.CTkLabel(top, text=str(self.current_folder), text_color="gray")
        self.folder_label.pack(side="left", padx=8)

        self.scan_btn = ctk.CTkButton(top, text=t("cleanup.scan"), command=self.scan_current_folder, width=95)
        self.scan_btn.pack(side="right", padx=(4, 10), pady=8)

        self.select_folder_btn = ctk.CTkButton(
            top, text=t("cleanup.select_folder"), command=self._choose_folder, width=125
        )
        self.select_folder_btn.pack(side="right", padx=4, pady=8)

        self.subfolders_chk = ctk.CTkCheckBox(
            top,
            text=t("cleanup.subfolders"),
            variable=self.recursive_var,
            command=self.scan_current_folder,
        )
        self.subfolders_chk.pack(side="right", padx=10)

        # --- Suodattimet ja pikavalinnat ---
        controls = ctk.CTkFrame(self)
        controls.grid(row=1, column=0, sticky="ew", padx=12, pady=4)

        ctk.CTkSegmentedButton(
            controls,
            values=list(self._filter_label_to_key.keys()),
            variable=self.filter_var,
            command=lambda _v: self._render_list(reset_page=True),
        ).pack(side="left", padx=10, pady=8)

        ctk.CTkButton(
            controls,
            text=t("cleanup.clear_selection"),
            width=130,
            fg_color="gray30",
            command=self._clear_selection,
        ).pack(side="right", padx=(4, 10), pady=8)

        ctk.CTkButton(
            controls,
            text=t("cleanup.select_screenshots"),
            width=160,
            fg_color="#b45309",
            hover_color="#d97706",
            command=lambda: self._select_category("SCREENSHOT"),
        ).pack(side="right", padx=4, pady=8)

        ctk.CTkButton(
            controls,
            text=t("cleanup.select_whatsapp"),
            width=135,
            fg_color="#15803d",
            hover_color="#1f8b4c",
            command=lambda: self._select_category("WHATSAPP"),
        ).pack(side="right", padx=4, pady=8)

        # --- Tiedostolista ---
        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=12, pady=6)
        self.list_frame.grid_columnconfigure(0, weight=1)

        # --- Alapalkki: valintojen tila, suojaus- ja poistonappi ---
        bottom = ctk.CTkFrame(self)
        bottom.grid(row=3, column=0, sticky="ew", padx=12, pady=(4, 12))

        self.status_label = ctk.CTkLabel(
            bottom,
            text=t("cleanup.status_selected", count=0, size="0 KB"),
        )
        self.status_label.pack(side="left", padx=14, pady=10)

        self.trash_btn = ctk.CTkButton(
            bottom,
            text=t("cleanup.trash_btn"),
            fg_color="#8b2635",
            hover_color="#a83244",
            command=self._trash_selected,
            width=215,
        )
        self.trash_btn.pack(side="right", padx=(6, 12), pady=8)

        self.protect_btn = ctk.CTkButton(
            bottom,
            text=t("cleanup.protect_btn"),
            fg_color="#1d4ed8",
            hover_color="#2563eb",
            command=self._protect_selected,
            width=150,
        )
        self.protect_btn.pack(side="right", padx=6, pady=8)

    def _set_scan_controls_busy(self, busy: bool) -> None:
        self._is_scanning = busy
        state = "disabled" if busy else "normal"
        self.scan_btn.configure(state=state)
        self.select_folder_btn.configure(state=state)
        self.subfolders_chk.configure(state=state)

    def _choose_folder(self) -> None:
        if self._is_scanning:
            return
        chosen = filedialog.askdirectory(
            initialdir=str(self.current_folder),
            title=t("cleanup.dlg_select_folder"),
        )
        if chosen:
            self.current_folder = Path(chosen)
            self.folder_label.configure(text=str(self.current_folder))
            self.scan_current_folder()

    def scan_current_folder(self) -> None:
        self._scan_token += 1
        token = self._scan_token
        folder = self.current_folder
        recursive = bool(self.recursive_var.get())

        self._set_scan_controls_busy(True)
        for w in self.list_frame.winfo_children():
            w.destroy()
        ctk.CTkLabel(
            self.list_frame,
            text=t("cleanup.scanning"),
            text_color="gray",
        ).pack(pady=40)

        def _worker() -> None:
            found: list[ClassificationResult] = []
            if folder.exists():
                iterator = folder.rglob("*") if recursive else folder.iterdir()
                for item in iterator:
                    try:
                        if not item.is_file():
                            continue
                        res = classify_file(item)
                        if res and res.category in CLEANUP_CATEGORIES:
                            found.append(res)
                    except (PermissionError, OSError):
                        continue

            found.sort(key=lambda r: (r.category, r.path.name.lower()))
            self._safe_ui(lambda: self._apply_scan_results(token, found))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_scan_results(self, token: int, found: list[ClassificationResult]) -> None:
        if token != self._scan_token:
            return
        self.results = found
        self.check_vars = {r.path: ctk.BooleanVar(value=False) for r in found}
        self.item_map = {r.path: r for r in found}
        self._set_scan_controls_busy(False)
        self._render_list(reset_page=True)
        self._update_status()

    def _show_more(self) -> None:
        self.visible_limit += PAGE_SIZE
        self._render_list(reset_page=False)

    def _render_list(self, reset_page: bool = False) -> None:
        if reset_page:
            self.visible_limit = PAGE_SIZE

        for w in self.list_frame.winfo_children():
            w.destroy()

        active_filter = self._filter_label_to_key.get(self.filter_var.get(), "ALL")
        visible = [
            r for r in self.results
            if active_filter == "ALL" or r.category == active_filter
        ]

        if not visible:
            ctk.CTkLabel(
                self.list_frame,
                text=t("cleanup.empty_filter"),
                text_color="gray",
            ).pack(pady=40)
            return

        shown = visible[: self.visible_limit]
        ctk.CTkLabel(
            self.list_frame,
            text=t(
                "cleanup.showing_info",
                shown=len(shown),
                matching=len(visible),
                total=len(self.results),
            ),
            font=("Segoe UI", 12),
            text_color="gray",
            anchor="w",
        ).pack(fill="x", padx=8, pady=(2, 6))

        for res in shown:
            row = ctk.CTkFrame(self.list_frame)
            row.pack(fill="x", padx=6, pady=3)

            var = self.check_vars.get(res.path)
            if var is None:
                var = ctk.BooleanVar(value=False)
                self.check_vars[res.path] = var

            ctk.CTkCheckBox(
                row,
                text="",
                variable=var,
                width=24,
                command=self._update_status,
            ).pack(side="left", padx=(10, 4), pady=8)

            badge_text = self._category_labels.get(res.category, res.category)
            badge_color = CATEGORY_COLORS.get(res.category, "#4b5563")
            ctk.CTkLabel(
                row,
                text=badge_text,
                fg_color=badge_color,
                corner_radius=6,
                width=110,
            ).pack(side="left", padx=6, pady=6)

            ctk.CTkLabel(row, text=res.path.name, anchor="w").pack(
                side="left", padx=8, fill="x", expand=True
            )

            ctk.CTkLabel(row, text=format_size(res.size_bytes), text_color="gray", width=70).pack(
                side="right", padx=12
            )

        if len(visible) > len(shown):
            remaining = len(visible) - len(shown)
            ctk.CTkButton(
                self.list_frame,
                text=t(
                    "cleanup.show_more",
                    next_count=min(PAGE_SIZE, remaining),
                    remaining=remaining,
                ),
                command=self._show_more,
            ).pack(pady=10)

    def _select_category(self, category: str) -> None:
        for res in self.results:
            if res.category == category and res.path in self.check_vars:
                self.check_vars[res.path].set(True)
        self._update_status()

    def _clear_selection(self) -> None:
        for var in self.check_vars.values():
            var.set(False)
        self._update_status()

    def _get_selected(self) -> list[ClassificationResult]:
        return [
            self.item_map[path]
            for path, var in self.check_vars.items()
            if var.get() and path in self.item_map
        ]

    def _update_status(self) -> None:
        selected = self._get_selected()
        total_bytes = sum(r.size_bytes for r in selected)
        self.status_label.configure(
            text=t("cleanup.status_selected", count=len(selected), size=format_size(total_bytes))
        )

    def _protect_selected(self) -> None:
        selected = self._get_selected()
        if not selected:
            messagebox.showinfo(t("cleanup.no_selection_title"), t("cleanup.no_selection_msg"))
            return

        if self.vm is None:
            messagebox.showerror(t("cleanup.vault_unavail_title"), t("cleanup.vault_unavail_msg"))
            return

        if not self.vm.crypto.is_unlocked:
            messagebox.showwarning(
                t("cleanup.vault_locked_title"),
                t("cleanup.vault_locked_msg"),
            )
            return

        confirm = messagebox.askyesno(
            t("cleanup.confirm_protect_title"),
            t("cleanup.confirm_protect_msg", count=len(selected)),
        )
        if not confirm:
            return

        protected = 0
        errors = []
        for res in selected:
            try:
                self.vm.protect_file(
                    res.path,
                    category=res.category,
                    reason=f"Manual protect ({res.category})",
                    remove_original=False,
                )
                protected += 1
            except Exception as err:
                errors.append(f"{res.path.name}: {err}")

        self._clear_selection()

        if errors:
            messagebox.showwarning(
                t("cleanup.partial_title"),
                t("cleanup.protect_partial_msg", count=protected, errors="\n".join(errors[:5])),
            )
        else:
            messagebox.showinfo(
                t("cleanup.protected_title"),
                t("cleanup.protected_msg", count=protected),
            )

    def _trash_selected(self) -> None:
        selected = self._get_selected()
        if not selected:
            messagebox.showinfo(t("cleanup.no_selection_title"), t("cleanup.no_selection_msg"))
            return

        total_bytes = sum(r.size_bytes for r in selected)
        confirm = messagebox.askyesno(
            t("cleanup.confirm_trash_title"),
            t("cleanup.confirm_trash_msg", count=len(selected), size=format_size(total_bytes)),
        )
        if not confirm:
            return

        moved = 0
        errors = []
        for res in selected:
            try:
                send2trash(str(res.path))
                moved += 1
            except Exception as err:
                errors.append(f"{res.path.name}: {err}")

        self.scan_current_folder()

        if errors:
            messagebox.showwarning(
                t("cleanup.partial_title"),
                t("cleanup.trash_partial_msg", count=moved, errors="\n".join(errors[:5])),
            )
        else:
            messagebox.showinfo(
                t("cleanup.done_title"),
                t("cleanup.trash_done_msg", count=moved),
            )


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = ctk.CTk()
    app.title("Asset Vault — Cleanup & Tags (Test)")
    app.geometry("940x580")

    view = CleanupViewFrame(app)
    view.pack(fill="both", expand=True)

    app.mainloop()