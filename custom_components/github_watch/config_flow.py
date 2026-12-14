"""Config flow of GitHub Watch.

- The main entry holds the optional token and the notification (an action of
  the user, run with the variables ``title``, ``message`` and ``url``, and/or
  ``notify`` entities).
- Each watch is a subentry: "Release of a repository", "Issue or pull request",
  "Keyword in release notes" and "Container image".
"""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any, override

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    ActionSelector,
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import (
    GitHubAuthError,
    GitHubClient,
    GitHubConnectionError,
    GitHubNotFoundError,
    GitHubRateLimitError,
)
from .const import (
    CONF_CASE_SENSITIVE,
    CONF_IMAGE,
    CONF_INSTALLED_ENTITY,
    CONF_INSTALLED_VERSION,
    CONF_INSTRUCTION,
    CONF_INTERVAL,
    CONF_IS_PULL,
    CONF_ISSUE,
    CONF_KEYWORDS,
    CONF_NAME,
    CONF_NOTIFY,
    CONF_NOTIFY_ACTION,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_ENTITIES,
    CONF_NUMBER,
    CONF_PRERELEASES,
    CONF_REGEX,
    CONF_REPOSITORY,
    CONF_TEST_TEXT,
    CONF_TOKEN,
    DEFAULT_INTERVAL,
    DOMAIN,
    MAX_INTERVAL,
    MIN_INTERVAL,
    NAME,
    SUBENTRY_IMAGE,
    SUBENTRY_ISSUE,
    SUBENTRY_KEYWORD,
    SUBENTRY_RELEASE,
)
from .matcher import InvalidPatternError, build_pattern, search
from .parse import parse_image, parse_issue, parse_repository
from .registry import RegistryClient

_LOGGER = logging.getLogger(__name__)

TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


async def _async_check_token(hass: HomeAssistant, token: str | None) -> str | None:
    """Return the error key of a token, or ``None`` when it works."""
    if not token:
        return None
    client = GitHubClient(async_get_clientsession(hass), token)
    try:
        await client.check_token()
    except GitHubAuthError:
        return "invalid_auth"
    except GitHubRateLimitError:
        return "rate_limited"
    except GitHubConnectionError, GitHubNotFoundError:
        return "cannot_connect"
    return None


DOCS_URL = "https://github.com/lunarok/ha-github-watch/blob/main/docs/{lang}/README.md"
ANCHORS = {
    "en": {"token_url": "github-rate-limit-and-token", "regex_url": "keyword-in-release-notes"},
    "fr": {
        "token_url": "limite-de-github-et-jeton",
        "regex_url": "mot-clé-dans-les-notes-de-version",
    },
}


def _doc_links(hass: HomeAssistant) -> dict[str, str]:
    """Links to the documentation, in the language of Home Assistant."""
    lang = "fr" if (hass.config.language or "").lower().startswith("fr") else "en"
    docs = DOCS_URL.format(lang=lang)
    return {"docs_url": docs} | {key: f"{docs}#{anchor}" for key, anchor in ANCHORS[lang].items()}


def _suggested(values: Mapping[str, Any], key: str) -> dict[str, Any] | None:
    value = values.get(key)
    return {"suggested_value": value} if value not in (None, "", []) else None


def _notification_schema(options: Mapping[str, Any]) -> dict[Any, Any]:
    return {
        vol.Required(
            CONF_NOTIFY_ENABLED, default=bool(options.get(CONF_NOTIFY_ENABLED, True))
        ): BooleanSelector(),
        vol.Optional(
            CONF_NOTIFY_ACTION, description=_suggested(options, CONF_NOTIFY_ACTION)
        ): ActionSelector(),
        vol.Optional(
            CONF_NOTIFY_ENTITIES, description=_suggested(options, CONF_NOTIFY_ENTITIES)
        ): EntitySelector(EntitySelectorConfig(domain="notify", multiple=True)),
    }


