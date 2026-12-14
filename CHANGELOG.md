# Changelog

Every release, newest first, in English and in French. This file is updated by
the release workflow from the notes of the merged pull request.

Chaque version, de la plus récente à la plus ancienne, en anglais et en
français. Ce fichier est mis à jour par le workflow de release à partir des
notes de la pull request fusionnée.

## v0.0.2 (2026-12-14)

### English

#### New

- GitHub API client: conditional requests with `ETag` (a `304` answer does not count in the rate limit), rate limit read from the headers, a few requests kept for the user's own actions.
- Main entry: optional token (checked against GitHub), notification action (script syntax, with the variables `title`, `message`, `url`), `notify` entities, and an on/off switch. Reconfiguration and reauthentication of the token, options for the notification.
- Watches, each a subentry: **Release** of a repository (with or without pre-releases), **Issue or pull request** (`owner/repo#123` or a pasted URL), **Keyword in release notes** (keywords or a regular expression, case sensitive or not, with a test of the expression in the form). Name, instruction, notification and interval for each.
- Validation when a watch is added or changed (the repository or issue exists, valid expression, no duplicate), with errors translated in English and French.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Client de l'API GitHub : requêtes conditionnelles avec `ETag` (une réponse `304` ne compte pas dans la limite), limite de requêtes lue dans les en-têtes, quelques requêtes gardées pour les actions de l'utilisateur.
- Entrée principale : jeton facultatif (vérifié auprès de GitHub), action de notification (syntaxe des scripts, avec les variables `title`, `message`, `url`), entités `notify` et activation des notifications. Reconfiguration et réauthentification du jeton, options de notification.
- Veilles, chacune en sous-entrée : **Version** d'un dépôt (avec ou sans préversions), **Ticket ou pull request** (`propriétaire/dépôt#123` ou URL collée), **Mot-clé dans les notes de version** (mots-clés ou expression régulière, sensible à la casse ou non, avec un test de l'expression dans le formulaire). Nom, consigne, notification et fréquence pour chacune.
- Validation à l'ajout ou à la modification d'une veille (le dépôt ou le ticket existe, expression valide, pas de doublon), avec des erreurs traduites en anglais et en français.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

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
