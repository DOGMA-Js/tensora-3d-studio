"""One bounded local job at a time. Work directories never come from a URL."""
import hashlib
import stat
import math
from contextlib import ExitStack, contextmanager
import tempfile
import os, io, json, time, re, uuid, sys, subprocess, threading, struct, signal, shutil
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError

from engine.runtime import ROOT, GNM_HOME, MODELS, BODY, HEAD, GLR, GMR, CAMERA_CM, CAMERA_RANGE, PORTRAIT_CACHE_VERSION
JOBS = ROOT / "jobs"
SAMPLES = ROOT / "samples"
LOCK = threading.RLock()
LIMIT = 16 * 1024**2
VALID_ID = re.compile(r"[0-9a-f]{32}")
ALLOWED = ("front.png","side.png","model.glb","model.obj","base.glb")+tuple(f"view{i}.png" for i in range(1,8))
HEAD_SLOTS = (0,2,4,6)
PROFILE_SIDES = ('auto','2','6')
SIDE_REASONS = frozenset((
    'missing_photo','invalid_input','not_found','low_confidence','invalid_estimates',
    'unstable_scale','wrong_view','uncertain_pose','cropped_features','uncertain_features',
    'camera_solve_failed','local_inference_unavailable',
))
ALLOWED += tuple(f"head{i}.png" for i in HEAD_SLOTS)
REUSE_PNG_SLOTS = frozenset(name for name in ALLOWED if name.endswith(".png"))
REUSE_PNG_LIMIT = 64 * 1024**2
DEFAULTS = {"views":[100,65,80,40,45,40,80,65],"nose":60,"jaw":50,"back":50,"texture":80}
def check_settings(options):
    if not isinstance(options,dict) or set(options)!=set(DEFAULTS) or not isinstance(options['views'],list) or len(options['views'])!=8 or options['views'][0]!=100:
        raise InputError("방향별 가중치를 확인해 주세요.")
    if not all(type(i) is int and 0<=i<=100 for i in [*options['views'],options['nose'],options['jaw'],options['back'],options['texture']]):
        raise InputError("가중치는 0~100 범위에서 설정해 주세요.")
    return options

active = None
process = None
records = {}
class InputError(ValueError): pass
class Busy(RuntimeError): pass

def normalize(blob):
    if not (0 < len(blob) <= LIMIT): raise InputError("사진 한 장의 용량은 16MB 이하여야 합니다.")
    try:
        with Image.open(io.BytesIO(blob),formats=("JPEG","PNG","WEBP")) as pic:
            w,h = pic.size
            if min(w,h)<192 or max(w,h)>10000 or w*h>26000000 or getattr(pic,"n_frames",1)>1:
                raise InputError("한 변이 192px 이상인 2,600만 화소 이하의 정지 사진을 사용해 주세요.")
            pic = ImageOps.exif_transpose(pic)
            pic.thumbnail((4096,4096),Image.Resampling.LANCZOS)
            if pic.has_transparency_data:
                layer=pic.convert('RGBA')
                white=Image.new('RGB',pic.size,'white')
                white.paste(layer,mask=layer.getchannel('A'))
                pic=white
            else: pic=pic.convert("RGB")
            pic.info.clear()
            return pic
    except InputError: raise
    except (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError, OverflowError,UnidentifiedImageError) as e:
        raise InputError("사진을 읽을 수 없습니다. JPG, PNG, WebP 파일을 확인해 주세요.") from e

def env(folder):
    tmp=folder/'tmp'
    tmp.mkdir(exist_ok=True)
    env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','SYSTEMDRIVE','COMSPEC','USERPROFILE','HOMEDRIVE','HOMEPATH','LOCALAPPDATA','APPDATA','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE','PATHEXT','ALLUSERSPROFILE','PROGRAMDATA','LANG','LC_ALL')}
    env.update(TMP=str(tmp),TEMP=str(tmp),TMPDIR=str(tmp),GNM_HOME=str(GNM_HOME),
       GNM_CACHE_DIR=str(MODELS),GNM_PREDICTION_CACHE_DIR=str(MODELS/'prediction'),
       MPLCONFIGDIR=str(tmp/'mpl'),XDG_CACHE_HOME=str(tmp/'cache'),HF_HOME=str(tmp/'hf'),
       PYTHONUTF8='1',PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',
       JAX_PLATFORMS='cpu',CUDA_VISIBLE_DEVICES='-1',OMP_NUM_THREADS='6',
       OPENBLAS_NUM_THREADS='4',TF_CPP_MIN_LOG_LEVEL='2')
    return env

def _local(path, *, directory=False):
    """Only plain files and directories under the exact job or sample ID."""
    try:
        parts=path.relative_to(ROOT).parts
        if not parts or parts[0] not in ("jobs","samples") or ".." in parts:return False
        if len(parts)>1:
            if parts[0]=="jobs" and not VALID_ID.fullmatch(parts[1]):return False
            if parts[0]=="samples" and parts[1] not in ("face","body"):return False
        return plain_local(path,directory=directory)
    except (OSError,ValueError,RuntimeError):
        return False

def plain_local(path, *, directory=False):
    """Reject linked files and redirected components below the trusted Studio root."""
    try:
        parts=path.relative_to(ROOT).parts
        if not parts or ".." in parts:return False
        current=ROOT
        for i,part in enumerate(parts):
            current=current/part
            info=current.lstat()
            # Windows junctions and other reparse points can look like directories.
            if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return False
            if i<len(parts)-1 or directory:
                if not stat.S_ISDIR(info.st_mode):return False
            elif not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:return False
        return current.resolve(strict=True)==path
    except (OSError,ValueError,RuntimeError):
        return False

def _checked_file(path):
    if not _local(path):raise ValueError("Invalid local file")
    return path

def _atomic_json(target, data):
    if os.path.lexists(target):_checked_file(target)
    tmp=target.with_name("state-"+uuid.uuid4().hex+".tmp")
    try:
        with tmp.open("x",encoding="utf-8") as stream:
            json.dump(data,stream,ensure_ascii=False,allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)

def persist(r):
    base=JOBS/r["id"]
    if not _local(base,directory=True):raise ValueError("Invalid job directory")
    _atomic_json(base/"state.json",r)

def _integer(v, minimum=0):
    if type(v) is not int or v<minimum:raise ValueError("Invalid integer")
    return v

def _item(values, index):
    index=_integer(index)
    if not isinstance(values,list) or index>=len(values):raise ValueError("Invalid reference")
    return values[index]

def _reject_constant(value):
    raise ValueError("Non-finite JSON")

