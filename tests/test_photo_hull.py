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

class EarTraceTests(unittest.TestCase):
    def test_profile_tip_follows_internal_rim_not_background_outline(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from engine.ear_trace import profile_tip
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'side.png'
            mask=np.zeros((640,640),'uint8')
            cv2.ellipse(mask,(320,300),(235,275),0,0,360,1,-1)
            cam=View(2,mask,20,2.,320.,220.)
            for end in (412,464):
                img=np.where(mask,145,255).astype('uint8')
                cv2.fillConvexPoly(img,np.array([[302,226],[end,155],[331,279]]),214)
                Image.fromarray(img).save(path)
                result=profile_tip(path,cam,[72.,108.,0.],150.,1)
                self.assertIsNotNone(result)
                u,t=cam.px(0.,*result[0])
                self.assertAlmostEqual(u,end,delta=7)
                self.assertAlmostEqual(t,155,delta=7)
            Image.fromarray(np.where(mask,145,255).astype('uint8')).save(path)
            self.assertIsNone(profile_tip(path,cam,[72.,108.,0.],150.,1))
            self.assertIsNone(profile_tip(path,None,[72.,108.,0.],150.,1))

    def test_trace_is_an_explicit_manual_ear_option(self):
        edit=dict(values={'guideEarL':85},strokes=[],traceEars=True)
        mesh_edit.validate_manual(edit,'face')
        plain,controls=mesh_edit.split_guided(edit)
        self.assertEqual(plain,{})
        self.assertEqual(controls,edit['values'])
        for change in [dict(traceEars='1'),dict(traceEars=1),dict(values={'guideNose':100})]:
            with self.assertRaises(ValueError):
                mesh_edit.validate_manual({**edit,**change},'body')

class DeferredEarTests(unittest.TestCase):
    def test_underlay_does_not_use_blocked_pixels(self):
        from types import SimpleNamespace
        from engine.ear_projection import underlay
        points=np.array([[0,0,0],[.01,0,0],[0,.01,0],[.01,.01,0]])
        groups={'skin':np.ones(4,bool),'ears':np.array([True,False,False,False])}
        tri=np.array([[0,1,2],[2,1,3]])
        mask=np.array([1.,.5,0.,0.])
        img=np.full((4,4,3),[80,110,150],dtype='uint8')
        img[0,0]=[0,0,0]
        head=SimpleNamespace(surface=(points,groups,tri,None),ear_mask=mask,
            pending_ears=['L'],cameras=[(img,np.array([[0,0],[1,1],[2,2],[3,3]]),None)])
        weights=np.ones((4,1));neck=np.zeros(4);fill=np.zeros((4,3))
        underlay(head,weights,neck,fill)
        np.testing.assert_allclose(weights[:,0],[0,.5,1,1])
        np.testing.assert_allclose(fill[0],[80,110,150],atol=.01)
        np.testing.assert_allclose(fill[1],fill[0]*.5,atol=.01)
        self.assertFalse(fill[2:].any())

    def test_ear_edge_does_not_cross_scalp_or_other_ear(self):
        from types import SimpleNamespace
        from engine.photo_reproject import ear_amount
        guide=SimpleNamespace(tri=np.array([[0,1,2],[1,2,3],[4,5,6]]),
            g={'ears':np.array([False,True,True,True,True,True,False])})
        v=np.array([[45,0,0],[51,0,0],[52,1,0],[78,12,0],[-60,12,0],[-50,11,0],[-47,10,0]])
        weights=ear_amount(guide,v,'guideEarL')
        np.testing.assert_array_equal(weights,[0,0,0,1,0,0,0])

    def test_generation_option_is_typed_and_portrait_only(self):
        import pipeline
        for mode,value in [('face',True),('body',True),('combined',1),('portrait','yes')]:
            with self.assertRaisesRegex(pipeline.InputError,'귀 텍스처'):
                pipeline.create(mode,b'',b'',defer_ears=value)


class AutoEarTests(unittest.TestCase):
    def test_only_valid_generation_modes_and_booleans(self):
        import pipeline
        for mode,value in [('body',True),('face',True),('portrait',1),('combined','auto')]:
            with self.assertRaisesRegex(pipeline.InputError,'귀 텍스처'):
                pipeline.create(mode,b'',b'',auto_ears=value)

    def test_uncertain_side_remains_pending_and_source_is_preserved(self):
        import pipeline
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from engine import photo_hull
        guide=SimpleNamespace(v=np.zeros((2,3)),controls={
            'guideEarL':('head',0,np.array([20.,0.,0.]),None,3),
            'guideEarR':('head',1,np.array([-20.,0.,0.]),None,3)})
        # The right ear stops short of its target because of the fold guard.
        guide.deform=lambda v,opts:(np.array([[.02,0.,0.],[-.01,0.,0.]]),1.)
        def save(src,folder,mode,values,**kwargs):
            self.assertEqual(values['values'],{'guideEarL':100})
            self.assertTrue(values['traceEars'])
            for ext in ('obj','glb'):(folder/('model.'+ext)).write_bytes(b'updated')
            return {'projectedEars':['L']}
        root=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        work=root/'jobs'/('a'*32)
        work.mkdir(parents=True)
        for ext in ('obj','glb'):(work/('model.'+ext)).write_bytes(b'original')
        (work/'base.glb').write_bytes(b'comparison')
        record=dict(mode='body',pendingEars=['L','R'])
        with patch.multiple(pipeline,ROOT=root,JOBS=root/'jobs'), \
             patch.object(photo_hull,'get',return_value=guide), \
             patch.object(mesh_edit,'write_copy',side_effect=save), \
             patch.object(pipeline,'_validate_glb'),patch.object(pipeline,'_validate_obj'):
            pipeline._auto_fit_ears(work,record,dict(triangles=1,vertices=3))
        self.assertEqual(record['pendingEars'],['R'])
        self.assertEqual(record['autoEarSides'],['L'])
        self.assertEqual((work/'base.glb').read_bytes(),b'comparison')
        for ext in ('obj','glb'):
            self.assertEqual((work/('model.'+ext)).read_bytes(),b'updated')
            self.assertEqual((work/('ear-before.'+ext)).read_bytes(),b'original')
        self.assertEqual(list((root/'jobs').iterdir()),[work])

    def test_long_pinna_uses_interpolated_depth_and_real_occluders(self):
        from engine.photo_reproject import _ear_depth
        image=np.full((16,16),-10000.,'f')
        image[2,3]=52.
        _ear_depth(image,np.array([[1.,1.],[11.,1.],[1.,11.]]),
                   np.array([0.,100.,0.]),np.array([[0,1,2]]))
        self.assertAlmostEqual(image[2,2],10.)
        self.assertAlmostEqual(image[2,9],80.)
        self.assertEqual(image[2,3],52.)
        self.assertEqual(image[12,12],-10000.)

    def test_back_projection_keeps_the_lobe_on_its_own_side(self):
        from types import SimpleNamespace
        from engine.photo_reproject import _rear_ear_uv
        mask=np.zeros((280,340),'uint8')
        cv2.ellipse(mask,(170,126),(68,108),0,0,360,1,-1)
        cv2.fillConvexPoly(mask,np.array([[40,72],[121,116],[112,174]]),1)
        cam=View(4,mask,18,1.5,170.,220.)
        projected=np.array([[38.,72.],[73.,196.],[114.,151.]])
        guide=SimpleNamespace(g={'ears':np.ones(3,bool)},tri=np.array([[0,1,2]]))
        loc=np.array([[75.,182.],[68.,155.]],'f')
        mapped=_rear_ear_uv(cam,guide,np.ones((3,3)),projected,loc,'L')
        self.assertTrue(np.all(mapped[:,0]<170))
        self.assertTrue(np.all(mask[tuple(np.rint(mapped[:,::-1]).astype(int).T)]))
        np.testing.assert_array_equal(_rear_ear_uv(cam,guide,np.ones((3,3)),projected,loc,'R'),loc)
