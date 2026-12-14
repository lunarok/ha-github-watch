# Changelog

Every release, newest first, in English and in French. This file is updated by
the release workflow from the notes of the merged pull request.

Chaque version, de la plus récente à la plus ancienne, en anglais et en
français. Ce fichier est mis à jour par le workflow de release à partir des
notes de la pull request fusionnée.

## v0.0.1 (2026-12-14)

### English

#### New

- Base of the GitHub Watch integration (`github_watch`): manifest, config flow with a single entry, English and French translations.
- CI on every pull request: ruff, tests, translation keys, hassfest, HACS validation, mandatory version bump, mandatory English and French release notes, and no link to a Claude conversation in the title, body or commits.
- Every merged pull request is released: tag `v<version>`, GitHub release with these notes and `github_watch.zip`, and an entry in `CHANGELOG.md`.
- `CLAUDE.md`, pull request template and Dependabot.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Socle de l'intégration Veille GitHub (`github_watch`) : manifeste, config flow avec une seule entrée, traductions anglaise et française.
- CI sur chaque pull request : ruff, tests, clés de traduction, hassfest, validation HACS, montée de version obligatoire, notes de version anglaises et françaises obligatoires, et aucun lien vers une conversation Claude dans le titre, le corps ou les commits.
- Chaque pull request fusionnée produit une release : tag `v<version>`, release GitHub avec ces notes et `github_watch.zip`, et une entrée dans `CHANGELOG.md`.
- `CLAUDE.md`, modèle de pull request et Dependabot.

#### Corrections

- Aucune

#### Changements cassants

- Aucun
