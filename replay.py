"""Ligne idéale (fast_lane.ai) et caméras de replay."""
import struct

import numpy as np


def ligne_ideale(fichier, points, demi):
    """points : (n, 3) en coordonnées du jeu, le long de l'axe, du départ à la fin."""
    n = len(points)
    pas = np.linalg.norm(np.diff(points, axis=0), axis=1)
    cumul = np.r_[0, np.cumsum(pas)]
    plat = points[:, [0, 2]]
    cap = np.unwrap(np.arctan2(*np.gradient(plat, axis=0).T[::-1]))
    courbure = np.gradient(cap) / np.maximum(np.gradient(cumul), 1e-6)
    courbure = np.convolve(np.pad(courbure, 4, "edge"), np.ones(9) / 9, "valid")
    rayon = 1 / np.maximum(np.abs(courbure), 1 / 3000)
    vitesse = np.minimum(np.sqrt(7.0 * rayon), 45.0)
    for i in range(n - 2, -1, -1):  # freinage
        vitesse[i] = min(vitesse[i], np.sqrt(vitesse[i + 1] ** 2 + 2 * 6.0 * pas[i]))
    for i in range(1, n):  # accélération
        vitesse[i] = min(vitesse[i], np.sqrt(vitesse[i - 1] ** 2 + 2 * 3.5 * pas[i - 1]))
    out = [struct.pack("<4i", 7, n, 0, 0)]
    for i, p in enumerate(points):
        out.append(struct.pack("<4fi", *p, cumul[i], i))
    out.append(struct.pack("<i", n))
    pente = np.gradient(points[:, 1]) / np.maximum(np.gradient(cumul), 1e-6)
    for i in range(n):
        freine = i + 1 < n and vitesse[i + 1] < vitesse[i] - 0.05
        av = points[min(i + 1, n - 1)] - points[max(i - 1, 0)]
        av = av / max(np.linalg.norm(av), 1e-9)
        out.append(struct.pack("<18f", vitesse[i], 0 if freine else 1, 1 if freine else 0, 0, rayon[i],
                               demi, demi, 0, -1 if courbure[i] < 0 else 1, 0, 1, 0,
                               pas[min(i, n - 2)], *av, 0, pente[i]))
    out.append(struct.pack("<i", 0))
    fichier.write_bytes(b"".join(out))


def cameras(fichier, points, demi, couvert, terrain, ecart=85.0):
    """Une caméra de bord de route tous les ~85 m, qui suit la voiture."""
    cumul = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    total = cumul[-1]
    nb = max(1, round(total / ecart))
    blocs = [f"[HEADER]\nVERSION=3\nCAMERA_COUNT={nb}\nSET_NAME=MaRoute\n"]
    for k in range(nb):
        debut, fin = total * k / nb, total * (k + 1) / nb
        i = int(np.searchsorted(cumul, debut + (fin - debut) * 0.65))
        i = min(max(i, 1), len(points) - 2)
        av = points[i + 1] - points[i - 1]
        av[1] = 0
        av /= max(np.linalg.norm(av), 1e-9)
        cote = np.array([-av[2], 0, av[0]]) * (1 if k % 2 else -1)
        if couvert[i]:  # dans un tunnel : accrochée en haut de la paroi
            pos = points[i] + cote * (demi + 0.2) + (0, 2.8, 0)
        else:  # jamais sous le talus
            pos = points[i] + cote * (demi + 1.2) + (0, 1.6 + (k % 3) * 0.5, 0)
            pos[1] = max(pos[1], terrain(pos[0], pos[2]) + 1.2)
        vise = points[int(np.searchsorted(cumul, debut + (fin - debut) * 0.3))] + (0, 0.7, 0) - pos
        vise /= max(np.linalg.norm(vise), 1e-9)
        haut = np.array([0, 1.0, 0]) - vise * vise[1]
        haut /= np.linalg.norm(haut)
        v3 = lambda v: " ,".join(f"{x:.4f}" for x in v)
        blocs.append(f"""[CAMERA_{k}]
NAME=bord_{k}
POSITION={v3(pos)}
FORWARD={v3(vise)}
UP={v3(haut)}
MIN_FOV=24
MAX_FOV=58
IN_POINT={debut / total:.6f}
OUT_POINT={fin / total:.6f}
SHADOW_SPLIT0=1.8
SHADOW_SPLIT1=20
SHADOW_SPLIT2=180
NEAR_PLANE=0.1
FAR_PLANE=5000
MIN_EXPOSURE=0
MAX_EXPOSURE=10000
DOF_FACTOR=10
DOF_RANGE=10000
DOF_FOCUS=0
DOF_MANUAL=0
SPLINE=
SPLINE_ROTATION=0
FOV_GAMMA=0
SPLINE_ANIMATION_LENGTH=15
IS_FIXED=0
""")
    fichier.write_text("\n".join(blocs))
