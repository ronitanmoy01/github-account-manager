"""Activity log writes and reads."""

from __future__ import annotations

from github_manager.core.database import ActivityEntry, DatabaseService


class ActivityService:
    def __init__(self, database: DatabaseService) -> None:
        self._db = database

    def record(
        self,
        account: str,
        action: str,
        target: str = "",
        status: str = "success",
        message: str = "",
    ) -> ActivityEntry:
        return self._db.log_activity(account, action, target, status, message)

    def list(self, limit: int = 100, account: str | None = None) -> list[ActivityEntry]:
        return self._db.list_activity(limit, account)

    def clear(self) -> int:
        return self._db.clear_activity()
