"""Tests of the follow-up of the watches: "to do", "Seen", and the websocket API."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.github_watch.const import DOMAIN

from .conftest import issue, release, watch
from .const import ANONYMOUS_RATE_LIMIT, RATE_LIMIT_URL, REPO_URL

RELEASES_URL = f"{REPO_URL}/releases?per_page=20"
ISSUE_URL = f"{REPO_URL}/issues/7"
YOLO = "Adds a YOLO model for the Coral TPU."

MakeEntry = Callable[..., Awaitable[MockConfigEntry]]


def _set(aioclient_mock: AiohttpClientMocker, releases: list, issue_data: dict) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(RELEASES_URL, json=releases)
    aioclient_mock.get(ISSUE_URL, json=issue_data)
    aioclient_mock.get(f"{ISSUE_URL}/timeline?per_page=100&page=1", json=[])
    aioclient_mock.get(RATE_LIMIT_URL, json=ANONYMOUS_RATE_LIMIT)


async def _setup(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry):
    """Three watches, then a new release with the keyword and a closed issue."""
    _set(aioclient_mock, [release("v1.0")], issue())
    entry = await make_entry(
        watch("release", name="Model"),
        watch("issue", name="Crash"),
        watch("keyword", name="YOLO"),
        notify_enabled=False,
    )
    _set(aioclient_mock, [release("v1.1", YOLO), release("v1.0")], issue("closed", "completed"))
    for coordinator in entry.runtime_data.coordinators.values():
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    return entry


def _entity(hass: HomeAssistant, entry: MockConfigEntry, index: int, domain: str, key: str):
    subentry_id = list(entry.subentries)[index]
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{subentry_id}_{key}")
    assert entity_id is not None
    return entity_id


async def test_pending_and_acknowledge_action(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    entry = await _setup(hass, aioclient_mock, make_entry)
    release_id = _entity(hass, entry, 0, "sensor", "latest_release")
    issue_id = _entity(hass, entry, 1, "sensor", "issue_state")
    keyword_id = _entity(hass, entry, 2, "binary_sensor", "keyword_found")
    for entity_id in (release_id, issue_id, keyword_id):
        attributes = hass.states.get(entity_id).attributes
        assert attributes["pending"] is True
        assert attributes["changed_at"] is not None

    # Any entity of the watch selects it.
    comments_id = _entity(hass, entry, 1, "sensor", "comments")
    await hass.services.async_call(DOMAIN, "acknowledge", {"entity_id": comments_id}, blocking=True)
    assert hass.states.get(issue_id).attributes["pending"] is False
    assert hass.states.get(release_id).attributes["pending"] is True
    state = entry.runtime_data.store.get(list(entry.subentries)[1])
    assert state["acknowledged_at"] is not None

    # Without an entity: every watch.
    await hass.services.async_call(DOMAIN, "acknowledge", {}, blocking=True)
    for entity_id in (release_id, keyword_id):
        assert hass.states.get(entity_id).attributes["pending"] is False
    # Acknowledging again changes nothing.
    await hass.services.async_call(DOMAIN, "acknowledge", {}, blocking=True)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "acknowledge", {"entity_id": "sensor.not_a_watch"}, blocking=True
        )


async def test_acknowledge_keeps_the_next_check(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    entry = await _setup(hass, aioclient_mock, make_entry)
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    unsub = coordinator._unsub_refresh
    assert unsub is not None
    assert coordinator.acknowledge() is True
    assert coordinator._unsub_refresh is unsub
    assert coordinator.acknowledge() is False


async def test_acknowledged_survives_a_restart(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    entry = await _setup(hass, aioclient_mock, make_entry)
    await hass.services.async_call(DOMAIN, "acknowledge", {}, blocking=True)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    for coordinator in entry.runtime_data.coordinators.values():
        assert coordinator.pending is False


async def test_websocket_watches_and_acknowledge(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    entry = await _setup(hass, aioclient_mock, make_entry)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/watches"})
    response = await client.receive_json()
    assert response["success"]
    watches: dict[str, dict[str, Any]] = {w["name"]: w for w in response["result"]["watches"]}
    assert watches["Model"]["type"] == "release"
    assert watches["Model"]["status"] == "new_release"
    assert watches["Model"]["tag"] == "v1.1"
    assert watches["Model"]["previous_tag"] == "v1.0"
    assert watches["Model"]["url"].endswith("/releases/tag/v1.1")
    assert watches["Model"]["instruction"] == "Compare before upgrading"
    assert watches["Model"]["entity_id"] == _entity(hass, entry, 0, "sensor", "latest_release")
    assert watches["Crash"]["type"] == "issue"
    assert watches["Crash"]["status"] == "closed_completed"
    assert watches["Crash"]["number"] == 7
    assert watches["Crash"]["title"] == "Detector crashes at startup"
    assert watches["YOLO"]["status"] == "keyword_found"
    assert watches["YOLO"]["match"]["text"] == "YOLO model for the Coral"
    assert watches["YOLO"]["instruction"] is None
    assert all(w["pending"] and w["available"] for w in watches.values())

    # Another entry ID: no watch.
    await client.send_json_auto_id({"type": f"{DOMAIN}/watches", "entry_id": "other"})
    assert (await client.receive_json())["result"] == {"watches": []}

    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/acknowledge", "watch_id": watches["Model"]["id"]}
    )
    response = await client.receive_json()
    assert response["result"] == {"acknowledged": True}
    await client.send_json_auto_id({"type": f"{DOMAIN}/watches", "entry_id": entry.entry_id})
    result = (await client.receive_json())["result"]["watches"]
    model = next(w for w in result if w["name"] == "Model")
    assert model["status"] == "release"
    assert model["pending"] is False
    assert model["acknowledged_at"] is not None

    await client.send_json_auto_id({"type": f"{DOMAIN}/acknowledge", "watch_id": "unknown"})
    response = await client.receive_json()
    assert not response["success"]
    assert response["error"]["code"] == "not_found"


async def test_websocket_subscribe(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    entry = await _setup(hass, aioclient_mock, make_entry)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    assert (await client.receive_json())["success"]
    first = await client.receive_json()
    assert len(first["event"]["watches"]) == 3

    # A "Seen" sends the list again.
    coordinator = next(iter(entry.runtime_data.coordinators.values()))
    coordinator.acknowledge()
    update = await client.receive_json()
    assert update["event"]["watches"][0]["pending"] is False

    # When the entry is unloaded, the list is sent again, empty.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    while True:
        message = await client.receive_json()
        if message["event"]["watches"] == []:
            break


async def test_summary_before_first_check(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    aioclient_mock.get(RELEASES_URL, status=500)
    aioclient_mock.get(f"{REPO_URL}/issues/9", json=issue(number=9, pull=False))
    await make_entry(
        watch("release"), watch("keyword"), watch("issue", number=9, is_pull=True, name="PR")
    )
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/watches"})
    watches = (await client.receive_json())["result"]["watches"]
    assert [w["status"] for w in watches] == [None, None, "open"]
    assert [w["available"] for w in watches] == [False, False, True]
    assert watches[0]["url"] == "https://github.com/octo-org/example/releases"
    assert watches[2]["type"] == "pull"
