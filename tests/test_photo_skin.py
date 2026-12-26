"""Regression checks for the photographic skin layer, independent of GNM assets."""
import unittest

import numpy as np

from engine.photo_skin import CrownProjection, LimbProjection, _plate, _section, _strip


class SkinProjectionTest(unittest.TestCase):
    def test_sparse_sections_do_not_collapse_to_one_row(self):
        # A typical mesh has no pair of vertices at exactly the same height.
        axis=np.arange(100,360,2.)
        z=np.where(np.arange(len(axis))%2,12.,-12.)
        cross=_section(axis,z,np.ones(len(axis),bool))
        self.assertTrue(np.all(np.isfinite(cross)))
        self.assertTrue(np.all(abs(cross)<1.))
        self.assertTrue(np.all(cross*z<0))

    def test_missing_limb_support_is_safe(self):
        k=np.arange(15.)
        self.assertFalse(_section(k,k,np.zeros(len(k),bool)).any())
        with self.assertRaises(ValueError):
            _plate('other')

    def test_smooth_plates_do_not_add_high_contrast_veins(self):
        leg,_,_=_strip('legs',False)
        self.assertGreater(float(leg.std()),.15)
        self.assertLess(float(leg.std()),3.)
        for lower in (False,True):
            field,lo,hi=_strip('arms',lower)
            self.assertTrue(np.all(hi>lo))
            self.assertTrue(np.isfinite(field).all())

    def test_arm_uses_distinct_registered_sides(self):
        axis=np.arange(150.,331.,2.)
        up=np.zeros((len(axis),3))
        up[:,1]=np.where(axis<240,1.,-1.)
        a=LimbProjection('arm',axis,np.ones(len(axis),bool),np.sin(axis)*18,
                         up,[np.ones(len(axis))*.5]*2,1)
        ids=np.arange(len(axis)-2)[:,None]+[0,1,2]
        sample=a.sample(ids,np.ones(ids.shape)/3.)
        self.assertTrue(np.isfinite(sample).all())
        self.assertGreater(float(sample[:35].std()),.1)
        self.assertGreater(float(sample[-35:].std()),.1)

    def test_gradient_is_continuous_and_scalable_for_both_limbs(self):
        for region,start,end in [('leg',500,910),('arm',75,380)]:
            axis=np.linspace(start,end,100)
            cover=np.ones(len(axis),bool)
            n=np.tile([0.,1.,0.],(len(axis),1))
            sw=[np.full(len(axis),.5)]*2
            ids=np.arange(len(axis))[:,None].repeat(3,axis=1)
            samples=[]
            for strength in (0,50,100):
                layer=LimbProjection(region,axis,cover,np.zeros(len(axis)),n,sw,1,strength)
                samples.append(layer.sample(ids,np.full(ids.shape,1./3.)))
            base,mid,full=samples
            np.testing.assert_allclose(mid,(base+full)*.5,atol=2.e-5)
            self.assertGreater(np.ptp(full-base),12.)
            self.assertLess(np.max(abs(np.diff(full-base,axis=0))),3.)

    def test_crown_mask_excludes_forehead_ear_and_neck(self):
        xyz=np.array([[0,.401,.020],[0,.385,.026],[0,.390,.025],[0,.190,.025],
                      [0,.39,.113],[.003,.399,.020]],dtype='f')
        groups={k:np.zeros(6,bool) for k in ['forehead_region','ears']}
        groups['skin_exterior']=np.ones(6,bool)
        groups['forehead_region'][1]=True
        groups['ears'][2]=True
        vis=np.zeros(6)
        native=CrownProjection(xyz,groups,vis)
        self.assertEqual(native.count,2)
        self.assertFalse(native.alpha[1:5].any())
        indices=np.array([2,1,0,4,5,3])
        combined=CrownProjection(xyz,groups,vis,indices)
        face=np.array([[0,1,2],[1,2,3],[0,1,5]])
        b=np.tile([.5,.25,.25],(3,1))
        left=np.full((3,3),155.,'f')
        right=left.copy()
        native.composite(left,face,b)
        combined.composite(right,np.argsort(indices)[face],b)
        np.testing.assert_array_equal(left,right)
        self.assertTrue(np.all(left[1]==155))
        self.assertTrue(np.any(left[0]!=155))
        self.assertTrue(np.all(xyz[:,1]>0))
        tinted=np.full_like(left,155.)
        CrownProjection(xyz,groups,vis,indices,70).composite(tinted,np.argsort(indices)[face],b)
        np.testing.assert_array_equal(tinted[1],left[1])
        self.assertGreater(np.max(abs(tinted-left)),1.)
