"""GitHub OAuth App Device Flow (public client, no Client Secret, no backend).

Only the OAuth App Client ID is needed: a desktop app with Device Flow enabled acts
as a public OAuth client. Tokens are ``gho_`` user tokens that act purely as the
signed-in user, so nothing is installed on repositories or organisations. Tokens
normally carry no expiry; if the OAuth App's "Token expiration" feature is enabled,
GitHub also returns ``refresh_token`` and ``expires_in`` and GAM refreshes them.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from github_manager.errors import GAMError
from github_manager.version import __version__

LOGIN_BASE = "https://github.com"
DEVICE_CODE_PATH = "/login/device/code"
TOKEN_PATH = "/login/oauth/access_token"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
# The only scopes GAM asks for: star/unstar public repos and follow/unfollow users.
DEFAULT_SCOPE = "public_repo user:follow"
REQUIRED_SCOPES = ("public_repo", "user:follow")


def missing_scopes(granted: str | tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Required scopes not present in the scopes GitHub says were granted."""
    if isinstance(granted, str):
        granted = granted.replace(",", " ").split()
    have = {s.strip() for s in granted if s.strip()}
    return tuple(s for s in REQUIRED_SCOPES if s not in have)


class DeviceFlowError(GAMError):
    """Device-flow login failed (configuration, network or GitHub error)."""


class DeviceFlowCancelled(DeviceFlowError):
    """The user cancelled the flow locally."""


class DeviceFlowExpired(DeviceFlowError):
    """The device code expired before the user approved it."""


class DeviceFlowDenied(DeviceFlowError):
    """The user denied the authorization on GitHub."""


class DeviceFlowMissingScopes(DeviceFlowError):
    """The token was granted without every scope GAM requires."""

    def __init__(self, missing: tuple[str, ...]) -> None:
        self.missing = missing
        listed = ", ".join(missing)
        super().__init__(
            f"GitHub did not grant the required permission(s): {listed}. "
            "Re-authorise and approve every requested permission "
            "(CLI: `gam auth login`; GUI: sign in or Re-login)."
        )


@dataclass(frozen=True)
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


@dataclass(frozen=True)
class OAuthToken:
    access_token: str
    token_type: str = "bearer"
    scope: str = ""
    refresh_token: str = ""
    expires_in: int = 0  # 0 = token does not expire


def _message(payload: dict[str, Any]) -> str:
    error = str(payload.get("error") or "device_flow_error")
    description = str(payload.get("error_description") or "").strip()
    return f"{error}: {description}" if description else error


def _token_from(payload: dict[str, Any]) -> OAuthToken | None:
    access_token = str(payload.get("access_token") or "")
    if not access_token:
        return None
    return OAuthToken(
        access_token=access_token,
        token_type=str(payload.get("token_type") or "bearer"),
        scope=str(payload.get("scope") or ""),
        refresh_token=str(payload.get("refresh_token") or ""),
        expires_in=int(payload.get("expires_in") or 0),
    )


class DeviceFlowClient:
    """Talks to ``github.com``'s OAuth endpoints (not ``api.github.com``)."""

    def __init__(
        self,
        client_id: str | Callable[[], str],
        *,
        transport: httpx.BaseTransport | None = None,
        base_url: str = LOGIN_BASE,
        timeout: float = 15.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client_id = client_id
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={
                "Accept": "application/json",
                "User-Agent": f"GitHub-Account-Manager/{__version__}",
            },
        )

    def close(self) -> None:
        self._http.close()

    def _client_id_value(self) -> str:
        value = self._client_id() if callable(self._client_id) else self._client_id
        value = (value or "").strip()
        if not value:
            raise DeviceFlowError(
                "No GitHub OAuth App Client ID is configured. Set GAM_GITHUB_CLIENT_ID "
                "or run `gam config set github-client-id <id>`."
            )
        return value

    def _post(self, path: str, data: dict[str, str]) -> dict[str, Any]:
        try:
            resp = self._http.post(path, data=data)
        except httpx.HTTPError as exc:
            raise DeviceFlowError(f"Network error contacting github.com: {exc}") from exc
        try:
            payload = resp.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        if resp.status_code >= 400 and "error" not in payload:
            raise DeviceFlowError(f"GitHub returned HTTP {resp.status_code} for {path}.")
        return payload

    def request_device_code(self, scope: str = DEFAULT_SCOPE) -> DeviceCode:
        payload = self._post(
            DEVICE_CODE_PATH,
            {"client_id": self._client_id_value(), "scope": scope},
        )
        if payload.get("error"):
            raise DeviceFlowError(_message(payload))
        try:
            return DeviceCode(
                device_code=str(payload["device_code"]),
                user_code=str(payload["user_code"]),
                verification_uri=str(
                    payload.get("verification_uri") or "https://github.com/login/device"
                ),
                expires_in=int(payload.get("expires_in") or 900),
                interval=int(payload.get("interval") or 5),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DeviceFlowError("GitHub returned an unexpected device-code response.") from exc

    def wait_for_token(
        self,
        code: DeviceCode,
        *,
        on_pending: Callable[[], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> OAuthToken:
        """Poll the token endpoint until the user approves, denies or time runs out."""
        interval = max(1, code.interval)
        deadline = time.monotonic() + max(1, code.expires_in)
        while True:
            if should_cancel and should_cancel():
                raise DeviceFlowCancelled("Login cancelled.")
            if time.monotonic() >= deadline:
                raise DeviceFlowExpired("The device code expired. Start the login again.")
            self._sleep(interval)
            if should_cancel and should_cancel():
                raise DeviceFlowCancelled("Login cancelled.")
            payload = self._post(
                TOKEN_PATH,
                {
                    "client_id": self._client_id_value(),
                    "device_code": code.device_code,
                    "grant_type": DEVICE_GRANT,
                },
            )
            error = payload.get("error")
            if error == "authorization_pending":
                if on_pending:
                    on_pending()
                continue
            if error == "slow_down":
                interval += 5
                if on_pending:
                    on_pending()
                continue
            if error == "expired_token":
                raise DeviceFlowExpired("The device code expired. Start the login again.")
            if error == "access_denied":
                raise DeviceFlowDenied("Authorization was denied on GitHub.")
            if error:
                raise DeviceFlowError(_message(payload))
            token = _token_from(payload)
            if token is None:
                raise DeviceFlowError("GitHub did not return an access token.")
            return token

    def refresh_access_token(self, refresh_token: str) -> OAuthToken:
        """Exchange a refresh token for a fresh access token (when token expiry is on)."""
        payload = self._post(
            TOKEN_PATH,
            {
                "client_id": self._client_id_value(),
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
        if payload.get("error"):
            raise DeviceFlowError(_message(payload))
        token = _token_from(payload)
        if token is None:
            raise DeviceFlowError("GitHub did not return a refreshed access token.")
        return token
