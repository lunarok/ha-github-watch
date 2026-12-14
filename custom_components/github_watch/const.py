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
SUBENTRY_TYPES: Final = (SUBENTRY_RELEASE, SUBENTRY_ISSUE, SUBENTRY_KEYWORD)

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

# Default intervals, in hours.
DEFAULT_INTERVAL: Final = {
    SUBENTRY_RELEASE: 12.0,
    SUBENTRY_ISSUE: 6.0,
    SUBENTRY_KEYWORD: 12.0,
}
MIN_INTERVAL: Final = 0.25
MAX_INTERVAL: Final = 168.0

# Characters kept around a keyword found in release notes.
EXCERPT_LENGTH: Final = 200
