"""Follow status across accounts, and single-account follow/unfollow (plus explicit bulk)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from github_manager.core.logging import get_logger
from github_manager.github import accounts as gh_accounts
from github_manager.github import follows as gh_follows
from github_manager.github.client import GitHubAPIError, GitHubClient
from github_manager.github.follows import UserInfo
from github_manager.services.account_service import AccountService, AccountView
from github_manager.services.activity_service import ActivityService
from github_manager.services.repository_service import validate_username

log = get_logger("follows")


@dataclass
class AccountFollowStatus:
    account: str
    following: bool | None
    message: str = ""
    spammy: bool = False  # set on bulk results when the account's public profile is hidden

    @property
    def label(self) -> str:
        if self.following is None:
            return "Unknown"
        return "Following" if self.following else "Not following"


class FollowService:
    def __init__(
        self,
        accounts: AccountService,
        client: GitHubClient,
        activity: ActivityService,
        max_workers: int = 4,
    ) -> None:
        self._accounts = accounts
        self._client = client
        self._activity = activity
        self._max_workers = max_workers

    def get_user(self, username: str) -> UserInfo:
        return gh_follows.get_user(self._client, validate_username(username))

    def _check(self, view: AccountView, username: str) -> AccountFollowStatus:
        try:
            token = self._accounts.get_token(view.username)
            following = gh_follows.is_following(self._client, token, username)
            return AccountFollowStatus(
                view.username, following, spammy=view.profile_label == "Spammy"
            )
        except Exception as exc:  # one bad account must never drop the rest of the table
            return AccountFollowStatus(view.username, None, str(exc))

    def status_for_all(self, username: str) -> list[AccountFollowStatus]:
        target = validate_username(username)
        views = self._accounts.list_accounts()
        if not views:
            return []
        workers = min(self._max_workers, len(views))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="follow-check") as pool:
            return list(pool.map(lambda v: self._check(v, target), views))

    def status_for_account(self, username: str, target: str) -> AccountFollowStatus:
        return self._check(self._accounts.get_account(username), validate_username(target))

    def set_following(self, username: str, target: str, following: bool) -> AccountFollowStatus:
        """Follow/unfollow *target* using exactly one selected account."""
        target = validate_username(target)
        token = self._accounts.get_token(username)
        action = "follow" if following else "unfollow"
        if target.lower() == username.lower():
            raise ValueError("An account cannot follow or unfollow itself.")
        try:
            if following:
                gh_follows.follow_user(self._client, token, target)
            else:
                gh_follows.unfollow_user(self._client, token, target)
        except GitHubAPIError as exc:
            self._activity.record(username, action, target, status="error", message=str(exc))
            raise
        self._activity.record(username, action, target, status="success")
        log.info("%s %s as %s", action, target, username)
        return AccountFollowStatus(username, following)

    def follow(self, username: str, target: str) -> AccountFollowStatus:
        return self.set_following(username, target, True)

    def unfollow(self, username: str, target: str) -> AccountFollowStatus:
        return self.set_following(username, target, False)

    def set_following_many(
        self, usernames: list[str], target: str, following: bool
    ) -> list[AccountFollowStatus]:
        """Bulk variant: apply to each explicitly selected account, collecting errors."""
        target = validate_username(target)
        results: list[AccountFollowStatus] = []
        for username in usernames:
            if username.lower() == target.lower():
                results.append(
                    AccountFollowStatus(username, None, "An account cannot follow itself.")
                )
                continue
            try:
                results.append(self.set_following(username, target, following))
            except Exception as exc:  # keep the loop going for the remaining accounts
                results.append(AccountFollowStatus(username, None, str(exc)))
        # Token-less public profile check; stored so the next open still shows Spammy.
        for result in results:
            if result.following is None:
                continue
            try:
                public = gh_accounts.public_profile_available(self._client, result.account)
            except Exception:
                continue  # transient lookup failure leaves the stored label alone
            self._accounts.remember_profile(result.account, public)
            if not public:
                result.spammy = True
                result.message = "Public profile is hidden by GitHub (Spammy)."
        return results