def _notification_options(user_input: Mapping[str, Any]) -> dict[str, Any]:
    return {
        CONF_NOTIFY_ENABLED: bool(user_input.get(CONF_NOTIFY_ENABLED, True)),
        CONF_NOTIFY_ACTION: list(user_input.get(CONF_NOTIFY_ACTION) or []),
        CONF_NOTIFY_ENTITIES: list(user_input.get(CONF_NOTIFY_ENTITIES) or []),
    }


class GitHubWatchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single GitHub Watch entry."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the optional token and the notification."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token = (user_input.get(CONF_TOKEN) or "").strip() or None
            if (error := await _async_check_token(self.hass, token)) is None:
                return self.async_create_entry(
                    title=NAME,
                    data={CONF_TOKEN: token},
                    options=_notification_options(user_input),
                )
            errors[CONF_TOKEN] = error
        values = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_TOKEN, description=_suggested(values, CONF_TOKEN)): (
                        TOKEN_SELECTOR
                    ),
                    **_notification_schema(values),
                }
            ),
            errors=errors,
            description_placeholders=_doc_links(self.hass),
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """GitHub refused the token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new token (or none)."""
        return await self._async_token_step("reauth_confirm", self._get_reauth_entry(), user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the token."""
        return await self._async_token_step(
            "reconfigure", self._get_reconfigure_entry(), user_input
        )

    async def _async_token_step(
        self, step_id: str, entry: ConfigEntry, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = (user_input.get(CONF_TOKEN) or "").strip() or None
            if (error := await _async_check_token(self.hass, token)) is None:
                if entry.update_listeners:
                    # Loaded: the update listener reloads the entry.
                    return self.async_update_and_abort(entry, data={CONF_TOKEN: token})
                return self.async_update_reload_and_abort(entry, data={CONF_TOKEN: token})
            errors[CONF_TOKEN] = error
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({vol.Optional(CONF_TOKEN): TOKEN_SELECTOR}),
            errors=errors,
            description_placeholders=_doc_links(self.hass),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GitHubWatchOptionsFlow:
        """Notification settings."""
        return GitHubWatchOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the four kinds of watch."""
        return {
            SUBENTRY_RELEASE: ReleaseWatchFlow,
            SUBENTRY_ISSUE: IssueWatchFlow,
            SUBENTRY_KEYWORD: KeywordWatchFlow,
            SUBENTRY_IMAGE: ImageWatchFlow,
        }


class GitHubWatchOptionsFlow(OptionsFlow):
    """Change the notification."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Notification settings."""
        if user_input is not None:
            return self.async_create_entry(data=_notification_options(user_input))
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_notification_schema(self.config_entry.options)),
        )


