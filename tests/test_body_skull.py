"""Regression checks on the GNM v4 body and the V30 photograph boundary."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

engine = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [engine, *sys.path]):
    from runtime import BODY, HEAD, head_to_body
    from skull_mask import skull_weights
    from body_skull import body_basis
    from jaw_fair import fair_jaw
    from mandible import jaw_mask, refine_arc


@unittest.skipUnless(BODY.exists() and HEAD.exists(), "requires local GNM v4 assets")
class BodySkullTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = head_to_body()
        cls.w = skull_weights(cls.m)
        with np.load(HEAD,allow_pickle=False) as a:
            cls.tri = a['triangles']
            cls.groups = dict(zip(a['vertex_group_names'], a['vertex_groups']>.5))
            cls.mirror = a['mirror_indices']
        with np.load(BODY,allow_pickle=False) as b:
            cls.v = b['template_vertex_positions'][cls.m].astype(float)*1000.
            faces = b['triangles']
            cls.rim = np.unique(faces[np.isin(faces,cls.m).sum(1) % 3 != 0])

    def test_neck_pins_and_chin(self):
        np.testing.assert_array_equal(self.w[self.mirror],self.w)
        self.assertTrue(np.all(self.w[np.isin(self.m,self.rim)] == 0.))
        for group in ('chin_region','ears','eyes','left_parotid_region','right_parotid_region'):
            self.assertTrue(np.all(self.w[self.groups[group]] == 1.),group)
        self.assertGreater(np.count_nonzero(self.w==0.),2000)
        self.assertGreater(np.count_nonzero((self.w>0.) & (self.w<1.)),200)

    def test_every_body_coefficient_respects_lock(self):
        modes = body_basis(self.m,self.w,self.v,self.mirror,self.groups)
        self.assertEqual(modes.shape,(200,len(self.m),3))
        self.assertFalse(modes[:,self.w==0.].any())
        self.assertTrue(np.isfinite(modes).all())
        self.assertGreater(np.linalg.norm(modes[:100]),1.)
        self.assertGreater(np.linalg.norm(modes[100:]),1.)

    def test_jaw_transition_moves_only_intermediate_nodes(self):
        band = (self.w>0.) & (self.w<1.)
        shift = self.w[:,None]*np.array([0.,1.,4.])
        revised = fair_jaw(self.v,shift,self.tri,band)
        np.testing.assert_array_equal(revised[~band],shift[~band])
        self.assertTrue(np.isfinite(revised).all())
        self.assertGreater(np.linalg.norm(revised[band]-shift[band]),.01)

    def test_missing_profile_does_not_change_jaw(self):
        out,info = refine_arc(self.v,self.v,self.groups,self.tri,self.w,{}, {})
        np.testing.assert_array_equal(self.v,out)
        self.assertFalse(info['applied'])


class EdgeTest(unittest.TestCase):
    def test_transition_respects_validated_component_and_background_colour(self):
        mask = np.zeros((128,128),np.uint8)
        mask[10:110,15:112] = 1
        for bg,fg in ((245,95),(8,155)):
            rgb = np.full((128,128,3),bg,np.uint8)
            rgb[11:109,16:111]=fg
            rgb[60,123]=fg
            selected = jaw_mask(rgb,mask)
            self.assertFalse(selected[60,123])
            self.assertFalse(selected[60,15])
            self.assertTrue(selected[60,16])
            self.assertTrue(selected[60,61])
