"""Shape Atlas invariants and loopback revision tests. No user photos required."""
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

import numpy as np

import pipeline
import studio
from engine import atlas_v5 as atlas, atlas_v5_service as service, atlas_v5_export as export
from engine.runtime import BODY
from engine import atlas_v5_brush as brush
from tests.test_pipeline_integrity import glb


class AtlasInput(unittest.TestCase):
    def test_worker_is_not_idle_while_publishing_final_state(self):
        key = 'a' * 32
        state = {'id': key, 'created': 0, 'cancelled': True}
        with patch.multiple(pipeline, records={key: state}, active=key, process=None):
            states = []
            with patch.object(pipeline, 'persist', side_effect=lambda r: states.append(pipeline.active)):
                pipeline.run(key)
            self.assertEqual(states, [key])
            self.assertIsNone(pipeline.active)

    def test_prefit_requires_combined_auto_and_version(self):
        for mode, auto, flag, build in [
            ('portrait', True, True, '0123abcd'), ('body', True, True, '0123abcd'),
            ('combined', False, True, '0123abcd'), ('combined', True, 1, '0123abcd'),
            ('combined', True, True, None), ('combined', True, True, 'wrong'),
            ('combined', True, False, '0123abcd')]:
            with self.subTest(mode=mode, auto=auto, build=build), self.assertRaisesRegex(pipeline.InputError, 'Shape Atlas'):
                pipeline.create(mode, b'', b'', auto=auto, atlas_prefit=flag, atlas_build=build)

    def test_parameters(self):
        self.assertEqual(len(atlas.SHAPES), 11)
        for profile in atlas.PROFILES:
            for size in (.55, 2):
                opts, rev = service._settings(json.dumps(dict(profile=profile, size=size)).encode(),
                                              'preview', atlas)
                self.assertEqual(opts['size'], size)
                self.assertIsNone(rev)
        for data in (b'[]', b'{"size":null}', b'{"size":1,"size":2}', b'{"size":2.01}',
                     b'{"strength":true}', b'{"lift":NaN}', b'{"spacing":1.1}',
                     b'{"upper":-2}', b'{"profile":"unknown"}', b'{"path":"test"}'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                service._settings(data, 'preview', atlas)

    def test_signed_and_bounded_brush(self):
        stroke = [600, 12500, 1300, -32, 0, 120, 65, 1]
        settings, _ = service._settings(json.dumps(dict(strokes=[stroke])).encode(), 'preview', atlas)
        self.assertEqual(settings['strokes'], [stroke])
        for invalid in (None, True, [stroke] * 33, [stroke[:-1]], [[0] * 8], [stroke[:-1]+[True]],
                        [stroke[:3] + [256] + stroke[4:]], [stroke[:-2] + [200, 0]]):
            with self.assertRaises(ValueError):
                brush.validate(invalid)

    def test_body_slider_bounds_and_scope(self):
        values = {'neckWidth': 3, 'footLength': -2}
        settings, _ = service._settings(json.dumps({'bodyValues': values}).encode(), 'preview', atlas)
        self.assertEqual(settings['bodyValues'], values)
        for invalid in (None, [], {'noseProjection': 1}, {'footLength': 20},
                        {'neckWidth': True}, {'neckWidth': 0}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                service._settings(json.dumps({'bodyValues': invalid}).encode(), 'preview', atlas)

    def test_body_collision_rejects_new_hits(self):
        from engine.bust_topology import guard_intersections
        model = np.array([[0,0,0],[1,0,0],[0,1,0],[.2,.2,-1],[.2,.2,1],[.2,.7,1]])
        triangles = np.arange(6).reshape(2,3)
        mesh = dict(tri=triangles, patch=triangles[1:])
        separate = model.copy()
        separate[3:,0] += 2
        guard_intersections(model, mesh, reference=model)
        with self.assertRaisesRegex(ValueError, 'patch collision'):
            guard_intersections(model, mesh, reference=separate)
        with self.assertRaisesRegex(ValueError, 'patch collision'):
            guard_intersections(model, mesh)

    def test_asset(self):
        data = atlas._asset()
        ids = data['ids']
        self.assertEqual(len(np.unique(ids)), 1483)
        self.assertTrue(np.isin(ids, data['torso']).all())
        for key, n in [('profiles', 11), ('grow', 11), ('shrink', 11), ('sliders', 6)]:
            self.assertEqual(data[key].shape, (n, len(ids), 3))
            self.assertTrue(np.isfinite(data[key]).all())


@unittest.skipUnless(BODY.is_file(), 'Local GNM 4.0 data required')
class NativeAtlas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(BODY, allow_pickle=False) as body:
            cls.v = body['template_vertex_positions'].astype('<f4')
            cls.f = body['triangles']
        cls.b = atlas.prepare(cls.v, cls.f, {})
        cls.mask = np.zeros(len(cls.v), bool)
        cls.mask[cls.b['ids'][cls.b['mask'] > 0]] = True

    def test_generation_keeps_input_when_fit_fails_or_is_empty(self):
        source = self.v.copy()
        same, report = atlas.prefit(source, self.f, {})
        self.assertIs(same, source)
        self.assertEqual(report['moved'], 0)
        with patch.object(atlas, 'prepare', return_value=self.b), \
             patch.object(atlas, 'apply', return_value=(source + .01, {'moved': 1})), \
             patch.object(atlas, 'verify_output', side_effect=ValueError('crossing')):
            same, report = atlas.prefit(source, self.f, {})
            self.assertIs(same, source)
            self.assertEqual(report['status'], 'safety-limit')
        np.testing.assert_array_equal(source, self.v)

    def test_body_sliders_move_each_region_without_compounding(self):
        from engine.sculpt_detail import REGIONS
        regions = [row[-1] for row in REGIONS if row[3]=='body']
        self.assertEqual(len(regions),12)
        base = self.v.copy()
        settings = {'profile': 'Original'}
        accepted = atlas.normalize(settings)
        neutral, report = atlas.apply(base,self.f,self.b,settings,edit_original=True)
        for controls in regions:
            channel, _, _, limit, *_ = controls[0]
            with self.subTest(channel=channel):
                def edit():
                    return brush.sculpt(atlas,base,neutral,self.b,accepted,report,[],
                                        body_values={channel:round(limit * .25,1)})
                edited, result = edit()
                self.assertGreater(result['bodyMoved'],0)
                np.testing.assert_array_equal(edited,edit()[0])
                atlas.verify_output(edited,self.f,self.b,reference=base)
        np.testing.assert_array_equal(base,self.v)

    def test_no_photos_reset_and_no_compounding(self):
        original = self.v.copy()
        for opts in ({}, dict(profile='Original', size=2), dict(profile='Bell', strength=0, size=2)):
            new, report = atlas.apply(self.v, self.f, self.b, opts)
            self.assertEqual(report['status'], 'no-views')
            np.testing.assert_array_equal(new, original)
        opts = dict(profile='Custom', size=2, spacing=-.42, upper=.48, lift=.08)
        edited, _ = atlas.apply(self.v, self.f, self.b, opts)
        atlas.verify_output(edited, self.f, self.b)
        np.testing.assert_array_equal(edited, atlas.apply(self.v, self.f, self.b, opts)[0])
        np.testing.assert_array_equal(self.v, original)
        with self.assertRaises(ValueError):
            atlas.apply(edited, self.f, self.b, opts)
        with self.assertRaises(ValueError):
            atlas.prepare(self.v, self.f[::-1])

    def test_original_brush_palette_and_protected_region(self):
        from engine import mesh_edit
        original = self.v.copy()
        settings = atlas.normalize(dict(profile='Original'))
        rest, report = atlas.apply(self.v, self.f, self.b, settings, edit_original=True)
        np.testing.assert_array_equal(rest, original)
        self.assertEqual(report['status'], 'original')
        ids = self.b['ids']
        i = ids[np.argmax(self.b['coreMask'] * (self.v[ids, 0] > .04) * self.v[ids, 2])]
        hit = np.rint(self.v[i] * 10000).astype(int).tolist()
        v = self.v.astype(float)
        normals = mesh_edit.vertex_normals(v, self.f, mesh_edit.normals(v, self.f))
        normal = np.rint(normals[i] * 1000).astype(int).tolist()
        for tool, name in enumerate(brush.TOOLS, 1):
            with self.subTest(name=name):
                line = hit + normal + [65, 0, tool, 45]
                changed, info = brush.sculpt(atlas, self.v, rest, self.b, settings, report, [line])
                self.assertGreater(info['moved'], 0)
                np.testing.assert_array_equal(changed[~self.mask], original[~self.mask])
                np.testing.assert_array_equal(changed[original[:,0] <= 0], original[original[:,0] <= 0])
                mirrored = hit + normal + [65, 1, tool, 45]
                both, _ = brush.sculpt(atlas, self.v, rest, self.b, settings, report, [mirrored])
                self.assertTrue(np.any(both[original[:,0]<0]!=original[original[:,0]<0]))
                inverse = hit + normal + [65, 0, tool, -45]
                reverse, _ = brush.sculpt(atlas, self.v, rest, self.b, settings, report, [inverse])
                self.assertLess(np.sum((reverse-original)*(changed-original)), 0)
        raised, _ = atlas.apply(self.v, self.f, self.b, dict(profile='Original', lift=.32), edit_original=True)
        self.assertTrue(np.any(raised!=original))
        np.testing.assert_array_equal(self.v, original)

    def test_brush_rejects_untrusted_paths(self):
        hit = [640, 12500, 1360, 0, 0, 1000]
        line = hit + [65, 1, 2, 45]
        self.assertEqual(brush.validate([line + hit]), [line + hit])
        for bad in [line + [0], line[:3] + [0, 0, 0] + line[6:], line + hit*12,
                    line[:-1]+[101], line[:-2]+[7, 20], line[:-1]+[True]]:
            with self.assertRaises(ValueError):
                brush.validate([bad])

    def test_adjacent_fields_and_grab(self):
        b = self.b
        core = b['coreMask'] > 0
        ids = b['ids']
        self.assertGreater(np.count_nonzero(self.mask), core.sum())
        for field in ('clavicle', 'flank', 'rib'):
            narrow, report = atlas.apply(self.v, self.f, b, {field: 1, 'spread': 0})
            self.assertEqual(report['peripheralMoved'], 0)
            broad, report = atlas.apply(self.v, self.f, b, {field: 1, 'spread': 1})
            self.assertGreater(report['peripheralMoved'], 0)
            np.testing.assert_array_equal(broad[~self.mask], self.v[~self.mask])
            self.assertGreater(np.max(abs(narrow - broad)), .0001)
        index = np.argmax(b['mask'] * ~core)
        hit = np.rint(self.v[ids[index]] * 10000).astype(int).tolist()
        lines = [hit + [28, 8, 45, 50, 1]]
        settings = atlas.normalize(dict(spread=1, profile='AtlasFit'))
        static, info = atlas.apply(self.v, self.f, b, settings)
        v, rep = brush.sculpt(atlas, self.v, static, b, settings, info, lines)
        self.assertGreater(rep['peripheralMoved'], 0)
        self.assertGreater(np.linalg.norm(v[ids[index]]-static[ids[index]]), .0001)
        np.testing.assert_array_equal(v[~self.mask], self.v[~self.mask])
        np.testing.assert_array_equal(v, brush.sculpt(atlas, self.v, static, b, settings, info, lines)[0])
        np.testing.assert_array_equal(static, self.v)
        atlas.verify_output(v, self.f, b)

    def test_one_side_never_compensates_across_the_midline(self):
        b = self.b
        ids = b['ids']
        settings = atlas.normalize(dict(spread=1))
        static, meta = atlas.apply(self.v, self.f, b, settings)
        for field in (b['coreMask'], b['mask'] * (b['coreMask'] == 0)):
            i = ids[np.argmax(field * (self.v[ids, 0] > .02))]
            hit = np.rint(self.v[i] * 1.e4).astype(int).tolist()
            v, _ = brush.sculpt(atlas, self.v, static, b, settings, meta,
                                [hit + [0, 0, 150, 100, 0]])
            self.assertTrue(np.any(v != static))
            opposite = self.v[:, 0] <= 0
            np.testing.assert_array_equal(v[opposite], static[opposite])

    def test_motion_indices(self):
        src = np.r_[np.arange(len(self.v)), self.b['ids'][self.b['coreMask'] > .8][:8]]
        data = export.motion_map(self.v, self.f, src, self.b)
        native = src[data['motionIds']]
        np.testing.assert_array_equal(native, data['motionNative'])
        self.assertTrue(np.isin(data['motionTriangles'], native).all())
        weight = np.zeros(len(self.v))
        weight[self.b['ids']] = self.b['coreMask']
        np.testing.assert_allclose(weight[native], data['motion'], atol=1.e-6)

    def test_all_profiles(self):
        for profile in atlas.PROFILES[1:]:
            for size in (.55, 1, 1.5, 2):
                with self.subTest(profile=profile, size=size):
                    out, report = atlas.apply(self.v, self.f, self.b, dict(profile=profile, size=size))
                    self.assertTrue(np.isfinite(out).all())
                    self.assertAlmostEqual(report['volumeRatio'], size, places=4)
                    np.testing.assert_array_equal(out[~self.mask], self.v[~self.mask])


class AtlasServer(unittest.TestCase):
    key = 'a' * 32

    @classmethod
    def setUpClass(cls):
        cls.app = cls.enterClassContext(studio.LocalApp(0))
        thread = threading.Thread(target=cls.app.serve_forever, args=(.01,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.app.shutdown)

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.folder = root / 'jobs' / self.key
        self.folder.mkdir(parents=True)
        (self.folder / 'model.glb').write_bytes(glb())
        (self.folder / 'front.png').write_bytes(b'input')
        record = dict(id=self.key, mode='body', status='done', created=1,
                      stats=dict(vertices=3, triangles=1))
        self.enterContext(patch.multiple(pipeline, ROOT=root, JOBS=root / 'jobs',
                                         SAMPLES=root / 'samples', records={self.key: record}, active=None))
        # A minimal mapped vertex lets the real preview-only region encoder run.
        basis = dict(ids=np.array([0]), wall=np.ones((2, 3, 1, 3)))
        fit = (np.zeros((1, 3)), None, np.array([0]), 7, basis, {}, np.zeros((1, 3)))
        self.enterContext(patch.object(service, '_fit', return_value=fit))
        self.enterContext(patch.object(atlas, 'apply', return_value=(np.ones((1, 3)), {'moved': 1})))
        self.enterContext(patch.object(export, 'preview', side_effect=lambda *args: {'ids': [1]}))
        self.guard = self.enterContext(patch.object(atlas, 'verify_output'))
        self.write = self.enterContext(patch.object(export, 'save', side_effect=self.copy))

    @staticmethod
    def copy(source, dest, points, ext):
        if ext == 'obj':
            dest.write_bytes(b'v 0 0 0\nv 1 0 0\nv 0 1 0.125\nf 1 2 3\n')
        else:
            dest.write_bytes(glb(xyz=(0,0,0,1,0,0,0,1,.125)))

    def post(self, action, status, data=None, headers=None, key=None):
        auth = {'Origin': self.app.origin, 'Cookie': f'{self.app.name}={self.app.cookie}',
                'X-Studio-Key': self.app.key, 'Content-Type': 'application/json', 'X-Studio-Atlas-V5': '1'}
        auth.update(headers or {})
        conn = HTTPConnection(self.app.host, timeout=8)
        try:
            conn.request('POST', f'/api/atlas-v5/{key or self.key}/{action}', json.dumps(data or {}), auth)
            res = conn.getresponse()
            body = res.read()
            self.assertEqual(res.status, status, body)
            return json.loads(body)
        finally:
            conn.close()

    def test_session_and_revision(self):
        for name in ('Cookie', 'Origin', 'X-Studio-Key', 'X-Studio-Atlas-V5', 'X-GNM-Client'):
            self.post('preview', 403, headers={name: 'invalid'})
        self.post('preview', 415, headers={'Content-Type': 'text/plain'})
        self.post('save', 422)
        first = self.post('preview', 200)
        self.assertEqual(first['regionMap']['ids'], [0])
        rev = first['revision']
        self.assertNotIn('regionMap', self.post('preview', 200, {'revision': rev}))
        (self.folder / 'front.png').write_bytes(b'new photo')
        for action in ('preview', 'save', 'glb', 'obj', 'rig'):
            self.post(action, 409, {'revision': rev})
        self.write.assert_not_called()

    def test_copy_and_guard(self):
        rev = self.post('preview', 200)['revision']
        data = dict(profile='Custom', size=2, revision=rev)
        self.guard.side_effect = ValueError('patch collision')
        self.post('save', 422, data)
        self.write.assert_not_called()
        self.guard.side_effect = None
        job = self.post('save', 201, data)
        self.assertEqual(job['atlasV5']['settings']['size'], 2)
        self.assertEqual(job['editOf'], self.key)
        self.assertEqual(job['atlasV5'], pipeline._recover(pipeline.JOBS / job['id'], job)['atlasV5'])
        self.assertEqual((self.folder / 'model.glb').read_bytes(), glb())
        second = self.post('preview', 200, job['atlasV5']['settings'], key=job['id'])
        self.assertEqual(second['settings']['size'], 2)
        next_job = self.post('save', 201, dict(revision=second['revision'], size=1.4), key=job['id'])
        self.assertEqual(next_job['editOf'], job['id'])
        self.assertEqual(next_job['editInfo']['revision'], 2)
        new_folder = pipeline.JOBS / next_job['id']
        self.assertEqual(pipeline._recover(new_folder, next_job)['atlasV5'], next_job['atlasV5'])
        self.post('preview', 200, key=next_job['id'])
        (new_folder/'atlas-rest.bin').write_bytes(b'broken')
        self.post('preview', 422, key=next_job['id'])
        with self.assertRaises(ValueError):
            pipeline._recover(new_folder, next_job)
