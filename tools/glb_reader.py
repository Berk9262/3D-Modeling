"""Liest eine eingebettete GLB 2.0 für die Figurprüfung. Benötigt NumPy, für Bilder Pillow.

Der Leser liefert Netzteile in Metern, Gelenke, Clips und Texturen. Er kennt keine
Qualitätsgrenzen. Komprimierte Zweitfassungen werden abgelehnt.
"""
import io
import json
import struct

import check_glb_uv

try:
    import numpy as np
except ImportError:  # Import bleibt möglich, figur_pruefung.py meldet das Fehlen.
    np = None

DTYPES = {5120: ("i1", 127), 5121: ("u1", 255), 5122: ("<i2", 32767),
          5123: ("<u2", 65535), 5125: ("<u4", None), 5126: ("<f4", None)}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
PACKED = {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_meshopt_compression"}
CHANNELS = {"translation": 3, "rotation": 4, "scale": 3}


# Kleine Rechenhilfen für alle Prüfteile

def components(count, a, b):
    """Zusammenhängende Gruppen. a und b nennen je Kante die beiden Enden."""
    label = np.arange(count)
    while True:
        la, lb = label[a], label[b]
        low, high = np.minimum(la, lb), np.maximum(la, lb)
        if (low == high).all():
            return np.unique(label, return_inverse=True)[1].reshape(-1)
        np.minimum.at(label, high, low)
        while True:
            step = label[label]
            if (step == label).all():
                break
            label = step


def quantile(values, weights, share):
    """Gewichtetes Quantil. Große Flächen zählen mehr als kleine."""
    values, weights = np.asarray(values, float), np.asarray(weights, float)
    if not len(values) or weights.sum() <= 0:
        return 0.0
    order = np.argsort(values)
    total = np.cumsum(weights[order])
    return float(values[order][min(np.searchsorted(total, share*total[-1]), len(order)-1)])


def weld(columns):
    """Nummer je Zeile. Gleiche Zeilen bekommen dieselbe Nummer."""
    return np.unique(columns, axis=0, return_inverse=True)[1].reshape(-1)


def grade(value, limits):
    """Einstufung nach (Hinweis, Problem). Kleine Werte sind schlecht, wenn Hinweis > Problem."""
    note, bad = limits
    sign = -1 if bad is not None and note > bad else 1
    if bad is not None and sign*value > sign*bad:
        return "problem"
    return "hinweis" if sign*value > sign*note else "gut"


def finding(area, code, level, where, text, action="", **values):
    return dict(area=area, code=code, level=level, where=where, text=text,
                action=action if level in ("problem", "hinweis") else "", **values)


def number(count, one, many):
    return f"{count} {one if count == 1 else many}"


def de(value, digits=1):
    value = round(float(value), digits) or 0.0  # Keine negative Null anzeigen.
    return f"{value:.{digits}f}".replace(".", ",")


# Transformationen

def compose(t, q, s):
    """Lokale Matrizen aus Verschiebung, Quaternion (x, y, z, w) und Skalierung."""
    x, y, z, w = np.moveaxis(q / np.maximum(np.linalg.norm(q, axis=-1, keepdims=True), 1e-12), -1, 0)
    m = np.zeros(q.shape[:-1] + (4, 4))
    m[..., 0, 0], m[..., 0, 1], m[..., 0, 2] = 1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)
    m[..., 1, 0], m[..., 1, 1], m[..., 1, 2] = 2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)
    m[..., 2, 0], m[..., 2, 1], m[..., 2, 2] = 2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)
    m[..., :3, :3] *= s[..., None, :]
    m[..., :3, 3] = t
    m[..., 3, 3] = 1
    return m


def slerp(a, b, f):
    dot = (a*b).sum(axis=1, keepdims=True)
    b = np.where(dot < 0, -b, b)
    angle = np.arccos(np.clip(np.abs(dot), 0, 1))
    sine = np.sin(angle)
    flat = sine < 1e-6
    safe = np.where(flat, 1, sine)
    return np.where(flat, a+(b-a)*f, (np.sin((1-f)*angle)*a + np.sin(f*angle)*b)/safe)


