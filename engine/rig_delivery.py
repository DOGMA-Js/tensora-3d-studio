"""Write the portable subset of an internal Studio rig and its redistribution notices."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

import pipeline as pipe


GENERATOR = "TENSORA 3D Studio by CHIEFLEE 1.2.0"
SOURCE = "https://huggingface.co/google/gnm-v4/tree/8d61589a34a9d2edbaf29a36bf280421f3aab632"
UPSTREAM = "https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/LICENSE"
CHANGES = ("Fitted geometry and textures, transferred skinning and morph targets, "
           "saved the selected pose and shape, and removed Studio's editing buffers.")
APACHE = "LICENSES/Apache-2.0.txt"
MIT = "LICENSES/MIT-Salvador-Medina.txt"


def require(valid):
    if not valid:
        raise pipe.InputError("리깅 파일 또는 배포 고지를 확인해 주세요.")


def read_header(fp):
    magic, version, total, size, kind = struct.unpack("<4sIII4s", fp.read(20))
    require((magic, version, kind) == (b"glTF", 2, b"JSON") and 0 < size <= 8 * 1024**2)
    require(total == os.fstat(fp.fileno()).st_size and size % 4 == 0)
    doc = json.loads(fp.read(size))
    length, kind = struct.unpack("<I4s", fp.read(8))
    require(kind == b"BIN\0" and total == 28 + size + length and length % 4 == 0)
    require(len(doc["buffers"]) == 1 and doc["buffers"][0]["byteLength"] == length)
    require(not any("uri" in item for k in ("buffers", "images") for item in doc.get(k, [])))
    require(doc["extras"]["gnm"]["mode"] in ("face", "body"))
    return doc, fp.tell()


def compact_views(doc, metadata):
    """Remap every standard reference, including sparse morph data and embedded images."""
    refs = list(doc.get("images", []))
    for accessor in doc["accessors"]:
        if "bufferView" in accessor:
            refs.append(accessor)
        if "sparse" in accessor:
            refs.extend(accessor["sparse"][key] for key in ("indices", "values"))
    old = doc["bufferViews"]
    needed = {ref["bufferView"] for ref in refs}
    require(all(type(i) is int and 0 <= i < len(old) for i in needed))
    private = set(metadata["maps"].values())
    for key in ("controlWeights", "jointIdentity", "groups", "skeletalPcaMapping",
                "fittedJointIdentity", "poseCorrectives"):
        if key in metadata:
            private.add(metadata[key])
    require(needed.isdisjoint(private))

    ranges, views, indices = [], [], {}
    cursor = previous_end = 0
    limit = doc["buffers"][0]["byteLength"]
    for index, view in enumerate(old):
        start, length = view.get("byteOffset", 0), view["byteLength"]
        # Studio writes disjoint views in file order. Reject aliases into removed data.
        require(view["buffer"] == 0 and previous_end <= start and 0 < length <= limit - start)
        previous_end = start + length
        if index in needed:
            indices[index] = len(views)
            views.append({**view, "byteOffset": cursor})
            ranges.append((index, start, length))
            cursor += length + (-length % 4)
    for ref in refs:
        ref["bufferView"] = indices[ref["bufferView"]]
    doc["bufferViews"] = views
    doc["buffers"] = [{"byteLength": cursor}]
    return ranges


def append_morph_normals(fp, doc, origin, metadata, stream):
    """Write normal channels to a disk spool, never retain all targets in RAM.

    Native topology welds UV splits. glTF normal targets are additive deltas,
    exact at each unit target (before skinning), approximate for combinations.
    """
    import numpy as np

    original = doc["bufferViews"]
    import copy
    source_accessors = copy.deepcopy(doc["accessors"])
    def view(i, dtype, count, offset=0):
        v = original[i]
        size = np.dtype(dtype).itemsize * count
        require(0 <= offset <= v["byteLength"] - size)
        fp.seek(origin + v.get("byteOffset", 0) + offset)
        raw = fp.read(size)
        require(len(raw) == size)
        return np.frombuffer(raw, dtype, count=count)

    def read(i):
        a = source_accessors[i]
        dims = {"VEC3": 3, "SCALAR": 1}[a["type"]]
        dtype = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[a["componentType"]]
        count = a["count"]
        if "bufferView" in a:
            values = view(a["bufferView"], dtype, count*dims, a.get("byteOffset", 0)).reshape(count,dims).copy()
        else:
            values = np.zeros((count,dims), dtype=dtype)
        if "sparse" in a:
            sp = a["sparse"]
            ix = sp["indices"]
            vals = sp["values"]
            ids = view(ix["bufferView"], {5123:"<u2",5125:"<u4"}[ix["componentType"]], sp["count"], ix.get("byteOffset",0))
            require(len(ids) and max(ids)<count and np.all(ids[1:]>ids[:-1]))
            values[ids] = view(vals["bufferView"],dtype,sp["count"]*dims,vals.get("byteOffset",0)).reshape(-1,dims)
        require(np.isfinite(values).all())
        return values

    n = metadata["nativeCount"]
    positions = np.zeros((n,3),dtype="<f4")
    fallback = np.zeros_like(positions)
    found = np.zeros(n,dtype=bool)
    maps, triangles = {}, []
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            key = prim["attributes"]["POSITION"]
            if key not in maps:
                xyz = read(key)
                ids = view(metadata["maps"][str(key)],"<u2",len(xyz)).astype(np.intp)
                require(len(ids) and max(ids)<n)
                positions[ids]=xyz
                fallback[ids]=read(prim["attributes"]["NORMAL"])
                found[ids]=True
                maps[key]=(ids,prim)
            ids=maps[key][0]
            triangles.append(ids[read(prim["indices"]).reshape(-1,3)])
    require(found.all())
    # glTF base normals must be unit vectors, even if an isolated native vertex
    # has no usable source normal.
    lengths=np.linalg.norm(fallback,axis=1)
    good=lengths>1e-20
    fallback[good]/=lengths[good,None]
    fallback[~good]=[0,0,1]
    tri=np.concatenate(triangles)
    def unit_normals(v):
        a,b,c=v[tri].transpose(1,0,2)
        cross=np.cross(b-a,c-a)
        normal=np.column_stack([
            sum(np.bincount(tri[:,k],weights=cross[:,j],minlength=n) for k in range(3))
            for j in range(3)])
        length=np.linalg.norm(normal,axis=1)
        valid=length>1e-20
        normal[valid]/=length[valid,None]
        normal[~valid]=fallback[~valid]
        require(np.isfinite(normal).all())
        return normal.astype("<f4")

    # Complete the existing range remapping before creating appended views.
    ranges = compact_views(doc, metadata)
    base = unit_normals(positions)
    buf=doc["buffers"][0]
    start=buf["byteLength"]
    def block(a):
        index=len(doc["bufferViews"])
        doc["bufferViews"].append(dict(buffer=0,byteOffset=start+stream.tell(),byteLength=a.nbytes))
        stream.write(a.tobytes())
        stream.write(bytes(-a.nbytes%4))
        return index
    zeros={}
    def attr(a,sparse):
        count=len(a)
        entry=dict(componentType=5126,count=count,type="VEC3")
        if sparse:
            used=np.flatnonzero(np.max(np.abs(a),axis=1)>1e-6)
            if not len(used):
                if count in zeros:return zeros[count]
                used=np.array([0])
                a=np.zeros_like(a)
            if 14*len(used)<a.nbytes:
                entry["sparse"]=dict(count=len(used),indices=dict(bufferView=block(used.astype("<u2")),componentType=5123),values=dict(bufferView=block(a[used])))
            else:entry["bufferView"]=block(a)
        else:entry["bufferView"]=block(a)
        doc["accessors"].append(entry)
        index=len(doc["accessors"])-1
        if sparse and not np.any(a):zeros[count]=index
        return index
    # Accessor references have been compacted; read source accessor data using
    # an unmodified copy of the original accessors, captured before remapping.
    base_ids={key:attr(base[ids],False) for key,(ids,_) in maps.items()}
    count=len(next(iter(maps.values()))[1]["targets"])
    targets={key:[] for key in maps}
    for k in range(count):
        delta=np.zeros_like(positions)
        for ids,prim in maps.values():
            delta[ids]=read(prim["targets"][k]["POSITION"])
        change=unit_normals(positions+delta)-base
        for key,(ids,_) in maps.items():
            targets[key].append(attr(change[ids],True))
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            key=prim["attributes"]["POSITION"]
            prim["attributes"]["NORMAL"]=base_ids[key]
            for i,target in enumerate(prim["targets"]):
                target["NORMAL"]=targets[key][i]
    buf["byteLength"]+=stream.tell()
    return ranges


def portable_chunks(fp, doc, origin, inverse_binds, motion=None, *, normal_morphs=False):
    """Regenerate a GLB from the referenced ranges, never copying gaps or old padding."""
    metadata = doc.pop("extras")["gnm"]
    accessor = doc["accessors"][doc["skins"][0]["inverseBindMatrices"]]
    bind_view = accessor["bufferView"]
    if inverse_binds is not None:
        require(not accessor.get("byteOffset") and len(inverse_binds) == doc["bufferViews"][bind_view]["byteLength"])
    if normal_morphs:
        # A worst-case dense normal basis is 12 bytes per exported vertex/target.
        # Check capacity for the spool, final GLB and companion ZIP before work.
        primitives = [prim for mesh in doc["meshes"] for prim in mesh["primitives"]]
        accessor_ids = {prim["attributes"]["POSITION"] for prim in primitives}
        upper = sum(doc["accessors"][i]["count"] for i in accessor_ids) * (1+len(primitives[0]["targets"])) * 12
        source_size = os.fstat(fp.fileno()).st_size
        require(pipe.plain_local(pipe.ROOT/"tmp", directory=True) and pipe.plain_local(pipe.ROOT/"exports", directory=True))
        if shutil.disk_usage(pipe.ROOT/"tmp").free < upper + 64*1024**2 or shutil.disk_usage(pipe.ROOT/"exports").free < 3*upper + 2*source_size + 128*1024**2:
            raise pipe.InputError("리깅 법선과 ZIP을 저장할 여유 공간을 확보해 주세요.")
    with (tempfile.TemporaryFile(dir=pipe.ROOT/"tmp") if normal_morphs else nullcontext()) as normals:
        ranges = append_morph_normals(fp, doc, origin, metadata, normals) if normal_morphs else compact_views(doc, metadata)
        doc["asset"].update(generator=GENERATOR, extras={
            "source": "Google GNM v4.0 " + metadata["mode"], "sourceURL": SOURCE,
            "changes": CHANGES, "notices": ["NOTICE.txt", APACHE, MIT],
        })
        if "adaptive" in metadata:
            doc["asset"]["extras"]["rigEngine"]="TENSORA Rig "+metadata["adaptive"]["version"]
        if normal_morphs:
            doc["asset"]["extras"]["morphNormals"] = "Native seam-aware unit-target deltas; combined morph/skin normals are additive approximations. Importer support varies."
        if motion:
            from . import expression_motion
            animation = expression_motion.append(doc, motion)
        header = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
        header += b" " * (-len(header) % 4)
        length = doc["buffers"][0]["byteLength"]
        yield struct.pack("<4sIII4s", b"glTF", 2, 28 + len(header) + length, len(header), b"JSON")
        yield header
        yield struct.pack("<I4s", length, b"BIN\0")
        for index, offset, size in ranges:
            if inverse_binds is not None and index == bind_view:
                yield inverse_binds
            else:
                fp.seek(origin + offset)
                remaining = size
                while remaining:
                    block = fp.read(min(1024**2, remaining))
                    require(block)
                    remaining -= len(block)
                    yield block
            yield bytes(-size % 4)
        if normal_morphs:
            normals.seek(0)
            while block := normals.read(1024**2):
                yield block
        if motion:
            yield animation

def notices(mode, normal_morphs=False):
    def text(name):
        path = pipe.ROOT / name
        require(pipe.plain_local(path) and path.stat().st_size <= 1024**2)
        return path.read_text(encoding="utf-8")

    apache = text(APACHE).encode()
    original = text("docs/dependencies-notices.txt")
    marker = "A portion of this repository, specifically the tongue animation meshes"
    _, found, tail = original.partition(marker)
    mit = ((found + tail).strip() + "\n").encode()
    require(hashlib.sha256(apache).hexdigest() == "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30")
    require(hashlib.sha256(mit).hexdigest() == "5c6feb419e58c201bda10c2e678ab05bb263b99b54f94469da9249d9d0295120")
    note = f"""{GENERATOR} | Rigged GLB
