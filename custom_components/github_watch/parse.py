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


DOCKER_HUB = "registry-1.docker.io"
_DOCKER_HUB_ALIASES = {
    "docker.io",
    "index.docker.io",
    "registry-1.docker.io",
    "registry.hub.docker.com",
}
_IMAGE_PATH = re.compile(
    r"^[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*(?:/[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*)*$"
)
_IMAGE_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")
_REGISTRY = re.compile(r"^[A-Za-z0-9.-]+(?::\d+)?$")


@dataclass(frozen=True, slots=True)
class ImageRef:
    """An image of a container registry, at a tag."""

    registry: str
    repository: str
    tag: str

    @property
    def is_docker_hub(self) -> bool:
        """Tell whether the image is on Docker Hub."""
        return self.registry == DOCKER_HUB

    @property
    def name(self) -> str:
        """Image without its tag, as ``docker pull`` takes it (short on Docker Hub)."""
        if self.is_docker_hub:
            return self.repository.removeprefix("library/")
        return f"{self.registry}/{self.repository}"

    def __str__(self) -> str:
        """Return ``name:tag``."""
        return f"{self.name}:{self.tag}"


def parse_image(text: str) -> ImageRef | None:
    """Return the image of ``nginx``, ``owner/name:tag`` or ``ghcr.io/owner/name:tag``.

    Without a tag the image is ``latest``. A digest (``@sha256:...``) is refused:
    it never changes, there is nothing to watch.
    """
    text = text.strip().removeprefix("https://").removeprefix("http://")
    if not text or "@" in text or any(char.isspace() for char in text):
        return None
    registry = DOCKER_HUB
    first, _, rest = text.partition("/")
    if rest and ("." in first or ":" in first or first == "localhost"):
        if not _REGISTRY.match(first):
            return None
        registry = DOCKER_HUB if first.lower() in _DOCKER_HUB_ALIASES else first.lower()
        text = rest
    path, tag = text, "latest"
    last_slash = text.rfind("/")
    if (colon := text.rfind(":")) > last_slash:
        path, tag = text[:colon], text[colon + 1 :]
    if not _IMAGE_PATH.match(path) or not _IMAGE_TAG.match(tag):
        return None
    if registry == DOCKER_HUB and "/" not in path:
        path = f"library/{path}"
    return ImageRef(registry, path, tag)
