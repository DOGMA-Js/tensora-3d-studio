"""Rebake edited areas only. Preserve the native UVs, untouched materials and rig."""
import numpy as np
import cv2
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import spsolve
from .rig import require
from .photo_hull import _ramp


def _sample(image,xy):
    buf=np.zeros(((len(xy)+511)//512,512,2),'f')
    buf.reshape(-1,2)[:len(xy)]=xy
    arr=cv2.remap(image,buf,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    return arr.reshape((-1,)+image.shape[2:])[:len(xy)]


def _uv_points(coords,index,ids):
    # Evaluate the same surface samples on both sides of a UV seam.
    y,x=np.nonzero(index>=0)
    rows=index[y,x]
    p,b,c=coords[rows].transpose(1,0,2)
    b=b-p;c=c-p
    det=b[:,0]*c[:,1]-b[:,1]*c[:,0]
    det[abs(det)<1.e-8]=1
    r=np.column_stack([x,y])-p
    u=(r[:,0]*c[:,1]-r[:,1]*c[:,0])/det
    v=(b[:,0]*r[:,1]-b[:,1]*r[:,0])/det
    bary=np.column_stack([1-u-v,u,v]).clip(0,1).astype('f')
    bary/=bary.sum(1,keepdims=True)
    return (y,x),ids[rows],bary


def _ear_occlusion(guide,pos,values):
    # Side cameras can bake the silhouette of a long ear onto the cranium.
    # Only repair the scalp actually hidden by the edited ear in that view.
    ears=guide.g['ears'];tri=guide.tri
    x,y,z=pos.T
    mask=np.zeros(len(pos),bool)
    for sign,key in ((1,'guideEarL'),(-1,'guideEarR')):
        if not values.get(key):continue
        part=ears&(sign*x>0)
        faces=tri[part[tri].all(1)]
        if not len(faces):continue
        registration=getattr(guide,'ear_registration',{}).get(2 if sign>0 else 6)
        lo=pos[part,1:].min(0)-(24 if registration else 8)
        yz=np.rint((pos[:,1:]-lo)*2).astype('i')
        image=np.zeros((600,600),'uint8')
        for f in faces:cv2.fillConvexPoly(image,yz[f],1)
        if registration and key in guide.controls:
            # The source ear can sit higher than its fused 3D position.
            # Include that source footprint so no second helix is left on the scalp.
            _,peak,tip,field=registration
            offset=tip-(guide.v[peak]+guide.controls[key][2])[1:]
            source=yz+np.rint(2*field[:,None]*offset).astype('i')
            for f in faces:cv2.fillConvexPoly(image,source[f],1)
            image=cv2.dilate(image,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(39,39)))
        else:
            image=cv2.dilate(image,np.ones((17,17),'uint8'))
        a,b=yz.T
        inside=(a>=0)&(b>=0)&(a<600)&(b<600)
        inside[inside]=image[b[inside],a[inside]]>0
        mask |= inside&~ears&(x*sign>28)&(z<np.median(z[part])+(13 if registration else 5))&guide.g['skin_exterior']
    return mask


def _continue_scalp(v,tri,ghost,uv,remap,atlas,g):
    # Harmonic inpainting on the scalp graph. Do not copy pixels from the
    # ear itself or cross to unrelated UV islands when the scalp is hidden.
    samples=_sample(atlas,uv).astype(float)
    mass=np.bincount(remap,minlength=len(v))
    c=np.stack([np.bincount(remap,weights=s,minlength=len(v)) for s in samples.T],axis=1)
    c/=np.maximum(mass[:,None],1)
    ok=g['skin_exterior']&~g['ears']&(mass>0)
    p,q=tri.ravel(),tri[:,[1,2,0]].ravel()
    use=ok[p]&ok[q];p,q=p[use],q[use]
    w=1./np.maximum(np.linalg.norm(v[p]-v[q],axis=1),.3)
    adj=coo_matrix((w,(p,q)),shape=(len(v),len(v))).tocsr()
    adj=adj+adj.T
    hidden=np.flatnonzero(ghost&ok)
    if len(hidden):
        keep=np.flatnonzero(ok&~ghost)
        lhs=diags(np.asarray(adj.sum(1)).ravel()+1.e-5)-adj
        rhs=adj[hidden][:,keep]@c[keep]+1.e-5*c[hidden]
        c[hidden]=spsolve(lhs[hidden][:,hidden].tocsc(),rhs)
    return c.astype('f')


def _ear_depth(zbuf,projected,depth,faces):
    # Rasterize the actual surface depth at each sample, retaining nearer
    # occluders and leaving unrelated camera passes untouched.
    h,w=zbuf.shape
    for tri in faces:
        a,b,c=projected[tri]
        u,v=b-a,c-a
        det=u[0]*v[1]-u[1]*v[0]
        if abs(det)<1e-8:continue
        lo=np.maximum(np.ceil(projected[tri].min(0)).astype(int),0)
        hi=np.minimum(np.floor(projected[tri].max(0)).astype(int)+1,[w,h])
        if np.any(hi<=lo):continue
        x,y=lo
        dx=np.arange(x,hi[0])[None,:]-a[0]
        dy=np.arange(y,hi[1])[:,None]-a[1]
        s=(dx*v[1]-dy*v[0])/det
        t=(dy*u[0]-dx*u[1])/det
        first,second,third=depth[tri]
        z=first+s*(second-first)+t*(third-first)
        region=zbuf[y:hi[1],x:hi[0]]
        np.maximum(region,z,out=region,where=(s>=0)&(t>=0)&(s+t<=1))


def _rear_ear_uv(cam,guide,pos,projected,loc,side):
    """Align only the pinna to the visible ear strip in the back photograph.

    Keep the original projection for the depth test. Match rows from tip to
    lobe, then map across each row between the helix and the attachment.
    """
    sign=1 if side=='L' else -1
    part=guide.g['ears']&(pos[:,0]*sign>0)
    faces=guide.tri[part[guide.tri].all(1)]
    if not len(faces):return loc
    h,w=cam.mask.shape
    projected_mask=np.zeros((h,w),np.uint8)
    screen=np.rint(projected*16).astype(np.int32)
    for t in faces:cv2.fillConvexPoly(projected_mask,screen[t],1,shift=4)
    # In this oriented crop the outside edge is at column zero.
    centre=int(round(cam.origin))
    if not 0<centre<w:return loc
    def half(mask):
        return mask[:,:centre] if sign==1 else mask[:,centre+1:][:,::-1]
    face=half(cam.mask)
    ear=half(projected_mask)
    visible=np.flatnonzero(ear.any(axis=1))
    if len(visible)<10:return loc
    y0,y1=visible[[0,-1]]
    scale=cam.scale
    outer=np.argmax(face,axis=1).astype(float)
    outer[~face.any(axis=1)]=face.shape[1]
    tip_rows=np.arange(max(0,y0-round(15*scale)),min(h,y0+round(16*scale)))
    if not len(tip_rows):return loc
    tip=tip_rows[outer[tip_rows].argmin()]
    crown=outer[max(0,tip-round(20*scale)):max(0,tip-round(3*scale))]
    if not len(crown) or np.median(crown)-outer[tip]<6*scale:return loc
    # A lobe generally ends in a sharp inward jump followed by the neck.
    band=np.arange(max(tip+10,y1-round(19*scale)),min(h-1,y1+round(17*scale)))
    if not len(band):return loc
    bottom=band[np.argmax(np.diff(outer)[band])]
    if outer[bottom+1]-outer[bottom]<.9*scale:bottom=y1
    if bottom<=tip+10:return loc
    y=np.arange(h)
    first=ear.argmax(1)
    last=ear.shape[1]-1-ear[:,::-1].argmax(1)
    # Small soft margins keep the white background and the scalp out of the ear.
    inner=np.minimum(np.interp(y,[tip,tip+.30*(bottom-tip),bottom],
                     [outer[tip],np.median(crown),outer[bottom]+2.*scale]),
                     face.shape[1]-1)
    gap=(face==0)&(np.arange(face.shape[1])[None,:]>outer[:,None])
    inner=np.where(gap.any(1),np.minimum(inner,gap.argmax(1)-1),inner)
    x=loc[:,0] if sign==1 else w-1-loc[:,0]
    t=loc[:,1]
    start=np.interp(t,y,first)
    end=np.interp(t,y,last)
    rel=np.clip((x-start)/np.maximum(1.,end-start),.02,.98)
    sy=np.interp(t,[y0,y1],[tip+1.2*scale,bottom-1.8*scale])
    outside=np.interp(sy,y,outer)
    span=np.maximum(0.,np.interp(sy,y,inner)-outside)
    edge=np.minimum(1.25*scale,.21*span)
    sx=outside+edge+rel*(span-2.*edge)
    mapped=np.column_stack([sx if sign==1 else w-1-sx,sy]).astype('f')
    mapped[span<2.]=loc[span<2.]
    return mapped


def _bake_part(atlas,uv,ids,guide,pos,norm,tag,amount,ghost,*,ear_side=None):
    active=amount[ids].max(1)>.001
    if not np.any(active):return 0
    index=np.full(atlas.shape[:2],-1,'i')
    spl,coords=ids[active],uv[active]
    for j,t in enumerate(np.rint(coords*16).astype('i')):
        cv2.fillConvexPoly(index,t,j,shift=4)
    dst,faces,b=_uv_points(coords,index,spl)
    if not len(faces):return 0
    def interp(arr):return np.einsum('ij,ij...->i...',b,arr[faces])
    p=interp(pos);n=interp(norm);alpha=interp(amount)
    weights=np.zeros(len(p),'f')
    accum=np.zeros_like(p,dtype='f')
    ear=interp(guide.g['ears'].astype('f'))
    for k,cam in guide.views[tag].items():
        if k%2:continue
        if ear_side and k in (2,6) and (k==2)!=(ear_side=='L'):continue
        mask=cam.mask
        # Only registered pixels facing this camera, with a real foreground margin.
        normal=n[:,0]*cam.s+n[:,2]*cam.c
        rows=np.flatnonzero(normal>.10)
        if not len(rows):continue
        loc=np.stack(cam.px(*p[rows].T),1)
        registration=getattr(guide,'ear_registration',{}).get(k) if tag=='head' else None
        shift=None
        if registration is not None:
            key,peak,tip,field=registration
            # The full ear target can land at a different image height in
            # this profile. Warp only its UV sampling and corresponding z test.
            if key in guide.controls:
                target=guide.v[peak]+guide.controls[key][2]
                correction=np.asarray(cam.px(0,*tip))-cam.px(*target)
                shift=field[:,None]*correction
                loc+=interp(shift)[rows]
        h,w=mask.shape
        inside=(loc[:,0]>=1)&(loc[:,0]<w-1)&(loc[:,1]>=1)&(loc[:,1]<h-1)
        rows,loc=rows[inside],loc[inside]
        if not len(rows):continue
        margin=_sample(cv2.distanceTransform(mask,cv2.DIST_L2,5),loc)
        weight=_ramp(margin,1.,3.5)*normal[rows]**3
        projected=np.stack(cam.px(*pos.T),1)
        if shift is not None:projected+=shift
        depth=pos[:,0]*cam.s+pos[:,2]*cam.c
        tris=guide.tri
        exterior=guide.g['skin_exterior'][tris].all(1)
        if tag=='head':exterior&=(pos[tris,1].min(1)>cam.height-300.)
        tris=tris[exterior]
        # Long oblique ear triangles span many millimetres of depth.
        # Their mean depth incorrectly hides the far end of the same surface.
        precise=bool(ear_side)
        if precise:
            pinna=guide.g['ears'][tris].any(1)
            slope_faces=tris[pinna]
            tris=tris[~pinna]
        z=depth[tris].mean(1);screen=np.rint(projected[tris]*16).astype('i')
        zbuf=np.full((h,w),-10000.,'f')
        for j in np.argsort(z):
            cv2.fillConvexPoly(zbuf,screen[j],float(z[j]),shift=4)
        if precise:
            _ear_depth(zbuf,projected,depth,slope_faces)
        ix,iy=np.rint(loc).astype(int).T
        dz=zbuf[iy,ix]-(p[rows,0]*cam.s+p[rows,2]*cam.c)
        if ear_side and k==4:
            # Backlighting used to suppress the pinna twice (angle and
            # shadow tests). Use the back only on the ear, never on the head.
            loc=_rear_ear_uv(cam,guide,pos,projected,loc,ear_side)
            margin=_sample(cv2.distanceTransform(mask,cv2.DIST_L2,5),loc)
            weight=_ramp(margin,.6,2.5)*normal[rows]**1.2
        weight*=1.-_ramp(dz,3.,9. if tag=='head' else 15.)
        if tag=='head' and k in (2,6):
            # Side photographs contain the helix folds at a higher density.
            weight*=1.+1.7*ear[rows]
        if not np.any(weight>.001):continue
        from PIL import Image
        with Image.open(guide.pictures[tag,k],formats=['PNG']) as photo:
            photo.thumbnail((1280,1280),Image.Resampling.LANCZOS)
            rgb=np.asarray(photo.convert('RGB'))
        sample=_sample(rgb,loc)
        if ear_side:
            # Reject cast shadow and background on the rear camera relative to
            # this character's local underlay, including very dark skin.
            base=atlas[dst][rows].astype('f')
            ratio=(sample.mean(1)+5.)/(base.mean(1)+5.)
            if k==4:
                weight*=_ramp(ratio,.29,.62)*(1.-_ramp(ratio,1.39,1.72))
                # Lift broad illumination loss without erasing local texture.
                good=(weight>.2)&(ear[rows]>.95)
                if good.sum()>=24:
                    exposure=np.clip(np.median(ratio[good]),.52,1.35)
                    sample=np.clip(sample.astype('f')/exposure**.62,0,255)
            elif k==0:
                weight*=.75
        accum[rows]+=sample*weight[:,None]
        weights[rows]+=weight
    existing=atlas[dst].astype('f')
    target=accum/np.maximum(weights[:,None],1.e-6)
    gain=alpha*_ramp(weights,.015,.37)
    if ear_side:
        # Retain measured fold contrast, with a soft transition at the root.
        reliable=(gain>.32)&(ear>.9)
        if reliable.sum()>=16:
            bias=np.median(existing[reliable]-target[reliable],axis=0)
            target+=np.clip(bias,-24.,24.)*.43
        target=np.maximum(target,existing*.26)
        gain*=_ramp(ear,.06,.96)
    result=existing+(target-existing)*gain[:,None]
    if ghost is not None:
        # Fill the old projected ear shadow with adjacent scalp, even if
        # the rear camera cannot see skin immediately behind the helix.
        field,opacity=ghost
        fade=interp(opacity.astype('f'))*alpha
        result+=(interp(field)-result)*fade[:,None]
    atlas[dst]=np.rint(result).clip(0,255).astype('uint8')
    return int(np.any(atlas[dst]!=existing,axis=1).sum())


def ear_amount(guide,pos,key):
    from scipy.spatial import cKDTree
    sign=1 if key=='guideEarL' else -1
    side=guide.g['ears']&(pos[:,0]*sign>0)
    seam=guide.tri[side[guide.tri].any(1)&~side[guide.tri].all(1)]
    border=np.unique(seam[side[seam]])
    amount=np.zeros(len(pos),'f')
    if len(border):
        distance=cKDTree(pos[border]).query(pos[side])[0]
        amount[side]=_ramp(distance,.2,7.5)
    return amount


def reproject(pack,maps,guide,vertices,values,*,pending=(),completed=None):
    from .mesh_edit import vertex_normals,normals
    img=pack.doc['images'][0]
    require(img.get('mimeType')=='image/png')
    block=pack.doc['bufferViews'][img['bufferView']]
    start=block.get('byteOffset',0);end=start+block['byteLength']
    data=np.frombuffer(bytes(pack.data[start:end]),np.uint8)
    import struct
    require(len(data)>24 and data[:8].tobytes()==b'\x89PNG\r\n\x1a\n')
    width,height=struct.unpack('>II',data[16:24])
    require(0<width<=8192 and 0<height<=8192 and width*height<=32*1024**2)
    original=cv2.imdecode(data,cv2.IMREAD_UNCHANGED)
    require(original is not None and original.ndim==3 and original.shape[2] in (3,4))
    atlas=original[:,:,:3][:,:,::-1].copy()
    prim=pack.doc['meshes'][0]['primitives'][0]
    remap=maps[prim['attributes']['POSITION']]
    tex=pack.doc['accessors'][prim['attributes']['TEXCOORD_0']]
    buf=pack.doc['bufferViews'][tex['bufferView']]
    require(tex['componentType']==5126 and tex['type']=='VEC2' and not buf.get('byteStride'))
    offset=buf.get('byteOffset',0)+tex.get('byteOffset',0)
    uv=np.frombuffer(pack.data,dtype='<f4',count=2*tex['count'],offset=offset).reshape(-1,2)*[width,height]-.5
    indices=pack.read(prim['indices']).reshape(-1,3)
    coords=uv[indices];ids=remap[indices]
    pos=vertices.astype('f8')*1000
    normal=vertex_normals(pos,guide.tri,normals(pos,guide.tri))
    changes=0
    if pending:
        for side in pending:
            key='guideEar'+side
            if not values.get(key) or key not in guide.controls:continue
            _,i,delta,_,_=guide.controls[key]
            # A 100% slider is insufficient when the fold guard shortened the move.
            if np.linalg.norm(pos[i]-(guide.v[i]+delta))>1.5:continue
            amount=ear_amount(guide,pos,key)
            count=_bake_part(atlas,coords,ids,guide,pos,normal,'head',amount,None,ear_side=side)
            require(count>0,'귀 사진에서 유효한 색상을 찾지 못했습니다. 측면 사진을 확인해 주세요.')
            changes+=count
            completed.append(side)
        # Keep all other pixels of the waiting copy, in particular the scalp.
        if any('guideEar'+s in values for s in pending):
            values={}
    for tag in guide.views:
        selected=[(field,values[key]) for key,(part,_,_,field,_) in guide.controls.items()
                  if part==tag and values.get(key)]
        if not selected:continue
        amount=np.maximum.reduce([_ramp(abs(field),.015,.65)*_ramp(value,0,55) for field,value in selected])
        ghost=None
        if tag=='head':
            hidden=_ear_occlusion(guide,pos,values)
            if hidden.any():
                field=_continue_scalp(pos,guide.tri,hidden,uv,remap,atlas,guide.g)
                ghost=field,hidden
                amount[hidden]=max(values.get('guideEarL',0),values.get('guideEarR',0))/100
        changes+=_bake_part(atlas,coords,ids,guide,pos,normal,tag,amount,ghost)
    if not changes:return False
    original[:,:,:3]=atlas[:,:,::-1]
    ok,encoded=cv2.imencode('.png',original,[cv2.IMWRITE_PNG_COMPRESSION,3])
    require(ok)
    png=encoded.tobytes()
    size=len(png)-block['byteLength'];pad=(-size)%4
    pack.data[start:end]=png+bytes(pad)
    block['byteLength']=len(png)
    for item in pack.doc['bufferViews']:
        if item.get('byteOffset',0)>=end:item['byteOffset']+=size+pad
    return True
