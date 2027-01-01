"""Local-only rig package. Rebuild disposable assets from completed meshes, never change the source job."""
import json, tempfile, threading, shutil, struct
from engine import rig_delivery
from pathlib import Path
import pipeline as pipe

lock=threading.Lock()
cache=None

def materialize(key,variant,*,adaptive=False,joints_only=False,a12=False,contour=100):
    global cache
    src=pipe.file_for(key,variant+'.glb')
    if src is None:return None
    mode=key if key in ('face','body') else pipe.records[key]['mode']
    adaptive=adaptive and mode=="body"
    if a12 and not adaptive:raise ValueError('A12-F requires the 108-joint body rig')
    # The corrective bank must be available on the first playback frame.
    joints_only=joints_only and mode=='body' and not a12
    stamp=(key,variant,adaptive,src.stat().st_size,src.stat().st_mtime_ns)
    if a12:stamp+=('native-shoulder',contour)
    # A full package can also serve a preview. A joint preview must never
    # reach exports, even after the Lab switch has been turned off.
    if cache and (cache[0]==stamp or (joints_only and cache[0]==stamp+('joints',))):
        return cache[2]
    if joints_only:stamp+=('joints',)
    from engine.rig import build
    tmp=pipe.ROOT/'tmp'
    if not pipe.plain_local(tmp,directory=True):raise pipe.InputError('내보내기 위치를 확인해 주세요.')
    if shutil.disk_usage(tmp).free < 600*1024**2:raise pipe.InputError('리깅 저장에 600MB 이상의 여유 공간이 필요합니다.')
    folder=tempfile.TemporaryDirectory(prefix='rig-',dir=tmp)
    try:
        path=Path(folder.name)/'rig.glb'
        if joints_only:
            build(src,path,mode,toes=bool(pipe.records.get(key,{}).get('surfaceStats')),
                  adaptive=adaptive,joints_only=True)
        elif a12:
            build(src,path,mode,toes=bool(pipe.records.get(key,{}).get('surfaceStats')),adaptive=True,a12=True,contour=contour)
        elif adaptive:
            build(src,path,mode,toes=bool(pipe.records.get(key,{}).get('surfaceStats')),adaptive=True)
        elif pipe.records.get(key,{}).get('surfaceStats'):
            build(src,path,mode,toes=True)
        else:
            build(src,path,mode)
    except Exception:
        folder.cleanup()
        raise
    if cache:cache[1].cleanup()
    cache=(stamp,folder,path)
    return path

