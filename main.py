from pathlib import Path
import sys
import threading
import webbrowser
from tkinter import filedialog
import customtkinter as ctk

from core.i18n import set_language, t
from core.vault_manager import VaultManager
from core.key_vault import KeyVaultManager
from core.database import Database
from core.logger import get_logger
from core.scanner import scan_folder_entries
from core.scheduler import BackgroundTaskManager
from ui.vault_explorer import VaultExplorerFrame
from ui.cleanup_view import CleanupViewFrame
from ui.dashboard import DashboardPage
from ui.protected_folders import ProtectedFoldersPage
from ui.photo_album import PhotoAlbumPage
from ui.script_library import ScriptLibraryPage
from ui.projects import ProjectsPage
from ui.assets import AssetsPage
from ui.duplicates import DuplicatesPage
from ui.encrypted_vault import EncryptedVaultPage
from ui.key_vault import KeyVaultPage
from ui.bulk_mover import BulkMoverPage
from ui.settings import SettingsPage, load_settings
from ui.widgets.icons import get_icon_path, load_icon
from ui.workspace import WorkspacePage
from ui.security_center import SecurityCenterPage
from ui.ai_hub import AIHubPage

logger = get_logger("Main")

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")
ctk.set_widget_scaling(1.0)
ctk.set_window_scaling(1.0)


def resolve_root_icon() -> Path | None:
    base_dir = (
        Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent
    )
    root_ico = base_dir / "app.ico"
    return root_ico if root_ico.is_file() else None


