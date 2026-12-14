"""Websocket commands of GitHub Watch, read by the Lovelace card.

- ``github_watch/watches``: every watch, in a compact form for the card.
- ``github_watch/subscribe``: the same list, sent again when a watch changes.
- ``github_watch/acknowledge``: mark the last change of a watch as seen.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
import voluptuous as vol

from .const import (
    CONF_IMAGE,
    CONF_INSTRUCTION,
    CONF_IS_PULL,
    CONF_NUMBER,
    DOMAIN,
    SIGNAL_WATCHES_UPDATED,
    SUBENTRY_IMAGE,
    SUBENTRY_ISSUE,
    SUBENTRY_KEYWORD,
    SUBENTRY_RELEASE,
)
from .coordinator import WatchCoordinator
from .registry import short_digest

# Entity that stands for the watch (the one the card links to).
MAIN_ENTITY = {
    SUBENTRY_RELEASE: ("sensor", "latest_release"),
    SUBENTRY_ISSUE: ("sensor", "issue_state"),
    SUBENTRY_KEYWORD: ("binary_sensor", "keyword_found"),
    SUBENTRY_IMAGE: ("sensor", "image_version"),
}


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the websocket commands."""
    websocket_api.async_register_command(hass, ws_watches)
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_acknowledge)


def _coordinators(hass: HomeAssistant, entry_id: str | None) -> list[WatchCoordinator]:
    return [
        coordinator
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED and entry_id in (None, entry.entry_id)
        for coordinator in entry.runtime_data.coordinators.values()
    ]


def _status(coordinator: WatchCoordinator, data: dict[str, Any]) -> str | None:
    """Key of the badge of the card."""
    if coordinator.kind == SUBENTRY_ISSUE:
        return data.get("state")
    if coordinator.kind == SUBENTRY_KEYWORD:
        if "tag" not in data:
            return None
        return "keyword_found" if data.get("match") else "keyword_not_found"
    if coordinator.kind == SUBENTRY_IMAGE:
        if not data.get("digest"):
            return None
        return "new_image" if data.get("pending") else "image"
    if not data.get("tag"):
        return None
    return "new_release" if data.get("pending") else "release"


def watch_summary(hass: HomeAssistant, coordinator: WatchCoordinator) -> dict[str, Any]:
    """Return a watch as the card shows it."""
    subentry = coordinator.subentry
    data: dict[str, Any] = coordinator.data or {}
    kind = coordinator.kind
    if kind == SUBENTRY_ISSUE and subentry.data.get(CONF_IS_PULL):
        kind = "pull"
    domain, key = MAIN_ENTITY[coordinator.kind]
    entity_id = er.async_get(hass).async_get_entity_id(
        domain, DOMAIN, f"{subentry.subentry_id}_{key}"
    )
    update_key = "image_update" if coordinator.kind == SUBENTRY_IMAGE else "release_update"
    update_id = er.async_get(hass).async_get_entity_id(
        "update", DOMAIN, f"{subentry.subentry_id}_{update_key}"
    )
    update_state = hass.states.get(update_id) if update_id else None
    match = data.get("match")
    if kind in ("issue", "pull"):
        url = data.get("url") or coordinator.url
    elif match and coordinator.kind == SUBENTRY_KEYWORD:
        url = match.get("url")
    else:
        url = data.get("url") or coordinator.url
    tag, previous_tag = data.get("tag"), data.get("previous_tag")
    if coordinator.kind == SUBENTRY_IMAGE:
        tag = data.get("version") or short_digest(data.get("digest"))
        previous_tag = data.get("previous_version") or short_digest(data.get("previous_digest"))
    return {
        "id": subentry.subentry_id,
        "entry_id": coordinator.config_entry.entry_id,
        "type": kind,
        "name": coordinator.watch_name,
        "repository": coordinator.repository or None,
        "image": subentry.data.get(CONF_IMAGE),
        "number": subentry.data.get(CONF_NUMBER),
        "url": url,
        "instruction": subentry.data.get(CONF_INSTRUCTION) or None,
        "entity_id": entity_id,
        "available": coordinator.last_update_success and coordinator.data is not None,
        "status": _status(coordinator, data),
        "pending": bool(data.get("pending")),
        "changed_at": data.get("changed_at"),
        "acknowledged_at": data.get("acknowledged_at"),
        "last_check": data.get("last_check"),
        "tag": tag,
        "previous_tag": previous_tag,
        "published_at": data.get("published_at") or data.get("created"),
        "title": data.get("title"),
        "closed_at": data.get("closed_at"),
        "comments": data.get("comments"),
        "installed": update_state.attributes.get("installed_version") if update_state else None,
        "update_available": update_state.state == "on" if update_state else None,
        "match": dict(match) if match else None,
        "fix": _fix(data.get("fix")),
    }


def _fix(fix: dict[str, Any] | None) -> dict[str, Any] | None:
    """Pull request that fixed the issue, and the first release that has it."""
    if not fix or not fix.get("number"):
        return None
    return {
        "pull": fix.get("number"),
        "pull_url": fix.get("url"),
        "release": fix.get("release"),
        "release_url": fix.get("release_url"),
    }


def watches(hass: HomeAssistant, entry_id: str | None = None) -> list[dict[str, Any]]:
    """Return every watch as the card shows it."""
    return [watch_summary(hass, coordinator) for coordinator in _coordinators(hass, entry_id)]


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/watches", vol.Optional("entry_id"): str}
)
@callback
def ws_watches(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send every watch."""
    connection.send_result(msg["id"], {"watches": watches(hass, msg.get("entry_id"))})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/subscribe", vol.Optional("entry_id"): str}
)
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send every watch now, and again each time a watch changes."""
    entry_id = msg.get("entry_id")

    @callback
    def _send() -> None:
        connection.send_message(
            websocket_api.event_message(msg["id"], {"watches": watches(hass, entry_id)})
        )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_WATCHES_UPDATED, _send
    )
    connection.send_result(msg["id"])
    _send()


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/acknowledge", vol.Required("watch_id"): str}
)
@callback
def ws_acknowledge(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Mark the last change of a watch as seen."""
    for coordinator in _coordinators(hass, None):
        if coordinator.subentry.subentry_id == msg["watch_id"]:
            connection.send_result(msg["id"], {"acknowledged": coordinator.acknowledge()})
            return
    connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Unknown watch")
