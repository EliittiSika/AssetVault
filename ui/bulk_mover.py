from pathlib import Path
import threading
from tkinter import filedialog
import customtkinter as ctk

from core.bulk_mover import build_bulk_move_plan, execute_bulk_move
from core.database import Database
from core.i18n import t


class BulkMoverPage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db
        self._busy = False
        self._current_plan = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 8))

        ctk.CTkLabel(
            header,
            text=t("bulk_mover.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.status_label = ctk.CTkLabel(
            header,
            text=t("bulk_mover.status_ready"),
            font=("Segoe UI", 12),
        )
        self.status_label.pack(side="right", pady=(6, 0))

        # Kohdekansio ja päätoiminnot
        top_box = ctk.CTkFrame(self)
        top_box.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
        top_box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            top_box,
            text=t("bulk_mover.destination"),
            font=("Segoe UI", 12, "bold"),
        ).grid(row=0, column=0, padx=(14, 8), pady=10, sticky="w")

        self.dest_entry = ctk.CTkEntry(
            top_box,
            placeholder_text=t("bulk_mover.dest_ph"),
        )
        self.dest_entry.grid(row=0, column=1, padx=(0, 6), pady=10, sticky="ew")

        self.browse_dest_btn = ctk.CTkButton(
            top_box,
            text=t("bulk_mover.browse_dest"),
            width=125,
            command=self._on_browse_dest,
        )
        self.browse_dest_btn.grid(row=0, column=2, padx=(0, 8), pady=10)

        self.overwrite_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            top_box,
            text=t("bulk_mover.overwrite"),
            variable=self.overwrite_var,
        ).grid(row=0, column=3, padx=(0, 8), pady=10)

        self.update_lnk_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            top_box,
            text=t("bulk_mover.update_lnk"),
            variable=self.update_lnk_var,
        ).grid(row=0, column=4, padx=(0, 10), pady=10)

        self.preview_btn = ctk.CTkButton(
            top_box,
            text=t("bulk_mover.plan_btn"),
            width=175,
            command=self._on_plan,
        )
        self.preview_btn.grid(row=0, column=5, padx=(0, 6), pady=10)

        self.run_btn = ctk.CTkButton(
            top_box,
            text=t("bulk_mover.execute_btn"),
            width=165,
            state="disabled",
            command=self._on_execute,
        )
        self.run_btn.grid(row=0, column=6, padx=(0, 14), pady=10)

        # Erilliset lähdevalintapainikkeet (kansio / tiedosto / tyhjennys)
        source_actions = ctk.CTkFrame(self, fg_color="transparent")
        source_actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 6))

        self.add_folder_btn = ctk.CTkButton(
            source_actions,
            text=t("bulk_mover.add_folder_btn"),
            width=165,
            command=self._on_add_source_folder,
        )
        self.add_folder_btn.pack(side="left", padx=(0, 6))

        self.add_file_btn = ctk.CTkButton(
            source_actions,
            text=t("bulk_mover.add_file_btn"),
            width=155,
            command=self._on_add_source_file,
        )
        self.add_file_btn.pack(side="left", padx=(0, 6))

        self.clear_sources_btn = ctk.CTkButton(
            source_actions,
            text=t("bulk_mover.clear_sources_btn"),
            width=130,
            command=self._on_clear_sources,
        )
        self.clear_sources_btn.pack(side="left")

        # Kaksi saraketta: lähdepolut vasemmalla, suunnitelma/loki oikealla
        split = ctk.CTkFrame(self, fg_color="transparent")
        split.grid(row=3, column=0, sticky="nsew", padx=20, pady=(0, 20))
        split.grid_columnconfigure(0, weight=1)
        split.grid_columnconfigure(1, weight=1)
        split.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            split,
            text=t("bulk_mover.source_paths_hdr"),
            font=("Segoe UI", 13, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 4))

        ctk.CTkLabel(
            split,
            text=t("bulk_mover.plan_log_hdr"),
            font=("Segoe UI", 13, "bold"),
        ).grid(row=0, column=1, sticky="w", padx=(8, 0), pady=(0, 4))

        self.sources_box = ctk.CTkTextbox(split, font=("Consolas", 11))
        self.sources_box.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        self.log_box = ctk.CTkTextbox(split, font=("Consolas", 11))
        self.log_box.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        self.log_box.configure(state="disabled")

    def _safe_ui(self, fn) -> None:
        if not self.winfo_exists():
            return
        try:
            self.after(0, lambda: fn() if self.winfo_exists() else None)
        except Exception:
            pass

    def _ask_dir_safe(self, title: str) -> str:
        top = self.winfo_toplevel()
        try:
            return filedialog.askdirectory(parent=top, title=title) or ""
        except Exception:
            try:
                return filedialog.askdirectory(title=title) or ""
            except Exception:
                return ""

    def _ask_file_safe(self, title: str) -> str:
        top = self.winfo_toplevel()
        try:
            return filedialog.askopenfilename(parent=top, title=title) or ""
        except Exception:
            try:
                return filedialog.askopenfilename(title=title) or ""
            except Exception:
                return ""

    def _append_source_path(self, path_str: str) -> None:
        clean = str(path_str).strip().strip('"')
        if not clean:
            return
        existing = self._get_source_lines()
        if clean not in existing:
            prefix = "\n" if self.sources_box.get("1.0", "end").strip() else ""
            self.sources_box.insert("end", f"{prefix}{clean}")
        self._current_plan = None
        self.run_btn.configure(state="disabled")
        self.status_label.configure(text=t("bulk_mover.status_added_source", path=clean))

    def _on_add_source_folder(self) -> None:
        if self._busy:
            return
        selected = self._ask_dir_safe(t("bulk_mover.dlg_select_source_folder"))
        if selected:
            self._append_source_path(selected)

    def _on_add_source_file(self) -> None:
        if self._busy:
            return
        selected = self._ask_file_safe(t("bulk_mover.dlg_select_source_file"))
        if selected:
            self._append_source_path(selected)

    def _on_clear_sources(self) -> None:
        if self._busy:
            return
        self.sources_box.delete("1.0", "end")
        self._current_plan = None
        self.run_btn.configure(state="disabled")
        self.status_label.configure(text=t("bulk_mover.status_cleared"))

    def _on_browse_dest(self) -> None:
        if self._busy:
            return
        selected = self._ask_dir_safe(t("bulk_mover.dlg_select_dest"))
        if selected:
            self.dest_entry.delete(0, "end")
            self.dest_entry.insert(0, selected)
            self._current_plan = None
            self.run_btn.configure(state="disabled")
            self.status_label.configure(text=t("bulk_mover.status_dest_set", path=selected))

    def _set_log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("1.0", text)
        self.log_box.configure(state="disabled")

    def _set_controls_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.preview_btn.configure(state=state)
        self.browse_dest_btn.configure(state=state)
        self.add_folder_btn.configure(state=state)
        self.add_file_btn.configure(state=state)
        self.clear_sources_btn.configure(state=state)
        if busy or self._current_plan is None:
            self.run_btn.configure(state="disabled")
        else:
            self.run_btn.configure(state="normal")

    def _get_source_lines(self) -> list[str]:
        raw = self.sources_box.get("1.0", "end")
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def _on_plan(self) -> None:
        if self._busy:
            return
        sources = self._get_source_lines()
        dest_root = self.dest_entry.get().strip().strip('"')
        if not sources or not dest_root:
            self.status_label.configure(text=t("bulk_mover.status_need_input"))
            return

        plan = build_bulk_move_plan(sources, dest_root)
        self._current_plan = plan

        total_mb = plan.total_bytes / (1024 * 1024)
        free_mb = plan.free_bytes / (1024 * 1024)
        space_ok = (
            t("bulk_mover.space_ok")
            if plan.has_enough_space
            else t("bulk_mover.space_insufficient")
        )

        lines = [
            t("bulk_mover.plan_dest", dest=plan.dest_root),
            t("bulk_mover.plan_size", mb=f"{total_mb:.1f}", bytes=f"{plan.total_bytes:,}"),
            t("bulk_mover.plan_free", mb=f"{free_mb:.1f}", space_ok=space_ok),
            "-" * 52,
        ]
        for idx, e in enumerate(plan.entries, start=1):
            extra = f" [{e.error}]" if e.error else ""
            lines.append(
                t(
                    "bulk_mover.plan_entry",
                    idx=idx,
                    status=e.status,
                    source=e.source,
                    dest=e.destination,
                    files=e.files_count,
                    extra=extra,
                )
            )

        self._set_log("\n".join(lines))
        self.status_label.configure(
            text=t(
                "bulk_mover.status_planned",
                count=len(plan.entries),
                mb=f"{total_mb:.1f}",
                space_ok=space_ok,
            )
        )
        self.run_btn.configure(state="normal" if plan.has_enough_space else "disabled")

    def _on_execute(self) -> None:
        if self._busy or self._current_plan is None:
            return

        plan = self._current_plan
        overwrite = bool(self.overwrite_var.get())
        update_shortcuts = bool(self.update_lnk_var.get())
        db = self.db
        self._set_controls_busy(True)
        self.status_label.configure(text=t("bulk_mover.status_executing"))

        def on_prog(msg: str, cur: int, step: int) -> None:
            self._safe_ui(
                lambda m=msg, c=cur, s=step: self.status_label.configure(
                    text=t("bulk_mover.progress_fmt", cur=c, tot=s, msg=m)
                )
            )

        def worker() -> None:
            summary = execute_bulk_move(
                plan,
                db=db,
                overwrite=overwrite,
                update_shortcuts=update_shortcuts,
                on_progress=on_prog,
            )

            def _done() -> None:
                self._current_plan = None
                self._set_controls_busy(False)
                shortcuts_cnt = int(summary.get("shortcuts_updated", 0) or 0)
                out_lines = [
                    t("bulk_mover.log_completed", ts=summary["timestamp"]),
                    t(
                        "bulk_mover.log_summary",
                        moved=summary["moved_count"],
                        errors=summary["error_count"],
                        db_rows=summary["db_rows_updated"],
                        lnk=shortcuts_cnt,
                    ),
                    "-" * 52,
                ]
                for item in summary.get("entries", []):
                    err = f" ({item['error']})" if item.get("error") else ""
                    out_lines.append(
                        t(
                            "bulk_mover.log_entry",
                            status=item["status"],
                            source=item["source"],
                            dest=item["destination"],
                            err=err,
                        )
                    )
                self._set_log("\n".join(out_lines))
                self.status_label.configure(
                    text=t(
                        "bulk_mover.status_done",
                        moved=summary["moved_count"],
                        errors=summary["error_count"],
                        lnk=shortcuts_cnt,
                    )
                )

            self._safe_ui(_done)

        threading.Thread(target=worker, daemon=True).start()