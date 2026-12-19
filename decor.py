"""Décor : maisons à toit de tuiles, arbres, broussailles et herbe de bord de route."""
import math

import numpy as np
from scipy.ndimage import binary_closing, binary_dilation, label
from scipy.spatial import cKDTree

import arbres as arbres_3d
import textures as tex
from geometrie import Lot, dans_polygone, oreilles, vers_le_haut, quadrillage


def rectangle(poly):
    """Plus petit rectangle englobant : (centre, grand axe, petit axe, longueur, largeur)."""
    meilleur = None
    for a, b in zip(poly, np.roll(poly, -1, axis=0)):
        u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        v = np.array([-u[1], u[0]])
        pu, pv = poly @ u, poly @ v
        aire = np.ptp(pu) * np.ptp(pv)
        if meilleur is None or aire < meilleur[0]:
            c = u * (pu.max() + pu.min()) / 2 + v * (pv.max() + pv.min()) / 2
            l, w = np.ptp(pu), np.ptp(pv)
            meilleur = (aire, c, u, v, l, w) if l >= w else (aire, c, v, -u, w, l)
    return meilleur[1:]


def mur(lot, a, c, bas, haut, etages=True):
    l = np.linalg.norm(c - a)
    n = max(1, round(l / 4)) if l > 2.2 else l / 4
    h = max(1, round((haut - bas) / 3)) if etages else (haut - bas) / 3
    lot.face([(a[0], a[1], bas), (c[0], c[1], bas), (c[0], c[1], haut), (a[0], a[1], haut)],
             [(0, h), (n, h), (n, 0), (0, 0)], [(0, 1, 2), (0, 2, 3)])


