"""Binary sensor of GitHub Watch: keyword found in the release notes."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GitHubWatchConfigEntry
from .const import (
    CONF_CASE_SENSITIVE,
    CONF_INSTRUCTION,
    CONF_KEYWORDS,
    CONF_REGEX,
    CONF_REPOSITORY,
    SUBENTRY_KEYWORD,
)
from .coordinator import WatchCoordinator
from .entity import WatchEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GitHubWatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensor of each keyword watch."""
    for subentry_id, coordinator in entry.runtime_data.coordinators.items():
        if coordinator.kind == SUBENTRY_KEYWORD:
            async_add_entities([KeywordFoundSensor(coordinator)], config_subentry_id=subentry_id)


class KeywordFoundSensor(WatchEntity, BinarySensorEntity):
    """On when the keyword is in the latest releases checked."""

    def __init__(self, coordinator: WatchCoordinator) -> None:
        """Name the entity."""
        super().__init__(coordinator, "keyword_found")

    @property
    def is_on(self) -> bool:
        """Whether the keyword was found."""
        return bool(self.state_data.get("match"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Release, excerpt and link of the match."""
        match = self.state_data.get("match") or {}
        config = self.coordinator.config
        return {
            "version": match.get("tag"),
            "excerpt": match.get("excerpt"),
            "url": match.get("url"),
            "found_in": match.get("tags"),
            "latest_release": self.state_data.get("tag"),
            "repository": config[CONF_REPOSITORY],
            "keywords": config.get(CONF_KEYWORDS) or None,
            "regex": config.get(CONF_REGEX) or None,
            "case_sensitive": bool(config.get(CONF_CASE_SENSITIVE)),
            "instruction": config.get(CONF_INSTRUCTION) or None,
            "pending": bool(self.state_data.get("pending")),
            "changed_at": self.state_data.get("changed_at"),
        }
