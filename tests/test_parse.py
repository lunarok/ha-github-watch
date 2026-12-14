"""Tests of the parsing of repositories and issues."""

from __future__ import annotations

import pytest

from custom_components.github_watch.parse import IssueRef, parse_issue, parse_repository


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("octo-org/example", "octo-org/example"),
        ("  octo-org/example.js ", "octo-org/example.js"),
        ("https://github.com/octo-org/example", "octo-org/example"),
        ("https://github.com/octo-org/example/", "octo-org/example"),
        ("github.com/octo-org/example.git", "octo-org/example"),
        ("https://github.com/octo-org/example/releases/tag/v1.0", "octo-org/example"),
        ("https://www.github.com/octo-org/example?tab=readme", "octo-org/example"),
        ("octo-org", None),
        ("octo-org/", None),
        ("octo org/example", None),
        ("https://example.com/octo-org/example", None),
        ("octo-org/..", None),
    ],
)
def test_parse_repository(text: str, expected: str | None) -> None:
    assert parse_repository(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("octo-org/example#12", IssueRef("octo-org/example", 12)),
        ("octo-org/example #12", IssueRef("octo-org/example", 12)),
        ("https://github.com/octo-org/example/issues/12", IssueRef("octo-org/example", 12)),
        (
            "https://github.com/octo-org/example/pull/7/files#diff",
            IssueRef("octo-org/example", 7),
        ),
        ("github.com/octo-org/example/issues/3#issuecomment-1", IssueRef("octo-org/example", 3)),
        ("octo-org/example", None),
        ("octo-org/example#0", None),
        ("octo-org/example#abc", None),
        ("https://github.com/octo-org/example/discussions/3", None),
    ],
)
def test_parse_issue(text: str, expected: IssueRef | None) -> None:
    assert parse_issue(text) == expected


def test_issue_ref_str() -> None:
    assert str(IssueRef("octo-org/example", 5)) == "octo-org/example#5"
