"""Photo-first compositing on synthetic foregrounds. No model files required."""
import sys
import unittest
from unittest.mock import patch

import numpy as np

from engine import body_silhouettes
from engine.photo_layer import PhotoLayer, photo_over
from engine.photo_skin import CrownProjection
from engine.skin_base import _fabric_protection, _match_edge

with patch.dict(sys.modules,{'body_silhouettes':body_silhouettes}):
    from engine.body_views import bake


class PhotoFirstTests(unittest.TestCase):
    def test_measured_photo_is_last_even_after_limb_paint(self):
        # One UV triangle. The photo colour is the same at every point but
        # only the left portion is valid. Right-hand texels are padding.
        xy=np.array([[0,0],[15,0],[0,15]],'f')
        faces=np.array([[0,1,2]])
        image=np.full((16,16,3),[37,61,82],'uint8')
        attributes=np.column_stack([xy,np.ones(3,'f')])
        distance=np.full((16,16),8.,'f')
        distance[:,8:]=0.
        distance[:,7]=2.2
        layer=PhotoLayer(np.ones((3,1)),[distance],16,np.zeros((3,3)),[1.])
        def paint(atlas,locate):
            atlas[:]=[132,151,186]
        output=bake(xy[None],faces,[attributes],[image],size=16,
                    limb_paint=paint,foreground=layer)
        np.testing.assert_array_equal(output[2,4],image[2,4])
        np.testing.assert_array_equal(output[2,10],[132,151,186])
        self.assertTrue(np.all((output[2,7]>image[2,7])&(output[2,7]<output[2,10])))

    def test_explicit_replacement_reads_final_photo_once(self):
        xy=np.array([[0,0],[15,0],[0,15]],'f')
        faces=np.array([[0,1,2]])
        image=np.full((16,16,3),[37,61,82],'uint8')
        attributes=np.column_stack([xy,np.ones(3,'f')])
        layer=PhotoLayer(np.ones((3,1)),[np.full((16,16),8.,'f')],16,np.zeros((3,3)),[1.])
        seen=[]
        def paint(atlas,locate):
            seen.append(atlas[2,4].tolist())
            atlas[2,4]=[41,66,83]
        out=bake(xy[None],faces,[attributes],[image],size=16,limb_paint=paint,
                 foreground=layer,limb_finish=True)
        self.assertEqual(seen,[[37,61,82]])
        np.testing.assert_array_equal(out[2,4],[41,66,83])
        np.testing.assert_array_equal(out[2,3],image[2,3])

    def test_diffused_weight_and_padding_cannot_override_base(self):
        points=np.zeros((3,3))
        layer=PhotoLayer(np.zeros((3,1)),[np.full((3,3),20.,'f')],3,points,[1.])
        face=np.array([[0,1,2]])
        b=np.full((1,3),1/3.)
        loc=np.ones((1,1,2),'f')
        self.assertEqual(layer.visibility(0,face,b,loc)[0],0.)
        layer.raw[:]=1.
        self.assertEqual(layer.visibility(0,face,b,loc)[0],1.)
        self.assertEqual(layer.visibility(0,face,b,loc+9)[0],0.)

    def test_silhouette_floor_is_not_evidence_for_skin_extension(self):
        margin=np.full((6,6),10.,'f')
        margin[0]=0.
        layer=PhotoLayer(np.ones((3,1)),[margin],6,np.zeros((3,3)),[1.])
        xy=np.array([[2.,0.],[4.,4.],[7.,3.]],'f')
        valid=layer.vertex_support([(xy,None,None)])
        np.testing.assert_array_equal(valid[:,0],[0.,1.,0.])
        np.testing.assert_array_equal(layer.raw[:,0],np.ones(3))

    def test_small_features_require_resolution(self):
        points=np.array([[415,167,0],[72,982,0],[220,170,0]],'f')
        layer=PhotoLayer(np.ones((3,1)),[np.full((4,4),8.,'f')],4,points,[.5])
        faces=np.tile([0,1,2],(3,1))
        remap=np.ones((1,3,2),'f')
        np.testing.assert_array_equal(layer.visibility(0,faces,np.eye(3),remap),[0.,0.,1.])
        layer.steps[0]=2.
        np.testing.assert_array_equal(layer.visibility(0,faces,np.eye(3),remap),np.ones(3))

    def test_crown_respects_photographed_skin(self):
        xyz=np.array([[0,.401,.020],[.003,.402,.021],[.008,.398,.024]],'f')
        groups={'skin_exterior':np.ones(3,bool),'forehead_region':np.zeros(3,bool),'ears':np.zeros(3,bool)}
        crown=CrownProjection(xyz,groups,np.array([1.,0.,.5]),gradient=70)
        original=np.full((3,3),110.,'f')
        result=original.copy()
        crown.composite(result,np.tile([0,1,2],(3,1)),np.eye(3))
        np.testing.assert_array_equal(result[0],original[0])
        self.assertTrue(np.any(result[1]!=original[1]))

    def test_dark_fabric_needs_projected_evidence(self):
        dark=np.tile([12.,12.,13.],(2,1))
        np.testing.assert_array_equal(_fabric_protection(dark,np.array([60.,55.,64.]),
                                                         np.array([0.,1.])),[0.,1.])

    def test_boundary_match_is_local_and_preserves_real_pixels(self):
        x=np.repeat(np.arange(12),2)
        points=np.column_stack([3*x,np.arange(24)%2,np.zeros(24)])
        faces=np.array([[i,i+1,i+2] for i in range(22) if i not in (10,11)])
        idx=np.arange(len(points))
        support=(idx<9).astype(float)
        base=np.full_like(points,82.,dtype=float)
        photo=np.full_like(base,48.)
        colour=_match_edge(points,faces,idx,photo,support,np.ones(24,bool),base)
        self.assertLess(abs(colour[10,0]-48.),4.)
        np.testing.assert_allclose(colour[12:],base[12:])
        np.testing.assert_array_equal(photo_over(colour,photo,support)[:9],photo[:9])
