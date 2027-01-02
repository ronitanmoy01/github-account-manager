"""Shared fixtures: fake keyring and an in-memory fake GitHub REST API."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest

from github_manager.app import AppContext
from github_manager.github.client import GitHubClient

API = "https://api.github.com"


class FakeKeyring:
    """In-memory stand-in for the OS credential store."""

    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password


class BrokenKeyring:
    def get_password(self, service: str, username: str) -> str | None:
        raise RuntimeError("no backend")

    def set_password(self, service: str, username: str, password: str) -> None:
        raise RuntimeError("no backend")


@dataclass
class Call:
    method: str
    path: str
    token: str | None
    headers: dict[str, str]
    body: Any = None


@dataclass
class FakeGitHub:
    """Stateful mock of the endpoints GAM uses. Keys are lowercase usernames."""

    api_tokens: dict[str, str] = field(default_factory=lambda: {"tok_alice_0000000000": "alice"})
    revoked: set[str] = field(default_factory=set)
    repo: dict[str, Any] = field(default_factory=dict)
    users: dict[str, dict[str, Any]] = field(default_factory=dict)
    starred: dict[str, set[str]] = field(default_factory=dict)
    followed: dict[str, set[str]] = field(default_factory=dict)
    hidden_profiles: set[str] = field(default_factory=set)  # lowercase; 404 on github.com
    calls: list[Call] = field(default_factory=list)
    fail_next: list[tuple[int, dict[str, str], dict[str, Any]]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.repo.setdefault(
            "octo/demo",
            {
                "name": "demo",
                "full_name": "octo/demo",
                "owner": {"login": "octo"},
                "description": "Demo repository",
                "html_url": "https://github.com/octo/demo",
                "stargazers_count": 42,
                "visibility": "public",
                "default_branch": "main",
                "language": "Python",
                "archived": False,
            },
        )
        self.users.setdefault(
            "target",
            {
                "login": "target",
                "avatar_url": "https://avatars.githubusercontent.com/u/2",
                "html_url": "https://github.com/target",
                "followers": 7,
                "following": 3,
                "name": "Target User",
                "bio": "I am the target.",
            },
        )

    # ----- test helpers ---------------------------------------------------
    def add_identity(self, username: str, token: str) -> None:
        self.api_tokens[token] = username
        self.starred.setdefault(username.lower(), set())
        self.followed.setdefault(username.lower(), set())

    def calls_for(self, method: str, prefix: str) -> list[Call]:
        return [c for c in self.calls if c.method == method and c.path.startswith(prefix)]

    # ----- request handling ----------------------------------------------
    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else None
        body = None
        if request.content:
            try:
                body = json.loads(request.content)
            except ValueError:
                body = request.content.decode("utf-8", "replace")
        self.calls.append(Call(request.method, path, token, dict(request.headers), body))

        if self.fail_next:
            status, headers, payload = self.fail_next.pop(0)
            return httpx.Response(status, json=payload, headers=headers, request=request)

        # Token-less public profile lookup: GitHubClient.public_get("https://github.com/<name>").
        if request.url.host == "github.com" and request.method == "GET":
            parts = [p for p in path.split("/") if p]
            name = parts[-1].lower() if parts else ""
            if request.headers.get("accept") != "text/html":
                return httpx.Response(406, text="Not Acceptable", request=request)
            if name in self.hidden_profiles:
                return httpx.Response(404, text="Not Found", request=request)
            return httpx.Response(200, text="<html>profile</html>", request=request)

        user = self.api_tokens.get(token or "")
        if token and (token in self.revoked or user is None):
            return httpx.Response(
                401,
                json={"message": "Bad credentials"},
                request=request,
                headers={"x-ratelimit-remaining": "4999"},
            )

        method = request.method
        parts = [p for p in path.split("/") if p]

        if method == "GET" and parts == ["user"]:
            if user is None:
                return httpx.Response(
                    401, json={"message": "Requires authentication"}, request=request
                )
            return httpx.Response(
                200,
                json={
                    "id": 1000 + sorted(set(self.api_tokens.values())).index(user),
                    "login": user,
                    "avatar_url": f"https://avatars.githubusercontent.com/{user}",
                    "html_url": f"https://github.com/{user}",
                },
                headers={
                    "x-oauth-scopes": "public_repo user:follow",
                    "x-ratelimit-remaining": "4999",
                },
                request=request,
            )

        if method == "GET" and len(parts) == 3 and parts[0] == "repos":
            key = f"{parts[1]}/{parts[2]}".lower()
            if key in self.repo:
                return httpx.Response(200, json=self.repo[key], request=request)
            return httpx.Response(404, json={"message": "Not Found"}, request=request)

        if len(parts) == 4 and parts[:2] == ["user", "starred"]:
            if user is None:
                return httpx.Response(
                    401, json={"message": "Requires authentication"}, request=request
                )
            key = f"{parts[2]}/{parts[3]}".lower()
            bucket = self.starred.setdefault(user.lower(), set())
            if method == "GET":
                return httpx.Response(204 if key in bucket else 404, request=request)
            if method == "PUT":
                bucket.add(key)
                self._bump_stars(key, 1)
                return httpx.Response(204, request=request)
            if method == "DELETE":
                if key in bucket:
                    bucket.discard(key)
                    self._bump_stars(key, -1)
                return httpx.Response(204, request=request)

        if method == "GET" and len(parts) == 2 and parts[0] == "users":
            key = parts[1].lower()
            if key in self.users:
                return httpx.Response(200, json=self.users[key], request=request)
            return httpx.Response(404, json={"message": "Not Found"}, request=request)

        if method == "GET" and len(parts) == 3 and parts[:2] == ["user", "following"]:
            if user is None:
                return httpx.Response(
                    401, json={"message": "Requires authentication"}, request=request
                )
            target = parts[2].lower()
            if target not in self.users:
                return httpx.Response(404, json={"message": "Not Found"}, request=request)
            bucket = self.followed.setdefault(user.lower(), set())
            return httpx.Response(204 if target in bucket else 404, request=request)

        if method in ("PUT", "DELETE") and len(parts) == 3 and parts[:2] == ["user", "following"]:
            if user is None:
                return httpx.Response(
                    401, json={"message": "Requires authentication"}, request=request
                )
            target = parts[2].lower()
            if target not in self.users:
                return httpx.Response(404, json={"message": "Not Found"}, request=request)
            bucket = self.followed.setdefault(user.lower(), set())
            if method == "PUT":
                bucket.add(target)
            else:
                bucket.discard(target)
            return httpx.Response(204, request=request)

        return httpx.Response(404, json={"message": f"Unhandled {method} {path}"}, request=request)

    def _bump_stars(self, key: str, delta: int) -> None:
        for rkey, repo in self.repo.items():
            if rkey.lower() == key:
                repo["stargazers_count"] = max(0, int(repo.get("stargazers_count", 0)) + delta)


@dataclass
class FakeOAuth:
    """Mock of github.com's OAuth App device-flow endpoints (``/login/...``).

    Public-client flow: requests carry client_id + device_code only, never a secret.
    """

    client_id: str = "test-client-id"
    user_code: str = "ABCD-1234"
    device_code: str = "device-code-1"
    interval: int = 1
    token_expires_in: int = 0  # > 0: token response carries refresh_token + expires_in
    expires_in: int = 900  # device-code lifetime
    access_token: str = "gho_oauthapptoken_0000000000"
    refresh_token: str = "ghr_oauthapprefresh_0000000"
    refresh_access_token: str = "gho_refreshed_000000000000"
    refreshed: list[dict[str, str]] = field(default_factory=list)
    device_flow_disabled: bool = False
    # Queued token-endpoint payloads; empty queue → success payload.
    script: list[dict[str, Any]] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)

    def calls_for(self, prefix: str) -> list[Call]:
        return [c for c in self.calls if c.path.startswith(prefix)]

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        form = dict(parse_qsl(request.content.decode()))
        self.calls.append(Call(request.method, path, None, dict(request.headers), form))
        if path == "/login/device/code":
            if form.get("client_id") != self.client_id:
                return httpx.Response(200, json={"error": "invalid_client"}, request=request)
            if self.device_flow_disabled:
                return httpx.Response(200, json={"error": "device_flow_disabled"}, request=request)
            return httpx.Response(
                200,
                json={
                    "device_code": self.device_code,
                    "user_code": self.user_code,
                    "verification_uri": "https://github.com/login/device",
                    "expires_in": self.expires_in,
                    "interval": self.interval,
                },
                request=request,
            )
        if path == "/login/oauth/access_token":
            if form.get("client_secret"):
                return httpx.Response(
                    200, json={"error": "incorrect_client_credentials"}, request=request
                )
            if form.get("grant_type") == "refresh_token":
                self.refreshed.append(form)
                return httpx.Response(
                    200,
                    json={
                        "access_token": self.refresh_access_token,
                        "token_type": "bearer",
                        "scope": "public_repo user:follow",
                        "refresh_token": "ghr_rotated_0000000000000000",
                        "expires_in": 28800,
                    },
                    request=request,
                )
            if self.script:
                return httpx.Response(200, json=self.script.pop(0), request=request)
            body: dict[str, Any] = {
                "access_token": self.access_token,
                "token_type": "bearer",
                "scope": "public_repo user:follow",
            }
            if self.token_expires_in > 0:
                body["refresh_token"] = self.refresh_token
                body["expires_in"] = self.token_expires_in
            return httpx.Response(200, json=body, request=request)
        return httpx.Response(404, json={"message": f"Unhandled {path}"}, request=request)


@pytest.fixture
def fake_oauth() -> FakeOAuth:
    return FakeOAuth()


@pytest.fixture
def keyring_backend() -> FakeKeyring:
    return FakeKeyring()


@pytest.fixture
def fake_github() -> FakeGitHub:
    gh = FakeGitHub()
    gh.add_identity("bob", "tok_bob_0000000000000")
    gh.add_identity("carol", "tok_carol_000000000000")
    return gh


@pytest.fixture
def make_ctx(tmp_path, keyring_backend, fake_github, fake_oauth):
    """Factory: build an AppContext wired to the fake API, OAuth and keyring."""

    def factory(handler=None, **kwargs) -> AppContext:
        transport = httpx.MockTransport(handler or fake_github.handler)
        client = GitHubClient(transport=transport, sleep=lambda _s: None)
        oauth_transport = kwargs.pop("oauth_transport", None) or httpx.MockTransport(
            fake_oauth.handler
        )
        context = AppContext(
            config_dir=tmp_path / "cfg",
            client=client,
            keyring_backend=keyring_backend,
            oauth_transport=oauth_transport,
            **kwargs,
        )
        context.save_settings(github_client_id=fake_oauth.client_id)
        return context

    return factory


@pytest.fixture
def ctx(make_ctx) -> AppContext:
    context = make_ctx()
    yield context
    context.close()


TOKENS = {
    "alice": "tok_alice_0000000000",
    "bob": "tok_bob_0000000000000",
    "carol": "tok_carol_000000000000",
}
