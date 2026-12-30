"""Multi-view depth opt-in without a socket, a model load or a worker."""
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


class PhotoDepthLab(unittest.TestCase):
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



    def test_depth_is_combined_and_automatic_only(self):
        field='X-Studio-Photo-Depth'
        for value in (None,'0','1'):
            status,call=self.route([] if value is None else [(field,value)])
            self.assertEqual(status,202)
            self.assertIs(call.kwargs['photo_depth'],value=='1')
            self.assertEqual(call.kwargs['depth_build'],'abcdef12' if value=='1' else None)
            for key in ('human_delight','axilla_guard'):
                self.assertIs(call.kwargs[key],False)
        status,call=self.route([(field,'1'),('X-Studio-Human-Delight','1'),
                               ('X-Studio-Axilla-Guard','1')])
        self.assertEqual(status,202)
        for key in ('human_delight','axilla_guard','photo_depth'):
            self.assertIs(call.kwargs[key],True)

    def test_depth_rejects_duplicate_invalid_or_incompatible_values(self):
        field='X-Studio-Photo-Depth'
        for headers in [[(field,'1'),(field,'0')],[(field,'true')],[(field,'2')],[(field,'')]]:
            self.assertEqual(self.route(headers),(400,None))
        for mode,auto in [('face',True),('portrait',True),('body',True),('combined',False)]:
            self.assertEqual(self.route([(field,'1')],mode=mode,auto='1' if auto else '0'),(400,None))
            with self.assertRaisesRegex(pipeline.InputError,'다중 시점'):
                pipeline.create(mode,b'',b'',auto=auto,photo_depth=True,depth_build='abc12345')
        for flag,build in [(True,None),(True,'not hex!'),(False,'abc12345'),(1,'abc12345'),('1',None)]:
            with self.assertRaisesRegex(pipeline.InputError,'다중 시점'):
                pipeline.create('combined',b'',b'',auto=True,photo_depth=flag,depth_build=build)

    def test_switch_off_on_off_and_revision_evidence(self):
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


                for on in [False,True,False]:
                    r=pipeline.create('combined',b'x',b'',[b'x']*11,auto=True,axilla_guard=True,
                                      chest_lab_build='deadbeef',human_delight=True,delight_build='deadbeef',
                                      photo_depth=on,depth_build='deadbeef' if on else None,
                                      hand_texture='male',limb_build='deadbeef')
                    pipeline.active=None
                    folder=jobs/r['id'];results.append(folder)
                    for name in ('limb-texture.json','lab-chest.json','lab-delight.json'):
                        self.assertTrue((folder/name).is_file())
                    self.assertEqual((folder/'lab-depth.json').is_file(),on)
                    self.assertEqual('photoDepth' in r,on)
                    self.assertEqual('photoDepth' in json.loads((folder/'state.json').read_bytes()),on)
                self.assertEqual(len(set(results)),3)
                expected={'enabled':True,'build':'deadbeef'}
                self.assertEqual(json.loads((results[1]/'lab-depth.json').read_bytes()),expected)
                state=json.loads((results[1]/'state.json').read_bytes())
                self.assertEqual(state['photoDepth'],expected)
                # The mocked worker did not produce its photographic evidence.
                for report in pipeline._required_reports(state):
                    (results[1]/report).write_text('{}',encoding='utf8')
                copy=jobs/('0'*32);copy.mkdir()
                pipeline.stage_inputs(copy,state)
                self.assertEqual(json.loads((copy/'lab-depth.json').read_bytes()),expected)
