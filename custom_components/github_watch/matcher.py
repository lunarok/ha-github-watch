"""Keywords and regular expressions searched in release notes."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import re

from .const import EXCERPT_LENGTH

# Release notes are cut to this length before the search.
MAX_TEXT = 200_000


class InvalidPatternError(ValueError):
    """The regular expression does not compile."""


@dataclass(frozen=True, slots=True)
class Match:
    """A keyword found in a text."""

    text: str
    excerpt: str
    start: int


def build_pattern(
    keywords: Iterable[str] | None, regex: str | None, case_sensitive: bool
) -> re.Pattern[str] | None:
    """Make one pattern of the keywords, or of the regular expression.

    The regular expression wins when both are given. Return ``None`` when
    there is nothing to search.
    """
    flags = 0 if case_sensitive else re.IGNORECASE
    if regex and regex.strip():
        try:
            return re.compile(regex.strip(), flags)
        except re.error as err:
            raise InvalidPatternError(str(err)) from err
    words = [word.strip() for word in keywords or () if word and word.strip()]
    if not words:
        return None
    # Longest first, so that "edge tpu" wins over "edge".
    words.sort(key=len, reverse=True)
    return re.compile("|".join(re.escape(word) for word in words), flags)


def search(pattern: re.Pattern[str], text: str | None) -> Match | None:
    """Return the first match in ``text`` with the text around it."""
    if not text:
        return None
    text = text[:MAX_TEXT]
    found = pattern.search(text)
    if found is None:
        return None
    start, end = found.span()
    margin = max(0, (EXCERPT_LENGTH - (end - start)) // 2)
    begin = max(0, start - margin)
    finish = min(len(text), end + margin)
    excerpt = text[begin:finish].strip()
    if begin > 0:
        excerpt = "…" + excerpt
    if finish < len(text):
        excerpt += "…"
    return Match(text=found.group(0), excerpt=excerpt, start=start)
