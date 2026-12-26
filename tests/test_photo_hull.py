"""Offline photo-envelope checks. Synthetic masks do not need the GNM weights."""
import unittest
import numpy as np
import cv2
from engine import mesh_edit
from engine.photo_hull import Guide, View, sections, _preserve_folds


class ContourTests(unittest.TestCase):
    @staticmethod
    def silhouette(nose=100,back=80):
        guide=Guide.__new__(Guide)
        guide.v=np.array([[0,220,0],[32,133,63],[-32,133,63],[0,110,95],
                          [0,128,-74],[0,62,68],[-60,146,0],[60,146,0]],float)
        guide.tri=np.empty((0,3),int)
        guide.g=dict(eyes=np.isin(np.arange(8),[1,2]),nose_region=np.arange(8)==3,
                     skin_exterior=np.ones(8,bool),ears=np.zeros(8,bool))
        guide.controls={};guide.constraints={};guide.loops={}
        front=np.zeros((315,560),'uint8')
        cv2.ellipse(front,(280,130),(80,110),0,0,360,1,-1)
        side=np.zeros_like(front)
        cv2.ellipse(side,(280,130),(84,110),0,0,360,1,-1)
        cv2.fillConvexPoly(side,np.array([[221,97],[280-nose,130],[218,155]]),1)
        cv2.ellipse(side,(280,111),(back,62),0,270,450,1,-1)
        cameras={k:View(k,m,20,1.,280.,220.) for k,m in
                 [(0,front),(2,side),(4,front),(6,np.fliplr(side).copy())]}
        guide.views={'head':cameras}
        guide.head(cameras)
        return guide

    def test_long_nose_and_skull_come_from_photos(self):
        a=self.silhouette()
        b=self.silhouette(137,172)
        self.assertGreater(len(b.loops['head']),12)
        for k in ('guideNose','guideBack'):
            self.assertGreater(np.linalg.norm(b.controls[k][2]),np.linalg.norm(a.controls[k][2])+20)
        self.assertGreater(b.controls['guideNose'][2][2],0)
        self.assertLess(b.controls['guideBack'][2][2],0)
        self.assertNotIn('guideEarL',a.controls)
        self.assertNotEqual(a.loops['head'],b.loops['head'])

    def test_empty_volume_and_front_contour(self):
        self.assertEqual(sections({},([0,0,0],[1,1,1])),[])
        g=self.silhouette()
        self.assertGreater(len(g.flat(g.views['head'][0],'head')[0]),8)

    def test_control_ranges_and_scope(self):
        for values in ({'guideNose':101},{'guideBack':-1},{'guideEarR':0},
                       {'guideEarL':True},{'guideHip':20},{'guideNose':float('nan')}):
            with self.assertRaises(ValueError):mesh_edit.validate_manual(values,'face')
        mesh_edit.validate_manual({'guideEarL':95,'guideNose':22},'face')
        mesh_edit.validate_edits({'guideBack':85},'face')
        with self.assertRaises(ValueError):mesh_edit.validate_edits({'guideArms':30},'face')
        with self.assertRaises(ValueError):mesh_edit.validate_edits({'headWidth':1},'face')

    def test_tip_guard_keeps_fixed_vertices(self):
        v=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[1.,1.,0.]])
        tri=np.array([[0,1,2],[1,3,2]])
        field=np.array([0.,1.,0.,.8])
        out=_preserve_folds(v,tri,field,np.array([3.,2.,0.]),1,np.array([False,True,False,True]))
        self.assertEqual(out[1],1.)
        self.assertEqual(out[0],0.)
        self.assertEqual(out[2],0.)
        self.assertTrue(np.all((out>=0)&(out<=1)))

    def test_guided_percentage_can_share_a_brush_revision(self):
        stroke=dict(tool='grab',center=[.02,0.,.035],normal=[0,0,1],delta=[0,0,.002],
                    radius=20,strength=.5,mirror=True,invert=False)
        data={'values':{'guideEarL':75,'jawWidth':1},'strokes':[stroke]}
        mesh_edit.validate_manual(data,'body')
        ordinary,guide=mesh_edit.split_guided(data)
        self.assertEqual(guide,{'guideEarL':75})
        self.assertEqual(ordinary,{'values':{'jawWidth':1},'strokes':[stroke]})
        for invalid in [{'values':{'guideEarL':120},'strokes':[]},
                        {'values':{'guideEarL':1},'strokes':[{}]},
                        {'values':{'guideEarL':1},'strokes':[],'filename':'untrusted'}]:
            with self.assertRaises(ValueError):mesh_edit.validate_manual(invalid,'body')

    def test_photo_guides_reject_unobserved_target(self):
        g=self.silhouette()
        with self.assertRaises(ValueError):g.deform(g.v/1000,{'guideEarR':100})

    def test_outline_is_a_volume_with_multiple_depth_sections(self):
        g=self.silhouette(126,146)
        pts=np.concatenate([np.asarray(line) for line in g.loops['head']])
        self.assertGreater(np.ptp(pts[:,2]),200)
        self.assertGreater(np.ptp(pts[:,0]),140)
        self.assertGreater(np.ptp(pts[:,1]),160)
        self.assertTrue(np.isfinite(pts).all())

    def test_revision_keeps_calibrated_photos_and_only_offers_remaining_travel(self):
        g=self.silhouette(137,172)
        g.notes=[]
        snapshot=g.payload()
        _,index,delta,_,_=g.controls['guideNose']
        v=g.v.copy()
        v[index]+=.6*delta
        g.for_revision(v/1000)
        self.assertEqual(snapshot['traces'],g.payload()['traces'])
        self.assertEqual(snapshot['loops'],g.payload()['loops'])
        np.testing.assert_allclose(g.controls['guideNose'][2],.4*delta)
        v[index]+=.4*delta
        g.for_revision(v/1000)
        self.assertNotIn('guideNose',g.controls)

    def test_side_outline_and_projection_use_the_same_registration(self):
        mask=np.zeros((140,160),'uint8')
        mask[10:121,45:106]=1
        cam=View(6,mask,10,1.,75.,110.)
        cam.profile=np.array([[0.,55.,110.],[-9.,6.,15.]])
        for h in [10.,45.,90.]:
            edges=cam.extent(h)
            u,row=cam.px(0.,h,edges)
            np.testing.assert_allclose(u,[45.,105.])
            self.assertEqual(row,120.-h)
        end=View(0,mask,10,1.,75.,110.)
        self.assertTrue(sections({0:end,6:cam},([-50,-1,-60],[50,111,60])))

    def test_registered_revision_uses_first_sculpt_base_only(self):
        from pathlib import Path
        from unittest.mock import patch
        from engine import photo_hull as photo
        import pipeline as pipe
        root=pipe.JOBS
        a,b,c='a'*32,'b'*32,'c'*32
        records={a:dict(mode='body'),b:dict(mode='body',editOf=a),c:dict(mode='body',editOf=b)}
        def file_for(k,n):return root/k/n
        with patch.object(pipe,'records',records),patch.object(pipe,'file_for',file_for),patch.object(photo,'fingerprint',return_value='p'):
            current=root/c/'model.glb'
            self.assertEqual(photo.reference_mesh(current,'body','p'),root/b/'base.glb')
            self.assertEqual(photo.reference_mesh(root/a/'model.glb','body','p'),root/a/'model.glb')
            self.assertEqual(photo.reference_mesh(current,'body','other'),root/c/'base.glb')
            records[b]['editOf']='../outside'
            self.assertEqual(photo.reference_mesh(current,'body','p'),root/c/'base.glb')
