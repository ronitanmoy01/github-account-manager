"""Repository lookup and reference parsing."""

from __future__ import annotations

from github_manager.errors import InvalidReferenceError
from github_manager.github import repositories as gh_repos
from github_manager.github.client import GitHubClient
from github_manager.github.repositories import RepositoryInfo


class RepositoryService:
    def __init__(self, client: GitHubClient) -> None:
        self._client = client

    def parse(self, reference: str) -> tuple[str, str]:
        return gh_repos.parse_repository(reference)

    def get_info(self, reference: str) -> RepositoryInfo:
        owner, repo = self.parse(reference)
        return gh_repos.get_repository(self._client, owner, repo)

    def resolve(self, reference: str) -> RepositoryInfo:
        """Alias used by the GUI when the user enters a URL or slug."""
        return self.get_info(reference)


def validate_username(username: str) -> str:
    return gh_repos.validate_username(username)


__all__ = ["InvalidReferenceError", "RepositoryService", "validate_username"]
