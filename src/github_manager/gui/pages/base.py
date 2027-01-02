"""Shared page scaffold: title row, actions area, scrollable body, busy state."""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from github_manager.gui import theme
from github_manager.gui.components.icons import icon


def clipboard_text() -> str:
    clipboard = QApplication.clipboard()
    return clipboard.text() if clipboard is not None else ""


def copy_text(text: str) -> bool:
    if not text:
        return False
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return False
    clipboard.setText(text)
    return True


def make_button(
    text: str,
    slot=None,
    *,
    variant: str = "default",
    icon_name: str | None = None,
) -> QPushButton:
    button = QPushButton(text)
    if variant in ("primary", "danger", "ghost"):
        button.setProperty("variant", variant)
    if icon_name:
        color = "#FFFFFF" if variant in ("primary", "danger") else theme.color("muted")
        button.setIcon(icon(icon_name, color, 16))
    if slot is not None:
        button.clicked.connect(slot)
    return button


class BasePage(QWidget):
    title = "Page"
    subtitle = ""

    def __init__(self, app) -> None:
        super().__init__()
        self.app = app
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 18)
        outer.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title_label = QLabel(self.title)
        title_label.setObjectName("pageTitle")
        titles.addWidget(title_label)
        if self.subtitle:
            sub = QLabel(self.subtitle)
            sub.setProperty("role", "muted")
            sub.setWordWrap(True)
            titles.addWidget(sub)
        header.addLayout(titles, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        header.addLayout(self.actions)
        outer.addLayout(header)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        outer.addWidget(self.progress)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body.setObjectName("body")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 2, 6, 4)
        self.body_layout.setSpacing(16)
        self.body_layout.setAlignment(Qt.AlignTop)
        self._scroll.setWidget(self.body)
        outer.addWidget(self._scroll, 1)

    # ----- helpers --------------------------------------------------------
    def card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        return frame

    def button(
        self,
        text: str,
        command=None,
        *,
        variant: str = "default",
        icon_name: str | None = None,
    ) -> QPushButton:
        return make_button(text, command, variant=variant, icon_name=icon_name)

    def input(self, placeholder: str = "", text: str = "") -> QLineEdit:
        field = QLineEdit(text)
        field.setPlaceholderText(placeholder)
        field.setMinimumHeight(32)
        return field

    def heading(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionTitle")
        return label

    def muted(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("role", "muted")
        label.setWordWrap(True)
        return label

    def copy(self, text: str, message: str = "Copied to clipboard.") -> None:
        if copy_text(text):
            self.notify(message, "success")

    def paste_into(self, field: QLineEdit) -> None:
        text = clipboard_text().strip()
        if not text:
            self.notify("Clipboard is empty.", "info")
            return
        field.setText(text)

    def notify(self, message: str, kind: str = "success") -> None:
        self.app.notify(message, kind)

    def set_busy(self, busy: bool, text: str = "Working…") -> None:
        self._busy = busy
        if busy:
            self.progress.show()
            self.app.set_status(text)
        else:
            self.progress.hide()
            self.app.set_status("Ready")

    def is_busy(self) -> bool:
        return self._busy

    def clear_body(self) -> None:
        while self.body_layout.count():
            item = self.body_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def empty_state(self, message: str) -> None:
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 36, 24, 36)
        layout.setSpacing(10)
        hint = self.muted(message)
        hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(hint)
        self.body_layout.addWidget(card)

    def refresh(self) -> None:  # overridden by pages with remote data
        pass
