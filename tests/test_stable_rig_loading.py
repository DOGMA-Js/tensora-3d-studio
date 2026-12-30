"""A pose-only preview must never be treated as an export or normal preview."""
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import rig_service as service


class TestStableRigLoading(TestCase):
    def test_phase_is_preview_only(self):
        headers = Message()
        headers['X-Tensora-Preview'] = 'joints'
        handler = SimpleNamespace(headers=headers, error=lambda code: code, file=lambda path: path)
        with patch.object(service, 'materialize', return_value='preview') as build:
            for action in ('export', 'reveal'):
                self.assertEqual(service.package(handler, 'body', 'model', action, b''), 400)
            build.assert_not_called()
            headers['X-Tensora-Rig'] = '2.7.4'
            self.assertEqual(service.package(handler, 'body', 'model', 'preview', b''), 'preview')
            build.assert_called_once_with('body', 'model', adaptive=True, joints_only=True)
            headers['X-Tensora-Preview'] = 'joints'
            self.assertEqual(service.package(handler, 'body', 'model', 'preview', b''), 400)
            build.assert_called_once()

    def test_cache_direction_and_invalidation(self):
        with TemporaryDirectory() as folder, patch.object(service, 'cache', None):
            root = Path(folder)
            (root/'tmp').mkdir()
            src = root/'native.glb'
            src.write_bytes(b'glb')
            def build(source, output, mode, **kw):
                output.write_bytes(b'pose' if kw.get('joints_only') else b'full')
            with patch.object(service.pipe, 'ROOT', root), patch.object(service.pipe, 'file_for', return_value=src), \
                    patch('engine.rig.build', side_effect=build) as calls:
                def load(variant='model', **kw):
                    return service.materialize('body', variant, **kw).read_bytes()
                try:
                    self.assertEqual(load(joints_only=True), b'pose')
                    self.assertEqual(load(joints_only=True), b'pose')
                    self.assertEqual(calls.call_count, 1)
                    self.assertEqual(load(), b'full')
                    self.assertEqual(load(joints_only=True), b'full')
                    self.assertEqual(calls.call_count, 2)
                    self.assertEqual(load('base', joints_only=True), b'pose')
                    self.assertEqual(load('base', joints_only=True, adaptive=True), b'pose')
                    src.write_bytes(b'changed')
                    self.assertEqual(load('base', joints_only=True, adaptive=True), b'pose')
                    self.assertEqual(calls.call_count, 5)
                finally:
                    if service.cache:
                        service.cache[1].cleanup()
