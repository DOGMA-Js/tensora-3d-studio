"""Photographic profiles on the clavicular slope and the underside of a T-posed arm."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from arm_curve import _edges, _filter, _ramp
from upper_contours import arm_interval, _guard, _smooth


def support(groups, ref):
    """The GNM head export includes the shoulder seam. Keep the real portrait fixed."""
    joints = ref['joint_names'].tolist()
    weights = ref['skinning_weights']
    shoulder = weights[[joints.index(s+'_shoulder') for s in ('right','left')]].sum(0)
    neck = weights[joints.index('neck')]
    face = weights[[joints.index(s) for s in ('head','left_eye','right_eye')]].sum(0)
    skin = groups['skin_exterior'] & (face == 0.)
    for key in ('expression_basis_mouth_nose_ears','forehead_region','ears'):
        if key in groups:
            skin &= ~groups[key]
    # The mixed lower neck can bend with the clavicle. Keep the throat,
    # occiput, face and pure neck out of the correction completely.
    seam = _ramp(shoulder,.105,.445)*_ramp(neck,.87,.45)
    mixed = groups['head'] | (weights.argmax(0)==joints.index('neck'))
    return skin*np.where(mixed,seam,1.), mixed & (seam>0.) & skin


def _observed(photos, x, sign, cy):
    data=[]
    for slot in (0,4):
        ph=photos[slot]
        xx=ph.ix(x*sign*(-1 if slot else 1))
        lo,hi,ok=arm_interval(ph.mask,xx,ph.iy(np.full(len(x),cy)))
        obs=(np.column_stack((lo,hi))-ph.top)/ph.step
        obs[~ok]=np.nan
        obs[obs[:,1]-obs[:,0]>134.,1]=np.nan
        obs[obs[:,0]<100.,0]=np.nan
        data.append(obs)
    return data


def fields(model, v, photos, ref):
    """Estimate two independent fields in normalized image coordinates, then return mm."""
    unit=np.ptp(v[:,1])/1000.
    p=(v-[0.,v[:,1].max(),0.])*[1.,-1.,1.]/unit
    joints=ref['joint_regressor']@p
    names=ref['joint_names'].tolist()
    skin=model.groups['skin_exterior']
    faces=model.tri[skin[model.tri].all(1)]
    movable,seam=support(model.groups,ref)
    shifts=np.zeros((2,len(p)))
    for side,sign in (('left',1),('right',-1)):
        origin,cy,_=joints[names.index(side+'_arm')]
        root=abs(origin)
        span=abs(joints[names.index(side+'_elbow'),0])-root
        if span<60. or root<45.:
            continue
        x=np.arange(.20*root,root+1.24*span,.50)
        along=(x-root)/span
        env=_edges(p,faces,sign,x,cy)
        env[env[:,0]<100.,0]=np.nan
        front,back=_observed(photos,x,sign,cy)
        for j in (0,1):
            a,b,q=front[:,j],back[:,j],env[:,j]
            valid=np.isfinite(a+b+q)&(abs(a-b)<10.)
            if j==0:
                region=_ramp(x/root,.23,.46)*_ramp(x/root,1.18,.81)
            else:
                region=_ramp(along,.09,.28)*_ramp(along,1.18,.88)
            valid &= region>0.
            if valid.sum()<24:
                continue
            # Infer the low-frequency shape only where two independent
            # horizontal views see the same edge. Never borrow scalp or torso.
            target=_filter(np.where(valid,.55*a+.45*b,np.nan),6.)
            error=target-q
            trusted=valid & (abs(error)<(23. if j==0 else 14.))
            limit=17. if j==0 else 7.
            delta=gaussian_filter1d(np.where(trusted,np.clip(error,-limit,limit),0.),4.)*region
            axis=sign*p[:,0]
            off=abs(p[:,1]-np.interp(axis,x,_filter(q,2.)))
            mask=movable*_ramp(off,78. if j==0 else 38.,5.)
            if j==1:
                mask[model.groups['head']]=0.
            shifts[j]-=unit*np.interp(axis,x,delta,left=0.,right=0.)*mask
    return shifts,seam



def _vertical_limit(base, current, tri, delta):
    """Distribute residual Y motion where a triangle has little compression left.

    With fixed X and Z the projected double area is affine in Y. Project
    out only the offending gradient, preserving the visible profile elsewhere.
    """
    from face_auto import normals, dot
    active=delta!=0.
    local=tri[active[tri].any(1)]
    ref=normals(base,local)
    denom=np.maximum(dot(ref,ref),1.e-12)
    now=dot(ref,normals(current,local))/denom
    edge=current[local[:,[2,0,1]]]-current[local[:,[1,2,0]]]
    coeff=(ref[:,None,0]*(-edge[:,:,2])+ref[:,None,2]*edge[:,:,0])/denom[:,None]
    coeff*=active[local]
    limit=np.maximum((coeff**2).sum(1),1.e-14)
    out=delta.copy()
    lo=np.minimum(now,.58)
    hi=np.maximum(now,1.66)
    for _ in range(80):
        area=now+(coeff*out[local]).sum(1)
        residual=np.clip(area,lo,hi)-area
        use=abs(residual)>1.e-5
        if not use.any():break
        ids=local[use].ravel()
        update=((residual[use]/limit[use])[:,None]*coeff[use]).ravel()
        out+=.92*np.bincount(ids,update,minlength=len(out))/np.maximum(1,np.bincount(ids,minlength=len(out)))
    return out

def refine(model, original, vertices, photos):
    from body_pose_guard import upper_contacts
    from runtime import BODY
    if not {0,4}.issubset(photos):
        return vertices,dict(applied=False,reason='no-axial-pair')
    base=original.astype(float)*1000.
    current=vertices.astype(float)*1000.
    tri=model.tri
    stats={}
    with np.load(BODY,allow_pickle=False) as ref:
        profiles,seam=fields(model,current,photos,ref)
        if not profiles.any():
            return vertices,dict(applied=False,reason='no-paired-profile')
        risk={a:upper_contacts(current,ref,tri,a) for a in (45.,50.,60.)}
        for key,field in zip(('trapezius','lowerArm'),profiles):
            stats[key]=dict(gain=0.)
            delta=np.zeros_like(current)
            delta[:,1]=field
            if np.max(abs(field))<.08:
                continue
            delta=_smooth(current,delta,tri,radius=3.5,max_gradient=.42)
            if key=='lowerArm' and risk[50.]:
                # A thick arm may already touch the flank in adduction. Preserve
                # the measured bend but reduce its translation along the arm.
                unit=np.ptp(current[:,1])/1000.
                pos=(current-[0.,current[:,1].max(),0.])*[1.,-1.,1.]/unit
                names=ref['joint_names'].tolist()
                joints=ref['joint_regressor']@pos
                for side,sign in (('left',1),('right',-1)):
                    root,axis,_=joints[names.index(side+'_arm')]
                    span=abs(joints[names.index(side+'_elbow'),0])-abs(root)
                    if span<60.:
                        continue
                    u=(sign*pos[:,0]-abs(root))/span
                    peak=max(0.,float(-delta[sign*pos[:,0]>0.,1].min(initial=0.)))
                    cuff=_ramp(u,-.08,.17)*_ramp(u,1.16,.44)
                    cuff*=_ramp(pos[:,1]-axis,0.,35.)*_ramp(pos[:,1]-axis,100.,57.)
                    delta[:,1]+=.87*peak*cuff*model.groups['skin_exterior']*~model.groups['head']
                delta=_smooth(current,delta,tri,radius=3.,max_gradient=.37)
            delta[:,1]=_vertical_limit(base,current,tri,delta[:,1])
            active=np.linalg.norm(delta,axis=1)>.003
            if not active.any():
                continue
            for gain in (1.,.85,.7,.5,.3,.2):
                trial=current.copy()
                trial[active]=((current[active]+gain*delta[active])*.001).astype(vertices.dtype).astype(float)*1000.
                if np.linalg.norm(trial[active]-base[active],axis=1).max()>.025*np.ptp(base[:,1]):
                    continue
                if _guard(base,trial,tri,np.any(trial!=base,axis=1)) is None:
                    continue
                test={}
                for a in (60.,50.,45.):
                    test[a]=upper_contacts(trial,ref,tri,a)
                    if test[a]>risk[a]:
                        break
                if len(test)!=len(risk) or any(test[a]>risk[a] for a in risk):
                    continue
                test={a:test[a] for a in risk}
                stats[key]=dict(gain=gain,peakMm=float(np.max(abs(trial[:,1]-current[:,1]))),
                                contactBefore=list(risk.values()),contactAfter=list(test.values()))
                current=trial
                risk=test
                break
    out=(current*.001).astype(vertices.dtype)
    change=np.any(out!=vertices,axis=1)
    if (change & model.groups['head'] & ~seam).any():
        raise ValueError('승모근 보정이 목과 어깨의 연결부를 벗어났습니다.')
    return out,dict(stats,applied=bool(change.any()),seamCount=int((change&seam).sum()))
