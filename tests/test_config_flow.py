"""Tests of the config flow and of the watches (subentries)."""

from __future__ import annotations

from typing import Any

from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.const import (
    CONF_NOTIFY_ACTION,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_ENTITIES,
    CONF_TOKEN,
    DOMAIN,
)

from .conftest import NOTIFY_ACTION
from .const import RATE_LIMIT, RATE_LIMIT_URL, REPO_URL


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="GitHub Watch",
        data={CONF_TOKEN: None},
        options={CONF_NOTIFY_ENABLED: True, CONF_NOTIFY_ACTION: [], CONF_NOTIFY_ENTITIES: []},
    )
    entry.add_to_hass(hass)
    return entry


async def test_create_entry_without_token(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"]["token_url"].endswith(
        "/docs/en/README.md#github-rate-limit-and-token"
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NOTIFY_ENABLED: True, CONF_NOTIFY_ACTION: NOTIFY_ACTION}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "GitHub Watch"
    assert result["data"] == {CONF_TOKEN: None}
    assert result["options"] == {
        CONF_NOTIFY_ENABLED: True,
        CONF_NOTIFY_ACTION: NOTIFY_ACTION,
        CONF_NOTIFY_ENTITIES: [],
    }


async def test_create_entry_with_token(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, status=401)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "bad", CONF_NOTIFY_ENABLED: False}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_TOKEN: "invalid_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(RATE_LIMIT_URL, json=RATE_LIMIT)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: " good ", CONF_NOTIFY_ENABLED: False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_TOKEN: "good"}
    assert result["options"][CONF_NOTIFY_ENABLED] is False


@pytest.mark.parametrize(
    ("status", "error"), [(500, "cannot_connect"), (404, "cannot_connect"), (429, "rate_limited")]
)
async def test_token_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, error: str
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, status=status, headers={"Retry-After": "60"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "x", CONF_NOTIFY_ENABLED: True}
    )
    assert result["errors"] == {CONF_TOKEN: error}


async def test_single_instance(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_reconfigure_token(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, json=RATE_LIMIT)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "new"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_TOKEN] == "new"
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)


async def test_reauth(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(RATE_LIMIT_URL, status=401)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "still-bad"}
    )
    assert result["errors"] == {CONF_TOKEN: "invalid_auth"}
    # No token: GitHub without an account.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] is None
    await hass.async_block_till_done()
    await hass.config_entries.async_unload(entry.entry_id)


async def test_options(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_NOTIFY_ENABLED: True,
            CONF_NOTIFY_ACTION: NOTIFY_ACTION,
            CONF_NOTIFY_ENTITIES: ["notify.phone"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_NOTIFY_ENABLED: True,
        CONF_NOTIFY_ACTION: NOTIFY_ACTION,
        CONF_NOTIFY_ENTITIES: ["notify.phone"],
    }


# ---------------------------------------------------------------------------
# Watches
# ---------------------------------------------------------------------------


async def _start(hass: HomeAssistant, entry: MockConfigEntry, kind: str) -> dict[str, Any]:
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, kind), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return result


async def _submit(hass: HomeAssistant, result: dict[str, Any], data: dict) -> dict[str, Any]:
    return await hass.config_entries.subentries.async_configure(result["flow_id"], data)


