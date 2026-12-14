"""Every label is translated, and the brand files are there."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.github_watch.const import ISSUE_STATES, SUBENTRY_TYPES
from custom_components.github_watch.sensor import SENSORS

INTEGRATION = Path(__file__).parent.parent / "custom_components" / "github_watch"


def _load(name: str) -> dict:
    return json.loads((INTEGRATION / name).read_text(encoding="utf-8"))


def _keys(data: dict, prefix: str = "") -> set[str]:
    keys = set()
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        keys |= _keys(value, path) if isinstance(value, dict) else {path}
    return keys


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_same_keys_as_strings(lang: str) -> None:
    assert _keys(_load(f"translations/{lang}.json")) == _keys(_load("strings.json"))


def test_entities_states_and_watches_are_named() -> None:
    strings = _load("strings.json")
    sensors = strings["entity"]["sensor"]
    assert {d.translation_key for d in SENSORS} | {"rate_limit_remaining"} == set(sensors)
    assert set(sensors["issue_state"]["state"]) == set(ISSUE_STATES)
    assert set(strings["config_subentries"]) == set(SUBENTRY_TYPES)
    assert set(strings["entity"]["binary_sensor"]) == {"keyword_found"}


def test_icons_match_entities() -> None:
    icons = _load("icons.json")
    strings = _load("strings.json")
    for platform in ("sensor", "binary_sensor"):
        assert set(icons["entity"][platform]) == set(strings["entity"][platform])
    assert set(icons["services"]) == set(strings["services"])


@pytest.mark.parametrize(
    ("name", "size"),
    [
        ("icon.png", (256, 256)),
        ("icon@2x.png", (512, 512)),
        ("logo.png", None),
        ("logo@2x.png", None),
        ("dark_logo.png", None),
        ("dark_logo@2x.png", None),
    ],
)
def test_brand(name: str, size: tuple[int, int] | None) -> None:
    data = (INTEGRATION / "brand" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    if size is not None:
        width = int.from_bytes(data[16:20], "big")
        height = int.from_bytes(data[20:24], "big")
        assert (width, height) == size
