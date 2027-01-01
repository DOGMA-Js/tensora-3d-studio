"""Bake the independent A13 pose into a disposable view of a Studio rig.

The browser transmits a native-vertex residual in the bind frame. Keep the
existing shape and expression morphs, their weights and the bind matrices.
"""
import base64

import numpy as np

NATIVE = 37_105
RECORD = np.dtype([("id", "<u2"), ("xyz", "<i2", (3,))])


def decode(payload):
    """Strict, canonical Base64 of sorted <Hhhh records, in micrometres."""
    if type(payload) is not str or not 0 < len(payload) <= 65_536:
        raise ValueError("A13 payload size")
    raw = base64.b64decode(payload, validate=True)
    if not raw or len(raw) % RECORD.itemsize or base64.b64encode(raw).decode("ascii") != payload:
        raise ValueError("A13 record size")
    records = np.frombuffer(raw, dtype=RECORD)
    ids = records["id"]
    if ids[-1] >= NATIVE or np.any(ids[1:] <= ids[:-1]):
        raise ValueError("A13 vertex order")
    if not np.all(np.any(records["xyz"], axis=1)):
        raise ValueError("A13 empty record")
    delta = np.zeros((NATIVE, 3), dtype="<f4")
    delta[ids] = records["xyz"].astype(np.float64) * 1e-6
    return delta


class _RigView:
    """Read-through overlay. Only position and normal blocks use extra memory."""

    def __init__(self, fp, patches):
        self._fp = fp
        self._patches = sorted(patches.items())

    def fileno(self):
        return self._fp.fileno()

    def seek(self, *args):
        return self._fp.seek(*args)

    def read(self, size=-1):
        start = self._fp.tell()
        data = self._fp.read(size)
        for offset, patch in self._patches:
            lo, hi = max(start, offset), min(start + len(data), offset + len(patch))
            if lo < hi:
                data = data[:lo-start] + patch[lo-offset:hi-offset] + data[hi-start:]
        return data


def pose_view(fp, doc, origin, payload):
    """Apply sparse displacements once per render vertex, welding UV normals."""
    md = doc["extras"]["gnm"]
    if (md["mode"] != "body" or md["nativeCount"] != NATIVE or
            not md.get("adaptive") or len(doc["skins"][0]["joints"]) != 108):
        raise ValueError("A13 requires an adaptive GNM body")
    delta = decode(payload)
    patches = {}

    def read(view, dtype, count, offset=0):
        v = doc["bufferViews"][view]
        n = np.dtype(dtype).itemsize * count
        if v["buffer"] or v.get("byteStride") or not 0 <= offset <= v["byteLength"] - n:
            raise ValueError("A13 buffer view")
        start = origin + v.get("byteOffset", 0) + offset
        fp.seek(start)
        return np.frombuffer(fp.read(n), dtype, count=count), start

    def accessor(key, vec=True):
        a = doc["accessors"][key]
        if "sparse" in a or a["type"] != ("VEC3" if vec else "SCALAR"):
            raise ValueError("A13 accessor type")
        dtype = ({5126: "<f4"} if vec else {5123: "<u2", 5125: "<u4"})[a["componentType"]]
        values, offset = read(a["bufferView"], dtype, a["count"] * (3 if vec else 1),
                              a.get("byteOffset", 0))
        return values.reshape(-1, 3), offset

    positions = np.zeros((NATIVE, 3), dtype="<f4")
    seen = np.zeros(NATIVE, dtype=bool)
    maps, normal_maps, triangles = {}, {}, []
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            key = prim["attributes"]["POSITION"]
            if key not in maps:
                xyz, start = accessor(key)
                ids, _ = read(md["maps"][str(key)], "<u2", len(xyz))
                if np.any(ids >= NATIVE):
                    raise ValueError("A13 vertex mapping")
                maps[key] = ids
                xyz = xyz + delta[ids]
                positions[ids], seen[ids] = xyz, True
                a = doc["accessors"][key]
                a.update(min=xyz.min(axis=0).tolist(), max=xyz.max(axis=0).tolist())
                patches[start] = xyz.astype("<f4", copy=False).tobytes()
            ids = maps[key]
            normal_maps[prim["attributes"]["NORMAL"]] = ids
            triangles.append(ids[accessor(prim["indices"], False)[0]])

    if not np.all(seen):
        raise ValueError("A13 incomplete native mesh")
    tri = np.concatenate(triangles)
    if tri.shape != (74_000, 3):
        raise ValueError("A13 triangle count")
    # Keep untouched normals bit-identical. Include the full one-ring of
    # every displaced vertex and accumulate all incident triangle normals.
    dirty = np.any(delta != 0, axis=1)
    dirty[tri[dirty[tri].any(axis=1)]] = True
    a, b, c = positions[tri].transpose(1, 0, 2)
    cross = np.cross(b - a, c - a)
    normal = np.zeros((NATIVE, 3), dtype=np.float64)
    for corner in tri.T:
        np.add.at(normal, corner, cross)
    length = np.linalg.norm(normal, axis=1)
    dirty &= length > 1e-20
    normal[dirty] /= length[dirty, None]
    for key, ids in normal_maps.items():
        values, start = accessor(key)
        if len(values) != len(ids):
            raise ValueError("A13 normal mapping")
        values = values.copy()
        values[dirty[ids]] = normal[ids[dirty[ids]]]
        patches[start] = values.tobytes()
    return _RigView(fp, patches)
