"""Coloured status pill."""

from __future__ import annotations

from PyQt5.QtWidgets import QLabel, QWidget

from github_manager.gui import theme


class Badge(QLabel):
    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(label, parent)
        self.set_status(label)

    def set_status(self, label: str) -> None:
        self.setText(label)
        token = theme.badge_color(label) or "muted"
        self.setStyleSheet(
            f"color: {theme.color(token)}; font-weight: 600; background: transparent;"
        )
