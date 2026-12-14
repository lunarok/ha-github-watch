"""Tests of the watches: states, events and notifications."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.const import (
    DOMAIN,
    EVENT_ISSUE_CLOSED,
    EVENT_ISSUE_REOPENED,
    EVENT_KEYWORD_FOUND,
    EVENT_NEW_RELEASE,
)

from .conftest import issue, release, watch
from .const import ANONYMOUS_RATE_LIMIT, RATE_LIMIT, RATE_LIMIT_URL, REPO_URL

RELEASES_URL = f"{REPO_URL}/releases?per_page=20"
ISSUE_URL = f"{REPO_URL}/issues/7"

MakeEntry = Callable[..., Awaitable[MockConfigEntry]]


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, key: str, index: int = 0) -> str:
    subentry_id = list(entry.subentries)[index]
    entity_id = er.async_get(hass).async_get_entity_id(
        "binary_sensor" if key == "keyword_found" else "sensor", DOMAIN, f"{subentry_id}_{key}"
    )
    assert entity_id is not None
    return entity_id


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry, index: int = 0) -> None:
    coordinator = entry.runtime_data.coordinators[list(entry.subentries)[index]]
    await coordinator.async_refresh()
    await hass.async_block_till_done()


def _set(aioclient_mock: AiohttpClientMocker, url: str, **kwargs: Any) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, **kwargs)
    # Read by the setup when the entry is reloaded.
    aioclient_mock.get(RATE_LIMIT_URL, json=ANONYMOUS_RATE_LIMIT)


# ---------------------------------------------------------------------------
# Release
# ---------------------------------------------------------------------------


async def test_release_first_check_and_new_release(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    events = async_capture_events(hass, EVENT_NEW_RELEASE)
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1", prerelease=True), release("v1.0")])
    entry = await make_entry(watch("release"))
    entity_id = _entity_id(hass, entry, "latest_release")
    state = hass.states.get(entity_id)
    assert state.state == "v1.0"
    assert state.attributes["release_name"] == "Release v1.0"
    assert state.attributes["instruction"] == "Compare before upgrading"
    assert state.attributes["previous_version"] is None
    # The first check only records the state.
    assert events == []
    assert notify_calls == []

    # Same releases: nothing happens.
    await _refresh(hass, entry)
    assert events == []

    # Two releases came out between two checks.
    _set(aioclient_mock, RELEASES_URL, json=[release("v1.2"), release("v1.1"), release("v1.0")])
    await _refresh(hass, entry)
    state = hass.states.get(entity_id)
    assert state.state == "v1.2"
    assert state.attributes["previous_version"] == "v1.0"
    assert len(events) == 1
    assert events[0].data["tag"] == "v1.2"
    assert events[0].data["previous_tag"] == "v1.0"
    assert events[0].data["new_tags"] == ["v1.2", "v1.1"]
    assert events[0].data["instruction"] == "Compare before upgrading"
    assert len(notify_calls) == 1
    assert "v1.2, v1.1" in notify_calls[0]["message"]
    assert "👉 Compare before upgrading" in notify_calls[0]["message"]
    assert notify_calls[0]["url"].endswith("/releases/tag/v1.2")


async def test_release_prereleases_and_french(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    hass.config.language = "fr"
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release", include_prereleases=True, instruction=""))
    _set(aioclient_mock, RELEASES_URL, json=[release("v2.0-rc1", prerelease=True), release("v1.0")])
    await _refresh(hass, entry)
    state = hass.states.get(_entity_id(hass, entry, "latest_release"))
    assert state.state == "v2.0-rc1"
    assert state.attributes["prerelease"] is True
    assert notify_calls[0]["message"] == ("Nouvelle version de octo-org/example : v1.0 → v2.0-rc1.")


async def test_release_no_renotify_after_restart(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))
    _set(aioclient_mock, RELEASES_URL, json=[release("v1.1"), release("v1.0")])
    await _refresh(hass, entry)
    assert len(notify_calls) == 1

    # Restart: the stored state is recent, GitHub is not even called.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    aioclient_mock.clear_requests()
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == "v1.1"
    assert aioclient_mock.call_count == 0
    # The next check finds the same release: no new notification.
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1"), release("v1.0")])
    await _refresh(hass, entry)
    assert len(notify_calls) == 1


async def test_next_check_keeps_its_rhythm_after_restart(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))

    # Restart 11 hours after the check: the stored state is used...
    freezer.tick(timedelta(hours=11))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    aioclient_mock.clear_requests()
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1"), release("v1.0")])

    # ...and the next check is still due 12 hours after the last one, not 12
    # hours after the restart.
    freezer.tick(timedelta(minutes=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 1
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == "v1.1"


async def test_release_unknown_last_tag(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    """The last tag is no longer listed (deleted or too old): only the latest is new."""
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release", notify=False))
    events = async_capture_events(hass, EVENT_NEW_RELEASE)
    _set(aioclient_mock, RELEASES_URL, json=[release("v3.0"), release("v2.0")])
    await _refresh(hass, entry)
    assert events[0].data["new_tags"] == ["v3.0"]
    # Notification turned off for this watch.
    assert notify_calls == []


async def test_release_without_release(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[])
    entry = await make_entry(watch("release"))
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == "unknown"


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


async def test_not_found_creates_a_repair(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    issue_registry: ir.IssueRegistry,
) -> None:
    aioclient_mock.get(RELEASES_URL, status=404)
    entry = await make_entry(watch("release"))
    subentry_id = next(iter(entry.subentries))
    assert issue_registry.async_get_issue(DOMAIN, f"watch_not_found_{subentry_id}")
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == STATE_UNAVAILABLE

    _set(aioclient_mock, RELEASES_URL, json=[release("v1.0")])
    await _refresh(hass, entry)
    assert not issue_registry.async_get_issue(DOMAIN, f"watch_not_found_{subentry_id}")
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == "v1.0"


async def test_connection_error_then_rate_limit(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))
    entity_id = _entity_id(hass, entry, "latest_release")

    _set(aioclient_mock, RELEASES_URL, status=500)
    await _refresh(hass, entry)
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    # Rate limit: the last state is kept, the check is only delayed.
    _set(
        aioclient_mock,
        RELEASES_URL,
        status=403,
        headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "4102444800"},
    )
    await _refresh(hass, entry)
    assert hass.states.get(entity_id).state == "v1.0"
    remaining = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_rate_limit_remaining"
    )
    async_fire_time_changed(hass, dt_util.utcnow() + dt_util.dt.timedelta(minutes=2))
    await hass.async_block_till_done()
    assert hass.states.get(remaining).state == "0"


async def test_rate_limit_known_after_restart(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))
    remaining = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_rate_limit_remaining"
    )

    # Restart: the watch is restored without a request, the rate limit is
    # still read (``/rate_limit`` does not count in it).
    _set(aioclient_mock, RELEASES_URL, json=[release("v1.0")])
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [RATE_LIMIT_URL]
    state = hass.states.get(remaining)
    assert state.state == "52"
    assert state.attributes["limit"] == 60


async def test_rate_limit_unreadable_at_start(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, status=502)
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))
    # Without a token, GitHub being down for /rate_limit does not block the setup.
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == "v1.0"


async def test_rate_limit_before_first_check(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(
        RELEASES_URL,
        status=403,
        headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "4102444800"},
    )
    entry = await make_entry(watch("release"))
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(_entity_id(hass, entry, "latest_release")).state == STATE_UNAVAILABLE


async def test_auth_error_starts_reauth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, json=RATE_LIMIT)
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"), token="secret")
    aioclient_mock.clear_requests()
    aioclient_mock.get(RELEASES_URL, status=401)
    await _refresh(hass, entry)
    flows = hass.config_entries.flow.async_progress()
    assert any(flow["context"]["source"] == "reauth" for flow in flows)


async def test_setup_with_bad_token(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, status=401)
    entry = await make_entry(token="bad", setup=False)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_setup_github_down(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, status=502)
    entry = await make_entry(token="secret", setup=False)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


# ---------------------------------------------------------------------------
# Issue or pull request
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("closed", "state", "icon", "instruction"),
    [
        (issue("closed", "completed"), "closed_completed", "🎉", "Switch the image back"),
        (issue("closed", "not_planned"), "closed_not_planned", "📌", "Read the last comments"),
    ],
)
async def test_issue_closed(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
    closed: dict[str, Any],
    state: str,
    icon: str,
    instruction: str,
) -> None:
    closed_events = async_capture_events(hass, EVENT_ISSUE_CLOSED)
    reopened_events = async_capture_events(hass, EVENT_ISSUE_REOPENED)
    aioclient_mock.get(ISSUE_URL, json=issue())
    entry = await make_entry(watch("issue"))
    entity_id = _entity_id(hass, entry, "issue_state")
    assert hass.states.get(entity_id).state == "open"
    assert hass.states.get(_entity_id(hass, entry, "comments")).state == "3"

    _set(aioclient_mock, ISSUE_URL, json=closed)
    aioclient_mock.get(f"{ISSUE_URL}/timeline?per_page=100&page=1", json=[])
    await _refresh(hass, entry)
    current = hass.states.get(entity_id)
    assert current.state == state
    assert current.attributes["closed_at"] == "2026-12-10T08:30:00Z"
    assert current.attributes["labels"] == ["bug"]
    assert closed_events[0].data["state"] == state
    assert closed_events[0].data["previous_state"] == "open"
    assert notify_calls[0]["title"].startswith(icon)
    assert instruction in notify_calls[0]["message"]

    _set(aioclient_mock, ISSUE_URL, json=issue())
    await _refresh(hass, entry)
    assert hass.states.get(entity_id).state == "open"
    assert len(reopened_events) == 1
    assert len(notify_calls) == 2


async def test_pull_request_merged(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    aioclient_mock.get(ISSUE_URL, json=issue(pull=False))
    entry = await make_entry(watch("issue", is_pull=True))
    _set(aioclient_mock, ISSUE_URL, json=issue("closed", pull=True))
    aioclient_mock.get(f"{REPO_URL}/pulls/7", json={"merge_commit_sha": "abc"})
    aioclient_mock.get(RELEASES_URL, json=[])
    await _refresh(hass, entry)
    assert hass.states.get(_entity_id(hass, entry, "issue_state")).state == "merged"
    assert notify_calls[0]["message"].startswith("Pull request octo-org/example#7 was merged")


async def test_pull_request_closed_without_merge(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(ISSUE_URL, json=issue(pull=False))
    entry = await make_entry(watch("issue", is_pull=True))
    closed = issue("closed", pull=False)
    del closed["pull_request"]["merged_at"]
    _set(aioclient_mock, ISSUE_URL, json=closed)
    aioclient_mock.get(f"{REPO_URL}/pulls/7", json={"merged": False})
    await _refresh(hass, entry)
    assert hass.states.get(_entity_id(hass, entry, "issue_state")).state == "closed_not_planned"


# ---------------------------------------------------------------------------
# Keyword
# ---------------------------------------------------------------------------


async def test_keyword_in_missed_releases(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    events = async_capture_events(hass, EVENT_KEYWORD_FOUND)
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0", "Initial release")])
    entry = await make_entry(watch("keyword"))
    entity_id = _entity_id(hass, entry, "keyword_found")
    assert hass.states.get(entity_id).state == STATE_OFF

    # The keyword is in v1.1, missed because v1.2 came out before the check.
    _set(
        aioclient_mock,
        RELEASES_URL,
        json=[
            release("v1.2", "- Fix the web interface"),
            release("v1.1", "- New YOLOv9 model for the Coral TPU"),
            release("v1.0", "Initial release"),
        ],
    )
    await _refresh(hass, entry)
    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["version"] == "v1.1"
    assert state.attributes["found_in"] == ["v1.1"]
    assert "YOLOv9 model for the Coral" in state.attributes["excerpt"]
    assert state.attributes["latest_release"] == "v1.2"
    assert events[0].data["matches"][0]["tag"] == "v1.1"
    assert notify_calls[0]["title"] == "🔎 octo-org/example: yolo: v1.1"

    # A new release without the keyword: off, no notification.
    _set(
        aioclient_mock,
        RELEASES_URL,
        json=[release("v1.3", "- Docs"), release("v1.2", "- Fix the web interface")],
    )
    await _refresh(hass, entry)
    assert hass.states.get(entity_id).state == STATE_OFF
    assert len(notify_calls) == 1


async def test_keyword_in_latest_release_at_first_check(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0", "coral and yolo")])
    entry = await make_entry(watch("keyword", regex="", keywords=["coral"]))
    assert hass.states.get(_entity_id(hass, entry, "keyword_found")).state == STATE_ON
    assert notify_calls == []


# ---------------------------------------------------------------------------
# Notification
# ---------------------------------------------------------------------------


async def test_notify_entities_and_disabled(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    sent: list[dict[str, Any]] = []

    async def _send(call: Any) -> None:
        sent.append(dict(call.data))

    hass.services.async_register("notify", "send_message", _send)
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"), notify_action=[], notify_entities=["notify.phone"])
    _set(aioclient_mock, RELEASES_URL, json=[release("v1.1"), release("v1.0")])
    await _refresh(hass, entry)
    assert sent[0]["entity_id"] == ["notify.phone"]
    assert sent[0]["message"].endswith("/releases/tag/v1.1")
    assert entry.runtime_data.notifier.sent == 1

    # Notifications turned off for the entry.
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "notify_enabled": False}
    )
    await hass.async_block_till_done()
    _set(aioclient_mock, RELEASES_URL, json=[release("v1.2"), release("v1.1")])
    await _refresh(hass, entry)
    assert len(sent) == 1


async def test_notification_errors_are_kept(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(
        watch("release"), notify_action=[{"action": "test.missing", "data": {}}]
    )
    _set(aioclient_mock, RELEASES_URL, json=[release("v1.1"), release("v1.0")])
    await _refresh(hass, entry)
    notifier = entry.runtime_data.notifier
    assert notifier.errors == 1
    assert notifier.last_error


async def test_invalid_notification_action(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"), notify_action=[{"not": "an action"}])
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.notifier.script is None
    assert entry.runtime_data.notifier.last_error
