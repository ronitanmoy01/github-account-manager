"""Authenticated-user lookup (PAT → GitHub identity)."""

from __future__ import annotations

from dataclasses import dataclass

from github_manager.github.client import (
    WEB_BASE,
    GitHubAPIError,
    GitHubClient,
    NotFoundError,
)


@dataclass
class AccountIdentity:
    username: str
    avatar_url: str
    html_url: str
    scopes: tuple[str, ...]
    user_id: int | None = None

    @property
    def scopes_text(self) -> str:
        return ",".join(self.scopes)


def get_authenticated_user(client: GitHubClient, token: str) -> AccountIdentity:
    """``GET /user`` — the canonical PAT validation call."""
    result = client.request("GET", "/user", token)
    body = result.body if isinstance(result.body, dict) else {}
    login = str(body.get("login") or "").strip()
    if not login:
        raise GitHubAPIError("GitHub returned an unexpected /user payload without a login.")
    scopes = result.scopes
    raw_id = body.get("id")
    return AccountIdentity(
        username=login,
        avatar_url=str(body.get("avatar_url") or ""),
        html_url=str(body.get("html_url") or ""),
        scopes=tuple(s for s in scopes.replace(",", " ").split() if s),
        user_id=int(raw_id) if isinstance(raw_id, int) else None,
    )


def public_profile_available(client: GitHubClient, username: str) -> bool:
    """Public github.com profile check: 404 means the account is hidden/flagged by GitHub.

    Uses the website, not the API, so it needs no token and has no 60/hr rate limit.
    """
    try:
        client.public_get(f"{WEB_BASE}/{username}")
        return True
    except NotFoundError:
        return False
