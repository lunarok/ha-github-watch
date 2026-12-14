"""State of the watches kept in the storage of Home Assistant.

For each watch (subentry), the last state seen on GitHub: last tag, state of
the issue, keyword found... It survives a restart, so that nothing is
notified twice, and holds what the Lovelace card will need: whether a change
is still "to do" (``pending``) and when it was acknowledged.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_VERSION = 1
SAVE_DELAY = 10


class WatchStore:
    """Persisted state of every watch, by subentry ID."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the store (load it with :meth:`async_load`)."""
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.state")
        self._data: dict[str, dict[str, Any]] = {}

    async def async_load(self, subentry_ids: Iterable[str]) -> None:
        """Load the state and forget the watches that were removed."""
        stored = await self._store.async_load() or {}
        watches = stored.get("watches", {})
        keep = set(subentry_ids)
        self._data = {key: value for key, value in watches.items() if key in keep}
        if len(self._data) != len(watches):
            self._schedule_save()

    def get(self, subentry_id: str) -> dict[str, Any] | None:
        """Return the state of a watch (a copy), or ``None`` before its first check."""
        state = self._data.get(subentry_id)
        return dict(state) if state is not None else None

    def set(self, subentry_id: str, state: dict[str, Any]) -> None:
        """Replace the state of a watch and save it soon."""
        self._data[subentry_id] = dict(state)
        self._schedule_save()

    def as_dict(self) -> dict[str, dict[str, Any]]:
        """Return every state (for the diagnostics)."""
        return {key: dict(value) for key, value in self._data.items()}

    def _schedule_save(self) -> None:
        self._store.async_delay_save(lambda: {"watches": self._data}, SAVE_DELAY)

    async def async_save_now(self) -> None:
        """Write the state at once (when the entry is unloaded)."""
        await self._store.async_save({"watches": self._data})
