"""Upper-body de-lighting contract without a socket, a model load or a worker."""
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


class HumanDelightLab(unittest.TestCase):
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


    def test_delight_is_independent_of_auto_and_chest(self):
        flag='X-Studio-Human-Delight'
        for auto in ('0','1'):
            for value in (None,'0','1'):
                status,call=self.route([] if value is None else [(flag,value)],auto=auto)
                self.assertEqual(status,202)
                self.assertIs(call.kwargs['human_delight'],value=='1')
                self.assertEqual(call.kwargs['delight_build'],'abcdef12' if value=='1' else None)
        status,call=self.route([(flag,'1'),('X-Studio-Axilla-Guard','1')])
        self.assertEqual(status,202)
        for key in ('human_delight','axilla_guard'):
            self.assertIs(call.kwargs[key],True)

    def test_delight_rejects_bad_headers_and_settings(self):
        field='X-Studio-Human-Delight'
        for headers in [[(field,'1'),(field,'0')],[(field,'true')],[(field,'2')],[(field,'')]]:
            self.assertEqual(self.route(headers),(400,None))
        for mode in ['face','portrait','body']:
            self.assertEqual(self.route([(field,'1')],mode=mode),(400,None))
            with self.assertRaisesRegex(pipeline.InputError,'디라이팅'):
                pipeline.create(mode,b'',b'',human_delight=True,delight_build='abc12345')
        for flag,build in [(True,None),(True,'bad'),(False,'abc12345'),(1,'abc12345'),('1',None)]:
            with self.assertRaisesRegex(pipeline.InputError,'디라이팅'):
                pipeline.create('combined',b'',b'',human_delight=flag,delight_build=build)

    def test_switch_off_on_off_and_keep_build_in_history(self):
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

                for on,auto in [(False,True),(True,True),(False,True),(True,False)]:
                    r=pipeline.create('combined',b'x',b'',[b'x']*11,auto=auto,axilla_guard=auto,
                                      chest_lab_build='deadbeef' if auto else None,
                                      human_delight=on,delight_build='deadbeef' if on else None,
                                      hand_texture='male',limb_build='deadbeef')
                    pipeline.active=None
                    folder=jobs/r['id'];results.append(folder)
                    self.assertTrue((folder/'limb-texture.json').exists())
                    self.assertEqual((folder/'lab-chest.json').exists(),auto)
                    self.assertEqual((folder/'lab-delight.json').exists(),on)
                    self.assertEqual('humanDelight' in r,on)
                self.assertEqual(len(set(results)),4)
                for index in (1,3):
                    expected={'enabled':True,'build':'deadbeef'}
                    self.assertEqual(json.loads((results[index]/'lab-delight.json').read_bytes()),expected)
                    self.assertEqual(json.loads((results[index]/'state.json').read_bytes())['humanDelight'],expected)
