"""CLI startup and command behaviour via Typer's CliRunner."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

import github_manager.cli as cli
from github_manager.app import AppContext
from github_manager.github.client import GitHubClient
from tests.conftest import TOKENS

runner = CliRunner()


@pytest.fixture
def cli_ctx(monkeypatch, make_ctx):
    """Point the CLI at a fake-backed context instead of the real one."""
    context = make_ctx()
    monkeypatch.setattr(cli, "build_context", lambda: context)
    cli.reset_context()
    yield context
    cli.reset_context()
    context.close()


def invoke(*args: str):
    return runner.invoke(cli.app, list(args), catch_exceptions=False)


def out(result) -> str:
    """Rich writes errors to stderr; tests care about either stream."""
    return result.stdout + result.stderr


def test_help_and_version():
    result = invoke("--help")
    assert result.exit_code == 0
    for command in ("account", "repo", "follow", "config", "logs", "info", "gui"):
        assert command in result.stdout
    from github_manager.version import __version__

    assert __version__ in invoke("--version").stdout


def test_help_lists_every_subcommand_group():
    out = invoke("account", "--help").stdout
    for cmd in ("add", "list", "show", "validate", "validate-all", "remove", "update"):
        assert cmd in out
    assert "unstar" in invoke("repo", "--help").stdout
    assert "remove" in invoke("follow", "--help").stdout


def test_account_add_list_show_validate_remove(cli_ctx, monkeypatch):
    monkeypatch.setenv("GAM_TOKEN", TOKENS["alice"])
    result = invoke("account", "add")
    assert result.exit_code == 0 and "Connected" in result.stdout

    listed = invoke("account", "list")
    assert "alice" in listed.stdout and "Connected" in listed.stdout

    shown = invoke("account", "show", "alice")
    assert shown.exit_code == 0 and "public_repo, user:follow" in shown.stdout

    assert invoke("account", "validate", "alice").exit_code == 0
    assert invoke("account", "validate-all").exit_code == 0
    assert "Valid" in invoke("account", "validate-all").stdout

    removed = invoke("account", "remove", "alice", "--yes")
    assert removed.exit_code == 0 and "Removed" in removed.stdout
    assert cli_ctx.accounts.list_accounts() == []


def test_account_add_rejects_duplicate(cli_ctx, monkeypatch):
    monkeypatch.setenv("GAM_TOKEN", TOKENS["alice"])
    invoke("account", "add")
    duplicate = invoke("account", "add")
    assert duplicate.exit_code == 1
    assert "already connected" in out(duplicate)


def test_account_add_with_bad_token_exits_1(cli_ctx, monkeypatch, fake_github):
    fake_github.add_identity("ghost", "tok_ghost_000000000000")
    fake_github.revoked.add("tok_ghost_000000000000")
    monkeypatch.setenv("GAM_TOKEN", "tok_ghost_000000000000")
    result = invoke("account", "add")
    assert result.exit_code == 1 and "Error" in out(result)


def test_repo_info_status_star_unstar(cli_ctx, monkeypatch):
    monkeypatch.setenv("GAM_TOKEN", TOKENS["alice"])
    invoke("account", "add")

    info = invoke("repo", "info", "octo/demo")
    assert info.exit_code == 0 and "42" in info.stdout

    status = invoke("repo", "status", "octo/demo")
    assert "Not starred" in status.stdout

    starred = invoke("repo", "star", "octo/demo", "--account", "alice", "--yes")
    assert starred.exit_code == 0 and "Starred" in starred.stdout
    assert "Starred" in invoke("repo", "status", "octo/demo").stdout

    unstarred = invoke("repo", "unstar", "octo/demo", "--account", "alice", "--yes")
    assert unstarred.exit_code == 0 and "Unstarred" in unstarred.stdout


def test_repo_star_requires_account_or_all(cli_ctx, monkeypatch):
    monkeypatch.setenv("GAM_TOKEN", TOKENS["alice"])
    invoke("account", "add")
    result = invoke("repo", "star", "octo/demo", "--yes")
    assert result.exit_code == 1 and "--account" in out(result)


def test_repo_star_all_accounts(cli_ctx, monkeypatch, fake_github):
    for who in ("alice", "bob"):
        monkeypatch.setenv("GAM_TOKEN", TOKENS[who])
        invoke("account", "add")
    result = invoke("repo", "star", "octo/demo", "--all", "--yes")
    assert result.exit_code == 0 and "2/2" in result.stdout
    assert fake_github.starred["alice"] == {"octo/demo"}
    assert fake_github.starred["bob"] == {"octo/demo"}


def test_follow_info_status_add_remove(cli_ctx, monkeypatch, fake_github):
    monkeypatch.setenv("GAM_TOKEN", TOKENS["alice"])
    invoke("account", "add")

    info = invoke("follow", "info", "target")
    assert info.exit_code == 0 and "target" in info.stdout
    assert "Not following" in invoke("follow", "status", "target").stdout

    added = invoke("follow", "add", "target", "--account", "alice", "--yes")
    assert added.exit_code == 0 and "Following" in added.stdout
    assert fake_github.followed["alice"] == {"target"}

    removed = invoke("follow", "remove", "target", "--account", "alice", "--yes")
    assert removed.exit_code == 0 and "Unfollowed" in removed.stdout
    assert fake_github.followed["alice"] == set()


def test_follow_all_accounts_bulk(cli_ctx, monkeypatch, fake_github):
    for who in ("alice", "bob"):
        monkeypatch.setenv("GAM_TOKEN", TOKENS[who])
        invoke("account", "add")
    result = invoke("follow", "add", "target", "--all", "--yes")
    assert result.exit_code == 0 and "2/2" in result.stdout
    assert fake_github.followed["alice"] == {"target"}
    assert fake_github.followed["bob"] == {"target"}


def test_config_path_backup_and_logs(cli_ctx, monkeypatch):
    monkeypatch.setenv("GAM_TOKEN", TOKENS["alice"])
    invoke("account", "add")
    path_out = "".join(invoke("config", "path").stdout.split())
    assert str(cli_ctx.configuration.config_dir).replace(" ", "") in path_out
    assert "theme" in invoke("config", "show").stdout
    assert "Backup written" in invoke("db", "backup").stdout
    logs = invoke("logs")
    assert logs.exit_code == 0 and "account_added" in logs.stdout
    assert "Application" in invoke("info").stdout


def test_gui_command_calls_launcher(cli_ctx, monkeypatch):
    calls = []
    monkeypatch.setattr("github_manager.gui.launch", lambda: calls.append(True))
    assert invoke("gui").exit_code == 0
    assert calls == [True]


def test_missing_account_is_a_clean_error(cli_ctx):
    result = invoke("account", "show", "nobody")
    assert result.exit_code == 1 and "not connected" in out(result)


def test_cli_and_gui_share_state(make_ctx, monkeypatch):
    """A change made through the service layer (GUI) is visible in the CLI."""
    context = make_ctx()
    monkeypatch.setattr(cli, "build_context", lambda: context)
    cli.reset_context()
    try:
        context.accounts.add_account(TOKENS["alice"])  # as the GUI would
        assert "alice" in invoke("account", "list").stdout
    finally:
        cli.reset_context()
        context.close()


def test_context_is_lazy_so_help_needs_no_keyring():
    cli.reset_context()
    assert cli._ctx is None
    assert runner.invoke(cli.app, ["--version"]).exit_code == 0
    assert cli._ctx is None


def test_client_fixture_is_wired(make_ctx):
    context: AppContext = make_ctx()
    assert isinstance(context.client, GitHubClient)
    context.close()
