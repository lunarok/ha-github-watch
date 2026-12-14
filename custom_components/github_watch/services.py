"""Actions of GitHub Watch."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

from homeassistant.config_entries import SOURCE_USER, ConfigEntry, ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
import voluptuous as vol

from .api import (
    GitHubAuthError,
    GitHubConnectionError,
    GitHubNotFoundError,
    GitHubRateLimitError,
)
from .const import (
    CONF_CASE_SENSITIVE,
    CONF_IMAGE,
    CONF_INSTALLED_ENTITY,
    CONF_INSTALLED_VERSION,
    CONF_INSTRUCTION,
    CONF_INTERVAL,
    CONF_ISSUE,
    CONF_KEYWORDS,
    CONF_NAME,
    CONF_NOTIFY,
    CONF_PRERELEASES,
    CONF_REGEX,
    CONF_REPOSITORY,
    DOMAIN,
    MAX_INTERVAL,
    MIN_INTERVAL,
    SUBENTRY_IMAGE,
    SUBENTRY_ISSUE,
    SUBENTRY_KEYWORD,
    SUBENTRY_RELEASE,
    SUBENTRY_TYPES,
)
from .coordinator import WatchCoordinator
from .parse import parse_repository

SERVICE_REFRESH = "refresh"
SERVICE_ACKNOWLEDGE = "acknowledge"
SERVICE_ADD_WATCH = "add_watch"
SERVICE_GET_RELEASE_NOTES = "get_release_notes"

ATTR_TYPE = "type"
ATTR_TAG = "tag"

ENTITIES_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTITY_ID): cv.entity_ids})

ADD_WATCH_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_TYPE): vol.In(SUBENTRY_TYPES),
        vol.Optional(CONF_REPOSITORY): cv.string,
        vol.Optional(CONF_ISSUE): cv.string,
        vol.Optional(CONF_IMAGE): cv.string,
        vol.Optional(CONF_KEYWORDS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_REGEX): cv.string,
        vol.Optional(CONF_CASE_SENSITIVE): cv.boolean,
        vol.Optional(CONF_PRERELEASES): cv.boolean,
        vol.Optional(CONF_NAME): cv.string,
        vol.Optional(CONF_INSTRUCTION): cv.string,
        vol.Optional(CONF_NOTIFY): cv.boolean,
        vol.Optional(CONF_INSTALLED_VERSION): cv.string,
        vol.Optional(CONF_INSTALLED_ENTITY): cv.entity_id,
        vol.Optional(CONF_INTERVAL): vol.All(
            vol.Coerce(float), vol.Range(min=MIN_INTERVAL, max=MAX_INTERVAL)
        ),
    }
)

RELEASE_NOTES_SCHEMA = vol.Schema(
    {
        vol.Exclusive(ATTR_ENTITY_ID, "source"): cv.entity_id,
        vol.Exclusive(CONF_REPOSITORY, "source"): cv.string,
        vol.Optional(ATTR_TAG): cv.string,
    }
)

# Fields of the form of each kind of watch, besides the common ones.
WATCH_FIELDS = {
    SUBENTRY_RELEASE: (
        CONF_REPOSITORY,
        CONF_PRERELEASES,
        CONF_INSTALLED_VERSION,
        CONF_INSTALLED_ENTITY,
    ),
    SUBENTRY_ISSUE: (CONF_ISSUE,),
    SUBENTRY_KEYWORD: (
        CONF_REPOSITORY,
        CONF_KEYWORDS,
        CONF_REGEX,
        CONF_CASE_SENSITIVE,
        CONF_PRERELEASES,
    ),
    SUBENTRY_IMAGE: (CONF_IMAGE, CONF_REPOSITORY, CONF_INSTALLED_ENTITY),
}
COMMON_FIELDS = (CONF_NAME, CONF_INSTRUCTION, CONF_NOTIFY, CONF_INTERVAL)
# Errors of the forms that the action can explain.
ADD_WATCH_ERRORS = {
    "invalid_repository",
    "invalid_issue",
    "invalid_image",
    "not_found",
    "invalid_regex",
    "no_keyword",
    "rate_limited",
    "invalid_auth",
    "cannot_connect",
}


def _loaded_entry(hass: HomeAssistant) -> ConfigEntry:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")


async def _async_add_watch(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Add a watch with the same checks as the form of the integration page."""
    entry = _loaded_entry(hass)
    kind = call.data[ATTR_TYPE]
    fields = WATCH_FIELDS[kind] + COMMON_FIELDS
    user_input = {key: call.data[key] for key in fields if key in call.data}
    for key in WATCH_FIELDS[kind][:1]:
        if not user_input.get(key):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="add_watch_missing",
                translation_placeholders={"field": key, "type": kind},
            )
    manager = hass.config_entries.subentries
    result = await manager.async_init((entry.entry_id, kind), context={"source": SOURCE_USER})
    try:
        result = await manager.async_configure(result["flow_id"], user_input)
    except vol.Invalid as err:
        manager.async_abort(result["flow_id"])
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="add_watch_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    if result["type"] is FlowResultType.CREATE_ENTRY:
        subentry_id = next(
            subentry_id
            for subentry_id, subentry in entry.subentries.items()
            if subentry.unique_id == result["unique_id"]
        )
        return {"watch_id": subentry_id, "title": result["title"]}
    if result["type"] is FlowResultType.FORM:
        manager.async_abort(result["flow_id"])
        error = next(iter((result.get("errors") or {}).values()), "unknown")
    else:
        error = result.get("reason", "unknown")
    if error == "already_configured":
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="add_watch_already_configured"
        )
    if error in ADD_WATCH_ERRORS:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key=f"add_watch_{error}"
        )
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="add_watch_failed",
        translation_placeholders={"error": error},
    )


