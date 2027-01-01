"""Combined portrait distance, cached optics and paired body observations."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    import body_head_camera
    import body_portrait
    import body_portrait_surface
    import body_posture
    from runtime import BODY


class CombinedCameraTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name).resolve()
        self.fit = self.job/'head'/'fit'
        self.fit.mkdir(parents=True)
        Image.new('RGB', (12, 12)).save(self.fit.parent/'front.png')
        def start(target):
            self.addCleanup(target.stop)
            return target.start()

        start(patch.object(sys, 'path', [ENGINE, *sys.path]))
        start(patch.object(body_portrait.face, 'progress'))
        start(patch.object(body_portrait.face, 'cache_valid', return_value=True))
        self.refit = start(patch.object(body_portrait.face, 'fit_portrait'))
        start(patch.object(body_portrait, 'Portrait', side_effect=lambda *a, **kw: SimpleNamespace()))

    def load(self, options, cache):
        (self.job/'portrait.json').write_text(json.dumps(options), encoding='utf8')
        (self.fit/'fit.json').write_text(json.dumps(cache), encoding='utf8')
        return body_portrait.portrait(self.job)

    def test_mode_is_explicit_and_does_not_leak_between_jobs(self):
        for cm in (20, 155, 200, 1000):
            options = dict(portraitLab=dict(cameraDistance=True), distance=cm)
            cache = dict(distance_m=cm/100, fov_degrees=9.)
            for enabled in (False, True, False):
                head = self.load(options if enabled else dict(distance=cm), cache)
                self.assertEqual(getattr(head, 'camera_distance_mm', None), cm*10 if enabled else None)
        self.refit.assert_not_called()

    def test_malformed_distance_is_not_a_measurement(self):
        for options in ({'portraitLab': {'cameraDistance': True}}, {'portraitLab': []},
                        {'portraitLab': {'cameraDistance': 1}}, [], None):
            with self.assertRaises(body_portrait.face.InputError):
                self.load(options, {})
        self.refit.assert_not_called()

    def test_bad_fit_metadata_rebuilds_once_and_fails_closed(self):
        options = dict(portraitLab=dict(cameraDistance=True), distance=155)
        for cache in ([], {}, dict(distance_m=2, fov_degrees=9),
                      dict(distance_m=1.55, fov_degrees=120), dict(distance_m=1.55, fov_degrees=1)):
            self.refit.reset_mock()
            with self.assertRaises(body_portrait.face.InputError):
                self.load(options, cache)
            self.refit.assert_called_once()
        def rebuild(*args, **kwargs):
            (self.fit/'fit.json').write_text('{"distance_m": 1.55, "fov_degrees": 11.09}')
        self.refit.side_effect = rebuild
        self.assertEqual(self.load(options, []).camera_distance_mm, 1550.)

    def test_detail_uses_inverse_millimeters_only_for_measured_portrait(self):
        v = np.zeros((3, 3))
        head = SimpleNamespace(percent=100, detail=False, mirror=None, detections={},
                               surface=(v, {}, np.array([[0,1,2]]), None))
        profile = dict(sides={}, selected=None)
        with (patch('profile_symmetry.frame', return_value=(np.ones(3), 0.)),
              patch('body_head_camera.select_side', return_value=(None, profile)),
              patch('identity._protect', return_value=(0, 1.)),
              patch('face_detail.refine_native_detail') as solve):
            for mm in (None, 200., 1550., 10000.):
                head.camera_distance_mm = mm
                head.initial_fov_deg = 12.
                solve.return_value = v, dict(sideViewsUsed=[], referenceRig={}, tracking=dict(vertexIds=[0]))
                _, info = body_portrait_surface.apply_shape_native(head, v)
                self.assertEqual(solve.call_args.kwargs['fixed_inv_dist'], None if mm is None else 1./mm)
                self.assertEqual('initialFovDeg' in info['face']['referenceRig'], mm is not None)

    def test_side_gate_keeps_close_distance_and_rejects_outliers(self):
        # Controlled eye anchors, exactly four pixels per millimetre.
        verts = np.array([[3., 0., 0.], [3., 0., 0.], [3., 20., 0.], [4., -3., 2.]])
        ids = np.arange(2)
        points = np.tile([100., 80.], (2, 1))
        groups = dict.fromkeys(['forehead_region', 'left_temple_region', 'left_orbital_region',
                               'left_brow_region', 'left_eye', 'left_zygomatic_region',
                               'skin_exterior'], np.ones(4, bool))
        groups['ears'] = np.zeros(4, bool)
        photo = (None, np.ones((200,200), np.uint8))
        def solve(xy):
            return body_head_camera.side_camera(verts, verts, groups, ids, xy, 2, photo,
                                                distance_mm=200.)
        self.assertAlmostEqual(solve(points).distance_mm, 200.)
        self.assertIsNone(solve(points+[[50.,0.],[-50.,0.]]))

    @unittest.skipUnless(BODY.exists(), 'requires local GNM Body')
    def test_body_adjustment_must_preserve_paired_evidence(self):
        with np.load(BODY) as obj:
            model = SimpleNamespace(groups=dict(zip(obj['vertex_group_names'], obj['vertex_groups']>.5)),
                                    tri=obj['triangles'])
            v = obj['template_vertex_positions']
        def photo(offset):
            rows = np.tile([0.,120.], (1000,1))
            rows[:100] += offset
            return SimpleNamespace(rows=rows, cx=60., step=1., iy=lambda y: y.astype(int))
        photos = {0:object(), 2:photo(0), 6:photo(2)}
        with patch.object(body_posture, '_profile_offsets') as fit:
            raw = body_posture.observe(model, v, photos)
            fit.assert_not_called()
            for shifts, accepted in [({2:1.}, False), ({2:-2., 6:2.}, False), ({2:1.,6:-1.}, True)]:
                fit.return_value = shifts, {}
                result = body_posture.observe(model, v, photos, calibrate=True)
                self.assertEqual(result['cameraAdjusted'], accepted)
                if not accepted:
                    self.assertEqual(result['shiftMm'],raw['shiftMm'])
