"""Hair V10 Lab server contract, OFF -> ON -> OFF isolation, and geometry verification."""
from email.message import Message
import io
import json
from pathlib import Path
import tempfile
from threading import BoundedSemaphore
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import pipeline
import studio
from engine import hair_v10
from engine.runtime import BODY, HEAD


class HairV10LabContract(unittest.TestCase):
    def route(self, headers=(), mode='combined', auto='1'):
        req = object.__new__(studio.Handler)
        req.server = SimpleNamespace(features=studio.feature_registry.Registry(studio.BASE, local=False), build='abcdef12', slots=BoundedSemaphore())
        req.auth = lambda post: True
        req.path = '/api/jobs'
        req.headers = Message()
        count = 12 if mode == 'combined' else 4 if mode == 'portrait' else 1
        req.rfile = io.BytesIO(b'x' * count)
        req.error = lambda status, *args: status
        req.reply = lambda status, *args: status
        base_headers = [
            ('Content-Type', 'application/octet-stream'),
            ('Content-Length', str(count)),
            ('X-Front-Size', '1'),
            ('X-Studio-Mode', mode),
            ('X-Studio-Auto', auto),
        ]
        if mode == 'combined':
            base_headers.append(('X-Studio-Views', ','.join(['1'] * 11)))
        elif mode == 'portrait':
            base_headers.append(('X-Studio-Views', ','.join(['1'] * 3)))
        for key, value in [*base_headers, *headers]:
            req.headers[key] = value
        with patch.object(pipeline, 'create') as create, patch.object(studio.review, 'route', return_value=False):
            result = req.handle_route(True)
            return result, create.call_args

    def test_opt_in_default_off_and_valid_options_for_combined_and_portrait(self):
        for mode in ('combined', 'portrait'):
            status, call = self.route([], mode=mode)
            self.assertEqual(status, 202)
            self.assertIs(call.kwargs['hair_v10'], False)
            self.assertIsNone(call.kwargs['hair_build'])

            status, call = self.route([
                ('X-Studio-Hair-V10', '1'),
                ('X-Studio-Hair-Style', 'straight'),
                ('X-Studio-Hair-Parting', 'part50'),
                ('X-Studio-Hair-Color', 'black'),
                ('X-Studio-Hair-Quality', 'ultra'),
            ], mode=mode)
            self.assertEqual(status, 202)
            self.assertEqual(call.kwargs['hair_style'], 'straight')
            self.assertEqual(call.kwargs['hair_quality'], 'ultra')

            status, call = self.route([
                ('X-Studio-Hair-V10', '1'),
                ('X-Studio-Hair-Style', 'layered'),
                ('X-Studio-Hair-Parting', 'part60-left'),
                ('X-Studio-Hair-Color', 'blonde'),
                ('X-Studio-Hair-Quality', 'high'),
            ], mode=mode)
            self.assertEqual(status, 202)
            self.assertIs(call.kwargs['hair_v10'], True)
            self.assertEqual(call.kwargs['hair_style'], 'layered')
            self.assertEqual(call.kwargs['hair_parting'], 'part60-left')
            self.assertEqual(call.kwargs['hair_color'], 'blonde')
            self.assertEqual(call.kwargs['hair_quality'], 'high')
            self.assertEqual(call.kwargs['hair_build'], 'abcdef12')

    def test_rejects_invalid_duplicate_orphan_or_unsupported_mode_headers(self):
        bad_cases = [
            [('X-Studio-Hair-V10', '1'), ('X-Studio-Hair-V10', '0')],
            [('X-Studio-Hair-V10', 'true')],
            [('X-Studio-Hair-V10', '2')],
            [('X-Studio-Hair-Style', 'bob')],  # option header while OFF
            [('X-Studio-Hair-V10', '0'), ('X-Studio-Hair-Color', 'black')],
            [('X-Studio-Hair-V10', '1'), ('X-Studio-Hair-Style', 'mohawk')],
            [('X-Studio-Hair-V10', '1'), ('X-Studio-Hair-Parting', 'side')],
            [('X-Studio-Hair-V10', '1'), ('X-Studio-Hair-Color', 'green')],
            [('X-Studio-Hair-Quality', 'high')],
            [('X-Studio-Hair-V10', '0'), ('X-Studio-Hair-Quality', 'ultra')],
            [('X-Studio-Hair-V10', '1'), ('X-Studio-Hair-Quality', 'extreme')],
        ]
        for hdrs in bad_cases:
            self.assertEqual(self.route(hdrs), (400, None))
        for bad_mode in ('face', 'body'):
            self.assertEqual(self.route([('X-Studio-Hair-V10', '1')], mode=bad_mode), (400, None))
            with self.assertRaisesRegex(pipeline.InputError, '헤어 V10'):
                pipeline.create(bad_mode, b'', b'', hair_v10=True, hair_build='deadbeef')
        for flag, build, style in [
            (True, None, 'bob'),
            (True, 'nothex!!', 'bob'),
            (False, 'deadbeef', 'bob'),
            (1, 'deadbeef', 'bob'),
            (True, 'deadbeef', 'invalid'),
        ]:
            with self.assertRaisesRegex(pipeline.InputError, '헤어 V10'):
                pipeline.create('combined', b'', b'', hair_v10=flag, hair_style=style, hair_build=build)

    def test_off_on_off_persistence_and_revision_staging(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            jobs = root / 'jobs'
            jobs.mkdir()
            for name in (
                'metadata.json', 'model.tflite',
                'edge_xxs/metadata.json', 'edge_xxs/model.tflite',
                'vit_large/metadata.json', 'vit_large/model.tflite',
            ):
                f = root / name
                f.parent.mkdir(exist_ok=True)
                f.touch()
            placeholder = root / 'metadata.json'
            with patch.multiple(
                pipeline, ROOT=root, JOBS=jobs, records={}, active=None,
                HEAD=placeholder, BODY=placeholder, GMR=root, GLR=root,
            ), patch.object(pipeline.threading.Thread, 'start'), patch.object(
                pipeline, 'normalize', return_value=Image.new('RGB', (256, 256))
            ):
                folders = []
                for on in (False, True, False):
                    r = pipeline.create(
                        'portrait', b'x', b'', [b'x'] * 3,
                        hair_v10=on,
                        hair_style='bob', hair_parting='part60-right', hair_color='black',
                        hair_quality='ultra',
                        hair_build='deadbeef' if on else None,
                    )
                    pipeline.active = None
                    folder = jobs / r['id']
                    folders.append(folder)
                    self.assertEqual((folder / 'lab-hair-v10.json').is_file(), on)
                    self.assertEqual('hairV10' in r, on)
                    state = json.loads((folder / 'state.json').read_bytes())
                    self.assertEqual('hairV10' in state, on)
                self.assertEqual(len(set(folders)), 3)
                expected = {
                    'enabled': True, 'style': 'bob',
                    'parting': 'part60-right', 'color': 'black', 'quality': 'ultra', 'build': 'deadbeef',
                }
                self.assertEqual(json.loads((folders[1] / 'lab-hair-v10.json').read_bytes()), expected)
                # Verify stage_inputs preserves lab-hair-v10.json on sculpt/region copy
                st_on = json.loads((folders[1] / 'state.json').read_bytes())
                for report in pipeline._required_reports(st_on):
                    (folders[1] / report).write_text('{}', encoding='utf8')
                copy = jobs / ('a' * 32)
                copy.mkdir()
                pipeline.stage_inputs(copy, st_on)
                self.assertEqual(json.loads((copy / 'lab-hair-v10.json').read_bytes()), expected)


class HairV10GeometryTests(unittest.TestCase):
    def test_scalp_asset_balanced_and_valid(self):
        tpl = hair_v10.scalp_template()
        self.assertEqual(len(tpl['scalp_faces']), 5154)
        self.assertEqual(len(tpl['root_face']), 8192)
        for prefix in (1024, 2400, 8192):
            counts = np.bincount(tpl['pid'][:prefix], minlength=4)
            self.assertTrue(np.all(counts >= prefix * 0.24))
        w = tpl['bary_ab'].astype(np.float64) / 65535.0
        self.assertTrue(np.all(w >= 0.0) and np.all(w.sum(axis=1) <= 1.0 + 1e-6))

    @unittest.skipUnless(HEAD.is_file() and BODY.is_file(), 'Requires local GNM v4.0 models')
    def test_generate_hair_geometry_portrait_and_body_outward_finite(self):
        with np.load(HEAD, allow_pickle=False) as ref:
            head_v = ref['template_vertex_positions']
        hair_h = hair_v10.generate_hair_geometry(head_v, 'face', style='bob', parting='part50', color='brown', strand_count=256)
        self.assertEqual(hair_h['curves'].shape, (256, 32, 3))
        self.assertTrue(np.isfinite(hair_h['xyz']).all())
        self.assertTrue(np.isfinite(hair_h['normal']).all())
        # Verify outward triangle winding aligns positively with smooth normals
        v = hair_h['xyz']
        t = hair_h['tri']
        fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        fn_len = np.linalg.norm(fn, axis=1)
        valid = fn_len > 1e-10
        fn_u = fn[valid] / fn_len[valid, None]
        vn_avg = hair_h['normal'][t[valid]].mean(axis=1)
        self.assertGreater(float(np.mean(np.sum(fn_u * vn_avg, axis=1) > 0.0)), 0.95)

        with np.load(BODY, allow_pickle=False) as ref:
            body_v = ref['template_vertex_positions']
        hair_b = hair_v10.generate_hair_geometry(body_v, 'body', style='layered', parting='part60-left', color='blonde', strand_count=256)
        self.assertEqual(hair_b['curves'].shape, (256, 32, 3))
        # Verify full-body hair sits properly on the character's head height (~1.4-1.8m)
        self.assertGreater(float(hair_b['xyz'][:, 1].max()), 1.45)
        self.assertTrue(np.isfinite(hair_b['xyz']).all())

        # Verify all three GPU viewer quality tiers + raised-hairline straight style & salon parting variants
        for q_name, st_name, part_name, n_test in [
            ('standard', 'bob', 'part50', 256),
            ('high', 'straight', 'part50', 384),
            ('ultra', 'straight', 'part60-left', 512),
            ('high', 'straight', 'part60-right', 384),
        ]:
            hair_q = hair_v10.generate_hair_geometry(
                head_v, 'face', style=st_name, parting=part_name, color='brown',
                quality=q_name, strand_count=n_test,
            )
            self.assertEqual(hair_q['quality'], q_name)
            self.assertEqual(hair_q['parting'], part_name)
            self.assertTrue(np.isfinite(hair_q['xyz']).all())
            # Verify root arch rises cleanly above the parting roots without exploding spikes
            c = hair_q['curves']
            max_rise = float(np.max(c[:, 1:10, 1] - c[:, 0:1, 1]))
            self.assertGreater(max_rise, 0.002)
            self.assertLess(max_rise, 0.035)
            with tempfile.TemporaryDirectory() as td:
                root = Path(td).resolve()
                jobs = root / 'jobs'
                job = jobs / ('c' * 32)
                job.mkdir(parents=True)
                glb = job / f'hair-{q_name}-{part_name}.glb'
                hair_v10.write_standalone_glb(glb, hair_q)
                with patch.multiple(pipeline, ROOT=root, JOBS=jobs):
                    pipeline._validate_glb(glb, len(hair_q['tri']))

        # Standalone GLB passes Studio's strict GLB validator
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            jobs = root / 'jobs'
            job = jobs / ('b' * 32)
            job.mkdir(parents=True)
            glb = job / 'hair-v10.glb'
            hair_v10.write_standalone_glb(glb, hair_b)
            with patch.multiple(pipeline, ROOT=root, JOBS=jobs):
                pipeline._validate_glb(glb, len(hair_b['tri']))


if __name__ == '__main__':
    unittest.main()
