import json
import math
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pipeline


def glb(indices=(0,1,2), xyz=(0,0,0,1,0,0,0,1,0)):
    binary=struct.pack("<9f3I",*xyz,*indices)
    doc={"asset":{"version":"2.0"},"buffers":[{"byteLength":len(binary)}],
         "bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":36},
                        {"buffer":0,"byteOffset":36,"byteLength":12}],
         "accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3"},
                      {"bufferView":1,"componentType":5125,"count":3,"type":"SCALAR"}],
         "meshes":[{"primitives":[{"attributes":{"POSITION":0},"indices":1}]}]}
    header=json.dumps(doc).encode()
    header+=b" "*(-len(header)%4)
    return (struct.pack("<4sIII4s",b"glTF",2,28+len(header)+len(binary),len(header),b"JSON")
            +header+struct.pack("<I4s",len(binary),b"BIN\0")+binary)


class PipelineIntegrity(unittest.TestCase):
    def test_legacy_chest_setting_does_not_start_a_new_correction(self):
        from PIL import Image
        image=Image.new('RGB',(256,256))
        with patch.object(pipeline,'BODY',self.folder/'stats.json'), \
                patch.object(pipeline,'normalize',return_value=image), \
                patch.object(pipeline,'active',None), patch.object(pipeline.threading.Thread,'start'):
            record=pipeline.create('body',b'photo',b'',chest=100)
        self.assertEqual(record['chest'],0)
        self.assertFalse((pipeline.JOBS/record['id']/'chest.json').exists())

    def test_gradient_requires_enabled_preset_and_integer_percentage(self):
        for mask,value in [(7,True),(7,-1),(7,101),(7,65.5),(7,'70'),(0,50)]:
            with self.subTest(mask=mask,value=value),self.assertRaisesRegex(pipeline.InputError,'프리셋'):
                pipeline.create('combined',b'',b'',photo_preset=mask,skin_gradient=value)

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name).resolve()
        self.key="1"*32
        self.folder=root/"jobs"/self.key
        self.folder.mkdir(parents=True)
        self.records={}
        p=patch.multiple(pipeline,ROOT=root,JOBS=root/"jobs",records=self.records)
        p.start();self.addCleanup(p.stop)
        self.stats={"vertices":3,"triangles":1,"textured":False}
        (self.folder/"stats.json").write_text(json.dumps(self.stats))
        (self.folder/"model.glb").write_bytes(glb())
        (self.folder/"model.obj").write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        self.running={"id":self.key,"mode":"face","status":"running","created":1}
        pipeline.persist(self.running)

    def test_valid_triangle(self):
        self.assertEqual(pipeline.validate(self.folder)["triangles"],1)

    def test_glb_missing_bin(self):
        b=glb()
        ln=struct.unpack_from("<I",b,12)[0]
        truncated=b[:8]+struct.pack("<I",20+ln)+b[12:20+ln]
        (self.folder/"model.glb").write_bytes(truncated)
        with self.assertRaises((ValueError,struct.error)):
            pipeline.validate(self.folder)

    def test_glb_invalid_values_and_indices(self):
        for blob in (glb(indices=(0,1,9)), glb(xyz=(math.nan,0,0,1,0,0,0,1,0))):
            (self.folder/"model.glb").write_bytes(blob)
            with self.assertRaises(ValueError):pipeline.validate(self.folder)

    def test_obj_invalid_data(self):
        for obj in ("X"*101,"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 99\n"):
            (self.folder/"model.obj").write_text(obj)
            with self.assertRaises(ValueError):pipeline.validate(self.folder)

    def test_unmarked_running_is_not_promoted(self):
        pipeline.restore()
        self.assertEqual(self.records[self.key]["status"],"failed")

    def test_recover_durable_commit(self):
        done={**self.running,"status":"done","progress":100,"stats":pipeline.validate(self.folder)}
        pipeline._complete(self.folder,done)
        pipeline.restore()
        self.assertEqual(self.records[self.key]["status"],"done")
        self.assertEqual(json.loads((self.folder/"state.json").read_text())["status"],"done")

    def test_reject_changed_artifact(self):
        pipeline._complete(self.folder,{**self.running,"status":"done","stats":pipeline.validate(self.folder)})
        with (self.folder/"model.obj").open("a") as f:f.write("# changed\n")
        pipeline.restore()
        self.assertEqual(self.records[self.key]["status"],"failed")

    def test_legacy_completed_without_marker(self):
        pipeline.persist({**self.running,"status":"done"})
        pipeline.restore()
        self.assertEqual(self.records[self.key]["status"],"done")

if __name__=="__main__":
    unittest.main()
