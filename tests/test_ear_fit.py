"""Ear fit regression checks. No downloaded weights or example photos required."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from engine.ear_fit import _guard, fit_ears
from engine.body_head_camera import PerspectiveCamera


class EarFitTests(unittest.TestCase):
    def setUp(self):
        # Two separate pinnae with different measured displacements. The blank
        # profile has no contrast, so only the known correspondences can drive it.
        a = np.arange(16) * (2 * np.pi / 16)
        rim = np.column_stack((76 + 8*np.cos(a), 26*np.sin(a), 14*np.cos(a)))
        ear = np.vstack((rim, [76., 0., 0.]))
        self.xyz = np.vstack((ear, ear * [-1., 1., 1.]))
        fan = np.array([[16, k, (k+1) % 16] for k in range(16)])
        self.tri = np.vstack((fan, fan + len(ear)))
        self.groups = {k: np.ones(len(self.xyz), bool) for k in ('skin', 'ears')}
        self.ids = np.arange(len(self.xyz))
        def camera(axes):
            return PerspectiveCamera(np.array(axes), np.zeros(3), 1.5, 1./1600., np.array([200., 200.]))
        self.fc = camera(np.diag([1., -1., 1.]))
        self.sc = {s: camera([[0., 0., -sign], [0., -1., 0.], [sign, 0., 0.]])
                   for s, sign in ((2, 1.), (6, -1.))}
        self.truth = self.xyz + np.repeat([[1., 5., 3.], [-2., -3., -5.]], len(ear), axis=0)
        front = np.zeros((400, 400, 3), np.uint8)
        front[20:380, 15:385] = 180
        self.head = SimpleNamespace(
            detail=True, observed=self.fc.project(self.truth), front=front, side_sigma={},
            profiles={s: (np.full_like(front, 160), np.ones(front.shape[:2], np.uint8)) for s in self.sc},
            side_points={s: c.project(self.truth) for s, c in self.sc.items()})

    def solve(self):
        engine = str(Path(__file__).resolve().parents[1] / 'engine')
        with patch.object(sys, 'path', [engine, *sys.path]):
            return fit_ears(self.head, self.xyz, self.xyz, self.groups, self.tri, self.ids, self.fc, self.sc)

    def test_independent_ears_match_calibrated_views(self):
        result, info = self.solve()
        np.testing.assert_allclose(result, self.truth, atol=.03)
        for s in ('2', '6'):
            self.assertTrue(info[s]['applied'])
            self.assertFalse(info[s]['mirrored'])
            self.assertEqual(info[s]['moved'], 17)
            self.assertLess(info[s]['sideAfterMm'], info[s]['sideBeforeMm'])
            self.assertLess(info[s]['frontAfterMm'], info[s]['frontBeforeMm'])

    def test_uncertain_or_missing_observations_do_not_move_other_side(self):
        self.head.side_sigma[2] = np.full(len(self.ids), 35.)
        result, info = self.solve()
        np.testing.assert_array_equal(result[:17], self.xyz[:17])
        np.testing.assert_allclose(result[17:], self.truth[17:], atol=.03)
        self.assertEqual(info['2']['reason'], 'weak-ear-tracks')
        self.sc.pop(6)
        result, info = self.solve()
        np.testing.assert_array_equal(result, self.xyz)
        self.assertEqual(info['6']['reason'], 'uncalibrated-profile')

    def test_profile_outside_foreground_is_rejected(self):
        self.head.profiles[2][1].fill(0)
        self.head.side_points[6][:] = np.nan
        result, info = self.solve()
        np.testing.assert_array_equal(result, self.xyz)
        self.assertEqual(info['2']['reason'], 'off-profile')
        self.assertEqual(info['6']['reason'], 'weak-ear-tracks')

    def test_disabled_detail_is_noop(self):
        self.head.detail = False
        result, info = self.solve()
        np.testing.assert_array_equal(result, self.xyz)
        self.assertEqual(info, {})

    def test_connected_ear_cannot_pull_scalp_or_root(self):
        self.xyz = np.vstack((self.xyz, [65., 0., 4.], [65., 2., 4.]))
        self.groups['skin'] = np.ones(len(self.xyz), bool)
        self.groups['ears'] = np.r_[self.groups['ears'], False, False]
        self.tri = np.vstack((self.tri, [0, 34, 35]))
        result, info = self.solve()
        np.testing.assert_array_equal(result[[0, 34, 35]], self.xyz[[0, 34, 35]])
        self.assertTrue(info['2']['applied'])
        self.assertTrue(info['6']['applied'])

    def test_ear_safety_limit_is_independent(self):
        with patch('engine.ear_fit._guard', side_effect=[0., 1.]):
            result, info = self.solve()
        np.testing.assert_array_equal(result[:17], self.xyz[:17])
        np.testing.assert_allclose(result[17:], self.truth[17:], atol=.03)
        self.assertFalse(info['2']['applied'])
        self.assertTrue(info['6']['applied'])

    def test_fold_guard_limits_motion(self):
        delta = np.zeros_like(self.xyz)
        delta[0] = self.xyz[8] - self.xyz[0]
        factor = _guard(self.xyz, delta, self.tri, self.xyz, self.groups['ears'])
        self.assertLess(factor, .5)
        self.assertGreater(factor, 0.)


if __name__ == '__main__':
    unittest.main()
