# TFT Coach

Application Windows pour Teamfight Tactics, en trois onglets :

- **Compos méta** : les meilleures compos du patch, calculées à partir des parties classées
  Challenger et Grandmaster. Pour chaque compo : placement moyen, % de top 4, % de victoire,
  carry et ses objets, champions clés, synergies, niveau final moyen et meilleurs augments.
  Le bouton **Ouvrir l'overlay en jeu** ouvre une petite fenêtre toujours au premier plan.
- **Coach après-partie** : analyse tes dernières parties classées et te dit ce qui aurait pu
  être mieux (compo, objets, étoiles du carry, champions manquants, niveau, or, augments).
  Le bouton 🔊 lit le résumé à voix haute.
- **Paramètres** : clé API Riot, serveur, mise à jour des stats.

L'application **ne lit pas le jeu**. L'overlay affiche seulement des stats calculées avant
la partie, ce qui correspond à ce que la politique TFT de Riot autorise. Les règles de Riot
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

## Développement

Python 3.11 ou plus récent, sans dépendance pour faire tourner l'application.

```
python main.py                 # lancer l'application
python -m unittest -v          # tests
pip install -r requirements-dev.txt
python -m PyInstaller --onefile --windowed --name TFTCoach main.py   # construire l'exe
```

À chaque push, GitHub Actions lance les tests et construit `TFTCoach.exe`
(téléchargeable dans l'onglet Actions). Pour publier une version :

```
git tag v0.1.0
git push origin v0.1.0
```

L'exécutable est alors attaché automatiquement à une nouvelle release.

## Comment les compos sont regroupées

Chaque plateau final est classé par sa synergie principale (le palier actif le plus élevé)
et son carry (le champion qui porte le plus d'objets). Une compo n'apparaît qu'à partir de
8 parties.
