"""Local, masked edits of the primary skin atlas. No changes to the mesh."""
from __future__ import annotations
from pathlib import Path
import base64,io,json,hashlib,uuid,time,shutil,os,tempfile
import numpy as np
import cv2
from PIL import Image
from . import rig,photo_hull
from .runtime import HEAD,BODY
from .photo_reproject import _uv_points,_sample

LIMIT=18*1024*1024
MAX_FACES=12000

def check(ok,msg='선택 범위와 사진을 확인해 주세요.'):
    if not ok: raise ValueError(msg)

def ramp(x,lo,hi):
    t=np.clip((x-lo)/(hi-lo),0,1)
    return t*t*(3-2*t)

def encode(im):
    ok,png=cv2.imencode('.png',im,[cv2.IMWRITE_PNG_COMPRESSION,3])
    check(ok)
    return png.tobytes()

def unpack_image(raw,mask=False):
    check(isinstance(raw,str) and len(raw)<LIMIT)
    try:
        payload=base64.b64decode(raw,validate=True)
        with Image.open(io.BytesIO(payload),formats=['PNG']) as im:
            check(1<=min(im.size) and max(im.size)<=2048 and getattr(im,'n_frames',1)==1)
            if mask:return np.array(im.convert('L'))
            check(min(im.size)>=96)
            return np.array(im.convert('RGB'))[:,:,::-1].copy()
    except (OSError,TypeError,Image.DecompressionBombError) as exc:
        raise ValueError('접사 또는 선택 마스크를 읽을 수 없습니다.') from exc

def block(pack,i):
    v=pack.doc['bufferViews'][i]
    start=v.get('byteOffset',0)
    return memoryview(pack.data)[start:start+v['byteLength']]

def image_bytes(pack):
    return bytes(block(pack,pack.doc['images'][0]['bufferView']))

def source_stamp(path,mode):
    import pipeline as pipe
    h=hashlib.sha256(pipe._file_hash(path).encode())
    h.update(photo_hull.fingerprint(path.parent,mode).encode())
    for n in ('region-mask.png','rig-state-model.json'):
        f=path.parent/n
        if os.path.lexists(f):h.update(n.encode()+pipe._file_hash(f).encode())
    return h.hexdigest()

def vector(a,n):
    check(type(a) is list and len(a)==n and all(type(x) in (int,float) and np.isfinite(x) and abs(x)<10 for x in a))
    return np.array(a,float)

def safe_percent(op,name,default):
    x=op.get(name,default)
    check(type(x) in (float,int) and 0<=x<=100)
    return x*.01

def known_sources(record):
    import pipeline as pipe
    key=record['id'];result={}
    for n in ['front.png',*[f'view{i}.png' for i in range(1,8)],*[f'head{i}.png' for i in (0,2,4,6)]]:
        path=pipe.file_for(key,n)
        if path:result[n]=path
    return result

def normal_field(v,t):
    p=v[t];cross=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
    unit=np.zeros_like(v)
    for i in range(3):np.add.at(unit,t[:,i],cross)
    return unit/np.maximum(np.linalg.norm(unit,axis=1,keepdims=True),1.e-10)

class Surface:
    def __init__(self,path,mode,display=None):
        self.pack=rig.Pack(path)
        self.mode=mode
        doc=self.pack.doc
        prim=doc['meshes'][0]['primitives'][0]
        mat=doc['materials'][prim.get('material',0)]['pbrMetallicRoughness']
        check(doc['textures'][mat['baseColorTexture']['index']]['source']==0)
        with np.load(BODY if mode=='body' else HEAD,allow_pickle=False) as ref:
            self.groups=dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
            v,self.maps=rig.correspondence(self.pack,mode,ref,self.groups)
            self.template=ref['template_vertex_positions'].astype(float)
        self.v=v.astype('f')*1000.
        self.index=prim['attributes']['POSITION']
        self.split=self.maps[self.index]
        # The display mesh can omit the forefoot and add a separate toe
        # primitive. Match the viewer's triangle IDs, keep native GNM indices
        # in the saved source, and reserve the toe UVs from painting.
        self.render=rig.Pack(display) if display and display!=path else self.pack
        visible=self.render.doc['meshes'][0]['primitives'][0]
        self.indices=self.render.read(visible['indices']).reshape(-1,3)
        if self.render is not self.pack:
            displayed=self.render.read(visible['attributes']['POSITION'])
            check(len(displayed)==len(self.split))
            self.v[self.split]=displayed*1000.
        self.faces=self.split[self.indices]
        self.norm=normal_field(self.v,self.faces)
        self.valid=self.groups['skin_exterior'][self.faces].all(1)
        self.center=self.v[self.faces].mean(1)
        self.height=float(np.ptp(self.v[:,1]))
        self.top=float(self.v[:,1].max())
        self.image=None
        self.uv_index=prim['attributes']['TEXCOORD_0']
        self.path=path
        self.cameras={}

    def presets(self):
        g=self.groups;t=self.faces;x,y,z=self.center.T
        head=g['head'][t].any(1) if self.mode=='body' else np.ones(len(t),bool)
        ear=g['ears'][t].any(1)
        eyes=self.v[g['eyes']].mean(0)
        sc=head&~ear&(y>eyes[1]-65)&(z<eyes[2]-15)&(abs(x)>25)
        opts={'earL':ear&(x>0),'earR':ear&(x<0),'scalpL':sc&(x>0),'scalpR':sc&(x<0)}
        if self.mode=='body':
            xn=x*1000/self.height;yn=(self.top-y)*1000/self.height;zn=z*1000/self.height
            tx,ty,tz=self.template[t].mean(1).T
            # Include the fold on the inner upper arm, but not the back or the torso center.
            ax=((abs(xn)>58)&(abs(xn)<172)&(yn>145)&(yn<288)&(zn>-60)&
                (abs(tx)<.256)&(tz>-.113)&(self.norm[t].mean(1)[:,2]>-.42))
            opts.update(axillaL=ax&(x>0),axillaR=ax&(x<0),axilla=ax)
        return {k:np.flatnonzero(v&self.valid).tolist() for k,v in opts.items()}

    def prepare(self):
        if self.image is not None:return
        png=image_bytes(self.pack);im=cv2.imdecode(np.frombuffer(png,'uint8'),cv2.IMREAD_COLOR)
        check(im is not None and min(im.shape[:2])>=128 and im.shape[0]*im.shape[1]<=26000000,
              '사진 텍스처가 있는 모델에서 사용하세요.')
        self.image=im
        self.height_px,self.width_px=im.shape[:2]
        a=self.pack.doc['accessors'][self.uv_index]
        check(a['componentType']==5126 and a['type']=='VEC2')
        uv=np.frombuffer(block(self.pack,a['bufferView']),'<f4',count=2*a['count'],offset=a.get('byteOffset',0)).reshape(-1,2).copy()
        self.uv=uv*np.array([self.width_px,self.height_px],dtype='f')-.5
        self.coords=self.uv[self.indices]
        self.extra=[]
        for part in self.render.doc['meshes'][0]['primitives'][1:]:
            mat=self.render.doc['materials'][part.get('material',0)]['pbrMetallicRoughness']
            tex=mat.get('baseColorTexture')
            if not tex or self.render.doc['textures'][tex['index']]['source']!=0:continue
            ua=self.render.doc['accessors'][part['attributes']['TEXCOORD_0']]
            uv2=np.frombuffer(block(self.render,ua['bufferView']),'<f4',count=2*ua['count'],offset=ua.get('byteOffset',0)).reshape(-1,2)
            self.extra.append(uv2[self.render.read(part['indices']).reshape(-1,3)]*[self.width_px,self.height_px]-.5)
        self.lo=self.coords.min(axis=1);self.hi=self.coords.max(axis=1)

    def sample(self,op):
        self.prepare()
        chosen=op.get('faces')
        check(type(chosen) is list and 0<len(chosen)<=MAX_FACES and
              all(type(i) is int and 0<=i<len(self.faces) for i in chosen),'수정할 피부 표면을 작은 구역으로 선택해 주세요.')
        mask=np.zeros(len(self.faces),bool);mask[chosen]=True;mask&=self.valid
        check(mask.any())
        ids=np.flatnonzero(mask)
        coords=self.coords[ids]
        low=np.maximum(0,np.floor(coords.min((0,1))).astype(int)-28)
        hi=np.minimum([self.width_px,self.height_px],np.ceil(coords.max((0,1))).astype(int)+29)
        w,h=hi-low
        check(0<w and 0<h and w*h<=20000000)
        grid=np.full((h,w),-1,'i')
        for i,t in enumerate(np.rint((coords-low)*16).astype('i')):
            cv2.fillConvexPoly(grid,t,i,shift=4)
        # Any unselected UV owner wins the boundary pixel. Other materials
        # sharing the same image take priority over the editable surface.
        def protect(uv):
            if not len(uv):return
            for t in np.rint((uv-low)*16).astype('i'):cv2.fillConvexPoly(grid,t,-1,shift=4)
        near=np.all((self.hi>=low)&(self.lo<hi),axis=1)
        protect(self.coords[near&~mask])
        for other in self.extra:protect(other)
        check(0<np.count_nonzero(grid>=0)<=1800000,'선택한 범위가 크거나 다른 UV와 겹칩니다. 범위를 좁혀 주세요.')
        (y,x),fi,bc=_uv_points((coords-low).astype('f'),grid,self.faces[ids])
        interp=lambda a:np.einsum('ij,ijk->ik',bc,a[fi])
        pos=interp(self.v);nm=interp(self.norm)
        nm/=np.maximum(np.linalg.norm(nm,axis=1,keepdims=True),1.e-8)
        return y+low[1],x+low[0],pos,nm,interp(self.template),grid,low,fi,bc

    def projection(self,name,sources,op):
        # Calibration and visibility are evaluated independently. A hand or ear
        # in the foreground must block more distant material on the same ray.
        extra=op.get('custom')
        pairs=op.get('pairs',[])
        check(type(pairs) is list and len(pairs) in (0,3),'사진과 모델에 대응점 세 쌍을 찍어 주세요.')
        if name=='custom':
            check(extra and pairs,'접사와 모델에 대응점 세 쌍이 필요합니다.')
            image=unpack_image(extra)
            fg=np.ones(image.shape[:2],np.uint8)
            margin=1.
        else:
            check(name in sources and not extra,'사용할 수 없는 사진입니다.')
            with Image.open(sources[name],formats=['PNG']) as f:
                check(90<=min(f.size) and max(f.size)<=4096)
                image=np.asarray(f.convert('RGB'))[:,:,::-1].copy()
            fg=None
        h,w=image.shape[:2]
        if pairs:
            direction=vector(op['direction'],3)
            check(abs(np.linalg.norm(direction)-1.)<.02)
            direction/=np.linalg.norm(direction)
            right=np.cross([0,1,0],direction)
            check(np.linalg.norm(right)>.02)
            right/=np.linalg.norm(right)
            flat=np.column_stack([self.v@right,self.v@np.cross(right,direction)])
            uv=[];anchors=[]
            for pair in pairs:
                vals=vector(pair,5)
                check(np.all((vals[3:]>=0)&(vals[3:]<=1)))
                uv.append(vals[3:]*[w-1,h-1])
                a=vals[:3]*1000
                check(np.min(np.linalg.norm(self.v-a,axis=1))<.05*self.height)
                anchors.append([a@right,a@np.cross(right,direction)])
            uv=np.asarray(uv,'f');anchors=np.asarray(anchors,'f')
            for points in (uv,anchors):
                mat=points[1:]-points[0]
                check(abs(np.linalg.det(mat))>.05*np.square(np.ptp(points,axis=0).max()),
                      '세 점을 삼각형으로 더 넓게 찍어 주세요.')
            aff=cv2.getAffineTransform(anchors,uv)
            M=aff[:,:2]
            check(np.linalg.det(M)>0 and np.linalg.cond(M)<6 and np.max(abs(M))<200,
                  '사진과 모델의 점 순서와 방향을 확인하세요.')
            xy=flat@M.T+aff[:,2]
            margin=1.
        else:
            head=name.startswith('head') or self.mode=='face'
            slot=0 if name=='front.png' else int(name[-5])
            region='head' if head else 'body'
            if region not in self.cameras:
                data={}
                for i in ((0,2,4,6) if head else range(8)):
                    fn=f'head{i}.png' if head and self.mode=='body' else ('front.png' if not i else f'view{i}.png')
                    if fn not in sources:continue
                    hit=photo_hull.read_photo(sources[fn])
                    if hit is not None:data[i]=hit
                self.cameras[region]=photo_hull.cameras(data,self.v,self.groups,region)
            cam=self.cameras[region].get(slot)
            check(cam is not None,'자동 정렬이 어렵습니다. 모델과 사진에 대응점 세 쌍을 찍어 주세요.')
            direction=np.array([cam.s,0.,cam.c])
            xy=np.column_stack(cam.px(*self.v.T))
            fg=cam.mask
            xy*=np.array([w/fg.shape[1],h/fg.shape[0]])
            margin=max(1.,min(h,w)/700.)
        if fg is None:
            fg=np.ones((h,w),np.uint8)
        elif fg.shape!=(h,w):fg=cv2.resize(fg,(w,h),interpolation=cv2.INTER_NEAREST)
        if op.get('mask'):
            painted=unpack_image(op['mask'],True)
            check(abs((painted.shape[1]/painted.shape[0])/(w/h)-1.)<.025,'사용 범위가 사진 비율과 다릅니다.')
            fg=fg*(cv2.resize(painted,(w,h),interpolation=cv2.INTER_NEAREST)>127)
        check(np.isfinite(xy).all() and np.max(np.abs(xy))<1e6)
        return image,xy.astype('f'),direction.astype('f'),fg,margin

    def donor(self,op,sources,fi,bc,pos,nm):
        image,xy,axis,fg,margin=self.projection(op['source'],sources,op)
        h,w=image.shape[:2]
        # Rasterize the full visible surface, including triangles outside
        # the selected set and the opposite side. Evaluate in source space.
        depth=self.v@axis
        mapped=np.einsum('ij,ijk->ik',bc,xy[fi]).astype('f')
        dot=nm@axis
        in_bounds=(mapped[:,0]>=1)&(mapped[:,0]<w-1)&(mapped[:,1]>=1)&(mapped[:,1]<h-1)
        mask=(_sample(fg.astype('f'),mapped)>.98)&in_bounds&(dot>.08)
        if not mask.any():return np.zeros((len(pos),3),'f'),np.zeros(len(pos),'f')
        zoom=min(1.,1600./max(w,h))
        hw=(int(h*zoom)+2,int(w*zoom)+2)
        depthmap=np.full(hw,-1e6,'f')
        face_xy=xy[self.faces]*zoom
        near=np.all(face_xy.max(1)>-1,axis=1)&np.all(face_xy.min(1)<np.array(hw[::-1]),axis=1)
        depth_tri=depth[self.faces[near]].mean(1)
        rows=np.rint(face_xy[near]*16).astype(np.int32)
        for j in np.argsort(depth_tri):
            cv2.fillConvexPoly(depthmap,rows[j],float(depth_tri[j]),shift=4)
        xx,yy=np.rint(mapped*zoom).astype(int).T
        dz=depthmap[yy.clip(0,hw[0]-1),xx.clip(0,hw[1]-1)]-pos@axis
        tol=5. if self.mode=='face' or op['source'].startswith('head') else 10.
        visible=mask&(dz<tol)&(dz>-1000.)
        weight=visible*ramp(dot,.08,.32)*(1-ramp(dz,tol*.5,tol))
        if not np.all(fg):
            distance=cv2.distanceTransform(fg.astype('uint8'),cv2.DIST_L2,3)
            weight*=ramp(_sample(distance,mapped),.5,2*margin)
        return _sample(image,mapped).astype('f'),weight

    def apply(self,op,sources):
        check(type(op) is dict)
        mode=op.get('mode')
        check(mode in ('photo','smooth','blend'))
        strength=safe_percent(op,'strength',100)
        border=safe_percent(op,'feather',35)
        match=safe_percent(op,'match',65)
        protect=op.get('protect',True)
        check(type(protect) is bool)
        iy,ix,pos,nm,rest,grid,low,fi,bc=self.sample(op)
        old=self.image[iy,ix].astype('f')
        y,x=iy-low[1],ix-low[0]
        edge=cv2.distanceTransform((grid>=0).astype('uint8'),cv2.DIST_L2,3)
        factor=ramp(edge[y,x],.25,1.+border*42.) if border else np.ones(len(y),'f')
        skin=np.ones(len(y),bool)
        if protect:
            # Avoid projecting dark clothes into skin (and vice versa).
            # Detect a garment only when two distinct colour classes are present.
            col=old.mean(1)
            bright=old[col>=np.percentile(col,60)]
            ref=np.median(bright,axis=0)
            relative=old/np.maximum(28.,col[:,None])
            refn=ref/max(28.,ref.mean())
            chroma=np.linalg.norm(relative-1.,axis=1)
            if np.linalg.norm(refn-1.)>.11:
                skin=(chroma>.31*np.linalg.norm(refn-1.))&(np.sum((relative-1.)*(refn-1.),1)>0.)
                skin&=(col>=max(16.,.18*ref.mean()))|((old[:,2]-old[:,0])>8.)
            else:
                skin=col>=.45*ref.mean()
        if op.get('zone')=='axilla' and self.mode=='body':
            # Smooth only the anterior folds and their immediate shoulders.
            ax=abs(pos[:,0])*1000/self.height
            drop=(self.top-pos[:,1])*1000/self.height
            factor*=ramp(ax,60,84)*(1-ramp(ax,136,171))*ramp(drop,146,179)*(1-ramp(drop,255,286))
            if protect:
                # Neutral fabric continues behind the axillary shadow.
                # A warm low-luminance fold is skin even when nearly black.
                warmth=old[:,2]-old[:,0]
                if ref[2]-ref[0]>28.:
                    skin=(warmth>np.maximum(5.,.135*old.mean(1)))|((drop<239.)&(warmth>1.))
                    # Suppress single-texel light flecks but not a garment boundary.
                    binary=np.zeros_like(grid,'uint8');binary[y,x]=skin
                    cover=cv2.morphologyEx(binary,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(11,11)))
                    skin|=(cover[y,x]>0)&(drop<241.)
                    factor*=1.-ramp(drop,229.,269.)*(1.-ramp(warmth,16.,58.))
        if protect:
            mask=np.zeros_like(grid,dtype='uint8');mask[y,x]=skin
            factor*=ramp(cv2.distanceTransform(mask,cv2.DIST_L2,3)[y,x],.1,11. if op.get("zone")=="axilla" else 3.5)
        if mode!='smooth':
            if op.get('source')=='best':
                check(not op.get('mask') and not op.get('custom') and not op.get('pairs'))
                rgb=np.zeros_like(old);q=np.zeros(len(old),'f')
                votes=np.zeros(len(old),'f')
                for name in ('view1.png','view7.png','front.png','view3.png','view5.png'):
                    if name not in sources:continue
                    try:col,support=self.donor(dict(source=name),sources,fi,bc,pos,nm)
                    except ValueError:continue
                    light=col.mean(1)
                    support*=ramp(light,24,70)*(1-ramp(light,235,252))
                    if protect and np.ptp(ref)>22.:support*=ramp(np.ptp(col,axis=1)/np.maximum(light,24),.10,.25)
                    rgb+=col*support[:,None]**2
                    votes+=support**2
                    q=np.maximum(q,support)
                rgb/=np.maximum(votes[:,None],1e-6)
            else:rgb,q=self.donor(op,sources,fi,bc,pos,nm)
            if protect:
                src=rgb.mean(1)
                q*=ramp(src,14.,33.)*(1-ramp(src,243.,253.))
                if np.ptp(ref)>22.:
                    q*=ramp(np.ptp(rgb,axis=1)/np.maximum(24.,src),.07,.20)
            reliable=(q>.35)&skin
            if reliable.sum()>12 and match:
                lit=reliable&(old.mean(1)>np.percentile(old[reliable].mean(1),35))
                if lit.sum()>=8:
                    shift=np.median(old[lit]-rgb[lit],axis=0).clip(-36.,36.)
                    rgb+=match*shift
        else:
            rgb=old.copy();q=np.zeros(len(old),'f')
        if mode!='photo':
            # A low-order skin-colour field, fitted independently on each
            # side, preserves broad tonal gradients and excludes cast shadows.
            smooth=old.copy()
            for side in (-1.,1.):
                take=(pos[:,0]*side>=0)&skin
                if not take.any():continue
                ref=old[take];light=ref.mean(1)
                select=take&(old.mean(1)>=np.percentile(light,53))&(old.mean(1)<=np.percentile(light,94))
                if select.sum()<10:select=take
                tone=np.median(old[select],axis=0)
                p=(pos-pos[select].mean(0))/max(10.,self.height*.08)
                A=np.c_[np.ones(len(p)),p]
                M=A[select]
                coeff=np.linalg.solve(M.T@M+np.eye(4)*(.085*len(M)),M.T@(old[select]-tone))
                smooth[take]=tone+(A[take]@coeff).clip(-14.,14.)
            if mode=='smooth':rgb=smooth
            else:
                detail=q*.42
                residual=detail[:,None]*np.clip(rgb-smooth,-24.,24.)
                # Diffuse only the photograph residual, and never let an
                # excluded pixel supply a color to the selected region.
                residual[~skin]=0
                field=np.zeros(grid.shape,'f')
                field[y,x]=skin
                denom=cv2.GaussianBlur(field,(0,0),3.6)[y,x]
                for i in range(3):
                    field[y,x]=residual[:,i]
                    residual[:,i]=cv2.GaussianBlur(field,(0,0),3.6)[y,x]/np.maximum(.15,denom)
                rgb=smooth+residual
        alpha=factor*strength
        if mode=='photo':alpha*=q
        result=np.rint(old+(rgb-old)*alpha[:,None]).clip(0,255).astype('uint8')
        changed=(alpha>0)&np.any(result!=old,axis=1)
        self.image[iy[changed],ix[changed]]=result[changed]
        actual=(q>.025)&(alpha>0)
        missed=(q<=.025)&skin&(factor>.05) if mode!='smooth' else np.zeros(len(iy),bool)
        return (iy,ix),changed,missed,dict(selected=len(iy),changed=int(changed.sum()),
              projected=int((actual&changed).sum()),estimated=int((changed&~actual).sum()),
              missing=int(missed.sum()),protected=int((~skin).sum()))

def paint(surface,ops,sources,base=None):
    check(type(ops) is list and 0<len(ops)<=10,'한 사본에서 최대 10회 적용할 수 있습니다.')
    surface.prepare()
    if base is None:
        original=surface.image.copy()
        missed=np.zeros(original.shape[:2],bool)
    else:
        # Always compare to the untouched source, including after a colour
        # change is reversed. Only unprojected pixels survive from the old mark.
        original=surface.image
        surface.image=base.decode(0)
        mark=base.decode(1)
        check(surface.image.shape==original.shape and mark.shape==original.shape[:2])
        missed=(mark==128)|(mark==192)
        del mark
    reports=[]
    for op in ops:
        coords,changed,holes,info=surface.apply(op,sources)
        missed[coords]=holes
        reports.append(info)
    affected=np.any(surface.image!=original,axis=2)
    # 255 = changed, 128 = visible selection lacking a source image sample.
    mark=np.zeros(affected.shape,np.uint8)
    mark[affected]=255
    mark[missed&~affected]=128
    mark[missed&affected]=192
    report=dict(steps=reports,changed=int(affected.sum()),missing=int(missed.sum()))
    return encode(surface.image),encode(mark),report,affected


# One bounded, process-local cache under the existing sculpt lock. No photo,
# paths or brush commands are retained. TemporaryFile is deleted on close.
HISTORY_BYTES=512*1024**2
HISTORY_FRAMES=32
HISTORY_IDLE=2*60*60

class _Frame:
    def __init__(self,scope,image,mark,report):
        import pipeline as pipe
        self.scope=scope
        self.size=len(image)+len(mark)
        self.split=len(image)
        self.report=report
        self.used=time.monotonic()
        check(pipe._local(pipe.JOBS,directory=True))
        check(shutil.disk_usage(pipe.JOBS).free>=self.size+512*1024**2,'임시 보정 공간이 부족합니다. 현재 결과를 저장해 주세요.')
        self.file=tempfile.TemporaryFile(dir=pipe.JOBS,prefix='region-')
        try:
            self.file.write(image)
            self.file.write(mark)
            self.file.flush()
        except OSError:
            self.file.close()
            raise

    def read(self,part):
        self.file.seek(self.split if part else 0)
        data=self.file.read(self.size-self.split if part else self.split)
        check(hashlib.sha256(data).hexdigest()==self.report['maskHash' if part else 'preview'],
              '임시 보정 결과가 변경되었습니다.')
        return data

    def decode(self,part):
        data=self.read(part)
        image=cv2.imdecode(np.frombuffer(data,'uint8'),0 if part else cv2.IMREAD_COLOR)
        check(image is not None)
        return image


def _release(frames,scope):
    for token,frame in list(frames.items()):
        if frame.scope==scope:
            frames.pop(token).file.close()


def _remember(frames,scope,keep,base,image,mark,report):
    # Keep the active base even under disk pressure. Never evict another
    # editor's live work. Sliders replace a provisional frame, not undo history.
    size=len(image)+len(mark)
    others=[f for f in frames.values() if f.scope!=scope]
    room=HISTORY_BYTES-size-sum(f.size for f in others)
    slots=min(HISTORY_FRAMES,128-len(others))-1
    retained=set()
    for token in [base,*reversed(keep)]:
        frame=frames.get(token)
        if frame is None or frame.scope!=scope or token in retained:continue
        if len(retained)>=slots or frame.size>room:break
        room-=frame.size
        retained.add(token)
    check(room>=0 and slots>=0 and (base is None or base in retained),
          '임시 보정 공간이 부족합니다. 다른 보정 창을 저장하고 닫아 주세요.')
    token=uuid.uuid4().hex
    report.update(checkpoint=token,maskHash=hashlib.sha256(mark).hexdigest())
    frame=_Frame(scope,image,mark,report)
    for old,previous in list(frames.items()):
        if previous.scope==scope and old not in retained:
            frames.pop(old).file.close()
    frames[token]=frame
    return dict(report,retained=sorted(retained))

def preserve_selection(source,pack):
    """Restore only prior painted pixels after a geometry edit rebakes the atlas."""
    import pipeline as pipe
    mask_path=pipe._checked_file(source.parent/'region-mask.png')
    mask=cv2.imdecode(np.frombuffer(mask_path.read_bytes(),'uint8'),0)
    before=cv2.imdecode(np.frombuffer(image_bytes(rig.Pack(source)),'uint8'),cv2.IMREAD_COLOR)
    after=cv2.imdecode(np.frombuffer(image_bytes(pack),'uint8'),cv2.IMREAD_COLOR)
    check(mask is not None and before is not None and after is not None and
          before.shape==after.shape and mask.shape==after.shape[:2],
          '보정 영역과 텍스처 크기가 일치하지 않습니다.')
    after[mask>0]=before[mask>0]
    rig.replace_image(pack,0,encode(after))


def save_copy(path,record,surface,encoded,report,affected,stamp):
    import pipeline as pipe
    mode=record['mode']
    check(report['changed']>0,'바뀐 색상이 없습니다. 선택 영역이나 사진 각도를 확인하세요.')
    check(shutil.disk_usage(pipe.JOBS).free>=512*1024**2,'저장 공간이 부족합니다.')
    key=record['id']
    with pipe.revision_workspace() as tmp:
        folder=tmp/'new'
        folder.mkdir()
        pipe.stage_inputs(folder,record)
        for name in ('model.obj','model.glb'):
            shutil.copyfile(pipe._checked_file(path.parent/name),folder/('base.glb' if name=='model.glb' else name))
        rig.replace_image(surface.pack,0,encoded)
        surface.pack.save(folder/'model.glb')
        old=path.parent/'region-mask.png'
        if record.get("regionPaint") or os.path.lexists(old):
            previous=cv2.imdecode(np.frombuffer(pipe._checked_file(old).read_bytes(),'uint8'),0)
            check(previous is not None and previous.shape==affected.shape)
            affected|=previous>0
        (folder/'region-mask.png').write_bytes(encode(affected.astype('uint8')*255))
        count=record.get('editInfo',{}).get('revision',0)
        count=count+1 if type(count) is int and count>=0 else 1
        new=dict(record)
        new.update(id=uuid.uuid4().hex,status='done',created=time.time(),progress=100,
                   regionPaint=True,regionMaskVersion=1,compare=True,editOf=key,elapsed=0,message='선택 영역 보정 사본',
                   editInfo=dict(manual=True,revision=count,changes={'surface':'patch'},
                                 textureChanged=True,moved=0,texels=report['changed']))
        new['stats']=dict(record['stats'])
        if 'applied' in report:new['editInfo']['regionSteps']=report['applied']
        new['stats']['note']=f"부분 텍스처 복원 · {report['changed']:,}픽셀. 원본 모양을 유지했습니다."
        pipe._atomic_json(folder/'stats.json',new['stats'])
        new['revisionEvidence']=1
        pipe.validate(folder)
        pipe._finish_surface(folder,new)
        pipe._complete(folder,new)
        pipe._atomic_json(folder/'state.json',new)
        with pipe.LOCK:
            live=pipe.file_for(key,'model.glb')
            if (pipe.active or not live or source_stamp(live,mode)!=stamp or
                    pipe._file_hash(folder/'base.glb')!=pipe._file_hash(live) or
                    photo_hull.fingerprint(folder,mode)!=photo_hull.fingerprint(live.parent,mode)):
                raise pipe.Busy('작업이 변경되어 저장하지 않았습니다. 다시 열어 주세요.')
            dest=pipe.JOBS/new['id']
            check(not os.path.lexists(dest) and new['id'] not in pipe.records)
            folder.rename(dest);pipe.records[new['id']]=new
        return new

def route(handler,key,action,length):
    import pipeline as pipe
    import struct
    s=handler.server;h=handler.headers
    if ('X-GNM-Client' in h or h.get_all('Origin')!=[s.origin] or len(h.get_all('Cookie',[]))!=1
            or len(h.get_all('X-Studio-Key',[]))!=1):return handler.error(403)
    if not 0<length<=LIMIT:return handler.error(413,'부분 보정 자료가 너무 큽니다. 한 번 저장한 뒤 계속하세요.')
    if h.get_content_type()!='application/json':return handler.error(415)
    if not s.sculpt_lock.acquire(False):raise pipe.Busy('다른 조형을 처리하고 있습니다.')
    try:
        raw=handler.rfile.read(length)
        if len(raw)!=length:return handler.error(400)
        try:request=json.loads(raw.decode('utf8'))
        except (ValueError,RecursionError):return handler.error(400)
        if not isinstance(request,dict):return handler.error(400)
        continuous=request.get('continuousRegionPaint',False)
        check(type(continuous) is bool)
        if continuous:
            editor=request.get('editor')
            check(isinstance(editor,str) and pipe.VALID_ID.fullmatch(editor))
            if not hasattr(s,'region_frames'):s.region_frames={}
            frames=s.region_frames
            if request.get('release') is True:
                check(action=='preview' and set(request)=={'continuousRegionPaint','editor','release'})
                _release(frames,(key,h.get('X-Studio-Source'),editor))
                return handler.reply(200,dict(released=True))
        with pipe.LOCK:
            record=pipe.records.get(key)
            source=pipe.file_for(key,'model.glb')
            if pipe.active:raise pipe.Busy('메시 생성이 끝나면 시도하세요.')
            if not source or not record or record['status']!='done':return handler.error(404)
            record=record.copy()
        stamp=source_stamp(source,record['mode'])
        if action!='catalog' and h.get_all('X-Studio-Source')!=[stamp]:return handler.error(409,'원본이나 사진이 바뀌었습니다.')
        surface=Surface(source,record['mode'],pipe.display_file(key,'model.glb'))
        sources=known_sources(record)
        if action=='catalog':
            surface.prepare()
            return handler.reply(200,dict(stamp=stamp,regions=surface.presets(),
                sources=list(sources),count=len(surface.faces),mode=record['mode']))
        ops=request.get('steps')
        if continuous:
            scope=(key,stamp,editor)
            base=request.get('base')
            keep=request.get('keep',[])
            check(base is None or isinstance(base,str) and pipe.VALID_ID.fullmatch(base))
            check(type(keep) is list and len(keep)<=HISTORY_FRAMES and
                  all(isinstance(k,str) and pipe.VALID_ID.fullmatch(k) for k in keep))
            check(type(ops) is list and len(ops)<=1 and (not ops or action=='preview'))
            now=time.monotonic()
            for expired in {f.scope for f in frames.values() if now-f.used>HISTORY_IDLE}:
                _release(frames,expired)
            parent=frames.get(base)
            if base is not None and (not parent or parent.scope!=scope):
                return handler.error(409,'이전 보정 결과를 찾을 수 없습니다. 작업 기록을 확인해 주세요.')
            for frame in frames.values():
                if frame.scope==scope:frame.used=now
            if ops:
                image,mark,report,affected=paint(surface,ops,sources,parent)
                report['applied']=1+(parent.report['applied'] if parent else 0)
            else:
                check(parent is not None)
                report=parent.report
                image=parent.read(0)
                if action=='preview':
                    mark=parent.read(1)
                else:
                    mask=parent.decode(1)
                    affected=(mask==255)|(mask==192)
                    del mask
        else:
            image,mark,report,affected=paint(surface,ops,sources)
        if source_stamp(source,record['mode'])!=stamp:return handler.error(409)
        if action=='preview':
            report['preview']=hashlib.sha256(image).hexdigest()
            if continuous and ops:
                report=_remember(frames,scope,keep,base,image,mark,report)
            meta=json.dumps(report).encode('utf8')
            body=struct.pack('<II',len(meta),len(image))+meta+image+mark
            return handler.reply(200,body,'application/octet-stream')
        if request.get('preview')!=hashlib.sha256(image).hexdigest():return handler.error(409,'미리보기와 다른 결과입니다. 다시 확인하세요.')
        saved=save_copy(source,record,surface,image,report,affected,stamp)
        if continuous:_release(frames,scope)
        return handler.reply(201,saved)
    except (pipe.Busy,pipe.InputError):raise
    except ValueError as exc:
        return handler.error(422,str(exc) if any('가'<=c<='힣' for c in str(exc)) else '선택 영역과 입력값을 확인하세요.')
    except (KeyError,TypeError,OverflowError,IndexError,OSError,cv2.error,RecursionError):
        return handler.error(422,'이미지와 모델의 선택 범위를 확인하세요.')
    finally:s.sculpt_lock.release()
