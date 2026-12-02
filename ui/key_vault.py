from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from core.i18n import t
from core.key_vault import CATEGORIES, KeyVaultManager, generate_password

CLIPBOARD_CLEAR_MS = 25_000


class KeyVaultPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        vault=None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        self.vault = vault or KeyVaultManager()
        self.search_var = ctk.StringVar(value="")
        self._all_label = t("key_vault.filter_all")
        self.category_var = ctk.StringVar(value=self._all_label)
        self._revealed_ids: set[str] = set()
        self._clipboard_after_id: str | None = None
        self._last_copied: str = ""

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=t("key_vault.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.status_label = ctk.CTkLabel(
            header,
            text=t("key_vault.state_locked"),
            font=("Segoe UI", 12),
            text_color="#9AA4B2",
        )
        self.status_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        self.lock_btn = ctk.CTkButton(
            header,
            text=t("key_vault.lock_btn"),
            width=130,
            fg_color="#8B2635",
            hover_color="#A83244",
            command=self._lock_vault,
        )
        self.add_btn = ctk.CTkButton(
            header,
            text=t("key_vault.add_entry_btn"),
            width=130,
            command=lambda: self._open_entry_dialog(None),
        )

        # Vaihtuva sisältöalue (lukittu tai avattu)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 20))
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(1, weight=1)

        self._render_view()

    def _clear_body(self) -> None:
        for w in self.body.winfo_children():
            w.destroy()

    def _render_view(self) -> None:
        self._clear_body()
        if not self.vault.is_unlocked:
            self.lock_btn.pack_forget()
            self.add_btn.pack_forget()
            self.status_label.configure(
                text=t("key_vault.state_locked_aes") if self.vault.exists else t("key_vault.state_not_init"),
                text_color="#E0A800",
            )
            self._render_locked_view()
        else:
            self.lock_btn.pack(side="right", padx=(8, 0))
            self.add_btn.pack(side="right")
            self.status_label.configure(text=t("key_vault.state_unlocked"), text_color="#3FB950")
            self._render_unlocked_view()

    def _render_locked_view(self) -> None:
        card = ctk.CTkFrame(self.body)
        card.grid(row=0, column=0, pady=40, padx=40, sticky="n")
        card.grid_columnconfigure(0, weight=1)

        is_new = not self.vault.exists
        title = t("key_vault.create_pw_title") if is_new else t("key_vault.unlock_title")
        subtitle = (
            t("key_vault.create_pw_subtitle")
            if is_new
            else t("key_vault.unlock_subtitle")
        )

        ctk.CTkLabel(card, text=title, font=("Segoe UI", 18, "bold")).grid(
            row=0, column=0, padx=24, pady=(22, 4)
        )
        ctk.CTkLabel(card, text=subtitle, font=("Segoe UI", 12), text_color="#9AA4B2").grid(
            row=1, column=0, padx=24, pady=(0, 14)
        )

        pw_var = ctk.StringVar()
        pw_entry = ctk.CTkEntry(
            card,
            textvariable=pw_var,
            show="•",
            width=320,
            placeholder_text=t("key_vault.pw_placeholder"),
        )
        pw_entry.grid(row=2, column=0, padx=24, pady=6)

        confirm_var = ctk.StringVar()
        if is_new:
            confirm_entry = ctk.CTkEntry(
                card,
                textvariable=confirm_var,
                show="•",
                width=320,
                placeholder_text=t("key_vault.confirm_pw_placeholder"),
            )
            confirm_entry.grid(row=3, column=0, padx=24, pady=6)

        def submit(_event=None) -> None:
            pw = pw_var.get()
            if is_new:
                if len(pw) < 6:
                    messagebox.showwarning(
                        t("key_vault.warn_too_short_title"),
                        t("key_vault.warn_too_short_msg"),
                    )
                    return
                if pw != confirm_var.get():
                    messagebox.showwarning(
                        t("key_vault.warn_mismatch_title"),
                        t("key_vault.warn_mismatch_msg"),
                    )
                    return
                try:
                    self.vault.create_vault(pw)
                except Exception as exc:
                    messagebox.showerror(t("key_vault.err_title"), str(exc))
                    return
            else:
                try:
                    ok = self.vault.unlock(pw)
                except Exception as exc:
                    messagebox.showerror(t("key_vault.err_title"), str(exc))
                    return
                if not ok:
                    messagebox.showerror(
                        t("key_vault.err_denied_title"),
                        t("key_vault.err_wrong_pw"),
                    )
                    pw_var.set("")
                    return
            self._render_view()

        pw_entry.bind("<Return>", submit)
        if is_new:
            confirm_entry.bind("<Return>", submit)

        ctk.CTkButton(
            card,
            text=t("key_vault.create_vault_btn") if is_new else t("key_vault.unlock_btn"),
            width=180,
            command=submit,
        ).grid(row=4, column=0, padx=24, pady=(12, 22))

        pw_entry.focus_set()

    def _render_unlocked_view(self) -> None:
        # Suodatinpalkki
        bar = ctk.CTkFrame(self.body, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        bar.grid_columnconfigure(0, weight=1)

        search_entry = ctk.CTkEntry(
            bar,
            textvariable=self.search_var,
            placeholder_text=t("key_vault.search_placeholder"),
        )
        search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        search_entry.bind("<KeyRelease>", lambda _e: self._render_entries())

        cat_menu = ctk.CTkOptionMenu(
            bar,
            values=[self._all_label, *CATEGORIES],
            variable=self.category_var,
            width=160,
            command=lambda _v: self._render_entries(),
        )
        cat_menu.grid(row=0, column=1)

        # Lista
        self.list_scroll = ctk.CTkScrollableFrame(self.body)
        self.list_scroll.grid(row=1, column=0, sticky="nsew")
        self.list_scroll.grid_columnconfigure(0, weight=1)

        self._render_entries()

    def _render_entries(self) -> None:
        for w in self.list_scroll.winfo_children():
            w.destroy()

        selected_cat = self.category_var.get()
        cat_filter = "All" if selected_cat == self._all_label else selected_cat

        entries = self.vault.list_entries(
            category=cat_filter,
            query=self.search_var.get(),
        )

        if not entries:
            ctk.CTkLabel(
                self.list_scroll,
                text=t("key_vault.empty_list"),
                font=("Segoe UI", 12),
                text_color="#9AA4B2",
            ).grid(row=0, column=0, padx=12, pady=20, sticky="w")
            return

        for idx, entry in enumerate(entries):
            eid = entry["id"]
            revealed = eid in self._revealed_ids

            card = ctk.CTkFrame(self.list_scroll)
            card.grid(row=idx, column=0, sticky="ew", pady=4)
            card.grid_columnconfigure(0, weight=1)

            cat_txt = entry.get("category") or t("key_vault.other")
            title_txt = entry.get("title") or t("key_vault.untitled")
            header_text = f"[{cat_txt}]  {title_txt}"
            ctk.CTkLabel(
                card,
                text=header_text,
                font=("Segoe UI", 13, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 2))

            meta_parts: list[str] = []

            if entry.get("username"):
                meta_parts.append(t("key_vault.meta_user", user=entry["username"]))

            if entry.get("url"):
                meta_parts.append(t("key_vault.meta_url", url=entry["url"]))

            tags = entry.get("tags", [])
            if tags:
                meta_parts.append(t("key_vault.meta_tags", tags=", ".join(tags)))

            if meta_parts:
                ctk.CTkLabel(
                    card,
                    text="   •   ".join(meta_parts),
                    font=("Consolas", 11),
                    text_color="#9AA4B2",
                    anchor="w",
                ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 2))

            secret_val = entry.get("secret", "")
            if revealed:
                display_secret = secret_val if secret_val else t("key_vault.secret_empty")
            else:
                lines = [ln for ln in secret_val.splitlines() if ln.strip()]
                display_secret = (
                    t("key_vault.secret_lines", count=len(lines))
                    if len(lines) > 1
                    else t("key_vault.secret_masked")
                )

            ctk.CTkLabel(
                card,
                text=display_secret,
                font=("Consolas", 11),
                justify="left",
                anchor="w",
            ).grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 8))

            # Napit oikealla
            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.grid(row=0, column=1, rowspan=3, padx=(6, 10), pady=8)

            ctk.CTkButton(
                btns,
                text=t("key_vault.copy_btn"),
                width=68,
                height=26,
                command=lambda s=secret_val, ttl=entry.get("title", ""): self._copy_secret(s, ttl),
            ).pack(side="left", padx=3)

            ctk.CTkButton(
                btns,
                text=t("key_vault.hide_btn") if revealed else t("key_vault.show_btn"),
                width=68,
                height=26,
                command=lambda i=eid: self._toggle_reveal(i),
            ).pack(side="left", padx=3)

            ctk.CTkButton(
                btns,
                text=t("key_vault.edit_btn"),
                width=68,
                height=26,
                command=lambda e=entry: self._open_entry_dialog(e),
            ).pack(side="left", padx=3)

            ctk.CTkButton(
                btns,
                text=t("key_vault.delete_btn"),
                width=70,
                height=26,
                fg_color="#8B2635",
                hover_color="#A83244",
                command=lambda i=eid, ttl=entry.get("title", ""): self._delete_entry(i, ttl),
            ).pack(side="left", padx=3)

    def _toggle_reveal(self, entry_id: str) -> None:
        if entry_id in self._revealed_ids:
            self._revealed_ids.remove(entry_id)
        else:
            self._revealed_ids.add(entry_id)
        self._render_entries()

    def _copy_secret(self, secret: str, title: str) -> None:
        if not secret:
            return
        self.clipboard_clear()
        self.clipboard_append(secret)
        self.update()
        self._last_copied = secret
        self.status_label.configure(
            text=t("key_vault.copied_status", title=title),
            text_color="#58A6FF",
        )
        if self._clipboard_after_id is not None:
            try:
                self.after_cancel(self._clipboard_after_id)
            except Exception:
                pass
        self._clipboard_after_id = self.after(CLIPBOARD_CLEAR_MS, self._clear_clipboard_if_unchanged)

    def _clear_clipboard_if_unchanged(self) -> None:
        self._clipboard_after_id = None
        try:
            current = self.clipboard_get()
        except Exception:
            return
        if current == self._last_copied:
            self.clipboard_clear()
            self._last_copied = ""
            if self.vault.is_unlocked and self.winfo_exists():
                self.status_label.configure(
                    text=t("key_vault.state_clipboard_cleared"),
                    text_color="#3FB950",
                )

    def _lock_vault(self) -> None:
        self._revealed_ids.clear()
        self.vault.lock()
        self._render_view()

    def _delete_entry(self, entry_id: str, title: str) -> None:
        if not messagebox.askyesno(
            t("key_vault.confirm_del_title"),
            t("key_vault.confirm_del_msg", title=title),
        ):
            return
        self.vault.delete_entry(entry_id)
        self._revealed_ids.discard(entry_id)
        self._render_entries()

    def _open_entry_dialog(self, existing: dict | None) -> None:
        win = ctk.CTkToplevel(self)
        win.title(t("key_vault.dlg_edit_title") if existing else t("key_vault.dlg_add_title"))
        win.geometry("540x610")
        win.minsize(500, 580)
        win.after(50, win.lift)
        win.transient(self.winfo_toplevel())
        win.grab_set()
        win.grid_columnconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(win)
        scroll.grid(row=0, column=0, sticky="nsew")

        scroll.grid_columnconfigure(0, weight=1)

        cat_var = ctk.StringVar(value=existing.get("category", "API Keys") if existing else "API Keys")
        title_var = ctk.StringVar(value=existing.get("title", "") if existing else "")
        user_var = ctk.StringVar(value=existing.get("username", "") if existing else "")
        url_var = ctk.StringVar(value=existing.get("url", "") if existing else "")
        tags_var = ctk.StringVar(
            value=", ".join(existing.get("tags", []))
            if existing else ""
        )

        ctk.CTkLabel(scroll, text=t("key_vault.lbl_category"), anchor="w").grid(
            row=0, column=0, sticky="ew", padx=16, pady=(12, 2)
        )
        ctk.CTkOptionMenu(scroll, values=CATEGORIES, variable=cat_var).grid(
            row=1, column=0, sticky="ew", padx=16, pady=(0, 8)
        )

        ctk.CTkLabel(scroll, text=t("key_vault.lbl_service_title"), anchor="w").grid(
            row=2, column=0, sticky="ew", padx=16, pady=(4, 2)
        )
        ctk.CTkEntry(
            scroll,
            textvariable=title_var,
            placeholder_text=t("key_vault.ph_service_title"),
        ).grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 8))

        ctk.CTkLabel(scroll, text=t("key_vault.lbl_username"), anchor="w").grid(
            row=4, column=0, sticky="ew", padx=16, pady=(4, 2)
        )
        ctk.CTkEntry(scroll, textvariable=user_var).grid(
            row=5, column=0, sticky="ew", padx=16, pady=(0, 8)
        )

        ctk.CTkLabel(scroll, text=t("key_vault.lbl_url"), anchor="w").grid(
            row=6, column=0, sticky="ew", padx=16, pady=(4, 2)
        )
        ctk.CTkEntry(scroll, textvariable=url_var).grid(
            row=7, column=0, sticky="ew", padx=16, pady=(0, 8)
        )

        ctk.CTkLabel(scroll, text=t("key_vault.lbl_tags"), anchor="w").grid(
            row=8, column=0, sticky="ew", padx=16, pady=(4, 2)
        )
        ctk.CTkEntry(
            scroll,
            textvariable=tags_var,
            placeholder_text=t("key_vault.ph_tags"),
        ).grid(row=9, column=0, sticky="ew", padx=16, pady=(0, 8))

        secret_hdr = ctk.CTkFrame(win, fg_color="transparent")
        secret_hdr.grid(row=10, column=0, sticky="ew", padx=16, pady=(4, 2))
        secret_hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(secret_hdr, text=t("key_vault.lbl_secret"), anchor="w").grid(
            row=0, column=0, sticky="w"
        )

        secret_box = ctk.CTkTextbox(win, height=110, font=("Consolas", 11))
        secret_box.grid(row=11, column=0, sticky="ew", padx=16, pady=(0, 8))
        if existing and existing.get("secret"):
            secret_box.insert("1.0", existing["secret"])

        def fill_generated() -> None:
            secret_box.delete("1.0", "end")
            secret_box.insert("1.0", generate_password(20))

        ctk.CTkButton(
            secret_hdr,
            text=t("key_vault.gen_pw_btn"),
            width=140,
            height=24,
            command=fill_generated,
        ).grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(win, text=t("key_vault.lbl_notes"), anchor="w").grid(
            row=12, column=0, sticky="ew", padx=16, pady=(4, 2)
        )
        notes_box = ctk.CTkTextbox(win, height=60, font=("Segoe UI", 11))
        notes_box.grid(row=13, column=0, sticky="ew", padx=16, pady=(0, 12))
        if existing and existing.get("notes"):
            notes_box.insert("1.0", existing["notes"])

        def save() -> None:
            title = title_var.get().strip()
            secret = secret_box.get("1.0", "end-1c").strip()
            notes = notes_box.get("1.0", "end-1c").strip()
            tags = [
                tag.strip()
                for tag in tags_var.get().split(",")
                if tag.strip()
            ]

            if not title:
                messagebox.showwarning(
                    t("key_vault.warn_no_title_title"),
                    t("key_vault.warn_no_title_msg"),
                )
                return
            if existing:
                self.vault.update_entry(
                    existing["id"],
                    category=cat_var.get(),
                    title=title,
                    username=user_var.get().strip(),
                    secret=secret,
                    url=url_var.get().strip(),
                    notes=notes,
                )
            else:
                self.vault.add_entry(
                    category=cat_var.get(),
                    title=title,
                    username=user_var.get().strip(),
                    secret=secret,
                    url=url_var.get().strip(),
                    notes=notes,
                    tags=tags,
                )
            win.destroy()
            self._render_entries()

        ctk.CTkButton(win, text=t("key_vault.save_btn"), width=160, command=save).grid(
            row=14, column=0, pady=(0, 14)
        )