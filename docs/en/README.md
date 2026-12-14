# GitHub Watch: documentation

[Français](../fr/README.md) · [Back to the README](../../README.md)

- [Installation](#installation)
- [Configuration](#configuration)
- [Watches](#watches)
- [Entities](#entities)
- [Notifications](#notifications)
- [Events](#events)
- [Actions](#actions)
- [Lovelace card](#lovelace-card)
- [GitHub rate limit and token](#github-rate-limit-and-token)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Removal](#removal)

## Installation

### With HACS (recommended)

1. In HACS, open the menu ⋮ > **Custom repositories**.
2. Add `https://github.com/lunarok/ha-github-watch` with the type **Integration**.
3. Search for **GitHub Watch**, install it, and restart Home Assistant.

### By hand

1. Download `github_watch.zip` from the [latest release](https://github.com/lunarok/ha-github-watch/releases/latest).
2. Unzip it into `config/custom_components/github_watch/`.
3. Restart Home Assistant.

Home Assistant 2026.10 or later is required.

## Configuration

**Settings > Devices & services > Add integration > GitHub Watch.**

| Field | Description |
|---|---|
| Token | Optional. A fine-grained personal access token, read-only, public repositories only. Without it GitHub allows 60 requests per hour; with it, 5,000. See [GitHub rate limit and token](#github-rate-limit-and-token). |
| Send notifications | Turns every notification on or off. Events are always fired. |
| Notification action | Actions run for each notification, with the variables `title`, `message` and `url`. See [Notifications](#notifications). |
| Notification entities | `notify` entities that receive the message. |

The notification settings can be changed later with **Configure**; the token
with **Reconfigure**. There is a single GitHub Watch entry: the watches are
added to it.

## Watches

On the integration page, use **Watch a release**, **Watch an issue or a pull
request**, **Search a keyword in release notes** or **Watch a container
image**. Each watch is a device, and can be changed later (⋮ > **Reconfigure**).

Fields of every watch:

| Field | Description |
|---|---|
| Name | Name of the watch and of its device. Empty: the repository or the issue. |
| Instruction | What to do when the watch changes, for example *"Compare with the official model before switching"*. It is added to the notification and to the events. |
| Notify | Send a notification for this watch. |
| Check every | Hours between two checks (0.25 to 168). Defaults: 12 h for releases and keywords, 6 h for issues and images. |

### Release of a repository

| Field | Description |
|---|---|
| Repository | `owner/repository`, or the URL of the repository. |
| Include pre-releases | Also follow pre-releases (beta, release candidates). |
| Installed version | Optional. The version you run, for example `1.0`. The watch then has an **Update** entity, listed by the "Updates" card of Home Assistant when a newer release is out. |
| Entity of the installed version | Optional, instead of the installed version: an entity whose state is the version you run, or an `update` entity (its installed version is read). |

A leading `v` is ignored when versions are compared (`v1.2` is `1.2`).

### Issue or pull request

| Field | Description |
|---|---|
| Issue or pull request | `owner/repository#123`, or the URL of the issue or pull request. |

**First release with the fix.** When an issue is resolved, GitHub Watch looks
for the pull request that fixed it (the merged pull request of the same
repository that refers to the issue, merged closest to the closing). A merged
pull request is its own fix. Then, at each check, it looks for the first
release (not a pre-release) that contains it: its notes name the pull request
(`#123` or its URL), or its tag contains the merge commit. When it is found,
the watch is "to do" again, the event `github_watch_fix_released` is fired
and you are notified with the instruction, for example *"the fix of
home-assistant/core#123 is in 2027.1.0"*. The State sensor shows it in the
attributes **Fixed by** and **Fixed in**, and the card under the watch.

### Keyword in release notes

| Field | Description |
|---|---|
| Repository | `owner/repository`, or the URL of the repository. |
| Keywords | Any of these words or phrases. |
| Regular expression | Advanced: a Python regular expression. It replaces the keywords when given. |
| Case sensitive | Make a difference between upper and lower case. |
| Include pre-releases | Also search the notes of pre-releases. |
| Test text | Paste a release note to test the keywords or the expression: the result is shown and nothing is saved. Empty it to save the watch. |

Every release published since the last check is searched, not only the
latest one. Example of an expression that finds two words on the same line,
in either order:

```text
yolo[^\n]{0,120}(coral|edge ?tpu)|(coral|edge ?tpu)[^\n]{0,120}yolo
```

### Container image

| Field | Description |
|---|---|
| Image | Image and tag, as `docker pull` takes them: `nginx`, `octo-org/example:lts`, `ghcr.io/octo-org/example:stable`. Without a tag: `latest`. A digest (`@sha256:...`) is refused: it never changes. |
| Source repository | Optional. The GitHub repository whose releases match the image. Empty: the one the image declares, if any. |
| Entity of the installed image | Optional. An entity that tells which image runs: the update entity of the Portainer integration (its installed version is a short digest), or a sensor whose state is the version. The watch then has an **Update** entity. |

The watch follows the image published under the tag on Docker Hub, GitHub
(`ghcr.io`) or any other public registry (OCI Distribution API, anonymous
token). It tells you **that** a new image is out and **which version** it is:

- At each check, one `HEAD` request reads the digest of the tag. Docker Hub
  does not count `HEAD` requests in its pull limit, and the GitHub rate limit
  is not used at all.
- When the digest changes, the watch reads the version and the source of the
  image: the label `org.opencontainers.image.version` (and
  `org.opencontainers.image.source` for the repository). On Docker Hub, when
  the image has no version label, the version is the most precise other tag
  with the same digest (`latest` → `1.27.3`). Without any of these, the short
  digest (`sha256:0123456789ab`) stands for the version.
- The first check only records the image. Then each new image is "to do",
  fires `github_watch_new_image` and notifies you, for example
  *"New image ghcr.io/octo-org/example:stable: 1.1.0 → 1.2.0."*, with the
  instruction.

Good to know: the source declared by some images is the repository that
*packages* them (for example the official images of Docker Hub), not the one
of the application. Give the **Source repository** then, so that the link and
`github_watch.get_release_notes` point to the right releases. Private images
are not supported.

**Installed image.** GitHub Watch reads registries only: it does not see your
host. With an **Entity of the installed image**, the watch has an **Image
update** entity, listed by the "Updates" card of Home Assistant:

- The update entity of the [Portainer integration](https://www.home-assistant.io/integrations/portainer/)
  gives the digest of the image that runs (`sha256:0123456789ab`). It is the
  digest the registry publishes for the tag, so the watch shows it as the
  version it was published as (it keeps the versions of the last 20 digests
  it saw). A digest it never saw stays a digest.
- A digest different from the published one is an update; versions are
  compared as for a release watch.
- **Release notes** opens the notes of the GitHub release of the published
  version (tag `1.2.0` or `v1.2.0`), when the repository is known.
- The entity does not install anything: update the container with Portainer
  or your usual tool.

## Entities

| Watch | Entity | State | Attributes |
|---|---|---|---|
| Release | `sensor` Latest release | tag | release name, link, published at, pre-release, previous version, repository, instruction, to do, changed at |
| Issue / PR | `sensor` State | `open`, `closed_completed`, `closed_not_planned`, `merged` | title, link, reason, closed at, comments, labels, repository, number, instruction, fixed by, fixed in, to do, changed at |
| Image, with the entity of the installed image | `update` Image update | on when the installed image is not the published one | installed and published version, link, image, repository; release notes |
| Release, with an installed version | `update` Update | on when the latest release is newer than the installed version | installed and latest version, release link, repository |
| Issue / PR | `sensor` Comments | number of comments | |
| Keyword | `binary_sensor` Keyword found | on when the keyword is in the releases of the last change | version, excerpt (200 characters), link, found in, latest release, keywords or expression, instruction, to do, changed at |
| Image | `sensor` Published version | version (else short digest) | image, digest, previous version, previous digest, created at, revision, repository, link, instruction, to do, changed at |
| Every watch | `sensor` Last check (diagnostic) | time | |
| GitHub Watch | `sensor` GitHub requests left (diagnostic) | requests left | limit, reset, token, requests sent, not modified |

**To do** (`pending`) is `true` after a change that asks for an action (new
release, issue closed or merged, keyword found, new image), until it is acknowledged with
the **Seen** button of the card or the `github_watch.acknowledge` action. It
is kept across restarts. **Changed at** (`changed_at`) is the time of that
change. An issue that is reopened is no longer "to do".

## Notifications

A notification is sent only on a real change: a new release, an issue closed
or reopened, a keyword found in a new release. Nothing is sent at the first
check of a watch, after a restart of Home Assistant or after a failed check:
the last state seen is kept in the storage of Home Assistant.

The texts follow the language of Home Assistant (English or French). When an
issue is closed as completed (🎉) or a pull request is merged, the instruction
of the watch is added; when it is closed as not planned (📌), the
notification says to read the last comments.

### With an action (script, Telegram, ...)

The action receives the variables `title`, `message`, `url`, plus `watch`,
`repository`, `instruction` and `event`:

```yaml
- action: telegram_bot.send_message
  data:
    title: "{{ title }}"
    message: "{{ message }}\n{{ url }}"
```

or a script of yours:

```yaml
- action: script.send_notification
  data:
    title: "{{ title }}"
    message: "{{ message }}"
    url: "{{ url }}"
```

### With notify entities

The title and the message are sent with `notify.send_message`, with the link
at the end of the message.

## Events

| Event | When | Data |
|---|---|---|
| `github_watch_new_release` | new release(s) | `tag`, `name`, `url`, `published_at`, `prerelease`, `previous_tag`, `new_tags` |
| `github_watch_issue_closed` | issue closed or PR merged | `state`, `previous_state`, `title`, `url`, `number`, `is_pull`, `state_reason`, `closed_at` |
| `github_watch_issue_reopened` | issue reopened | same as above |
| `github_watch_fix_released` | first release with the fix of a resolved issue | `number`, `title`, `url`, `pull`, `pull_url`, `tag`, `release_url` |
| `github_watch_keyword_found` | keyword found in new release(s) | `tag`, `url`, `text`, `excerpt`, `matches` (tag, url, text, excerpt of each) |
| `github_watch_new_image` | new image under the tag | `image`, `version`, `previous_version`, `digest`, `previous_digest`, `source`, `created`, `url` |

Every event also has `watch`, `watch_id`, `watch_type`, `repository` and
`instruction`. Example of automation:

```yaml
triggers:
  - trigger: event
    event_type: github_watch_issue_closed
    event_data:
      state: closed_completed
actions:
  - action: persistent_notification.create
    data:
      title: "{{ trigger.event.data.watch }}"
      message: "{{ trigger.event.data.instruction }}"
```

## Actions

### `github_watch.refresh`

Checks watches now. Without an entity, every watch is checked.

```yaml
action: github_watch.refresh
data:
  entity_id: sensor.octo_org_example_latest_release
```

### `github_watch.acknowledge`

Marks the last change of watches as seen, like the **Seen** button of the
card: they are no longer "to do". Without an entity, every watch is
acknowledged. Any entity of a watch selects it.

```yaml
action: github_watch.acknowledge
data:
  entity_id: sensor.octo_org_example_latest_release
```

### `github_watch.add_watch`

Adds a watch from a script or an automation, with the same checks as the form
of the integration page (the repository or the issue must exist). It returns
`watch_id` and `title`.

| Field | Types | Description |
|---|---|---|
| `type` | all | `release`, `issue`, `keyword` or `image`. |
| `image` | image | Image and tag, for example `ghcr.io/octo-org/example:stable`. |
| `repository` | release, keyword, image | `owner/repo` or the URL of the repository (optional source for an image). |
| `issue` | issue | `owner/repo#123` or the URL of the issue or pull request. |
| `keywords` / `regex` | keyword | Keywords, or a regular expression. |
| `case_sensitive` | keyword | Default `false`. |
| `include_prereleases` | release, keyword | Default `false`. |
| `installed_version` / `installed_entity` | release | Installed version, or its entity (see above). |
| `installed_entity` | image | Entity of the installed image (see above). |
| `name`, `instruction`, `notify`, `interval` | all | As in the form. |

```yaml
action: github_watch.add_watch
data:
  type: issue
  issue: https://github.com/octo-org/example/issues/7
  instruction: Switch the image back to latest after the update
response_variable: watch
```

### `github_watch.get_release_notes`

Returns the notes of a release, for example to summarise them with an AI
task or to send them. Give a watch (`entity_id`, any entity of the watch) or a
`repository`, and optionally a `tag` (default: the latest release). The
answer holds `repository`, `tag`, `name`, `url`, `published_at`, `prerelease`
and `body` (Markdown text).

```yaml
action: github_watch.get_release_notes
data:
  repository: octo-org/example
  tag: v1.2.0
response_variable: notes
```

## Lovelace card

The integration loads its card itself: there is no resource to add. After the
installation or an update, reload the page of your browser once.

**Edit dashboard > Add card > GitHub Watch.** Every option is in the visual
editor. In YAML:

```yaml
type: custom:github-watch-card
title: GitHub Watch
only_pending: false
max_items: 10
filter:
  - release
  - issue
```

| Option | Description |
|---|---|
| `title` | Title of the card. Empty: no title. Default: *GitHub Watch*. |
| `entry` | ID of the GitHub Watch entry. Optional: there is a single entry. |
| `filter` | Types shown: `release`, `issue`, `pull`, `keyword`, `image`. Default: all. |
| `only_pending` | Only the watches with a change to do. Default: `false`. |
| `max_items` | Most watches shown. Default: all. |

Each line shows the type of the watch, its name (opens the entity), the
repository, the state as a badge, the date of the last change and a link to
GitHub. The lines are sorted by last change, newest first.

| Badge | When |
|---|---|
| New release (blue) | a release came out and was not seen yet |
| Release (grey) | the latest release, already seen |
| Open (green) | the issue or pull request is open |
| Resolved (purple) / Merged (purple) | closed as completed, or merged |
| Not planned (grey) | closed as not planned, or pull request closed without merge |
| Keyword found (orange) / Not found (grey) | keyword in the latest releases checked |
| Unavailable (grey) | the watch could not be checked |

While a change is **to do** (new release, issue resolved or closed, keyword
found), the instruction of the watch is shown below it, with a **Seen**
button. **Seen** acknowledges the change (like the action
`github_watch.acknowledge`): the line stays, without the instruction. The
excerpt of a keyword found is shown with the keyword highlighted.

The card follows the theme (light or dark) and the language (English or
French) of your profile, and fits a phone screen.

## GitHub rate limit and token

Without a token GitHub allows **60 requests per hour** for your IP address,
for every watch together (and for anything else on your network that uses the
GitHub API without a token). Each check of a watch is one request. GitHub
Watch uses conditional requests (`ETag`): an unchanged answer (`304`) does
not count. When only a few requests are left, the checks wait until the
limit resets, and the last state is kept. A repair warns you when your
watches plan more requests than GitHub allows without a token.

To create a token: GitHub > **Settings > Developer settings > Personal access
tokens > Fine-grained tokens > Generate new token**, with **Public
repositories (read-only)** and no other permission. Paste it in the
configuration (**Reconfigure** on the integration page).

## Troubleshooting

- **A watch is unavailable.** Look at the log of Home Assistant. A repair is
  raised when the repository or the issue is not found anymore (deleted,
  renamed or private).
- **"GitHub refused the token".** The token expired or was revoked: Home
  Assistant asks for a new one (or none).
- **No notification.** Check that notifications are on (Configure), that the
  watch has **Notify** on, and the diagnostics (⋮ > Download diagnostics):
  `notifier.last_error` holds the last error of the action.
- **Debug log:**

  ```yaml
  logger:
    logs:
      custom_components.github_watch: debug
  ```

## FAQ

**What is the difference with the official GitHub integration?** The
official integration follows whole repositories of your account (latest
release, issues count, last commit). GitHub Watch follows one issue or pull
request, searches keywords in release notes, and has an instruction and a
notification per watch. Both can be used together.

**Are private repositories supported?** Not yet: GitHub Watch is meant for
public repositories and public images.

**Does it update my containers?** No. An image watch tells you that a new
image is published and its version. To update a container, use a tool that
sees your host, such as Portainer; give its update entity to the watch to see
the installed version (see "Installed image").

**Does the integration write anything on GitHub?** No, it only reads.

## Removal

1. **Settings > Devices & services > GitHub Watch > ⋮ > Delete.**
2. Uninstall it in HACS (or delete `custom_components/github_watch`), then
   restart Home Assistant.

The stored state of the watches is deleted with the entry.
