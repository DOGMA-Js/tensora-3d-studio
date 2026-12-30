"""Lab route and job contract without a socket, a model load or a worker."""
import io
import json
from email.message import Message
from pathlib import Path
import tempfile
from threading import BoundedSemaphore
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PIL import Image

import pipeline
import studio


class ChestLab(unittest.TestCase):
    def route(self, headers=(), mode='combined', auto='1'):
        req=object.__new__(studio.Handler)
        req.server=SimpleNamespace(features=studio.feature_registry.Registry(studio.BASE, local=False), build='abcdef12',slots=BoundedSemaphore())
        req.auth=lambda post:True
        req.path='/api/jobs'
        req.headers=Message()
        req.rfile=io.BytesIO(b'x'*12)
        req.error=lambda status,*args:status
        req.reply=lambda status,*args:status
        for key,value in [('Content-Type','application/octet-stream'),('Content-Length','12'),
                          ('X-Front-Size','1'),('X-Studio-Views',','.join(['1']*11)),
                          ('X-Studio-Mode',mode),('X-Studio-Auto',auto),*headers]:
            req.headers[key]=value
        with patch.object(pipeline,'create') as create, patch.object(studio.review,'route',return_value=False):
            result=req.handle_route(True)
            return result,create.call_args

    def test_valid_flags_and_server_build(self):
        for guard in (False,True):
            status,call=self.route([('X-Studio-Axilla-Guard',str(int(guard)))])
            self.assertEqual(status,202)
            self.assertIs(call.kwargs['axilla_guard'],guard)
            self.assertNotIn('chest_contour',call.kwargs)
            self.assertEqual(call.kwargs['chest_lab_build'],'abcdef12' if guard else None)
        self.assertEqual(self.route()[0],202)

    def test_bad_headers_are_rejected_before_job_creation(self):
        for retired in ('Chest-Contour','Local-Chest','Photo-Curves','Bust-Six'):
            for value in ('0','1'):
                self.assertEqual(self.route([('X-Studio-'+retired,value)])[0],400)
        for name in ('X-Studio-Axilla-Guard',):
            on=[(name,'1')]
            for opt in [dict(headers=on*2),dict(headers=[(name,'true')]),dict(headers=on,auto='0'),
                        dict(headers=on,mode='portrait'),dict(headers=on,mode='body')]:
                self.assertEqual(self.route(**opt),(400,None))

    def test_invalid_flags_and_build_are_rejected_by_pipeline(self):
        for kw in [dict(axilla_guard=1),dict(axilla_guard='1'),dict(chest_lab_build='deadbeef'),
                   dict(axilla_guard=True),dict(axilla_guard=True,chest_lab_build='abcdef1g')]:
            with self.assertRaisesRegex(pipeline.InputError,'상체 실험'):
                pipeline.create('combined',b'',b'',auto=True,**kw)
        for mode,auto in [('portrait',True),('combined',False)]:
            with self.assertRaisesRegex(pipeline.InputError,'상체 실험'):
                pipeline.create(mode,b'',b'',auto=auto,axilla_guard=True,chest_lab_build='abcd1234')

    def test_new_jobs_keep_experiments_and_legacy_settings_separate(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            jobs=root/'jobs';jobs.mkdir()
            for name in ('metadata.json','model.tflite','edge_xxs/metadata.json','edge_xxs/model.tflite',
                         'vit_large/metadata.json','vit_large/model.tflite'):
                f=root/name;f.parent.mkdir(exist_ok=True);f.touch()
            placeholder=root/'metadata.json'
            with patch.multiple(pipeline,ROOT=root,JOBS=jobs,records={},active=None,HEAD=placeholder,
                                BODY=placeholder,GMR=root,GLR=root), \
                    patch.object(pipeline.threading.Thread,'start'), \
                    patch.object(pipeline,'normalize',return_value=Image.new('RGB',(256,256))):
                results=[]
                for on in (False,True,False):
                    r=pipeline.create('combined',b'x',b'',[b'x']*11,auto=True,chest=100,
                                      hand_texture='male',limb_build='deadbeef',axilla_guard=on,
                                      chest_lab_build='deadbeef' if on else None)
                    pipeline.active=None
                    folder=jobs/r['id'];results.append(folder)
                    self.assertEqual(r['chest'],0)
                    self.assertFalse((folder/'chest.json').exists())
                    self.assertTrue((folder/'limb-texture.json').is_file())
                    self.assertEqual((folder/'lab-chest.json').exists(),on)
                    self.assertEqual('chestLab' in r,on)
                self.assertEqual(len(set(results)),3)
                expected=dict(axillaGuard=True,build='deadbeef')
                self.assertEqual(json.loads((results[1]/'lab-chest.json').read_bytes()),expected)
                self.assertEqual(json.loads((results[1]/'state.json').read_bytes())['chestLab'],expected)
