"""Textures de la piste, composées à partir des ressources CC0 de assets/."""
import io
import pathlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy.ndimage import distance_transform_edt

ASSETS = pathlib.Path(__file__).parent / "assets"


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def _lire(nom, taille):
    return Image.open(ASSETS / f"{nom}.jpg").convert("RGB").resize((taille, taille), Image.LANCZOS)


def _mosaique(nom, tuile, large, haut):
    t = _lire(nom, tuile)
    img = Image.new("RGB", (large, haut))
    for x in range(0, large, tuile):
        for y in range(0, haut, tuile):
            img.paste(t, (x, y))
    return np.array(img).astype(float)


def _nuages(rng, large, haut, grain):
    petit = Image.fromarray((rng.random((grain * haut // large, grain)) * 255).astype("uint8"))
    return np.array(petit.resize((large, haut), Image.BICUBIC)).astype(float) / 255


def _image(a):
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def contraste(img, gain=0.86, saturation=1.25, courbe=1.18):
    """Photo aérienne : plus sombre, plus saturée, ombres plus creusées (elle est délavée par nature)."""
    gris = img.convert("L").convert("RGB")
    a = np.array(Image.blend(gris, img, saturation)).astype(float) / 255
    return _image(255 * gain * a ** courbe)


def asphalte(rives=False, neuf=False, ralentisseur=False, graine=1, axe=False):
    """5 m de large sur 12 m de long : grain réel, traces de roues, gravillons en rive, marquage."""
    rng = np.random.default_rng(graine)
    large, haut = 1024, 2304
    a = _mosaique("asphalte", 512, large, haut)
    moyenne = a.mean((0, 1))
    a = moyenne + np.maximum(a - moyenne, -14) * 0.85
    x = np.linspace(0, 1, large)
    traces = 1 - 0.13 * (np.exp(-((x - 0.29) / 0.075) ** 2) + np.exp(-((x - 0.71) / 0.075) ** 2))
    a *= (traces[None, :] * (0.88 + 0.24 * _nuages(rng, large, haut, 14)))[..., None]
    rive = np.minimum(x, 1 - x)[None, :] - 0.055 * _nuages(rng, large, haut, 40)
    m = np.clip(-(rive - 0.025) / 0.02, 0, 1)[..., None]
    gravier = np.array([128, 116, 96]) + rng.normal(0, 30, (haut, large, 1))
    a = a * (1 - m) + gravier * m
    if neuf:
        a = np.where(m > 0.5, a, a.mean((0, 1)) * 0.3 + a * 0.45)
    else:  # vieille route : rapiéçages, fissures, bitume de colmatage, tache d'huile
        usure, pieces = Image.new("L", (large, haut), 0), Image.new("L", (large, haut), 0)
        u, p = ImageDraw.Draw(usure), ImageDraw.Draw(pieces)
        for _ in range(int(rng.integers(4, 9))):
            x0, y0 = rng.uniform(0.12, 0.88) * large, rng.uniform(0.06, 0.9) * haut
            cap, pts = rng.uniform(0, 2 * np.pi), []
            for _ in range(int(rng.integers(10, 30))):
                pts.append((x0, y0))
                cap += rng.normal(0, 0.55)
                x0, y0 = x0 + np.cos(cap) * 12, y0 + np.sin(cap) * 12
            u.line(pts, fill=int(rng.uniform(120, 210)), width=int(rng.integers(1, 3)))
        for c in (0.29, 0.71):  # bitume coulé sur une fissure longitudinale
            if rng.random() < 0.6:
                y0 = rng.uniform(0.1, 0.6) * haut
                xs = c * large + np.cumsum(rng.normal(0, 2.5, 200)) * 0.6
                u.line([(float(x), y0 + k * 4) for k, x in enumerate(xs)], fill=150, width=4)
        huile = np.exp(-(((np.arange(large) / large - 0.5) / 0.05) ** 2))[None, :] * \
            np.exp(-(((np.arange(haut) / haut - rng.uniform(0.2, 0.8)) / 0.08) ** 2))[:, None]
        f = np.array(usure.filter(ImageFilter.GaussianBlur(0.9))).astype(float) / 255
        r = np.array(pieces.filter(ImageFilter.GaussianBlur(1.2))).astype(float) / 255
        fond = (1 - m[..., 0])[..., None]
        a = a * (1 - 0.16 * r[..., None] * fond) * (1 - 0.7 * f[..., None] * fond) * (1 - 0.35 * huile[..., None] * fond)
    peinture = Image.new("L", (large, haut), 0)
    d = ImageDraw.Draw(peinture)
    if rives:  # lignes de rive continues
        for x0 in (int(large * 0.07), int(large * 0.93)):
            d.rectangle([x0 - 10, 0, x0 + 10, haut], fill=215)
    if axe and not ralentisseur:  # axe : trait de 3 m tous les 12 m
        d.rectangle([large // 2 - 12, 0, large // 2 + 12, haut // 4], fill=225)
    if ralentisseur:  # ici l'image couvre 4 m : trois triangles par voie
        for centre in (0.28, 0.72):
            for k in (-1, 0, 1):
                x = (centre + k * 0.11) * large
                d.polygon([(x - 45, haut - 60), (x + 45, haut - 60), (x, haut * 0.55)], fill=225)
    p = (np.array(peinture) / 255 * (0.8 + 0.2 * _nuages(rng, large, haut, 90)))[..., None]
    return png(_image(a * (1 - p) + np.array([226, 224, 214]) * p))


def pierre():
    return png(_lire("pierre", 1024))


def herbe():
    return png(_image(_mosaique("herbe", 512, 1024, 1024) * [0.98, 1.06, 0.8] * 0.9))


def sous_bois():
    return png(_image(_mosaique("sous_bois", 512, 1024, 1024)))


def tuiles():
    return png(_lire("tuiles", 1024))


ENDUITS = [(214, 186, 142), (226, 214, 190), (196, 160, 128)]
VOLETS = [(92, 112, 122), (124, 84, 62), (108, 120, 96)]


def facade(sorte, ouverte=True):
    """4 m de large sur 3 m de haut : un étage."""
    a = _mosaique("enduit", 512, 512, 384)
    a = (1 + (a / a.mean() - 1) * 0.3) * np.array(ENDUITS[sorte])
    img = _image(a)
    if not ouverte:
        return png(img)
    d = ImageDraw.Draw(img)
    cadre, volet = (232, 228, 216), VOLETS[sorte]
    d.rectangle([196, 92, 316, 276], fill=cadre)
    d.rectangle([206, 102, 306, 266], fill=(44, 52, 62))
    d.polygon([(206, 102), (262, 102), (206, 200)], fill=(70, 84, 100))
    d.line([256, 102, 256, 266], fill=cadre, width=7)
    d.line([206, 160, 306, 160], fill=cadre, width=5)
    for x0 in (140, 320):
        d.rectangle([x0, 92, x0 + 52, 276], fill=volet)
        for y in range(104, 270, 14):
            d.line([x0 + 6, y, x0 + 46, y], fill=tuple(int(c * 0.7) for c in volet), width=4)
    d.rectangle([184, 276, 328, 290], fill=(176, 166, 148))
    return png(img.filter(ImageFilter.SMOOTH))


def _decoupe(fichier):
    img = Image.open(fichier).convert("RGBA")
    return img.crop(img.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox())


def _billboard(img, taille):
    """Alpha renforcé et couleurs étendues sous la transparence (évite les liserés au loin)."""
    img = img.resize(taille, Image.LANCZOS)
    a = np.array(img).astype(float)
    plein = a[..., 3] > 60
    _, (i, j) = distance_transform_edt(~plein, return_indices=True)
    rgb = a[..., :3][i, j]
    alpha = np.clip(a[..., 3] * 1.7, 0, 255)
    return png(_image(np.dstack([rgb, alpha])).convert("RGBA")), img.width / img.height


def plante(nom, epaisseur=3, graine=0):
    """Image d'arbre ou de buisson, feuillage épaissi en superposant des copies."""
    rng = np.random.default_rng(graine)
    src = _decoupe(ASSETS / f"{nom}.png")
    w, h = src.size
    img = Image.new("RGBA", (w, h))
    houppier = src.crop((0, 0, w, int(h * 0.68)))
    for _ in range(epaisseur - 1):
        copie = houppier.transpose(Image.FLIP_LEFT_RIGHT) if rng.random() < 0.5 else houppier
        k = rng.uniform(0.7, 0.92)
        copie = copie.resize((int(w * k), int(copie.height * k)))
        img.alpha_composite(copie, (int(rng.uniform(0, w - copie.width)), int(h * rng.uniform(0.04, 0.3))))
    img.alpha_composite(src)
    return _billboard(img, (512, 512))[0], w / h


def touffe(graine):
    """Une touffe d'herbe fournie à partir de brins isolés."""
    rng = np.random.default_rng(graine)
    brins = [_decoupe(ASSETS / f"touffe_grass_medium_0{k}.png") for k in (1, 2)]
    img = Image.new("RGBA", (768, 512))
    for _ in range(38):
        b = brins[rng.integers(2)]
        h = int(rng.uniform(220, 500))
        b = b.resize((max(8, int(b.width * h / b.height * 1.15)), h))
        if rng.random() < 0.5:
            b = b.transpose(Image.FLIP_LEFT_RIGHT)
        x = int(np.clip(rng.normal(384, 190) - b.width / 2, 0, 768 - b.width))
        img.alpha_composite(b, (x, 512 - h))
    a = np.array(img).astype(float)
    a[..., :3] *= [1.18, 1.2, 0.85]
    return _billboard(_image(a).convert("RGBA"), (512, 256))[0]


def terre():
    rng = np.random.default_rng(8)
    a = np.array([142, 116, 86]) + rng.normal(0, 22, (1024, 512, 1)) + 50 * (_nuages(rng, 512, 1024, 20) - 0.5)[..., None]
    x = np.linspace(0, 1, 512)
    traces = 1 - 0.18 * (np.exp(-((x - 0.29) / 0.09) ** 2) + np.exp(-((x - 0.71) / 0.09) ** 2))
    return png(_image(a * traces[None, :, None]))


def beton():
    rng = np.random.default_rng(12)
    return png(_image(np.array([128, 126, 120]) + rng.normal(0, 12, (512, 512, 1))
                      + 30 * (_nuages(rng, 512, 512, 12) - 0.5)[..., None]))


def voute():
    """Plafond de tunnel avec sa ligne de lampes."""
    rng = np.random.default_rng(13)
    img = _image(np.array([64, 62, 60]) + rng.normal(0, 8, (256, 256, 1)))
    d = ImageDraw.Draw(img)
    for y0 in (12, 224):  # petites lampes près des parois (l'image est en travers de la route), jamais au centre
        d.rectangle([104, y0, 152, y0 + 20], fill=(255, 226, 170))
    return png(img)


def damier():
    a = np.indices((2, 16)).sum(0) % 2
    return png(Image.fromarray((35 + 200 * a).astype("uint8")).resize((1024, 128), Image.NEAREST).convert("RGB"))


def _police(taille):
    """Arial gras de Windows : la police de secours de Pillow n'a pas les accents."""
    try:
        return ImageFont.truetype("arialbd.ttf", taille)
    except OSError:
        return ImageFont.load_default(size=taille)


def banderole(texte, couleur):
    img = Image.new("RGB", (1024, 128), couleur)
    d = ImageDraw.Draw(img)
    for x in (0, 960):  # damiers aux deux bouts
        for i in range(2):
            for j in range(4):
                d.rectangle([x + i * 32, j * 32, x + i * 32 + 31, j * 32 + 31],
                            fill=(20, 20, 20) if (i + j) % 2 else (240, 240, 240))
    d.text((512, 64), texte, fill=(255, 255, 255), font=_police(96), anchor="mm")
    return png(img)


def glissiere():
    """Acier galvanisé, deux ondes en long."""
    rng = np.random.default_rng(21)
    y = np.linspace(0, 1, 128)[:, None]
    onde = 0.82 + 0.18 * np.cos(y * 2 * np.pi * 2)
    a = (np.array([150, 154, 156]) + rng.normal(0, 6, (128, 256, 1)) + 22 * (_nuages(rng, 256, 128, 8) - 0.5)[..., None]) \
        * onde[..., None]
    a[:, :, 2] += 3
    return png(_image(a))


def balise():
    """Borne de bord de route : blanche, tête noire et catadioptre."""
    img = Image.new("RGB", (64, 128), (232, 232, 226))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 63, 34], fill=(28, 28, 28))
    d.rectangle([14, 8, 49, 26], fill=(214, 40, 30))
    return png(img)


def bois():
    """Planches et poteaux : veinage vertical."""
    rng = np.random.default_rng(31)
    a = np.array([104, 80, 56]) + rng.normal(0, 16, (1, 128, 1)) + rng.normal(0, 5, (128, 128, 1))
    a[:, ::32] *= 0.6  # joints entre planches
    return png(_image(a))


def roche():
    rng = np.random.default_rng(32)
    a = np.array([126, 118, 106]) + rng.normal(0, 14, (256, 256, 1)) + 60 * (_nuages(rng, 256, 256, 9) - 0.5)[..., None]
    return png(_image(a))


def uni(couleur):
    return png(Image.new("RGB", (8, 8), couleur))


def panneau_virage(gauche):
    """Triangle de danger « virage » : bord rouge, flèche noire. L'extérieur est transparent."""
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(128, 4), (252, 232), (4, 232)], fill=(200, 30, 30, 255))
    d.polygon([(128, 44), (222, 214), (34, 214)], fill=(245, 245, 240, 255))
    d.line([(128, 198), (128, 150), (146, 118), (176, 98)], fill=(20, 20, 20, 255), width=14, joint="curve")
    d.polygon([(192, 86), (166, 82), (178, 112)], fill=(20, 20, 20, 255))
    return png(img.transpose(Image.FLIP_LEFT_RIGHT) if gauche else img)


def traces_pneus():
    """Deux traînées de gomme (RGBA, découpées) : la largeur couvre 2,2 m, une roue à gauche, une à droite."""
    rng = np.random.default_rng(41)
    x = np.linspace(0, 1, 128)[None, :]
    profil = np.exp(-((x - 0.25) / 0.1) ** 2) + np.exp(-((x - 0.75) / 0.1) ** 2)
    bruit = 0.5 + 0.8 * _nuages(rng, 128, 256, 40) + 0.3 * rng.random((256, 128))
    alpha = np.where(profil * bruit > 0.62, 70 + 60 * np.clip(profil * bruit - 0.62, 0, 1), 0)
    img = np.zeros((256, 128, 4))
    img[..., :3] = 16
    img[..., 3] = alpha
    return png(Image.fromarray(img.astype("uint8"), "RGBA"))


def fleurs():
    """Quelques tiges fleuries (RGBA) : boutons d'or, marguerites, un peu de violet."""
    rng = np.random.default_rng(42)
    img = Image.new("RGBA", (512, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    couleurs = [(244, 206, 40), (244, 206, 40), (244, 206, 40), (240, 240, 232), (150, 90, 170)]
    for _ in range(26):
        x, h = rng.uniform(20, 492), rng.uniform(90, 230)
        haut = (x + rng.uniform(-14, 14), 256 - h)
        d.line([(x, 256), haut], fill=(70, 110, 40, 255), width=3)
        d.ellipse([x - 9, 256 - h * 0.45 - 4, x + 5, 256 - h * 0.45 + 4], fill=(80, 124, 48, 255))
        r = rng.uniform(7, 12)
        c = couleurs[int(rng.integers(len(couleurs)))]
        d.ellipse([haut[0] - r, haut[1] - r, haut[0] + r, haut[1] + r], fill=c + (255,))
        d.ellipse([haut[0] - r / 3, haut[1] - r / 3, haut[0] + r / 3, haut[1] + r / 3], fill=(200, 140, 20, 255))
    return _billboard(img, (512, 256))[0]


def spectateurs():
    """Six silhouettes de public (RGBA, 128 px chacune) : blousons de couleurs différentes."""
    rng = np.random.default_rng(43)
    img = Image.new("RGBA", (768, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    vestes = [(200, 40, 40), (40, 80, 170), (230, 190, 40), (230, 120, 30), (50, 130, 70), (90, 90, 96)]
    for k, veste in enumerate(vestes):
        x = k * 128 + 64
        peau = (int(rng.uniform(205, 238)), int(rng.uniform(165, 195)), int(rng.uniform(140, 170)), 255)
        d.rounded_rectangle([x - 14, 154, x - 2, 244], 4, fill=(38, 44, 60, 255))  # jambes
        d.rounded_rectangle([x + 2, 154, x + 14, 244], 4, fill=(38, 44, 60, 255))
        d.rectangle([x - 15, 240, x - 1, 250], fill=(30, 30, 30, 255))
        d.rectangle([x + 1, 240, x + 15, 250], fill=(30, 30, 30, 255))
        d.rounded_rectangle([x - 26, 62, x + 26, 164], 12, fill=veste + (255,))  # blouson
        d.rounded_rectangle([x - 34, 70, x - 22, 140], 6, fill=tuple(int(c * 0.85) for c in veste) + (255,))
        d.rounded_rectangle([x + 22, 70, x + 34, 140], 6, fill=tuple(int(c * 0.85) for c in veste) + (255,))
        d.ellipse([x - 16, 20, x + 16, 58], fill=peau)
        d.pieslice([x - 17, 16, x + 17, 50], 180, 360, fill=(int(rng.uniform(30, 120)),) * 3 + (255,))
    return _billboard(img, (768, 256))[0]


def ecorce():
    rng = np.random.default_rng(51)
    a = np.array([74, 58, 44]) + rng.normal(0, 12, (1, 64, 1)) + rng.normal(0, 6, (128, 64, 1))
    return png(_image(a))


def feuillage(png_arbre):
    """Un paquet de feuilles : le haut du houppier de la photo de l'arbre."""
    img = Image.open(io.BytesIO(png_arbre)).convert("RGBA")
    w, h = img.size
    return png(img.crop((int(w * 0.18), int(h * 0.04), int(w * 0.82), int(h * 0.5))))


def paille():
    rng = np.random.default_rng(9)
    img = _image(np.array([188, 156, 82]) + rng.normal(0, 18, (256, 256, 1)))
    d = ImageDraw.Draw(img)
    for _ in range(900):
        x, y = rng.uniform(0, 256, 2)
        c = int(rng.uniform(150, 235))
        d.line([x, y, x + rng.uniform(-24, 24), y + rng.uniform(-6, 6)], fill=(c, int(c * 0.82), int(c * 0.45)), width=2)
    d.line([64, 0, 64, 256], fill=(196, 62, 40), width=6)
    d.line([192, 0, 192, 256], fill=(196, 62, 40), width=6)
    return png(img)
