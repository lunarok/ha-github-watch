"""Tests of the scripts of the CI (.github/scripts)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).parent.parent / ".github" / "scripts"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


pr_text = _load("pr_text")
check_version = _load("check_version")
update_changelog = _load("update_changelog")

GOOD_BODY = """<!-- template comment -->

## English

### New

- Watch the latest release of a repository.

### Breaking changes

- None

## Français

### Nouveautés

- Suivre la dernière version d'un dépôt.

### Changements cassants

- Aucun
"""


def test_good_pr() -> None:
    assert pr_text.check("Add the release watch", GOOD_BODY, ["Add the release watch"]) == []


def test_template_left_empty() -> None:
    template = (Path(__file__).parent.parent / ".github" / "pull_request_template.md").read_text()
    errors = pr_text.check("Title", template, [])
    assert any("English" in error for error in errors)
    assert any("Français" in error for error in errors)


def test_missing_section() -> None:
    body = GOOD_BODY.split("## Français", maxsplit=1)[0]
    assert pr_text.check("Title", body, []) == [
        'The PR body has no "## Français" section (see the PR template).'
    ]


@pytest.mark.parametrize(
    ("title", "body", "commits"),
    [
        ("See claude.ai/code/x", GOOD_BODY, []),
        ("Title", GOOD_BODY + "\nhttps://claude.ai/chat/abc\n", []),
        ("Title", GOOD_BODY, ["Fix\n\nClaude-Session: https://example.com/x"]),
        ("Title", GOOD_BODY, ["Fix\n\nSee https://CLAUDE.AI/x"]),
    ],
)
def test_claude_links_refused(title: str, body: str, commits: list[str]) -> None:
    assert len(pr_text.check(title, body, commits)) == 1


def test_co_author_is_allowed() -> None:
    commit = "Fix\n\nCo-Authored-By: Someone <noreply@example.com>"
    assert pr_text.check("Title", GOOD_BODY, [commit]) == []


def test_notes() -> None:
    notes = pr_text.notes(GOOD_BODY)
    assert notes.startswith("## English\n\n### New\n\n- Watch the latest release")
    assert "## Français\n\n### Nouveautés" in notes
    assert "template comment" not in notes


@pytest.mark.parametrize(
    ("version", "tags", "ok"),
    [
        ("0.0.1", [], True),
        ("0.0.2", ["v0.0.1"], True),
        ("0.0.1", ["v0.0.1"], False),
        ("0.0.9", ["v0.0.1", "v0.0.10"], False),
        ("0.1.0", ["v0.1.0-beta.1"], True),
        ("0.1.0-beta.2", ["v0.1.0-beta.10"], False),
        ("1.0", ["v0.0.1"], False),
    ],
)
def test_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str, tags: list[str], ok: bool
) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(f'{{"version": "{version}"}}')
    monkeypatch.setattr(check_version, "MANIFEST", manifest)
    # An empty list of tags means "no release yet": pass a tag that is not a version.
    assert (check_version.main(tags or ["not-a-version"]) == 0) is ok


def test_changelog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Changelog\n\nIntro.\n")
    monkeypatch.setattr(update_changelog, "CHANGELOG", changelog)
    notes = tmp_path / "notes.md"
    notes.write_text("## English\n\n- One\n\n## Français\n\n- Un\n")
    assert update_changelog.main(["v0.0.1", "2026-12-14", str(notes)]) == 0
    notes.write_text("## English\n\n- Two\n\n## Français\n\n- Deux\n")
    assert update_changelog.main(["v0.0.2", "2026-12-15", str(notes)]) == 0
    assert update_changelog.main(["v0.0.2", "2026-12-15", str(notes)]) == 0
    text = changelog.read_text()
    assert text.index("## v0.0.2") < text.index("## v0.0.1")
    assert text.count("## v0.0.2") == 1
    assert "### English\n\n- Two" in text
    assert text.startswith("# Changelog\n\nIntro.\n\n## v0.0.2 (2026-12-15)")
