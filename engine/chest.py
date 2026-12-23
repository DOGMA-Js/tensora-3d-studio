"""Local T-pose chest fit from measured image profiles, in 1/1000 of body height.

There are no named bust landmarks in this release of the GNM body. The
anchors below are observations on the fitted surface, not detector outputs.
Only vertex positions change. Projection, UV, indices and weights stay fixed.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d


def ramp(v, a, b):
    t = np.clip((v-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def bell(x):
    return np.exp(-.5*x*x)


def rows(photo):
    y = photo.iy(np.arange(1000))
    return (photo.rows[y] - photo.cx) / photo.step


def observe_side(photo, level):
    """Reject arms, displaced clothing edges, flat and inconsistent profiles."""
    edges = np.sort(rows(photo)*photo.direction, axis=1)
    width = edges[:,1]-edges[:,0]
    edge = gaussian_filter1d(edges[:,1], 2.4)
    mid = int(round(level))
    search = np.arange(mid-19,mid+20)
    peak = int(search[np.argmax(edge[search])])
    if abs(peak-mid) >= 18 or not 232 <= peak <= 309:
        return
    band = slice(peak-15,peak+57)
    if (width[band].min()<56 or width[band].max()>246 or
            abs(np.diff(edge[band])).max()>2.65):
        return
    # The local low point below the convexity is a reference on the ribcage.
    profile = edge[peak+21:peak+65]
    floor = np.percentile(profile, 15)
    depth = edge[peak]-floor
    if not 3.<depth<53. or edge[peak]-edge[peak-24] < 2.:
        return
    hits = np.flatnonzero(edge[peak:peak+64] <= floor+.12*depth)
    if not len(hits) or not 15 <= hits[0] <= 56:
        return
    return np.array([peak,depth,hits[0],edge[peak]])


def observe_front(front, level, radius):
    outline=rows(front)
    span=(outline[:,1]-outline[:,0])*.5
    j=int(round(level))
    band=np.arange(j-6,j+12)
    band=band[(span[band]>1.45*radius)&(span[band]<2.40*radius)]
    if len(band)<7:
        return
    width=np.median(span[band])
    # Weak supplementary cue only. Compare a narrow midline strip to BOTH
    # sides over multiple heights. A central colour edge cannot create volume.
    mid=np.median(outline[band].mean(1))
    ys=front.iy(np.arange(j-33,j+5))
    def stripe(offset):
        xs=front.ix(mid+offset+np.arange(-2,3))
        return np.median(front.image[ys[:,None],xs].astype(float),axis=1).mean(1)
    center=np.minimum.reduce([stripe(i) for i in (-2,0,2)])
    flanks=np.minimum(stripe(-radius*.32),stripe(radius*.32))
    groove=float(ramp(np.percentile(flanks-center,60),5.,32.))
    return width,groove


def measure(model, points, front, profiles):
    x,y,z=points.T
    tx,ty,tz=model.template.T
    patch=(np.abs(tx)<.135)&(np.abs(tx)>.045)&(ty>1.185)&(ty<1.296)&(tz>.073)
    apex=[]
    for sign in (-1,1):
        ids=np.flatnonzero(patch&(tx*sign>0))
        ids=ids[np.argsort(z[ids])[-9:]]
        apex.append(np.mean(points[ids],axis=0))
    level=(apex[0][1]+apex[1][1])*.5
    radius=(apex[1][0]-apex[0][0])*.5
    if not 26<radius<67 or not 228<level<311:
        return None,'no-paired-support'
    fr=observe_front(front,level,radius)
    if fr is None:return None,'front-occluded'
    width,groove=fr
    samples={key:observe_side(p,level) for key,p in profiles.items()}
    good={key:v for key,v in samples.items() if v is not None}
    if not good:return None,'no-clear-profile'
    # Both profiles measure one shared envelope, never separate left/right
    # displacements. In case of disagreement prefer the better aligned image.
    if len(good)==2:
        a,b=good.values()
        if abs(a[0]-b[0])>12 or abs(a[1]-b[1])>10:
            key=min(good,key=lambda k:abs(good[k][0]-level)+.5*abs(good[k][3]-np.mean(apex,axis=0)[2]))
            good={key:good[key]}
    peak,depth,drop,edge=np.mean(list(good.values()),axis=0)
    # A protruding silhouette alone (e.g. a loose top) is insufficient.
    # Require paired elevations above the central surface on the GNM fit.
    centerline=(np.abs(tx)<.002)&(ty>1.10)&(ty<1.38)&(tz>.06)
    ids=np.flatnonzero(centerline)
    ids=ids[np.argsort(y[ids])]
    base=np.interp(level,y[ids],z[ids])
    relief=min(a[2] for a in apex)-base
    strength=ramp(depth,4.,20.)*ramp(relief,.75,5.5)
    if strength<.025:return None,'insufficient-relief'
    return dict(profileSlots=list(good),height=float(level),halfWidth=float(width),
                radius=float(radius),peak=float(peak),depth=float(depth),
                drop=float(drop),edge=float(edge),frontCue=groove,
                relief=float(relief),strength=float(strength),
                fittedPeak=float(np.mean(apex,axis=0)[2])),None


def profile_curve(model,points,levels):
    # Intersect the anterior torso triangles with a stack of horizontal
    # planes. Never measure the hands/arms which overlap a side view.
    tx,ty,tz=model.template.T
    patch=(abs(tx)<.157)&(ty>1.046)&(ty<1.419)&(tz>.03)
    tri=model.tri[patch[model.tri].all(axis=1)]
    a,b=tri.ravel(),tri[:,[1,2,0]].ravel()
    ya,yb=points[a,1],points[b,1]
    keep=(ya<yb)
    a,b=a[keep],b[keep]
    i,j=np.searchsorted(levels,points[[a,b],1])
    count=j-i
    layer=np.repeat(i,count)+np.arange(count.sum())-np.repeat(count.cumsum()-count,count)
    a,b=np.repeat(a,count),np.repeat(b,count)
    t=(levels[layer]-points[a,1])/(points[b,1]-points[a,1])
    result=np.full(len(levels),-np.inf)
    np.maximum.at(result,layer,points[a,2]*(1.-t)+points[b,2]*t)
    return result


def field(model,points,obs,profiles):
    """Build a continuous paired cap, sternal transition and lower return."""
    x,y,z=points.T
    tx,ty,tz=model.template.T
    weight=(ramp(ty,1.090,1.148)*(1-ramp(ty,1.312,1.360))*
            ramp(tz,.018,.074)*(1-ramp(abs(tx),.149,.183))*model.groups['skin_exterior']*
            (~model.groups['head']))
    # Centre the deformation in the subject's frame, including mild pose offsets.
    ids=(abs(tx)<.002)&(ty>1.08)&(ty<1.41)&(tz>.06)
    k=np.flatnonzero(ids);k=k[np.argsort(y[k])]
    mid=np.interp(y,y[k],x[k])
    a=x-mid
    w=.55*obs['radius']+.45*obs['halfWidth']*.49
    dy=y-(.55*obs['height']+.45*obs['peak'])
    h=np.clip(.75*obs['drop']+.25*w*.8, .64*w,1.02*w)
    u=abs(a)/w
    v=dy/h
    # Use a smooth centre (no hard fold where the two shells meet).
    support=ramp(z,obs['fittedPeak']-67.,obs['fittedPeak']-37.)
    taper=(1-ramp(u,1.58,2.17))*ramp(v,-2.32,-1.23)*(1-ramp(v,1.22,1.82))
    f=weight*support*taper*obs['strength']
    # Preserve observed height and depth at both peaks. Curve the inner
    # and outer shoulders of each lobe instead of translating the torso.
    error=np.clip(obs['edge']-obs['fittedPeak']+.6,-1.5,6.)
    cap=bell((u-1.)/.6)*bell(v/1.04)
    side=bell((u-1.66)/.39)*bell((v-.15)/.70)
    gap=np.clip(.58*obs['depth']+.16*w-.40*obs['relief'],7.,19.)
    center=bell(u/(.294-.064*obs['frontCue']))*bell((v+.03)/.82)
    inner=bell((u-.49)/.22)*bell((v+.1)/.84)
    # Switch from the lower convex arc to the ribcage at an elliptical
    # boundary. Its centre drops farther than the inner and outer edges.
    rim=1.02-.49*(u-1.)**2
    lower=bell((u-1.)/.56)
    shelf=bell((v-rim+.32)/.315)*lower
    fold=bell((v-rim-.17)/.185)*lower
    dz=(error*cap + w*(.115*side+.087*shelf-.070*fold-.024*inner)
        -gap*center)
    dx=(.075*side-.047*bell((u-.44)/.32)*bell(v/.78))*w*np.sign(a)*ramp(u,0.,.30)
    dy=h*(.062*shelf-.044*fold-.016*side)
    # Match the visible side outline again after redistributing depth.
    # The reference is relative to the lower ribcage to remove camera offset.
    shift=np.stack([dx,dy,dz],axis=1)*f[:,None]
    levels=np.arange(int(obs['height'])-56,int(obs['height'])+73)
    before=profile_curve(model,points,levels)
    after=profile_curve(model,points+shift,levels)
    if not np.isfinite(before).all() or not np.isfinite(after).all():
        return np.zeros_like(shift)
    observations=[]
    aligned=[]
    for k in obs['profileSlots']:
        photo=profiles[k]
        curve=(rows(photo)[levels]*photo.direction).max(axis=1)
        observations.append(curve)
        aligned.append(curve-np.median(curve[-19:]-before[-19:]))
    observed=np.mean(observations,axis=0)
    goal=gaussian_filter1d(np.mean(aligned,axis=0),2.)
    error=gaussian_filter1d(np.clip(goal-after,-10.,7.),3.)
    adjust=np.interp(y+shift[:,1],levels,error,left=0.,right=0.)
    cover=ramp(u,0.,.90)*(1-ramp(u,1.40,2.12))
    amount=ramp(v,-1.47,-.78)*(1-ramp(v,.86,1.40))
    amount*=ramp(y-levels[0],0,11)*(1-ramp(y-levels[-1],-11,0))
    shift[:,2]+=.91*f*adjust*cover*amount
    # At the lower rim the silhouette tracks the ribcage closer to the
    # midline. Round the underside inward without recessing the sternum.
    under=bell((u-1.04)/.397)*ramp(u,.15,.60)
    shift[:,2]+=f*w*under*(.037*bell((v-rim+.125)/.18)-.096*bell((v-rim-.135)/.15))
    # A small correction can otherwise add depth to a silhouette that
    # was already a good match. Refine the forward envelope while keeping
    # the central groove and lateral margins off the constraint.
    target=.70*goal+.30*gaussian_filter1d(observed,2.)
    for _ in range(2):
        actual=profile_curve(model,points+shift,levels)
        if not np.isfinite(actual).all():return np.zeros_like(shift)
        residual=gaussian_filter1d(np.clip(target-actual,-5.,5.),1.85)
        adjust=np.interp(y+shift[:,1],levels,residual,left=0.,right=0.)
        envelope=ramp(u,.18,.73)*(1-ramp(u,1.38,1.85))
        band=ramp(v,-1.55,-.82)*(1-ramp(v,.93,1.32))
        band*=ramp(y-levels[0],0.,12.)*(1-ramp(y-levels[-1],-12.,0.))
        shift[:,2]+=.77*weight*support*envelope*band*adjust*ramp(obs['strength'],0.,.32)
    # Reject a fit that has substantially worsened the photographed contour.
    rows_used=(abs(levels-obs['height'])<35)
    actual=profile_curve(model,points+shift,levels)
    delta=np.abs(actual-target)-np.abs(before-target)
    if not np.isfinite(delta).all() or delta[rows_used].mean()>.25:
        return np.zeros_like(shift)
    shift[:,1]*=-1.
    return shift


def safe_factor(vertices, shift, triangles):
    """Bound local bending, stretch and signed area over the entire slider."""
    touched=triangles[np.any(np.any(shift!=0.,axis=1)[triangles],axis=1)]
    if not len(touched):return 0.
    a,b,c=vertices[touched].astype(float).transpose(1,0,2)
    e,f=b-a,c-a
    normal=np.cross(e,f)
    area=np.linalg.norm(normal,axis=1)
    if area.min()<1.e-13:return 0.
    unit=normal/area[:,None]
    def signed(n):
        return (n*unit).sum(1)/area
    l0=np.linalg.norm([e,f,e-f],axis=2)
    p,q,r=shift[touched].transpose(1,0,2)
    gain=1.
    for _ in range(10):
        u,v=(q-p)*gain,(r-p)*gain
        end=np.cross(e+u,f+v)
        quad=signed(np.cross(u,v))
        lin=signed(end)-1.-quad
        t=np.where(quad>0,np.clip(-lin/(2*np.maximum(quad,1.e-12)),0,1),1.)
        projected=1.+t*(lin+t*quad)
        ratio=np.linalg.norm(end,axis=1)/area
        lengths=np.linalg.norm([e+u,f+v,e+u-f-v],axis=2)/l0
        if (projected.min()>.39 and ratio.max()<2.1 and
                np.all(signed(end)>.52*ratio) and lengths.min()>.55 and lengths.max()<1.92):
            return gain
        gain*=.88
    return 0.


def refine(model,vertices,points,front,profiles,percent):
    report=dict(percent=percent,applied=False)
    if not percent or not profiles:
        report['reason']='disabled' if not percent else 'no-profile'
        return vertices,report
    obs,reason=measure(model,points,front,profiles)
    if reason:
        report['reason']=reason
        return vertices,report
    report.update(obs)
    mm_per_unit=1000.*np.ptp(vertices[:,1])/np.ptp(points[:,1])
    shift=field(model,points,obs,profiles)*mm_per_unit*.001
    gain=safe_factor(vertices,shift,model.tri)
    if not gain:
        report['reason']='safety-limit'
        return vertices,report
    movement=shift*(gain*percent/100.)
    size=1000*np.linalg.norm(movement,axis=1)
    report.update(applied=True,safetyScale=gain,vertices=int((size>.001).sum()),maxMm=float(size.max()))
    return (vertices+movement).astype(vertices.dtype),report
