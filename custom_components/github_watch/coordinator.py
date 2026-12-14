"""One coordinator per watch: read GitHub, compare, fire events and notify.

Each check compares GitHub with the state kept in the storage.

Rules:
- The first check of a watch only records the state: no event, no notification.
- Later, a change is compared with the state kept in the storage, never with
  "unknown" or "unavailable": a restart or a failed check notifies nothing.
- When several releases came out between two checks, all are reported and
  the keyword is searched in each of them.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any, override

from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import messages
from .api import (
    GitHubAuthError,
    GitHubClient,
    GitHubConnectionError,
    GitHubError,
    GitHubNotFoundError,
    GitHubRateLimitError,
)
from .const import (
    CONF_CASE_SENSITIVE,
    CONF_IMAGE,
    CONF_INSTRUCTION,
    CONF_INTERVAL,
    CONF_IS_PULL,
    CONF_KEYWORDS,
    CONF_NOTIFY,
    CONF_NUMBER,
    CONF_PRERELEASES,
    CONF_REGEX,
    CONF_REPOSITORY,
    DEFAULT_INTERVAL,
    DOMAIN,
    EVENT_FIX_RELEASED,
    EVENT_ISSUE_CLOSED,
    EVENT_ISSUE_REOPENED,
    EVENT_KEYWORD_FOUND,
    EVENT_NEW_IMAGE,
    EVENT_NEW_RELEASE,
    GITHUB_URL,
    ISSUE_CLOSED_COMPLETED,
    ISSUE_CLOSED_NOT_PLANNED,
    ISSUE_MERGED,
    ISSUE_OPEN,
    SIGNAL_WATCHES_UPDATED,
    SUBENTRY_IMAGE,
    SUBENTRY_ISSUE,
    SUBENTRY_KEYWORD,
)
from .fix import async_contains, async_timeline, find_fixing_pull, notes_name_pull
from .matcher import InvalidPatternError, build_pattern, search
from .notifier import Notification, Notifier
from .parse import ImageRef, parse_image
from .registry import RegistryClient, short_digest
from .store import WatchStore

if TYPE_CHECKING:
    from . import GitHubWatchConfigEntry

_LOGGER = logging.getLogger(__name__)

# Releases read at each check: enough to see those missed between two checks.
RELEASES_PER_PAGE = 20
# Most releases listed in an event or a notification.
MAX_LISTED = 10
# Digests of an image whose version is kept.
HISTORY = 20


def issue_state(issue: dict[str, Any], merged: bool | None) -> str:
    """Return the state of an issue or pull request."""
    if issue.get("state") != "closed":
        return ISSUE_OPEN
    if merged:
        return ISSUE_MERGED
    reason = issue.get("state_reason")
    if reason == "completed" or (reason is None and "pull_request" not in issue):
        return ISSUE_CLOSED_COMPLETED
    return ISSUE_CLOSED_NOT_PLANNED


class WatchCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Check one watch at its own interval."""

    config_entry: GitHubWatchConfigEntry

    def __init__(  # noqa: PLR0917
        self,
        hass: HomeAssistant,
        entry: GitHubWatchConfigEntry,
        subentry: ConfigSubentry,
        client: GitHubClient,
        store: WatchStore,
        notifier: Notifier,
        *,
        registry: RegistryClient | None = None,
    ) -> None:
        """Prepare the watch of a subentry."""
        self.subentry = subentry
        self.kind = subentry.subentry_type
        self.client = client
        self.registry = registry
        self.store = store
        self.notifier = notifier
        self.config = subentry.data
        # An image watch may name no repository: the image tells its source.
        self.repository: str = subentry.data.get(CONF_REPOSITORY) or ""
        self.image: ImageRef | None = (
            parse_image(subentry.data[CONF_IMAGE]) if self.kind == SUBENTRY_IMAGE else None
        )
        hours = float(subentry.data.get(CONF_INTERVAL, DEFAULT_INTERVAL[self.kind]))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {subentry.title}",
            update_interval=timedelta(hours=hours),
        )
        self.last_check: datetime | None = None
        self.last_error: str | None = None
        # Seconds until the first check after a restore (see ``restore``).
        self._first_check_in: float | None = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def watch_name(self) -> str:
        """Name of the watch."""
        return self.subentry.title

    @property
    def instruction(self) -> str:
        """Instruction of the watch."""
        return str(self.config.get(CONF_INSTRUCTION) or "")

    @property
    def url(self) -> str:
        """Page watched on GitHub."""
        if self.kind == SUBENTRY_ISSUE:
            kind = "pull" if self.config.get(CONF_IS_PULL) else "issues"
            return f"{GITHUB_URL}/{self.repository}/{kind}/{self.config[CONF_NUMBER]}"
        if self.kind == SUBENTRY_IMAGE:
            return self.image_url
        return f"{GITHUB_URL}/{self.repository}/releases"

    @property
    def image_url(self) -> str:
        """Releases of the source repository, else the page of the image."""
        if self.repository:
            return f"{GITHUB_URL}/{self.repository}/releases"
        assert self.image is not None
        if self.image.is_docker_hub:
            namespace, _, name = self.image.repository.partition("/")
            path = f"_/{name}" if namespace == "library" else f"r/{self.image.repository}"
            return f"https://hub.docker.com/{path}"
        return f"https://{self.image.registry}/{self.image.repository}"

    @property
    def _issue_id(self) -> str:
        return f"watch_not_found_{self.subentry.subentry_id}"

    @property
    def pending(self) -> bool:
        """Whether a change is still to be acknowledged ("Seen" in the card)."""
        return bool((self.data or {}).get("pending"))

    # ------------------------------------------------------------------
    # Startup
    # ------------------------------------------------------------------

    def restore(self) -> bool:
        """Use the stored state when it is recent enough; return whether it was."""
        state = self.store.get(self.subentry.subentry_id)
        if not state or not (last_check := dt_util.parse_datetime(state.get("last_check", ""))):
            return False
        self.last_check = last_check
        self._use_source(state)
        self.async_set_updated_data(state)
        assert self.update_interval is not None
        due_in = (last_check + self.update_interval - dt_util.utcnow()).total_seconds()
        if due_in <= 0:
            return False
        # Keep the rhythm of the checks: the next one is due one interval after
        # the last check, not one interval after the restart. Otherwise a
        # restart shorter than the interval would always push the check away.
        self._first_check_in = due_in
        return True

    @override
    def _schedule_refresh(self) -> None:
        """Schedule the next check, sooner after a restore (see ``restore``)."""
        if self._first_check_in is not None and self._listeners:
            # The coordinator applies ``_retry_after`` once, to the next check.
            self._retry_after, self._first_check_in = self._first_check_in, None
        super()._schedule_refresh()

    @override
    def async_update_listeners(self) -> None:
        """Update the entities, and tell the cards that a watch changed."""
        super().async_update_listeners()
        async_dispatcher_send(self.hass, SIGNAL_WATCHES_UPDATED)

    # ------------------------------------------------------------------
    # Acknowledgement
    # ------------------------------------------------------------------

    def acknowledge(self) -> bool:
        """Mark the last change as seen; return whether it was still to do."""
        state = self.store.get(self.subentry.subentry_id)
        if not state or not state.get("pending"):
            return False
        state["pending"] = False
        state["acknowledged_at"] = dt_util.utcnow().isoformat()
        self.store.set(self.subentry.subentry_id, state)
        # Not ``async_set_updated_data``: it would push the next check away.
        self.data = state
        self.async_update_listeners()
        return True

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def _async_update_data(self) -> dict[str, Any]:
        previous = self.store.get(self.subentry.subentry_id)
        try:
            if self.kind == SUBENTRY_ISSUE:
                state = await self._async_check_issue(previous)
            elif self.kind == SUBENTRY_IMAGE:
                state = await self._async_check_image(previous)
            else:
                state = await self._async_check_releases(previous)
        except GitHubAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except GitHubRateLimitError as err:
            self.last_error = str(err)
            retry = (err.reset - dt_util.utcnow()).total_seconds() + 30 if err.reset else None
            if previous is not None:
                # Keep the last state: the next check is only delayed.
                _LOGGER.debug("%s: rate limit, next check after %s", self.name, err.reset)
                return previous
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                translation_placeholders={"reset": str(err.reset)},
                retry_after=max(retry, 60) if retry else None,
            ) from err
        except GitHubNotFoundError as err:
            self.last_error = str(err)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="watch_not_found",
                translation_placeholders={"watch": self.watch_name, "url": self.url},
            )
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="not_found",
                translation_placeholders={"watch": self.watch_name},
            ) from err
        except GitHubConnectionError as err:
            self.last_error = str(err)
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        self.last_error = None
        self.last_check = dt_util.utcnow()
        state["last_check"] = self.last_check.isoformat()
        self.store.set(self.subentry.subentry_id, state)
        return state

    # ------------------------------------------------------------------
    # Releases (release and keyword watches)
    # ------------------------------------------------------------------

    def _eligible(self, releases: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if self.config.get(CONF_PRERELEASES):
            return releases
        return [release for release in releases if not release.get("prerelease")]

    async def _async_check_releases(self, previous: dict[str, Any] | None) -> dict[str, Any]:
        releases = self._eligible(
            await self.client.get_releases(self.repository, RELEASES_PER_PAGE)
        )
        state: dict[str, Any] = dict(previous or {})
        if not releases:
            state.update(tag=None)
            return state
        latest = releases[0]
        last_tag = (previous or {}).get("tag")
        if previous is None or last_tag is None:
            new: list[dict[str, Any]] = []
            first = True
        else:
            tags = [release.get("tag_name") for release in releases]
            new = releases[: tags.index(last_tag)] if last_tag in tags else [latest]
            first = False
        state.update(
            tag=latest.get("tag_name"),
            release_name=latest.get("name") or latest.get("tag_name"),
            url=latest.get("html_url"),
            published_at=latest.get("published_at"),
            prerelease=bool(latest.get("prerelease")),
        )
        if new:
            state["previous_tag"] = last_tag
            state["changed_at"] = dt_util.utcnow().isoformat()
        if self.kind == SUBENTRY_KEYWORD:
            self._search_keyword(state, [latest] if first else new, notify=not first)
        elif new:
            state["pending"] = True
            self._new_releases(new, last_tag)
        return state

    def _new_releases(self, new: list[dict[str, Any]], previous: str | None) -> None:
        latest = new[0]
        tags = [release.get("tag_name") for release in new[:MAX_LISTED]]
        data = {
            "tag": latest.get("tag_name"),
            "name": latest.get("name") or latest.get("tag_name"),
            "url": latest.get("html_url"),
            "published_at": latest.get("published_at"),
            "prerelease": bool(latest.get("prerelease")),
            "previous_tag": previous,
            "new_tags": tags,
        }
        self._fire(EVENT_NEW_RELEASE, data)
        lang = messages.language(self.hass)
        if len(new) > 1:
            body = messages.text(
                lang,
                "new_releases",
                count=len(new),
                repository=self.repository,
                tags=", ".join(tags),
            )
        else:
            body = messages.text(
                lang,
                "new_release",
                repository=self.repository,
                previous=previous or messages.text(lang, "none"),
                tag=data["tag"],
            )
        self._notify(
            EVENT_NEW_RELEASE,
            messages.text(lang, "new_release_title", watch=self.watch_name, tag=data["tag"]),
            body,
            data["url"],
        )

    def _search_keyword(
        self, state: dict[str, Any], releases: list[dict[str, Any]], *, notify: bool
    ) -> None:
        if not releases:
            return
        try:
            pattern = build_pattern(
                self.config.get(CONF_KEYWORDS),
                self.config.get(CONF_REGEX),
                bool(self.config.get(CONF_CASE_SENSITIVE)),
            )
        except InvalidPatternError as err:
            self.last_error = str(err)
            return
        if pattern is None:
            return
        found = []
        for release in releases:
            if match := search(pattern, release.get("body")):
                found.append((release, match))
        if not found:
            state["match"] = None
            return
        release, match = found[0]
        state["match"] = {
            "tag": release.get("tag_name"),
            "text": match.text,
            "excerpt": match.excerpt,
            "url": release.get("html_url"),
            "tags": [r.get("tag_name") for r, _ in found[:MAX_LISTED]],
        }
        if not notify:
            return
        state["pending"] = True
        state["changed_at"] = dt_util.utcnow().isoformat()
        data = {
            "tag": release.get("tag_name"),
            "url": release.get("html_url"),
            "text": match.text,
            "excerpt": match.excerpt,
            "matches": [
                {
                    "tag": r.get("tag_name"),
                    "url": r.get("html_url"),
                    "text": m.text,
                    "excerpt": m.excerpt,
                }
                for r, m in found[:MAX_LISTED]
            ],
        }
        self._fire(EVENT_KEYWORD_FOUND, data)
        lang = messages.language(self.hass)
        self._notify(
            EVENT_KEYWORD_FOUND,
            messages.text(lang, "keyword_title", watch=self.watch_name, tag=data["tag"]),
            messages.text(
                lang,
                "keyword",
                text=match.text,
                tags=", ".join(state["match"]["tags"]),
                repository=self.repository,
                excerpt=match.excerpt,
            ),
            data["url"],
        )

    # ------------------------------------------------------------------
    # Issue or pull request
    # ------------------------------------------------------------------

    async def _async_check_issue(self, previous: dict[str, Any] | None) -> dict[str, Any]:
        state = await self._async_check_issue_state(previous)
        if state.get("state") in (ISSUE_CLOSED_COMPLETED, ISSUE_MERGED):
            await self._async_update_fix(state, previous)
        else:
            state.pop("fix", None)
        return state

    async def _async_update_fix(
        self, state: dict[str, Any], previous: dict[str, Any] | None
    ) -> None:
        """Find the first release that contains the fix (see ``fix.py``)."""
        known = (previous or {}).get("fix")
        fix: dict[str, Any] = dict(state.get("fix") or {})
        if fix.get("release"):
            return
        number = int(self.config[CONF_NUMBER])
        try:
            if not fix.get("number"):
                if state.get("is_pull"):
                    fix = {
                        "number": number,
                        "url": state.get("url"),
                        "title": state.get("title"),
                        "merged_at": state.get("merged_at"),
                    }
                else:
                    events = await async_timeline(self.client, self.repository, number)
                    pull = find_fixing_pull(events, self.repository, state.get("closed_at"))
                    if pull is None:
                        state["fix"] = {}
                        return
                    fix = pull
            if not fix.get("sha"):
                pull_data = await self.client.get_pull(self.repository, int(fix["number"]))
                fix["sha"] = pull_data.get("merge_commit_sha")
                fix["merged_at"] = fix.get("merged_at") or pull_data.get("merged_at")
            merged = dt_util.parse_datetime(fix.get("merged_at") or "")
            releases = [
                release
                for release in reversed(await self.client.get_releases(self.repository, 20))
                if not release.get("prerelease")
                and (
                    merged is None
                    or (published := dt_util.parse_datetime(release.get("published_at") or ""))
                    is None
                    or published >= merged
                )
            ]
            checked: list[str] = list(fix.get("checked") or [])
            for release in releases:
                tag = release.get("tag_name")
                if not tag:
                    continue
                found = notes_name_pull(release.get("body"), self.repository, int(fix["number"]))
                if not found and fix.get("sha") and tag not in checked:
                    found = await async_contains(self.client, self.repository, tag, fix["sha"])
                    checked.append(tag)
                if found:
                    fix.update(release=tag, release_url=release.get("html_url"))
                    break
            fix["checked"] = checked[-50:]
        except GitHubError as err:
            _LOGGER.debug("%s: fix not looked up: %s", self.name, err)
        state["fix"] = fix
        if fix.get("release") and isinstance(known, dict) and known.get("number") is not None:
            self._fix_released(state, fix)

    def _fix_released(self, state: dict[str, Any], fix: dict[str, Any]) -> None:
        state["pending"] = True
        state["changed_at"] = dt_util.utcnow().isoformat()
        number = int(self.config[CONF_NUMBER])
        data = {
            "number": number,
            "title": state.get("title"),
            "url": state.get("url"),
            "pull": fix.get("number"),
            "pull_url": fix.get("url"),
            "tag": fix.get("release"),
            "release_url": fix.get("release_url"),
        }
        self._fire(EVENT_FIX_RELEASED, data)
        lang = messages.language(self.hass)
        self._notify(
            EVENT_FIX_RELEASED,
            messages.text(lang, "fix_title", watch=self.watch_name, tag=data["tag"]),
            messages.text(
                lang,
                "fix",
                ref=f"{self.repository}#{number}",
                pull=f"#{data['pull']}",
                tag=data["tag"],
                repository=self.repository,
            ),
            data["release_url"],
        )

    async def _async_check_issue_state(self, previous: dict[str, Any] | None) -> dict[str, Any]:
        number = int(self.config[CONF_NUMBER])
        issue = await self.client.get_issue(self.repository, number)
        is_pull = "pull_request" in issue
        merged: bool | None = None
        if is_pull and issue.get("state") == "closed":
            merged_at = (issue.get("pull_request") or {}).get("merged_at")
            if merged_at is None and "merged_at" not in (issue.get("pull_request") or {}):
                merged = bool((await self.client.get_pull(self.repository, number)).get("merged"))
            else:
                merged = merged_at is not None
        state: dict[str, Any] = dict(previous or {})
        new_state = issue_state(issue, merged)
        state.update(
            state=new_state,
            title=issue.get("title"),
            url=issue.get("html_url"),
            is_pull=is_pull,
            state_reason=issue.get("state_reason"),
            closed_at=issue.get("closed_at"),
            comments=issue.get("comments"),
            merged_at=(issue.get("pull_request") or {}).get("merged_at"),
            labels=[label.get("name") for label in issue.get("labels") or []],
        )
        old_state = (previous or {}).get("state")
        if previous is None or old_state is None or old_state == new_state:
            return state
        state["changed_at"] = dt_util.utcnow().isoformat()
        lang = messages.language(self.hass)
        kind = messages.text(lang, "pull" if is_pull else "issue")
        ref = f"{self.repository}#{number}"
        data = {
            "state": new_state,
            "previous_state": old_state,
            "title": issue.get("title"),
            "url": issue.get("html_url"),
            "number": number,
            "is_pull": is_pull,
            "state_reason": issue.get("state_reason"),
            "closed_at": issue.get("closed_at"),
        }
        if new_state == ISSUE_OPEN:
            state["pending"] = False
            self._fire(EVENT_ISSUE_REOPENED, data)
            self._notify(
                EVENT_ISSUE_REOPENED,
                messages.text(lang, "reopened_title", watch=self.watch_name),
                messages.text(lang, "reopened", kind=kind, ref=ref, title=issue.get("title")),
                data["url"],
            )
            return state
        state["pending"] = True
        self._fire(EVENT_ISSUE_CLOSED, data)
        resolved = new_state in (ISSUE_CLOSED_COMPLETED, ISSUE_MERGED)
        closed_at = dt_util.parse_datetime(issue.get("closed_at") or "")
        date = dt_util.as_local(closed_at).strftime("%Y-%m-%d %H:%M") if closed_at else "?"
        body = messages.text(lang, new_state, kind=kind, ref=ref, date=date, title=data["title"])
        self._notify(
            EVENT_ISSUE_CLOSED,
            messages.text(
                lang, "closed_title", icon="🎉" if resolved else "📌", watch=self.watch_name
            ),
            body,
            data["url"],
            instruction=self.instruction if resolved else messages.text(lang, "read_comments"),
        )
        return state

    # ------------------------------------------------------------------
    # Image of a container registry
    # ------------------------------------------------------------------

    def _use_source(self, state: dict[str, Any]) -> None:
        """Without a repository in the watch, use the source told by the image."""
        if self.kind == SUBENTRY_IMAGE and not self.config.get(CONF_REPOSITORY):
            self.repository = state.get("source") or ""

    async def _async_check_image(self, previous: dict[str, Any] | None) -> dict[str, Any]:
        assert self.image is not None
        assert self.registry is not None
        digest = await self.registry.get_digest(self.image)
        state: dict[str, Any] = dict(previous or {})
        if state.get("digest") == digest:
            # Nothing was published: no other request.
            return state
        info = await self.registry.get_info(self.image, digest)
        old_digest = state.get("digest")
        old_version = state.get("version")
        state.update(
            digest=digest,
            version=info.version,
            source=info.source,
            revision=info.revision,
            created=info.created,
        )
        self._use_source(state)
        state["url"] = self.image_url
        # Versions of the last digests: the installed digest (read from an
        # entity, for example Portainer) is shown as its version.
        history = [item for item in state.get("history") or [] if item.get("digest") != digest]
        state["history"] = [{"digest": digest, "version": info.version}, *history][:HISTORY]
        if previous is None or old_digest is None:
            return state
        state.update(
            previous_digest=old_digest,
            previous_version=old_version,
            changed_at=dt_util.utcnow().isoformat(),
            pending=True,
        )
        self._new_image(state)
        return state

    def _new_image(self, state: dict[str, Any]) -> None:
        assert self.image is not None
        version = state.get("version") or short_digest(state["digest"])
        previous = state.get("previous_version") or short_digest(state.get("previous_digest"))
        data = {
            "image": str(self.image),
            "version": state.get("version"),
            "previous_version": state.get("previous_version"),
            "digest": state["digest"],
            "previous_digest": state.get("previous_digest"),
            "source": state.get("source"),
            "created": state.get("created"),
            "url": state.get("url"),
        }
        self._fire(EVENT_NEW_IMAGE, data)
        lang = messages.language(self.hass)
        self._notify(
            EVENT_NEW_IMAGE,
            messages.text(lang, "new_image_title", watch=self.watch_name, version=version),
            messages.text(
                lang,
                "new_image",
                image=str(self.image),
                previous=previous or messages.text(lang, "none"),
                version=version,
            ),
            data["url"],
        )

    # ------------------------------------------------------------------
    # Events and notification
    # ------------------------------------------------------------------

    def _fire(self, event: str, data: dict[str, Any]) -> None:
        self.hass.bus.async_fire(
            event,
            {
                "watch": self.watch_name,
                "watch_id": self.subentry.subentry_id,
                "watch_type": self.kind,
                "repository": self.repository or None,
                "instruction": self.instruction,
                **data,
            },
        )

    def _notify(
        self,
        event: str,
        title: str,
        body: str,
        url: str | None,
        *,
        instruction: str | None = None,
    ) -> None:
        if not self.config.get(CONF_NOTIFY, True):
            return
        instruction = self.instruction if instruction is None else instruction
        lang = messages.language(self.hass)
        message = body
        if instruction:
            message = f"{body}\n{messages.text(lang, 'instruction', instruction=instruction)}"
        notification = Notification(
            title=title,
            message=message,
            url=url,
            watch=self.watch_name,
            repository=self.repository or (str(self.image) if self.image else ""),
            instruction=self.instruction,
            event=event,
        )
        self.config_entry.async_create_background_task(
            self.hass, self.notifier.async_send(notification), f"{DOMAIN} notify {event}"
        )
