# Changelog

Every release, newest first, in English and in French. This file is updated by
the release workflow from the notes of the merged pull request.

Chaque version, de la plus récente à la plus ancienne, en anglais et en
français. Ce fichier est mis à jour par le workflow de release à partir des
notes de la pull request fusionnée.

## v1.0.0 (2026-12-14)

### English

#### New

- **GitHub Watch 1.0.0.** Every point of the roadmap is delivered: releases, issues and pull requests, keywords in release notes, container images, the Lovelace card, the `update` entities and the actions.
- From now on, GitHub Watch follows semantic versioning: the watches, entities, events, actions and card options you set up keep working across 1.x releases. A breaking change waits for 2.0.
- More tests of the registry client (tokens, errors, unusual manifests).

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- **Veille GitHub 1.0.0.** Toute la feuille de route est livrée : versions, tickets et pull requests, mots-clés dans les notes de version, images de conteneurs, carte Lovelace, entités `update` et actions.
- Désormais, Veille GitHub suit le versionnage sémantique : les veilles, entités, événements, actions et options de carte que vous avez configurés continuent de fonctionner dans toutes les versions 1.x. Un changement cassant attend la 2.0.
- Davantage de tests du client des registres (jetons, erreurs, manifestes inhabituels).

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.4.1 (2026-12-14)

### English

#### New

- An image watch can name the **entity of the installed image**: the update entity of the Portainer integration (its installed version is a short digest), or a sensor whose state is the version.
- The watch keeps the versions of the last 20 digests it saw, so the installed digest is shown as the version it was published as, in a new **Image update** entity listed by the "Updates" card. A digest it never saw stays a digest; a different digest is an update.
- **Release notes** of that entity: the notes of the GitHub release of the published version (tag `1.2.0` or `v1.2.0`).
- The card shows the installed version while an update is available.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Une veille d'image peut indiquer l'**entité de l'image installée** : l'entité de mise à jour de l'intégration Portainer (sa version installée est un digest court), ou un capteur dont l'état est la version.
- La veille garde les versions des 20 derniers digests vus : le digest installé est donc affiché comme la version sous laquelle il a été publié, dans une nouvelle entité **Mise à jour de l'image** listée par la carte « Mises à jour ». Un digest jamais vu reste un digest ; un digest différent est une mise à jour.
- **Notes de version** de cette entité : les notes de la version GitHub correspondant à la version publiée (étiquette `1.2.0` ou `v1.2.0`).
- La carte affiche la version installée tant qu'une mise à jour est disponible.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.4.0 (2026-12-14)

### English

#### New

