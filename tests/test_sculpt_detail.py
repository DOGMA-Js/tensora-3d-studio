"""Local shape controls and brush safety tests; no browser or external files."""
import unittest
import numpy as np

from engine import mesh_edit, sculpt_detail as detail


def stroke(tool='draw', **options):
    return dict(dict(tool=tool, center=[.024, 0., .002], normal=[0.,0.,1.],
                     delta=[.004,.003,0.], radius=15, strength=.5,
                     mirror=False, invert=False), **options)


class DetailTests(unittest.TestCase):
    def test_catalog_and_permissions(self):
        controls=[r for *_,rows in detail.REGIONS for r in rows]
        self.assertEqual(len(controls),len(detail.LIMITS))
        self.assertTrue(set(mesh_edit.FACE|mesh_edit.TORSO|mesh_edit.HEAD_SHAPE)<=set(detail.LIMITS))
        for _,_,_,area,count,rows in detail.REGIONS:
            self.assertTrue(0<count<=len(rows))
            for key,_,_,limit,*_ in rows:
                for side in ('',':pos',':neg'):
                    if key=='gluteSmooth':
                        if side:
                            with self.assertRaises(ValueError):mesh_edit.validate_manual({key+side:limit},'body')
                        else:
                            mesh_edit.validate_manual({key:limit},'body')
                            with self.assertRaises(ValueError):mesh_edit.validate_manual({key:-limit},'body')
                    elif key=='gluteCleft' and side:
                        with self.assertRaises(ValueError):mesh_edit.validate_manual({key+side:-limit},'body')
                    else:mesh_edit.validate_manual({key+side:-limit},'body')
                if area=='body':
                    with self.assertRaises(ValueError):mesh_edit.validate_manual({key:limit},'face')
                if key not in mesh_edit.LIMITS:
                    with self.assertRaises(ValueError):mesh_edit.validate_edits({key:limit},'body')

    def test_payload_limits(self):
        detail.validate({'values':{'noseWidth:pos':-2,'noseWidth:neg':1},'strokes':[]},'face')
        for invalid in ({'headWidth:bad':1}, {'headWidth':1,'headWidth:pos':2},
                        {'headWidth:pos':False}, {'headWidth:neg':1e80},
                        {'values':{},'strokes':[]}, {'values':{},'strokes':[stroke()]*129},
                        {'values':{'brightness':1},'strokes':[]},
                        {'values':{'waistWidth':1},'strokes':[]}):
            with self.subTest(invalid=list(invalid)),self.assertRaises(ValueError):
                detail.validate(invalid,'face')
        for bad in (dict(radius=181),dict(strength=0),dict(center=[1,2]),dict(normal=[0,0,0]),
                    dict(delta=[float('nan'),0,0]),dict(invert=1),dict(mirror=0),dict(tool='unknown')):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                detail.validate({'values':{},'strokes':[stroke(**bad)]},'body')

    def test_brush_footprints(self):
        x,y=np.meshgrid(np.arange(-50.,51.,2),np.arange(-26.,27.,2))
        z=.002*(x*x+y*y)
        v=np.column_stack([x.ravel(),y.ravel(),z.ravel()])
        normal=np.column_stack([-.004*v[:,0],-.004*v[:,1],np.ones(len(v))])
        normal/=np.linalg.norm(normal,axis=1)[:,None]
        skin=np.abs(v[:,0])!=26.
        def smooth(a):
            rows=a.reshape(*x.shape,3)
            return ((np.roll(rows,1,1)+np.roll(rows,-1,1))*.5).reshape(-1,3)
        def apply(tool,**kw):
            d=np.zeros_like(v)
            detail._brush(v,d,normal,skin,smooth,[stroke(tool,**kw)])
            return d
        for tool in detail.TOOLS:
            with self.subTest(tool=tool):
                single=apply(tool)
                self.assertGreater(np.linalg.norm(single),0)
                self.assertFalse(np.any(single[~skin]))
                self.assertFalse(np.any(single[v[:,0]<0]))
                np.testing.assert_allclose(apply(tool,invert=True),-single)
                np.testing.assert_allclose(apply(tool,strength=.25),single*.5)
                mirrored=apply(tool,mirror=True).reshape(*x.shape,3)
                np.testing.assert_allclose(mirrored,mirrored[:,::-1]*[-1.,1.,1.],atol=1e-9)
        self.assertGreater(np.count_nonzero(apply('inflate',radius=22)),np.count_nonzero(apply('inflate',radius=9)))