class AssetVault(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.vault_manager = VaultManager()
        self.shared_vault = KeyVaultManager()

        self.settings = load_settings()
        set_language(self.settings.get("language", "en"))
        ctk.set_appearance_mode(self.settings.get("appearance_mode", "dark"))

        self.title("Asset Vault")
        self.geometry("1400x900")
        self.minsize(1200, 700)

        # Sovelluskuvake ensisijaisesti juuren app.ico-tiedostosta
        ico_path = resolve_root_icon() or get_icon_path("app_icon")
        if ico_path:
            try:
                self.iconbitmap(str(ico_path))
                self.after(200, lambda p=str(ico_path): self.iconbitmap(p))
            except Exception as exc:
                logger.warning(f"Could not set window icon: {exc}")

        self.db = Database()
        self.pages: dict[str, ctk.CTkFrame] = {}
        self.nav_buttons: dict[str, tuple[ctk.CTkButton, str]] = {}
        self.task_manager = BackgroundTaskManager(
            db=self.db,
            on_status=self._on_background_status,
        )
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Grid
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(
            self,
            width=220,
            corner_radius=0,
        )
        self.sidebar.grid(
            row=0,
            column=0,
            sticky="ns",
        )

        # Sivupalkin logo + nimi
        logo_img = load_icon("logo", size=(38, 38))
        self.logo = ctk.CTkLabel(
            self.sidebar,
            text=" Asset Vault" if logo_img else "Asset Vault",
            image=logo_img,
            compound="left",
            font=("Segoe UI", 20, "bold"),
        )
        self.logo.pack(pady=(20, 18), padx=14)

        # Skrollattava navigaatioalue
        self.nav_scroll = ctk.CTkScrollableFrame(
            self.sidebar,
            fg_color="transparent",
            width=205,
        )
        self.nav_scroll.pack(fill="both", expand=True, padx=4, pady=(0, 6))

        # Navigaationapit: (avain, teksti, varalla oleva emoji)
        self.create_nav_button("dashboard", t("nav.dashboard"), "🏠")
        self.create_nav_button("projects", t("nav.projects"), "📦")
        self.create_nav_button("workspace", t("nav.workspace"), "🛠️")
        self.create_nav_button("photo_album", t("nav.photo_album"), "📸")
        self.create_nav_button("script_library", t("nav.script_library"), "📜")
        self.create_nav_button("assets", t("nav.assets"), "🎨")
        self.create_nav_button("duplicates", t("nav.duplicates"), "♻️")
        self.create_nav_button("cleanup_view", t("nav.cleanup_view"), "🧹")
        self.create_nav_button("protected_folders", t("nav.protected_folders"), "🔒")
        self.create_nav_button("encrypted_vault", t("nav.encrypted_vault"), "🔐")
        self.create_nav_button("vault_explorer", t("nav.vault_explorer"), "🗄️")
        self.create_nav_button("key_vault", t("nav.key_vault"), "🔑")
        self.create_nav_button("bulk_mover", t("nav.bulk_mover"), "🚚")
        self.create_nav_button("security_center", t("nav.security_center"), "🛡️")
        self.create_nav_button("ai_hub", t("nav.ai_hub"), "🤖")
        self.create_nav_button("settings", t("nav.settings"), "⚙️")

        # Sivupalkin alatunniste (kiinnitetty vasempaan alakulmaan)
        self.sidebar_footer = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.sidebar_footer.pack(side="bottom", fill="x", padx=14, pady=(4, 12))

        self.brand_label = ctk.CTkLabel(
            self.sidebar_footer,
            text="dev.yhet80s.fi",
            font=("Segoe UI", 12, "bold"),
            text_color="#00FFFF",
            cursor="hand2",
        )
        self.brand_label.pack(anchor="w")
        self.brand_label.bind(
            "<Button-1>", lambda _e: webbrowser.open("https://dev.yhet80s.fi")
        )

        self.copyright_label = ctk.CTkLabel(
            self.sidebar_footer,
            text="© 2026 Asset Vault",
            font=("Segoe UI", 10),
            text_color="gray60",
        )
        self.copyright_label.pack(anchor="w")

        # Main content area
        self.content = ctk.CTkFrame(self, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        # Dashboard
        self.current_page = self._create_dashboard_page()
        self.pages["dashboard"] = self.current_page
        self.current_page.grid(
            row=0,
            column=0,
            sticky="nsew",
        )

        self.task_manager.start_loop()

    def _on_background_status(self, text: str, progress: float, busy: bool) -> None:
        if not self.winfo_exists():
            return

        def _apply() -> None:
            if not self.winfo_exists():
                return

            for key in ("dashboard", "duplicates"):
                page = self.pages.get(key)
                if page is not None and page.winfo_exists() and hasattr(page, "on_background_status"):
                    try:
                        page.on_background_status(text, progress, busy)
                    except Exception:
                        pass

        try:
            self.after(0, _apply)
        except Exception:
            pass

    def _on_close(self) -> None:
        try:
            explorer = self.pages.get("vault_explorer")
            if explorer is not None and hasattr(explorer, "stop_watcher"):
                explorer.stop_watcher()
        except Exception:
            pass
        try:
            if hasattr(self, "shared_vault") and self.shared_vault is not None:
                self.shared_vault.lock()
        except Exception:
            pass
        try:
            self.task_manager.stop_loop()
        except Exception:
            pass
        self.destroy()

    def _create_dashboard_page(self) -> DashboardPage:
        try:
            page = DashboardPage(
                self.content,
                db=self.db,
                task_manager=self.task_manager,
                on_scan_folder=self.start_folder_scan,
                vault=self.shared_vault,
            )
        except TypeError:
            page = DashboardPage(
                self.content,
                on_scan_folder=self.start_folder_scan,
            )
        self.pages["dashboard"] = page
        return page

    def _on_settings_saved(self, new_settings: dict[str, str]) -> None:
        self.settings = new_settings
        set_language(new_settings.get("language", "en"))
        for page_key, (btn, emoji) in self.nav_buttons.items():
            label = t(f"nav.{page_key}")
            has_img = btn.cget("image") is not None
            btn.configure(text=f" {label}" if has_img else f"{emoji} {label}".strip())

        active_key = next(
            (k for k, p in self.pages.items() if p is self.current_page),
            None,
        )

        for key in list(self.pages.keys()):
            page = self.pages.pop(key)
            if page.winfo_exists():
                page.destroy()

        if active_key:
            rebuilt = self._build_page(active_key)
            self.pages[active_key] = rebuilt
            self.current_page = rebuilt
            self.current_page.grid(row=0, column=0, sticky="nsew")
            self.current_page.tkraise()
            if hasattr(rebuilt, "on_show"):
                try:
                    rebuilt.on_show()
                except Exception as exc:
                    logger.warning(f"Page {active_key} on_show failed: {exc}")

    def start_folder_scan(self) -> None:
        configured_dir = self.settings.get("default_scan_folder", "")
        default_dir = (
            configured_dir
            if (configured_dir and Path(configured_dir).exists())
            else str(Path.home())
        )

        selected_dir = filedialog.askdirectory(
            title=t("dialog.select_scan_folder"),
            initialdir=default_dir,
        )
        if not selected_dir:
            return

        threading.Thread(
            target=self._scan_worker,
            args=(selected_dir,),
            daemon=True,
        ).start()

    def _scan_worker(self, folder_path: str) -> None:
        stats, entries = scan_folder_entries(folder_path)
        self.db.save_scan_stats(folder_path, stats)
        self.db.save_scanned_files(folder_path, entries)
        if self.winfo_exists():
            try:
                self.after(0, lambda res=stats: self._apply_scan_results(res))
            except Exception:
                pass

    def _apply_scan_results(self, results: dict[str, int]) -> None:
        dash = self.pages.get("dashboard")
        if isinstance(dash, DashboardPage) and dash.winfo_exists():
            dash.update_scan_stats(results)

    def create_nav_button(self, page_key: str, label: str, fallback_emoji: str = "") -> None:
        icon_img = load_icon(page_key, size=(20, 20))
        btn_text = f" {label}" if icon_img else f"{fallback_emoji} {label}".strip()

        button = ctk.CTkButton(
            self.nav_scroll,
            text=btn_text,
            image=icon_img,
            compound="left",
            anchor="w",
            height=36,
            command=lambda k=page_key: self.change_page(k),
        )
        button.pack(
            fill="x",
            padx=6,
            pady=4,
        )
        self.nav_buttons[page_key] = (button, fallback_emoji)

    def _build_page(self, page_key: str) -> ctk.CTkFrame:
        if page_key == "dashboard":
            return self._create_dashboard_page()
        if page_key == "workspace":
            return WorkspacePage(self.content, db=self.db)
        if page_key == "cleanup_view":
            return CleanupViewFrame(self.content, vault_manager=self.vault_manager)
        if page_key == "vault_explorer":
            return VaultExplorerFrame(self.content, vault_manager=self.vault_manager)
        if page_key == "protected_folders":
            return ProtectedFoldersPage(self.content)
        if page_key == "encrypted_vault":
            return EncryptedVaultPage(self.content)
        if page_key == "key_vault":
            return KeyVaultPage(
                self.content,
                vault=self.shared_vault,
            )
        if page_key == "bulk_mover":
            return BulkMoverPage(self.content, db=self.db)
        if page_key == "photo_album":
            return PhotoAlbumPage(self.content, db=self.db)
        if page_key == "script_library":
            return ScriptLibraryPage(self.content, db=self.db)
        if page_key == "projects":
            return ProjectsPage(self.content, db=self.db)
        if page_key == "assets":
            return AssetsPage(self.content, db=self.db)
        if page_key == "security_center":
            return SecurityCenterPage(
                self.content,
                db=self.db,
                vault=self.shared_vault,
                on_navigate=self.change_page,
            )
        if page_key == "duplicates":
            try:
                return DuplicatesPage(
                    self.content,
                    db=self.db,
                    task_manager=self.task_manager,
                )
            except TypeError:
                return DuplicatesPage(self.content, db=self.db)
        if page_key == "ai_hub":
            return AIHubPage(
                self.content,
                db=self.db,
                vault=self.shared_vault,
                on_navigate=self.change_page,
            )
        if page_key == "settings":
            try:
                return SettingsPage(
                    self.content,
                    on_settings_saved=self._on_settings_saved,
                    task_manager=self.task_manager,
                    vault=self.shared_vault,
                )
            except TypeError:
                return SettingsPage(
                    self.content,
                    on_settings_saved=self._on_settings_saved,
                )
        return ctk.CTkFrame(self.content)

    def change_page(self, page_key: str) -> None:
        if self.current_page and self.current_page.winfo_exists():
            self.current_page.grid_remove()

        page = self.pages.get(page_key)
        if page is None or not page.winfo_exists():
            page = self._build_page(page_key)
            self.pages[page_key] = page

        self.current_page = page
        self.current_page.grid(row=0, column=0, sticky="nsew")
        self.current_page.tkraise()

        if hasattr(page, "on_show"):
            try:
                page.on_show()
            except Exception as exc:
                logger.warning(f"Page {page_key} on_show failed: {exc}")


if __name__ == "__main__":
    app = AssetVault()
    app.mainloop()