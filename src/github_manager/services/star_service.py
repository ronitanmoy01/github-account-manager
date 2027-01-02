"""Star status across accounts, and single-account star/unstar."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from github_manager.core.logging import get_logger
from github_manager.core.security import token_kind
from github_manager.github import accounts as gh_accounts
from github_manager.github import stars as gh_stars
from github_manager.github.client import GitHubAPIError, GitHubClient
from github_manager.services.account_service import AccountService, AccountView
from github_manager.services.activity_service import ActivityService
from github_manager.services.repository_service import RepositoryService

log = get_logger("stars")


@dataclass
class AccountStarStatus:
    account: str
    starred: bool | None
    message: str = ""
    spammy: bool = False  # set on bulk results when the account's public profile is hidden

    @property
    def label(self) -> str:
        if self.starred is None:
            return "Unknown"
        return "Starred" if self.starred else "Not starred"


class StarService:
    def __init__(
        self,
        accounts: AccountService,
        repositories: RepositoryService,
        client: GitHubClient,
        activity: ActivityService,
        max_workers: int = 4,
    ) -> None:
        self._accounts = accounts
        self._repositories = repositories
        self._client = client
        self._activity = activity
        self._max_workers = max_workers

    def _check(self, view: AccountView, owner: str, repo: str) -> AccountStarStatus:
        try:
            token = self._accounts.get_token(view.username)
            starred = gh_stars.is_starred(self._client, token, owner, repo)
            return AccountStarStatus(view.username, starred, spammy=view.profile_label == "Spammy")
        except Exception as exc:  # one bad account must never drop the rest of the table
            return AccountStarStatus(view.username, None, str(exc))

    def status_for_all(self, reference: str) -> list[AccountStarStatus]:
        owner, repo = self._repositories.parse(reference)
        views = self._accounts.list_accounts()
        if not views:
            return []
        workers = min(self._max_workers, len(views))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="star-check") as pool:
            return list(pool.map(lambda v: self._check(v, owner, repo), views))

    def status_for_account(self, username: str, reference: str) -> AccountStarStatus:
        owner, repo = self._repositories.parse(reference)
        return self._check(self._accounts.get_account(username), owner, repo)

    def set_starred(self, username: str, reference: str, starred: bool) -> AccountStarStatus:
        """Star or unstar *reference* using exactly one selected account."""
        owner, repo = self._repositories.parse(reference)
        token = self._accounts.get_token(username)
        action = "star" if starred else "unstar"
        target = f"{owner}/{repo}"
        try:
            if starred:
                gh_stars.star_repository(self._client, token, owner, repo)
            else:
                gh_stars.unstar_repository(self._client, token, owner, repo)
        except GitHubAPIError as exc:
            target = f"{target} [{token_kind(token)}]" if token else target
            self._activity.record(username, action, target, status="error", message=str(exc))
            raise
        self._activity.record(username, action, target, status="success")
        log.info("%s %s as %s", action, target, username)
        return AccountStarStatus(username, starred)

    def star(self, username: str, reference: str) -> AccountStarStatus:
        return self.set_starred(username, reference, True)

    def unstar(self, username: str, reference: str) -> AccountStarStatus:
        return self.set_starred(username, reference, False)

    def set_starred_many(
        self, usernames: list[str], reference: str, starred: bool
    ) -> list[AccountStarStatus]:
        """Bulk variant: apply to each explicitly selected account, collecting errors."""
        owner, repo = self._repositories.parse(reference)
        results: list[AccountStarStatus] = []
        for username in usernames:
            try:
                results.append(self.set_starred(username, f"{owner}/{repo}", starred))
            except Exception as exc:  # keep the loop going for the remaining accounts
                results.append(AccountStarStatus(username, None, str(exc)))
        # Token-less public profile check; stored so the next open still shows Spammy.
        for result in results:
            if result.starred is None:
                continue
            try:
                public = gh_accounts.public_profile_available(self._client, result.account)
            except Exception:
                continue  # transient lookup failure leaves the stored label alone
            self._accounts.remember_profile(result.account, public)
            if not public:
                result.spammy = True
                result.message = (
                    "Public profile is hidden by GitHub (Spammy); the star may not count."
                )
        return results
