"""Independent lip sheets and commissures on an already fitted GNM face."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.optimize import minimize
from scipy.sparse import coo_matrix, vstack
from scipy.linalg import cho_factor, cho_solve
from face_auto import normals, dot, shared_edges, crossings
from t_face import ramp


def regions(template, groups, support):
    """Split by neutral anatomy, not the current pose or the image crop."""
    x = template[:,0]
    lip = groups['upper_lip'] | groups['lower_lip']
    mid = .5*(x[lip].min()+x[lip].max())
    width = np.max(abs(x[lip]-mid))
    side = (x-mid)/max(width,1.e-6)
    active = (support>0.) & lip
    outer = abs(side) >= .76
    return dict(upper=active & ~outer & groups['upper_lip'],
                lower=active & ~outer & groups['lower_lip'],
                leftCorner=active & outer & (side>0.),
                rightCorner=active & outer & (side<0.))


def local_tracks(tracks, mask):
    out = {}
    for slot, (ix, cam, points, observed, trust) in tracks.items():
        use = mask[ix]
        if use.any():
            out[slot] = ix[use], cam, points[use], observed[use], trust[use]
    return out


def _fit(template, support, mask, tracks, balance=1.):
    """Fit only the assigned vertices, in the same frozen cameras as the face."""
    active = np.flatnonzero(mask)
    centers = np.unique(np.concatenate([t[0] for t in tracks.values()]))
    width = np.ptp(template[support>0.,0])
    radius = max(.1,.08*width)
    d = np.linalg.norm(template[active,None]-template[centers],axis=2)/radius
    kernel = np.exp(-.5*d*d)*ramp(d,3.,2.)
    kernel *= (support[active]/np.maximum(1.,kernel.sum(1)))[:,None]
    rows, targets = [], []
    for slot,(ix,cam,points,obs,trust) in tracks.items():
        jac = cam.jacobian(points,normalized=True)
        basis = kernel[np.searchsorted(active,ix)]
        mat = np.einsum('ij,ikl->iklj',basis,jac)
        w = trust*(balance if slot else 1.)
        rows.append((mat*w[:,None,None,None]).reshape(-1,3*len(centers)))
        targets.append(((obs-cam.project(points))/cam.scale*w[:,None]).ravel())
    A,b = np.vstack(rows),np.concatenate(targets)
    beta = np.linalg.solve(A.T@A+.10*np.eye(A.shape[1]),A.T@b)
    step = kernel @ beta.reshape(3,-1).T
    if len(tracks)==1:
        axis = tracks[0][1].R[2]
        step -= (step@axis)[:,None]*axis
    step *= min(1.,.95/max(1.e-9,np.linalg.norm(step,axis=1).max()))
    return step


def propose(template, support, masks, tracks, balance):
    delta = np.zeros_like(template)
    for name,mask in masks.items():
        local = local_tracks(tracks,mask)
        if 0 not in local or len(local[0][0])<2:
            continue
        delta[mask] = _fit(template,support,mask,local,1. if name.endswith('Corner') else balance)
    return delta



def _planes(a, b, new_a, new_b):
    """Find a separating plane for each pair using their original positions."""
    ea = a[:,[1,2,0]]-a
    eb = b[:,[1,2,0]]-b
    directions = np.concatenate([np.cross(ea[:,:1],ea[:,1:2]),np.cross(eb[:,:1],eb[:,1:2]),
                                np.cross(ea[:,:,None],eb[:,None,:]).reshape(-1,9,3)],axis=1)
    directions /= np.maximum(np.linalg.norm(directions,axis=-1,keepdims=True),1.e-10)
    directions = np.concatenate([directions,-directions],axis=1)
    def separation(x,y):
        return (directions@y.transpose(0,2,1)).min(2)-(directions@x.transpose(0,2,1)).max(2)
    old = separation(a,b)
    new = separation(new_a,new_b)
    sel = np.where(old>1.e-7, new, -1.e6)
    pick = (np.arange(len(a)),sel.argmax(1))
    return directions[pick],old[pick]


def _constraints(src, dst, faces, adjustable, prior):
    added = crossings(dst, faces, adjustable[faces].any(1)) - prior
    if not added:
        return np.array([],int),np.array([],int),np.empty((0,3)),np.empty(0)
    fi, fj = np.asarray(sorted(added)).T
    a,b=faces[fi],faces[fj]
    n,gap = _planes(src[a],src[b],dst[a],dst[b])
    keep = gap>1.e-7
    n=n[keep];gap=gap[keep]
    return (a[keep].repeat(3,axis=1).ravel(),np.tile(b[keep],(1,3)).ravel(),
            np.repeat(n,9,axis=0),np.repeat(np.minimum(.35*gap,.025),9))


def _strain_rows(src, dst, patch, ia, ib, index, step):
    """Linearize signed area, stretch and crease bounds at the proposed surface."""
    n0 = normals(src,patch)
    n1 = normals(dst,patch)
    a2 = np.maximum(dot(n0,n0),1.e-12)
    ratio = dot(n0,n1) / a2
    stretch = np.sqrt(dot(n1,n1)/a2)
    low = ratio<.57
    high = stretch>1.75
    single = np.flatnonzero(low | high)
    old = dot(n0[ia],n0[ib])
    ab = dot(n1[ia],n1[ib])
    fold = (old>=0.) & (ab<.006*old)
    n = len(single)+fold.sum()
    if not n:
        return None
    first = ia[fold];second = ib[fold]
    # For a fixed vector u, the gradient of u . ((b-a) x (c-a))
    # w.r.t. a is (b-c) x u, cyclically for b and c.
    component = np.r_[single,first,second]
    v = patch[component]
    pos = dst[v]
    edge = pos[:,[1,2,0]]-pos[:,[2,0,1]]
    direction = np.where(high[single,None],-n1[single],n0[single])
    grad = np.cross(edge,np.vstack((direction,n1[second],n1[first]))[:,None])
    gap = np.r_[np.where(high[single],(stretch[single]-1.69)*stretch[single],
                         .61-ratio[single])*a2[single],.035*old[fold]-ab[fold]]
    order = np.r_[np.arange(n), np.arange(len(single),n)]
    col = (3*index[v,None]+np.arange(3)).reshape(-1)
    keep = col>=0
    M = coo_matrix((grad.ravel()[keep],(np.repeat(order,9)[keep],col[keep])),
                   shape=(n,len(step))).tocsr()
    denom = np.maximum(np.sqrt(M.multiply(M).sum(axis=1).A1),1.e-9)
    # A linearization is only trusted on the side containing the reference.
    bound = np.minimum(M@step+gap,0.)/denom
    return M.multiply((1./denom)[:,None]).tocsr(),bound


def contact_pairs(template, groups, support):
    """Pair the opposing wet-line samples on the neutral mesh, never across a smile."""
    upper = np.flatnonzero((support>0.) & groups['upper_lip'])
    lower = np.flatnonzero((support>0.) & groups['lower_lip'])
    if not len(upper) or not len(lower):
        return np.empty((0,2),int)
    dist, near = cKDTree(template[lower]).query(template[upper])
    reverse = cKDTree(template[upper]).query(template[lower])[1]
    width = np.ptp(template[support>0.,0])
    paired = (dist < .025*width) & (reverse[near] == np.arange(len(upper)))
    return np.column_stack((upper[paired],lower[near[paired]]))


def _seam_rows(xyz, pairs, index, size):
    """Preserve clearance of open lips and do not deepen an existing overlap."""
    live = (index[pairs]>=0).any(axis=1)
    upper, lower = pairs[live].T
    gap = xyz[upper,1]-xyz[lower,1]
    col = (3*index[pairs[live]]+1).ravel()
    row = np.arange(len(gap)).repeat(2)
    free = col>=0
    matrix = coo_matrix((np.tile([1.,-1.],len(gap))[free],(row[free],col[free])),
                        shape=(len(gap),size)).tocsr()
    return matrix, -.65*np.maximum(gap,0.)


def constrain(xyz, delta, tri, active, pairs, axis=None):
    """Project proposed lip motions onto local contact constraints."""
    ids=np.flatnonzero(active)
    index = np.full(len(xyz),-1,int)
    index[ids]=np.arange(len(ids))
    lo,hi=xyz[ids].min(0)-2,xyz[ids].max(0)+2
    coords=xyz[tri]
    keep=((coords.min(1)<hi)&(coords.max(1)>lo)).all(1)
    patch=tri[keep|active[tri].any(1)]
    # Smoothly redistribute compression on the same sheet. All fixed vertices
    # are eliminated from the system.
    arcs=np.unique(np.sort(patch[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    arcs=arcs[active[arcs].any(1)]
    wgt=1./np.maximum(.5,np.linalg.norm(xyz[arcs[:,0]]-xyz[arcs[:,1]],axis=1))
    edge=np.zeros((len(arcs),len(ids)+1))
    np.add.at(edge,(np.arange(len(arcs)),index[arcs[:,0]]),wgt)
    np.add.at(edge,(np.arange(len(arcs)),index[arcs[:,1]]),-wgt)
    edge=edge[:,:-1]
    H=np.eye(len(ids))+.35*edge.T@edge
    chol = cho_factor(H)
    def inverse(p):
        motion = cho_solve(chol,p.reshape(-1,3),check_finite=False)
        if axis is not None:
            motion -= (motion@axis)[:,None]*axis
        return motion.ravel()
    target = inverse(delta[ids].ravel())
    step = target.copy()
    seam, bound = _seam_rows(xyz,pairs,index,len(step))
    lower=[bound]
    mats=[seam]
    prior = crossings(xyz,patch,active[patch].any(1))
    ia,ib = shared_edges(patch)
    for _ in range(10):
        dest=xyz.copy()
        dest[ids]+=step.reshape(-1,3)
        i,j,n,gap = _constraints(xyz,dest,patch,active,prior)
        area = _strain_rows(xyz,dest,patch,ia,ib,index,step)
        if area is not None:
            mats.append(area[0]);lower.append(area[1])
        if not len(i) and area is None and np.all(seam@step >= lower[0]-1.e-5):
            break
        if len(i):
            rows=np.arange(len(i))
            q=np.arange(3)
            col=np.c_[(3*index[i,None]+q),(3*index[j,None]+q)]
            M=coo_matrix((np.c_[-n,n].ravel(),(np.repeat(rows,6),np.where(col<0,len(ids)*3,col).ravel())),shape=(len(i),3*len(ids)+1)).tocsr()[:,:-1]
            bound=gap-dot(n,xyz[j]-xyz[i])
            critical = M@step < bound+1.e-5
            mats.append(M[critical]);lower.append(bound[critical])
        if not any(len(row) for row in lower):
            break
        A=vstack(mats,format='csr')
        lo0=np.concatenate(lower)
        rhs=A@target-lo0
        def objective(y):
            force=A.T@y
            move=inverse(force)
            return .5*force@move + y@rhs, A@move+rhs
        res=minimize(objective,np.zeros(len(lo0)),method='L-BFGS-B',jac=True,
                     bounds=[(0,None)]*len(lo0),options=dict(maxiter=70,ftol=1.e-12))
        if not np.isfinite(res.x).all():
            return np.zeros_like(delta)
        update=target+inverse(A.T@res.x)
        if np.max(abs(update-step))<1.e-6:
            break
        step=update
    out=np.zeros_like(delta)
    # Keep the original V30 strength envelope even after contact correction.
    moves = step.reshape(-1,3)
    peak = np.linalg.norm(moves,axis=1).max()
    out[ids]=moves*min(1.,np.linalg.norm(delta[ids],axis=1).max()/max(peak,1.e-9))
    return out


PARTS = ('upper', 'lower', 'leftCorner', 'rightCorner')


def refine(xyz, template, groups, tri, support, tracks, origin, dtype, strength, only=None):
    """Keep each region's data and motion separate; couple only at the safety step."""
    from feature_fit import _safe_delta, _errors

    masks = regions(template,groups,support)
    if only is not None and 'lips' not in only:
        masks = {name:m for name,m in masks.items() if name in only}
    stats = {}
    zero = np.zeros_like(xyz)
    active = np.zeros(len(support),bool)
    info = dict(applied=False,parts=stats,allowed=int((support>0).sum()),outsideMaxMm=0.,
                tracks={str(s):len(t[0]) for s,t in tracks.items()})
    for name,mask in masks.items():
        local = local_tracks(tracks,mask)
        stat = stats[name] = dict(applied=False,allowed=int(mask.sum()),
                                  tracks={str(s):len(t[0]) for s,t in local.items()})
        if 0 not in local or len(local[0][0])<2:
            stat['reason'] = 'insufficient-visible-tracks'
            continue
        stat['beforeMm'] = _errors(local,zero)
        if max(stat['beforeMm'].values()) < .001:
            stat['reason'] = 'already-aligned'
            continue
        active |= mask
    if not active.any():
        info['reason'] = 'insufficient-visible-tracks'
        return zero,info

    pairs = contact_pairs(template,groups,support)
    axis = tracks[0][1].R[2] if len(tracks)==1 else None
    before = info['beforeMm'] = _errors(tracks,zero)
    # Try the regular camera weights first. When the contact guard pins
    # samples, also try shifting confidence toward or away from the profiles.
    best = None
    blocked = set()
    for balance in (1./.7,1.35/.7,1.):
        target = propose(template,support,masks,tracks,balance)*strength
        target[~active] = 0.
        if not np.isfinite(target).all() or not np.any(target):
            continue
        step = constrain(xyz,target,tri,active,pairs,axis)
        for gain in (1.,.5,.25):
            move,passes = _safe_delta(xyz,step*gain,tri,active,origin,dtype)
            size = np.linalg.norm(move,axis=1)
            if size.max()<.001:
                continue
            after = _errors(tracks,move)
            if after['0'] >= before['0'] or any(after[k]>before[k] for k in before):
                continue
            if move[~active].any():
                raise ValueError('입술 고정 경계가 변경되었습니다.')
            errors = {name:_errors(local_tracks(tracks,mask),move)
                      for name,mask in masks.items() if (mask & active).any()}
            worse = {name for name,score in errors.items()
                     if score['0'] > stats[name]['beforeMm']['0']}
            if worse:
                blocked.update(worse)
                continue
            score = np.mean([after[k]/max(before[k],.01) for k in before])
            if best is None or score < best[0]:
                best = score,move,passes,gain,balance,after,errors
            break
        if best is not None and best[2]<2 and best[3]==1.:
            break

    if best is None:
        # A bad corner may stay at its original coordinates without cancelling
        # the two lips. Re-solve with that region held out of the system.
        if blocked and len(blocked)<len(masks):
            move,kept = refine(xyz,template,groups,tri,support,tracks,origin,dtype,
                               strength,set(masks)-blocked)
            for name in blocked:
                kept['parts'][name] = dict(stats[name],reason='front-regression')
            return move,kept
        info['reason']='contact-or-reprojection-guard'
        return zero,info

    _,move,passes,gain,balance,after,errors = best
    size = np.linalg.norm(move,axis=1)
    for name,error in errors.items():
        distances = size[masks[name]]
        stats[name].update(applied=bool(distances.any()),moved=int((distances>0).sum()),
                           maxMm=float(distances.max()),afterMm=error)
    info.update(applied=True,moved=int((size>0).sum()),maxMm=float(size.max()),
                outsideMaxMm=float(size[~active].max(initial=0.)),guardPasses=passes,
                gain=gain,policy='separate-contact',afterMm=after,
                pairedSamples=len(pairs),profileMultiplier=balance)
    return move,info


