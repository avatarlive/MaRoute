"""Détails de bord de route comme sur une vraie spéciale : poteaux et fils, rochers, murets de lacets,
clôtures en bois, panneaux de virage."""
import numpy as np
from scipy.ndimage import binary_dilation, gaussian_filter1d, label

import textures as tex
from decor import Lot

CUBE = [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)]
RAYON_SERRE = 45.0  # un virage plus serré que cela est un lacet


def vers_scene(scene, monde, prefixe, lot, mat):
    if lot.v:
        a = np.array(lot.v)
        scene.maillage(prefixe, monde(a[:, 0], a[:, 1], a[:, 2]), lot.uv, lot.t, mat,
                       np.tile(np.array([0, 1, 0], "f4"), (len(a), 1)))


def boite(lot, c, u, v, hu, hv, z0, z1, uvs):
    """Prisme droit : centre c, demi-côtés hu le long de u et hv le long de v."""
    coins = [c + u * a + v * b for a, b in ((-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv))]
    for k in range(4):
        a, b = coins[k], coins[(k + 1) % 4]
        lot.face([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], list(uvs), CUBE)
    lot.face([(*p, z1) for p in coins], [(0, 0), (1, 0), (1, 1), (0, 1)], CUBE)


def virages(centre, s, couvert):
    """Courbure signée (1/m, positive à gauche) et zones de lacets."""
    cap = np.unwrap(np.arctan2(*np.gradient(centre, axis=0).T[::-1]))
    kappa = gaussian_filter1d(np.gradient(cap) / np.maximum(np.gradient(s), 1e-6), 3.0)
    serre = (np.abs(kappa) > 1 / RAYON_SERRE) & ~couvert
    return kappa, serre


def parapets(scene, monde, centre, droite, profil, devers, demi, couvert, sol, kappa, serre):
    """Muret de pierre à l'extérieur des lacets quand le terrain plonge. Renvoie où il est posé, par côté."""
    n = len(centre)
    pose = {-1: np.zeros(n, bool), 1: np.zeros(n, bool)}
    lot = Lot()
    for cote in (-1, 1):
        exterieur = serre & (kappa * cote > 0)  # tourne à gauche : l'extérieur est à droite
        chute = (profil - sol(centre + droite * cote * (demi + 5)) > 2.0) & exterieur
        groupe, nb = label(binary_dilation(chute, iterations=6) & exterieur)
        for g in range(1, nb + 1):
            ids = np.flatnonzero(groupe == g)
            if len(ids) < 12:
                continue
            pose[cote][ids] = True
            pied = centre[ids] + droite[ids] * cote * (demi + 0.55)
            dos = centre[ids] + droite[ids] * cote * (demi + 1.0)
            z = profil[ids] + devers[ids] * cote * (demi + 0.75) - 0.15
            haut = 0.85
            for k in range(len(ids) - 1):
                u0, u1 = k / 2, (k + 1) / 2
                for a, b in ((pied, pied), (dos, dos)):
                    lot.face([(*a[k], z[k]), (*b[k + 1], z[k + 1]), (*b[k + 1], z[k + 1] + haut), (*a[k], z[k] + haut)],
                             [(u0, haut / 2), (u1, haut / 2), (u1, 0), (u0, 0)], CUBE)
                lot.face([(*pied[k], z[k] + haut), (*pied[k + 1], z[k + 1] + haut),
                          (*dos[k + 1], z[k + 1] + haut), (*dos[k], z[k] + haut)],
                         [(u0, 0), (u1, 0), (u1, 0.2), (u0, 0.2)], CUBE)
    vers_scene(scene, monde, "1WALL", lot, scene.materiau("parapet", tex.pierre(), ambient=0.3, diffuse=0.5))
    return pose


