"""Lecture et écriture du format KN5 (modèles 3D d'Assetto Corsa)."""
import struct
import numpy as np

# Sommet : position, normale, uv, tangente (44 octets)
VERTEX = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("uv", "<f4", 2), ("t", "<f4", 3)])


class Reader:
    def __init__(self, data):
        self.d, self.o = data, 0

    def raw(self, n):
        b = self.d[self.o:self.o + n]
        if len(b) != n:
            raise ValueError("fichier KN5 tronqué")
        self.o += n
        return b

    def get(self, fmt):
        v = struct.unpack("<" + fmt, self.raw(struct.calcsize("<" + fmt)))
        return v[0] if len(v) == 1 else v

    def string(self):
        return self.raw(self.get("i")).decode("utf-8", "replace")


def read(path):
    r = Reader(open(path, "rb").read())
    assert r.raw(6) == b"sc6969"
    version = r.get("i")
    if version > 5:
        r.get("i")
    textures = {}
    for _ in range(r.get("i")):
        if r.get("i"):
            name = r.string()
            textures[name] = r.raw(r.get("i"))
    materials = []
    for _ in range(r.get("i")):
        m = {"name": r.string(), "shader": r.string(), "blend": r.get("B"), "tested": r.get("B")}
        m["depth"] = r.get("i") if version > 4 else 0
        m["props"] = {}
        for _ in range(r.get("i")):
            key = r.string()
            m["props"][key] = r.get("f")
            r.raw(36)
        m["samples"] = {}
        for _ in range(r.get("i")):
            key = r.string()
            r.get("i")
            m["samples"][key] = r.string()
        materials.append(m)

    def node():
        n = {"type": r.get("i"), "name": r.string()}
        count = r.get("i")
        r.get("B")
        if n["type"] == 1:
            n["matrix"] = np.frombuffer(r.raw(64), "<f4").reshape(4, 4)
        elif n["type"] == 2:
            r.raw(3)
            n["vertices"] = np.frombuffer(r.raw(r.get("i") * 44), VERTEX)
            n["indices"] = np.frombuffer(r.raw(r.get("i") * 2), "<u2")
            n["material"] = r.get("i")
            r.raw(4 + 8 + 16 + 1)
        else:  # maillage animé : ignoré
            r.raw(3)
            for _ in range(r.get("i")):
                r.string()
                r.raw(64)
            r.raw(r.get("i") * 76)
            r.raw(r.get("i") * 2)
            r.raw(4 + 4 + 8)
        n["children"] = [node() for _ in range(count)]
        return n

    root = node()
    return {"version": version, "textures": textures, "materials": materials,
            "root": root, "left": len(r.d) - r.o}


def walk(node):
    yield node
    for c in node["children"]:
        yield from walk(c)


def _s(text):
    b = text.encode("utf-8")
    return struct.pack("<i", len(b)) + b


def write(path, textures, materials, meshes, dummies):
    """textures : {nom: octets} ; materials : [dict] ; meshes : [(nom, VERTEX, indices, matériau[, visible])]
    dummies : [(nom, matrice 4x4)]"""
    out = [b"sc6969", struct.pack("<ii", 5, len(textures))]
    for name, data in textures.items():
        out += [struct.pack("<i", 1), _s(name), struct.pack("<i", len(data)), data]
    out.append(struct.pack("<i", len(materials)))
    for m in materials:
        out += [_s(m["name"]), _s(m.get("shader", "ksPerPixel")),
                struct.pack("<BBii", 0, m.get("tested", 0), 0, len(m["props"]))]
        for key, value in m["props"].items():
            out += [_s(key), struct.pack("<f", value), bytes(36)]
        out += [struct.pack("<i", 1), _s("txDiffuse"), struct.pack("<i", 0), _s(m["texture"])]

    identity = np.eye(4, dtype="<f4")

    def base(name, matrix, children):
        return (struct.pack("<i", 1) + _s(name) + struct.pack("<iB", children, 1)
                + np.asarray(matrix, "<f4").tobytes())

    out.append(base("BlenderRoot", identity, len(meshes) + len(dummies)))
    for name, vertices, indices, material, *reste in meshes:
        visible = reste[0] if reste else True
        assert len(vertices) <= 65535, name
        pos = vertices["p"]
        center = (pos.min(0) + pos.max(0)) / 2
        radius = float(np.linalg.norm(pos - center, axis=1).max())
        out += [struct.pack("<i", 2), _s(name), struct.pack("<iB", 0, 1),
                struct.pack("<BBB", int(visible), int(visible), 0),
                struct.pack("<i", len(vertices)), vertices.tobytes(),
                struct.pack("<i", len(indices)), np.asarray(indices, "<u2").tobytes(),
                struct.pack("<iiff", material, 0, 0.0, 0.0),
                struct.pack("<ffffB", *center, radius, 1)]
    for name, matrix in dummies:
        out.append(base(name, matrix, 0))
    with open(path, "wb") as f:
        f.write(b"".join(out))
