"""Tests of the first release that contains the fix of an issue."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.const import DOMAIN, EVENT_FIX_RELEASED
from custom_components.github_watch.fix import find_fixing_pull, notes_name_pull

from .conftest import issue, release, watch
from .const import ANONYMOUS_RATE_LIMIT, RATE_LIMIT_URL, REPO_URL, REPOSITORY

ISSUE_URL = f"{REPO_URL}/issues/7"
TIMELINE_URL = f"{ISSUE_URL}/timeline?per_page=100&page=1"
RELEASES_URL = f"{REPO_URL}/releases?per_page=20"
MakeEntry = Callable[..., Awaitable[MockConfigEntry]]


def _reference(number: int, merged_at: str | None, repository: str = REPOSITORY) -> dict:
    return {
        "event": "cross-referenced",
        "source": {
            "issue": {
                "number": number,
                "title": f"Pull request {number}",
                "html_url": f"https://github.com/{repository}/pull/{number}",
                "repository": {"full_name": repository},
                "pull_request": {"merged_at": merged_at},
            }
        },
    }


def _release(tag: str, published_at: str, body: str = "") -> dict[str, Any]:
    return {**release(tag, body), "published_at": published_at}


def test_find_fixing_pull() -> None:
    events = [
        {"event": "commented"},
        _reference(10, None),  # not merged
        _reference(11, "2026-12-01T00:00:00Z"),
        _reference(12, "2026-12-10T08:29:50Z"),
        _reference(13, "2026-12-10T08:29:55Z", "other-org/fork"),
    ]
    assert find_fixing_pull(events, REPOSITORY, "2026-12-10T08:30:00Z")["number"] == 12
    # Without a closing date: the latest merged.
    assert find_fixing_pull(events, REPOSITORY, None)["number"] == 12
    assert find_fixing_pull(events[:2], REPOSITORY, None) is None


def test_notes_name_pull() -> None:
    assert notes_name_pull("- Fix the detector (#12)", REPOSITORY, 12)
    assert notes_name_pull(f"https://github.com/{REPOSITORY}/pull/12", REPOSITORY, 12)
    assert not notes_name_pull("- Fix (#123)", REPOSITORY, 12)
    assert not notes_name_pull("other-org/fork#12 and &#12;", REPOSITORY, 12)
    assert not notes_name_pull(None, REPOSITORY, 12)


def _set(aioclient_mock: AiohttpClientMocker, **urls: Any) -> None:
    aioclient_mock.clear_requests()
    for url, kwargs in urls.values():
        aioclient_mock.get(url, **kwargs)
    aioclient_mock.get(RATE_LIMIT_URL, json=ANONYMOUS_RATE_LIMIT)


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await next(iter(entry.runtime_data.coordinators.values())).async_refresh()
    await hass.async_block_till_done()


async def test_fix_released_later(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    events = async_capture_events(hass, EVENT_FIX_RELEASED)
    aioclient_mock.get(ISSUE_URL, json=issue())
    entry = await make_entry(watch("issue"))
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{next(iter(entry.subentries))}_issue_state"
    )

    # Closed: the pull request is found, no release has it yet.
    _set(
        aioclient_mock,
        issue=(ISSUE_URL, {"json": issue("closed", "completed")}),
        timeline=(TIMELINE_URL, {"json": [_reference(12, "2026-12-10T08:29:50Z")]}),
        pull=(f"{REPO_URL}/pulls/12", {"json": {"merge_commit_sha": "abc123"}}),
        releases=(
            RELEASES_URL,
            {
                "json": [
                    _release("v1.1", "2026-12-11T00:00:00Z"),
                    _release("v1.0", "2026-12-01T00:00:00Z", "Mentions #12 too early"),
                ]
            },
        ),
        compare=(f"{REPO_URL}/compare/v1.1...abc123?per_page=1", {"json": {"status": "ahead"}}),
    )
    await _refresh(hass, entry)
    state = hass.states.get(entity_id)
    assert state.attributes["fixed_by"] == f"https://github.com/{REPOSITORY}/pull/12"
    assert state.attributes["fixed_in"] is None
    assert events == []
    assert len(notify_calls) == 1  # the closing only

    # A new release names the pull request in its notes; v1.1 is not compared again.
    _set(
        aioclient_mock,
        issue=(ISSUE_URL, {"json": issue("closed", "completed")}),
        releases=(
            RELEASES_URL,
            {
                "json": [
                    _release("v1.2", "2026-12-12T00:00:00Z", "- Fix the crash (#12)"),
                    _release("v1.1", "2026-12-11T00:00:00Z"),
                ]
            },
        ),
    )
    await _refresh(hass, entry)
    state = hass.states.get(entity_id)
    assert state.attributes["fixed_in"] == "v1.2"
    assert state.attributes["pending"] is True
    assert events[0].data["tag"] == "v1.2"
    assert events[0].data["pull"] == 12
    assert events[0].data["instruction"] == "Switch the image back to latest"
    assert notify_calls[1]["title"] == f"🚀 {REPOSITORY}#7: v1.2"
    assert "(#12) is in v1.2" in notify_calls[1]["message"]
    assert "👉 Switch the image back to latest" in notify_calls[1]["message"]

    # Found: no more lookup, no new notification.
    _set(aioclient_mock, issue=(ISSUE_URL, {"json": issue("closed", "completed")}))
    await _refresh(hass, entry)
    assert len(aioclient_mock.mock_calls) == 1
    assert len(notify_calls) == 2

    # Reopened: the fix is forgotten.
    _set(aioclient_mock, issue=(ISSUE_URL, {"json": issue()}))
    await _refresh(hass, entry)
    assert hass.states.get(entity_id).attributes["fixed_by"] is None


async def test_merged_pull_request_in_a_tag(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    """A merged pull request is its own fix; found at once, nothing is notified."""
    aioclient_mock.get(ISSUE_URL, json=issue("closed", pull=True))
    aioclient_mock.get(f"{REPO_URL}/pulls/7", json={"merge_commit_sha": "def456"})
    aioclient_mock.get(
        RELEASES_URL,
        json=[
            _release("v2.0", "2026-12-12T00:00:00Z"),
            _release("v2.0-rc1", "2026-12-11T00:00:00Z") | {"prerelease": True},
        ],
    )
    aioclient_mock.get(f"{REPO_URL}/compare/v2.0...def456?per_page=1", json={"status": "behind"})
    entry = await make_entry(watch("issue", is_pull=True))
    state = next(iter(entry.runtime_data.coordinators.values())).data
    assert state["fix"]["release"] == "v2.0"
    assert state["fix"]["number"] == 7
    assert notify_calls == []


async def test_no_pull_request_and_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    """Without a fixing pull request, or when GitHub fails, the watch still works."""
    aioclient_mock.get(ISSUE_URL, json=issue("closed", "completed"))
    aioclient_mock.get(TIMELINE_URL, json=[{"event": "closed"}])
    entry = await make_entry(watch("issue"))
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    assert coordinator.data["fix"] == {}

    _set(
        aioclient_mock,
        issue=(ISSUE_URL, {"json": issue("closed", "completed")}),
        timeline=(TIMELINE_URL, {"status": 500}),
    )
    await _refresh(hass, entry)
    assert coordinator.last_update_success
    assert coordinator.data["state"] == "closed_completed"
