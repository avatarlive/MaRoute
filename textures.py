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


def asphalte(rives=False, neuf=False, ralentisseur=False):
    """4,5 m de large sur 8 m de long : grain réel, traces de roues, gravillons en rive."""
    rng = np.random.default_rng(1)
    large, haut = 1024, 2048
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
    peinture = Image.new("L", (large, haut), 0)
    d = ImageDraw.Draw(peinture)
    if rives:
        for x0 in (int(large * 0.07), int(large * 0.93)):
            for y0 in (0, haut // 2):
                d.rectangle([x0 - 11, y0, x0 + 11, y0 + int(haut * 1.5 / 8)], fill=215)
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
    return png(_image(_mosaique("herbe", 512, 1024, 1024) * [0.92, 1.18, 0.9]))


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
    img = _image(np.array([92, 90, 86]) + rng.normal(0, 10, (256, 256, 1)))
    ImageDraw.Draw(img).rectangle([70, 118, 186, 138], fill=(255, 214, 140))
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
