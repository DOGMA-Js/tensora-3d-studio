"""The browser can request a native picker, never supply a command or a path."""
from email.message import Message
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from engine import blender_path as bp, studio_look
import pipeline
import studio


class BlenderRouteTests(unittest.TestCase):
    def request(self, action='choose', method=True, *, body='0', origin='http://127.0.0.1:7777',
                bridge=False, duplicate=False, auth=True):
        h = object.__new__(studio.Handler)
        h.server = SimpleNamespace(features=studio.feature_registry.Registry(studio.BASE, local=False), origin='http://127.0.0.1:7777', host='127.0.0.1:7777',
                                   key='session', name='local', cookie='test')
        h.path = '/api/blender/' + action
        h.headers = Message()
        h.headers['Host'] = h.server.host
        h.headers['Origin'] = origin
        h.headers['Content-Length'] = body
        if auth:
            h.headers['Cookie'] = 'local=test'
            h.headers['X-Studio-Key'] = 'session'
        if duplicate:
            h.headers['X-Studio-Key'] = 'session'
        if bridge:
            h.headers['X-GNM-Client'] = '1'
        h.error = lambda status, *args: status
        h.reply = lambda status, *args: status
        with patch.object(bp, 'configure', return_value={}) as configure:
            result = h.handle_route(method)
            self.assertEqual(configure.called, result == 200)
            return result

    def test_reject_unsolicited_requests(self):
        for action in ('status', 'choose', 'reset'):
            self.assertEqual(self.request(action), 200)
            self.assertEqual(self.request(action, method=False), 405)
            for params in (dict(auth=False), dict(bridge=True), dict(duplicate=True),
                           dict(origin='https://example.invalid')):
                self.assertEqual(self.request(action, **params), 403)
            self.assertEqual(self.request(action, body='20'), 400)


@unittest.skipUnless(os.name == 'nt', 'Windows picker')
class BlenderChoiceTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.base), TENSORA_BLENDER=''))
        self.exe = self.base / 'Blender' / 'blender.exe'
        self.exe.parent.mkdir()
        self.exe.write_bytes(b'not executable')

    def test_invalid_files_do_not_run(self):
        with patch.object(bp, '_shell') as shell:
            self.assertIsNone(bp.verified(str(self.exe)))
            self.assertIsNone(bp.verified('blender.exe'))
            self.assertIsNone(bp.verified('//remote/share/blender.exe'))
            self.assertIsNone(bp.verified(str(self.base / 'other.exe')))
            shell.assert_not_called()
        with patch.object(bp, '_shell', return_value=str(self.exe)):
            with self.assertRaises(pipeline.InputError):
                bp.configure('choose', studio_look.installation)
        self.assertIsNone(bp.preference())

    def test_save_cancel_revalidate_reset(self):
        with patch.object(bp, '_signed', return_value=True), patch.object(bp, '_shell',
                side_effect=lambda cmd, path=None: str(self.exe) if cmd == bp._PICK else 'OK'):
            self.assertEqual(bp.configure('choose', studio_look.installation)['mode'], 'selected')
            self.assertEqual(studio_look.installation(), self.exe.resolve())
        with patch.object(bp, '_shell', return_value=''):
            bp.configure('choose', lambda: self.exe)
        self.assertEqual(bp.preference(), str(self.exe.resolve()))
        with self.assertRaises(pipeline.InputError):
            studio_look.installation()
        self.assertEqual(bp.configure('reset', lambda: self.exe)['mode'], 'automatic')
        self.assertIsNone(bp.preference())

    def test_override_does_not_open_picker(self):
        with patch.dict(os.environ, TENSORA_BLENDER=str(self.exe)), patch.object(bp, '_shell') as shell:
            self.assertFalse(bp.configure('status', lambda: self.exe)['editable'])
            for op in ('choose', 'reset'):
                with self.assertRaises(pipeline.InputError):
                    bp.configure(op, studio_look.installation)
            shell.assert_not_called()
