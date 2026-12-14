"""Tests of the setup, the repairs, the actions and the diagnostics."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.github_watch.card import async_register_card
from custom_components.github_watch.const import DOMAIN

from .conftest import issue, release, watch
from .const import RATE_LIMIT, RATE_LIMIT_URL, REPO_URL

RELEASES_URL = f"{REPO_URL}/releases?per_page=20"
MakeEntry = Callable[..., Awaitable[MockConfigEntry]]


async def test_devices_and_unload(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    aioclient_mock.get(f"{REPO_URL}/issues/7", json=issue(pull=False))
    entry = await make_entry(watch("release", name="Detector"), watch("issue", is_pull=True))
    release_id, issue_id = list(entry.subentries)
    device = device_registry.async_get_device_by_identifier((DOMAIN, release_id), entry.entry_id)
    assert device.name == "Detector"
    assert device.manufacturer == "GitHub"
    assert device.configuration_url == "https://github.com/octo-org/example/releases"
    device = device_registry.async_get_device_by_identifier((DOMAIN, issue_id), entry.entry_id)
    assert device.model == "Pull request"
    assert device.configuration_url == "https://github.com/octo-org/example/pull/7"
    assert device_registry.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


async def test_budget_repair(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    issue_registry: ir.IssueRegistry,
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release", interval=0.25))
    assert not issue_registry.async_get_issue(DOMAIN, "rate_limit_too_low")
    watches = [watch("release", interval=0.25, repository=f"octo-org/r{i}") for i in range(13)]
    for index in range(13):
        aioclient_mock.get(
            f"https://api.github.com/repos/octo-org/r{index}/releases?per_page=20", json=[]
        )
    await hass.config_entries.async_remove(entry.entry_id)
    entry = await make_entry(*watches)
    issue = issue_registry.async_get_issue(DOMAIN, "rate_limit_too_low")
    assert issue is not None
    assert issue.translation_placeholders == {"requests": "52", "limit": "60"}

    # With a token, the limit is 5,000 per hour.
    aioclient_mock.get(RATE_LIMIT_URL, json=RATE_LIMIT)
    hass.config_entries.async_update_entry(entry, data={"token": "secret"})
    await hass.async_block_till_done()
    assert not issue_registry.async_get_issue(DOMAIN, "rate_limit_too_low")


async def test_refresh_action(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(watch("release"))
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{next(iter(entry.subentries))}_latest_release"
    )
    aioclient_mock.clear_requests()
    aioclient_mock.get(RELEASES_URL, json=[release("v1.1"), release("v1.0")])
    await hass.services.async_call(DOMAIN, "refresh", {"entity_id": entity_id}, blocking=True)
    assert hass.states.get(entity_id).state == "v1.1"

    aioclient_mock.clear_requests()
    aioclient_mock.get(RELEASES_URL, json=[release("v1.2")])
    await hass.services.async_call(DOMAIN, "refresh", {}, blocking=True)
    assert hass.states.get(entity_id).state == "v1.2"

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "refresh", {"entity_id": "sensor.not_a_watch"}, blocking=True
        )

    await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "refresh", {}, blocking=True)


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, json=RATE_LIMIT)
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    entry = await make_entry(
        watch("release"),
        token="secret-token",
        notify_entities=["notify.phone"],
    )
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    text = str(diagnostics)
    assert "secret-token" not in text
    assert "notify.phone" not in text
    assert diagnostics["client"]["token"] is True
    assert diagnostics["watches"][0]["state"]["tag"] == "v1.0"
    assert diagnostics["notifier"]["action"] is True


async def test_card_registered(hass: HomeAssistant) -> None:
    """The card is served at a URL with its hash and loaded as a module."""
    hass.config.components.add("frontend")
    http = SimpleNamespace(async_register_static_paths=AsyncMock())
    with (
        patch.object(hass, "http", http, create=True),
        patch("custom_components.github_watch.card.add_extra_js_url") as add_url,
    ):
        url = await async_register_card(hass)
    assert url is not None
    assert url.startswith("/github_watch_static/")
    assert url.endswith("/github-watch-card.js")
    add_url.assert_called_once_with(hass, url)
    config = http.async_register_static_paths.call_args.args[0][0]
    assert config.url_path == url
    assert config.path.endswith("frontend/github-watch-card.js")


async def test_card_without_frontend(hass: HomeAssistant) -> None:
    """Without a frontend, nothing is registered."""
    assert await async_register_card(hass) is None
