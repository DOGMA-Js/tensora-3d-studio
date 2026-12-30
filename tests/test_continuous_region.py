"""Exercise the real local route, atlas blend, commit and recovery with a tiny UV fixture."""
from email.message import Message
import base64
import io
import json
from pathlib import Path
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
import numpy as np

import pipeline as pipe
import studio
from engine import region, rig


def fixture(root, key):
    folder = root/'jobs'/key
    folder.mkdir(parents=True)
    # Disjoint skin faces and the three remaining face-material sections.
    n = 16
    tri = np.arange(3*(n+3)).reshape(-1, 3)
    xyz = np.zeros((tri.size, 3), '<f4')
    uv = np.zeros((tri.size, 2), '<f4')
    for i, ids in enumerate(tri):
        uv[ids] = (np.array([[3, 3], [59, 3], [3, 59]]) + [64*(i%4), 64*(i//4)])/256
        xyz[ids, :2] = (uv[ids]-.5)*.2
    names = ['skin', 'skin_exterior', 'eye_interiors', 'eye_exteriors', 'eyes', 'ears']
    groups = np.zeros((len(names), tri.size))
    groups[:2, :3*n] = 1
    groups[2, tri[n]] = groups[3, tri[n+1]] = groups[4, tri[n]] = 1
    groups[5, tri[:n]] = 1
    ref = root/'test-head.npz'
    np.savez(ref, triangles=tri, template_vertex_positions=xyz, vertex_group_names=names,
             vertex_groups=groups)
    pack = rig.Pack.__new__(rig.Pack)
    pack.data = bytearray()
    parts = []
    pack.doc = dict(asset={'version':'2.0'}, buffers=[{}], bufferViews=[], accessors=[],
                    materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0))),
                               dict(pbrMetallicRoughness={})],
                    textures=[dict(source=0)], meshes=[dict(primitives=parts)])
    attr = dict(POSITION=pack.attr(xyz,'VEC3'), TEXCOORD_0=pack.attr(uv,'VEC2'))
    for i, f in enumerate([tri[:n], *tri[n:]]):
        ix = pack.attr(f.ravel().astype('<u4'),'SCALAR',5125,vertex=False)
        parts.append(dict(attributes=attr,indices=ix,material=int(i>0)))
    image = np.random.default_rng(31).integers(40,215,(256,256,3),'uint8')
    png = region.encode(image)
    pack.doc['images'] = [dict(bufferView=pack.block(np.frombuffer(png,'uint8')),mimeType='image/png')]
    pack.save(folder/'model.glb')
    (folder/'model.obj').write_text(''.join('v %f %f %f\n'%tuple(v) for v in xyz) +
                                    ''.join('f %d %d %d\n'%tuple(f+1) for f in tri),encoding='utf8')
    (folder/'front.png').write_bytes(png)
    stats = dict(vertices=len(xyz),triangles=len(tri),textured=True)
    rec = dict(id=key,mode='face',status='done',created=1,stats=stats)
    pipe._atomic_json(folder/'stats.json',stats)
    pipe._complete(folder,rec)
    pipe._atomic_json(folder/'state.json',rec)
    return ref


def decode(body):
    n, m = struct.unpack_from('<II',body)
    return json.loads(body[8:8+n]),body[8+n:8+n+m],body[8+n+m:]


def operation(i):
    return dict(mode='smooth',faces=[i%16],strength=35+i%50,feather=5,protect=False)


