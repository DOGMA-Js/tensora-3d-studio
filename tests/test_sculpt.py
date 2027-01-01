"""Loopback sculpt API tests. Only the heavy GNM geometry operations are stubbed."""
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from tests.test_pipeline_integrity import glb
import pipeline
import review
import studio
from engine import mesh_edit


class SculptTests(unittest.TestCase):
    key = 'a' * 32
    changes = {'headWidth': 2.5, 'jawWidth': -1}

    @classmethod
    def setUpClass(cls):
        cls.app = cls.enterClassContext(studio.LocalApp(0))
        thread = threading.Thread(target=cls.app.serve_forever, args=(.01,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.app.shutdown)

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder = root / 'jobs' / self.key
        self.folder.mkdir(parents=True)
        self.model = self.folder / 'model.glb'
        self.model.write_bytes(glb())
        (self.folder / 'front.png').write_bytes(b'input')
        source = dict(id=self.key, mode='face', status='done', stats=dict(vertices=3,triangles=1), portrait=True)
        self.enterContext(patch.multiple(pipeline, ROOT=root, JOBS=root / 'jobs',
                                          SAMPLES=root / 'samples', records={self.key: source}, active=None))
        self.preview = self.enterContext(patch.object(mesh_edit, 'manual_preview', return_value=b'SCP1'))
        self.write = self.enterContext(patch.object(mesh_edit, 'write_copy', side_effect=self.write_copy))

    @staticmethod
    def write_copy(src, dest, mode, changes, *, manual):
        (dest / 'model.glb').write_bytes(glb(xyz=(0,0,0,1,0,0,0,1,.125)))
        (dest / 'model.obj').write_bytes(b'v 0 0 0\nv 1 0 0\nv 0 1 0.125\nf 1 2 3\n')
        return dict(scale=1, moved=10)

    def post(self, action, status, changes=None, headers=None):
        auth = {'Origin': self.app.origin, 'Cookie': f'{self.app.name}={self.app.cookie}',
                'X-Studio-Key': self.app.key, 'Content-Type': 'application/json'}
        auth.update(headers or {})
        data = json.dumps(self.changes if changes is None else changes).encode()
        conn = HTTPConnection('127.0.0.1', self.app.server_port, timeout=5)
        try:
            conn.request('POST', f'/api/sculpt/{self.key}/{action}', data, auth)
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(response.status, status, body)
            return body, response.getheader('X-Studio-Source')
        finally:
            conn.close()

    def test_revision_fit_follows_photo_and_camera_distance(self):
        source = pipeline.records[self.key]
        lab = {'cameraDistance': True, 'neckTilt': True}
        source.update(distance=155.1, fitFov=53.13, portraitLab=lab, textureMode='project', textureDistance=220.2, textureFov=8.5)
        options = {'distance': 155.1, 'fitFov': 53.13, 'portraitLab': lab,
                   'textureMode': 'project', 'textureDistance': 220.2, 'textureFov': 8.5}
        (self.folder / 'portrait.json').write_text(json.dumps(options), encoding='utf8')
        fit = self.folder / 'fit'
        fit.mkdir()
        for name in ('fit.json', 'source.png', 'geometry.npz'):
            (fit / name).write_bytes(b'fixture')
        current = {'version': pipeline.PORTRAIT_CACHE_VERSION, 'cameraDistance': True, 'fitFov': 53.13}
        for manifest, reusable in [
            ([], False),
            ({**current, 'distance': 155.1, 'cameraDistance': False}, False),
            ({**current, 'distance': 200}, False),
            ({**current, 'distance': 155.1, 'fitFov': 53}, False),
            ({'version': pipeline.PORTRAIT_CACHE_VERSION, 'cameraDistance': True, 'distance': 155.1}, False),
            ({**current, 'distance': 155.1}, True),
        ]:
            (fit / 'manifest.json').write_text(json.dumps(manifest), encoding='utf8')
            _, digest = self.post('preview', 200)
            saved, _ = self.post('save', 201, headers={'X-Studio-Source': digest})
            copy = json.loads(saved)
            self.assertEqual(copy['distance'], 155.1)
            self.assertEqual(copy['textureDistance'], 220.2)
            self.assertEqual(copy['fitFov'], 53.13)
            self.assertEqual(copy['portraitLab'], lab)
            folder = pipeline.JOBS / copy['id']
            self.assertEqual(json.loads((folder / 'portrait.json').read_bytes()), options)
            self.assertEqual((folder / 'fit' / 'manifest.json').exists(), reusable)
            pipeline.records.pop(copy['id'])
            pipeline.restore()
            self.assertEqual(pipeline.records[copy['id']]['portraitLab'], lab)
            self.assertEqual(pipeline.records[copy['id']]['distance'], 155.1)
            self.assertEqual(pipeline.records[copy['id']]['textureDistance'], 220.2)
            self.assertEqual(pipeline.records[copy['id']]['fitFov'], 53.13)
            for changed in (dict(distance=200), dict(fitFov=53), dict(portraitLab={})):
                with self.assertRaises(pipeline.InputError):
                    pipeline._generation_source(folder, dict(copy, **changed))
            (folder / 'portrait.json').write_text('{}', encoding='utf8')
            with self.assertRaises(pipeline.InputError):
                pipeline._generation_source(folder, copy)

    def test_preview_and_copy_preserve_source(self):
        data, digest = self.post('preview', 200)
        self.assertEqual(data, b'SCP1')
        self.assertEqual(digest, hashlib.sha256(glb()).hexdigest())
        self.assertEqual(list(pipeline.JOBS.iterdir()), [self.folder])
        saved, _ = self.post('save', 201, headers={'X-Studio-Source': digest})
        record = json.loads(saved)
        self.assertTrue(self.write.call_args.kwargs['manual'])
        self.assertNotEqual(record['id'], self.key)
        self.assertEqual(record['editOf'], self.key)
        self.assertEqual(record['editInfo']['changes'], self.changes)
        self.assertTrue(record['editInfo']['manual'])
        dest = pipeline.JOBS / record['id']
        self.assertEqual(json.loads((dest / 'state.json').read_bytes()), record)
        self.assertEqual(self.model.read_bytes(), glb())
        self.assertEqual((dest / 'base.glb').read_bytes(), glb())
        self.assertEqual((dest / 'model.glb').read_bytes(), glb(xyz=(0,0,0,1,0,0,0,1,.125)))
        self.assertEqual((dest / 'front.png').read_bytes(), b'input')
        self.assertEqual(pipeline._recover(dest,record)['id'],record['id'])

    def test_reject_wrong_session_origin_and_bridge(self):
        for header, value in [('Cookie', ''), ('X-Studio-Key', 'invalid'),
                              ('Origin', 'https://example.invalid'), ('X-GNM-Client', 'a' * 64)]:
            with self.subTest(header=header):
                self.post('preview', 403, headers={header: value})
                self.post('save', 403, headers={header: value})
        self.preview.assert_not_called()
        self.write.assert_not_called()

    def test_region_catalog_requires_the_studio_tab_and_a_completed_source(self):
        route=f'/api/sculpt/{self.key}/catalog'
        auth={'Origin':self.app.origin, 'Cookie':f'{self.app.name}={self.app.cookie}',
              'X-Studio-Key':self.app.key}
        def get(headers,expected):
            conn=HTTPConnection('127.0.0.1',self.app.server_port,timeout=5)
            try:
                conn.request('GET',route,headers=headers)
                response=conn.getresponse()
                self.assertEqual(response.status,expected)
                return json.loads(response.read())
            finally:
                conn.close()
        result={'groups':[], 'anchors':[]}
        with patch('engine.sculpt_detail.catalog',return_value=result) as catalog:
            for header,value in [('Cookie',''), ('X-Studio-Key','bad'), ('Origin','http://127.0.0.1:1'),
                                 ('X-GNM-Client','bridge')]:
                get({**auth,header:value},403)
            with patch.dict(pipeline.records[self.key],status='running'):
                get(auth,404)
            catalog.assert_not_called()
            self.assertEqual(get(auth,200),result)
            catalog.assert_called_once_with(self.model,'face')

    def test_reject_invalid_or_incompatible_controls(self):
        for changes in [{}, {'headWidth': 0}, {'headWidth': 8.1}, {'jawWidth': True},
                        {'chinLength': float('nan')}, {'hipWidth': 1}, {'brightness': 1}, {'path': 'x'}]:
            with self.subTest(changes=changes):
                self.post('preview', 422, changes)
        self.preview.assert_not_called()
        pipeline.records[self.key]['status'] = 'failed'
        self.post('preview', 404)

    def test_reject_missing_or_stale_source(self):
        self.post('save', 409)
        _, digest = self.post('preview', 200)
        self.model.write_bytes(b'replaced')
        self.post('save', 409, headers={'X-Studio-Source': digest})
        self.write.assert_not_called()

    def test_recheck_source_before_publishing(self):
        _, digest = self.post('preview', 200)

        def replace_during_edit(*args, **kwargs):
            self.model.write_bytes(b'replaced')
            return self.write_copy(*args, **kwargs)

        self.write.side_effect = replace_during_edit
        self.post('save', 409, headers={'X-Studio-Source': digest})
        self.assertEqual(list(pipeline.JOBS.iterdir()), [self.folder])
        self.assertEqual(list(pipeline.records), [self.key])

    def test_block_overlapping_work(self):
        with self.app.sculpt_lock:
            self.post('preview', 409)
            self.assertTrue(self.app._busy_work())
        with patch.object(pipeline, 'active', self.key):
            self.post('preview', 409)
        self.preview.assert_not_called()
        self.post('preview', 200)

    def test_manual_controls_do_not_extend_ai_edit_grants(self):
        client = review.Review(clock=lambda: 0)
        client.grant = dict(who='test', until=10, edit=True, refresh=False, working=False,
                            reviewId='test-id', read={'clay'}, record=pipeline.records[self.key],
                            model=review.digest(self.model), revision=0, sources=False,
                            images={'clay': b'test'})
        with self.assertRaises(pipeline.InputError):
            client.edit('test', dict(reviewId='test-id', changes={'headWidth': 2}))
        self.write.assert_not_called()
        result = client.edit('test', dict(reviewId='test-id', changes={'jawWidth': 2}))
        self.assertTrue(result['saved'])
        self.assertFalse(self.write.call_args.kwargs['manual'])
        self.assertNotIn('manual', client.grant['record']['editInfo'])
        self.assertTrue(client.grant['refresh'])
        self.assertEqual(self.model.read_bytes(), glb())