def cloture(scene, monde, centre, d, droite, demi, couvert, sol, profil, kappa, serre):
    """Clôture en planches à l'intérieur des lacets, là où le terrain est plat."""
    lot = Lot()
    for cote in (-1, 1):
        interieur = serre & (kappa * cote < 0)
        loin = sol(centre + droite * cote * (demi + 4))
        libre = interieur & (np.abs(loin - profil) < 1.2)
        groupe, nb = label(libre)
        for g in range(1, nb + 1):
            ids = np.flatnonzero(groupe == g)
            if len(ids) < 14:
                continue
            ids = ids[::2]
            q = centre[ids] + droite[ids] * cote * (demi + 1.8)
            z = sol(q)
            for k in range(len(ids) - 1):
                u0, u1 = k * 2 / 2.4, (k + 1) * 2 / 2.4
                for e in (0.0, 0.05):
                    a, b = q[k] + droite[ids[k]] * cote * e, q[k + 1] + droite[ids[k + 1]] * cote * e
                    lot.face([(*a, z[k] - 0.15), (*b, z[k + 1] - 0.15), (*b, z[k + 1] + 1.15), (*a, z[k] + 1.15)],
                             [(u0, 1), (u1, 1), (u1, 0), (u0, 0)], CUBE)
                if k % 3 == 0:
                    boite(lot, q[k], d[ids[k]], droite[ids[k]], 0.07, 0.07, z[k] - 0.4, z[k] + 1.25,
                          ((0, 1), (1, 1), (1, 0), (0, 0)))
    vers_scene(scene, monde, "1WALL", lot, scene.materiau("cloture", tex.bois(), ambient=0.3, diffuse=0.5))


def poteaux(scene, monde, centre, d, droite, demi, couvert, sol):
    """Poteaux de bois tous les 45 m, du côté droit, et leurs fils qui fléchissent."""
    n = len(centre)
    hors = ~binary_dilation(couvert, iterations=12)
    bois, fils = Lot(), Lot()
    precedent, h = None, 8.0
    for i in range(20, n - 20, 45):
        if not hors[i]:
            precedent = None
            continue
        c = centre[i] + droite[i] * (demi + 3.5)
        z = float(sol(c[None])[0])
        boite(bois, c, d[i], droite[i], 0.09, 0.09, z - 0.4, z + h, ((0, h / 2), (1, h / 2), (1, 0), (0, 0)))
        boite(bois, c, droite[i], d[i], 0.8, 0.045, z + h - 0.55, z + h - 0.4, ((0, 0.2), (1, 0.2), (1, 0), (0, 0)))
        attaches = [(c + droite[i] * l, z + hz) for l, hz in ((-0.7, h - 0.4), (0.0, h + 0.1), (0.7, h - 0.4))]
        if precedent is not None:
            for (qa, za), (qb, zb) in zip(precedent, attaches):
                t = np.linspace(0, 1, 9)
                xy = qa[None] * (1 - t[:, None]) + qb[None] * t[:, None]
                zz = za * (1 - t) + zb * t - 0.5 * 4 * t * (1 - t)
                lat = droite[i] * 0.015
                for k in range(8):
                    a, b = xy[k], xy[k + 1]
                    fils.face([(*a, zz[k] - 0.015), (*b, zz[k + 1] - 0.015), (*b, zz[k + 1] + 0.015), (*a, zz[k] + 0.015)],
                              [(0, 0), (1, 0), (1, 1), (0, 1)], CUBE)
                    fils.face([(*(a - lat), zz[k]), (*(b - lat), zz[k + 1]), (*(b + lat), zz[k + 1]), (*(a + lat), zz[k])],
                              [(0, 0), (1, 0), (1, 1), (0, 1)], CUBE)
        precedent = attaches
    vers_scene(scene, monde, "1WALL", bois, scene.materiau("poteau_bois", tex.bois(), ambient=0.3, diffuse=0.5))
    vers_scene(scene, monde, "FIL", fils, scene.materiau("fil", tex.uni((28, 28, 30)), ambient=0.3, diffuse=0.4))


