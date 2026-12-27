"""Per-sheet, commissure and contact regression cases on the local GNM topology."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys,'path',[ENGINE,*sys.path]):
    from runtime import HEAD, GLR
    from body_head_camera import PerspectiveCamera, indices
    from feature_fit import refine_features, supports
    from lip_fit import regions, contact_pairs, _seam_rows, _planes
    from skull_guard import _new_contacts, _new_folds


class ContactMath(TestCase):
    def test_separating_plane_preserves_original_order(self):
        a = np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        b = a + [0.,0.,.25]
        n, gap = _planes(a,b,a,b-[0.,0.,.4])
        np.testing.assert_allclose(gap,[.25])
        np.testing.assert_allclose(n,[[0.,0.,1.]])

    def test_held_neighbour_has_no_free_coordinate(self):
        xyz = np.array([[0.,2.,0.],[0.,1.,0.],[1.,0.,0.],[1.,.5,0.]])
        matrix,lower = _seam_rows(xyz,np.array([[0,1],[2,3]]),np.array([0,-1,-1,1]),6)
        np.testing.assert_array_equal(matrix.toarray(),[[0,1,0,0,0,0],[0,0,0,0,-1,0]])
        self.assertTrue(np.all(matrix @ np.zeros(6)>=lower))
        self.assertFalse(np.any(matrix @ [0,-1,0,0,.2,0]>=lower))


@skipUnless(HEAD.is_file() and GLR.exists(), 'GNM v4 assets required')
class LipRegionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD, allow_pickle=False) as model:
            cls.ref = model['template_vertex_positions']
            cls.tri = model['triangles']
            cls.g = dict(zip(model['vertex_group_names'],model['vertex_groups']>.5))
        cls.mm = cls.ref.astype(float)*1000.
        cls.w = supports(cls.mm,cls.g,cls.tri)['lips']
        cls.parts = regions(cls.mm,cls.g,cls.w)
        cls.ids = indices()
        cls.cam = PerspectiveCamera(np.diag([1.,-1.,1.]),np.zeros(3),3.,0.,np.array([500.,1200.]))

    def subject(self):
        return SimpleNamespace(percent=100,surface=(self.ref,self.g,self.tri,None),
             photo_cameras={0:self.cam},observed=self.cam.project(self.mm[self.ids]),
             side_sigma={},expression_offsets_mm={})

    def run_fit(self,subject,only):
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            out,report=refine_features(subject,self.ref,np.zeros(3),only=only)
        return out,report['regions']['lips']

    def test_four_unique_patches_with_fixed_outer_ring(self):
        np.testing.assert_array_equal(sum(self.parts.values()),(self.w>0.).astype(int))
        self.assertTrue(np.all(self.g['upper_lip'][self.parts['upper']]))
        self.assertTrue(np.all(self.g['lower_lip'][self.parts['lower']]))
        for key,sign in [('leftCorner',1),('rightCorner',-1)]:
            self.assertTrue(np.all(self.mm[self.parts[key],0]*sign>0.))
        pairs=contact_pairs(self.mm,self.g,self.w)
        self.assertGreater(len(pairs),5)
        for j in (0,1):
            self.assertEqual(len(np.unique(pairs[:,j])),len(pairs))
        self.assertTrue(self.g['upper_lip'][pairs[:,0]].all())
        self.assertTrue(self.g['lower_lip'][pairs[:,1]].all())

    def test_only_requested_region_moves(self):
        for name,mask in self.parts.items():
            with self.subTest(part=name):
                subject=self.subject()
                subject.observed[:,0] += .36*self.w[self.ids]
                out,report=self.run_fit(subject,{name})
                self.assertTrue(report['applied'],report)
                np.testing.assert_array_equal(out[~mask],self.ref[~mask])
                np.testing.assert_array_equal(out[:,2],self.ref[:,2])
                self.assertGreater(np.count_nonzero(out[mask]-self.ref[mask]),0)

    def test_missing_corner_stays_fixed(self):
        subject=self.subject()
        hold=self.parts['rightCorner']
        subject.observed[:,0] += .36*self.w[self.ids]
        subject.observed[hold[self.ids]]=np.nan
        out,info=self.run_fit(subject,{'lips'})
        self.assertTrue(info['applied'])
        self.assertFalse(info['parts']['rightCorner']['applied'])
        np.testing.assert_array_equal(out[hold],self.ref[hold])

    def test_deeper_overlap_is_rejected(self):
        # In this camera positive image Y lowers the upper lip. The neutral
        # contact loops already overlap, so further compression must be rejected.
        subject=self.subject()
        subject.observed[:,1] += np.where(self.g['upper_lip'][self.ids],1.,-1.)*self.w[self.ids]
        out,info=self.run_fit(subject,{'lips'})
        self.assertFalse(info['applied'])
        self.assertEqual(info['reason'],'contact-or-reprojection-guard')
        np.testing.assert_array_equal(out,self.ref)

    def test_opposed_motion_does_not_introduce_lip_crossings(self):
        subject=self.subject()
        subject.observed[:,1] -= np.where(self.g['upper_lip'][self.ids],1.,-1.)*self.w[self.ids]
        out,info=self.run_fit(subject,{'lips'})
        self.assertTrue(info['applied'])
        after=out.astype(float)*1000.
        self.assertFalse(len(_new_contacts(self.mm,after,self.tri,self.w>0.)))
        self.assertFalse(len(_new_folds(self.mm,after,self.tri,self.w>0.)))
        np.testing.assert_array_equal(out[self.w==0],self.ref[self.w==0])
