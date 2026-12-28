"""Combined portraits. Preserve the body topology, split UVs only at ear seams."""
import cv2
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from body_views import bake, ramp
from body import normals

TILE=1024
ROW=2304


def apply_shape(head,model,v):
    result=v
    report=dict(percent=head.percent,earDetail=head.detail)
    if not (head.percent or head.detail):
        return result,report
    from profile_symmetry import select_side,frame,symmetric_shell,refine_ears
    from t_face import solve
    from identity import _protect
    template,groups,tri,_=head.surface
    template=template.astype(float)*1000.
    body=v[head.mapping].astype(float)*1000.
    mirror=head.mirror
    normal,origin=frame(body,template,groups,mirror)
    side,profile=select_side(head,body)
    report['profile']=profile
    profile.update(planeNormal=normal.tolist(),offsetMm=float(origin))
    result=v.copy()
    if head.percent:
        def one(mapping):
            return {} if side is None else {side:mapping[side]}
        target,face=solve(body,template,groups,tri,head.pt.astype(float),
                          head.observed,one(head.profiles),one(head.side_points),
                          one(head.side_sigma),head.front.shape[1::-1])
        enforce=symmetric_shell(target,body,template,groups,mirror,side,normal,origin)
        if not np.isfinite(target).all():
            raise ValueError('얼굴 정점 위치를 확인해 주세요.')
        fixed,minimum=_protect(body,target,tri,enforce=enforce)
        delta=(target-body)*(head.percent/100.)
        result[head.mapping]+=delta/1000.
        face.update(percent=head.percent,protectedTriangles=fixed,minProjectedAreaRatio=minimum,
                    maxMm=float(np.linalg.norm(delta,axis=1).max()),detection=head.detections)
        report['face']=face
    if head.detail:
        refine_ears(head,model,result,side,normal,mirror,report)
    if head.percent:
        source=head.mapping[face['tracking']['vertexIds']]
        moved=np.linalg.norm(result[source].astype(float)-v[source],axis=1)*1000.
        face['tracking']['movedMm']=moved.round(5).tolist()
    return result,report


def visibility(xy,z,tri):
    """Depth of the nearest incident profile surface at each sample, in mm."""
    # Query the projected triangles at vertex positions, avoiding fixed-pixel
    # z-buffer bias on the steep, self-occluding rim of the auricle.
    from scipy.spatial import cKDTree
    tree=cKDTree(xy)
    front=z.copy()
    a,b,c=xy[tri].transpose(1,0,2)
    u=b-a;v=c-a
    det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    center=(a+b+c)/3
    radius=np.linalg.norm(xy[tri]-center[:,None],axis=2).max(1)
    near=tree.query_ball_point(center,radius+1.e-5)
    which=np.repeat(np.arange(len(near)),list(map(len,near)))
    idx=np.concatenate(near.tolist()).astype(int)
    good=abs(det[which])>1.e-8
    idx,which=idx[good],which[good]
    d=xy[idx]-a[which]
    s=(d[:,0]*v[which,1]-d[:,1]*v[which,0])/det[which]
    t=(u[which,0]*d[:,1]-u[which,1]*d[:,0])/det[which]
    bary=np.column_stack([1-s-t,s,t])
    valid=bary.min(1)>-1.e-5
    depth=(z[tri[which]]*bary).sum(1)
    np.maximum.at(front,idx[valid],depth[valid])
    return 1-ramp(front-z,.35,1.8)


def profile_border(head):
    """Give both copies of each UV seam the same local, profile-only colour."""
    template,groups,tri,_=head.surface
    ears=groups['ears']
    rim=np.zeros(len(ears),bool)
    rim[tri[ears[tri].any(1)].ravel()]=True
    rim &= ~ears
    colour=np.zeros_like(template,dtype=float)
    for sign,col in ((1,1),(-1,3)):
        image,xy,_=head.cameras[col]
        side=template[:,0]*sign>0
        ear=side&ears
        lo,hi=xy[ear].min(0),xy[ear].max(0)
        center=(lo+hi)/2
        extent=np.maximum(hi-lo,1.)
        # Estimate the adjacent skin just outside the pinna, in the same
        # photograph. Avoid the rim and the ear canal when filling its back.
        q=(xy-center)/extent
        ring=np.linalg.norm(q,axis=1)
        samples=side&~ears&groups['skin_exterior']&(ring>.70)&(ring<1.24)&(head.ear_valid[col-1]>.65)
        if samples.sum()<8:samples=ear
        bgr=cv2.remap(image,xy[samples,None,:].astype('f'),None,cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)[:,0].astype(float)
        median=np.median(bgr,axis=0)
        near=q[side&rim,None,:]-q[samples][None,:,:]
        weight=np.exp(-np.sum(near**2,axis=2)/.45)
        colour[side&rim]=(weight@np.clip(bgr,median-28,median+28)+median*3)/(weight.sum(1)[:,None]+3)
    return rim,colour