def _icosphere():
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    v = [np.array(p, float) / np.linalg.norm(p) for p in v]
    milieu, faces = {}, []

    def mid(a, b):
        k = (min(a, b), max(a, b))
        if k not in milieu:
            v.append((v[a] + v[b]) / np.linalg.norm(v[a] + v[b]))
            milieu[k] = len(v) - 1
        return milieu[k]

    for a, b, c in f:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        faces += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
    v = np.array(v)
    faces = np.array(faces)
    p = v[faces]
    sortant = (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) * p.mean(1)).sum(1) < 0
    faces[sortant] = faces[sortant][:, [0, 2, 1]]
    return v, faces


def rochers(scene, monde, centre, droite, demi, couvert, sol, arbre_route, graine=5):
    """Blocs de rocher semés sur les talus, plus nombreux là où le terrain est raide."""
    rng = np.random.default_rng(graine)
    n = len(centre)
    base, faces = _icosphere()
    candidats = []
    i = 5.0
    while i < n - 5:
        k = int(i)
        if not couvert[k]:
            cote = rng.choice((-1, 1))
            for _ in range(int(rng.integers(1, 4))):
                lat = demi + rng.lognormal(1.9, 0.6)  # médiane ~7 m du bord
                candidats.append((k, cote, lat, rng.uniform(-3, 3)))
        i += rng.uniform(8, 20)
    if not candidats:
        return
    k, cote, lat, dec = (np.array(x) for x in zip(*candidats))
    k = k.astype(int)
    c = lambda e, dd: centre[k] + droite[k] * (cote * e)[:, None] + np.c_[-droite[k][:, 1], droite[k][:, 0]] * dd[:, None]
    q0, q1 = c(lat, dec), c(lat + 2.5, dec)
    z0, z1 = sol(q0), sol(q1)
    raide = np.abs(z1 - z0) / 2.5
    garde = rng.random(len(k)) < np.where(raide > 0.3, 0.9, 0.3)
    pos, tri, uv, proches = [], [], [], []
    for j in np.flatnonzero(garde):
        taille = float(np.clip(rng.lognormal(-0.3, 0.55), 0.3, 1.6))
        if arbre_route.query(q0[j])[0] < demi + 1.3 * taille + 1.2:  # bloc entier à l'écart de toute chaussée
            continue
        echelle = np.array([taille, taille * rng.uniform(0.5, 0.9), taille * rng.uniform(0.7, 1.2)])
        p = base * rng.uniform(0.8, 1.2, (len(base), 1)) * echelle
        a = rng.uniform(0, 2 * np.pi)
        x = p[:, 0] * np.cos(a) - p[:, 2] * np.sin(a)
        y = p[:, 0] * np.sin(a) + p[:, 2] * np.cos(a)
        w = np.c_[q0[j, 0] + x, q0[j, 1] + y, z0[j] + p[:, 1] + 0.12 * echelle[1]]
        pos.append(w)
        uv.append(np.c_[x, y] / 1.5)
        tri.append(faces + sum(len(p_) for p_ in pos[:-1]))
        proches.append(lat[j] < demi + 9)
    if not pos:
        return
    # le point (x, n, altitude) passe à (x, altitude, -n) : même orientation
    P, UV, T = np.vstack(pos), np.vstack(uv), np.vstack(tri)
    sol_proche = np.repeat(proches, len(base))
    mat = scene.materiau("roche", tex.roche(), ambient=0.3, diffuse=0.5)
    for prefixe, garde_p in (("1WALL", sol_proche), ("ROCHE", ~sol_proche)):
        ok = garde_p[T[:, 0]]
        scene.maillage(prefixe, monde(P[:, 0], P[:, 1], P[:, 2]), UV, T[ok], mat)


