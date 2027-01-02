"""Activity page: recent actions recorded in the shared database."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QHeaderView,
    QTableView,
    QVBoxLayout,
)

from github_manager.gui.components.table import TableModel
from github_manager.gui.dialogs.confirm import ConfirmDialog
from github_manager.gui.pages.base import BasePage

HEADERS = ["Time (UTC)", "Account", "Action", "Target", "Status", "Details"]


class ActivityPage(BasePage):
    title = "Activity"
    subtitle = "Actions performed through the GUI and CLI, newest first."

    def __init__(self, app) -> None:
        super().__init__(app)
        self._entries: list = []
        self._build_actions()
        self._build_controls()

    def _build_actions(self) -> None:
        self._filter = QComboBox()
        self._filter.addItem("All accounts")
        self._filter.setMinimumWidth(180)
        self._filter.currentTextChanged.connect(lambda _text: self._query())
        self.actions.addWidget(self._filter)
        self.actions.addWidget(self.button("Refresh", self.refresh, icon_name="refresh"))
        self.actions.addWidget(self.button("Copy selected", self._copy_selected, icon_name="copy"))
        self.actions.addWidget(
            self.button("Clear log", self._clear, variant="danger", icon_name="trash")
        )

    def _build_controls(self) -> None:
        self._model = TableModel(HEADERS)
        self._table = QTableView()
        self._table.setModel(self._model)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(36)
        self._table.setShowGrid(False)
        header = self._table.horizontalHeader()
        header.setHighlightSections(False)
        for column in range(5):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        self._table.setMinimumHeight(420)
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        self._summary = self.muted("")
        layout.addWidget(self._summary)
        layout.addWidget(self._table)
        self.body_layout.addWidget(card)

    def on_show(self) -> None:
        names = ["All accounts"] + [v.username for v in self.app.accounts.list_accounts()]
        current = self._filter.currentText()
        self._filter.blockSignals(True)
        self._filter.clear()
        self._filter.addItems(names)
        self._filter.setCurrentText(current if current in names else "All accounts")
        self._filter.blockSignals(False)
        self._query()

    def refresh(self) -> None:
        self._query()

    def _query(self) -> None:
        account = self._filter.currentText()
        self._entries = self.app.activity.list(
            limit=300, account=None if account in ("All accounts", "") else account
        )
        rows = [
            [
                entry.timestamp.replace("T", " ")[:19],
                entry.account or "—",
                entry.action,
                entry.target or "—",
                entry.status,
                entry.message[:160].replace("\n", " "),
            ]
            for entry in self._entries
        ]
        self._model.set_rows(rows)
        if self._entries:
            self._summary.setText(
                f"{len(self._entries)} entries  •  select rows to copy them as TSV"
            )
        else:
            self._summary.setText("No activity recorded yet.")

    def _copy_selected(self) -> None:
        indexes = sorted({i.row() for i in self._table.selectedIndexes()})
        rows = self._model.rows()
        if not indexes:
            self.notify("Select at least one row first.", "info")
            return
        text = "\n".join("\t".join(rows[r]) for r in indexes)
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.notify(f"Copied {len(indexes)} row(s) to clipboard.", "success")

    def _clear(self) -> None:
        def confirmed() -> None:
            removed = self.app.activity.clear()
            self.notify(f"Cleared {removed} activity entries.", "success")
            self.refresh()

        ConfirmDialog(
            self,
            "Clear activity log",
            "Delete all recorded activity entries? This cannot be undone.",
            confirm_label="Clear",
            danger=True,
            on_confirm=confirmed,
        ).exec_()