- New kind of watch **Container image**: follows the image published under a tag of Docker Hub, GitHub (`ghcr.io`) or any other public registry, for example `ghcr.io/octo-org/example:stable` or `nginx`.
- Each check is a single `HEAD` request on the manifest: free on Docker Hub, and the GitHub rate limit is not used. Image watches do not count in the "token needed" repair.
- When a new image is published, the watch reads its version (label `org.opencontainers.image.version`, or on Docker Hub the most precise tag with the same digest) and its GitHub repository (label `org.opencontainers.image.source`, or the **Source repository** of the watch). Without a version, the short digest is shown.
- Sensor **Published version**, event `github_watch_new_image`, notification with the instruction, "New image" badge in the card, `image` type in `github_watch.add_watch`.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Nouveau type de veille **Image de conteneur** : suit l'image publiée sous une étiquette de Docker Hub, de GitHub (`ghcr.io`) ou de tout autre registre public, par exemple `ghcr.io/octo-org/example:stable` ou `nginx`.
- Chaque vérification est une seule requête `HEAD` sur le manifeste : gratuite sur Docker Hub, et la limite de GitHub n'est pas utilisée. Les veilles d'image ne comptent pas dans la réparation « jeton nécessaire ».
- Quand une nouvelle image est publiée, la veille lit sa version (label `org.opencontainers.image.version`, ou sur Docker Hub l'étiquette la plus précise de même digest) et son dépôt GitHub (label `org.opencontainers.image.source`, ou le **Dépôt source** de la veille). Sans version, le digest court est affiché.
- Capteur **Version publiée**, événement `github_watch_new_image`, notification avec la consigne, badge « Nouvelle image » dans la carte, type `image` dans `github_watch.add_watch`.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.3.0 (2026-12-14)

### English

#### New

- **First release with the fix of an issue.** When an issue is resolved, GitHub Watch finds the pull request that fixed it, then the first release (not a pre-release) that contains it: its notes name the pull request, or its tag contains the merge commit. When found, the watch is "to do" again, the event `github_watch_fix_released` is fired and you are notified with the instruction (for example "the fix of octo-org/example#7 (#12) is in v1.2"). A merged pull request is its own fix.
- The State sensor has the attributes **Fixed by** and **Fixed in**; the card shows "Fixed in …" under the watch.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- **Première version avec la correction d'un ticket.** Quand un ticket est résolu, Veille GitHub trouve la pull request qui l'a corrigé, puis la première version (hors préversion) qui la contient : ses notes citent la pull request, ou son tag contient le commit de fusion. Une fois trouvée, la veille redevient « à faire », l'événement `github_watch_fix_released` est envoyé et vous êtes notifié avec la consigne (par exemple « la correction de octo-org/example#7 (#12) est dans v1.2 »). Une pull request fusionnée est sa propre correction.
- Le capteur État a les attributs **Corrigé par** et **Corrigé dans** ; la carte affiche « Corrigé dans … » sous la veille.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.2.2 (2026-12-14)

### English

#### New

- A release watch can know the version you run: typed (**Installed version**) or read from an entity (**Entity of the installed version**: its state, or the installed version of an `update` entity). The watch then has an **Update** entity, listed by the "Updates" card of Home Assistant when a newer release is out. A leading `v` is ignored when versions are compared.
- `github_watch.add_watch` accepts `installed_version` and `installed_entity`.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Une veille de version peut connaître la version que vous utilisez : saisie (**Version installée**) ou lue dans une entité (**Entité de la version installée** : son état, ou la version installée d'une entité `update`). La veille a alors une entité **Mise à jour**, listée par la carte « Mises à jour » de Home Assistant quand une version plus récente est sortie. Un `v` initial est ignoré pour comparer les versions.
- `github_watch.add_watch` accepte `installed_version` et `installed_entity`.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.2.1 (2026-12-14)

### English

#### New

- New action `github_watch.add_watch`: adds a watch (release, issue or pull request, keyword) from a script or an automation, with the same checks and errors as the form of the integration page. It returns the ID and the title of the watch.
- New action `github_watch.get_release_notes`: returns the notes of the latest release, or of a tag, of a watch or of any repository (text, link, date), for example to summarise them.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Nouvelle action `github_watch.add_watch` : ajoute une veille (version, ticket ou pull request, mot-clé) depuis un script ou une automatisation, avec les mêmes vérifications et erreurs que le formulaire de la page de l'intégration. Elle renvoie l'ID et le titre de la veille.
- Nouvelle action `github_watch.get_release_notes` : renvoie les notes de la dernière version, ou d'un tag, d'une veille ou de n'importe quel dépôt (texte, lien, date), par exemple pour les résumer.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.2.0 (2026-12-14)

### English

#### New

- **GitHub Watch card**, loaded by the integration (no Lovelace resource to add): one line per watch, sorted by last change, with its type, repository, a coloured state badge (open, resolved, not planned, merged, new release, keyword found), the date of the change and a link to GitHub.
- While a change is to do, the card shows the instruction of the watch and a **Seen** button that acknowledges it. The excerpt of a keyword found is highlighted.
- Options `title`, `entry`, `filter`, `only_pending` and `max_items`, all in the visual editor. Light and dark themes, phone screens, English and French.
- After the update, reload the page of the browser once.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- **Carte Veille GitHub**, chargée par l'intégration (aucune ressource Lovelace à ajouter) : une ligne par veille, triée par dernier changement, avec son type, le dépôt, un badge d'état en couleur (ouvert, résolu, non retenu, fusionnée, nouvelle version, mot-clé trouvé), la date du changement et un lien vers GitHub.
- Tant qu'un changement est à faire, la carte affiche la consigne de la veille et un bouton **Vu** qui le marque comme vu. L'extrait d'un mot-clé trouvé est surligné.
- Options `title`, `entry`, `filter`, `only_pending` et `max_items`, toutes dans l'éditeur visuel. Thèmes clair et sombre, écrans de téléphone, anglais et français.
- Après la mise à jour, rechargez une fois la page du navigateur.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.1.2 (2026-12-14)

### English

#### New

- New action `github_watch.acknowledge`: marks the last change of watches as seen (the future "Seen" button of the card). Without an entity, every watch is acknowledged. The next check is not moved, and the acknowledgement is kept across restarts.
- The main entity of each watch (Latest release, State, Keyword found) has two new attributes: `pending` (a change is still to do) and `changed_at`.
- Websocket commands `github_watch/watches`, `github_watch/subscribe` and `github_watch/acknowledge`, used by the Lovelace card of 0.2.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- Nouvelle action `github_watch.acknowledge` : marque le dernier changement des veilles comme vu (le futur bouton « Vu » de la carte). Sans entité, toutes les veilles sont marquées. La prochaine vérification n'est pas déplacée, et l'accusé est gardé après un redémarrage.
- L'entité principale de chaque veille (Dernière version, État, Mot-clé trouvé) a deux nouveaux attributs : `pending` (un changement reste à faire) et `changed_at`.
- Commandes websocket `github_watch/watches`, `github_watch/subscribe` et `github_watch/acknowledge`, utilisées par la carte Lovelace de la 0.2.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.1.1 (2026-12-14)

### English

#### New

- None

#### Fixes

- After a restart, a watch is checked again one interval after its last check, not one interval after the restart. Before, restarts closer together than the interval could postpone a check again and again.
- The "GitHub requests left" sensor is known right after a restart, also without a token. Before, it stayed unknown until the next check of a watch, hours later.

#### Breaking changes

- None

### Français

#### Nouveautés

- Aucune

#### Corrections

- Après un redémarrage, une veille est de nouveau vérifiée un intervalle après sa dernière vérification, et non un intervalle après le redémarrage. Avant, des redémarrages plus rapprochés que l'intervalle pouvaient repousser une vérification indéfiniment.
- Le capteur « Requêtes GitHub restantes » est connu dès le redémarrage, aussi sans jeton. Avant, il restait inconnu jusqu'à la vérification suivante d'une veille, des heures plus tard.

#### Changements cassants

- Aucun

## v0.1.0 (2026-12-14)

### English

#### New

- **Version 0.1.0**: first complete version of GitHub Watch. It watches the latest release of a repository, one issue or pull request, and keywords in release notes, with an instruction and a notification per watch.
- Original icon and logo, shown by Home Assistant and HACS (light and dark themes).
- Full documentation in English and French: installation, step-by-step configuration, entities, notifications with examples, events, actions, GitHub rate limit and token, troubleshooting, FAQ and removal. The configuration forms link to it.
- Quality scale file (Silver level) and tests of the translations and of the brand files.

#### Fixes

- None

#### Breaking changes

- None

### Français

#### Nouveautés

- **Version 0.1.0** : première version complète de Veille GitHub. Elle suit la dernière version d'un dépôt, un ticket ou une pull request précis, et des mots-clés dans les notes de version, avec une consigne et une notification par veille.
- Icône et logo originaux, affichés par Home Assistant et HACS (thèmes clair et sombre).
- Documentation complète en anglais et en français : installation, configuration pas à pas, entités, notifications avec exemples, événements, actions, limite de GitHub et jeton, dépannage, FAQ et suppression. Les formulaires de configuration y renvoient.
- Fichier d'échelle de qualité (niveau Silver) et tests des traductions et des fichiers d'image.

#### Corrections

- Aucune

#### Changements cassants

- Aucun

## v0.0.3 (2026-12-14)

### English

#### New

- One device per watch, with its entities: **Latest release** (tag, with name, link, date, pre-release and previous version), **State** of an issue or pull request (`open`, `closed_completed`, `closed_not_planned`, `merged`, translated) and its **Comments**, **Keyword found** (version, 200-character excerpt, link), **Last check**, and **GitHub requests left** for the integration.
- The state of each watch is kept in the storage of Home Assistant: no notification at the first check, after a restart or after a failed check. A recent state is reused at startup, which saves requests.
- When several releases came out between two checks, they are all reported, and the keyword is searched in each of them.
- Events `github_watch_new_release`, `github_watch_issue_closed`, `github_watch_issue_reopened` and `github_watch_keyword_found`, with the instruction and the links.
- Notification through the chosen action (variables `title`, `message`, `url`) and/or `notify` entities, in English or French. When an issue is resolved the instruction is added, when it is not planned the notification says to read the last comments.
- Action `github_watch.refresh` (some watches or all), diagnostics with the token and notification targets redacted, repairs when a watch is not found anymore or when the watches need more requests than GitHub allows without a token.

#### Fixes

- The tests run with Home Assistant 2026.10, the minimum version of the integration.

#### Breaking changes

- None

### Français

#### Nouveautés

- Un appareil par veille, avec ses entités : **Dernière version** (tag, avec nom, lien, date, préversion et version précédente), **État** d'un ticket ou d'une pull request (`open`, `closed_completed`, `closed_not_planned`, `merged`, traduits) et ses **Commentaires**, **Mot-clé trouvé** (version, extrait de 200 caractères, lien), **Dernière vérification**, et **Requêtes GitHub restantes** pour l'intégration.
- L'état de chaque veille est gardé dans le stockage de Home Assistant : pas de notification à la première vérification, après un redémarrage ou après une vérification en échec. Un état récent est réutilisé au démarrage, ce qui économise des requêtes.
- Quand plusieurs versions sont sorties entre deux vérifications, elles sont toutes signalées, et le mot-clé est cherché dans chacune.
- Événements `github_watch_new_release`, `github_watch_issue_closed`, `github_watch_issue_reopened` et `github_watch_keyword_found`, avec la consigne et les liens.
- Notification par l'action choisie (variables `title`, `message`, `url`) et/ou des entités `notify`, en anglais ou en français. Pour un ticket résolu la consigne est ajoutée, pour un ticket non retenu la notification invite à lire les derniers commentaires.
- Action `github_watch.refresh` (certaines veilles ou toutes), diagnostics avec le jeton et les destinataires masqués, réparations quand une veille est introuvable ou quand les veilles demandent plus de requêtes que GitHub n'en autorise sans jeton.

#### Corrections

- Les tests tournent avec Home Assistant 2026.10, la version minimale de l'intégration.

#### Changements cassants

- Aucun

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