def package(handler,key,variant,action,body):
    folder=getattr(handler,'model_folder',None)
    if not lock.acquire(blocking=False):raise pipe.Busy('리깅 준비 중입니다. 잠시 후 다시 시도해 주세요.')
    try:
        if action=='preview' and body:return handler.error(400)
        if action=='blend':
            from engine import studio_look
            executable=studio_look.installation()
        engine=handler.headers.get_all('X-Tensora-Rig',[]) if hasattr(handler,'headers') and hasattr(handler.headers,'get_all') else []
        if engine and engine!=['2.7.4']:return handler.error(400)
        preview=handler.headers.get_all('X-Tensora-Preview',[]) if hasattr(getattr(handler,'headers',None),'get_all') else []
        refit=handler.headers.get_all('X-Tensora-Refit',[]) if hasattr(getattr(handler,'headers',None),'get_all') else []
        contour=handler.headers.get_all('X-Tensora-Contour',[]) if hasattr(getattr(handler,'headers',None),'get_all') else []
        if contour and (not refit or len(contour)!=1 or contour[0] not in {str(i) for i in range(151)}):
            return handler.error(400)
        if preview and (preview!=['joints'] or action!='preview'):return handler.error(400)
        if refit:
            mode=key if key in ('face','body') else pipe.records.get(key,{}).get('mode')
            if refit!=['1'] or not engine or mode!='body':return handler.error(400)
            try:
                src=materialize(key,variant,adaptive=True,a12=True,**({'contour':int(contour[0])} if contour else {}))
            except (ValueError,RuntimeError):
                return handler.error(422,'이 체형은 안전하게 재적합할 수 없습니다. 기존 리그를 유지합니다.')
            except (ImportError,FileNotFoundError):
                return handler.error(503,'A12-F에 필요한 로컬 GNM 모듈과 원본 파일을 확인해 주세요.')
        elif preview:
            src=materialize(key,variant,adaptive=bool(engine),joints_only=True)
        else:
            src=materialize(key,variant,adaptive=True) if engine else materialize(key,variant)
        if not src:return handler.error(404)
        if action=='preview':return handler.file(src)
        with src.open('rb') as fp:
            doc, origin = rig_delivery.read_header(fp)
            changed = None
            export_stream = fp
            motion = None
            include_obj = False
            normal_morphs = False
            if body:
                try:
                    state=json.loads(body)
                    if not isinstance(state,dict):raise ValueError
                    normal_morphs=state.get('normalMorphs',False)
                    if type(normal_morphs) is not bool or (normal_morphs and action=='blend'):raise ValueError
                    if set(state)=={'normalMorphs'}:
                        state=None
                    if state is not None:
                        if 'motion' in state:
                            from engine.expression_motion import MODES
                            motion=state['motion']
                            if motion not in MODES:return handler.error(400)
                        include_obj=state.get('includeObj',False)
                        if type(include_obj) is not bool or (include_obj and (
                                not motion or variant!='model' or action=='blend')):
                            return handler.error(400)
                        allowed=lambda a,k,is_q: (type(a)==list and len(a)==k and all(type(x) in (float,int) and -4<=x<=4 for x in a)
                           and (not is_q or abs(sum(x*x for x in a)-1)<1e-4))
                        q=state['rotation'];v=state['weights'];joints=doc['skins'][0]['joints']
                        if not (type(q)==list and len(q)==len(joints) and all(allowed(row,4,True) for row in q)
                                and allowed(v,len(doc['meshes'][0]['weights']),False)):raise ValueError
                        if 'a13Surface' in state:
                            if not engine:raise ValueError
                            from engine.a13_surface import pose_view
                            export_stream = pose_view(fp, doc, origin, state['a13Surface'])
                except (ValueError,KeyError,TypeError,OverflowError,RecursionError):
                    return handler.error(400,'포즈 또는 표정 값이 잘못되었습니다.')
                if state is not None:
                    if motion=='pulse' and not any(v[:383]):return handler.error(400,'표정을 먼저 선택해 주세요.')
                    t=state.get('translation')
                    if t is not None:
                        if type(t)!=list or len(t)!=len(joints) or not all(allowed(row,3,False) for row in t):return handler.error(400)
                        for node,tr in zip(joints,t):doc['nodes'][node]['translation']=tr
                    for node,quat in zip(joints,q):doc['nodes'][node]['rotation']=quat
                    for mesh in doc['meshes']:mesh['weights']=v
                    md=doc['extras']['gnm']
                    end=md.get('adaptive',{}).get('a12',{}).get('start',len(v))
                    shape=v[md['expressionCount']:end-md.get('toeCount',0)]
                    if any(shape):
                        import numpy as np
                        basis_id = md['jointIdentity'] if md['mode']=='face' else md['fittedJointIdentity']
                        buf=doc['bufferViews'][basis_id]
                        fp.seek(origin+buf['byteOffset'])
                        basis=np.frombuffer(fp.read(buf['byteLength']),'<f4').reshape(len(shape),-1)
                        delta=(np.asarray(shape)@basis).reshape(-1,3)
                        if 'adaptive' in md:
                            from engine.adaptive_rig import bind_for_shape
                            centers=bind_for_shape(md['adaptive'],md['parents'],delta)
                        else:
                            centers=np.array(md['centers'])+delta
                        inv=np.tile(np.eye(4,dtype='<f4'),(len(joints),1,1))
                        inv[:,3,:3]=-centers[md['control']]
                        changed=inv.tobytes()
            mode = doc['extras']['gnm']['mode']
            chunks = rig_delivery.portable_chunks(export_stream, doc, origin, changed, motion, normal_morphs=normal_morphs)
            if action=='blend':
                from contextlib import closing
                with closing(studio_look.build(executable,chunks,int(handler.headers['X-Studio-Relief']))) as project:
                    result=rig_delivery.deliver(key,variant,'export',mode,project,blend=True,motion=motion,folder=folder)
            else:
                result = rig_delivery.deliver(key, variant, action, mode, chunks, motion=motion,
                                              include_obj=include_obj, normal_morphs=normal_morphs,folder=folder)
            if result is None:return handler.error(404)
            if action=='reveal':handler.server.reveal_exports()
            if folder is not None:result=handler.server.destinations.receipt(folder,result)
            return handler.reply(200,result)
    except (KeyError, IndexError, struct.error, ValueError) as exc:
        if isinstance(exc, pipe.InputError):
            raise
        raise pipe.InputError('리깅 파일의 구조를 확인해 주세요.') from exc
    finally:lock.release()


