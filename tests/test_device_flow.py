"""OAuth App Device Flow (public client), account lifecycle, and CLI/config wiring."""

from __future__ import annotations

import sqlite3
import webbrowser

import httpx
import pytest
from typer.testing import CliRunner

import github_manager.cli as cli
from github_manager import version
from github_manager.core.config import Config, ConfigurationService
from github_manager.core.database import DatabaseService
from github_manager.errors import AccountNotFoundError, DuplicateAccountError
from github_manager.github.device_flow import (
    DeviceCode,
    DeviceFlowClient,
    DeviceFlowDenied,
    DeviceFlowError,
    DeviceFlowExpired,
    DeviceFlowMissingScopes,
    missing_scopes,
)
from tests.conftest import TOKENS

runner = CliRunner()


@pytest.fixture
def app_ctx(make_ctx, fake_github, fake_oauth):
    """Context where the OAuth App token maps to alice; polling sleeps disabled."""
    fake_github.add_identity("alice", fake_oauth.access_token)
    context = make_ctx()
    context.oauth._sleep = lambda _s: None
    yield context
    context.close()


# ----- version + config ---------------------------------------------------
def test_version_module_is_the_single_source():
    assert version.__version__ == "0.0.1"
    assert version.APP_NAME == "GitHub Account Manager"
    assert version.GITHUB_CLIENT_ID == "Ov23liIfpxvsNXpTf7cb"
    assert version.default_client_id() == version.GITHUB_CLIENT_ID

    import github_manager.cli as cli_mod
    import github_manager.github.client as client_mod

    assert cli_mod.__version__ == version.__version__
    assert client_mod.USER_AGENT.endswith(version.__version__)


def test_client_id_is_bundled_and_only_env_overridable(monkeypatch, tmp_path):
    monkeypatch.delenv(version.CLIENT_ID_ENV, raising=False)
    assert Config().github_client_id == version.GITHUB_CLIENT_ID
    assert ConfigurationService(tmp_path).load().github_client_id == (version.GITHUB_CLIENT_ID)
    monkeypatch.setenv(version.CLIENT_ID_ENV, "env-client")
    assert ConfigurationService(tmp_path).load().github_client_id == "env-client"


def test_user_does_not_need_to_configure_a_client_id(app_ctx):
    assert app_ctx.configuration.load().github_client_id
    assert app_ctx.oauth._client_id_value() == "test-client-id"


# ----- schema migration ---------------------------------------------------
def test_old_database_is_migrated_additively_without_data_loss(tmp_path):
    db_file = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(db_file)
    conn.executescript(
        """
        CREATE TABLE accounts (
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
            last_error TEXT
        );
        INSERT INTO accounts (username, token_encrypted, created_at, updated_at)
        VALUES ('legacy', 'cipher', '2024-01-01T00:00:00+00:00', '2024-01-01T00:00:00+00:00');
        """
    )
    conn.commit()
    conn.close()

    rec = DatabaseService(db_file).get_account("legacy")
    assert rec is not None and rec.token_encrypted == "cipher"
    assert rec.auth_method == "existing"
    assert rec.user_id is None


# ----- device flow client -------------------------------------------------
def _flow(fake_oauth):
    return DeviceFlowClient(
        fake_oauth.client_id,
        transport=httpx.MockTransport(fake_oauth.handler),
        sleep=lambda _s: None,
    )


def test_device_code_request_uses_client_id_and_scope(fake_oauth):
    code = _flow(fake_oauth).request_device_code()
    assert isinstance(code, DeviceCode)
    assert code.user_code == fake_oauth.user_code
    assert code.verification_uri == "https://github.com/login/device"
    sent = fake_oauth.calls_for("/login/device/code")[0]
    assert sent.method == "POST"
    assert sent.body["client_id"] == fake_oauth.client_id
    assert sent.body["scope"] == "public_repo user:follow"


def test_missing_client_id_raises_clear_error(fake_oauth):
    flow = DeviceFlowClient("", transport=httpx.MockTransport(fake_oauth.handler))
    with pytest.raises(DeviceFlowError, match="Client ID"):
        flow.request_device_code()


