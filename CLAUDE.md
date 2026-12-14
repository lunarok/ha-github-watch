# CLAUDE.md

Guidance for Claude (and any other contributor) working in this repository.

## What this is

GitHub Watch (`github_watch`) is a custom Home Assistant integration, installed
with HACS. It watches the latest release of a repository, the state of one issue
or pull request, and keywords in release notes, with a free-text "instruction"
per watch and a notification when something changes. It complements the
official GitHub integration of Home Assistant, it does not replace it.

## Rules

- **Public repository: no personal context.** No real IP address, person name,
  real entity ID, password or token, in code, tests, fixtures, screenshots,
  documentation or release notes. Use neutral values (`192.0.2.10`,
  `example.com`, `octo-org/example`, "Living room").
- **Never link a Claude conversation.** No `Claude-Session:` line and no
  `claude.ai` URL in commit messages, pull request titles or bodies, release
  notes or documentation. The CI fails when it finds one.
- Code, identifiers and comments in English. User interface, documentation and
  release notes in **English and French**.
- Modern integration: config flow only (no YAML), a data update coordinator,
  stable `unique_id`, `has_entity_name` and `translation_key` on every entity,
  diagnostics with secrets redacted, repairs for problems the user must fix.
  Target the "Silver" level of the Integration Quality Scale.

## Pull requests and releases

- Every pull request **bumps `version`** in
  `custom_components/github_watch/manifest.json` (SemVer, above the last tag).
- Every pull request fills **both** `## English` and `## Français` sections of
  the template (New / Fixes / Breaking changes). They become the release notes.
- Merging into `main` creates the tag `v<version>`, the GitHub release with
  `github_watch.zip`, and the entry of `CHANGELOG.md` (workflows
  `release-on-merge.yml` and `release.yml`). Do not edit `CHANGELOG.md` by hand.

## Translations

`strings.json` is the reference; `translations/en.json` and
`translations/fr.json` must have exactly the same keys
(`python3 .github/scripts/check_translations.py`).

## Checks to run before pushing

```bash
pip install -r requirements_test.txt   # Python 3.14
ruff check . && ruff format --check .
python3 .github/scripts/check_translations.py
python -m pytest -q
```

Hassfest and the HACS validation run in the CI only.
