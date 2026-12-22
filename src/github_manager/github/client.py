"""HTTPS transport for the GitHub REST API with rate-limit handling."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from github_manager.core.security import token_kind
from github_manager.version import __version__

API_BASE = "https://api.github.com"
API_VERSION = "2026-03-10"
USER_AGENT = f"GitHub-Account-Manager/{__version__}"


class GitHubAPIError(Exception):
    """An error returned by the GitHub API or the network."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.payload = dict(payload or {})
        self.documentation_url = str(self.payload.get("documentation_url", ""))

    def __str__(self) -> str:
        if self.status is not None:
            return f"HTTP {self.status}: {self.message}"
        return self.message


class NetworkError(GitHubAPIError):
    """The request could not be completed (DNS, TLS, timeout, connection)."""


class AuthError(GitHubAPIError):
    """401: token invalid, expired or revoked."""


class ForbiddenError(GitHubAPIError):
    """403: authenticated but not allowed (missing scope/permission)."""


class NotFoundError(GitHubAPIError):
    """404: the resource (or access to it) does not exist."""


class ValidationError(GitHubAPIError):
    """422: the request was well-formed but rejected by GitHub."""


class RateLimitError(GitHubAPIError):
    """GitHub rate limit (primary or secondary) was hit."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = 403,
        retry_after: float | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message, status=status, payload=payload)
        self.retry_after = retry_after


@dataclass
class APIResult:
    """Minimal description of a successful API response."""

    status_code: int
    reason: str
    body: Any = None
    remaining: int | None = None
    scopes: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


def _int_header(headers: Mapping[str, str], name: str) -> int | None:
    value = headers.get(name)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _float_header(headers: Mapping[str, str], name: str) -> float | None:
    value = headers.get(name)
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


class RateLimiter:
    """Tracks the primary rate-limit window from response headers."""

    def __init__(
        self,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        max_wait: float = 60.0,
    ) -> None:
        self._sleep = sleep
        self._clock = clock
        self.max_wait = max_wait
        self._lock = threading.Lock()
        self.remaining: int | None = None
        self.reset: float | None = None
        self.limit: int | None = None

    def update(self, headers: Mapping[str, str]) -> None:
        remaining = _int_header(headers, "x-ratelimit-remaining")
        reset = _int_header(headers, "x-ratelimit-reset")
        limit = _int_header(headers, "x-ratelimit-limit")
        with self._lock:
            if remaining is not None:
                self.remaining = remaining
            if reset is not None:
                self.reset = float(reset)
            if limit is not None:
                self.limit = limit

    def _wait_seconds(self) -> float:
        with self._lock:
            if self.remaining is None or self.remaining > 0 or self.reset is None:
                return 0.0
            return max(0.0, self.reset - self._clock())

    def wait_if_needed(self) -> None:
        wait = self._wait_seconds()
        if wait <= 0:
            return
        if wait > self.max_wait:
            raise RateLimitError(
                "GitHub API rate limit exceeded; try again later.",
                status=403,
                retry_after=wait,
            )
        self._sleep(wait)
        with self._lock:
            self.remaining = None  # window has reset; wait for next header


def _error_from_response(resp: httpx.Response) -> GitHubAPIError:
    status = resp.status_code
    try:
        payload = resp.json()
        if not isinstance(payload, dict):
            payload = {}
    except ValueError:
        payload = {}
    message = str(payload.get("message") or resp.reason_phrase or "Request failed")
    headers = resp.headers
    retry_after = _float_header(headers, "retry-after")
    remaining = _int_header(headers, "x-ratelimit-remaining")
    reset = _int_header(headers, "x-ratelimit-reset")
    if status == 429 or (
        status == 403 and (remaining == 0 or (retry_after is not None and remaining is None))
    ):
        if retry_after is None and reset is not None:
            retry_after = max(0.0, reset - time.time())
        if retry_after is None:
            retry_after = 60.0
        return RateLimitError(
            f"GitHub API rate limit exceeded. Retry in about {int(retry_after) + 1}s. ({message})",
            status=status,
            retry_after=retry_after,
            payload=payload,
        )
    if status == 401:
        return AuthError(
            "Token is invalid, expired or revoked. Log in again to reconnect this account.",
            status=status,
            payload=payload,
        )
    if status == 403:
        return ForbiddenError(
            f"Access forbidden — the token likely lacks the required scope. ({message})",
            status=status,
            payload=payload,
        )
    if status == 404:
        return NotFoundError(message, status=status, payload=payload)
    if status == 422:
        return ValidationError(message, status=status, payload=payload)
    return GitHubAPIError(message, status=status, payload=payload)


class GitHubClient:
    """Shared HTTP client; all API traffic goes through :meth:`request`."""

    def __init__(
        self,
        *,
        timeout: float = 15.0,
        transport: httpx.BaseTransport | None = None,
        base_url: str = API_BASE,
        limiter: RateLimiter | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.rate_limiter = limiter or RateLimiter(sleep=sleep)
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout, connect=min(timeout, 10.0)),
            transport=transport,
            follow_redirects=False,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": USER_AGENT,
            },
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> GitHubClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def request(
        self,
        method: str,
        path: str,
        token: str | None = None,
        *,
        allow_not_found: bool = False,
        _retry: bool = True,
    ) -> APIResult:
        self.rate_limiter.wait_if_needed()
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if method in ("PUT", "DELETE"):
            headers["Content-Length"] = "0"  # GitHub expects an explicit empty body
        try:
            resp = self._http.request(method, path, headers=headers)
        except httpx.TimeoutException as exc:
            raise NetworkError(
                f"Request timed out after {self._http.timeout.read}s: {method} {path}"
            ) from exc
        except httpx.HTTPError as exc:
            raise NetworkError(f"Network error calling GitHub: {exc}") from exc
        self.rate_limiter.update(resp.headers)
        scopes = resp.headers.get("x-oauth-scopes", "")
        if resp.status_code >= 400:
            error = _error_from_response(resp)
            if token and resp.status_code in (401, 403):
                # Safe diagnostics: token type only, never the value.
                error.message = f"{error.message} [token: {token_kind(token)}]"
            if allow_not_found and resp.status_code == 404:
                return APIResult(404, resp.reason_phrase, None, self.rate_limiter.remaining, scopes)
            if (
                isinstance(error, RateLimitError)
                and _retry
                and error.retry_after is not None
                and error.retry_after <= self.rate_limiter.max_wait
            ):
                self._sleep(error.retry_after)
                return self.request(
                    method, path, token, allow_not_found=allow_not_found, _retry=False
                )
            raise error
        body: Any = None
        if resp.status_code != 204 and resp.content:
            try:
                body = resp.json()
            except ValueError:
                body = resp.text
        return APIResult(
            resp.status_code, resp.reason_phrase, body, self.rate_limiter.remaining, scopes
        )
