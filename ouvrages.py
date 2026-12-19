"""Tunnels et ponts : là, le relief laser ne donne pas l'altitude de la route."""
import numpy as np
from scipy.ndimage import binary_closing, binary_dilation, gaussian_filter1d, label
from scipy.sparse import diags
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

import textures as tex
from geometrie import vers_le_haut

PLAFOND, VOUTE = 4.5, 5.5  # hauteur sous plafond, et épaisseur minimale laissée au terrain
PENTE_MAX = 0.30  # au-delà, ce n'est pas la route (rocher en surplomb, mur, pont non signalé)


def reperer(centre, liste):
    """Points de l'axe qui sont en tunnel, et ceux qui sont sur un pont."""
    direction = np.gradient(centre, axis=0)
    direction /= np.linalg.norm(direction, axis=1, keepdims=True)
    masques = {"tunnel": np.zeros(len(centre), bool), "pont": np.zeros(len(centre), bool)}
    arbre = cKDTree(centre)
    for sorte, points in liste:
        if len(points) < 2:
            continue
        p = points
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        if not s[-1]:
            continue
        t = np.linspace(0, s[-1], int(s[-1]) + 2)
        fin = np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]
        sens = np.gradient(fin, axis=0)
        sens /= np.maximum(np.linalg.norm(sens, axis=1, keepdims=True), 1e-9)
        proches = arbre.query_ball_point(fin.mean(0), s[-1] / 2 + 20)
        if not proches:
            continue
        d, j = cKDTree(fin).query(centre[proches])
        # même direction : un pont qui passe en travers, au-dessus de la route, ne compte pas
        ok = (d < (14 if sorte == "tunnel" else 8)) & (np.abs((direction[proches] * sens[j]).sum(1)) > 0.85)
        if ok.sum() >= 8:
            masques[sorte][np.array(proches)[ok]] = True
    for sorte, m in masques.items():
        masques[sorte] = binary_closing(np.pad(m, 20), iterations=8)[20:-20]
    return masques["tunnel"], masques["pont"]


def raccorder(altitude, s, masque, marge):
    """Altitude en ligne droite entre les deux extrémités de chaque ouvrage."""
    if not masque.any():
        return altitude
    faux = binary_dilation(masque, iterations=marge)
    if faux.all():
        return altitude
    return np.interp(s, s[~faux], altitude[~faux])


def lisser_impossible(altitude, s):
    """Remplace les marches et les pics plus raides qu'aucune route."""
    faux = np.zeros(len(s), bool)
    for _ in range(60):
        raide = np.abs(np.gradient(gaussian_filter1d(altitude, 2.0, mode="nearest"), s)) > PENTE_MAX
        if not raide.any():
            break
        faux |= binary_dilation(raide, iterations=6)
        if faux.all():
            break
        altitude = np.interp(s, s[~faux], altitude[~faux])
    return altitude


def profil_route(altitude, bosse=0.005, creux=0.009):
    """Profil en long roulable : suit le relief (lissage de Whittaker), mais aucune crête plus sèche que
    `bosse` (1/m, la voiture ne décolle pas avant 150 km/h environ) ni creux plus sec que `creux`.
    Les points isolés (fossé, talus pris pour la route) pèsent peu."""
    n = len(altitude)
    d2 = diags([1.0, -2.0, 1.0], [0, 1, 2], shape=(n - 2, n))
    raideur = np.full(n - 2, 300.0)
    poids = np.ones(n)
    for tour in range(120):
        z = spsolve((diags(poids) + d2.T @ diags(raideur) @ d2).tocsc(), poids * altitude)
        if tour < 4:
            poids = 1 / (1 + ((altitude - z) / 0.6) ** 2)
        c = np.diff(z, 2)
        sec = (c < -bosse) | (c > creux)
        if not sec.any():
            break
        raideur[binary_dilation(sec, iterations=8)] *= 1.8
    return z


def construire(scene, monde, couvert, centre, profil, demi, solides):
    """Parois, plafond éclairé, trottoirs et encadrement d'entrée de chaque tunnel."""
    if not couvert.any():
        return
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    beton = scene.materiau("beton", tex.beton(), ambient=0.5, diffuse=0.2, emissif=0.12)
    voute = scene.materiau("voute", tex.voute(), ambient=0.5, diffuse=0.2, emissif=0.3)
    large = demi + 0.6

    def bande(prefixe, ids, a, b, mat, vers=1, simple=False):
        """Ruban le long de l'axe entre deux bords (écart latéral, hauteur), visible des deux côtés."""
        n = len(ids)
        pos = np.vstack([monde(*(centre[ids] + droite[ids] * e).T, profil[ids] + h) for e, h in (a, b)])
        uv = np.vstack([np.c_[np.arange(n) / 4, np.full(n, v)] for v in (1.0, 0.0)])
        tri = []
        for i in range(n - 1):
            q = (i, i + 1, n + i + 1, n + i)
            tri += [(q[0], q[1], q[2]), (q[0], q[2], q[3]), (q[0], q[2], q[1]), (q[0], q[3], q[2])]
        # les deux faces ont besoin de sommets séparés pour que l'éclairage reste correct
        normales = np.tile(np.array([0, vers, 0], "f4"), (len(pos), 1))
        if simple:  # trottoir roulable : une seule face, tournée vers le haut (deux faces superposées éjectent la voiture)
            tri = vers_le_haut(pos, np.array([t for k, t in enumerate(tri) if k % 4 < 2]))
        scene.maillage(prefixe, pos, uv, tri, mat, normales)

    troncons, nombre = label(couvert)
    for k in range(1, nombre + 1):
        ids = np.flatnonzero(troncons == k)
        if len(ids) < 2:
            continue
        for cote in (-1, 1):
            bande("TUNNEL", ids, (cote * large, -0.3), (cote * large, PLAFOND), beton)
            bande("1ROAD", ids, (cote * demi, 0.0), (cote * large, 0.0), beton, simple=True)
            lat = centre[ids] + droite[ids] * cote * large
            solides.ligne(lat[::2], profil[ids][::2], -0.5, PLAFOND, centre[ids][::2])
        bande("TUNNEL", ids, (-large, PLAFOND), (large, PLAFOND), voute, -1)
        for i in (ids[0], ids[-1]):  # encadrement de l'entrée
            faces = [(-large - 1.2, -large, -0.5, VOUTE + 0.4), (large, large + 1.2, -0.5, VOUTE + 0.4),
                     (-large, large, PLAFOND, VOUTE + 0.4)]
            for g, dr, bas, haut in faces:
                pts = np.array([centre[i] + droite[i] * e for e in (g, dr, dr, g)])
                pos = monde(pts[:, 0], pts[:, 1], profil[i] + np.array([bas, bas, haut, haut]))
                scene.maillage("TUNNEL", pos, [(0, 1), ((dr - g) / 4, 1), ((dr - g) / 4, 0), (0, 0)],
                               [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)], beton,
                               np.tile(np.array([0, 1, 0], "f4"), (4, 1)))
