"""Actions of GitHub Watch."""

from __future__ import annotations

import asyncio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
import voluptuous as vol

from .const import DOMAIN
from .coordinator import WatchCoordinator

SERVICE_REFRESH = "refresh"
SERVICE_ACKNOWLEDGE = "acknowledge"

ENTITIES_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTITY_ID): cv.entity_ids})


def _selected(hass: HomeAssistant, call: ServiceCall) -> list[WatchCoordinator]:
    """Coordinators of the entities of the call, or every one without entity."""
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
    if not (entity_ids := call.data.get(ATTR_ENTITY_ID)):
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
        await asyncio.gather(*(c.async_refresh() for c in _selected(hass, call)))

    @callback
    def _async_acknowledge(call: ServiceCall) -> None:
        for coordinator in _selected(hass, call):
            coordinator.acknowledge()

    hass.services.async_register(DOMAIN, SERVICE_REFRESH, _async_refresh, schema=ENTITIES_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_ACKNOWLEDGE, _async_acknowledge, schema=ENTITIES_SCHEMA
    )
