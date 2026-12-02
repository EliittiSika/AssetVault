from pathlib import Path
import threading
import time
from tkinter import filedialog, messagebox
import customtkinter as ctk

from core.database import Database
from core.duplicates import delete_duplicate_files, find_duplicate_groups
from core.i18n import t
from core.master_folders import (
    add_master_folder,
    is_in_master_folder,
    load_master_folders,
    move_file_to_master,
    remove_master_folder,
)
from core.scheduler import load_schedule_settings

GROUP_PAGE_SIZE = 10
STRATEGY_KEYS = ["oldest", "newest", "shortest_path"]


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 ** 3:
        return f"{num_bytes / (1024 ** 2):.1f} MB"
    return f"{num_bytes / (1024 ** 3):.2f} GB"


def _format_elapsed(seconds: float) -> str:
    total_sec = max(0, int(seconds))
    mins, secs = divmod(total_sec, 60)
    return f"{mins:02d}:{secs:02d}"


def _has_noisy_path(items: list[dict]) -> bool:
    for item in items:
        p = str(item.get("path", "")).lower()
        if "\\venv\\" in p or "/venv/" in p or "$recycle.bin" in p:
            return True
    return False


def _safe_mtime(path_str: str) -> float:
    try:
        return Path(path_str).stat().st_mtime
    except OSError:
        return 0.0


