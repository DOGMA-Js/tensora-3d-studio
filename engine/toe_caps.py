"""Round the five distal toe pads without changing the native GNM topology."""
import numpy as np

def _ease(x,a,b):
    x=np.clip((x-a)/(b-a),0.,1.)
    return x*x*(3.-2*x)


def _caps(v, tri, ids, side, divisions):
    # Work in millimetres, with both feet in the same medial-to-lateral frame.
    p=v[ids].astype(float)*1000.
    p[:,0]*=side
    x,y,z=p.T
    width=np.ptp(x)
    length=np.ptp(z)
    if not (45.<width<155. and 130.<length<370.):
        return np.zeros_like(p)
    width_scale=width/88.
    forward=(z-z.min())/length
    u=(x-x.min())/width
    cuts=np.r_[.03,divisions,.975]
    caps=[]
    for lo,hi in zip(cuts,cuts[1:]):
        mid=(lo+hi)/2
        spacing=hi-lo
        roi=(abs(u-mid)<.41*spacing)&(forward>.60)
        if roi.sum()<6:return np.zeros_like(p)
        reach=z[roi].max()
        front=roi&(z>reach-8.*width_scale)
        height=y[front].max()
        base=y[front].min()
        cy=height*.54+base*.46
        cx=(x[front].mean()*.6+(mid*width+x.min())*.4)
        caps.append((cx,cy,reach,spacing*width*.5))
    # Restrict smoothing to the distal end, fade to the unmodified proximal foot.
    depth=np.interp(x,[c[0] for c in caps],[c[2] for c in caps])-z
    zone=(1.-_ease(depth,5.*width_scale,24.*width_scale))*_ease(forward,.68,.84)
    zone*=_ease(y-y.min(),.45,4.)
    zone*=1.-_ease(u,.945,1.)
    # Smooth only along incident edges, so facing surfaces never pull each
    # other together through the gaps. The lowest contact ring stays fixed.
    mapping=np.full(len(v),-1,int)
    mapping[ids]=np.arange(len(p))
    faces=mapping[tri]
    faces=faces[(faces>=0).all(1)]
    i=faces.ravel()
    j=faces[:,[1,2,0]].ravel()
    i,j=np.r_[i,j],np.r_[j,i]
    wt=1./np.maximum(.4,np.linalg.norm(p[i]-p[j],axis=1))
    den=np.bincount(i,weights=wt,minlength=len(p))[:,None]
    zone[den[:,0]==0]=0.
    den=np.maximum(den,1e-12)
    def avg(a):
        return np.column_stack([np.bincount(i,weights=wt*c[j],minlength=len(p)) for c in a.T])/den
    result=p.copy()
    # Alternate surface relaxation with a bounded projection onto a smooth
    # union of elliptical caps. Relaxation alone would erase the smaller toes.
    for _ in range(6):
        cur=result+.31*zone[:,None]*(avg(result)-result)
        errors=[]
        jacobian=[]
        for cx,cy,reach,rad in caps:
            radii=np.array([rad*1.22, .56*rad+4.9*width_scale, .31*rad+5.0*width_scale])
            offset=cur-[cx,cy,reach-radii[2]+1.15*width_scale]
            offset[:,2]=np.maximum(offset[:,2],0)
            diff=offset/radii
            errors.append((diff*diff).sum(1)-1.)
            jacobian.append(2.*diff/radii)
        e=np.array(errors).T
        mix=np.exp(-9.*(e-e.min(1,keepdims=True)))
        mix/=mix.sum(1,keepdims=True)
        gradient=np.einsum('ij,jik->ik',mix,np.array(jacobian))
        error=(e*mix).sum(1)
        project=-gradient*(error/np.maximum(.015,(gradient*gradient).sum(1)))[:,None]
        project[:,0]*=.68
        adjust=np.clip(project,-1.45,1.45)
        step=cur+.40*zone[:,None]*(adjust*.75+avg(adjust)*.25)
        result=step+.18*zone[:,None]*(avg(step)-step)
    # Reintroduce the hollows at the registered gaps, then soften the
    # transition. This keeps the small pads distinct in the top silhouette.
    web=np.exp(-.5*((u[:,None]-cuts[1:-1])/.038)**2).sum(1)
    arch=np.zeros_like(u)
    for cx,_,_,rad in caps:
        arch+=np.exp(-1.22*((x-cx)/rad)**2)
    result[:,2]+=zone*width_scale*(1.28*arch-1.8*web)*(1.-_ease(depth,3.*width_scale,16.*width_scale))
    result[:,1]+=zone*width_scale*(1.1*arch-.94*web)*_ease(y-y.min(),8.,18.)
    result+=.37*zone[:,None]*(avg(result)-result)
    delta=result-p
    delta*=.92
    delta[:,0]*=side
    return delta*.001

# Native division landmarks shared with the preset texture registration.
_DIVISIONS={'female':(.341,.523,.685,.844),'male':(.332,.521,.687,.839)}


def _guard(vertices, tri, delta):
    """Reduce only risky offsets. Recheck neighbouring faces after each pass."""
    mask=np.any(delta!=0,axis=1)
    if not mask.any() or not np.isfinite(delta).all():
        return vertices
    faces=tri[mask[tri].any(1)]
    if not len(faces):
        return vertices
    def normals(points):
        a,b,c=points[faces].transpose(1,0,2)
        return np.cross(b-a,c-a)
    before=normals(vertices)
    area=np.sum(before*before,axis=1)
    floor=vertices[:,1].min()
    delta[:,1]=np.maximum(delta[:,1],floor-vertices[:,1])
    delta*=np.minimum(1.,.0035/np.maximum(np.linalg.norm(delta,axis=1),1.e-9))[:,None]
    for _ in range(20):
        candidate=vertices+delta
        after=normals(candidate)
        unsafe=((after*before).sum(1)<.45*area) | ((after*after).sum(1)>4.*area)
        if not unsafe.any() and np.isfinite(candidate).all() and candidate[:,1].min()>=floor:
            return candidate
        delta[np.unique(faces[unsafe])]*=.76
    return vertices


def round_toes(vertices,tri,points,skin,photo_feet,limbs=None):
    """Use either the selected sculpt's toe layout or the detected photo gaps."""
    style=None
    if limbs is not None and limbs.info['strength'].get('feet',0)>0:
        style=limbs.info['feet']
    measured={part[1]:part[2]['creases'] for part in photo_feet.parts}
    delta=np.zeros_like(vertices)
    for side in (1,-1):
        cuts=_DIVISIONS.get(style,measured.get(side))
        if cuts is None:
            continue
        ids=np.flatnonzero(skin & (points[:,1]>932) & (points[:,0]*side>0))
        if len(ids)<250:
            continue
        delta[ids]=_caps(vertices,tri,ids,side,cuts)
    return _guard(vertices,tri,delta)
