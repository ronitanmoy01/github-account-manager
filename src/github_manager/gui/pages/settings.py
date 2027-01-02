"""Settings page: appearance, connection behaviour, storage paths, backup, and token security."""

from __future__ import annotations

import os

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from github_manager.gui import theme
from github_manager.gui.pages.base import BasePage
from github_manager.gui.worker import run_task


class SettingsPage(BasePage):
    title = "Settings"
    subtitle = "Appearance, connection behaviour, storage paths, backup, and token security."

    def __init__(self, app) -> None:
        super().__init__(app)
        self._build()

    def _section(self, title: str) -> QVBoxLayout:
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(self.heading(title))
        self.body_layout.addWidget(card)
        return layout

    def _build(self) -> None:
        # ----- appearance -------------------------------------------------
        layout = self._section("Appearance")
        row = QHBoxLayout()
        row.setSpacing(10)
        label = QLabel("Theme")
        label.setMinimumWidth(220)
        row.addWidget(label)
        self._theme = QComboBox()
        self._theme.addItems(list(theme.THEMES))
        self._theme.setCurrentText(self.app.ctx.settings.theme)
        self._theme.currentTextChanged.connect(self._apply_theme)
        row.addWidget(self._theme)
        row.addStretch(1)
        layout.addLayout(row)

        # ----- connection -------------------------------------------------
        layout = self._section("Connection")
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(8)
        self._timeout = self.input(text=str(self.app.ctx.settings.request_timeout))
        self._timeout.setMaximumWidth(120)
        self._workers = self.input(text=str(self.app.ctx.settings.max_workers))
        self._workers.setMaximumWidth(120)
        form.addRow("Request timeout (seconds)", self._timeout)
        form.addRow("Parallel workers (status checks)", self._workers)
        layout.addLayout(form)
        layout.addWidget(
            self.muted(
                "Settings apply to both the GUI and the CLI. "
                "Changing the timeout or worker count takes effect on the next launch."
            )
        )
        save_row = QHBoxLayout()
        save_row.addWidget(self.button("Save", self._save, variant="primary", icon_name="check"))
        save_row.addStretch(1)
        layout.addLayout(save_row)

        # ----- storage ----------------------------------------------------
        layout = self._section("Storage")
        paths = self.app.ctx.configuration.paths()
        for label_text, value in paths.items():
            row = QHBoxLayout()
            row.setSpacing(10)
            key = QLabel(label_text)
            key.setProperty("role", "muted")
            key.setMinimumWidth(120)
            row.addWidget(key)
            value_label = QLabel(value)
            value_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value_label.setWordWrap(True)
            row.addWidget(value_label, 1)
            row.addWidget(
                self.button("Copy", lambda v=value: self.copy(v, "Path copied."), icon_name="copy")
            )
            layout.addLayout(row)
        override = os.environ.get("GAM_CONFIG_DIR") or "(not set)"
        layout.addWidget(self.muted(f"GAM_CONFIG_DIR override: {override}"))
        backup_row = QHBoxLayout()
        backup_row.addWidget(self.button("Back up database", self._backup, icon_name="refresh"))
        backup_row.addStretch(1)
        layout.addLayout(backup_row)

        # ----- security ---------------------------------------------------
        layout = self._section("Security")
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
        for note in notes:
            layout.addWidget(self.muted(f"•  {note}"))
        validate_row = QHBoxLayout()
        validate_row.addWidget(
            self.button("Validate all accounts", self._validate_all, icon_name="check")
        )
        validate_row.addStretch(1)
        layout.addLayout(validate_row)

    # ----- actions --------------------------------------------------------
    def _apply_theme(self, value: str) -> None:
        if value not in theme.THEMES:
            return
        self.app.ctx.save_settings(theme=value)
        self.app.on_theme_changed()
        self.notify(f"Theme set to {value}.", "success")

    def _save(self) -> None:
        try:
            timeout = float(self._timeout.text())
            workers = int(self._workers.text())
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

        run_task(
            self.app.ctx.database.backup,
            self.app.ctx.configuration.backups_dir,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _validate_all(self) -> None:
        if not self.app.ctx.accounts.list_accounts():
            self.notify("No accounts to validate.", "info")
            return
        self.set_busy(True, "Validating accounts…")

        def done(results) -> None:
            self.set_busy(False)
            valid = sum(1 for r in results if r.valid)
            self.notify(f"{valid}/{len(results)} accounts valid.", "success")

        run_task(
            self.app.ctx.accounts.validate_all,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )
