"""Local eyelid and lateral canthus fits on neutral GNM skin."""
import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import splu

PARTS = ('upper', 'lower', 'corner')


def regions(template, groups, support, eye):
    """Build a local eye axis from the socket rim, never from a photo crop."""
    sign = 1. if eye == 'leftEye' else -1.
    x = sign*template[:,0]
    y = template[:,1]
    rim = groups['eye_sockets'] & groups['skin_exterior'] & (x>0.)
    active = support>0.
    if rim.sum()<8 or np.ptp(x[rim])<1.:
        return {name:np.zeros_like(active) for name in PARTS}
    u = (x-x[rim].min())/np.ptp(x[rim])
    inner_y = np.median(y[rim & (u<.10)])
    outer_y = np.median(y[rim & (u>.90)])
    axis = inner_y + (outer_y-inner_y)*np.clip(u,0.,1.)
    # Preserve the inner canthus. It is a fixed anchor for the tear duct.
    active &= ~((u<-.035) & (abs(y-inner_y)<.13*np.ptp(x[rim])))
    outer = active & (u>=.95) & (abs(y-np.median(y[rim]))<.36*np.ptp(x[rim]))
    return dict(upper=active & ~outer & (y>axis), lower=active & ~outer & (y<=axis),
                corner=outer)


def _tracks(tracks, mask):
    result = {}
    for slot,(ix,cam,points,obs,w) in tracks.items():
        use = mask[ix]
        if use.sum()>=2:
            result[slot] = ix[use],cam,points[use],obs[use],w[use]
    return result


def _basis(t,tri,mask,weight,controls):
    active = np.flatnonzero(mask)
    f = tri[mask[tri].any(1)]
    a,b = f.ravel(),f[:,[1,2,0]].ravel()
    val = np.maximum(.4,np.linalg.norm(t[a]-t[b],axis=1))**-2
    edges = csr_matrix((val,(a,b)),shape=(len(t),len(t)))
    edges = edges.maximum(edges.T)[active]
    lap = diags(edges.sum(1).A1)-edges[:,active]
    # Screen the biharmonic field against fixed skin at the patch boundary.
    normal = .045*(lap.T@lap)+.05*lap+diags(.009/np.maximum(weight[active],.05))
    pick = np.searchsorted(active,controls)
    rhs=np.zeros((len(active),len(pick)))
    rhs[pick,np.arange(len(pick))]=1.
    field=splu(normal.tocsc()).solve(rhs)
    return field,field[pick]


def _fit(t,tri,mask,support,tracks,strength,balance):
    controls=np.unique(np.concatenate([row[0] for row in tracks.values()]))
    basis, kernel = _basis(t,tri,mask,support,controls)
    rows,goals=[],[]
    for slot,(ix,cam,points,obs,w) in tracks.items():
        jac=cam.jacobian(points,normalized=True)
        b=kernel[np.searchsorted(controls,ix)]
        A=np.einsum('ij,ikl->iklj',b,jac)
        trust=w * (balance if slot else 1.)
        rows.append((A*trust[:,None,None,None]).reshape(-1,3*len(controls)))
        goals.append(((obs-cam.project(points))/cam.scale*trust[:,None]).ravel())
    M=np.vstack(rows);target=np.concatenate(goals)
    beta=np.linalg.solve(M.T@M+np.kron(np.eye(3),kernel),M.T@target)
    step=basis@beta.reshape(3,-1).T
    if len(tracks)==1:
        axis=tracks[0][1].R[2]
        step-=(step@axis)[:,None]*axis
    step*=min(1.,.55/max(np.linalg.norm(step,axis=1).max(),1.e-9))*strength
    return step



def part_names(eye):
    side = 'left' if eye=='leftEye' else 'right'
    return dict(upper=side+'UpperLid',lower=side+'LowerLid',corner=side+'OuterCorner')


def _lid_pairs(template, groups, parts):
    # Pair the two free skin rims in neutral space. The permitted amount
    # of closure is assessed on the current face, not the template.
    rim = groups['eye_sockets']
    top = np.flatnonzero(parts['upper'] & rim)
    bottom = np.flatnonzero(parts['lower'] & rim)
    if not len(top) or not len(bottom):
        return np.empty((0,2),int)
    dist = abs(template[top,None,0]-template[bottom,0])
    match = dist.argmin(1)
    use = dist.min(1)<1.65
    return np.column_stack((top[use],bottom[match[use]]))


def _clearance(before, delta, pairs):
    upper, lower = pairs.T
    gap = before[upper,1]-before[lower,1]
    change = delta[upper,1]-delta[lower,1]
    return bool(np.all(change >= -.25*np.maximum(gap,0.)-1.e-6))


def _guard(base, initial, delta, tri, active, pairs, origin, dtype):
    # An accepted step must be safe both relative to the registered eye
    # and to the untreated mesh, including the globe and stationary skin.
    from feature_fit import _safe_delta
    from scipy.spatial import cKDTree
    from t_face import ramp
    prior = base+initial
    full = active | np.any(initial!=0.,axis=1)
    for attempt in range(4):
        change,retries = _safe_delta(prior,delta,tri,active,origin,dtype)
        overall,repairs = _safe_delta(base,initial+change,tri,full,origin,dtype)
        if not repairs and _clearance(prior,change,pairs):
            return change,attempt+retries
        if not repairs:
            delta = change*.5
            continue
        bad = active & (np.linalg.norm(overall-initial-change,axis=1)>.00001)
        if not bad.any():
            break
        d = cKDTree(prior[bad]).query(prior[active])[0]
        delta = change.copy()
        delta[active] *= ramp(d,0.,2.)[:,None]
    return np.zeros_like(delta),4


def refine(eye, xyz, initial, template, groups, tri, support, tracks,
           origin, dtype, strength, only=None):
    from feature_fit import _errors
    parts = regions(template,groups,support,eye)
    keys = part_names(eye)
    pairs = _lid_pairs(template,groups,parts)
    details, observations = {}, {}
    registered = {k:(ix,cam,p+initial[ix],obs,trust)
                  for k,(ix,cam,p,obs,trust) in tracks.items()}
    for name,mask in parts.items():
        if only is not None and eye not in only and keys[name] not in only:
            continue
        rows = _tracks(registered,mask)
        info = details[name] = dict(applied=False,allowed=int(mask.sum()),
                                    tracks={str(k):len(row[0]) for k,row in rows.items()})
        if 0 not in rows or len(rows[0][0])<3 or strength<=0.:
            info['reason'] = 'insufficient-visible-tracks'
            continue
        info['beforeMm'] = _errors(rows,np.zeros_like(xyz))
        if info['beforeMm']['0']<.001:
            info['reason'] = 'already-aligned'
            continue
        observations[name] = rows
    if not observations:
        return initial,details

    # Fit each region to its own observed landmarks in the frozen cameras.
    # If the lateral and frontal observations disagree, retry only that patch.
    active = np.logical_or.reduce([parts[n] for n in observations])
    from scipy.spatial import cKDTree
    rim = groups['eye_sockets'] & groups['skin_exterior'] & (support>0.)
    dist = cKDTree(template[rim]).query(template)[0]
    emphasis = 1.+.8*np.exp(-.5*(dist/2.25)**2)
    delta = np.zeros_like(xyz)
    retry = set(observations)
    # Prioritise the observed lid line as well as the entire permitted patch.
    # A dense row of cheek-adjacent tracks cannot outvote a displaced eyelid.
    line = dist <= .10*np.ptp(template[rim,0])
    margins = {}
    for name,rows in observations.items():
        margin = _tracks(rows,line)
        # A per-view edge check is independent of the solver's confidence weights.
        margins[name] = {k:(ix,cam,points,target,np.ones_like(w))
                         for k,(ix,cam,points,target,w) in margin.items()}
    for name,rows in margins.items():
        if rows:
            details[name]['rimBeforeMm'] = _errors(rows,np.zeros_like(xyz))
    # Densely tracked lateral and frontal photographs may disagree in Y.
    # Bisect their relative weight per patch, never across the entire eye.
    bounds = {name:[.25,4.] for name in observations}
    for attempt in range(7):
        for name in retry:
            mask = parts[name]
            if attempt == 6:
                active[mask] = False
                delta[mask] = 0.
                details[name]['reason'] = 'contact-or-reprojection-guard'
                continue
            rows = observations[name]
            lo,hi = bounds[name]
            balance = np.sqrt(lo*hi)
            fit_rows = {s:(ix,cam,points,obs,trust*emphasis[ix])
                        for s,(ix,cam,points,obs,trust) in rows.items()}
            proposal = _fit(template,tri,mask,support,fit_rows,strength,balance)
            # Bound the total movement from the common face, not just this pass.
            target = initial[mask]+proposal
            target *= np.minimum(1.,.95*strength/np.maximum(
                np.linalg.norm(target,axis=1),1.e-9))[:,None]
            delta[mask] = target-initial[mask]
            details[name]['profileMultiplier'] = balance
        if not active.any() or not np.isfinite(delta).all():
            break
        extra,passes = _guard(xyz,initial,delta,tri,active,pairs,origin,dtype)
        retry = set()
        for name,rows in observations.items():
            if not active[parts[name]].any():
                continue
            after = _errors(rows,extra)
            before = details[name]['beforeMm']
            rim_after = _errors(margins[name],extra)
            lost_edge = any(err>details[name]['rimBeforeMm'][k] for k,err in rim_after.items())
            if lost_edge or after['0'] >= before['0'] or any(after[k]>v for k,v in before.items()):
                retry.add(name)
                front_lost = after['0'] >= before['0'] or (
                    '0' in rim_after and rim_after['0']>details[name]['rimBeforeMm']['0'])
                bounds[name][1 if front_lost else 0] = details[name]['profileMultiplier']
        if retry:
            continue
        if extra[~active].any():
            raise ValueError('눈꺼풀 보정 영역 밖의 정점이 변경되었습니다.')
        for name,rows in observations.items():
            size = np.linalg.norm(extra[parts[name]],axis=1)
            if size.max()>0.:
                details[name].update(applied=True,moved=int(np.count_nonzero(size)),
                                     maxMm=float(size.max()),afterMm=_errors(rows,extra),
                                     rimAfterMm=_errors(margins[name],extra),guardPasses=passes)
        return initial+extra,details
    for name in observations:
        details[name].setdefault('reason','contact-or-reprojection-guard')
    return initial,details