def maisons(scene, monde, batiments, box, arbre_route, demi, mnt, mns, solides):
    rng = np.random.default_rng(11)
    mats = [scene.materiau(f"facade_{k}", tex.facade(k), ambient=0.3, diffuse=0.45) for k in range(3)]
    pignons = [scene.materiau(f"enduit_{k}", tex.facade(k, False), ambient=0.3, diffuse=0.45) for k in range(3)]
    mat_toit = scene.materiau("tuiles", tex.tuiles(), ambient=0.3, diffuse=0.45)
    murs, aveugles = [Lot() for _ in range(3)], [Lot() for _ in range(3)]
    toit, empreintes = Lot(), []
    for b in batiments:
        poly = b
        if (poly < box[:2] + 3).any() or (poly > box[2:] - 3).any() or arbre_route.query(poly)[0].min() < demi + 0.8:
            continue
        aire = np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1]) / 2
        if abs(aire) < 8:
            continue
        if aire < 0:
            poly = poly[::-1]
        empreintes.append(poly)
        gx, gn = np.meshgrid(np.arange(poly[:, 0].min(), poly[:, 0].max(), 1),
                             np.arange(poly[:, 1].min(), poly[:, 1].max(), 1))
        dedans = dans_polygone(gx, gn, poly)
        h = mns(gx[dedans], gn[dedans]) - mnt(gx[dedans], gn[dedans])
        haut = float(np.clip(np.percentile(h, 65), 2.8, 12)) if len(h) else 4.0
        base = float(mnt(poly[:, 0], poly[:, 1]).min())
        sorte = int(rng.integers(3))

        c, u, v, l, w = rectangle(poly)
        coins = np.array([c + u * su * l / 2 + v * sv * w / 2 for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        if abs(aire) / (l * w) > 0.68 and w < 18 and arbre_route.query(coins)[0].min() > demi + 0.8:
            faite = min(w / 2 * 0.45, 2.6)
            egout = base + max(2.7, haut - faite / 2)
            sommet = egout + faite
            solides.prisme(coins, base - 0.5, egout)
            for k in range(4):
                a, z = coins[k], coins[(k + 1) % 4]
                mur(murs[sorte], a, z, base - 0.4, egout)
                if k in (1, 3):  # pignons
                    m = (a + z) / 2
                    aveugles[sorte].face([(a[0], a[1], egout), (z[0], z[1], egout), (m[0], m[1], sommet)],
                                         [(0, 1), (w / 4, 1), (w / 8, 1 - faite / 3)], [(0, 1, 2)])
            bord = 0.4
            pente = faite / (w / 2)
            for sv in (-1, 1):
                p = [c + u * su * (l / 2 + bord) + v * sv * (w / 2 + bord) for su in (-1, 1)]
                q = [c + u * su * (l / 2 + bord) for su in (1, -1)]
                bas = egout - bord * pente + 0.06
                rampant = math.hypot(w / 2 + bord, faite + bord * pente)
                toit.face([(p[0][0], p[0][1], bas), (p[1][0], p[1][1], bas),
                           (q[0][0], q[0][1], sommet + 0.06), (q[1][0], q[1][1], sommet + 0.06)],
                          [(0, rampant / 2), ((l + 2 * bord) / 2, rampant / 2), ((l + 2 * bord) / 2, 0), (0, 0)],
                          [(0, 1, 2), (0, 2, 3)])
        else:
            if arbre_route.query(coins)[0].min() > demi + 0.8:
                solides.prisme(coins, base - 0.5, base + haut)
            for a, z in zip(poly, np.roll(poly, -1, axis=0)):
                mur(murs[sorte], a, z, base - 0.4, base + haut)
            toit.face([(p[0], p[1], base + haut) for p in poly], [(p[0] / 2 % 500, p[1] / 2 % 500) for p in poly],
                      oreilles(poly))
    for lots, materiaux in ((murs, mats), (aveugles, pignons)):
        for lot, mat in zip(lots, materiaux):
            if lot.v:
                a = np.array(lot.v)
                scene.maillage("MAISON", monde(a[:, 0], a[:, 1], a[:, 2]), lot.uv, lot.t, mat)
    if toit.v:
        a = np.array(toit.v)
        pos = monde(a[:, 0], a[:, 1], a[:, 2])
        scene.maillage("TOIT", pos, toit.uv, vers_le_haut(pos, np.array(toit.t)), mat_toit)
    return empreintes


def murets(scene, monde, liste, centre, distance, demi, arbre_route, sol, couvert, solides):
    """Murets en bord de chaussée, d'après la fiche de détails de la piste."""
    if not liste:
        return
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    mats = {"pierre": scene.materiau("muret_pierre", tex.pierre()),
            "enduit": scene.materiau("muret_enduit", tex.facade(1, False))}
    lots = {k: Lot() for k in mats}
    for m in liste:
        cote = 1 if m["cote"] == "droite" else -1
        ids = np.flatnonzero((distance >= m["de"]) & (distance <= m["a"]))
        pied = centre[ids] + droite[ids] * cote * (demi + 0.6)
        dos = centre[ids] + droite[ids] * cote * (demi + 0.95)
        z = sol(pied) - 0.1
        libre = (arbre_route.query(pied)[0] > demi + 0.4) & ~couvert[ids]  # pas de muret dans un tunnel
        lot, haut = lots[m["type"]], m["hauteur"] + 0.1
        for k in range(len(ids) - 1):
            if not (libre[k] and libre[k + 1]):
                continue
            u0, u1 = k / 2, (k + 1) / 2
            solides.ligne(pied[k:k + 2], z[k:k + 2], -0.5, haut, centre[ids][k:k + 2])
            for a, b, za, zb in ((pied, pied, 0, 1), (dos, dos, 0, 1)):
                lot.face([(*a[k], z[k]), (*b[k + 1], z[k + 1]), (*b[k + 1], z[k + 1] + haut), (*a[k], z[k] + haut)],
                         [(u0, haut / 2), (u1, haut / 2), (u1, 0), (u0, 0)],
                         [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)])
            lot.face([(*pied[k], z[k] + haut), (*pied[k + 1], z[k + 1] + haut),
                      (*dos[k + 1], z[k + 1] + haut), (*dos[k], z[k] + haut)],
                     [(u0, 0), (u1, 0), (u1, 0.2), (u0, 0.2)], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)])
    for nom, lot in lots.items():
        if lot.v:
            a = np.array(lot.v)
            scene.maillage("MURET", monde(a[:, 0], a[:, 1], a[:, 2]), lot.uv, lot.t, mats[nom])


