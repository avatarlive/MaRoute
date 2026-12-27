"""État de la chaussée : les déformations de quelques centimètres que le relevé laser (1 point par mètre) ne voit pas.
Elles sont simulées, pas relevées sur la vraie route : bruit dosé selon la norme ISO 8608 (route moyenne), indépendant
en partie d'un côté à l'autre (la voiture prend du roulis), plus quelques trous et affaissements."""
import numpy as np

RUGOSITE = 128e-6   # m³ à 0,1 cycle/m : limite entre les classes B et C de la norme
PAS = 0.25          # mètres


class Revetement:
    def __init__(self, longueur, force=1.0, graine=23):
        rng = np.random.default_rng(graine)
        self.s = np.arange(0, longueur + 1, PAS)
        frequences = np.linspace(1 / 30, 1 / 2.5, 300)  # longueurs d'onde de 30 m à 2,5 m
        amplitudes = np.sqrt(2 * RUGOSITE * (frequences / 0.1) ** -2 * (frequences[1] - frequences[0]))

        def bruit():
            z = np.zeros_like(self.s)
            for f, a, phase in zip(frequences, amplitudes, rng.uniform(0, 2 * np.pi, len(frequences))):
                z += a * np.cos(2 * np.pi * f * self.s + phase)
            return z

        commun = bruit()
        self.cotes = [force * (commun + bruit()) / np.sqrt(2) for _ in range(2)]  # gauche, droite
        self.trous = []  # (abscisse, côté -1 ou 1, longueur)
        x = rng.uniform(60, 150)
        while x < longueur - 60 and force > 0:
            k = int(rng.integers(2))
            profondeur, long = rng.uniform(0.02, 0.04), rng.uniform(1.5, 3.5)
            u = (self.s - x) / (long / 2)
            self.cotes[k] -= force * profondeur * np.where(np.abs(u) < 1, np.cos(u * np.pi / 2) ** 2, 0)
            self.trous.append((float(x), 2 * k - 1, float(long)))
            x += rng.uniform(50, 180)

    def __call__(self, s, t):
        """Écart de hauteur à l'abscisse s, à la position latérale t (-1 bord gauche, 1 bord droit).
        Nul aux deux bords, pour rester raccordé au terrain."""
        s, t = np.broadcast_arrays(np.asarray(s, float), np.asarray(t, float))
        g, d = (np.interp(s, self.s, c) for c in self.cotes)
        milieu = (g + d) / 2
        t = np.clip(t, -1, 1)
        return np.where(t < -0.5, g * (t + 1) * 2,
                        np.where(t < 0, g + (milieu - g) * (t + 0.5) * 2,
                                 np.where(t < 0.5, milieu + (d - milieu) * t * 2, d * (1 - t) * 2)))
