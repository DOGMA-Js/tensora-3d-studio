"""Expression-only clearance and immutable oral regions."""
import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

import numpy as np

ROOT = str(Path(__file__).resolve().parents[1])
with patch.object(sys, 'path', [ROOT, *sys.path]):
    from engine.oral_contact import calibrate


def scene(region='mouth_sock', rise=.85):
    # An outward-facing cheek and an interior facet. The latter reaches
    # through the cheek only at full expression.
    mm = [[-3, -3, 0], [3, -3, 0], [0, 3, 0],
          [-1, -1, -1], [1, -1, -1], [0, 1, -.5],
          [-4, 0, 0], [4, 0, 0]]
    v = np.array(mm, np.float32)*.001
    groups = {name: np.zeros(len(v), bool) for name in (
        'mouth_sock', 'gums', 'teeth', 'tongue', 'skin_exterior', 'upper_lip', 'lower_lip')}
    groups['skin_exterior'][:3] = True
    groups[region][3:6] = True
    groups['upper_lip'][6] = groups['lower_lip'][7] = True
    if region == 'gums':
        groups['teeth'][3] = True
        groups['tongue'][4] = True
    faces = np.array([[0, 1, 2], [3, 5, 4]])
    basis = np.zeros((383, len(v), 3), np.float32)
    basis[200, 5, 2] = rise*.001
    basis[200, 6:, 1] = .0001
    basis[30, :3, 0] = .0001
    probes = np.zeros((5, 383), np.float32)
    probes[:, 200] = [0., .25, .5, 1., 1.]
    return v, v.copy(), groups, faces, basis, probes


class OralContactTests(TestCase):
    def test_fit_is_local_neutral_and_repeatable(self):
        for region in ('mouth_sock', 'gums'):
            with self.subTest(region=region):
                v, template, groups, faces, basis, probes = scene(region)
                original = basis.copy()
                report = calibrate(v, template, groups, faces, basis, probes)
                json.dumps(report, allow_nan=False)
                self.assertTrue(report['applied'], report)
                self.assertEqual(report['beforePairs'], 2)
                self.assertEqual(report['afterPairs'], 0)
                self.assertEqual(report['moved'], 1)
                np.testing.assert_array_equal(np.argwhere(basis != original), [[200, 5, 2]])
                np.testing.assert_array_equal(v, template)
                posed = v + (probes @ basis.reshape(383, -1)).reshape(len(probes), -1, 3)
                np.testing.assert_array_equal(posed[0], v)
                self.assertTrue((posed[:, 5, 2] < 0.).all())
                fitted = basis.copy()
                second = calibrate(v, template, groups, faces, basis, probes)
                self.assertFalse(second['applied'])
                np.testing.assert_array_equal(basis, fitted)

    def test_near_miss_and_nonoral_motion_are_untouched(self):
        for amount in (0., .48):
            v, t, g, f, b, p = scene(rise=amount)
            original = b.copy()
            report = calibrate(v, t, g, f, b, p)
            self.assertFalse(report['applied'])
            self.assertEqual(report['beforePairs'], 0)
            np.testing.assert_array_equal(b, original)

    def test_gum_labels_never_override_a_protected_vertex(self):
        for key in ('teeth', 'tongue', 'upper_lip', 'lower_lip', 'skin_exterior'):
            with self.subTest(key=key):
                v, t, g, f, b, p = scene('gums')
                g[key][5] = True
                original = b.copy()
                self.assertFalse(calibrate(v, t, g, f, b, p)['applied'])
                np.testing.assert_array_equal(b, original)

    def test_rolled_margin_follows_its_own_jaw(self):
        for sign in (-1., 1.):
            with self.subTest(sign=sign):
                v, _, g, f, b, p = scene()
                v[:, [1, 2]] = v[:, [2, 1]]
                b[:, :, [1, 2]] = b[:, :, [2, 1]]
                v[:6, 1] *= -sign
                b[:, :6, 1] *= -sign
                v[6, 1], v[7, 1] = .004, -.004
                g['upper_lip' if sign > 0 else 'lower_lip'][:3] = True
                original = b.copy()
                report = calibrate(v, v.copy(), g, f, b, p)
                self.assertTrue(report['applied'], report)
                self.assertEqual(report['afterPairs'], 0)
                self.assertGreater(sign*(v[5, 1] + b[200, 5, 1]), 0.)
                np.testing.assert_array_equal(b[:, :3], original[:, :3])
                self.assertGreaterEqual(report['minProjectedAreaRatio'], .55)
                self.assertLessEqual(report['maxProjectedAreaRatio'], 1.7)

    def test_excessive_motion_is_rejected_atomically(self):
        v, t, g, f, b, p = scene(rise=3.)
        original = b.copy()
        report = calibrate(v, t, g, f, b, p)
        self.assertFalse(report['applied'])
        self.assertGreater(report['beforePairs'], 0)
        self.assertEqual(report['afterPairs'], report['beforePairs'])
        self.assertEqual(report['reason'], 'displacement-or-fold-guard')
        np.testing.assert_array_equal(b, original)



    def test_preexisting_rolled_lip_cannot_block_separate_cheek_repair(self):
        v, _, groups, faces, basis, probes = scene()
        n = len(v)
        # A second independent lining passes through a stationary, rolled
        # lip at rest. No expression coefficient can fix a zero-weight pose.
        other = v.copy()
        other[:, 0] += .009
        other[5, 2] += .001
        points = np.vstack([v, other])
        mask = {k: np.tile(a, 2) for k, a in groups.items()}
        mask['upper_lip'][n:n+3] = True
        tri = np.vstack([faces, faces+n])
        directions = np.concatenate((basis, np.zeros_like(basis)), axis=1)
        previous = directions.copy()
        report = calibrate(points, points.copy(), mask, tri, directions, probes)
        self.assertTrue(report['applied'], report)
        self.assertEqual(report['exteriorAfterPairs'], 0)
        self.assertGreater(report['retainedLipPairs'], 0)
        self.assertEqual(report['beforePairs']-report['afterPairs'], 2)
        np.testing.assert_array_equal(directions[:, n:], previous[:, n:])
        self.assertLess(points[5, 2]+directions[200, 5, 2], 0.)
