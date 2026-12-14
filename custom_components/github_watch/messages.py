"""Texts of the notifications, in English and in French.

The language is the one of Home Assistant (French when it starts with "fr",
English otherwise).
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "new_release_title": "🆕 {watch}: {tag}",
        "new_release": "New release of {repository}: {previous} → {tag}.",
        "new_releases": "{count} new releases of {repository}: {tags}.",
        "keyword_title": "🔎 {watch}: {tag}",
        "keyword": "« {text} » found in {tags} of {repository}:\n{excerpt}",
        "closed_title": "{icon} {watch}",
        "closed_completed": "{kind} {ref} was closed as completed on {date}: {title}",
        "closed_not_planned": "{kind} {ref} was closed as not planned on {date}: {title}",
        "merged": "{kind} {ref} was merged on {date}: {title}",
        "reopened_title": "🔄 {watch}",
        "reopened": "{kind} {ref} was reopened: {title}",
        "read_comments": "Read the last comments.",
        "fix_title": "🚀 {watch}: {tag}",
        "fix": "The fix of {ref} ({pull}) is in {tag} of {repository}.",
        "new_image_title": "🐳 {watch}: {version}",
        "new_image": "New image {image}: {previous} → {version}.",
        "instruction": "👉 {instruction}",
        "issue": "Issue",
        "pull": "Pull request",
        "none": "none",
    },
    "fr": {
        "new_release_title": "🆕 {watch} : {tag}",
        "new_release": "Nouvelle version de {repository} : {previous} → {tag}.",
        "new_releases": "{count} nouvelles versions de {repository} : {tags}.",
        "keyword_title": "🔎 {watch} : {tag}",
        "keyword": "« {text} » trouvé dans {tags} de {repository} :\n{excerpt}",
        "closed_title": "{icon} {watch}",
        "closed_completed": "{kind} {ref} a été fermé(e) comme résolu(e) le {date} : {title}",
        "closed_not_planned": "{kind} {ref} a été fermé(e) comme non retenu(e) le {date} : {title}",
        "merged": "{kind} {ref} a été fusionnée le {date} : {title}",
        "reopened_title": "🔄 {watch}",
        "reopened": "{kind} {ref} a été rouvert(e) : {title}",
        "read_comments": "Lire les derniers commentaires.",
        "fix_title": "🚀 {watch} : {tag}",
        "fix": "La correction de {ref} ({pull}) est dans {tag} de {repository}.",
        "new_image_title": "🐳 {watch} : {version}",
        "new_image": "Nouvelle image {image} : {previous} → {version}.",
        "instruction": "👉 {instruction}",
        "issue": "Le ticket",
        "pull": "La pull request",
        "none": "aucune",
    },
}


def language(hass: HomeAssistant) -> str:
    """Return the language of the notifications."""
    return "fr" if (hass.config.language or "").lower().startswith("fr") else "en"


def text(lang: str, key: str, **values: object) -> str:
    """Return a text with its values."""
    return TEXTS.get(lang, TEXTS["en"])[key].format(**values)
