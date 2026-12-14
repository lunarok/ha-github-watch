"""Constants of the GitHub Watch integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "github_watch"
NAME: Final = "GitHub Watch"
MANUFACTURER: Final = "GitHub"
GITHUB_URL: Final = "https://github.com"

# Main entry: data.
CONF_TOKEN: Final = "token"
# Main entry: options (notification).
CONF_NOTIFY_ENABLED: Final = "notify_enabled"
CONF_NOTIFY_ACTION: Final = "notify_action"
CONF_NOTIFY_ENTITIES: Final = "notify_entities"

# Watches (subentries).
SUBENTRY_RELEASE: Final = "release"
SUBENTRY_ISSUE: Final = "issue"
SUBENTRY_KEYWORD: Final = "keyword"
SUBENTRY_IMAGE: Final = "image"
SUBENTRY_TYPES: Final = (SUBENTRY_RELEASE, SUBENTRY_ISSUE, SUBENTRY_KEYWORD, SUBENTRY_IMAGE)
# Watches that read the GitHub API (an image watch reads a container registry).
GITHUB_TYPES: Final = (SUBENTRY_RELEASE, SUBENTRY_ISSUE, SUBENTRY_KEYWORD)

CONF_NAME: Final = "name"
CONF_REPOSITORY: Final = "repository"
CONF_ISSUE: Final = "issue"
CONF_NUMBER: Final = "number"
CONF_IS_PULL: Final = "is_pull"
CONF_INSTRUCTION: Final = "instruction"
CONF_NOTIFY: Final = "notify"
CONF_INTERVAL: Final = "interval"
CONF_PRERELEASES: Final = "include_prereleases"
CONF_KEYWORDS: Final = "keywords"
CONF_REGEX: Final = "regex"
CONF_CASE_SENSITIVE: Final = "case_sensitive"
CONF_TEST_TEXT: Final = "test_text"
CONF_INSTALLED_VERSION: Final = "installed_version"
CONF_INSTALLED_ENTITY: Final = "installed_entity"
CONF_IMAGE: Final = "image"

# Default intervals, in hours.
DEFAULT_INTERVAL: Final = {
    SUBENTRY_RELEASE: 12.0,
    SUBENTRY_ISSUE: 6.0,
    SUBENTRY_KEYWORD: 12.0,
    SUBENTRY_IMAGE: 6.0,
}
MIN_INTERVAL: Final = 0.25
MAX_INTERVAL: Final = 168.0

# Characters kept around a keyword found in release notes.
EXCERPT_LENGTH: Final = 200

# Events.
EVENT_NEW_RELEASE: Final = f"{DOMAIN}_new_release"
EVENT_ISSUE_CLOSED: Final = f"{DOMAIN}_issue_closed"
EVENT_ISSUE_REOPENED: Final = f"{DOMAIN}_issue_reopened"
EVENT_KEYWORD_FOUND: Final = f"{DOMAIN}_keyword_found"
EVENT_FIX_RELEASED: Final = f"{DOMAIN}_fix_released"
EVENT_NEW_IMAGE: Final = f"{DOMAIN}_new_image"

# Dispatcher signal sent when the state of a watch changes (for the cards).
SIGNAL_WATCHES_UPDATED: Final = f"{DOMAIN}_watches_updated"

# States of an issue or pull request.
ISSUE_OPEN: Final = "open"
ISSUE_CLOSED_COMPLETED: Final = "closed_completed"
ISSUE_CLOSED_NOT_PLANNED: Final = "closed_not_planned"
ISSUE_MERGED: Final = "merged"
ISSUE_STATES: Final = [ISSUE_OPEN, ISSUE_CLOSED_COMPLETED, ISSUE_CLOSED_NOT_PLANNED, ISSUE_MERGED]

# Requests per hour allowed by GitHub without a token.
ANONYMOUS_LIMIT: Final = 60
