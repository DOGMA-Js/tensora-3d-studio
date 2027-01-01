import unittest
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np

import rig_service as service
from engine.native_f import live
from tests.test_feature_registry import setup_dev


class LiveRefit(unittest.TestCase):
    def test_disabled_lab_blocks_actual_preview_and_export(self):
        with TemporaryDirectory() as folder:
            registry = setup_dev(Path(folder))
            info = registry.snapshot()
            rows = [dict(r, state='off', on=False) if r['id']=='refitA12F' else r
                    for r in info['features']]
            registry.change(dict(action='save', features=rows, revision=info['revision']))
            for action in ('preview','export','blend'):
                path = '/api/rig/body/model/'+action
                headers = {'X-Tensora-Rig':'2.7.4'}
                self.assertTrue(registry.permits(path, headers))
                self.assertFalse(registry.permits(path, {**headers,'X-Tensora-Refit':'1'}))

    def test_refit_is_a_full_body_preview_only_with_tensora(self):
        headers = Message()
        req = SimpleNamespace(headers=headers, error=lambda code,*a:code, file=lambda path:path)
        def preview(key):
            return service.package(req,key,'model','preview',b'')
        with patch.object(service,'materialize',return_value='full') as build:
            headers['X-Tensora-Refit']='1'
            self.assertEqual(preview('body'),400)
            headers['X-Tensora-Rig']='2.7.4'
            self.assertEqual(preview('face'),400)
            build.assert_not_called()
            headers['X-Tensora-Preview']='joints'
            self.assertEqual(preview('body'),'full')
            build.assert_called_once_with('body','model',adaptive=True,a12=True)
            headers['X-Tensora-Refit']='1'
            self.assertEqual(preview('body'),400)
            build.assert_called_once()

    def test_cache_cannot_reuse_the_wrong_rig(self):
        with TemporaryDirectory() as d, patch.object(service,'cache',None):
            root=Path(d)
            (root/'tmp').mkdir()
            f=root/'model.glb'
            f.write_bytes(b'original')
            def build(src,dst,mode,**kw):
                dst.write_bytes(b'A12' if kw.get('a12') else b'base')
            with patch.object(service.pipe,'ROOT',root), patch.object(service.pipe,'file_for',return_value=f), patch('engine.rig.build',side_effect=build) as builds:
                try:
                    for flag,want in ((False,b'base'),(True,b'A12'),(True,b'A12'),(False,b'base')):
                        path=service.materialize('body','model',adaptive=True,a12=flag)
                        self.assertEqual(path.read_bytes(),want)
                    self.assertEqual(builds.call_count,3)
                    self.assertEqual(f.read_bytes(),b'original')
                finally:
                    if service.cache:service.cache[1].cleanup()

    def test_native_ids_split_sides_and_follow_uv_duplicates(self):
        rest=np.zeros((37105,3),dtype='<f4')
        rest[0,0]=-.1
        ids=np.array([0,5])
        ref=SimpleNamespace(face_hash='expected',a12=SimpleNamespace(ids=ids))
        remap=np.array([5,0,7,5])
        targets=[]
        arrays=[]
        def attr(values,*args,**kw):
            arrays.append(values.copy())
            return len(arrays)-1
        names=['expr','identity','toe']
        meta={'adaptive':{'bind':[0]*108}}
        # Source UV index 5 appears twice. Both entries must follow the
        # same left-side field, while index 7 has no corrective.
        field=np.zeros((2*(len(live.ANGLES)-1),len(rest),3),dtype='<f4')
        field[:,ids]=1
        left=np.zeros(len(rest),dtype='<f4')
        left[5]=1
        with patch.object(live,'reference_rig',return_value=ref), patch.object(live,'digest',return_value='expected'), patch.object(live,'_bank',return_value=(field,[],left)):
            ref.faces=np.zeros((74000,3),int)
            live.install(SimpleNamespace(attr=attr),{'triangles':ref.faces},rest,{1:remap},{1:({},targets)},names,meta,{'contour':100})
        self.assertEqual(meta['adaptive']['a12']['start'],3)
        self.assertEqual(len(targets),len(names)-3)
        self.assertEqual(len(targets),4*(len(live.ANGLES)-1))
        self.assertTrue(np.array_equal(arrays[0][:,0],[0,1,0,0]))
        self.assertTrue(np.array_equal(arrays[-1][:,0],[1,0,0,1]))
