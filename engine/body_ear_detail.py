"""Local registration of a visible pinna in a calibrated profile camera."""
import cv2
import numpy as np
from face_views import surface_guard


# Normalized anatomical guides in the projected ear box, tragus on the left.
# The attachment to the temple is intentionally excluded from the outline.
_OUTER = (
    (.30,.066),(.43,.017),(.56,.002),(.70,.014),(.83,.052),(.934,.114),
    (.989,.198),(.994,.293),(.952,.419),(.883,.534),(.793,.65),
    (.678,.756),(.538,.851),(.378,.926),(.23,.967),(.126,.973),(.065,.952))
_FOLDS = (
    ((.319,.32),(.292,.244),(.321,.175),(.409,.118),(.537,.091),(.676,.098),
     (.792,.137),(.856,.203),(.864,.284),(.833,.38),(.771,.468),(.69,.538)),
    ((.316,.278),(.433,.326),(.549,.377),(.621,.446),(.631,.522),(.574,.586),
     (.48,.626),(.365,.649),(.275,.691),(.199,.708)),
    ((.235,.46),(.188,.516),(.174,.571),(.117,.62),(.087,.669),(.116,.705)))


def _guide(path):
    line=np.array(path)
    t=np.gradient(line*[.55,1.],axis=0)
    n=np.column_stack((t[:,1],-t[:,0]))
    return line-.5,n/np.linalg.norm(n,axis=1)[:,None]


def _register(rgb,mask,center,extent,scale,sign):
    """Align the rim and crura to oriented edges in a bounded metric crop."""
    px=4.
    mid=np.array([45.,52.])*px
    mat=np.diag([sign,1.])*px/scale
    affine=np.column_stack((mat,mid-mat@center))
    size=tuple((2*mid).astype(int))
    gray=cv2.warpAffine(cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY),affine,size)
    fg=cv2.warpAffine(mask.astype(np.uint8),affine,size,flags=cv2.INTER_NEAREST)
    valid=cv2.erode((fg>0).astype('uint8'),np.ones((13,13),'uint8'),borderValue=0)
    gray=cv2.GaussianBlur(gray.astype('f'),(0,0),1.7)
    gx=cv2.Sobel(gray,cv2.CV_32F,1,0)/8.
    gy=cv2.Sobel(gray,cv2.CV_32F,0,1)/8.
    mag=cv2.magnitude(gx,gy)
    strength=np.minimum(mag/max(3.,np.percentile(mag,96)),1.)*valid
    if np.count_nonzero(strength>.4)<350:
        return None
    paths=[_guide(line) for line in (_OUTER,*_FOLDS)]
    guide,normal=[np.vstack(a) for a in zip(*paths)]
    # Structure tensor gives a polarity-independent edge score. A broad pass
    # captures scale and centre, followed by sub-mm searches along each normal.
    unit=np.stack((gx,gy),axis=-1)/np.maximum(mag[:,:,None],.01)
    tensor=np.stack((unit[:,:,0]**2,2*unit[:,:,0]*unit[:,:,1],unit[:,:,1]**2),axis=-1)
    tensor=(strength[:,:,None]*tensor).astype('f')
    prod=np.column_stack((normal[:,0]**2,normal[:,0]*normal[:,1],normal[:,1]**2))
    def score(field,p):
        q=np.rint(p*px+mid).astype(int)
        x=np.clip(q[...,0],0,size[0]-1)
        y=np.clip(q[...,1],0,size[1]-1)
        return (field[y,x]*prod).sum(-1)
    total=len(_OUTER)
    weights=np.r_[np.full(total,.55/total),np.full(len(guide)-total,.45/(len(guide)-total))]
    prior=extent/scale
    def best(field,axes):
        params=np.stack(np.meshgrid(*axes),axis=-1).reshape(-1,4)
        p=params[:,None,:2]+guide*params[:,None,2:]
        val=score(field,p)@weights
        val-=.013*((params/np.r_[18.,12.,prior]-[0,0,1,1])**2).sum(1)
        return params[np.argmax(val)]
    coarse=cv2.GaussianBlur(tensor,(0,0),px*1.15)
    init=best(coarse,(np.arange(-18,19,2),np.arange(-12,13,2),
                      prior[0]*np.array([.90,1.,1.10,1.20]),prior[1]*np.array([.85,.93,1.,1.07])))
    fine=cv2.GaussianBlur(tensor,(0,0),px*.48)
    param=best(fine,[v+np.arange(-2,2.01,.5 if i<2 else 1.) for i,v in enumerate(init)])
    p=param[:2]+guide*param[2:]
    distance=np.arange(-3.,3.01,.25)[:,None,None]
    response=score(fine,p+normal*distance)
    hit=np.argmax(response*np.exp(-.5*(distance[:,:,0]/1.65)**2),axis=0)
    values=response[hit,np.arange(len(p))]
    shift=normal*distance[hit,0]
    # An inner helix edge can be stronger than the silhouette, but keep any
    # outward extension tightly bounded (<= 1.8 mm) so the upper-back helix UV
    # never overshoots off the ear cartilage into dark hair/shadow behind the ear.
    along=np.arange(-.5,1.9,.25)[:,None,None]
    q=np.rint((p+shift+normal*along)*px+mid).astype(int)
    x=np.clip(q[...,0],0,size[0]-1)
    y=np.clip(q[...,1],0,size[1]-1)
    signed=(np.stack((gx[y,x],gy[y,x]),axis=-1)*normal).sum(2)
    dark=-signed*valid[y,x]
    dark[:3]=0.
    pick=dark.argmax(0)
    drop=dark[pick,np.arange(len(p))]
    outward=(signed[2,:total]>.4)&(drop[:total]>1.15)
    contiguous=np.convolve(outward.astype(int),[1,1,1],mode='same')>=2
    active=np.flatnonzero(contiguous & outward)
    if len(active)>=3:
        extension=along[pick[active],0]
        shift[active]+=normal[active]*extension
    shift=np.clip(shift,-2.4,2.4)
    accepted=values>.235
    rim=accepted[:total]
    folds=accepted[total:]
    if (rim.sum()<8 or folds.sum()<10 or sum(np.any(a) for a in np.array_split(rim,4))<3
        or values.mean()<.535 or np.min(param[2:]/prior)<.76 or np.max(param[2:]/prior)>1.31):
        return None
    return param,p,shift,values,accepted