class DuplicatesPage(ctk.CTkFrame):
    def __init__(self, parent, db: Database | None = None, task_manager=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.db = db if db is not None else Database()
        self.task_manager = task_manager
        self.groups: list[dict] = []
        self.visible_groups_limit = GROUP_PAGE_SIZE
        self._is_scanning = False
        self._scan_start_time: float = 0.0
        self._timer_job: str | None = None
        self._base_progress_text: str = ""
        self.master_folders: list[str] = load_master_folders()

        self._no_master_label = t("duplicates.no_master_folder")
        self._strategy_label_to_key = {t(f"duplicates.strat_{k}"): k for k in STRATEGY_KEYS}
        strategy_labels = list(self._strategy_label_to_key.keys())

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # Yläpalkki
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 6))
        header.grid_columnconfigure(0, weight=1)

        title_row = ctk.CTkFrame(header, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew")

        ctk.CTkLabel(
            title_row,
            text=t("duplicates.title"),
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left")

        self.summary_label = ctk.CTkLabel(
            title_row,
            text=t("duplicates.summary_initial"),
            font=("Segoe UI", 13),
        )
        self.summary_label.pack(side="left", padx=(14, 0), pady=(6, 0))

        btn_row = ctk.CTkFrame(header, fg_color="transparent")
        btn_row.grid(row=1, column=0, sticky="ew", pady=(8, 0))

        self.scan_btn = ctk.CTkButton(
            btn_row,
            text=t("duplicates.find_btn"),
            width=165,
            command=self.scan_duplicates,
        )
        self.scan_btn.pack(side="left")

        self.delete_all_btn = ctk.CTkButton(
            btn_row,
            text=t("duplicates.delete_all_btn"),
            fg_color="#8B2635",
            hover_color="#A83244",
            state="disabled",
            command=self._on_delete_all_duplicates,
        )
        self.delete_all_btn.pack(side="left", padx=(10, 0))

        # Edistymispalkki ja statusrivi
        progress_wrap = ctk.CTkFrame(header, fg_color="transparent")
        progress_wrap.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        progress_wrap.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(progress_wrap, height=10)
        self.progress_bar.grid(row=0, column=0, sticky="ew")
        self.progress_bar.set(0.0)

        self.progress_detail_label = ctk.CTkLabel(
            progress_wrap,
            text=t("duplicates.idle"),
            font=("Consolas", 11),
            anchor="w",
        )
        self.progress_detail_label.grid(row=1, column=0, sticky="ew", pady=(3, 0))

        # Suodatin- / asetusbar
        bar = ctk.CTkFrame(self)
        bar.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))

        ctk.CTkLabel(bar, text=t("duplicates.keep_original"), font=("Segoe UI", 12, "bold")).pack(
            side="left", padx=(14, 6), pady=8
        )
        self.strategy_var = ctk.StringVar(value=strategy_labels[0])
        strategy_menu = ctk.CTkOptionMenu(
            bar,
            values=strategy_labels,
            variable=self.strategy_var,
            width=145,
            command=self._on_strategy_changed,
        )
        strategy_menu.pack(side="left", pady=8)

        self.recycle_var = ctk.BooleanVar(value=True)
        recycle_chk = ctk.CTkCheckBox(
            bar,
            text=t("duplicates.recycle_chk"),
            variable=self.recycle_var,
        )
        recycle_chk.pack(side="left", padx=(18, 0), pady=8)

        # Master-kansioiden toimintapalkki
        master_bar = ctk.CTkFrame(self)
        master_bar.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 10))
        master_bar.grid_columnconfigure(2, weight=1)

        self.move_to_master_var = ctk.BooleanVar(value=False)
        self.move_to_master_chk = ctk.CTkCheckBox(
            master_bar,
            text=t("duplicates.move_to_master_chk"),
            variable=self.move_to_master_var,
            command=self._render_groups,
        )
        self.move_to_master_chk.grid(row=0, column=0, padx=(14, 10), pady=8, sticky="w")

        ctk.CTkLabel(master_bar, text=t("duplicates.target_master"), font=("Segoe UI", 12, "bold")).grid(
            row=0, column=1, padx=(4, 6), pady=8, sticky="w"
        )

        initial_values = self.master_folders if self.master_folders else [self._no_master_label]
        self.target_master_var = ctk.StringVar(value=initial_values[0])
        self.target_master_menu = ctk.CTkOptionMenu(
            master_bar,
            values=initial_values,
            variable=self.target_master_var,
            command=lambda *_: self._render_groups(),
        )
        self.target_master_menu.grid(row=0, column=2, padx=(0, 8), pady=8, sticky="ew")

        ctk.CTkButton(
            master_bar,
            text=t("duplicates.add_master_btn"),
            width=115,
            command=self._add_master_folder_dialog,
        ).grid(row=0, column=3, padx=(0, 6), pady=8)

        ctk.CTkButton(
            master_bar,
            text=t("duplicates.masters_btn"),
            width=95,
            command=self._open_masters_dialog,
        ).grid(row=0, column=4, padx=(0, 12), pady=8)

        # Tulokset
        self.scroll_frame = ctk.CTkScrollableFrame(self)
        self.scroll_frame.grid(row=3, column=0, sticky="nsew", padx=20, pady=(0, 20))
        self.scroll_frame.grid_columnconfigure(0, weight=1)

    def _get_strategy_key(self) -> str:
        return self._strategy_label_to_key.get(self.strategy_var.get(), "oldest")

    def _on_strategy_changed(self, *_args) -> None:
        if not self.groups:
            return
        self._apply_master_priority(self.groups, self._get_strategy_key())
        self._refresh_summary_and_buttons()
        self._render_groups()

    def _refresh_summary_and_buttons(self) -> None:
        dup_copy_count = sum(
            1
            for g in self.groups
            for item in g["items"]
            if not item.get("is_original") and not item.get("protected")
        )
        reclaimable_total = sum(int(g.get("reclaimable_bytes", 0)) for g in self.groups)

        self.db.update_latest_duplicates_count(dup_copy_count)
        self.summary_label.configure(
            text=t(
                "duplicates.summary_stats",
                groups=len(self.groups),
                removable=dup_copy_count,
                reclaimable=_format_size(reclaimable_total),
            )
        )
        self.delete_all_btn.configure(state="normal" if dup_copy_count > 0 else "disabled")

    def _prune_deleted_from_groups(self, deleted_paths: list[str]) -> None:
        """Poistaa poistetut tiedostot nykyisistä ryhmistä ilman uutta skannausta."""
        deleted_set = {str(Path(p)) for p in deleted_paths}
        updated_groups: list[dict] = []

        for group in self.groups:
            remaining = [
                it for it in group.get("items", [])
                if str(Path(str(it.get("path", "")))) not in deleted_set
            ]
            if len(remaining) >= 2:
                group["items"] = remaining
                updated_groups.append(group)

        self.groups = self._apply_master_priority(updated_groups, self._get_strategy_key())
        self._refresh_summary_and_buttons()
        self._render_groups()

    def on_background_status(self, text: str, progress: float, busy: bool) -> None:
        if not self._is_scanning:
            self.progress_bar.set(max(0.0, min(1.0, float(progress))))
            self.progress_detail_label.configure(text=text)

    def _set_base_progress(self, base_text: str) -> None:
        self._base_progress_text = base_text
        elapsed_str = _format_elapsed(time.monotonic() - self._scan_start_time)
        self.progress_detail_label.configure(
            text=f"{base_text}  |  {t('duplicates.elapsed', elapsed=elapsed_str)}"
        )

    def _tick_elapsed_timer(self) -> None:
        if not self._is_scanning:
            self._timer_job = None
            return
        if self._base_progress_text:
            self._set_base_progress(self._base_progress_text)
        self._timer_job = self.after(500, self._tick_elapsed_timer)

    def _open_masters_dialog(self) -> None:
        win = ctk.CTkToplevel(self)
        win.title(t("duplicates.dlg_masters_title"))
        win.geometry("600x360")
        win.after(50, lambda: win.lift())

        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(win, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))

        ctk.CTkLabel(
            top_bar,
            text=t("duplicates.dlg_masters_header"),
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")

        list_frame = ctk.CTkScrollableFrame(win, height=230)
        list_frame.grid(row=1, column=0, sticky="nsew", padx=14, pady=6)
        list_frame.grid_columnconfigure(0, weight=1)

        status_lbl = ctk.CTkLabel(
            win,
            text="",
            font=("Segoe UI", 11),
            anchor="w",
        )
        status_lbl.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 10))

        def _reapply_and_render() -> None:
            if self.groups:
                self._apply_master_priority(self.groups, self._get_strategy_key())
                self._refresh_summary_and_buttons()
                self._render_groups()

        def rebuild_list() -> None:
            for w in list_frame.winfo_children():
                w.destroy()

            folders = load_master_folders()
            status_lbl.configure(text=t("duplicates.dlg_masters_total", count=len(folders)))

            if not folders:
                ctk.CTkLabel(
                    list_frame,
                    text=t("duplicates.dlg_masters_empty"),
                    font=("Segoe UI", 12),
                ).grid(row=0, column=0, padx=10, pady=14, sticky="w")
                list_frame.update_idletasks()
                return

            for idx, folder in enumerate(folders):
                row = ctk.CTkFrame(list_frame)
                row.grid(row=idx, column=0, sticky="ew", pady=3)
                row.grid_columnconfigure(0, weight=1)

                ctk.CTkLabel(
                    row,
                    text=folder,
                    font=("Consolas", 11),
                    anchor="w",
                ).grid(row=0, column=0, padx=10, pady=6, sticky="ew")

                def remove_one(f=folder) -> None:
                    remove_master_folder(f)
                    self._refresh_master_folders()
                    _reapply_and_render()
                    rebuild_list()

                ctk.CTkButton(
                    row,
                    text=t("duplicates.remove"),
                    width=80,
                    height=24,
                    fg_color="#8B2635",
                    hover_color="#A83244",
                    command=remove_one,
                ).grid(row=0, column=1, padx=(4, 8), pady=4)

            list_frame.update_idletasks()

        def add_from_dialog() -> None:
            selected = filedialog.askdirectory(title=t("duplicates.dlg_select_master"))
            if not selected:
                return
            updated = add_master_folder(selected)
            chosen = updated[-1] if updated else str(Path(selected).resolve())
            self._refresh_master_folders(select_folder=chosen)
            self.move_to_master_var.set(True)
            _reapply_and_render()
            rebuild_list()

        ctk.CTkButton(
            top_bar,
            text=t("duplicates.add_btn"),
            width=80,
            command=add_from_dialog,
        ).pack(side="right")

        rebuild_list()

    def _refresh_master_folders(self, select_folder: str | None = None) -> None:
        self.master_folders = load_master_folders()
        values = self.master_folders if self.master_folders else [self._no_master_label]
        self.target_master_menu.configure(values=values)

        if select_folder and select_folder in values:
            self.target_master_var.set(select_folder)
        elif self.target_master_var.get() not in values:
            self.target_master_var.set(values[0])

    def _add_master_folder_dialog(self) -> None:
        selected = filedialog.askdirectory(title=t("duplicates.dlg_select_master"))
        if not selected:
            return
        updated = add_master_folder(selected)
        chosen = updated[-1] if updated else str(Path(selected).resolve())
        self._refresh_master_folders(select_folder=chosen)
        self.move_to_master_var.set(True)
        if self.groups:
            self._apply_master_priority(self.groups, self._get_strategy_key())
            self._refresh_summary_and_buttons()
            self._render_groups()

    def _get_selected_target_master(self) -> str | None:
        val = self.target_master_var.get().strip()
        if not val or val == self._no_master_label:
            return None
        return val

    def _select_original_index(self, items: list[dict], strategy: str) -> int:
        for i, item in enumerate(items):
            if item.get("is_in_master"):
                return i

        if not items:
            return 0

        if strategy == "newest":
            return max(
                range(len(items)),
                key=lambda i: (
                    _safe_mtime(str(items[i].get("path", ""))),
                    -len(str(items[i].get("path", ""))),
                ),
            )
        if strategy == "shortest_path":
            return min(
                range(len(items)),
                key=lambda i: (
                    len(str(items[i].get("path", ""))),
                    str(items[i].get("path", "")).lower(),
                ),
            )
        return min(
            range(len(items)),
            key=lambda i: (
                _safe_mtime(str(items[i].get("path", ""))),
                len(str(items[i].get("path", ""))),
            ),
        )

    def _apply_master_priority(self, groups: list[dict], strategy: str) -> list[dict]:
        master_folders = load_master_folders()
        self.master_folders = master_folders

        for group in groups:
            items = group.get("items", [])
            for item in items:
                p = str(item.get("path", ""))
                item["is_in_master"] = is_in_master_folder(p, master_folders)

            orig_idx = self._select_original_index(items, strategy)
            reclaimable = 0
            for i, item in enumerate(items):
                is_orig = i == orig_idx
                item["is_original"] = is_orig
                if not is_orig and not item.get("protected", False):
                    reclaimable += int(item.get("size", 0) or 0)

            group["reclaimable_bytes"] = reclaimable
            group["has_master_file"] = any(bool(it.get("is_in_master")) for it in items)
            kept_item = items[orig_idx] if items else None
            group["kept_path"] = str(kept_item.get("path", "")) if kept_item else ""
            group["kept_is_in_master"] = bool(kept_item.get("is_in_master")) if kept_item else False

        groups.sort(key=lambda g: int(g.get("reclaimable_bytes", 0)), reverse=True)
        return groups

    def scan_duplicates(self) -> None:
        if self._is_scanning:
            return
        self._is_scanning = True
        self._scan_start_time = time.monotonic()
        self.scan_btn.configure(state="disabled", text=t("duplicates.scanning_btn"))
        self.delete_all_btn.configure(state="disabled")
        self.progress_bar.set(0.05)
        self.summary_label.configure(text=t("duplicates.scanning_summary"))
        self._set_base_progress(t("duplicates.loading_db"))

        if self._timer_job is None:
            self._timer_job = self.after(500, self._tick_elapsed_timer)

        strategy = self._get_strategy_key()
        threading.Thread(
            target=self._scan_worker,
            args=(strategy,),
            daemon=True,
        ).start()

    def _scan_worker(self, strategy: str) -> None:
        try:
            cfg = load_schedule_settings()
            skip_ph = bool(cfg.get("skip_cloud_placeholders", True))

            try:
                all_files = self.db.get_all_files(
                    include_content=False,
                    include_placeholders=not skip_ph,
                )
            except TypeError:
                all_files = self.db.get_all_files()

            cached_hashes = (
                self.db.get_cached_hashes()
                if hasattr(self.db, "get_cached_hashes")
                else {}
            )

            by_size: dict[int, list[dict]] = {}
            for item in all_files:
                if skip_ph and bool(item.get("is_placeholder", False)):
                    continue
                sz = int(item.get("size", 0) or 0)
                if sz <= 0:
                    continue
                by_size.setdefault(sz, []).append(item)
            candidates = [f for items in by_size.values() if len(items) > 1 for f in items]
            total_candidates = len(candidates)

            self.after(
                0,
                lambda c=total_candidates, a=len(all_files): self._set_base_progress(
                    t("duplicates.candidates_status", indexed=a, candidates=c)
                ),
            )

            new_hashes: list[tuple[str, str, int, float]] = []
            groups = find_duplicate_groups(
                all_files,
                keep_strategy=strategy,
                cached_hashes=cached_hashes,
                new_hashes_out=new_hashes,
                skip_placeholders=skip_ph,
            )

            if new_hashes and hasattr(self.db, "save_file_hashes"):
                try:
                    self.db.save_file_hashes(new_hashes)
                except Exception:
                    pass

            groups = self._apply_master_priority(groups, strategy)
            self.after(0, lambda g=groups, c=total_candidates: self._on_scan_finished(g, c))
        except Exception as exc:
            self.after(0, lambda err=str(exc): self._on_scan_error(err))

    def _on_scan_error(self, error_msg: str) -> None:
        self._is_scanning = False
        if self._timer_job is not None:
            self.after_cancel(self._timer_job)
            self._timer_job = None
        self.scan_btn.configure(state="normal", text=t("duplicates.find_btn"))
        self.progress_bar.set(0.0)
        self.summary_label.configure(text=t("duplicates.scan_failed"))
        self.progress_detail_label.configure(text=t("duplicates.error_prefix", error=error_msg))
        messagebox.showerror(t("duplicates.scan_error_title"), error_msg)

    def _on_scan_finished(self, groups: list[dict], candidate_count: int = 0) -> None:
        self._is_scanning = False
        if self._timer_job is not None:
            self.after_cancel(self._timer_job)
            self._timer_job = None

        elapsed_str = _format_elapsed(time.monotonic() - self._scan_start_time)
        self.progress_bar.set(1.0)
        self.scan_btn.configure(state="normal", text=t("duplicates.find_btn"))
        self.visible_groups_limit = GROUP_PAGE_SIZE
        self.groups = groups
        self._refresh_master_folders()
        self._refresh_summary_and_buttons()
        self.progress_detail_label.configure(
            text=t("duplicates.completed_status", elapsed=elapsed_str, candidates=candidate_count)
        )
        self._render_groups()

    def _show_more_groups(self) -> None:
        self.visible_groups_limit += GROUP_PAGE_SIZE
        self._render_groups()

    def _render_groups(self) -> None:
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()

        if not self.groups:
            ctk.CTkLabel(
                self.scroll_frame,
                text=t("duplicates.no_duplicates"),
                font=("Segoe UI", 13),
            ).grid(row=0, column=0, padx=12, pady=20, sticky="w")
            return

        shown_groups = self.groups[: self.visible_groups_limit]
        move_enabled = bool(self.move_to_master_var.get())
        target_master = self._get_selected_target_master()

        ctk.CTkLabel(
            self.scroll_frame,
            text=t("duplicates.showing_groups", shown=len(shown_groups), total=len(self.groups)),
            font=("Segoe UI", 12),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=6, pady=(2, 6))

        next_row = 1
        for idx, group in enumerate(shown_groups):
            card = ctk.CTkFrame(self.scroll_frame)
            card.grid(row=next_row, column=0, sticky="ew", pady=4)
            card.grid_columnconfigure(0, weight=1)
            next_row += 1

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 4))
            top.grid_columnconfigure(0, weight=1)

            short_hash = str(group.get("hash", ""))[:12]
            noisy_tag = "  [venv / recycle]" if _has_noisy_path(group["items"]) else ""
            master_status = (
                t("duplicates.tag_has_master")
                if group.get("has_master_file")
                else (
                    t("duplicates.tag_will_move")
                    if (move_enabled and target_master)
                    else t("duplicates.tag_no_master")
                )
            )

            header_text = t(
                "duplicates.group_header",
                idx=idx + 1,
                size=_format_size(int(group["size"])),
                reclaimable=_format_size(int(group["reclaimable_bytes"])),
                hash=short_hash,
                master_status=master_status,
                noisy=noisy_tag,
            )
            ctk.CTkLabel(
                top,
                text=header_text,
                font=("Segoe UI", 12, "bold"),
                anchor="w",
            ).grid(row=0, column=0, sticky="ew")

            group_removable = [
                str(it.get("path", ""))
                for it in group["items"]
                if not it.get("is_original") and not it.get("protected")
            ]
            if group_removable:
                ctk.CTkButton(
                    top,
                    text=t("duplicates.delete_copies_btn", count=len(group_removable)),
                    width=145,
                    height=24,
                    fg_color="#8B2635",
                    hover_color="#A83244",
                    command=lambda g=group, paths=group_removable: self._delete_paths(paths, [g]),
                ).grid(row=0, column=1, padx=(8, 0))

            lines: list[str] = []
            for item in group["items"]:
                p_str = str(item.get("path", ""))
                in_master = bool(item.get("is_in_master"))
                if item.get("is_original"):
                    if in_master:
                        tag = "[MASTER-KEPT]"
                    elif move_enabled and target_master:
                        tag = "[KEPT -> MASTER]"
                    else:
                        tag = "[KEPT]"
                elif item.get("protected"):
                    tag = "[MASTER/PROTECTED]" if in_master else "[PROTECTED]"
                else:
                    tag = "[MASTER-DUP]" if in_master else "[DUP]"
                lines.append(f"{tag} {p_str}")

            ctk.CTkLabel(
                card,
                text="\n".join(lines),
                font=("Consolas", 11),
                justify="left",
                anchor="w",
            ).grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))

        if len(shown_groups) < len(self.groups):
            remaining = len(self.groups) - len(shown_groups)
            ctk.CTkButton(
                self.scroll_frame,
                text=t(
                    "duplicates.show_more_groups",
                    next_count=min(GROUP_PAGE_SIZE, remaining),
                    remaining=remaining,
                ),
                command=self._show_more_groups,
            ).grid(row=next_row, column=0, pady=12)

    def _sync_moved_path_to_db(self, old_path: str, new_path: str) -> None:
        if old_path == new_path:
            return
        if hasattr(self.db, "update_file_path"):
            self.db.update_file_path(old_path, new_path)
            return

        if hasattr(self.db, "_connect"):
            new_p = Path(new_path)
            with self.db._connect() as conn:
                conn.execute(
                    "UPDATE files SET path = ?, name = ?, folder_path = ? WHERE path = ?",
                    (str(new_p), new_p.name, str(new_p.parent), old_path),
                )
                conn.commit()

    def _move_originals_to_master_if_needed(self, affected_groups: list[dict]) -> tuple[int, list[str]]:
        if not self.move_to_master_var.get():
            return 0, []

        target_master = self._get_selected_target_master()
        if not target_master:
            messagebox.showwarning(
                t("duplicates.warn_no_master_title"),
                t("duplicates.warn_no_master_msg"),
            )
            return 0, [t("duplicates.err_no_master")]

        moved_count = 0
        errors: list[str] = []
        seen_originals: set[str] = set()

        for group in affected_groups:
            if group.get("has_master_file"):
                continue

            orig_item = next((it for it in group.get("items", []) if it.get("is_original")), None)
            if not orig_item:
                continue

            orig_path = str(orig_item.get("path", ""))
            if not orig_path or orig_path in seen_originals:
                continue
            seen_originals.add(orig_path)

            if is_in_master_folder(orig_path, [target_master]):
                continue

            try:
                moved_dest = move_file_to_master(orig_path, target_master)
                self._sync_moved_path_to_db(orig_path, str(moved_dest))
                orig_item["path"] = str(moved_dest)
                moved_count += 1
            except Exception as exc:
                errors.append(f"{orig_path}: {exc}")

        return moved_count, errors

    def _delete_paths(self, file_paths: list[str], affected_groups: list[dict] | None = None) -> None:
        if not file_paths:
            return

        groups_to_check = affected_groups if affected_groups is not None else self.groups
        will_move_count = 0
        target_master = self._get_selected_target_master()
        if self.move_to_master_var.get() and target_master:
            for g in groups_to_check:
                if not g.get("has_master_file") and g.get("kept_path"):
                    if not is_in_master_folder(g["kept_path"], [target_master]):
                        will_move_count += 1

        extra_info = t("duplicates.move_first_note", count=will_move_count) if will_move_count else ""
        if not messagebox.askyesno(
            t("duplicates.confirm_del_title"),
            t("duplicates.confirm_del_msg", count=len(file_paths), extra=extra_info),
        ):
            return

        moved_count, move_errors = self._move_originals_to_master_if_needed(groups_to_check)
        if move_errors:
            messagebox.showerror(t("duplicates.err_master_move_title"), "\n".join(move_errors))
            if moved_count == 0:
                return

        res = delete_duplicate_files(
            file_paths,
            use_recycle_bin=self.recycle_var.get(),
        )
        if res["deleted"]:
            self.db.delete_files_by_paths(res["deleted"])
        if res["errors"]:
            messagebox.showerror(
                t("duplicates.err_title"),
                "\n".join(e["error"] for e in res["errors"]),
            )

        if moved_count:
            messagebox.showinfo(
                t("duplicates.info_master_title"),
                t("duplicates.info_master_moved", count=moved_count),
            )

        self._prune_deleted_from_groups(res["deleted"])

    def _on_delete_all_duplicates(self) -> None:
        removable_paths: list[str] = [
            str(item.get("path", ""))
            for group in self.groups
            for item in group["items"]
            if not item.get("is_original") and not item.get("protected")
        ]
        if not removable_paths:
            return

        total_bytes = sum(
            int(item.get("size", 0) or 0)
            for group in self.groups
            for item in group["items"]
            if not item.get("is_original") and not item.get("protected")
        )

        target_master = self._get_selected_target_master()
        will_move_count = 0
        if self.move_to_master_var.get() and target_master:
            for g in self.groups:
                if not g.get("has_master_file") and g.get("kept_path"):
                    if not is_in_master_folder(g["kept_path"], [target_master]):
                        will_move_count += 1

        extra_info = t("duplicates.move_first_note", count=will_move_count) if will_move_count else ""
        if not messagebox.askyesno(
            t("duplicates.confirm_del_all_title"),
            t(
                "duplicates.confirm_del_all_msg",
                count=len(removable_paths),
                size=_format_size(total_bytes),
                extra=extra_info,
            ),
        ):
            return

        moved_count, move_errors = self._move_originals_to_master_if_needed(self.groups)
        if move_errors:
            messagebox.showerror(t("duplicates.err_master_move_title"), "\n".join(move_errors))
            if moved_count == 0:
                return

        res = delete_duplicate_files(
            removable_paths,
            use_recycle_bin=self.recycle_var.get(),
        )
        if res["deleted"]:
            self.db.delete_files_by_paths(res["deleted"])

        lines = [t("duplicates.cleanup_deleted", count=len(res["deleted"]))]
        if moved_count:
            lines.append(t("duplicates.cleanup_moved", count=moved_count))
        if res["skipped_protected"]:
            lines.append(t("duplicates.cleanup_skipped", count=len(res["skipped_protected"])))
        if res["errors"]:
            lines.append(t("duplicates.cleanup_errors", count=len(res["errors"])))

        messagebox.showinfo(t("duplicates.cleanup_result_title"), "\n".join(lines))
        self._prune_deleted_from_groups(res["deleted"])