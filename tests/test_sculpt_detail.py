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
                    mesh_edit.validate_manual({key+side:-limit},'body')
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
