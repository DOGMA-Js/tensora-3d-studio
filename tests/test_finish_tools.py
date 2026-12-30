"""Completion-only preview API. The client sends enums, never files or paths."""
from email.message import Message
import io
import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import threading
from pathlib import Path
import tempfile

import numpy as np
from engine import finish_tools as tools, forefoot
import pipeline
import studio


class FinishTests(TestCase):
    def setUp(self):
        self.key = 'a' * 32
        self.server = SimpleNamespace(features=studio.feature_registry.Registry(studio.BASE, local=False), origin='http://127.0.0.1:7781',host='127.0.0.1:7781',
                                      key='key',name='local',cookie='cookie',build='ff123456',sculpt_lock=threading.Lock())
        self.record = dict(id=self.key, combined=True, mode='body', status='done')
        self.choices = dict(tool='limbs', hand='keep',foot='male',shape=True)
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.temp/'tmp').mkdir()
        self.enterContext(patch.multiple(pipeline, ROOT=self.temp, records={self.key:self.record},active=None))
        self.enterContext(patch.object(pipeline,'file_for',return_value=self.temp/'model.glb'))
        self.enterContext(patch.object(pipeline,'_file_hash',return_value='a'*64))
        self.stamp = self.enterContext(patch.object(tools.region,'source_stamp',return_value='test'))
        self.build = self.enterContext(patch.object(tools,'build',return_value=({},b'native',b'preview',None)))

    def call(self,body,action='preview',override=None,auth=True):
        req=object.__new__(studio.Handler)
        req.server=self.server
        req.path=f'/api/finish/{self.key}/{action}'
        data=json.dumps(body).encode()
        req.rfile=io.BytesIO(data)
        req.headers=Message()
        headers={'Host':self.server.host,'Origin':self.server.origin,
                 'Content-Length':str(len(data)),'Content-Type':'application/json','X-Studio-Finish':'1'}
        if auth:headers.update({'X-Studio-Key':'key','Cookie':'local=cookie'})
        for name,value in {**headers,**(override or {})}.items():req.headers[name]=value
        req.error=lambda code,*args:(code,None)
        req.reply=lambda code,*args:(code,args[-1])
        return req.handle_route(True)

    def test_local_only_and_no_arbitrary_inputs(self):
        for kw in [dict(auth=False),dict(override={'Origin':'https://example.invalid'}),
                   dict(override={'X-GNM-Client':'1'}),dict(override={'X-Studio-Finish':'0'})]:
            self.assertEqual(self.call(self.choices,**kw)[0],403)
        for bad in [dict(tool='delight',path='x'),dict(self.choices,shape=1),
                    dict(self.choices,hand='../x'),dict(self.choices,foot='keep')]:
            self.assertEqual(self.call(bad)[0],422)
        self.record.update(combined=False,mode='face')
        self.assertEqual(self.call(self.choices)[0],422)
        self.build.assert_not_called()

    def test_no_save_without_current_preview(self):
        self.assertEqual(self.call(self.choices,'save')[0],409)
        code,headers=self.call(self.choices)
        self.assertEqual(code,200)
        token=headers['X-Studio-Source']
        self.assertEqual(self.call(dict(self.choices,preview=token,foot='female'),'save')[0],409)
        self.stamp.return_value='different'
        self.assertEqual(self.call(dict(self.choices,preview=token),'save')[0],409)
        self.assertEqual(list(pipeline.records),[self.key])

    def test_shape_and_texture_are_independent(self):
        rec=dict(combined=True,limbPreset='sculpt-v2',footTexture='male',limbShape=True)
        self.assertTrue(forefoot.enabled(rec))
        rec.update(limbShapes=dict(hands='female',feet='photo'))
        self.assertFalse(forefoot.enabled(rec))

    def test_coordinates_use_native_face_indices(self):
        locate=tools._locate(np.array([[[0.,0.],[0.,3.],[3.,0.]]]),np.array([[20,25,30]]))
        rows,faces,bary=locate(np.array([2049,4000]))
        np.testing.assert_array_equal(rows,[0])
        np.testing.assert_array_equal(faces,[[20,25,30]])
        np.testing.assert_allclose(bary,[[1/3,1/3,1/3]])
