"""Texture-only pinhole projection for the four combined portrait views."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    import body_portrait
    from body_head_camera import PerspectiveCamera


class TextureProjectionTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, 'path', [ENGINE, *sys.path]))

    def test_combined_options_are_optional_validated_and_separate_from_fit(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (root / 'head').mkdir()
        self.enterContext(patch.object(body_portrait.face, 'progress'))
        cache = self.enterContext(patch.object(body_portrait.face, 'cache_valid', return_value=True))
        self.enterContext(patch.object(body_portrait, 'Portrait', side_effect=lambda *a, **k: SimpleNamespace()))

        def load(options):
            (root / 'portrait.json').write_text(json.dumps(options), encoding='utf8')
            return body_portrait.portrait(root)

        for options in ({}, {'textureDistance': 200}, {'textureFov': 8}, {}):
            self.assertIsNone(load(options).texture_optics)
        for cm, angle in ((40, 4), (500, 100), (200, 8)):
            head = load({'textureDistance': cm, 'textureFov': angle})
            self.assertEqual(head.texture_optics, (cm * 10., float(angle)))
            self.assertFalse(hasattr(head, 'camera_distance_mm'))
            self.assertEqual(cache.call_args.args[2], body_portrait.face.CAMERA_CM)
            self.assertEqual(cache.call_args.kwargs, {'measured': False})
        self.assertTrue(load({'textureMode': 'remove'}).remove_texture)
        self.assertFalse(load({}).remove_texture)
        for cm, angle in ((39, 8), (501, 8), (200, 3), (200, 101), ('200', 8),
                          (200, True), (None, 8), (200, float('nan'))):
            with self.subTest(cm=cm, angle=angle):
                with self.assertRaises(body_portrait.face.InputError):
                    load({'textureDistance': cm, 'textureFov': angle})

    def fixture(self):
        photo = np.full((240, 320, 3), 255, dtype=np.uint8)
        yy, xx = np.indices(photo.shape[:2])
        fg = (abs(xx - 160) < 140) & (abs(yy - 120) < 105)
        photo[fg] = np.column_stack((xx[fg] % 197, yy[fg], (xx[fg] + yy[fg]) % 223))
        xyz = np.array([[-55, 210, -60], [50, 215, -58], [-49, 360, 60], [55, 358, 58],
                        [4, 286, 30], [18, 271, 64], [19, 272, 4]], dtype=float)
        centre = (xyz.min(0) + xyz.max(0)) * .5
        active = xyz / 1000.
        skin = np.ones(len(xyz), dtype=bool)
        head = body_portrait.Portrait.__new__(body_portrait.Portrait)
        head.front = photo
        head.pt = None
        head.active_vertices = active
        head.surface = (active, dict(skin_exterior=skin, ears=~skin), None, None)
        head.cameras = []
        head.photo_cameras = {}
        head._aux_fits = {}
        head.slots = [0, 2, 4, 6]
        for slot in head.slots:
            angle = np.deg2rad(slot * 45.)
            c, s = np.cos(angle), np.sin(angle)
            rotation = np.array([[c, 0., -s], [0., -1., 0.], [s, 0., c]])
            cam = PerspectiveCamera(rotation, centre, 1.2, 0., np.array([158., 123.]))
            if slot in (0, 4):
                head.photo_cameras[slot] = cam
            if slot:
                head._aux_fits[slot] = (None, (photo, fg.astype('uint8')), None, None)
            head.cameras.append((photo, cam.project(xyz), skin.astype(float)))
        head.pt = head.cameras[0][1]
        return head

    def test_partial_portrait_preserves_missing_camera_slots(self):
        head = self.fixture()
        head.slots = [0, 6]
        head.texture_optics = (2200., 8.)
        projected = head._texture_portrait()
        for index in (1, 2):
            self.assertIs(projected.cameras[index], head.cameras[index])
        self.assertFalse(np.array_equal(projected.cameras[3][1], head.cameras[3][1]))

    def test_all_four_views_change_with_each_control_and_keep_centres(self):
        head = self.fixture()
        original = tuple(head.cameras)
        fitted = dict(head.photo_cameras)
        baked = []
        for optics in ((2000., 8.), (1700., 8.), (2000., 10.), (2000., 8.)):
            head.texture_optics = optics
            baked.append(head._texture_portrait())
        for col in range(4):
            def sample(bake):
                image, points, _ = bake.cameras[col]
                return cv2.remap(image, points[:, None], None, cv2.INTER_LINEAR)
            self.assertFalse(np.array_equal(sample(baked[0]), sample(baked[1])))
            self.assertFalse(np.array_equal(sample(baked[0]), sample(baked[2])))
            np.testing.assert_array_equal(sample(baked[0]), sample(baked[3]))
            np.testing.assert_array_equal(head.cameras[col][1], original[col][1])
        self.assertIs(head.pt, original[0][1])
        self.assertIs(head.active_vertices, baked[0].active_vertices)
        centre = (head.active_vertices.min(0) + head.active_vertices.max(0)) * 500.
        for slot, camera in fitted.items():
            self.assertIs(head.photo_cameras[slot], camera)
            np.testing.assert_allclose(baked[0].photo_cameras[slot].project(centre[None]),
                                       camera.project(centre[None]))

    def test_distance_changes_parallax_at_constant_centre_scale(self):
        head = self.fixture()
        xyz = head.active_vertices * 1000.
        fitted = head.photo_cameras[0]
        a = body_portrait._texture_camera(xyz, head.pt, np.ones(len(xyz), bool), 320, (1600., 8.), fitted)
        angle = np.rad2deg(2. * np.arctan(np.tan(np.deg2rad(4.)) / 2.))
        b = body_portrait._texture_camera(xyz, head.pt, np.ones(len(xyz), bool), 320, (3200., angle), fitted)
        self.assertAlmostEqual(a.scale, b.scale)
        np.testing.assert_allclose(a.project(a.anchor[None]), b.project(a.anchor[None]))
        self.assertFalse(np.allclose(a.project(xyz), b.project(xyz)))

    def test_atlas_route_uses_old_points_when_disabled_and_preserves_internal_patch(self):
        head = self.fixture()
        original = head.pt

        def atlas(subject, model, src, uv, faces, texture, tile_points):
            self.assertIs(tile_points, original)
            subject.profile_luma = np.zeros(len(original))
            return uv, texture, {'projected': subject is not head}

        with patch.object(body_portrait.Portrait, '_apply_atlas', new=atlas):
            for optics, enabled in ((None, False), ((2000., 8.), True), (None, False)):
                head.texture_optics = optics
                result = head.apply(None, None, None, None, None)[2]
                self.assertEqual(result['projected'], enabled)
                self.assertEqual('textureProjection' in result, enabled)
                self.assertIs(head.pt, original)
