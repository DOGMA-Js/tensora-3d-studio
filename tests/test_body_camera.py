"""Regression tests for per-view registration and arm and neck contours."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    import body_camera as camera
    import arm_curve
    import chest_profile
    import shoulder_profile as profile
    from runtime import BODY, head_to_body


class CameraTests(TestCase):
    def test_scale_invariant_height(self):
        v = np.array([[-1.,1.7,0.],[1.,.2,1.],[-1.,0.,0.]])
        p = camera.frame(v)
        self.assertAlmostEqual(p[0,1],0.)
        self.assertAlmostEqual(p[2,1],1000.)
        np.testing.assert_allclose(camera.frame(v*35+[0.,23.,0.]),p)

    def test_signed_bilinear_distance(self):
        mask = np.zeros((20,20),bool)
        mask[4:16,4:16] = True
        field = camera._sdf(SimpleNamespace(mask=mask,step=2.))
        q = camera._read(field,np.array([[3.,9.],[3.5,9.],[4.,9.],[-5.,9.]]))
        np.testing.assert_allclose(q[:3],[.25,0.,-.25])
        self.assertGreater(q[3],5.)

    def test_no_calibration_from_missing_or_short_contours(self):
        v = np.ones((5,3))
        ph = SimpleNamespace(mask=np.ones((64,64)),cx=32.,top=8.,step=.048)
        with patch.object(sys, 'path', [ENGINE, *sys.path]):
            out,info = camera.refine(None,v,{0:ph})
            self.assertIs(out,v)
            self.assertFalse(info['applied'])
            with patch.object(camera,'_visible',return_value=np.ones((210,3))):
                fitted,log = camera.estimate(None,None,0,ph,30.)
                self.assertEqual(log['reason'],'insufficient-support')
                self.assertEqual(log['before'],log['after'])
                self.assertEqual(fitted.inv_dist,0.)

    def test_lower_profile_requires_enabled_slider_and_both_actual_views(self):
        vertices = np.ones((3, 3))
        enabled = dict(applied=True, percent=100, profileSlots=[2, 6])
        both = {2: object(), 6: object()}
        for views, initial in [(both, None), (both, dict(enabled, percent=0)),
                               (both, dict(enabled, applied=False)), ({2: object()}, enabled),
                               (both, dict(enabled, profileSlots=[2]))]:
            with self.subTest(initial=initial, slots=list(views)):
                result, report = chest_profile.refine(None, vertices, views, {}, initial)
                self.assertIs(result, vertices)
                self.assertFalse(report['applied'])

    def test_surface_skips_head_and_seam_edges(self):
        tri = np.array([[0,1,2],[1,0,3],[3,0,4]])
        m = SimpleNamespace(groups={'skin_exterior':np.ones(5,bool),'head':np.arange(5)==1},
                            template=np.zeros((5,3)),tri=tri)
        np.testing.assert_array_equal(camera._surface(m)[1], [[0,3]])

    def test_keep_arm_contour_separate_from_torso(self):
        p = np.array([[0.,1.,0.],[5.,1.,0.],[5.,8.,0.],[0.,8.,0.]])
        t = np.array([[0,1,2],[0,2,3]])
        x = np.array([1.,2.,3.])
        v = np.vstack((p,p+[0.,40.,0.]))
        for s in (-1,1):
            edges = arm_curve._edges(v*[s,1,1],np.vstack((t,t+4)),s,x,3.)
            np.testing.assert_allclose(edges,[[1.,8.]]*3)

    def test_vertical_area_limit_preserves_pinned_vertices(self):
        p = np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        t = np.array([[0,1,2]])
        with patch.object(sys,'path',[ENGINE, *sys.path]):
            out = profile._vertical_limit(p,p,t,np.array([0.,0.,-1.25]))
        np.testing.assert_array_equal(out[:2],[0.,0.])
        self.assertTrue(.55 < 1.+out[2] < .65)

    @skipUnless(BODY.is_file(),'requires GNM v4')
    def test_trapezius_never_controls_portrait_or_pure_neck(self):
        with np.load(BODY,allow_pickle=False) as src:
            groups = dict(zip(src['vertex_group_names'],src['vertex_groups']>.5))
            allow,mixed = profile.support(groups,src)
            mapping = head_to_body()
            names = src['joint_names'].tolist()
            ids = [names.index(k) for k in ('head', 'left_eye', 'right_eye')]
            skull = mapping[src['skinning_weights'][ids].sum(0)[mapping] > 0.]
            self.assertFalse(allow[skull].any())
            self.assertFalse(allow[src['skinning_weights'][src['joint_names'].tolist().index('neck')]>.87].any())
            self.assertTrue(mixed.any())
            self.assertFalse((groups['head']&~mixed&(allow>0.)).any())
