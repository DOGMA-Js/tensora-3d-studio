"""Single profile geometry. Texture sampling is intentionally independent."""
import numpy as np


def select_side(head, base):
    from t_face import side_camera, indices
    request=head.profile_side
    template,groups,_,_=head.surface
    sides=(2,6) if request=='auto' else (int(request),)
    costs={}
    side_info={}
    for slot in (2,6):
        meta=head.detections.get(str(slot),{})
        if slot not in head.profiles:
            side_info[str(slot)]=dict(used=False,available=False,reason='missing_photo')
            continue
        pts=head.side_points.get(slot)
        if pts is None or not meta.get('detected'):
            side_info[str(slot)]=dict(used=False,available=False,reason=str(meta.get('reason') or 'not_found'))
            continue
        if slot not in sides:
            side_info[str(slot)]=dict(used=False,available=True,reason=None)
            continue
        if side_camera(base,template.astype(float)*1000.,groups,indices(),pts,slot,head.profiles[slot]) is None:
            side_info[str(slot)]=dict(used=False,available=False,reason='camera_solve_failed')
            continue
        # Rank usable photos, never mix their 3D constraints. Prefer a
        # true lateral view with reliable lips, eyes, chin and nose.
        uncertainty=np.mean([r['medianSigmaPx']/meta['scalePxPerMm'] for r in meta['regions'].values()])
        costs[slot]=float(uncertainty+.045*abs(abs(meta['yawDeg'])-90.)+
                          .04*abs(meta['tiltDeg'])+.10*meta['alignmentMedianMm'])
        side_info[str(slot)]=dict(used=False,available=True,reason=None)
    chosen=min(costs,key=costs.get) if costs else None
    if chosen in (2,6):
        side_info[str(chosen)]['used']=True
    return chosen,dict(requested=request,selected=chosen,
                       score={str(s):round(v,5) for s,v in costs.items()},
                       sides=side_info,
                       fallback=None if chosen else 'front-only')


def frame(body,template,groups,mirror):
    # Best reflection plane of the unmodified upper T-pose head. This avoids
    # assuming a world origin or using the potentially tilted portrait camera.
    keep=groups['skin_exterior'] & ~groups['ears'] & (template[:,1]>=190.)
    a=body[keep]
    b=body[mirror[keep]]
    center=.5*(a+b).mean(0)
    plus=a+b-2.*center
    minus=a-b
    normal=np.linalg.eigh(plus.T@plus-minus.T@minus)[1][:,0]
    if normal[0]<0.:normal=-normal
    if normal[0]<.93:raise ValueError('T자 머리의 중앙면을 확인할 수 없습니다.')
    return normal,float(center@normal)


def reflect_vector(v,n):
    return v-2.*(v@n)[...,None]*n


def symmetric_shell(target,body,template,groups,mirror,side,normal,origin):
    from t_face import ramp
    n=normal
    # Use the width from the frontal photo, the elevation and depth of
    # the chosen side, and an even transition across the facial midline.
    width=(target-target[mirror])@n*.5
    lateral=template[:,0]-template[mirror,0]
    source=np.sign(lateral)*ramp(np.abs(lateral),0.,6.)
    if side==6:source=-source
    if side is None:source[:]=0.
    blend=(1.+source[:,None])*.5
    point=blend*target+(1.-blend)*target[mirror]
    shell=point+(width+origin-point@n)[:,None]*n
    # Topology, skeleton and the collar stay fixed. Ease back into the native
    # neck, which joins the body at a non-planar seam below 135 template mm.
    surface=groups['skin']
    weight=ramp(np.minimum(template[:,1],template[mirror,1]),136.,180.)*surface
    target+=weight[:,None]*(shell-target)
    # Do not copy individual internal vertices. Keep eyeball shape, bite
    # and tongue intact. Match the two eye centres by rigid translation.
    eye=groups['left_eye']
    other=groups['right_eye']
    a,b=target[eye].mean(0),target[other].mean(0)
    h=(a-b)@n*.5
    center=a if side==2 else b if side==6 else .5*(a+b)
    center=center+(origin-center@n)*n
    target[eye]+=center+h*n-a
    target[other]+=center-h*n-b
    for group in (groups['teeth']|groups['gums'],groups['tongue']):
        # Keep the native transverse offset of non-mirrored internal topology.
        target[group]-=((target[group]-body[group]).mean(0)@n)*n

    paired=np.flatnonzero(weight==1.)
    opposite=mirror[paired]
    def enforce(v):
        # The area guard can nudge a single lip triangle. Reproject the pair
        # after each iteration to keep that safety adjustment symmetric.
        v[paired]=.5*(v[paired]+reflect_vector(v[opposite],n)+2.*origin*n)
    return enforce


def refine_ears(head,model,result,side,normal,mirror,report):
    """One geometric correction, two independent UV tiles."""
    template,groups,_,_=head.surface
    mask=groups['ears']
    if side is None:
        report['ears']={str(k):dict(applied=False,reason='no-trusted-profile') for k in (2,6)}
        return
    src=np.flatnonzero(mask & (template[:,0]*(1 if side==2 else -1)>0.))
    if not np.array_equal(np.sort(np.r_[src,mirror[src]]),np.flatnonzero(mask)):
        raise ValueError('귀 좌우 정점이 대응하지 않습니다.')
    p=head.vertices[src].astype(float)
    q=result[head.mapping[src]].astype(float)
    p-=p.mean(0);q-=q.mean(0)
    u,_,vt=np.linalg.svd(p.T@q)
    rot=u@np.diag([1.,1.,np.linalg.det(u@vt)])@vt
    shift=head.ear_delta[src]@rot*np.clip(np.linalg.norm(q)/np.linalg.norm(p),.75,1.25)
    ix=head.mapping[np.r_[src,mirror[src]]]
    change=np.vstack((shift,reflect_vector(shift,normal)))
    faces=model.tri[np.isin(model.tri,ix).any(1)]
    def cross():
        a,b,c=result[faces].transpose(1,0,2)
        return np.cross(b-a,c-a)
    before=cross()
    length=np.linalg.norm(before,axis=1)
    base=result[ix].copy()
    amount=1.
    for _ in range(12):
        result[ix]=base+amount*change
        after=cross();area=np.linalg.norm(after,axis=1)
        ok=((area>.52*length)&(area<1.8*length)&
             ((after*before).sum(1)>.81*area*length))
        if np.all(ok|(length<1.e-13)):break
        amount*=.78
    else:
        result[ix]=base
        amount=0.
    mm=np.linalg.norm(result[ix]-base,axis=1).reshape(2,-1)*1000.
    report['ears']={}
    for slot,distance in zip([side,8-side],mm):
        report['ears'][str(slot)]={**head.ear_reports[str(side)],'shapeSource':side,
            'mirrored':slot!=side,'textureSource':slot,'scaleApplied':float(amount),
            'moved':int(np.count_nonzero(distance>.001)),'maxAppliedMm':round(float(distance.max()),4)}