class GlutealFoldTests(unittest.TestCase):
    def test_excludes_other_meshes(self):
        from engine import glute
        vertices=np.zeros((10,3))
        faces=np.array([[0,1,2]])
        self.assertIs(vertices,glute.automatic(vertices,faces))
        with self.assertRaises(ValueError):glute.adjust(vertices,faces,8)
        for payload in ({'gluteCleft':41},{'gluteCleft:neg':4},{'gluteCleft':True}):
            with self.assertRaises(ValueError):detail.validate(payload,'body')

    @unittest.skipUnless(mesh_edit.BODY.is_file(),'requires the local GNM Body v4 template')
    def test_default_and_manual_depth(self):
        from engine import glute
        with np.load(mesh_edit.BODY,allow_pickle=False) as ref:
            v=ref['template_vertex_positions'].astype('f8')
            tri=ref['triangles']
        for scale in (.80,1.,1.12):
            base=v*[scale,1.,scale]
            untouched=base.copy()
            fitted=glute.automatic(base,tri)
            np.testing.assert_array_equal(base,untouched)
            self.assertAlmostEqual(glute.depth(fitted*1000),glute.default_depth(base*1000),places=3)
            self.assertIs(glute.automatic(fitted,tri),fitted)
            # The continuous midline turns inward and vanishes below the abdomen.
            moved=(fitted-base)*1000
            self.assertTrue(np.all(moved[glute.UNDER[:,0],1]>0.))
            self.assertGreater(moved[19313,2],0.)
            self.assertLess(moved[19319,2],0.)
            self.assertLess(np.linalg.norm(moved[19322]),.5)
            self.assertTrue(np.all(moved[19320]==0.))
            deep,step=glute.adjust(fitted,tri,40.)
            self.assertEqual(step,1.)
            self.assertAlmostEqual(glute.depth(deep*1000),glute.capacity(base*1000),places=3)
            flat,step=glute.adjust(deep,tri,-40.)
            self.assertEqual(step,1.)
            self.assertAlmostEqual(glute.depth(flat*1000),0.,places=3)
            # The rear rim rolls across three loops without losing peak depth.
            for ids in ([3380,3381,3549,3550,3551],[3380,13030,13164,13165,13166]):
                dx,dz=np.diff(fitted[ids][:,[0,2]],axis=0).T
                angle=np.degrees(np.arctan2(-dz,abs(dx)))
                self.assertLess(abs(angle[0]-angle[1]),55.)
                self.assertTrue(np.all(np.diff(angle)<0.))
            # Only these eight three-vertex cross sections continue anteriorly.
            anterior=np.flatnonzero((base[:,2]>0)&np.any(deep!=base,axis=1))
            expected=[3988,3990,3992,3994,3996,13593,13595,13597,13599,13601,
                      19306,19307,19308,19315,19316,19317,19318,19319,19322,
                      19325,19326,19327,19328,19329]
            np.testing.assert_array_equal(anterior,expected)
            fixed=(abs(base[:,0])>.15)|(base[:,1]>.99)|(base[:,1]<.69)
            fixed|=(base[:,2]>0)&~np.isin(np.arange(len(base)),expected)
            np.testing.assert_array_equal(deep[fixed],base[fixed])
            normals=mesh_edit.normals(base,tri)
            moved=(base!=deep).any(axis=1)[tri].any(axis=1)
            for shape in [fitted,deep,flat]:
                changed=mesh_edit.normals(shape,tri)
                self.assertTrue(((changed*normals).sum(axis=1)[moved]>0).all())

# Hip fit regression
class HipPolishTests(unittest.TestCase):
    def test_smoothing_is_local_symmetric_and_manual_only(self):
        self.assertTrue(mesh_edit.align_hips({'gluteSmooth':70},'body'))
        self.assertFalse(mesh_edit.align_hips({'gluteSmooth':70},'face'))
        self.assertFalse(mesh_edit.align_hips({'values':{'gluteSmooth':70},'strokes':[],'surface':'clay'},'body'))
        for data in ({'gluteSmooth':True},{'gluteSmooth':-1},{'gluteSmooth:neg':30},{'gluteSmooth':101}):
            with self.assertRaises(ValueError):mesh_edit.validate_manual(data,'body')

    @unittest.skipUnless(mesh_edit.BODY.is_file(),'local Body v4 template required')
    def test_polish_keeps_the_centre_and_outside_vertices(self):
        from engine import glute
        with np.load(mesh_edit.BODY,allow_pickle=False) as ref:
            v=ref['template_vertex_positions'].astype(float)
            tri=ref['triangles']
        source=glute.automatic(v,tri)
        self.assertIs(glute.smooth(source,tri,0),source)
        out=glute.smooth(source,tri)
        self.assertGreater(np.max(abs(out-source)),.00001)
        self.assertAlmostEqual(glute.depth(out*1000),glute.depth(source*1000),places=5)
        self.assertEqual(glute.capacity(out*1000),glute.capacity(source*1000))
        np.testing.assert_array_equal(out[glute.UNDER.ravel()],source[glute.UNDER.ravel()])
        fixed=(abs(v[:,0])>.21)|(v[:,1]<.70)|(v[:,1]>1.08)
        np.testing.assert_array_equal(out[fixed],source[fixed])
        a=mesh_edit.normals(source,tri);b=mesh_edit.normals(out,tri)
        self.assertTrue(np.all((a*b).sum(1)>=0))
