"""Données gratuites : itinéraire (OSRM), relief et photos (IGN), bâtiments (OpenStreetMap)."""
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


def fetch(url, data=None, tries=3):
    CACHE.mkdir(exist_ok=True)
    f = CACHE / hashlib.sha1((url + str(data)).encode()).hexdigest()
    if f.exists():
        return f.read_bytes()
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=AGENT)
            body = urllib.request.urlopen(req, timeout=90).read()
            f.write_bytes(body)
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
    return fetch(IGN + "?" + urllib.parse.urlencode(q))


class Grille:
    """Altitudes au pas de 1 m ; la ligne 0 est au nord. Seules les dalles proches de la route sont chargées."""

    def __init__(self, couche, box, pres_de=None, rayon=200, dalle=1000):
        self.x0, self.y0, self.x1, self.y1 = box
        w, h = int(self.x1 - self.x0), int(self.y1 - self.y0)
        layer = f"IGNF_LIDAR-HD_{couche}_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93"
        self.z = np.full((h, w), np.nan, "f4")
        total = manquants = 0
        for r in range(0, h, dalle):
            for c in range(0, w, dalle):
                th, tw = min(dalle, h - r), min(dalle, w - c)
                coin = (self.x0 + c, self.y1 - r - th, self.x0 + c + tw, self.y1 - r)
                if pres_de is not None:
                    d = pres_de - np.clip(pres_de, coin[:2], coin[2:])
                    if np.hypot(d[:, 0], d[:, 1]).min() > rayon:
                        continue
                raw = wms(layer, "image/x-bil;bits=32", coin, tw, th)
                if len(raw) != tw * th * 4:
                    raise RuntimeError(f"relief {couche} indisponible : {raw[:300]!r}")
                z = np.frombuffer(raw, "<f4").reshape(th, tw)
                ok = np.isfinite(z) & (z > -500)
                total += z.size
                manquants += z.size - ok.sum()
                self.z[r:r + th, c:c + tw] = np.where(ok, z, np.nan)
        if manquants > 0.2 * total:
            raise RuntimeError("Le relief laser (LiDAR HD) de l'IGN ne couvre pas encore cette zone.")
        vide = np.isnan(self.z)
        if vide.any():
            self.z[vide] = np.nanmedian(self.z[::7, ::7])

    def __call__(self, x, y):
        h, w = self.z.shape
        c = np.clip(np.asarray(x) - self.x0 - 0.5, 0, w - 1.001)
        r = np.clip(self.y1 - np.asarray(y) - 0.5, 0, h - 1.001)
        ci, ri = c.astype(int), r.astype(int)
        fc, fr = c - ci, r - ri
        z = self.z
        return ((z[ri, ci] * (1 - fc) + z[ri, ci + 1] * fc) * (1 - fr)
                + (z[ri + 1, ci] * (1 - fc) + z[ri + 1, ci + 1] * fc) * fr)


def photo(box, width, height):
    raw = wms("ORTHOIMAGERY.ORTHOPHOTOS", "image/jpeg", box, width, height)
    return Image.open(io.BytesIO(raw)).convert("RGB")


MIROIRS = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]


def batiments(sud, ouest, nord, est):
    """Contours des bâtiments, ou None si aucun serveur OpenStreetMap ne répond."""
    q = f"[out:json][timeout:60];way[building]({sud:.5f},{ouest:.5f},{nord:.5f},{est:.5f});out geom;"
    data = urllib.parse.urlencode({"data": q}).encode()
    for essai in range(2):
        for url in MIROIRS:
            try:
                js = json.loads(fetch(url, data, tries=1))
                return [[(p["lat"], p["lon"]) for p in w["geometry"]][:-1]
                        for w in js["elements"] if len(w.get("geometry", [])) > 3]
            except Exception as e:
                print("  serveur OpenStreetMap indisponible :", e)
        time.sleep(5)
    return None