def chicanes(scene, monde, liste, centre, distance, demi, profil, solides):
    """Portes de bottes de paille alternées : on passe en slalom."""
    if not liste:
        return
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    lot = Lot()
    for c in liste:
        cote = 1 if c["cote"] == "droite" else -1
        for porte in range(c["portes"]):
            i = int(np.clip(np.searchsorted(distance, c["a"] + porte * 11), 0, len(centre) - 1))
            u, v = d[i], droite[i] * cote * (-1) ** porte
            ecart = demi - 0.3
            while ecart > -demi + 2.6:  # on laisse au moins 2,6 m de passage
                m = centre[i] + v * ecart
                coins = [m + u * a + v * b for a, b in ((-0.3, -0.45), (0.3, -0.45), (0.3, 0.45), (-0.3, 0.45))]
                z = float(profil[i]) - 0.02
                solides.prisme(coins, z - 0.05, z + 0.8)
                for k in range(4):
                    a, b = coins[k], coins[(k + 1) % 4]
                    lot.face([(*a, z), (*b, z), (*b, z + 0.8), (*a, z + 0.8)],
                             [(0, 1), (1, 1), (1, 0), (0, 0)], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)])
                lot.face([(*a, z + 0.8) for a in coins], [(0, 0), (1, 0), (1, 1), (0, 1)],
                         [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)])
                ecart -= 0.95
    a = np.array(lot.v)
    scene.maillage("PAILLE", monde(a[:, 0], a[:, 1], a[:, 2]), lot.uv, lot.t,
                   scene.materiau("paille", tex.paille(), ambient=0.3, diffuse=0.45))


def portiques(scene, monde, centre, s, profil, demi, depart, arrivee, solides):
    """Ligne en damier et arche au départ et à l'arrivée. depart, arrivee : abscisses le long de l'axe."""
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    damier = scene.materiau("damier", tex.damier(), ambient=0.5, diffuse=0.25, emissif=0.1)
    poteau = scene.materiau("poteau", tex.damier(), ambient=0.5, diffuse=0.25)
    large = demi + 0.7

    def panneau(prefixe, coins, uv, mat):
        a = np.array(coins, float)
        scene.maillage(prefixe, monde(a[:, 0], a[:, 1], a[:, 2]), uv, [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)],
                       mat, np.tile(np.array([0, 1, 0], "f4"), (4, 1)))

    for texte, couleur, a_s in (("DÉPART", (22, 140, 60), depart), ("ARRIVÉE", (200, 35, 35), arrivee)):
        i = int(np.clip(np.searchsorted(s, a_s), 0, len(centre) - 1))
        c, u, v, z = centre[i], d[i], droite[i], profil[i]
        # ligne au sol : suit le bombé et la pente de la chaussée
        pos, uvs, tri = [], [], []
        for k, long in enumerate((-0.8, 0.0, 0.8)):
            h = float(np.interp(s[i] + long, s, profil))
            for j, lat in enumerate((-demi, 0.0, demi)):
                q = c + u * long + v * lat
                pos.append((q[0], q[1], h + (0.06 if j == 1 else 0.04)))
                uvs.append((j / 2, k / 2))
        for k in (0, 1):
            for j in (0, 1):
                n = k * 3 + j
                tri += [(n, n + 3, n + 1), (n + 1, n + 3, n + 4)]
        a = np.array(pos)
        p = monde(a[:, 0], a[:, 1], a[:, 2])
        scene.maillage("LIGNE", p, uvs, vers_le_haut(p, np.array(tri)), damier,
                       np.tile(np.array([0, 1, 0], "f4"), (len(a), 1)))
        # poteaux
        for cote in (-1, 1):
            m = c + v * cote * large
            carre = [m + u * a + v * b for a, b in ((-0.12, -0.12), (0.12, -0.12), (0.12, 0.12), (-0.12, 0.12))]
            solides.prisme(carre, z - 0.4, z + 5.4)
            for k in range(4):
                p0, p1 = carre[k], carre[(k + 1) % 4]
                panneau("ARCHE", [(*p0, z - 0.4), (*p1, z - 0.4), (*p1, z + 5.4), (*p0, z + 5.4)],
                        [(0, 4), (0.12, 4), (0.12, 0), (0, 0)], poteau)
        # banderole : une face par sens, pour que le texte se lise toujours à l'endroit
        mat = scene.materiau(f"banderole_{couleur[0]}", tex.banderole(texte, couleur), ambient=0.55,
                             diffuse=0.2, emissif=0.15)
        for sens in (1, -1):
            g, dr = c - v * sens * large - u * sens * 0.14, c + v * sens * large - u * sens * 0.14
            panneau("ARCHE", [(*g, z + 4.4), (*dr, z + 4.4), (*dr, z + 5.4), (*g, z + 5.4)],
                    [(0, 1), (1, 1), (1, 0), (0, 0)], mat)