def _validate_glb(path, triangles):
    """Validate the embedded, unskinned triangle GLB format written by Studio."""
    with _checked_file(path).open("rb") as stream:
        total=os.fstat(stream.fileno()).st_size
        magic,version,length=struct.unpack("<4sII",stream.read(12))
        if magic!=b"glTF" or version!=2 or total!=length:raise ValueError("GLB invalid")
        ln,typ=struct.unpack("<II",stream.read(8))
        if typ!=0x4e4f534a or not 0<ln<=8000000 or ln%4:raise ValueError("GLB header")
        doc=json.loads(stream.read(ln),parse_constant=_reject_constant)
        size,typ=struct.unpack("<II",stream.read(8))
        offset=stream.tell()
        if typ!=0x004e4942 or size%4 or offset+size!=total:raise ValueError("GLB binary chunk")
        if doc.get("asset",{}).get("version")!="2.0":raise ValueError("GLB asset")
        buffers=doc["buffers"]
        if len(buffers)!=1 or "uri" in buffers[0]:raise ValueError("External buffer")
        used=_integer(buffers[0]["byteLength"],1)
        if not 0<=size-used<=3:raise ValueError("Buffer size")
        views=doc["bufferViews"];accessors=doc["accessors"]
        for view in views:
            if _integer(view["buffer"])!=0:raise ValueError("Buffer index")
            begin=_integer(view.get("byteOffset",0));n=_integer(view["byteLength"])
            if begin+n>used:raise ValueError("Buffer range")
        for image in doc.get("images",[]):
            if "uri" in image:raise ValueError("External image")
            view=_item(views,image["bufferView"])
            if not view["byteLength"] or image.get("mimeType") not in ("image/png","image/jpeg","image/webp"):
                raise ValueError("Image view")
        decoded={}
        def accessor(index):
            if index in decoded:return decoded[index]
            a=_item(accessors,index)
            if "sparse" in a:raise ValueError("Unsupported sparse geometry")
            view=_item(views,a["bufferView"])
            width={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[a["type"]]
            code={5120:"b",5121:"B",5122:"h",5123:"H",5125:"I",5126:"f"}[a["componentType"]]
            fmt=struct.Struct("<"+code*width);count=_integer(a["count"])
            if count>20_000_000:raise ValueError("Accessor count")
            start=_integer(a.get("byteOffset",0));stride=_integer(view.get("byteStride",fmt.size),1)
            if stride<fmt.size or start%struct.calcsize(code) or stride%struct.calcsize(code):
                raise ValueError("Accessor alignment")
            end=start+((count-1)*stride+fmt.size if count else 0)
            if end>view["byteLength"] or end-start>256*1024**2:raise ValueError("Accessor range")
            stream.seek(offset+view.get("byteOffset",0)+start)
            block=stream.read(end-start)
            if len(block)!=end-start:raise ValueError("Truncated accessor")
            rows=(fmt.unpack_from(block,i*stride) for i in range(count))
            if code=="f":
                if any(not math.isfinite(v) for row in rows for v in row):raise ValueError("Non-finite geometry")
                maximum=None
            elif width==1:
                maximum=max((row[0] for row in rows),default=-1)
            else:maximum=None
            decoded[index]=(a,count,maximum)
            return decoded[index]
        # Inspect every accessor, then cross-check primitive indices and triangle counts.
        for index in range(len(accessors)):accessor(index)
        actual=0
        for mesh in doc.get("meshes",[]):
            for primitive in mesh["primitives"]:
                attrs=primitive["attributes"]
                pos,count,_=accessor(attrs["POSITION"])
                if pos["type"]!="VEC3" or pos["componentType"]!=5126:raise ValueError("Position format")
                for name,ref in attrs.items():
                    _,n,_=accessor(ref)
                    if n!=count:raise ValueError("Attribute count")
                if primitive.get("mode",4)!=4:raise ValueError("Non-triangle geometry")
                if "indices" in primitive:
                    a,n,maximum=accessor(primitive["indices"])
                    if a["type"]!="SCALAR" or a["componentType"] not in (5121,5123,5125) or maximum>=count:
                        raise ValueError("Invalid triangle indices")
                else:n=count
                if n%3:raise ValueError("Triangle count")
                actual+=n//3
        if not actual or actual!=triangles:raise ValueError("GLB triangle mismatch")

def _validate_obj(path, vertices, triangles):
    counts={"v":0,"vt":0,"vn":0,"f":0}
    refs={"v":0,"vt":0,"vn":0}
    with _checked_file(path).open("r",encoding="utf-8-sig") as stream:
        for line in stream:
            words=line.split("#",1)[0].split()
            if not words:continue
            tag,*args=words
            if tag in ("v","vt","vn"):
                if len(args) not in ((2,3) if tag=="vt" else (3,)) or not all(math.isfinite(float(v)) for v in args):
                    raise ValueError("Invalid OBJ coordinate")
                counts[tag]+=1
            elif tag=="f":
                if len(args)!=3:raise ValueError("Non-triangle OBJ")
                for arg in args:
                    parts=arg.split("/")
                    if len(parts)>3 or not parts[0]:raise ValueError("OBJ index format")
                    for key,part in zip(("v","vt","vn"),parts):
                        if not part:continue
                        index=int(part)
                        if index<=0:raise ValueError("OBJ index")
                        refs[key]=max(refs[key],index)
                counts["f"]+=1
            elif tag not in ("o","g","s"):
                raise ValueError("Unexpected OBJ record")
    if counts["v"]!=vertices or counts["f"]!=triangles or any(refs[k]>counts[k] for k in refs):
        raise ValueError("OBJ count mismatch")

def validate(base):
    stats=json.loads(_checked_file(base/"stats.json").read_text(encoding="utf-8-sig"),parse_constant=_reject_constant)
    vertices=_integer(stats["vertices"],1);triangles=_integer(stats["triangles"],1)
    _validate_glb(base/"model.glb",triangles)
    _validate_obj(base/"model.obj",vertices,triangles)
    result=dict(vertices=vertices,triangles=triangles,textured=bool(stats.get("textured")),note=str(stats.get("note") or "")[:200])
    if type(stats.get("chestApplied")) is bool:result["chestApplied"]=stats["chestApplied"]
    return result

def _validate_surface(base,record):
    if record.get('surfaceStats'):
        surface=record['surfaceStats']
        vertices=_integer(surface['vertices'],1)
        triangles=_integer(surface['triangles'],1)
        _validate_glb(base/'detail-model.glb',triangles)
        _validate_obj(base/'detail-model.obj',vertices,triangles)
        if record.get('compare'):
            _validate_glb(base/'detail-base.glb',triangles)
    if record.get('hairV10Stats'):
        hair=record['hairV10Stats']
        vertices=_integer(hair['vertices'],1)
        triangles=_integer(hair['triangles'],1)
        hair_tris=_integer(hair['hairTriangles'],1)
        _validate_glb(base/'hair-model.glb',triangles)
        _validate_obj(base/'hair-model.obj',vertices,triangles)
        _validate_glb(base/'hair-v10.glb',hair_tris)
        _checked_file(base/'hair-v10-curves.npz')

def _finish_surface(base,record):
    if record.get('limbPreset')=='sculpt-v2':
        from engine.forefoot import write_surfaces
        write_surfaces(base,record)
    if record.get('hairV10',{}).get('enabled') is True:
        from engine.hair_v10 import write_hair_surfaces
        with LOCK:
            if not record.get('cancelled') and record.get('status')=='running':
                record.update(progress=99,message='헤어 V10 물리 메시 생성 중')
        write_hair_surfaces(base,record)
    _validate_surface(base,record)

def _required_reports(record):
    names=[]
    if record.get("auto"):names.append("auto-report.json")
    if (record.get("combined") or record.get("portrait")) and (record.get("identity") or record.get("earDetail") or record.get("deferEars")):
        names.append("portrait-report.json" if record.get("portrait") else "body-views.json")
    return names


def _completion_files(base, record):
    names=["model.glb","model.obj","stats.json"]
    if record.get("compare"):names.append("base.glb")
    if ((record.get('editInfo') or {}).get('atlasV5') or {}).get('restHash'):
        names.append('atlas-rest.bin')
    if record.get('surfaceStats'):
        names.extend(['detail-model.glb','detail-model.obj'])
        if record.get('compare'):names.append('detail-base.glb')
    if record.get('hairV10Stats'):
        names.extend(['hair-model.glb','hair-model.obj','hair-v10.glb','hair-v10-curves.npz'])
    names.extend(_required_reports(record))
    if record.get('autoEarSides') and not record.get('editOf'):
        names.extend(('ear-before.glb','ear-before.obj'))
    if record.get('regionMaskVersion')==1:names.append('region-mask.png')
    if record.get('editOf') and record.get('revisionEvidence')==1:
        names.extend(name for name in sorted(REUSE_PNG_SLOTS) if _local(base/name))
        names.extend('head/'+f for f in ('front.png','view2.png','view4.png','view6.png') if _local(base/'head'/f))
    hashes={}
    for name in names:
        with _checked_file(base/name).open("rb") as stream:
            hashes[name]=hashlib.file_digest(stream,"sha256").hexdigest()
    return hashes

def _complete(base, record):
    """Commit provenance before state.json: only successful, validated engine runs get this marker."""
    _atomic_json(base/"completion.json",dict(version=1,record=record,hashes=_completion_files(base,record)))

def _recover(base, record):
    marker=json.loads(_checked_file(base/"completion.json").read_text("utf-8"),parse_constant=_reject_constant)
    done=marker["record"]
    if marker["version"]!=1 or done["status"]!="done" or any(done.get(k)!=record.get(k) for k in ("id","mode","created")):
        raise ValueError("Completion marker mismatch")
    if marker["hashes"]!=_completion_files(base,done):raise ValueError("Completion files changed")
    done["stats"].update(validate(base))
    _validate_surface(base,done)
    if done.get("compare"):_validate_glb(base/"base.glb",done["stats"]["triangles"])
    return done

def _history_folder(folder, record=None):
    """Validate the complete tree without following junctions or linked files."""
    if not VALID_ID.fullmatch(folder.name) or not plain_local(folder,directory=True):
        raise InputError("작업 저장 위치와 파일을 확인해 주세요.")
    state=folder/"state.json"
    if not plain_local(state):raise InputError("작업 저장 위치와 파일을 확인해 주세요.")
    saved=json.loads(state.read_text("utf-8"),parse_constant=_reject_constant)
    if (not isinstance(saved,dict) or saved.get("id")!=folder.name
            or saved.get("status") not in ("done","failed","cancelled")
            or saved.get("mode") not in ("face","body")
            or record is not None and (any(saved.get(k)!=record.get(k) for k in ("id","mode","created","editOf"))
                # restore() can downgrade a damaged model without changing its input history.
                or saved["status"]!=record.get("status") and (saved["status"],record.get("status"))!=("done","failed"))):
        raise InputError("작업 기록이 변경되었습니다. 다시 열어 주세요.")
    pending=[folder]
    while pending:
        with os.scandir(pending.pop()) as children:
            for entry in children:
                # Windows DirEntry.stat() reports st_nlink=0 even for plain files.
                info=os.lstat(entry.path)
                if getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise InputError("작업 저장 위치와 파일을 확인해 주세요.")
                if stat.S_ISDIR(info.st_mode):pending.append(entry.path)
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                    raise InputError("작업 저장 위치와 파일을 확인해 주세요.")


def _undo_history_move(batch):
    """Only unfinished batches are rolled back. Never replace an existing job."""
    if not plain_local(batch,directory=True):raise ValueError("Invalid recovery directory")
    for folder in batch.iterdir():
        _history_folder(folder)
        dest=JOBS/folder.name
        if os.path.lexists(dest):raise FileExistsError("Job already exists")
        folder.rename(dest)
    batch.rmdir()


def _recover_history_moves():
    trash=JOBS/".history-trash"
    if not plain_local(trash,directory=True):return
    for batch in trash.glob("*.pending"):
        if not VALID_ID.fullmatch(batch.stem):continue
        try:_undo_history_move(batch)
        except (OSError,ValueError,RecursionError):
            # Keep blocked recovery data intact. Do not follow redirects on startup.
            print("Could not restore an unfinished history move.",flush=True)


def delete_history(keys):
    """Move an explicit set of completed jobs to recoverable, non-routable storage."""
    if (not isinstance(keys,list) or not keys
            or any(not isinstance(key,str) or not VALID_ID.fullmatch(key) for key in keys)
            or len(keys)!=len(set(keys))):
        raise InputError("삭제할 작업을 다시 선택해 주세요.")
    selected=set(keys)
    with LOCK:
        if active:raise Busy("진행 중인 작업이 끝나면 다시 시도해 주세요.")
        if JOBS!=ROOT/"jobs" or not _local(JOBS,directory=True):
            raise InputError("작업 저장 위치와 파일을 확인해 주세요.")
        for key in keys:
            record=records.get(key)
            if not record or record.get("id")!=key:
                raise InputError("작업 기록이 변경되었습니다. 다시 열어 주세요.")
            if record.get("status") not in ("done","failed","cancelled"):
                raise Busy("진행 중인 작업이 끝나면 다시 시도해 주세요.")
        # Like _generation_source, carry the leaf's required reports through
        # the entire editOf chain. An intermediate revision may need fewer.
        checked=set()
        for key,child in records.items():
            if key in selected or not child.get("editOf"):continue
            required=tuple(_required_reports(child))
            while (key,required) not in checked:
                checked.add((key,required))
                parent=records[key].get("editOf")
                if not isinstance(parent,str) or parent not in records:break
                base=JOBS/key
                if _local(base/"completion.json") or (required and all(_local(base/name) for name in required)):break
                if parent in selected:
                    raise Busy("이전 사본에 필요한 원본입니다. 사본도 함께 선택해 주세요.")
                key=parent
        trash=JOBS/".history-trash"
        batch=trash/(uuid.uuid4().hex+".pending")
        try:
            for key in keys:_history_folder(JOBS/key,records[key])
            trash.mkdir(mode=0o700,exist_ok=True)
            if not plain_local(trash,directory=True):raise ValueError("Invalid recovery directory")
            batch.mkdir(mode=0o700)
            try:
                for key in keys:
                    source=JOBS/key
                    if (not _local(source,directory=True) or not plain_local(batch,directory=True)
                            or os.path.lexists(batch/key)):
                        raise ValueError("Invalid history move")
                    source.rename(batch/key)
                # A single directory rename commits the entire batch on this volume.
                batch.rename(batch.with_suffix(""))
            except (OSError,ValueError):
                _undo_history_move(batch)
                raise
        except InputError:raise
        except (OSError,ValueError,RecursionError) as exc:
            raise InputError("작업을 옮기지 못했습니다. 저장 위치와 파일을 확인해 주세요.") from exc
        for key in keys:del records[key]
        return dict(deleted=keys)


def restore():
    JOBS.mkdir(exist_ok=True)
    if not _local(JOBS,directory=True):raise ValueError("Invalid jobs directory")
    _recover_history_moves()
    for base in JOBS.iterdir():
        if not VALID_ID.fullmatch(base.name):continue
        try:
            state=_checked_file(base/"state.json")
            r=json.loads(state.read_text(encoding="utf-8"))
            if not isinstance(r,dict) or r.get("id")!=base.name or r.get("mode") not in ("face","body"):continue
            created=r.get("created")
            if type(created) not in (int,float) or not 0<=created<253402300800 or not math.isfinite(created):continue
            if r.get("status") not in ("running","done","failed","cancelled"):continue
            if r["status"]=="done":
                # Preserve the input history without offering a missing model for export.
                try:
                    stats=validate(base)
                    _validate_surface(base,r)
                    if not isinstance(r.get("stats"),dict):r["stats"]={}
                    r["stats"].update(stats)
                    r["compare"]=_local(base/"base.glb")
                    if r["compare"]:
                        try:_validate_glb(base/"base.glb",stats["triangles"])
                        except (OSError,ValueError,KeyError,TypeError,struct.error,AttributeError,RecursionError,OverflowError):
                            r["compare"]=False
                except (OSError,ValueError,KeyError,TypeError,struct.error,AttributeError,RecursionError,OverflowError):
                    r.update(status="failed",compare=False,message="저장된 메시 파일을 확인할 수 없습니다. 다시 생성해 주세요.")
            if r["status"]=="running":
                try:
                    r=_recover(base,r)
                except (OSError,ValueError,KeyError,TypeError,struct.error,AttributeError,RecursionError,OverflowError):
                    r.update(status="failed",message="실행기가 종료되어 작업이 중단됐습니다. 다시 생성해 주세요.")
                persist(r)
            records[r['id']]=r
        except (ValueError,KeyError,OSError,RecursionError):pass

def demos():
    out={}
    for mode in ("face","body"):
        base=SAMPLES/mode
        try: out[mode]={"views":[i for i in range(1,8) if _local(base/f"view{i}.png")],"id":mode,"mode":mode,"status":"done","side":_local(base/'side.png'),"stats":validate(base)}
        except (ValueError,KeyError,OSError,struct.error,TypeError,AttributeError,RecursionError,OverflowError):continue
        if mode=='face' and {2,4,6}.issubset(out[mode]['views']):
            info=json.loads(_checked_file(base/'stats.json').read_text(encoding='utf-8-sig'))
            if info.get('portrait') is True:
                out[mode].update(portrait=True,views=[2,4,6],identity=100,earDetail=True,profileSide='auto',auto=True)
                out[mode]['stats']['profileUsed']=info.get('profileUsed')
    return out

def snapshot():
    with LOCK:
        history=[v.copy() for v in sorted(records.values(),key=lambda x:x["created"],reverse=True)]
        return dict(jobs=history,active=active,demos=demos())

def file_for(key,name):
    if name not in ALLOWED or not isinstance(key,str):return
    with LOCK:
        if key in ("face","body"):
            if name.startswith("head"):return
            path=SAMPLES/key/name
        elif VALID_ID.fullmatch(key) and key in records:
            record=records[key]
            if record.get("id",key)!=key:return
            if (name.startswith("model.") or name=="base.glb") and record["status"]!="done":return
            if name=="base.glb" and record.get("compare") is False:return
            path=JOBS/key/name
            if name.startswith("head"):
                if not record.get("combined"):return
                path=JOBS/key/"head"/("front.png" if name=="head0.png" else "view"+name[4:])
        else:return
        if _local(path):return path

def display_file(key,name):
    # Calibration, sculpting and rig fitting keep reading the native GNM files.
    source=file_for(key,name)
    rec=records.get(key,{})
    if source and name in ('model.glb','model.obj') and rec.get('hairV10Stats'):
        return _checked_file(source.with_name('hair-'+name))
    if source and name in ('model.glb','model.obj','base.glb') and rec.get('surfaceStats'):
        return _checked_file(source.with_name('detail-'+name))
    return source

@contextmanager
def revision_workspace():
    """Stage under a valid, unpublished job ID. The parent has no state.json."""
    parent=JOBS/uuid.uuid4().hex
    if not _local(JOBS,directory=True):raise InputError('작업 저장 위치를 확인해 주세요.')
    parent.mkdir(mode=0o700)
    try:
        if not _local(parent,directory=True):raise InputError('사본 저장 위치를 확인해 주세요.')
        with tempfile.TemporaryDirectory(dir=parent,prefix='revision-') as tmp:
            yield Path(tmp)
    finally:
        if _local(parent,directory=True):parent.rmdir()


def _file_hash(path):
    with _checked_file(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def _generation_source(root, record):
    """Resolve an older sculpt copy only through matching mesh and photo links."""
    from engine.photo_hull import fingerprint
    required=_required_reports(record)
    current=record
    visited=set()
    mode=record['mode']
    while True:
        key=current['id']
        if key in visited:
            raise InputError('작업 이력이 순환합니다. 원본 이력을 확인해 주세요.')
        visited.add(key)
        if current.get('revisionEvidence')==1 and not _local(root/'completion.json'):
            raise InputError('작업 완료 기록이 없습니다. 원본을 확인해 주세요.')
        # Never reinterpret a broken committed copy as a legacy job.
        if os.path.lexists(root/'completion.json') or all(_local(root/name) for name in required):
            if os.path.lexists(root/'completion.json'):
                try:
                    verified=_recover(root,current)
                    if any(current.get(k)!=verified.get(k) for k in ('combined','portrait','auto','identity','earDetail',
                                                                     'distance','fitFov','portraitLab','editOf','regionMaskVersion','revisionEvidence')):
                        raise ValueError('Completion metadata mismatch')
                    portrait_lab=verified.get('portraitLab')
                    fit_fov=verified.get('fitFov')
                    photo_settings=root/'portrait.json'
                    if verified.get('portrait') or verified.get('combined'):
                        if portrait_lab or fit_fov is not None or _local(photo_settings):
                            options=json.loads(_checked_file(photo_settings).read_bytes())
                            if (options.get('fitFov')!=fit_fov or
                                    ((portrait_lab or fit_fov is not None) and (
                                        options.get('distance')!=verified.get('distance') or
                                        options.get('portraitLab')!=portrait_lab))):
                                raise ValueError('Portrait settings mismatch')
                    elif portrait_lab and json.loads(_checked_file(root/'lab-cornea.json').read_bytes()).get('enabled') is not True:
                        raise ValueError('Cornea settings mismatch')
                    if not all(_local(root/name) for name in required):
                        raise ValueError('Missing source reports')
                except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
                    raise InputError('작업 파일이 생성 기록과 다릅니다. 원본을 확인해 주세요.') from exc
            return root
        parent=current.get('editOf')
        if not isinstance(parent,str) or not VALID_ID.fullmatch(parent):
            raise InputError('생성 보고서를 찾지 못했습니다. 원본 작업을 복원한 뒤 다시 시도해 주세요.')
        with LOCK:
            prior=records.get(parent)
            if not prior or prior.get('id')!=parent or prior.get('status')!='done' or prior.get('mode')!=mode:
                raise InputError('이전 작업을 찾지 못했습니다. 원본 작업을 복원한 뒤 다시 시도해 주세요.')
            prior=prior.copy()
        previous=JOBS/parent
        if (not _local(root/'base.glb') or not _local(previous/'model.glb')
                or _file_hash(root/'base.glb')!=_file_hash(previous/'model.glb')
                or fingerprint(root,mode)!=fingerprint(previous,mode)):
            raise InputError('사본과 이전 작업의 모델 또는 사진이 다릅니다. 작업 이력을 확인해 주세요.')
        root,current=previous,prior


def stage_inputs(folder,record):
    """Copy actual inputs and generation evidence without modifying historical jobs."""
    key=record['id']
    root=SAMPLES/key if key in ('face','body') else JOBS/key
    evidence=_generation_source(root,record)
    for name in REUSE_PNG_SLOTS:
        original=file_for(key,name)
        if original is None:continue
        dst=folder/original.relative_to(root)
        dst.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(_checked_file(original),dst)
    for name in ('auto-report.json','body-views.json','portrait-report.json','portrait.json',
                 'auto.json','limb-texture.json','lab-hair-v10.json','skin-fill.json','chest.json','settings.json','lab-chest.json','lab-delight.json','lab-depth.json','lab-local-chest.json','lab-photo-curves.json','lab-bust-six.json','lab-cornea.json'):
        f=evidence/name
        if os.path.lexists(f):shutil.copyfile(_checked_file(f),folder/name)
    if record.get('combined') or record.get('portrait'):
        head=folder/'head' if record.get('combined') else folder
        source=evidence/'head' if record.get('combined') else evidence
        if (head/'front.png').is_file():
            lab = record.get('portraitLab')
            _reuse_fit(source,head,bytes.fromhex(_file_hash(head/'front.png')),
                       record.get('distance',CAMERA_CM),
                       camera_distance=isinstance(lab,dict) and lab.get('cameraDistance') is True,
                       fit_fov=record.get('fitFov'))
    pose=root/'rig-state-model.json'
    if os.path.lexists(pose):
        source=_checked_file(pose)
        if source.stat().st_size>65536:raise InputError('저장된 포즈를 확인해 주세요.')
        data=source.read_bytes()
        for variant in ('model','base'):
            (folder/f'rig-state-{variant}.json').write_bytes(data)


def stage_revision(folder, record, changes, revision, source_hash, *, manual=False, atlas_writer=None):
    """Prepare an unpublished mesh copy. The caller rechecks ownership before commit."""
    from engine import mesh_edit
    key=record['id']
    root=SAMPLES/key if key in ('face','body') else JOBS/key
    folder.mkdir()
    stage_inputs(folder,record)
    source=file_for(key,'model.glb')
    if not source or not (folder/'front.png').is_file():
        raise InputError('원본 메시와 입력 사진을 확인해 주세요.')
    base=folder/'base.glb'
    shutil.copyfile(source,base)
    with base.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=source_hash:
            raise Busy('원본이 변경되었습니다. 작업 기록에서 다시 열어 주세요.')
    # The staged base is an immutable copy but has no lineage yet. Resolve
    # photo calibration from the same registered job used to preview the edit.
    guided=any(k in mesh_edit.GUIDED for k in changes.get('values',changes))
    align_waist = manual and mesh_edit.align_hips(changes, record['mode'])
    origin={'guide_source':source} if guided or align_waist or record.get('regionPaint') else {}
    if record.get('pendingEars'):
        origin['pending_ears']=record['pendingEars']
    info=(atlas_writer(folder) if atlas_writer is not None else
          mesh_edit.write_copy(base,folder,record['mode'],changes,manual=manual,**origin))
    stats=dict(record['stats'])
    (folder/'stats.json').write_text(json.dumps(stats,ensure_ascii=False),encoding='utf8')
    new={k:record[k] for k in ('mode','combined','portrait','side','views','headViews','identity','earDetail',
                               'profileSide','distance','fitFov','portraitLab','headPitch','headOffset','textureMode','textureDistance','textureFov','settings','chest','skinFill','auto','photoPreset','skinGradient',
                               'handTexture','footTexture','limbShape','limbPreset','limbBuild','limbShapes','limbStrength','hairV10','chestLab','humanDelight','photoDepth','atlasPrefit','localChest','photoCurves','bustSix') if k in record}
    new.update(id=uuid.uuid4().hex,created=time.time(),status='done',progress=100,stats=stats,
               compare=True,editOf=key,editInfo=dict(changes=changes,revision=revision,**info))
    if manual:new['editInfo']['manual']=True
    if 'atlasV5' in info or record.get('atlasV5'):
        new['atlasV5']=info.get('atlasV5',record.get('atlasV5'))
    if record.get('deferEars'):
        new['deferEars']=True
        new['earHoldSides']=record.get('earHoldSides',record.get('pendingEars',[]))
        new['pendingEars']=[s for s in record.get('pendingEars',[]) if s not in info.get('projectedEars',[])]
    new['revisionEvidence']=1
    _finish_surface(folder,new)
    if record.get('regionPaint'):
        shutil.copyfile(_checked_file(root/'region-mask.png'),folder/'region-mask.png')
        new.update(regionPaint=True,regionMaskVersion=1)
    validate(folder)
    _complete(folder,new)
    _atomic_json(folder/'state.json',new)

    return new,info

def _reuse_fit(source,head,signature,distance=CAMERA_CM,*,camera_distance=False,fit_fov=None):
    # An older job may have been moved or replaced since restore().
    names=("fit.json","manifest.json","geometry.npz","source.png")
    try:
        if not all(_local(source/"fit"/k) for k in names):return False
        front=_checked_file(source/"front.png")
        if hashlib.sha256(front.read_bytes()).digest()!=signature:return False
        manifest=json.loads(_checked_file(source/"fit"/"manifest.json").read_bytes())
        # Old fits use a different camera model or lack a flag to identify it.
        if not isinstance(manifest,dict) or manifest.get("version")!=PORTRAIT_CACHE_VERSION:return False
        previous=manifest.get("distance")
        if (manifest.get("cameraDistance",False) is not camera_distance
                or type(previous) not in (int,float) or previous!=distance
                or manifest.get('fitFov')!=fit_fov):return False
        dest=head/"fit"
        dest.mkdir(exist_ok=True)
        if not _local(dest,directory=True):return False
        for k in names:
            with _checked_file(source/"fit"/k).open("rb") as src,(dest/k).open("xb") as out:
                shutil.copyfileobj(src,out)
        return True
    except (OSError,ValueError):return False

def load_reused_png(job_id, slot_name):
    """Safely load a previously normalized PNG from a verified local job or sample slot."""
    if not isinstance(slot_name, str) or slot_name not in REUSE_PNG_SLOTS:
        raise InputError("재사용할 사진 슬롯을 확인해 주세요.")
    path = file_for(job_id, slot_name)
    if path is None:
        raise InputError("재사용할 기존 작업 사진을 찾을 수 없습니다.")
    try:
        size = path.stat().st_size
        if not (0 < size <= REUSE_PNG_LIMIT):
            raise InputError("기존 작업 사진 크기를 확인할 수 없습니다.")
        with Image.open(path, formats=("PNG",)) as pic:
            w, h = pic.size
            if min(w, h) < 192 or max(w, h) > 4096 or w * h > 26000000 or getattr(pic, "n_frames", 1) > 1:
                raise InputError("기존 작업 사진 형식을 확인할 수 없습니다.")
            out = pic.convert("RGB")
            out.info.clear()
            return out
    except InputError:
        raise
    except (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError, OverflowError, UnidentifiedImageError) as e:
        raise InputError("기존 작업 사진을 읽을 수 없습니다. 사진을 다시 선택해 주세요.") from e

FOV_INPUT = r'[1-9][0-9]{0,2}(?:\.[0-9]{1,2})?'
DISTANCE_INPUT = r'[1-9][0-9]{1,3}(?:\.[0-9])?'


def cm_number(value):
    distance = float(value)
    return int(distance) if distance.is_integer() else distance


def check_camera_distance(mode, distance):
    if distance is not None and (mode not in ('portrait','combined') or
            type(distance) not in (int,float) or not CAMERA_RANGE[0] <= distance <= CAMERA_RANGE[1] or
            round(distance,1) != distance):
        raise InputError('촬영 거리는 20~1000cm 사이에서 0.1cm 단위로 설정해 주세요.')


def parse_camera_distance(mode, value):
    if value is None:
        return None
    if not re.fullmatch(DISTANCE_INPUT, value):
        raise InputError('촬영 거리는 소수점 첫째 자리까지 입력해 주세요.')
    distance = cm_number(value)
    check_camera_distance(mode, distance)
    return distance


def check_fit_fov(mode, fit_fov):
    if fit_fov is not None and (mode not in ('portrait','combined') or
            type(fit_fov) not in (int,float) or not 4 <= fit_fov <= 100 or round(fit_fov,2) != fit_fov):
        raise InputError('피팅 화각은 얼굴 또는 전신+얼굴에서 4~100° 사이의 숫자로 설정해 주세요.')


def parse_fit_fov(mode, value):
    if value is None:
        return None
    if not re.fullmatch(FOV_INPUT, value):
        raise InputError('피팅 화각은 소수점 둘째 자리까지 입력해 주세요.')
    fit_fov = float(value)
    check_fit_fov(mode, fit_fov)
    return fit_fov


def texture_options(mode, projection):
    if projection is None:
        return {}
    if mode in ('combined', 'portrait') and isinstance(projection, str):
        if projection == 'remove' and mode == 'combined':
            return dict(textureMode='remove')
        if re.fullmatch(rf'{DISTANCE_INPUT},{FOV_INPUT}', projection):
            distance_value, fov_value = projection.split(',')
            distance, fov = cm_number(distance_value), float(fov_value)
            if 40 <= distance <= 500 and 4 <= fov <= 100:
                return dict(textureMode='project', textureDistance=distance, textureFov=fov)
    raise InputError('텍스처 투영 설정을 확인해 주세요.')


def check_head_controls(mode, head_pitch, head_offset):
    if type(head_pitch) is not int or not -6 <= head_pitch <= 8:
        raise InputError('고개 각도는 -6~+8도 사이의 정수로 설정해 주세요.')
    if type(head_offset) is not int or not -15 <= head_offset <= 15:
        raise InputError('머리 앞뒤 위치는 -15~+15mm 사이의 정수로 설정해 주세요.')
    if mode != 'combined' and (head_pitch or head_offset):
        raise InputError('고개 각도와 머리 앞뒤 위치는 전신+얼굴에서만 설정할 수 있습니다.')

def create(mode,front,side,views=(),settings=None,auto=False,skin_fill=False,identity=None,ear_detail=False,profile_side=None,chest=None,reuse_job=None,reuse_slots=None,*,distance=None,view_shape=False,photo_blend=False,neck_tilt=False,clear_cornea=False,
           hand_texture="photo",foot_texture="photo",limb_shape=False,limb_build=None,photo_preset=0,skin_gradient=0,head_pitch=0,head_offset=0,texture_projection=None,fit_fov=None,
           axilla_guard=False,chest_lab_build=None,human_delight=False,delight_build=None,
           photo_depth=False,depth_build=None,defer_ears=False,auto_ears=False,atlas_prefit=False,atlas_build=None,
           hair_v10=False,hair_style="bob",hair_parting="part50",hair_color="brown",hair_quality="standard",hair_build=None):
    global active
    check_head_controls(mode,head_pitch,head_offset)
    check_fit_fov(mode,fit_fov)
    projection=texture_options(mode,texture_projection)
    if (type(atlas_prefit) is not bool or (not atlas_prefit and atlas_build is not None)
            or (atlas_prefit and (mode!='combined' or auto is not True
                or not isinstance(atlas_build,str) or not re.fullmatch('[a-f0-9]{8}',atlas_build)))):
        raise InputError('Shape Atlas V5는 전신+얼굴 자동 보정에서만 사용할 수 있습니다.')
    if type(hair_v10) is not bool or (not hair_v10 and hair_build is not None):
        raise InputError('헤어 V10 설정을 확인해 주세요.')
    hair_lab=None
    if hair_v10:
        from engine.hair_v10 import validate_options as validate_hair_options
        if mode not in ('combined','portrait'):
            raise InputError('헤어 V10 설정을 확인해 주세요.')
        if not isinstance(hair_build,str) or not re.fullmatch('[a-f0-9]{8}',hair_build):
            raise InputError('헤어 V10 설정을 확인해 주세요.')
        try:hair_style,hair_parting,hair_color,hair_quality=validate_hair_options(hair_style,hair_parting,hair_color,hair_quality)
        except ValueError as exc:raise InputError('헤어 V10 설정을 확인해 주세요.') from exc
        hair_lab=dict(enabled=True,style=hair_style,parting=hair_parting,color=hair_color,quality=hair_quality,build=hair_build)
    if type(auto_ears) is not bool or type(defer_ears) is not bool:
        raise InputError('귀 텍스처 대기 설정을 확인해 주세요.')
    defer_ears=defer_ears or auto_ears
    if defer_ears and mode not in ('combined','portrait'):
        raise InputError('귀 텍스처 대기 설정을 확인해 주세요.')
    if type(photo_depth) is not bool or (not photo_depth and depth_build is not None):
        raise InputError('다중 시점 깊이 추정 설정을 확인해 주세요.')
    if photo_depth:
        if mode!='combined' or auto is not True:
            raise InputError('다중 시점 깊이 추정은 전신+얼굴 자동 보정에서만 사용할 수 있습니다.')
        if not isinstance(depth_build,str) or not re.fullmatch('[a-f0-9]{8}',depth_build):
            raise InputError('다중 시점 깊이 추정 설정을 확인해 주세요.')
    if (type(human_delight) is not bool or (not human_delight and delight_build is not None)
            or (human_delight and (mode!='combined' or not isinstance(delight_build,str)
                                   or not re.fullmatch('[a-f0-9]{8}',delight_build)))):
        raise InputError('인체 디라이팅 설정을 확인해 주세요.')
    if type(axilla_guard) is not bool:
        raise InputError('상체 실험 설정을 확인해 주세요.')
    chest_lab=None
    if axilla_guard:
        if mode!='combined' or auto is not True:
            raise InputError('상체 실험은 전신+얼굴 자동 보정에서만 사용할 수 있습니다.')
        if not isinstance(chest_lab_build,str) or not re.fullmatch('[a-f0-9]{8}',chest_lab_build):
            raise InputError('상체 실험 설정을 확인해 주세요.')
        chest_lab=dict(axillaGuard=axilla_guard,build=chest_lab_build)
    elif chest_lab_build is not None:
        raise InputError('상체 실험 설정을 확인해 주세요.')
    reuse_slots = dict(reuse_slots) if reuse_slots else {}
    if reuse_slots:
        if not isinstance(reuse_job, str) or (reuse_job not in ("face", "body") and not VALID_ID.fullmatch(reuse_job)):
            raise InputError("재사용할 원본 작업을 확인할 수 없습니다.")
        if reuse_job not in ("face", "body"):
            with LOCK:
                if reuse_job not in records:
                    raise InputError("재사용할 원본 작업을 찾을 수 없습니다.")
        if not all(isinstance(k, str) and isinstance(v, str) and v in REUSE_PNG_SLOTS for k, v in reuse_slots.items()):
            raise InputError("재사용할 사진 슬롯을 확인해 주세요.")
    elif reuse_job is not None:
        raise InputError("재사용할 사진 슬롯을 확인해 주세요.")
    def has_input(blob, slot_key):
        return bool(blob) or (slot_key in reuse_slots)
    def load_input(blob, slot_key):
        if slot_key in reuse_slots:
            if blob:
                raise InputError("같은 슬롯에 신규 사진과 재사용을 동시에 지정할 수 없습니다.")
            return load_reused_png(reuse_job, reuse_slots[slot_key])
        return normalize(blob)
    portrait=mode=='portrait'
    camera_distance=distance is not None
    if camera_distance:
        check_camera_distance(mode,distance)
        distance=cm_number(distance)
    else:
        distance=CAMERA_CM
    if (any(type(value) is not bool for value in (view_shape,photo_blend,neck_tilt,clear_cornea))
            or ((view_shape or photo_blend or neck_tilt) and not portrait)
            or (clear_cornea and mode not in ('portrait','body'))):
        raise InputError('사진 복원 실험 설정을 확인해 주세요.')
    portrait_lab={key:True for key,enabled in (
        ('cameraDistance',camera_distance),('viewShape',view_shape),('photoBlend',photo_blend),
        ('neckTilt',neck_tilt),('clearCornea',clear_cornea)) if enabled}
    if identity is None:identity=100 if portrait else 0
    if type(skin_fill) is not bool or (skin_fill and mode in ('face','portrait')):raise InputError('전신 피부 채우기 설정을 확인해 주세요.')
    combined=mode=="combined"
    if (type(photo_preset) is not int or not 0<=photo_preset<=7 or
            type(skin_gradient) is not int or not 0<=skin_gradient<=100 or (skin_gradient and not photo_preset) or
            (not combined and photo_preset and not (portrait and photo_preset==4))):
        raise InputError('프리셋 텍스처 설정을 확인해 주세요.')
    if limb_build is not None and (not isinstance(limb_build,str) or not re.fullmatch('[a-f0-9]{8}',limb_build)
                                    or not combined or (hand_texture==foot_texture=='photo')):
        raise InputError('손발 텍스처 설정을 확인해 주세요.')
    if type(limb_shape) is not bool or (limb_shape and not combined) or any(
            k not in ('photo','male','female') for k in (hand_texture,foot_texture)) or (
            not combined and (hand_texture!='photo' or foot_texture!='photo')):
        raise InputError('손발 텍스처 설정을 확인해 주세요.')
    if chest is not None and (mode not in ('body','combined') or type(chest) is not int or not 0<=chest<=100):
        raise InputError('전신의 가슴 입체 보정률은 0~100 사이의 정수로 설정해 주세요.')
    if profile_side is not None and (not (combined or portrait) or profile_side not in PROFILE_SIDES):
        raise InputError('전신+얼굴의 형상 기준 측면을 확인해 주세요.')
    if (type(identity) is not int or not 0<=identity<=100 or type(ear_detail) is not bool
            or (not (combined or portrait) and (identity or ear_detail))):
        raise InputError('전신+얼굴의 형상 반영률과 귀 설정을 확인해 주세요.')
    if portrait:
        if side or 'side' in reuse_slots or settings is not None or len(views) not in (0,3):
            raise InputError('정면과 선택한 얼굴 방향을 확인해 주세요.')
        lateral,back,right=views or (None,None,None)
        has_left=has_input(lateral,'v0')
        has_right=has_input(right,'v2')
        if ear_detail and not (has_left and has_right):
            raise InputError('귀 정밀 보정에는 양쪽 측면 사진이 필요합니다.')
        if (profile_side=='2' and not has_left) or (profile_side=='6' and not has_right):
            raise InputError('선택한 기준 측면 사진이 없습니다.')
        views=(None,lateral,None,back,None,right,None)
        remapped={}
        if 'front' in reuse_slots:remapped['front']=reuse_slots['front']
        if 'v0' in reuse_slots:remapped['v1']=reuse_slots['v0']
        if 'v1' in reuse_slots:remapped['v3']=reuse_slots['v1']
        if 'v2' in reuse_slots:remapped['v5']=reuse_slots['v2']
        reuse_slots=remapped
        mode='face'
    heads={}
    if combined:
        if side or 'side' in reuse_slots or settings is not None or len(views)!=11 or not all(has_input(b,f'v{idx}') for idx,b in enumerate(views)):
            raise InputError("전신 8장과 얼굴 4장을 모두 넣어 주세요.")
        for offset,(i,blob) in enumerate(zip(HEAD_SLOTS,views[7:]),7):
            frame=load_input(blob,f'v{offset}')
            if i:frame.thumbnail((2048,2048),Image.Resampling.LANCZOS)
            heads[i]=frame
        views=views[:7]
        mode="body"
    has_side=has_input(side,'side')
    if mode not in ("face","body") or not has_input(front,'front') or (has_side and mode!="body"):raise InputError("입력 사진과 유형을 확인해 주세요.")
    with LOCK:
        if active:raise Busy("진행 중인 작업이 끝나면 다시 시도해 주세요.")
    if views and (has_side or len(views)!=7):raise InputError('사진 방향을 다시 확인해 주세요.')
    if mode=='body' and settings is not None:raise InputError('전신은 얼굴 가중치 설정을 사용하지 않습니다.')
    if not combined and len(front or b'')+len(side or b'')+sum(len(blob) for blob in views if blob)>4*LIMIT:
        raise InputError('사진은 합계 64MB 이내로 넣어 주세요.')
    if settings is not None:check_settings(settings)
    required=[BODY] if mode=="body" or portrait else []
    if mode=="face" or combined:
        required.append(HEAD)
        for checkpoint in (GLR/'edge_xxs', GLR/'vit_large', GMR):
            required.extend([checkpoint/'metadata.json', checkpoint/'model.tflite'])
    if not all(p.is_file() for p in required):
        raise InputError("Missing local GNM models. Run python setup_models.py and restart Studio.")
    img=load_input(front,'front')
    other=load_input(side,'side') if has_side else None
    extras={}
    for idx,(i,blob) in enumerate(enumerate(views,1)):
        if has_input(blob,f'v{idx}'):
            frame=load_input(blob,f'v{idx}')
            frame.thumbnail((2048,2048),Image.Resampling.LANCZOS)
            extras[i]=frame
    with LOCK, ExitStack() as preparation:
        if active:raise Busy("진행 중인 작업이 끝나면 다시 시도해 주세요.")
        if not _local(JOBS,directory=True):raise InputError("Invalid jobs directory")
        if shutil.disk_usage(JOBS).free < 2*1024**3:raise InputError("결과 드라이브에 2GB 이상 여유 공간이 필요합니다.")
        key=uuid.uuid4().hex
        folder=JOBS/key
        folder.mkdir()
        # Only this new, unpublished job is eligible for rollback.
        directory_stat=folder.stat()
        def discard_unpublished():
            if _local(folder,directory=True) and os.path.samestat(directory_stat,folder.stat()):
                shutil.rmtree(folder)
        preparation.callback(discard_unpublished)
        img.save(folder/"front.png",compress_level=2)
        if other:other.save(folder/"side.png",compress_level=2)
        r={'id':key,'mode':mode,'status':'running','side':bool(other),'created':time.time(),'progress':2,'message':'입력 사진 준비 중'}
        if combined:
            (folder/'head').mkdir()
            for i,frame in heads.items():
                frame.save(folder/'head'/('front.png' if i==0 else f'view{i}.png'),compress_level=2)
            r.update(combined=True,headViews=list(HEAD_SLOTS))
        if combined or portrait:
            options=dict(identity=identity,earDetail=ear_detail,profileSide='auto' if profile_side is None else profile_side,distance=distance)
            if portrait:r['portrait']=True
            options.update(projection)
            if combined:options.update(headPitch=head_pitch,headOffset=head_offset)
            if fit_fov is not None:options['fitFov']=fit_fov
            if portrait_lab:options['portraitLab']=portrait_lab
            if defer_ears:options['deferEars']=True
            if auto_ears:r['autoEars']=True
            options['photoPreset']=photo_preset
            options['skinGradient']=skin_gradient
            r.update(options)
            (folder/'portrait.json').write_text(json.dumps(options),encoding='utf-8')
            if hair_lab is not None:
                r['hairV10']=hair_lab
                _atomic_json(folder/'lab-hair-v10.json',hair_lab)
            # Only the frontal solve is invariant under ear/shape changes. The
            # worker validates the cache manifest again before using the fit.
            head=folder/'head' if combined else folder
            signature=hashlib.sha256((head/'front.png').read_bytes()).digest()
            for prev in reversed(list(records.values())):
                if (not (prev.get('combined') or prev.get('portrait') or prev['mode']=='face')
                        or prev['status']!='done' or not VALID_ID.fullmatch(prev['id'])):continue
                old=JOBS/prev['id']
                if prev.get('combined'):old=old/'head'
                if _reuse_fit(old,head,signature,distance,camera_distance=camera_distance,fit_fov=fit_fov):
                    if portrait:r['reused']=True
                    break
        if mode=='body':
            if clear_cornea and not combined:
                r['portraitLab']=portrait_lab
                _atomic_json(folder/'lab-cornea.json',dict(enabled=True))
            # The legacy chest adjustment is informational only in 1.2.
            # Keep the history field for older readers, but don't pass a
            # chest.json instruction to the engine, even from a stale tab.
            r['chest']=0
            if combined:
                if photo_depth:
                    r['photoDepth']=dict(enabled=True,build=depth_build)
                    _atomic_json(folder/'lab-depth.json',r['photoDepth'])
                if human_delight:
                    r['humanDelight']=dict(enabled=True,build=delight_build)
                    _atomic_json(folder/'lab-delight.json',r['humanDelight'])
                if chest_lab is not None:
                    r['chestLab']=chest_lab
                    _atomic_json(folder/'lab-chest.json',chest_lab)
                r.update(handTexture=hand_texture,footTexture=foot_texture,limbShape=limb_shape)
                if hand_texture!='photo' or foot_texture!='photo':
                    r.update(limbPreset='sculpt-v2',limbBuild=limb_build)
                    _atomic_json(folder/'limb-texture.json',dict(hands=hand_texture,feet=foot_texture,sculpt=limb_shape,
                                                                 preset='sculpt-v2'))
            r['skinFill']=skin_fill
            if skin_fill:
                (folder/'skin-fill.json').write_text(json.dumps({'enabled':True}),encoding='utf-8')
        r['auto']=auto
        if auto:
            auto_options = {'enabled':True}
            if atlas_prefit:
                auto_options['atlasPrefit'] = True
                r['atlasPrefit'] = dict(enabled=True, build=atlas_build)
            (folder/'auto.json').write_text(json.dumps(auto_options),encoding='utf-8')
        if views:
            for i,frame in extras.items():frame.save(folder/f"view{i}.png",compress_level=2)
            r['views']=list(extras)
        if mode=="face" and not portrait:
            if extras:
                settings=check_settings(settings or DEFAULTS)
                (folder/'settings.json').write_text(json.dumps(settings),encoding='utf-8')
                r['settings']=settings
            key_input=hashlib.sha256((folder/'front.png').read_bytes()).digest()
            for prev in [*reversed(list(records.values())),{'mode':'face','status':'done','id':'face'}]:
                if prev['mode']!='face' or prev['status']!='done':continue
                base=(SAMPLES if prev['id']=='face' else JOBS)/prev['id']
                if _reuse_fit(base,folder,key_input):
                    r['reused']=True
                    break
        persist(r)
        records[key]=r
        active=key
        try:
            threading.Thread(target=run,args=(key,),daemon=True).start()
        except Exception:
            active=None
            records.pop(key,None)
            raise
        preparation.pop_all()
        return r.copy()

def stop_tree(p):
    if not p or p.poll() is not None:return
    if os.name=='nt':
        try:
            subprocess.run([str(Path(os.environ['SYSTEMROOT'])/'System32/taskkill.exe'),'/T','/F','/PID',str(p.pid)],
              timeout=10,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError,subprocess.TimeoutExpired):pass
    else:
        try:os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError:pass
    if p.poll() is None:p.kill()

def cancel(key,timeout=False):
    with LOCK:
        if not active or key!=active:raise Busy("이미 종료된 작업입니다.")
        r=records[key]
        r.update(cancelled=True,message="작업 시간 초과" if timeout else "작업을 중지하는 중",timeout=timeout)
        p=process
    stop_tree(p)

def _extract_profile_sides(shape, selected):
    """Extract sanitized per-side (02/06) usage and skip reasons when recorded."""
    if not isinstance(shape, dict):
        return None
    profile = shape.get('profile') if isinstance(shape.get('profile'), dict) else {}
    raw_sides = profile.get('sides') if isinstance(profile.get('sides'), dict) else None
    detections = shape.get('detection') if isinstance(shape.get('detection'), dict) else None
    out = {}
    for slot in ('2', '6'):
        if raw_sides and isinstance(raw_sides.get(slot), dict):
            entry = raw_sides[slot]
            reason = entry.get('reason')
            out[slot] = dict(
                used=(selected == int(slot)),
                reason=reason if isinstance(reason, str) and reason in SIDE_REASONS else None,
            )
        elif detections and isinstance(detections.get(slot), dict):
            det = detections[slot]
            reason = det.get('reason')
            if not det.get('detected'):
                out[slot] = dict(
                    used=False,
                    reason=reason if isinstance(reason, str) and reason in SIDE_REASONS else 'not_found',
                )
            else:
                out[slot] = dict(
                    used=(selected == int(slot)),
                    reason='camera_solve_failed' if selected is None else None,
                )
    return out or None


def _auto_fit_ears(base, record, stats):
    """Finish the same photo fit used by Sculpt before publishing a new job."""
    from engine import mesh_edit, photo_hull
    import numpy as np
    import cv2

    pending=record['pendingEars']
    source=base/'model.glb'
    with LOCK:
        if record.get('cancelled'):return
        record.update(progress=99,message='뾰족한 귀를 사진에 맞추는 중')
    try:
        guide=photo_hull.get(source,record['mode'],trace_ears=True)
    except (ValueError,ArithmeticError,cv2.error):
        return  # No reliable alignment. Keep the manual fitting route.

    # Evaluate each side independently. One ear must not reduce the other
    # ear's displacement via the common orientation guard.
    eligible=[]
    for side in pending:
        key='guideEar'+side
        if key not in guide.controls:continue
        _,i,d,_,_=guide.controls[key]
        try:
            fitted,_=guide.deform(guide.v*.001,{key:100})
        except (ValueError,ArithmeticError):
            continue
        if np.linalg.norm(fitted[i]*1000-guide.v[i]-d)<=1.5:
            eligible.append(side)
    if not eligible:return

    # A joint fit normally needs only one bake. Retry individual ears only
    # if a side could not be sampled or the combined shape was constrained.
    attempts=[eligible]+([[s] for s in eligible] if len(eligible)>1 else [])
    with LOCK:
        if record.get('cancelled'):return
        record['message']='맞춘 귀에 텍스처를 입히는 중'
    for sides in attempts:
        if record.get('cancelled'):return
        changes=dict(values={'guideEar'+s:100 for s in sides},strokes=[],traceEars=True)
        with revision_workspace() as stage:
            try:
                info=mesh_edit.write_copy(source,stage,record['mode'],changes,
                                          manual=True,guide_source=source,pending_ears=sides)
            except (ValueError,ArithmeticError,cv2.error):
                continue
            if info.get('projectedEars')!=sides:continue
            _validate_glb(stage/'model.glb',stats['triangles'])
            _validate_obj(stage/'model.obj',stats['vertices'],stats['triangles'])
            # Existing base.glb is reserved for the independent body/face
            # auto-correction comparison. Keep it and the pre-fit pair intact.
            with LOCK:
                if record.get('cancelled'):return
                for extension in ('glb','obj'):
                    name='model.'+extension
                    original=base/('ear-before.'+extension)
                    if os.path.lexists(original):raise ValueError('Duplicate ear snapshot')
                    (base/name).rename(original)
                    (stage/name).rename(base/name)
                record.update(autoEarSides=list(sides),pendingEars=[s for s in pending if s not in sides])
            return


def run(key):
    global active,process
    r=records[key];base=JOBS/key
    err="메시를 만들지 못했습니다. 사진의 구도와 배경을 확인해 주세요."
    success=False
    def expiry():
        try:cancel(key,True)
        except Busy:pass
    timer=threading.Timer(1200,expiry);timer.daemon=True
    try:
        with LOCK:
            if r.get('cancelled'):return
            if not _local(base,directory=True):raise ValueError('Invalid job directory')
            script=ROOT/'engine'/('combined.py' if r.get('combined') else 'native_head/portrait.py' if r.get('portrait') else r['mode']+'.py')
            opts=({'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {'start_new_session':True})
            process=subprocess.Popen([sys.executable,'-u',str(script),str(base)],cwd=ROOT,stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',env=env(base),**opts)
            proc=process
        timer.start()
        with (base/'engine.log').open('x',encoding='utf-8') as log:
            for line in proc.stdout:
                # Do not store backend diagnostics, local paths, or tracebacks.
                if any(t in line for t in ('Traceback','/','\\')):continue
                if line.startswith(('PROGRESS ', 'ERROR ')) or re.fullmatch(r'[A-Za-z]+(?:Error|Exception)',line.strip()):
                    log.write(line[:240]);log.flush()
                msg=re.fullmatch(r'PROGRESS\s+(\d+)\s+(.+)',line.strip())
                if msg:
                    with LOCK:
                        if not r.get('cancelled'):
                            r.update(progress=min(99,max(r['progress'],int(msg[1]))),message=msg[2][:110])
                if line.startswith('ERROR '):err=line[6:].strip()[:160]
        if proc.wait()==0 and not r.get('cancelled'):
            data=validate(base)
            if r.get('deferEars'):
                source='portrait-report.json' if r.get('portrait') else 'body-views.json'
                body=json.loads(_checked_file(base/source).read_bytes())
                held=body.get('head',{}).get('pendingEars',[])
                if held not in ([],['L'],['R'],['L','R']):raise ValueError('Invalid ear hold')
                r['pendingEars']=held
                if held:r['earHoldSides']=held.copy()
            if (r.get('combined') or r.get('portrait')) and (r.get('identity') or r.get('earDetail')):
                report='portrait-report.json' if r.get('portrait') else 'body-views.json'
                shape=json.loads(_checked_file(base/report).read_bytes())['portraitShape']
                selected=shape['profile']['selected']
                if selected not in (None,2,6):raise ValueError('Invalid profile selection')
                data['profileUsed']=selected or 0
                sides_diag=_extract_profile_sides(shape,selected)
                if sides_diag:data['profileSides']=sides_diag
            r['compare']=_local(base/'base.glb')
            if r['compare']:_validate_glb(base/'base.glb',data['triangles'])
            if r.get("auto"):
                from review import ratings
                auto_report=json.loads(_checked_file(base/'auto-report.json').read_text('utf-8-sig'))
                r['autoReport']=ratings(auto_report)
                if r.get('atlasPrefit'):
                    fit=auto_report['atlasPrefit']
                    r['atlasPrefit'].update(status=fit['status'],moved=fit['moved'],
                                            beforePx=fit.get('beforePx'),afterPx=fit.get('afterPx'))
                if not r['compare'] or not r['autoReport']:raise ValueError("Missing auto report")
            if r.get('autoEars') and r.get('pendingEars'):
                _auto_fit_ears(base,r,data)
            _finish_surface(base,r)
            success=True
    except Exception as exc:
        stop_tree(process)
        if _local(base,directory=True):
            try:
                with (base/'diagnostic.txt').open('x',encoding='utf-8') as stream:
                    stream.write(type(exc).__name__)
            except OSError:pass
    finally:
        timer.cancel()
        with LOCK:
            r.update(elapsed=round(time.time()-r['created'],1))
            if r.get("cancelled"):r.update(status='failed' if r.get("timeout") else 'cancelled',message="20분이 지나 작업을 중단했습니다." if r.get("timeout") else "생성을 취소했습니다.")
            elif success:
                r.update(status='done',progress=100,stats=data,message="메시 생성 완료")
                try:_complete(base,r)
                except (OSError,ValueError,TypeError):
                    r.update(status='failed',message="완료 결과를 안전하게 기록하지 못했습니다.")
            else:r.update(status='failed',message=err)
            # Keep the job active until its final state is published. A reader
            # opening state.json early can prevent an atomic replace on Windows.
            try:
                persist(r)
            finally:
                active=process=None
