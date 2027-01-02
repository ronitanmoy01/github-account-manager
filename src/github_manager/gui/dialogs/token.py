"""Optional personal-access-token entry in a masked field; the value stays in memory only."""

from __future__ import annotations

from collections.abc import Callable

from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from github_manager.gui.pages.base import make_button

DEFAULT_PROMPT = "Personal Access Token (classic with public_repo scope, or fine-grained):"


class TokenDialog(QDialog):
    def __init__(
        self,
        parent,
        title: str,
        on_submit: Callable[[str], None] | None = None,
        *,
        prompt: str = DEFAULT_PROMPT,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(480)
        self._on_submit = on_submit

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)

        heading = QLabel(title)
        heading.setProperty("role", "big")
        layout.addWidget(heading)

        hint = QLabel(prompt)
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.entry = QLineEdit()
        self.entry.setEchoMode(QLineEdit.Password)
        self.entry.setPlaceholderText("ghp_… / github_pat_…")
        self.entry.setMinimumHeight(32)
        self.entry.returnPressed.connect(self._submit)
        row.addWidget(self.entry, 1)
        show = QCheckBox("Show")
        show.toggled.connect(self._toggle_show)
        row.addWidget(show)
        layout.addLayout(row)

        self._error = QLabel("")
        self._error.setProperty("role", "error")
        self._error.setWordWrap(True)
        layout.addWidget(self._error)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(make_button("Cancel", self.reject, variant="ghost"))
        buttons.addWidget(make_button("Validate & Save", self._submit, variant="primary"))
        layout.addLayout(buttons)

    def _toggle_show(self, visible: bool) -> None:
        self.entry.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)

    def _submit(self) -> None:
        token = self.entry.text().strip()
        if not token:
            self._error.setText("Paste a token first.")
            return
        callback = self._on_submit
        self.accept()
        if callback is not None:
            callback(token)
