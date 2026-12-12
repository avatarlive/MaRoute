"""Retrouve seul le tracé d'une spéciale à partir d'une capture de carte.

1. lit les noms de lieux écrits sur la carte pour la situer ;
2. repère la ligne de couleur du parcours ;
3. cale la capture sur les routes de l'IGN, puis suit ces routes le long de la ligne.

Essai : python tracer_image.py capture.png
"""
import json
import math
import re
import sys
import unicodedata
import urllib.parse

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, find_objects, label
from scipy.optimize import minimize
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

import donnees

R = 6378137.0


class CalageImpossible(RuntimeError):
    """La carte n'a pas pu être située seule : il faut deux points de l'utilisateur."""


def mercator(lat, lon):
    return np.c_[R * np.radians(lon), R * np.log(np.tan(math.pi / 4 + np.radians(lat) / 2))]


def inverse(m):
    return np.degrees(2 * np.arctan(np.exp(m[:, 1] / R)) - math.pi / 2), np.degrees(m[:, 0] / R)


# ---------- 1. situer la carte grâce aux noms ----------
def simplifier(texte):
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z]+", " ", t).split())


def noms_de_lieux(image):
    import lecture

    bruts, noms = lecture.lignes(image), []
    suites = set()
    for texte, x, y in bruts:
        texte = texte.strip()
        if texte in suites:
            continue
        if texte.endswith("-"):  # nom coupé sur deux lignes
            suite = [b for b in bruts if 0 < b[2] - y < 40 and abs(b[1] - x) < 80]
            if suite:
                suites.add(suite[0][0].strip())
                noms.append((texte + suite[0][0], (x + suite[0][1]) / 2, (y + suite[0][2]) / 2))
            continue
        if re.search(r"\d|^(avenue|rue|route|chemin)\b", texte, re.I) or len(simplifier(texte).replace(" ", "")) < 5:
            continue
        noms.append((texte, x, y))
    return noms[:14]


def geocoder(nom, pres_de=None):
    """Positions des lieux de France portant exactement ce nom."""
    q = dict(q=nom, index="poi", limit=40)
    if pres_de:
        q.update(lat=round(pres_de[0], 3), lon=round(pres_de[1], 3))
    try:
        url = "https://data.geopf.fr/geocodage/search?" + urllib.parse.urlencode(q)
        features = json.loads(donnees.fetch(url, tries=2))["features"]
    except Exception:
        return []
    cible, out = simplifier(nom), []
    for f in features:
        p = f["properties"]
        noms = p.get("name") or []
        categories = " ".join(p.get("category") or [])
        if cible in [simplifier(n) for n in ([noms] if isinstance(noms, str) else noms)] and re.search(
                "habit|commune|administratif|quartier", categories):
            lon, lat = f["geometry"]["coordinates"]
            out.append((lat, lon))
    return out


def hypotheses(noms, dire):
    """Calages possibles [(nb de noms d'accord, echelle, tx, ty)], les meilleurs d'abord."""
    dire(f"{len(noms)} noms lus sur la carte, je les situe")
    candidats = [set(geocoder(n)) for n, _, _ in noms]
    # les noms rares servent d'ancres : on recherche les autres autour d'eux
    ancres = sorted((len(c), -len(n), k) for k, (c, (n, _, _)) in enumerate(zip(candidats, noms)) if 0 < len(c) <= 4)
    for _, _, k in ancres[:3]:
        for point in list(candidats[k]):
            for j, (nom, _, _) in enumerate(noms):
                if j != k:
                    candidats[j] |= set(geocoder(nom, point))
    sols = [mercator(*np.array(sorted(c)).T) if c else np.zeros((0, 2)) for c in candidats]
    px = np.array([(x, -y) for _, x, y in noms], float)
    trouves = []
    ordre = sorted(range(len(noms)), key=lambda k: len(sols[k]) or 999)
    for i in ordre[:6]:
        for j in range(len(noms)):
            d_px = px[j] - px[i]
            if j == i or np.linalg.norm(d_px) < 90 or not len(sols[i]) or not len(sols[j]):
                continue
            d = sols[j][None, :, :] - sols[i][:, None, :]
            echelle = np.linalg.norm(d, axis=2) / np.linalg.norm(d_px)
            angle = np.angle(np.exp(1j * (np.arctan2(d[..., 1], d[..., 0]) - math.atan2(d_px[1], d_px[0]))))
            for a, b in zip(*np.nonzero((echelle > 1) & (echelle < 80) & (np.abs(angle) < 0.2))):
                s = echelle[a, b]
                t = (sols[i][a] + sols[j][b]) / 2 - (px[i] + px[j]) / 2 * s
                tolerance = max(700, 45 * s)
                accords = []
                for k in range(len(noms)):
                    if len(sols[k]):
                        e = np.linalg.norm(sols[k] - (t + px[k] * s), axis=1)
                        if e.min() < tolerance:
                            accords.append((k, int(e.argmin()), e.min()))
                trouves.append((len(accords), -sum(x[2] for x in accords) / len(accords), accords))
    trouves.sort(key=lambda x: (x[0], x[1]), reverse=True)
    out = []
    for n, _, accords in trouves:
        A = np.array([row for k, _, _ in accords for row in ((px[k][0], 1, 0), (px[k][1], 0, 1))])
        b = np.array([v for k, c, _ in accords for v in sols[k][c]])
        s, tx, ty = np.linalg.lstsq(A, b, rcond=None)[0]
        if s > 0 and all(abs(tx - o[2]) + abs(ty - o[3]) > 1500 for o in out):
            out.append((n, s, tx, ty))
        if len(out) == 3 or (out and n < out[0][0]):
            break
    return out


