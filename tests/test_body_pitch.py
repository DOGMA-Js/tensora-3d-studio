"""Automatic head pitch uses both full-body views and preserves manual input."""
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    import body_pitch as pitch
    from body_projection import PerspectiveCamera
    from neck_pose import _section
    from runtime import BODY, HEAD, head_to_body


class PitchTests(unittest.TestCase):
    def test_consensus_limits_extra_pitch_to_supported_lowering(self):
        for a, b in [(0., 1.), (.4, .5), (-3., 3.), (1., 5.), (8., 8.), (np.nan, 2.)]:
            self.assertEqual(pitch._consensus(a, b), 0.)
        self.assertEqual(pitch._consensus(3.25, 5.), 3.6875)
        self.assertEqual(pitch._consensus(2., 5.), 2.5)
        self.assertEqual(pitch._consensus(2., 2.), 2.)
        self.assertEqual(pitch._consensus(-5., -3.), -3.)
        self.assertEqual(pitch._consensus(5., 6.), 4.)

    def test_both_camera_directions_recover_signed_angle_and_ignore_framing(self):
        theta = np.linspace(0., 2.*np.pi, 260, endpoint=False)
        y = 73.-73.*np.cos(theta)
        z = 54.*np.sin(theta)+9.*np.exp(-((theta-1.82)/.13)**2)
        xyz = np.column_stack([np.zeros(len(y)), y, z])
        edges = np.column_stack([np.arange(len(y)), np.roll(np.arange(len(y)), -1)])
        rows = np.arange(200)
        for sign in (-1., 1.):
            for requested in (0., -3., 4.):
                # Construct the input independently in world Y-up coordinates.
                a = np.deg2rad(requested)
                up = 73.-y
                down = 73.-(up*np.cos(a)-z*np.sin(a))
                depth = up*np.sin(a)+z*np.cos(a)
                uv = np.column_stack([140.+sign*depth*1.02, 14.+down*1.02])
                target, _ = _section(uv, edges, rows)
                photo = SimpleNamespace(iy=lambda h: h+14, rows=target, step=1., top=14)
                camera = PerspectiveCamera(
                    np.array([[0., 0., sign], [0., 1., 0.], [-sign, 0., 0.]]),
                    np.zeros(3), 1., 0., np.array([130., 15.]))
                profile = pitch._Profile(photo, camera, xyz, edges)
                result = profile.estimate()
                self.assertIsNotNone(result)
                self.assertAlmostEqual(result['residualDeg'], requested, delta=.15)
                if requested:
                    self.assertLess(result['fitted'], result['before'])
                target[70] = -1.
                self.assertIsNone(pitch._Profile(photo, camera, xyz, edges).estimate())

    def test_missing_profiles_and_unregistered_head_are_noops(self):
        info = {}
        self.assertIsNone(pitch._profiles(None, None, {0: None, 2: None}, info))
        self.assertEqual(info['reason'], 'missing-profiles')
        original = np.ones((2, 3))
        head = SimpleNamespace(mapping=np.arange(2))
        shape = {}
        self.assertIs(pitch.finish_pose(None, original, head, {}, shape), original)
        self.assertFalse(shape['autoPitch']['applied'])
        with self.assertRaises(ValueError):
            pitch.manual_pose(None, original, head.mapping, 2.5, 0)

    def test_both_held_out_errors_must_improve(self):
        def profile(error):
            return SimpleNamespace(camera=SimpleNamespace(project=lambda v:v), before=1.,
                                   fit=lambda p:(None, error))
        x = np.array([[0., 0., 0.], [0., 1., 0.]])
        self.assertIsNone(pitch._improvement(x, [0], {2:profile(.2), 6:profile(1.01)}))
        result = pitch._improvement(x, [0], {2:profile(.2), 6:profile(.6)})
        self.assertEqual(result, {'2':.2, '6':.6})


@unittest.skipUnless(BODY.exists() and HEAD.exists(), 'requires local GNM v4')
class JointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(BODY) as body, np.load(HEAD) as face:
            cls.v = body['template_vertex_positions']
            cls.model = SimpleNamespace(tri=body['triangles'])
            groups = dict(zip(face['vertex_group_names'], face['vertex_groups']>.5))
            cls.head = SimpleNamespace(mapping=head_to_body(), percent=100, automatic=True,
                surface=(face['template_vertex_positions'], groups, face['triangles'], None))

    def run_pose(self, automatic=True, manual=0, offset=0):
        shape = {'bodySkull':dict(applied=True, rotation=np.eye(3).tolist())}
        head = SimpleNamespace(**vars(self.head))
        head.automatic, head.head_pitch, head.head_offset = automatic, manual, offset
        def observe(model, vertices, photos, info):
            info['views'] = {'2':dict(residualDeg=2.), '6':dict(residualDeg=2.)}
            profile = SimpleNamespace(camera=SimpleNamespace(project=lambda x:x),
                                      fit=lambda points:(None, .9))
            return [0], {2:profile, 6:profile}
        with patch.object(sys, 'path', [ENGINE, *sys.path]), \
                patch.object(pitch, '_profiles', side_effect=observe), \
                patch.object(pitch, '_improvement', return_value={'2':.3, '6':.4}):
            out = pitch.finish_pose(self.model, self.v, head, {}, shape)
        return out, shape

    def test_off_on_off_and_repeat_export(self):
        saved = self.v.copy()
        off, _ = self.run_pose(False)
        on, shape = self.run_pose()
        self.assertTrue(shape['autoPitch']['applied'])
        self.assertEqual(shape['autoPitch']['surfaceGuard']['addedCrossings'], 0)
        self.assertGreater(np.max(abs(on-off)), .0001)
        moved = np.zeros(len(on), bool)
        moved[self.head.mapping] = pitch.support(self.head.mapping) > 0.
        np.testing.assert_array_equal(on[~moved], off[~moved])
        np.testing.assert_array_equal(on, self.run_pose()[0])
        np.testing.assert_array_equal(off, self.run_pose(False)[0])
        np.testing.assert_array_equal(self.v, saved)

    def test_manual_adjustment_remains_additive_and_distinct(self):
        _, shape = self.run_pose(True, -2)
        self.assertEqual(shape['autoPitch']['pitchDeg'], 2.)
        self.assertEqual(shape['manualPosture']['pitchDeg'], -2.)
        view = shape['autoPitch']['views']['2']
        self.assertEqual(view['after'], .3)
        self.assertEqual(view['afterManual'], .9)

    def test_manual_range_and_joint_guard(self):
        for angle, offset in [(-6, -15), (8, 15)]:
            base, prior = self.run_pose(False, angle, offset)
            _, shape = self.run_pose(True, angle, offset)
            self.assertGreaterEqual(shape['manualPosture']['fraction'], prior['manualPosture']['fraction'])
            with patch.object(pitch, 'check_band', return_value=None):
                fallback, report = self.run_pose(True, angle, offset)
            self.assertFalse(report['autoPitch']['applied'])
            np.testing.assert_array_equal(fallback, base)
