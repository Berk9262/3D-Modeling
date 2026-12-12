"""Verlustfreie EXT_meshopt_compression für eingebettete GLB-Vertexdaten."""
from ctypes import CDLL, c_int, c_size_t, c_void_p, create_string_buffer
import json
from pathlib import Path
import struct

from check_glb_uv import decode

EXT = "EXT_meshopt_compression"


class VertexCodec:
    """Nur die öffentliche C-API einer ausdrücklich ausgewählten lokalen Bibliothek."""

    def __init__(self, path):
        lib = CDLL(str(Path(path).resolve(strict=True)))
        try:
            self.bound = lib.meshopt_encodeVertexBufferBound
            self.bound.argtypes = [c_size_t, c_size_t]
            self.bound.restype = c_size_t
            self.encode = lib.meshopt_encodeVertexBuffer
            self.encode.argtypes = [c_void_p, c_size_t, c_void_p, c_size_t, c_size_t]
            self.encode.restype = c_size_t
            self.decode = lib.meshopt_decodeVertexBuffer
            self.decode.argtypes = [c_void_p, c_size_t, c_size_t, c_void_p, c_size_t]
            self.decode.restype = c_int
            lib.meshopt_encodeVertexVersion.argtypes = [c_int]
            lib.meshopt_encodeVertexVersion.restype = None
            lib.meshopt_encodeVertexVersion(0)  # EXT verwendet Bitstream 0
        except AttributeError as exc:
            raise ValueError("Keine kompatible meshoptimizer-Bibliothek.") from exc

    def pack(self, raw, stride):
        count = len(raw) // stride
        cap = self.bound(count, stride)
        dst = create_string_buffer(cap)
        n = self.encode(dst, cap, raw, count, stride)
        if not n or n > cap or dst[0] != b'\xa0':
            raise ValueError("Vertex-Kompression fehlgeschlagen.")
        unpacked = create_string_buffer(len(raw))
        if self.decode(unpacked, count, stride, dst, n) or unpacked.raw != raw:
            raise ValueError("Vertexdaten nach Dekompression verändert.")
        return dst.raw[:n]


def align(buf):
    buf.extend(b'\0' * (-len(buf) % 4))


def compress(path, output, codec):
    doc, data = decode(path)
    if any(n in doc.get('extensionsUsed', []) for n in (EXT, 'KHR_meshopt_compression', 'KHR_draco_mesh_compression')):
        raise ValueError("Eingabe muss unkomprimiert sein.")
    # Nur vollständige Vertex-Views. Indizes, Animation, Bindematrizen und Bilder bleiben roh.
    refs = {}
    for ac in doc['accessors']:
        refs.setdefault(ac.get('bufferView'), []).append(ac)
    fallback_size = 0
    result = bytearray()
    packed = 0
    for i, view in enumerate(doc['bufferViews']):
        start, length = view.get('byteOffset', 0), view['byteLength']
        if (start < 0 or length <= 0 or start+length > len(data) or view.get('buffer', 0) != 0
                or view.get('extensions')):
            raise ValueError("Ungültige oder erweiterte BufferView.")
        raw = bytes(data[start:start+length])
        payload = raw
        stride = view.get('byteStride', 0)
        if not stride and len(refs.get(i, [])) == 1:
            ac = refs[i][0]
            count = ac['count']
            if count > 0 and length % count == 0 and not ac.get('byteOffset'):
                stride = length // count
        align(result)
        view['byteOffset'] = len(result)
        if view.get('target') == 34962 and 4 <= stride <= 256 and not stride % 4 and not length % stride:
            candidate = codec.pack(raw, stride)
            if len(candidate) < length:
                payload = candidate
                view['extensions'] = {EXT: dict(buffer=0, byteOffset=len(result),
                    byteLength=len(candidate), mode='ATTRIBUTES', byteStride=stride, count=length//stride)}
                view['buffer'] = 1
                view['byteOffset'] = fallback_size
                fallback_size += length
                packed += 1
        result.extend(payload)
    if not packed:
        raise ValueError("Keine komprimierbare Vertex-View.")
    for key in ('extensionsUsed', 'extensionsRequired'):
        doc.setdefault(key, []).append(EXT)
    doc['buffers'][0]['byteLength'] = len(result)
    doc['buffers'].append(dict(byteLength=fallback_size, extensions={EXT: {'fallback': True}}))
    meta = json.dumps(doc, separators=(',', ':')).encode()
    meta += b' ' * (-len(meta) % 4)
    align(result)
    size = 28 + len(meta) + len(result)
    if size >= path.stat().st_size:
        raise ValueError("Kein Größenvorteil. Original behalten.")
    with output.open('xb') as f:
        f.write(struct.pack('<4sIII4s', b'glTF', 2, size, len(meta), b'JSON'))
        f.write(meta)
        f.write(struct.pack('<I4s', len(result), b'BIN\0'))
        f.write(result)
    return dict(extension=EXT, verified_views=packed, bytes=size)
