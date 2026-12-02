from collections.abc import Callable
from tkinter import Frame
import customtkinter as ctk

from core.database import Database
from core.i18n import t
from core.key_vault import KeyVaultManager
from core.scheduler import BackgroundTaskManager, run_vault_backup
from ui.loading_bar import LoadingStatusBar
from ui.thumbnail_loader import get_row_thumbnail
from ui.widgets.icons import VaultIcon

IMPORTANT_TAGS = {
    "critical",
    "backup",
    "recovery",
    "license",
    "apikey",
    "certificate",
    "ssh",
    "private_key",
}


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return f"{num_bytes / (1024 ** 3):.2f} GB"


class DashboardView(Frame):
    def __init__(self, parent):
        super().__init__(parent, bg="#0f172a")

        dashboard_icon = VaultIcon(
            self,
            "dashboard",
            size=64,
        )
        dashboard_icon.pack(pady=20)


class DashboardPage(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        on_scan_folder: Callable[[], None] | None = None,
        db: Database | None = None,
        task_manager: BackgroundTaskManager | None = None,
        vault: KeyVaultManager | None = None,
        **kwargs,
    ):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self.task_manager = task_manager
        self.on_scan_folder = on_scan_folder
        self.vault = vault
        self.cards: dict[str, ctk.CTkLabel] = {}
        self.card_titles: dict[str, ctk.CTkLabel] = {}
        self._thumb_refs: list[ctk.CTkImage] = []

        stats = self._get_stats_with_documents()

        # Yläpalkki: otsikko + Idle Badge + valinnainen Scan Folder -painike
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 8))

        label = ctk.CTkLabel(
            header,
            text=t("dashboard.title"),
            font=("Segoe UI", 24, "bold"),
        )
        label.pack(side="left")

        self.idle_badge = ctk.CTkLabel(
            header,
            text=t("dashboard.status_idle"),
            font=("Segoe UI", 12, "bold"),
            fg_color="#1F2937",
            text_color="#3FB950",
            corner_radius=12,
            padx=12,
            pady=4,
        )
        self.idle_badge.pack(side="left", padx=(12, 0))

        if self.on_scan_folder is not None:
            scan_btn = ctk.CTkButton(
                header,
                text=t("dashboard.scan_folder"),
                command=self.on_scan_folder,
            )
            scan_btn.pack(side="right")

        # Yhteinen lataus- ja taustatilapalkki
        self.loading_bar = LoadingStatusBar(self)
        self.loading_bar.pack(fill="x", padx=20, pady=(0, 8))

        # Taustatoimintojen pikapalkki
        bg_bar = ctk.CTkFrame(self)
        bg_bar.pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkLabel(
            bg_bar,
            text=t("dashboard.bg_maintenance"),
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left", padx=(14, 10), pady=8)

        self.bg_dup_btn = ctk.CTkButton(
            bg_bar,
            text=t("dashboard.run_bg_duplicates"),
            width=200,
            command=self._start_background_duplicates,
        )
        self.bg_dup_btn.pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkButton(
            bg_bar,
            text=t("dashboard.backup_now"),
            width=130,
            command=self._run_backup_now,
        ).pack(side="left", padx=(0, 8), pady=8)

        ctk.CTkButton(
            bg_bar,
            text=t("dashboard.refresh_history"),
            width=130,
            command=self._refresh_duplicate_history,
        ).pack(side="left", pady=8)

        # Ensimmäinen korttirivi: Images, Documents, Scripts, Projects
        first_row = ctk.CTkFrame(self, fg_color="transparent")
        first_row.pack(fill="x", padx=20, pady=8)

        self._create_stat_card(first_row, "images", f"📸 {t('dashboard.card_images')}", stats.get("images", 0))
        self._create_stat_card(first_row, "documents", f"📄 {t('dashboard.card_documents')}", stats.get("documents", 0))
        self._create_stat_card(first_row, "scripts", f"📜 {t('dashboard.card_scripts')}", stats.get("scripts", 0))
        self._create_stat_card(first_row, "projects", f"📦 {t('dashboard.card_projects')}", stats.get("projects", 0))

        # Toinen korttirivi
        second_row = ctk.CTkFrame(self, fg_color="transparent")
        second_row.pack(fill="x", padx=20, pady=8)

        self._create_stat_card(
            second_row,
            "security",
            f"🟢 {t('dashboard.card_security')} · {t('dashboard.sec_protected')}",
            "100 / 100",
        )

        self._create_stat_card(
            second_row,
            "protected",
            f"🔒 {t('dashboard.card_protected')}",
            stats.get("protected", 0),
        )

        self._create_stat_card(
            second_row,
            "duplicates",
            f"♻️ {t('dashboard.card_duplicates')}",
            stats.get("duplicates", 0),
        )

        self._create_stat_card(
            second_row,
            "indexed",
            f"💾 {t('dashboard.card_indexed')}",
            stats.get("indexed", 0),
        )

        # Kevyt pikkukuvapalkki jo valmiista cache/thumbnails/-välimuistista
        self.thumb_box = ctk.CTkFrame(self)
        self.thumb_box.pack(fill="x", padx=20, pady=(4, 8))

        ctk.CTkLabel(
            self.thumb_box,
            text=t("dashboard.cached_previews"),
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(8, 4))

        self.thumb_row = ctk.CTkFrame(self.thumb_box, fg_color="transparent")
        self.thumb_row.pack(fill="x", padx=12, pady=(0, 8))

        # Viimeisimpien duplikaattiajojen historia
        history_box = ctk.CTkFrame(self)
        history_box.pack(fill="both", expand=True, padx=20, pady=(4, 20))

        ctk.CTkLabel(
            history_box,
            text=t("dashboard.recent_runs"),
            font=("Segoe UI", 13, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 4))

        self.history_label = ctk.CTkLabel(
            history_box,
            text=t("dashboard.no_runs"),
            font=("Consolas", 11),
            justify="left",
            anchor="nw",
        )
        self.history_label.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self.refresh_security_card()
        self._refresh_cached_thumbnails(limit=6)
        self._refresh_duplicate_history()

    def on_show(self) -> None:
        """Kutsutaan aina kun Dashboard tuodaan näkyviin."""
        if self.task_manager is not None:
            self.set_idle_badge(bool(self.task_manager.is_busy))
        self.refresh_from_db()

    def set_idle_badge(self, busy: bool, label: str | None = None) -> None:
        """Päivittää yläpalkin Idle/Working-tilamerkin."""
        if not hasattr(self, "idle_badge") or not self.idle_badge.winfo_exists():
            return
        if busy:
            self.idle_badge.configure(
                text=label or t("dashboard.status_working"),
                fg_color="#3B2E12",
                text_color="#E0A800",
            )
        else:
            self.idle_badge.configure(
                text=label or t("dashboard.status_idle"),
                fg_color="#1F2937",
                text_color="#3FB950",
            )

    def _get_stats_with_documents(self) -> dict[str, int]:
        stats = dict(self.db.get_dashboard_stats())
        if "documents" not in stats:
            try:
                if hasattr(self.db, "get_files_by_category"):
                    stats["documents"] = len(self.db.get_files_by_category("document"))
                else:
                    stats["documents"] = 0
            except Exception:
                stats["documents"] = 0
        return stats

    def _refresh_cached_thumbnails(self, limit: int = 6) -> None:
        if not self.winfo_exists():
            return
        for child in self.thumb_row.winfo_children():
            child.destroy()
        self._thumb_refs.clear()

        if not hasattr(self.db, "get_files_by_category"):
            return

        try:
            images = self.db.get_files_by_category("image")
        except Exception:
            return

        shown = 0
        for item in images:
            if shown >= limit:
                break
            thumb = get_row_thumbnail(item, size=(80, 80), generate_if_missing=False)
            if thumb is None:
                continue

            card = ctk.CTkFrame(self.thumb_row)
            card.pack(side="left", padx=(0, 8))
            ctk.CTkLabel(card, image=thumb, text="").pack(padx=6, pady=(6, 2))
            ctk.CTkLabel(
                card,
                text=str(item.get("name", ""))[:16],
                font=("Segoe UI", 10),
            ).pack(padx=6, pady=(0, 6))
            self._thumb_refs.append(thumb)
            shown += 1

        if shown == 0:
            ctk.CTkLabel(
                self.thumb_row,
                text=t("dashboard.no_thumbnails"),
                font=("Segoe UI", 11),
            ).pack(anchor="w", pady=4)

    def _create_stat_card(
        self,
        parent,
        key: str,
        title: str,
        value: int | str,
    ) -> ctk.CTkLabel:
        card = ctk.CTkFrame(parent)
        card.pack(side="left", expand=True, fill="x", padx=10)

        title_label = ctk.CTkLabel(
            card,
            text=title,
            font=("Segoe UI", 14),
        )
        title_label.pack(padx=20, pady=(15, 5))

        value_label = ctk.CTkLabel(
            card,
            text=str(value),
            font=("Segoe UI", 28, "bold"),
        )
        value_label.pack(padx=20, pady=(0, 15))

        self.card_titles[key] = title_label
        self.cards[key] = value_label
        return value_label

    def set_stat(self, key: str, value: int | str) -> None:
        """Päivittää yksittäisen kortin arvon avaimella."""
        if key in self.cards and self.cards[key].winfo_exists():
            self.cards[key].configure(text=str(value))

    def get_security_report(self) -> dict:
        """Laskee Security Scoren (0–100), tilan ja mahdolliset havainnot."""
        stats = self._get_stats_with_documents()
        protected = stats.get("protected", 0)
        duplicates = stats.get("duplicates", 0)

        score = 100
        reasons: list[str] = []

        if self.vault is not None:
            if not self.vault.exists:
                score -= 45
                reasons.append("Key Vault not created yet")
            elif self.vault.is_unlocked:
                entries = self.vault.list_entries()
                if not entries:
                    score -= 20
                    reasons.append("Key Vault has no entries")
                else:
                    if any(not str(e.get("secret", "")).strip() for e in entries):
                        score -= 15
                        reasons.append("One or more vault entries are missing a secret")

                    all_tags = {
                        str(tag).strip().lower()
                        for entry in entries
                        for tag in (entry.get("tags") or [])
                    }
                    if not ({"backup", "recovery"} & all_tags):
                        score -= 15
                        reasons.append("No backup or recovery tagged entries found")

        if protected == 0:
            score -= 25
            reasons.append("No protected folders configured")

        if duplicates > 1000:
            score -= 15
            reasons.append("High number of duplicate files (>1000)")
        elif duplicates > 100:
            score -= 5
            reasons.append("Moderate number of duplicate files (>100)")

        score = max(0, min(100, score))

        if score >= 80:
            status = "Protected"
        elif score >= 50:
            status = "Review"
        else:
            status = "Attention"

        return {
            "score": score,
            "status": status,
            "reasons": reasons,
        }

    def get_security_status(self) -> str:
        return self.get_security_report()["status"]

    def set_security_status(self, status: str, score: int | None = None) -> None:
        if "security" not in self.cards or not self.cards["security"].winfo_exists():
            return

        color = "#DCE3EA"
        indicator = "⚪"
        status_label = status

        if status == "Protected":
            color = "#3FB950"
            indicator = "🟢"
            status_label = t("dashboard.sec_protected")
        elif status == "Review":
            color = "#E0A800"
            indicator = "🟡"
            status_label = t("dashboard.sec_review")
        elif status == "Attention":
            color = "#F85149"
            indicator = "🔴"
            status_label = t("dashboard.sec_attention")

        if "security" in self.card_titles and self.card_titles["security"].winfo_exists():
            self.card_titles["security"].configure(
                text=f"{indicator} {t('dashboard.card_security')} · {status_label}"
            )

        display_text = f"{score} / 100" if score is not None else status_label
        self.cards["security"].configure(
            text=display_text,
            text_color=color,
        )

    def refresh_security_card(self) -> None:
        report = self.get_security_report()
        self.set_security_status(report["status"], report["score"])

    def update_scan_stats(self, scan_results: dict[str, int]) -> None:
        """Päivittää scanner.py:n tulokset Dashboard-kortteihin."""
        self.set_stat("images", scan_results.get("images", 0))
        self.set_stat("documents", scan_results.get("documents", 0))
        self.set_stat("scripts", scan_results.get("scripts", 0))
        self.set_stat("indexed", scan_results.get("files", 0))
        self.refresh_security_card()
        self._refresh_cached_thumbnails(limit=6)

    def refresh_from_db(self) -> None:
        """Hakee tuoreimmat luvut tietokannasta ja päivittää kaikki kortit."""
        stats = self._get_stats_with_documents()
        for key in ("images", "documents", "scripts", "projects", "protected", "duplicates", "indexed"):
            if key in stats:
                self.set_stat(key, stats[key])
        self.refresh_security_card()
        self._refresh_cached_thumbnails(limit=6)

    def on_background_status(self, text: str, progress: float, busy: bool) -> None:
        if not self.winfo_exists():
            return
        self.set_idle_badge(busy)
        if busy:
            if not self.loading_bar._active:
                self.loading_bar.start(text, progress)
            else:
                self.loading_bar.update_progress(text, progress)
            self.bg_dup_btn.configure(state="disabled")
        else:
            self.loading_bar.finish(text, progress)
            self.bg_dup_btn.configure(state="normal")
            self.refresh_from_db()
            self._refresh_duplicate_history()

    def _start_background_duplicates(self) -> None:
        if not self.task_manager or self.task_manager.is_busy:
            return
        self.set_idle_badge(True, t("dashboard.status_scanning"))
        self.loading_bar.start(t("dashboard.msg_starting_dup"), 0.05)
        self.task_manager.run_duplicates_async(
            strategy="oldest",
            source="dashboard_bg",
            on_done=lambda *_: self.after(0, self._refresh_duplicate_history),
        )

    def _run_backup_now(self) -> None:
        self.set_idle_badge(True, t("dashboard.status_backing_up"))
        self.loading_bar.start(t("dashboard.msg_creating_backup"), 0.4)
        dest = run_vault_backup()
        if dest:
            self.loading_bar.finish(t("dashboard.msg_backup_saved", dest=dest), 1.0)
        else:
            self.loading_bar.finish(t("dashboard.msg_backup_skipped"), 0.0)
        self.set_idle_badge(False)

    def _refresh_duplicate_history(self) -> None:
        if not self.winfo_exists() or not hasattr(self.db, "get_recent_duplicate_runs"):
            return
        runs = self.db.get_recent_duplicate_runs(limit=6)
        if not runs:
            self.history_label.configure(text=t("dashboard.no_runs"))
            return

        lines: list[str] = []
        for r in runs:
            recl = _format_size(int(r.get("reclaimable_bytes", 0) or 0))
            dur = f"{float(r.get('duration_sec', 0.0) or 0.0):.1f}"
            lines.append(
                t(
                    "dashboard.run_entry",
                    ran_at=r["ran_at"],
                    source=r["source"],
                    groups=r["groups_count"],
                    removable=r["removable_count"],
                    recl=recl,
                    dur=dur,
                    status=r["status"],
                )
            )
        self.history_label.configure(text="\n".join(lines))