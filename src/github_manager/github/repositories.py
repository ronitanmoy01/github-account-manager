"""Repository reference parsing, lookup, and status endpoints."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from github_manager.errors import InvalidReferenceError
from github_manager.github.client import GitHubClient, NotFoundError

_OWNER_REPO = re.compile(
    r"^(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)/(?P<repo>[A-Za-z0-9._-]+)$"
)
_USERNAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
# GitHub owner names may not exceed 39 chars; match it defensively.
_MAX_OWNER = 39
_MAX_REPO = 100


def validate_username(username: str) -> str:
    cleaned = (username or "").strip().lstrip("@")
    if not cleaned or len(cleaned) > 39 or not _USERNAME.match(cleaned) or cleaned.endswith("-"):
        raise InvalidReferenceError(f"Invalid GitHub username: {username!r}")
    return cleaned


def parse_repository(reference: str) -> tuple[str, str]:
    """Accept ``owner/repo`` or any github.com repository URL."""
    raw = (reference or "").strip()
    if not raw:
        raise InvalidReferenceError("Repository reference is empty.")
    if raw.startswith(("http://", "https://")):
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        if host not in {"github.com", "www.github.com"}:
            raise InvalidReferenceError(
                f"Only github.com repository URLs are supported (got {parsed.netloc!r})."
            )
        raw = parsed.path.strip("/")
        if raw.endswith(".git"):
            raw = raw[:-4]
        # URL must be exactly /owner/repo (optionally followed by nothing).
    else:
        raw = raw.strip("/")
        if raw.startswith("github.com/"):
            raw = raw[len("github.com/") :]
        if raw.endswith(".git"):
            raw = raw[:-4]
    match = _OWNER_REPO.match(raw)
    if not match:
        raise InvalidReferenceError(
            f"Repository reference must be 'owner/repository' or a github.com URL: {reference!r}"
        )
    owner, repo = match.group("owner"), match.group("repo")
    if len(owner) > _MAX_OWNER or len(repo) > _MAX_REPO:
        raise InvalidReferenceError(f"Repository reference is too long: {reference!r}")
    return owner, repo


@dataclass
class RepositoryInfo:
    owner: str
    name: str
    description: str
    html_url: str
    stargazers_count: int
    visibility: str
    default_branch: str = ""
    language: str | None = None
    archived: bool = False

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


def _parse_repo(owner: str, body: dict) -> RepositoryInfo:
    visibility = body.get("visibility")
    if not visibility:
        visibility = "private" if body.get("private") else "public"
    return RepositoryInfo(
        owner=str(body.get("owner", {}).get("login") or owner),
        name=str(body.get("name") or body.get("full_name", "").split("/")[-1]),
        description=str(body.get("description") or ""),
        html_url=str(body.get("html_url") or f"https://github.com/{owner}"),
        stargazers_count=int(body.get("stargazers_count") or 0),
        visibility=str(visibility),
        default_branch=str(body.get("default_branch") or ""),
        language=body.get("language"),
        archived=bool(body.get("archived")),
    )


def get_repository(client: GitHubClient, owner: str, repo: str) -> RepositoryInfo:
    """``GET /repos/{owner}/{repo}`` — public metadata, no token required."""
    result = client.request("GET", f"/repos/{owner}/{repo}")
    if not isinstance(result.body, dict):
        raise NotFoundError(f"Repository {owner}/{repo} not found.", status=404)
    return _parse_repo(owner, result.body)
