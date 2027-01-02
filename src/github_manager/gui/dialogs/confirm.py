"""Confirmation dialog for destructive or API-changing actions."""

from __future__ import annotations

from collections.abc import Callable

from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from github_manager.gui.pages.base import make_button


class ConfirmDialog(QDialog):
    def __init__(
        self,
        parent,
        title: str,
        message: str,
        *,
        confirm_label: str = "Confirm",
        danger: bool = False,
        on_confirm: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(440)
        self._on_confirm = on_confirm

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        label = QLabel(message)
        label.setWordWrap(True)
        layout.addWidget(label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(make_button("Cancel", self.reject, variant="ghost"))
        buttons.addWidget(
            make_button(confirm_label, self._confirm, variant="danger" if danger else "primary")
        )
        layout.addLayout(buttons)

    def _confirm(self) -> None:
        callback = self._on_confirm
        self.accept()
        if callback is not None:
            callback()
