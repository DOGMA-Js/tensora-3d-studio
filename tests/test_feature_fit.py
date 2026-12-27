"""Local details must never change a protected GNM vertex."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch
import sys
import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    from runtime import HEAD, GLR
    from body_head_camera import PerspectiveCamera, indices
    from feature_fit import supports, refine_features, _safe_delta


@skipUnless(HEAD.is_file() and GLR.exists(), 'GNM v4 data required')
class IndependentFeatureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD,allow_pickle=False) as model:
            cls.ref = model['template_vertex_positions']
            cls.tri = model['triangles']
            cls.groups = dict(zip(model['vertex_group_names'],model['vertex_groups']>.5))
        cls.mm = cls.ref.astype(float)*1000.
        cls.weights = supports(cls.mm, cls.groups, cls.tri)
        cls.ids = indices()
        cls.cam = PerspectiveCamera(np.diag([1.,-1.,1.]),np.zeros(3),3.,0.,np.array([500.,1200.]))

    def subject(self):
        return SimpleNamespace(percent=100,surface=(self.ref,self.groups,self.tri,None),
                 photo_cameras={0:self.cam},observed=self.cam.project(self.mm[self.ids]),
                 side_sigma={},expression_offsets_mm={})

    def test_nonoverlap_and_attached_ring(self):
        g = self.groups
        masks = {'leftEye':g['left_orbital_region'],'rightEye':g['right_orbital_region'],
                 'nose':g['nose_region'],'lips':g['upper_lip']|g['lower_lip']}
        self.assertEqual(self.weights.keys(),masks.keys())
        protected = np.logical_or.reduce([g[k] for k in (
            'left_brow_region','right_brow_region','middle_brow_region','eyes',
            'left_cheek_region','right_cheek_region','chin_region','ears',
            'left_temple_region','right_temple_region','mouth_sock','teeth')])
        self.assertFalse((np.count_nonzero(list(self.weights.values()),axis=0)>1).any())
        for name,weight in self.weights.items():
            self.assertFalse(weight[protected].any())
            self.assertFalse(weight[~masks[name]].any())
            self.assertFalse(weight[self.tri[~masks[name][self.tri].all(1)]].any())
            self.assertGreater(np.count_nonzero(weight[self.ids]),3)
            self.assertTrue(((weight>0.)&(weight<1.)).any())

    def test_each_part_alone_and_all_together(self):
        subject = self.subject()
        for i,(name,weight) in enumerate(self.weights.items()):
            subject.observed[:,1] += (.4+.1*i)*weight[self.ids]
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            all_parts, report = refine_features(subject,self.ref,np.zeros(3))
            for name,weight in self.weights.items():
                result, single = refine_features(subject,self.ref,np.zeros(3),only={name})
                self.assertTrue(single['regions'][name]['applied'],name)
                self.assertTrue(np.any(result!=self.ref))
                np.testing.assert_array_equal(result[weight==0],self.ref[weight==0])
                np.testing.assert_array_equal(result[weight>0],all_parts[weight>0])
            self.assertEqual(report['outsideMaxMm'],0.)
            # The fixed frontal camera cannot infer depth.
            np.testing.assert_array_equal(all_parts[:,2],self.ref[:,2])

    def test_untrusted_one_eye_does_not_block_the_other(self):
        subject = self.subject()
        subject.observed[self.weights['rightEye'][self.ids]>0] = np.nan
        subject.observed[:,1] += .7*self.weights['leftEye'][self.ids]
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            result, report = refine_features(subject,self.ref,np.zeros(3))
        self.assertFalse(report['regions']['rightEye']['applied'])
        self.assertTrue(report['regions']['leftEye']['applied'])
        mask = self.weights['leftEye']==0
        np.testing.assert_array_equal(result[mask],self.ref[mask])

    def test_zero_strength_and_no_camera(self):
        subject=self.subject()
        subject.observed += 1.
        subject.percent=0
        self.assertIs(refine_features(subject,self.ref,np.zeros(3))[0],self.ref)
        subject.percent=100
        subject.photo_cameras={}
        self.assertIs(refine_features(subject,self.ref,np.zeros(3))[0],self.ref)

    def test_unsafe_movement_is_limited_in_place(self):
        allowed = self.weights['nose']>0.
        i = np.flatnonzero(allowed)[0]
        delta = np.zeros_like(self.mm)
        delta[i] = [100.,0.,0.]
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            move, n = _safe_delta(self.mm,delta,self.tri,allowed,np.zeros(3),self.ref.dtype)
        self.assertGreater(n,0)
        self.assertLess(np.linalg.norm(move[i]),.01)
        self.assertFalse(move[~allowed].any())