def test_pending_then_slow_down_then_success(fake_oauth):
    fake_oauth.script = [
        {"error": "authorization_pending"},
        {"error": "slow_down"},
        {"access_token": "gho_x", "scope": "public_repo user:follow"},
    ]
    sleeps: list[float] = []
    flow = DeviceFlowClient(
        fake_oauth.client_id,
        transport=httpx.MockTransport(fake_oauth.handler),
        sleep=sleeps.append,
    )
    pending: list[int] = []
    token = flow.wait_for_token(
        DeviceCode("dev", "CODE", "https://github.com/login/device", 900, 5),
        on_pending=lambda: pending.append(1),
    )
    assert token.access_token == "gho_x"
    assert sleeps[:2] == [5, 5] and sleeps[2] == 10  # slow_down adds 5s
    assert len(pending) == 2
    polls = fake_oauth.calls_for("/login/oauth/access_token")
    assert len(polls) == 3
    assert polls[0].body["grant_type"] == "urn:ietf:params:oauth:grant-type:device_code"
    assert polls[0].body["client_id"] == fake_oauth.client_id
    # Public-client flow: no client_secret is ever sent.
    assert all("client_secret" not in p.body for p in polls)


def test_expired_token_raises(fake_oauth):
    fake_oauth.script = [{"error": "expired_token"}]
    with pytest.raises(DeviceFlowExpired):
        _flow(fake_oauth).wait_for_token(DeviceCode("dev", "CODE", "u", 900, 1))


def test_access_denied_raises(fake_oauth):
    fake_oauth.script = [{"error": "access_denied"}]
    with pytest.raises(DeviceFlowDenied):
        _flow(fake_oauth).wait_for_token(DeviceCode("dev", "CODE", "u", 900, 1))


def test_device_flow_disabled_reports_error(fake_oauth):
    fake_oauth.device_flow_disabled = True
    with pytest.raises(DeviceFlowError, match="device_flow_disabled"):
        _flow(fake_oauth).request_device_code()


def test_network_failure_raises_device_flow_error(fake_oauth):
    def boom(request):
        raise httpx.ConnectError("offline", request=request)

    flow = DeviceFlowClient(
        fake_oauth.client_id, transport=httpx.MockTransport(boom), sleep=lambda _s: None
    )
    with pytest.raises(DeviceFlowError, match="Network error"):
        flow.request_device_code()


def test_cancel_stops_polling_before_any_request(fake_oauth):
    with pytest.raises(DeviceFlowError):
        _flow(fake_oauth).wait_for_token(
            DeviceCode("dev", "CODE", "u", 900, 1), should_cancel=lambda: True
        )
    assert fake_oauth.calls_for("/login/oauth") == []


def test_missing_scopes_helper():
    assert missing_scopes("public_repo user:follow") == ()
    assert missing_scopes("public_repo, user:follow") == ()
    assert missing_scopes("public_repo") == ("user:follow",)
    assert missing_scopes(("public_repo", "user:follow")) == ()


# ----- account service ----------------------------------------------------
def test_device_login_stores_oauth_app_account_encrypted(app_ctx, fake_oauth):
    view = app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    rec = view.record
    assert view.username == "alice" and view.auth_method == "oauth_app"
    assert view.auth_label == "OAuth App"
    assert rec.user_id is not None
    assert fake_oauth.access_token not in rec.token_encrypted
    assert fake_oauth.access_token not in view.masked_token
    assert app_ctx.accounts.get_token("alice") == fake_oauth.access_token
    assert app_ctx.activity.list()[0].action == "account_added"


def test_device_login_rejects_already_connected_account(app_ctx):
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    with pytest.raises(DuplicateAccountError):
        app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())


def test_device_login_rejects_token_missing_required_scopes(make_ctx, fake_github, fake_oauth):
    fake_github.add_identity("alice", fake_oauth.access_token)

    def narrow_scope_handler(request):
        resp = fake_github.handler(request)
        if request.url.path == "/user" and resp.status_code == 200:
            return httpx.Response(200, json=resp.json(), headers={"x-oauth-scopes": "public_repo"})
        return resp

    context = make_ctx(handler=narrow_scope_handler)
    try:
        context.oauth._sleep = lambda _s: None
        with pytest.raises(DeviceFlowMissingScopes, match="user:follow"):
            context.accounts.complete_device_login(context.accounts.start_device_login())
        assert context.accounts.list_accounts() == []
    finally:
        context.close()


def test_device_relogin_replaces_pat_with_oauth_app(app_ctx, fake_oauth, fake_github):
    app_ctx.accounts.add_account(TOKENS["alice"])
    fake_github.add_identity("alice", fake_oauth.access_token)
    view = app_ctx.accounts.complete_device_relogin("alice", app_ctx.accounts.start_device_login())
    assert view.auth_label == "OAuth App"
    assert app_ctx.accounts.get_token("alice") == fake_oauth.access_token
    assert app_ctx.activity.list()[0].action == "token_updated"


