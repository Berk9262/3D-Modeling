"""Prüft die UV-Fläche indizierter und unindizierter Dreiecke eines eingebetteten GLB."""
import argparse
import json
import math
from pathlib import Path
import struct
import sys

TYPES = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}


def decode(path):
    blob = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", blob)
    if (magic, version, length) != (b"glTF", 2, len(blob)):
        raise ValueError("Kein vollständiger GLB-2.0-Container.")
    chunks = {}
    offset = 12
    while offset < length:
        size, kind = struct.unpack_from("<I4s", blob, offset)
        offset += 8
        if size % 4 or offset + size > length or kind in chunks:
            raise ValueError("Fehlerhafte GLB-Chunkgrenze.")
        chunks[kind] = memoryview(blob)[offset:offset+size]
        offset += size
    doc = json.loads(bytes(chunks[b"JSON"]))
    if len(doc["buffers"]) != 1 or "uri" in doc["buffers"][0]:
        raise ValueError("Ein eingebetteter, unkomprimierter Puffer wird benötigt.")
    return doc, chunks[b"BIN\0"]


def values(doc, binary, index, shape):
    ac = doc["accessors"][index]
    if ac["type"] != shape or "sparse" in ac:
        raise ValueError(f"Accessor {index}: unerwartete Form oder Sparse-Kodierung.")
    view = doc["bufferViews"][ac["bufferView"]]
    if view.get("buffer", 0) != 0 or view.get("extensions"):
        raise ValueError("Komprimierte oder externe BufferViews werden nicht geprüft.")
    kind = ac["componentType"]
    if shape == "VEC2" and kind not in (5126,5121,5123):
        raise ValueError("Nicht unterstützte UV-Kodierung.")
    if shape == "SCALAR" and kind not in (5121,5123,5125):
        raise ValueError("Ungültige Dreiecksindizes.")
    reader = struct.Struct("<" + TYPES[kind] * (2 if shape == "VEC2" else 1))
    stride = view.get("byteStride", reader.size)
    count = ac["count"]
    start = view.get("byteOffset", 0)
    within = ac.get("byteOffset", 0)
    if count < 1 or min(start, within) < 0 or stride < reader.size or start+view["byteLength"] > len(binary):
        raise ValueError("Ungültige Accessor- oder Puffergrenzen.")
    if within + (count-1)*stride + reader.size > view["byteLength"]:
        raise ValueError("Accessor läuft über die BufferView hinaus.")
    result = [reader.unpack_from(binary, start+within+i*stride) for i in range(count)]
    if ac.get("normalized"):
        if shape != "VEC2" or kind not in (5121,5123):
            raise ValueError("Ungültige Normalisierung.")
        limit = 255 if kind == 5121 else 65535
        return [(u/limit,v/limit) for u,v in result]
    return result


def inspect(path, channel):
    doc, binary = decode(path)
    report = []
    for mesh in doc["meshes"]:
        for i, prim in enumerate(mesh["primitives"]):
            if prim.get("mode", 4) != 4:
                raise ValueError("Dieser Test prüft TRIANGLES-Primitives.")
            label = f"{mesh.get('name', 'Mesh')}[{i}]"
            uv_index = prim["attributes"].get(f"TEXCOORD_{channel}")
            if uv_index is None:
                raise ValueError(f"{label} enthält kein TEXCOORD_{channel}.")
            uv = values(doc, binary, uv_index, "VEC2")
            faces = ([v[0] for v in values(doc,binary,prim["indices"],"SCALAR")]
                     if "indices" in prim else range(len(uv)))
            if len(faces) % 3 or not faces or max(faces) >= len(uv):
                raise ValueError(f"{label}: ungültige Indexliste.")
            lost = 0
            for j in range(0,len(faces),3):
                a,b,c = (uv[k] for k in faces[j:j+3])
                area = (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
                if not math.isfinite(area) or abs(area) < 1e-12:
                    lost += 1
            report.append({"primitive": label, "triangles": len(faces)//3, "collapsed_uv": lost})
    if not report:
        raise ValueError("Keine Mesh-Primitives vorhanden.")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file",type=Path)
    cli.add_argument("--channel",type=int,default=0)
    args = cli.parse_args()
    try:
        rows = inspect(args.file,args.channel)
    except (IndexError,KeyError,OSError,TypeError,ValueError,struct.error) as error:
        sys.exit(f"GLB-Prüfung nicht abgeschlossen: {error}")
    print(json.dumps(rows,ensure_ascii=False,indent=2))
    sys.exit(1 if any(row["collapsed_uv"] for row in rows) else 0)
