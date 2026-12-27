"""Regression cases for the independent lining chart in old and new bakes."""
import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

import cv2
import numpy as np

ROOT = str(Path(__file__).resolve().parents[1])
with patch.object(sys, 'path', [ROOT, *sys.path]):
    from engine.oral_atlas import paint, repair_pack
    from engine.rig import Pack


def chart():
    return np.array([[[4.25, 3.5], [14.25, 3.5], [4.25, 13.5]],
                     [[14.25, 3.5], [14.25, 13.5], [4.25, 13.5]],
                     [[21., 4.], [28., 9.], [23., 14.]]])


def old_pack(overlap=False):
    # Two primitives share an image block through different image entries.
    # The embedded PNG precedes geometry so resizing it must move the views.
    pack = Pack.__new__(Pack)
    pack.data = bytearray()
    doc = pack.doc = dict(bufferViews=[], accessors=[], images=[], textures=[], materials=[])
    atlas = np.full((24, 32, 3), [171, 189, 241], 'uint8')
    block = pack.block(cv2.imencode('.png', atlas)[1])
    coords = chart()
    if overlap:
        coords[2] = coords[0]
    uv = ((coords.reshape(-1, 2) + .5) / [32, 24]).astype('<f4')
    pos = pack.attr(np.zeros((9, 3), '<f4'), 'VEC3')
    tex = pack.attr(uv, 'VEC2')
    prims = []
    for i, indices in enumerate((np.arange(6), np.arange(6, 9))):
        doc['images'].append(dict(bufferView=block, mimeType='image/png'))
        doc['textures'].append(dict(source=i))
        doc['materials'].append(dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=i))))
        prims.append(dict(attributes=dict(POSITION=pos, TEXCOORD_0=tex), material=i,
                          indices=pack.attr(indices.astype('<u2'), 'SCALAR', 5123, False)))
    doc['meshes'] = [dict(primitives=prims)]
    # One wall face uses only one lining vertex, like the inner lip boundary.
    groups = dict(mouth_sock=np.array([1, 1, 1, 1, 0, 0, 0, 0, 0], bool))
    return pack, {pos: np.arange(9)}, groups, atlas


class OralAtlasTests(TestCase):
    def test_bilinear_footprint_channels_depth_and_repeat(self):
        rgb = np.full((24, 32, 3), [234, 189, 173], 'uint8')
        original = rgb.copy()
        bgr = rgb[:, :, ::-1].copy()
        uv, walls = chart(), [True, True, False]
        self.assertTrue(paint(rgb, uv, walls, bgr=False))
        self.assertTrue(paint(bgr, uv, walls))
        np.testing.assert_array_equal(rgb, bgr[:, :, ::-1])
        expected = np.zeros(original.shape[:2], bool)
        expected[3:15, 4:16] = True
        np.testing.assert_array_equal((rgb != original).any(2), expected)
        self.assertTrue(np.all(rgb[4, 8] < rgb[13, 8]))
        self.assertGreater(rgb[13, 8, 0], rgb[13, 8, 2])
        self.assertFalse(paint(rgb, uv, walls, bgr=False))
        np.testing.assert_array_equal(rgb, bgr[:, :, ::-1])

    def test_triangle_bounding_boxes_can_overlap_but_texels_cannot(self):
        atlas = np.full((24, 32, 3), 200, 'uint8')
        uv = chart()
        uv[2] = [[12., 12.], [14., 10.], [12., 14.]]
        self.assertTrue(paint(atlas, uv[[0, 2]], [True, False]))
        self.assertTrue((atlas[12, 12] == 200).all())
        # The triangles have a gap, but both sample column 15.
        uv[2] = [[15.75, 5.], [20., 7.], [15.75, 12.]]
        before = atlas.copy()
        self.assertFalse(paint(atlas, uv, [True, True, False]))
        np.testing.assert_array_equal(atlas, before)

    def test_old_glb_preserves_all_non_image_blocks_and_second_pass(self):
        pack, maps, groups, original = old_pack()

        def blocks():
            return [bytes(pack.data[v['byteOffset']:v['byteOffset']+v['byteLength']])
                    for v in pack.doc['bufferViews']]

        previous = blocks()
        result = repair_pack(pack, maps, groups)
        self.assertEqual(json.loads(json.dumps(result)), dict(applied=True, faces=2))
        png, *others = blocks()
        self.assertEqual(others, previous[1:])
        actual = cv2.imdecode(np.frombuffer(png, 'uint8'), cv2.IMREAD_UNCHANGED)
        self.assertTrue(paint(original, chart(), [True, True, False]))
        np.testing.assert_array_equal(actual, original)
        snapshot = bytes(pack.data), json.dumps(pack.doc)
        self.assertFalse(repair_pack(pack, maps, groups)['applied'])
        self.assertEqual(snapshot, (bytes(pack.data), json.dumps(pack.doc)))

    def test_shared_image_overlap_skips_entire_repair(self):
        pack, maps, groups, _ = old_pack(overlap=True)
        snapshot = bytes(pack.data), json.dumps(pack.doc)
        self.assertFalse(repair_pack(pack, maps, groups)['applied'])
        self.assertEqual(snapshot, (bytes(pack.data), json.dumps(pack.doc)))
