"""Pose GLB checks. Set A13_UV_GLB to a generated --split-uv full fixture."""
import base64
from email.message import Message
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import rig_service
from engine import rig_delivery
from engine.a13_surface import decode


def payload(*records):
    return base64.b64encode(b"".join(struct.pack("<Hhhh", *r) for r in records)).decode()


class Surface(unittest.TestCase):
    def test_wire_validation(self):
        raw = payload((0, -1, 20, 3), (37104, 462, 0, -1921))
        np.testing.assert_allclose(decode(raw)[-1], [.000462, 0, -.001921])
        for bad in [None, 1, "", "!xx", "AH4=", raw + "=", "A" * 65537,
                    payload((3, 0, 0, 0)), payload((37105, 1, 2, 3)),
                    payload((3, 1, 1, 1), (3, 2, 1, 1)),
                    payload((4, 1, 1, 1), (3, 2, 1, 1))]:
            with self.subTest(bad=str(bad)[:30]), self.assertRaises(ValueError):
                decode(bad)

    @unittest.skipUnless(os.getenv("A13_UV_GLB"), "A13_UV_GLB fixture needed")
    def test_pose_route(self):
        fixture = Path(os.environ["A13_UV_GLB"])
        digest = rig_delivery.file_digest(fixture)
        with fixture.open("rb") as fp:
            doc, origin = rig_delivery.read_header(fp)
            attrs = doc["meshes"][0]["primitives"][0]["attributes"]
            key = attrs["POSITION"]
            view = doc["bufferViews"][doc["extras"]["gnm"]["maps"][str(key)]]
            fp.seek(origin+view["byteOffset"])
            ids = np.frombuffer(fp.read(view["byteLength"]), "<u2")

        def values(path, kind):
            with path.open("rb") as fp:
                fp.read(12)
                size = struct.unpack("<I",fp.read(4))[0]
                fp.read(4)
                doc = json.loads(fp.read(size))
                acc = doc["accessors"][attrs[kind]]
                view = doc["bufferViews"][acc["bufferView"]]
                fp.seek(28 + size + view["byteOffset"])
                return np.frombuffer(fp.read(view["byteLength"]), "<f4").reshape(-1,3), doc

        before, _ = values(fixture,"POSITION")
        duplicate = int(np.flatnonzero(np.bincount(ids)>1)[0])
        state = dict(rotation=[[0,0,0,1]]*108, weights=[0]*len(doc["meshes"][0]["weights"]))
        state["weights"][0] = .25

        class Handler:
            headers = Message()
            def error(self, code, *args): return code
            def reply(self, code, data): return code

        handler=Handler()
        def request(data):
            return rig_service.package(handler, "body", "model", "export", json.dumps(data).encode())

        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)/"output.glb"
            def deliver(key,variant,action,mode,chunks,**kw):
                with out.open("wb") as dest:
                    for block in chunks:
                        dest.write(block)
                return True
            with patch.object(rig_service,"materialize",return_value=fixture), \
                    patch.object(rig_delivery,"deliver",side_effect=deliver):
                state["a13Surface"]=payload((duplicate, 1230, -500, 600))
                self.assertEqual(request(state),400)
                handler.headers["X-Tensora-Rig"]="2.7.4"
                self.assertEqual(request({**state,"a13Surface":"###"}),400)
                self.assertEqual(request(state),200)
                after, exported = values(out,"POSITION")
                expected=before.copy()
                expected[ids==duplicate]+=[.00123,-.00050,.00060]
                np.testing.assert_allclose(after,expected,atol=1e-7,rtol=0)
                self.assertEqual(exported["meshes"][0]["weights"],state["weights"])
                self.assertNotIn("extras",exported)
                normals,_=values(out,"NORMAL")
                self.assertTrue(np.isfinite(normals).all())
                self.assertEqual(len(np.unique(normals[ids==duplicate],axis=0)),1)
                del state["a13Surface"]
                self.assertEqual(request(state),200)
                np.testing.assert_array_equal(values(out,"POSITION")[0],before)
        self.assertEqual(digest,rig_delivery.file_digest(fixture))