def profile_tile(head,slot,sign,native,faces,coords):
    """The only photographic input here is the matching lateral camera."""
    image,pts,_=head.cameras[slot//2]
    xy=pts[native].astype(float)
    # Visibility is calibrated in the original photo space, before body deformation.
    pos=head.vertices.astype(float)
    ear=head.surface[1]['ears'][native]
    normal=normals(pos,head.surface[2])[native,0]*sign
    visible=visibility(xy,pos[native,0]*sign*1000,faces)
    confidence=visible*ramp(normal,-.06,.30)*head.ear_valid[slot//2-1][native]
    # A profile cannot describe the far side. Extend muted local skin along
    # the mesh there rather than projecting a duplicate ear on the back.
    samples=cv2.remap(image,xy.astype('f')[:,None],None,cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)[:,0].astype(float)
    support=confidence>.7
    if not support.any():support=head.ear_valid[slot//2-1][native]>.1
    if not support.any():
        raise ValueError('귀가 보이는 측면 사진을 확인해 주세요.')
    prior=np.median(samples[support],axis=0)
    a=faces.ravel();b=faces[:,[1,2,0]].ravel()
    adj=coo_matrix((np.ones(len(a)),(a,b)),shape=(len(native),)*2).tocsr()
    adj=adj+adj.T
    force=(confidence**3)*8.
    base=diags(adj.sum(1).A1+force+.24)-adj
    smooth=spsolve(base,force[:,None]*samples+.24*prior)
    # Interpolating the strongly shifted profile UV over attachment triangles
    # would stretch an isolated strip of bright cartilage across the scalp.
    seam,border=head.ear_border
    connected=faces[seam[native][faces].any(1)]
    join=np.unique(connected)
    smooth[join]=confidence[join,None]*samples[join]+(1-confidence[join,None])*smooth[join]
    confidence[join]=0.
    smooth[~ear]=border[native[~ear]]
    fill=(smooth*(1-confidence[:,None])).astype('f')
    tile=bake(coords[faces]-.5,faces,[np.column_stack((xy,confidence)).astype('f')],
              [image],fill,size=TILE)
    return tile,dict(slot=slot,photoSize=list(image.shape[1::-1]),direct=int((ear&(confidence>.5)).sum()),
                     hidden=int((ear&(confidence<=.5)).sum()),size=TILE)


def bake_ears(head,src,uv,faces,texture,*,native_head=False):
    # Keep the native UV chart (including its relief and back) but enlarge it
    # independently. Only the seam can duplicate vertices, never mesh faces.
    height,width=texture.shape[:2]
    row=height if native_head else ROW
    out=np.empty((max(height,row+TILE),width,3),np.uint8)
    out[:height]=texture
    if height<len(out):out[height:]=texture[-1:]
    if native_head:
        ids=src
    else:
        rev=np.full(int(max(src.max(),head.mapping.max()))+1,-1,int)
        rev[head.mapping]=np.arange(len(head.mapping))
        ids=rev[src]
    template,groups,_,_=head.surface
    xy=uv*[width,height]
    report=[]
    charts=np.zeros(len(faces),np.uint8)
    coords=[xy]
    for chart,(slot,sign) in enumerate(((2,1),(6,-1)),1):
        belongs=(ids>=0)&groups['ears'][ids]&(template[ids,0]*sign>0)
        select=belongs[faces].any(1)
        charts[select]=chart
        vertices,idx=np.unique(faces[select],return_inverse=True)
        if np.any(ids[vertices]<0) or (not native_head and np.any(xy[vertices,0]<2048)):
            raise ValueError('귀 영역의 정점 대응을 확인해 주세요.')
        local=xy[vertices].copy()
        local-=(local.min(0)+local.max(0))*.5
        local*=(TILE-40.)/np.ptp(local,axis=0).max()
        local+=TILE*.5
        if ('L' if sign==1 else 'R') in getattr(head,'pending_ears',()):
            from ear_projection import blank_tile
            tile,stats=blank_tile(head,ids[vertices],idx.reshape(-1,3),local,TILE)
        else:
            tile,stats=profile_tile(head,slot,sign,ids[vertices],idx.reshape(-1,3),local)
        left=(chart-1)*TILE
        out[row:row+TILE,left:left+TILE]=tile
        stats['bounds']=[left,row,TILE,TILE]
        report.append(stats)
        chartxy=xy.copy()
        chartxy[vertices]=local+[left,row]
        coords.append(chartxy)
    # Reindex only by chart and old export vertex. This also removes unused
    # duplicates, which would otherwise have no skinning correspondence.
    key=faces+charts.astype(np.int64)[:,None]*len(src)
    used,remap=np.unique(key,return_inverse=True)
    uv=np.vstack(coords)[used]/[width,len(out)]
    index=src[used%len(src)]
    remap=remap.reshape(faces.shape)
    if not np.array_equal(index[remap],src[faces]) or len(index)>=65536:
        raise ValueError('귀 보정 후 전신 정점 순서를 확인해 주세요.')
    return index,uv,remap,out,report
