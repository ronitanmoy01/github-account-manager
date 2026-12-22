"""Composition root shared by the CLI and the GUI."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from github_manager.core.config import Config, ConfigurationService
from github_manager.core.database import DatabaseService
from github_manager.core.logging import setup_logging
from github_manager.core.security import SecurityService
from github_manager.github.client import GitHubClient
from github_manager.github.device_flow import DeviceFlowClient
from github_manager.services.account_service import AccountService
from github_manager.services.activity_service import ActivityService
from github_manager.services.follow_service import FollowService
from github_manager.services.repository_service import RepositoryService, validate_username
from github_manager.services.star_service import StarService


@dataclass
class StatusRow:
    username: str
    auth: str
    star: str = "Unknown"
    follow: str = "Unknown"
    detail: str = ""


class AppContext:
    """Owns every service; both frontends construct it the same way."""

    def __init__(
        self,
        *,
        config_dir: Path | str | None = None,
        client: GitHubClient | None = None,
        keyring_backend=None,
        oauth_transport=None,
    ) -> None:
        self.configuration = ConfigurationService(config_dir)
        self.configuration.ensure_dirs()
        setup_logging(self.configuration.log_file)
        self.settings: Config = self.configuration.load()
        self.database = DatabaseService(self.configuration.database_file)
        self.security = SecurityService(keyring_backend)
        self.activity = ActivityService(self.database)
        self.client = client or GitHubClient(timeout=self.settings.request_timeout)
        self.oauth = DeviceFlowClient(
            lambda: self.settings.github_client_id,
            transport=oauth_transport,
            timeout=self.settings.request_timeout,
        )
        self.accounts = AccountService(
            self.database, self.security, self.client, self.activity, self.oauth
        )
        self.repositories = RepositoryService(self.client)
        self.stars = StarService(
            self.accounts,
            self.repositories,
            self.client,
            self.activity,
            max_workers=self.settings.max_workers,
        )
        self.follows = FollowService(
            self.accounts, self.client, self.activity, max_workers=self.settings.max_workers
        )

    def save_settings(self, **changes: object) -> Config:
        """Persist settings and apply them to the live services."""
        self.settings = self.configuration.update(**changes)
        self.client.rate_limiter.max_wait = max(60.0, float(self.settings.request_timeout) * 4)
        return self.settings

    def check_status(
        self, *, repository: str | None = None, follow_user: str | None = None
    ) -> list[StatusRow]:
        """Validate every account and optionally check star/follow status."""
        if repository:
            self.repositories.parse(repository)
        if follow_user:
            follow_user = validate_username(follow_user)
        views = self.accounts.list_accounts()
        if not views:
            return []

        def check(view) -> StatusRow:
            result = self.accounts.validate_account(view.username)
            row = StatusRow(
                view.username,
                "Valid" if result.valid else "Invalid",
                detail="" if result.valid else result.message,
            )
            if not result.valid:
                return row
            if repository:
                row.star = self.stars.status_for_account(view.username, repository).label
            if follow_user:
                row.follow = self.follows.status_for_account(view.username, follow_user).label
            return row

        workers = min(self.settings.max_workers, len(views))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="status-check") as pool:
            return list(pool.map(check, views))

    def close(self) -> None:
        self.client.close()
        self.oauth.close()
