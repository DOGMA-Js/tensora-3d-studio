"""Synthetic visibility, transfer and anatomical boundary checks without a GNM download."""
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from engine.skin_base import SkinBase, _extend, _skin_match


def strip():
    p=np.array([[x,y,0.] for x in range(12) for y in range(3)])
    f=[]
    for i in range(11):
        for j in range(2):
            k=3*i+j
            f.extend([[k,k+1,k+3],[k+1,k+3,k+4]])
    return p,np.array(f)


class UnderlayTests(unittest.TestCase):
    def test_shadow_matches_skin_but_fabric_does_not(self):
        tone=np.array([110.,140.,183.])
        colours=np.array([tone-30.,tone,[60.,60.,63.],[255.,255.,255.]])
        self.assertEqual(_skin_match(colours,tone).tolist(),[True,True,False,False])

    def test_nearby_other_leg_cannot_donate(self):
        p,f=strip()
        # Two sheets nearly touch. Even a bridging triangle is blocked at the part mask.
        points=np.vstack((p,p+[0.,0.,.01]))
        faces=np.vstack((f,f+len(p),[[1,2,len(p)+3]]))
        mask=np.arange(len(points))<len(p)
        samples=np.where(mask[:,None],[[123.,156.,209.]],[[41.,62.,93.]])
        support=np.ones(len(points));support[18:36]=0.
        ids,colour,safe,donors=_extend(points,faces,mask,samples,np.ones_like(mask),
                                        support,points[:,0],60.)
        self.assertTrue(mask[ids].all())
        self.assertFalse(donors[~mask].any())
        self.assertGreater(safe.min(),.98)
        np.testing.assert_allclose(colour,samples[ids],atol=1.e-5)

    def test_cloth_cuts_off_propagation(self):
        p,f=strip()
        sample=np.tile([132.,162.,198.],(len(p),1))
        domain=np.ones(len(p),bool)
        matched=domain.copy();matched[18:21]=False
        support=np.ones(len(p));support[21:]=0
        idx,_,_,_=_extend(p,f,domain,sample,matched,support,p[:,0],70.)
        self.assertTrue((idx<18).all())
        self.assertIsNone(_extend(p,f,domain,sample,matched,support*0,p[:,0],70.))

    def test_grazing_only_and_no_foot_or_head_changes(self):
        p,f=strip()
        p[:,0]+=253
        p[:,1]+=172
        N=len(p)
        p[-1,1]=980
        group={key:np.zeros(N,bool) for key in ('head','left_hand','right_hand')}
        group['skin_exterior']=np.ones(N,bool)
        group['head'][25]=True
        group['left_hand'][26]=True
        raw=np.zeros((N,4));raw[:22,0]=.9
        pixels=np.full((N,4,3),148.,dtype='f')
        n=np.tile([0.,-1.,0.],(N,1))
        names=[s+'_'+j for s in ['left','right'] for j in
               ['shoulder','arm','elbow','hand','leg','knee']]
        weights=np.zeros((len(names),N));weights[1]=1.
        photo=SimpleNamespace(step=1.,foreground=np.ones((40,40)),image=np.full((40,40,3),148,np.uint8))
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'body.npz'
            np.savez(path,joint_names=names,skinning_weights=weights)
            layer=SkinBase(group,p,f,n,raw,pixels,path,[(np.full((N,2),20),)],photo)
        self.assertTrue(np.all(layer.alpha[:22]==0))
        self.assertGreater(layer.alpha[23],.95)
        self.assertEqual(layer.alpha[[25,26,-1]].tolist(),[0.,0.,0.])

    def test_uv_weights_preserve_clear_pixels_and_feather_edges(self):
        under=SkinBase.__new__(SkinBase)
        under.patches=[]
        under.points=np.zeros((3,3))
        under.alpha=np.array([1.,0.,0.])
        under.colour=np.array([[120.,140.,160.],[0.,0.,0.],[0.,0.,0.]])
        original=np.full((3,3),100.,'f')
        under.composite(original,np.tile([0,1,2],(3,1)),np.array([[1.,0.,0.],[0.,1.,0.],[.5,.5,0.]]))
        np.testing.assert_allclose(original,[[120,140,160],[100,100,100],[110,120,130]])
