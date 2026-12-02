from pathlib import Path
import threading
from tkinter import filedialog, messagebox
import customtkinter as ctk

from core.encrypted_vault import (
    DEFAULT_VAULT_DIR,
    EncryptedVaultSession,
    create_vault,
    get_vault_dir,
    list_vaults,
    unlock_vault,
)
from core.i18n import t


class EncryptedVaultPage(ctk.CTkFrame):
    def __init__(self, parent, vault_dir: Path = DEFAULT_VAULT_DIR, **kwargs):
        super().__init__(parent, **kwargs)
        self.current_vault_name = "default"
        self.vault_dir = Path(vault_dir).resolve()
        self.session: EncryptedVaultSession | None = None
        self._busy = False
        self._items_by_index: list[dict] = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 8))

        ctk.CTkLabel(
            header,
            text=t("encrypted_vault.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.state_label = ctk.CTkLabel(
            header,
            text=t("encrypted_vault.state_locked"),
            font=("Segoe UI", 13, "bold"),
        )
        self.state_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        self.status_label = ctk.CTkLabel(
            header,
            text=t("encrypted_vault.status_vault", name=self.current_vault_name),
            font=("Consolas", 11),
        )
        self.status_label.pack(side="right", pady=(6, 0))

        # Holvin valinta (projektikohtaiset holvit eri salasanoilla)
        vault_bar = ctk.CTkFrame(self)
        vault_bar.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))

        ctk.CTkLabel(
            vault_bar,
            text=t("encrypted_vault.active_vault"),
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left", padx=(14, 8), pady=8)

        vaults = list_vaults()
        self.vault_var = ctk.StringVar(value=vaults[0] if vaults else "default")
        self.vault_menu = ctk.CTkOptionMenu(
            vault_bar,
            values=vaults,
            variable=self.vault_var,
            width=200,
            command=self._on_vault_selected,
        )
        self.vault_menu.pack(side="left", padx=(0, 8), pady=8)

        self.new_vault_btn = ctk.CTkButton(
            vault_bar,
            text=t("encrypted_vault.new_vault_btn"),
            width=165,
            command=self._on_new_vault,
        )
        self.new_vault_btn.pack(side="left", padx=(0, 8), pady=8)

        # Salasanapalkki
        auth_bar = ctk.CTkFrame(self)
        auth_bar.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        auth_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            auth_bar,
            text=t("encrypted_vault.vault_password"),
            font=("Segoe UI", 12, "bold"),
        ).grid(row=0, column=0, padx=(14, 8), pady=10, sticky="w")

        self.password_entry = ctk.CTkEntry(
            auth_bar,
            show="*",
            placeholder_text=t("encrypted_vault.passphrase_ph"),
        )
        self.password_entry.grid(row=0, column=1, padx=(0, 8), pady=10, sticky="ew")
        self.password_entry.bind("<Return>", lambda _e: self._on_unlock())

        self.unlock_btn = ctk.CTkButton(
            auth_bar,
            text=t("encrypted_vault.unlock_btn"),
            width=125,
            command=self._on_unlock,
        )
        self.unlock_btn.grid(row=0, column=2, padx=(0, 6), pady=10)

        self.lock_btn = ctk.CTkButton(
            auth_bar,
            text=t("encrypted_vault.lock_btn"),
            width=80,
            state="disabled",
            command=self._on_lock,
        )
        self.lock_btn.grid(row=0, column=3, padx=(0, 14), pady=10)

        # Suora polkurivi (tiedosto tai kansio)
        direct_bar = ctk.CTkFrame(self)
        direct_bar.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))
        direct_bar.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            direct_bar,
            text=t("encrypted_vault.direct_path"),
            font=("Segoe UI", 12, "bold"),
        ).grid(row=0, column=0, padx=(14, 8), pady=8, sticky="w")

        self.direct_path_entry = ctk.CTkEntry(
            direct_bar,
            placeholder_text=t("encrypted_vault.direct_path_ph"),
        )
        self.direct_path_entry.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ew")

        self.encrypt_direct_btn = ctk.CTkButton(
            direct_bar,
            text=t("encrypted_vault.encrypt_path_btn"),
            width=130,
            state="disabled",
            command=self._on_encrypt_direct_path,
        )
        self.encrypt_direct_btn.grid(row=0, column=2, padx=(0, 14), pady=8)

        # Sisältö- ja toimintoalue
        body = ctk.CTkFrame(self)
        body.grid(row=4, column=0, sticky="nsew", padx=20, pady=(0, 20))
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(1, weight=1)

        action_bar = ctk.CTkFrame(body, fg_color="transparent")
        action_bar.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))

        self.remove_orig_var = ctk.BooleanVar(value=False)
        self.remove_orig_chk = ctk.CTkCheckBox(
            action_bar,
            text=t("encrypted_vault.delete_originals"),
            variable=self.remove_orig_var,
            state="disabled",
        )
        self.remove_orig_chk.pack(side="left", padx=(0, 10))

        self.encrypt_file_btn = ctk.CTkButton(
            action_bar,
            text=t("encrypted_vault.encrypt_file_btn"),
            width=125,
            state="disabled",
            command=self._on_encrypt_file,
        )
        self.encrypt_file_btn.pack(side="left", padx=(0, 6))

        self.encrypt_folder_btn = ctk.CTkButton(
            action_bar,
            text=t("encrypted_vault.encrypt_folder_btn"),
            width=130,
            state="disabled",
            command=self._on_encrypt_folder,
        )
        self.encrypt_folder_btn.pack(side="left", padx=(0, 12))

        self.decrypt_index_entry = ctk.CTkEntry(action_bar, width=60, placeholder_text="#")
        self.decrypt_index_entry.pack(side="left", padx=(0, 4))

        self.decrypt_index_btn = ctk.CTkButton(
            action_bar,
            text=t("encrypted_vault.decrypt_index_btn"),
            width=90,
            state="disabled",
            command=self._on_decrypt_by_index,
        )
        self.decrypt_index_btn.pack(side="left", padx=(0, 6))

        self.decrypt_latest_btn = ctk.CTkButton(
            action_bar,
            text=t("encrypted_vault.decrypt_latest_btn"),
            width=125,
            state="disabled",
            command=self._on_decrypt_latest,
        )
        self.decrypt_latest_btn.pack(side="left", padx=(0, 6))

        self.decrypt_all_btn = ctk.CTkButton(
            action_bar,
            text=t("encrypted_vault.decrypt_all_btn"),
            width=115,
            state="disabled",
            command=self._on_decrypt_all,
        )
        self.decrypt_all_btn.pack(side="left")

        self.items_box = ctk.CTkTextbox(body, font=("Consolas", 11))
        self.items_box.grid(row=1, column=0, sticky="nsew", padx=14, pady=(4, 14))
        self.items_box.configure(state="disabled")

        self._render_locked_state()

    def _safe_ui(self, fn) -> None:
        if not self.winfo_exists():
            return
        try:
            self.after(0, lambda: fn() if self.winfo_exists() else None)
        except Exception:
            pass

    def _set_textbox(self, text: str) -> None:
        self.items_box.configure(state="normal")
        self.items_box.delete("1.0", "end")
        self.items_box.insert("1.0", text)
        self.items_box.configure(state="disabled")

    def _set_unlocked_controls(self, unlocked: bool) -> None:
        state = "normal" if (unlocked and not self._busy) else "disabled"
        has_items = unlocked and (not self._busy) and len(self._items_by_index) > 0
        self.lock_btn.configure(state="normal" if (unlocked and not self._busy) else "disabled")
        self.remove_orig_chk.configure(state=state)
        self.encrypt_direct_btn.configure(state=state)
        self.encrypt_file_btn.configure(state=state)
        self.encrypt_folder_btn.configure(state=state)
        self.decrypt_index_btn.configure(state="normal" if has_items else "disabled")
        self.decrypt_latest_btn.configure(state="normal" if has_items else "disabled")
        self.decrypt_all_btn.configure(state="normal" if has_items else "disabled")
        self.state_label.configure(
            text=t("encrypted_vault.state_unlocked") if unlocked else t("encrypted_vault.state_locked")
        )

    def _render_locked_state(self) -> None:
        self._items_by_index = []
        self._set_textbox(t("encrypted_vault.locked_box_msg", name=self.current_vault_name))

    def _on_vault_selected(self, selected_name: str) -> None:
        if self._busy:
            return
        self.current_vault_name = selected_name
        self.vault_dir = get_vault_dir(selected_name).resolve()
        self._on_lock()
        self.status_label.configure(text=t("encrypted_vault.status_selected", name=selected_name))

    def _on_new_vault(self) -> None:
        if self._busy:
            return
        name_dialog = ctk.CTkInputDialog(
            text=t("encrypted_vault.dlg_new_name_text"),
            title=t("encrypted_vault.dlg_new_name_title"),
        )
        raw_name = (name_dialog.get_input() or "").strip()
        if not raw_name:
            return

        pwd_dialog = ctk.CTkInputDialog(
            text=t("encrypted_vault.dlg_new_pwd_text", name=raw_name),
            title=t("encrypted_vault.dlg_new_pwd_title"),
        )
        pwd = pwd_dialog.get_input() or ""
        if len(pwd) < 4:
            messagebox.showwarning(
                t("encrypted_vault.msg_title"),
                t("encrypted_vault.warn_pwd_short"),
            )
            return

        try:
            session = create_vault(raw_name, pwd)
            vaults = list_vaults()
            self.vault_menu.configure(values=vaults)
            self.vault_var.set(session.vault_name)
            self.current_vault_name = session.vault_name
            self.vault_dir = session.vault_dir.resolve()
            self.session = session
            self.password_entry.delete(0, "end")
            self._refresh_list()
            self._set_unlocked_controls(True)
            self.status_label.configure(
                text=t("encrypted_vault.status_created", name=session.vault_name)
            )
        except Exception as exc:
            messagebox.showerror(t("encrypted_vault.msg_title"), str(exc))

    def _on_unlock(self) -> None:
        if self._busy:
            return
        pwd = self.password_entry.get()
        try:
            self.session = unlock_vault(
                pwd,
                vault_dir=self.vault_dir,
                vault_name=self.current_vault_name,
            )
            self._refresh_list()
            self._set_unlocked_controls(True)
            self.status_label.configure(
                text=t("encrypted_vault.status_unlocked", name=self.current_vault_name)
            )
        except Exception as exc:
            self.session = None
            self._set_unlocked_controls(False)
            self._render_locked_state()
            self.status_label.configure(text=t("encrypted_vault.status_unlock_err", exc=exc))
            messagebox.showerror(t("encrypted_vault.msg_title"), str(exc))

    def _on_lock(self) -> None:
        if self._busy:
            return
        self.session = None
        self.password_entry.delete(0, "end")
        self._set_unlocked_controls(False)
        self.status_label.configure(
            text=t("encrypted_vault.status_locked", name=self.current_vault_name)
        )
        self._render_locked_state()

    def _start_encrypt_target(self, target_path: str) -> None:
        if not self.session or self._busy:
            return
        p = Path(target_path.strip().strip('"'))
        if not p.exists():
            self.status_label.configure(text=t("encrypted_vault.status_path_not_found", path=p))
            return

        remove_orig = bool(self.remove_orig_var.get())
        session = self.session
        self._busy = True
        self._set_unlocked_controls(True)
        self.status_label.configure(text=t("encrypted_vault.status_encrypting", name=p.name))

        def worker() -> None:
            try:
                if p.is_dir():
                    recs = session.encrypt_folder(p, remove_originals=remove_orig)
                    msg = t("encrypted_vault.status_encrypted_folder", name=p.name, count=len(recs))
                else:
                    rec = session.encrypt_file(p, remove_original=remove_orig)
                    msg = t("encrypted_vault.status_encrypted_file", name=rec["original_name"])

                def _done() -> None:
                    self._busy = False
                    self._refresh_list()
                    self._set_unlocked_controls(True)
                    self.status_label.configure(text=msg)

                self._safe_ui(_done)
            except Exception as exc:

                def _err(err_msg=str(exc)) -> None:
                    self._busy = False
                    self._set_unlocked_controls(True)
                    self.status_label.configure(text=t("encrypted_vault.status_encrypt_err", err=err_msg))

                self._safe_ui(_err)

        threading.Thread(target=worker, daemon=True).start()

    def _on_encrypt_direct_path(self) -> None:
        self._start_encrypt_target(self.direct_path_entry.get())

    def _on_encrypt_file(self) -> None:
        if not self.session or self._busy:
            return
        selected = filedialog.askopenfilename(title=t("encrypted_vault.dlg_select_file"))
        if selected:
            self._start_encrypt_target(selected)

    def _on_encrypt_folder(self) -> None:
        if not self.session or self._busy:
            return
        selected = filedialog.askdirectory(title=t("encrypted_vault.dlg_select_folder"))
        if selected:
            self._start_encrypt_target(selected)

    def _decrypt_item_async(self, item: dict) -> None:
        if not self.session or self._busy:
            return
        out_dir = filedialog.askdirectory(title=t("encrypted_vault.dlg_select_dest_file"))
        if not out_dir:
            return

        item_id = str(item.get("id", ""))
        session = self.session
        self._busy = True
        self._set_unlocked_controls(True)
        self.status_label.configure(
            text=t("encrypted_vault.status_decrypting", name=item.get("original_name", "item"))
        )

        def worker() -> None:
            try:
                out_file = session.decrypt_item(item_id, out_dir)

                def _done() -> None:
                    self._busy = False
                    self._set_unlocked_controls(True)
                    self.status_label.configure(text=t("encrypted_vault.status_decrypted", path=out_file))

                self._safe_ui(_done)
            except Exception as exc:

                def _err(err_msg=str(exc)) -> None:
                    self._busy = False
                    self._set_unlocked_controls(True)
                    self.status_label.configure(text=t("encrypted_vault.status_decrypt_err", err=err_msg))

                self._safe_ui(_err)

        threading.Thread(target=worker, daemon=True).start()

    def _on_decrypt_by_index(self) -> None:
        raw = self.decrypt_index_entry.get().strip()
        try:
            idx = int(raw) - 1
            if idx < 0 or idx >= len(self._items_by_index):
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                t("encrypted_vault.msg_title"),
                t("encrypted_vault.warn_invalid_idx", max_idx=len(self._items_by_index)),
            )
            return
        self._decrypt_item_async(self._items_by_index[idx])

    def _on_decrypt_latest(self) -> None:
        if not self._items_by_index:
            return
        self._decrypt_item_async(self._items_by_index[-1])

    def _on_decrypt_all(self) -> None:
        if not self.session or self._busy or not self._items_by_index:
            return
        out_dir = filedialog.askdirectory(title=t("encrypted_vault.dlg_select_dest_all"))
        if not out_dir:
            return

        session = self.session
        self._busy = True
        self._set_unlocked_controls(True)
        self.status_label.configure(text=t("encrypted_vault.status_decrypting_all"))

        def worker() -> None:
            try:
                restored = session.decrypt_all(out_dir)

                def _done() -> None:
                    self._busy = False
                    self._set_unlocked_controls(True)
                    self.status_label.configure(
                        text=t("encrypted_vault.status_decrypted_all", count=len(restored), out_dir=out_dir)
                    )

                self._safe_ui(_done)
            except Exception as exc:

                def _err(err_msg=str(exc)) -> None:
                    self._busy = False
                    self._set_unlocked_controls(True)
                    self.status_label.configure(text=t("encrypted_vault.status_decrypt_err", err=err_msg))

                self._safe_ui(_err)

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_list(self) -> None:
        if not self.session:
            self._render_locked_state()
            return

        manifest = self.session.load_manifest()
        items = manifest.get("items", [])
        self._items_by_index = list(items) if isinstance(items, list) else []

        if not self._items_by_index:
            self._set_textbox(t("encrypted_vault.empty_box_msg"))
            return

        lines = [
            f"[{i + 1}] {rec.get('relative_path') or rec.get('original_name')} ({int(rec.get('size', 0) or 0):,} B)"
            for i, rec in enumerate(self._items_by_index)
        ]
        self._set_textbox("\n".join(lines))