def panneaux_virage(scene, monde, centre, d, droite, demi, couvert, sol, kappa, serre):
    """Triangle « virage » 60 m avant chaque lacet, côté droit, sur un poteau métallique."""
    groupe, nb = label(serre)
    poteaux_, plaques = Lot(), {True: Lot(), False: Lot()}
    dernier = -1000
    for g in range(1, nb + 1):
        ids = np.flatnonzero(groupe == g)
        if len(ids) < 10:
            continue
        i = int(ids[0]) - 60
        if i < 5 or i - dernier < 110 or couvert[max(i - 10, 0):i + 10].any():
            continue
        dernier = i
        gauche = bool(kappa[ids].mean() > 0)
        c = centre[i] + droite[i] * (demi + 1.6)
        z = float(sol(c[None])[0])
        boite(poteaux_, c, d[i], droite[i], 0.035, 0.035, z - 0.3, z + 2.4, ((0, 1), (1, 1), (1, 0), (0, 0)))
        a, b = c - droite[i] * 0.5 - d[i] * 0.04, c + droite[i] * 0.5 - d[i] * 0.04
        plaques[gauche].face([(*a, z + 1.6), (*b, z + 1.6), (*b, z + 2.6), (*a, z + 2.6)],
                             [(0, 1), (1, 1), (1, 0), (0, 0)], CUBE)
    vers_scene(scene, monde, "1WALL", poteaux_, scene.materiau("poteau_metal", tex.uni((150, 152, 150)),
                                                              ambient=0.3, diffuse=0.5))
    for gauche, lot in plaques.items():
        mat = scene.materiau(f"panneau_virage_{int(gauche)}", tex.panneau_virage(gauche), "ksPerPixelAT", 1, 0.4, 0.4)
        vers_scene(scene, monde, "PANNEAU", lot, mat)


def _ruban(scene, monde, prefixe, mat, centre, droite, profil, devers, demi, ids, lat, large, hauteur, v_par_m):
    """Ruban posé sur la chaussée, large de `large`, centré à l'écart latéral `lat` (un par point de ids)."""
    m = len(ids)
    pos, uv = [], []
    for j, u in ((0, -0.5), (1, 0.5)):
        e = np.clip(lat + u * large, -demi + 0.15, demi - 0.15)
        q = centre[ids] + droite[ids] * e[:, None]
        z = profil[ids] + devers[ids] * e + 0.04 * (1 - (e / demi) ** 2) + hauteur
        pos.append(np.c_[q, z])
        uv.append(np.c_[np.full(m, float(j)), np.arange(m) * v_par_m])
    a = np.vstack(pos)
    tri = []
    for i in range(m - 1):
        tri += [(i, i + 1, m + i), (i + 1, m + i + 1, m + i), (i, m + i, i + 1), (i + 1, m + i, m + i + 1)]
    scene.maillage(prefixe, monde(a[:, 0], a[:, 1], a[:, 2]), np.vstack(uv), tri, mat,
                   np.tile(np.array([0, 1, 0], "f4"), (len(a), 1)))


def marques_pneus(scene, monde, centre, droite, profil, devers, demi, couvert, kappa, serre):
    """Traînées de gomme dans les lacets : l'arc que prennent les voitures, de l'extérieur vers la corde."""
    groupe, nb = label((np.abs(kappa) > 1 / 20.0) & ~couvert)  # seulement les épingles : rayon de 20 m ou moins
    mat = scene.materiau("gomme", tex.traces_pneus(), "ksPerPixelAT", 1, 0.3, 0.4)
    for g in range(1, nb + 1):
        run = np.flatnonzero(groupe == g)
        if len(run) < 12:
            continue
        ids = np.arange(max(run[0] - 8, 0), min(run[-1] + 8, len(centre) - 1))
        if couvert[ids].any():
            continue
        interieur = -1 if kappa[run].mean() > 0 else 1
        t = np.linspace(0, 1, len(ids))
        lat = interieur * demi * 0.3 * np.sin(np.pi * t) ** 2 - interieur * demi * 0.15
        _ruban(scene, monde, "MARQUE", mat, centre, droite, profil, devers, demi, ids, lat, 2.0, 0.012, 1 / 4.0)


