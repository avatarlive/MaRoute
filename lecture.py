"""Lit les noms écrits sur une image avec la reconnaissance de texte intégrée à Windows."""
import asyncio
import io

from PIL import Image
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream


async def _lire(png):
    flux = InMemoryRandomAccessStream()
    ecrivain = DataWriter(flux)
    ecrivain.write_bytes(png)
    await ecrivain.store_async()
    flux.seek(0)
    image = await (await BitmapDecoder.create_async(flux)).get_software_bitmap_async()
    moteur = OcrEngine.try_create_from_user_profile_languages()
    if moteur is None:
        raise RuntimeError("La reconnaissance de texte de Windows n'est pas installée.")
    return await moteur.recognize_async(image)


def lignes(image, zoom=3):
    """[(texte, x, y)] : centre de chaque ligne de texte, en pixels de l'image d'origine."""
    zoom = min(zoom, 2600 / max(image.size))
    b = io.BytesIO()
    image.convert("RGB").resize((int(image.width * zoom), int(image.height * zoom)), Image.LANCZOS).save(b, "PNG")
    out = []
    for ligne in asyncio.run(_lire(b.getvalue())).lines:
        boites = [m.bounding_rect for m in ligne.words]
        x0, y0 = min(r.x for r in boites), min(r.y for r in boites)
        x1, y1 = max(r.x + r.width for r in boites), max(r.y + r.height for r in boites)
        out.append((ligne.text, (x0 + x1) / 2 / zoom, (y0 + y1) / 2 / zoom))
    return out