def glissieres(scene, monde, centre, profil, devers, demi, couvert, sol, exclu, solides):
    """Glissières en acier là où le terrain plonge à côté de la route, balises blanches ailleurs."""
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    n = len(centre)
    rail, bornes = Lot(), Lot()
    cube = [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)]
    L = demi + 0.9
    hors_ouvrage = ~binary_dilation(couvert, iterations=8)

    def point(i, cote, ecart):
        q = centre[i] + droite[i] * cote * ecart
        return q, float(profil[i] + devers[i] * cote * ecart) - 0.05

    def poteau(lot, i, cote, ecart, bas, haut, largeur, uv):
        q, z = point(i, cote, ecart)
        c = [q + d[i] * a + droite[i] * b for a, b in ((-largeur, -largeur), (largeur, -largeur),
                                                       (largeur, largeur), (-largeur, largeur))]
        for k in range(4):
            a, b = c[k], c[(k + 1) % 4]
            lot.face([(*a, z + bas), (*b, z + bas), (*b, z + haut), (*a, z + haut)], uv, cube)
        lot.face([(*p, z + haut) for p in c], uv, cube)

    for cote in (-1, 1):
        loin = centre + droite * cote * (demi + 5)
        chute = (profil - sol(loin) > 2.5) & hors_ouvrage
        chute = binary_closing(np.pad(chute, 15), iterations=10)[15:-15] & hors_ouvrage
        if exclu is not None:
            chute &= ~exclu[cote]
        groupe, nb = label(chute)
        for g in range(1, nb + 1):
            ids = np.flatnonzero(groupe == g)
            if len(ids) < 25:
                chute[ids] = False
                continue
            ids = ids[::2]
            ligne = [point(i, cote, L - 0.05) for i in ids]
            solides.ligne(np.array([q for q, _ in ligne]), np.array([z for _, z in ligne]), -0.8, 1.1, centre[ids])
            for k in range(len(ids) - 1):
                (qa, za), (qb, zb) = point(ids[k], cote, L - 0.05), point(ids[k + 1], cote, L - 0.05)
                (ra, _), (rb, _) = point(ids[k], cote, L + 0.05), point(ids[k + 1], cote, L + 0.05)
                rail.face([(*qa, za + 0.52), (*qb, zb + 0.52), (*qb, zb + 0.9), (*qa, za + 0.9)],
                          [(0, 1), (1, 1), (1, 0), (0, 0)], cube)
                rail.face([(*ra, za + 0.52), (*rb, zb + 0.52), (*rb, zb + 0.9), (*ra, za + 0.9)],
                          [(0, 1), (1, 1), (1, 0), (0, 0)], cube)
                rail.face([(*qa, za + 0.9), (*qb, zb + 0.9), (*rb, zb + 0.9), (*ra, za + 0.9)],
                          [(0, 0.5)] * 4, cube)
                if k % 2 == 0:
                    poteau(rail, ids[k], cote, L + 0.14, -0.6, 0.9, 0.06, [(0.5, 0.5)] * 4)
        # balises : tous les 50 m, sauf devant les glissières
        for i in range(25, n - 5, 50):
            if not chute[max(i - 10, 0):i + 10].any() and hors_ouvrage[i]:
                poteau(bornes, i, cote, demi + 1.0, -0.4, 0.95, 0.055, [(0, 1), (1, 1), (1, 0), (0, 0)])
    for lot, prefixe, mat in ((rail, "GLISSIERE", scene.materiau("glissiere", tex.glissiere(), ambient=0.3, diffuse=0.5)),
                              (bornes, "BALISE", scene.materiau("balise", tex.balise(), ambient=0.32, diffuse=0.5))):
        if lot.v:
            a = np.array(lot.v)
            scene.maillage(prefixe, monde(a[:, 0], a[:, 1], a[:, 2]), lot.uv, lot.t, mat)


