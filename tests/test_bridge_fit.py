"""Regression checks for multi-view bridge refinement and its rejection path."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch
import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys,'path',[ENGINE,*sys.path]):
    import bridge_fit as bridge
    from runtime import HEAD
    from feature_fit import supports
    from nose_fit import regions
    from body_head_camera import PerspectiveCamera


class BridgeChecks(TestCase):
    def test_tangent_metric_is_rigid_invariant(self):
        points = np.array([[0.,5.,2.],[0.,4.,2.],[0.,3.,3.],[0.,2.,4.]])
        ref = bridge._turns(points)
        self.assertAlmostEqual(float(abs(ref).sum()), np.pi/4.)
        np.testing.assert_allclose(bridge._turns(points*2+[4.,10.,-8.]),ref)

    def test_insufficient_midline(self):
        points = np.ones((20,3))
        self.assertEqual(len(bridge._midline(points,np.ones(20,bool))),0)


@skipUnless(HEAD.is_file(), 'GNM v4 data required')
class BridgeGuards(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD,allow_pickle=False) as f:
            cls.t=f['template_vertex_positions'].astype(float)*1000.
            cls.tri=f['triangles']
            cls.g=dict(zip(f['vertex_group_names'],f['vertex_groups']>.5))
        cls.m=regions(cls.t,cls.g,cls.tri,supports(cls.t,cls.g,cls.tri)['nose'])['bridge']
        cls.cam=PerspectiveCamera(np.diag([1.,-1.,1.]),np.zeros(3),3.,0.,np.array([500.,1200.]))

    def fit(self,views):
        start=np.zeros_like(self.t)
        start[self.m,0]=.2
        ix=np.flatnonzero(self.m)[::25]
        t=(ix,self.cam,self.t[ix],self.cam.project(self.t[ix]),np.ones(len(ix)))
        tracks={k:t for k in views}
        with patch.object(sys,'path',[ENGINE,*sys.path]):
            result,info=bridge.refine_bridge(SimpleNamespace(),self.t,start,self.t,self.g,
                self.tri,self.m,tracks,np.zeros(3),np.dtype('f'),1.)
        self.assertIs(result,start)
        self.assertFalse(info['applied'])
        return info['reason']

    def test_front_only_preserves_prior(self):
        self.assertEqual(self.fit([0]),'insufficient-views')

    def test_unavailable_silhouette_preserves_prior(self):
        self.assertEqual(self.fit([0,2]),'unreliable-silhouette')

    def test_ordered_midline_spans_tip_and_bridge(self):
        mid=bridge._midline(self.t,self.g['nose_region'])
        self.assertGreater(self.m[mid].sum(),10)
        self.assertTrue(np.all(np.diff(self.t[mid,1])<0.))
        self.assertTrue(self.g['nose_region'][mid].all())