def test_oauth_login_does_not_break_existing_pat_login(app_ctx):
    view = app_ctx.accounts.add_account(TOKENS["bob"])
    assert view.auth_method == "existing" and view.auth_label == "PAT"
    assert app_ctx.accounts.validate_account("bob").valid is True
    assert app_ctx.accounts.get_token("bob") == TOKENS["bob"]


def test_logout_deletes_stored_credentials(app_ctx):
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    app_ctx.accounts.logout("alice")
    with pytest.raises(AccountNotFoundError):
        app_ctx.accounts.get_account("alice")
    assert app_ctx.activity.list()[0].action == "logout"


def test_revoked_oauth_token_is_detected_by_validation(app_ctx, fake_oauth, fake_github):
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    fake_github.revoked.add(fake_oauth.access_token)
    assert app_ctx.accounts.validate_account("alice").valid is False


def test_pat_and_oauth_app_accounts_coexist(app_ctx, fake_github, fake_oauth):
    fake_github.add_identity("bob", TOKENS["bob"])
    fake_github.add_identity("carol", TOKENS["carol"])
    app_ctx.accounts.add_account(TOKENS["bob"])
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    fake_oauth.access_token = "gho_carol_000000000000"
    fake_github.add_identity("carol", fake_oauth.access_token)
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    labels = {v.username: v.auth_label for v in app_ctx.accounts.list_accounts()}
    assert labels == {"alice": "OAuth App", "bob": "PAT", "carol": "OAuth App"}
    for who in ("alice", "bob", "carol"):
        app_ctx.stars.star(who, "octo/demo")
    assert fake_github.starred == {
        "alice": {"octo/demo"},
        "bob": {"octo/demo"},
        "carol": {"octo/demo"},
    }


def test_existing_pat_account_is_unaffected_by_oauth_app_config(app_ctx, fake_oauth):
    app_ctx.accounts.add_account(TOKENS["bob"])
    assert app_ctx.accounts.validate_account("bob").valid is True
    assert app_ctx.accounts.get_token("bob") == TOKENS["bob"]
    assert fake_oauth.calls == []


# ----- OAuth App token API behaviour --------------------------------------
@pytest.fixture
def oauth_ctx(make_ctx, fake_github, fake_oauth):
    """Context where the OAuth-App token (gho_) maps to ``alice``."""
    fake_oauth.access_token = "gho_usertoken_0000000000"
    fake_github.add_identity("alice", fake_oauth.access_token)
    context = make_ctx()
    context.oauth._sleep = lambda _s: None
    yield context
    context.close()


def test_oauth_app_token_stars_public_repo_without_installation(oauth_ctx, fake_github):
    oauth_ctx.accounts.complete_device_login(oauth_ctx.accounts.start_device_login())
    oauth_ctx.stars.star("alice", "octo/demo")
    assert fake_github.starred["alice"] == {"octo/demo"}
    assert oauth_ctx.stars.status_for_account("alice", "octo/demo").label == "Starred"
    call = fake_github.calls_for("PUT", "/user/starred/octo/demo")[0]
    assert call.token == "gho_usertoken_0000000000"
    assert call.headers["content-length"] == "0"
    assert call.headers["x-github-api-version"] == "2026-03-10"
    oauth_ctx.stars.unstar("alice", "octo/demo")
    assert fake_github.starred["alice"] == set()
    assert oauth_ctx.stars.status_for_account("alice", "octo/demo").label == "Not starred"


def test_oauth_app_private_repo_denied_reports_github_message(oauth_ctx, fake_github):
    oauth_ctx.accounts.complete_device_login(oauth_ctx.accounts.start_device_login())
    fake_github.repo["octo/demo"]["visibility"] = "private"  # token cannot see it
    fake_github.fail_next = [
        (404, {}, {"message": "Not Found"}),
        (403, {}, {"message": "Resource not accessible by integration"}),
    ]
    # GitHub hides private repos a user cannot access behind 404 → "Not starred".
    assert oauth_ctx.stars.status_for_account("alice", "octo/demo").label == "Not starred"
    with pytest.raises(Exception, match="Access forbidden"):
        oauth_ctx.stars.star("alice", "octo/demo")


def test_oauth_app_missing_scope_403_is_reported(oauth_ctx, fake_github):
    oauth_ctx.accounts.complete_device_login(oauth_ctx.accounts.start_device_login())
    fake_github.fail_next = [
        (403, {}, {"message": "Resource not accessible by personal access token"})
    ]
    with pytest.raises(Exception, match="Access forbidden"):
        oauth_ctx.stars.star("alice", "octo/demo")