class _WatchFlow(ConfigSubentryFlow):
    """Common steps of the kinds of watch."""

    watch_type: str

    def __init__(self) -> None:
        """Start without placeholders."""
        self._placeholders: dict[str, str] = {}

    def _client(self) -> GitHubClient:
        entry = self._get_entry()
        if (data := getattr(entry, "runtime_data", None)) is not None:
            return data.client
        return GitHubClient(async_get_clientsession(self.hass), entry.data.get(CONF_TOKEN))

    def _registry(self) -> RegistryClient:
        entry = self._get_entry()
        if (data := getattr(entry, "runtime_data", None)) is not None:
            return data.registry
        return RegistryClient(async_get_clientsession(self.hass))

    def _common_schema(self, values: Mapping[str, Any]) -> dict[Any, Any]:
        return {
            vol.Optional(CONF_NAME, description=_suggested(values, CONF_NAME)): TextSelector(),
            vol.Optional(
                CONF_INSTRUCTION, description=_suggested(values, CONF_INSTRUCTION)
            ): TextSelector(TextSelectorConfig(multiline=True)),
            vol.Required(CONF_NOTIFY, default=bool(values.get(CONF_NOTIFY, True))): (
                BooleanSelector()
            ),
            vol.Required(
                CONF_INTERVAL,
                default=float(values.get(CONF_INTERVAL, DEFAULT_INTERVAL[self.watch_type])),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_INTERVAL,
                    max=MAX_INTERVAL,
                    step=0.25,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="h",
                )
            ),
        }

    @staticmethod
    def _common_data(user_input: Mapping[str, Any]) -> dict[str, Any]:
        return {
            CONF_NAME: (user_input.get(CONF_NAME) or "").strip(),
            CONF_INSTRUCTION: (user_input.get(CONF_INSTRUCTION) or "").strip(),
            CONF_NOTIFY: bool(user_input.get(CONF_NOTIFY, True)),
            CONF_INTERVAL: float(user_input[CONF_INTERVAL]),
        }

    def _schema(self, values: Mapping[str, Any]) -> vol.Schema:
        raise NotImplementedError

    async def _async_validate(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[dict[str, Any], str, str] | None:
        """Return data, default title and unique ID, or fill ``errors``."""
        raise NotImplementedError

    async def _async_api(self, call: Any, errors: dict[str, str], field: str) -> Any:
        """Run a call of the API and translate its error."""
        try:
            return await call
        except GitHubNotFoundError:
            errors[field] = "not_found"
        except GitHubRateLimitError as err:
            errors["base"] = "rate_limited"
            self._placeholders["reset"] = err.reset.strftime("%H:%M UTC") if err.reset else "?"
        except GitHubAuthError:
            errors["base"] = "invalid_auth"
        except GitHubConnectionError:
            errors["base"] = "cannot_connect"
        return None

    def _duplicate(self, unique_id: str, current: str | None = None) -> bool:
        return any(
            subentry.unique_id == unique_id and subentry_id != current
            for subentry_id, subentry in self._get_entry().subentries.items()
        )

    async def _async_form(
        self, step_id: str, user_input: dict[str, Any] | None, current: Mapping[str, Any]
    ) -> SubentryFlowResult | tuple[dict[str, Any], str, str]:
        """Validate the form, or show it again."""
        errors: dict[str, str] = {}
        self._placeholders = {"reset": "", "test_result": "", **_doc_links(self.hass)}
        values: Mapping[str, Any] = current
        if user_input is not None:
            values = user_input
            result = await self._async_validate(user_input, errors)
            if result is not None and not errors:
                return result
        return self.async_show_form(
            step_id=step_id,
            data_schema=self._schema(values),
            errors=errors,
            description_placeholders=self._placeholders,
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Add a watch."""
        result = await self._async_form("user", user_input, {})
        if not isinstance(result, tuple):
            return result
        data, title, unique_id = result
        if self._duplicate(unique_id):
            return self.async_abort(reason="already_configured")
        return self.async_create_entry(
            title=data[CONF_NAME] or title, data=data, unique_id=unique_id
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a watch."""
        subentry = self._get_reconfigure_subentry()
        result = await self._async_form("reconfigure", user_input, self._current(subentry.data))
        if not isinstance(result, tuple):
            return result
        data, title, unique_id = result
        if self._duplicate(unique_id, subentry.subentry_id):
            return self.async_abort(reason="already_configured")
        return self.async_update_and_abort(
            self._get_entry(),
            subentry,
            title=data[CONF_NAME] or title,
            data=data,
            unique_id=unique_id,
        )

    def _current(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """Values of the form for the data of a watch."""
        return dict(data)


class ReleaseWatchFlow(_WatchFlow):
    """Watch the latest release of a repository."""

    watch_type = SUBENTRY_RELEASE

    @override
    def _schema(self, values: Mapping[str, Any]) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_REPOSITORY, description=_suggested(values, CONF_REPOSITORY)): (
                    TextSelector()
                ),
                vol.Required(
                    CONF_PRERELEASES, default=bool(values.get(CONF_PRERELEASES, False))
                ): BooleanSelector(),
                **self._common_schema(values),
                vol.Optional(
                    CONF_INSTALLED_VERSION, description=_suggested(values, CONF_INSTALLED_VERSION)
                ): TextSelector(),
                vol.Optional(
                    CONF_INSTALLED_ENTITY, description=_suggested(values, CONF_INSTALLED_ENTITY)
                ): EntitySelector(),
            }
        )

    @override
    async def _async_validate(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[dict[str, Any], str, str] | None:
        installed_version = (user_input.get(CONF_INSTALLED_VERSION) or "").strip()
        installed_entity = user_input.get(CONF_INSTALLED_ENTITY) or ""
        if installed_version and installed_entity:
            errors[CONF_INSTALLED_ENTITY] = "installed_twice"
            return None
        repository = parse_repository(user_input[CONF_REPOSITORY])
        if repository is None:
            errors[CONF_REPOSITORY] = "invalid_repository"
            return None
        repo = await self._async_api(
            self._client().get_repository(repository, reserve=0), errors, CONF_REPOSITORY
        )
        if repo is None:
            return None
        repository = repo.get("full_name") or repository
        data = {
            CONF_REPOSITORY: repository,
            CONF_PRERELEASES: bool(user_input.get(CONF_PRERELEASES)),
            **self._common_data(user_input),
            CONF_INSTALLED_VERSION: installed_version,
            CONF_INSTALLED_ENTITY: installed_entity,
        }
        return data, repository, f"{SUBENTRY_RELEASE}:{repository.lower()}"


class IssueWatchFlow(_WatchFlow):
    """Watch an issue or a pull request."""

    watch_type = SUBENTRY_ISSUE

    @override
    def _schema(self, values: Mapping[str, Any]) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_ISSUE, description=_suggested(values, CONF_ISSUE)): (
                    TextSelector()
                ),
                **self._common_schema(values),
            }
        )

    @override
    def _current(self, data: Mapping[str, Any]) -> dict[str, Any]:
        return {**data, CONF_ISSUE: f"{data[CONF_REPOSITORY]}#{data[CONF_NUMBER]}"}

    @override
    async def _async_validate(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[dict[str, Any], str, str] | None:
        ref = parse_issue(user_input[CONF_ISSUE])
        if ref is None:
            errors[CONF_ISSUE] = "invalid_issue"
            return None
        issue = await self._async_api(
            self._client().get_issue(ref.repository, ref.number, reserve=0), errors, CONF_ISSUE
        )
        if issue is None:
            return None
        repository = _repository_of(issue) or ref.repository
        data = {
            CONF_REPOSITORY: repository,
            CONF_NUMBER: ref.number,
            CONF_IS_PULL: "pull_request" in issue,
            **self._common_data(user_input),
        }
        title = f"{repository}#{ref.number}"
        return data, title, f"{SUBENTRY_ISSUE}:{title.lower()}"


def _repository_of(issue: Mapping[str, Any]) -> str | None:
    """Return ``owner/repo`` of an issue (its name may differ in case)."""
    url = issue.get("repository_url") or ""
    marker = "/repos/"
    return url.split(marker, 1)[1] if marker in url else None


class KeywordWatchFlow(_WatchFlow):
    """Search keywords or a regular expression in the release notes."""

    watch_type = SUBENTRY_KEYWORD

    @override
    def _schema(self, values: Mapping[str, Any]) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_REPOSITORY, description=_suggested(values, CONF_REPOSITORY)): (
                    TextSelector()
                ),
                vol.Optional(CONF_KEYWORDS, description=_suggested(values, CONF_KEYWORDS)): (
                    TextSelector(TextSelectorConfig(multiple=True))
                ),
                vol.Optional(CONF_REGEX, description=_suggested(values, CONF_REGEX)): (
                    TextSelector()
                ),
                vol.Required(
                    CONF_CASE_SENSITIVE, default=bool(values.get(CONF_CASE_SENSITIVE, False))
                ): BooleanSelector(),
                vol.Required(
                    CONF_PRERELEASES, default=bool(values.get(CONF_PRERELEASES, False))
                ): BooleanSelector(),
                **self._common_schema(values),
                vol.Optional(CONF_TEST_TEXT): TextSelector(TextSelectorConfig(multiline=True)),
            }
        )

    @override
    async def _async_validate(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[dict[str, Any], str, str] | None:
        keywords = [k.strip() for k in user_input.get(CONF_KEYWORDS) or [] if k and k.strip()]
        regex = (user_input.get(CONF_REGEX) or "").strip()
        case_sensitive = bool(user_input.get(CONF_CASE_SENSITIVE))
        try:
            pattern = build_pattern(keywords, regex, case_sensitive)
        except InvalidPatternError as err:
            errors[CONF_REGEX] = "invalid_regex"
            self._placeholders["test_result"] = str(err)
            return None
        if pattern is None:
            errors["base"] = "no_keyword"
            return None
        if test_text := (user_input.get(CONF_TEST_TEXT) or "").strip():
            # Test only: show the result, keep the form open.
            found = search(pattern, test_text)
            self._placeholders["test_result"] = (
                f"✅ « {found.text} » : {found.excerpt}" if found else "❌ —"
            )
            errors["base"] = "test_result"
            return None
        repository = parse_repository(user_input[CONF_REPOSITORY])
        if repository is None:
            errors[CONF_REPOSITORY] = "invalid_repository"
            return None
        repo = await self._async_api(
            self._client().get_repository(repository, reserve=0), errors, CONF_REPOSITORY
        )
        if repo is None:
            return None
        repository = repo.get("full_name") or repository
        data = {
            CONF_REPOSITORY: repository,
            CONF_KEYWORDS: keywords,
            CONF_REGEX: regex,
            CONF_CASE_SENSITIVE: case_sensitive,
            CONF_PRERELEASES: bool(user_input.get(CONF_PRERELEASES)),
            **self._common_data(user_input),
        }
        searched = regex or ", ".join(keywords)
        title = f"{repository}: {searched[:40]}"
        return data, title, f"{SUBENTRY_KEYWORD}:{repository.lower()}:{pattern.pattern}"


class ImageWatchFlow(_WatchFlow):
    """Watch the image published under a tag of a container registry."""

    watch_type = SUBENTRY_IMAGE

    @override
    def _schema(self, values: Mapping[str, Any]) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_IMAGE, description=_suggested(values, CONF_IMAGE)): (
                    TextSelector()
                ),
                vol.Optional(CONF_REPOSITORY, description=_suggested(values, CONF_REPOSITORY)): (
                    TextSelector()
                ),
                **self._common_schema(values),
                vol.Optional(
                    CONF_INSTALLED_ENTITY, description=_suggested(values, CONF_INSTALLED_ENTITY)
                ): EntitySelector(),
            }
        )

    @override
    async def _async_validate(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> tuple[dict[str, Any], str, str] | None:
        image = parse_image(user_input[CONF_IMAGE])
        if image is None:
            errors[CONF_IMAGE] = "invalid_image"
            return None
        repository = ""
        if text := (user_input.get(CONF_REPOSITORY) or "").strip():
            if (parsed := parse_repository(text)) is None:
                errors[CONF_REPOSITORY] = "invalid_repository"
                return None
            repo = await self._async_api(
                self._client().get_repository(parsed, reserve=0), errors, CONF_REPOSITORY
            )
            if repo is None:
                return None
            repository = repo.get("full_name") or parsed
        # The tag must exist (a HEAD request: free on Docker Hub).
        if await self._async_api(self._registry().get_digest(image), errors, CONF_IMAGE) is None:
            return None
        data = {
            CONF_IMAGE: str(image),
            CONF_REPOSITORY: repository,
            **self._common_data(user_input),
            CONF_INSTALLED_ENTITY: user_input.get(CONF_INSTALLED_ENTITY) or "",
        }
        return data, str(image), f"{SUBENTRY_IMAGE}:{image.registry}/{image.repository}:{image.tag}"
