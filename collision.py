"""Collisions, à la manière des pistes d'Assetto Corsa : des parois verticales à une seule face, tournée vers la voiture.
Pas de blocs fermés, pas de dessus, pas de faces superposées : tout cela fait éjecter la voiture.
Le décor visible n'a aucune collision ; chaque obstacle a ses parois, invisibles."""
import numpy as np

import textures as tex


class Solides:
    def __init__(self):
        self.parois = []  # (4 sommets (x, nord, altitude), point côté voiture (x, nord))

    def ligne(self, q, z, bas, haut, vers):
        """Paroi le long de la ligne q (n, 2), de z + bas à z + haut, face tournée vers les points `vers` (n, 2)."""
        q, vers = np.asarray(q, float), np.asarray(vers, float)
        for k in range(len(q) - 1):
            coins = np.array([(*q[k], z[k] + bas), (*q[k + 1], z[k + 1] + bas),
                              (*q[k + 1], z[k + 1] + haut), (*q[k], z[k] + haut)])
            self.parois.append((coins, (vers[k] + vers[k + 1]) / 2))

    def prisme(self, quad, bas, haut):
        """Quatre parois verticales tournées vers l'extérieur d'un quadrilatère (maison, botte de paille, poteau)."""
        quad = np.asarray(quad, float)
        bas, haut = np.broadcast_to(bas, 4), np.broadcast_to(haut, 4)
        centre = quad.mean(0)
        for k in range(4):
            a, b = quad[k], quad[(k + 1) % 4]
            coins = np.array([(*a, bas[k]), (*b, bas[(k + 1) % 4]), (*b, haut[(k + 1) % 4]), (*a, haut[k])])
            milieu = (a + b) / 2
            dehors = milieu - centre
            self.parois.append((coins, milieu + dehors / max(np.hypot(*dehors), 1e-6)))

    def ecrire(self, scene, monde):
        if not self.parois:
            return
        coins = np.array([c for c, _ in self.parois])  # (m, 4, 3)
        vers = np.array([v for _, v in self.parois])  # (m, 2)
        m = len(coins)
        pos = monde(coins[:, :, 0].ravel(), coins[:, :, 1].ravel(), coins[:, :, 2].ravel()).reshape(m, 4, 3)
        ref = monde(vers[:, 0], vers[:, 1], coins[:, :, 2].mean(1))
        if scene.chaussee:  # jamais de paroi sur une chaussée
            arbre, demi = scene.chaussee
            d = arbre.query(pos[:, :, [0, 2]].reshape(-1, 2))[0].reshape(m, 4).min(1)
            garde = d > demi + 0.05
            pos, ref, m = pos[garde], ref[garde], int(garde.sum())
        if not m:
            return
        # chaque paroi regarde la voiture : on retourne celles dont la normale tourne le dos au point de référence
        normale = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
        flip = (normale * (ref - pos.mean(1))).sum(1) < 0
        base = np.arange(m)[:, None] * 4
        t1 = base + np.array([0, 1, 2])
        t2 = base + np.array([0, 2, 3])
        t1[flip] = base[flip] + np.array([0, 2, 1])
        t2[flip] = base[flip] + np.array([0, 3, 2])
        mat = scene.materiau("collision", tex.uni((128, 128, 128)))
        scene.maillage("1WALL", pos.reshape(-1, 3), np.zeros((m * 4, 2)), np.vstack([t1, t2]), mat, visible=False)