def panneaux(scene, monde, prefixe, pts, mats):
    """pts : (est, nord, altitude, largeur, hauteur, sorte). Deux plans croisés par plante."""
    if not len(pts):
        return
    pts = np.array(pts)
    rng = np.random.default_rng(5)
    cles = np.c_[pts[:, :2] // 200, pts[:, 5]].astype(int)
    for cle in np.unique(cles, axis=0):
        lot = Lot()
        for x, n, z, w, h, _ in pts[(cles == cle).all(1)]:
            angle = rng.uniform(0, math.pi)
            for a in (angle, angle + math.pi / 2):
                dx, dn = math.cos(a) * w / 2, math.sin(a) * w / 2
                lot.face([(x - dx, n - dn, z), (x + dx, n + dn, z), (x + dx, n + dn, z + h), (x - dx, n - dn, z + h)],
                         [(0, 1), (1, 1), (1, 0.01), (0, 0.01)], [(0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)])
        a = np.array(lot.v)
        scene.maillage(prefixe, monde(a[:, 0], a[:, 1], a[:, 2]), lot.uv, lot.t, mats[cle[2]],
                       np.tile(np.array([0, 1, 0], "f4"), (len(a), 1)))


def semis(rng, box, pas, arbre_route, dmin, dmax):
    lots = [np.empty((0, 2))]
    for a in quadrillage(np.arange(box[0] + 2, box[2] - 2, pas), np.arange(box[1] + 2, box[3] - 2, pas),
                         arbre_route, dmax + pas):
        a = a + rng.uniform(-pas * 0.4, pas * 0.4, a.shape)
        d = arbre_route.query(a)[0]
        lots.append(a[(d >= dmin) & (d < dmax)])
    return np.vstack(lots)


def hors_maisons(a, empreintes):
    garde = np.ones(len(a), bool)
    if len(a):
        points = cKDTree(a)
        for poly in empreintes:
            c = (poly.max(0) + poly.min(0)) / 2
            ids = np.array(points.query_ball_point(c, np.linalg.norm(poly.max(0) - poly.min(0)) / 2 + 0.1), int)
            if len(ids):
                garde[ids[dans_polygone(a[ids, 0], a[ids, 1], poly)]] = False
    return a[garde]


def vegetation(scene, monde, box, arbre_route, demi, mnt, mns, sol, empreintes, centre,
               distance, degagements, marge):
    def degage(a):
        """Retire les plantes des zones déclarées sans arbres."""
        if not degagements or not len(a):
            return a
        le_long = distance[arbre_route.query(a)[1]]
        garde = np.ones(len(a), bool)
        for z in degagements:
            garde &= ~((le_long >= z["de"]) & (le_long <= z["a"]) & (arbre_route.query(a)[0] < 25))
        return a[garde]

    rng = np.random.default_rng(3)

    def mat(nom, image):
        return scene.materiau(nom, image, "ksPerPixelAT", 1, 0.3, 0.4)

    # (ressource, part dans la forêt)
    essences = [("arbre_island_tree_01", 0.4), ("arbre_island_tree_02", 0.2),
                ("arbre_tree_small_02", 0.28), ("arbre_fir_sapling_medium", 0.12)]
    images = [tex.plante(n, 3, i) for i, (n, _) in enumerate(essences)]
    mats = [mat(n, img) for (n, _), (img, _) in zip(essences, images)]
    ratios = [r for _, r in images]
    img_buisson, ratio_buisson = tex.plante("buisson_searsia_lucida", 3, 9)
    mat_buisson = mat("buisson", img_buisson)
    mats_touffe = [mat(f"touffe_{k}", tex.touffe(20 + k)) for k in range(2)]

    def hauteur(a):
        """Hauteur de la végétation : la plus grande des 3 x 3 mètres autour du point."""
        r = (box[3] - a[:, 1]).astype(int)
        c = (a[:, 0] - box[0]).astype(int)
        h = np.zeros(len(a), "f4")
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                rr, cc = np.clip(r + dr, 0, mnt.h - 1), np.clip(c + dc, 0, mnt.w - 1)
                h = np.maximum(h, np.clip(mns.pixels(rr, cc) - mnt.pixels(rr, cc), 0, 25))
        return h

    arbres = []
    for pas, dmin, dmax in ((3.0, demi + 2.4, 45), (5.0, 45, 110), (7.0, 110, marge - 4)):  # marge : largeur du paysage
        a = degage(hors_maisons(semis(rng, box, pas, arbre_route, dmin, dmax), empreintes))
        h = hauteur(a)
        a, h = a[h > 2.5], h[h > 2.5]
        if not len(a):
            continue
        z = sol(a) - 0.25
        sortes = rng.choice(len(essences), len(a), p=[p for _, p in essences])
        for (x, n), h_, z_, k in zip(a, h, z, sortes):
            h_ = float(np.clip(h_ * rng.uniform(0.9, 1.2), 3, 20))
            w = float(np.clip(h_ * ratios[k], pas * 1.25, pas * 2.2))
            arbres.append((x, n, z_, w, h_, k))
    # le long de la route : de vrais arbres en volume ; plus loin, des plans croisés
    if arbres:
        pts = np.array([(a[0], a[1]) for a in arbres])
        proche = arbre_route.query(pts)[0] < demi + 6
        arbres_3d.arbres_3d(scene, monde, [a for a, p in zip(arbres, proche) if p], [img for img, _ in images],
                            [n == "arbre_fir_sapling_medium" for n, _ in essences])
        arbres = [a for a, p in zip(arbres, proche) if not p]
    panneaux(scene, monde, "ARBRE", arbres, mats)

    # broussailles : végétation basse mesurée au LiDAR, plus le pied des arbres en lisière
    a = degage(hors_maisons(semis(rng, box, 2.4, arbre_route, demi + 1.4, 40), empreintes))
    h = hauteur(a)
    garde = ((h > 0.5) & (h <= 2.5)) | ((h > 2.5) & (rng.random(len(a)) < 0.4))
    a, h = a[garde], h[garde]
    z = sol(a) - 0.15
    buissons = []
    for (x, n), h_, z_ in zip(a, h, z):
        taille = float(np.clip(h_, 0.7, 2.0) * rng.uniform(0.7, 1.2))
        buissons.append((x, n, z_, taille * max(ratio_buisson, 1) * 1.3, taille, 0))
    panneaux(scene, monde, "BUISSON", buissons, [mat_buisson])

    # herbe en volume le long de la route
    d = np.gradient(centre, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    droite = np.c_[d[:, 1], -d[:, 0]]
    lots = []
    for _ in range(5 if len(centre) < 5000 else 2):  # longues routes : moins d'herbe
        for cote in (-1, 1):
            ecart = demi + 0.25 + rng.random(len(centre)) ** 1.7 * 3.5
            lots.append(centre + droite * (cote * ecart)[:, None] + d * rng.uniform(-0.5, 0.5, (len(centre), 1)))
    a = np.vstack(lots)
    dist = arbre_route.query(a)[0]
    a = hors_maisons(a[dist > demi + 0.2], empreintes)
    z = sol(a) - 0.05
    dist = arbre_route.query(a)[0]
    touffes = []
    for (x, n), z_, r in zip(a, z, dist):
        taille = float(rng.uniform(0.16, 0.34) + min(max(r - demi - 0.8, 0), 2) * 0.12)
        touffes.append((x, n, z_, taille * 2.1, taille, int(rng.integers(2))))
    panneaux(scene, monde, "HERBE", touffes, mats_touffe)
    print(f"      {len(empreintes)} bâtiments, {len(arbres)} arbres, {len(buissons)} buissons, "
          f"{len(touffes)} touffes d'herbe")
