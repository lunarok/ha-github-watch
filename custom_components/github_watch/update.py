"""Update entity of a release watch: the version you run against the latest release.

It exists when the watch knows the installed version: typed in the watch, or
read from an entity (its state, or the ``installed_version`` of an update
entity). The "Updates" card of Home Assistant then lists the new releases.
"""

from __future__ import annotations

from typing import Any

from awesomeversion import AwesomeVersion, AwesomeVersionException
from homeassistant.components.update import UpdateEntity
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from . import GitHubWatchConfigEntry
from .const import CONF_INSTALLED_ENTITY, CONF_INSTALLED_VERSION, SUBENTRY_RELEASE
from .coordinator import WatchCoordinator
from .entity import WatchEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GitHubWatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the update entity of the release watches that know the installed version."""
    for subentry_id, coordinator in entry.runtime_data.coordinators.items():
        config = coordinator.config
        if coordinator.kind == SUBENTRY_RELEASE and (
            config.get(CONF_INSTALLED_VERSION) or config.get(CONF_INSTALLED_ENTITY)
        ):
            async_add_entities([ReleaseUpdate(coordinator)], config_subentry_id=subentry_id)


def _clean(version: str) -> str:
    """Version without a leading ``v`` (``v1.2`` and ``1.2`` are the same)."""
    version = version.strip()
    return version[1:] if version[:1] in ("v", "V") and version[1:2].isdigit() else version


def is_newer(latest: str, installed: str) -> bool:
    """Tell whether the latest release is newer than the installed version."""
    latest, installed = _clean(latest), _clean(installed)
    if latest == installed:
        return False
    try:
        return AwesomeVersion(latest) > AwesomeVersion(installed)
    except AwesomeVersionException:
        # Versions that cannot be compared: any difference is an update.
        return True


class ReleaseUpdate(WatchEntity, UpdateEntity):
    """Installed version against the latest release of the repository."""

    def __init__(self, coordinator: WatchCoordinator) -> None:
        """Name the entity."""
        super().__init__(coordinator, "release_update")
        self._source: str | None = coordinator.config.get(CONF_INSTALLED_ENTITY) or None
        self._fixed: str | None = coordinator.config.get(CONF_INSTALLED_VERSION) or None

    async def async_added_to_hass(self) -> None:
        """Follow the entity that holds the installed version."""
        await super().async_added_to_hass()
        if self._source:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._source], self._source_changed)
            )

    @callback
    def _source_changed(self, event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @property
    def installed_version(self) -> str | None:
        """Version typed in the watch, or read from its entity."""
        if self._fixed:
            return self._fixed
        if not self._source or (state := self.hass.states.get(self._source)) is None:
            return None
        if (version := state.attributes.get("installed_version")) is not None:
            return str(version)
        if state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE, ""):
            return None
        return state.state

    @property
    def latest_version(self) -> str | None:
        """Latest release followed by the watch."""
        return self.state_data.get("tag")

    @property
    def release_url(self) -> str | None:
        """Page of the latest release."""
        return self.state_data.get("url")

    @property
    def title(self) -> str | None:
        """Name of the watch."""
        return self.coordinator.watch_name

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        """Compare versions, ignoring a leading ``v``."""
        return is_newer(latest_version, installed_version)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Repository and source of the installed version."""
        return {"repository": self.coordinator.repository, "installed_from": self._source}
