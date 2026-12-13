"""Télécharge les textures et la végétation de Poly Haven (licence CC0) dans assets/.
Usage : python assets.py
"""
import json
import os
import pathlib
import re
import shutil
import subprocess

import donnees

DOSSIER = pathlib.Path(__file__).parent / "assets"


def trouver_blender():
    """Variable MAROUTE_BLENDER, sinon la version la plus récente installée."""
    if os.environ.get("MAROUTE_BLENDER"):
        return os.environ["MAROUTE_BLENDER"]
    base = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
    versions = sorted(base.glob("Blender */blender.exe"),
                      key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)])
    trouve = str(versions[-1]) if versions else shutil.which("blender")
    if not trouve:
        raise SystemExit("Blender est introuvable : installe-le depuis https://www.blender.org/download/")
    return trouve

TEXTURES = {"asphalte": "asphalt_02", "herbe": "sparse_grass", "sous_bois": "forest_leaves_02",
            "tuiles": "clay_roof_tiles_02", "enduit": "white_rough_plaster",
            "pierre": "rustic_stone_wall_02"}
PLANTES = {"arbre": ["island_tree_01", "island_tree_02", "tree_small_02", "fir_sapling_medium"],
           "buisson": ["searsia_lucida"],
           "touffe": ["grass_medium_01", "grass_medium_02"]}


def infos(nom):
    return json.loads(donnees.fetch(f"https://api.polyhaven.com/files/{nom}"))


def telecharger(url, fichier):
    if not fichier.exists():
        fichier.parent.mkdir(parents=True, exist_ok=True)
        donnees.ecrire(fichier, donnees.fetch(url))


if __name__ == "__main__":
    for nom, ident in TEXTURES.items():
        f = infos(ident)
        cle = next(k for k in ("Diffuse", "diff", "col_1") if k in f)
        telecharger(f[cle]["1k"]["jpg"]["url"], DOSSIER / f"{nom}.jpg")
        print("texture", nom)
    for genre, idents in PLANTES.items():
        for ident in idents:
            g = infos(ident)["gltf"]["1k"]["gltf"]
            dossier = DOSSIER / "modeles" / ident
            telecharger(g["url"], dossier / f"{ident}.gltf")
            for rel, inc in g.get("include", {}).items():
                assert ".." not in rel and not pathlib.PurePath(rel).is_absolute(), rel
                telecharger(inc["url"], dossier / rel)
            sortie = DOSSIER / f"{genre}_{ident}.png"
            if not sortie.exists():
                subprocess.run([trouver_blender(), "-b", "--factory-startup", "-P", str(DOSSIER.parent / "rendu_plante.py"),
                                "--", str(dossier / f"{ident}.gltf"), str(sortie)], check=True, capture_output=True)
            print(genre, ident, "ok" if sortie.exists() else "ÉCHEC")
