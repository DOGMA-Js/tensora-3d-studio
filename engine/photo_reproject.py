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
        lo=pos[part,1:].min(0)-8
        yz=np.rint((pos[:,1:]-lo)*2).astype('i')
        image=np.zeros((600,600),'uint8')
        for f in faces:cv2.fillConvexPoly(image,yz[f],1)
        image=cv2.dilate(image,np.ones((17,17),'uint8'))
        a,b=yz.T
        inside=(a>=0)&(b>=0)&(a<600)&(b<600)
        inside[inside]=image[b[inside],a[inside]]>0
        mask |= inside&~ears&(x*sign>28)&(z<np.median(z[part])+5)&guide.g['skin_exterior']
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


def _bake_part(atlas,uv,ids,guide,pos,norm,tag,amount,ghost):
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
        mask=cam.mask
        # Only registered pixels facing this camera, with a real foreground margin.
        normal=n[:,0]*cam.s+n[:,2]*cam.c
        rows=np.flatnonzero(normal>.10)
        if not len(rows):continue
        loc=np.stack(cam.px(*p[rows].T),1)
        h,w=mask.shape
        inside=(loc[:,0]>=1)&(loc[:,0]<w-1)&(loc[:,1]>=1)&(loc[:,1]<h-1)
        rows,loc=rows[inside],loc[inside]
        if not len(rows):continue
        margin=_sample(cv2.distanceTransform(mask,cv2.DIST_L2,5),loc)
        weight=_ramp(margin,1.,3.5)*normal[rows]**3
        projected=np.stack(cam.px(*pos.T),1)
        depth=pos[:,0]*cam.s+pos[:,2]*cam.c
        tris=guide.tri
        exterior=guide.g['skin_exterior'][tris].all(1)
        if tag=='head':exterior&=(pos[tris,1].min(1)>cam.height-300.)
        tris=tris[exterior]
        z=depth[tris].mean(1);screen=np.rint(projected[tris]*16).astype('i')
        zbuf=np.full((h,w),-10000.,'f')
        for j in np.argsort(z):
            cv2.fillConvexPoly(zbuf,screen[j],float(z[j]),shift=4)
        ix,iy=np.rint(loc).astype(int).T
        dz=zbuf[iy,ix]-(p[rows,0]*cam.s+p[rows,2]*cam.c)
        weight*=1.-_ramp(dz,3.,9. if tag=='head' else 15.)
        if tag=='head' and k in (2,6):
            # Side photographs contain the helix folds at a higher density.
            weight*=1.+1.7*ear[rows]
        if not np.any(weight>.001):continue
        from PIL import Image
        with Image.open(guide.pictures[tag,k],formats=['PNG']) as photo:
            photo.thumbnail((1280,1280),Image.Resampling.LANCZOS)
            rgb=np.asarray(photo.convert('RGB'))
        accum[rows]+=_sample(rgb,loc)*weight[:,None]
        weights[rows]+=weight
    existing=atlas[dst].astype('f')
    target=accum/np.maximum(weights[:,None],1.e-6)
    gain=alpha*_ramp(weights,.015,.37)
    result=existing+(target-existing)*gain[:,None]
    if ghost is not None:
        # Fill the old projected ear shadow with adjacent scalp, even if
        # the rear camera cannot see skin immediately behind the helix.
        field,opacity=ghost
        fade=interp(opacity.astype('f'))*alpha
        result+=(interp(field)-result)*fade[:,None]
    atlas[dst]=np.rint(result).clip(0,255).astype('uint8')
    return int(np.any(atlas[dst]!=existing,axis=1).sum())


def reproject(pack,maps,guide,vertices,values):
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
