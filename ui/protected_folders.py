import os
import customtkinter as ctk
from tkinter import filedialog

from core.i18n import t
from core.protection import (
    add_protected_folder,
    load_protected_folders,
    remove_protected_folder,
)


class ProtectedFoldersPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent)

        title = ctk.CTkLabel(
            self,
            text=t("protected.title"),
            font=("Segoe UI", 24, "bold"),
        )
        title.pack(pady=20)

        add_button = ctk.CTkButton(
            self,
            text=t("protected.add_folder"),
            command=self.add_folder,
        )
        add_button.pack(pady=10)

        self.folders_frame = ctk.CTkFrame(self)
        self.folders_frame.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=20,
        )

        self.refresh_folder_list()

    def refresh_folder_list(self):
        for widget in self.folders_frame.winfo_children():
            widget.destroy()

        folders = load_protected_folders()

        if not folders:
            ctk.CTkLabel(
                self.folders_frame,
                text=t("protected.empty"),
            ).pack(pady=20)
            return

        for folder in folders:
            card = ctk.CTkFrame(self.folders_frame)
            card.pack(
                fill="x",
                padx=10,
                pady=5,
            )

            folder_name = os.path.basename(folder)
            if not folder_name:
                folder_name = folder

            header = ctk.CTkFrame(card)
            header.pack(
                fill="x",
                padx=10,
                pady=(8, 2),
            )

            ctk.CTkLabel(
                header,
                text=f"📦 {folder_name}",
                font=("Segoe UI", 15, "bold"),
            ).pack(side="left")

            ctk.CTkButton(
                header,
                text=t("protected.remove_btn"),
                width=95,
                fg_color="#c0392b",
                hover_color="#a5281b",
                command=lambda p=folder: self.remove_folder(p),
            ).pack(side="right")

            ctk.CTkLabel(
                card,
                text=folder,
                anchor="w",
            ).pack(
                fill="x",
                padx=10,
                pady=(0, 8),
            )

    def add_folder(self):
        folder = filedialog.askdirectory(title=t("protected.dlg_select_folder"))

        if folder:
            add_protected_folder(folder)
            self.refresh_folder_list()

    def remove_folder(self, folder):
        dialog = ctk.CTkToplevel(self)
        dialog.title(t("protected.confirm_title"))
        dialog.geometry("450x220")
        dialog.resizable(False, False)

        dialog.grab_set()

        ctk.CTkLabel(
            dialog,
            text=t("protected.confirm_header"),
            font=("Segoe UI", 18, "bold"),
        ).pack(pady=(20, 10))

        ctk.CTkLabel(
            dialog,
            text=folder,
            wraplength=400,
        ).pack(pady=(0, 10))

        ctk.CTkLabel(
            dialog,
            text=t("protected.confirm_msg"),
        ).pack(pady=(0, 15))

        button_frame = ctk.CTkFrame(dialog)
        button_frame.pack(pady=10)

        ctk.CTkButton(
            button_frame,
            text=t("protected.cancel"),
            command=dialog.destroy,
        ).pack(
            side="left",
            padx=10,
        )

        ctk.CTkButton(
            button_frame,
            text=t("protected.remove"),
            fg_color="#c0392b",
            hover_color="#a5281b",
            command=lambda: self.confirm_remove(folder, dialog),
        ).pack(
            side="left",
            padx=10,
        )

    def confirm_remove(self, folder, dialog):
        remove_protected_folder(folder)
        dialog.destroy()
        self.refresh_folder_list()