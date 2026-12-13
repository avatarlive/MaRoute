"""Données gratuites : itinéraire (OSRM, d'après OpenStreetMap), relief, photos, bâtiments, tunnels et ponts (IGN)."""
import hashlib
import io
import json
import math
import pathlib
import time
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image

CACHE = pathlib.Path(__file__).parent / "cache"
AGENT = {"User-Agent": "maroute/0.1"}
IGN = "https://data.geopf.fr/wms-r"


def fichier_cache(url, data=None):
    return CACHE / hashlib.sha1((url + str(data)).encode()).hexdigest()


def ecrire(fichier, octets):
    """Écriture en deux temps : une coupure ne laisse jamais un fichier à moitié écrit."""
    provisoire = fichier.with_name(fichier.name + ".part")
    provisoire.write_bytes(octets)
    provisoire.replace(fichier)


def oublier(url, data=None):
    """Retire du cache une réponse qui s'est révélée être une erreur."""
    fichier_cache(url, data).unlink(missing_ok=True)


def fetch(url, data=None, tries=3):
    CACHE.mkdir(exist_ok=True)
    f = fichier_cache(url, data)
    if f.exists():
        return f.read_bytes()
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=AGENT)
            body = urllib.request.urlopen(req, timeout=90).read()
            ecrire(f, body)
            return body
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def lambert93(lat, lon):
    """WGS84 -> Lambert-93 (EPSG:2154), en mètres."""
    a, e = 6378137.0, 0.0818191910428158
    lat, lon = np.radians(lat), np.radians(lon)

    def iso(p):
        return np.log(np.tan(math.pi / 4 + p / 2) * ((1 - e * np.sin(p)) / (1 + e * np.sin(p))) ** (e / 2))

    def normale(p):
        return a / math.sqrt(1 - (e * math.sin(p)) ** 2)

    p1, p2, p0 = math.radians(44), math.radians(49), math.radians(46.5)
    n = math.log(normale(p1) * math.cos(p1) / (normale(p2) * math.cos(p2))) / (iso(p2) - iso(p1))
    c = normale(p1) * math.cos(p1) / n * math.exp(n * iso(p1))
    r = c * np.exp(-n * iso(lat))
    r0 = c * math.exp(-n * iso(p0))
    g = n * (lon - math.radians(3))
    return 700000 + r * np.sin(g), 6600000 + r0 - r * np.cos(g)


def lambert93_inverse(x, y):
    """Lambert-93 -> WGS84 (lat, lon) en degrés."""
    a, e = 6378137.0, 0.0818191910428158

    def iso(p):
        return np.log(np.tan(math.pi / 4 + p / 2) * ((1 - e * np.sin(p)) / (1 + e * np.sin(p))) ** (e / 2))

    def normale(p):
        return a / math.sqrt(1 - (e * math.sin(p)) ** 2)

    p1, p2, p0 = math.radians(44), math.radians(49), math.radians(46.5)
    n = math.log(normale(p1) * math.cos(p1) / (normale(p2) * math.cos(p2))) / (iso(p2) - iso(p1))
    c = normale(p1) * math.cos(p1) / n * math.exp(n * iso(p1))
    r0 = c * math.exp(-n * iso(p0))
    dx, dy = np.asarray(x) - 700000, r0 - (np.asarray(y) - 6600000)
    lon = np.arctan2(dx, dy) / n + math.radians(3)
    latiso = -np.log(np.hypot(dx, dy) / c) / n
    lat = 2 * np.arctan(np.exp(latiso)) - math.pi / 2
    for _ in range(8):
        s = e * np.sin(lat)
        lat = 2 * np.arctan(((1 + s) / (1 - s)) ** (e / 2) * np.exp(latiso)) - math.pi / 2
    return np.degrees(lat), np.degrees(lon)


def route(points):
    """(liste (lat, lon) suivant les routes, noms des rues) en passant par tous les points."""
    coords = ";".join(f"{lon:.7f},{lat:.7f}" for lat, lon in points)
    url = f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=geojson&steps=true"
    r = json.loads(fetch(url))["routes"][0]
    legs = [[s for s in leg["steps"] if s["distance"] > 0] for leg in r["legs"]]
    while len(legs[-1]) > 1 and legs[-1][-1]["distance"] < 30:  # petit crochet final
        legs[-1].pop()
    pts, noms = [], []
    for s in (s for leg in legs for s in leg):
        for lon, lat in s["geometry"]["coordinates"]:
            if not pts or pts[-1] != (lat, lon):
                pts.append((lat, lon))
        if s["name"] and s["name"] not in noms:
            noms.append(s["name"])
    return pts, noms


def wms(layer, fmt, box, width, height):
    q = dict(SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap", LAYERS=layer, STYLES="", FORMAT=fmt,
             CRS="EPSG:2154", BBOX=",".join(f"{v:.2f}" for v in box), WIDTH=width, HEIGHT=height)
    url = IGN + "?" + urllib.parse.urlencode(q)
    raw = fetch(url)
    if raw[:1] == b"<":  # message d'erreur à la place de l'image
        oublier(url)
        raise RuntimeError(f"L'IGN ne répond pas correctement, réessaie plus tard ({layer}).")
    return raw


