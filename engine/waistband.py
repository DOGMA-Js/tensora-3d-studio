"""Fit a continuous, high-confidence waistband on the final native body."""
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
if __package__:
    from .surface_detail import _material_axis, _ramp, _sample, _lab
else:
    from surface_detail import _material_axis, _ramp, _sample, _lab

def _strip(photo):
    # Rectify each camera to the same height and fractional silhouette width.
    heights=np.arange(325.,581.,.5)
    rows=photo.rows[photo.iy(heights)]
    if np.any(~np.isfinite(rows)) or np.min(rows[:,1]-rows[:,0])<32:return
    t=np.linspace(.012,.988,321,dtype='f')
    cols=rows[:,0:1]*(1.-t)+rows[:,1:2]*t
    py=photo.top+heights*photo.step
    coords=np.stack(np.broadcast_arrays(cols,py[:,None]),axis=2).astype('f')
    strip=cv2.remap(photo.image,coords,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    valid=cv2.remap(photo.foreground,coords,None,cv2.INTER_NEAREST)
    if not valid.any():return
    if not valid.all():
        _,labels=cv2.distanceTransformWithLabels(1-valid.astype('uint8'),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
        good=valid!=0
        colors=np.zeros((labels.max()+1,3),'uint8')
        colors[labels[good]]=strip[good]
        strip[~good]=colors[labels[~good]]
    return strip

def _edges(strip,axis):
    mid,vector=axis
    gap=(_lab(strip)-mid)@vector
    mask=(cv2.GaussianBlur(gap,(5,5),1.1)>0).astype('uint8')
    # Close small gaps in trim, never across a real skin interval.
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((5,1),'uint8'))
    result=np.zeros((mask.shape[1],2),'f')
    for j,col in enumerate(mask.T):
        runs=np.flatnonzero(np.diff(np.r_[0,col,0])).reshape(-1,2)
        for start,end in runs:
            if 51<=start<=284 and 12<=end-start and end<len(col)-1:
                result[j]=[325+.5*start-.25,325+.5*end-.25]
                break
    ok=result[:,0]>0
    if ok.sum()<.65*len(ok) or not ok[138:183].any():return
    x=np.arange(len(ok))
    return np.column_stack([gaussian_filter1d(np.interp(x,x[ok],vals[ok]),2.5) for vals in result.T])

def _profiles(photos):
    if not all(k in photos for k in (0,2,4,6)):return
    strips=[_strip(photos[k]) for k in (0,2,4,6)]
    if any(im is None for im in strips):return
    lab=_lab(strips[0])
    bare=lab[47:75,80:241].reshape(-1,3)
    # A fixed height can land on bare skin above a low-rise waistband.
    # Scan a run of sustained contrast in the central front view, then
    # require consistent boundaries in the two profiles and the rear.
    axis=_material_axis(lab[204:230,120:201].reshape(-1,3),bare)
    if axis is None:
        signal=np.linalg.norm(np.median(lab[:,120:201],axis=1)-np.median(bare,axis=0),axis=1)
        runs=np.flatnonzero(np.diff(np.r_[0,signal>38.,0])).reshape(-1,2)
        for start,end in runs:
            if start<52 or start>284 or end-start<38:continue
            axis=_material_axis(lab[start+10:start+36,120:201].reshape(-1,3),bare)
            if axis is not None:break
    if axis is None:return
    edges=[_edges(image,axis) for image in strips]
    if any(e is None for e in edges):return
    # Require a genuine isolated waistband on both flanks. Never turn
    # low-contrast clothing, a skirt or long shorts into a different garment.
    for i in (1,3):
        a,b=np.median(edges[i][129:192],axis=0)
        if not 7<=b-a<=61:return
    if max(abs(e[160,0]-edges[0][160,0]) for e in edges)>53:return
    return strips,edges

def _extent(points):
    x,y,z=points.T
    levels=np.arange(337,565,2)
    bounds=[]
    for h in levels:
        band=abs(y-h)<6.5
        if band.sum()<4:return
        bounds.append([x[band].min(),x[band].max(),z[band].min(),z[band].max()])
    bounds=gaussian_filter1d(np.array(bounds),2.,axis=0)
    if np.any(bounds[:,1]-bounds[:,0]<80) or np.any(bounds[:,3]-bounds[:,2]<48):return
    return levels,bounds

def _profile_at(arr,frac):
    index=((frac+.976)*160/.976).clip(0.,320.)
    col=np.arange(321)
    return np.stack([np.interp(index,col,arr[:,j]) for j in (0,1)],1)

def _paint(p,strips,edges,geometry,existing):
    x,y,z=p.T
    levels,bounds=geometry
    lo,hi,back,front=(np.interp(y,levels,c) for c in bounds.T)
    u=(2.*x-hi-lo)/(hi-lo)
    v=(2.*z-front-back)/(front-back)
    # Use the rear photo through the centre and blend towards the sides.
    # Surface angle is continuous even where the UV chart is split.
    angle=np.arctan2(u,v)
    around=np.abs(np.sin(angle))
    side=_ramp(around,.53,.978)
    w=np.stack([(1-side)*(v>=0),side*(u>=0),(1-side)*(v<0),side*(u<0)],1)
    fractions=(u,-v,-u,v)
    raw=np.stack([_profile_at(e,t) for e,t in zip(edges,fractions)],1)
    desired=np.einsum('ij,ijk->ik',w,raw)
    top,bottom=desired.T
    result=np.zeros((len(y),3),'f')
    support=np.zeros(len(y),'f')
    for i,(strip,fraction) in enumerate(zip(strips,fractions)):
        use=w[:,i]>.0001
        if not use.any():continue
        xcol=((fraction[use]+.976)*160/.976).clip(0.,320.)
        a,b=raw[use,i].T
        t=np.clip((y[use]-top[use])/np.maximum(bottom[use]-top[use],1.),0.,1.)
        # Warp the two edges independently, preserving fabric between them.
        sy=y[use]+(a-top[use])*(1.-t)+(b-bottom[use])*t
        coords=np.column_stack([xcol,(sy-325)*2.])
        result[use]+=_sample(strip,coords)*w[use,i,None]
        support[use]+=w[use,i]
    strength=_ramp(y-top,-30.,-12.)*(1.-_ramp(y-bottom,14.,32.))
    lower=np.clip(np.median([e[160,0] for e in edges])-408.,0.,40.)
    strength*=1.-_ramp(y,497.+lower,515.+lower)
    strength*= _ramp(np.hypot(u,v),.32,.57)
    # The gap between the thighs is background in some rear photographs.
    # Keep the existing hidden-surface fill below the actual centre hem.
    strength*=1.-_ramp(y,461.+lower,480.+lower)*(1.-_ramp(abs(x),12.,28.))
    strength*=support>.98
    return np.rint(existing+(result-existing)*strength[:,None]).clip(0,255).astype('uint8'),strength

def align(atlas,vertices,faces,uv,photos):
    params=_profiles(photos)
    if params is None:return 0
    v=vertices.astype(float)*1000./np.ptp(vertices[:,1])
    v[:,1]=v[:,1].max()-v[:,1]
    geom=_extent(v)
    if geom is None:return 0
    y=v[:,1][faces]
    use=(y.max(1)>=345)&(y.min(1)<=556)
    f=faces[use];xy=uv[use]
    if not len(f):return 0
    # Rasterize only the relevant UV charts, never the head, eyes or lips.
    low=np.maximum(np.floor(xy.min(axis=(0,1))).astype(int)-10,0)
    high=np.minimum(np.ceil(xy.max(axis=(0,1))).astype(int)+11,atlas.shape[1::-1])
    if np.any(high<=low):return 0
    xy=xy-low
    idx=np.full(tuple((high-low)[::-1]),-1,'i')
    for i,t in enumerate(np.rint(xy*16).astype('i')):cv2.fillConvexPoly(idx,t,i,shift=4)
    yy,xx=np.nonzero(idx>=0)
    touched=np.zeros_like(idx,bool)
    count=0
    for offset in range(0,len(xx),65536):
        j=xx[offset:offset+65536];k=yy[offset:offset+65536]
        ids=idx[k,j]
        a,b,c=xy[ids].transpose(1,0,2);b-=a;c-=a;d=np.column_stack([j,k])-a
        det=b[:,0]*c[:,1]-b[:,1]*c[:,0]
        det[np.abs(det)<1e-7]=1.
        s=(d[:,0]*c[:,1]-d[:,1]*c[:,0])/det
        t=(b[:,0]*d[:,1]-b[:,1]*d[:,0])/det
        bary=np.stack([1-s-t,s,t],1).clip(0.,1.)
        bary/=bary.sum(1,keepdims=True)
        p=np.einsum('ij,ijk->ik',bary,v[f[ids]])
        dest=k+low[1],j+low[0]
        atlas[dest],alpha=_paint(p,*params,geom,atlas[dest])
        touched[k,j]=alpha>.001
        count+=np.count_nonzero(alpha>.01)
    if count:
        # Carry the updated edge into the UV gutter. Otherwise bilinear
        # filtering and mipmaps mix the former waistband through the seam.
        dist,nearest=cv2.distanceTransformWithLabels((idx<0).astype('uint8'),
            cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
        pad=(dist>0)&(dist<=9)
        other=uv[~use]
        overlaps=(other.max(1)>=low).all(1)&(other.min(1)<high).all(1)
        for t in np.rint((other[overlaps]-low)*16).astype('i'):
            # Protect other UV islands inside this crop.
            cv2.fillConvexPoly(dist,t,0.,shift=4)
        pad &= dist>0
        canvas=atlas[low[1]:high[1],low[0]:high[0]]
        palette=np.zeros((int(nearest.max())+1,3),'uint8')
        palette[nearest[yy,xx]]=canvas[yy,xx]
        paint=np.zeros(len(palette),bool)
        paint[nearest[touched]]=True
        pad &= paint[nearest]
        canvas[pad]=palette[nearest[pad]]
    return int(count)


def for_export(png,vertices,tri,uv,index,photos):
    # The first body tile always uses the native body topology. Never cache
    # the correction across two different poses of the pelvis.
    if len(photos)!=4 or not all(k in photos for k in (0,2,4,6)):return png,0
    atlas=cv2.imdecode(np.frombuffer(png,np.uint8),cv2.IMREAD_COLOR)
    if atlas is None:return png,0
    coords=uv[index.reshape(-1,3)]*atlas.shape[1::-1]-.5
    count=align(atlas,vertices,tri,coords,photos)
    if not count:return png,0
    ok,data=cv2.imencode('.png',atlas,[cv2.IMWRITE_PNG_COMPRESSION,3])
    if not ok:raise ValueError('Waistband encoding failed.')
    return data.tobytes(),count


def _replace_atlas(pack,png):
    from .rig import require
    img=pack.doc['images'][0]
    buf=pack.doc['bufferViews'][img['bufferView']]
    start=buf.get('byteOffset',0);end=start+buf['byteLength']
    require(img.get('mimeType')=='image/png' and start>=0 and end<=len(pack.data))
    require(png.startswith(b'\x89PNG\r\n\x1a\n') and len(png)<=80*1024**2)
    difference=len(png)-buf['byteLength']
    pad=(-difference)%4
    pack.data[start:end]=png+bytes(pad)
    buf['byteLength']=len(png)
    for other in pack.doc['bufferViews']:
        if other.get('byteOffset',0)>=end:other['byteOffset']+=difference+pad


def update(pack,maps,source,vertices):
    """Apply the same alignment to an edited copy, never to a clay placeholder."""
    from . import photo_hull
    from .body import Photo,PhotoError
    if pack.doc.get('asset',{}).get('extras',{}).get('tensoraClay'):return False
    paths={k:p for part,k,p in photo_hull.sources(source.parent,'body') if part=='body' and k in (0,2,4,6)}
    if len(paths)!=4:return False
    try:
        photos={k:Photo(p,k in (2,6),view=k) for k,p in paths.items()}
    except PhotoError:return False
    item=pack.doc['meshes'][0]['primitives'][0]
    attrs=item['attributes']
    index=pack.read(item['indices']).reshape(-1,3)
    tri=maps[attrs['POSITION']][index]
    tex=pack.doc['accessors'][attrs['TEXCOORD_0']]
    view=pack.doc['bufferViews'][tex['bufferView']]
    if tex['componentType']!=5126 or tex['type']!='VEC2' or view.get('byteStride'):return False
    start=view.get('byteOffset',0)+tex.get('byteOffset',0)
    uv=np.frombuffer(pack.data,dtype='<f4',count=2*tex['count'],offset=start).reshape(-1,2).copy()
    image=pack.doc['images'][0]
    if image.get('mimeType')!='image/png':return False
    view=pack.doc['bufferViews'][image['bufferView']]
    start=view.get('byteOffset',0)
    png=bytes(pack.data[start:start+view['byteLength']])
    import struct
    if not png.startswith(b'\x89PNG\r\n\x1a\n') or len(png)<24:return False
    w,h=struct.unpack_from('>II',png,16)
    if not (1<w<=8192 and 1<h<=8192 and w*h<=32*1024**2):return False
    png,count=for_export(png,vertices,tri,uv,index,photos)
    if count:_replace_atlas(pack,png)
    return bool(count)
