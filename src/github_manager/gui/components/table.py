"""Model/view table helpers shared by the pages."""

from __future__ import annotations

from typing import Any

from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt
from PyQt5.QtGui import QBrush, QColor

from github_manager.gui import theme
from github_manager.gui.components.avatar import avatar_pixmap


class TableModel(QAbstractTableModel):
    """Read-only table of string rows; status-like cells are coloured by the theme.

    When *avatars* is given (one ``(username, url)`` per row) column 0 shows a
    circular avatar, with initials until the download completes.
    """

    def __init__(
        self,
        headers: list[str],
        rows: list[list[str]] | None = None,
        avatars: list[tuple[str, str]] | None = None,
        avatar_size: int = 28,
    ) -> None:
        super().__init__()
        self._headers = list(headers)
        self._rows: list[list[str]] = []
        self._avatars: list[tuple[str, str]] = []
        self._avatar_size = avatar_size
        if rows:
            self._rows = [list(r) for r in rows]
        if avatars:
            self._avatars = list(avatars)

    def set_rows(
        self,
        rows: list[list[str]],
        avatars: list[tuple[str, str]] | None = None,
    ) -> None:
        self.beginResetModel()
        self._rows = [list(r) for r in rows]
        self._avatars = list(avatars) if avatars is not None else []
        self.endResetModel()

    def rows(self) -> list[list[str]]:
        return self._rows

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._headers)

    def headerData(self, section: int, orientation: int, role: int = Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self._headers[section]
        return None

    def _on_avatar(self) -> None:
        if self._rows:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._rows) - 1, 0),
                [Qt.DecorationRole],
            )

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        value = self._rows[index.row()][index.column()]
        if role == Qt.DisplayRole:
            return value
        if role == Qt.ToolTipRole:
            return value or None
        if role == Qt.DecorationRole and index.column() == 0 and index.row() < len(self._avatars):
            username, url = self._avatars[index.row()]
            return avatar_pixmap(username, url, self._avatar_size, on_loaded=self._on_avatar)
        if role == Qt.ForegroundRole:
            token = theme.badge_color(str(value))
            if token:
                return QBrush(QColor(theme.color(token)))
        return None


class AccountsProxy(QSortFilterProxyModel):
    """Search-by-username + status filter for the accounts table."""

    def __init__(self) -> None:
        super().__init__()
        self.query = ""
        self.status = "All"
        self.setDynamicSortFilter(True)

    def _refilter(self) -> None:
        self.invalidateFilter()

    def set_query(self, text: str) -> None:
        self.query = text.strip().lower()
        self._refilter()

    def set_status(self, status: str) -> None:
        self.status = status
        self._refilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        username = str(model.index(source_row, 0, source_parent).data() or "")
        status = str(model.index(source_row, 1, source_parent).data() or "")
        if self.query and self.query not in username.lower():
            return False
        return self.status == "All" or self.status.lower() == status.lower()

    def lessThan(self, left: QModelIndex, right: QModelIndex) -> bool:
        a = str(left.data(Qt.DisplayRole) or "").casefold()
        b = str(right.data(Qt.DisplayRole) or "").casefold()
        return a < b
