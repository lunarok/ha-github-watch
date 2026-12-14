# Veille GitHub : documentation

[English](../en/README.md) · [Retour au README](../../README.fr.md)

- [Installation](#installation)
- [Configuration](#configuration)
- [Veilles](#veilles)
- [Entités](#entités)
- [Notifications](#notifications)
- [Événements](#événements)
- [Actions](#actions)
- [Carte Lovelace](#carte-lovelace)
- [Limite de GitHub et jeton](#limite-de-github-et-jeton)
- [Dépannage](#dépannage)
- [FAQ](#faq)
- [Suppression](#suppression)

## Installation

### Avec HACS (recommandé)

1. Dans HACS, ouvrez le menu ⋮ > **Dépôts personnalisés**.
2. Ajoutez `https://github.com/lunarok/ha-github-watch` avec le type **Intégration**.
3. Cherchez **GitHub Watch**, installez-la, puis redémarrez Home Assistant.

### À la main

1. Téléchargez `github_watch.zip` depuis la [dernière version](https://github.com/lunarok/ha-github-watch/releases/latest).
2. Décompressez-le dans `config/custom_components/github_watch/`.
3. Redémarrez Home Assistant.

Home Assistant 2026.10 ou plus récent est nécessaire.

## Configuration

**Paramètres > Appareils et services > Ajouter une intégration > GitHub Watch.**

| Champ | Description |
|---|---|
| Jeton | Facultatif. Un jeton d'accès personnel « fine-grained », en lecture seule, sur les dépôts publics seulement. Sans jeton, GitHub autorise 60 requêtes par heure ; avec, 5 000. Voir [Limite de GitHub et jeton](#limite-de-github-et-jeton). |
| Envoyer des notifications | Active ou coupe toutes les notifications. Les événements sont toujours émis. |
| Action de notification | Actions lancées à chaque notification, avec les variables `title`, `message` et `url`. Voir [Notifications](#notifications). |
| Entités de notification | Entités `notify` qui reçoivent le message. |

Les réglages de notification se changent ensuite avec **Configurer**, le jeton
avec **Reconfigurer**. Il n'y a qu'une entrée Veille GitHub : les veilles y
sont ajoutées.

## Veilles

Sur la page de l'intégration, utilisez **Suivre une version**, **Suivre un
ticket ou une pull request**, **Chercher un mot-clé dans les notes de
version** ou **Suivre une image de conteneur**. Chaque veille est un appareil, modifiable ensuite (⋮ >
**Reconfigurer**).

Champs de toutes les veilles :

| Champ | Description |
|---|---|
| Nom | Nom de la veille et de son appareil. Vide : le dépôt ou le ticket. |
| Consigne | Ce qu'il faudra faire quand la veille change, par exemple *« Comparer avec le modèle officiel avant de changer »*. Elle est ajoutée à la notification et aux événements. |
| Notifier | Envoyer une notification pour cette veille. |
| Vérifier toutes les | Heures entre deux vérifications (de 0,25 à 168). Par défaut : 12 h pour les versions et les mots-clés, 6 h pour les tickets et les images. |

### Version d'un dépôt

| Champ | Description |
|---|---|
| Dépôt | `propriétaire/dépôt`, ou l'URL du dépôt. |
| Inclure les préversions | Suivre aussi les préversions (bêta, release candidates). |
| Version installée | Facultatif. La version que vous utilisez, par exemple `1.0`. La veille a alors une entité **Mise à jour**, listée par la carte « Mises à jour » de Home Assistant quand une version plus récente est sortie. |
| Entité de la version installée | Facultatif, à la place de la version installée : une entité dont l'état est la version utilisée, ou une entité `update` (sa version installée est lue). |

Un `v` initial est ignoré pour comparer les versions (`v1.2` vaut `1.2`).

### Ticket ou pull request

| Champ | Description |
|---|---|
| Ticket ou pull request | `propriétaire/dépôt#123`, ou l'URL du ticket ou de la pull request. |

**Première version avec la correction.** Quand un ticket est résolu, Veille
GitHub cherche la pull request qui l'a corrigé (la pull request fusionnée du
même dépôt qui mentionne le ticket, fusionnée au plus près de la fermeture).
Une pull request fusionnée est sa propre correction. Ensuite, à chaque
vérification, elle cherche la première version (hors préversion) qui la
contient : ses notes citent la pull request (`#123` ou son URL), ou son tag
contient le commit de fusion. Quand elle est trouvée, la veille redevient « à
faire », l'événement `github_watch_fix_released` est envoyé et vous êtes
notifié avec la consigne, par exemple *« la correction de
home-assistant/core#123 est dans 2027.1.0 »*. Le capteur État l'affiche dans
les attributs **Corrigé par** et **Corrigé dans**, et la carte sous la veille.

### Mot-clé dans les notes de version

| Champ | Description |
|---|---|
| Dépôt | `propriétaire/dépôt`, ou l'URL du dépôt. |
| Mots-clés | N'importe lequel de ces mots ou expressions. |
| Expression régulière | Avancé : une expression régulière Python. Elle remplace les mots-clés si elle est donnée. |
| Sensible à la casse | Distinguer majuscules et minuscules. |
| Inclure les préversions | Fouiller aussi les notes des préversions. |
| Texte de test | Collez une note de version pour tester les mots-clés ou l'expression : le résultat s'affiche et rien n'est enregistré. Videz-le pour enregistrer la veille. |

Toutes les versions publiées depuis la dernière vérification sont fouillées,
pas seulement la dernière. Exemple d'expression qui trouve deux mots sur la
même ligne, dans un ordre ou dans l'autre :

```text
yolo[^\n]{0,120}(coral|edge ?tpu)|(coral|edge ?tpu)[^\n]{0,120}yolo
```

### Image de conteneur

| Champ | Description |
|---|---|
| Image | Image et étiquette, comme `docker pull` les prend : `nginx`, `octo-org/example:lts`, `ghcr.io/octo-org/example:stable`. Sans étiquette : `latest`. Un digest (`@sha256:...`) est refusé : il ne change jamais. |
| Dépôt source | Facultatif. Le dépôt GitHub dont les versions correspondent à l'image. Vide : celui que l'image déclare, s'il existe. |
| Entité de l'image installée | Facultatif. Une entité qui dit quelle image tourne : l'entité de mise à jour de l'intégration Portainer (sa version installée est un digest court), ou un capteur dont l'état est la version. La veille a alors une entité **Mise à jour**. |

La veille suit l'image publiée sous l'étiquette sur Docker Hub, GitHub
(`ghcr.io`) ou tout autre registre public (API OCI Distribution, jeton
anonyme). Elle vous dit **qu'une** nouvelle image est sortie et **quelle
version** c'est :

- À chaque vérification, une requête `HEAD` lit le digest de l'étiquette.
  Docker Hub ne compte pas les requêtes `HEAD` dans sa limite de
  téléchargements, et la limite de GitHub n'est pas du tout utilisée.
- Quand le digest change, la veille lit la version et la source de l'image :
  le label `org.opencontainers.image.version` (et
  `org.opencontainers.image.source` pour le dépôt). Sur Docker Hub, quand
  l'image n'a pas de label de version, la version est l'autre étiquette la
  plus précise qui a le même digest (`latest` → `1.27.3`). À défaut, le
  digest court (`sha256:0123456789ab`) tient lieu de version.
- La première vérification ne fait qu'enregistrer l'image. Ensuite, chaque
  nouvelle image est « à faire », déclenche `github_watch_new_image` et vous
  notifie, par exemple *« Nouvelle image ghcr.io/octo-org/example:stable :
  1.1.0 → 1.2.0. »*, avec la consigne.

Bon à savoir : la source déclarée par certaines images est le dépôt qui les
*empaquette* (par exemple les images officielles de Docker Hub), pas celui de
l'application. Indiquez alors le **Dépôt source**, pour que le lien et
`github_watch.get_release_notes` pointent vers les bonnes versions. Les images
privées ne sont pas prises en charge.

**Image installée.** Veille GitHub ne lit que les registres : elle ne voit pas
votre hôte. Avec une **Entité de l'image installée**, la veille a une entité
**Mise à jour de l'image**, listée par la carte « Mises à jour » de Home
Assistant :

- L'entité de mise à jour de l'[intégration Portainer](https://www.home-assistant.io/integrations/portainer/)
  donne le digest de l'image qui tourne (`sha256:0123456789ab`). C'est le
  digest que le registre publie pour l'étiquette : la veille l'affiche donc
  comme la version sous laquelle il a été publié (elle garde les versions des
  20 derniers digests vus). Un digest jamais vu reste un digest.
- Un digest différent de celui publié est une mise à jour ; les versions sont
  comparées comme pour une veille de version.
- **Notes de version** ouvre les notes de la version GitHub correspondante
  (étiquette `1.2.0` ou `v1.2.0`), quand le dépôt est connu.
- L'entité n'installe rien : mettez à jour le conteneur avec Portainer ou
  votre outil habituel.

## Entités

| Veille | Entité | État | Attributs |
|---|---|---|---|
| Version | `sensor` Dernière version | tag | nom de la version, lien, date de publication, préversion, version précédente, dépôt, consigne, à faire, changé le |
| Ticket / PR | `sensor` État | `open`, `closed_completed`, `closed_not_planned`, `merged` (affichés traduits) | titre, lien, raison, date de fermeture, commentaires, étiquettes, dépôt, numéro, consigne, corrigé par, corrigé dans, à faire, changé le |
| Image, avec l'entité de l'image installée | `update` Mise à jour de l'image | activée quand l'image installée n'est pas celle publiée | version installée et publiée, lien, image, dépôt ; notes de version |
| Version, avec une version installée | `update` Mise à jour | activée quand la dernière version est plus récente que la version installée | version installée et dernière version, lien de la version, dépôt |
| Ticket / PR | `sensor` Commentaires | nombre de commentaires | |
| Mot-clé | `binary_sensor` Mot-clé trouvé | activé quand le mot-clé est dans les versions du dernier changement | version, extrait (200 caractères), lien, trouvé dans, dernière version, mots-clés ou expression, consigne, à faire, changé le |
| Image | `sensor` Version publiée | version (sinon digest court) | image, digest, version précédente, digest précédent, créée le, révision, dépôt, lien, consigne, à faire, changé le |
| Toutes | `sensor` Dernière vérification (diagnostic) | date | |
| Veille GitHub | `sensor` Requêtes GitHub restantes (diagnostic) | requêtes restantes | limite, remise à zéro, jeton, requêtes envoyées, non modifiées |

**À faire** (`pending`) vaut `true` après un changement qui demande une action
(nouvelle version, ticket fermé ou fusionné, mot-clé trouvé, nouvelle image), jusqu'à ce qu'il
soit marqué comme vu avec le bouton **Vu** de la carte ou l'action
`github_watch.acknowledge`. Il est gardé après un redémarrage. **Changé le**
(`changed_at`) est la date de ce changement. Un ticket rouvert n'est plus « à
faire ».

## Notifications

Une notification n'est envoyée que sur un vrai changement : nouvelle version,
ticket fermé ou rouvert, mot-clé trouvé dans une nouvelle version. Rien n'est
envoyé à la première vérification d'une veille, après un redémarrage de Home
Assistant ou après une vérification en échec : le dernier état vu est gardé
dans le stockage de Home Assistant.

Les textes suivent la langue de Home Assistant (anglais ou français). Quand un
ticket est fermé comme résolu (🎉) ou qu'une pull request est fusionnée, la
consigne de la veille est ajoutée ; quand il est fermé comme non retenu (📌),
la notification invite à lire les derniers commentaires.

### Avec une action (script, Telegram…)

L'action reçoit les variables `title`, `message`, `url`, ainsi que `watch`,
`repository`, `instruction` et `event` :

```yaml
- action: telegram_bot.send_message
  data:
    title: "{{ title }}"
    message: "{{ message }}\n{{ url }}"
```

ou l'un de vos scripts :

```yaml
- action: script.send_notification
  data:
    title: "{{ title }}"
    message: "{{ message }}"
    url: "{{ url }}"
```

### Avec des entités notify

Le titre et le message sont envoyés avec `notify.send_message`, le lien à la
fin du message.

## Événements

| Événement | Quand | Données |
|---|---|---|
| `github_watch_new_release` | nouvelle(s) version(s) | `tag`, `name`, `url`, `published_at`, `prerelease`, `previous_tag`, `new_tags` |
| `github_watch_issue_closed` | ticket fermé ou PR fusionnée | `state`, `previous_state`, `title`, `url`, `number`, `is_pull`, `state_reason`, `closed_at` |
| `github_watch_issue_reopened` | ticket rouvert | comme ci-dessus |
| `github_watch_fix_released` | première version avec la correction d'un ticket résolu | `number`, `title`, `url`, `pull`, `pull_url`, `tag`, `release_url` |
| `github_watch_keyword_found` | mot-clé trouvé dans une ou plusieurs nouvelles versions | `tag`, `url`, `text`, `excerpt`, `matches` (tag, url, text, excerpt de chacune) |
| `github_watch_new_image` | nouvelle image sous l'étiquette | `image`, `version`, `previous_version`, `digest`, `previous_digest`, `source`, `created`, `url` |

Chaque événement a aussi `watch`, `watch_id`, `watch_type`, `repository` et
`instruction`. Exemple d'automatisation :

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

Vérifie des veilles tout de suite. Sans entité, toutes les veilles sont
vérifiées.

```yaml
action: github_watch.refresh
data:
  entity_id: sensor.octo_org_example_derniere_version
```

### `github_watch.acknowledge`

Marque le dernier changement des veilles comme vu, comme le bouton **Vu** de
la carte : elles ne sont plus « à faire ». Sans entité, toutes les veilles
sont marquées. N'importe quelle entité d'une veille la désigne.

```yaml
action: github_watch.acknowledge
data:
  entity_id: sensor.octo_org_example_derniere_version
```

### `github_watch.add_watch`

Ajoute une veille depuis un script ou une automatisation, avec les mêmes
vérifications que le formulaire de la page de l'intégration (le dépôt ou le
ticket doit exister). Elle renvoie `watch_id` et `title`.

| Champ | Types | Description |
|---|---|---|
| `type` | tous | `release`, `issue`, `keyword` ou `image`. |
| `image` | image | Image et étiquette, par exemple `ghcr.io/octo-org/example:stable`. |
| `repository` | version, mot-clé, image | `owner/repo` ou l'URL du dépôt (source facultative pour une image). |
| `issue` | ticket | `owner/repo#123` ou l'URL du ticket ou de la pull request. |
| `keywords` / `regex` | mot-clé | Mots-clés, ou une expression régulière. |
| `case_sensitive` | mot-clé | Par défaut `false`. |
| `include_prereleases` | version, mot-clé | Par défaut `false`. |
| `installed_version` / `installed_entity` | version | Version installée, ou son entité (voir plus haut). |
| `installed_entity` | image | Entité de l'image installée (voir plus haut). |
| `name`, `instruction`, `notify`, `interval` | tous | Comme dans le formulaire. |

```yaml
action: github_watch.add_watch
data:
  type: issue
  issue: https://github.com/octo-org/example/issues/7
  instruction: Repasser l'image en latest après la mise à jour
response_variable: veille
```

### `github_watch.get_release_notes`

Renvoie les notes d'une version, par exemple pour les résumer avec une tâche
d'IA ou les envoyer. Indiquez une veille (`entity_id`, une entité quelconque de
la veille) ou un `repository`, et éventuellement un `tag` (par défaut : la
dernière version). La réponse contient `repository`, `tag`, `name`, `url`,
`published_at`, `prerelease` et `body` (texte Markdown).

```yaml
action: github_watch.get_release_notes
data:
  repository: octo-org/example
  tag: v1.2.0
response_variable: notes
```

## Carte Lovelace

L'intégration charge elle-même sa carte : aucune ressource à ajouter. Après
l'installation ou une mise à jour, rechargez une fois la page du navigateur.

**Modifier le tableau de bord > Ajouter une carte > Veille GitHub.** Toutes
les options sont dans l'éditeur visuel. En YAML :

```yaml
type: custom:github-watch-card
title: Veille GitHub
only_pending: false
max_items: 10
filter:
  - release
  - issue
```

| Option | Description |
|---|---|
| `title` | Titre de la carte. Vide : pas de titre. Par défaut : *Veille GitHub*. |
| `entry` | ID de l'entrée Veille GitHub. Facultatif : il n'y a qu'une entrée. |
| `filter` | Types affichés : `release`, `issue`, `pull`, `keyword`, `image`. Par défaut : tous. |
| `only_pending` | Seulement les veilles avec un changement à faire. Par défaut : `false`. |
| `max_items` | Nombre maximum de veilles affichées. Par défaut : toutes. |

Chaque ligne montre le type de la veille, son nom (qui ouvre l'entité), le
dépôt, l'état sous forme de badge, la date du dernier changement et un lien
vers GitHub. Les lignes sont triées par dernier changement, le plus récent en
haut.

| Badge | Quand |
|---|---|
| Nouvelle version (bleu) | une version est sortie et n'a pas encore été vue |
| Version (gris) | la dernière version, déjà vue |
| Ouvert (vert) | le ticket ou la pull request est ouvert |
| Résolu (violet) / Fusionnée (violet) | fermé comme résolu, ou fusionnée |
| Non retenu (gris) | fermé comme non retenu, ou pull request fermée sans fusion |
| Mot-clé trouvé (orange) / Absent (gris) | mot-clé dans les dernières versions vérifiées |
| Indisponible (gris) | la veille n'a pas pu être vérifiée |

Tant qu'un changement est **à faire** (nouvelle version, ticket résolu ou
fermé, mot-clé trouvé), la consigne de la veille est affichée dessous, avec un
bouton **Vu**. **Vu** marque le changement comme vu (comme l'action
`github_watch.acknowledge`) : la ligne reste, sans la consigne. L'extrait d'un
mot-clé trouvé est affiché avec le mot-clé surligné.

La carte suit le thème (clair ou sombre) et la langue (anglais ou français) de
votre profil, et s'adapte à un écran de téléphone.

## Limite de GitHub et jeton

Sans jeton, GitHub autorise **60 requêtes par heure** pour votre adresse IP,
pour toutes les veilles ensemble (et pour tout ce qui, sur votre réseau,
utilise l'API GitHub sans jeton). Chaque vérification d'une veille coûte une
requête. Veille GitHub utilise les requêtes conditionnelles (`ETag`) : une
réponse inchangée (`304`) ne compte pas. Quand il ne reste que quelques
requêtes, les vérifications attendent la remise à zéro et le dernier état est
gardé. Une réparation vous prévient quand vos veilles prévoient plus de
requêtes que GitHub n'en autorise sans jeton.

Pour créer un jeton : GitHub > **Settings > Developer settings > Personal
access tokens > Fine-grained tokens > Generate new token**, avec **Public
repositories (read-only)** et aucune autre permission. Collez-le dans la
configuration (**Reconfigurer** sur la page de l'intégration).

## Dépannage

- **Une veille est indisponible.** Consultez le journal de Home Assistant. Une
  réparation apparaît quand le dépôt ou le ticket est introuvable (supprimé,
  renommé ou devenu privé).
- **« GitHub a refusé le jeton ».** Le jeton a expiré ou a été révoqué : Home
  Assistant en demande un nouveau (ou aucun).
- **Pas de notification.** Vérifiez que les notifications sont actives
  (Configurer), que la veille a **Notifier** activé, et les diagnostics (⋮ >
  Télécharger les diagnostics) : `notifier.last_error` contient la dernière
  erreur de l'action.
- **Journal de débogage :**

  ```yaml
  logger:
    logs:
      custom_components.github_watch: debug
  ```

## FAQ

**Quelle différence avec l'intégration GitHub officielle ?** L'intégration
officielle suit des dépôts entiers de votre compte (dernière version, nombre
de tickets, dernier commit). Veille GitHub suit un ticket ou une pull request
précis, cherche des mots-clés dans les notes de version, et a une consigne et
une notification par veille. Les deux s'utilisent ensemble.

**Les dépôts privés sont-ils pris en charge ?** Pas encore : Veille GitHub est
faite pour les dépôts publics et les images publiques.

**Met-elle à jour mes conteneurs ?** Non. Une veille d'image vous dit qu'une
nouvelle image est publiée, et sa version. Pour mettre à jour un conteneur,
utilisez un outil qui voit votre hôte, comme Portainer ; donnez son entité de
mise à jour à la veille pour voir la version installée (voir « Image
installée »).

**L'intégration écrit-elle sur GitHub ?** Non, elle ne fait que lire.

## Suppression

1. **Paramètres > Appareils et services > GitHub Watch > ⋮ > Supprimer.**
2. Désinstallez-la dans HACS (ou supprimez `custom_components/github_watch`),
   puis redémarrez Home Assistant.

L'état gardé des veilles est supprimé avec l'entrée.
