"""Account lifecycle: add, validate, update, remove, list, OAuth App login."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from github_manager.core.database import AccountRecord, DatabaseService
from github_manager.core.logging import get_logger
from github_manager.core.security import (
    SecurityError,
    SecurityService,
    mask_token,
    validate_token_format,
)
from github_manager.errors import AccountNotFoundError, DuplicateAccountError
from github_manager.github import accounts as gh_accounts
from github_manager.github.client import AuthError, GitHubAPIError, GitHubClient
from github_manager.github.device_flow import (
    DEFAULT_SCOPE,
    DeviceCode,
    DeviceFlowClient,
    DeviceFlowError,
    DeviceFlowMissingScopes,
    OAuthToken,
    missing_scopes,
)
from github_manager.services.activity_service import ActivityService

log = get_logger("accounts")

# auth_method values stored per account. "existing" = pasted PAT, "oauth_app" = OAuth App
# device flow. Legacy "github_app" rows are kept (not deleted) and flagged for re-login.
AUTH_LABELS = {
    "existing": "PAT",
    "oauth_app": "OAuth App",
    "github_app": "GitHub App (retired)",
}
METHODS = ("existing", "oauth_app")


@dataclass
class AccountView:
    """Account plus the display-safe fields the UI needs (no plaintext token)."""

    record: AccountRecord
    masked_token: str
    scopes: tuple[str, ...]

    @property
    def username(self) -> str:
        return self.record.username

    @property
    def status(self) -> str:
        return "Connected" if self.record.is_valid else "Invalid"

    @property
    def avatar_url(self) -> str:
        return self.record.avatar_url

    @property
    def html_url(self) -> str:
        return self.record.html_url

    @property
    def auth_method(self) -> str:
        return self.record.auth_method

    @property
    def auth_label(self) -> str:
        return AUTH_LABELS.get(self.record.auth_method, "PAT")


@dataclass
class ValidationResult:
    username: str
    valid: bool
    status: str
    message: str
    identity: gh_accounts.AccountIdentity | None = None


class AccountService:
    def __init__(
        self,
        database: DatabaseService,
        security: SecurityService,
        client: GitHubClient,
        activity: ActivityService,
        oauth: DeviceFlowClient | None = None,
    ) -> None:
        self._db = database
        self._security = security
        self._client = client
        self._activity = activity
        self._oauth = oauth

    # ----- reads ----------------------------------------------------------
    def list_accounts(self) -> list[AccountView]:
        return [self._view(rec) for rec in self._db.list_accounts()]

    def get_account(self, username: str) -> AccountView:
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        return self._view(rec)

    def get_token(self, username: str) -> str:
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        return self._usable_token(rec)

    def _view(self, rec: AccountRecord) -> AccountView:
        try:
            token = self._security.decrypt(rec.token_encrypted)
        except SecurityError:
            return AccountView(rec, "<undecryptable>", ())
        scopes = tuple(s for s in rec.scopes.split(",") if s)
        return AccountView(rec, mask_token(token), scopes)

    # ----- writes ---------------------------------------------------------
    def add_account(self, token: str) -> AccountView:
        cleaned = validate_token_format(token)
        identity = gh_accounts.get_authenticated_user(self._client, cleaned)
        self._reject_duplicate(identity.username)
        rec = self._db.add_account(
            username=identity.username,
            token_encrypted=self._security.encrypt(cleaned),
            avatar_url=identity.avatar_url,
            html_url=identity.html_url,
            scopes=identity.scopes_text,
            status="connected",
            auth_method="existing",
            user_id=identity.user_id,
        )
        self._activity.record(identity.username, "account_added", status="success")
        log.info("Account added: %s", identity.username)
        return self._view(rec)

    def update_token(self, username: str, token: str) -> AccountView:
        cleaned = validate_token_format(token)
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        identity = gh_accounts.get_authenticated_user(self._client, cleaned)
        if identity.username.lower() != rec.username.lower():
            raise DuplicateAccountError(
                f"Token belongs to {identity.username!r}, not {rec.username!r}."
            )
        updated = self._db.update_account(
            rec.username,
            token_encrypted=self._security.encrypt(cleaned),
            avatar_url=identity.avatar_url,
            html_url=identity.html_url,
            scopes=identity.scopes_text,
            status="connected",
            last_checked_at=_now(),
            last_error=None,
            auth_method="existing",
            user_id=identity.user_id,
        )
        assert updated is not None
        self._activity.record(rec.username, "token_updated", status="success")
        return self._view(updated)

    def remove_account(self, username: str) -> None:
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        self._db.delete_account(rec.username)
        self._activity.record(rec.username, "account_removed", status="success")
        log.info("Account removed: %s", rec.username)

    # ----- OAuth App device flow -----------------------------------------
    def _oauth_client(self) -> DeviceFlowClient:
        if self._oauth is None:
            raise DeviceFlowError("GitHub OAuth login is not configured.")
        return self._oauth

    def start_device_login(self, scope: str = DEFAULT_SCOPE) -> DeviceCode:
        """Ask GitHub for a user code to show while the user authorises the OAuth App."""
        return self._oauth_client().request_device_code(scope)

    def complete_device_login(
        self,
        code: DeviceCode,
        *,
        should_cancel: Callable[[], bool] | None = None,
        on_pending: Callable[[], None] | None = None,
    ) -> AccountView:
        """Poll until approved, then store the encrypted OAuth App user token."""
        token = self._oauth_client().wait_for_token(
            code, should_cancel=should_cancel, on_pending=on_pending
        )
        return self._store_oauth_token(token)

    def complete_device_relogin(
        self,
        username: str,
        code: DeviceCode,
        *,
        should_cancel: Callable[[], bool] | None = None,
        on_pending: Callable[[], None] | None = None,
    ) -> AccountView:
        """Re-authorise an existing account via device flow, preserving its metadata."""
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        token = self._oauth_client().wait_for_token(
            code, should_cancel=should_cancel, on_pending=on_pending
        )
        identity = gh_accounts.get_authenticated_user(self._client, token.access_token)
        if identity.username.lower() != rec.username.lower():
            raise DuplicateAccountError(
                f"Token belongs to {identity.username!r}, not {rec.username!r}."
            )
        self._require_scopes(token, identity)
        updated = self._db.update_account(
            rec.username,
            token_encrypted=self._security.encrypt(token.access_token),
            avatar_url=identity.avatar_url,
            html_url=identity.html_url,
            scopes=identity.scopes_text,
            status="connected",
            last_checked_at=_now(),
            last_error=None,
            auth_method="oauth_app",
            user_id=identity.user_id,
        )
        assert updated is not None
        self._activity.record(rec.username, "token_updated", status="success")
        log.info("Account re-authenticated via OAuth App: %s", rec.username)
        return self._view(updated)

    def _require_scopes(self, token: OAuthToken, identity: gh_accounts.AccountIdentity) -> None:
        """Refuse to store a token that is missing a scope GAM requires."""
        granted = identity.scopes_text or token.scope
        missing = missing_scopes(granted)
        if missing:
            raise DeviceFlowMissingScopes(missing)

    def _store_oauth_token(self, token: OAuthToken) -> AccountView:
        identity = gh_accounts.get_authenticated_user(self._client, token.access_token)
        self._require_scopes(token, identity)
        self._reject_duplicate(identity.username)
        rec = self._db.add_account(
            username=identity.username,
            token_encrypted=self._security.encrypt(token.access_token),
            avatar_url=identity.avatar_url,
            html_url=identity.html_url,
            scopes=identity.scopes_text,
            status="connected",
            auth_method="oauth_app",
            user_id=identity.user_id,
        )
        self._activity.record(identity.username, "account_added", status="success")
        log.info("Account added via OAuth App: %s", identity.username)
        return self._view(rec)

    def logout(self, username: str) -> None:
        """Disconnect an account; its encrypted credentials are deleted."""
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        self._db.delete_account(rec.username)
        self._activity.record(rec.username, "logout", status="success")
        log.info("Logged out: %s", rec.username)

    def _usable_token(self, rec: AccountRecord) -> str:
        if rec.auth_method == "github_app":
            raise AuthError(
                f"Account {rec.username!r} used the retired GitHub App login. "
                f"Log in again with the OAuth App (`gam auth login` in the CLI, "
                f"or Re-login in the GUI)."
            )
        return self._security.decrypt(rec.token_encrypted)

    def _reject_duplicate(self, username: str) -> None:
        if self._db.get_account(username) is not None:
            raise DuplicateAccountError(
                f"Account {username!r} is already connected. "
                "Use `gam account update` to replace its token."
            )

    # ----- validation -----------------------------------------------------
    def validate_account(self, username: str) -> ValidationResult:
        rec = self._db.get_account(username)
        if rec is None:
            raise AccountNotFoundError(f"Account {username!r} is not connected.")
        try:
            token = self._usable_token(rec)
        except (SecurityError, GitHubAPIError) as exc:
            self._mark_invalid(rec.username, str(exc))
            self._activity.record(rec.username, "validate", status="error", message=str(exc))
            return ValidationResult(rec.username, False, "Invalid", str(exc))
        try:
            identity = gh_accounts.get_authenticated_user(self._client, token)
        except GitHubAPIError as exc:
            self._mark_invalid(rec.username, str(exc))
            self._activity.record(rec.username, "validate", status="error", message=str(exc))
            return ValidationResult(rec.username, False, "Invalid", str(exc))
        if identity.username.lower() != rec.username.lower():
            msg = f"Token now belongs to {identity.username!r}; account marked invalid."
            self._mark_invalid(rec.username, msg)
            self._activity.record(rec.username, "validate", status="error", message=msg)
            return ValidationResult(rec.username, False, "Invalid", msg)
        if rec.auth_method == "oauth_app":
            missing = missing_scopes(identity.scopes_text)
            if missing:
                msg = (
                    f"Missing GitHub permission(s): {', '.join(missing)}. "
                    "Re-authorise: `gam auth login --relogin "
                    f"{rec.username}` or Re-login in the GUI."
                )
                self._mark_invalid(rec.username, msg)
                self._activity.record(rec.username, "validate", status="error", message=msg)
                return ValidationResult(rec.username, False, "Invalid", msg)
        self._db.update_account(
            rec.username,
            status="connected",
            last_checked_at=_now(),
            last_error=None,
            avatar_url=identity.avatar_url,
            html_url=identity.html_url,
            scopes=identity.scopes_text,
            user_id=identity.user_id,
        )
        self._activity.record(rec.username, "validate", status="success")
        return ValidationResult(rec.username, True, "Valid", "Token is valid.", identity)

    def validate_all(self) -> list[ValidationResult]:
        return [self.validate_account(view.username) for view in self.list_accounts()]

    def _mark_invalid(self, username: str, message: str) -> None:
        self._db.update_account(
            username, status="invalid", last_checked_at=_now(), last_error=message
        )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


