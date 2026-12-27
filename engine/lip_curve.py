"""Recover the upper vermilion's sagittal arc without changing the mouth line."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks
from scipy.spatial import cKDTree
from neck_pose import _section
from mandible import jaw_mask
from expression_fit import photo_vertices
from t_face import ramp


def _trace(points, cam, mask, edges, seam, crest, slot):
    # The two photos may have different crops or slightly different pitch.
    # Compare the shape between the cleft and summit in each camera.
    p=cam.project(points)
    bottom=float(np.median(p[seam,1]))
    top=float(p[crest,1].min())
    height=bottom-top
    if height<8 or height/cam.scale<3.:
        return None
    lo=int(np.floor(top-.65*height))
    hi=int(np.ceil(bottom+.7*height))
    if lo<1 or hi>=len(mask)-1:
        return None
    strip=mask[lo:hi]
    side=int(slot==6)
    sign=1. if side else -1.
    x=strip.shape[1]-strip[:,::-1].argmax(1)-1 if side else strip.argmax(1)
    if not strip.any(1).all() or min(x)<2 or max(x)>=strip.shape[1]-2:
        return None
    curve=gaussian_filter1d(sign*x.astype(float),max(.6,.25*cam.scale))
    peaks=find_peaks(curve,prominence=max(.5,.11*height))[0]
    troughs=find_peaks(-curve,prominence=max(.4,.07*height))[0]
    peaks=peaks[(peaks+lo<bottom-.45*height)&(peaks+lo>top-.55*height)]
    troughs=troughs[abs(troughs+lo-bottom)<.55*height]
    if not len(peaks) or not len(troughs):
        return None
    tip=peaks[np.argmin(abs(peaks+lo-top))]
    notch=troughs[np.argmin(abs(troughs+lo-bottom))]
    if not .55*height<notch-tip<1.65*height:
        return None
    if not .15*height<curve[tip]-curve[notch]<1.4*height:
        return None
    # The end rows stay fixed. Fit the bow above their chord, not the
    # absolute depth offset of one photograph relative to another.
    u=np.linspace(0.,1.,24)
    rows=top+u*height
    sample=np.interp(tip+u*(notch-tip),np.arange(len(curve)),curve)/cam.scale
    raw=np.interp(rows-lo,np.arange(len(curve)),curve)/cam.scale
    local, inverse = np.unique(edges,return_inverse=True)
    arc_edges = inverse.reshape(edges.shape)
    def silhouette(shift):
        shifted = points[local]+(shift[local] if np.ndim(shift) else shift)
        return sign*_section(cam.project(shifted),arc_edges,rows)[0][:,side]/cam.scale
    return silhouette,sample,raw


def _bow(x):
    return x-np.linspace(x[0],x[-1],len(x))


def _residual(x, target, absolute, weight):
    diff=_bow(target)-_bow(x)
    return np.r_[diff, 3.*np.diff(diff), weight*(absolute-x)]


def _scores(x, target, absolute):
    gap=_bow(target)-_bow(x)
    return np.array([np.sqrt(np.mean(gap**2)), np.mean(abs(absolute-x)),
                     np.mean(abs(np.diff(gap)))])


def _profile_modes(directions, x, y, seam_y, width):
    # A profile can see the centre while the opposite camera sees one flank.
    # Add a smooth antisymmetric mode and isolate the lower support row.
    # Every mode inherits the original zero weights at the contact line.
    side=np.tanh(x/(.065*width))
    low=np.exp(-((y-seam_y)/(.031*width))**2)
    return np.concatenate((directions,directions*side[None,:,None],
                           directions[[0,2]]*low[None,:,None]))


def _within_budget(step, delta, free, limit):
    # Only Y and Z are adjustable. Keep X and the pinned vertices bit-exact.
    yz=step[free,1:]+delta[free,1:]
    radius=np.sqrt(np.maximum(0.,limit**2-step[free,0]**2))
    scale=np.minimum(1.,radius/np.maximum(np.linalg.norm(yz,axis=1),1.e-9))
    delta[free,1:]=yz*scale[:,None]-step[free,1:]
    return delta


def _adjust_arc(views,modes,baseline,step,active,strength,ceil):
    """Estimate a local tangent update with separate depth and arc limits for each photograph."""
    from scipy.optimize import minimize
    directions = modes[:,active].transpose(1,2,0)
    n = len(modes)
    samples=list(views.values())
    def metrics(z):
        tmp=baseline.copy()
        tmp[active]+=directions@z
        vals=[]
        for project,target,raw in samples:
            p=project(tmp)
            err=p-target
            gap=err-np.linspace(err[0],err[-1],len(err))
            vals.extend((np.sqrt((p-raw)**2+1.e-8).mean(),np.sqrt((gap*gap).mean()+1.e-12)))
        return np.nan_to_num(vals, nan=1.e5, posinf=1.e5, neginf=1.e5)
    origin=np.zeros(n)
    cumulative=baseline[active]+step[active]
    limit=np.maximum(np.linalg.norm(cumulative,axis=1),strength*.95)
    weights=np.tile([.65,1.],len(views))
    def objective(z):
        vals=metrics(z)
        return vals@weights+.02*z@z
    def limits(z):
        trial=directions@z+cumulative
        return np.r_[.999*ceil[:,[1,0]].ravel()-metrics(z),limit**2-(trial**2).sum(1)]
    sol=minimize(objective,origin,method='SLSQP',constraints=[dict(type='ineq',fun=limits)],options=dict(maxiter=30,eps=.001,ftol=1.e-6))
    if not np.isfinite(sol.x).all():
        return None
    delta=np.zeros_like(step)
    delta[active]=directions@sol.x
    return delta*min(1.,.75*strength/max(np.linalg.norm(delta[active],axis=1).max(),1.e-9))


def fit_arc(head, xyz, step, template, groups, tri, support, ids, origin, dtype, strength, info):
    from lip_fit import regions
    from feature_fit import _safe_delta
    if not info['parts'].get('upper',{}).get('applied'):
        return step
    slots=[s for s in (2,6) if s in head.photo_cameras and s in getattr(head,'profiles',{})]
    if not slots:
        return step
    upper=groups['upper_lip']
    width=np.ptp(template[upper,0])
    x,y,_=template.T
    centre=upper & (abs(x)<.13*width)
    if not centre.any() or width<=0.:
        return step
    crest=np.flatnonzero(centre & (y>=np.percentile(y[centre],80)))
    seam=ids[centre[ids]]
    if not len(seam) or not len(crest):
        return step
    lip=upper|groups['lower_lip']
    selected=tri[lip[tri].any(1)]
    edges=np.unique(np.sort(selected[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    upper_active=regions(template,groups,support)['upper']
    gate=upper_active*support*ramp(abs(x),.31*width,.095*width)
    gate[ids]=0.
    gate*=ramp(cKDTree(template[ids[lip[ids]]]).query(template)[0],width*.04,width*.065)
    free=gate>0.
    if not free.any():
        return step
    # Vary height and projection of the two support rows independently.
    level=ramp(y,np.median(y[seam])+.035*width,np.median(y[crest])-.045*width)
    field=np.column_stack((gate*(1.-level),gate*level))
    directions=np.zeros((4,len(x),3))
    directions[:2,:,1]=field.T
    directions[2:,:,2]=field.T
    base=xyz+step
    views={}
    for slot in slots:
        cam=head.photo_cameras[slot]
        if abs(cam.R[0,2])<.8 or cam.scale<.5:
            continue
        mask=jaw_mask(*head.profiles[slot][:2])
        result=_trace(photo_vertices(head,base,slot),cam,mask,edges,seam,crest,slot)
        if result is None:
            continue
        sample,target,raw=result
        initial=sample(0.)
        if not np.isfinite(initial).all() or np.median(abs(raw-initial))>4.5:
            continue
        views[slot]=(sample,target,raw)
    if not views:
        return step
    def errors(move):
        return np.array([_scores(sample(move),target,raw) for sample,target,raw in views.values()])
    def vector(move,weights):
        return np.concatenate([_residual(sample(move),target,raw,w)
                               for (sample,target,raw),w in zip(views.values(),weights)])
    old=errors(0.)
    def solve(modes, weight, preserve_mean=False, robust=False):
        delta=np.zeros_like(xyz)
        partials=views.values()
        for _ in range(4 if robust else 3):
            weights=[weight]*len(views)
            if robust:
                # IRLS for absolute depth error. Freeze weights during the
                # Jacobian estimate, and bound the influence of subpixel noise.
                weights=[weight/np.sqrt(np.maximum(.15,abs(raw-proj(delta))))
                         for proj,_,raw in partials]
            rhs=vector(delta,weights)
            columns=[]
            means=[]
            for f in modes:
                columns.append((rhs-vector(delta+.10*f,weights))/.10)
                if preserve_mean:
                    means.append(np.mean([(proj(delta+.10*f)-proj(delta)).mean()/.10
                                          for proj,_,_ in partials]))
            mat=np.column_stack(columns)
            if not np.isfinite(mat).all():
                return np.zeros_like(xyz)
            lhs=mat.T@mat+1.2*np.eye(len(modes))
            update=np.linalg.solve(lhs,mat.T@rhs)
            if preserve_mean:
                # If projected depth is already correct, use a translation-free
                # change of curvature. Constrain the mean displacement of the arc.
                normal=np.asarray(means)
                tangent=normal
                mean=np.mean([(proj(delta)-proj(0.)).mean() for proj,_,_ in partials])
                update-=tangent*((normal@update+mean)/max(normal@tangent,1.e-9))
            delta+=np.einsum('i,ijk->jk',update,modes)*.8
            delta*=min(1.,.95*strength/max(np.linalg.norm(delta[free],axis=1).max(),1.e-9))
        return delta
    details=info['upperCurve']=dict(applied=False,slots=list(views),before=old.tolist(),
                                    metrics=['bowRmsMm','depthMaeMm','tangentMaeMm'])
    def assess(delta, preserve_mean, reference=None):
        best=None
        for gain in (1.,.60,.30,.12):
            if np.linalg.norm((delta*gain)[free],axis=1).max()<.006:
                continue
            extra,_=_safe_delta(base,gain*delta,tri,free,origin,dtype)
            if abs(extra).max()<.005:
                continue
            result,j=_safe_delta(xyz,step+extra,tri,support>0.,origin,dtype)
            if j or not np.array_equal(result[~free],step[~free]):
                continue
            now=errors(result-step)
            if not np.isfinite(now).all():
                continue
            if (now[:,0].mean()>=old[:,0].mean() or now[:,1].mean()>old[:,1].mean()+.020
                    or (now[:,1]>old[:,1]+.14).any() or (now[:,0]>old[:,0]).any()):
                continue
            if reference is not None and (now.mean(0)[:2]>reference[:2]).any():
                continue
            cost=now.mean(0)@np.array([1.,.25,1.])
            if best is None or cost<best[0]:
                best=cost,result,now,gain,preserve_mean
            if gain==1.:
                break
        return best

    # Retain the symmetric solution as the baseline for each face. A stronger
    # fit must not trade mean depth accuracy for an improved arc or vice versa.
    best=assess(solve(directions,.50),False)
    if best is None or best[3]!=1.:
        balanced=assess(solve(directions,.08,True),True)
        if balanced is not None and (best is None or balanced[0]<best[0]):
            best=balanced
    symmetric=best
    ceiling=best[2] if best is not None else old
    reference=ceiling.mean(0)
    if len(views)==2:
        modes=_profile_modes(directions,x,y,np.median(y[seam]),width)
        for weight in (.75,.50,.25):
            delta=solve(modes,weight,robust=True)
            trial=assess(_within_budget(step,delta,free,.95*strength),False,reference)
            if trial is not None and (best is None or trial[0]<best[0]):
                best=trial
        # The robust fit is a seed only. Confirm depth and curve against
        # the original result on EACH side, including after contact damping.
        seed = best[1]-step if best is not None else np.zeros_like(step)
        best = symmetric
        for attempt in range(2):
            delta = _adjust_arc(views,modes,seed,step,free,strength,ceiling)
            if delta is None or np.max(abs(delta))<.001:
                break
            for gain in (1.,.7,.35,.15):
                extra,_ = _safe_delta(base+seed,delta*gain,tri,free,origin,dtype)
                if gain==1.:
                    damped=extra
                if not extra.any():
                    continue
                result,j = _safe_delta(xyz,step+seed+extra,tri,support>0.,origin,dtype)
                if j or not np.array_equal(result[~free],step[~free]):
                    continue
                now=errors(result-step)
                if not np.isfinite(now).all() or (now[:,:2]>ceiling[:,:2]).any():
                    continue
                if now[:,:2].sum()>=ceiling[:,:2].sum()-.0001:
                    continue
                if (now[:,0]>old[:,0]).any() or (now[:,1]>old[:,1]+.14).any():
                    continue
                if now[:,1].mean()>old[:,1].mean()+.020:
                    continue
                best=(now.mean(0)@np.array([1.,.25,1.]),result,now,gain,False)
                break
            if best is not symmetric or attempt:
                break
            # Some vertices may be held by the contact guard. Restrict the
            # next search to the remaining motion, keeping all pins intact.
            ratio=np.linalg.norm(damped,axis=1)/np.maximum(np.linalg.norm(delta,axis=1),1.e-6)
            modes*=np.clip(ratio,0.,1.)[None,:,None]
        details['pairedUpdate']=best is not symmetric
    if best is None:
        return step
    _,result,now,gain,balanced=best
    shift=np.linalg.norm(result,axis=1)
    info.update(moved=int((shift>0).sum()),maxMm=float(shift.max()))
    info['parts']['upper'].update(moved=int((shift[upper_active]>0.).sum()),
                                  maxMm=float(shift[upper_active].max()))
    details.update(applied=True,after=now.tolist(),gain=gain,preserveMean=balanced,
                   peakMm=float(np.linalg.norm(result-step,axis=1).max()))
    return result
