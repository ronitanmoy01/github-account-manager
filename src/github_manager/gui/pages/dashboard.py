"""Dashboard: account overview, summary cards, and cross-account status checks."""

from __future__ import annotations

from PyQt5.QtCore import QSize
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from github_manager.gui import theme
from github_manager.gui.components.table import TableModel
from github_manager.gui.pages.base import BasePage
from github_manager.gui.worker import run_task


class DashboardPage(BasePage):
    title = "Dashboard"
    subtitle = "Every connected account, token health, and optional star/follow checks."

    def __init__(self, app) -> None:
        super().__init__(app)
        self._repo_input = self.input("owner/repository or https://github.com/owner/repo")
        self._user_input = self.input("github username")
        self._status_card: QWidget | None = None
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self.actions.addWidget(
            self.button(
                "Add account", self.app.open_add_account, variant="primary", icon_name="plus"
            )
        )
        self.actions.addWidget(self.button("Validate all", self.validate_all, icon_name="check"))
        self.actions.addWidget(self.button("Refresh", self.refresh, icon_name="refresh"))

    def _build_controls(self) -> None:
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(self.heading("Status check"))
        layout.addWidget(
            self.muted(
                "Optional: check one repository's star status and one user's follow status "
                "across every connected account."
            )
        )
        row = QHBoxLayout()
        row.setSpacing(8)
        repo_col = QVBoxLayout()
        repo_col.setSpacing(4)
        repo_caption = QLabel("Repository")
        repo_caption.setObjectName("statLabel")
        repo_col.addWidget(repo_caption)
        repo_col.addWidget(self._repo_input)
        row.addLayout(repo_col, 1)
        user_col = QVBoxLayout()
        user_col.setSpacing(4)
        user_caption = QLabel("User to follow")
        user_caption.setObjectName("statLabel")
        user_col.addWidget(user_caption)
        user_col.addWidget(self._user_input)
        row.addLayout(user_col, 1)
        button_col = QVBoxLayout()
        button_col.setSpacing(4)
        spacer = QLabel(" ")
        spacer.setObjectName("statLabel")
        button_col.addWidget(spacer)
        button_col.addWidget(
            self.button("Run status check", self.run_status_check, variant="primary")
        )
        row.addLayout(button_col)
        layout.addLayout(row)
        self.body_layout.addWidget(card)
        self._status_card = None

    def refresh(self) -> None:
        self.clear_body()
        self._status_card = None
        self._build_controls()
        views = self.app.accounts.list_accounts()
        self.app.set_account_count(len(views))
        if not views:
            self.empty_state(
                "No accounts connected yet. Click “Add account” to sign in with GitHub "
                "(OAuth device flow) or paste a personal access token."
            )
            return
        self._render_summary(self.app.database.stats())
        self._render_table(views)

    def _render_summary(self, stats: dict[str, int]) -> None:
        grid = QGridLayout()
        grid.setSpacing(12)
        entries = (
            ("ACCOUNTS", stats["accounts"], "text"),
            ("CONNECTED", stats["connected"], "success"),
            ("INVALID", stats["invalid"], "error"),
            ("ACTIVITY ENTRIES", stats["activity_entries"], "muted"),
        )
        for i, (label, value, token) in enumerate(entries):
            card = self.card()
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(18, 14, 18, 14)
            card_layout.setSpacing(6)
            caption = QLabel(label)
            caption.setObjectName("statLabel")
            number = QLabel(str(value))
            number.setObjectName("statValue")
            number.setStyleSheet(f"color: {theme.color(token)};")
            card_layout.addWidget(caption)
            card_layout.addWidget(number)
            grid.addWidget(card, 0, i)
            grid.setColumnStretch(i, 1)
        holder = QWidget()
        holder.setLayout(grid)
        self.body_layout.addWidget(holder)

    def _render_table(self, views) -> None:
        rows = [
            [
                v.username,
                v.status,
                v.profile_label,
                v.auth_label,
                v.masked_token,
                self.app.star_label(v.username),
                self.app.follow_label(v.username),
            ]
            for v in views
        ]
        model = TableModel(
            ["Account", "Status", "Profile", "Auth", "Token", "Star", "Follow"],
            rows,
            avatars=[(v.username, v.avatar_url) for v in views],
        )
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        layout.addWidget(self.heading("Accounts overview"))
        table = QTableView()
        table.setModel(model)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(42)
        table.setIconSize(QSize(28, 28))
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(48)
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        table.setColumnWidth(0, 200)
        for column in range(1, 7):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        table.setMinimumHeight(max(120, 44 + 42 * len(views)))
        layout.addWidget(table)
        self.body_layout.addWidget(card)

    # ----- actions --------------------------------------------------------
    def validate_all(self) -> None:
        if not self.app.accounts.list_accounts():
            self.notify("No accounts to validate.", "info")
            return
        self.set_busy(True, "Validating accounts…")

        def done(results) -> None:
            self.set_busy(False)
            valid = sum(1 for r in results if r.valid)
            self.notify(f"Validated {len(results)} account(s): {valid} valid.", "success")
            self.refresh()

        run_task(
            self.app.accounts.validate_all,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def run_status_check(self) -> None:
        if not self.app.accounts.list_accounts():
            self.notify("Add an account first.", "info")
            return
        repo = self._repo_input.text().strip() or None
        user = self._user_input.text().strip() or None
        self.set_busy(True, "Checking accounts…")

        def done(rows) -> None:
            self._status_card = None  # refresh() clears the body, including the old table
            self.set_busy(False)
            self.app.set_star_results({r.username: r.star for r in rows})
            self.app.set_follow_results({r.username: r.follow for r in rows})
            # Rebuild the overview from the freshly stored labels, keeping the inputs.
            self.refresh()
            if repo:
                self._repo_input.setText(repo)
            if user:
                self._user_input.setText(user)
            self._render_status_table(rows)
            self.notify("Status check complete.", "success")

        run_task(
            self.app.check_status,
            repository=repo,
            follow_user=user,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _render_status_table(self, rows) -> None:
        if self._status_card is not None:
            self._status_card.deleteLater()
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.heading("Status table"))
        model = TableModel(
            ["Username", "Auth", "Profile", "Star", "Follow"],
            [[r.username, r.auth, r.profile, r.star, r.follow] for r in rows],
        )
        table = QTableView()
        table.setModel(model)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableView.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(32)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setMinimumHeight(max(80, 40 + 32 * len(rows)))
        layout.addWidget(table)
        self._status_card = holder
        self.body_layout.addWidget(holder)
