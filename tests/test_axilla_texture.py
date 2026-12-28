"""Occlusion and torso protection in the optional upper-body photo pass."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

import cv2
import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE,*sys.path]):
    import upper_atlas as atlas


class Reference(dict):
    def __enter__(self):return self
    def __exit__(self,*args):return False


class AxillaTextureTests(unittest.TestCase):
    def test_camera_incidence_and_arm_membership_are_both_required(self):
        arm = np.array([0., 1., 1., .095, .18])
        z = np.array([1., .15, -.65, .65, .38])
        expected = [0.,0.,1.,.5,0.]
        np.testing.assert_allclose(atlas._arm_coverage(arm,z),expected)
        np.testing.assert_allclose(atlas._arm_coverage(arm,-z),expected)

    def reprojection(self, direction=1., profile=0., **options):
        # Independent proximal torso/arm islands, both fully visible from
        # the axial camera. Their synthesized fold has a much darker colour.
        xyz = np.array([[.09,.84,.06],[.10,.84,.06],[.10,.825,.06],
                        [.13,.84,.03],[.14,.84,.03],[.14,.825,.03],
                        [0.,0.,0.],[0.,1.,0.]])
        tri = np.arange(6).reshape(2,3)
        uv = (np.array([[1.,1.],[11.,1.],[1.,11.],[17.,1.],[27.,1.],[17.,11.]])+.5)/32.
        groups = {key:np.zeros(len(xyz),bool) for key in ('head','left_forearm','right_forearm')}
        groups['skin_exterior'] = np.ones(len(xyz),bool)
        model = SimpleNamespace(groups=groups,tri=tri)
        normal = np.tile([0.,0.,direction],(len(xyz),1))
        skin = np.zeros((2,len(xyz)))
        skin[1,3:6] = .85
        reg = np.zeros_like(skin)
        reg[:,1] = 1.
        ref = Reference(joint_names=np.array(['right_arm','left_arm']),
                        joint_regressor=reg,skinning_weights=skin)
        slot = 0 if direction>0. else 4
        photos = {slot:SimpleNamespace(cx=250.,top=0.,step=1.)}
        src = {slot:(np.zeros((len(xyz),2)),np.full((512,512,3),70,'u1')),
               'profileSupport':np.full(len(xyz),profile)}
        png = cv2.imencode('.png',np.full((32,32,3),190,'u1'))[1].tobytes()
        with patch.object(atlas.np,'load',return_value=ref),patch.object(
                atlas,'depth_map',return_value=(None,np.ones(len(xyz)))):
            output,info = atlas.reproject(model,xyz,normal,photos,uv,tri,png,src,**options)
        return cv2.imdecode(np.frombuffer(output,'u1'),cv2.IMREAD_COLOR),info,output

    def test_off_on_off_maintains_original_and_protects_chest(self):
        for sign,slot in ((1.,'0'),(-1.,'4')):
            legacy,prior,raw = self.reprojection(sign)
            guarded,info,_ = self.reprojection(sign,axilla_guard=True)
            _,restored,again = self.reprojection(sign,axilla_guard=False)
            self.assertEqual(raw,again)
            self.assertEqual(prior,restored)
            self.assertNotIn('guard',prior)
            self.assertEqual(info['guard']['protectedVertices'],3)
            self.assertEqual(info['guard']['views'][slot]['maxProtectedDelta'],0)
            self.assertGreater(info['guard']['views'][slot]['protected'],0)
            np.testing.assert_array_equal(legacy[3,3],[70]*3)
            np.testing.assert_array_equal(guarded[3,3],[190]*3)
            np.testing.assert_array_equal(guarded[3,19],[70]*3)
            self.assertTrue((guarded[:,16:]==legacy[:,16:]).all())

    def test_profile_protection_still_owns_reliable_texels(self):
        img,info,_ = self.reprojection(profile=.8,axilla_guard=True)
        self.assertFalse(info['applied'])
        self.assertTrue((img==190).all())
        self.assertEqual(info['guard']['views']['0']['changed'],0)
