import hashlib
import unittest
import tempfile
from pathlib import Path
import json
import numpy as np
from engine.runtime import BODY
from engine.native_f.solver import OriginalRig, DEFAULT
from engine.native_f.reference import crop
from tests.test_feature_registry import setup_dev

class NativeA12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=OriginalRig(BODY)

    def test_exact_topology_and_refit_guard(self):
        r=self.r
        self.assertEqual(r.rig.num_joints,108)
        self.assertEqual(r.rest.shape,(37105,3))
        self.assertEqual(r.faces.shape,(74000,3))
        self.assertEqual(len(crop(r.g,r.rest)[0]),29699)
        self.assertEqual(len(r.a12.ids),2052)
        r.require_match(r.rest,r.faces)
        moved=r.rest.copy()
        moved[0,0]+=.0001
        self.assertRaises(ValueError,r.require_match,moved,r.faces)
        self.assertRaises(ValueError,r.require_match,r.rest,r.faces[::-1])

    def test_repeat_and_unchanged_outside(self):
        r=self.r
        mask=np.ones(37105,bool)
        mask[r.a12.ids]=False
        for p,d,tw in [('abduction',87,'supination'),('flexion',113,'pronation'),('flexion',180,'neutral')]:
            prev,q=r.pose(p,d,tw,sampled=True)
            np.testing.assert_array_equal(prev[mask],q[mask])
            r.pose(p,0,tw,strength=130)
            again=r.pose(p,d,tw,sampled=True)[1]
            np.testing.assert_array_equal(q,again)
            self.assertTrue(np.isfinite(q).all())
        self.assertGreater(np.linalg.norm(q-prev,axis=1).max(),.01)

    def test_driver_order_and_clock(self):
        r=self.r
        q0=r.forward('flexion',110,'neutral')
        q1=r.forward('flexion',115,'neutral')
        prev,final=r._layers(.4*q0+.6*q1,'flexion',113,DEFAULT,50,130,100)
        np.testing.assert_array_equal(final,r.a12.apply(prev,'flexion',113,50,130,100,100))
        np.testing.assert_array_equal(final,r.pose('flexion',113,strength=130,sampled=True)[1])
        self.assertGreater(abs(r.pose('flexion',113,strength=130)[1]-final).max(),1e-5)
        self.assertRaises(ValueError,r.pose,'flexion',181)
        self.assertRaises(ValueError,r.pose,'abduction',120,strength=131)

    def test_existing_registry(self):
        with tempfile.TemporaryDirectory() as folder:
            registry=setup_dev(Path(folder))
            draft=registry.snapshot()['features']
            old=[x for x in draft if x['id'] not in ('nativeA12F','hairOptics')]
            text=json.dumps(dict(features=old,previous=old,serial=4))
            registry.local.write_text(text,encoding='utf8')
            for k in ('features','previous'):
                rows=registry.snapshot()[k]
                self.assertEqual([x for x in rows if x['id'] not in ('nativeA12F','hairOptics')],old)
                row=next(x for x in rows if x['id']=='nativeA12F')
                self.assertEqual((row['state'],row['on']),('lab',False))
            self.assertEqual(registry.local.read_text('utf8'),text)
            snap=registry.snapshot()
            rows=[dict(x,state='off',on=False) if x['id']=='nativeA12F' else x for x in snap['features']]
            registry.change(dict(action='save',revision=snap['revision'],features=rows))
            self.assertFalse(registry.permits('/api/rig/native-a12',{'X-Tensora-Rig':'2.7.4'}))
