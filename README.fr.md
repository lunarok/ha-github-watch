<p align="center"><img src="custom_components/github_watch/brand/logo@2x.png" alt="GitHub Watch" width="480"></p>

# Veille GitHub pour Home Assistant

[English](README.md) · [Documentation](docs/fr/README.md) · [Journal des versions](CHANGELOG.md)

Veille GitHub (GitHub Watch) est une intégration personnalisée de Home Assistant
qui surveille GitHub pour vous et vous dit quoi faire quand quelque chose change :

- **la dernière version d'un dépôt** (avec ou sans préversions) ;
- **un ticket ou une pull request précis** : ouvert, fermé comme résolu, fermé
  comme non retenu, fusionnée ;
- **des mots-clés ou une expression régulière dans les notes de version**,
  cherchés dans toutes les versions publiées depuis la dernière vérification.

Chaque veille a sa propre **consigne** (par exemple *« repasser l'image en
latest après la mise à jour »*), ajoutée à la notification et aux événements.
Une notification n'est envoyée que sur un vrai changement, jamais après un
redémarrage.

Elle complète l'intégration GitHub officielle de Home Assistant, qui suit des
dépôts entiers de votre compte.

## Fonctions

- Configuration dans l'interface : une entrée, puis une veille par chose suivie.
- Sans compte : fonctionne avec l'API GitHub sans jeton (60 requêtes par heure),
  avec des requêtes conditionnelles qui ne comptent pas quand rien n'a changé.
  Un jeton facultatif en lecture seule porte la limite à 5 000.
- Capteurs, capteurs binaires et un appareil par veille ; événements pour les
  automatisations.
- Une carte Lovelace, chargée par l'intégration : une ligne par veille, un état
  en couleur, la consigne tant qu'un changement est à faire, et un bouton
  **Vu**.
- Pour un ticket résolu, la première version qui contient sa correction.
- Une entité `update` pour les versions de ce que vous utilisez, et des actions
  pour ajouter une veille ou lire des notes de version depuis un script.
- Notification par l'action de votre choix (script, Telegram…) avec les
  variables `title`, `message` et `url`, ou par des entités `notify`.
- Images de conteneurs (Docker Hub, GHCR, tout registre public) par étiquette :
  une nouvelle image et sa version, sans utiliser la limite de GitHub.
- Anglais et français.

## Installation

Avec HACS : ajoutez `https://github.com/lunarok/ha-github-watch` comme dépôt
personnalisé de type **Intégration**, installez **GitHub Watch**, redémarrez
Home Assistant, puis **Paramètres > Appareils et services > Ajouter une
intégration > GitHub Watch**. La [documentation](docs/fr/README.md) détaille
toutes les options, les entités, les événements et des exemples.

## Feuille de route

- Ensuite : version installée d'une image lue depuis une entité (par exemple
  Portainer), avec son entité `update` et les notes de la version
  correspondante.
- Plus tard : discussions GitHub.

Veille GitHub n'est pas affiliée à GitHub. GitHub est une marque de GitHub, Inc.

## Licence

GPL-3.0, voir [LICENSE](LICENSE).
