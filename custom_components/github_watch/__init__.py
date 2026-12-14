"""GitHub Watch: watch GitHub releases, issues, pull requests and release notes."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import GitHubAuthError, GitHubClient, GitHubError, GitHubRateLimitError
from .const import CONF_TOKEN, DOMAIN


@dataclass
class GitHubWatchData:
    """Runtime data of the entry."""

    client: GitHubClient


type GitHubWatchConfigEntry = ConfigEntry[GitHubWatchData]


async def async_setup_entry(hass: HomeAssistant, entry: GitHubWatchConfigEntry) -> bool:
    """Set up GitHub Watch from a config entry."""
    client = GitHubClient(async_get_clientsession(hass), entry.data.get(CONF_TOKEN))
    if client.has_token:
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
    entry.runtime_data = GitHubWatchData(client=client)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: GitHubWatchConfigEntry) -> None:
    """Reload when a watch is added, changed or removed."""
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GitHubWatchConfigEntry) -> bool:
    """Unload a config entry."""
    return True
