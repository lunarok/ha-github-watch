"""Edge cases of the registry client: tokens, errors and unusual manifests."""

from __future__ import annotations

import hashlib
from http import HTTPStatus

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.github_watch.api import GitHubConnectionError, GitHubNotFoundError
from custom_components.github_watch.parse import ImageRef, parse_image
from custom_components.github_watch.registry import (
    RegistryClient,
    _pick_platform,
    short_digest,
)

from .const import DIGEST_1, IMAGE, REGISTRY_URL, TOKEN_URL

MANIFEST_URL = f"{REGISTRY_URL}/manifests/stable"
CONFIG_DIGEST = "sha256:" + "c" * 64
HUB = "https://registry-1.docker.io/v2/library/nginx"
HUB_TAGS = "https://hub.docker.com/v2/namespaces/library/repositories/nginx/tags"


def _image(text: str = IMAGE) -> ImageRef:
    image = parse_image(text)
    assert image is not None
    return image


def _client(hass: HomeAssistant) -> RegistryClient:
    return RegistryClient(async_get_clientsession(hass))


@pytest.mark.parametrize(
    "challenge",
    [
        'Basic realm="registry"',
        'Bearer service="ghcr.io"',
    ],
)
async def test_unusable_challenge(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, challenge: str
) -> None:
    """A challenge without a Bearer realm gets no token: the image is not found."""
    aioclient_mock.head(
        MANIFEST_URL,
        status=HTTPStatus.UNAUTHORIZED,
        headers={"WWW-Authenticate": challenge},
    )
    with pytest.raises(GitHubNotFoundError):
        await _client(hass).get_digest(_image())
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize(
    "token_answer",
    [
        {"status": HTTPStatus.FORBIDDEN},
        {"json": {"expires_in": 300}},
    ],
)
async def test_token_refused(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, token_answer: dict
) -> None:
    """A token service that refuses, or sends no token, leaves the image not found."""
    aioclient_mock.head(
        MANIFEST_URL,
        status=HTTPStatus.UNAUTHORIZED,
        headers={"WWW-Authenticate": f'Bearer realm="{TOKEN_URL}"'},
    )
    aioclient_mock.get(TOKEN_URL, **token_answer)
    with pytest.raises(GitHubNotFoundError):
        await _client(hass).get_digest(_image())
    # No service in the challenge: none in the query.
    assert "service" not in aioclient_mock.mock_calls[1][1].query


async def test_token_service_unreachable(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.head(
        MANIFEST_URL,
        status=HTTPStatus.UNAUTHORIZED,
        headers={"WWW-Authenticate": f'Bearer realm="{TOKEN_URL}"'},
    )
    aioclient_mock.get(TOKEN_URL, exc=aiohttp.ClientError("down"))
    with pytest.raises(GitHubConnectionError):
        await _client(hass).get_digest(_image())


async def test_registry_unreachable_or_failing(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    client = _client(hass)
    aioclient_mock.head(MANIFEST_URL, exc=TimeoutError())
    with pytest.raises(GitHubConnectionError, match="Cannot reach"):
        await client.get_digest(_image())
    aioclient_mock.clear_requests()
    aioclient_mock.head(MANIFEST_URL, status=HTTPStatus.BAD_GATEWAY)
    with pytest.raises(GitHubConnectionError, match="502"):
        await client.get_digest(_image())


async def test_digest_from_the_manifest(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without a digest header, the digest is the hash of the manifest."""
    aioclient_mock.head(MANIFEST_URL)
    aioclient_mock.get(MANIFEST_URL, text='{"schemaVersion":2}')
    digest = await _client(hass).get_digest(_image())
    assert digest == "sha256:" + hashlib.sha256(b'{"schemaVersion":2}').hexdigest()


async def test_labels_not_readable(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A manifest that is not JSON only hides the version."""
    aioclient_mock.get(f"{REGISTRY_URL}/manifests/{DIGEST_1}", text="not json")
    info = await _client(hass).get_info(_image(), DIGEST_1)
    assert info.digest == DIGEST_1
    assert info.version is None
    assert info.source is None


async def test_index_without_image_and_manifest_without_config(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The annotations are kept when no configuration can be read."""
    client = _client(hass)
    aioclient_mock.get(
        f"{REGISTRY_URL}/manifests/{DIGEST_1}",
        json={
            "annotations": {"org.opencontainers.image.version": "2.0.0"},
            "manifests": [{"digest": "sha256:" + "f" * 64, "platform": {"os": "unknown"}}],
        },
    )
    assert (await client.get_info(_image(), DIGEST_1)).version == "2.0.0"
    aioclient_mock.clear_requests()
    aioclient_mock.get(
        f"{REGISTRY_URL}/manifests/{DIGEST_1}",
        json={
            "annotations": {
                "org.opencontainers.image.version": "stable",
                "org.opencontainers.image.source": "https://gitlab.com/octo-org/example",
            }
        },
    )
    info = await client.get_info(_image(), DIGEST_1)
    # The tag itself is no version, and only a GitHub source is kept.
    assert info.version is None
    assert info.source is None


@pytest.mark.parametrize(
    "tags_answer",
    [
        {"status": HTTPStatus.TOO_MANY_REQUESTS},
        {"exc": aiohttp.ClientError("down")},
        {"json": {"results": [{"name": "mainline", "digest": DIGEST_1}]}},
    ],
)
async def test_docker_hub_tags_give_no_version(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, tags_answer: dict
) -> None:
    aioclient_mock.get(f"{HUB}/manifests/{DIGEST_1}", json={"config": {"digest": CONFIG_DIGEST}})
    aioclient_mock.get(f"{HUB}/blobs/{CONFIG_DIGEST}", json={"config": {}})
    aioclient_mock.get(HUB_TAGS, **tags_answer)
    info = await _client(hass).get_info(_image("nginx"), DIGEST_1)
    assert info.version is None


def test_pick_platform() -> None:
    other = {"digest": "sha256:1", "platform": {"os": "windows", "architecture": "amd64"}}
    assert _pick_platform([other]) == "sha256:1"
    assert _pick_platform([{"digest": "sha256:2"}]) is None
    assert _pick_platform([]) is None


def test_short_digest() -> None:
    assert short_digest(None) is None
    assert short_digest("sha256:" + "0123456789abcdef" * 4) == "sha256:0123456789ab"
    assert short_digest("0123456789abcdef0123456789") == "0123456789abcdef012"
