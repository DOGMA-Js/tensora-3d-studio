"""Delay photographic colour on measured, protruding ears until the shape is fitted."""
import numpy as np
import cv2
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve


def smooth(x):
    x=np.clip(x,0.,1.)
    return x*x*(3.-2.*x)


def identify(head,folder,mode,vertices,tri,groups):
    """Use the same calibrated tip as the sculpt guide, before any ear bake."""
    if __package__:
        from .photo_hull import Guide
    else:
        from photo_hull import Guide
    paths=[]
    for k in (0,2,4,6):
        path=folder/('front.png' if k==0 else f'view{k}.png')
        if path.is_file() and not path.is_symlink() and path.resolve().parent==folder.resolve():
            paths.append(('head',k,path))
    if not any(k in (2,6) for _,k,_ in paths):
        return
    guide=Guide(folder,mode,vertices,tri,groups,trace_ears=True,head_files=paths)
    xyz=guide.v
    mask=np.zeros(len(xyz),'f')
    held=[]
    for side,sign in [('L',1),('R',-1)]:
        key='guideEar'+side
        if key not in guide.controls:continue
        _,peak,delta,field,evidence=guide.controls[key]
        if evidence<2 or sign*delta[0]<6 or np.linalg.norm(delta)<12:continue
        ear=groups['ears']&(xyz[:,0]*sign>0)
        if not ear[peak]:continue
        held.append(side)
        # Suppress both the current and the photographed ear footprint.
        # A ray from the back can hit the same folds as a side camera.
        part=xyz[ear]
        fitted=part+field[ear,None]*delta
        x,y,z=xyz.T
        origin=part.mean(0)
        for axes in [(2,1),(0,1)]:
            pts=np.vstack((part,fitted))[:,axes]
            lo=pts.min(0)-32.
            hi=pts.max(0)+32.
            image=np.zeros(tuple(np.ceil((hi-lo)[::-1]*2).astype(int)),np.uint8)
            cv2.fillConvexPoly(image,cv2.convexHull(np.rint((pts-lo)*2).astype('i')),1)
            d=cv2.distanceTransform(1-image,cv2.DIST_L2,5)
            uv=((xyz[:,axes]-lo)*2).astype('f')
            # Tile the lookup below OpenCV's per-dimension remap limit.
            grid=np.pad(uv,((0,-len(uv)%256),(0,0))).reshape(-1,256,2)
            dist=cv2.remap(d,grid,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,
                           borderValue=100).ravel()[:len(uv)]*.5
            strength=1.-smooth((dist-7.)/14.)
            strength*=smooth((sign*x-20.)/20.)*smooth((origin[2]+20.-z)/13.)
            if axes[0]==0:strength*=smooth((origin[2]-z)/14.)
            mask=np.maximum(mask,strength*groups['skin_exterior'])
        mask[ear]=1.
        boundary=tri[ear[tri].any(1)]
        mask[boundary.ravel()]=1.
    if held:
        head.pending_ears=held
        head.ear_mask=mask[head.mapping] if mode=='body' else mask


def underlay(head,weights,neck,fill):
    """Continue neighbouring scalp colour across the blocked area on the mesh."""
    if not getattr(head,'pending_ears',None):return
    template,groups,tri,_=head.surface
    alpha=head.ear_mask
    skin=groups['skin']
    # Values are BGR in both portrait bakers. Never sample from the blocked ear.
    donor=skin&(alpha<.01)&~groups['ears']&(weights.sum(1)>.3)
    if not donor.any():raise ValueError('귀 주변 피부 표본을 찾지 못했습니다.')
    color=np.zeros((len(template),3),float)
    for j,(img,uv,_) in enumerate(head.cameras):
        px=cv2.remap(img,uv[donor].astype('f')[:,None,:],None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)[:,0]
        color[donor]+=px*weights[donor,j,None]
    color[donor]/=weights[donor].sum(1,keepdims=True)
    faces=tri[skin[tri].all(1)]
    i,j=faces.ravel(),faces[:,[1,2,0]].ravel()
    length=np.linalg.norm(template[i]-template[j],axis=1)
    links=coo_matrix((1./np.maximum(length*1000,.4),(i,j)),shape=(len(template),)*2).tocsr()
    links=links+links.T
    hidden=np.flatnonzero(skin&~donor)
    system=diags(np.asarray(links.sum(1)).ravel()+1.e-5)-links
    rhs=links[hidden][:,donor]@color[donor]+1.e-5*np.median(color[donor],axis=0)
    color[hidden]=spsolve(system[hidden][:,hidden].tocsc(),rhs)
    head.ear_base=np.clip(color,0,255).astype('f')
    weights*=1-alpha[:,None]
    neck*=1-alpha
    fill[:]=fill*(1-alpha[:,None])+head.ear_base*alpha[:,None]


def blank_tile(head,ids,faces,local,size):
    if __package__:
        from .body_views import bake
    else:
        from body_views import bake
    # Preserve the high-resolution UV chart and its gutter; no photo source.
    return bake((local[faces]-.5).astype('f'),faces,[],[],head.ear_base[ids],size=size),dict(deferred=True)
