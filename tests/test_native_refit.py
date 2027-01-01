import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory

import numpy as np
from scipy.spatial.transform import Rotation

from engine.native_f.refit import MaterialMap, Safety, _graph, for_body, _fit
from engine.native_f.solver import digest
from tests.test_feature_registry import setup_dev


class TestPhotoRefit(unittest.TestCase):
    def test_separate_gate_and_blocking(self):
        with TemporaryDirectory() as folder:
            store = setup_dev(Path(folder))
            info = store.snapshot()
            row = next(r for r in info['features'] if r['id']=='refitA12F')
            self.assertEqual((row['on'],row['state']), (False,'lab'))
            path = '/api/rig/native-a12'
            rows = [dict(r,state='off',on=False) if r['id']=='refitA12F' else r
                    for r in info['features']]
            store.change(dict(action='save',features=rows,revision=info['revision']))
            self.assertTrue(store.permits(path,{'X-Tensora-Rig':'2.7.4'}))
            self.assertFalse(store.permits(path,{'X-Tensora-Rig':'2.7.4','X-Tensora-Refit':'1'}))

    def test_same_topology_required_cache_is_shape_specific(self):
        f=np.zeros((74000,3),dtype=np.int32)
        v=np.zeros((37105,3),dtype=np.float32)
        class Ref:
            rest_hash=digest(v,'<f4')
            face_hash=digest(f,'<i4')
        r=Ref()
        self.assertIs(for_body(r,v,f),r)
        self.assertRaises(ValueError,for_body,r,v,f+1)
        self.assertRaises(ValueError,for_body,r,v[:-1],f)
        with patch('engine.native_f.refit.FittedRig',side_effect=lambda *args:object()) as factory:
            self.addCleanup(_fit.cache_clear)
            v[1,0]=.1
            first=for_body(r,v,f)
            self.assertIs(for_body(r,v.copy(),f),first)
            v[1,0]+=.001
            self.assertIsNot(for_body(r,v,f),first)
            self.assertEqual(factory.call_count,2)
            v[1,0]=np.nan
            self.assertRaises(ValueError,for_body,r,v,f)

    def test_rotation_covariance_and_site_ids(self):
        f=np.array([[0,1,2],[2,1,3],[0,3,1],[2,3,0]])
        p=np.array([[0.,0.,0.],[0,0,1],[0,1,0],[1,0,0]])
        ids=np.array([2,0])
        m=MaterialMap(_graph(f,len(p)),ids)
        q=Rotation.from_euler('xyz',[.5,.7,-.3]).as_matrix()
        d=p+.07
        np.testing.assert_allclose(m.transfer(p,p@q+2,d),d[ids]@q,atol=1e-10)

    def test_contact_guard(self):
        f=np.array([[0,1,2],[3,4,5]])
        v=np.array([[0,0,0],[1,0,0],[0,1,0],[0,.2,.2],[.3,.4,.2],[.4,.5,.6]],dtype='f4')
        safety=Safety(_graph(f,len(v)),f,np.arange(6))
        q=v.copy()
        q[4,2]=-.5
        self.assertTrue(safety.check.check(q*1000))
        fixed=safety.limit(v,q)
        self.assertFalse(safety.check.check(fixed*1000))
        np.testing.assert_array_equal(safety.limit(v,v),v)
        q[4,2]=np.inf
        self.assertRaises(ValueError,safety.limit,v,q)
