from collections.abc import Callable
import threading
import customtkinter as ctk

from core.ai_hub import AIHubError, AIHubManager
from core.database import Database
from core.i18n import t
from core.key_vault import KeyVaultManager


class AIHubPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        db: Database | None = None,
        vault: KeyVaultManager | None = None,
        on_navigate: Callable[[str], None] | None = None,
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self.vault = vault
        self.on_navigate = on_navigate
        self.ai = AIHubManager(vault=self.vault)
        self.history: list[dict[str, str]] = []
        self._busy = False

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 8))

        ctk.CTkLabel(
            header,
            text=t("ai_hub.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.status_badge = ctk.CTkLabel(
            header,
            text=t("ai_hub.status_checking"),
            font=("Segoe UI", 12, "bold"),
            fg_color="#1F2937",
            corner_radius=12,
            padx=12,
            pady=4,
        )
        self.status_badge.pack(side="left", padx=(12, 0))

        ctk.CTkButton(
            header,
            text=t("ai_hub.clear_chat"),
            width=115,
            command=self._clear_chat,
        ).pack(side="right")

        if self.on_navigate is not None:
            ctk.CTkButton(
                header,
                text=t("ai_hub.ai_settings"),
                width=120,
                command=lambda: self.on_navigate("settings"),
            ).pack(side="right", padx=(0, 8))

        # Pikatoiminnot
        quick_bar = ctk.CTkFrame(self)
        quick_bar.pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkLabel(
            quick_bar,
            text=t("ai_hub.quick_prompts"),
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left", padx=(14, 10), pady=8)

        ctk.CTkButton(
            quick_bar,
            text=t("ai_hub.analyze_security"),
            width=175,
            command=self._quick_security_analysis,
        ).pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkButton(
            quick_bar,
            text=t("ai_hub.cleanup_tips"),
            width=165,
            command=self._quick_cleanup_tips,
        ).pack(side="left", padx=(0, 8), pady=8)

        if self.on_navigate is not None:
            ctk.CTkButton(
                quick_bar,
                text=t("ai_hub.open_key_vault"),
                width=140,
                command=lambda: self.on_navigate("key_vault"),
            ).pack(side="right", padx=12, pady=8)

        # Chat-näkymä
        self.chat_box = ctk.CTkTextbox(
            self,
            font=("Segoe UI", 13),
            wrap="word",
        )
        self.chat_box.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        self.chat_box.configure(state="disabled")

        # Syöttörivi
        input_row = ctk.CTkFrame(self, fg_color="transparent")
        input_row.pack(fill="x", padx=20, pady=(0, 20))
        input_row.grid_columnconfigure(0, weight=1)

        self.prompt_entry = ctk.CTkEntry(
            input_row,
            placeholder_text=t("ai_hub.input_placeholder"),
            height=40,
        )
        self.prompt_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.prompt_entry.bind("<Return>", lambda _e: self._on_send())

        self.send_btn = ctk.CTkButton(
            input_row,
            text=t("ai_hub.send_btn"),
            width=115,
            height=40,
            command=self._on_send,
        )
        self.send_btn.grid(row=0, column=1)

        self._append_system(t("ai_hub.ready_msg"))
        self.refresh_status()

    def on_show(self) -> None:
        self.refresh_status()

    def refresh_status(self) -> None:
        if not self.winfo_exists():
            return
        text, color = self.ai.get_status()
        self.status_badge.configure(text=text, text_color=color)

    def _append_text(self, prefix: str, message: str) -> None:
        if not self.winfo_exists():
            return
        self.chat_box.configure(state="normal")
        self.chat_box.insert("end", f"{prefix}\n{message}\n\n")
        self.chat_box.see("end")
        self.chat_box.configure(state="disabled")

    def _append_system(self, message: str) -> None:
        self._append_text(t("ai_hub.prefix_system"), message)

    def _clear_chat(self) -> None:
        self.history.clear()
        self.chat_box.configure(state="normal")
        self.chat_box.delete("1.0", "end")
        self.chat_box.configure(state="disabled")
        self._append_system(t("ai_hub.chat_cleared"))

    def _quick_security_analysis(self) -> None:
        stats = dict(self.db.get_dashboard_stats())
        vault_state = t("ai_hub.vault_not_created")
        if self.vault is not None and self.vault.exists:
            vault_state = (
                t("ai_hub.vault_unlocked")
                if self.vault.is_unlocked
                else t("ai_hub.vault_locked")
            )

        prompt = t(
            "ai_hub.security_prompt",
            vault_state=vault_state,
            protected=stats.get("protected", 0),
            indexed=stats.get("indexed", 0),
            duplicates=stats.get("duplicates", 0),
            projects=stats.get("projects", 0),
        )
        self._send_prompt(prompt)

    def _quick_cleanup_tips(self) -> None:
        stats = dict(self.db.get_dashboard_stats())
        prompt = t(
            "ai_hub.cleanup_prompt",
            images=stats.get("images", 0),
            scripts=stats.get("scripts", 0),
            duplicates=stats.get("duplicates", 0),
            indexed=stats.get("indexed", 0),
        )
        self._send_prompt(prompt)

    def _on_send(self) -> None:
        prompt = self.prompt_entry.get().strip()
        if not prompt or self._busy:
            return
        self.prompt_entry.delete(0, "end")
        self._send_prompt(prompt)

    def _send_prompt(self, prompt: str) -> None:
        if self._busy:
            return
        self._busy = True
        self.send_btn.configure(state="disabled", text=t("ai_hub.thinking_btn"))
        self.status_badge.configure(text=t("ai_hub.status_thinking"), text_color="#E0A800")
        self._append_text(t("ai_hub.prefix_you"), prompt)

        history_snapshot = list(self.history[-10:])

        def _worker() -> None:
            try:
                reply = self.ai.send_message(prompt, history=history_snapshot)
                self.after(0, lambda r=reply: self._on_reply_ok(prompt, r))
            except AIHubError as exc:
                self.after(0, lambda msg=str(exc): self._on_reply_error(msg))
            except Exception as exc:
                self.after(
                    0,
                    lambda msg=t("ai_hub.unexpected_error", exc=exc): self._on_reply_error(msg),
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_reply_ok(self, prompt: str, reply: str) -> None:
        self._busy = False
        self.history.append({"role": "user", "content": prompt})
        self.history.append({"role": "assistant", "content": reply})
        cfg = self.ai.get_config()
        self._append_text(
            t("ai_hub.prefix_ai", provider=cfg["provider"], model=cfg["model"]),
            reply,
        )
        if self.winfo_exists():
            self.send_btn.configure(state="normal", text=t("ai_hub.send_btn"))
            self.refresh_status()

    def _on_reply_error(self, error_msg: str) -> None:
        self._busy = False
        self._append_text(t("ai_hub.prefix_error"), error_msg)
        if self.winfo_exists():
            self.send_btn.configure(state="normal", text=t("ai_hub.send_btn"))
            self.refresh_status()