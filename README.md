# MaRoute

**Transforme une vraie route de France en spéciale pour Assetto Corsa.** Gratuit, sans compte, sans limite de crédits : tout se fabrique sur ton PC à partir de données ouvertes.

Tu cliques un départ et une arrivée sur une carte, et la piste est installée dans le jeu.

**📖 Première fois ? Suis le [tutoriel pas à pas](TUTORIEL.md).**

**💬 Une question, une piste à montrer ? Rejoins le [Discord](https://discord.gg/GY7eynCWUS).**

## Ce que ça fait

- **Vrai relief** mesuré au laser (IGN LiDAR HD), pentes et dévers compris.
- **Photo aérienne** au loin, asphalte, herbe et sous-bois texturés de près.
- **Arbres, broussailles et maisons** placés d'après les hauteurs mesurées et les bâtiments de l'IGN.
- **Départ et arrivée bien visibles** : ligne en damier, arche et repères sur la mini-carte.
- **Chronométrage point à point**, caméras de replay, carte du circuit.
- **Import GPX et KML**.
- **Éditeur** : murets, ralentisseurs, chicanes, portions en terre, zones sans arbres, largeur, lignes blanches.

## Il te faut

| | |
|---|---|
| Windows 10 ou 11 | |
| [Assetto Corsa](https://store.steampowered.com/app/244210/) | version Steam |
| [Python 3.12 ou plus](https://www.python.org/downloads/) | coche « Add Python to PATH » à l'installation |
| [Blender](https://www.blender.org/download/) | sert une seule fois, à préparer les arbres |
| Internet et de la place | environ 1,5 Go, plus le cache des cartes qui grossit avec l'usage |

## Installation

1. Sur GitHub, bouton vert **Code → Download ZIP**, puis décompresse le dossier où tu veux.
2. Double-clique sur **`MaRoute.bat`**.

La première fois, il installe les bibliothèques et télécharge les textures et les modèles d'arbres (environ 400 Mo) : compte une dizaine de minutes. Ensuite, la page s'ouvre dans ton navigateur. Laisse la fenêtre noire ouverte tant que tu t'en sers.

## Créer une piste

### Avec deux clics

1. Clique le **départ** puis l'**arrivée** sur la carte. Un clic de plus prolonge la route.
2. Les points se déplacent à la souris ; clique dessus pour les retirer.
3. Donne un nom, règle la largeur, puis **Générer la piste**.

### Avec un fichier GPX ou KML

Glisse le fichier sur la page. S'il contient plusieurs tracés, tu choisis dans la liste.

### Dans le jeu

La piste apparaît sous son nom dans Assetto Corsa (ou Content Manager). Lance-la en **Hotlap** ou **Practice**. Ferme le jeu avant de régénérer une piste existante.

## En ligne de commande

```powershell
.venv\Scripts\python maroute.py "Nom de la piste" "lat,lon" "lat,lon"
.venv\Scripts\python maroute.py "Nom de la piste"      # régénère
```

Si le jeu ou Blender ne sont pas trouvés, indique leur emplacement avec les variables d'environnement `MAROUTE_AC` (dossier d'Assetto Corsa) et `MAROUTE_BLENDER` (chemin de `blender.exe`).

## Comment ça marche

1. **Itinéraire** : OSRM sur les données OpenStreetMap.
2. **Relief** : modèles numériques de terrain et de surface LiDAR HD de l'IGN. Leur différence donne la hauteur de la végétation et des toits.
3. **Route** : lissée, posée sur le terrain ; les ponts, effacés par le relief laser, sont comblés.
4. **Décor** : maisons, arbres, broussailles, herbe, tunnels et ponts, arbres en volume le long de la route, fossés côté talus, chaussée déformée (bosses, creux, trous) ; puis des détails semés automatiquement le long de la route : marquage au sol, glissières aux bords de ravin, poteaux et fils, rochers, murets et clôtures de lacets, panneaux de virage, traces de pneus dans les épingles, public, fleurs.
5. **Fichiers du jeu** : le modèle 3D (KN5), la ligne idéale et les caméras sont écrits directement par le programme, sans ksEditor.

| Fichier | Rôle |
|---|---|
| `serveur.py`, `web/` | interface |
| `maroute.py` | génération d'une piste |
| `donnees.py` | téléchargements (IGN, OSRM) |
| `decor.py`, `ambiance.py`, `ouvrages.py`, `textures.py` | maisons, végétation, bord de route, tunnels, textures |
| `kn5.py`, `replay.py` | formats d'Assetto Corsa |
| `assets.py`, `rendu_plante.py` | préparation des textures et des arbres |
| `apercu_blender.py` | rendu de contrôle d'une piste |

Tes pistes et réglages sont rangés dans `details/` et `sorties/`, sur ton PC uniquement.

## Limites

- **France métropolitaine**, là où le LiDAR HD de l'IGN est disponible.
- Les maisons, tunnels et ponts viennent de la BD TOPO de l'IGN : s'il en manque un dans la BD TOPO, il manquera dans la piste.
- **30 km** au maximum. Au-delà de quelques kilomètres, la génération prend 10 à 30 minutes ou plus et la piste peut dépasser 200 Mo (environ 600 Mo pour 30 km), au risque de ramer. Prévoir 8 Go de mémoire vive et fermer les autres gros programmes.
- Les maisons et les abords sont vraisemblables, pas identiques à la réalité : glissières, murets, poteaux, rochers, panneaux et public sont placés par règles, pas relevés sur la vraie route.
- Les bosses et les trous sont simulés (norme de rugosité ISO 8608) : le relevé laser ne les voit pas. Leur force se règle avec `"deformations"` dans la fiche de la piste, dans `details/` (1 = normal, 0 = route lisse).
- La brume, le ciel et la lumière viennent de ta météo CSP (Sol, Pure...), pas de la piste.
- Pas d'adversaires IA garantis, pas de notes de copilote, pas de BeamNG ni de Richard Burns Rally.
- Projet jeune, testé sur peu de routes et une seule configuration : les retours sont bienvenus dans les *Issues*.

## Données et crédits

- Relief, photos aériennes, routes, géocodage : [IGN / Géoplateforme](https://geoservices.ign.fr/), Licence Ouverte.
- Itinéraire : © les contributeurs d'[OpenStreetMap](https://www.openstreetmap.org/copyright), ODbL.
- Itinéraires : serveur de démonstration d'[OSRM](https://project-osrm.org/), à utiliser avec modération.
- Textures et modèles : [Poly Haven](https://polyhaven.com/), CC0.
- Carte interactive : [Leaflet](https://leafletjs.com/), licence BSD (`web/LICENSE-leaflet.txt`).

Les pistes contiennent des données IGN et OpenStreetMap : si tu en partages une, garde les crédits.

Les routes reproduites sont de vraies routes ouvertes à la circulation : ce projet est fait pour le simulateur, pas pour aller les rouler vite.

Projet indépendant, sans lien avec Kunos Simulazioni, l'IGN ou les organisateurs de rallyes.

## Licence

[MIT](LICENSE).
