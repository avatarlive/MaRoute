"""Petits outils de géométrie."""
import numpy as np


def normales_sommets(p, tri):
    f = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
    n = np.zeros_like(p)
    for k in range(3):
        np.add.at(n, tri[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def vers_le_haut(pos, tri):
    """Oriente chaque triangle face vers le ciel."""
    a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
    bas = np.cross(b - a, c - a)[:, 1] < 0
    tri[bas] = tri[bas][:, [0, 2, 1]]
    return tri


def oreilles(poly):
    """Triangulation d'un polygone simple (toit d'un bâtiment)."""
    def aire(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    ids = list(range(len(poly)))
    signe = np.sign(sum(aire((0, 0), poly[i - 1], poly[i]) for i in ids)) or 1
    out = []
    while len(ids) > 3:
        for k in range(len(ids)):
            i, j, l = ids[k - 1], ids[k], ids[(k + 1) % len(ids)]
            if aire(poly[i], poly[j], poly[l]) * signe <= 0:
                continue
            if any(all(aire(poly[u], poly[v], poly[m]) * signe >= 0 for u, v in ((i, j), (j, l), (l, i)))
                   for m in ids if m not in (i, j, l)):
                continue
            out.append((i, j, l))
            ids.pop(k)
            break
        else:
            break
    if len(ids) == 3:
        out.append(tuple(ids))
    return out


def dans_polygone(x, y, poly):
    dedans = np.zeros(x.shape, bool)
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, axis=0)):
        if y1 != y2:
            dedans ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return dedans


def quadrillage(xs, ys, arbre_route, dmax, bloc=400):
    """Points (x, y) d'une grille, bloc par bloc, en sautant les blocs à plus de dmax de la route.
    Sans cela, une longue spéciale créerait des dizaines de millions de points inutiles."""
    pas = xs[1] - xs[0] if len(xs) > 1 else bloc
    n = max(int(bloc / pas), 1)
    for i in range(0, len(ys), n):
        for j in range(0, len(xs), n):
            x, y = xs[j:j + n], ys[i:i + n]
            centre = ((x[0] + x[-1]) / 2, (y[0] + y[-1]) / 2)
            rayon = np.hypot(x[-1] - x[0], y[-1] - y[0]) / 2
            if arbre_route.query(centre)[0] - rayon > dmax + 2 * pas:
                continue
            gx, gy = np.meshgrid(x, y)
            yield np.c_[gx.ravel(), gy.ravel()]


class Lot:
    def __init__(self):
        self.v, self.uv, self.t = [], [], []

    def face(self, pts, uv, tri):
        k = len(self.v)
        self.v += pts
        self.uv += uv
        self.t += [tuple(k + i for i in t) for t in tri]
