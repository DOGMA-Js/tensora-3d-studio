"""Per-eye independence, motion bounds, hidden tracks and lid clearance."""
from pathlib import Path
from types import SimpleNamespace
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE,*sys.path]):
    from runtime import HEAD,GLR
    from body_head_camera import indices,PerspectiveCamera
    from feature_fit import refine_features,supports
    from eyelid_fit import regions,part_names,_clearance


class ContactTest(TestCase):
    def test_reject_closure_and_deepening_overlap(self):
        v = np.array([[0.,1.,0.],[0.,0.,0.],[1.,.5,0.],[1.,.6,0.]])
        pairs = np.array([[0,1],[2,3]])
        delta = np.zeros_like(v)
        self.assertTrue(_clearance(v,delta,pairs))
        delta[0,1] = -.5
        self.assertFalse(_clearance(v,delta,pairs))
        delta[0,1] = -.05
        delta[2,1] = -.01
        self.assertFalse(_clearance(v,delta,pairs))


@skipUnless(HEAD.is_file() and GLR.exists(), 'requires local GNM assets')
class IndependentEyeTest(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD) as data:
            cls.ref = data['template_vertex_positions']
            cls.g = dict(zip(data['vertex_group_names'],data['vertex_groups']>.5))
            cls.tri = data['triangles']
        cls.t = cls.ref.astype(float)*1000.
        cls.ids = indices()
        cls.weights = supports(cls.t,cls.g,cls.tri)
        cls.cam = PerspectiveCamera(np.diag([1.,-1.,1.]),np.zeros(3),3.,0.,np.array([500.,1200.]))
        cls.masks = {}
        for eye in ('leftEye','rightEye'):
            keys = part_names(eye)
            for key,region in regions(cls.t,cls.g,cls.weights[eye],eye).items():
                cls.masks[keys[key]] = region

    def subject(self):
        return SimpleNamespace(surface=(self.ref,self.g,self.tri,None),percent=100,
            observed=self.cam.project(self.t[self.ids]),photo_cameras={0:self.cam},
            side_sigma={},side_points={},expression_offsets_mm={})

    def test_regions_exclude_globe_corners_of_nose_and_medial_anchor(self):
        self.assertEqual(len(self.masks),6)
        self.assertLessEqual(sum(self.masks.values()).max(),1)
        forbidden = np.logical_or.reduce([self.g[n] for n in ('nose_region','left_temple_region',
            'right_temple_region','left_cheek_region','right_cheek_region','left_brow_region',
            'right_brow_region','eyes','irises','pupils','ears')])
        for name,area in self.masks.items():
            self.assertFalse(area[forbidden].any())
            self.assertGreaterEqual(area[self.ids].sum(),3)
            self.assertFalse(area[self.ids[[186,557]]].any())
            self.assertTrue(np.all(self.t[area,0]*(1 if name.startswith('left') else -1)>0))

    def test_select_one_patch_while_all_are_measured(self):
        subject = self.subject()
        subject.observed[:,0] += .9
        for key,mask in self.masks.items():
            with self.subTest(name=key),patch.object(sys,'path',[ENGINE,*sys.path]):
                out,report = refine_features(subject,self.ref,np.zeros(3),only={key})
                self.assertTrue(np.any(out[mask]!=self.ref[mask]),report)
                np.testing.assert_array_equal(out[~mask],self.ref[~mask])
                np.testing.assert_array_equal(out[:,2],self.ref[:,2])
                self.assertEqual(report['outsideMaxMm'],0.)

    def test_missing_corner_observations_hold_only_the_corner(self):
        sub=self.subject()
        sub.observed[:,0] += .9
        hold=self.masks['leftOuterCorner']
        sub.observed[hold[self.ids]]=np.nan
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            out,report=refine_features(sub,self.ref,np.zeros(3),only={'leftOuterCorner','leftUpperLid'})
        parts=report['regions']['leftEye']['parts']
        self.assertFalse(parts['corner']['applied'])
        self.assertTrue(parts['upper']['applied'])
        np.testing.assert_array_equal(out[~self.masks['leftUpperLid']],self.ref[~self.masks['leftUpperLid']])
