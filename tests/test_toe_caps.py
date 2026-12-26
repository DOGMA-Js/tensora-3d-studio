"""Native mesh toe refinement tests. Synthetic geometry only."""
import unittest
from types import SimpleNamespace
import numpy as np

from engine.toe_caps import _caps, _guard, round_toes


def mesh():
    s,t=np.meshgrid(np.linspace(0,1,42),np.linspace(0,1,47))
    x=.10+.09*s
    y=.012+.009*np.sin(np.pi*t)
    z=-.05+t*(.24-.033*s*s)
    v=np.stack((x,y,z),axis=2).reshape(-1,3)
    grid=np.arange(len(v)).reshape(x.shape)
    a=grid[:-1,:-1].ravel()
    f=np.vstack((np.column_stack((a,a+1,a+42)),np.column_stack((a+1,a+43,a+42))))
    v[grid[-1,14],2]+=.003
    v[grid[-1,7],1]=0.
    return v,f


class ToeCapsTest(unittest.TestCase):
    def test_missing_landmarks_leave_vertices_untouched(self):
        v,f=mesh()
        points=np.zeros_like(v);points[:,0]=90.;points[:,1]=973.
        native=round_toes(v,f,points,np.ones(len(v),bool),SimpleNamespace(parts=[]),None)
        self.assertIs(native,v)

    def test_mirrored_contact_and_heel_are_preserved(self):
        v,f=mesh()
        ids=np.arange(len(v))
        gaps=[.33,.52,.68,.84]
        delta=_caps(v,f,ids,1,gaps)
        self.assertTrue(np.any(delta))
        np.testing.assert_array_equal(delta[v[:,2]<.095],0.)
        np.testing.assert_array_equal(delta[v[:,1]==0.],0.)
        mirror=np.array([-1.,1.,1.])
        np.testing.assert_allclose(_caps(v*mirror,f,ids,-1,gaps),delta*mirror,atol=1.e-9)

    def test_preset_preserves_indices_floor_and_orientation(self):
        v,f=mesh()
        prev=v.copy();tri=f.copy()
        points=np.zeros_like(v);points[:,0]=80.;points[:,1]=973.
        for style in ('male','female'):
            preset=SimpleNamespace(info={'feet':style,'strength':{'feet':1.}})
            new=round_toes(v,f,points,np.ones(len(v),bool),SimpleNamespace(parts=[]),preset)
            self.assertEqual(new.shape,v.shape)
            self.assertGreater(np.max(abs(new-v)),1.e-5)
            self.assertLessEqual(np.max(np.linalg.norm(new-v,axis=1)),.00350001)
            self.assertEqual(v[:,1].min(),new[:,1].min())
            def normal(p):
                a,b,c=p[f].transpose(1,0,2)
                return np.cross(b-a,c-a)
            n=normal(v)
            self.assertTrue(np.all(np.sum(n*normal(new),1)>=.45*(n*n).sum(1)))
        np.testing.assert_array_equal(v,prev)
        np.testing.assert_array_equal(f,tri)

    def test_sparse_or_flat_degenerate_input_is_skipped(self):
        v,f=mesh()
        v[:,0]=.12
        delta=_caps(v,f,np.arange(len(v)),1,[.33,.52,.68,.84])
        np.testing.assert_array_equal(delta,0.)
        self.assertIs(_guard(v,f,np.full_like(v,np.nan)),v)