def test_oauth_app_revoked_token_is_detected(oauth_ctx, fake_github, fake_oauth):
    oauth_ctx.accounts.complete_device_login(oauth_ctx.accounts.start_device_login())
    fake_github.revoked.add(fake_oauth.access_token)
    assert oauth_ctx.accounts.validate_account("alice").valid is False


# ----- token expiration (optional OAuth App feature) ----------------------
def test_token_without_expiry_stores_no_refresh_token(app_ctx):
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    rec = app_ctx.accounts.get_account("alice").record
    assert rec.refresh_token_encrypted == ""
    assert rec.token_expires_at is None


def test_expiring_token_stores_encrypted_refresh_token_and_expiry(app_ctx, fake_oauth):
    fake_oauth.token_expires_in = 28800
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    rec = app_ctx.accounts.get_account("alice").record
    assert (
        rec.refresh_token_encrypted and fake_oauth.refresh_token not in rec.refresh_token_encrypted
    )
    assert rec.token_expires_at is not None
    # Token is still fresh, so no refresh call yet.
    assert app_ctx.accounts.get_token("alice") == fake_oauth.access_token
    assert fake_oauth.refreshed == []


def test_expired_token_is_refreshed_and_rotated_refresh_token_saved(app_ctx, fake_oauth):
    fake_oauth.token_expires_in = 28800
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    # Force the stored expiry into the past.
    app_ctx.database.update_account("alice", token_expires_at="2020-01-01T00:00:00+00:00")
    token = app_ctx.accounts.get_token("alice")
    assert token == fake_oauth.refresh_access_token
    assert len(fake_oauth.refreshed) == 1
    sent = fake_oauth.refreshed[0]
    assert sent["grant_type"] == "refresh_token"
    assert sent["refresh_token"] == fake_oauth.refresh_token
    assert sent["client_id"] == fake_oauth.client_id and "client_secret" not in sent
    rec = app_ctx.accounts.get_account("alice").record
    assert rec.token_expires_at > "2020-01-01T00:00:00+00:00"
    # Rotated refresh token was stored encrypted.
    assert fake_oauth.refresh_token not in rec.refresh_token_encrypted
    assert app_ctx.accounts.get_token("alice") == fake_oauth.refresh_access_token
    assert len(fake_oauth.refreshed) == 1  # second read uses the fresh token
    assert app_ctx.activity.list()[0].action == "token_refreshed"


def test_validate_refreshes_expired_token(app_ctx, fake_oauth, fake_github):
    fake_oauth.token_expires_in = 28800
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    # The refreshed token belongs to the same user (alice) in the fake API.
    fake_github.add_identity("alice", fake_oauth.refresh_access_token)
    app_ctx.database.update_account("alice", token_expires_at="2020-01-01T00:00:00+00:00")
    result = app_ctx.accounts.validate_account("alice")
    assert result.valid is True
    assert len(fake_oauth.refreshed) == 1


def test_failed_refresh_marks_account_invalid_clearly(app_ctx, fake_oauth):
    fake_oauth.token_expires_in = 28800
    app_ctx.accounts.complete_device_login(app_ctx.accounts.start_device_login())
    app_ctx.database.update_account("alice", token_expires_at="2020-01-01T00:00:00+00:00")
    # Valid refresh-token grant revoked by GitHub on the next refresh attempt.
    fake_oauth.refreshed.append({"revoked": "1"})
    original = fake_oauth.handler

    def failing_refresh(request):
        if request.url.path == "/login/oauth/access_token":
            form = request.content.decode()
            if "refresh_token" in form:
                return httpx.Response(200, json={"error": "bad_refresh_token"}, request=request)
        return original(request)

    app_ctx.oauth._http.close()
    app_ctx.oauth._http = httpx.Client(
        base_url="https://github.com",
        transport=httpx.MockTransport(failing_refresh),
        headers={"Accept": "application/json", "User-Agent": "test"},
    )
    result = app_ctx.accounts.validate_account("alice")
    assert result.valid is False and "Re-login" in result.message
    assert app_ctx.accounts.get_account("alice").status == "Invalid"


