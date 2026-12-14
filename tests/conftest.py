"""Fixtures of the GitHub Watch tests."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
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

from .const import ANONYMOUS_RATE_LIMIT, IMAGE, RATE_LIMIT_URL, REPOSITORY


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components in every test."""


def release(tag: str, body: str = "", *, prerelease: bool = False) -> dict[str, Any]:
    """Return a release as the API gives it."""
    return {
        "tag_name": tag,
        "name": f"Release {tag}",
        "html_url": f"https://github.com/{REPOSITORY}/releases/tag/{tag}",
        "published_at": "2026-12-01T10:00:00Z",
        "prerelease": prerelease,
        "draft": False,
        "body": body,
    }


def issue(
    state: str = "open",
    reason: str | None = None,
    *,
    number: int = 7,
    pull: bool | None = None,
    comments: int = 3,
) -> dict[str, Any]:
    """Return an issue (or a pull request) as the API gives it."""
    data: dict[str, Any] = {
        "number": number,
        "title": "Detector crashes at startup",
        "html_url": f"https://github.com/{REPOSITORY}/issues/{number}",
        "repository_url": f"https://api.github.com/repos/{REPOSITORY}",
        "state": state,
        "state_reason": reason,
        "closed_at": "2026-12-10T08:30:00Z" if state == "closed" else None,
        "comments": comments,
        "labels": [{"name": "bug"}],
    }
    if pull is not None:
        data["pull_request"] = {"merged_at": "2026-12-10T08:30:00Z" if pull else None}
    return data


WATCH_DEFAULTS: dict[str, dict[str, Any]] = {
    "release": {
        "repository": REPOSITORY,
        "include_prereleases": False,
        "name": "",
        "instruction": "Compare before upgrading",
        "notify": True,
        "interval": 12.0,
    },
    "issue": {
        "repository": REPOSITORY,
        "number": 7,
        "is_pull": False,
        "name": "",
        "instruction": "Switch the image back to latest",
        "notify": True,
        "interval": 6.0,
    },
    "keyword": {
        "repository": REPOSITORY,
        "keywords": [],
        "regex": r"yolo[^\n]{0,120}coral|coral[^\n]{0,120}yolo",
        "case_sensitive": False,
        "include_prereleases": False,
        "name": "",
        "instruction": "",
        "notify": True,
        "interval": 12.0,
    },
    "image": {
        "image": IMAGE,
        "repository": "",
        "name": "",
        "instruction": "Pull the new image",
        "notify": True,
        "interval": 6.0,
    },
}
TITLES = {
    "release": REPOSITORY,
    "issue": f"{REPOSITORY}#7",
    "keyword": f"{REPOSITORY}: yolo",
    "image": IMAGE,
}


def watch(kind: str, **data: Any) -> ConfigSubentryData:
    """Return the subentry of a watch."""
    values = {**WATCH_DEFAULTS[kind], **data}
    return ConfigSubentryData(
        subentry_type=kind,
        title=values["name"] or TITLES[kind],
        unique_id=f"{kind}:{values['repository']}:{values.get('number', '')}",
        data=values,
    )


@pytest.fixture
def notify_calls(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Calls of the notification action of the tests."""
    calls: list[dict[str, Any]] = []

    async def _record(call: Any) -> None:
        calls.append(dict(call.data))

    hass.services.async_register("test", "notify", _record)
    return calls


NOTIFY_ACTION = [
    {
        "action": "test.notify",
        "data": {"title": "{{ title }}", "message": "{{ message }}", "url": "{{ url }}"},
    }
]


@pytest.fixture
def make_entry(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> Callable[..., Awaitable[MockConfigEntry]]:
    """Add an entry with watches and set it up."""

    async def _make(
        *watches: ConfigSubentryData, token: str | None = None, setup: bool = True, **options: Any
    ) -> MockConfigEntry:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="GitHub Watch",
            data={CONF_TOKEN: token},
            options={
                CONF_NOTIFY_ENABLED: True,
                CONF_NOTIFY_ACTION: NOTIFY_ACTION,
                CONF_NOTIFY_ENTITIES: [],
                **options,
            },
            subentries_data=list(watches),
        )
        entry.add_to_hass(hass)
        if token is None:
            # Without a token, the setup reads the rate limit.
            aioclient_mock.get(RATE_LIMIT_URL, json=ANONYMOUS_RATE_LIMIT)
        if setup:
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
        return entry

    return _make
