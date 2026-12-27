"""Regression tests for calibrated GNM eyelid directions and their boundaries."""
from pathlib import Path
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT), str(ROOT/'engine'), *sys.path]):
    from engine import eyelid_contact as lids
    from engine import expression_motion
    from engine.runtime import HEAD, GLR
    from face_auto import crossings


class DriveTests(TestCase):
    def test_missing_excursion_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'excursion'):
            lids._drive(np.zeros((2, 2, 3)), np.eye(2), np.ones(2),
                        np.array([0]), np.array([1]), 2)

    def test_rim_clears_shell_during_partial_activation(self):
        # A cheek pose shares one component with blink. The extra depth
        # must be zero for that pose and cover the shell before full blink.
        probes = np.array([[.3, 1.], [1., 0.], [.82, 0.]])
        drive = np.array([1., 0.])
        shell = np.array([[0., 0., 1.]])
        v = np.array([[0., 0., 0.], [0., 0., 0.], [0., 0., 3.]])
        fitted = np.zeros((2, 3, 3))
        lids._clear_shell(v, np.arange(3), shell, np.array([True, True, False]),
                          np.array([0., 0., 10.]), fitted, drive, probes, 2)
        np.testing.assert_allclose(probes[0] @ fitted[:, :, 2], 0., atol=1.e-10)
        np.testing.assert_array_equal(fitted[:, :, :2], 0.)
        np.testing.assert_array_equal(fitted[:, 2], 0.)
        z = probes[2] @ fitted[:, :2, 2]
        self.assertTrue(np.all(z > shell[0, 2]))
        self.assertAlmostEqual(z[0], z[1])

    def test_rim_already_in_front_needs_no_correction(self):
        fitted = np.zeros((1, 1, 3))
        lids._clear_shell(np.array([[0., 0., 2.]]), np.array([0]),
                          np.array([[0., 0., 1.]]), np.array([True]), np.array([0.]),
                          fitted, np.ones(1), np.array([[1.], [.82]]), 1)
        np.testing.assert_array_equal(fitted, 0.)


@skipUnless(HEAD.is_file() and (GLR/'vit_large'/'metadata.json').is_file(), 'requires installed GNM v4')
class LidContactTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD) as src:
            cls.base = src['template_vertex_positions']
            cls.tri = src['triangles']
            cls.g = dict(zip(src['vertex_group_names'], src['vertex_groups'] > .5))
            cls.basis = src['expression_basis']
        _, bank, combos, tracks, _ = expression_motion.library()
        cls.bank = bank
        rows = [v for k, v in bank.items() if not k.startswith('E')]
        cls.count = len(rows)
        cls.probes = np.vstack([rows, [r['weights'] for r in combos if r['level'] == 100],
                                tracks['demo'][1], tracks['speech'][1]]).astype('f')
        cls.speech = tracks['speech'][1]
        cls.mark = lids.indices()

    def fit(self, model):
        target = self.basis.copy()
        report = lids.calibrate(model, self.g, self.tri, target, self.probes,
                                np.asarray(self.bank['blink']), 'face', self.count)
        self.assertGreater(report['left'], 0)
        self.assertGreater(report['right'], 0)
        return target

    def test_zero_pose_globe_and_non_eye_channels_unchanged(self):
        baseline = self.base.copy()
        result = self.fit(self.base)
        self.assertTrue(np.isfinite(result).all())
        np.testing.assert_array_equal(self.base, baseline)
        self.assertTrue(np.array_equal(result[200:], self.basis[200:]))
        for side, start in [('left', 0), ('right', 100)]:
            part = slice(start, start+100)
            changed = (result[part] != self.basis[part]).any((0, 2))
            allowed = self.g[side+'_orbital_region'] & self.g['skin_exterior']
            self.assertTrue(changed.any())
            self.assertFalse((changed & ~allowed).any())
            self.assertFalse((changed & self.g['eyes']).any())

    def test_rim_drive_preserves_nonclosing_presets_and_speech(self):
        for start, offset in ((0, 0), (100, 371)):
            part = slice(start, start+100)
            probes = self.probes[:, part]
            top = self.mark[lids._UPPER+offset]
            bottom = self.mark[lids._LOWER+offset]
            blink = np.asarray(self.bank['blink'])[part]
            drive = lids._drive(self.basis[part], probes, blink, top, bottom, self.count)
            rim = lids._rim_drive(probes, drive, self.count)
            preset = probes[:self.count]
            np.testing.assert_allclose(preset[preset @ drive < .8] @ rim, 0., atol=1.e-9)
            self.assertGreater(blink @ rim, .9)
            self.assertLess(np.max(np.abs(self.speech[:, part] @ rim)), .0001)

    def test_fit_tracks_unilateral_neutral_change(self):
        other = self.base.copy()
        other[self.mark[lids._UPPER], 1] += .0004
        first, second = self.fit(self.base), self.fit(other)
        self.assertGreater(float(abs(first[:100]-second[:100]).max()), 1.e-6)
        np.testing.assert_array_equal(first[100:], second[100:])

    def test_closing_motion_and_wink(self):
        result = self.fit(self.base)
        top = self.mark[lids._UPPER + np.array([0, 371])[:, None]]
        low = self.mark[lids._LOWER + np.array([0, 371])[:, None]]
        def gap(v):
            return (v[top, 1]-v[low, 1]).mean(1)
        def pose(key):
            w = np.array(self.bank[key], dtype='f')
            return self.base + (w @ result.reshape(len(w), -1)).reshape(-1, 3)
        blink = pose('blink')
        self.assertTrue(np.all(gap(blink) < .15*gap(self.base)))
        for i, name in enumerate(('wink_left', 'wink_right')):
            g = gap(pose(name))
            self.assertLess(g[i], .15*gap(self.base)[i])
            self.assertGreater(g[1-i], .72*gap(self.base)[1-i])
        orbital = self.g['left_orbital_region'] | self.g['right_orbital_region']
        f = self.tri[orbital[self.tri].any(1) & self.g['skin_exterior'][self.tri].all(1)]
        for pose in [blink, (self.base+blink)*.5]:
            self.assertFalse(crossings(pose.astype(float)*1000., f, np.ones(len(f), bool)))
