"""Tests of the image watch: parsing, registry client, watch, form and action."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Any

from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator
from yarl import URL

from custom_components.github_watch.api import GitHubNotFoundError, GitHubRateLimitError
from custom_components.github_watch.const import DOMAIN, EVENT_NEW_IMAGE
from custom_components.github_watch.parse import DOCKER_HUB, ImageRef, parse_image
from custom_components.github_watch.registry import RegistryClient, short_digest

from .conftest import watch
from .const import (
    ANONYMOUS_RATE_LIMIT,
    DIGEST_1,
    DIGEST_2,
    IMAGE,
    RATE_LIMIT_URL,
    REGISTRY_URL,
    REPO_URL,
    REPOSITORY,
    TOKEN_URL,
)

MakeEntry = Callable[..., Awaitable[MockConfigEntry]]
MANIFEST_URL = f"{REGISTRY_URL}/manifests/stable"
CONFIG_DIGEST = "sha256:" + "c" * 64
AMD64_DIGEST = "sha256:" + "a" * 64


def _index(digest: str) -> dict[str, Any]:
    return {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"digest": "sha256:" + "f" * 64, "platform": {"os": "unknown", "architecture": "x"}},
            {"digest": "sha256:" + "b" * 64, "platform": {"os": "linux", "architecture": "arm64"}},
            {"digest": AMD64_DIGEST, "platform": {"os": "linux", "architecture": "amd64"}},
        ],
    }


def _mock_image(
    aioclient_mock: AiohttpClientMocker,
    digest: str,
    version: str | None = "1.2.0",
    source: str | None = f"https://github.com/{REPOSITORY}",
) -> None:
    """Mock the registry: a multi-platform image with OCI labels."""
    labels = {}
    if version:
        labels["org.opencontainers.image.version"] = version
    if source:
        labels["org.opencontainers.image.source"] = source
    aioclient_mock.head(MANIFEST_URL, headers={"Docker-Content-Digest": digest})
    aioclient_mock.get(f"{REGISTRY_URL}/manifests/{digest}", json=_index(digest))
    aioclient_mock.get(
        f"{REGISTRY_URL}/manifests/{AMD64_DIGEST}",
        json={"config": {"digest": CONFIG_DIGEST}},
    )
    aioclient_mock.get(
        f"{REGISTRY_URL}/blobs/{CONFIG_DIGEST}",
        json={"config": {"Labels": labels}},
    )


def _reset(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(RATE_LIMIT_URL, json=ANONYMOUS_RATE_LIMIT)


def _sensor(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    subentry_id = next(iter(entry.subentries))
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{subentry_id}_image_version"
    )
    assert entity_id is not None
    return entity_id


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("nginx", ImageRef(DOCKER_HUB, "library/nginx", "latest")),
        ("nginx:1.27", ImageRef(DOCKER_HUB, "library/nginx", "1.27")),
        ("octo-org/example:lts", ImageRef(DOCKER_HUB, "octo-org/example", "lts")),
        ("docker.io/library/nginx", ImageRef(DOCKER_HUB, "library/nginx", "latest")),
        ("ghcr.io/octo-org/example:stable", ImageRef("ghcr.io", "octo-org/example", "stable")),
        ("GHCR.io/octo-org/example", ImageRef("ghcr.io", "octo-org/example", "latest")),
        ("localhost:5000/tools/app:v2", ImageRef("localhost:5000", "tools/app", "v2")),
        ("https://ghcr.io/octo-org/a/b:1", ImageRef("ghcr.io", "octo-org/a/b", "1")),
        ("nginx@sha256:" + "0" * 64, None),
        ("Nginx", None),
        ("nginx:", None),
        ("two words", None),
        ("", None),
    ],
)
def test_parse_image(text: str, expected: ImageRef | None) -> None:
    assert parse_image(text) == expected


def test_image_names() -> None:
    assert str(parse_image("nginx")) == "nginx:latest"
    assert str(parse_image("docker.io/octo-org/example:1")) == "octo-org/example:1"
    assert str(parse_image(IMAGE)) == IMAGE
    assert short_digest(DIGEST_1) == "sha256:111111111111"
    assert short_digest(None) is None


# ---------------------------------------------------------------------------
# Registry client
# ---------------------------------------------------------------------------


async def test_registry_token_and_labels(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A 401 with a Bearer challenge gets an anonymous token, then the labels."""
    calls = {"head": 0}

    async def _head(method: str, url: URL, data: Any) -> AiohttpClientMockResponse:
        calls["head"] += 1
        if calls["head"] == 1:
            return AiohttpClientMockResponse(
                method,
                url,
                status=HTTPStatus.UNAUTHORIZED,
                headers={
                    "WWW-Authenticate": (
                        f'Bearer realm="{TOKEN_URL}",service="ghcr.io",'
                        'scope="repository:octo-org/example:pull"'
                    )
                },
            )
        return AiohttpClientMockResponse(method, url, headers={"Docker-Content-Digest": DIGEST_1})

    aioclient_mock.head(MANIFEST_URL, side_effect=_head)
    aioclient_mock.get(TOKEN_URL, json={"token": "anonymous", "expires_in": 300})
    _mock_image(aioclient_mock, DIGEST_1)
    client = RegistryClient(async_get_clientsession(hass))
    image = parse_image(IMAGE)
    assert image is not None
    assert await client.get_digest(image) == DIGEST_1
    # The retry sends the token.
    method, url, _, headers = aioclient_mock.mock_calls[2]
    assert (method.lower(), url.path) == ("head", "/v2/octo-org/example/manifests/stable")
    assert headers["Authorization"] == "Bearer anonymous"
    token_call = aioclient_mock.mock_calls[1]
    assert token_call[1].query["scope"] == "repository:octo-org/example:pull"
    assert token_call[1].query["service"] == "ghcr.io"
    info = await client.get_info(image, DIGEST_1)
    assert info.version == "1.2.0"
    assert info.source == REPOSITORY
    # The amd64 image is read, not the attestation nor arm64.
    assert any(url.path.endswith(AMD64_DIGEST) for _, url, _, _ in aioclient_mock.mock_calls)


