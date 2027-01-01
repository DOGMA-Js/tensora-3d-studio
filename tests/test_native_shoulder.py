"""The A12 preview and rig must not subtract all earlier shoulder layers."""
from email.message import Message
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from engine.native_f import live
import rig_service


class NativeShoulder(TestCase):
    def test_pose_difference_uses_the_static_skin_not_a11(self):
        # Nontrivial bind transforms, with a large pre-A12 displacement.
        rest=np.array([[1.,2.,3.],[4.,5.,6.]])
        mat=np.tile(np.eye(4),(108,1,1))
        mat[0,:3,:3]=[[0,-1,0],[1,0,0],[0,0,1]]
        mat[0,:3,3]=[2.,3.,4.]
        skin=rest.copy()
        skin[0]=rest[0]@mat[0,:3,:3].T+mat[0,:3,3]
        result=skin+np.array([[.024,.013,.01],[0,0,0]])
        def pose(plane,angle,params,sampled):
            self.assertEqual((plane,angle,params[4],sampled),('flexion',130,75,True))
            return result-.0001,result
        fit=SimpleNamespace(rest=rest,pose=pose,rules={},rig=SimpleNamespace(weights=np.eye(108,2,k=0)))
        with patch.object(live,'build_shoulder_a4_pose',return_value={}), \
             patch.object(live,'evaluate_corrective_transforms',return_value=({},{})), \
             patch.object(live,'resolve_local_rotations',return_value=(mat,None)), \
             patch.object(live,'build_bind_matrices',return_value=(None,np.eye(4)[None])), \
             patch.object(live,'_controls',return_value=[]):
            dx,_=live.bind_delta(fit,'flexion',130,75)
        np.testing.assert_allclose(skin+dx@mat[0,:3,:3].T,result,rtol=0,atol=1e-8)

    def test_contour_requires_valid_enabled_profile(self):
        h=Message()
        h['X-Tensora-Rig']='2.7.4'
        h['X-Tensora-Contour']='50'
        handler=SimpleNamespace(headers=h,error=lambda code,*a:code,file=lambda path:path)
        def preview():
            return rig_service.package(handler,'body','model','preview',b'')
        with patch.object(rig_service,'materialize',return_value='present') as build:
            self.assertEqual(preview(),400)
            h['X-Tensora-Refit']='1'
            self.assertEqual(preview(),'present')
            build.assert_called_once_with('body','model',adaptive=True,a12=True,contour=50)
            for invalid in ('151','-1','NaN','50.0','1e1'):
                h.replace_header('X-Tensora-Contour',invalid)
                self.assertEqual(preview(),400)
            h.replace_header('X-Tensora-Contour','50')
            h['X-Tensora-Contour']='100'
            self.assertEqual(preview(),400)
            build.assert_called_once()
