<p align="center"><img src="custom_components/github_watch/brand/logo@2x.png" alt="GitHub Watch" width="480"></p>

# GitHub Watch for Home Assistant

[Français](README.fr.md) · [Documentation](docs/en/README.md) · [Changelog](CHANGELOG.md)

GitHub Watch is a custom Home Assistant integration that watches GitHub for you,
and tells you what to do when something changes:

- **the latest release of a repository** (with or without pre-releases);
- **one issue or pull request**: open, closed as completed, closed as not
  planned, merged;
- **keywords or a regular expression in release notes**, searched in every
  release published since the last check.

Each watch has its own **instruction** (for example *"switch the image back to
latest after the update"*), added to the notification and to the events. A
notification is sent only on a real change, never after a restart.

It complements the official GitHub integration of Home Assistant, which follows
whole repositories of your account.

## Features

- Set up in the user interface: one entry, then one watch per thing followed.
- No account needed: works with the GitHub API without a token (60 requests
  per hour), with conditional requests that do not count when nothing changed.
  An optional read-only token raises the limit to 5,000.
- Sensors, binary sensors and one device per watch; events for automations.
- A Lovelace card, loaded by the integration: one line per watch, a coloured
  state, the instruction while a change is to do, and a **Seen** button.
- For a resolved issue, the first release that contains its fix.
- An `update` entity for the releases of what you run, and actions to add a
  watch or read release notes from a script.
- Notification through any action of yours (script, Telegram…) with the
  variables `title`, `message` and `url`, or through `notify` entities.
- Container images (Docker Hub, GHCR, any public registry) by tag: a new
  image and its version, without using the GitHub rate limit, and the image
  you run (for example from Portainer) in an `update` entity.
- English and French.

## Installation

With HACS: add `https://github.com/lunarok/ha-github-watch` as a custom
repository of type **Integration**, install **GitHub Watch**, restart Home
Assistant, then **Settings > Devices & services > Add integration > GitHub
Watch**. See the [documentation](docs/en/README.md) for every option, the
entities, the events and examples.

## Versions

GitHub Watch follows [semantic versioning](https://semver.org/) since 1.0.0:
the watches, entities, events, actions and card options you set up keep
working across 1.x releases. A breaking change waits for 2.0 and is listed
under "Breaking changes" in the [changelog](CHANGELOG.md).

Ideas for later: GitHub discussions. Suggestions are welcome in the
[issues](https://github.com/lunarok/ha-github-watch/issues).

GitHub Watch is not affiliated with GitHub. GitHub is a trademark of GitHub, Inc.

## License

GPL-3.0, see [LICENSE](LICENSE).
