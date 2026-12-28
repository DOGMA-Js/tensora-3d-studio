"""Native asset invariants and the runtime projection guard."""
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parents[1]))
import numpy as np
from engine import bust_topology as bt

class TestTopology(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m=bt.asset()
        with np.load(bt.BODY) as ref:
            cls.t=ref['template_vertex_positions']
            cls.tri=ref['triangles']
            cls.skin=ref['deformation_rig/skinning_weights']

    def test_native_and_symmetry(self):
        m=self.m
        np.testing.assert_array_equal(m['template'][m['outside']],self.t[m['outside']])
        np.testing.assert_array_equal(m['template'][m['ids']],m['template'][m['opposite']]*[-1,1,1])
        np.testing.assert_array_equal(m['tri'][:-len(m['patch'])],np.delete(self.tri,m['cut'],axis=0))
        self.assertEqual(len(m['template']),41097)
        self.assertTrue(np.all(m['uvw']>=0))
        np.testing.assert_allclose(m['uvw'].sum(1),1,atol=1e-12)
        np.testing.assert_array_equal(m['original_ids'],self.tri[m['origin']])

    def test_edges_and_weld(self):
        def edges(f):
            rows=np.column_stack([f.ravel(),np.roll(f,-1,axis=1).ravel()])
            keys,n=np.unique(np.sort(rows,axis=1),axis=0,return_counts=True)
            self.assertLessEqual(n.max(),2)
            return keys[n==1]
        m=self.m
        np.testing.assert_array_equal(edges(m['tri']),edges(self.tri))
        np.testing.assert_array_equal(np.unique(edges(m['patch'])),m['boundary'])
        self.assertEqual(m['rings'].shape,(2,29,64))

    def test_cuff(self):
        m=self.m
        self.assertEqual(int(m['version']),3)
        self.assertEqual(m['arc_ids'].shape,(2,2,31))
        self.assertEqual(m['quads'].shape,(3920,4))
        self.assertEqual(len(m['boundary']),104)
        self.assertTrue(np.array_equal(m['imf'],m['rings'][:,21,32:]))
        self.assertTrue(np.all(m['buffer_steps']>0))
        self.assertFalse(np.isin(m['arc_ids'],m['boundary']).any())
        ids=m['arc_ids']
        np.testing.assert_array_equal(m['template'][ids[0]],m['template'][ids[1]]*[-1,1,1])
        for i in range(2):
            rail=m['rings'][i,-1,m['arc_columns']]
            for extra in ids[i]:
                quads=np.stack((rail[:-1],extra[:-1],extra[1:],rail[1:]),axis=1)
                lookup=set(tuple(sorted(q)) for q in m['quads'])
                self.assertTrue(all(tuple(sorted(q)) in lookup for q in quads))
                rail=extra

    def test_meridian(self):
        m=self.m
        grid=m['bridge']
        self.assertEqual(grid.shape,(28,9))
        self.assertTrue(np.isin(grid[:,4],m['midline']).all())
        quads={tuple(sorted(face)) for face in m['quads']}
        for a,b in zip(grid,grid[1:]):
            for j in range(grid.shape[1]-1):
                self.assertIn(tuple(sorted([a[j],a[j+1],b[j+1],b[j]])),quads)
        ref=bt.asset(anchor=True)
        np.testing.assert_array_equal(ref['outside'],m['outside'])
        np.testing.assert_array_equal(ref['boundary'],m['boundary'])
        np.testing.assert_allclose(m['blend'].sum(1),1)
        self.assertGreaterEqual(float(m['blend'].min()),0.)
        coords=np.einsum('ij,ijk->ik',m['blend'],ref['atlas'][m['transfer']])
        np.testing.assert_allclose(coords,m['atlas'][m['ids']],atol=1e-9)

    def test_weight_channels(self):
        rng=np.random.default_rng(28)
        for skin in (self.skin,rng.uniform(size=(100,len(self.t)))):
            mapped=bt.weights(self.m,skin)
            self.assertEqual(mapped.shape,(41097,len(skin)))
            self.assertGreaterEqual(mapped.min(),0)
            np.testing.assert_allclose(mapped.sum(1),1,atol=1e-12)

    def test_crossing(self):
        p=np.array([[0,0,0],[1,0,0],[0,1,0],[.2,.2,-1],[.2,.2,1],[.8,.2,1]],float)
        m=dict(tri=np.array([[0,1,2],[3,4,5]]),patch=np.array([[3,4,5]]))
        with self.assertRaises(ValueError):bt.guard_intersections(p,m)
        p[3:,0]+=2
        bt.guard_intersections(p,m)

if __name__=='__main__':unittest.main()
