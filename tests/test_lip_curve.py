"""Profile arc measurement and conditions where refinement must stay off."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys,'path',[ENGINE,*sys.path]):
    from lip_curve import _bow, _trace, _profile_modes, _within_budget, fit_arc
    from body_head_camera import PerspectiveCamera


class ProfileArcTests(TestCase):
    def test_chord_removes_offset_and_slope(self):
        u = np.linspace(0.,1.,24)
        arch = 2.1*u*(1.-u)
        np.testing.assert_allclose(_bow(arch + 31. - .7*u),arch,atol=1.e-12)
        np.testing.assert_allclose(_bow(31.+2.*u),0.,atol=1.e-12)

    def test_side_modes_keep_seam_and_corners_fixed(self):
        x=np.array([-20.,-3.,0.,3.,20.])
        y=np.array([0.,1.,0.,1.,0.])
        directions=np.zeros((4,len(x),3))
        directions[:2,[1,3],1]=1.
        directions[2:,[1,3],2]=1.
        modes=_profile_modes(directions,x,y,0.,42.)
        np.testing.assert_array_equal(modes[:4],directions)
        self.assertFalse(modes[:,[0,2,4]].any())
        self.assertFalse(modes[:,:,0].any())
        self.assertGreater(np.linalg.norm(modes[4:8,3]),0.)
        np.testing.assert_allclose(modes[4:8,1],-modes[4:8,3])
        np.testing.assert_allclose(modes[8:,1],modes[8:,3])

    def test_new_motion_shares_budget_with_previous_fit(self):
        step=np.array([[.3,.4,.2],[.1,.1,.2],[0.,.3,0.]])
        free=np.array([True,True,False])
        trial=np.array([[0.,1.,1.],[0.,-.1,.1],[0.,0.,0.]])
        delta=_within_budget(step,trial.copy(),free,.95)
        np.testing.assert_array_equal(delta[:,0],trial[:,0])
        np.testing.assert_allclose(delta[1:],trial[1:],atol=1.e-12)
        self.assertAlmostEqual(np.linalg.norm((step+delta)[0]),.95)

    def test_no_points_or_side_views_no_shift(self):
        test = SimpleNamespace(profiles={},photo_cameras={})
        surface = np.ones((12,3))
        old = surface.copy()
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            result = fit_arc(test,surface,old,None,None,None,None,None,None,None,1.,
                             {'parts':{'upper':{'applied':True}}})
        self.assertIs(result,old)

    def test_detect_peak_and_notch_both_directions(self):
        cam = PerspectiveCamera(np.eye(3),np.zeros(3),3.,0.,np.array([80.,55.]))
        # Include the lower sheet beyond the seam. _section uses a half-open
        # interval so that adjacent triangles count a shared edge only once.
        points = np.array([[0.,0.,0.],[5.,-10.,0.],[9.,-4.,0.],[0.,3.,0.]])
        edges = np.array([[0,1],[1,2],[2,0],[0,3]])
        y,x = np.indices((104,196))
        outline = np.interp(y,[0,21,25,34,49,55,67,78,103],
                            [68,90,95,93,86,80,91,83,70])
        mask = x<outline
        for slot,im in [(6,mask),(2,mask[:,::-1])]:
            test = _trace(points,cam,im,edges,[0],[1],slot)
            self.assertIsNotNone(test)
            curve,target,raw=test
            self.assertEqual(len(target),24)
            self.assertTrue(np.isfinite(curve(0.)).all())
            self.assertTrue(target[0]>target[-1])
        # A featureless border must not turn into a default pout.
        self.assertIsNone(_trace(points,cam,x<88,edges,[0],[1],6))
        self.assertIsNone(_trace(points,cam,np.ones_like(mask),edges,[0],[1],6))
