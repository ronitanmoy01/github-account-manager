"""SQLite persistence for accounts and activity logs."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    token_encrypted TEXT NOT NULL,
    avatar_url TEXT NOT NULL DEFAULT '',
    html_url TEXT NOT NULL DEFAULT '',
    scopes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'connected',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_checked_at TEXT,
    last_error TEXT,
    auth_method TEXT NOT NULL DEFAULT 'existing',
    user_id INTEGER,
    refresh_token_encrypted TEXT NOT NULL DEFAULT '',
    token_expires_at TEXT,
    profile_label TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    account TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    message TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_activity_timestamp ON activity_log(timestamp);
CREATE TABLE IF NOT EXISTS ui_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class AccountRecord:
    id: int
    username: str
    token_encrypted: str
    avatar_url: str
    html_url: str
    scopes: str
    status: str
    created_at: str
    updated_at: str
    last_checked_at: str | None
    last_error: str | None
    auth_method: str = "existing"
    user_id: int | None = None
    refresh_token_encrypted: str = ""
    token_expires_at: str | None = None
    profile_label: str = ""  # last public-profile check: Public / Spammy / Unknown

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> AccountRecord:
        # Older databases may still carry retired columns; ignore them.
        fields = cls.__dataclass_fields__
        return cls(**{k: row[k] for k in row.keys() if k in fields})

    @property
    def is_valid(self) -> bool:
        return self.status == "connected"


@dataclass
class ActivityEntry:
    id: int
    timestamp: str
    account: str
    action: str
    target: str
    status: str
    message: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> ActivityEntry:
        return cls(**{k: row[k] for k in row.keys()})


class DatabaseService:
    """Thin data-access layer. One short-lived connection per operation so the
    GUI worker threads and the CLI can share the same file safely."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Additive, non-destructive migration for databases from older versions."""
        existing = {row["name"] for row in conn.execute("PRAGMA table_info(accounts)")}
        additions = {
            "auth_method": "TEXT NOT NULL DEFAULT 'existing'",
            "user_id": "INTEGER",
            "refresh_token_encrypted": "TEXT NOT NULL DEFAULT ''",
            "token_expires_at": "TEXT",
            "profile_label": "TEXT NOT NULL DEFAULT ''",
        }
        for column, ddl in additions.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE accounts ADD COLUMN {column} {ddl}")

    # ----- accounts -------------------------------------------------------
    def add_account(
        self,
        username: str,
        token_encrypted: str,
        avatar_url: str = "",
        html_url: str = "",
        scopes: str = "",
        status: str = "connected",
        auth_method: str = "existing",
        user_id: int | None = None,
        refresh_token_encrypted: str = "",
        token_expires_at: str | None = None,
    ) -> AccountRecord:
        now = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO accounts (username, token_encrypted, avatar_url, html_url, scopes,"
                " status, created_at, updated_at, auth_method, user_id,"
                " refresh_token_encrypted, token_expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    username,
                    token_encrypted,
                    avatar_url,
                    html_url,
                    scopes,
                    status,
                    now,
                    now,
                    auth_method,
                    user_id,
                    refresh_token_encrypted,
                    token_expires_at,
                ),
            )
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (cur.lastrowid,)).fetchone()
        return AccountRecord.from_row(row)

    def list_accounts(self) -> list[AccountRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM accounts ORDER BY username COLLATE NOCASE"
            ).fetchall()
        return [AccountRecord.from_row(r) for r in rows]

    def get_account(self, username: str) -> AccountRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM accounts WHERE username = ? COLLATE NOCASE", (username,)
            ).fetchone()
        return AccountRecord.from_row(row) if row else None

    def update_account(self, username: str, **fields: object) -> AccountRecord | None:
        allowed = {
            "username",
            "token_encrypted",
            "avatar_url",
            "html_url",
            "scopes",
            "status",
            "last_checked_at",
            "last_error",
            "auth_method",
            "user_id",
            "refresh_token_encrypted",
            "token_expires_at",
            "profile_label",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_account(username)
        updates["updated_at"] = utc_now()
        assignments = ", ".join(f"{k} = ?" for k in updates)
        params = [*updates.values(), username]
        with self._connect() as conn:
            conn.execute(
                f"UPDATE accounts SET {assignments} WHERE username = ? COLLATE NOCASE", params
            )
            row = conn.execute(
                "SELECT * FROM accounts WHERE username = ? COLLATE NOCASE", (username,)
            ).fetchone()
        return AccountRecord.from_row(row) if row else None

    def delete_account(self, username: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM accounts WHERE username = ? COLLATE NOCASE", (username,)
            )
        return cur.rowcount > 0

    # ----- activity -------------------------------------------------------
    def log_activity(
        self, account: str, action: str, target: str, status: str, message: str = ""
    ) -> ActivityEntry:
        ts = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO activity_log (timestamp, account, action, target, status, message)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (ts, account, action, target, status, message),
            )
            row = conn.execute(
                "SELECT * FROM activity_log WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return ActivityEntry.from_row(row)

    def list_activity(self, limit: int = 100, account: str | None = None) -> list[ActivityEntry]:
        with self._connect() as conn:
            if account:
                rows = conn.execute(
                    "SELECT * FROM activity_log WHERE account = ? COLLATE NOCASE"
                    " ORDER BY id DESC LIMIT ?",
                    (account, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [ActivityEntry.from_row(r) for r in rows]

    def clear_activity(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM activity_log")
        return cur.rowcount

    # ----- last-check results (shown again next launch) -------------------
    def get_state(self, key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM ui_state WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def set_state(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO ui_state (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def state_prefix(self, prefix: str) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value FROM ui_state WHERE key LIKE ?", (prefix + "%",)
            ).fetchall()
        return {r["key"][len(prefix) :]: r["value"] for r in rows}

    # ----- maintenance ----------------------------------------------------
    def backup(self, backups_dir: Path | str) -> Path:
        """Consistent copy via SQLite's online backup API."""
        backups_dir = Path(backups_dir)
        backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        target = backups_dir / f"accounts-{stamp}.sqlite3"
        src = sqlite3.connect(self.db_path, timeout=15.0)
        try:
            dst = sqlite3.connect(target)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        return target

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
            connected = conn.execute(
                "SELECT COUNT(*) FROM accounts WHERE status = 'connected'"
            ).fetchone()[0]
            activity = conn.execute("SELECT COUNT(*) FROM activity_log").fetchone()[0]
        return {
            "accounts": accounts,
            "connected": connected,
            "invalid": accounts - connected,
            "activity_entries": activity,
        }
