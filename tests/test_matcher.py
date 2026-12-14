"""Tests of the search of keywords in release notes."""

from __future__ import annotations

import pytest

from custom_components.github_watch.matcher import InvalidPatternError, build_pattern, search

# The kind of expression used to find a detector model and an accelerator
# mentioned on the same line, in either order.
REGEX = r"yolo[^\n]{0,120}(coral|edge ?tpu|edgetpu)|(coral|edge ?tpu|edgetpu)[^\n]{0,120}yolo"


def test_keywords() -> None:
    pattern = build_pattern(["edge", "Edge TPU", " "], None, case_sensitive=False)
    assert pattern is not None
    found = search(pattern, "Support for the edge tpu detector")
    assert found is not None
    assert found.text == "edge tpu"


def test_case_sensitive() -> None:
    pattern = build_pattern(["YOLO"], None, case_sensitive=True)
    assert pattern is not None
    assert search(pattern, "yolo") is None
    assert search(pattern, "YOLO") is not None


def test_regex_wins_over_keywords() -> None:
    pattern = build_pattern(["nothing"], REGEX, case_sensitive=False)
    assert pattern is not None
    assert search(pattern, "- Add YOLOv9 models for the Coral detector") is not None
    assert search(pattern, "- Add EdgeTPU support to the YOLO detector") is not None
    assert search(pattern, "- YOLO\n- Coral") is None


def test_nothing_to_search() -> None:
    assert build_pattern([], "  ", case_sensitive=False) is None
    assert build_pattern(None, None, case_sensitive=False) is None


def test_invalid_regex() -> None:
    with pytest.raises(InvalidPatternError):
        build_pattern(None, "(unclosed", case_sensitive=False)


def test_excerpt() -> None:
    pattern = build_pattern(["needle"], None, case_sensitive=False)
    assert pattern is not None
    text = "a" * 500 + " needle " + "b" * 500
    found = search(pattern, text)
    assert found is not None
    assert found.excerpt.startswith("…")
    assert found.excerpt.endswith("…")
    assert "needle" in found.excerpt
    assert len(found.excerpt) <= 202
    short = search(pattern, "the needle")
    assert short is not None
    assert short.excerpt == "the needle"
    assert search(pattern, None) is None
    assert search(pattern, "") is None