class ContinuousRegion(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.key = 'a'*32
        self.editor = 'd'*32
        self.server = SimpleNamespace(features=studio.feature_registry.Registry(studio.BASE, local=False), origin='http://127.0.0.1:7781',host='127.0.0.1:7781',
                                      name='local',cookie='cookie',key='key',sculpt_lock=threading.Lock())
        self.enterContext(patch.multiple(pipe,ROOT=self.root,JOBS=self.root/'jobs',records={},active=None))
        self.enterContext(patch.object(region,'HEAD',fixture(self.root,self.key)))
        pipe.restore()
        self.source = pipe.JOBS/self.key/'model.glb'
        self.stamp = region.source_stamp(self.source,'face')
        self.ids = []
        self.addCleanup(self.release)

    def release(self):
        self.call(dict(continuousRegionPaint=True,editor=self.editor,release=True))

    def call(self,data,action='preview',headers=None):
        req = object.__new__(studio.Handler)
        req.server = self.server
        req.path = f'/api/region/{self.key}/{action}'
        raw = json.dumps(data).encode()
        req.rfile = io.BytesIO(raw)
        req.headers = Message()
        h = {'Host':self.server.host,'Origin':self.server.origin,'Cookie':'local=cookie',
             'X-Studio-Key':'key','Content-Type':'application/json','X-Studio-Source':self.stamp,
             'Content-Length':str(len(raw))}
        for k,v in {**h,**(headers or {})}.items():
            if v is not None:req.headers[k] = v
        req.error = lambda code,*args:(code,args)
        req.reply = lambda code,data,*args:(code,data)
        return req.handle_route(True)

    def request(self,**extra):
        return dict(continuousRegionPaint=True,editor=self.editor,keep=self.ids,**extra)

    def apply(self,i):
        data = self.request(base=self.ids[-1] if self.ids else None,steps=[operation(i)])
        status, body = self.call(data)
        self.assertEqual(status,200,body if status!=200 else '')
        meta,image,mark = decode(body)
        self.ids = [k for k in self.ids if k in meta['retained']] + [meta['checkpoint']]
        return meta,image,mark

    def test_off_on_off_and_reopen(self):
        self.assertEqual(self.call({},'catalog')[0],200)
        before = {p.name:p.read_bytes() for p in self.source.parent.iterdir()}
        ops = [operation(i) for i in range(14)]
        self.assertEqual(self.call(dict(steps=ops[:10]))[0],200)
        self.assertEqual(self.call(dict(steps=ops[:11]))[0],422)
        expected = region.Surface(self.source,'face')
        answers = []
        for i,op in enumerate(ops):
            expected.apply(op,{})
            result = self.apply(i)
            self.assertEqual(result[0]['applied'],i+1)
            self.assertEqual(result[1],region.encode(expected.image))
            answers.append(result)
        for i in [12,11,10,9,10,11,12,13]:
            code,raw = self.call(self.request(base=self.ids[i],steps=[]))
            self.assertEqual(code,200)
            meta,rgb,mark = decode(raw)
            self.assertEqual((meta['applied'],rgb,mark),(i+1,*answers[i][1:]))
        self.assertEqual(len(pipe.records),1)
        save = self.request(base=self.ids[-1],steps=[],preview=meta['preview'])
        self.assertEqual(self.call({**save,'preview':'bad'},'save')[0],409)
        code,copy = self.call(save,'save')
        self.assertEqual(code,201)
        self.assertEqual(copy['editInfo']['regionSteps'],len(ops))
        self.assertEqual(self.call(save,'save')[0],409)
        self.assertEqual({p.name:p.read_bytes() for p in self.source.parent.iterdir()},before)
        pipe.records.clear()
        pipe.restore()
        self.assertEqual(len(pipe.records),2)
        self.key = copy['id']
        saved = pipe.file_for(self.key,'model.glb')
        self.assertEqual(region.image_bytes(rig.Pack(saved)),answers[-1][1])
        mask = cv2.imdecode(np.frombuffer((saved.parent/'region-mask.png').read_bytes(),'uint8'),0)
        old = cv2.imdecode(np.frombuffer(before['front.png'],'uint8'),1)
        np.testing.assert_array_equal(mask>0,np.any(expected.image!=old,axis=2))
        self.stamp = region.source_stamp(saved,'face')
        self.assertEqual(self.call({},'catalog')[0],200)
        self.assertEqual(self.call(dict(steps=ops[:11]))[0],422)
        self.ids = []
        info,rgb,_ = self.apply(14)
        expected.apply(operation(14),{})
        self.assertEqual(rgb,region.encode(expected.image))
        status,child = self.call(self.request(base=self.ids[-1],steps=[],preview=info['preview']),'save')
        self.assertEqual(status,201)
        self.assertEqual(child['editOf'],self.key)
        carried = cv2.imdecode(np.frombuffer((pipe.JOBS/child['id']/'region-mask.png').read_bytes(),'uint8'),0)
        np.testing.assert_array_equal(carried>0,np.any(expected.image!=old,axis=2))
        self.assertEqual(region.image_bytes(rig.Pack(saved)),answers[-1][1])

    def test_draft_replacement_missing_samples_and_snapshot_pressure(self):
        def encoded(image):
            return base64.b64encode(region.encode(image)).decode('ascii')
        surface = region.Surface(self.source,'face')
        pairs = [[*map(float,v),float(v[0]/.2+.5),float(.5-v[1]/.2)]
                 for v in surface.v[:3]/1000]
        photo = dict(operation(0),mode='photo',source='custom',direction=[0,0,1],pairs=pairs,
                     custom=encoded(np.full((256,256,3),175,'uint8')),
                     mask=encoded(np.tile(np.arange(256)<23,(256,1)).astype('uint8')*255))
        draft = self.request(base=None,steps=[photo])
        status,data = self.call(draft)
        self.assertEqual(status,200)
        first,png,mask = decode(data)
        self.assertGreater(first['missing'],0)
        self.assertGreater(first['changed'],0)
        self.assertEqual(self.call(draft)[0],200)
        self.assertEqual(len(self.server.region_frames),1)
        self.assertEqual(self.call(self.request(base=first['checkpoint'],steps=[]))[0],409)
        self.ids = list(self.server.region_frames)
        # A mask on another face must not erase earlier missing samples.
        result = self.apply(1)
        expected = region.paint(surface,[photo,operation(1)],{})
        self.assertEqual(result[1:],expected[:2])
        self.assertEqual(result[0]['missing'],first['missing'])
        with patch.object(region,'HISTORY_BYTES',1):
            self.assertEqual(self.call(self.request(base=self.ids[-1],steps=[operation(2)]))[0],422)
        self.assertEqual(self.call(self.request(base=self.ids[-1],steps=[]))[0],200)
        self.assertEqual(len(pipe.records),1)
        with patch.object(region,'HISTORY_BYTES',2*max(f.size for f in self.server.region_frames.values())+2048):
            self.apply(2)
            self.assertLessEqual(len(self.ids),2)
            self.assertLessEqual(sum(f.size for f in self.server.region_frames.values()),region.HISTORY_BYTES)

    def test_scoped_and_bounded(self):
        meta,_,_ = self.apply(0)
        first = meta['checkpoint']
        body = self.request(base=first,steps=[])
        for headers,status in [({'Origin':'https://invalid.example'},403),({'X-Studio-Key':None},403),
                               ({'Cookie':None},403),({'X-GNM-Client':'1'},403),({'X-Studio-Source':'stale'},409),
                               ({'Content-Length':str(region.LIMIT+1)},413)]:
            self.assertEqual(self.call(body,headers=headers)[0],status)
        self.assertEqual(self.call({**body,'editor':'e'*32})[0],409)
        self.assertEqual(self.call({**body,'steps':[operation(1)]*2})[0],422)
        self.assertEqual(self.call({**body,'steps':[dict(operation(1),faces=[0]*(region.MAX_FACES+1))]})[0],422)
        self.assertEqual(self.call({**body,'steps':[dict(operation(1),mode='photo',source='../x')]})[0],422)
        self.assertEqual(self.call(body)[0],200)
        for i in range(1,40):
            meta,_,_ = self.apply(i)
        self.assertEqual(meta['applied'],40)
        self.assertLessEqual(len(self.ids),32)
        self.assertEqual(self.call(body)[0],409)
        self.release()
        self.assertEqual(self.call(self.request(base=self.ids[-1],steps=[]))[0],409)
        self.assertEqual([p.name for p in pipe.JOBS.iterdir()],[self.key])

    def test_stale_source_expiry_and_failed_publish_preserve_current_work(self):
        meta,_,_ = self.apply(0)
        snapshot = self.request(base=self.ids[-1],steps=[],preview=meta['preview'])
        source = self.source.parent/'front.png'
        old = source.read_bytes()
        source.write_bytes(old+b'changed')
        self.assertEqual(self.call(snapshot,'save')[0],409)
        source.write_bytes(old)
        with patch.object(pipe,'_complete',side_effect=OSError('simulated write error')):
            self.assertEqual(self.call(snapshot,'save')[0],422)
        self.assertEqual(self.call(snapshot)[0],200)
        self.assertEqual(list(pipe.records),[self.key])
        frame = self.server.region_frames[self.ids[-1]]
        frame.used -= region.HISTORY_IDLE+1
        self.assertEqual(self.call(snapshot,'save')[0],409)
        self.assertTrue(frame.file.closed)
        self.assertEqual([p.name for p in pipe.JOBS.iterdir()],[self.key])

