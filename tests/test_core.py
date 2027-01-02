"""Configuration service, SQLite database, and reference parsing."""

from __future__ import annotations

import sqlite3

import pytest

from github_manager.core.config import Config, ConfigurationService
from github_manager.core.database import DatabaseService
from github_manager.errors import InvalidReferenceError
from github_manager.github.repositories import parse_repository, validate_username


# ----- configuration ------------------------------------------------------
def test_config_dir_layout_and_override(tmp_path, monkeypatch):
    monkeypatch.setenv("GAM_CONFIG_DIR", str(tmp_path / "override"))
    svc = ConfigurationService()
    assert svc.config_dir == tmp_path / "override"
    svc.ensure_dirs()
    for p in (svc.database_dir, svc.logs_dir, svc.cache_dir, svc.backups_dir):
        assert p.is_dir()
    assert svc.database_file == svc.database_dir / "accounts.sqlite3"
    assert svc.log_file == svc.logs_dir / "application.log"


def test_config_roundtrip_and_validation(tmp_path):
    svc = ConfigurationService(tmp_path)
    cfg = svc.load()
    assert cfg.theme == "system"
    svc.update(theme="dark", request_timeout=30, max_workers=8)
    assert ConfigurationService(tmp_path).load() == Config(
        theme="dark", request_timeout=30.0, max_workers=8
    )
    with pytest.raises(ValueError):
        svc.update(theme="neon")
    with pytest.raises(ValueError):
        svc.update(max_workers=999)


def test_corrupt_config_falls_back_to_defaults(tmp_path):
    svc = ConfigurationService(tmp_path)
    svc.ensure_dirs()
    svc.config_file.write_text("{not json", encoding="utf-8")
    assert svc.load().theme == "system"


# ----- database -----------------------------------------------------------
def test_account_crud_and_case_insensitive_lookup(tmp_path):
    db = DatabaseService(tmp_path / "db.sqlite3")
    rec = db.add_account("Alice", "ciphertext", avatar_url="a", html_url="h", scopes="repo")
    assert rec.id and rec.status == "connected" and rec.is_valid
    assert db.get_account("alice").username == "Alice"
    assert [r.username for r in db.list_accounts()] == ["Alice"]

    updated = db.update_account("alice", status="invalid", last_error="bad token")
    assert updated.status == "invalid" and updated.last_error == "bad token"
    assert db.stats() == {"accounts": 1, "connected": 0, "invalid": 1, "activity_entries": 0}

    assert db.delete_account("ALICE") is True
    assert db.delete_account("alice") is False
    assert db.list_accounts() == []


def test_duplicate_username_is_rejected_by_unique_constraint(tmp_path):
    db = DatabaseService(tmp_path / "db.sqlite3")
    db.add_account("Alice", "c1")
    with pytest.raises(sqlite3.IntegrityError):
        db.add_account("alice", "c2")


def test_activity_log_and_clear(tmp_path):
    db = DatabaseService(tmp_path / "db.sqlite3")
    db.log_activity("alice", "star", "octo/demo", "success")
    db.log_activity("bob", "follow", "target", "error", "missing scope")
    entries = db.list_activity()
    assert [e.account for e in entries] == ["bob", "alice"]  # newest first
    assert entries[0].message == "missing scope"
    assert [e.action for e in db.list_activity(account="ALICE")] == ["star"]
    assert db.clear_activity() == 2
    assert db.list_activity() == []


def test_profile_label_column_and_ui_state_survive_reopen(tmp_path):
    path = tmp_path / "db.sqlite3"
    db = DatabaseService(path)
    db.add_account("Alice", "c1")
    db.update_account("alice", profile_label="Spammy")
    db.set_state("star:Alice", "Starred")
    db.set_state("star:Alice", "Not starred")  # latest write wins
    db.set_state("follow:Alice", "Following")

    reopened = DatabaseService(path)
    assert reopened.get_account("alice").profile_label == "Spammy"
    assert reopened.state_prefix("star:") == {"Alice": "Not starred"}
    assert reopened.state_prefix("follow:") == {"Alice": "Following"}
    assert reopened.get_state("missing") is None


def test_old_database_without_profile_label_is_migrated(tmp_path):
    path = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE accounts (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " username TEXT NOT NULL UNIQUE, token_encrypted TEXT NOT NULL,"
        " avatar_url TEXT NOT NULL DEFAULT '', html_url TEXT NOT NULL DEFAULT '',"
        " scopes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'connected',"
        " created_at TEXT NOT NULL, updated_at TEXT NOT NULL,"
        " last_checked_at TEXT, last_error TEXT);"
        "INSERT INTO accounts (username, token_encrypted, created_at, updated_at)"
        " VALUES ('Old', 'c', 't', 't');"
    )
    conn.commit()
    conn.close()
    rec = DatabaseService(path).get_account("old")
    assert rec.username == "Old" and rec.profile_label == ""


def test_backup_creates_consistent_copy(tmp_path):
    db = DatabaseService(tmp_path / "db.sqlite3")
    db.add_account("Alice", "c1")
    target = db.backup(tmp_path / "backups")
    assert target.exists() and target.suffix == ".sqlite3"
    restored = DatabaseService(target)
    assert [a.username for a in restored.list_accounts()] == ["Alice"]


# ----- reference parsing --------------------------------------------------
@pytest.mark.parametrize(
    "ref,expected",
    [
        ("octo/demo", ("octo", "demo")),
        ("  octo/demo  ", ("octo", "demo")),
        ("https://github.com/octo/demo", ("octo", "demo")),
        ("https://www.github.com/octo/demo/", ("octo", "demo")),
        ("https://github.com/octo/demo.git", ("octo", "demo")),
        ("github.com/octo/demo", ("octo", "demo")),
        ("octo/my.repo_2", ("octo", "my.repo_2")),
    ],
)
def test_parse_repository(ref, expected):
    assert parse_repository(ref) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "justaname",
        "octo/",
        "/demo",
        "a/b/c",
        "https://gitlab.com/octo/demo",
        "octo/../evil",
        "a b/c",
    ],
)
def test_parse_repository_rejects_invalid(bad):
    with pytest.raises(InvalidReferenceError):
        parse_repository(bad)


def test_validate_username():
    assert validate_username("@Alice-1") == "Alice-1"
    for bad in ("", "-bad", "bad-", "with_underscore", "a" * 40):
        with pytest.raises(InvalidReferenceError):
            validate_username(bad)
