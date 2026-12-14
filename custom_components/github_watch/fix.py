"""First release that contains the fix of an issue or a pull request.

For a resolved issue, the pull request that fixed it is the merged pull
request of the same repository that refers to the issue in its timeline,
merged closest to the closing of the issue. A merged pull request is its own
fix.

A release contains the fix when its notes name the pull request (``#123`` or
its URL), or when GitHub says that its tag contains the merge commit. The
first one, oldest first, is kept; the search stops once it is found.
"""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any

from homeassistant.util import dt as dt_util

from .api import GitHubClient

# Pages of the timeline read to find the pull request (100 events each).
TIMELINE_PAGES = 3


def find_fixing_pull(
    events: list[dict[str, Any]], repository: str, closed_at: str | None
) -> dict[str, Any] | None:
    """Return the merged pull request of the repository that fixed the issue."""
    closed = dt_util.parse_datetime(closed_at or "")
    candidates: list[tuple[datetime, dict[str, Any]]] = []
    for event in events:
        if event.get("event") != "cross-referenced":
            continue
        source = (event.get("source") or {}).get("issue") or {}
        pull = source.get("pull_request") or {}
        merged = dt_util.parse_datetime(pull.get("merged_at") or "")
        if merged is None:
            continue
        source_repo = (source.get("repository") or {}).get("full_name")
        if source_repo and source_repo.lower() != repository.lower():
            continue
        candidates.append(
            (
                merged,
                {
                    "number": source.get("number"),
                    "url": source.get("html_url"),
                    "title": source.get("title"),
                    "merged_at": pull.get("merged_at"),
                },
            )
        )
    if not candidates:
        return None
    if closed is not None:
        # The pull request merged closest to the closing (GitHub closes the
        # issue a few seconds after the merge).
        candidates.sort(key=lambda item: abs((item[0] - closed).total_seconds()))
    else:
        candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def notes_name_pull(body: str | None, repository: str, number: int) -> bool:
    """Tell whether release notes name a pull request (``#123`` or its URL)."""
    if not body:
        return False
    url = re.escape(f"github.com/{repository}/pull/{number}")
    pattern = rf"(?<![\w/&])#{number}(?!\d)|{url}(?!\d)"
    return re.search(pattern, body, re.IGNORECASE) is not None


async def async_timeline(client: GitHubClient, repository: str, number: int) -> list[dict]:
    """Return the events of the timeline of an issue (a few pages at most)."""
    events: list[dict[str, Any]] = []
    for page in range(1, TIMELINE_PAGES + 1):
        data = await client.request(
            f"/repos/{repository}/issues/{number}/timeline", {"per_page": 100, "page": page}
        )
        events.extend(data or [])
        if not data or len(data) < 100:
            break
    return events


async def async_contains(client: GitHubClient, repository: str, tag: str, sha: str) -> bool:
    """Tell whether the tag of a release contains a commit."""
    data = await client.request(f"/repos/{repository}/compare/{tag}...{sha}", {"per_page": 1})
    return (data or {}).get("status") in ("behind", "identical")