# ---------- 2. la ligne du parcours ----------
def masque_ligne(a):
    """Pixels de la ligne du parcours : couleur vive dominante, hors orange et jaune des grandes routes."""
    maxi, mini = a.max(2), a.min(2)
    vif = (maxi - mini > 95) & (maxi > 110)
    hsv = np.array(Image.fromarray(a.astype("uint8")).convert("HSV")).astype(int)
    teinte = hsv[..., 0] * 360 // 256
    candidats = vif & ~((teinte > 18) & (teinte < 75))
    if candidats.sum() < 200:
        raise RuntimeError("Je ne vois pas de ligne de parcours en couleur sur cette image.")
    histo = np.bincount(teinte[candidats] % 360, minlength=360)
    dominante = int(np.convolve(np.r_[histo[-12:], histo, histo[:12]], np.ones(15), "same")[12:-12].argmax())
    ecart = np.abs((teinte - dominante + 180) % 360 - 180)
    masque = (ecart <= 14) & (maxi - mini > 70) & (maxi > 110)
    # retire les étiquettes et pastilles pleines, et les poussières
    etiquettes, _ = label(masque, structure=np.ones((3, 3)))
    for k, boite in enumerate(find_objects(etiquettes), 1):
        bloc = etiquettes[boite] == k
        h, l = bloc.shape
        if bloc.sum() < 25 or (min(h, l) > 9 and max(h, l) < 90 and bloc.mean() > 0.42):
            etiquettes[boite][bloc] = 0
    return etiquettes > 0


# ---------- 3. calage fin et réseau routier ----------
def routes(sud, ouest, nord, est):
    """Tronçons carrossables de la BD TOPO, en coordonnées Mercator."""
    troncons, debut = [], 0
    while True:
        q = dict(SERVICE="WFS", VERSION="2.0.0", REQUEST="GetFeature", TYPENAMES="BDTOPO_V3:troncon_de_route",
                 OUTPUTFORMAT="application/json", SRSNAME="EPSG:2154", COUNT=5000, STARTINDEX=debut,
                 BBOX=f"{sud:.4f},{ouest:.4f},{nord:.4f},{est:.4f},urn:ogc:def:crs:EPSG::4326")
        f = json.loads(donnees.fetch("https://data.geopf.fr/wfs/ows?" + urllib.parse.urlencode(q)))["features"]
        for x in f:
            if x["properties"].get("nature") in ("Sentier", "Piste cyclable", "Escalier", "Bac ou liaison maritime"):
                continue
            c = np.array(x["geometry"]["coordinates"])[:, :2]
            troncons.append(mercator(*donnees.lambert93_inverse(c[:, 0], c[:, 1])))
        if len(f) < 5000:
            return troncons
        debut += 5000
        if debut > 40000:
            raise CalageImpossible("La carte couvre une zone trop grande.")


def densifier(c, pas):
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    t = np.linspace(0, s[-1], max(2, int(s[-1] / pas) + 1))
    return np.c_[np.interp(t, s, c[:, 0]), np.interp(t, s, c[:, 1])]


