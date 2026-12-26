"""Photo-only colour transfer, including shadows on darker skin."""
import unittest

import numpy as np

from engine.skin_base import _fabric_protection, _shaded_skin
from engine.texture_transfer import Projection, fit_skin


class TransferTests(unittest.TestCase):
    def test_rejects_padded_pixels_and_resolves_split_native_vertices(self):
        atlas=np.full((8,8,3),250,'uint8')
        tri=np.array([[0,1,2],[3,4,5]])
        coords=np.array([[[0,0],[3,0],[0,3]],[[4,4],[7,4],[4,7]]],float)
        ids=np.full((8,8),-1,int)
        for i,k in enumerate((0,4)):
            ids[k:k+4,k:k+4]=i
            atlas[k:k+4,k:k+4]=[60,85,115]
        ids[0,0]=-1
        atlas[0,0]=255
        p=Projection(atlas,coords,tri,ids)
        c,_,n=p.samples(3,np.arange(6)%3)
        np.testing.assert_array_equal(n,[1,2,2])
        np.testing.assert_array_equal(c,np.tile([60,85,115],(3,1)))
        with self.assertRaises(ValueError):
            p.samples(3,np.full(6,-1))

    def test_cast_shadow_is_not_a_clothing_edge(self):
        tone=np.array([71.,94.,142.])
        values=np.array([tone*.52,tone*.81,[33,33,33],[160,45,13],[0,0,0]])
        np.testing.assert_array_equal(_shaded_skin(values,tone),[True,True,False,False,False])

    def test_dyed_shorts_are_preserved_without_a_false_grey_hem(self):
        skin=np.array([71.,94.,142.])
        photo=np.array([[176.,46.,25.],[22.,22.,23.],[108.,114.,130.],skin*.62])
        np.testing.assert_allclose(_fabric_protection(photo,skin),[1.,1.,0.,0.])

    def test_lighting_sweep_preserves_intrinsic_skin_on_three_tones(self):
        t=np.linspace(-1.,1.,200)
        normals=np.column_stack([t,np.sqrt(1.-t*t),np.zeros(len(t))])
        for tone in map(np.array,([47.,68.,100.],[73.,97.,142.],[139.,172.,210.])):
            for sign in (-1.,1.):
                skin=np.exp(.20*t*sign)[:,None]*tone
                skin[22:30]*=.68
                skin[45:50]=[170,65,18]
                skin[75:80]=255
                sample=(skin,np.ones(len(t)),np.full(len(t),4))
                fit=fit_skin(sample,np.ones(len(t),bool),normals,tone)
                self.assertIsNotNone(fit)
                np.testing.assert_allclose(fit.tone,tone,atol=1.5)
                self.assertLess(fit.colour.mean(1).std(),.15*skin[85:].mean(1).std())
                self.assertFalse(np.isin(fit.ids,np.r_[22:30,45:50,75:80]).any())

    def test_local_tone_and_detail_use_independent_photo_evidence(self):
        y=np.arange(500,900)
        level=(y-700)*.04
        tone=np.array([74,92,141])
        c=tone+level[:,None]
        def fit(rms):
            return fit_skin((c,np.full(len(y),rms),np.full(len(y),3)),np.ones(len(y),bool),
                            np.zeros_like(c),tone)
        smooth,rough=fit(.35),fit(2.4)
        offsets=smooth.along(y,[35,365],22)
        self.assertGreater((offsets[1]-offsets[0]).mean(),9.)
        self.assertGreater(rough.contrast,smooth.contrast)
        residual=np.array([[4.,5.,7.],[-2.,0.,4.]])
        np.testing.assert_array_equal(smooth.detail(residual,0.),residual)
        self.assertTrue(np.all(np.isfinite(rough.detail(residual,1.))))

    def test_no_transfer_from_missing_or_contaminated_samples(self):
        samples=(np.full((45,3),255.),np.ones(45),np.full(45,4))
        for count in (5,45):
            fit=fit_skin(samples,np.arange(45)<count,np.zeros((45,3)),[67.,95.,135.])
            self.assertIsNone(fit)
