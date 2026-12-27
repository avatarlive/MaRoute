"""MaRoute : transforme une vraie route de France en spéciale pour Assetto Corsa.

Interface : double-clic sur MaRoute.bat
Ligne de commande : python maroute.py "Nom" "lat,lon" "lat,lon" [...]
                    python maroute.py "Nom"            (régénère une piste existante)
"""
import json
import math
import os
import pathlib
import re
import shutil
import sys
import unicodedata

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation, gaussian_filter1d, grey_closing
from scipy.spatial import Delaunay, cKDTree

import ambiance
import collision
import decor
import donnees
import kn5
import ouvrages
import replay
import revetement
import textures as tex
from geometrie import normales_sommets, quadrillage, vers_le_haut

ICI = pathlib.Path(__file__).parent
def trouver_assetto():
    """Dossier d'Assetto Corsa : variable MAROUTE_AC, sinon les bibliothèques Steam."""
    if os.environ.get("MAROUTE_AC"):
        return pathlib.Path(os.environ["MAROUTE_AC"])
    steam = pathlib.Path(r"C:\Program Files (x86)\Steam")
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as cle:
            steam = pathlib.Path(winreg.QueryValueEx(cle, "SteamPath")[0])
    except (ImportError, OSError):
        pass
    bibliotheques = [steam]
    liste = steam / "steamapps" / "libraryfolders.vdf"
    if liste.exists():
        texte = liste.read_text(encoding="utf-8", errors="replace")
        bibliotheques += [pathlib.Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', texte)]
    for b in bibliotheques:
        if (b / "steamapps" / "common" / "assettocorsa" / "content").is_dir():
            return b / "steamapps" / "common" / "assettocorsa"
    return steam / "steamapps" / "common" / "assettocorsa"


AC = trouver_assetto()
MARGE = 160          # mètres de paysage autour de la route
ELAN, FREINAGE = 30, 60  # route ajoutée avant le départ et après l'arrivée
LONGUEUR_MAX = 30000
DEVERS = 0.03
PERIODE = 12  # longueur de la texture de chaussée, en mètres
FOSSE = 0.35  # profondeur du fossé, côté talus
# écarts au bord de la chaussée : début, fond, fond, fin du fossé
PROFIL_FOSSE = (0.25, 0.85, 1.25, 1.85)
BOMBE = 0.04  # le milieu de la chaussée est 4 cm au-dessus des bords


def identifiant(nom):
    simple = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return "maroute_" + (re.sub(r"[^a-z0-9]+", "_", simple).strip("_")[:40] or "piste")


def lire_fiche(ident):
    f = ICI / "details" / f"{ident}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def ecrire_fiche(ident, fiche):
    (ICI / "details").mkdir(exist_ok=True)
    (ICI / "details" / f"{ident}.json").write_text(json.dumps(fiche, ensure_ascii=False, indent=2), encoding="utf-8")


def resample(p, pas):
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], int(s[-1] / pas) + 1)
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], t


DECOR_DE_BORD = ("cloture", "parapet", "glissiere", "balise", "poteau", "panneau_virage", "public", "bordure",
                 "muret", "roche")


class Scene:
    def __init__(self):
        self.textures, self.materials, self.meshes, self.compte = {}, [], [], {}
        self.chaussee = None  # (arbre des points de l'axe dans le repère du jeu, demi-largeur)

    def materiau(self, nom, image, shader="ksPerPixel", tested=0, ambient=0.26, diffuse=0.5, emissif=0):
        self.textures[nom + ".png"] = image
        self.materials.append(dict(name=nom, shader=shader, tested=tested, texture=nom + ".png", props=dict(
            ksAmbient=ambient, ksDiffuse=diffuse, ksSpecular=0.02, ksSpecularEXP=10, ksEmissive=emissif,
            ksAlphaRef=0.5 if tested else 0)))
        return len(self.materials) - 1

    def maillage(self, prefixe, pos, uv, tri, mat, normales=None, visible=True):
        """Découpe en blocs de moins de 65 536 sommets."""
        pos, uv, tri = np.asarray(pos, float), np.asarray(uv, float), np.asarray(tri, int)
        # rien de posé au bord ne doit déborder sur la route, y compris sur le lacet voisin
        if self.chaussee and self.materials[mat]["name"].startswith(DECOR_DE_BORD):
            arbre, demi = self.chaussee
            dedans = arbre.query(pos[:, [0, 2]])[0] < demi - 0.05
            tri = tri[~dedans[tri].any(1)]
        if not len(tri):
            return
        n = normales_sommets(pos, tri) if normales is None else normales
        for debut in range(0, len(tri), 21000):
            bloc = tri[debut:debut + 21000]
            ids, local = np.unique(bloc, return_inverse=True)
            v = np.zeros(len(ids), kn5.VERTEX)
            v["p"], v["n"], v["uv"], v["t"] = pos[ids], n[ids], uv[ids], (1, 0, 0)
            i = self.compte[prefixe] = self.compte.get(prefixe, 0) + 1
            self.meshes.append((f"{prefixe}_{i}", v, local.reshape(-1), mat, visible))


