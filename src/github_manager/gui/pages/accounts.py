"""Accounts page: searchable model/view account table with per-account actions."""

from __future__ import annotations

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from github_manager.gui import theme
from github_manager.gui.components.table import AccountsProxy, TableModel
from github_manager.gui.dialogs.confirm import ConfirmDialog
from github_manager.gui.pages.base import BasePage
from github_manager.gui.worker import run_task

HEADERS = [
    "Username",
    "Status",
    "Profile",
    "Auth",
    "Token",
    "Refresh token",
    "Scopes",
    "Last checked",
    "Last error",
]


class AccountsPage(BasePage):
    title = "Accounts"
    subtitle = "Add, validate, update or remove GitHub accounts. Tokens are encrypted at rest."

    def __init__(self, app) -> None:
        super().__init__(app)
        self._views: list = []
        self._model = TableModel(HEADERS)
        self._proxy = AccountsProxy()
        self._proxy.setSourceModel(self._model)
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self.actions.addWidget(
            self.button(
                "Add account", self.app.open_add_account, variant="primary", icon_name="plus"
            )
        )
        self.actions.addWidget(
            self.button("Validate selected", self.validate_selected, icon_name="check")
        )
        self.actions.addWidget(
            self.button("Check profiles", self.check_profiles, icon_name="accounts")
        )
        self.actions.addWidget(self.button("Refresh", self.refresh, icon_name="refresh"))

    def _build_controls(self) -> None:
        bar = self.card()
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        titles = QHBoxLayout()
        titles.setSpacing(8)
        titles.addWidget(self.heading("Connected accounts"))
        self._summary = self.muted("")
        self._summary.setWordWrap(False)  # keep "23 total · ... · 7 spammy" on one line
        titles.addWidget(self._summary, 1, Qt.AlignRight | Qt.AlignVCenter)
        layout.addLayout(titles)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._search = self.input("Search by username…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._proxy.set_query)
        row.addWidget(self._search, 1)
        self._status_filter = QComboBox()
        self._status_filter.addItems(["All statuses", "Connected", "Invalid"])
        self._status_filter.currentTextChanged.connect(self._set_status_filter)
        row.addWidget(self._status_filter)
        self._sort = QComboBox()
        self._sort.addItems(["Sort: Username", "Sort: Status", "Sort: Auth", "Sort: Last checked"])
        self._sort.currentTextChanged.connect(self._apply_sort)
        row.addWidget(self._sort)
        layout.addLayout(row)

        self._table = QTableView()
        self._table.setModel(self._proxy)
        self._table.setAlternatingRowColors(True)
        self._table.setShowGrid(False)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setSortingEnabled(True)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(44)
        self._table.setIconSize(QSize(28, 28))
        header = self._table.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(48)
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        self._table.setColumnWidth(0, 190)
        for column in range(1, 8):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.Stretch)
        self._table.setMinimumHeight(300)
        layout.addWidget(self._table)

        divider = QWidget()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.button("Validate", self._validate_selected, icon_name="check"))
        actions.addWidget(
            self.button("Re-login (OAuth)", self._relogin_selected, icon_name="login")
        )
        actions.addWidget(self.button("Update token (PAT)", self._update_token_selected))
        actions.addStretch(1)
        actions.addWidget(
            self.button("Remove", self._remove_selected, variant="danger", icon_name="trash")
        )
        layout.addLayout(actions)

        self._empty = self.muted("")
        self._empty.setAlignment(Qt.AlignCenter)
        self._empty.setStyleSheet(
            f"padding: 28px; border: 1px dashed {theme.color('border')}; "
            f"border-radius: 10px; color: {theme.color('muted')};"
        )
        self._empty.hide()
        layout.addWidget(self._empty)
        self.body_layout.addWidget(bar)

    def _set_status_filter(self, text: str) -> None:
        self._proxy.set_status("All" if text == "All statuses" else text)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self._views = self.app.accounts.list_accounts()
        self.app.set_account_count(len(self._views))
        rows = []
        avatars = []
        for view in self._views:
            rec = view.record
            rows.append(
                [
                    view.username,
                    view.status,
                    view.profile_label,
                    view.auth_label,
                    view.masked_token,
                    view.refresh_label,
                    ", ".join(view.scopes) or "—",
                    (rec.last_checked_at or "never").replace("T", " ")[:19],
                    rec.last_error or "",
                ]
            )
            avatars.append((view.username, view.avatar_url))
        self._model.set_rows(rows, avatars)
        connected = sum(1 for view in self._views if view.record.is_valid)
        spammy = sum(1 for view in self._views if view.profile_label == "Spammy")
        summary = (
            f"{len(self._views)} total  ·  {connected} connected  ·  "
            f"{len(self._views) - connected} invalid"
        )
        if spammy:
            summary += f"  ·  {spammy} spammy"
        self._summary.setText(summary if self._views else "")
        if not self._views:
            self._show_empty(
                "No accounts yet.\nClick “Add account” to sign in with GitHub, "
                "or paste a personal access token instead."
            )
        elif self._proxy.rowCount() == 0:
            self._show_empty("No accounts match the current search and filter.")
        else:
            self._empty.hide()
            self._table.show()
        self._apply_sort()
        self.set_busy(False)

    def _show_empty(self, message: str) -> None:
        self._empty.setText(message)
        self._empty.show()

    def _apply_sort(self, *_args) -> None:
        mode = self._sort.currentText().replace("Sort: ", "")
        column = {"Username": 0, "Status": 1, "Auth": 3, "Last checked": 7}.get(mode, 0)
        order = Qt.DescendingOrder if mode == "Last checked" else Qt.AscendingOrder
        self._proxy.sort(column, order)

    def _selected_usernames(self) -> list[str]:
        names: list[str] = []
        for index in self._table.selectionModel().selectedRows():
            username = str(self._proxy.index(index.row(), 0).data() or "")
            if username and username not in names:
                names.append(username)
        return names

    def _require_single(self) -> str | None:
        names = self._selected_usernames()
        if not names:
            self.notify("Select an account row first.", "info")
            return None
        if len(names) > 1:
            self.notify("Select exactly one account for this action.", "info")
            return None
        return names[0]

    def _validate_selected(self) -> None:
        targets = self._selected_usernames()
        if not targets:
            self.notify("Select at least one account first.", "info")
            return
        self.set_busy(True, "Validating accounts…")

        def worker():
            return [self.app.accounts.validate_account(u) for u in targets]

        def done(results) -> None:
            valid = sum(1 for r in results if r.valid)
            self.notify(
                f"{valid}/{len(results)} valid.",
                "success" if valid == len(results) else "warning",
            )
            self.refresh()

        run_task(
            worker,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def validate_selected(self) -> None:
        self._validate_selected()

    def check_profiles(self) -> None:
        """Token-less public profile check for every account (404 = Spammy/flagged)."""
        if not self.app.accounts.list_accounts():
            self.notify("No accounts to check.", "info")
            return
        self.set_busy(True, "Checking public profiles…")

        def done(results) -> None:
            spammy = sum(1 for r in results if r.public is False)
            unknown = sum(1 for r in results if r.public is None)
            kind = "error" if spammy else ("warning" if unknown else "success")
            message = f"{len(results) - spammy - unknown} public, {spammy} spammy"
            if unknown:
                message += f", {unknown} unknown"
            self.notify(message + ".", kind)
            self.refresh()

        run_task(
            self.app.accounts.check_profiles,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _relogin_selected(self) -> None:
        username = self._require_single()
        if username is not None:
            self.app.open_relogin(username)

    def _update_token_selected(self) -> None:
        username = self._require_single()
        if username is not None:
            self.app.open_update_token(username)

    def _remove_selected(self) -> None:
        username = self._require_single()
        if username is None:
            return

        def confirmed() -> None:
            try:
                self.app.accounts.remove_account(username)
                self.notify(f"Removed {username}.", "success")
                self.refresh()
            except Exception as exc:
                self.notify(str(exc), "error")

        ConfirmDialog(
            self,
            "Remove account",
            f"Remove {username} from this app?\n\nThe stored token will be deleted. "
            "This does not affect your GitHub account.",
            confirm_label="Remove",
            danger=True,
            on_confirm=confirmed,
        ).exec_()
