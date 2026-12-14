"""Serve the Lovelace card and load it in the frontend, without a resource to add."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CARD_FILE = "github-watch-card.js"
CARD_PATH = Path(__file__).parent / "frontend" / CARD_FILE
URL_BASE = f"/{DOMAIN}_static"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


async def async_register_card(hass: HomeAssistant) -> str | None:
    """Serve the card at a URL that changes with its content, and load it.

    The hash in the URL makes the browser load the new card after an update,
    instead of the one in its cache. Return the URL, or ``None`` without a
    frontend (for example in a minimal setup).
    """
    if getattr(hass, "http", None) is None or "frontend" not in hass.config.components:
        _LOGGER.debug("No frontend: the GitHub Watch card is not loaded")
        return None
    digest = await hass.async_add_executor_job(_digest, CARD_PATH)
    url = f"{URL_BASE}/{digest}/{CARD_FILE}"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(CARD_PATH), cache_headers=True)]
    )
    add_extra_js_url(hass, url)
    return url