class Clip:
    """Ein Animationsclip mit Zeiten in Sekunden."""

    def __init__(self, name, channels):
        self.name, self.channels = name, channels
        self.start = min(float(times[0]) for times, _, _ in channels.values())
        self.end = max(float(times[-1]) for times, _, _ in channels.values())
        steps = [np.diff(times) for times, _, _ in channels.values() if len(times) > 1]
        # Der kleinste übliche Schlüsselabstand nennt die Bildrate, auch wenn der Export Bilder ausdünnt.
        gap = float(np.quantile(np.concatenate(steps), 0.05)) if steps else 1.0
        self.fps = float(np.clip(round(1/gap), 12, 120)) if 0 < gap < 0.07 else 30.0

    def sample(self, times):
        """Werte je Knoten und Kanal zu den gewünschten Zeiten."""
        pose = {}
        for key, (keys, data, kind) in self.channels.items():
            at = np.clip(times, keys[0], keys[-1])
            i = np.clip(np.searchsorted(keys, at, side="right")-1, 0, max(len(keys)-2, 0))
            j = np.minimum(i+1, len(keys)-1)
            span = np.maximum(keys[j]-keys[i], 1e-9)[:, None]
            f = (at[:, None]-keys[i][:, None])/span
            if kind == "STEP":
                value = data[np.clip(np.searchsorted(keys, at, side="right")-1, 0, len(keys)-1)]
            elif kind == "CUBICSPLINE":
                f2, f3 = f*f, f*f*f
                value = ((2*f3-3*f2+1)*data[i, 1] + span*(f3-2*f2+f)*data[i, 2]
                         + (3*f2-2*f3)*data[j, 1] + span*(f3-f2)*data[j, 0])
            elif key[1] == "rotation":
                value = slerp(data[i], data[j], f)
            else:
                value = data[i] + (data[j]-data[i])*f
            pose[key] = value
        return pose


class Part:
    """Ein Primitive an einem Knoten. world enthält die Ruhelage in Metern, Y oben."""

    def __init__(self, **fields):
        self.__dict__.update(fields)

    @property
    def label(self):
        return self.mesh if self.single else f"{self.mesh}[{self.index}]"


