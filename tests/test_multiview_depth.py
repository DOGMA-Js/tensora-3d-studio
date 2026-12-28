"""Invariants of the opt-in depth fit, independent of the input body."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
import tempfile
import unittest
import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys,'path',[ENGINE,*sys.path]):
    import photo_depth as depth
    import chest_depth_lab as lab
    from body_projection import PerspectiveCamera


def view(slot, side=0.):
    c=np.sqrt(1.-side**2)
    rotation=np.array([[c,0.,side],[0.,1.,0.],[-side,0.,c]])
    cam=PerspectiveCamera(rotation,np.zeros(3),1.,0.,np.array([12.5,12.5]))
    size=(25,25)
    ph=SimpleNamespace(foreground=np.ones(size,'uint8'))
    return depth.View(slot,cam,ph,np.zeros(size,'f'),np.zeros(size,int),
                      np.zeros((*size,3),'f'),np.full(size,7.,'f'))


class DepthTests(unittest.TestCase):
    def test_perspective_round_trip_cropped_rolled_camera(self):
        cam=PerspectiveCamera(np.array([[.6,.8,0.],[-.8,.6,0.],[0.,0.,1.]]),
                              np.array([22.,-55.,37.]),2.,.001,np.array([89.,17.]))
        p=np.array([[42.,3.,10.],[-120.,55.,151.],[90.,4.,103.]])
        z=(p-cam.anchor)@cam.R[2]
        np.testing.assert_allclose(depth._unproject(cam,cam.project(p),z),p,atol=1.e-10)

    def test_one_camera_keeps_surface_and_no_depth_outside_subject(self):
        v=view(0)
        v.photo.foreground[0,:]=0
        v.owner[1,:]=-1
        depth.estimate({0:v})
        with tempfile.TemporaryDirectory() as folder:
            stats=depth.save(Path(folder),{0:v})
            self.assertEqual(stats['0']['matched'],0)
            with np.load(Path(folder)/'photo-depth.npz') as data:
                self.assertTrue(np.isnan(data['depth_00'][:2]).all())
                self.assertTrue(np.all(data['depth_00'][2:]==0.))
                self.assertFalse(data['confidence_00'].any())

    def test_ambiguous_flat_patches_do_not_create_shape(self):
        v=view(0)
        depth.estimate({0:v,1:view(1,.8),7:view(7,-.8)})
        self.assertFalse(v.offset.any())
        self.assertFalse(v.confidence.any())

    def test_two_camera_agreement_and_foreground_occluder(self):
        main,left,right=view(0),view(1,.8),view(7,-.8)
        for peer,col in [(left,17),(right,7)]:
            peer.feature[:]=14.
            peer.feature[:,col]=0.
        def sample():
            return depth._match(main,[left,right],np.array([12]),np.array([12]))
        shift,confidence=sample()
        self.assertGreater(shift[0],0.)
        self.assertGreater(confidence[0],0)
        # A foreground arm covers only the candidate, not the starting point.
        left.depth[:,16:]=24.
        self.assertEqual(sample()[0][0],0.)
        left.depth[:,16:]=0.
        left.feature[:]=14.
        left.feature[:,7]=0.
        self.assertEqual(sample()[1][0],0.)

    def test_fixed_rays_and_background_are_distinct(self):
        v=view(1)
        v.owner[1,:]=1
        v.owner[2,:]=-1
        v.photo.foreground[:,0]=0
        mask=lab._exclusion(v,np.array([[0,1,2],[1,2,3]]),np.array([1.,0.,0.,0.]))
        self.assertEqual(mask[0,1],0)
        self.assertEqual(mask[1,1],2)
        self.assertEqual(mask[1,0],1)
        self.assertEqual(mask[2,1],0)

    def test_only_new_background_at_oblique_boundary_is_limited(self):
        v=view(7,1.)
        v.photo.foreground[:,14:]=0
        vertices=np.array([[0.,1.,0.],[0.,.999,.003],[0.,0.,0.]])
        move=np.zeros_like(vertices)
        move[:2,2]=[4.,-1.]
        idx=np.arange(2)
        self.assertFalse(lab._front_safe(lab.frame(vertices),lab.frame(vertices+move*.001),idx,v))
        result=lab._clip_new_background(vertices,move,idx,[v])
        self.assertTrue(lab._front_safe(lab.frame(vertices),lab.frame(vertices+result*.001),idx,v))
        self.assertEqual(result[1,2],-1.)
        self.assertGreater(result[0,2],0.)
        self.assertLess(result[0,2],4.)

    def test_missing_coverage_does_not_authorize_crossing(self):
        v=view(7)
        v.depth[12,12]=np.nan
        self.assertTrue(lab._crosses_cover(np.zeros((1,3)),np.array([0]),v,np.array([True])))

    def test_missing_photos_no_experiment_or_files(self):
        model=SimpleNamespace(tri=np.array([[0,1,2]]),groups={'skin_exterior':np.ones(3,bool)})
        source=np.eye(3)
        with tempfile.TemporaryDirectory() as folder:
            v,report,maps=lab.refine(model,source,{}, {}, Path(folder))
            self.assertIs(v,source)
            self.assertFalse(report['applied'])
            self.assertEqual(maps,{})
            self.assertEqual(list(Path(folder).iterdir()),[])
