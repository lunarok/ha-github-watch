"""Tests of the update entity of a release watch."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.const import DOMAIN
from custom_components.github_watch.update import is_newer

from .conftest import release, watch
from .const import REPO_URL

RELEASES_URL = f"{REPO_URL}/releases?per_page=20"
MakeEntry = Callable[..., Awaitable[MockConfigEntry]]


def _update_id(hass: HomeAssistant, entry: MockConfigEntry) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        "update", DOMAIN, f"{next(iter(entry.subentries))}_release_update"
    )


async def test_no_update_entity_without_installed_version(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))
    assert _update_id(hass, entry) is None


async def test_update_with_typed_version(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1"), release("v1.0")])
    entry = await make_entry(watch("release", name="Model", installed_version="1.0"))
    state = hass.states.get(_update_id(hass, entry))
    assert state.state == STATE_ON
    assert state.attributes["installed_version"] == "1.0"
    assert state.attributes["latest_version"] == "v1.1"
    assert state.attributes["title"] == "Model"
    assert state.attributes["release_url"].endswith("/releases/tag/v1.1")
    assert state.attributes["repository"] == "octo-org/example"


async def test_update_from_an_entity(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    hass.states.async_set("sensor.example_version", "v1.1")
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1")])
    entry = await make_entry(watch("release", installed_entity="sensor.example_version"))
    entity_id = _update_id(hass, entry)
    assert hass.states.get(entity_id).state == STATE_OFF

    hass.states.async_set("sensor.example_version", "1.0")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_ON

    hass.states.async_set("sensor.example_version", "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNKNOWN

    # An update entity: its installed version is read.
    hass.states.async_set("sensor.example_version", "on", {"installed_version": "1.1"})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_update_entity_missing(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1")])
    entry = await make_entry(watch("release", installed_entity="sensor.missing"))
    assert hass.states.get(_update_id(hass, entry)).attributes["installed_version"] is None


@pytest.mark.parametrize(
    ("latest", "installed", "newer"),
    [
        ("v1.1", "1.0", True),
        ("v1.0", "1.0", False),
        ("1.0", "v1.1", False),
        ("v0.18.4", "0.18.3", True),
        ("2026.1.0", "2025.12.4", True),
        ("v2.0.0-rc1", "1.9.9", True),
        ("nightly-b", "nightly-a", True),
    ],
)
def test_is_newer(latest: str, installed: str, newer: bool) -> None:
    assert is_newer(latest, installed) is newer
