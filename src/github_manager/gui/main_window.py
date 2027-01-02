"""Application shell: sidebar navigation, stacked pages, status bar, account dialogs."""

from __future__ import annotations

from collections.abc import Callable

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from github_manager.app import AppContext
from github_manager.gui import theme
from github_manager.gui.components.icons import nav_icon, pixmap
from github_manager.gui.components.toast import Toast
from github_manager.gui.dialogs import DeviceFlowDialog, LoginMethodDialog, TokenDialog
from github_manager.gui.pages.base import make_button
from github_manager.gui.worker import run_task
from github_manager.version import __version__

STAR_PREFIX = "star:"
FOLLOW_PREFIX = "follow:"

NAV = [
    ("dashboard", "Dashboard", "dashboard"),
    ("accounts", "Accounts", "accounts"),
    ("repositories", "Repositories", "repositories"),
    ("following", "Following", "following"),
    ("activity", "Activity", "activity"),
    ("settings", "Settings", "settings"),
]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext | None = None) -> None:
        self.ctx = ctx or AppContext()
        super().__init__()
        self.setWindowTitle("GitHub Account Manager")
        self.resize(1240, 800)
        self.setMinimumSize(1000, 640)

        # Latest star/follow results are persisted so the dashboard shows them next launch.
        self._star_results: dict[str, str] = self.ctx.database.state_prefix(STAR_PREFIX)
        self._follow_results: dict[str, str] = self.ctx.database.state_prefix(FOLLOW_PREFIX)
        self._nav_buttons: dict[str, QPushButton] = {}
        self._pages: dict[str, QWidget] = {}
        self._current: str | None = None
        self._account_count = 0

        self._build_layout()
        self.show_page("dashboard")

    # Pages read services off the shell; proxy them to the shared context.
    @property
    def accounts(self):
        return self.ctx.accounts

    @property
    def repositories(self):
        return self.ctx.repositories

    @property
    def stars(self):
        return self.ctx.stars

    @property
    def follows(self):
        return self.ctx.follows

    @property
    def activity(self):
        return self.ctx.activity

    @property
    def database(self):
        return self.ctx.database

    # ----- layout ---------------------------------------------------------
    def _build_layout(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._sidebar = QWidget()
        self._sidebar.setObjectName("sidebar")
        self._sidebar.setFixedWidth(236)
        side = QVBoxLayout(self._sidebar)
        side.setContentsMargins(0, 22, 0, 16)
        side.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(20, 0, 20, 12)
        logo = QLabel()
        logo.setPixmap(pixmap("logo", theme.color("accent"), 28))
        brand_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        title = QLabel("GitHub")
        title.setObjectName("brand")
        brand_text.addWidget(title)
        sub = QLabel("Account Manager")
        sub.setObjectName("brandSub")
        brand_text.addWidget(sub)
        brand_row.addLayout(brand_text, 1)
        side.addLayout(brand_row)

        nav_caption = QLabel("MENU")
        nav_caption.setObjectName("statLabel")
        nav_caption.setContentsMargins(22, 4, 0, 2)
        side.addWidget(nav_caption)

        self._nav = QListWidget()
        self._nav.setObjectName("nav")
        self._nav.setIconSize(QSize(18, 18))
        self._nav.setFocusPolicy(Qt.NoFocus)
        self._nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._nav.setFixedHeight(len(NAV) * 44 + 8)
        for key, label, icon_name in NAV:
            item = QListWidgetItem(
                nav_icon(icon_name, theme.color("muted"), theme.color("accent")), label
            )
            item.setData(Qt.UserRole, key)
            item.setSizeHint(QSize(0, 40))
            self._nav.addItem(item)
        self._nav.currentRowChanged.connect(self._on_nav_changed)
        side.addWidget(self._nav)
        side.addStretch(1)

        count_wrap = QHBoxLayout()
        count_wrap.setContentsMargins(20, 0, 20, 4)
        self._count_label = QLabel("0 accounts")
        self._count_label.setProperty("role", "muted")
        count_wrap.addWidget(self._count_label)
        count_wrap.addStretch(1)
        side.addLayout(count_wrap)

        add = make_button("Add account", self.open_add_account, variant="primary", icon_name="plus")
        add.setMinimumHeight(38)
        add_wrap = QHBoxLayout()
        add_wrap.setContentsMargins(16, 0, 16, 0)
        add_wrap.addWidget(add)
        side.addLayout(add_wrap)

        version = QLabel(f"Version {__version__}")
        version.setProperty("role", "muted")
        version.setAlignment(Qt.AlignCenter)
        version.setContentsMargins(0, 10, 0, 0)
        side.addWidget(version)
        root.addWidget(self._sidebar)

        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        self._status_label = QLabel("Ready")
        self._status_label.setProperty("role", "muted")
        status_bar = QStatusBar()
        status_bar.addWidget(self._status_label, 1)
        self.setStatusBar(status_bar)

        self._toast = Toast(central)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if hasattr(self, "_toast"):
            self._toast.reposition()

    # ----- navigation -----------------------------------------------------
    def _create_page(self, key: str) -> QWidget:
        from github_manager.gui.pages.accounts import AccountsPage
        from github_manager.gui.pages.activity import ActivityPage
        from github_manager.gui.pages.dashboard import DashboardPage
        from github_manager.gui.pages.following import FollowingPage
        from github_manager.gui.pages.repositories import RepositoriesPage
        from github_manager.gui.pages.settings import SettingsPage

        mapping: dict[str, Callable[[object], QWidget]] = {
            "dashboard": DashboardPage,
            "accounts": AccountsPage,
            "repositories": RepositoriesPage,
            "following": FollowingPage,
            "activity": ActivityPage,
            "settings": SettingsPage,
        }
        page = mapping[key](self)
        self._stack.addWidget(page)
        return page

    def show_page(self, key: str) -> None:
        if key not in dict((k, 1) for k, _l, _i in NAV):
            raise KeyError(f"Unknown page {key!r}")
        if key not in self._pages:
            self._pages[key] = self._create_page(key)
        page = self._pages[key]
        self._stack.setCurrentWidget(page)
        self._current = key
        row = [k for k, _l, _i in NAV].index(key)
        if self._nav.currentRow() != row:
            self._nav.blockSignals(True)
            self._nav.setCurrentRow(row)
            self._nav.blockSignals(False)
        on_show = getattr(page, "on_show", None)
        if callable(on_show):
            on_show()
        else:
            page.refresh()

    def _on_nav_changed(self, row: int) -> None:
        if 0 <= row < len(NAV):
            self.show_page(NAV[row][0])

    def on_theme_changed(self) -> None:
        """Re-apply the QSS and rebuild pages so resolved colours follow the new mode."""
        app = QApplication.instance()
        theme.apply(app, self.ctx.settings.theme)
        current = self._current or "dashboard"
        for _key, page in self._pages.items():
            self._stack.removeWidget(page)
            page.deleteLater()
        self._pages.clear()
        for row, (_key, _label, icon_name) in enumerate(NAV):
            self._nav.item(row).setIcon(
                nav_icon(icon_name, theme.color("muted"), theme.color("accent"))
            )
        self.show_page(current)

    # ----- shared UI helpers ---------------------------------------------
    def notify(self, message: str, kind: str = "success") -> None:
        self._toast.show_message(message, kind)

    def set_status(self, text: str) -> None:
        self._status_label.setText(text)

    def check_status(self, *, repository: str | None = None, follow_user: str | None = None):
        return self.ctx.check_status(repository=repository, follow_user=follow_user)

    def set_account_count(self, count: int) -> None:
        self._account_count = count
        self._count_label.setText(f"{count} account{'s' if count != 1 else ''}")

    def star_label(self, username: str) -> str:
        return self._star_results.get(username, "—")

    def follow_label(self, username: str) -> str:
        return self._follow_results.get(username, "—")

    def set_star_results(self, mapping: dict[str, str]) -> None:
        changed = {k: v for k, v in mapping.items() if v}
        self._star_results.update(changed)
        for username, label in changed.items():
            self.ctx.database.set_state(STAR_PREFIX + username, label)

    def set_follow_results(self, mapping: dict[str, str]) -> None:
        changed = {k: v for k, v in mapping.items() if v}
        self._follow_results.update(changed)
        for username, label in changed.items():
            self.ctx.database.set_state(FOLLOW_PREFIX + username, label)

    def set_star_result(self, username: str, label: str) -> None:
        self.set_star_results({username: label})

    def set_follow_result(self, username: str, label: str) -> None:
        self.set_follow_results({username: label})

    def _refresh_current(self) -> None:
        if self._current and self._current in self._pages:
            self._pages[self._current].refresh()

    # ----- account dialogs -----------------------------------------------
    def _error_notifier(self, label: str = "Ready") -> Callable[[Exception], None]:
        def handle(exc: Exception) -> None:
            self.set_status(label)
            self.notify(str(exc), "error")

        return handle

    def open_add_account(self) -> None:
        """Add an account: GitHub OAuth (device flow, recommended) or an optional PAT."""

        def submit(token: str) -> None:
            self.set_status("Validating token…")
            self.notify("Validating token with GitHub…", "info")

            def done(view) -> None:
                self.set_status("Ready")
                self.notify(f"Connected {view.username} with a personal access token.", "success")
                self._refresh_current()

            run_task(
                self.ctx.accounts.add_account,
                token,
                on_result=done,
                on_error=self._error_notifier(),
            )

        choice = LoginMethodDialog(
            self,
            on_oauth=self._open_oauth_dialog,
            on_token=lambda: TokenDialog(self, "Add GitHub account", submit).exec_(),
        )
        choice.exec_()

    def open_relogin(self, username: str) -> None:
        """Re-authorise one existing account via the OAuth App device flow."""
        self._open_oauth_dialog(relogin=username)

    def _open_oauth_dialog(self, relogin: str | None = None) -> None:
        def done(view) -> None:
            self.set_status("Ready")
            verb = "Re-authenticated" if relogin else "Connected"
            self.notify(f"{verb} {view.username} via {view.auth_label}.", "success")
            self._refresh_current()

        DeviceFlowDialog(self, self.ctx.accounts, relogin=relogin, on_success=done).exec_()

    def open_update_token(self, username: str) -> None:
        """Optional: replace a PAT account's stored token with a new PAT."""

        def submit(token: str) -> None:
            self.notify(f"Updating token for {username}…", "info")

            def done(view) -> None:
                self.notify(f"Token updated for {view.username}.", "success")
                self._refresh_current()

            run_task(
                self.ctx.accounts.update_token,
                username,
                token,
                on_result=done,
                on_error=self._error_notifier(),
            )

        TokenDialog(self, f"Update token — {username}", submit).exec_()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        try:
            self.ctx.close()
        except Exception:
            pass
        super().closeEvent(event)