def native_a12(handler, body):
    """Serialized like rig export. Only local reference coordinates leave the solver."""
    import numpy as np
    try:
        cfg=json.loads(body)
        limits={'angle':180,'position':100,'strength':130,'carry':125,'contour':150}
        if (type(cfg) is not dict or set(cfg)!=set(limits)|{'plane','twist','target','sampled'}
                or cfg['plane'] not in ('flexion','abduction')
                or cfg['twist'] not in ('neutral','pronation','supination')
                or any(type(cfg[k]) is not int or not 0<=cfg[k]<=v for k,v in limits.items())
                or type(cfg['sampled']) is not bool or type(cfg['target']) is not str):
            return handler.error(400)
    except (ValueError,RecursionError):
        return handler.error(400)
    if not lock.acquire(blocking=False):
        raise pipe.Busy('리깅 준비 중입니다. 잠시 후 다시 시도해 주세요.')
    try:
        from engine.adaptive_rig import native_a12 as calculate
        from engine.rig import Pack,correspondence
        from engine.runtime import BODY
        candidate=None
        key=cfg.pop('target')
        refit=handler.headers.get_all('X-Tensora-Refit',[])
        if refit and (refit!=['1'] or key=='reference'):
            return handler.error(400)
        if key!='reference':
            if not pipe.VALID_ID.fullmatch(key):
                return handler.error(400)
            with pipe.LOCK:
                record=pipe.records.get(key,{})
                path=pipe.file_for(key,'model.glb')
                if not path or record.get('mode')!='body' or record.get('status')!='done':
                    return handler.error(404)
                pack=Pack(path)
            with np.load(BODY,allow_pickle=False) as ref:
                groups=dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
                vertices,_=correspondence(pack,'body',ref,groups)
                candidate=vertices,ref['triangles']
        try:
            tri,prev,cur=calculate(**cfg,candidate=candidate,refit=bool(refit))
        except (ValueError,RuntimeError,np.linalg.LinAlgError):
            if not refit:raise
            return handler.error(422,'이 체형은 안전하게 재적합할 수 없습니다. 기존 리그를 유지합니다.')
        raw=b''.join((tri.astype('<u2').tobytes(),prev.astype('<f4').tobytes(),cur.astype('<f4').tobytes()))
        return handler.reply(200,raw,'application/octet-stream')
    except (ValueError,IndexError,KeyError) as exc:
        if 'separate refit' in str(exc):
            return handler.error(422,'이 모델은 A12-F 기준 체형과 달라 별도 재적합이 필요합니다.')
        return handler.error(422,'A12-F 원본 체형 또는 보정 데이터가 일치하지 않습니다.')
    except (ImportError,FileNotFoundError):
        return handler.error(503,'A12-F에 필요한 로컬 GNM 모듈과 원본 파일을 확인해 주세요.')
    finally:
        lock.release()
