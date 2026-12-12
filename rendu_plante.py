"""Photographie un modèle de plante de face, sur fond transparent.
blender -b -P rendu_plante.py -- modele.gltf image.png
"""
import sys

import bpy
from mathutils import Vector

source, sortie = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=source)
scene = bpy.context.scene
maillages = [o for o in scene.objects if o.type == "MESH"]

# certains fichiers rangent plusieurs variantes côte à côte : on garde la plus haute
def coins(o):
    return [o.matrix_world @ Vector(c) for c in o.bound_box]


def hauteur(o):
    return max(c.z for c in coins(o)) - min(c.z for c in coins(o))


plus_haut = max(maillages, key=hauteur)
centre = sum(coins(plus_haut), Vector()) / 8
rayon = max(plus_haut.dimensions.x, plus_haut.dimensions.y) * 0.55
for o in maillages:
    c = sum(coins(o), Vector()) / 8
    if (Vector((c.x, c.y, 0)) - Vector((centre.x, centre.y, 0))).length > rayon:
        o.hide_render = True
pts = [c for o in maillages if not o.hide_render for c in coins(o)]
mini = Vector([min(p[i] for p in pts) for i in range(3)])
maxi = Vector([max(p[i] for p in pts) for i in range(3)])
large, haut = maxi.x - mini.x, maxi.z - mini.z

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = max(large, haut) * 1.02
cam.data.clip_end = 1000
cam.location = ((mini.x + maxi.x) / 2, mini.y - 50, (mini.z + maxi.z) / 2)
cam.rotation_euler = (1.5707963, 0, 0)
echelle = 768 / max(large, haut)
scene.render.resolution_x = max(64, int(large * echelle))
scene.render.resolution_y = max(64, int(haut * echelle))
scene.render.film_transparent = True
scene.view_settings.view_transform = "Standard"

monde = bpy.data.worlds.new("m")
scene.world = monde
monde.use_nodes = True
fond = next(n for n in monde.node_tree.nodes if n.type == "BACKGROUND")
fond.inputs["Color"].default_value = (0.75, 0.82, 0.95, 1)
fond.inputs["Strength"].default_value = 0.9
soleil = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN"))
soleil.data.energy = 3
soleil.rotation_euler = (0.7, -0.4, 0)
scene.collection.objects.link(soleil)
scene.render.filepath = sortie
bpy.ops.render.render(write_still=True)
