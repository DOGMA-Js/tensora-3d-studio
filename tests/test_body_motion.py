"""Bundled motion data and local session boundary checks. Never read a user's job."""
import hashlib
import http.client
import json
from pathlib import Path
import struct
import threading
import unittest
from unittest.mock import patch

import local_session
import studio


class BodyMotionLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=cls.enterClassContext(studio.LocalApp(0))
        worker=threading.Thread(target=cls.app.serve_forever,args=(.02,),daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join,3)
        cls.addClassCleanup(cls.app.shutdown)

    def request(self,path,headers=None,body=None):
        c=http.client.HTTPConnection('127.0.0.1',self.app.server_port,timeout=10)
        try:
            c.request('POST' if body is not None else 'GET',path,body,headers or {})
            r=c.getresponse()
            return r.status,r.read(),r.getheader('Set-Cookie','').split(';')[0]
        finally:c.close()

    def session(self):
        a=self.app
        ticket=local_session.make_ticket(a.tickets.master,a.instance)
        headers={'Content-Type':'text/plain','Origin':a.origin}
        status,raw,cookie=self.request('/connect/',headers,ticket)
        self.assertEqual(status,200)
        self.assertEqual(self.request('/connect/',headers,ticket)[0],403)
        return {'Origin':a.origin,'Cookie':cookie,'X-Studio-Key':json.loads(raw)['requestKey']}

    def test_only_studio_sessions_can_read_motion(self):
        h=self.session()
        for name in ['catalog','bundle','rw000','rw364','rw365']:
            path='/api/body-motion/'+name
            for bad in [{},{'Cookie':h['Cookie']},{**h,'Origin':'https://example.invalid'},
                        {**h,'X-Studio-Key':'expired'},{**h,'X-GNM-Client':'bridge'}]:
                self.assertEqual(self.request(path,bad)[0],403)
        for path in ['/api/body-motion/rw366','/api/body-motion/rw999','/api/body-motion/rw000.bin',
                     '/api/body-motion/extra','/api/body-motion/st415','/api/body-motion/cc001',
                     '/presets/body-motion/catalog.json','/static/../presets/body-motion/rw001.bin',
                     '/api/body-motion/../studio.py']:
            self.assertEqual(self.request(path,h)[0],404,path)
        read_bytes=Path.read_bytes
        with patch.object(Path,'read_bytes',autospec=True,side_effect=lambda p:
                b'invalid' if p.suffix=='.bin' else read_bytes(p)):
            self.assertEqual(self.request('/api/body-motion/rw001',h)[0],409)

    def test_motion_choices(self):
        code,raw,_=self.request('/api/body-motion/catalog',self.session())
        self.assertEqual(code,200)
        data=json.loads(raw)
        self.assertEqual(len(data['reference']),64)
        groups=data['groups']
        self.assertEqual(len(groups),26)
        self.assertEqual(len({g['id'] for g in groups}),len(groups))
        self.assertEqual({g['category'] for g in groups},{'walk','pose','arms','turn','jog'})
        arms=[g for g in groups if g['category']=='arms']
        self.assertEqual(len(arms),7)
        options={'natural','power','hipR','hipL','hips','pocketR','pockets'}
        self.assertEqual({v['arm'] for g in arms for v in g['variants']},options)
        for g in arms:
            self.assertEqual([v['heelCm'] for v in g['variants']],[0,3,5,7,9])
            self.assertEqual(len({v['arm'] for v in g['variants']}),1)
        walks=[g for g in groups if g['variants'][0].get('styleId')]
        self.assertEqual(len(walks),8)
        choices={(cm,arm) for cm in (0,3,5,7,9) for arm in options|{'signature'}}
        for g in walks:
            variants=g['variants']
            self.assertEqual(len(variants),40)
            self.assertEqual({(v['heelCm'],v['arm']) for v in variants},choices)
            self.assertEqual({v['styleId'] for v in variants},{variants[0]['id']})
            for height in (0,3,5,7,9):
                self.assertEqual(len({v['strideSeconds'] for v in variants if v['heelCm']==height}),1)

    def test_complete_export_bundle(self):
        h=self.session()
        status,data,_=self.request('/api/body-motion/bundle',h)
        self.assertEqual(status,200)
        manifest=json.loads(self.request('/api/body-motion/catalog',h)[1])['hashes']
        i=0
        for key in sorted(manifest):
            self.assertEqual(data[i:i+5].decode('ascii'),key)
            size=int.from_bytes(data[i+5:i+9],'little')
            self.assertEqual(data[i+9:i+41].hex(),manifest[key])
            i+=41
            self.assertEqual(hashlib.sha256(data[i:i+size]).hexdigest(),manifest[key])
            i+=size
        self.assertEqual(i,len(data))
        original=Path.read_bytes
        with patch.object(Path,'read_bytes',autospec=True,side_effect=lambda p:
                b'bad' if p.name=='rw365.bin' else original(p)):
            self.assertEqual(self.request('/api/body-motion/bundle',h)[0],409)

    def test_motion_payloads(self):
        h=self.session()
        code,raw,_=self.request('/api/body-motion/catalog',h)
        self.assertEqual(code,200)
        data=json.loads(raw)
        variants=[v for g in data['groups'] for v in g['variants']]
        self.assertEqual(sorted(v['id'] for v in variants),[f'rw{i:03d}' for i in range(366)])
        self.assertEqual(set(data['hashes']),{v['id'] for v in variants})
        for v in variants:
            name=v['id']
            self.assertEqual(v['source'],'TENSORA')
            status,payload,_=self.request('/api/body-motion/'+name,h)
            self.assertEqual(status,200,name)
            self.assertEqual(hashlib.sha256(payload).hexdigest(),data['hashes'][name])
            magic,n,fps,joints=struct.unpack_from('<4sIfI',payload)
            self.assertEqual((magic,joints),(b'TSM1',64))
            self.assertEqual(len(payload),16+4*n*259)
            self.assertAlmostEqual((n-1)/fps,v['duration'],places=3)
