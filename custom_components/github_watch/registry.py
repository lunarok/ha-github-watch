"""Small client of container registries (OCI Distribution API), without account.

What it reads, for an image at a tag (``ghcr.io/owner/name:stable``):

- the **digest** of the tag, with a ``HEAD`` request on its manifest. Docker
  Hub does not count ``HEAD`` requests in its pull limit, so checking often
  costs nothing; the other requests are only sent when the digest changed;
- the **version** published under that tag, and the **GitHub repository** it
  is built from: the OCI annotations of the manifest, else the labels of the
  image configuration (``org.opencontainers.image.version`` and
  ``org.opencontainers.image.source``). On Docker Hub, when the image has no
  version label, the version is the most precise other tag that has the same
  digest (``latest`` → ``1.27.3``).

Registries ask for an anonymous token (``WWW-Authenticate: Bearer``); it is
requested on the first ``401`` and kept until it expires. Private images are
not supported.

The errors are those of the GitHub client, so a watch handles both alike.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import json
import logging
import re
import time
from typing import Any

import aiohttp

from .api import (
    USER_AGENT,
    GitHubConnectionError,
    GitHubNotFoundError,
    GitHubRateLimitError,
)
from .parse import ImageRef, parse_repository

_LOGGER = logging.getLogger(__name__)

TIMEOUT = aiohttp.ClientTimeout(total=30)
MANIFEST_TYPES = ", ".join(
    (
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    )
)
LABEL_VERSION = "org.opencontainers.image.version"
LABEL_SOURCE = "org.opencontainers.image.source"
LABEL_REVISION = "org.opencontainers.image.revision"
LABEL_CREATED = "org.opencontainers.image.created"
HUB_TAGS_URL = "https://hub.docker.com/v2/namespaces/{namespace}/repositories/{name}/tags"
# Tags of Docker Hub read to find the version of a digest (most recent first).
HUB_TAGS_PAGE = 50
# Platform whose configuration is read when the image is multi-platform.
PREFERRED_PLATFORMS = (("linux", "amd64"), ("linux", "arm64"))
_CHALLENGE = re.compile(r'(\w+)="([^"]*)"')
_DIGITS = re.compile(r"\d")


@dataclass(slots=True)
class ImageInfo:
    """What is known of the image published under a tag."""

    digest: str
    version: str | None = None
    source: str | None = None
    revision: str | None = None
    created: str | None = None


@dataclass(slots=True)
class _Token:
    value: str
    expires: float


def short_digest(digest: str | None) -> str | None:
    """Return ``sha256:0123456789ab`` (12 hexadecimal digits), as Docker shows it."""
    if not digest:
        return None
    algorithm, _, value = digest.partition(":")
    return f"{algorithm}:{value[:12]}" if value else digest[:19]


def _specificity(tag: str) -> tuple[int, int]:
    """Rank the tags of one digest: ``1.27.3`` before ``1.27`` before ``1``."""
    return (tag.count(".") + tag.count("-"), len(tag))


class RegistryClient:
    """Read-only, anonymous client of container registries."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Use the session of Home Assistant."""
        self._session = session
        self._tokens: dict[tuple[str, str], _Token] = {}
        self._lock = asyncio.Lock()
        self.requests = 0
        # Pull limit of Docker Hub, from the headers of its last answer.
        self.docker_hub_remaining: int | None = None
        self.docker_hub_limit: int | None = None

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------

    def _read_limit(self, image: ImageRef, headers: Any) -> None:
        if not image.is_docker_hub:
            return
        for name, attribute in (
            ("ratelimit-remaining", "docker_hub_remaining"),
            ("ratelimit-limit", "docker_hub_limit"),
        ):
            if (value := headers.get(name)) is not None:
                with contextlib.suppress(ValueError):
                    setattr(self, attribute, int(value.split(";", 1)[0]))

    async def _async_token(self, image: ImageRef, challenge: str) -> str | None:
        """Ask the token service named in ``WWW-Authenticate`` for a pull token."""
        scheme, _, params = challenge.partition(" ")
        if scheme.lower() != "bearer":
            return None
        values = dict(_CHALLENGE.findall(params))
        if not (realm := values.get("realm")):
            return None
        query = {"scope": f"repository:{image.repository}:pull"}
        if service := values.get("service"):
            query["service"] = service
        try:
            async with self._session.get(
                realm, params=query, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT
            ) as response:
                self.requests += 1
                if response.status >= 400:
                    return None
                data = await response.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise GitHubConnectionError(f"Cannot reach {realm}: {err}") from err
        token = (data or {}).get("token") or (data or {}).get("access_token")
        if not token:
            return None
        expires_in = int((data or {}).get("expires_in") or 300)
        self._tokens[(image.registry, image.repository)] = _Token(
            token, time.monotonic() + max(expires_in - 30, 30)
        )
        return token

    async def _async_request(
        self, method: str, image: ImageRef, path: str, accept: str | None = None
    ) -> tuple[aiohttp.ClientResponse, bytes]:
        """Send a request to the registry, with a token when it asks for one."""
        url = f"https://{image.registry}/v2/{image.repository}/{path}"
        key = (image.registry, image.repository)
        for attempt in range(2):
            headers = {"User-Agent": USER_AGENT}
            if accept:
                headers["Accept"] = accept
            if (token := self._tokens.get(key)) and token.expires > time.monotonic():
                headers["Authorization"] = f"Bearer {token.value}"
            try:
                async with self._session.request(
                    method, url, headers=headers, timeout=TIMEOUT
                ) as response:
                    self.requests += 1
                    self._read_limit(image, response.headers)
                    body = b"" if method == "HEAD" else await response.read()
                    challenge = response.headers.get("WWW-Authenticate", "")
            except (TimeoutError, aiohttp.ClientError) as err:
                raise GitHubConnectionError(f"Cannot reach {image.registry}: {err}") from err
            if response.status == 401 and attempt == 0 and challenge:
                self._tokens.pop(key, None)
                if await self._async_token(image, challenge):
                    continue
            break
        if response.status in (401, 403, 404):
            # Without an account, a private image answers like a missing one.
            raise GitHubNotFoundError(f"{image.name} ({response.status})")
        if response.status == 429:
            retry = response.headers.get("Retry-After")
            seconds = int(retry) if retry and retry.isdigit() else 3600
            raise GitHubRateLimitError(datetime.now(UTC) + timedelta(seconds=seconds))
        if response.status >= 400:
            raise GitHubConnectionError(
                f"{image.registry} answered {response.status} for {image.name}"
            )
        return response, body

    async def _async_json(self, image: ImageRef, path: str, accept: str | None = None) -> Any:
        _, body = await self._async_request("GET", image, path, accept)
        try:
            return json.loads(body)
        except ValueError as err:
            raise GitHubConnectionError(f"{image.registry} sent no JSON for {path}") from err

    # ------------------------------------------------------------------
    # Image
    # ------------------------------------------------------------------

    async def get_digest(self, image: ImageRef) -> str:
        """Return the digest of the tag (``HEAD``: free on Docker Hub)."""
        async with self._lock:
            response, _ = await self._async_request(
                "HEAD", image, f"manifests/{image.tag}", MANIFEST_TYPES
            )
            if digest := response.headers.get("Docker-Content-Digest"):
                return digest
            # Some registries only send the digest with the manifest itself.
            _, body = await self._async_request(
                "GET", image, f"manifests/{image.tag}", MANIFEST_TYPES
            )
            return f"sha256:{hashlib.sha256(body).hexdigest()}"

    async def get_info(self, image: ImageRef, digest: str) -> ImageInfo:
        """Return the version and the source of the image of a digest."""
        info = ImageInfo(digest=digest)
        async with self._lock:
            try:
                labels = await self._async_labels(image, digest)
            except GitHubConnectionError as err:
                # The digest is known: a missing configuration only hides the version.
                _LOGGER.debug("%s: labels not read: %s", image, err)
                labels = {}
            version = (labels.get(LABEL_VERSION) or "").strip()
            if version and version != image.tag:
                info.version = version
            source = labels.get(LABEL_SOURCE) or ""
            info.source = parse_repository(source) if "github.com" in source else None
            info.revision = labels.get(LABEL_REVISION) or None
            info.created = labels.get(LABEL_CREATED) or None
            if info.version is None and image.is_docker_hub:
                try:
                    info.version = await self._async_hub_version(image, digest)
                except GitHubConnectionError as err:
                    _LOGGER.debug("%s: tags of Docker Hub not read: %s", image, err)
        return info

    async def _async_labels(self, image: ImageRef, digest: str) -> dict[str, str]:
        """Annotations of the manifest, completed by the labels of the configuration."""
        manifest = await self._async_json(image, f"manifests/{digest}", MANIFEST_TYPES)
        labels: dict[str, str] = dict(manifest.get("annotations") or {})
        if "manifests" in manifest:
            platform_digest = _pick_platform(manifest["manifests"])
            if platform_digest is None:
                return labels
            manifest = await self._async_json(image, f"manifests/{platform_digest}", MANIFEST_TYPES)
            labels = {**(manifest.get("annotations") or {}), **labels}
        config_digest = (manifest.get("config") or {}).get("digest")
        if not config_digest:
            return labels
        config = await self._async_json(image, f"blobs/{config_digest}")
        image_labels = (config.get("config") or {}).get("Labels") or {}
        # Annotations of the index win: they describe the whole image.
        return {**image_labels, **labels}

    async def _async_hub_version(self, image: ImageRef, digest: str) -> str | None:
        """Most precise other tag of Docker Hub with the same digest."""
        namespace, _, name = image.repository.partition("/")
        url = HUB_TAGS_URL.format(namespace=namespace, name=name)
        params = {"page_size": HUB_TAGS_PAGE, "ordering": "last_updated"}
        try:
            async with self._session.get(
                url, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT
            ) as response:
                self.requests += 1
                if response.status >= 400:
                    return None
                data = await response.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise GitHubConnectionError(f"Cannot reach Docker Hub: {err}") from err
        tags = [
            result["name"]
            for result in (data or {}).get("results") or []
            if result.get("digest") == digest
            and result.get("name") not in (None, image.tag)
            and _DIGITS.search(result["name"])
        ]
        return max(tags, key=_specificity) if tags else None


def _pick_platform(manifests: list[dict[str, Any]]) -> str | None:
    """Digest of the manifest to read in a multi-platform index."""
    images = [
        manifest
        for manifest in manifests
        if (manifest.get("platform") or {}).get("os") not in (None, "unknown")
    ]
    for os_name, architecture in PREFERRED_PLATFORMS:
        for manifest in images:
            platform = manifest.get("platform") or {}
            if platform.get("os") == os_name and platform.get("architecture") == architecture:
                return manifest.get("digest")
    return images[0].get("digest") if images else None
