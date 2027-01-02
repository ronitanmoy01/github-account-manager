"""Transient notification banner anchored at the bottom-right of the window."""

from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QLabel, QWidget

from github_manager.gui import theme

_KIND_TOKEN = {"success": "success", "error": "error", "info": "accent", "warning": "warning"}


class Toast(QLabel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setFixedWidth(380)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, message: str, kind: str = "success", duration_ms: int = 4000) -> None:
        token = _KIND_TOKEN.get(kind, "accent")
        background = theme.color(token)
        foreground = "#0D1117" if token == "warning" else "#FFFFFF"
        self.setText(message)
        self.setStyleSheet(
            f"background: {background}; color: {foreground}; border-radius: 8px; "
            "padding: 10px 14px; font-weight: 600;"
        )
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start(duration_ms)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.move(
                max(8, parent.width() - self.width() - 24),
                max(8, parent.height() - self.height() - 24),
            )
