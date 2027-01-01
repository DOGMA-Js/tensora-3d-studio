"""Photo-supported width correction and rear chart sampling."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    import neck_width as neck
    from runtime import BODY, HEAD, head_to_body
    from skull_mask import skull_weights


class WidthTests(unittest.TestCase):
    def test_no_change_without_two_consistent_views(self):
        for views in ([], [(.60, .65)], [(.60, .65), (.66, .65)],
                      [(.60, .65), (.52, .65)], [(.65, .65), (.65, .65)]):
            self.assertEqual(neck._amount(views), 0.)
        self.assertAlmostEqual(neck._amount([(.60, .65), (.61, .65)]), .045/.65)
        self.assertLessEqual(neck._amount([(.56, .65)]*2), .085)
        self.assertIsNone(neck._ratio(np.r_[np.ones(26), np.zeros(45)]))
        self.assertIsNone(neck._ratio(np.full(71, np.nan)))

    def test_crop_and_disabled_inputs_do_not_move_the_body(self):
        mask = np.ones((210, 200), np.uint8)
        cam = SimpleNamespace(scale=1., R=np.eye(3))
        self.assertIsNone(neck._observe(mask, cam, None, None))
        head = SimpleNamespace(automatic=False, percent=100)
        original = np.ones((5, 3))
        shape = dict(bodySkull=dict(applied=True))
        for setting in (False, True):
            head.automatic = setting
            result, info = neck.fit_width(None, original, head, shape)
            self.assertIs(result, original)
            self.assertFalse(info['applied'])

    def test_partial_rear_visibility_cannot_invert_a_sampled_face(self):
        xyz = np.tile([0., .20, -.05], (3, 1))
        uv = np.array([[50., 50.], [51., 50.], [50., 51.]])
        groups = dict(skin_exterior=np.ones(3, bool), ears=np.zeros(3, bool))
        head = SimpleNamespace(surface=(xyz, groups, np.array([[0, 1, 2]]), None),
            photo_cameras={4:SimpleNamespace(project=lambda _:uv+[0., 3.], scale=2.)},
            attached_neck=xyz, _aux_fits={4:(None, (None, np.ones((100, 100), np.uint8)))},
            rear_visibility=np.array([1., 1., 0.]), rear_margin=np.full(3, 5.), coverage={})
        with patch.object(sys, 'path', [ENGINE, *sys.path]):
            out = neck.nape_samples(head, uv, np.array([1., 1., 0.]))
        self.assertGreater(out[0, 1], 50.)
        self.assertGreaterEqual(out[2, 1]-out[0, 1], .099)

    def test_vertical_projection_stays_oriented_across_neighbours(self):
        uv = np.array([[0., 0.], [1., 0.], [1., 1.], [0., 1.], [0., 2.]])
        tri = np.array([[0, 1, 2], [0, 2, 3], [3, 2, 4]])
        shift = np.array([0., 0., -3., -1., .1])
        out = neck._guard_rows(uv, shift, tri)
        self.assertAlmostEqual(out[-1], .1)
        moved = uv.copy()
        moved[:, 1] += out
        a, b, c = moved[tri].transpose(1, 0, 2)
        self.assertTrue((np.linalg.det(np.stack([b-a, c-a], axis=1)) >= .099).all())
        np.testing.assert_equal(neck._guard_rows(uv, shift, tri[:0]), shift)

    def test_rear_samples_are_local_and_do_not_mutate_camera(self):
        x = np.array([[0., .20, -.05], [0., .27, -.05], [0., .20, .05],
                      [.05, .20, -.03], [0., .22, -.04], [0., .19, -.03]])
        groups = dict(skin_exterior=np.ones(6, bool), ears=np.arange(6)==3)
        pixels = np.full((6, 2), 50.)
        target = pixels.copy()
        target[:, 1] = 45.
        target[-1, 1] = -10.
        head = SimpleNamespace(surface=(x, groups, np.empty((0, 3), int), None),
            photo_cameras={4:SimpleNamespace(project=lambda _:target, scale=2.)},
            attached_neck=x, _aux_fits={4:(None, (None, np.ones((100, 100), np.uint8)))},
            rear_visibility=np.arange(6)!=4, rear_margin=np.full(6, 5.), coverage={})
        with patch.object(sys, 'path', [ENGINE, *sys.path]):
            result = neck.nape_samples(head, pixels, np.ones(6))
        self.assertEqual(result[0, 1], 45.)
        np.testing.assert_array_equal(result[1:], pixels[1:])
        np.testing.assert_array_equal(result[:, 0], pixels[:, 0])
        np.testing.assert_array_equal(pixels, 50.)


@unittest.skipUnless(BODY.exists() and HEAD.exists(), 'requires local GNM v4')
class WidthSurfaceTests(unittest.TestCase):
    def test_only_lateral_flexible_neck_moves_and_guard_can_veto(self):
        mapping = head_to_body()
        with np.load(BODY) as data, np.load(HEAD) as h:
            v = data['template_vertex_positions']
            model = SimpleNamespace(tri=data['triangles'])
            groups = dict(zip(h['vertex_group_names'], h['vertex_groups']>.5))
            head = SimpleNamespace(automatic=True, percent=100, mapping=mapping,
                front=np.zeros((3, 3, 3), np.uint8), photo_cameras={0:None, 4:None},
                _aux_fits={4:(None, (None, None))},
                surface=(h['template_vertex_positions'], groups, h['triangles'], None))
        shape = dict(bodySkull=dict(applied=True, rotation=np.eye(3), scale=1.,
                                    portraitCenter=[0., .25, 0.]),
                     autoPitch=dict(pitchDeg=2.), manualPosture=dict(pitchDeg=-1.))
        with patch.object(sys, 'path', [ENGINE, *sys.path]), \
                patch.object(neck, '_observe', return_value=(.60, .65, lambda x:.61)):
            result, info = neck.fit_width(model, v, head, shape)
            self.assertTrue(info['applied'])
            self.assertGreater(np.abs(result-v).max(), .0005)
            self.assertLessEqual(info['maxShiftMm'], 5.001)
            np.testing.assert_array_equal(result[:, 1:], v[:, 1:])
            fixed = np.ones(len(v), bool)
            fixed[mapping] = skull_weights(mapping)==1.
            np.testing.assert_array_equal(result[fixed], v[fixed])
            with patch.object(neck, 'check_band', return_value=None):
                self.assertIs(neck.fit_width(model, v, head, shape)[0], v)
