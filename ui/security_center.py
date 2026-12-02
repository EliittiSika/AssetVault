from collections.abc import Callable
import customtkinter as ctk

from core.database import Database
from core.i18n import t
from core.key_vault import KeyVaultManager

IMPORTANT_TAGS = [
    "critical",
    "backup",
    "recovery",
    "license",
    "apikey",
    "certificate",
    "ssh",
    "private_key",
]


class SecurityCenterPage(ctk.CTkFrame):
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

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text=t("security_center.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        ctk.CTkButton(
            header,
            text=t("security_center.refresh"),
            width=110,
            command=self.refresh,
        ).pack(side="right")

        # Ylärivi: Security Score + Vault Status
        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.pack(fill="x", padx=20, pady=(0, 12))

        # Score-kortti
        score_card = ctk.CTkFrame(top_row)
        score_card.pack(side="left", expand=True, fill="both", padx=(0, 8))

        self.score_title = ctk.CTkLabel(
            score_card,
            text=t(
                "security_center.score_title",
                indicator="🟢",
                status=t("security_center.status_protected"),
            ),
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        )
        self.score_title.pack(fill="x", padx=16, pady=(14, 4))

        self.score_value = ctk.CTkLabel(
            score_card,
            text="100 / 100",
            font=("Segoe UI", 32, "bold"),
            anchor="w",
        )
        self.score_value.pack(fill="x", padx=16, pady=(0, 8))

        self.score_bar = ctk.CTkProgressBar(score_card, height=10)
        self.score_bar.pack(fill="x", padx=16, pady=(0, 16))
        self.score_bar.set(1.0)

        # Vault-kortti
        vault_card = ctk.CTkFrame(top_row)
        vault_card.pack(side="left", expand=True, fill="both", padx=(8, 0))

        ctk.CTkLabel(
            vault_card,
            text=t("security_center.vault_card_title"),
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 4))

        self.vault_state_label = ctk.CTkLabel(
            vault_card,
            text=t("security_center.vault_locked"),
            font=("Segoe UI", 22, "bold"),
            anchor="w",
        )
        self.vault_state_label.pack(fill="x", padx=16, pady=(0, 4))

        self.vault_meta_label = ctk.CTkLabel(
            vault_card,
            text="",
            font=("Segoe UI", 12),
            text_color="#9CA3AF",
            anchor="w",
        )
        self.vault_meta_label.pack(fill="x", padx=16, pady=(0, 14))

        # Pikatoiminnot
        actions_bar = ctk.CTkFrame(self)
        actions_bar.pack(fill="x", padx=20, pady=(0, 12))

        ctk.CTkLabel(
            actions_bar,
            text=t("security_center.quick_actions"),
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left", padx=(14, 10), pady=10)

        if self.on_navigate is not None:
            ctk.CTkButton(
                actions_bar,
                text=t("security_center.open_key_vault"),
                width=145,
                command=lambda: self.on_navigate("key_vault"),
            ).pack(side="left", padx=(0, 8), pady=10)

            ctk.CTkButton(
                actions_bar,
                text=t("security_center.protected_folders"),
                width=155,
                command=lambda: self.on_navigate("protected_folders"),
            ).pack(side="left", padx=(0, 8), pady=10)

            ctk.CTkButton(
                actions_bar,
                text=t("security_center.review_duplicates"),
                width=165,
                command=lambda: self.on_navigate("duplicates"),
            ).pack(side="left", pady=10)

        # Keskirivi: Havainnot + Tärkeiden tagien kattavuus
        bottom_row = ctk.CTkFrame(self, fg_color="transparent")
        bottom_row.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        # Vasen: Findings & Recommendations
        findings_box = ctk.CTkFrame(bottom_row)
        findings_box.pack(side="left", expand=True, fill="both", padx=(0, 8))

        ctk.CTkLabel(
            findings_box,
            text=t("security_center.findings_title"),
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 6))

        self.findings_frame = ctk.CTkScrollableFrame(findings_box, fg_color="transparent")
        self.findings_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Oikea: Important Tags Coverage
        tags_box = ctk.CTkFrame(bottom_row)
        tags_box.pack(side="left", expand=True, fill="both", padx=(8, 0))

        ctk.CTkLabel(
            tags_box,
            text=t("security_center.tags_title"),
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 6))

        self.tags_frame = ctk.CTkScrollableFrame(tags_box, fg_color="transparent")
        self.tags_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.refresh()

    def on_show(self) -> None:
        self.refresh()

    def _compute_report(self) -> dict:
        stats = dict(self.db.get_dashboard_stats())
        protected = stats.get("protected", 0)
        duplicates = stats.get("duplicates", 0)

        score = 100
        findings: list[tuple[str, str]] = []
        tag_counts: dict[str, int] = {tag: 0 for tag in IMPORTANT_TAGS}
        entries_count = 0

        if self.vault is not None:
            if not self.vault.exists:
                score -= 45
                findings.append(("high", t("security_center.finding_no_vault")))
            elif self.vault.is_unlocked:
                entries = self.vault.list_entries()
                entries_count = len(entries)
                if not entries:
                    score -= 20
                    findings.append(("medium", t("security_center.finding_empty_vault")))
                else:
                    missing_secrets = sum(
                        1 for e in entries if not str(e.get("secret", "")).strip()
                    )
                    if missing_secrets > 0:
                        score -= 15
                        findings.append(
                            (
                                "medium",
                                t("security_center.finding_missing_secrets", count=missing_secrets),
                            )
                        )

                    for entry in entries:
                        for raw_tag in entry.get("tags") or []:
                            tag_key = str(raw_tag).strip().lower()
                            if tag_key in tag_counts:
                                tag_counts[tag_key] += 1

                    if tag_counts["backup"] == 0 and tag_counts["recovery"] == 0:
                        score -= 15
                        findings.append(("medium", t("security_center.finding_no_backup_tags")))

        if protected == 0:
            score -= 25
            findings.append(("high", t("security_center.finding_no_protected")))

        if duplicates > 1000:
            score -= 15
            findings.append(("medium", t("security_center.finding_high_dups", count=duplicates)))
        elif duplicates > 100:
            score -= 5
            findings.append(("low", t("security_center.finding_mod_dups", count=duplicates)))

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
            "findings": findings,
            "tag_counts": tag_counts,
            "entries_count": entries_count,
            "protected": protected,
            "duplicates": duplicates,
        }

    def refresh(self) -> None:
        if not self.winfo_exists():
            return

        report = self._compute_report()
        score = report["score"]
        status = report["status"]

        if status == "Protected":
            color, indicator = "#3FB950", "🟢"
            status_label = t("security_center.status_protected")
        elif status == "Review":
            color, indicator = "#E0A800", "🟡"
            status_label = t("security_center.status_review")
        else:
            color, indicator = "#F85149", "🔴"
            status_label = t("security_center.status_attention")

        self.score_title.configure(
            text=t("security_center.score_title", indicator=indicator, status=status_label)
        )
        self.score_value.configure(text=f"{score} / 100", text_color=color)
        self.score_bar.configure(progress_color=color)
        self.score_bar.set(score / 100.0)

        # Vault-tilakortti
        if self.vault is None:
            self.vault_state_label.configure(
                text=t("security_center.vault_not_connected"),
                text_color="#9CA3AF",
            )
            self.vault_meta_label.configure(
                text=t("security_center.vault_not_connected_desc")
            )
        elif not self.vault.exists:
            self.vault_state_label.configure(
                text=t("security_center.vault_not_created"),
                text_color="#F85149",
            )
            self.vault_meta_label.configure(
                text=t("security_center.vault_not_created_desc")
            )
        elif self.vault.is_unlocked:
            self.vault_state_label.configure(
                text=t("security_center.vault_unlocked"),
                text_color="#3FB950",
            )
            self.vault_meta_label.configure(
                text=t(
                    "security_center.vault_unlocked_desc",
                    entries=report["entries_count"],
                    protected=report["protected"],
                )
            )
        else:
            self.vault_state_label.configure(
                text=t("security_center.vault_locked_enc"),
                text_color="#E0A800",
            )
            self.vault_meta_label.configure(
                text=t("security_center.vault_locked_desc", protected=report["protected"])
            )

        # Findings-lista
        for child in self.findings_frame.winfo_children():
            child.destroy()

        if not report["findings"]:
            ctk.CTkLabel(
                self.findings_frame,
                text=t("security_center.no_issues"),
                font=("Segoe UI", 12),
                text_color="#3FB950",
                anchor="w",
            ).pack(fill="x", padx=6, pady=6)
        else:
            severity_style = {
                "high": ("🔴", "#F85149"),
                "medium": ("🟡", "#E0A800"),
                "low": ("🔵", "#58A6FF"),
            }
            for severity, message in report["findings"]:
                icon, text_color = severity_style.get(severity, ("⚪", "#DCE3EA"))
                row = ctk.CTkFrame(self.findings_frame, fg_color="#1F2937")
                row.pack(fill="x", pady=4)
                ctk.CTkLabel(
                    row,
                    text=f"{icon}  {message}",
                    font=("Segoe UI", 12),
                    text_color=text_color,
                    anchor="w",
                    justify="left",
                ).pack(fill="x", padx=10, pady=8)

        # Important Tags Coverage
        for child in self.tags_frame.winfo_children():
            child.destroy()

        if self.vault is None or not self.vault.exists:
            ctk.CTkLabel(
                self.tags_frame,
                text=t("security_center.tags_no_vault"),
                font=("Segoe UI", 12),
                text_color="#9CA3AF",
                anchor="w",
            ).pack(fill="x", padx=6, pady=6)
        elif not self.vault.is_unlocked:
            ctk.CTkLabel(
                self.tags_frame,
                text=t("security_center.tags_locked"),
                font=("Segoe UI", 12),
                text_color="#E0A800",
                anchor="w",
            ).pack(fill="x", padx=6, pady=6)
        else:
            for tag in IMPORTANT_TAGS:
                count = report["tag_counts"].get(tag, 0)
                row = ctk.CTkFrame(self.tags_frame, fg_color="#1F2937")
                row.pack(fill="x", pady=3)

                ctk.CTkLabel(
                    row,
                    text=f"#{tag}",
                    font=("Consolas", 12, "bold"),
                    anchor="w",
                ).pack(side="left", padx=10, pady=6)

                badge_color = "#3FB950" if count > 0 else "#9CA3AF"
                badge_text = (
                    t("security_center.tag_count_one")
                    if count == 1
                    else t("security_center.tag_count_many", count=count)
                )
                ctk.CTkLabel(
                    row,
                    text=badge_text,
                    font=("Segoe UI", 11, "bold"),
                    text_color=badge_color,
                    anchor="e",
                ).pack(side="right", padx=10, pady=6)