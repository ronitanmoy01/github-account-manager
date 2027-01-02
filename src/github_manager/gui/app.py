"""Qt application bootstrap (``gam-gui`` entry point and ``gam gui``)."""

from __future__ import annotations

import signal
import sys

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QFont, QIcon
from PyQt5.QtWidgets import QApplication

from github_manager.app import AppContext
from github_manager.gui import theme
from github_manager.gui.components.icons import pixmap
from github_manager.gui.main_window import MainWindow
from github_manager.version import APP_NAME, __version__


def _build_app(argv: list[str]) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName("GitHub Account Manager")
    app.setApplicationVersion(__version__)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(QIcon(pixmap("logo", "#F0F6FC", 24)))
    return app


def main(ctx: AppContext | None = None) -> int:
    app = _build_app(sys.argv if QApplication.instance() is None else [])
    context = ctx or AppContext()
    theme.apply(app, context.settings.theme)
    window = MainWindow(context)
    window.show()

    # Ctrl+C in the launching terminal closes the window cleanly.
    signal.signal(signal.SIGINT, lambda *_args: window.close())
    heartbeat = QTimer()
    heartbeat.start(250)
    heartbeat.timeout.connect(lambda: None)  # lets Python run signal handlers while Qt idles

    code = app.exec_()
    try:
        context.close()
    except Exception:
        pass
    return code


if __name__ == "__main__":  # pragma: no cover - `python -m github_manager.gui.app`
    sys.exit(main())
