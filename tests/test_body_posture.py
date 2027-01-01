import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np

engine = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [engine, *sys.path]):
    from runtime import BODY, HEAD, head_to_body
    from skull_mask import skull_weights
    from body_posture import support, observe, correct, fair_nape


class PostureTest(unittest.TestCase):
    def test_missing_second_profile_never_moves_the_body(self):
        photos = {2: object()}
        result = observe(None, None, photos)
        self.assertFalse(result['applied'])
        self.assertEqual(result['shiftMm'], 0.)
        source = np.ones((3,3))
        self.assertIs(correct(None,source,None,result)[0],source)

    @unittest.skipUnless(BODY.exists(), 'requires local GNM v4')
    def test_fixed_shoulder_and_rigid_skull(self):
        m = head_to_body()
        with np.load(BODY) as a:
            faces = a['triangles']
            selected = np.isin(faces,m).sum(1)
            ring = np.unique(faces[(selected>0)&(selected<3)])
        gain = support(m)
        self.assertTrue(np.isfinite(gain).all())
        self.assertTrue((gain[np.isin(m,ring)]==0.).all())
        self.assertTrue((gain[skull_weights(m)==1.] == 1.).all())
        self.assertGreater(((gain>0.)&(gain<1.)).sum(),1000)

    @unittest.skipUnless(BODY.exists(), 'requires local GNM v4')
    def test_contradictory_or_unneeded_motion_is_rejected(self):
        with np.load(BODY) as a:
            model = SimpleNamespace(groups=dict(zip(a['vertex_group_names'],a['vertex_groups']>.5)),
                                    tri=a['triangles'])
            v = a['template_vertex_positions'].copy()
        def photo(z):
            rows = np.tile([0.,120.],(1000,1))
            rows[:100] += z
            return SimpleNamespace(rows=rows,cx=60.,step=1.,iy=lambda y:y.astype(int))
        disagreement = observe(model,v,{2:photo(17),6:photo(17)})
        self.assertFalse(disagreement['applied'])
        already_back = observe(model,v,{2:photo(-35),6:photo(35)})
        self.assertFalse(already_back['applied'])
        reliable = observe(model,v,{2:photo(0),6:photo(0)})
        self.assertTrue(reliable['applied'])
        self.assertLess(reliable['shiftMm'],0.)
        self.assertLessEqual(abs(reliable['shiftMm']),11.*np.ptp(v[:,1])+.001)

    @unittest.skipUnless(BODY.exists() and HEAD.exists(), 'requires local GNM v4')
    def test_nape_crease_eases_only_on_the_posterior_posture_band(self):
        m = head_to_body()
        with np.load(BODY) as src, np.load(HEAD) as frame:
            original = src['template_vertex_positions'].copy()
            template = frame['template_vertex_positions']
            groups = dict(zip(frame['vertex_group_names'], frame['vertex_groups']>.5))
            tri = frame['triangles']
        head = SimpleNamespace(mapping=m, surface=(template, groups, tri, None))
        with patch.object(sys, 'path', [engine, *sys.path]):
            self.assertIs(fair_nape(original, head)[0], original)
            # Model a mismatch between a rigid cranium and the fixed neck.
            posed = original.copy()
            posed[m] += skull_weights(m)[:, None] * np.array([0., -.004, .008])
            posed[m, 2] -= support(m)*.015
            snapshot = posed.copy()
            result, report = fair_nape(posed, head)
            with patch('body_posture.check_band', return_value=None):
                refused, failed = fair_nape(posed, head)
        self.assertIs(refused, posed)
        self.assertEqual(failed['reason'], 'nape-surface-guard')
        np.testing.assert_array_equal(posed, snapshot)
        self.assertTrue(report['applied'])
        self.assertLess(report['afterP95Deg'], report['beforeP95Deg'])
        self.assertLessEqual(report['afterPeakDeg'], report['beforePeakDeg'])
        self.assertLessEqual(report['maxShiftMm'], 2.501)
        self.assertGreater(report['surfaceGuard']['minProjectedAreaRatio'], .095)
        self.assertEqual(report['surfaceGuard']['addedCrossings'], 0)
        self.assertEqual(report['surfaceGuard']['addedFolds'], 0)
        allowed = np.zeros(len(posed), bool)
        alpha = support(m)
        allowed[m] = ((alpha > 2./3.) & (skull_weights(m) < 1.) & (template[:, 2] < -.013)
                      & groups['skin_exterior'] & ~groups['ears'])
        np.testing.assert_array_equal(result[~allowed], posed[~allowed])
        self.assertGreater(np.linalg.norm(result[allowed]-posed[allowed]), 0.)