async def test_registry_docker_hub_version_from_tags(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without a version label, Docker Hub gives the most precise tag of the digest."""
    base = "https://registry-1.docker.io/v2/library/nginx"
    aioclient_mock.head(
        f"{base}/manifests/latest",
        headers={"Docker-Content-Digest": DIGEST_1, "ratelimit-remaining": "99;w=3600"},
    )
    aioclient_mock.get(f"{base}/manifests/{DIGEST_1}", json={"config": {"digest": CONFIG_DIGEST}})
    aioclient_mock.get(f"{base}/blobs/{CONFIG_DIGEST}", json={"config": {"Labels": None}})
    aioclient_mock.get(
        "https://hub.docker.com/v2/namespaces/library/repositories/nginx/tags",
        json={
            "results": [
                {"name": "latest", "digest": DIGEST_1},
                {"name": "mainline", "digest": DIGEST_1},
                {"name": "1.27", "digest": DIGEST_1},
                {"name": "1.27.3", "digest": DIGEST_1},
                {"name": "1.26.9", "digest": DIGEST_2},
            ]
        },
    )
    client = RegistryClient(async_get_clientsession(hass))
    image = parse_image("nginx")
    assert image is not None
    assert await client.get_digest(image) == DIGEST_1
    assert client.docker_hub_remaining == 99
    info = await client.get_info(image, DIGEST_1)
    assert info.version == "1.27.3"
    assert info.source is None


async def test_registry_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    client = RegistryClient(async_get_clientsession(hass))
    image = parse_image(IMAGE)
    assert image is not None
    aioclient_mock.head(MANIFEST_URL, status=HTTPStatus.NOT_FOUND)
    with pytest.raises(GitHubNotFoundError):
        await client.get_digest(image)
    aioclient_mock.clear_requests()
    aioclient_mock.head(
        MANIFEST_URL, status=HTTPStatus.TOO_MANY_REQUESTS, headers={"Retry-After": "120"}
    )
    with pytest.raises(GitHubRateLimitError) as err:
        await client.get_digest(image)
    assert err.value.reset is not None


# ---------------------------------------------------------------------------
# Watch
# ---------------------------------------------------------------------------


async def test_image_watch(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    events = async_capture_events(hass, EVENT_NEW_IMAGE)
    _mock_image(aioclient_mock, DIGEST_1, version="1.1.0")
    entry = await make_entry(watch("image"))
    entity_id = _sensor(hass, entry)
    state = hass.states.get(entity_id)
    assert state.state == "1.1.0"
    assert state.attributes["digest"] == DIGEST_1
    assert state.attributes["repository"] == REPOSITORY
    assert state.attributes["url"] == f"https://github.com/{REPOSITORY}/releases"
    assert state.attributes["pending"] is False
    # The first check notifies nothing.
    assert not events
    assert not notify_calls
    # The GitHub API is not used by an image watch.
    assert not any(url.host == "api.github.com" for _, url, *_ in aioclient_mock.mock_calls[1:])

    coordinator = entry.runtime_data.coordinators[next(iter(entry.subentries))]
    # Same digest: only the HEAD request.
    _reset(aioclient_mock)
    aioclient_mock.head(MANIFEST_URL, headers={"Docker-Content-Digest": DIGEST_1})
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert [method.lower() for method, *_ in aioclient_mock.mock_calls] == ["head"]
    assert not events

    # New digest: event and notification, with the versions.
    _reset(aioclient_mock)
    _mock_image(aioclient_mock, DIGEST_2, version="1.2.0")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state.state == "1.2.0"
    assert state.attributes["previous_version"] == "1.1.0"
    assert state.attributes["previous_digest"] == DIGEST_1
    assert state.attributes["pending"] is True
    assert len(events) == 1
    data = events[0].data
    assert data["image"] == IMAGE
    assert data["version"] == "1.2.0"
    assert data["previous_version"] == "1.1.0"
    assert data["repository"] == REPOSITORY
    assert data["watch_type"] == "image"
    assert data["instruction"] == "Pull the new image"
    assert len(notify_calls) == 1
    assert notify_calls[0]["title"] == f"🐳 {IMAGE}: 1.2.0"
    assert f"New image {IMAGE}: 1.1.0 → 1.2.0." in notify_calls[0]["message"]
    assert "👉 Pull the new image" in notify_calls[0]["message"]

    # The card shows the image and its versions.
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/watches"})
    result = (await client.receive_json())["result"]["watches"][0]
    assert result["type"] == "image"
    assert result["image"] == IMAGE
    assert result["status"] == "new_image"
    assert (result["tag"], result["previous_tag"]) == ("1.2.0", "1.1.0")
    assert result["entity_id"] == entity_id


async def test_image_without_version_or_source(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
    notify_calls: list[dict[str, Any]],
) -> None:
    """Without labels: the short digest stands for the version, the page of the image."""
    _mock_image(aioclient_mock, DIGEST_1, version=None, source=None)
    entry = await make_entry(watch("image"))
    entity_id = _sensor(hass, entry)
    state = hass.states.get(entity_id)
    assert state.state == "sha256:111111111111"
    assert state.attributes["repository"] is None
    assert state.attributes["url"] == "https://ghcr.io/octo-org/example"
    coordinator = entry.runtime_data.coordinators[next(iter(entry.subentries))]
    _reset(aioclient_mock)
    _mock_image(aioclient_mock, DIGEST_2, version=None, source=None)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "sha256:222222222222"
    assert "sha256:111111111111 → sha256:222222222222" in notify_calls[0]["message"]
    # No repository: no release notes.
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "get_release_notes",
            {"entity_id": entity_id},
            blocking=True,
            return_response=True,
        )


async def test_image_watch_repository_wins_over_label(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    """The repository of the watch wins over the source declared by the image."""
    _mock_image(aioclient_mock, DIGEST_1, source="https://github.com/octo-org/packaging")
    entry = await make_entry(watch("image", repository=REPOSITORY))
    state = hass.states.get(_sensor(hass, entry))
    assert state.attributes["repository"] == REPOSITORY


async def test_image_watch_not_found(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    aioclient_mock.head(MANIFEST_URL, status=HTTPStatus.NOT_FOUND)
    entry = await make_entry(watch("image"))
    assert hass.states.get(_sensor(hass, entry)).state == "unavailable"


# ---------------------------------------------------------------------------
# Form and action
# ---------------------------------------------------------------------------


async def test_image_flow(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    entry = await make_entry()
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "image"), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"image": "ghcr.io/octo-org/example@sha256:" + "0" * 64}
    )
    assert result["errors"] == {"image": "invalid_image"}
    aioclient_mock.head(f"{REGISTRY_URL}/manifests/missing", status=HTTPStatus.NOT_FOUND)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"image": "ghcr.io/octo-org/example:missing"}
    )
    assert result["errors"] == {"image": "not_found"}
    _mock_image(aioclient_mock, DIGEST_1)
    aioclient_mock.get(REPO_URL, json={"full_name": REPOSITORY})
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"image": "GHCR.io/octo-org/example:stable", "repository": REPOSITORY},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == IMAGE
    assert result["data"]["image"] == IMAGE
    assert result["data"]["repository"] == REPOSITORY
    assert result["data"]["interval"] == 6.0
    assert result["unique_id"] == "image:ghcr.io/octo-org/example:stable"


async def test_add_image_watch_action(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    await make_entry()
    _mock_image(aioclient_mock, DIGEST_1)
    response = await hass.services.async_call(
        DOMAIN,
        "add_watch",
        {"type": "image", "image": IMAGE, "name": "Example"},
        blocking=True,
        return_response=True,
    )
    await hass.async_block_till_done()
    assert response["title"] == "Example"
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            "add_watch",
            {"type": "image", "image": "not a valid image"},
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == "add_watch_invalid_image"


async def test_image_watch_does_not_count_in_github_budget(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    """Many frequent image watches raise no "token needed" repair."""
    images = []
    for index in range(20):
        image = f"ghcr.io/octo-org/example{index}:stable"
        base = f"https://ghcr.io/v2/octo-org/example{index}"
        aioclient_mock.head(f"{base}/manifests/stable", headers={"Docker-Content-Digest": DIGEST_1})
        aioclient_mock.get(f"{base}/manifests/{DIGEST_1}", json={"config": {}})
        data = watch("image", image=image, interval=0.25)
        images.append(
            ConfigSubentryData(
                subentry_type="image", title=image, unique_id=f"image:{image}", data=data["data"]
            )
        )
    await make_entry(*images)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "rate_limit_too_low") is None


# ---------------------------------------------------------------------------
# Installed image (update entity)
# ---------------------------------------------------------------------------


async def test_image_update_from_portainer_digest(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    aioclient_mock: AiohttpClientMocker,
    make_entry: MakeEntry,
) -> None:
    """A short digest read from an entity is shown as the version it was published as."""
    source = "update.example_image"
    hass.states.async_set(source, "off", {"installed_version": "sha256:" + "1" * 12})
    _mock_image(aioclient_mock, DIGEST_1, version="1.1.0")
    entry = await make_entry(watch("image", installed_entity=source))
    subentry_id = next(iter(entry.subentries))
    update_id = er.async_get(hass).async_get_entity_id(
        "update", DOMAIN, f"{subentry_id}_image_update"
    )
    assert update_id is not None
    state = hass.states.get(update_id)
    assert state.state == "off"
    assert state.attributes["installed_version"] == "1.1.0"
    assert state.attributes["latest_version"] == "1.1.0"
    assert state.attributes["image"] == IMAGE
    assert state.attributes["installed_from"] == source

    # A new image is published: the installed digest is still known.
    coordinator = entry.runtime_data.coordinators[subentry_id]
    _reset(aioclient_mock)
    _mock_image(aioclient_mock, DIGEST_2, version="1.2.0")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(update_id)
    assert state.state == "on"
    assert (state.attributes["installed_version"], state.attributes["latest_version"]) == (
        "1.1.0",
        "1.2.0",
    )
    assert state.attributes["release_url"] == f"https://github.com/{REPOSITORY}/releases"

    # Notes of the matching release: "1.2.0" does not exist, "v1.2.0" does.
    aioclient_mock.get(f"{REPO_URL}/releases/tags/1.2.0", status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(f"{REPO_URL}/releases/tags/v1.2.0", json={"body": "Faster startup"})
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "update/release_notes", "entity_id": update_id})
    assert (await client.receive_json())["result"] == "Faster startup"

    # The card shows the installed version while an update is available.
    await client.send_json_auto_id({"type": f"{DOMAIN}/watches"})
    result = (await client.receive_json())["result"]["watches"][0]
    assert (result["installed"], result["update_available"]) == ("1.1.0", True)

    # The container is updated: the entity follows at once.
    hass.states.async_set(source, "off", {"installed_version": "sha256:" + "2" * 12})
    await hass.async_block_till_done()
    state = hass.states.get(update_id)
    assert state.state == "off"
    assert state.attributes["installed_version"] == "1.2.0"

    # A digest the watch never saw stays a digest, and is an update.
    hass.states.async_set(source, "off", {"installed_version": "sha256:" + "9" * 12})
    await hass.async_block_till_done()
    state = hass.states.get(update_id)
    assert state.state == "on"
    assert state.attributes["installed_version"] == "sha256:999999999999"


async def test_image_update_from_a_version_sensor(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, make_entry: MakeEntry
) -> None:
    hass.states.async_set("sensor.example_version", "1.0.0")
    _mock_image(aioclient_mock, DIGEST_1, version="1.1.0")
    entry = await make_entry(watch("image", installed_entity="sensor.example_version"))
    update_id = er.async_get(hass).async_get_entity_id(
        "update", DOMAIN, f"{next(iter(entry.subentries))}_image_update"
    )
    state = hass.states.get(update_id)
    assert state.state == "on"
    assert state.attributes["installed_version"] == "1.0.0"
