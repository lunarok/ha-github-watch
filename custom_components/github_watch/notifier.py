"""Notification of a change: an action of the user and/or notify entities.

The action (script syntax) runs with the variables ``title``, ``message`` and
``url``, plus ``watch`` (name), ``repository``, ``instruction`` and ``event``
(the event fired for the change). ``notify`` entities receive the title and
the message, with the link at the end (``notify.send_message``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.script import (
    SCRIPT_MODE_PARALLEL,
    Script,
    async_validate_actions_config,
)

from .const import CONF_NOTIFY_ACTION, CONF_NOTIFY_ENABLED, CONF_NOTIFY_ENTITIES, DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class Notification:
    """What to send."""

    title: str
    message: str
    url: str | None
    watch: str
    repository: str
    instruction: str
    event: str


class Notifier:
    """Send the notifications of the entry."""

    def __init__(self, hass: HomeAssistant, options: Mapping[str, Any]) -> None:
        """Read the notification options."""
        self.hass = hass
        self.enabled = bool(options.get(CONF_NOTIFY_ENABLED, True))
        self.actions: list[dict[str, Any]] = list(options.get(CONF_NOTIFY_ACTION) or [])
        self.entities: list[str] = list(options.get(CONF_NOTIFY_ENTITIES) or [])
        self.script: Script | None = None
        self.sent = 0
        self.errors = 0
        self.last_error: str | None = None

    async def async_setup(self) -> None:
        """Validate the action of the user (an invalid one is logged and skipped)."""
        if not self.actions:
            return
        try:
            sequence = await async_validate_actions_config(
                self.hass, cv.SCRIPT_SCHEMA(self.actions)
            )
        except Exception as err:
            self.last_error = f"Invalid notification action: {err}"
            _LOGGER.error("GitHub Watch: invalid notification action: %s", err)
            return
        self.script = Script(
            self.hass,
            sequence,
            "GitHub Watch notification",
            DOMAIN,
            script_mode=SCRIPT_MODE_PARALLEL,
            max_runs=10,
            logger=_LOGGER,
        )

    @property
    def configured(self) -> bool:
        """Tell whether there is somewhere to send notifications."""
        return self.script is not None or bool(self.entities)

    async def async_send(self, notification: Notification) -> None:
        """Send a notification (errors are logged, never raised)."""
        if not self.enabled or not self.configured:
            return
        variables = {
            "title": notification.title,
            "message": notification.message,
            "url": notification.url or "",
            "watch": notification.watch,
            "repository": notification.repository,
            "instruction": notification.instruction,
            "event": notification.event,
        }
        try:
            if self.entities:
                message = notification.message
                if notification.url:
                    message = f"{message}\n{notification.url}"
                await self.hass.services.async_call(
                    "notify",
                    "send_message",
                    {"entity_id": self.entities, "title": notification.title, "message": message},
                    blocking=True,
                )
            if self.script is not None:
                await self.script.async_run(variables, Context())
        except Exception as err:
            self.errors += 1
            self.last_error = f"{type(err).__name__}: {err}"
            _LOGGER.warning("GitHub Watch: notification failed: %s", err)
            return
        self.sent += 1
