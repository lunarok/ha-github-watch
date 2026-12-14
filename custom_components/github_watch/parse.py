"""Parse what the user types: ``owner/repo``, ``owner/repo#123`` or a GitHub URL."""

from __future__ import annotations

from dataclasses import dataclass
import re

_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
_REPO = r"[A-Za-z0-9._-]{1,100}"
_URL_PREFIX = r"(?:https?://)?(?:www\.)?github\.com/"
_REPOSITORY = re.compile(rf"^(?:{_URL_PREFIX})?(?P<owner>{_NAME})/(?P<repo>{_REPO}?)(?:\.git)?/?$")
_REPOSITORY_URL = re.compile(rf"^{_URL_PREFIX}(?P<owner>{_NAME})/(?P<repo>{_REPO}?)(?:[/?#].*)?$")
_ISSUE = re.compile(rf"^(?P<owner>{_NAME})/(?P<repo>{_REPO}?)\s*#\s*(?P<number>\d+)$")
_ISSUE_URL = re.compile(
    rf"^{_URL_PREFIX}(?P<owner>{_NAME})/(?P<repo>{_REPO}?)/"
    r"(?P<kind>issues|pull)/(?P<number>\d+)(?:[/?#].*)?$"
)


@dataclass(frozen=True, slots=True)
class IssueRef:
    """An issue or pull request of a repository."""

    repository: str
    number: int

    def __str__(self) -> str:
        """Return ``owner/repo#number``."""
        return f"{self.repository}#{self.number}"


def parse_repository(text: str) -> str | None:
    """Return ``owner/repo`` from ``owner/repo`` or a URL of the repository."""
    text = text.strip()
    match = _REPOSITORY.match(text) or _REPOSITORY_URL.match(text)
    if match is None or match["repo"] in {".", ".."}:
        return None
    return f"{match['owner']}/{match['repo'].removesuffix('.git')}"


def parse_issue(text: str) -> IssueRef | None:
    """Return the issue or pull request of ``owner/repo#123`` or of its URL."""
    text = text.strip()
    match = _ISSUE.match(text) or _ISSUE_URL.match(text)
    if match is None or int(match["number"]) == 0:
        return None
    return IssueRef(f"{match['owner']}/{match['repo']}", int(match["number"]))
