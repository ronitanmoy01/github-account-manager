"""Following page: target profile, per-account follow status, follow/unfollow (one or all)."""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from github_manager.gui.components.avatar import AvatarWidget
from github_manager.gui.pages.base import BasePage
from github_manager.gui.worker import run_task


class FollowingPage(BasePage):
    title = "Following"
    subtitle = "Follow or unfollow a GitHub user from one or several accounts."

    def __init__(self, app) -> None:
        super().__init__(app)
        self._target = self.input("github username")
        self._account = QComboBox()
        self._account.addItem("(no accounts)")
        self._account.currentTextChanged.connect(self._sync_checks)
        self._user = None
        self._statuses: list = []
        self._checks: dict[str, QCheckBox] = {}
        self._user_card: QWidget | None = None
        self._status_card: QWidget | None = None
        self._build_controls()

    def _build_actions(self) -> None:
        self.actions.addWidget(self.button("Refresh", self.refresh, icon_name="refresh"))

    def _build_controls(self) -> None:
        self.body_layout.addWidget(self._build_lookup_card())
        self.body_layout.addWidget(self._build_action_card())

    def _build_lookup_card(self) -> QWidget:
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(self.heading("GitHub user"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self._target.returnPressed.connect(self.lookup)
        row.addWidget(self._target, 1)
        row.addWidget(
            self.button("Paste", lambda: self.paste_into(self._target), icon_name="paste")
        )
        row.addWidget(self.button("Look up", self.lookup, variant="primary"))
        layout.addLayout(row)
        return card

    def _build_action_card(self) -> QWidget:
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(self.heading("Change follow status"))
        layout.addWidget(
            self.muted(
                "Pick one account, or tick several accounts for a bulk change. "
                "“All accounts” targets every connected account."
            )
        )
        row = QHBoxLayout()
        row.setSpacing(8)
        self._account.setMinimumWidth(220)
        row.addWidget(self._account)
        row.addWidget(
            self.button(
                "Follow", lambda: self._change(True), variant="primary", icon_name="following"
            )
        )
        row.addWidget(self.button("Unfollow", lambda: self._change(False)))
        row.addStretch(1)
        layout.addLayout(row)
        return card

    def _sync_checks(self, choice: str) -> None:
        for username, box in self._checks.items():
            box.setChecked(choice == "All accounts" or username == choice)

    def _selected_accounts(self) -> list[str]:
        return [username for username, box in self._checks.items() if box.isChecked()]

    def _reload_accounts(self) -> None:
        names = [v.username for v in self.app.accounts.list_accounts()]
        options = ["All accounts", *names] if names else ["(no accounts)"]
        current = self._account.currentText()
        self._account.blockSignals(True)
        self._account.clear()
        self._account.addItems(options)
        if not names:
            self._account.setCurrentText("(no accounts)")
        elif current in options:
            self._account.setCurrentText(current)
        else:
            self._account.setCurrentIndex(0)
        self._account.blockSignals(False)
        self._sync_checks(self._account.currentText())

    def on_show(self) -> None:
        self._reload_accounts()

    def refresh(self) -> None:
        self._reload_accounts()
        if self._target.text().strip():
            self.lookup()
        else:
            self.set_busy(False)

    # ----- lookup ---------------------------------------------------------
    def lookup(self) -> None:
        username = self._target.text().strip()
        if not username:
            self.notify("Enter a GitHub username.", "info")
            return
        self.set_busy(True, "Fetching user…")

        def done(user) -> None:
            self._user = user
            self._render_user()
            self._load_statuses()

        run_task(
            self.app.follows.get_user,
            username,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _load_statuses(self) -> None:
        self.set_busy(True, "Checking follow status per account…")

        def done(statuses) -> None:
            self.set_busy(False)
            self._statuses = statuses
            self._render_statuses()

        run_task(
            self.app.follows.status_for_all,
            self._user.username,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _render_user(self) -> None:
        if self._user_card is not None:
            self._user_card.deleteLater()
        user = self._user
        card = self.card()
        outer = QVBoxLayout(card)
        outer.setContentsMargins(20, 18, 20, 18)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(AvatarWidget(user.username, user.avatar_url, 64), 0, Qt.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(5)
        top = QHBoxLayout()
        name = QLabel(user.username)
        name.setProperty("role", "big")
        top.addWidget(name)
        if user.name:
            real = QLabel(user.name)
            real.setProperty("role", "muted")
            top.addWidget(real)
        top.addStretch(1)
        info.addLayout(top)
        counts = QLabel(f"{user.followers:,} followers  •  {user.following:,} following")
        counts.setProperty("role", "muted")
        info.addWidget(counts)
        if user.bio:
            bio = QLabel(user.bio)
            bio.setWordWrap(True)
            info.addWidget(bio)
        link_row = QHBoxLayout()
        link = QLabel(user.html_url)
        link.setProperty("role", "link")
        link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        link_row.addWidget(link)
        link_row.addWidget(
            self.button(
                "Copy URL",
                lambda: self.copy(user.html_url, "Profile URL copied."),
                icon_name="copy",
            )
        )
        link_row.addStretch(1)
        info.addLayout(link_row)
        row.addLayout(info, 1)
        outer.addLayout(row)
        self._user_card = card
        self.body_layout.insertWidget(2, card)

    def _render_statuses(self) -> None:
        if self._status_card is not None:
            self._status_card.deleteLater()
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.heading("Per-account follow status"))
        if not self._statuses:
            layout.addWidget(self.muted("No accounts connected."))
            self._checks = {}
        else:
            self._checks = {}
            choice = self._account.currentText()
            table = QTableWidget(len(self._statuses), 5)
            table.setHorizontalHeaderLabels(["", "Account", "Status", "Profile", "Detail"])
            table.verticalHeader().setVisible(False)
            table.verticalHeader().setDefaultSectionSize(38)
            table.setShowGrid(False)
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            table.setSelectionMode(QTableWidget.NoSelection)
            header = table.horizontalHeader()
            header.setHighlightSections(False)
            header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
            header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
            header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
            header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
            header.setSectionResizeMode(4, QHeaderView.Stretch)
            for row, status in enumerate(self._statuses):
                box = QCheckBox()
                box.setChecked(choice == "All accounts" or status.account == choice)
                self._checks[status.account] = box
                cell = QWidget()
                cell_layout = QHBoxLayout(cell)
                cell_layout.setContentsMargins(10, 0, 10, 0)
                cell_layout.addWidget(box)
                table.setCellWidget(row, 0, cell)
                table.setItem(row, 1, QTableWidgetItem(status.account))
                table.setItem(row, 2, QTableWidgetItem(status.label))
                table.setItem(row, 3, QTableWidgetItem("Spammy" if status.spammy else "—"))
                table.setItem(row, 4, QTableWidgetItem(status.message[:120]))
            table.setMinimumHeight(44 + 38 * len(self._statuses))
            layout.addWidget(table)
        self._status_card = holder
        self.body_layout.addWidget(holder)

    # ----- follow / unfollow ---------------------------------------------
    def _change(self, following: bool) -> None:
        if self._user is None:
            self.notify("Look up a user first.", "info")
            return
        targets = [a for a in self._selected_accounts() if a.lower() != self._user.username.lower()]
        if not targets:
            self.notify("Select at least one account (not the target itself).", "info")
            return
        self._apply(targets, following)

    def _apply(self, accounts: list[str], following: bool) -> None:
        self.set_busy(True, f"{'Following' if following else 'Unfollowing'}…")

        def worker():
            return self.app.follows.set_following_many(accounts, self._user.username, following)

        def done(results) -> None:
            failed = [r for r in results if r.following is None]
            for result in results:
                if result.following is not None:
                    self.app.set_follow_result(result.account, result.label)
            if failed:
                self.notify(
                    f"{len(results) - len(failed)}/{len(results)} updated; "
                    f"{len(failed)} failed: {failed[0].message}",
                    "error",
                )
            else:
                self.notify(f"{len(results)} account(s) updated.", "success")
            self._load_statuses()

        run_task(
            worker,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )
