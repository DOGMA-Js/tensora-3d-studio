"""Non-destructive material and limb edits on completed native GNM meshes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import hashlib
import json
import os
import shutil

import cv2
import numpy as np

from . import atlas_v5_export as mesh, forefoot, region, rig
from .body import Photo, normals
from .bust_export import attr
from .limb_texture import LimbPresets, _load
from .runtime import BODY


def options(raw):
    if not isinstance(raw, dict):
        raise ValueError
    if raw == {'tool': 'delight'}:
        return raw
    if set(raw) != {'tool', 'hand', 'foot', 'shape'} or raw['tool'] != 'limbs':
        raise ValueError
    if type(raw['shape']) is not bool or any(raw[k] not in ('keep', 'male', 'female') for k in ('hand', 'foot')):
        raise ValueError
    if raw['hand'] == raw['foot'] == 'keep':
        raise ValueError
    return raw


def _locate(coords, faces):
    # The body preset uses the upper-left 2048 square of the native atlas.
    grid = np.full((2048,2048), -1, 'i')
    selected = np.flatnonzero(((coords >= -.51) & (coords < 2048)).all((1,2)))
    for i in selected:
        cv2.fillConvexPoly(grid, np.rint(coords[i] * 16).astype('i'), int(i), shift=4)
    def locate(indices):
        rows = np.flatnonzero(grid.ravel()[indices] >= 0)
        fi = grid.ravel()[indices[rows]]
        a,b,c = coords[fi].transpose(1,0,2)
        u,v = b-a,c-a
        q = np.column_stack(np.divmod(indices[rows],2048)[::-1]) - a
        det = u[:,0]*v[:,1]-u[:,1]*v[:,0]
        det[abs(det)<1e-7] = 1.
        x = (q[:,0]*v[:,1]-q[:,1]*v[:,0])/det
        y = (u[:,0]*q[:,1]-u[:,1]*q[:,0])/det
        weights = np.column_stack((1-x-y,x,y)).clip(0,1)
        return rows, faces[fi], weights / weights.sum(1,keepdims=True)
    return locate


def _paint(src, base, faces, record, opts, settings, image, uv, indices):
    hand,foot = (opts[k] if opts[k]!='keep' else 'photo' for k in ('hand','foot'))
    preset = LimbPresets(hand, foot, opts['shape'], preset='sculpt-v2')
    points = (base-[0,base[:,1].max(),0])*[1,-1,1]*1000./np.ptp(base[:,1])
    uvpx = uv*image.shape[1::-1]-.5
    coords = uvpx[indices]
    samples = np.zeros_like(base)
    x,y = np.rint(uvpx).astype(int).T
    samples[src] = image[y.clip(0,len(image)-1),x.clip(0,image.shape[1]-1)]
    tile = image[:2048,:2048].copy()
    preset.paint(tile,samples,points=points,locate=_locate(coords,src[indices]),
                 gradient=record.get('skinGradient',70))
    image[:2048,:2048] = tile
    preset.nail_tiles(image)
    old = record.get('limbShapes',{})
    previous = {}
    for part,key in [('hands','handTexture'),('feet','footTexture')]:
        previous[part] = old.get(part,record.get(key,'photo') if record.get('limbShape') else 'photo')
    vertices = base.copy()
    if opts['shape']:
        # Substitute, never add a second sculpt of the same limb.
        from .limb_texture import _sculpt
        for part,style in [('hands',hand),('feet',foot)]:
            prior = previous[part]
            if style == 'photo' or style == prior:
                continue
            data = preset.maps[part]
            if prior in ('male','female'):
                prev = _load(part,prior)
                amount = record.get('limbStrength',{}).get(part,1.)
                vertices,_ = _sculpt(vertices,faces,prev['ids'],-prev['delta'] * amount)
            vertices,strength = _sculpt(vertices,faces,data['ids'],data['delta'])
            if not strength:
                raise ValueError('Unsafe limb shape')
            previous[part] = style
            settings.setdefault('limbStrength',{})[part] = strength
    for part,key in [('hand','handTexture'),('foot','footTexture')]:
        if opts[part]!='keep':
            settings[key] = opts[part]
    settings.update(limbPreset='sculpt-v2',limbShapes=previous,
                    limbShape=any(s!='photo' for s in previous.values()))
    return vertices,region.encode(image)


def _lighting(folder, base, groups, faces, uv, indices, src, im):
    import pipeline as pipe
    from . import human_delight
    refs = {}
    for slot in range(8):
        name = 'front.png' if not slot else 'view%d.png'%slot
        path = folder/name
        if path.is_file():
            refs[slot] = Photo(pipe._checked_file(path),slot in (2,6),view=slot)
    views = json.loads(pipe._checked_file(folder/'body-views.json').read_bytes()).get('bodyCamera',{}).get('views',{})
    skin = src[indices]
    model = SimpleNamespace(tri=skin,groups=groups)
    data,report = human_delight.apply(model,base,normals(base,faces),refs,views,uv,indices,im)
    if not report.get('applied'):
        raise pipe.InputError('보정할 수 있는 피부 음영을 찾지 못했습니다.')
    return data


def build(source, record, opts, folder):
    pack,base,faces,src,pos = mesh._read(source.parent)
    prim = pack.doc['meshes'][0]['primitives'][0]
    uv = attr(pack,prim['attributes']['TEXCOORD_0'])
    indices = pack.read(prim['indices']).reshape(-1,3)
    raw = region.image_bytes(pack)
    settings = dict(record)
    settings['limbStrength'] = dict(record.get('limbStrength',{}))
    with np.load(BODY,allow_pickle=False) as ref:
        groups = dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
        if opts['tool']=='limbs':
            image = cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
            rig.require(image is not None and image.shape[0]>=2304 and image.shape[1]>=2048)
            vertices,png = _paint(src,base,faces,record,opts,settings,image,uv,indices)
        else:
            vertices = base
            png = _lighting(source.parent,base,groups,faces,uv,indices,src,raw)
            settings['humanDelight'] = dict(enabled=True,method='sculpt')
        rig.replace_image(pack,0,png)
        new,ids,n = mesh._changed(base,vertices,faces,src)
        native=folder/'model.glb'
        mesh._write_pack(pack,native,base,new,src,pos,ids,n)
        if forefoot.enabled(settings):
            display = rig.Pack(native)
            forefoot.install(display,new,ref,groups)
            display.save(folder/'detail-model.glb')
    if settings.get('hairV10',{}).get('enabled'):
        # Reuse the unchanged hairstyle while previewing a body-only edit.
        from . import hair_v10
        display=rig.Pack(folder/'detail-model.glb' if forefoot.enabled(settings) else native)
        import pipeline as pipe
        hair=rig.Pack(pipe._checked_file(source.parent/'hair-v10.glb'))
        part=hair.doc['meshes'][0]['primitives'][0]
        attrs=part['attributes']
        hair_v10.append_to_pack(display,dict(
            xyz=attr(hair,attrs['POSITION']),normal=attr(hair,attrs['NORMAL']),
            color=attr(hair,attrs['COLOR_0']),uv=attr(hair,attrs['TEXCOORD_0']),
            tri=attr(hair,part['indices']),quality=settings['hairV10'].get('quality','standard')))
        display.save(folder/'hair-model.glb')
    path = next(f for f in (folder/'hair-model.glb',folder/'detail-model.glb',native) if f.exists())
    return settings,native.read_bytes(),path.read_bytes(),new


def route(handler,pipe,key,action,length):
    server,h=handler.server,handler.headers
    if ('X-GNM-Client' in h or h.get_all('Origin')!=[server.origin]
            or len(h.get_all('Cookie',[]))!=1 or len(h.get_all('X-Studio-Key',[]))!=1
            or h.get_all('X-Studio-Finish')!=['1']):
        return handler.error(403)
    if not 0<length<=512:return handler.error(413)
    if h.get_content_type()!='application/json':return handler.error(415)
    try:
        data=json.loads(handler.rfile.read(length).decode('utf8'))
        token=data.pop('preview',None) if isinstance(data,dict) else None
        opts=options(data)
    except (TypeError,ValueError,RecursionError):
        return handler.error(422)
    if not server.features.permits(handler.path,h,tool=opts['tool']):
        return handler.error(409,'현재 구성에서 사용할 수 없는 보정 도구입니다.')
    if not server.sculpt_lock.acquire(timeout=.15):
        raise pipe.Busy('다른 조형을 처리하고 있습니다.')
    try:
        with pipe.LOCK:
            record=pipe.records.get(key)
            source=pipe.file_for(key,'model.glb')
            if not record or not source or record.get('status')!='done' or not record.get('combined'):
                return handler.error(422,'완료된 전신+얼굴 모델을 선택하세요.')
            if pipe.active:raise pipe.Busy('생성이 끝난 뒤 다시 시도하세요.')
            stamp=region.source_stamp(source,'body')
            digest=pipe._file_hash(source)
        def check():
            current=pipe.file_for(key,'model.glb')
            if (pipe.active or pipe.records.get(key) is not record or not current or
                    region.source_stamp(current,'body')!=stamp):
                raise pipe.Busy('원본이 변경되었습니다. 다시 열어 주세요.')
        revision=hashlib.sha256((key+stamp+json.dumps(opts,sort_keys=True)).encode()).hexdigest()
        if action=='preview':
            with TemporaryDirectory(dir=pipe.ROOT/'tmp',prefix='finish-') as temp:
                settings,native,shown,new=build(source,record,opts,Path(temp))
            with pipe.LOCK:
                check()
                if opts['tool']=='limbs':
                    settings['limbBuild']=server.build
                server.finish_preview=(revision,settings,native,new)
            return handler.reply(200,shown,'model/gltf-binary',{'X-Studio-Source':revision})
        cached=getattr(server,'finish_preview',None)
        if not cached or token!=revision or cached[0]!=revision:
            return handler.error(409,'미리보기를 다시 확인하세요.')
        _,settings,native,new=cached
        if shutil.disk_usage(pipe.JOBS).free<512*1024**2:raise pipe.Busy('저장 공간이 부족합니다.')
        with pipe.revision_workspace() as tmp:
            folder=tmp/'copy'
            def writer(staged):
                (staged/'model.glb').write_bytes(native)
                base,faces=mesh.load(source.parent)
                if np.array_equal(base,new):
                    shutil.copyfile(pipe._checked_file(source.parent/'model.obj'),staged/'model.obj')
                else:
                    mesh._write_obj(staged,staged/'model.obj',base,new,faces,False)
                return dict(bodyFinish=opts,textureChanged=True,moved=int(np.count_nonzero(np.any(base!=new,axis=1))))
            count=record.get('editInfo',{}).get('revision',0)+1
            copy,_=pipe.stage_revision(folder,settings,{},count,digest,manual=True,atlas_writer=writer)
            with pipe.LOCK:
                check()
                dest=pipe.JOBS/copy['id']
                if os.path.lexists(dest):raise pipe.Busy('저장할 수 없습니다.')
                folder.rename(dest)
                pipe.records[copy['id']]=copy
                server.finish_preview=None
            return handler.reply(201,copy)
    except (pipe.InputError,pipe.Busy):
        raise
    except (OSError,ValueError,KeyError,IndexError,ArithmeticError) as exc:
        raise pipe.InputError('이 모델에 보정을 적용할 수 없습니다.') from exc
    finally:
        server.sculpt_lock.release()
