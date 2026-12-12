"""Interface de MaRoute : un petit serveur local, accessible depuis ce PC seulement."""
import base64
import io
import json
import math
import re
import shutil
import threading
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
from PIL import Image

import assets
import donnees
import maroute
import tracer_image

PORT = 8765
ICI = maroute.ICI
STATIQUE = {"/": ("index.html", "text/html; charset=utf-8"),
            "/leaflet.js": ("leaflet.js", "text/javascript"), "/leaflet.css": ("leaflet.css", "text/css"),
            "/images/layers.png": ("layers.png", "image/png"), "/images/layers-2x.png": ("layers-2x.png", "image/png")}
ID_VALIDE = re.compile(r"maroute_[a-z0-9_]{1,60}")
travail = {"en_cours": False, "lignes": [], "erreur": None, "id": None}
verrou = threading.Lock()
session, suivi = {}, []  # carte en cours d'ajustement, progression de la lecture


def nombre(v, mini, maxi):
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("nombre invalide")
    return min(max(v, mini), maxi)


def intervalle(e):
    de, a = sorted((nombre(e["de"], -30, 20000), nombre(e["a"], -30, 20000)))
    return {"de": round(de), "a": round(a)}


def cote(e):
    return "gauche" if e.get("cote") == "gauche" else "droite"


def nettoyer(o):
    """Ne garde des réglages envoyés par la page que ce que le générateur sait faire."""
    d = {"largeur": nombre(o.get("largeur", 5), 3, 10), "rives_blanches": bool(o.get("rives_blanches"))}
    d["ralentisseurs"] = [round(nombre(r, 0, 20000)) for r in o.get("ralentisseurs", [])]
    d["murs"] = [{**intervalle(m), "cote": cote(m), "hauteur": nombre(m.get("hauteur", 0.8), 0.3, 3),
                  "type": "enduit" if m.get("type") == "enduit" else "pierre"} for m in o.get("murs", [])]
    d["chicanes"] = [{"a": round(nombre(c["a"], 0, 20000)), "cote": cote(c),
                      "portes": int(nombre(c.get("portes", 2), 2, 4))} for c in o.get("chicanes", [])]
    d["terre"] = [intervalle(t) for t in o.get("terre", [])]
    d["sans_arbres"] = [intervalle(t) for t in o.get("sans_arbres", [])]
    if o.get("asphalte_neuf_depuis") is not None:
        d["asphalte_neuf_depuis"] = round(nombre(o["asphalte_neuf_depuis"], 0, 20000))
    return d


def points_valides(points):
    pts = [[nombre(a, 41, 52), nombre(o, -6, 10)] for a, o in points]  # France métropolitaine
    if not 2 <= len(pts) <= 5000:
        raise ValueError("il faut entre 2 et 5000 points")
    return pts


def lancer(ident):
    def tache():
        try:
            if not (assets.DOSSIER / "buisson_searsia_lucida.png").exists():
                raise RuntimeError("Ressources manquantes : lance « python assets.py » une fois.")
            maroute.generer(ident, travail["lignes"].append)
        except Exception as e:
            traceback.print_exc()
            travail["erreur"] = str(e) or type(e).__name__
        finally:
            travail["en_cours"] = False

    threading.Thread(target=tache, daemon=True).start()


def pistes():
    out = []
    for f in sorted((ICI / "details").glob("maroute_*.json"), key=lambda f: -f.stat().st_mtime):
        fiche = json.loads(f.read_text(encoding="utf-8"))
        if "trace" not in fiche:
            continue
        sortie = ICI / "sorties" / f.name
        bilan = json.loads(sortie.read_text(encoding="utf-8")) if sortie.exists() else {}
        bilan.pop("axe", None)
        out.append({"id": f.stem, "nom": fiche["trace"]["nom"], **bilan,
                    "installee": (maroute.AC / "content" / "tracks" / f.stem).is_dir()})
    return out


