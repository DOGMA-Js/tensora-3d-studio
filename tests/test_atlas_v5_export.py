"""Exercise V5 transfers with synthetic sections and a split UV seam."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from engine import atlas_v5_export as atlas, rig


class TestAtlasExport(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / 'edited'
        self.out.mkdir()
        # Two body triangles share a duplicated corner; five other materials
        # stand in for the eye and lip sections of a normal Studio GLB.
        quad = np.array([[0,0,0], [1,0,0], [1,1,0], [0,1,0]], dtype='<f4')
        self.xyz = np.vstack([quad] + [quad[:3] + i for i in range(1, 6)])
        self.tri = np.vstack([[[0,1,2], [0,2,3]], np.arange(4,19).reshape(5,3)])
        names = ['eye_interiors','irises','pupils','upper_lip','eye_exteriors','lower_lip']
        groups = np.zeros((6, 19))
        for i in range(5):
            groups[i, self.tri[i+2]] = 1
        asset = self.root / 'body.npz'
        np.savez(asset, vertex_groups=groups, vertex_group_names=names, triangles=self.tri,
                 template_vertex_positions=self.xyz)
        stub = patch.object(atlas, 'BODY', asset)
        stub.start()
        self.addCleanup(stub.stop)
        pack = rig.Pack.__new__(rig.Pack)
        pack.data = bytearray()
        prims = []
        pack.doc = dict(asset={'version':'2.0'}, buffers=[{}], bufferViews=[], accessors=[],
                        meshes=[dict(primitives=prims)])
        split = np.vstack([self.xyz, self.xyz[0]])
        normal = np.zeros_like(split)
        normal[:, 2] = 1
        attr = dict(POSITION=pack.attr(split, 'VEC3'), NORMAL=pack.attr(normal, 'VEC3'),
                    TEXCOORD_0=pack.attr(split[:, :2].copy(), 'VEC2'))
        uvtri = self.tri.copy()
        uvtri[1,0] = 19
        for part in [uvtri[:2], *uvtri[2:]]:
            ix = pack.attr(part.ravel().astype('<u4'), 'SCALAR', 5125, vertex=False)
            prims.append(dict(attributes=attr, indices=ix))
        pack.save(self.root / 'model.glb')

    def test_region_map_matches_split_vertices_and_shared_falloff(self):
        base, _, src, _ = atlas.load(self.root, with_mapping=True)
        wall = np.zeros((2, 3, 3, 3))
        wall[0, 0, 0, 2] = .5
        wall[1, 0, 0, 2] = 1.
        wall[:, 1, 1, 0] = -.1
        wall[1, 2, 2, 1] = .02
        data = atlas.region_map(base, src, dict(ids=np.array([0, 1, 2]), wall=wall))
        self.assertEqual(data['ids'], [0, 1, 2, 19])
        self.assertEqual(data['narrow'], [128,0,0, 0,255,0, 0,0,0, 128,0,0])
        self.assertEqual(data['broad'], [255,0,0, 0,255,0, 0,0,255, 255,0,0])
        wall.fill(0)
        self.assertEqual(atlas.region_map(base, src, dict(ids=np.array([0, 1, 2]), wall=wall)),
                         dict(ids=[], narrow=[], broad=[]))

    def test_preview_and_exports(self):
        original = (self.root/'model.glb').read_bytes()
        v, f, src, key = atlas.load(self.root, with_mapping=True)
        self.assertEqual(atlas.preview(v, v, f, src, key)['ids'], [])
        edited = v.copy()
        edited[0, 2] = .02
        data = atlas.preview(v, edited, f, src, key)
        self.assertEqual(data['ids'], [0,1,2,3,19])
        self.assertEqual(data['positionId'], key)
        for kind in ('glb','obj'):
            atlas.save(self.root, self.out/('model.' + kind), edited, kind)
        positions, faces = atlas.load(self.out)
        np.testing.assert_array_equal(positions, edited)
        np.testing.assert_array_equal(faces, f)
        packed = rig.Pack(self.out/'model.glb')
        ids = data['ids']
        appended = np.array(data['delta']).reshape(-1, 3)
        np.testing.assert_array_equal(packed.read(key)[ids], v[src[ids]] + appended)
        normals = packed.read(1)[ids]
        np.testing.assert_array_equal(normals.ravel(), data['normals'])
        np.testing.assert_array_equal(normals[0], normals[-1])
        np.testing.assert_allclose(np.linalg.norm(normals,axis=1), 1, atol=1e-6)
        obj = np.loadtxt(self.out/'model.obj', usecols=(1,2,3))
        np.testing.assert_allclose(obj[:len(v)], edited)
        np.testing.assert_array_equal(obj[len(v):], f + 1)
        self.assertEqual(original, (self.root/'model.glb').read_bytes())

    def test_reopen_legacy_and_sparse_rest(self):
        base, _ = atlas.load(self.root)
        previous = self.root / 'base.glb'
        previous.write_bytes((self.root / 'model.glb').read_bytes())
        edited = base.copy()
        edited[[0, 3], 2] += .012
        np.testing.assert_array_equal(atlas.read_rest(previous, edited), base)
        rest = self.root / 'atlas-rest.bin'
        atlas.write_rest(rest, base, edited)
        self.assertEqual(rest.stat().st_size, 32)
        np.testing.assert_array_equal(atlas.read_rest(rest, edited), base)
        rest.write_bytes(rest.read_bytes()*2)
        with self.assertRaises(ValueError):
            atlas.read_rest(rest, edited)

    def test_reject_invalid(self):
        with self.assertRaises(ValueError):
            atlas.save(self.root, self.out/'model.glb', self.xyz * np.nan, 'glb')
        with self.assertRaises(ValueError):
            atlas.save(self.root, self.out/'model.glb', self.xyz, 'invalid')
        with self.assertRaises(FileExistsError):
            atlas.save(self.root, self.root/'model.glb', self.xyz, 'glb')


if __name__ == '__main__':
    unittest.main()
