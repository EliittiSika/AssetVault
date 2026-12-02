import json
from pathlib import Path
from tkinter import filedialog, messagebox
import customtkinter as ctk

from core.database import Database
from core.encrypted_vault import change_vault_password, list_vaults
from core.i18n import t
from core.key_vault import KeyVaultManager
from core.paths import DATA_DIR
from core.password_vault import (
    PasswordVaultSession,
    change_master_password,
    get_windows_username,
    load_user_profile,
    save_user_profile,
    unlock_password_vault,
)
from core.scheduler import (
    load_schedule_settings,
    run_vault_backup,
    save_schedule_settings,
)

DEFAULT_SETTINGS_PATH = DATA_DIR / "settings.json"

AI_PROVIDERS = [
    "gemini",
    "openai",
    "claude",
    "github_models",
    "ollama",
]

AI_PROVIDER_DEFAULTS: dict[str, tuple[str, str]] = {
    "gemini": ("gemini-flash-lite-latest", ""),
    "openai": ("gpt-4o-mini", ""),
    "claude": ("claude-3-5-sonnet-latest", ""),
    "github_models": ("openai/gpt-4o-mini", "https://models.github.ai/inference"),
    "ollama": ("llama3.2", "http://localhost:11434/v1"),
}

DEFAULT_SETTINGS: dict[str, str] = {
    "appearance_mode": "dark",
    "default_scan_folder": "",
    "language": "en",
    "ai_provider": "gemini",
    "ai_model": "gemini-2.5-flash",
    "ai_base_url": "",
}


def load_settings(settings_path: Path = DEFAULT_SETTINGS_PATH) -> dict[str, str]:
    """Lukee asetukset data/settings.json-tiedostosta ja täydentää oletusarvoilla."""
    merged = dict(DEFAULT_SETTINGS)
    if not settings_path.exists():
        return merged

    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return merged

    if isinstance(raw, dict):
        for key in DEFAULT_SETTINGS:
            val = raw.get(key)
            if isinstance(val, str):
                cleaned = val.strip()
                if cleaned or key in {"ai_base_url", "default_scan_folder"}:
                    merged[key] = cleaned

    if merged["appearance_mode"].lower() not in {"dark", "light"}:
        merged["appearance_mode"] = "dark"

    if merged["language"].lower() not in {"fi", "en"}:
        merged["language"] = "en"

    if merged["ai_provider"].lower() not in AI_PROVIDERS:
        merged["ai_provider"] = "gemini"

    return merged


def save_settings(
    settings: dict[str, str],
    settings_path: Path = DEFAULT_SETTINGS_PATH,
) -> None:
    """Tallentaa asetukset data/settings.json-tiedostoon."""
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    current = load_settings(settings_path)
    current.update(settings)
    payload = {
        "appearance_mode": current.get("appearance_mode", "dark").lower(),
        "default_scan_folder": current.get("default_scan_folder", "").strip(),
        "language": current.get("language", "en").lower(),
        "ai_provider": current.get("ai_provider", "gemini").lower(),
        "ai_model": current.get("ai_model", "gemini-2.5-flash").strip(),
        "ai_base_url": current.get("ai_base_url", "").strip(),
    }
    settings_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


class SettingsPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        settings_path: Path = DEFAULT_SETTINGS_PATH,
        on_settings_saved=None,
        task_manager=None,
        vault: KeyVaultManager | None = None,
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self.settings_path = Path(settings_path)
        self.on_settings_saved = on_settings_saved
        self.task_manager = task_manager
        self.vault = vault
        self.db = Database()
        self.pw_session: PasswordVaultSession | None = None
        self._pw_entries: list[dict[str, str]] = []

        current = load_settings(self.settings_path)
        sched = load_schedule_settings()
        profile = load_user_profile()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        # Otsikko
        header = ctk.CTkFrame(scroll, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        ctk.CTkLabel(
            header,
            text=t("settings.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        # --- KORTTI 1: Yleiset asetukset ---
        card = ctk.CTkFrame(scroll)
        card.grid(row=1, column=0, sticky="ew", padx=20, pady=8)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card, text=t("settings.appearance_mode"), font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, sticky="w", padx=20, pady=(16, 8)
        )
        self.mode_var = ctk.StringVar(value=current["appearance_mode"].lower())
        ctk.CTkOptionMenu(
            card,
            values=["dark", "light"],
            variable=self.mode_var,
            width=160,
            command=self._on_mode_changed,
        ).grid(row=0, column=1, sticky="w", padx=20, pady=(16, 8))

        ctk.CTkLabel(card, text=t("settings.language"), font=("Segoe UI", 14, "bold")).grid(
            row=1, column=0, sticky="w", padx=20, pady=8
        )
        lang_row = ctk.CTkFrame(card, fg_color="transparent")
        lang_row.grid(row=1, column=1, sticky="w", padx=20, pady=8)

        self.lang_var = ctk.StringVar(value=current["language"])
        ctk.CTkOptionMenu(
            lang_row,
            values=["en", "fi"],
            variable=self.lang_var,
            width=160,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            lang_row,
            text=t("settings.apply_btn"),
            width=85,
            command=self._on_save,
        ).pack(side="left")

        ctk.CTkLabel(card, text=t("settings.default_scan_folder"), font=("Segoe UI", 14, "bold")).grid(
            row=2, column=0, sticky="w", padx=20, pady=8
        )
        folder_row = ctk.CTkFrame(card, fg_color="transparent")
        folder_row.grid(row=2, column=1, sticky="ew", padx=20, pady=8)
        folder_row.grid_columnconfigure(0, weight=1)

        self.folder_entry = ctk.CTkEntry(folder_row, placeholder_text=t("settings.default_scan_ph"))
        self.folder_entry.insert(0, current["default_scan_folder"])
        self.folder_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            folder_row,
            text=t("settings.browse_btn"),
            width=100,
            command=self._on_browse_folder,
        ).grid(row=0, column=1)

        action_row = ctk.CTkFrame(card, fg_color="transparent")
        action_row.grid(row=3, column=0, columnspan=2, sticky="ew", padx=20, pady=(12, 16))

        self.status_label = ctk.CTkLabel(action_row, text="", font=("Segoe UI", 12))
        self.status_label.pack(side="left")

        ctk.CTkButton(
            action_row,
            text=t("settings.save_general_btn"),
            width=185,
            command=self._on_save,
        ).pack(side="right")

        # --- KORTTI 1B: Projektien salasanapakotus ---
        sec_card = ctk.CTkFrame(scroll)
        sec_card.grid(row=2, column=0, sticky="ew", padx=20, pady=8)
        sec_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            sec_card,
            text=t("settings.proj_sec_title"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(14, 4))

        self.req_proj_pwd_var = ctk.BooleanVar(
            value=self.db.is_project_password_required()
        )
        sec_row = ctk.CTkFrame(sec_card, fg_color="transparent")
        sec_row.grid(row=1, column=0, sticky="ew", padx=20, pady=(4, 14))

        self.req_proj_pwd_switch = ctk.CTkSwitch(
            sec_row,
            text=t("settings.req_proj_pwd_switch"),
            variable=self.req_proj_pwd_var,
            command=self._on_toggle_project_password,
        )
        self.req_proj_pwd_switch.pack(side="left")

        self.req_proj_pwd_status = ctk.CTkLabel(
            sec_row,
            text=t("settings.req_proj_pwd_on") if self.req_proj_pwd_var.get() else t("settings.req_proj_pwd_off"),
            font=("Segoe UI", 12),
        )
        self.req_proj_pwd_status.pack(side="right")

        # --- KORTTI 2: Tausta-ajot, pilviohitus & lepoajan ajot ---
        bg_card = ctk.CTkFrame(scroll)
        bg_card.grid(row=3, column=0, sticky="ew", padx=20, pady=8)
        bg_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            bg_card,
            text=t("settings.bg_title"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 4))

        ctk.CTkLabel(
            bg_card,
            text=t("settings.bg_desc"),
            font=("Segoe UI", 12),
            text_color=("gray35", "gray70"),
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 8))

        any_auto_on = (
            bool(sched.get("weekly_enabled", False))
            or bool(sched.get("active_project_enabled", False))
            or bool(sched.get("background_duplicates_enabled", False))
        )
        self.pause_auto_var = ctk.BooleanVar(value=not any_auto_on)
        self.skip_placeholders_var = ctk.BooleanVar(
            value=bool(sched.get("skip_cloud_placeholders", True))
        )
        self.backup_enabled_var = ctk.BooleanVar(
            value=bool(sched.get("backup_enabled", True))
        )

        ctk.CTkCheckBox(
            bg_card,
            text=t("settings.pause_auto_chk"),
            variable=self.pause_auto_var,
        ).grid(row=2, column=0, sticky="w", padx=20, pady=4)

        ctk.CTkCheckBox(
            bg_card,
            text=t("settings.skip_placeholders_chk"),
            variable=self.skip_placeholders_var,
        ).grid(row=3, column=0, sticky="w", padx=20, pady=4)

        ctk.CTkCheckBox(
            bg_card,
            text=t("settings.backup_before_dup_chk"),
            variable=self.backup_enabled_var,
        ).grid(row=4, column=0, sticky="w", padx=20, pady=4)

        bg_action_row = ctk.CTkFrame(bg_card, fg_color="transparent")
        bg_action_row.grid(row=5, column=0, sticky="ew", padx=20, pady=(12, 16))

        auto_state_txt = t("settings.bg_paused") if not any_auto_on else t("settings.bg_enabled")
        self.bg_status_label = ctk.CTkLabel(
            bg_action_row,
            text=t("settings.bg_status", state=auto_state_txt),
            font=("Segoe UI", 12),
        )
        self.bg_status_label.pack(side="left")

        ctk.CTkButton(
            bg_action_row,
            text=t("settings.save_auto_btn"),
            width=195,
            command=self._on_save_automation,
        ).pack(side="right")

        ctk.CTkButton(
            bg_action_row,
            text=t("settings.backup_now_btn"),
            width=130,
            command=self._on_backup_now,
        ).pack(side="right", padx=(0, 8))

        if self.task_manager is not None:
            ctk.CTkButton(
                bg_action_row,
                text=t("settings.run_idle_scan_btn"),
                width=185,
                command=self._on_run_idle_scan_now,
            ).pack(side="right", padx=(0, 8))

        # --- KORTTI 3: AES-holvin salasanan vaihto ---
        vault_card = ctk.CTkFrame(scroll)
        vault_card.grid(row=4, column=0, sticky="ew", padx=20, pady=8)
        vault_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            vault_card,
            text=t("settings.aes_vault_title"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(16, 8))

        ctk.CTkLabel(vault_card, text=t("settings.target_vault"), font=("Segoe UI", 13, "bold")).grid(
            row=1, column=0, sticky="w", padx=20, pady=6
        )
        vault_row = ctk.CTkFrame(vault_card, fg_color="transparent")
        vault_row.grid(row=1, column=1, sticky="w", padx=20, pady=6)

        vaults = list_vaults()
        self.target_vault_var = ctk.StringVar(value=vaults[0] if vaults else "default")
        self.target_vault_menu = ctk.CTkOptionMenu(
            vault_row, values=vaults, variable=self.target_vault_var, width=200
        )
        self.target_vault_menu.pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            vault_row, text=t("settings.refresh_btn"), width=85, command=self._refresh_vault_list
        ).pack(side="left")

        ctk.CTkLabel(vault_card, text=t("settings.current_pwd"), font=("Segoe UI", 13, "bold")).grid(
            row=2, column=0, sticky="w", padx=20, pady=6
        )
        self.old_pwd_entry = ctk.CTkEntry(
            vault_card, show="*", placeholder_text=t("settings.current_pwd_ph")
        )
        self.old_pwd_entry.grid(row=2, column=1, sticky="ew", padx=20, pady=6)

        ctk.CTkLabel(vault_card, text=t("settings.new_pwd"), font=("Segoe UI", 13, "bold")).grid(
            row=3, column=0, sticky="w", padx=20, pady=6
        )
        self.new_pwd_entry = ctk.CTkEntry(
            vault_card, show="*", placeholder_text=t("settings.new_pwd_ph")
        )
        self.new_pwd_entry.grid(row=3, column=1, sticky="ew", padx=20, pady=6)

        ctk.CTkLabel(vault_card, text=t("settings.confirm_new_pwd"), font=("Segoe UI", 13, "bold")).grid(
            row=4, column=0, sticky="w", padx=20, pady=6
        )
        self.confirm_pwd_entry = ctk.CTkEntry(
            vault_card, show="*", placeholder_text=t("settings.confirm_new_pwd_ph")
        )
        self.confirm_pwd_entry.grid(row=4, column=1, sticky="ew", padx=20, pady=6)

        vp_action = ctk.CTkFrame(vault_card, fg_color="transparent")
        vp_action.grid(row=5, column=0, columnspan=2, sticky="ew", padx=20, pady=(10, 16))

        self.vault_pwd_status = ctk.CTkLabel(vp_action, text="", font=("Segoe UI", 12))
        self.vault_pwd_status.pack(side="left")

        ctk.CTkButton(
            vp_action,
            text=t("settings.change_vault_pwd_btn"),
            width=190,
            command=self._on_change_vault_password,
        ).pack(side="right")

        # --- KORTTI 4: Käyttäjäprofiili & Salasanaholvi ---
        user_card = ctk.CTkFrame(scroll)
        user_card.grid(row=5, column=0, sticky="ew", padx=20, pady=8)
        user_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            user_card,
            text=t("settings.profile_vault_title"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(16, 6))

        self.use_win_user_var = ctk.BooleanVar(value=bool(profile.get("use_windows_username", True)))
        ctk.CTkCheckBox(
            user_card,
            text=t("settings.use_win_user", user=get_windows_username()),
            variable=self.use_win_user_var,
            command=self._on_toggle_win_user,
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=20, pady=4)

        ctk.CTkLabel(user_card, text=t("settings.username_name"), font=("Segoe UI", 13, "bold")).grid(
            row=2, column=0, sticky="w", padx=20, pady=6
        )
        self.profile_name_entry = ctk.CTkEntry(user_card, placeholder_text=t("settings.name_ph"))
        self.profile_name_entry.insert(0, str(profile.get("display_name", "")))
        self.profile_name_entry.grid(row=2, column=1, sticky="ew", padx=20, pady=6)

        ctk.CTkLabel(user_card, text=t("settings.email"), font=("Segoe UI", 13, "bold")).grid(
            row=3, column=0, sticky="w", padx=20, pady=6
        )
        self.profile_email_entry = ctk.CTkEntry(user_card, placeholder_text=t("settings.email_ph"))
        self.profile_email_entry.insert(0, str(profile.get("email", "")))
        self.profile_email_entry.grid(row=3, column=1, sticky="ew", padx=20, pady=6)

        prof_row = ctk.CTkFrame(user_card, fg_color="transparent")
        prof_row.grid(row=4, column=0, columnspan=2, sticky="ew", padx=20, pady=(4, 12))

        self.profile_status = ctk.CTkLabel(prof_row, text="", font=("Segoe UI", 12))
        self.profile_status.pack(side="left")

        ctk.CTkButton(
            prof_row,
            text=t("settings.save_profile_btn"),
            width=145,
            command=self._on_save_profile,
        ).pack(side="right")

        # Salasanaholvin lukitus / avaus / salasanan vaihto
        pw_auth = ctk.CTkFrame(user_card, fg_color="transparent")
        pw_auth.grid(row=5, column=0, columnspan=2, sticky="ew", padx=20, pady=(4, 8))
        pw_auth.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(pw_auth, text=t("settings.master_password_lbl"), font=("Segoe UI", 13, "bold")).grid(
            row=0, column=0, padx=(0, 8), sticky="w"
        )
        self.master_pwd_entry = ctk.CTkEntry(
            pw_auth, show="*", placeholder_text=t("settings.master_pwd_ph")
        )
        self.master_pwd_entry.grid(row=0, column=1, padx=(0, 8), sticky="ew")

        ctk.CTkButton(
            pw_auth,
            text=t("settings.unlock_vault_btn"),
            width=120,
            command=self._on_unlock_pw_vault,
        ).grid(row=0, column=2, padx=(0, 6))

        self.pw_lock_btn = ctk.CTkButton(
            pw_auth,
            text=t("settings.lock_btn"),
            width=80,
            state="disabled",
            command=self._on_lock_pw_vault,
        )
        self.pw_lock_btn.grid(row=0, column=3, padx=(0, 6))

        ctk.CTkButton(
            pw_auth,
            text=t("settings.change_master_btn"),
            width=140,
            fg_color="gray30",
            hover_color="gray40",
            command=self._on_change_master_password,
        ).grid(row=0, column=4)

        # Uuden salasanan lisäysrivi
        add_row = ctk.CTkFrame(user_card, fg_color="transparent")
        add_row.grid(row=6, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 8))
        add_row.grid_columnconfigure(0, weight=1)
        add_row.grid_columnconfigure(1, weight=1)
        add_row.grid_columnconfigure(2, weight=1)

        self.pw_title_entry = ctk.CTkEntry(add_row, placeholder_text=t("settings.pw_title_ph"))
        self.pw_title_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.pw_user_entry = ctk.CTkEntry(add_row, placeholder_text=t("settings.pw_user_ph"))
        self.pw_user_entry.grid(row=0, column=1, sticky="ew", padx=(0, 6))

        self.pw_secret_entry = ctk.CTkEntry(add_row, show="*", placeholder_text=t("settings.pw_secret_ph"))
        self.pw_secret_entry.grid(row=0, column=2, sticky="ew", padx=(0, 6))

        self.pw_add_btn = ctk.CTkButton(
            add_row,
            text=t("settings.add_btn"),
            width=90,
            state="disabled",
            command=self._on_add_pw_entry,
        )
        self.pw_add_btn.grid(row=0, column=3)

        # Toimintorivi tallennetuille tunnuksille
        pw_tools = ctk.CTkFrame(user_card, fg_color="transparent")
        pw_tools.grid(row=7, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 6))

        self.pw_index_entry = ctk.CTkEntry(pw_tools, width=60, placeholder_text="#")
        self.pw_index_entry.pack(side="left", padx=(0, 6))

        self.pw_copy_btn = ctk.CTkButton(
            pw_tools,
            text=t("settings.copy_pw_btn"),
            width=145,
            state="disabled",
            command=self._on_copy_pw_entry,
        )
        self.pw_copy_btn.pack(side="left", padx=(0, 6))

        self.pw_del_btn = ctk.CTkButton(
            pw_tools,
            text=t("settings.delete_pw_btn"),
            width=90,
            state="disabled",
            command=self._on_delete_pw_entry,
        )
        self.pw_del_btn.pack(side="left")

        self.pw_status_label = ctk.CTkLabel(
            pw_tools,
            text=t("settings.pw_vault_state", state=t("settings.state_locked")),
            font=("Segoe UI", 12),
        )
        self.pw_status_label.pack(side="right")

        self.pw_box = ctk.CTkTextbox(user_card, height=130, font=("Consolas", 11))
        self.pw_box.grid(row=8, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 16))
        self._set_pw_box(t("settings.pw_box_locked_init"))
        self._on_toggle_win_user()

        # --- KORTTI 5: AI Hub & Providers ---
        ai_card = ctk.CTkFrame(scroll)
        ai_card.grid(row=6, column=0, sticky="ew", padx=20, pady=(8, 20))
        ai_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            ai_card,
            text=t("settings.ai_title"),
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(16, 4))

        ctk.CTkLabel(
            ai_card,
            text=t("settings.ai_desc"),
            font=("Segoe UI", 12),
            text_color=("gray35", "gray70"),
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 10))

        ctk.CTkLabel(ai_card, text=t("settings.active_provider"), font=("Segoe UI", 13, "bold")).grid(
            row=2, column=0, sticky="w", padx=20, pady=6
        )
        self.ai_provider_var = ctk.StringVar(value=current["ai_provider"])
        ctk.CTkOptionMenu(
            ai_card,
            values=AI_PROVIDERS,
            variable=self.ai_provider_var,
            width=200,
            command=self._on_ai_provider_changed,
        ).grid(row=2, column=1, sticky="w", padx=20, pady=6)

        ctk.CTkLabel(ai_card, text=t("settings.default_model"), font=("Segoe UI", 13, "bold")).grid(
            row=3, column=0, sticky="w", padx=20, pady=6
        )
        self.ai_model_entry = ctk.CTkEntry(ai_card, placeholder_text=t("settings.default_model_ph"))
        self.ai_model_entry.insert(0, current["ai_model"])
        self.ai_model_entry.grid(row=3, column=1, sticky="ew", padx=20, pady=6)

        ctk.CTkLabel(ai_card, text=t("settings.base_url"), font=("Segoe UI", 13, "bold")).grid(
            row=4, column=0, sticky="w", padx=20, pady=6
        )
        self.ai_base_url_entry = ctk.CTkEntry(ai_card, placeholder_text=t("settings.base_url_ph"))
        self.ai_base_url_entry.insert(0, current["ai_base_url"])
        self.ai_base_url_entry.grid(row=4, column=1, sticky="ew", padx=20, pady=6)

        ctk.CTkLabel(ai_card, text=t("settings.api_key_token"), font=("Segoe UI", 13, "bold")).grid(
            row=5, column=0, sticky="w", padx=20, pady=6
        )
        ai_key_row = ctk.CTkFrame(ai_card, fg_color="transparent")
        ai_key_row.grid(row=5, column=1, sticky="ew", padx=20, pady=6)
        ai_key_row.grid_columnconfigure(0, weight=1)

        self.ai_key_entry = ctk.CTkEntry(
            ai_key_row,
            show="*",
            placeholder_text=t("settings.api_key_ph"),
        )
        self.ai_key_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            ai_key_row,
            text=t("settings.save_key_vault_btn"),
            width=155,
            command=self._on_save_ai_key,
        ).grid(row=0, column=1)

        ai_action = ctk.CTkFrame(ai_card, fg_color="transparent")
        ai_action.grid(row=6, column=0, columnspan=2, sticky="ew", padx=20, pady=(10, 16))

        self.ai_status_label = ctk.CTkLabel(ai_action, text="", font=("Segoe UI", 12))
        self.ai_status_label.pack(side="left")

        ctk.CTkButton(
            ai_action,
            text=t("settings.save_ai_btn"),
            width=165,
            command=self._on_save_ai_settings,
        ).pack(side="right")

        self._refresh_ai_key_status()

    def on_show(self) -> None:
        self._refresh_ai_key_status()

    # --- AI Hub & Providers ---
    def _on_ai_provider_changed(self, provider: str) -> None:
        default_model, default_url = AI_PROVIDER_DEFAULTS.get(provider, ("", ""))
        self.ai_model_entry.delete(0, "end")
        self.ai_model_entry.insert(0, default_model)
        self.ai_base_url_entry.delete(0, "end")
        self.ai_base_url_entry.insert(0, default_url)
        self._refresh_ai_key_status()

    def _find_ai_key_entry(self, provider: str) -> dict | None:
        if self.vault is None or not self.vault.is_unlocked:
            return None
        target = provider.strip().lower()
        for entry in self.vault.list_entries(category="API Keys"):
            tags = {str(tag).strip().lower() for tag in (entry.get("tags") or [])}
            if "ai_hub" in tags and target in tags:
                return entry
        return None

    def _refresh_ai_key_status(self) -> None:
        provider = self.ai_provider_var.get().strip().lower()
        if provider == "ollama":
            self.ai_status_label.configure(
                text=t("settings.ai_ollama_ok"),
                text_color="#3FB950",
            )
            return

        if self.vault is None:
            self.ai_status_label.configure(
                text=t("settings.ai_no_vault"),
                text_color="#9CA3AF",
            )
            return

        if not self.vault.exists:
            self.ai_status_label.configure(
                text=t("settings.ai_vault_not_created"),
                text_color="#F85149",
            )
            return

        if not self.vault.is_unlocked:
            self.ai_status_label.configure(
                text=t("settings.ai_vault_locked"),
                text_color="#E0A800",
            )
            return

        existing = self._find_ai_key_entry(provider)
        if existing and str(existing.get("secret", "")).strip():
            self.ai_status_label.configure(
                text=t("settings.ai_key_saved_ok", provider=provider),
                text_color="#3FB950",
            )
        else:
            self.ai_status_label.configure(
                text=t("settings.ai_key_missing", provider=provider),
                text_color="#E0A800",
            )

    def _on_save_ai_key(self) -> None:
        provider = self.ai_provider_var.get().strip().lower()
        if provider == "ollama":
            self.ai_status_label.configure(
                text=t("settings.ai_ollama_no_key"),
                text_color="#3FB950",
            )
            return

        secret = self.ai_key_entry.get().strip()
        if not secret:
            self.ai_status_label.configure(
                text=t("settings.ai_paste_key_first"),
                text_color="#E0A800",
            )
            return

        if self.vault is None or not self.vault.is_unlocked:
            self.ai_status_label.configure(
                text=t("settings.ai_unlock_first"),
                text_color="#E0A800",
            )
            return

        existing = self._find_ai_key_entry(provider)
        if existing is not None:
            self.vault.update_entry(
                existing["id"],
                secret=secret,
                url=self.ai_base_url_entry.get().strip(),
            )
        else:
            self.vault.add_entry(
                category="API Keys",
                title=f"AI Hub - {provider}",
                secret=secret,
                url=self.ai_base_url_entry.get().strip(),
                tags=["apikey", "ai_hub", provider],
            )

        self.ai_key_entry.delete(0, "end")
        self._refresh_ai_key_status()

    def _on_save_ai_settings(self) -> None:
        updated = load_settings(self.settings_path)
        updated["ai_provider"] = self.ai_provider_var.get().strip().lower()
        updated["ai_model"] = self.ai_model_entry.get().strip()
        updated["ai_base_url"] = self.ai_base_url_entry.get().strip()
        save_settings(updated, self.settings_path)
        self.ai_status_label.configure(
            text=t(
                "settings.ai_settings_saved",
                provider=updated["ai_provider"],
                model=updated["ai_model"],
            ),
            text_color="#3FB950",
        )
        if callable(self.on_settings_saved):
            self.on_settings_saved(updated)

    # --- Yleiset & tausta-ajot ---
    def _on_mode_changed(self, value: str) -> None:
        ctk.set_appearance_mode(value)

    def _on_browse_folder(self) -> None:
        initial = self.folder_entry.get().strip()
        selected = filedialog.askdirectory(
            title=t("settings.dlg_select_scan_folder"),
            initialdir=initial if Path(initial).exists() else "",
        )
        if selected:
            self.folder_entry.delete(0, "end")
            self.folder_entry.insert(0, selected)

    def _on_save(self) -> None:
        updated = load_settings(self.settings_path)
        updated["appearance_mode"] = self.mode_var.get()
        updated["language"] = self.lang_var.get()
        updated["default_scan_folder"] = self.folder_entry.get().strip()
        save_settings(updated, self.settings_path)
        ctk.set_appearance_mode(updated["appearance_mode"])
        self.status_label.configure(text=t("settings.saved_status"))

        if callable(self.on_settings_saved):
            self.on_settings_saved(updated)

    def _on_toggle_project_password(self) -> None:
        required = bool(self.req_proj_pwd_var.get())
        self.db.set_project_password_required(required)
        self.req_proj_pwd_status.configure(
            text=t("settings.req_proj_pwd_on") if required else t("settings.req_proj_pwd_off")
        )

    def _on_save_automation(self) -> None:
        paused = bool(self.pause_auto_var.get())
        cfg = load_schedule_settings()
        cfg["weekly_enabled"] = not paused
        cfg["active_project_enabled"] = not paused
        cfg["background_duplicates_enabled"] = False
        cfg["skip_cloud_placeholders"] = bool(self.skip_placeholders_var.get())
        cfg["backup_enabled"] = bool(self.backup_enabled_var.get())
        save_schedule_settings(cfg)
        state_txt = t("settings.bg_paused") if paused else t("settings.bg_enabled")
        self.bg_status_label.configure(
            text=t("settings.auto_saved_status", state=state_txt)
        )

    def _on_backup_now(self) -> None:
        cfg = load_schedule_settings()
        dest = run_vault_backup(int(cfg.get("backup_keep_last", 10) or 10))
        if dest:
            self.bg_status_label.configure(text=t("settings.backup_created", name=dest.name))
        else:
            self.bg_status_label.configure(text=t("settings.backup_skipped"))

    def _on_run_idle_scan_now(self) -> None:
        self._on_save_automation()
        if self.task_manager is None:
            return
        if self.task_manager.is_busy:
            self.bg_status_label.configure(text=t("settings.bg_task_busy"))
            return
        self.task_manager.run_duplicates_async(
            strategy="oldest",
            source="settings_night_run",
        )
        self.bg_status_label.configure(text=t("settings.bg_scan_started"))

    # --- AES-holvin salasanan vaihto ---
    def _refresh_vault_list(self) -> None:
        vaults = list_vaults()
        self.target_vault_menu.configure(values=vaults)
        if self.target_vault_var.get() not in vaults and vaults:
            self.target_vault_var.set(vaults[0])

    def _on_change_vault_password(self) -> None:
        vault_name = self.target_vault_var.get()
        old_pwd = self.old_pwd_entry.get()
        new_pwd = self.new_pwd_entry.get()
        confirm = self.confirm_pwd_entry.get()

        if new_pwd != confirm:
            self.vault_pwd_status.configure(text=t("settings.err_pwd_mismatch"))
            return
        try:
            change_vault_password(old_pwd, new_pwd, vault_name=vault_name)
            self.old_pwd_entry.delete(0, "end")
            self.new_pwd_entry.delete(0, "end")
            self.confirm_pwd_entry.delete(0, "end")
            self.vault_pwd_status.configure(text=t("settings.vault_pwd_updated", name=vault_name))
        except Exception as exc:
            self.vault_pwd_status.configure(text=t("settings.err_prefix", err=exc))
            messagebox.showerror(t("settings.vault_pwd_title"), str(exc))

    # --- Käyttäjäprofiili & Salasanaholvi ---
    def _on_toggle_win_user(self) -> None:
        if self.use_win_user_var.get():
            self.profile_name_entry.configure(state="normal")
            self.profile_name_entry.delete(0, "end")
            self.profile_name_entry.insert(0, get_windows_username())
            self.profile_name_entry.configure(state="disabled")
        else:
            self.profile_name_entry.configure(state="normal")

    def _on_save_profile(self) -> None:
        saved = save_user_profile(
            display_name=self.profile_name_entry.get(),
            email=self.profile_email_entry.get(),
            use_windows_username=bool(self.use_win_user_var.get()),
        )
        self.profile_status.configure(text=t("settings.profile_saved", name=saved["display_name"]))

    def _set_pw_box(self, text: str) -> None:
        self.pw_box.configure(state="normal")
        self.pw_box.delete("1.0", "end")
        self.pw_box.insert("1.0", text)
        self.pw_box.configure(state="disabled")

    def _set_pw_controls(self, unlocked: bool) -> None:
        state = "normal" if unlocked else "disabled"
        has_entries = unlocked and len(self._pw_entries) > 0
        self.pw_lock_btn.configure(state=state)
        self.pw_add_btn.configure(state=state)
        self.pw_copy_btn.configure(state="normal" if has_entries else "disabled")
        self.pw_del_btn.configure(state="normal" if has_entries else "disabled")

    def _refresh_pw_list(self) -> None:
        if not self.pw_session:
            self._pw_entries = []
            self._set_pw_box(t("settings.pw_box_locked"))
            self._set_pw_controls(False)
            return
        self._pw_entries = self.pw_session.load_entries()
        if not self._pw_entries:
            self._set_pw_box(t("settings.pw_box_empty"))
        else:
            lines = [
                t(
                    "settings.pw_line",
                    idx=i + 1,
                    title=e["title"],
                    user=e.get("username") or "-",
                    updated=e.get("updated_at", ""),
                )
                for i, e in enumerate(self._pw_entries)
            ]
            self._set_pw_box("\n".join(lines))
        self._set_pw_controls(True)

    def _on_unlock_pw_vault(self) -> None:
        try:
            self.pw_session = unlock_password_vault(self.master_pwd_entry.get())
            self._refresh_pw_list()
            self.pw_status_label.configure(
                text=t("settings.pw_vault_state", state=t("settings.state_unlocked"))
            )
        except Exception as exc:
            self.pw_session = None
            self._set_pw_controls(False)
            self.pw_status_label.configure(text=t("settings.err_prefix", err=exc))
            messagebox.showerror(t("settings.pw_vault_title"), str(exc))

    def _on_lock_pw_vault(self) -> None:
        self.pw_session = None
        self.master_pwd_entry.delete(0, "end")
        self._refresh_pw_list()
        self.pw_status_label.configure(
            text=t("settings.pw_vault_state", state=t("settings.state_locked"))
        )

    def _on_change_master_password(self) -> None:
        win = ctk.CTkToplevel(self)
        win.title(t("settings.dlg_change_master_title"))
        win.geometry("400x310")
        win.grab_set()
        win.after(50, win.lift)

        ctk.CTkLabel(
            win,
            text=t("settings.dlg_change_master_hdr"),
            font=("Segoe UI", 15, "bold"),
        ).pack(padx=20, pady=(18, 12))

        old_entry = ctk.CTkEntry(
            win, show="*", placeholder_text=t("settings.dlg_curr_master_ph"), width=320
        )
        old_entry.pack(padx=20, pady=6)

        new_entry = ctk.CTkEntry(
            win, show="*", placeholder_text=t("settings.dlg_new_master_ph"), width=320
        )
        new_entry.pack(padx=20, pady=6)

        confirm_entry = ctk.CTkEntry(
            win, show="*", placeholder_text=t("settings.dlg_conf_master_ph"), width=320
        )
        confirm_entry.pack(padx=20, pady=6)

        err_lbl = ctk.CTkLabel(win, text="", text_color="#ff5555", font=("Segoe UI", 12))
        err_lbl.pack(padx=20, pady=(4, 6))

        def _submit() -> None:
            old_pw = old_entry.get()
            new_pw = new_entry.get()
            confirm_pw = confirm_entry.get()

            if new_pw != confirm_pw:
                err_lbl.configure(text=t("settings.err_pwd_mismatch"))
                return

            try:
                new_session = change_master_password(old_pw, new_pw)
                if self.pw_session is not None:
                    self.pw_session = new_session
                    self._refresh_pw_list()
                self.master_pwd_entry.delete(0, "end")
                self.pw_status_label.configure(text=t("settings.master_updated"))
                win.destroy()
                messagebox.showinfo(
                    t("settings.pw_vault_title"),
                    t("settings.master_changed_msg"),
                )
            except Exception as exc:
                err_lbl.configure(text=str(exc))

        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(pady=(6, 16))

        ctk.CTkButton(btn_row, text=t("settings.save_btn"), width=110, command=_submit).pack(
            side="left", padx=6
        )
        ctk.CTkButton(
            btn_row,
            text=t("settings.cancel_btn"),
            width=95,
            fg_color="gray30",
            command=win.destroy,
        ).pack(side="left", padx=6)

        old_entry.focus()

    def _on_add_pw_entry(self) -> None:
        if not self.pw_session:
            return
        try:
            self.pw_session.add_entry(
                title=self.pw_title_entry.get(),
                username=self.pw_user_entry.get(),
                password=self.pw_secret_entry.get(),
            )
            self.pw_title_entry.delete(0, "end")
            self.pw_user_entry.delete(0, "end")
            self.pw_secret_entry.delete(0, "end")
            self._refresh_pw_list()
            self.pw_status_label.configure(text=t("settings.pw_entry_saved"))
        except Exception as exc:
            messagebox.showwarning(t("settings.pw_vault_title"), str(exc))

    def _get_selected_pw_index(self) -> int | None:
        try:
            idx = int(self.pw_index_entry.get().strip()) - 1
            if 0 <= idx < len(self._pw_entries):
                return idx
        except ValueError:
            pass
        messagebox.showwarning(
            t("settings.pw_vault_title"),
            t("settings.warn_valid_num", max_idx=len(self._pw_entries)),
        )
        return None

    def _on_copy_pw_entry(self) -> None:
        idx = self._get_selected_pw_index()
        if idx is None:
            return
        secret = self._pw_entries[idx]["password"]
        self.clipboard_clear()
        self.clipboard_append(secret)
        self.pw_status_label.configure(text=t("settings.pw_copied", idx=idx + 1))

    def _on_delete_pw_entry(self) -> None:
        if not self.pw_session:
            return
        idx = self._get_selected_pw_index()
        if idx is None:
            return
        entry_id = self._pw_entries[idx]["id"]
        self.pw_session.delete_entry(entry_id)
        self._refresh_pw_list()
        self.pw_status_label.configure(text=t("settings.pw_deleted", idx=idx + 1))