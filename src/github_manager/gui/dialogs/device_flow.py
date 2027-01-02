"""GitHub OAuth App device flow: show the user code, poll off-thread, report the result."""

from __future__ import annotations

import threading
import webbrowser
from collections.abc import Callable

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
)

from github_manager.gui.pages.base import make_button
from github_manager.gui.worker import run_task


def _copy_to_clipboard(text: str) -> bool:
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return False
    clipboard.setText(text)
    return True


class DeviceFlowDialog(QDialog):
    pending = pyqtSignal()

    def __init__(
        self,
        parent,
        accounts,
        *,
        relogin: str | None = None,
        on_success: Callable[[object], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._relogin = relogin
        self._accounts = accounts
        self._on_success = on_success
        self._cancelled = threading.Event()
        self._code = None
        self.pending.connect(self._on_pending)

        self.setWindowTitle(f"Re-login — {relogin}" if relogin else "Sign in with GitHub")
        self.setModal(True)
        self.setMinimumWidth(540)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)

        heading = QLabel(
            f"Re-authenticate {relogin} with GitHub" if relogin else "Sign in with GitHub"
        )
        heading.setProperty("role", "big")
        layout.addWidget(heading)

        intro = QLabel(
            "Open https://github.com/login/device and enter the code below. "
            "Authorising grants the public_repo scope only. "
            "This window updates automatically once you approve."
        )
        intro.setProperty("role", "muted")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        code_card = QFrame()
        code_card.setObjectName("card")
        code_row = QHBoxLayout(code_card)
        code_row.setContentsMargins(18, 14, 14, 14)
        code_row.setSpacing(8)
        self._code_label = QLabel("Requesting code…")
        self._code_label.setObjectName("statValue")
        self._code_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        code_row.addWidget(self._code_label, 1)
        self._copy_button = make_button("Copy code", self._copy_code)
        self._copy_button.setEnabled(False)
        code_row.addWidget(self._copy_button)
        self._open_button = make_button("Open GitHub", self._open_browser, variant="ghost")
        self._open_button.setEnabled(False)
        code_row.addWidget(self._open_button)
        layout.addWidget(code_card)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        layout.addWidget(self._progress)

        self._status = QLabel("Contacting GitHub…")
        self._status.setProperty("role", "muted")
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self._cancel_button = make_button("Cancel", self._cancel, variant="ghost")
        footer.addWidget(self._cancel_button)
        layout.addLayout(footer)

        run_task(
            self._accounts.start_device_login,
            on_result=self._show_code,
            on_error=self._fail,
        )

    # ----- worker callbacks ----------------------------------------------
    def _show_code(self, code) -> None:
        if self._cancelled.is_set():
            return
        self._code = code
        self._code_label.setText(code.user_code)
        self._copy_button.setEnabled(True)
        self._open_button.setEnabled(True)
        copied = _copy_to_clipboard(code.user_code)
        prefix = "Code copied to the clipboard. " if copied else ""
        self._status.setText(f"{prefix}Waiting for approval at {code.verification_uri} …")
        self._open_browser()
        run_task(
            self._complete,
            code,
            on_result=self._done,
            on_error=self._fail,
        )

    def _complete(self, code):
        if self._relogin:
            return self._accounts.complete_device_relogin(
                self._relogin, code, should_cancel=self._cancelled.is_set
            )
        return self._accounts.complete_device_login(code, should_cancel=self._cancelled.is_set)

    def _on_pending(self) -> None:
        if not self._cancelled.is_set():
            self._status.setText("Waiting for approval…")

    def _copy_code(self) -> None:
        if self._code is None:
            return
        if _copy_to_clipboard(self._code.user_code):
            self._status.setText("Code copied to the clipboard.")

    def _open_browser(self) -> None:
        if self._code is not None:
            try:
                webbrowser.open(self._code.verification_uri)
            except Exception:
                pass  # the URL is shown in the dialog anyway

    def _done(self, view) -> None:
        if self._cancelled.is_set():
            return
        callback = self._on_success
        self.accept()
        if callback is not None:
            callback(view)

    def _fail(self, exc: Exception) -> None:
        if self._cancelled.is_set():
            return
        self._progress.hide()
        self._status.setProperty("role", "error")
        self._status.style().unpolish(self._status)
        self._status.style().polish(self._status)
        self._status.setText(str(exc))
        self._cancel_button.setText("Close")

    # ----- dialog lifecycle ----------------------------------------------
    def _cancel(self) -> None:
        self.reject()

    def reject(self) -> None:
        self._cancelled.set()
        super().reject()
