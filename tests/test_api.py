"""Tests of the GitHub API client."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.api import (
    API_URL,
    GitHubAuthError,
    GitHubClient,
    GitHubConnectionError,
    GitHubNotFoundError,
    GitHubRateLimitError,
)

REPO_URL = f"{API_URL}/repos/octo-org/example"


def _limit(remaining: int, reset: datetime | None = None) -> dict[str, str]:
    reset = reset or datetime.now(UTC) + timedelta(minutes=30)
    return {
        "X-RateLimit-Limit": "60",
        "X-RateLimit-Remaining": str(remaining),
        "X-RateLimit-Reset": str(int(reset.timestamp())),
        "X-RateLimit-Used": str(60 - remaining),
    }


@pytest.fixture
def make_client(hass: HomeAssistant) -> Callable[..., GitHubClient]:
    def _make(token: str | None = None) -> GitHubClient:
        return GitHubClient(async_get_clientsession(hass), token)

    return _make


async def test_etag_and_304(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    client = make_client("secret")
    aioclient_mock.get(
        REPO_URL,
        json={"full_name": "octo-org/example"},
        headers={"ETag": '"abc"', **_limit(59)},
    )
    assert (await client.get_repository("octo-org/example"))["full_name"] == "octo-org/example"
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["Authorization"] == "Bearer secret"
    assert "If-None-Match" not in headers
    assert client.rate_limit.remaining == 59

    aioclient_mock.clear_requests()
    aioclient_mock.get(REPO_URL, status=304, headers=_limit(59))
    assert (await client.get_repository("octo-org/example"))["full_name"] == "octo-org/example"
    _, _, _, headers = aioclient_mock.mock_calls[0]
    assert headers["If-None-Match"] == '"abc"'
    assert client.not_modified == 1
    assert client.requests == 2


@pytest.mark.parametrize(
    ("status", "headers", "error"),
    [
        (401, {}, GitHubAuthError),
        (404, {}, GitHubNotFoundError),
        (403, _limit(0), GitHubRateLimitError),
        (429, {"Retry-After": "60"}, GitHubRateLimitError),
        (403, _limit(10), GitHubConnectionError),
        (500, {}, GitHubConnectionError),
    ],
)
async def test_errors(
    aioclient_mock: AiohttpClientMocker,
    make_client: Callable[..., GitHubClient],
    status: int,
    headers: dict[str, str],
    error: type[Exception],
) -> None:
    client = make_client()
    aioclient_mock.get(REPO_URL, status=status, headers=headers)
    with pytest.raises(error):
        await client.get_repository("octo-org/example")


async def test_connection_error(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    client = make_client()
    aioclient_mock.get(REPO_URL, exc=aiohttp.ClientError("boom"))
    with pytest.raises(GitHubConnectionError):
        await client.get_repository("octo-org/example")
    aioclient_mock.clear_requests()
    aioclient_mock.get(REPO_URL, exc=TimeoutError())
    with pytest.raises(GitHubConnectionError):
        await client.get_repository("octo-org/example")


async def test_reserve_spaces_requests(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    """With few requests left, background calls wait; the user's calls still go."""
    client = make_client()
    aioclient_mock.get(REPO_URL, json={"full_name": "octo-org/example"}, headers=_limit(2))
    await client.get_repository("octo-org/example")
    with pytest.raises(GitHubRateLimitError) as err:
        await client.get_repository("octo-org/example")
    assert err.value.reset is not None
    assert aioclient_mock.call_count == 1
    await client.get_repository("octo-org/example", reserve=0)
    assert aioclient_mock.call_count == 2


async def test_limit_reset_in_the_past(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    client = make_client()
    past = datetime.now(UTC) - timedelta(minutes=1)
    aioclient_mock.get(REPO_URL, json={}, headers=_limit(0, past))
    await client.get_repository("octo-org/example")
    await client.get_repository("octo-org/example")
    assert aioclient_mock.call_count == 2


async def test_releases_skip_drafts(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    client = make_client()
    aioclient_mock.get(
        f"{REPO_URL}/releases?per_page=10",
        json=[{"tag_name": "v2", "draft": True}, {"tag_name": "v1", "draft": False}],
    )
    assert [r["tag_name"] for r in await client.get_releases("octo-org/example")] == ["v1"]


async def test_issue_and_pull(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    client = make_client()
    aioclient_mock.get(f"{REPO_URL}/issues/3", json={"number": 3})
    aioclient_mock.get(f"{REPO_URL}/pulls/3", json={"merged": True})
    assert (await client.get_issue("octo-org/example", 3))["number"] == 3
    assert (await client.get_pull("octo-org/example", 3))["merged"] is True


async def test_check_token(
    aioclient_mock: AiohttpClientMocker, make_client: Callable[..., GitHubClient]
) -> None:
    client = make_client("secret")
    assert client.has_token
    aioclient_mock.get(
        f"{API_URL}/rate_limit",
        json={"resources": {"core": {"limit": 5000, "remaining": 4999, "reset": 1, "used": 1}}},
    )
    await client.check_token()
    assert client.rate_limit.limit == 5000
    assert client.rate_limit.remaining == 4999
    assert not (make_client()).has_token