def test_device_flow_refresh_call_sends_no_client_secret(fake_oauth):
    flow = _flow(fake_oauth)
    token = flow.refresh_access_token(fake_oauth.refresh_token)
    assert token.access_token == fake_oauth.refresh_access_token
    assert token.refresh_token == "ghr_rotated_0000000000000000"
    assert token.expires_in == 28800
    sent = fake_oauth.calls_for("/login/oauth/access_token")[0].body
    assert sent == {
        "client_id": fake_oauth.client_id,
        "grant_type": "refresh_token",
        "refresh_token": fake_oauth.refresh_token,
    }


def test_pat_accounts_are_never_refreshed(app_ctx, fake_oauth, fake_github):
    fake_oauth.token_expires_in = 28800
    app_ctx.accounts.add_account(TOKENS["bob"])
    assert app_ctx.accounts.validate_account("bob").valid is True
    assert app_ctx.accounts.get_token("bob") == TOKENS["bob"]
    assert fake_oauth.refreshed == []


# ----- CLI ----------------------------------------------------------------
@pytest.fixture
def cli_ctx(monkeypatch, make_ctx, fake_github, fake_oauth):
    fake_github.add_identity("alice", fake_oauth.access_token)
    context = make_ctx()
    context.oauth._sleep = lambda _s: None
    monkeypatch.setattr(cli, "build_context", lambda: context)
    cli.reset_context()
    yield context
    cli.reset_context()
    context.close()


def out(result) -> str:
    return result.stdout + result.stderr


def test_cli_auth_login_status_logout(cli_ctx, fake_oauth):
    login = runner.invoke(cli.app, ["auth", "login", "--method", "oauth-app", "--no-browser"])
    assert login.exit_code == 0, out(login)
    assert fake_oauth.user_code in login.stdout and "OAuth App" in login.stdout
    assert fake_oauth.access_token not in login.stdout

    status = runner.invoke(cli.app, ["auth", "status"])
    assert status.exit_code == 0 and "OAuth App" in status.stdout and "alice" in status.stdout

    shown = runner.invoke(cli.app, ["account", "show", "alice"])
    assert shown.exit_code == 0 and "OAuth App" in shown.stdout

    logged_out = runner.invoke(cli.app, ["auth", "logout", "alice", "--yes"])
    assert logged_out.exit_code == 0 and "Removed" in logged_out.stdout
    assert cli_ctx.accounts.list_accounts() == []


def test_cli_auth_login_pat_method(cli_ctx, monkeypatch, fake_github):
    fake_github.add_identity("bob", TOKENS["bob"])
    monkeypatch.setenv("GAM_TOKEN", TOKENS["bob"])
    result = runner.invoke(cli.app, ["auth", "login", "--method", "pat"])
    assert result.exit_code == 0, out(result)
    assert "PAT" in result.stdout and "bob" in result.stdout


def test_cli_auth_login_default_is_oauth_device_flow(cli_ctx, fake_oauth):
    result = runner.invoke(cli.app, ["auth", "login", "--no-browser"])
    assert result.exit_code == 0, out(result)
    assert fake_oauth.user_code in result.stdout and "OAuth App" in result.stdout


def test_cli_auth_login_opens_browser_and_handles_pending(cli_ctx, fake_oauth, monkeypatch):
    opens: list[str] = []
    monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: opens.append(url) or True)
    fake_oauth.script = [{"error": "authorization_pending"}]
    result = runner.invoke(cli.app, ["auth", "login", "--method", "oauth-app"])
    assert result.exit_code == 0, out(result)
    assert opens == ["https://github.com/login/device"]


def test_cli_auth_login_rejects_unknown_method(cli_ctx):
    result = runner.invoke(cli.app, ["auth", "login", "--method", "magic"])
    assert result.exit_code == 1 and "--method" in out(result)


def test_cli_auth_status_with_no_accounts(cli_ctx):
    result = runner.invoke(cli.app, ["auth", "status"])
    assert result.exit_code == 0 and "No accounts" in result.stdout


def test_cli_config_show_and_set_never_print_tokens(cli_ctx, fake_oauth):
    shown = runner.invoke(cli.app, ["config", "show"])
    assert shown.exit_code == 0
    assert "github-client-id" in shown.stdout and fake_oauth.client_id in shown.stdout
    assert fake_oauth.access_token not in shown.stdout

    saved = runner.invoke(cli.app, ["config", "set", "github-client-id", fake_oauth.client_id])
    assert saved.exit_code == 0 and fake_oauth.client_id in saved.stdout
    assert runner.invoke(cli.app, ["config", "set", "nope", "1"]).exit_code == 1
    assert runner.invoke(cli.app, ["config", "set", "theme", "neon"]).exit_code == 1
