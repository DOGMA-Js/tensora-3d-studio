import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from engine import rig_delivery as rd

def fixture(root):
    # Folded quad, split into two UV charts, one sparse morph and one dense morph.
    d=dict(asset={"version":"2.0"},buffers=[{"byteLength":0}],bufferViews=[],accessors=[],meshes=[],nodes=[{"mesh":0,"skin":0},{}],scenes=[{"nodes":[0,1]}],scene=0,skins=[])
    data=bytearray()
    def view(a):
        data.extend(bytes(-len(data)%4))
        i=len(d["bufferViews"]);d["bufferViews"].append(dict(buffer=0,byteOffset=len(data),byteLength=a.nbytes));data.extend(a.tobytes());return i
    def acc(a,kind="VEC3",ctype=5126):
        i=len(d["accessors"]);d["accessors"].append(dict(bufferView=view(a),componentType=ctype,count=len(a),type=kind));return i
    def sparse():
        i=len(d["accessors"]);d["accessors"].append(dict(componentType=5126,count=3,type="VEC3",sparse=dict(count=1,indices=dict(bufferView=view(np.array([2],"<u2")),componentType=5123),values=dict(bufferView=view(np.array([[0,0,1]],"<f4"))))));return i
    maps={}; prims=[]
    for ids,p in [([0,1,2],[[0,0,0],[1,0,0],[0,1,0]]),([1,0,3],[[1,0,0],[0,0,0],[0,-1,0]])]:
        xyz=acc(np.array(p,"<f4"));n=acc(np.tile(np.array([0,0,1],"<f4"),(3,1)))
        ix=acc(np.array([0,1,2],"<u2"),"SCALAR",5123)
        joints=acc(np.zeros((3,4),"<u2"),"VEC4",5123)
        weights=acc(np.tile(np.array([1,0,0,0],"<f4"),(3,1)),"VEC4")
        maps[str(xyz)]=view(np.array(ids,"<u2"))
        t0=sparse() if ids[2]==2 else acc(np.zeros((3,3),"<f4"))
        t1=acc(np.tile(np.array([1,0,0],"<f4"),(3,1)))
        prims.append(dict(attributes=dict(POSITION=xyz,NORMAL=n,JOINTS_0=joints,WEIGHTS_0=weights),indices=ix,targets=[dict(POSITION=t0),dict(POSITION=t1)]))
    d["meshes"]=[dict(primitives=prims,weights=[0.,0.],extras={"targetNames":["bend","translate"]})]
    d["skins"]=[dict(joints=[1],inverseBindMatrices=acc(np.eye(4,dtype="<f4").reshape(1,16),"MAT4"))]
    d["extras"]={"gnm":dict(mode="face",nativeCount=4,maps=maps)}
    data.extend(bytes(-len(data)%4));d["buffers"][0]["byteLength"]=len(data)
    h=json.dumps(d).encode();h+=b" "*(-len(h)%4)
    path=root/"internal.glb";path.write_bytes(struct.pack("<4sIII4s",b"glTF",2,28+len(h)+len(data),len(h),b"JSON")+h+struct.pack("<I4s",len(data),b"BIN\0")+data)
    return path

