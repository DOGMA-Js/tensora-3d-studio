"""Optional end-to-end checks on the saved results of Studio user interactions."""
import json
import os
from pathlib import Path
import unittest

import numpy as np
import struct
from studio import _clean_rig_state


@unittest.skipUnless(os.environ.get('A13_UI_RESULTS'), 'requires a local Studio capture')
class StudioExports(unittest.TestCase):
    def captures(self):
        folders = list(Path(os.environ['A13_UI_RESULTS']).glob('*/muscle.json'))
        self.assertGreaterEqual(len(folders),2)
        return [f.parent.name for f in folders]

    def test_ui_roundtrip(self):
        root = Path(os.environ['A13_UI_RESULTS'])
        for tag in self.captures():
            def state(name):
                return json.loads((root/tag/(name + '.json')).read_text('utf8'))
            on, off = state('muscle'), state('isolated')
            self.assertEqual(len(on['rotation']), 108)
            for key in ('rotation', 'translation', 'weights'):
                self.assertEqual(on[key], off[key])
                self.assertEqual(on[key], state('stored')[key])
                self.assertEqual(state('linked')[key], state('again')[key])
            self.assertNotIn('a13Surface', off)
            self.assertTrue(on['a13Surface'])
            saved = next((root/'dev/jobs').glob(tag+'*/rig-state-model.json'))
            pose = _clean_rig_state(json.loads(saved.read_text('utf8')))
            self.assertEqual(pose['a13'], dict(mode='muscle',axis=2))
            angles = np.array(pose['angles'])
            self.assertEqual(angles.shape,(64,3))
            self.assertEqual(np.count_nonzero(angles),1)
            self.assertEqual(angles[9,2],-45)

    def test_glb_positions(self):
        from engine.a13_surface import decode
        root = Path(os.environ['A13_UI_RESULTS'])
        for tag in self.captures():
            target = json.loads((root/tag/'muscle.json').read_text('utf8'))
            delta = decode(target['a13Surface'])
            self.assertGreater(float(np.linalg.norm(delta,axis=1).max()),0)
            variants = []
            for file in (root/'dev/exports').glob('*-'+tag+'*-model-*.glb'):
                with file.open('rb') as f:
                    magic,version,total,size,kind = struct.unpack('<4sIII4s', f.read(20))
                    self.assertEqual((magic,version,total,kind),(b'glTF',2,file.stat().st_size,b'JSON'))
                    doc,origin = json.loads(f.read(size)),28+size
                    joints = doc['skins'][0]['joints']
                    mesh = doc['meshes'][0]
                    if ([doc['nodes'][j]['rotation'] for j in joints]!=target['rotation']
                        or mesh['weights']!=target['weights']):
                        continue
                    self.assertEqual([doc['nodes'][j]['translation'] for j in joints],target['translation'])
                    self.assertEqual(len(mesh['weights']),len(mesh['primitives'][0]['targets']))
                    ai = mesh['primitives'][0]['attributes']['POSITION']
                    a = doc['accessors'][ai]
                    v = doc['bufferViews'][a['bufferView']]
                    f.seek(origin+v['byteOffset']+(a.get('byteOffset') or 0))
                    variants.append(np.frombuffer(f.read(a['count']*12),'<f4').reshape(-1,3))
            self.assertGreaterEqual(len(variants),2)
            peak = max(float(np.linalg.norm(x-variants[0],axis=1).max()) for x in variants)
            self.assertAlmostEqual(peak,float(np.linalg.norm(delta,axis=1).max()),places=5)
            print(tag, 'static GLB peak mm',peak*1000)
