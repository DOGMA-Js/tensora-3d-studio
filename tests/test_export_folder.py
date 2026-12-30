from pathlib import Path
import os
from email.message import Message
from types import SimpleNamespace
from unittest.mock import Mock
import tempfile
import unittest
from unittest.mock import patch
import pipeline as pipe
import studio
from engine import export_folder as picker


class ExportFolderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.out = self.root / '선택한 폴더'
        self.out.mkdir()
        self.source = self.root / 'sample.glb'
        self.source.write_bytes(b'sample model')
        self.dirs = picker.Destinations()
        self.enterContext(patch.object(pipe, 'ROOT', self.root))

    def test_cancel_and_selected_directory(self):
        with patch.object(picker, '_dialog', side_effect=[None, self.out]):
            self.assertIsNone(self.dirs.choose())
            self.assertFalse(list(self.out.iterdir()))
            selected = self.dirs.choose()
        with patch.object(pipe, 'display_file', return_value=self.source):
            result = self.dirs.receipt(selected, studio.deliver('body','glb',folder=selected))
            dest = Path(result['path'])
            self.assertEqual(dest.parent, self.out)
            self.assertEqual(dest.read_bytes(), self.source.read_bytes())
            with patch.object(os, 'startfile', create=True) as opened:
                self.dirs.reveal(result['folderTicket'])
                opened.assert_called_once_with(str(self.out))
                with self.assertRaises(pipe.InputError):
                    picker.Destinations().reveal(result['folderTicket'])
            dest.write_bytes(b'keep')
            with self.assertRaises(pipe.InputError):
                studio.deliver('body','glb',folder=selected)
            self.assertEqual(dest.read_bytes(), b'keep')

    def test_block_internal_paths_and_competing_dialog(self):
        for k in ('jobs','tmp'):
            path = self.root / k
            path.mkdir()
            with self.assertRaises(pipe.InputError):
                picker.checked(path)
        with self.dirs.lock, self.assertRaises(pipe.Busy):
            self.dirs.choose()

    def test_bundle_and_reveal_expiry(self):
        receipt = self.dirs.receipt(self.out, dict(file='x.glb', bundle=dict(file='x.zip')))
        self.assertEqual(receipt['bundle']['path'],str(self.out/'x.zip'))
        with patch.object(picker.time,'monotonic',return_value=float('inf')):
            with self.assertRaises(pipe.InputError):
                self.dirs.reveal(receipt['bundle']['folderTicket'])

    def test_folder_prompt_requires_the_local_ui_and_explicit_export(self):
        handler = studio.Handler.__new__(studio.Handler)
        handler.path = '/api/export/body/glb'
        handler.server = SimpleNamespace(features=studio.feature_registry.Registry(studio.BASE, local=False), host='127.0.0.1:12345', origin='http://127.0.0.1:12345',
                                         name='app', cookie='fixture', key='local', destinations=self.dirs)
        headers = {'Host':handler.server.host, 'Origin':handler.server.origin, 'Content-Length':'0',
                   'Cookie':'app=fixture', 'X-Studio-Key':'local', 'X-Studio-Choose-Folder':'1'}
        handler.reply = Mock()
        with patch.object(picker, '_dialog', return_value=None) as ask:
            for update in [{'X-GNM-Client':'1'}, {'Origin':'null'}, {'X-Studio-Key':'invalid'},
                           {'Cookie':'app=other'}, {'X-Studio-Choose-Folder':'C:/not-a-choice'}]:
                handler.headers = Message()
                for name, value in {**headers, **update}.items():
                    handler.headers[name] = value
                handler.handle_route(True)
                self.assertIn(handler.reply.call_args.args[0], (400,403))
                handler.reply.reset_mock()
            ask.assert_not_called()
            handler.headers.replace_header('X-Studio-Choose-Folder','1')
            if os.name == 'nt':
                handler.handle_route(True)
                ask.assert_called_once_with()
                handler.reply.assert_called_once_with(200, {'cancelled':True})