def refine(slot,photo,points,template,groups,tri,scale):
    """Return a separate UV projection and a bounded head-space delta in metres."""
    uv=points.copy()
    delta=np.zeros_like(template,dtype='float64')
    report=dict(slot=int(slot),applied=False,outerSamples=0,foldSamples=0,maxMm=0.)
    def skip(reason):
        return points.copy(),np.zeros_like(delta),dict(report,reason=reason)
    if slot not in (2,6):
        return skip('profile_only')
    sign=1 if slot==2 else -1
    side=groups['ears']&(template[:,0]*sign>0)
    xy=points[side]
    if len(xy)<32 or not np.isfinite(xy).all() or not np.isfinite(scale) or scale<1.:
        return skip('insufficient_resolution')
    lo,hi=xy.min(0),xy.max(0)
    center=(lo+hi)*.5
    extent=hi-lo
    if np.any(extent/scale<[18.,36.]) or np.any(extent/scale>[52.,85.]):
        return skip('projection_out_of_range')
    rgb,mask=photo
    match=_register(rgb,mask,center,extent,scale,sign)
    if match is None:
        return skip('weak_landmarks')
    param,p,shift,values,accepted=match
    direction=np.array([sign,1.])
    old=(xy-center)*direction/scale
    offset=old*(param[2:]*scale/extent-1.)
    local=old+offset+param[:2]
    dist2=((local[:,None]-p[accepted])**2).sum(2)
    kernel=np.exp(-dist2/(2*4.25**2))*values[accepted]
    residual=(kernel@shift[accepted])/(kernel.sum(1)[:,None]+.24)
    uv[side]=center+(local+residual)*direction*scale
    samples=cv2.remap(mask.astype('uint8'),uv[side].astype('f')[:,None],None,cv2.INTER_NEAREST)
    if (samples>0).mean()<.98:
        return skip('masked_landmarks')
    # Keep the camera translation in UV space. Anchor the ear root and diffuse
    # shape residuals along the surface to protect adjacent scalp triangles.
    faces=tri[side[tri].any(1)]
    a,b=faces.ravel(),faces[:,[1,2,0]].ravel()
    a,b=np.r_[a,b],np.r_[b,a]
    boundary=np.unique(a[side[a]&~side[b]])
    change=.62*offset+.80*residual
    delta[side,1]=-change[:,1]
    delta[side,2]=-change[:,0]
    delta[boundary]=0
    degree=np.maximum(1,np.bincount(a,minlength=len(template)))[:,None]
    for _ in range(5):
        avg=np.zeros_like(delta)
        np.add.at(avg,a,delta[b])
        delta[side]=.5*(delta+avg/degree)[side]
        delta[boundary]=0
    delta=surface_guard(template.astype(float)*1000.,delta,faces)
    peak=float(np.linalg.norm(delta,axis=1).max())
    report.update(applied=True,outerSamples=int(accepted[:len(_OUTER)].sum()),
                  foldSamples=int(accepted[len(_OUTER):].sum()),maxMm=round(peak,4),
                  score=round(float(values.mean()),4),sizeMm=param[2:].round(2).tolist(),
                  offsetMm=(param[:2]*direction).round(2).tolist())
    return uv,delta*.001,report
