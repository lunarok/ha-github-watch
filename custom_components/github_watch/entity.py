"""Base entity of a watch, and device of the integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_IS_PULL,
    DOMAIN,
    GITHUB_URL,
    MANUFACTURER,
    NAME,
    SUBENTRY_ISSUE,
    SUBENTRY_KEYWORD,
)
from .coordinator import WatchCoordinator

MODELS = {
    "release": "Release",
    "issue": "Issue",
    "pull": "Pull request",
    "keyword": "Keyword in release notes",
    "image": "Container image",
}


def hub_device(entry_id: str) -> DeviceInfo:
    """Device of the entry itself (the GitHub API)."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name=NAME,
        manufacturer=MANUFACTURER,
        model="REST API",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=GITHUB_URL,
    )


class WatchEntity(CoordinatorEntity[WatchCoordinator]):
    """Entity of a watch: one device per watch."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: WatchCoordinator, key: str) -> None:
        """Name the entity after its key."""
        super().__init__(coordinator)
        subentry = coordinator.subentry
        self._attr_translation_key = key
        self._attr_unique_id = f"{subentry.subentry_id}_{key}"
        kind = subentry.subentry_type
        if kind == SUBENTRY_ISSUE and subentry.data.get(CONF_IS_PULL):
            kind = "pull"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subentry.subentry_id)},
            name=subentry.title,
            manufacturer=MANUFACTURER,
            model=MODELS.get(kind, kind),
            model_id=kind,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.url,
        )

    @property
    def available(self) -> bool:
        """Available when the last check worked and a state is known."""
        return super().available and self.coordinator.data is not None

    @property
    def state_data(self) -> dict:
        """State of the watch (empty before its first check)."""
        return self.coordinator.data or {}

    @property
    def is_keyword(self) -> bool:
        """Tell whether the watch searches a keyword."""
        return self.coordinator.kind == SUBENTRY_KEYWORD
