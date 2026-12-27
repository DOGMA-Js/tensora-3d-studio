"""Refine the nasal dorsum with fixed cameras and a bounded sagittal tangent."""
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from mandible import jaw_mask
from neck_pose import _section
from t_face import ramp


def _midline(template, nose):
    # Use the median strip of the neutral GNM mesh, regardless of the
    # fitted subject's head rotation, scale or left/right asymmetry.
    ids = np.flatnonzero(nose & (abs(template[:, 0]) < .25))
    if len(ids) < 8:
        return np.empty(0, dtype=int)
    ids = ids[np.argsort(-template[ids, 1])]
    return ids[:np.argmax(template[ids, 2])+2]


def _turns(points):
    edges = np.diff(points[:, 1:], axis=0)
    direction = np.unwrap(np.arctan2(edges[:, 1], -edges[:, 0]))
    return np.diff(direction)


def _silhouettes(head, vertices, tri, nose, mid, tracks):
    faces = tri[nose[tri].any(1)]
    edges = np.unique(np.sort(faces[:, [[0,1], [1,2], [2,0]]].reshape(-1,2), axis=1), axis=0)
    local, inv = np.unique(edges, return_inverse=True)
    pairs = inv.reshape(-1, 2)
    views = []
    for slot in (2, 6):
        if slot not in tracks or slot not in getattr(head, 'profiles', {}):
            continue
        cam = tracks[slot][1]
        if abs(cam.R[0,2]) < .8 or cam.scale < .5:
            continue
        mask = jaw_mask(*head.profiles[slot][:2])
        top, bottom = np.sort(cam.project(vertices[mid])[[0,-1],1])
        rows = np.arange(np.ceil(top), int(bottom+3.*cam.scale), dtype=int)
        if len(rows) < 12 or rows[0] < 1 or rows[-1] >= len(mask)-1:
            continue
        strip = mask[rows]
        side = int(slot == 6)
        edge = strip.argmax(1) if not side else strip.shape[1]-1-strip[:, ::-1].argmax(1)
        projected = _section(cam.project(vertices[local]), pairs, rows)[0][:, side]
        valid = ((edge > 1) & (edge < strip.shape[1]-2) & np.isfinite(projected)
                 & (abs(projected-edge) < 5.*cam.scale))
        if valid.sum() < .75*len(rows):
            continue
        views.append((cam, rows[valid], edge[valid], side))
    return local, pairs, views


def _edge_errors(vertices, local, edges, views):
    values = []
    for cam, rows, target, side in views:
        profile = _section(cam.project(vertices[local]), edges, rows)[0][:, side]
        values.append(float(np.mean(abs(profile-target))/cam.scale))
    return np.array(values)


