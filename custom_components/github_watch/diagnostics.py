"""Diagnostics of GitHub Watch, with the token and the notification targets redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import GitHubWatchConfigEntry
from .const import CONF_NOTIFY_ACTION, CONF_NOTIFY_ENTITIES, CONF_TOKEN

TO_REDACT = {CONF_TOKEN, CONF_NOTIFY_ACTION, CONF_NOTIFY_ENTITIES}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GitHubWatchConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of the entry."""
    data = entry.runtime_data
    limit = data.client.rate_limit
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "client": {
            "token": data.client.has_token,
            "requests": data.client.requests,
            "not_modified": data.client.not_modified,
            "rate_limit": {
                "limit": limit.limit,
                "remaining": limit.remaining,
                "used": limit.used,
                "reset": limit.reset.isoformat() if limit.reset else None,
            },
        },
        "registry": {
            "requests": data.registry.requests,
            "docker_hub_remaining": data.registry.docker_hub_remaining,
            "docker_hub_limit": data.registry.docker_hub_limit,
        },
        "notifier": {
            "enabled": data.notifier.enabled,
            "action": data.notifier.script is not None,
            "entities": len(data.notifier.entities),
            "sent": data.notifier.sent,
            "errors": data.notifier.errors,
            "last_error": data.notifier.last_error,
        },
        "watches": [
            {
                "type": coordinator.kind,
                "title": coordinator.subentry.title,
                "data": dict(coordinator.subentry.data),
                "interval_hours": coordinator.update_interval.total_seconds() / 3600
                if coordinator.update_interval
                else None,
                "last_update_success": coordinator.last_update_success,
                "last_check": coordinator.last_check.isoformat()
                if coordinator.last_check
                else None,
                "last_error": coordinator.last_error,
                "state": data.store.get(subentry_id),
            }
            for subentry_id, coordinator in data.coordinators.items()
        ],
    }