def refine_profile(head, xyz, step, template, groups, tri, support, ids, origin, dtype, strength, info):
    """Fit untracked vermilion depth with the mouth seam and corners frozen."""
    from neck_pose import _section
    from mandible import jaw_mask
    from feature_fit import _safe_delta
    from expression_fit import photo_vertices
    from scipy.ndimage import gaussian_filter1d
    masks = regions(template,groups,support)
    free = np.zeros(len(xyz),bool)
    for name in ('upper','lower'):
        if info['parts'].get(name,{}).get('applied'):
            free |= masks[name]
    photos = getattr(head,'profiles',{})
    views = [i for i in (2,6) if i in photos and i in head.photo_cameras]
    if not free.any() or not views or not len(ids):
        return step
    lip = groups['upper_lip'] | groups['lower_lip']
    width = np.ptp(template[lip,0])
    traced = ids[lip[ids]]
    if not len(traced):
        return step
    free[ids]=False
    # Stay off both sheets of the contact loop. Project the outer two
    # vermilion rows along Z only, fading into the commissures.
    across = abs(template[:,0])/width
    clear = cKDTree(template[traced]).query(template)[0]
    gate = free * support * ramp(across,.34,.13) * ramp(clear,.04*width,.07*width)
    di = np.flatnonzero(gate>0.)
    if not len(di):
        return step
    fields = []
    for name in ('upper','lower'):
        m = masks[name] & (gate>0.)
        if not m.any():
            continue
        y = template[:,1]
        for centre in np.percentile(y[m], [15,85]):
            fields.append(gate*m*np.exp(-.5*((y-centre)/(.044*width))**2))
    basis = np.column_stack(fields)
    basis /= np.maximum(1.,basis.sum(1))[:,None]
    selected = tri[lip[tri].any(1)]
    edges = np.unique(np.sort(selected[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),1),axis=0)
    data = {}
    base = xyz+step
    for slot in views:
        cam = head.photo_cameras[slot]
        if abs(cam.R[0,2])<.8 or cam.scale<.5:
            continue
        mask = jaw_mask(*photos[slot][:2])
        points = photo_vertices(head,base,slot)
        y = cam.project(points[lip])[:,1]
        rows = np.arange(np.ceil(y.min()),np.floor(y.max())+1).astype(int)
        if len(rows)<10 or rows[0]<0 or rows[-1]>=len(mask):
            continue
        side = int(slot==6)
        strip = mask[rows]
        target = strip.argmax(1) if not side else strip.shape[1]-1-strip[:,::-1].argmax(1)
        target = gaussian_filter1d(target.astype(float),max(.6,.24*cam.scale))
        def edge(v):
            return _section(cam.project(v),edges,rows)[0][:,side]
        proj = edge(points)
        valid = np.isfinite(proj)&(abs(proj-target)<5.5*cam.scale)&strip.any(1)
        if valid.sum()<max(8,.65*len(rows)):
            continue
        jac=[]
        for field in basis.T:
            trial=points.copy()
            trial[:,2]+=.2*field
            jac.append((edge(trial)-proj)/(.2*cam.scale))
        data[slot]=(points,cam,rows[valid],side,target[valid],
                    np.column_stack(jac)[valid],(target[valid]-proj[valid])/cam.scale)
    if not data:
        return step
    mats=[];goals=[]
    for points,cam,rows,side,target,mat,residual in data.values():
        trust = 1./np.sqrt((1.+(residual/2.)**2)*cam.scale)
        mats.append(mat*trust[:,None]);goals.append(residual*trust)
    A,b=np.vstack(mats),np.concatenate(goals)
    if not np.isfinite(A).all() or not np.isfinite(b).all():
        return step
    coeff=np.linalg.solve(A.T@A+.32*np.eye(A.shape[1]),A.T@b)
    depth=basis@coeff
    depth*=min(1.,.9/max(1.e-8,abs(depth).max()))*strength
    # Spend only the depth remaining inside the same displacement limit.
    room = np.sqrt(np.maximum(0., (.95*strength)**2-(step[:,:2]**2).sum(1)))
    depth[di] = np.clip(depth[di],-room[di]-step[di,2],room[di]-step[di,2])
    old={sl:float(np.mean(abs(row[-1]))) for sl,row in data.items()}
    info['profileDepth']=dict(beforeMm=old,applied=False)
    zonly = np.zeros_like(step)
    zonly[:,2] = depth
    for gain in (1.,.5,.25,.125):
        extra,_=_safe_delta(base,gain*zonly,tri,gate>0.,origin,dtype)
        if abs(extra).max()<.005:
            continue
        proposed=step+extra
        if np.max(np.linalg.norm(proposed,axis=1))>.951:
            continue
        guarded,n=_safe_delta(xyz,proposed,tri,support>0.,origin,dtype)
        if n or not np.array_equal(guarded[gate==0.],step[gate==0.]):
            continue
        error={}
        for slot,(points,cam,rows,side,target,mat,residual) in data.items():
            projected=cam.project(points+(guarded-step))
            gap=target-_section(projected,edges,rows)[0][:,side]
            error[slot]=float(np.mean(abs(gap))/cam.scale)
        if all(error[slot]<=old[slot] for slot in error) and sum(error.values())<sum(old.values())-.01:
            info['profileDepth'].update(applied=True,afterMm=error,gain=gain)
            shift = np.linalg.norm(guarded,axis=1)
            for name,mask in masks.items():
                if name in info['parts'] and info['parts'][name]['applied']:
                    info['parts'][name].update(maxMm=float(shift[mask].max()),
                                               moved=int((shift[mask]>0).sum()))
            info.update(moved=int((shift>0).sum()),maxMm=float(shift.max()))
            return guarded
    return step
