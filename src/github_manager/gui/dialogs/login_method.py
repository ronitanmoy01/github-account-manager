"""Pick how to sign in: GitHub OAuth App device flow (recommended) or a PAT."""

from __future__ import annotations

from collections.abc import Callable

from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from github_manager.gui.pages.base import make_button


class LoginMethodDialog(QDialog):
    def __init__(
        self,
        parent,
        *,
        on_oauth: Callable[[], None],
        on_token: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add GitHub account")
        self.setModal(True)
        self.setMinimumWidth(540)
        self._on_oauth = on_oauth
        self._on_token = on_token

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)

        heading = QLabel("How do you want to sign in?")
        heading.setProperty("role", "big")
        layout.addWidget(heading)

        hint = QLabel(
            "Both methods connect a real GitHub account. Credentials are encrypted "
            "with the OS keyring before they touch disk."
        )
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        layout.addWidget(
            self._option(
                "Sign in with GitHub (OAuth, recommended)",
                "Open github.com/login/device and type a short code. No token to create or paste.",
                self._choose_oauth,
            )
        )
        layout.addWidget(
            self._option(
                "Personal access token (optional)",
                "Paste a classic or fine-grained PAT you created on github.com.",
                self._choose_token,
            )
        )

        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(make_button("Cancel", self.reject, variant="ghost"))
        layout.addLayout(footer)

    def _option(self, title: str, description: str, command: Callable[[], None]) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        outer = QHBoxLayout(card)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(12)
        text = QVBoxLayout()
        text.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("sectionTitle")
        text.addWidget(title_label)
        desc = QLabel(description)
        desc.setProperty("role", "muted")
        desc.setWordWrap(True)
        text.addWidget(desc)
        outer.addLayout(text, 1)
        outer.addWidget(make_button("Continue", command))
        return card

    def _choose_oauth(self) -> None:
        callback = self._on_oauth
        self.accept()
        callback()

    def _choose_token(self) -> None:
        callback = self._on_token
        self.accept()
        callback()