async def test_release_watch(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(REPO_URL, json={"full_name": "Octo-Org/Example"})
    result = await _start(hass, entry, "release")
    result = await _submit(hass, result, {"repository": "not a repo", "interval": 12})
    assert result["errors"] == {"repository": "invalid_repository"}
    result = await _submit(
        hass,
        result,
        {
            "repository": "https://github.com/octo-org/example",
            "include_prereleases": True,
            "instruction": " Compare before upgrading ",
            "interval": 12,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Octo-Org/Example"
    assert result["unique_id"] == "release:octo-org/example"
    assert result["data"] == {
        "repository": "Octo-Org/Example",
        "include_prereleases": True,
        "name": "",
        "instruction": "Compare before upgrading",
        "notify": True,
        "interval": 12.0,
        "installed_version": "",
        "installed_entity": "",
    }

    # The same repository twice.
    result = await _start(hass, entry, "release")
    result = await _submit(hass, result, {"repository": "octo-org/example", "interval": 6})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_release_installed_version_twice(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await _start(hass, entry, "release")
    result = await _submit(
        hass,
        result,
        {
            "repository": "octo-org/example",
            "interval": 12,
            "installed_version": "1.0",
            "installed_entity": "sensor.example_version",
        },
    )
    assert result["errors"] == {"installed_entity": "installed_twice"}


@pytest.mark.parametrize(
    ("status", "headers", "errors"),
    [
        (404, {}, {"repository": "not_found"}),
        (401, {}, {"base": "invalid_auth"}),
        (500, {}, {"base": "cannot_connect"}),
        (
            403,
            {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "4102444800"},
            {"base": "rate_limited"},
        ),
    ],
)
async def test_release_watch_errors(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    headers: dict[str, str],
    errors: dict[str, str],
) -> None:
    aioclient_mock.get(REPO_URL, status=status, headers=headers)
    result = await _start(hass, entry, "release")
    result = await _submit(hass, result, {"repository": "octo-org/example", "interval": 12})
    assert result["errors"] == errors


async def test_issue_watch(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{REPO_URL}/issues/42",
        json={
            "number": 42,
            "repository_url": "https://api.github.com/repos/octo-org/example",
            "pull_request": {"url": "x"},
        },
    )
    result = await _start(hass, entry, "issue")
    result = await _submit(hass, result, {"issue": "octo-org/example", "interval": 6})
    assert result["errors"] == {"issue": "invalid_issue"}
    result = await _submit(
        hass,
        result,
        {"issue": "https://github.com/octo-org/example/pull/42", "name": "Fix", "interval": 6},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Fix"
    assert result["unique_id"] == "issue:octo-org/example#42"
    assert result["data"]["number"] == 42
    assert result["data"]["is_pull"] is True


async def test_keyword_watch(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    hass.config.language = "fr"
    aioclient_mock.get(REPO_URL, json={"full_name": "octo-org/example"})
    result = await _start(hass, entry, "keyword")
    base = {"repository": "octo-org/example", "interval": 12}

    assert "/docs/fr/README.md#mot-cl" in result["description_placeholders"]["regex_url"]
    result = await _submit(hass, result, base)
    assert result["errors"] == {"base": "no_keyword"}

    result = await _submit(hass, result, {**base, "regex": "(yolo"})
    assert result["errors"] == {"regex": "invalid_regex"}
    assert result["description_placeholders"]["test_result"]

    # Test of the expression: the form stays open with the result.
    result = await _submit(
        hass, result, {**base, "regex": "yolo.{0,20}coral", "test_text": "New YOLO for Coral"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "test_result"}
    assert "YOLO for Coral" in result["description_placeholders"]["test_result"]
    result = await _submit(
        hass, result, {**base, "regex": "yolo.{0,20}coral", "test_text": "nothing"}
    )
    assert result["description_placeholders"]["test_result"].startswith("❌")

    result = await _submit(hass, result, {**base, "keywords": ["coral", " "], "regex": ""})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "octo-org/example: coral"
    assert result["data"]["keywords"] == ["coral"]
    assert result["data"]["case_sensitive"] is False
    assert result["unique_id"] == "keyword:octo-org/example:coral"


async def test_reconfigure_watch(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_TOKEN: None},
        subentries_data=[
            ConfigSubentryData(
                subentry_type="issue",
                title="octo-org/example#1",
                unique_id="issue:octo-org/example#1",
                data={
                    "repository": "octo-org/example",
                    "number": 1,
                    "is_pull": False,
                    "name": "",
                    "instruction": "",
                    "notify": True,
                    "interval": 6.0,
                },
            ),
            ConfigSubentryData(
                subentry_type="issue",
                title="octo-org/example#2",
                unique_id="issue:octo-org/example#2",
                data={
                    "repository": "octo-org/example",
                    "number": 2,
                    "is_pull": False,
                    "name": "",
                    "instruction": "",
                    "notify": True,
                    "interval": 6.0,
                },
            ),
        ],
    )
    entry.add_to_hass(hass)
    subentry_id = next(iter(entry.subentries))
    aioclient_mock.get(f"{REPO_URL}/issues/1", json={"number": 1})
    aioclient_mock.get(f"{REPO_URL}/issues/2", json={"number": 2})

    result = await entry.start_subentry_reconfigure_flow(hass, subentry_id)
    assert result["step_id"] == "reconfigure"
    # Suggested value: the issue as typed.
    schema = result["data_schema"].schema
    issue_key = next(key for key in schema if key == "issue")
    assert issue_key.description == {"suggested_value": "octo-org/example#1"}

    result = await _submit(hass, result, {"issue": "octo-org/example#2", "interval": 6})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"

    result = await entry.start_subentry_reconfigure_flow(hass, subentry_id)
    result = await _submit(
        hass, result, {"issue": "octo-org/example#1", "instruction": "Update", "interval": 3}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    subentry = entry.subentries[subentry_id]
    assert subentry.data["instruction"] == "Update"
    assert subentry.data["interval"] == 3.0
