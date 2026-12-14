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

SERVICE_REFRESH = "refresh"

REFRESH_SCHEMA = vol.Schema({vol.Optional(ATTR_ENTITY_ID): cv.entity_ids})


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""

    async def _async_refresh(call: ServiceCall) -> None:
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
        if entity_ids := call.data.get(ATTR_ENTITY_ID):
            registry = er.async_get(hass)
            selected = {}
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
            coordinators = selected
        await asyncio.gather(*(c.async_refresh() for c in coordinators.values()))

    hass.services.async_register(DOMAIN, SERVICE_REFRESH, _async_refresh, schema=REFRESH_SCHEMA)