class Gestion(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def repondre(self, code, corps, genre="application/json"):
        if not isinstance(corps, bytes):
            corps = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def local(self):
        # refuse les requêtes venues d'un autre nom de domaine (protection contre le « DNS rebinding »)
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if not self.local():
            return self.repondre(403, {"erreur": "interdit"})
        url = urllib.parse.urlsplit(self.path)
        if url.path in STATIQUE:
            nom, genre = STATIQUE[url.path]
            return self.repondre(200, (ICI / "web" / nom).read_bytes(), genre)
        if url.path == "/api/pistes":
            return self.repondre(200, pistes())
        if url.path == "/api/lecture":
            return self.repondre(200, suivi)
        if url.path == "/api/etat":
            return self.repondre(200, travail)
        if url.path == "/api/piste":
            ident = urllib.parse.parse_qs(url.query).get("id", [""])[0]
            sortie = ICI / "sorties" / f"{ident}.json"
            if not ID_VALIDE.fullmatch(ident) or not sortie.exists():
                return self.repondre(404, {"erreur": "piste inconnue"})
            return self.repondre(200, {"fiche": maroute.lire_fiche(ident),
                                       **json.loads(sortie.read_text(encoding="utf-8"))})
        self.repondre(404, {"erreur": "introuvable"})

    def do_POST(self):
        # le type JSON obligatoire empêche un autre site web de piloter MaRoute
        if not self.local() or self.headers.get("Content-Type") != "application/json":
            return self.repondre(403, {"erreur": "interdit"})
        try:
            taille = int(self.headers.get("Content-Length", 0))
            if not 0 < taille < (15_000_000 if self.path == "/api/image" else 2_000_000):
                raise ValueError("demande trop grosse")
            o = json.loads(self.rfile.read(taille))
            if self.path == "/api/capture":
                image = Image.open(io.BytesIO(base64.b64decode(o["image"])))
                if image.width * image.height > 20_000_000:
                    raise ValueError("image trop grande")
                reperes = None
                if o.get("reperes"):
                    reperes = [(nombre(p[0], 0, image.width), nombre(p[1], 0, image.height),
                                nombre(p[2], 41, 52), nombre(p[3], -6, 10)) for p in o["reperes"][:2]]
                suivi.clear()
                try:
                    r, reseau, _ = tracer_image.analyser(image, reperes, suivi.append)
                except tracer_image.CalageImpossible as e:
                    return self.repondre(200, {"calage": True, "message": str(e)})
                session["reseau"] = reseau
                return self.repondre(200, r)
            if self.path == "/api/ajuster":
                reseau = session.get("reseau")
                if reseau is None:
                    raise ValueError("colle à nouveau ta capture")
                pts = points_valides(o["points"])
                jalons = tracer_image.mercator(*np.array(pts).T)
                return self.repondre(200, reseau.resultat(reseau.relier(jalons), jalons))
            if self.path == "/api/trace":
                pts, rues = donnees.route(points_valides(o["points"]))
                E, N = donnees.lambert93(*np.array(pts).T)
                longueur = float(np.hypot(np.diff(E), np.diff(N)).sum())
                return self.repondre(200, {"axe": pts, "longueur": longueur, "rues": rues})
            if self.path == "/api/generer":
                with verrou:
                    if travail["en_cours"]:
                        return self.repondre(409, {"erreur": "Une piste est déjà en cours de génération."})
                    if "id" in o:  # modification depuis l'éditeur
                        ident = o["id"]
                        fiche = maroute.lire_fiche(ident) if ID_VALIDE.fullmatch(ident) else {}
                        if "trace" not in fiche:
                            raise ValueError("piste inconnue")
                        fiche.pop("asphalte_neuf_depuis", None)
                        fiche.update(nettoyer(o["reglages"]))
                    else:
                        nom = str(o["nom"]).strip()[:60]
                        if not nom:
                            raise ValueError("donne un nom à la piste")
                        ident = maroute.identifiant(nom)
                        if maroute.lire_fiche(ident) and not o.get("remplacer"):
                            return self.repondre(409, {"existe": True, "erreur": "Ce nom est déjà pris."})
                        fiche = {"trace": {"nom": nom, "exact": bool(o.get("exact")),
                                           "points": points_valides(o["points"])},
                                 **nettoyer(o.get("reglages", {}))}
                    maroute.ecrire_fiche(ident, fiche)
                    travail.update(en_cours=True, lignes=[], erreur=None, id=ident)
                    lancer(ident)
                return self.repondre(200, {"id": ident})
            if self.path == "/api/supprimer":
                ident = o["id"]
                if not ID_VALIDE.fullmatch(ident) or (travail["en_cours"] and travail["id"] == ident):
                    raise ValueError("suppression impossible")
                piste = maroute.AC / "content" / "tracks" / ident
                if piste.is_dir():
                    shutil.rmtree(piste)
                for f in (ICI / "details" / f"{ident}.json", ICI / "sorties" / f"{ident}.json"):
                    f.unlink(missing_ok=True)
                return self.repondre(200, {})
            self.repondre(404, {"erreur": "introuvable"})
        except Exception as e:
            traceback.print_exc()
            self.repondre(400, {"erreur": str(e) or type(e).__name__})


if __name__ == "__main__":
    adresse = f"http://127.0.0.1:{PORT}/"
    try:
        serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Gestion)
    except OSError:
        webbrowser.open(adresse)
        raise SystemExit("MaRoute est déjà ouvert.")
    print(f"MaRoute tourne sur {adresse}  (ferme cette fenêtre pour quitter)")
    if "--sans-navigateur" not in __import__("sys").argv:
        webbrowser.open(adresse)
    serveur.serve_forever()
