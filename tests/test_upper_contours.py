"""Independent upper-body fitting, visibility and fixed-seam regressions."""
from pathlib import Path
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch
import numpy as np
from scipy.sparse import eye

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    import upper_contours as upper
    from upper_atlas import _samples
    from body_projection import PerspectiveCamera, projected_rows, solve_field
    from runtime import BODY


class ContourTests(TestCase):
    def test_disconnected_hip_is_not_an_arm_edge(self):
        mask = np.zeros((1024, 3), 'u1')
        mask[209:338, 0] = mask[209:338, 1] = 1
        mask[665:696, 0] = mask[665:696, 2] = 1
        lo,hi,seen = upper.arm_interval(mask, np.arange(3), np.full(3,271))
        np.testing.assert_array_equal(seen,[True,True,False])
        np.testing.assert_array_equal(hi[seen]-lo[seen],[129,129])

    def test_solve_uses_depth_from_second_view(self):
        ident = np.eye(3)
        pts = np.array([[0.,0.,0.], [1.,1.,1.]])
        delta = np.array([[1.,2.,-3.],[-1.,0.,1.]])
        blocks, targets = [], []
        for view in [ident,ident[[2,1,0]]]:
            cam = PerspectiveCamera(view, np.zeros(3), 2., 0., np.zeros(2))
            dis = (cam.project(pts+delta)-cam.project(pts))/2.
            for block,target in projected_rows(cam,pts,eye(2),dis,np.ones(2)):
                blocks.append(block)
                targets.append(target)
        np.testing.assert_allclose(solve_field(blocks,targets,0.), delta,atol=1.e-7)

    def test_fixed_vertices_do_not_follow_smoothing(self):
        v = np.array([[0.,0.,0.],[10.,0.,0.],[0.,10.,0.]])
        delta = np.zeros_like(v)
        delta[0,0] = 18.
        result = upper._smooth(v,delta,np.array([[0,1,2]]))
        np.testing.assert_array_equal(result[1:],np.zeros((2,3)))
        self.assertLess(result[0,0], 5.)
        self.assertGreater(result[0,0], 0.)

    def test_reject_fold_and_collapse(self):
        v = np.array([[0.,0.,0.],[10.,0.,0.],[0.,10.,0.]])
        for x in (-10., .1, 20.):
            trial = v.copy()
            trial[1,0] = x
            with patch.object(sys, 'path', [ENGINE, *sys.path]):
                self.assertIsNone(upper._guard(v, trial, np.array([[0,1,2]]),
                                                np.array([False,True,False])))

    def test_atlas_interpolates_visible_triangle_in_native_order(self):
        uv = np.array([[[1.,1.],[6.,1.],[1.,6.]]])
        iy,ix,ids,bary = _samples(uv,np.array([[11,1,7]]),(9,9))
        use = (iy==2)&(ix==3)
        self.assertEqual(use.sum(),1)
        np.testing.assert_array_equal(ids[use],[[11,1,7]])
        np.testing.assert_allclose(bary[use],[[.4,.4,.2]],atol=1.e-6)

    def test_missing_front_never_moves_the_mesh(self):
        xyz = np.eye(3)
        value,info = upper.refine(None,xyz,{})
        self.assertIs(value,xyz)
        self.assertFalse(info['applied'])

    @skipUnless(BODY.is_file(), 'requires GNM v4')
    def test_support_is_bounded_and_protects_other_body_regions(self):
        with np.load(BODY) as src:
            v = src['template_vertex_positions']
            g = dict(zip(src['vertex_group_names'],src['vertex_groups']>.5))
            keys = src['joint_names'].tolist()
            dom = src['skinning_weights'].argmax(0)
            waist = src['template_joint_positions'][keys.index('spine_2'),1]
        p = (v-[0,v[:,1].max(),0])*[1,-1,1]*1000/np.ptp(v[:,1])
        fields,_ = upper.regions(p,g)
        self.assertEqual(len(fields),4)
        self.assertTrue(np.all(fields>=0.))
        self.assertLessEqual(fields.sum(0).max(),1.0000001)
        forbidden = (g['head']|g['left_hand']|g['right_hand']|g['left_forearm']|
                     g['right_forearm']|((dom<=3)&(v[:,1]<=waist)))
        self.assertFalse(fields[:,forbidden].any())
        for mask in fields:
            self.assertTrue(mask.any())
