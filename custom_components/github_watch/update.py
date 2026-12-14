"""Update entities: the version you run against the latest release or image.

- Release watch: when the watch knows the installed version, typed in the
  watch or read from an entity (its state, or the ``installed_version`` of an
  update entity).
- Image watch: when the watch names the entity of the installed image, for
  example the update entity of the Portainer integration, whose versions are
  short digests (``sha256:0123456789ab``). A digest the watch has seen is
  shown as its version, and the notes of the matching GitHub release are
  offered.

The "Updates" card of Home Assistant then lists them.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

from awesomeversion import AwesomeVersion, AwesomeVersionException
from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from . import GitHubWatchConfigEntry
from .api import GitHubError
from .const import (
    CONF_INSTALLED_ENTITY,
    CONF_INSTALLED_VERSION,
    SUBENTRY_IMAGE,
    SUBENTRY_RELEASE,
)
from .coordinator import WatchCoordinator
from .entity import WatchEntity
from .registry import short_digest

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
        elif coordinator.kind == SUBENTRY_IMAGE and config.get(CONF_INSTALLED_ENTITY):
            async_add_entities([ImageUpdate(coordinator)], config_subentry_id=subentry_id)


def _clean(version: str) -> str:
    """Version without a leading ``v`` (``v1.2`` and ``1.2`` are the same)."""
    version = version.strip()
    return version[1:] if version[:1] in ("v", "V") and version[1:2].isdigit() else version


_DIGEST = re.compile(r"^(sha256:)?(?P<hex>[0-9a-f]{12,64})$")


def digest_hex(value: str) -> str | None:
    """Hexadecimal part of a digest, full or short (``sha256:0123456789ab``)."""
    match = _DIGEST.match(value.strip().lower())
    return match["hex"] if match else None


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

    def __init__(self, coordinator: WatchCoordinator, key: str = "release_update") -> None:
        """Name the entity."""
        super().__init__(coordinator, key)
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


class ImageUpdate(ReleaseUpdate):
    """Installed image against the image published under the tag."""

    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES

    def __init__(self, coordinator: WatchCoordinator) -> None:
        """Name the entity."""
        super().__init__(coordinator, "image_update")

    def _version_of(self, digest: str) -> str | None:
        """Version of a digest seen by the watch (full or short digest)."""
        for item in self.state_data.get("history") or []:
            known = digest_hex(item.get("digest") or "")
            if known and known.startswith(digest):
                return item.get("version") or short_digest(item["digest"])
        return None

    @property
    def installed_version(self) -> str | None:
        """Version of the installed image (its digest when it is unknown)."""
        value = super().installed_version
        if value is None or (digest := digest_hex(value)) is None:
            return value
        return self._version_of(digest) or f"sha256:{digest[:12]}"

    @property
    def latest_version(self) -> str | None:
        """Version published under the tag, else its short digest."""
        return self.state_data.get("version") or short_digest(self.state_data.get("digest"))

    @property
    def release_url(self) -> str | None:
        """Releases of the source repository, else the page of the image."""
        return self.state_data.get("url") or self.coordinator.url

    def version_is_newer(self, latest_version: str, installed_version: str) -> bool:
        """Digests have no order: another one is an update."""
        if latest_version.startswith("sha256:") or installed_version.startswith("sha256:"):
            return latest_version != installed_version
        return is_newer(latest_version, installed_version)

    async def async_release_notes(self) -> str | None:
        """Return the notes of the GitHub release of the published version."""
        repository = self.coordinator.repository
        version = self.state_data.get("version")
        if not repository or not version:
            return None
        candidates = dict.fromkeys(
            (version, version.split("-", 1)[0], f"v{_clean(version)}", _clean(version))
        )
        for tag in candidates:
            try:
                release = await self.coordinator.client.request(
                    f"/repos/{repository}/releases/tags/{quote(tag, safe='')}"
                )
            except GitHubError:
                continue
            return release.get("body") or None
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Image, repository and source of the installed version."""
        return {
            "image": str(self.coordinator.image),
            "repository": self.coordinator.repository or None,
            "installed_from": self._source,
        }
