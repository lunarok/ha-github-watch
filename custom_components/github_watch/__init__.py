"""GitHub Watch: watch GitHub releases, issues, pull requests and release notes."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .api import GitHubAuthError, GitHubClient, GitHubError, GitHubRateLimitError
from .card import async_register_card
from .const import (
    ANONYMOUS_LIMIT,
    CONF_TOKEN,
    DOMAIN,
    GITHUB_TYPES,
    SIGNAL_WATCHES_UPDATED,
    SUBENTRY_TYPES,
)
from .coordinator import WatchCoordinator
from .notifier import Notifier
from .registry import RegistryClient
from .services import async_setup_services
from .store import WatchStore
from .websocket import async_setup_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.UPDATE]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
# Share of the anonymous limit that the watches may plan to use.
BUDGET = 0.8
ISSUE_RATE_LIMIT = "rate_limit_too_low"


@dataclass
class GitHubWatchData:
    """Runtime data of the entry."""

    client: GitHubClient
    store: WatchStore
    notifier: Notifier
    registry: RegistryClient
    coordinators: dict[str, WatchCoordinator] = field(default_factory=dict)


type GitHubWatchConfigEntry = ConfigEntry[GitHubWatchData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions of the integration."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GitHubWatchConfigEntry) -> bool:
    """Set up GitHub Watch from a config entry."""
    session = async_get_clientsession(hass)
    client = GitHubClient(session, entry.data.get(CONF_TOKEN))
    if not client.has_token:
        # Read the rate limit now (``/rate_limit`` does not count in it): the
        # watches restored from the storage send no request, so the remaining
        # requests would stay unknown until their next check, hours later.
        try:
            await client.check_token()
        except GitHubError as err:
            _LOGGER.debug("GitHub Watch: rate limit not read at start: %s", err)
    else:
        try:
            await client.check_token()
        except GitHubAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except GitHubRateLimitError:
            pass
        except GitHubError as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err

    store = WatchStore(hass)
    await store.async_load(entry.subentries)
    notifier = Notifier(hass, entry.options)
    await notifier.async_setup()
    registry = RegistryClient(session)
    data = GitHubWatchData(client=client, store=store, notifier=notifier, registry=registry)
    for subentry_id, subentry in entry.subentries.items():
        if subentry.subentry_type in SUBENTRY_TYPES:
            data.coordinators[subentry_id] = WatchCoordinator(
                hass, entry, subentry, client, store, notifier, registry=registry
            )
    entry.runtime_data = data

    # A recent stored state is used as is; the other watches are checked now.
    # A watch that fails is unavailable, it does not block the others.
    stale = [coordinator for coordinator in data.coordinators.values() if not coordinator.restore()]
    await asyncio.gather(*(coordinator.async_refresh() for coordinator in stale))

    _async_check_budget(hass, data)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    async_dispatcher_send(hass, SIGNAL_WATCHES_UPDATED)
    return True


def _async_check_budget(hass: HomeAssistant, data: GitHubWatchData) -> None:
    """Warn when the watches need more requests than GitHub allows without a token."""
    per_hour = sum(
        3600 / coordinator.update_interval.total_seconds()
        for coordinator in data.coordinators.values()
        if coordinator.update_interval and coordinator.kind in GITHUB_TYPES
    )
    if data.client.has_token or per_hour <= ANONYMOUS_LIMIT * BUDGET:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_RATE_LIMIT)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_RATE_LIMIT,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_RATE_LIMIT,
        translation_placeholders={
            "requests": str(round(per_hour)),
            "limit": str(ANONYMOUS_LIMIT),
        },
        learn_more_url="https://github.com/settings/personal-access-tokens/new",
    )


async def _async_update_listener(hass: HomeAssistant, entry: GitHubWatchConfigEntry) -> None:
    """Reload when a watch is added, changed or removed, or the options change."""
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GitHubWatchConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.store.async_save_now()
        async_dispatcher_send(hass, SIGNAL_WATCHES_UPDATED)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget the stored state and the repairs when the entry is removed."""
    store = WatchStore(hass)
    await store.async_load([])
    await store.async_save_now()
    ir.async_delete_issue(hass, DOMAIN, ISSUE_RATE_LIMIT)