def caler(pixels, taille_image, s0, tx0, ty0):
    """Ajuste (échelle, tx, ty) pour que la ligne tombe sur les routes. Renvoie aussi l'erreur et les routes."""
    coins = np.array([[tx0, ty0], [tx0 + taille_image[0] * s0, ty0 - taille_image[1] * s0]])
    lat, lon = inverse(coins)
    if np.ptp(lat) > 0.4 or np.ptp(lon) > 0.55:
        raise CalageImpossible("La carte couvre une zone trop grande.")
    troncons = routes(lat.min() - 0.012, lon.min() - 0.015, lat.max() + 0.012, lon.max() + 0.015)
    if not troncons:
        raise CalageImpossible("Aucune route IGN à cet endroit.")
    tous = np.vstack(troncons)
    pas = 5.0
    mini = tous.min(0) - 300
    taille = ((tous.max(0) + 300 - mini) / pas).astype(int) + 1
    grille = Image.new("1", (int(taille[0]), int(taille[1])), 0)
    dessin = ImageDraw.Draw(grille)
    for c in troncons:
        dessin.line([tuple(p) for p in (c - mini) / pas], fill=1)
    ecart = np.minimum(distance_transform_edt(~np.array(grille)) * pas, 40).astype("f4")
    haut, large = ecart.shape

    def cases(x, y):
        return (np.clip(((y - mini[1]) / pas).astype(int), 0, haut - 1),
                np.clip(((x - mini[0]) / pas).astype(int), 0, large - 1))

    def cout(p, pts):
        s, tx, ty = p
        return float(ecart[cases(tx + pts[:, 0] * s, ty - pts[:, 1] * s)].mean())

    centre = pixels.mean(0)
    cx, cy = tx0 + centre[0] * s0, ty0 - centre[1] * s0
    echantillon = pixels[::max(1, len(pixels) // 350)]
    decalages = np.arange(-900, 901, 35.0)
    dx, dy = (g.ravel() for g in np.meshgrid(decalages, decalages))
    meilleurs = []
    for s in s0 * np.linspace(0.84, 1.16, 97):  # tous les décalages d'un coup pour chaque échelle
        rel = (echantillon - centre) * s * (1, -1)
        notes = sum(ecart[cases(cx + rel[i::4, 0][:, None] + dx, cy + rel[i::4, 1][:, None] + dy)].sum(0)
                    for i in range(4)) / len(echantillon)
        k = int(notes.argmin())
        meilleurs.append((float(notes[k]), (s, cx + dx[k] - centre[0] * s, cy + dy[k] + centre[1] * s)))
    res = min((minimize(cout, p, args=(pixels,), method="Nelder-Mead", options={
        "xatol": 0.01, "fatol": 0.001, "maxiter": 1500,
        "initial_simplex": [p, (p[0] * 1.005, p[1], p[2]), (p[0], p[1] + 15, p[2]), (p[0], p[1], p[2] + 15)]})
        for _, p in sorted(meilleurs)[:5]), key=lambda r: r.fun)
    return res.x, float(res.fun), troncons


class Reseau:
    """Graphe des routes autour de la carte, avec la distance de chaque route à la ligne du parcours."""

    def __init__(self, troncons, ligne, echelle_sol):
        self.ligne = cKDTree(ligne)
        self.echelle = echelle_sol  # mètres réels par unité Mercator
        index, noeuds, aretes = {}, [], []

        def noeud(p):
            k = (round(p[0] / 1.5), round(p[1] / 1.5))
            if k not in index:
                index[k] = len(noeuds)
                noeuds.append(p)
            return index[k]

        for c in troncons:
            ids = [noeud(p) for p in densifier(c, 14)]
            aretes += [(min(i, j), max(i, j)) for i, j in zip(ids, ids[1:]) if i != j]
        self.noeuds = np.array(noeuds)
        self.aretes = np.unique(np.array(aretes), axis=0)
        a, b = self.noeuds[self.aretes[:, 0]], self.noeuds[self.aretes[:, 1]]
        self.longueurs = np.linalg.norm(a - b, axis=1)
        self.ecarts = self.ligne.query((a + b) / 2)[0]
        self.proches = cKDTree(self.noeuds)

    def graphe(self, poids, choisies=None):
        e = self.aretes if choisies is None else self.aretes[choisies]
        p = poids if choisies is None else poids[choisies]
        n = len(self.noeuds)
        return csr_matrix((np.r_[p, p], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n))

    @staticmethod
    def remonter(pred, depart, arrivee):
        chemin, i = [arrivee], arrivee
        while i != depart:
            i = pred[i]
            if i < 0:
                raise RuntimeError("Aucune route ne relie ces deux points.")
            chemin.append(i)
        return chemin[::-1]

    def parcours_automatique(self, seuil):
        """La suite de routes recouvertes par la ligne, d'un bout à l'autre."""
        rang = {(int(a), int(b)): k for k, (a, b) in enumerate(self.aretes)}
        voisins = {}
        for k in np.flatnonzero(self.ecarts < seuil):
            a, b = int(self.aretes[k, 0]), int(self.aretes[k, 1])
            voisins.setdefault(a, set()).add(b)
            voisins.setdefault(b, set()).add(a)
        cle = lambda a, b: rang[(min(a, b), max(a, b))]

        def elaguer():  # retire les petites amorces vers les routes voisines
            for bout in [n for n, v in voisins.items() if len(v) == 1]:
                if len(voisins.get(bout, ())) != 1:
                    continue
                chaine, longueur, precedent, i = [bout], 0.0, None, bout
                while True:
                    suivant = next((v for v in voisins[i] if v != precedent), None)
                    if suivant is None:
                        break
                    longueur += self.longueurs[cle(i, suivant)]
                    precedent, i = i, suivant
                    if len(voisins[i]) != 2:
                        break
                    chaine.append(i)
                if len(voisins[i]) >= 3 and longueur * self.echelle < 130:
                    for n in chaine:
                        for v in voisins.pop(n, ()):
                            voisins[v].discard(n)

        elaguer()
        penalise = self.longueurs * (1 + (self.ecarts / (seuil * 1.2)) ** 3)
        complet = self.graphe(penalise)
        while True:  # raccorde les morceaux séparés par les symboles posés sur la ligne
            actives = [cle(a, b) for a, v in voisins.items() for b in v if a < b]
            if not actives:
                raise CalageImpossible("Aucune route ne suit la ligne.")
            _, groupe = connected_components(self.graphe(self.longueurs, actives), directed=False)
            tailles = {}
            for k in actives:
                g = groupe[self.aretes[k, 0]]
                tailles[g] = tailles.get(g, 0) + self.longueurs[k]
            gros = {g for g, t in tailles.items() if t * self.echelle > 90}
            if len(gros) <= 1:
                break
            meilleur = None
            for bout, v in voisins.items():
                if len(v) != 1 or groupe[bout] not in gros:
                    continue
                dist, pred = dijkstra(complet, indices=bout, return_predecessors=True, limit=9000)
                for n, w in voisins.items():
                    if w and groupe[n] in gros and groupe[n] != groupe[bout] and np.isfinite(dist[n]):
                        if meilleur is None or dist[n] < meilleur[0]:
                            meilleur = (dist[n], self.remonter(pred, bout, n))
            if meilleur is None:
                break
            for a, b in zip(meilleur[1], meilleur[1][1:]):
                voisins.setdefault(a, set()).add(b)
                voisins.setdefault(b, set()).add(a)
        elaguer()
        principal = max(tailles, key=tailles.get)
        choisies = [cle(a, b) for a, v in voisins.items() for b in v if a < b and groupe[a] == principal]
        sous = self.graphe(self.longueurs, choisies)
        bouts = [n for n, v in voisins.items() if len(v) == 1 and groupe[n] == principal]
        if len(bouts) < 2:
            bouts = [int(self.aretes[k, 0]) for k in choisies[::max(1, len(choisies) // 40)]]
        meilleur = None
        for b in bouts[:80]:
            dist, pred = dijkstra(sous, indices=b, return_predecessors=True)
            loin = max((x for x in bouts if np.isfinite(dist[x])), key=lambda x: dist[x])
            if meilleur is None or dist[loin] > meilleur[0]:
                meilleur = (dist[loin], self.remonter(pred, b, loin))
        return self.noeuds[meilleur[1]]

    def relier(self, points):
        """Parcours passant par les points (Mercator), en préférant les routes proches de la ligne."""
        graphe = self.graphe(self.longueurs * (1 + np.minimum((self.ecarts / 60) ** 2, 3)))
        ids = [int(self.proches.query(p)[1]) for p in points]
        chemin = [ids[0]]
        for a, b in zip(ids, ids[1:]):
            if a != b:
                chemin += self.remonter(dijkstra(graphe, indices=a, return_predecessors=True)[1], a, b)[1:]
        propre = []
        for i in chemin:  # supprime les allers-retours dans les impasses
            if len(propre) > 1 and propre[-2] == i:
                propre.pop()
            elif not propre or propre[-1] != i:
                propre.append(i)
        return self.noeuds[propre]

    def resultat(self, trace, jalons=None):
        """Forme envoyée à la page : axe, longueur et points d'ajustement."""
        cumul = np.r_[0, np.cumsum(np.linalg.norm(np.diff(trace, axis=0), axis=1))] * self.echelle
        if jalons is None:
            cibles = np.linspace(0, cumul[-1], max(2, int(cumul[-1] / 800) + 1))
            jalons = trace[np.searchsorted(cumul, cibles - 1e-6).clip(0, len(trace) - 1)]
        arbre = cKDTree(trace)
        indices, avant = [], 0
        for p in jalons:
            i = max(avant, int(arbre.query(p)[1]))
            indices.append(i)
            avant = i
        lat, lon = inverse(trace)
        la, lo = inverse(np.asarray(jalons))
        return {"axe": [[round(float(a), 7), round(float(o), 7)] for a, o in zip(lat, lon)],
                "longueur": float(cumul[-1]),
                "jalons": [{"lat": float(a), "lon": float(o), "i": i} for a, o, i in zip(la, lo, indices)]}


def analyser(image, reperes=None, dire=print):
    """image PIL ; reperes facultatifs [(x, y, lat, lon)]. Renvoie (résultat, réseau, contrôle en pixels)."""
    image = image.convert("RGB")
    masque = masque_ligne(np.array(image).astype(int))
    v, u = np.nonzero(masque)
    pixels = np.c_[u, v].astype(float)

    if reperes:
        px = np.array([(x, -y) for x, y, _, _ in reperes], float)
        sol = mercator(np.array([r[2] for r in reperes]), np.array([r[3] for r in reperes]))
        A = np.array([row for p in px for row in ((p[0], 1, 0), (p[1], 0, 1))])
        s, tx, ty = np.linalg.lstsq(A, sol.ravel(), rcond=None)[0]
        essais = [(2, s, tx, ty)] if s > 0 else []
    else:
        essais = hypotheses(noms_de_lieux(image), dire)
    meilleur = None
    for accords, s, tx, ty in essais:
        dire("je superpose la carte aux routes de l'IGN")
        params, erreur, troncons = caler(pixels, image.size, s, tx, ty)
        if meilleur is None or erreur < meilleur[0]:
            meilleur = (erreur, params, troncons)
        if erreur < 13 and accords >= 3:
            break
    if meilleur is None or meilleur[0] > 19:
        raise CalageImpossible("Je n'arrive pas à situer cette carte tout seul.")
    erreur, (s, tx, ty), troncons = meilleur

    dire("je suis la route")
    echelle = math.cos(math.radians(float(inverse(np.array([[tx, ty]]))[0][0])))
    en_sol = np.c_[tx + pixels[:, 0] * s, ty - pixels[:, 1] * s]
    reseau = Reseau(troncons, en_sol, echelle)
    seuil = max(18.0, 2.6 * s)
    trace = reseau.parcours_automatique(seuil)
    resultat = reseau.resultat(trace)
    # part de la ligne effectivement suivie
    suivi = cKDTree(densifier(trace, 10)).query(en_sol[::5])[0] < seuil * 2
    resultat["suivi"] = round(float(suivi.mean() * 100))
    controle = np.c_[(trace[:, 0] - tx) / s, (ty - trace[:, 1]) / s]
    return resultat, reseau, controle


if __name__ == "__main__":
    img = Image.open(sys.argv[1]).convert("RGB")
    r, _, ctrl = analyser(img)
    print(f"{r['longueur'] / 1000:.2f} km, {r['suivi']} % de la ligne suivie, {len(r['jalons'])} jalons")
    grand = img.resize((img.width * 2, img.height * 2))
    dr = ImageDraw.Draw(grand)
    dr.line([tuple(p) for p in ctrl * 2], fill=(20, 40, 230), width=3)
    for p, c in ((ctrl[0], (0, 180, 0)), (ctrl[-1], (0, 0, 0))):
        dr.ellipse([*(p * 2 - 9), *(p * 2 + 9)], fill=c)
    grand.save("controle.png")