def _optimize(xyz, vertices, mask, tracks, template, mid, strength, geometry):
    """Find a small smooth update. Reprojection and curve limits are per view."""
    local, edges, views = geometry
    active = np.flatnonzero(mask)
    controls = np.unique(np.concatenate([t[0] for t in tracks.values()]))
    margin = cKDTree(template[~mask]).query(template[active])[0]
    basis = np.exp(-.5*(cdist(template[active],template[controls])/4.2)**2)
    basis /= np.maximum(basis.sum(1,keepdims=True),1.)
    basis *= ramp(margin,0.,5.)[:,None]
    field = np.zeros((len(xyz),len(controls)))
    field[active] = basis
    size = 3*len(controls)
    measures, weights = [], []
    for slot, (ids, camera, points, seen, trust) in tracks.items():
        source = points + vertices[ids] - xyz[ids]
        jac = camera.jacobian(source,normalized=True)
        mat = np.einsum('ikj,il->iklj',jac,field[ids]).reshape(len(ids),2,size)
        measures.append((mat,(seen-camera.project(source))/camera.scale,trust/trust.sum()))
        weights.append(1. if slot == 0 else .15)
    # Linearize the actual silhouette, not the side landmarks' depth alone.
    for cam, rows, target, side in views:
        def project(batch):
            return _section(cam.project(batch), edges, rows)[0][:,side]/cam.scale
        surface = vertices[local]
        line = project(surface)
        mat = np.empty((len(rows),size))
        for j in range(size):
            probe = surface.copy()
            probe[:,j%3] += .05*field[local,j//3]
            mat[:,j] = (project(probe)-line)/.05
        valid = np.isfinite(mat).all(1)
        if not valid.any():
            return None
        measures.append((mat[valid,None,:],(target/cam.scale-line)[valid,None],
                         np.full(valid.sum(),1./valid.sum())))
        weights.append(.10)
    weights = np.array(weights)

    def errors(z):
        values, grads = [], []
        for mat, goal, weight in measures:
            residual = mat@z-goal
            length = np.sqrt(np.sum(residual**2,axis=1)+1.e-8)
            values.append(length@weight)
            grads.append(np.einsum('ik,ikj,i->j',residual,mat,weight/length))
        return np.array(values),np.array(grads)

    # Differentiate changes in angle between successive profile edges.
    vectors = np.diff(vertices[mid],axis=0)
    angles = _turns(vertices[mid])
    ds = np.maximum(np.linalg.norm(vectors,axis=1),.5)
    db = np.diff(field[mid],axis=0)
    bending = np.diff(db/ds[:,None],axis=0)
    curvature = np.diff(vectors/ds[:,None],axis=0)
    normal = np.column_stack((np.zeros(len(vectors)),vectors[:,2],-vectors[:,1]))
    normal /= np.maximum(np.sum(vectors[:,1:]**2,axis=1)[:,None],1.e-8)
    jac = np.diff((db[:,:,None]*normal[:,None,:]).reshape(-1,size),axis=0)
    total = np.sqrt(angles**2+1.e-8).sum()
    peak = abs(angles).max()
    prior = vertices[active]-xyz[active]
    bound = np.maximum(np.linalg.norm(prior,axis=1),strength*1.55)
    start = np.zeros(size)
    initial = errors(start)[0]
    tolerance = initial*np.r_[np.full(len(tracks),.996),np.full(len(views),.993)]

    def objective(z):
        value, grad = errors(z)
        bend = bending@z.reshape(-1,3)+.2*curvature
        return (value@weights+.005*(z@z)+.10*np.sum(bend**2),
                weights@grad+.010*z+.20*(bending.T@bend).ravel())

    def constraints(z):
        turns = angles+jac@z
        shift = prior+basis@z.reshape(-1,3)
        return np.r_[tolerance-errors(z)[0],.985*total-np.sqrt(turns**2+1.e-8).sum(),
                     .992*peak-abs(turns),bound**2-np.sum(shift**2,axis=1)]

    def derivative(z):
        turns = angles+jac@z
        moved = prior+basis@z.reshape(-1,3)
        return np.vstack((-errors(z)[1],-(turns/np.sqrt(turns**2+1.e-8))@jac,
                          -np.sign(turns[:,None])*jac,(-2*basis[:,:,None]*moved[:,None,:]).reshape(-1,size)))

    solution = minimize(objective,start,method='SLSQP',jac=True,
                        constraints=[dict(type='ineq',fun=constraints,jac=derivative)],
                        options=dict(maxiter=45,ftol=1.e-7))
    if not np.isfinite(solution.x).all():
        return None
    delta = np.zeros_like(xyz)
    delta[active] = basis@solution.x.reshape(-1,3)
    delta *= min(1.,.95*strength/max(1.e-9,np.linalg.norm(delta[active],axis=1).max()))
    return delta


def refine_bridge(head, xyz, move, template, groups, tri, mask, tracks, origin, dtype, strength):
    """A failed second pass must leave the previously accepted geometry intact."""
    from feature_fit import _errors, _safe_delta
    mid = _midline(template,groups['nose_region'])
    if len(mid)<8 or 0 not in tracks or len(tracks)<2:
        return move,dict(applied=False,reason='insufficient-views')
    base = xyz+move
    geo = _silhouettes(head,base,tri,groups['nose_region'],mid,tracks)
    if len(geo[-1]) != len(tracks)-1:
        return move,dict(applied=False,reason='unreliable-silhouette')
    before = _errors(tracks,move)
    edge = _edge_errors(base,*geo)
    turns = abs(_turns(base[mid]))
    info = dict(applied=False,beforeMm=before,profileBeforeMm=edge.tolist())
    delta = _optimize(xyz,base,mask,tracks,template,mid,strength,geo)
    if delta is None:
        return move,dict(info,reason='no-stable-update')
    for gain in (1.,.75,.5,.25):
        extra,_ = _safe_delta(base,delta*gain,tri,mask,origin,dtype)
        if not extra.any():
            continue
        proposal = move+extra
        if np.linalg.norm(proposal[mask],axis=1).max()>1.55*strength+.0002:
            continue
        after = _errors(tracks,proposal)
        if after['0'] >= before['0']-.0001 or any(after[k]>before[k] for k in before):
            continue
        trial = xyz+proposal
        contour = _edge_errors(trial,*geo)
        angle = abs(_turns(trial[mid]))
        if (not np.isfinite(contour).all() or (contour>edge).any() or
                angle.max()>turns.max()+1.e-5 or angle.sum()>turns.sum()+1.e-5):
            continue
        # Recheck total strain with the earlier nasal patches present.
        safe,_ = _safe_delta(xyz,proposal,tri,np.any(proposal!=0.,axis=1),origin,dtype)
        if not np.array_equal(safe,proposal):
            continue
        info.update(applied=True,afterMm=after,profileAfterMm=contour.tolist(),gain=gain)
        return proposal,info
    return move,dict(info,reason='no-joint-improvement')
