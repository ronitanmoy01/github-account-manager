"""Repositories page: info, per-account star status, star/unstar for one or many accounts."""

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

from github_manager.gui.pages.base import BasePage
from github_manager.gui.worker import run_task


class RepositoriesPage(BasePage):
    title = "Repositories"
    subtitle = "Look up a repository and star or unstar it for one or several accounts."

    def __init__(self, app) -> None:
        super().__init__(app)
        self._ref = self.input("owner/repository or https://github.com/owner/repo")
        self._account = QComboBox()
        self._account.addItem("(no accounts)")
        self._account.currentTextChanged.connect(self._sync_checks)
        self._info = None
        self._statuses: list = []
        self._checks: dict[str, QCheckBox] = {}
        self._info_card: QWidget | None = None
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
        layout.addWidget(self.heading("Repository reference"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self._ref.returnPressed.connect(self.lookup)
        row.addWidget(self._ref, 1)
        row.addWidget(self.button("Paste", lambda: self.paste_into(self._ref), icon_name="paste"))
        row.addWidget(self.button("Look up", self.lookup, variant="primary"))
        layout.addLayout(row)
        return card

    def _build_action_card(self) -> QWidget:
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(self.heading("Change star status"))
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
            self.button("Star", lambda: self._change(True), variant="primary", icon_name="star")
        )
        row.addWidget(self.button("Unstar", lambda: self._change(False)))
        row.addStretch(1)
        layout.addLayout(row)
        return card

    # ----- state ----------------------------------------------------------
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
        if self._ref.text().strip():
            self.lookup()
        else:
            self.set_busy(False)

    # ----- lookup ---------------------------------------------------------
    def lookup(self) -> None:
        reference = self._ref.text().strip()
        if not reference:
            self.notify("Enter owner/repository or a GitHub URL.", "info")
            return
        self.set_busy(True, "Fetching repository…")

        def done(info) -> None:
            self._info = info
            self._render_info()
            self._load_statuses()

        run_task(
            self.app.repositories.get_info,
            reference,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _load_statuses(self) -> None:
        self.set_busy(True, "Checking star status per account…")

        def done(statuses) -> None:
            self.set_busy(False)
            self._statuses = statuses
            self._render_statuses()

        run_task(
            self.app.stars.status_for_all,
            self._info.full_name,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )

    def _render_info(self) -> None:
        info = self._info
        if self._info_card is not None:
            self._info_card.deleteLater()
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)
        top = QHBoxLayout()
        name = QLabel(info.full_name)
        name.setProperty("role", "big")
        top.addWidget(name)
        meta = QLabel(f"{info.visibility}" + ("  •  archived" if info.archived else ""))
        meta.setProperty("role", "muted")
        top.addWidget(meta)
        top.addStretch(1)
        top.addWidget(
            self.button(
                "Copy URL",
                lambda: self.copy(info.html_url, "Repository URL copied."),
                icon_name="copy",
            )
        )
        layout.addLayout(top)
        description = QLabel(info.description or "(no description)")
        description.setWordWrap(True)
        layout.addWidget(description)
        facts = QLabel(
            f"★ {info.stargazers_count:,} stars   •   owner {info.owner}   •   "
            f"branch {info.default_branch or '—'}   •   {info.language or '—'}"
        )
        facts.setProperty("role", "muted")
        layout.addWidget(facts)
        link = QLabel(info.html_url)
        link.setProperty("role", "link")
        link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(link)
        self._info_card = card
        self.body_layout.insertWidget(2, card)

    def _render_statuses(self) -> None:
        if self._status_card is not None:
            self._status_card.deleteLater()
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.heading("Per-account star status"))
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

    # ----- star / unstar --------------------------------------------------
    def _change(self, starred: bool) -> None:
        if self._info is None:
            self.notify("Look up a repository first.", "info")
            return
        targets = self._selected_accounts()
        if not targets:
            self.notify("Select at least one account.", "info")
            return
        self._apply(targets, starred)

    def _apply(self, accounts: list[str], starred: bool) -> None:
        self.set_busy(True, f"{'Starring' if starred else 'Unstarring'}…")

        def worker():
            return self.app.stars.set_starred_many(accounts, self._info.full_name, starred)

        def done(results) -> None:
            failed = [r for r in results if r.starred is None]
            for result in results:
                if result.starred is not None:
                    self.app.set_star_result(result.account, result.label)
            if failed:
                self.notify(
                    f"{len(results) - len(failed)}/{len(results)} updated; "
                    f"{len(failed)} failed: {failed[0].message}",
                    "error",
                )
            else:
                self.notify(f"{len(results)} account(s) updated.", "success")

            def refreshed(info) -> None:
                self._info = info
                self._render_info()
                self._load_statuses()

            # Re-fetch so the stargazers count reflects the change.
            run_task(
                self.app.repositories.get_info,
                self._info.full_name,
                on_result=refreshed,
                on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
            )

        run_task(
            worker,
            on_result=done,
            on_error=lambda exc: (self.set_busy(False), self.notify(str(exc), "error")),
        )
