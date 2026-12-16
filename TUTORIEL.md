# Tutoriel MaRoute

De zéro jusqu'à ta première spéciale dans Assetto Corsa. Aucune connaissance en programmation n'est nécessaire.

- [1. Installer les logiciels](#1-installer-les-logiciels)
- [2. Installer MaRoute](#2-installer-maroute)
- [3. Créer ta première spéciale](#3-créer-ta-première-spéciale)
- [4. Rouler dans Assetto Corsa](#4-rouler-dans-assetto-corsa)
- [5. Importer une spéciale de rallye (GPX ou KML)](#5-importer-une-spéciale-de-rallye-gpx-ou-kml)
- [6. Modifier une spéciale](#6-modifier-une-spéciale)
- [7. Mettre MaRoute à jour](#7-mettre-maroute-à-jour)
- [8. En cas de problème](#8-en-cas-de-problème)

## 1. Installer les logiciels

Il faut un PC sous Windows 10 ou 11, et ces trois logiciels :

1. **Assetto Corsa**, version Steam. Lance-le au moins une fois.
2. **Python 3.12 ou plus** : [python.org/downloads](https://www.python.org/downloads/).
   Sur le premier écran de l'installation, **coche « Add python.exe to PATH »**. Sans cette case, MaRoute ne démarre pas.
3. **Blender** : [blender.org/download](https://www.blender.org/download/). Installe-le à l'emplacement proposé. Tu n'auras pas à l'ouvrir : MaRoute s'en sert une fois pour préparer les arbres.

Prévois une connexion internet et de la place sur le disque : environ 1,5 Go au départ, puis davantage à mesure que tu crées des pistes.

## 2. Installer MaRoute

1. Sur [la page du projet](https://github.com/avatarlive/MaRoute), clique sur le bouton vert **Code**, puis **Download ZIP**.
2. Fais un clic droit sur le fichier téléchargé, puis **Extraire tout**. Choisis un dossier simple, par exemple `Documents`. N'ouvre pas MaRoute depuis l'intérieur du ZIP.
3. Dans le dossier extrait, double-clique sur **`MaRoute.bat`**.
   Si Windows affiche « Windows a protégé votre ordinateur », c'est parce que le fichier vient d'internet. Tu peux lire son contenu avec le Bloc-notes, puis cliquer sur **Informations complémentaires** et **Exécuter quand même**.
4. La première fois, une fenêtre noire installe ce qu'il faut et télécharge environ 400 Mo. Compte une dizaine de minutes.
5. La page MaRoute s'ouvre toute seule dans ton navigateur.

**Laisse la fenêtre noire ouverte** tant que tu utilises MaRoute. La fermer, c'est quitter. Les fois suivantes, l'ouverture est immédiate.

## 3. Créer ta première spéciale

Commence par une route courte, de 1 à 3 km : la génération est rapide et tu vérifies que tout marche.

1. Dans **Chercher un lieu**, tape un village ou un col, clique **OK**, puis choisis le résultat.
2. Zoome sur la carte, puis clique à l'endroit du **départ** (repère **D**).
3. Clique à l'endroit de l'**arrivée** (repère **A**). La route se dessine en orange, avec sa longueur.
4. Si la route dessinée n'est pas la bonne :
   - déplace un repère en le faisant glisser ;
   - ajoute des clics pour forcer le passage, dans l'ordre du parcours (chaque clic prolonge la route) ;
   - clique sur un repère pour le retirer ;
   - **Effacer** pour tout recommencer.
5. Donne un **nom** à la piste.
6. Règle la **largeur de la route** (5 m convient à la plupart des petites routes) et coche les **lignes blanches** si tu en veux.
7. Clique sur **Générer la piste** et attends le message « Piste installée ».

La route doit mesurer entre 100 m et **30 km**.

| Longueur | À quoi s'attendre |
|---|---|
| 1 à 3 km | quelques minutes |
| 10 à 30 km | de 10 minutes à plus d'une demi-heure, piste de plusieurs centaines de Mo |

Pour une longue spéciale, ferme les gros programmes et ne laisse pas le PC se mettre en veille.

## 4. Rouler dans Assetto Corsa

1. Ouvre Assetto Corsa (ou Content Manager).
2. Choisis une voiture, puis ta piste, rangée sous le nom que tu lui as donné.
3. Lance une séance **Practice** ou **Hotlap**.
4. Tu pars derrière l'arche verte **DÉPART**. La spéciale se termine sous l'arche rouge **ARRIVÉE**. Après l'arrivée, il reste quelques dizaines de mètres pour freiner.

Sur la mini-carte, le point **vert** est le départ et le point **rouge** l'arrivée.

## 5. Importer une spéciale de rallye (GPX ou KML)

1. Procure-toi le tracé au format `.gpx` ou `.kml` (site de l'organisateur, application de cartographie…). Un fichier `.kmz` doit d'abord être décompressé.
2. Glisse le fichier sur la page de MaRoute, ou utilise **Importer un GPX / KML**.
3. S'il contient plusieurs tracés, choisis celui que tu veux dans la liste.
4. Vérifie sur la carte, puis **Générer la piste**.

Sans fichier, tu peux refaire la spéciale à la main en plaçant plusieurs clics le long du parcours.

## 6. Modifier une spéciale

Onglet **Mes pistes**, puis **Modifier**. La carte passe en photo aérienne.

1. Dans **Ajouter**, choisis un élément :
   - **Muret** : clique le début puis la fin ; choisis le côté, la hauteur et la matière avant.
   - **Ralentisseur** : un clic à l'endroit voulu.
   - **Chicane (bottes de paille)** : un clic ; choisis le côté et le nombre de portes.
   - **Portion en terre** : le début puis la fin.
   - **Zone sans arbres** : le début puis la fin.
2. La croix **✕** retire un élément.
3. Tu peux aussi changer la largeur et les lignes blanches.
4. Clique sur **Appliquer et régénérer**.

**Ferme Assetto Corsa avant de régénérer** une piste, sinon le remplacement peut échouer.

Pour enlever une spéciale, onglet **Mes pistes**, puis **Supprimer** : elle est retirée de MaRoute et du jeu.

## 7. Mettre MaRoute à jour

1. Ferme la fenêtre noire.
2. Télécharge le nouveau ZIP et extrais-le **par-dessus** ton ancien dossier, en acceptant de remplacer les fichiers. Tes pistes (dossiers `details` et `sorties`) sont conservées.
3. Relance `MaRoute.bat`.

Une piste déjà créée ne change pas toute seule : ouvre-la dans **Modifier**, puis **Appliquer et régénérer**.

## 8. En cas de problème

| Ce qui se passe | Que faire |
|---|---|
| La fenêtre noire affiche « Installation impossible » | Vérifie que Python est installé avec la case « Add python.exe to PATH », et que Blender est installé. Relance `MaRoute.bat`. |
| « Assetto Corsa introuvable » | Définis la variable d'environnement `MAROUTE_AC` avec le dossier du jeu (celui qui contient `acs.exe`). |
| « Blender est introuvable » | Définis la variable `MAROUTE_BLENDER` avec le chemin complet de `blender.exe`. |
| « Le relief laser (LiDAR HD) de l'IGN ne couvre pas encore cette zone » | L'IGN n'a pas encore publié ce secteur. Essaie une autre route. |
| « L'IGN ne répond pas » | Réessaie plus tard. |
| « Ferme Assetto Corsa puis recommence » | Quitte complètement le jeu, puis relance la génération. |
| La page ne répond plus | Vérifie que la fenêtre noire est ouverte, puis actualise la page. |
| Le jeu rame sur une longue spéciale | Choisis un tronçon plus court, ou baisse les réglages graphiques du jeu. |

Une question ? Passe sur le [Discord](https://discord.gg/GY7eynCWUS). Autre souci ? Ouvre une [*Issue*](https://github.com/avatarlive/MaRoute/issues) avec le message affiché dans la fenêtre noire. Retire avant ce que tu ne veux pas rendre public, comme ton nom d'utilisateur dans les chemins de fichiers ou des adresses.

---

MaRoute reproduit de vraies routes ouvertes à la circulation : elles sont à rouler vite dans le simulateur uniquement.