def axe_brut(trace):
    """Points Lambert-93 de la route choisie, et noms des rues."""
    points = [tuple(p) for p in trace["points"]]
    if len(points) < 2:
        raise RuntimeError("Il faut au moins un départ et une arrivée.")
    latlon, rues = (points, []) if trace.get("exact") else donnees.route(points)
    E, N = donnees.lambert93(*np.array(latlon).T)
    p = np.c_[E, N]
    return p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 0.05]], rues


def generer(ident, dire=print):
    """Construit la piste décrite par details/<ident>.json et l'installe dans Assetto Corsa."""
    details = lire_fiche(ident)
    trace = details["trace"]
    nom = trace["nom"]
    largeur = float(details.get("largeur", 5.0))
    demi = largeur / 2
    if not (AC / "content" / "tracks").is_dir():
        raise RuntimeError(f"Assetto Corsa introuvable dans {AC}")

    dire("1/6 itinéraire")
    p, rues = axe_brut(trace)
    if np.linalg.norm(np.diff(p, axis=0), axis=1).sum() > LONGUEUR_MAX:
        raise RuntimeError(f"Route trop longue : {LONGUEUR_MAX / 1000:.0f} km au maximum.")

    def bout(a, b, d):  # prolongements droits pour l'élan et le freinage
        u = (a - b) / np.linalg.norm(a - b)
        return a + u * d

    loin = lambda ref, pts: next((q for q in pts if np.linalg.norm(q - ref) > 12), pts[-1])
    p = np.vstack([bout(p[0], loin(p[0], p), ELAN), p, bout(p[-1], loin(p[-1], p[::-1]), FREINAGE)])
    centre, _ = resample(p, 1.0)
    lisse = gaussian_filter1d(centre, 3.0, axis=0, mode="nearest")
    centre, s = resample(lisse, 1.0)
    longueur = s[-1] - ELAN - FREINAGE
    distance = s - ELAN  # mètres depuis la ligne de départ
    arbre_route = cKDTree(centre)

    dire("2/6 relief LiDAR HD (IGN)")
    box = np.r_[np.floor(centre.min(0) - MARGE), np.ceil(centre.max(0) + MARGE)]
    compacte = np.prod(box[2:] - box[:2]) < 2.5e6
    marge_paysage = 1e9 if compacte else MARGE
    mnt = donnees.Grille("MNT", box, None if compacte else centre, MARGE + 30)
    mns = donnees.Grille("MNS", box, None if compacte else centre, MARGE + 30)
    ox, on = np.round((box[:2] + box[2:]) / 2)
    alt0 = float(np.floor(mnt.mini))

    def monde(x, n, h):
        """x = est, y = altitude, z = sud."""
        return np.c_[x - ox, h - alt0, on - n]

    altitude = mnt(centre[:, 0], centre[:, 1])
    latc, lonc = donnees.lambert93_inverse(centre[:, 0], centre[:, 1])
    # la carte de l'IGN est demandée par tronçons de 3 km, pas sur un immense rectangle
    zones = [(*(c.min(0) - MARGE), *(c.max(0) + MARGE))
             for c in (centre[i:i + 3001] for i in range(0, len(centre) - 1, 3000))]
    alerte = ""
    try:
        liste = donnees.ouvrages(zones)
    except Exception as e:
        print("  tunnels et ponts :", e)
        liste, alerte = [], " ATTENTION : l'IGN ne répond pas, tunnels et ponts non repérés. Régénère plus tard."
    couvert, pont = ouvrages.reperer(centre, liste)
    altitude = ouvrages.raccorder(altitude, s, pont, 6)
    altitude = ouvrages.raccorder(altitude, s, couvert, 8)
    # ponts : le relief laser efface le tablier, la route plongerait dans le ravin
    vide = grey_closing(altitude, 41, mode="nearest") - altitude > 1.5
    if vide.any():
        vide = binary_dilation(vide, iterations=4)
        altitude = np.interp(s, s[~vide], altitude[~vide])
    altitude = ouvrages.lisser_impossible(altitude, s)
    profil = ouvrages.profil_route(altitude)
    # dévers : la chaussée penche vers l'intérieur des virages (3 % au plus), pas dans les tunnels
    cap = np.unwrap(np.arctan2(*np.gradient(centre, axis=0).T[::-1]))
    devers = gaussian_filter1d(np.clip(np.gradient(cap) / np.maximum(np.gradient(s), 1e-6) * 45, -DEVERS, DEVERS), 6.0)
    devers[couvert] = 0
    bosses = details.get("ralentisseurs", [])
    for r in bosses:
        x = np.clip((distance - r) / 2.0, -1, 1)
        profil = profil + 0.07 * np.cos(x * math.pi / 2) ** 2

    normale = np.gradient(centre, axis=0)
    normale /= np.linalg.norm(normale, axis=1, keepdims=True)
    normale = np.c_[normale[:, 1], -normale[:, 0]]  # vers la droite
    # un fossé là où le terrain ne descend pas (côté talus ou champ) ; jamais côté ravin, sur un pont ou en tunnel
    fosses = {}
    for cote in (-1, 1):
        dehors = centre + normale * cote * (demi + 3)
        au_loin = centre + normale * cote * (demi + 5)
        libre = ((mnt(dehors[:, 0], dehors[:, 1]) > profil - 0.5) & (mnt(au_loin[:, 0], au_loin[:, 1]) > profil - 2)
                 & ~couvert & ~pont)
        fosses[cote] = np.clip(gaussian_filter1d(libre.astype(float), 4.0), 0, 1)

    def sol(q):
        """Altitude du terrain, raccordée à la route sur quelques mètres."""
        d, i = arbre_route.query(q)
        fos = np.where(((q - centre[i]) * droite[i]).sum(1) > 0, fosses[1][i], fosses[-1][i])
        t = np.clip((d - demi - 0.6 - 1.25 * fos) / 4.0, 0, 1)
        t = t * t * (3 - 2 * t)
        naturel = mnt(q[:, 0], q[:, 1])
        lateral = np.clip(((q - centre[i]) * droite[i]).sum(1), -demi, demi)
        route = profil[i] + devers[i] * lateral
        h = (1 - t) * (route - 0.03 * np.clip((d - demi) / 0.6, 0, 1)) + t * naturel
        h = h - FOSSE * fos * np.interp(d - demi, PROFIL_FOSSE, (0, 1, 1, 0), left=0, right=0)
        # au-dessus d'un tunnel la montagne reste en place, assez haute pour ne pas traverser la voûte
        dessus = np.where(d < demi + 1.5, np.maximum(naturel, profil[i] + ouvrages.VOUTE), naturel)
        return np.where(couvert[i], dessus, h)

    dire("3/6 route et terrain")
    scene = Scene()
    solides = collision.Solides()
    scene.chaussee = (cKDTree(monde(centre[:, 0], centre[:, 1], profil)[:, [0, 2]]), demi)
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    # profil en travers : bombé (l'eau s'écoule vers les bords), plus le dévers dans les virages
    largeurs = (-1, -0.5, 0, 0.5, 1)
    bords = [centre + droite * demi * t for t in largeurs]
    etat = revetement.Revetement(s[-1], float(details.get("deformations", 1.0)))
    # la chaussée a un point tous les 50 cm, pour que les bosses courtes existent
    m = len(centre)
    sf = np.linspace(0, s[-1], 2 * (m - 1) + 1)
    fin_ = lambda v: np.interp(sf, s, v)
    axe_f, droite_f = (np.c_[fin_(v[:, 0]), fin_(v[:, 1])] for v in (centre, droite))
    mf = len(sf)
    pos = np.vstack([monde(*(axe_f + droite_f * demi * t).T,
                           fin_(profil) + fin_(devers) * t * demi + BOMBE * (1 - t * t) + etat(sf, t))
                     for t in largeurs])
    uv = np.vstack([np.c_[np.full(mf, (t + 1) / 2), sf / PERIODE] for t in largeurs])
    rives = details.get("rives_blanches", largeur >= 5.5)
    axe = details.get("ligne_centrale", largeur >= 4.8)
    neuf = details.get("asphalte_neuf_depuis", 1e9)
    terres = details.get("terre", [])
    groupes = {}
    # tour de rond-point ou boucle : on ne pose pas deux fois la chaussée au même endroit
    deja = [any(i - j > 40 for j in voisins) for i, voisins in enumerate(arbre_route.query_ball_point(centre, 1.6))]
    for i in range(mf - 1):
        if deja[i // 2] and deja[(i + 2) // 2]:
            continue
        x = (sf[i] + sf[i + 1]) / 2 - ELAN
        sorte = "neuf" if x > neuf else f"asphalte_{int(x // 48) % 3}"  # trois revêtements : la texture ne se répète pas
        if any(t["de"] <= x <= t["a"] for t in terres):
            sorte = "terre"
        for r in bosses:
            if abs(x - r) < 2:
                sorte = f"bosse_{r}"
        for k in range(len(largeurs) - 1):
            p0, p1 = k * mf + i, (k + 1) * mf + i
            groupes.setdefault(sorte, []).extend([(p0, p1, p0 + 1), (p1, p1 + 1, p0 + 1)])
    for sorte, tri in groupes.items():
        coords = uv
        if sorte.startswith("bosse"):
            debut = float(sorte.split("_")[1]) - 2
            coords = np.c_[uv[:, 0], np.tile((sf - ELAN - debut) / 4, len(largeurs))]
        if sorte == "terre":
            image = tex.terre()
        else:
            image = tex.asphalte(rives, neuf=sorte == "neuf", ralentisseur=sorte.startswith("bosse"),
                                 graine=int(sorte[-1]) + 1 if sorte.startswith("asphalte") else 1, axe=axe)
        scene.maillage("1DIRT" if sorte == "terre" else "1ROAD", pos, coords,
                       vers_le_haut(pos, np.array(tri)), scene.materiau(sorte, image))

    # points du terrain : serrés près de la route, espacés au loin
    lots = [q[arbre_route.query(q)[0] > demi - 0.1] for q in (bords[0], bords[-1])]
    for ecart in PROFIL_FOSSE:  # des rangées de points le long de la route, sinon le fossé ne serait pas dessiné
        for cote in (-1, 1):
            q = (centre + droite * cote * (demi + ecart))[::2]
            lots.append(q[arbre_route.query(q)[0] > demi + ecart - 0.1])
    for pas, dmin, dmax in ((2, demi + 2.6, 20), (5, 20, 60), (12, 60, marge_paysage)):
        xs, ns = np.arange(box[0], box[2] + pas, pas), np.arange(box[1], box[3] + pas, pas)
        for q in quadrillage(xs, ns, arbre_route, dmax):
            q = np.minimum(q, box[2:])
            dist = arbre_route.query(q, distance_upper_bound=dmax)[0]
            lots.append(q[(dist >= dmin) & (dist < dmax)])
    q = np.unique(np.round(np.vstack(lots), 3), axis=0)
    tri = Delaunay(q).simplices.copy()
    cotes = np.linalg.norm(q[tri] - q[np.roll(tri, 1, axis=1)], axis=2).max(1)
    proche = arbre_route.query(q)[1]
    enterre = couvert[proche]
    # pas de terrain sur la chaussée, sauf au-dessus des tunnels
    tri = tri[((arbre_route.query(q[tri].mean(1))[0] > demi - 0.05) | enterre[tri].all(1)) & (cotes < 40)]
    hq = sol(q)
    bord = (arbre_route.query(q)[0] < demi + 0.05) & ~enterre
    lat = np.clip(((q[bord] - centre[proche[bord]]) * droite[proche[bord]]).sum(1), -demi, demi)
    hq[bord] = profil[proche[bord]] + devers[proche[bord]] * lat

    milieu = q[tri].mean(1)
    pos = monde(q[:, 0], q[:, 1], hq)
    normales = normales_sommets(pos, vers_le_haut(pos, tri))
    # bas-côtés : la photo vue de près est floue, on y met de l'herbe
    pres = arbre_route.query(milieu)[0] < demi + 6
    bois = pres & (mns(milieu[:, 0], milieu[:, 1]) - mnt(milieu[:, 0], milieu[:, 1]) > 3)
    uvsol = (q - box[:2]) / 4
    # le fond et les flancs du fossé : terre et feuilles, pour qu'il se voie
    ecart, i_ = arbre_route.query(milieu)
    fos = np.where(((milieu - centre[i_]) * droite[i_]).sum(1) > 0, fosses[1][i_], fosses[-1][i_])
    creux = pres & (fos > 0.5) & (ecart > demi + PROFIL_FOSSE[0]) & (ecart < demi + PROFIL_FOSSE[-1])
    scene.maillage("1GRASS", pos, uvsol, tri[creux], scene.materiau("fosse", tex.sous_bois(), ambient=0.2, diffuse=0.36),
                   normales)
    pres_, bois = pres & ~creux, bois & ~creux
    scene.maillage("1GRASS", pos, uvsol, tri[pres_ & ~bois], scene.materiau("herbe", tex.herbe(), ambient=0.28,
                                                                          diffuse=0.45), normales)
    scene.maillage("1GRASS", pos, uvsol, tri[bois], scene.materiau("sous_bois", tex.sous_bois(), ambient=0.26, diffuse=0.45),
                   normales)
    # au loin : la photo aérienne, en dalles de 256 m
    case = ((milieu - box[:2]) // 256).astype(int)
    dalles = np.unique(case[~pres], axis=0)
    definition = 1280 if len(dalles) <= 40 else 768
    for i, j in dalles:
        coin = (box[0] + i * 256, box[1] + j * 256, box[0] + (i + 1) * 256, box[1] + (j + 1) * 256)
        mat = scene.materiau(f"sol_{i}_{j}", tex.png(tex.contraste(donnees.photo(coin, definition, definition))),
                             ambient=0.28, diffuse=0.45)
        uv = np.c_[(q[:, 0] - coin[0]) / 256, (coin[3] - q[:, 1]) / 256]
        t = tri[(case[:, 0] == i) & (case[:, 1] == j) & ~pres]
        scene.maillage("1GRASS", pos, np.clip(uv, 0.001, 0.999), t, mat, normales)

    dire("4/6 maisons (IGN)")
    try:
        bats = donnees.batiments(zones)
    except Exception as e:
        print("  maisons :", e)
        bats, alerte = [], alerte + " ATTENTION : l'IGN ne répond pas, piste sans maisons. Régénère plus tard."
    proches = [b for b in bats if arbre_route.query(b)[0].min() < marge_paysage - 20]
    empreintes = decor.maisons(scene, monde, proches, box, arbre_route, demi, mnt, mns, solides)
    decor.murets(scene, monde, details.get("murs", []), centre, distance, demi, arbre_route, sol, couvert, solides)
    decor.chicanes(scene, monde, details.get("chicanes", []), centre, distance, demi, profil, solides)
    ouvrages.construire(scene, monde, couvert, centre, profil, demi, solides)
    kappa, serre = ambiance.virages(centre, s, couvert)
    pose = ambiance.parapets(scene, monde, centre, droite, profil, devers, demi, couvert, sol, kappa, serre, solides)
    decor.glissieres(scene, monde, centre, profil, devers, demi, couvert, sol, pose, solides)
    ambiance.cloture(scene, monde, centre, d, droite, demi, couvert, sol, profil, kappa, serre)
    ambiance.poteaux(scene, monde, centre, d, droite, demi, couvert, sol)
    ambiance.rochers(scene, monde, centre, droite, demi, couvert, sol, arbre_route)
    ambiance.panneaux_virage(scene, monde, centre, d, droite, demi, couvert, sol, kappa, serre)
    ambiance.marques_pneus(scene, monde, centre, s, droite, profil, devers, demi, couvert, kappa, serre, etat)
    ambiance.bordures(scene, monde, centre, droite, profil, devers, demi, couvert, kappa, serre)
    ambiance.spectateurs(scene, monde, centre, s, d, droite, demi, couvert, sol, kappa, serre, ELAN, s[-1] - FREINAGE)
    ambiance.fleurs(scene, monde, centre, droite, demi, couvert, sol)
    decor.portiques(scene, monde, centre, s, profil, demi, ELAN, s[-1] - FREINAGE, solides)

    dire("5/6 végétation (hauteurs mesurées au LiDAR)")
    decor.vegetation(scene, monde, box, arbre_route, demi, mnt, mns, sol, empreintes, centre,
                     distance, details.get("sans_arbres", []), marge_paysage)

    solides.ecrire(scene, monde)

    dire("6/6 écriture de la piste")

    def repere(nom_, a_s, cote=0.0, hauteur=0.0):
        i = int(np.clip(np.searchsorted(s, a_s), 0, m - 1))
        av = np.array([d[i, 0], 0, -d[i, 1]])
        haut = np.array([0, 1.0, 0])
        mat = np.eye(4)
        mat[0, :3], mat[1, :3], mat[2, :3] = np.cross(haut, av), haut, av
        xy = centre[i] + droite[i] * cote
        mat[3, :3] = monde(xy[0], xy[1], profil[i] + hauteur)[0]
        return nom_, mat

    fin = s[-1] - FREINAGE
    reperes = [repere("AC_START_0", ELAN - 8, hauteur=0.6), repere("AC_PIT_0", ELAN - 8, hauteur=0.6),
               repere("AC_HOTLAP_START_0", ELAN - 18, hauteur=0.6)]
    for nom_, a_s in (("AC_AB_START", ELAN), ("AC_AB_FINISH", fin)):
        reperes += [repere(nom_ + "_L", a_s, -demi - 0.5, 0.2), repere(nom_ + "_R", a_s, demi + 0.5, 0.2)]

    piste = AC / "content" / "tracks" / ident
    try:
        if piste.exists():
            shutil.rmtree(piste)
    except PermissionError:
        raise RuntimeError("Impossible de remplacer la piste : ferme Assetto Corsa puis recommence.")
    for dossier in ("data", "ui", "ai"):
        (piste / dossier).mkdir(parents=True)
    kn5.write(piste / f"{ident}.kn5", scene.textures, scene.materials, scene.meshes, reperes)

    surfaces = (AC / "system" / "data" / "surfaces.ini").read_text().split("[SURFACE_0]")[0]
    surfaces += ("[SURFACE_0]\nKEY=ROAD\nFRICTION=0.97\nDAMPING=0\nWAV=\nWAV_PITCH=0\nFF_EFFECT=NULL\n"
                 "DIRT_ADDITIVE=0\nIS_VALID_TRACK=1\nBLACK_FLAG_TIME=0\nSIN_HEIGHT=0.003\nSIN_LENGTH=1.5\n"
                 "IS_PITLANE=0\nVIBRATION_GAIN=0.06\nVIBRATION_LENGTH=1.5\n\n"
                 "[SURFACE_1]\nKEY=GRASS\nFRICTION=0.55\nDAMPING=0.05\nWAV=grass.wav\nWAV_PITCH=0\nFF_EFFECT=NULL\n"
                 "DIRT_ADDITIVE=1\nIS_VALID_TRACK=0\nBLACK_FLAG_TIME=0\nSIN_HEIGHT=0.04\nSIN_LENGTH=0.6\n"
                 "IS_PITLANE=0\nVIBRATION_GAIN=0.3\nVIBRATION_LENGTH=0.6\n\n")
    surfaces += ("[SURFACE_2]\nKEY=DIRT\nFRICTION=0.7\nDAMPING=0\nWAV=sand.wav\nWAV_PITCH=0\nFF_EFFECT=NULL\n"
                 "DIRT_ADDITIVE=0.4\nIS_VALID_TRACK=1\nBLACK_FLAG_TIME=0\nSIN_HEIGHT=0.012\nSIN_LENGTH=0.5\n"
                 "IS_PITLANE=0\nVIBRATION_GAIN=0.3\nVIBRATION_LENGTH=0.6\n")
    (piste / "data" / "surfaces.ini").write_text(surfaces)

    ligne = monde(centre[:, 0], centre[:, 1], profil + 0.05)
    replay.ligne_ideale(piste / "ai" / "fast_lane.ai", ligne, demi)
    def terrain_jeu(x, z):
        return float(sol(np.array([[x + ox, on - z]]))[0] - alt0)

    replay.cameras(piste / "data" / "cameras.ini", ligne, demi, couvert, terrain_jeu)

    xz = ligne[:, [0, 2]]
    mini, taille = xz.min(0), np.ptp(xz, axis=0)
    marge, ech = 20, max(taille) / 800
    W, H = (int(v / ech) + 2 * marge for v in taille)
    carte = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(carte).line([tuple(v) for v in (xz - mini) / ech + marge], fill=(255, 255, 255, 255), width=7)
    def reperes_carte(dessin, points, rayon):
        """Départ en vert, arrivée en rouge."""
        for a_s, couleur in ((ELAN, (40, 220, 90, 255)), (fin, (240, 50, 50, 255))):
            x, y = points[min(int(np.searchsorted(s, a_s)), m - 1)]
            dessin.ellipse([x - rayon, y - rayon, x + rayon, y + rayon], fill=couleur, outline=(255, 255, 255, 255),
                           width=2)

    reperes_carte(ImageDraw.Draw(carte), (xz - mini) / ech + marge, 11)
    carte.save(piste / "map.png")
    carte.save(piste / "ui" / "outline.png")
    (piste / "data" / "map.ini").write_text(
        f"[PARAMETERS]\nWIDTH={W}\nHEIGHT={H}\nMARGIN={marge}\nSCALE_FACTOR={ech:.4f}\n"
        f"X_OFFSET={-mini[0] + marge * ech:.2f}\nZ_OFFSET={-mini[1] + marge * ech:.2f}\nDRAWING_SIZE=10\n")

    vignette = Image.new("RGB", (355, 200), (24, 28, 24))
    k = min(335 / taille[0], 180 / taille[1])
    pts = (xz - mini - taille / 2) * k + (177, 100)
    ImageDraw.Draw(vignette).line([tuple(v) for v in pts], fill=(255, 122, 40), width=4, joint="curve")
    reperes_carte(ImageDraw.Draw(vignette), pts, 7)
    vignette.save(piste / "ui" / "preview.png")

    (piste / "ui" / "ui_track.json").write_text(json.dumps({
        "name": nom, "description": "Générée avec MaRoute : " + ", ".join(rues)
        + ". Données IGN (Licence Ouverte), © contributeurs OpenStreetMap.",
        "tags": ["rally", "A2B", "France"], "country": "France", "length": str(int(longueur)),
        "width": str(largeur), "pitboxes": "1", "run": "point-to-point", "author": "MaRoute", "version": "0.2",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    pente = np.abs(np.gradient(profil, s))
    garde = (distance >= 0) & (s <= fin)
    bilan = {"longueur": round(float(longueur)), "bas": round(float(profil[garde].min())),
             "haut": round(float(profil[garde].max())), "pente": round(float(100 * pente[garde].max())),
            "tunnels": round(float((couvert & garde).sum()))}
    (ICI / "sorties").mkdir(exist_ok=True)
    axe = [[round(float(a), 6), round(float(o), 6), round(float(x), 1)]
           for a, o, x in zip(latc[garde][::2], lonc[garde][::2], distance[garde][::2])]
    (ICI / "sorties" / f"{ident}.json").write_text(json.dumps({**bilan, "axe": axe}), encoding="utf-8")
    dire(f"Piste installée : {nom}. {bilan['longueur']} m, altitude {bilan['bas']} à {bilan['haut']} m, "
         f"pente max {bilan['pente']} %"
         + (f", {bilan['tunnels']} m de tunnel." if bilan["tunnels"] else ".") + alerte)
    return bilan


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ident = identifiant(sys.argv[1])
    if len(sys.argv) > 2:
        fiche = lire_fiche(ident)
        fiche["trace"] = {"nom": sys.argv[1], "exact": False,
                          "points": [[float(v) for v in a.split(",")] for a in sys.argv[2:]]}
        ecrire_fiche(ident, fiche)
    generer(ident)