def bordures(scene, monde, centre, droite, profil, devers, demi, couvert, kappa, serre):
    """Bordure de pierre à l'extérieur des lacets."""
    lot = Lot()
    large = demi + 0.3
    groupe, nb = label(binary_dilation(serre, iterations=6))
    for g in range(1, nb + 1):
        run = np.flatnonzero(groupe == g)
        if len(run) < 12 or couvert[run].any():
            continue
        cote = 1 if kappa[run].mean() > 0 else -1  # tourne à gauche : extérieur à droite
        ids = run[::2]
        for k in range(len(ids) - 1):
            pts = []
            for i in (ids[k], ids[k + 1]):
                q0 = centre[i] + droite[i] * cote * demi
                q1 = centre[i] + droite[i] * cote * large
                z = float(profil[i] + devers[i] * cote * demi)
                pts.append((q0, q1, z))
            (a0, a1, za), (b0, b1, zb) = pts
            u0, u1 = k, k + 1
            lot.face([(*a0, za + 0.01), (*b0, zb + 0.01), (*b0, zb + 0.15), (*a0, za + 0.15)],
                     [(u0, 1), (u1, 1), (u1, 0.5), (u0, 0.5)], CUBE)
            lot.face([(*a0, za + 0.15), (*b0, zb + 0.15), (*b1, zb + 0.15), (*a1, za + 0.15)],
                     [(u0, 0.5), (u1, 0.5), (u1, 0), (u0, 0)], CUBE)
            lot.face([(*a1, za + 0.15), (*b1, zb + 0.15), (*b1, zb - 0.1), (*a1, za - 0.1)],
                     [(u0, 0.5), (u1, 0.5), (u1, 1), (u0, 1)], CUBE)
    vers_scene(scene, monde, "BORDURE", lot, scene.materiau("bordure", tex.beton(), ambient=0.3, diffuse=0.5))


def spectateurs(scene, monde, centre, s, d, droite, demi, couvert, sol, kappa, serre, depart, arrivee, graine=11):
    """Public : au départ, à l'arrivée et à l'extérieur d'un lacet sur deux."""
    rng = np.random.default_rng(graine)
    zones = [(depart, 1), (arrivee, 1)]
    groupe, nb = label(serre)
    for g in range(1, nb + 1):
        run = np.flatnonzero(groupe == g)
        if len(run) >= 10 and g % 2 == 0:
            zones.append((float(s[run[len(run) // 2]]), 1 if kappa[run].mean() > 0 else -1))
    lot = Lot()
    for a_s, cote_ext in zones:
        i0 = int(np.clip(np.searchsorted(s, a_s), 0, len(centre) - 1))
        for _ in range(int(rng.integers(8, 16))):
            i = int(np.clip(i0 + rng.integers(-18, 18), 0, len(centre) - 1))
            if couvert[i]:
                continue
            cote = cote_ext if a_s not in (depart, arrivee) else rng.choice((-1, 1))
            q = centre[i] + droite[i] * cote * (demi + rng.uniform(2.2, 5.5))
            z = float(sol(q[None])[0])
            k = int(rng.integers(6))
            h = rng.uniform(1.6, 1.85)
            u = d[i] * 0.5
            lot.face([(*(q - u), z), (*(q + u), z), (*(q + u), z + h), (*(q - u), z + h)],
                     [(k / 6, 1), ((k + 1) / 6, 1), ((k + 1) / 6, 0.01), (k / 6, 0.01)], CUBE)
    vers_scene(scene, monde, "SPECT", lot, scene.materiau("public", tex.spectateurs(), "ksPerPixelAT", 1, 0.4, 0.4))


def fleurs(scene, monde, centre, droite, demi, couvert, sol, graine=17):
    """Fleurs des champs sur les talus."""
    import decor
    rng = np.random.default_rng(graine)
    n = len(centre)
    k = rng.integers(0, n, int(n * 0.5))
    cote = rng.choice((-1, 1), len(k))
    e = demi + 0.8 + rng.random(len(k)) ** 1.5 * 9
    q = centre[k] + droite[k] * (cote * e)[:, None]
    ok = ~couvert[k]
    q = q[ok]
    z = sol(q) - 0.03
    pts = [(x, y, zz, rng.uniform(0.5, 0.9), rng.uniform(0.3, 0.55), 0) for (x, y), zz in zip(q, z)]
    decor.panneaux(scene, monde, "FLEUR", pts, [scene.materiau("fleurs", tex.fleurs(), "ksPerPixelAT", 1, 0.4, 0.4)])
