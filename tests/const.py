"""Shared values of the tests (neutral, fictional repositories)."""

from __future__ import annotations

from custom_components.github_watch.api import API_URL

REPOSITORY = "octo-org/example"
REPO_URL = f"{API_URL}/repos/{REPOSITORY}"
RATE_LIMIT_URL = f"{API_URL}/rate_limit"
RATE_LIMIT = {"resources": {"core": {"limit": 5000, "remaining": 4990, "reset": 1, "used": 10}}}
ANONYMOUS_RATE_LIMIT = {
    "resources": {"core": {"limit": 60, "remaining": 52, "reset": 1, "used": 8}}
}