def reader(blob):
    magic,ver,total,size,kind=struct.unpack_from("<4sIII4s",blob)
    assert total==len(blob) and magic==b"glTF" and kind==b"JSON"
    d=json.loads(blob[20:20+size]);start=size+28
    assert struct.unpack_from("<I4s",blob,20+size)==(len(blob)-start,b"BIN\0")
    def get(i):
        a=d["accessors"][i];out=np.zeros((a["count"],3),dtype="<f4")
        def read(i,dt):
            v=d["bufferViews"][i];return np.frombuffer(blob,dt,count=v["byteLength"]//np.dtype(dt).itemsize,offset=start+v["byteOffset"])
        if "bufferView" in a:out[:]=read(a["bufferView"],"<f4").reshape(-1,3)
        if "sparse" in a:
            s=a["sparse"];out[read(s["indices"]["bufferView"],"<u2")]=read(s["values"]["bufferView"],"<f4").reshape(-1,3)
        return out
    return d,get

class TestMorphExport(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/"tmp").mkdir();(root/"exports").mkdir()
            with fixture(root).open("rb") as fp, patch.object(rd.pipe,"ROOT",root),patch.object(rd.pipe,"plain_local",return_value=True):
                doc,origin=rd.read_header(fp);blob=b"".join(rd.portable_chunks(fp,doc,origin,None,normal_morphs=True))
            d,get=reader(blob);a,b=d["meshes"][0]["primitives"]
            for prim in [a,b]:
                self.assertEqual(len(prim["targets"]),2)
                np.testing.assert_allclose(get(prim["targets"][1]["NORMAL"]),0,atol=1e-6)
            aa=get(a["attributes"]["NORMAL"])+get(a["targets"][0]["NORMAL"])
            bb=get(b["attributes"]["NORMAL"])+get(b["targets"][0]["NORMAL"])
            np.testing.assert_allclose(aa[0],bb[1],atol=1e-6)
            np.testing.assert_allclose(aa[1],bb[0],atol=1e-6)
            np.testing.assert_allclose(aa[2],[0,-2**-.5,2**-.5],atol=1e-6)
            np.testing.assert_allclose(np.linalg.norm(aa,axis=1),1,atol=1e-6)
            self.assertNotIn("extras",d)

    def test_standard_mode_retains_position_only(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with fixture(root).open("rb") as fp:
                doc,origin=rd.read_header(fp);blob=b"".join(rd.portable_chunks(fp,doc,origin,None))
            d,_=reader(blob)
            self.assertTrue(all(set(target)=={"POSITION"} for prim in d["meshes"][0]["primitives"] for target in prim["targets"]))
            self.assertNotIn("morphNormals",d["asset"]["extras"])

    def test_opt_in_flag_contract(self):
        import rig_service
        from types import SimpleNamespace
        class Handler:
            def error(self, status, *args):return status
            def reply(self,status,*args):return status
            server=SimpleNamespace(reveal_exports=lambda:None)
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=fixture(root)
            handler=Handler()
            with patch.object(rig_service,"materialize",return_value=src),patch.object(rd,"portable_chunks",return_value=iter(())) as chunks,patch.object(rd,"deliver",return_value={"file":"synthetic"}) as delivery:
                self.assertEqual(rig_service.package(handler,"a","model","export",b'{"normalMorphs":1}'),400)
                chunks.assert_not_called()
                self.assertEqual(rig_service.package(handler,"a","model","export",b'{"normalMorphs":true}'),200)
                self.assertTrue(chunks.call_args.kwargs["normal_morphs"])
                self.assertTrue(delivery.call_args.kwargs["normal_morphs"])
                self.assertEqual(rig_service.package(handler,"a","model","reveal",b'{"normalMorphs":true}'),200)
                self.assertTrue(chunks.call_args.kwargs["normal_morphs"])
                self.assertEqual(rig_service.package(handler,"a","model","export",b''),200)
                self.assertFalse(chunks.call_args.kwargs["normal_morphs"])

    def test_package_export_zip_and_reveal(self):
        import rig_service
        import shutil
        import zipfile
        from types import SimpleNamespace

        class Handler:
            def __init__(self):
                self.reveals = 0
                self.server=SimpleNamespace(reveal_exports=self.reveal)
            def reveal(self):
                self.reveals += 1
            def error(self, status, *args):
                raise AssertionError((status,args))
            def reply(self,status,result):
                self.asserted_status = status
                return result

        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            (root/"tmp").mkdir()
            for name in (rd.APACHE,"docs/dependencies-notices.txt"):
                dst=root/name
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(rd.pipe.ROOT/name,dst)
            src=fixture(root)
            handler=Handler()
            with patch.object(rd.pipe,"ROOT",root),patch.object(rig_service,"materialize",return_value=src):
                standard=rig_service.package(handler,"synthetic","model","export",b'')
                enhanced=rig_service.package(handler,"synthetic","model","export",b'{"normalMorphs":true}')
                revealed=rig_service.package(handler,"synthetic","model","reveal",b'{"normalMorphs":true}')
            self.assertEqual(handler.asserted_status,200)
            self.assertEqual(handler.reveals,1)
            self.assertEqual(enhanced,revealed)
            self.assertNotEqual(standard["file"],enhanced["file"])
            blob=(root/enhanced["path"]).read_bytes()
            doc,_=reader(blob)
            self.assertTrue(all("NORMAL" in target for prim in doc["meshes"][0]["primitives"] for target in prim["targets"]))
            with zipfile.ZipFile(root/enhanced["bundle"]["path"]) as archive:
                self.assertEqual(archive.read(enhanced["file"]),blob)
                self.assertIn(b"Morph NORMAL channels",archive.read("NOTICE.txt"))
            self.assertEqual(len(list((root/"exports").iterdir())),4)
            self.assertEqual(list((root/"tmp").iterdir()),[])
