# TFT Coach

<img src="tftcoach/resources/logo.png" width="72" align="right" alt="">

Application Windows pour Teamfight Tactics :

- **Compos méta** : les meilleures compos du patch, calculées à partir des parties classées
  des meilleurs joueurs du serveur (Challenger, Grand Maître, Maître, puis Diamant… si besoin,
  par exemple en début de set). Pour chaque compo : rang S/A/B/C, placement moyen, % de top 4,
  % de victoire, carry et ses objets, champions clés, synergies, niveau final moyen, et la
  **tendance** depuis la mise à jour précédente (▲ progresse, ▼ baisse, ● nouvelle).
- **Objets** : le tableau de toutes les recettes (composant + composant = objet).
- **Overlay en jeu** : une petite fenêtre au-dessus du jeu avec les compos et les recettes.
  Elle s'ouvre toute seule au début d'une partie de TFT et se ferme à la fin ;
  **Ctrl+Maj+T** l'affiche ou la cache.
- **Coach après-partie** : analyse tes dernières parties classées et te dit ce qui aurait pu
  être mieux (compo, objets, étoiles du carry, champions manquants, niveau, or). Avec un
  graphique de ta progression et tes résultats par compo. **À la fin de chaque partie**,
  l'application analyse la partie toute seule et te lit le résumé à voix haute.
- **Paramètres** : clé API Riot, serveur, mise à jour des stats, options en jeu.

Les champions, objets et synergies s'affichent avec leurs icônes et leurs noms en français.

| Compos méta | Recettes d'objets |
|---|---|
| ![Compos méta](docs/apercu-compos.png) | ![Objets](docs/apercu-objets.png) |

L'application **ne lit pas le jeu**. L'overlay affiche seulement des infos connues avant la
partie (stats, recettes), ce qui correspond à ce que la politique TFT de Riot autorise. Pour
savoir qu'une partie est en cours, elle regarde seulement si la fenêtre du jeu est ouverte,
et demande le mode de jeu à l'API locale officielle de Riot. L'analyse vocale se fait
**après** la partie. Les règles de Riot
changent : vérifie la [politique développeur TFT](https://developer.riotgames.com/docs/tft)
avant de distribuer l'application.

## Installer

1. Télécharge `TFTCoach.exe` dans la dernière [release](../../releases/latest).
2. Lance-le. Windows peut afficher « Windows a protégé votre ordinateur » parce que
   l'exécutable n'est pas signé : clique sur **Informations complémentaires** puis
   **Exécuter quand même**.

## Premier lancement

1. Crée un compte sur [developer.riotgames.com](https://developer.riotgames.com) et copie ta
   **Development API Key**. Elle expire toutes les 24 h : il faut la recoller avant chaque
   mise à jour des stats.
2. Dans **Paramètres**, colle la clé, choisis ton serveur et clique sur
   **Mettre à jour les stats** (environ 10 minutes pour 400 parties).
3. Dans **Coach après-partie**, entre ton Riot ID (par exemple `Pseudo#EUW`) et clique sur
   **Analyser**.
4. En jeu, mets TFT en mode **Fenêtré sans bordure** pour que l'overlay reste visible.

Les réglages et les données sont dans `%APPDATA%\TFTCoach`.

## Mises à jour

Pas besoin de réinstaller : au démarrage, TFT Coach vérifie s'il existe une nouvelle version
sur GitHub. Si oui, un bandeau propose **Mettre à jour** : l'application télécharge la
nouvelle version, se remplace et redémarre toute seule. Tes réglages et tes stats sont gardés.
La vérification peut être désactivée dans **Paramètres → À propos**.

## Développement

Python 3.11 ou plus récent.

```
pip install -r requirements-dev.txt   # Pillow (icônes) et PyInstaller
python main.py                        # lancer l'application
python -m unittest -v                 # tests
python tools/make_logo.py             # régénérer le logo et l'icône
```

Construire l'exécutable (même commande que GitHub Actions) :

```
python -m PyInstaller --onefile --windowed --name TFTCoach --icon tftcoach/resources/tftcoach.ico --add-data "tftcoach/resources;tftcoach/resources" main.py
```

À chaque push, GitHub Actions lance les tests et construit `TFTCoach.exe`
(téléchargeable dans l'onglet Actions). Pour publier une version :

```
git tag v0.2.0
git push origin v0.2.0
```

L'exécutable est alors attaché automatiquement à une nouvelle release.

## Limites connues

- **Augments** : l'API Riot ne renvoie plus les augments dans les parties récentes.
  Les sections d'augments n'apparaissent donc que si Riot fournit cette donnée.
- **Noms et icônes** : ils viennent de Data Dragon, la source officielle de Riot, et de
  [CommunityDragon](https://communitydragon.org) pour les anciens sets.

## Comment les compos sont regroupées

Chaque plateau final est classé par sa synergie principale (le palier actif le plus élevé,
hors synergies uniques à un champion) et son carry (le champion qui porte le plus d'objets).
Une compo n'apparaît qu'à partir de 6 parties.

Le classement (et le rang S/A/B/C) utilise un placement moyen « prudent » : avec peu de
parties, il est ramené vers 4,5. Une compo vue 6 fois avec de la chance ne passe donc pas
devant une compo solide vue 80 fois. Le placement affiché reste la vraie moyenne.

## Mentions légales

TFT Coach n'est pas approuvé par Riot Games et ne reflète pas les opinions de Riot Games ni de
quiconque officiellement impliqué dans la production ou la gestion des propriétés de Riot Games.
Riot Games et toutes les propriétés associées sont des marques commerciales ou déposées de
Riot Games, Inc.
