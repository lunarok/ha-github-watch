"""Checks on the text of a pull request, and release notes taken from it.

check:  PR_TITLE, PR_BODY and COMMITS_FILE (one message per record, separated by
        NUL bytes) must not link a Claude conversation, and the body must have
        non-empty "## English" and "## Français" sections.
notes:  print the release notes (both sections) of PR_BODY.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import sys

SECTIONS = ("English", "Français")
FORBIDDEN = (
    (re.compile(r"claude\.ai", re.IGNORECASE), "a claude.ai link"),
    (re.compile(r"^\s*Claude-Session:", re.IGNORECASE | re.MULTILINE), "a Claude-Session line"),
)
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# Lines that carry no information: list markers, placeholders, sub-headings.
EMPTY_LINE = re.compile(r"^\s*(?:[-*+]\s*)?(?:_?none_?|_?aucun[e]?_?|n/?a|-|\.\.\.|…)?\s*$", re.I)


def sections(body: str) -> dict[str, str]:
    """Return the text under each level-2 heading."""
    found: dict[str, str] = {}
    current: str | None = None
    for line in COMMENT.sub("", body).splitlines():
        if heading := re.match(r"^##\s+(.+?)\s*#*\s*$", line):
            current = heading.group(1)
            found[current] = ""
        elif current is not None:
            found[current] += line + "\n"
    return found


def has_content(text: str) -> bool:
    """Tell whether a section says something beyond its sub-headings."""
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if not EMPTY_LINE.match(line):
            return True
    return False


def check(title: str, body: str, commits: list[str]) -> list[str]:
    errors = []
    texts = [("title", title), ("body", body)]
    texts += [(f"commit {index + 1}", message) for index, message in enumerate(commits)]
    for where, text in texts:
        for pattern, label in FORBIDDEN:
            if pattern.search(text):
                errors.append(f"The PR {where} contains {label}: remove it.")
    found = sections(body)
    for name in SECTIONS:
        if name not in found:
            errors.append(f'The PR body has no "## {name}" section (see the PR template).')
        elif not has_content(found[name]):
            errors.append(f'The "## {name}" section of the PR body is empty.')
    return errors


def notes(body: str) -> str:
    found = sections(body)
    parts = []
    for name in SECTIONS:
        text = found.get(name, "").strip()
        if text:
            parts.append(f"## {name}\n\n{text}")
    return "\n\n".join(parts) + "\n"


def main(argv: list[str]) -> int:
    body = os.environ.get("PR_BODY", "")
    if argv[:1] == ["notes"]:
        sys.stdout.write(notes(body))
        return 0
    commits_file = os.environ.get("COMMITS_FILE")
    commits = (
        [c for c in Path(commits_file).read_text(encoding="utf-8").split("\0") if c.strip()]
        if commits_file
        else []
    )
    errors = check(os.environ.get("PR_TITLE", ""), body, commits)
    for error in errors:
        print(f"::error::{error}")
    if not errors:
        print("PR title, body and commits are fine")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
