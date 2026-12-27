"""Optional Y-only correction on visible upper/lower limb profiles. All input vertices in mm."""
import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d


def _ramp(x,a,b):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)


def _edges(pos,tri,sign,x,cy):
    """Projected triangle union interval at the arm axis, with no torso/hip merging."""
    u=sign*pos[:,0]; y=pos[:,1]
    f=tri[(u[tri].max(1)>x[0])&(u[tri].min(1)<x[-1])&(y[tri].min(1)<cy+100.)]
    a,b=f.ravel(),f[:,[1,2,0]].ravel()
    first=np.searchsorted(x,np.minimum(u[a],u[b]))
    num=np.searchsorted(x,np.maximum(u[a],u[b]))-first
    hits=np.repeat(np.arange(len(a)),num)
    if not len(hits):return np.full((len(x),2),np.nan)
    col=np.arange(len(hits))-np.repeat(num.cumsum()-num-first,num)
    a,b=a[hits],b[hits]
    val=y[a]+(y[b]-y[a])*(x[col]-u[a])/(u[b]-u[a])
    order=np.argsort(col*len(f)+hits//3)
    row=col[order[::2]]
    lo,hi=np.sort(val[order].reshape(-1,2),axis=1).T
    idx=np.lexsort((lo,row))
    lo,hi=lo[idx],hi[idx]
    bounds=np.searchsorted(row[idx],np.arange(len(x)+1))
    out=np.full((len(x),2),np.nan)
    for k,(i,j) in enumerate(zip(bounds,bounds[1:])):
        if j==i:continue
        end=np.maximum.accumulate(hi[i:j])
        cuts=np.flatnonzero(lo[i+1:j]>end[:-1]+1.e-6)+1
        lows=lo[i:j][np.r_[0,cuts]]
        highs=end[np.r_[cuts-1,j-i-1]]
        pick=np.flatnonzero((lows<=cy)&(highs>=cy))
        if len(pick)==1:
            a,b=lows[pick[0]],highs[pick[0]]
            out[k]=[a,b if b-a<134. else np.nan]
    return out


def _filter(a,s):
    valid=np.isfinite(a)
    return gaussian_filter1d(np.where(valid,a,0.),s)/np.maximum(1.e-5,gaussian_filter1d(valid.astype(float),s))


def corrections(before,trial,skin,photos,moved,ref):
    """Returns [top, bottom, bottom_conservative] fields to ADD to trial[:,1] in mm.
    Callers can backtrack each field separately. Keep all existing surface and pose guards."""
    from upper_contours import arm_interval
    mm=np.ptp(before[:,1])/1000.
    anchor=[0.,before[:,1].max(),0.]
    p=(trial-anchor)*[1.,-1.,1.]/mm
    joints=ref['joint_regressor']@((before-anchor)*[1.,-1.,1.]/mm)
    jnames=ref['joint_names'].tolist()
    fields=np.zeros((3,len(p)))
    if 0 not in photos or 4 not in photos:return fields
    for side,sign in [('left',1),('right',-1)]:
        j=jnames.index(side+'_arm')
        root,cy,_=joints[j]
        span=abs(joints[jnames.index(side+'_elbow'),0])-abs(root)
        if span<60.:continue
        x=np.arange(max(40.,abs(root)-.24*span),abs(root)+.76*span,.5)
        u=(x-abs(root))/span
        env=_edges(p,skin,sign,x,cy)
        obs=[]
        for slot in (0,4):
            ph=photos[slot]
            xx=ph.ix(x*sign*(-1 if slot else 1))
            lo,hi,ok=arm_interval(ph.mask,xx,ph.iy(np.full(len(x),cy)))
            arr=(np.column_stack((lo,hi))-ph.top)/ph.step
            arr[~ok]=np.nan
            arr[arr[:,1]-arr[:,0]>134,1]=np.nan
            obs.append(arr)
        for j in [0,1]:
            a,b=obs[0][:,j],obs[1][:,j]
            profile=env[:,j]
            good=np.isfinite(profile)&np.isfinite(a)&np.isfinite(b)&(abs(a-b)<9.)
            target=.60*_filter(a,5.4)+.40*_filter(b,5.4)
            win=_ramp(u,-.18 if j==0 else .10,-.02 if j==0 else .22)*_ramp(u,.55 if j==0 else .66,.36 if j==0 else .45)
            raw=np.where(good,np.clip(target-profile,-4.,5.),0.)*win
            shift=gaussian_filter1d(raw,5. if j==0 else 3.6)
            dev=p[:,1]-np.interp(sign*p[:,0],x,_filter(profile,2.))
            weight=_ramp(abs(dev),38.,3.)*moved
            def transfer(delta):
                return -mm*np.interp(sign*p[:,0],x,delta,left=0,right=0)*weight
            fields[j]+=transfer(shift)
            if j==1:
                # Limit upward drift on either flank of the local V; never increase arm thickness here.
                cap=gaussian_filter1d(maximum_filter1d(np.maximum(shift,0.),size=41),7.)
                safe=np.clip(shift-cap,-2.5,0.)*win
                fields[2]+=transfer(safe)
    return fields



def refine(model, before, shoulder, body, photos):
    """Test each shoulder crest and underside in the neutral and lowered poses."""
    from upper_contours import _guard
    from body_pose_guard import upper_contacts
    from runtime import BODY
    tri=model.tri
    skin=tri[model.groups['skin_exterior'][tri].all(1)]
    base=before.astype(float)*1000.
    prior=shoulder.astype(float)*1000.
    actual=body.astype(float)*1000.
    active=np.any(prior!=base,axis=1)
    if not active.any() or not {0,4}.issubset(photos):
        return body,dict(applied=False,reason='no-axial-pair')
    with np.load(BODY,allow_pickle=False) as ref:
        # Projected upper and lower outlines are distinct measurements.
        # Areas outside the upper-body support retain their body-camera result.
        risk=upper_contacts(prior,ref,tri)
        fields=corrections(base,actual,skin,photos,active,ref)
        gains={}
        current=actual.copy()
        for label,index in (('shoulder',0),('underside',2 if risk else 1)):
            gains[label]=0.
            for gain in (1.,.8,.6,.4,.2):
                adjusted=current.copy()
                adjusted[active,1]+=gain*fields[index,active]
                adjusted=(adjusted*.001).astype(body.dtype).astype(float)*1000.
                if np.linalg.norm(adjusted[active]-base[active],axis=1).max()>.025*np.ptp(base[:,1]):
                    continue
                if _guard(base,adjusted,tri,active) is None:
                    continue
                gains[label]=gain
                current=adjusted
                break
        # Do not accept extra contact at a deep arm-lowering angle.
        # If necessary, soften the change around the shoulder only.
        support=(np.abs(prior-actual).max(1)>0.)|active
        for fraction in (1.,.65,.30):
            candidate=body.copy()
            candidate[active]=((prior[active]+fraction*(current[active]-prior[active]))*.001)
            check=candidate.astype(float)*1000.
            if _guard(base,check,tri,support) is None:
                continue
            hits=upper_contacts(check,ref,tri)
            if hits>risk or upper_contacts(check,ref,tri,45.)>0:
                continue
            return candidate,dict(applied=True,gains=gains,fraction=fraction,
                                  before60=risk,after60=hits,conservative=bool(risk))
    # Keep the calibrated lower-body fit, fading it to zero above the ribs.
    h=np.ptp(base[:,1])
    mix=_ramp((base[:,1].max()-base[:,1])*1000./h,330.,425.)
    final=(prior+mix[:,None]*(actual-prior))*.001
    final=final.astype(body.dtype)
    if _guard(prior,final.astype(float)*1000.,tri,np.any(final!=shoulder,1)) is None:
        return shoulder,dict(applied=False,reason='pose-guard',before60=risk,lowerRetained=False)
    return final,dict(applied=False,reason='pose-guard',before60=risk,lowerRetained=True)
