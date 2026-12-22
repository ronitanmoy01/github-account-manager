"""User lookup, follow status, and follow/unfollow for selected account(s)."""

from __future__ import annotations

from dataclasses import dataclass

from github_manager.github.client import GitHubClient, NotFoundError


@dataclass
class UserInfo:
    username: str
    avatar_url: str
    html_url: str
    followers: int
    following: int
    name: str = ""
    bio: str = ""


@dataclass
class FollowStatus:
    username: str
    following: bool

    @property
    def label(self) -> str:
        return "Following" if self.following else "Not following"


def _parse_user(body: dict, fallback_login: str) -> UserInfo:
    login = str(body.get("login") or fallback_login)
    return UserInfo(
        username=login,
        avatar_url=str(body.get("avatar_url") or ""),
        html_url=str(body.get("html_url") or f"https://github.com/{login}"),
        followers=int(body.get("followers") or 0),
        following=int(body.get("following") or 0),
        name=str(body.get("name") or ""),
        bio=str(body.get("bio") or ""),
    )


def get_user(client: GitHubClient, username: str) -> UserInfo:
    """``GET /users/{username}`` — public profile, no token required."""
    result = client.request("GET", f"/users/{username}")
    if not isinstance(result.body, dict):
        raise NotFoundError(f"GitHub user {username!r} not found.", status=404)
    return _parse_user(result.body, username)


def is_following(client: GitHubClient, token: str, username: str) -> bool:
    """``GET /user/following/{username}`` — 204 = following, 404 = not following."""
    result = client.request("GET", f"/user/following/{username}", token, allow_not_found=True)
    return result.status_code == 204


def follow_user(client: GitHubClient, token: str, username: str) -> FollowStatus:
    """``PUT /user/following/{username}`` — idempotent on GitHub."""
    client.request("PUT", f"/user/following/{username}", token)
    return FollowStatus(username, True)


def unfollow_user(client: GitHubClient, token: str, username: str) -> FollowStatus:
    """``DELETE /user/following/{username}`` — idempotent on GitHub."""
    client.request("DELETE", f"/user/following/{username}", token)
    return FollowStatus(username, False)