Google GNM v4.0 ({mode}), Copyright 2026 Google LLC.
The Google GNM components are licensed under Apache License 2.0. See {APACHE}.
Model reference: {SOURCE}
Upstream notices: {UPSTREAM}
Tongue animation meshes: Copyright (c) 2022 Salvador Medina. See {MIT}.

Changes made by Studio: {CHANGES}
The Studio editor is not included. Google does not sponsor or endorse this export.
Textures may contain identifiable images. Check permissions and textures before sharing.
The component notices do not grant rights to the input photos or a person's likeness.
"""
    if normal_morphs:
        note += "\nMorph NORMAL channels describe each unit morph before skinning; additive combinations are approximations. Importer support varies.\n"
    return {"NOTICE.txt": note.encode(), APACHE: apache, MIT: mit}


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def verify_bundle(path, name, size, digest, texts):
    try:
        with zipfile.ZipFile(path) as archive:
            require(sorted(archive.namelist()) == sorted([name, *texts]))
            for key, data in texts.items():
                require(archive.getinfo(key).file_size == len(data) and archive.read(key) == data)
            require(archive.getinfo(name).file_size == size)
            with archive.open(name) as model:
                require(hashlib.file_digest(model, "sha256").digest() == digest)
    except (zipfile.BadZipFile, RuntimeError, EOFError) as exc:
        raise pipe.InputError("기존 전달용 ZIP을 확인해 주세요.") from exc


def publish(src, dest):
    # Both paths use the export filesystem. Windows rename and POSIX link fail on collision.
    if os.name == "nt":
        os.rename(src, dest)
    else:
        os.link(src, dest)
        src.unlink()


def deliver(key, variant, action, mode, chunks, *, blend=False, motion=None, include_obj=False, normal_morphs=False, folder=None):
    if folder is None:
        out = pipe.ROOT / "exports"
        if action == "export":
            out.mkdir(exist_ok=True)
        require(pipe.plain_local(out, directory=True))
        regular = pipe.plain_local
    else:
        from . import export_folder
        out = export_folder.checked(folder)
        regular = export_folder.regular
    texts = notices(mode, normal_morphs)
    if include_obj:
        obj = pipe.display_file(key, 'model.obj')
        require(obj is not None and pipe.plain_local(obj) and obj.stat().st_size <= 64 * 1024**2)
        texts['model.obj'] = obj.read_bytes()
        texts['NOTICE.txt'] += b"model.obj is the static source mesh. Open the GLB for the pose and facial animation.\n"
    if motion in ('demo', 'speech'):
        from . import expression_motion
        texts['NOTICE.txt'] += ('\n'+expression_motion.library()[-1]+'\n').encode()
    if blend:
        texts["NOTICE.txt"] = (texts["NOTICE.txt"].replace(b"| Rigged GLB", b"| Blender project")
                               + b"Studio Look uses camera-relative materials and embedded images.\n")
    digest = hashlib.sha256()
    size = 0
    staging = tempfile.TemporaryDirectory(prefix=".rig-", dir=out) if action == "export" else nullcontext()
    with staging as folder:
        staged = Path(folder) / ("scene.blend" if blend else "model.glb") if folder else None
        with (staged.open("xb") if staged else nullcontext()) as stream:
            for block in chunks:
                digest.update(block)
                size += len(block)
                if stream:
                    stream.write(block)
        if staged:
            require(staged.stat().st_size == size and file_digest(staged) == digest.digest())
        name = f"GNM-{mode.title()}-Rig-{key[:8]}-{variant}-{digest.hexdigest()[:12]}.glb"
        if blend:
            name = f"TENSORA-{mode.title()}-Look-{key[:8]}-{variant}-{digest.hexdigest()[:12]}.blend"
        glb = out / name
        bundle = glb.with_suffix(".zip")
        if include_obj:
            tag = hashlib.sha256(texts['model.obj']).hexdigest()[:12]
            bundle = out / f"{glb.stem}-OBJ-{tag}.zip"
        for dest in (glb, bundle):
            require(dest.parent == out and (not os.path.lexists(dest) or regular(dest)))
        if action == "reveal" and not (glb.exists() and bundle.exists()):
            return None
        if glb.exists():
            require(file_digest(glb) == digest.digest())
        archive = bundle if not staged or bundle.exists() else Path(folder) / "delivery.zip"
        if archive != bundle:
            with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                with staged.open("rb") as source, z.open(name, "w") as entry:
                    shutil.copyfileobj(source, entry, 1024**2)
                for key_name, data in texts.items():
                    z.writestr(key_name, data)
        verify_bundle(archive, name, size, digest.digest(), texts)
        # A crash between renames leaves a complete, reusable bundle with its notices.
        if archive != bundle:
            publish(archive, bundle)
        if staged and not glb.exists():
            publish(staged, glb)
        require(regular(glb) and regular(bundle) and file_digest(glb) == digest.digest())
        return dict(file=name, path="exports/" + name, bytes=size,
                    bundle=dict(file=bundle.name, path="exports/" + bundle.name, bytes=bundle.stat().st_size))
