"""Neutral bite, independent lip fit, and motion transfer regressions."""
import unittest

import numpy as np
from engine import oral_alignment as oral
from engine import dental_shading
from engine.runtime import HEAD
from engine.expression_motion import library


@unittest.skipUnless(HEAD.is_file(), 'requires local GNM model')
class OralAlignmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD, allow_pickle=False) as ref:
            cls.t = ref['template_vertex_positions']
            cls.g = dict(zip(ref['vertex_group_names'], ref['vertex_groups'] > .5))
            cls.f = ref['triangles']
            cls.raw = ref['expression_basis']
        cls.upper = cls.g['upper_teeth_and_gums']
        cls.lower = cls.g['lower_teeth_and_gums']

    def test_valid_neutral_is_not_repositioned(self):
        v = self.t.copy()
        v[self.g['upper_lip'], 1] += .002
        out, report = oral.align(v, self.t, self.g, self.f)
        self.assertFalse(report['applied'])
        np.testing.assert_array_equal(out, v)

    def test_crossed_arch_repairs_as_one_piece(self):
        v = self.t.copy()
        v[self.upper, 1] -= .0025
        v[self.upper, 2] -= .0012
        v[self.lower, 1] += .001
        out, report = oral.align(v, self.t, self.g, self.f)
        self.assertTrue(report['applied'], report)
        self.assertGreater(report['pairs'], 0)
        keep = ~(self.upper | self.lower | self.g['upper_lip'] | self.g['lower_lip'])
        np.testing.assert_array_equal(out[keep], v[keep])
        for arch in (self.upper, self.lower):
            self.assertLess(np.ptp((out-v)[arch], axis=0).max(), 1.e-7)
        top, bottom = oral._arches(self.g, self.f)
        self.assertFalse(len(oral._hits(out[None].astype(float)*1000., top, bottom)))
        np.testing.assert_array_equal(oral.align(out, self.t, self.g, self.f)[0], out)

    def test_clearance_only_changes_lower_arch_channels(self):
        _, bank, combinations, tracks, _ = library()
        probes = np.vstack([list(bank.values())[:10],
                            [p['weights'] for p in combinations if p['level']==100],
                            tracks['demo'][1], tracks['speech'][1]]).astype('f')
        directions = self.raw.copy()
        self.assertTrue(oral.calibrate_bite(self.t, self.g, directions, probes))
        np.testing.assert_array_equal(directions[:, ~self.lower], self.raw[:, ~self.lower])
        self.assertTrue(np.isfinite(directions).all())
        # The opening stroke is not lost to contact correction.
        active = np.asarray(bank['surprise'])
        delta = (active @ directions[:, self.lower].reshape(len(active), -1)).reshape(-1, 3)
        self.assertLess(delta[:, 1].mean(), -.002)
        top, bottom = oral._arches(self.g, self.f)
        for name in ('wide_smile', 'pucker', 'smirk'):
            moved = np.array(bank[name])@directions.reshape(len(active), -1)
            posed = self.t+moved.reshape(-1, 3)
            self.assertEqual(len(oral._hits(posed[None]*1000., top, bottom)), 0, name)

    def test_dental_strip_is_bounded(self):
        pix = np.zeros((len(self.t), 2))
        tile = np.empty((192, 512, 3), 'u1')
        dental_shading.fill(self.t, self.g, self.f, np.arange(len(self.t)), pix, tile)
        ids = self.upper | self.lower | self.g['tongue']
        self.assertFalse(pix[~ids].any())
        self.assertTrue(((pix[ids] >= .5) & (pix[ids] < [512,192])).all())
        self.assertTrue((pix[self.g['teeth'], 0] == 276.5).all())
        self.assertTrue(np.all(tile[24, 276] > tile[160, 276]))
