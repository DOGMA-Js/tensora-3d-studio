"""Generate a local A13 integration fixture with the installed GNM Body v4.

No proprietary assets are included in this script. Keep generated files private.
Run from the Studio checkout with its Python environment, for example:
python tests/generate_a13_fixture.py --out qa/a13.glb
Use --body to explicitly locate the original gnm_body.npz. The mesh is
the untextured GNM A-pose at native resolution, without UV splits by default.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def make_source(rig, ref, path: Path, split_uv: bool) -> None:
    xyz = ref["template_vertex_positions"].astype("<f4")
    faces = ref["triangles"]
    if xyz.shape != (37105, 3) or faces.shape != (74000, 3):
        raise ValueError("GNM Body v4 native template required")
    groups = dict(zip(ref["vertex_group_names"], ref["vertex_groups"] > .5))
    normals = np.zeros_like(xyz)
    a, b, c = xyz[faces].transpose(1, 0, 2)
    face_normals = np.cross(b - a, c - a)
    for corner in faces.T:
        np.add.at(normals, corner, face_normals)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-20)

    # Pack only supplies an importer, so initialize its empty glTF fields here.
    pack = rig.Pack.__new__(rig.Pack)
    pack.data = bytearray()
    primitives = []
    pack.doc = dict(asset={"version": "2.0"}, buffers=[{}], bufferViews=[],
                    accessors=[], scenes=[{"nodes": [0]}], scene=0, nodes=[{"mesh": 0}],
                    materials=[{"name": "Untextured"}],
                    meshes=[{"name": "GNM Body", "primitives": primitives}])
    attrs = {}
    parts = rig.sections("body", faces, groups)
    if split_uv:
        uv = ref["triangle_uvs"].reshape(-1, 2).astype("<f4")
        native_uv, inverse = np.unique(
            np.column_stack((faces.ravel(), uv)), axis=0, return_inverse=True)
        native = native_uv[:, 0].astype(int)
        if len(native) >= 65536:
            raise ValueError("Too many render vertices for Studio")
        attrs["TEXCOORD_0"] = pack.attr(native_uv[:, 1:].astype("<f4"), "VEC2")
        # Match sections against original face IDs, preserving corner order.
        by_face = {tuple(row): idx for idx, row in enumerate(faces)}
        if len(by_face) != len(faces):
            raise ValueError("UV mapping requires unambiguous oriented triangles")
        indices = inverse.reshape(-1, 3)
        parts = [indices[[by_face[tuple(r)] for r in part]] for part in parts]
        xyz, normals = xyz[native], normals[native]
    attrs["POSITION"] = pack.attr(xyz, "VEC3")
    attrs["NORMAL"] = pack.attr(normals, "VEC3")
    pack.doc["accessors"][attrs["POSITION"]].update(
        min=xyz.min(0).tolist(), max=xyz.max(0).tolist())
    for part in parts:
        index = pack.attr(part.reshape(-1).astype("<u2"), "SCALAR", 5123, vertex=False)
        primitives.append(dict(attributes=attrs.copy(), indices=index, material=0))
    pack.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path.cwd(), type=Path,
                        help="Studio checkout containing engine/rig.py")
    parser.add_argument("--body", type=Path, help="Original gnm_body.npz")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--joints-only", action="store_true")
    parser.add_argument("--split-uv", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if not (root / "engine/rig.py").is_file():
        parser.error("--root must contain engine/rig.py")
    sys.path.insert(0, str(root))
    from engine import runtime
    body = (args.body or runtime.BODY).resolve()
    if not body.is_file() or body.name != "gnm_body.npz":
        parser.error("--body must point to a local gnm_body.npz")
    if args.out.exists():
        parser.error("--out already exists, choose a new filename")
    # Set only this process's local model references before loading the rig.
    runtime.SHAPES = body.parent
    runtime.BODY = body
    from engine import rig
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "source.glb"
        with np.load(body, allow_pickle=False) as ref:
            make_source(rig, ref, source, args.split_uv)
        rig.build(source, args.out, "body", adaptive=True, joints_only=args.joints_only)
    with args.out.open("rb") as fh:
        header = fh.read(20)
        doc = json.loads(fh.read(int.from_bytes(header[12:16], "little")))
    m = doc["extras"]["gnm"]
    mesh = doc["meshes"][0]
    slots = mesh["primitives"][0]["attributes"]
    counts = dict(native=m["nativeCount"], controls=m["controlCount"],
                  bones=len(doc["skins"][0]["joints"]),
                  render=doc["accessors"][slots["POSITION"]]["count"],
                  triangles=sum(doc["accessors"][p["indices"]]["count"] for p in mesh["primitives"]) // 3,
                  targets=len(mesh.get("weights", [])), helpers=len(m["adaptive"]["helpers"]),
                  bytes=args.out.stat().st_size)
    if (counts["native"], counts["controls"], counts["bones"], counts["triangles"],
        counts["helpers"]) != (37105, 64, 108, 74000, 20):
        raise ValueError(f"Unexpected Studio source metadata: {counts}")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