class Grille:
    """Altitudes au pas de 1 m ; la ligne 0 est au nord. Seules les dalles proches de la route sont en mémoire."""

    def __init__(self, couche, box, pres_de=None, rayon=200, dalle=1000):
        self.x0, self.y0, self.x1, self.y1 = box
        self.w, self.h = int(self.x1 - self.x0), int(self.y1 - self.y0)
        self.dalle = dalle
        layer = f"IGNF_LIDAR-HD_{couche}_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93"
        # numéro de la dalle chargée pour chaque case (0 = dalle vide, hors du couloir de la route)
        self.index = np.zeros((math.ceil(self.h / dalle), math.ceil(self.w / dalle)), np.int32)
        dalles = [np.full((dalle, dalle), np.nan, "f4")]
        total = manquants = 0
        for r in range(0, self.h, dalle):
            for c in range(0, self.w, dalle):
                th, tw = min(dalle, self.h - r), min(dalle, self.w - c)
                coin = (self.x0 + c, self.y1 - r - th, self.x0 + c + tw, self.y1 - r)
                if pres_de is not None:
                    d = pres_de - np.clip(pres_de, coin[:2], coin[2:])
                    if np.hypot(d[:, 0], d[:, 1]).min() > rayon:
                        continue
                raw = wms(layer, "image/x-bil;bits=32", coin, tw, th)
                if len(raw) != tw * th * 4:
                    oublier(IGN + "?" + urllib.parse.urlencode(dict(
                        SERVICE="WMS", VERSION="1.3.0", REQUEST="GetMap", LAYERS=layer, STYLES="",
                        FORMAT="image/x-bil;bits=32", CRS="EPSG:2154",
                        BBOX=",".join(f"{v:.2f}" for v in coin), WIDTH=tw, HEIGHT=th)))
                    raise RuntimeError(f"relief {couche} indisponible : {raw[:300]!r}")
                z = np.frombuffer(raw, "<f4").reshape(th, tw)
                ok = np.isfinite(z) & (z > -500)
                total += z.size
                manquants += z.size - ok.sum()
                case = np.full((dalle, dalle), np.nan, "f4")
                case[:th, :tw] = np.where(ok, z, np.nan)
                self.index[r // dalle, c // dalle] = len(dalles)
                dalles.append(case)
        if manquants > 0.2 * total:
            raise RuntimeError("Le relief laser (LiDAR HD) de l'IGN ne couvre pas encore cette zone.")
        self.dalles = np.stack(dalles)
        del dalles
        connus = self.dalles[:, ::7, ::7]
        self.defaut = np.float32(np.nanmedian(connus))
        self.mini = float(np.nanmin(self.dalles))
        self.dalles[np.isnan(self.dalles)] = self.defaut

    def pixels(self, ri, ci):
        d = self.dalle
        return self.dalles[self.index[ri // d, ci // d], ri % d, ci % d]

    def __call__(self, x, y):
        c = np.clip(np.asarray(x) - self.x0 - 0.5, 0, self.w - 1.001)
        r = np.clip(self.y1 - np.asarray(y) - 0.5, 0, self.h - 1.001)
        ci, ri = c.astype(int), r.astype(int)
        fc, fr = c - ci, r - ri
        z = self.pixels
        return ((z(ri, ci) * (1 - fc) + z(ri, ci + 1) * fc) * (1 - fr)
                + (z(ri + 1, ci) * (1 - fc) + z(ri + 1, ci + 1) * fc) * fr)


def photo(box, width, height):
    raw = wms("ORTHOIMAGERY.ORTHOPHOTOS", "image/jpeg", box, width, height)
    return Image.open(io.BytesIO(raw)).convert("RGB")


WFS = "https://data.geopf.fr/wfs/ows"


def bdtopo(couche, zones, filtre=None):
    """Objets de la BD TOPO de l'IGN dans des zones (x0, y0, x1, y1) en Lambert-93, sans doublon."""
    trouves = {}
    for zone in zones:
        boite = ",".join(f"{v:.0f}" for v in zone)
        q = dict(SERVICE="WFS", VERSION="2.0.0", REQUEST="GetFeature", TYPENAMES=f"BDTOPO_V3:{couche}",
                 OUTPUTFORMAT="application/json", SRSNAME="EPSG:2154", COUNT=5000)
        if filtre:
            q["CQL_FILTER"] = f"{filtre} AND BBOX(geometrie,{boite},'EPSG:2154')"
        else:
            q["BBOX"] = boite + ",EPSG:2154"
        debut = 0
        while True:  # le serveur répond par paquets de 5000
            url = WFS + "?" + urllib.parse.urlencode({**q, "STARTINDEX": debut})
            try:
                objets = json.loads(fetch(url))["features"]
            except ValueError:  # message d'erreur à la place des données
                oublier(url)
                raise
            trouves.update((o["id"], o) for o in objets)
            if len(objets) < 5000:
                break
            debut += 5000
    return list(trouves.values())


def batiments(zones):
    """Contours des bâtiments (tableaux Lambert-93)."""
    out = []
    for o in bdtopo("batiment", zones):
        g = o["geometry"]
        polygones = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        out += [np.array(p[0], float)[:-1, :2] for p in polygones if len(p[0]) > 3]
    return out


def ouvrages(zones):
    """Tunnels et ponts routiers : liste de (« tunnel » ou « pont », points Lambert-93)."""
    out = []
    for o in bdtopo("troncon_de_route", zones, "position_par_rapport_au_sol<>'0'"):
        niveau = str(o["properties"]["position_par_rapport_au_sol"])
        g = o["geometry"]
        lignes = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        out += [("tunnel" if niveau.startswith("-") else "pont", np.array(c, float)[:, :2]) for c in lignes]
    return out
