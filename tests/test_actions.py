"""Tests of the actions add_watch and get_release_notes."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.const import DOMAIN

from .conftest import issue, release, watch
from .const import REPO_URL, REPOSITORY

RELEASES_URL = f"{REPO_URL}/releases?per_page=20"
MakeEntry = Callable[..., Awaitable[MockConfigEntry]]


async def _add(hass: HomeAssistant, **data) -> dict:
    return await hass.services.async_call(
        DOMAIN, "add_watch", data, blocking=True, return_response=True
    )


async def test_add_watches(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(REPO_URL, json={"full_name": REPOSITORY})
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    aioclient_mock.get(f"{REPO_URL}/issues/7", json=issue())
    entry = await make_entry()

    result = await _add(
        hass,
        type="release",
        repository=f"https://github.com/{REPOSITORY}",
        name="Model",
        instruction="Compare first",
        interval=24,
    )
    await hass.async_block_till_done()
    assert result["title"] == "Model"
    subentry = entry.subentries[result["watch_id"]]
    assert subentry.subentry_type == "release"
    assert subentry.data["repository"] == REPOSITORY
    assert subentry.data["instruction"] == "Compare first"
    assert subentry.data["interval"] == 24.0
    assert subentry.data["notify"] is True
    assert subentry.data["include_prereleases"] is False

    result = await _add(hass, type="issue", issue=f"{REPOSITORY}#7")
    await hass.async_block_till_done()
    assert result["title"] == f"{REPOSITORY}#7"

    result = await _add(hass, type="keyword", repository=REPOSITORY, keywords="coral")
    await hass.async_block_till_done()
    assert entry.subentries[result["watch_id"]].data["keywords"] == ["coral"]
    # The new watches are checked and have their entities.
    assert len(entry.runtime_data.coordinators) == 3
    assert er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{result['watch_id']}_last_check"
    )

    with pytest.raises(ServiceValidationError) as err:
        await _add(hass, type="release", repository=REPOSITORY)
    assert err.value.translation_key == "add_watch_already_configured"


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"type": "release"}, "add_watch_missing"),
        ({"type": "issue", "repository": REPOSITORY}, "add_watch_missing"),
        ({"type": "release", "repository": "not a repository"}, "add_watch_invalid_repository"),
        ({"type": "issue", "issue": "octo-org/example"}, "add_watch_invalid_issue"),
        ({"type": "release", "repository": "octo-org/missing"}, "add_watch_not_found"),
        ({"type": "keyword", "repository": REPOSITORY}, "add_watch_no_keyword"),
        ({"type": "keyword", "repository": REPOSITORY, "regex": "("}, "add_watch_invalid_regex"),
    ],
)
async def test_add_watch_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    data: dict,
    key: str,
) -> None:
    aioclient_mock.get(f"{REPO_URL.rsplit('/', 1)[0]}/missing", status=404)
    entry = await make_entry()
    with pytest.raises(ServiceValidationError) as err:
        await _add(hass, **data)
    assert err.value.translation_key == key
    assert not entry.subentries
    assert not hass.config_entries.subentries.async_progress()


async def test_add_watch_github_down(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(REPO_URL, status=500)
    await make_entry()
    with pytest.raises(ServiceValidationError) as err:
        await _add(hass, type="release", repository=REPOSITORY)
    assert err.value.translation_key == "add_watch_cannot_connect"


async def test_add_watch_not_loaded(hass: HomeAssistant, make_entry: MakeEntry) -> None:
    entry = await make_entry()
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError) as err:
        await _add(hass, type="release", repository=REPOSITORY)
    assert err.value.translation_key == "not_loaded"


async def test_get_release_notes(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.get(RELEASES_URL, json=[release("v1.0")])
    aioclient_mock.get(f"{REPO_URL}/releases/latest", json=release("v1.0", "Notes of 1.0"))
    aioclient_mock.get(f"{REPO_URL}/releases/tags/v0.9", json=release("v0.9", "Older"))
    aioclient_mock.get(f"{REPO_URL}/releases/tags/v0.1", status=404)
    entry = await make_entry(watch("release"))
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{next(iter(entry.subentries))}_latest_release"
    )

    response = await hass.services.async_call(
        DOMAIN, "get_release_notes", {"entity_id": entity_id}, blocking=True, return_response=True
    )
    assert response == {
        "repository": REPOSITORY,
        "tag": "v1.0",
        "name": "Release v1.0",
        "url": f"https://github.com/{REPOSITORY}/releases/tag/v1.0",
        "published_at": "2026-12-01T10:00:00Z",
        "prerelease": False,
        "body": "Notes of 1.0",
    }
    response = await hass.services.async_call(
        DOMAIN,
        "get_release_notes",
        {"repository": f"https://github.com/{REPOSITORY}", "tag": "v0.9"},
        blocking=True,
        return_response=True,
    )
    assert response["body"] == "Older"

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            DOMAIN,
            "get_release_notes",
            {"repository": REPOSITORY, "tag": "v0.1"},
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == "release_not_found"
    for data, key in (
        ({}, "release_notes_no_repository"),
        ({"repository": "nope"}, "add_watch_invalid_repository"),
        ({"entity_id": "sensor.not_a_watch"}, "not_a_watch"),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(
                DOMAIN, "get_release_notes", data, blocking=True, return_response=True
            )
        assert err.value.translation_key == key


@pytest.mark.parametrize(
    ("kwargs", "key"),
    [
        ({"status": 500}, "cannot_connect"),
        ({"status": 401}, "invalid_auth"),
        (
            {"status": 403, "headers": {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1"}},
            "rate_limited",
        ),
    ],
)
async def test_get_release_notes_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    kwargs: dict,
    key: str,
) -> None:
    aioclient_mock.get(f"{REPO_URL}/releases/latest", **kwargs)
    await make_entry()
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            DOMAIN,
            "get_release_notes",
            {"repository": REPOSITORY},
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == key
