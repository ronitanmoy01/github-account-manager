"""Settings page: theme, request settings, paths, backup, and security info."""

from __future__ import annotations

import os
import tkinter as tk

import customtkinter as ctk

from github_manager.ui.pages.base import BasePage
from github_manager.ui.theme import THEME_CHOICES, apply_appearance
from github_manager.ui.worker import run_in_thread


class SettingsPage(BasePage):
    title = "Settings"
    subtitle = "Appearance, connection behaviour, storage paths, backup, and token security."

    def __init__(self, master: tk.Misc, app) -> None:
        super().__init__(master, app)
        self._theme = tk.StringVar(value=app.ctx.settings.theme)
        self._timeout = tk.StringVar(value=str(app.ctx.settings.request_timeout))
        self._workers = tk.StringVar(value=str(app.ctx.settings.max_workers))
        self._build()

    def _section(self, row: int, title: str) -> ctk.CTkFrame:
        card = self.card()
        card.grid(row=row, column=0, sticky="ew", padx=8, pady=(0, 12))
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text=title, font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=16, pady=(14, 8)
        )
        return card

    def _build(self) -> None:
        card = self._section(0, "Appearance")
        ctk.CTkLabel(card, text="Theme", anchor="w").grid(row=1, column=0, sticky="w", padx=16)
        ctk.CTkSegmentedButton(
            card, values=list(THEME_CHOICES), variable=self._theme, command=self._apply_theme
        ).grid(row=1, column=1, sticky="w", padx=8, pady=(0, 14))

        card = self._section(1, "Connection")
        ctk.CTkLabel(card, text="Request timeout (seconds)", anchor="w").grid(
            row=1, column=0, sticky="w", padx=16, pady=4
        )
        ctk.CTkEntry(card, textvariable=self._timeout, width=100).grid(
            row=1, column=1, sticky="w", padx=8, pady=4
        )
        ctk.CTkLabel(card, text="Parallel workers (status checks)", anchor="w").grid(
            row=2, column=0, sticky="w", padx=16, pady=4
        )
        ctk.CTkEntry(card, textvariable=self._workers, width=100).grid(
            row=2, column=1, sticky="w", padx=8, pady=4
        )
        ctk.CTkLabel(
            card,
            text="Settings apply to both the GUI and the CLI.",
            text_color=self.colors["muted"],
        ).grid(row=3, column=0, columnspan=3, sticky="w", padx=16, pady=(4, 0))
        self.button(card, "Save", self._save, width=100).grid(
            row=4, column=0, sticky="w", padx=16, pady=(8, 14)
        )

        card = self._section(2, "Storage")
        paths = self.app.ctx.configuration.paths()
        for i, (label, value) in enumerate(paths.items(), start=1):
            ctk.CTkLabel(card, text=label, anchor="w", text_color=self.colors["muted"]).grid(
                row=i, column=0, sticky="w", padx=16, pady=2
            )
            ctk.CTkLabel(
                card,
                text=value,
                anchor="w",
                font=ctk.CTkFont(family="Consolas", size=11),
            ).grid(row=i, column=1, columnspan=2, sticky="w", padx=8, pady=2)
        row = len(paths) + 1
        ctk.CTkLabel(
            card,
            text=f"GAM_CONFIG_DIR override: {os.environ.get('GAM_CONFIG_DIR') or '(not set)'}",
            text_color=self.colors["muted"],
        ).grid(row=row, column=0, columnspan=3, sticky="w", padx=16, pady=(6, 0))
        self.button(card, "Back up database", self._backup, width=150).grid(
            row=row + 1, column=0, sticky="w", padx=16, pady=(10, 14)
        )

        card = self._section(3, "Security")
        notes = (
            "Sign-in uses the GitHub OAuth App device flow (code at github.com/login/device). "
            "No Client Secret, backend server or embedded secret is used.",
            "OAuth App tokens request only the public_repo scope, which covers starring "
            "public repositories; no GitHub App installation is needed.",
            "Personal access tokens remain supported as an optional second sign-in method.",
            "Tokens are encrypted with Fernet (AES-128-CBC + HMAC) before being stored in SQLite.",
            "The encryption key lives in the OS keyring (Windows Credential Manager, "
            "macOS Keychain, or Secret Service on Linux) — never on disk.",
            "The database stores only ciphertext, your GitHub login, avatar URL and token scopes.",
            "Tokens are sent only to https://api.github.com over HTTPS with TLS verification on.",
        )
        for i, text in enumerate(notes, start=1):
            ctk.CTkLabel(
                card,
                text=f"•  {text}",
                anchor="w",
                justify="left",
                wraplength=760,
                text_color=self.colors["muted"],
            ).grid(row=i, column=0, columnspan=3, sticky="w", padx=16, pady=2)
        self.button(card, "Validate all accounts", self._validate_all, width=170).grid(
            row=len(notes) + 1, column=0, sticky="w", padx=16, pady=(10, 14)
        )

    def _apply_theme(self, value: str) -> None:
        apply_appearance(value)
        self.app.ctx.save_settings(theme=value)
        self.app.on_theme_changed()
        self.notify(f"Theme set to {value}.", "success")

    def _save(self) -> None:
        try:
            timeout = float(self._timeout.get())
            workers = int(self._workers.get())
            self.app.ctx.save_settings(request_timeout=timeout, max_workers=workers)
        except ValueError as exc:
            self.notify(f"Invalid setting: {exc}", "error")
            return
        self.notify("Settings saved.", "success")

    def _backup(self) -> None:
        self.set_busy(True, "Backing up database…")

        def done(path) -> None:
            self.set_busy(False)
            self.notify(f"Backup written to {path}", "success")

        run_in_thread(
            self,
            self.app.ctx.database.backup,
            self.app.ctx.configuration.backups_dir,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _validate_all(self) -> None:
        self.set_busy(True, "Validating accounts…")

        def done(results) -> None:
            self.set_busy(False)
            valid = sum(1 for r in results if r.valid)
            self.notify(f"{valid}/{len(results)} accounts valid.", "success")

        run_in_thread(
            self,
            self.app.ctx.accounts.validate_all,
            on_success=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )
