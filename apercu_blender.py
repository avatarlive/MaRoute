"""Rend des vues « au volant » d'une piste KN5 dans Blender (sans interface).
blender -b -P apercu_blender.py -- piste.kn5 prefixe_sortie
"""
import pathlib
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import kn5  # noqa: E402

source, sortie = sys.argv[sys.argv.index("--") + 1:]
k = kn5.read(source)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
tmp = pathlib.Path(tempfile.mkdtemp())
images = {}
for nom, data in k["textures"].items():
    (tmp / nom).write_bytes(data)
    images[nom] = bpy.data.images.load(str(tmp / nom))

mats = []
for m in k["materials"]:
    mat = bpy.data.materials.new(m["name"])
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    img = nodes.new("ShaderNodeTexImage")
    img.image = images[m["samples"]["txDiffuse"]]
    links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    if m["tested"]:
        links.new(img.outputs["Alpha"], bsdf.inputs["Alpha"])
    mats.append(mat)


def vers_blender(p):
    return np.c_[p[:, 0], -p[:, 2], p[:, 1]]


reperes = {}
for n in kn5.walk(k["root"]):
    if n["type"] == 1 and n["name"].startswith("AC_"):
        reperes[n["name"]] = n["matrix"]
    if n["type"] != 2:
        continue
    v, tri = n["vertices"], n["indices"].reshape(-1, 3)
    me = bpy.data.meshes.new(n["name"])
    me.from_pydata(vers_blender(v["p"]).tolist(), [], tri.tolist())
    uv = me.uv_layers.new()
    coords = v["uv"][tri.reshape(-1)].copy()
    coords[:, 1] = 1 - coords[:, 1]
    uv.data.foreach_set("uv", coords.ravel())
    me.materials.append(mats[n["material"]])
    scene.collection.objects.link(bpy.data.objects.new(n["name"], me))

monde = bpy.data.worlds.new("ciel")
scene.world = monde
monde.use_nodes = True
fond = next(n for n in monde.node_tree.nodes if n.type == "BACKGROUND")
fond.inputs["Color"].default_value = (0.45, 0.62, 0.85, 1)
fond.inputs["Strength"].default_value = 0.8
soleil = bpy.data.objects.new("soleil", bpy.data.lights.new("soleil", "SUN"))
soleil.data.energy = 2.5
soleil.rotation_euler = (0.8, 0.2, 0.6)
scene.collection.objects.link(soleil)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.lens = 22
cam.data.clip_end = 3000
scene.collection.objects.link(cam)
scene.camera = cam
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x, scene.render.resolution_y = 1280, 720

# axe de la route : sommets de la rangée centrale, dans l'ordre
route = [n for n in kn5.walk(k["root"]) if n["type"] == 2 and n["name"].startswith("1ROAD")]
pts = np.vstack([n["vertices"]["p"][np.abs(n["vertices"]["uv"][:, 0] - 0.5) < 0.01] for n in route])
def abscisses(n):
    """Distance le long de la route (les ralentisseurs ont leur propre échelle de texture)."""
    v = n["vertices"]["uv"][np.abs(n["vertices"]["uv"][:, 0] - 0.5) < 0.01, 1]
    nom = k["materials"][n["material"]]["name"]
    return v * 4 + float(nom.split("_")[1]) - 2 + 30 if nom.startswith("bosse") else v * 12


s = np.concatenate([abscisses(n) for n in route])
pts = vers_blender(pts[np.argsort(s)])

for nom, i in (("depart", 22), ("milieu", int(len(pts) * 0.4)), ("bas", int(len(pts) * 0.75)), ("muret", 215), ("bosse", 1016)):
    cam.location = Vector(pts[i]) + Vector((0, 0, 1.4))
    cible = Vector(pts[min(i + 14, len(pts) - 1)]) + Vector((0, 0, 1.0))
    cam.rotation_euler = (cible - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"{sortie}_{nom}.png"
    bpy.ops.render.render(write_still=True)
