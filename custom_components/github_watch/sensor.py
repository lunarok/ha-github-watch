"""Sensors of GitHub Watch."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import GitHubWatchConfigEntry
from .api import GitHubClient
from .const import (
    CONF_IMAGE,
    CONF_INSTRUCTION,
    CONF_NUMBER,
    CONF_REPOSITORY,
    ISSUE_STATES,
    SUBENTRY_IMAGE,
    SUBENTRY_ISSUE,
    SUBENTRY_RELEASE,
    SUBENTRY_TYPES,
)
from .coordinator import WatchCoordinator
from .entity import WatchEntity, hub_device
from .registry import short_digest

# Only the sensor of the rate limit polls, and it only reads the client.
SCAN_INTERVAL = timedelta(minutes=1)
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class WatchSensorDescription(SensorEntityDescription):
    """Sensor of a watch."""

    kinds: tuple[str, ...]
    value: Callable[[WatchCoordinator, dict[str, Any]], Any]
    attributes: Callable[[WatchCoordinator, dict[str, Any]], dict[str, Any]] | None = None


def _release_attributes(coordinator: WatchCoordinator, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "release_name": data.get("release_name"),
        "url": data.get("url"),
        "published_at": data.get("published_at"),
        "prerelease": data.get("prerelease"),
        "previous_version": data.get("previous_tag"),
        "repository": coordinator.config[CONF_REPOSITORY],
        "instruction": coordinator.config.get(CONF_INSTRUCTION) or None,
        **_follow_up(data),
    }


def _follow_up(data: dict[str, Any]) -> dict[str, Any]:
    """Whether the last change is still to do, and when it happened."""
    return {"pending": bool(data.get("pending")), "changed_at": data.get("changed_at")}


def _issue_attributes(coordinator: WatchCoordinator, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": data.get("title"),
        "url": data.get("url"),
        "state_reason": data.get("state_reason"),
        "closed_at": data.get("closed_at"),
        "comments": data.get("comments"),
        "labels": data.get("labels"),
        "repository": coordinator.config[CONF_REPOSITORY],
        "number": coordinator.config[CONF_NUMBER],
        "instruction": coordinator.config.get(CONF_INSTRUCTION) or None,
        "fixed_by": (data.get("fix") or {}).get("url"),
        "fixed_in": (data.get("fix") or {}).get("release"),
        **_follow_up(data),
    }


def _image_version(coordinator: WatchCoordinator, data: dict[str, Any]) -> str | None:
    """Version published under the tag, else the short digest."""
    return data.get("version") or short_digest(data.get("digest"))


def _image_attributes(coordinator: WatchCoordinator, data: dict[str, Any]) -> dict[str, Any]:
    return {
        "image": coordinator.config[CONF_IMAGE],
        "digest": data.get("digest"),
        "previous_version": data.get("previous_version")
        or short_digest(data.get("previous_digest")),
        "previous_digest": data.get("previous_digest"),
        "created": data.get("created"),
        "revision": data.get("revision"),
        "repository": coordinator.repository or None,
        "url": data.get("url") or coordinator.url,
        "instruction": coordinator.config.get(CONF_INSTRUCTION) or None,
        **_follow_up(data),
    }


def _last_check(coordinator: WatchCoordinator, data: dict[str, Any]) -> datetime | None:
    return coordinator.last_check


SENSORS: tuple[WatchSensorDescription, ...] = (
    WatchSensorDescription(
        key="latest_release",
        translation_key="latest_release",
        kinds=(SUBENTRY_RELEASE,),
        value=lambda coordinator, data: data.get("tag"),
        attributes=_release_attributes,
    ),
    WatchSensorDescription(
        key="issue_state",
        translation_key="issue_state",
        device_class=SensorDeviceClass.ENUM,
        options=ISSUE_STATES,
        kinds=(SUBENTRY_ISSUE,),
        value=lambda coordinator, data: data.get("state"),
        attributes=_issue_attributes,
    ),
    WatchSensorDescription(
        key="comments",
        translation_key="comments",
        state_class=SensorStateClass.MEASUREMENT,
        kinds=(SUBENTRY_ISSUE,),
        value=lambda coordinator, data: data.get("comments"),
    ),
    WatchSensorDescription(
        key="image_version",
        translation_key="image_version",
        kinds=(SUBENTRY_IMAGE,),
        value=_image_version,
        attributes=_image_attributes,
    ),
    WatchSensorDescription(
        key="last_check",
        translation_key="last_check",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        kinds=SUBENTRY_TYPES,
        value=_last_check,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GitHubWatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of each watch, and the rate limit."""
    async_add_entities([RateLimitSensor(entry.entry_id, entry.runtime_data.client)])
    for subentry_id, coordinator in entry.runtime_data.coordinators.items():
        async_add_entities(
            [
                WatchSensor(coordinator, description)
                for description in SENSORS
                if coordinator.kind in description.kinds
            ],
            config_subentry_id=subentry_id,
        )


class WatchSensor(WatchEntity, SensorEntity):
    """Sensor of a watch."""

    entity_description: WatchSensorDescription

    def __init__(self, coordinator: WatchCoordinator, description: WatchSensorDescription) -> None:
        """Set the description."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Value of the sensor."""
        return self.entity_description.value(self.coordinator, self.state_data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Attributes of the sensor."""
        if self.entity_description.attributes is None:
            return None
        return self.entity_description.attributes(self.coordinator, self.state_data)


class RateLimitSensor(SensorEntity):
    """Requests left before the GitHub rate limit."""

    _attr_has_entity_name = True
    _attr_translation_key = "rate_limit_remaining"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_should_poll = True

    def __init__(self, entry_id: str, client: GitHubClient) -> None:
        """Read the rate limit of the client."""
        self._client = client
        self._attr_unique_id = f"{entry_id}_rate_limit_remaining"
        self._attr_device_info = hub_device(entry_id)

    @property
    def native_value(self) -> int | None:
        """Requests left."""
        return self._client.rate_limit.remaining

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Limit, reset time and counters."""
        limit = self._client.rate_limit
        return {
            "limit": limit.limit,
            "reset": dt_util.as_local(limit.reset).isoformat() if limit.reset else None,
            "token": self._client.has_token,
            "requests": self._client.requests,
            "not_modified": self._client.not_modified,
        }
