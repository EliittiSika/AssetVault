from pathlib import Path
import re
import shutil
from tkinter import filedialog, messagebox
import customtkinter as ctk

from core.classifier import get_desktop_paths
from core.i18n import t
from core.vault_manager import VaultManager
from core.watcher import DesktopWatcher


def _format_reason(reason: str) -> str:
    if not reason:
        return ""
    m = re.fullmatch(r"Arkaluontoinen pääte \((.+?)\)", reason.strip())
    if m:
        return t("vault_explorer.reason_sensitive_ext", ext=m.group(1))
    m = re.fullmatch(r"Nimi vastaa kaavaa '(.+?)'", reason.strip())
    if m:
        return t("classifier.reason_name", pattern=m.group(1))
    return reason


class VaultExplorerFrame(ctk.CTkFrame):
    def __init__(self, master, vault_manager: VaultManager | None = None, **kwargs):
        super().__init__(master, **kwargs)
        self.vm = vault_manager or VaultManager("vault_storage")
        self.remove_original_var = ctk.BooleanVar(value=False)  # Safe copy by default
        self.watcher_var = ctk.BooleanVar(value=False)
        self.watcher: DesktopWatcher | None = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._render_view()

    def _clear(self) -> None:
        for widget in self.winfo_children():
            widget.destroy()

    def _render_view(self) -> None:
        self._clear()
        if not self.vm.crypto.is_unlocked:
            self._build_lock_screen()
        else:
            self._build_explorer_screen()

    # --- LOCK SCREEN (MASTER PASSWORD) ---

    def _build_lock_screen(self) -> None:
        box = ctk.CTkFrame(self, corner_radius=12)
        box.place(relx=0.5, rely=0.5, anchor="center")

        is_init = self.vm.crypto.is_initialized
        title_text = (
            t("vault_explorer.unlock_title") if is_init else t("vault_explorer.create_pw_title")
        )
        btn_text = (
            t("vault_explorer.unlock_btn") if is_init else t("vault_explorer.init_btn")
        )

        ctk.CTkLabel(box, text=title_text, font=ctk.CTkFont(size=20, weight="bold")).pack(
            padx=30, pady=(24, 10)
        )

        self.pw_entry = ctk.CTkEntry(
            box,
            placeholder_text=t("vault_explorer.pw_placeholder"),
            show="*",
            width=260,
        )
        self.pw_entry.pack(padx=30, pady=8)
        self.pw_entry.bind("<Return>", lambda _e: self._handle_auth())

        self.auth_status = ctk.CTkLabel(box, text="", text_color="#ff5555")
        self.auth_status.pack(padx=30, pady=(0, 6))

        ctk.CTkButton(box, text=btn_text, command=self._handle_auth, width=260).pack(
            padx=30, pady=(4, 12 if is_init else 24)
        )

        if is_init:
            ctk.CTkButton(
                box,
                text=t("vault_explorer.reset_wipe_btn"),
                fg_color="transparent",
                border_width=1,
                border_color="#8b2635",
                text_color="#ff6b6b",
                hover_color="#3b161c",
                command=self._reset_vault,
                width=260,
            ).pack(padx=30, pady=(0, 20))

        self.pw_entry.focus()

    def _handle_auth(self) -> None:
        pw = self.pw_entry.get().strip()
        if not self.vm.crypto.is_initialized:
            try:
                self.vm.crypto.initialize(pw)
                self._render_view()
            except ValueError as err:
                self.auth_status.configure(text=str(err))
        else:
            if self.vm.crypto.unlock(pw):
                self._render_view()
            else:
                self.auth_status.configure(text=t("vault_explorer.incorrect_pw"))

    # --- EXPLORER SCREEN ---

    def _build_explorer_screen(self) -> None:
        top = ctk.CTkFrame(self)
        top.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))

        ctk.CTkLabel(
            top,
            text=t("vault_explorer.title"),
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(side="left", padx=12, pady=10)

        ctk.CTkButton(
            top,
            text=t("vault_explorer.lock_vault_btn"),
            fg_color="#8b2635",
            hover_color="#a83244",
            command=self._lock_vault,
            width=110,
        ).pack(side="right", padx=(4, 10), pady=8)

        ctk.CTkButton(
            top,
            text=t("vault_explorer.reset_vault_btn"),
            fg_color="#5c1a24",
            hover_color="#7a2020",
            command=self._reset_vault,
            width=110,
        ).pack(side="right", padx=4, pady=8)

        ctk.CTkButton(
            top,
            text=t("vault_explorer.add_file_btn"),
            command=self._add_manual_file,
            width=110,
        ).pack(side="right", padx=4, pady=8)

        ctk.CTkButton(
            top,
            text=t("vault_explorer.scan_desktop_btn"),
            command=self._scan_desktops,
            width=130,
        ).pack(side="right", padx=4, pady=8)

        ctk.CTkSwitch(
            top,
            text=t("vault_explorer.auto_watcher"),
            variable=self.watcher_var,
            command=self._toggle_watcher,
        ).pack(side="right", padx=10, pady=8)

        ctk.CTkCheckBox(
            top,
            text=t("vault_explorer.remove_original"),
            variable=self.remove_original_var,
        ).pack(side="right", padx=10, pady=8)

        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.grid(row=1, column=0, sticky="nsew", padx=12, pady=(6, 12))
        self.list_frame.grid_columnconfigure(0, weight=1)

        self._refresh_list()

    def _toggle_watcher(self) -> None:
        if self.watcher_var.get():
            self.watcher = DesktopWatcher(
                vault_manager=self.vm,
                folders=[Path.home() / "Desktop"],
                remove_original=self.remove_original_var.get(),
                scan_existing_on_start=False,
                on_protected=self._on_watcher_protected,
            )
            self.watcher.start()
        else:
            self.stop_watcher()

    def _on_watcher_protected(self, _info: dict) -> None:
        self.after(0, self._refresh_list)

    def stop_watcher(self) -> None:
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
        self.watcher_var.set(False)

    def _lock_vault(self) -> None:
        self.stop_watcher()
        self.vm.crypto.lock()
        self._render_view()

    def _get_vault_dir(self) -> Path:
        for attr in ("storage_dir", "base_dir", "vault_dir", "root_dir"):
            val = getattr(self.vm, attr, None)
            if val:
                return Path(val)
        return Path("vault_storage")

    def _reset_vault(self) -> None:
        confirm = messagebox.askyesno(
            t("vault_explorer.confirm_reset_title"),
            t("vault_explorer.confirm_reset_msg"),
        )
        if not confirm:
            return

        self.stop_watcher()
        self.vm.crypto.lock()

        vault_dir = self._get_vault_dir()
        try:
            if vault_dir.exists():
                shutil.rmtree(vault_dir)
            self.vm.__init__(vault_dir)
            messagebox.showinfo(
                t("vault_explorer.reset_done_title"),
                t("vault_explorer.reset_done_msg"),
            )
            self._render_view()
        except Exception as err:
            messagebox.showerror(
                t("vault_explorer.reset_err_title"),
                t("vault_explorer.reset_err_msg", err=err),
            )

    def _refresh_list(self) -> None:
        for w in self.list_frame.winfo_children():
            w.destroy()

        files = self.vm.list_files()
        if not files:
            ctk.CTkLabel(
                self.list_frame,
                text=t("vault_explorer.empty_vault"),
                text_color="gray",
            ).pack(pady=40)
            return

        for f in files:
            row = ctk.CTkFrame(self.list_frame)
            row.pack(fill="x", padx=6, pady=4)

            size_kb = max(1, round(f["size_bytes"] / 1024, 1))
            info_text = t(
                "vault_explorer.item_info",
                name=f["original_name"],
                size_kb=size_kb,
                reason=_format_reason(f["reason"]),
                added_at=f["added_at"],
            )
            ctk.CTkLabel(row, text=info_text, justify="left", anchor="w").pack(
                side="left", padx=12, pady=8, fill="x", expand=True
            )

            file_id = f["id"]
            ctk.CTkButton(
                row,
                text=t("vault_explorer.preview_btn"),
                width=90,
                command=lambda fid=file_id: self._preview(fid),
            ).pack(side="right", padx=4)
            ctk.CTkButton(
                row,
                text=t("vault_explorer.restore_btn"),
                width=85,
                command=lambda fid=file_id: self._restore(fid),
            ).pack(side="right", padx=4)
            ctk.CTkButton(
                row,
                text=t("vault_explorer.delete_btn"),
                width=75,
                fg_color="#7a2020",
                hover_color="#9c2a2a",
                command=lambda fid=file_id: self._delete(fid),
            ).pack(side="right", padx=(4, 8))

    def _scan_desktops(self) -> None:
        remove_orig = self.remove_original_var.get()
        total = []
        for desktop in get_desktop_paths():
            total.extend(self.vm.auto_protect_folder(desktop, remove_original=remove_orig))

        self._refresh_list()
        if total:
            names = "\n".join(f"• {item['name']}" for item in total)
            messagebox.showinfo(
                t("vault_explorer.scan_complete_title"),
                t("vault_explorer.scan_protected_msg", count=len(total), names=names),
            )
        else:
            messagebox.showinfo(
                t("vault_explorer.scan_complete_title"),
                t("vault_explorer.scan_none_msg"),
            )

    def _add_manual_file(self) -> None:
        path_str = filedialog.askopenfilename(title=t("vault_explorer.dlg_select_file"))
        if not path_str:
            return
        self.vm.protect_file(
            Path(path_str),
            category="MANUAL",
            reason=t("vault_explorer.manual_reason"),
            remove_original=self.remove_original_var.get(),
        )
        self._refresh_list()

    def _preview(self, file_id: int) -> None:
        name, data = self.vm.preview_file(file_id)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = t("vault_explorer.binary_preview", size=len(data))

        win = ctk.CTkToplevel(self)
        win.title(t("vault_explorer.preview_win_title", name=name))
        win.geometry("680x440")
        win.grab_set()

        box = ctk.CTkTextbox(win, wrap="word")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.insert("1.0", text)
        box.configure(state="disabled")

    def _restore(self, file_id: int) -> None:
        target = self.vm.restore_file(file_id, remove_from_vault=True)
        self._refresh_list()
        messagebox.showinfo(
            t("vault_explorer.restored_title"),
            t("vault_explorer.restored_msg", target=target),
        )

    def _delete(self, file_id: int) -> None:
        if messagebox.askyesno(
            t("vault_explorer.confirm_del_title"),
            t("vault_explorer.confirm_del_msg"),
        ):
            self.vm.delete_file(file_id)
            self._refresh_list()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    app = ctk.CTk()
    app.title("Asset Vault — Vault Explorer (Test)")
    app.geometry("900x560")

    explorer = VaultExplorerFrame(app, vault_manager=VaultManager("vault_storage_test"))
    explorer.pack(fill="both", expand=True)

    app.mainloop()