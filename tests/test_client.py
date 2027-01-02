"""GitHubClient transport behaviour: headers, errors, rate limits, retries."""

from __future__ import annotations

import threading
import time

import httpx
import pytest

from github_manager.github.client import (
    API_VERSION,
    AuthError,
    ForbiddenError,
    GitHubClient,
    NetworkError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)


def client_for(handler, **kwargs) -> GitHubClient:
    return GitHubClient(
        transport=httpx.MockTransport(handler),
        sleep=kwargs.pop("sleep", lambda _s: None),
        rng=kwargs.pop("rng", lambda lo, hi: 0.0),  # pauses are zero unless a test asks
        **kwargs,
    )


def test_headers_and_api_version_sent():
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, json={"ok": True})

    client_for(handler).request("GET", "/user", "tok")
    assert seen["x-github-api-version"] == API_VERSION
    assert seen["accept"] == "application/vnd.github+json"
    assert seen["authorization"] == "Bearer tok"
    assert "github-account-manager" in seen["user-agent"].lower()


def test_204_returns_empty_body_and_not_found_opt_in():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(204)
        return httpx.Response(404, json={"message": "Not Found"})

    client = client_for(handler)
    assert client.request("GET", "/user/starred", "t").status_code == 204
    result = client.request("GET", "/user/starred", "t", allow_not_found=True)
    assert result.status_code == 404 and result.body is None


@pytest.mark.parametrize(
    "status,payload,expected",
    [
        (401, {"message": "Bad credentials"}, AuthError),
        (403, {"message": "Resource not accessible"}, ForbiddenError),
        (404, {"message": "Not Found"}, NotFoundError),
        (422, {"message": "Validation Failed"}, ValidationError),
    ],
)
def test_http_errors_map_to_typed_exceptions(status, payload, expected):
    client = client_for(lambda r: httpx.Response(status, json=payload))
    with pytest.raises(expected) as excinfo:
        client.request("GET", "/anything", "t")
    assert excinfo.value.status == status


def test_oauth_app_403_reports_forbidden_and_names_token_type():
    client = client_for(
        lambda r: httpx.Response(403, json={"message": "Resource not accessible by integration"})
    )
    with pytest.raises(ForbiddenError) as excinfo:
        client.request("PUT", "/user/starred/octo/demo", "gho_app_token_00000000000")
    message = str(excinfo.value)
    assert "Access forbidden" in message and "OAuth App token" in message
    assert "gho_app_token_00000000000" not in message


def test_put_and_delete_send_content_length_zero_and_api_version():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(204)

    client = client_for(handler)
    client.request("PUT", "/user/starred/octo/demo", "gho_user")
    client.request("DELETE", "/user/starred/octo/demo", "gho_user")
    for request in seen:
        assert request.headers["content-length"] == "0"
        assert request.headers["accept"] == "application/vnd.github+json"
        assert request.headers["x-github-api-version"] == "2026-03-10"
        assert request.headers["authorization"] == "Bearer gho_user"


def test_403_diagnostics_name_token_type_never_the_value():
    token = "gho_secret_value_1234567890"
    client = client_for(
        lambda r: httpx.Response(403, json={"message": "Resource not accessible by integration"})
    )
    with pytest.raises(ForbiddenError) as excinfo:
        client.request("PUT", "/user/starred/octo/demo", token)
    assert "[token: OAuth App token]" in str(excinfo.value)
    assert token not in str(excinfo.value)

    client = client_for(lambda r: httpx.Response(401, json={"message": "Bad credentials"}))
    with pytest.raises(AuthError) as excinfo:
        client.request("GET", "/user", token)
    assert "OAuth App token" in str(excinfo.value) and token not in str(excinfo.value)


def test_rate_limit_with_retry_after_is_retried_once():
    calls = {"n": 0}
    sleeps: list[float] = []

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                403,
                json={"message": "API rate limit exceeded"},
                headers={"retry-after": "3", "x-ratelimit-remaining": "0"},
            )
        return httpx.Response(200, json={"ok": True})

    client = client_for(handler, sleep=sleeps.append)
    result = client.request("GET", "/user", "t")
    assert result.status_code == 200 and calls["n"] == 2
    assert sleeps == [0.0, 3.0, 0.0]  # pause, retry-after wait, pause before the retry


def test_rate_limit_too_long_raises_without_sleeping():
    sleeps: list[float] = []
    client = client_for(
        lambda r: httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"retry-after": "999"},
        ),
        sleep=sleeps.append,
    )
    with pytest.raises(RateLimitError) as excinfo:
        client.request("GET", "/user", "t")
    assert excinfo.value.retry_after == 999 and sleeps == [0.0]


def test_secondary_rate_limit_429():
    client = client_for(
        lambda r: httpx.Response(429, json={"message": "slow down"}, headers={"retry-after": "1"})
    )
    with pytest.raises(RateLimitError):
        client.request("GET", "/user", "t")


def test_network_timeout_becomes_network_error():
    def handler(request):
        raise httpx.ConnectTimeout("timed out")

    with pytest.raises(NetworkError):
        client_for(handler).request("GET", "/user", "t")


def test_tls_verification_is_never_disabled():
    client = GitHubClient()
    try:
        # httpx stores the SSL context; a disabled verify would be False/None.
        assert client._http._transport._pool._ssl_context is not None
    finally:
        client.close()


# ----- token-less public lookups ------------------------------------------
def test_public_get_sends_html_accept_no_token_and_pauses():
    seen = {}
    sleeps: list[float] = []

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, text="<html>")

    client = client_for(handler, sleep=sleeps.append, rng=lambda lo, hi: hi)
    assert client.public_get("https://github.com/alice") == 200
    assert seen["accept"] == "text/html"
    assert "authorization" not in seen
    assert sleeps == [1.4]  # PUBLIC_DELAY upper bound from the injected rng


def test_public_get_404_raises_not_found():
    client = client_for(lambda r: httpx.Response(404, text="Not Found"))
    with pytest.raises(NotFoundError):
        client.public_get("https://github.com/hidden")


def test_every_request_waits_a_random_pause_token_or_not():
    sleeps: list[float] = []
    client = client_for(
        lambda r: httpx.Response(200, json={}),
        sleep=sleeps.append,
        rng=lambda lo, hi: lo,
    )
    client.request("GET", "/users/target", None)  # token-less
    client.request("GET", "/user", "tok")
    assert sleeps == [0.4, 0.4]


def test_parallel_requests_never_pause_at_the_same_time():
    active = 0
    peak = 0
    guard = threading.Lock()

    def slow_sleep(_seconds):
        nonlocal active, peak
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.02)
        with guard:
            active -= 1

    client = client_for(lambda r: httpx.Response(200, json={}), sleep=slow_sleep)
    threads = [
        threading.Thread(target=lambda: client.request("GET", "/user", "tok")) for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak == 1  # the pause lock queues parallel status/validate workers


def test_mutating_requests_pause_at_least_one_second():
    sleeps: list[float] = []
    client = client_for(
        lambda r: httpx.Response(204),
        sleep=sleeps.append,
        rng=lambda lo, hi: lo,
    )
    client.request("GET", "/user/starred/octo/demo", "tok")
    client.request("PUT", "/user/starred/octo/demo", "tok")
    client.request("DELETE", "/user/starred/octo/demo", "tok")
    assert sleeps == [0.4, 1.0, 1.0]


def test_transient_5xx_is_retried_once():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(502, json={"message": "Bad Gateway"})
        return httpx.Response(200, json={"ok": True})

    client = client_for(handler)
    assert client.request("GET", "/user", "tok").status_code == 200
    assert calls["n"] == 2
