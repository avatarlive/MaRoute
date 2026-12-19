"""Arbres en volume pour le bord de route : un tronc et des paquets de feuilles autour du houppier.
Plus loin, les arbres restent de simples plans croisés (decor.panneaux)."""
import numpy as np

import textures as tex

HAUT = np.array([0.0, 0.0, 1.0])


def _cartes(rng, x, n, z, w, h, conifere):
    """Les paquets de feuilles d'un arbre : sommets (m, 4, 3), normales vers l'extérieur du houppier."""
    nb = int(np.clip(8 + 0.6 * h, 10, 16))
    if conifere:
        hz = rng.uniform(0.22, 0.95, nb)
        ang = rng.uniform(0, 2 * np.pi, nb)
        rayon = 0.5 * w * (1.05 - hz) * rng.uniform(0.55, 1.0, nb)
        pos = np.c_[x + np.cos(ang) * rayon, n + np.sin(ang) * rayon, z + hz * h]
        u = np.c_[np.cos(ang) * 0.8, np.sin(ang) * 0.8, np.full(nb, 0.5)]
    else:
        u = rng.normal(size=(nb, 3))
        u[:, 2] = np.clip(u[:, 2], -0.35, 1.2)
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        rayons = np.array([0.5 * w * 0.8, 0.5 * w * 0.8, 0.26 * h])
        pos = np.array([x, n, z + 0.66 * h]) + u * rayons * rng.uniform(0.55, 1.0, (nb, 1))
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    t1 = np.cross(u, HAUT)
    t1 /= np.maximum(np.linalg.norm(t1, axis=1, keepdims=True), 1e-6)
    t2 = np.cross(u, t1)
    a = rng.uniform(0, np.pi, nb)[:, None]
    r1, r2 = t1 * np.cos(a) + t2 * np.sin(a), -t1 * np.sin(a) + t2 * np.cos(a)
    taille = (np.clip(0.24 * h, 0.8, 2.0) * rng.uniform(0.8, 1.25, nb))[:, None, None] / 2
    coins = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)])
    p = pos[:, None, :] + taille * (coins[None, :, 0:1] * r1[:, None, :] + coins[None, :, 1:2] * r2[:, None, :])
    return p, np.repeat(u[:, None, :], 4, axis=1)


def _tronc(x, n, z, h, cotes=6):
    r0 = float(np.clip(0.014 * h, 0.05, 0.18))
    ang = np.linspace(0, 2 * np.pi, cotes, endpoint=False)
    bas = np.c_[x + np.cos(ang) * r0, n + np.sin(ang) * r0, np.full(cotes, z - 0.25)]
    haut = np.c_[x + np.cos(ang) * r0 * 0.5, n + np.sin(ang) * r0 * 0.5, np.full(cotes, z + 0.42 * h)]
    normale = np.c_[np.cos(ang), np.sin(ang), np.zeros(cotes)]
    return np.vstack([bas, haut]), np.vstack([normale, normale])


def arbres_3d(scene, monde, arbres, images, conifere, graine=7):
    """arbres : (est, nord, altitude, largeur, hauteur, essence). images : une image PNG par essence."""
    if not len(arbres):
        return
    rng = np.random.default_rng(graine)
    mats = [scene.materiau(f"houppier_{k}", tex.feuillage(img), "ksPerPixelAT", 1, 0.3, 0.45)
            for k, img in enumerate(images)]
    ecorce = scene.materiau("ecorce", tex.ecorce(), ambient=0.3, diffuse=0.45)
    carte = [[] for _ in images]  # par essence : (sommets, normales)
    troncs = []
    for x, n, z, w, h, k in arbres:
        k = int(k)
        p, u = _cartes(rng, x, n, z, w, h, conifere[k])
        carte[k].append((p.reshape(-1, 3), u.reshape(-1, 3)))
        troncs.append(_tronc(x, n, z, h))
    uv_carte = np.array([(0, 1), (1, 1), (1, 0), (0, 0)], float)
    for k, liste in enumerate(carte):
        if not liste:
            continue
        P = np.vstack([p for p, _ in liste])
        N = np.vstack([u for _, u in liste])
        m = len(P) // 4
        base = np.arange(m)[:, None] * 4
        tri = np.vstack([base + (0, 1, 2), base + (0, 2, 3), base + (0, 2, 1), base + (0, 3, 2)]).reshape(-1, 3)
        pos = monde(P[:, 0], P[:, 1], P[:, 2])
        nor = np.c_[N[:, 0], N[:, 2], -N[:, 1]].astype("f4")
        scene.maillage("HOUPPIER", pos, np.tile(uv_carte, (m, 1)), tri, mats[k], nor)
    cotes = 6
    P = np.vstack([p for p, _ in troncs])
    N = np.vstack([u for _, u in troncs])
    nb = len(troncs)
    tri = []
    for t in range(nb):
        o = t * 2 * cotes
        for c in range(cotes):
            a, b = o + c, o + (c + 1) % cotes
            tri += [(a, b, o + cotes + c), (b, o + cotes + (c + 1) % cotes, o + cotes + c)]
    uv = np.tile(np.r_[np.c_[np.arange(cotes) / cotes, np.zeros(cotes)], np.c_[np.arange(cotes) / cotes, np.ones(cotes)]],
                 (nb, 1))
    scene.maillage("TRONC", monde(P[:, 0], P[:, 1], P[:, 2]), uv, np.array(tri), ecorce,
                   np.c_[N[:, 0], N[:, 2], -N[:, 1]].astype("f4"))
