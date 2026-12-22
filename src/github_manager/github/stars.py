"""Star status checks and star/unstar for a single authenticated account."""

from __future__ import annotations

from dataclasses import dataclass

from github_manager.github.client import GitHubClient


@dataclass
class StarStatus:
    owner: str
    repo: str
    starred: bool

    @property
    def label(self) -> str:
        return "Starred" if self.starred else "Not starred"


def is_starred(client: GitHubClient, token: str, owner: str, repo: str) -> bool:
    """``GET /user/starred/{owner}/{repo}`` — 204 = starred, 404 = not starred."""
    result = client.request("GET", f"/user/starred/{owner}/{repo}", token, allow_not_found=True)
    return result.status_code == 204


def star_repository(client: GitHubClient, token: str, owner: str, repo: str) -> StarStatus:
    """``PUT /user/starred/{owner}/{repo}`` — idempotent on GitHub."""
    client.request("PUT", f"/user/starred/{owner}/{repo}", token)
    return StarStatus(owner, repo, True)


def unstar_repository(client: GitHubClient, token: str, owner: str, repo: str) -> StarStatus:
    """``DELETE /user/starred/{owner}/{repo}`` — idempotent on GitHub."""
    client.request("DELETE", f"/user/starred/{owner}/{repo}", token)
    return StarStatus(owner, repo, False)