class Glb:
    def __init__(self, path):
        self.doc, self.binary = check_glb_uv.decode(path)
        packed = PACKED & set(self.doc.get("extensionsUsed", []))
        if packed:
            raise ValueError(f"Komprimierte GLB ({', '.join(sorted(packed))}). Bitte die unkomprimierte "
                             "Standarddatei prüfen.")
        self._accessors, self._images = {}, {}
        self._read_nodes()
        self._read_slots()
        self._read_parts()
        self.clips = [c for c in (self._clip(i, a) for i, a in enumerate(self.doc.get("animations", []))) if c]
        self.materials = self.doc.get("materials", [])

    def accessor(self, index):
        if index in self._accessors:
            return self._accessors[index]
        ac = self.doc["accessors"][index]
        if "sparse" in ac:
            raise ValueError(f"Accessor {index}: Sparse-Kodierung wird nicht gelesen.")
        if ac["type"] not in WIDTHS or ac["componentType"] not in DTYPES:
            raise ValueError(f"Accessor {index}: unbekannter Datentyp.")
        kind, limit = DTYPES[ac["componentType"]]
        dtype, width, count = np.dtype(kind), WIDTHS[ac["type"]], ac["count"]
        if type(count) is not int or count < 1:
            raise ValueError(f"Accessor {index}: ungültige Anzahl.")
        if "bufferView" not in ac:
            raw = np.zeros((count, width), dtype)
        else:
            view = self.doc["bufferViews"][ac["bufferView"]]
            if view.get("buffer", 0) != 0 or view.get("extensions"):
                raise ValueError(f"Accessor {index}: komprimierte oder externe Daten.")
            stride = view.get("byteStride", dtype.itemsize*width)
            start, within = view.get("byteOffset", 0), ac.get("byteOffset", 0)
            if (min(start, within) < 0 or stride < dtype.itemsize*width
                    or within + (count-1)*stride + dtype.itemsize*width > view["byteLength"]
                    or start + view["byteLength"] > len(self.binary)):
                raise ValueError(f"Accessor {index}: ungültige Puffergrenzen.")
            raw = np.ndarray((count, width), dtype, self.binary, start+within, (stride, dtype.itemsize))
        if ac.get("normalized") and limit:
            data = np.maximum(raw.astype(float)/limit, -1)
        else:
            data = raw.astype(float if dtype.kind == "f" else np.int64)
        if dtype.kind == "f" and not np.isfinite(data).all():
            raise ValueError(f"Accessor {index}: enthält NaN oder unendliche Werte.")
        self._accessors[index] = data
        return data

    # Knoten, Skelette und Netzteile

    def _read_nodes(self):
        nodes = self.doc.get("nodes", [])
        self.names = [n.get("name") or f"Knoten {i}" for i, n in enumerate(nodes)]
        self.parent = [-1]*len(nodes)
        for i, node in enumerate(nodes):
            for child in node.get("children", []):
                if not 0 <= child < len(nodes) or self.parent[child] >= 0:
                    raise ValueError("Ungültige Knotenhierarchie.")
                self.parent[child] = i
        self.order = [i for i, p in enumerate(self.parent) if p < 0]
        for i in self.order:
            self.order.extend(nodes[i].get("children", []))
        if len(self.order) != len(nodes):
            raise ValueError("Knotenhierarchie enthält einen Kreis.")
        self.trs, self.fixed = [], {}
        for i, node in enumerate(nodes):
            self.trs.append((np.array(node.get("translation", (0, 0, 0)), float),
                             np.array(node.get("rotation", (0, 0, 0, 1)), float),
                             np.array(node.get("scale", (1, 1, 1)), float)))
            if "matrix" in node:
                self.fixed[i] = np.array(node["matrix"], float).reshape(4, 4).T
        scenes = self.doc.get("scenes")
        live = set(scenes[self.doc.get("scene", 0)].get("nodes", []) if scenes else self.order)
        for i in self.order:
            if self.parent[i] in live:
                live.add(i)
        self.live = live

    def world(self, pose=None, count=1):
        """Weltmatrizen (Zeit, Knoten, 4, 4). Ohne Pose gilt die Ruhelage der Datei."""
        pose = pose or {}
        result = np.zeros((count, len(self.order), 4, 4))
        for i in self.order:
            if i in self.fixed and not any((i, c) in pose for c in CHANNELS):
                local = np.broadcast_to(self.fixed[i], (count, 4, 4))
            else:
                t, q, s = (pose.get((i, c), np.broadcast_to(rest, (count, len(rest))))
                           for c, rest in zip(CHANNELS, self.trs[i]))
                local = compose(t, q, s)
            up = self.parent[i]
            result[:, i] = local if up < 0 else result[:, up] @ local
        return result

    def _read_slots(self):
        """Ein Slot ist ein Gelenk eines Skins oder ein starrer Netzknoten."""
        self.slots, self.inverse, self.skin_slots = [], [], []
        for skin in self.doc.get("skins", []):
            joints = skin["joints"]
            inverse = (self.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
                       if "inverseBindMatrices" in skin else np.tile(np.eye(4), (len(joints), 1, 1)))
            if len(inverse) < len(joints) or (joints and not 0 <= min(joints) <= max(joints) < len(self.names)):
                raise ValueError("Skin mit ungültigen Gelenken oder Bindematrizen.")
            self.skin_slots.append(np.arange(len(joints))+len(self.slots))
            self.slots.extend(joints)
            self.inverse.extend(inverse[:len(joints)])

    def slot_matrices(self, world):
        return np.einsum("tsij,sjk->tsik", world[:, self.slots], np.array(self.inverse))[:, :, :3]

    def slot_name(self, slot):
        return self.names[self.slots[slot]]

    def _read_parts(self):
        self.parts = []
        rest, meshes = self.world()[0], self.doc.get("meshes", [])
        for node in self.order:
            info = self.doc["nodes"][node]
            if node not in self.live or "mesh" not in info:
                continue
            mesh = meshes[info["mesh"]]
            for i, prim in enumerate(mesh["primitives"]):
                if prim.get("mode", 4) in (0, 1, 2, 3):
                    continue  # Punkte und Linien haben keine Fläche.
                self.parts.append(self._part(node, info, mesh, i, prim))
        if not self.parts:
            raise ValueError("Keine Dreiecke in der aktiven Szene.")
        skinned = self.slot_matrices(rest[None])[0]
        for part in self.parts:
            part.world, _ = skin(skinned, part.joints, part.weights, part.pos)

    def _part(self, node, info, mesh, index, prim):
        name = mesh.get("name") or self.names[node]
        attributes = prim["attributes"]
        pos = self.accessor(attributes["POSITION"]).astype(float)
        count = len(pos)
        faces = self.accessor(prim["indices"])[:, 0] if "indices" in prim else np.arange(count)
        mode = prim.get("mode", 4)
        if mode == 5:
            tri = np.stack([faces[:-2], faces[1:-1], faces[2:]], axis=1)
            tri[1::2] = tri[1::2, ::-1]
        elif mode == 6:
            tri = np.stack([np.broadcast_to(faces[:1], len(faces)-2), faces[1:-1], faces[2:]], axis=1)
        elif len(faces) % 3:
            raise ValueError(f"{name}: unvollständige Dreiecksliste.")
        else:
            tri = faces.reshape(-1, 3)
        if not len(tri) or tri.max() >= count:
            raise ValueError(f"{name}: ungültige Indexliste.")

        def stacked(prefix):
            found = []
            while f"{prefix}_{len(found)}" in attributes:
                found.append(self.accessor(attributes[f"{prefix}_{len(found)}"]))
            return found
        uv, colors = stacked("TEXCOORD"), stacked("COLOR")
        joints, weights = stacked("JOINTS"), stacked("WEIGHTS")
        if any(len(a) != count for a in uv+colors+joints+weights):
            raise ValueError(f"{name}: Attribute mit unterschiedlicher Länge.")
        raw = None
        if "skin" in info and joints and len(joints) == len(weights):
            table = self.skin_slots[info["skin"]]
            joints, weights = np.concatenate(joints, axis=1), np.concatenate(weights, axis=1).astype(float)
            if joints[weights > 0].max(initial=0) >= len(table) or (weights < 0).any():
                raise ValueError(f"{name}: Gewichte zeigen auf unbekannte Gelenke.")
            raw = weights
            joints = table[np.where(joints < len(table), joints, 0)]
            total = weights.sum(axis=1)
            weights = weights/np.where(total > 0, total, 1)[:, None]
            joints[total <= 0, 0], weights[total <= 0, 0] = table[0], 1
        else:
            self.slots.append(node)
            self.inverse.append(np.eye(4))
            joints, weights = np.full((count, 1), len(self.slots)-1), np.ones((count, 1))
        return Part(mesh=name, mesh_id=info["mesh"], index=index, single=len(mesh["primitives"]) == 1, node=node,
                    material=prim.get("material"), pos=pos, tri=tri, uv=uv, normals="NORMAL" in attributes,
                    color=colors[0].astype(float) if colors else None, joints=joints, weights=weights,
                    raw_weights=raw, skin=info.get("skin") if raw is not None else None)

    def _clip(self, index, data):
        channels = {}
        for channel in data.get("channels", []):
            target = channel["target"]
            if "node" not in target or target["path"] not in CHANNELS:
                continue  # Morphziele bewegen keine Gelenke.
            sampler = data["samplers"][channel["sampler"]]
            kind = sampler.get("interpolation", "LINEAR")
            times, values = self.accessor(sampler["input"])[:, 0], self.accessor(sampler["output"]).astype(float)
            width = CHANNELS[target["path"]]
            if values.shape != (len(times)*(3 if kind == "CUBICSPLINE" else 1), width) or (np.diff(times) < 0).any():
                raise ValueError(f"Animation {index}: ungültige Schlüsselbilder.")
            channels[target["node"], target["path"]] = (
                times, values.reshape(-1, 3, width) if kind == "CUBICSPLINE" else values, kind)
        return Clip(data.get("name") or f"Animation {index}", channels) if channels else None

    # Materialien und Bilder

    def texture(self, info):
        """Bildnummer, UV-Kanal und UV-Transformation eines Texturverweises."""
        if not info:
            return None
        tex = self.doc["textures"][info["index"]]
        extra = tex.get("extensions", {})
        image = next((extra[k]["source"] for k in ("EXT_texture_webp", "KHR_texture_basisu") if k in extra),
                     tex.get("source"))
        move = info.get("extensions", {}).get("KHR_texture_transform", {})
        return dict(image=image, channel=move.get("texCoord", info.get("texCoord", 0)), move=move or None)

    def coordinates(self, part, texture=None):
        """UV-Koordinaten im Raum der Textur oder None ohne passenden Kanal."""
        channel = texture["channel"] if texture else 0
        if channel >= len(part.uv):
            return None
        uv = part.uv[channel].astype(float)
        if texture and texture["move"]:
            move = texture["move"]
            c, s = np.cos(move.get("rotation", 0)), np.sin(move.get("rotation", 0))
            uv = uv*np.array(move.get("scale", (1, 1)))
            uv = np.stack([c*uv[:, 0]+s*uv[:, 1], c*uv[:, 1]-s*uv[:, 0]], axis=1) + move.get("offset", (0, 0))
        return uv

    def image_name(self, index):
        return self.doc["images"][index].get("name") or f"Bild {index}"

    def image(self, index):
        """RGBA-Pixel als Feld (Höhe, Breite, 4) mit Werten von 0 bis 255."""
        from PIL import Image

        if index is None:
            raise ValueError("Textur ohne Bildquelle.")
        if index not in self._images:
            info = self.doc["images"][index]
            if "bufferView" not in info:
                raise ValueError(f"{self.image_name(index)}: Bild liegt nicht in der GLB.")
            view = self.doc["bufferViews"][info["bufferView"]]
            start = view.get("byteOffset", 0)
            data = bytes(self.binary[start:start+view["byteLength"]])
            try:
                with Image.open(io.BytesIO(data)) as picture:
                    self._images[index] = np.asarray(picture.convert("RGBA"))
            except (OSError, Image.DecompressionBombError) as exc:
                raise ValueError(f"{self.image_name(index)}: Bild nicht lesbar "
                                 f"({info.get('mimeType', 'unbekannt')}).") from exc
        return self._images[index]


def skin(matrices, joints, weights, pos):
    """Punkte und gemischte 3x3-Matrizen für eine Pose. matrices hat die Form (Slots, 3, 4)."""
    flat = matrices.reshape(len(matrices), 12)
    mix = sum(weights[:, k, None]*flat[joints[:, k]] for k in range(joints.shape[1])).reshape(-1, 3, 4)
    return np.einsum("vij,vj->vi", mix[:, :, :3], pos) + mix[:, :, 3], mix[:, :, :3]


def read(path):
    try:
        return Glb(path)
    except (IndexError, KeyError, TypeError, AttributeError, struct.error, json.JSONDecodeError, OverflowError) as exc:
        raise ValueError(f"Keine lesbare GLB 2.0 ({type(exc).__name__}: {exc}).") from exc