async def _async_get_release_notes(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Return the notes of a release: the latest one, or the one of a tag."""
    entry = _loaded_entry(hass)
    repository: str | None = None
    if entity_id := call.data.get(ATTR_ENTITY_ID):
        repository = _selected(hass, [entity_id])[0].repository or None
    elif (text := call.data.get(CONF_REPOSITORY)) and (
        repository := parse_repository(text)
    ) is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="add_watch_invalid_repository",
        )
    if not repository:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="release_notes_no_repository"
        )
    tag = call.data.get(ATTR_TAG)
    path = f"/repos/{repository}/releases/" + (f"tags/{quote(tag, safe='')}" if tag else "latest")
    client = entry.runtime_data.client
    try:
        release: dict[str, Any] = await client.request(path, reserve=0)
    except GitHubNotFoundError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="release_not_found",
            translation_placeholders={"repository": repository, "tag": tag or "latest"},
        ) from err
    except GitHubRateLimitError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="rate_limited",
            translation_placeholders={"reset": str(err.reset)},
        ) from err
    except GitHubAuthError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_auth") from err
    except GitHubConnectionError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err
    return {
        "repository": repository,
        "tag": release.get("tag_name"),
        "name": release.get("name") or release.get("tag_name"),
        "url": release.get("html_url"),
        "published_at": release.get("published_at"),
        "prerelease": bool(release.get("prerelease")),
        "body": release.get("body") or "",
    }


def _selected(hass: HomeAssistant, entity_ids: list[str] | None) -> list[WatchCoordinator]:
    """Coordinators of these entities, or every one without entity."""
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    coordinators = {
        subentry_id: coordinator
        for entry in entries
        for subentry_id, coordinator in entry.runtime_data.coordinators.items()
    }
    if not entity_ids:
        return list(coordinators.values())
    registry = er.async_get(hass)
    selected: dict[str, WatchCoordinator] = {}
    for entity_id in entity_ids:
        entity = registry.async_get(entity_id)
        if (
            entity is None
            or entity.platform != DOMAIN
            or entity.config_subentry_id not in coordinators
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_a_watch",
                translation_placeholders={"entity_id": entity_id},
            )
        selected[entity.config_subentry_id] = coordinators[entity.config_subentry_id]
    return list(selected.values())


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""

    async def _async_refresh(call: ServiceCall) -> None:
        await asyncio.gather(
            *(c.async_refresh() for c in _selected(hass, call.data.get(ATTR_ENTITY_ID)))
        )

    @callback
    def _async_acknowledge(call: ServiceCall) -> None:
        for coordinator in _selected(hass, call.data.get(ATTR_ENTITY_ID)):
            coordinator.acknowledge()

    hass.services.async_register(DOMAIN, SERVICE_REFRESH, _async_refresh, schema=ENTITIES_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_ACKNOWLEDGE, _async_acknowledge, schema=ENTITIES_SCHEMA
    )

    async def _add_watch(call: ServiceCall) -> ServiceResponse:
        return await _async_add_watch(hass, call)

    async def _get_release_notes(call: ServiceCall) -> ServiceResponse:
        return await _async_get_release_notes(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_WATCH,
        _add_watch,
        schema=ADD_WATCH_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_RELEASE_NOTES,
        _get_release_notes,
        schema=RELEASE_NOTES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
