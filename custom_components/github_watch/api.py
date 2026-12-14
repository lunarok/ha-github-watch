"""Small client of the GitHub REST API (v3) used by GitHub Watch.

- Conditional requests: each answer is kept with its ``ETag`` and the next
  request for the same URL sends ``If-None-Match``. A ``304 Not Modified``
  does not count in the rate limit and returns the kept answer.
- Rate limit: ``X-RateLimit-*`` headers are read after every answer. When
  only a few requests are left, the client stops calling GitHub until the
  limit resets and raises :class:`GitHubRateLimitError` instead.
- A token is optional: without one GitHub allows 60 requests per hour and
  per IP address, with one 5,000.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
import logging
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

API_URL = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "HomeAssistant-GitHubWatch"
TIMEOUT = aiohttp.ClientTimeout(total=30)
# Requests kept for the actions of the user (refresh, validation of a new watch).
RESERVE = 2
# At most this many answers are kept for conditional requests.
MAX_CACHE = 256


class GitHubError(Exception):
    """Any error of the GitHub API."""


class GitHubConnectionError(GitHubError):
    """GitHub could not be reached, or answered with a server error."""


class GitHubAuthError(GitHubError):
    """The token was refused."""


class GitHubNotFoundError(GitHubError):
    """The repository, issue or pull request does not exist (or is private)."""


class GitHubRateLimitError(GitHubError):
    """The rate limit is reached until ``reset``."""

    def __init__(self, reset: datetime | None) -> None:
        """Keep the time when requests are allowed again."""
        super().__init__(f"GitHub rate limit reached until {reset}")
        self.reset = reset


@dataclass(slots=True)
class RateLimit:
    """State of the rate limit, from the headers of the last answer."""

    limit: int | None = None
    remaining: int | None = None
    reset: datetime | None = None
    used: int | None = None

    def exhausted(self, now: datetime, reserve: int = 0) -> bool:
        """Tell whether no request should be sent before ``reset``."""
        return (
            self.remaining is not None
            and self.remaining <= reserve
            and self.reset is not None
            and self.reset > now
        )


@dataclass(slots=True)
class _Cached:
    etag: str
    data: Any


class GitHubClient:
    """Read-only client of the GitHub REST API."""

    def __init__(self, session: aiohttp.ClientSession, token: str | None = None) -> None:
        """Use the session of Home Assistant and an optional token."""
        self._session = session
        self._token = token or None
        self._cache: dict[str, _Cached] = {}
        self._lock = asyncio.Lock()
        self.rate_limit = RateLimit()
        self.requests = 0
        self.not_modified = 0

    @property
    def has_token(self) -> bool:
        """Tell whether a token is used."""
        return self._token is not None

    def _headers(self, etag: str | None) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": USER_AGENT,
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if etag:
            headers["If-None-Match"] = etag
        return headers

    def _read_rate_limit(self, headers: Any) -> None:
        def _int(name: str) -> int | None:
            value = headers.get(name)
            try:
                return int(value) if value is not None else None
            except ValueError:
                return None

        if (remaining := _int("X-RateLimit-Remaining")) is None:
            return
        reset = _int("X-RateLimit-Reset")
        self.rate_limit = RateLimit(
            limit=_int("X-RateLimit-Limit"),
            remaining=remaining,
            reset=datetime.fromtimestamp(reset, UTC) if reset is not None else None,
            used=_int("X-RateLimit-Used"),
        )

    async def request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        reserve: int = RESERVE,
        use_cache: bool = True,
    ) -> Any:
        """Send a GET request and return the decoded JSON answer.

        ``reserve`` is the number of requests to leave for the user: background
        updates keep a few, actions of the user (``reserve=0``) may use them.
        """
        if self.rate_limit.exhausted(datetime.now(UTC), reserve):
            raise GitHubRateLimitError(self.rate_limit.reset)
        url = f"{API_URL}{path}"
        key = url if not params else f"{url}?{sorted(params.items())}"
        cached = self._cache.get(key) if use_cache else None
        async with self._lock:
            try:
                async with self._session.get(
                    url,
                    params=params,
                    headers=self._headers(cached.etag if cached else None),
                    timeout=TIMEOUT,
                ) as response:
                    self.requests += 1
                    self._read_rate_limit(response.headers)
                    if response.status == 304 and cached is not None:
                        self.not_modified += 1
                        return cached.data
                    if response.status == 401:
                        raise GitHubAuthError("The GitHub token was refused")
                    if response.status == 404:
                        raise GitHubNotFoundError(path)
                    if response.status in (403, 429) and (
                        self.rate_limit.remaining == 0 or "retry-after" in response.headers
                    ):
                        raise GitHubRateLimitError(self.rate_limit.reset)
                    if response.status >= 400:
                        text = await response.text()
                        raise GitHubConnectionError(
                            f"GitHub answered {response.status} for {path}: {text[:200]}"
                        )
                    data = await response.json(content_type=None)
                    if use_cache and (etag := response.headers.get("ETag")):
                        if len(self._cache) >= MAX_CACHE:
                            self._cache.pop(next(iter(self._cache)))
                        self._cache[key] = _Cached(etag, data)
                    return data
            except (TimeoutError, aiohttp.ClientError) as err:
                raise GitHubConnectionError(f"Cannot reach GitHub: {err}") from err

    async def check_token(self) -> None:
        """Check the token (``/rate_limit`` does not count in the limit)."""
        data = await self.request("/rate_limit", reserve=0, use_cache=False)
        core = (data or {}).get("resources", {}).get("core", {})
        if "remaining" in core:
            self.rate_limit = RateLimit(
                limit=core.get("limit"),
                remaining=core.get("remaining"),
                reset=datetime.fromtimestamp(core["reset"], UTC) if "reset" in core else None,
                used=core.get("used"),
            )

    async def get_repository(self, repository: str, *, reserve: int = RESERVE) -> dict[str, Any]:
        """Return a repository (``owner/name``)."""
        return await self.request(f"/repos/{repository}", reserve=reserve)

    async def get_releases(
        self, repository: str, per_page: int = 10, *, reserve: int = RESERVE
    ) -> list[dict[str, Any]]:
        """Return the latest releases, newest first (drafts are not listed)."""
        data = await self.request(
            f"/repos/{repository}/releases", {"per_page": per_page}, reserve=reserve
        )
        return [release for release in data or [] if not release.get("draft")]

    async def get_issue(
        self, repository: str, number: int, *, reserve: int = RESERVE
    ) -> dict[str, Any]:
        """Return an issue or a pull request (both are issues for the API)."""
        return await self.request(f"/repos/{repository}/issues/{number}", reserve=reserve)

    async def get_pull(self, repository: str, number: int, *, reserve: int = RESERVE) -> dict:
        """Return a pull request (to know whether it was merged)."""
        return await self.request(f"/repos/{repository}/pulls/{number}", reserve=reserve)
