"""Multi-view upper-body silhouette fitting on the native, posed GNM skin.

Local coordinates below are thousandths of standing height, +Y down.
Only the final bounded displacement is converted to world metres.
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import diags, hstack, csr_matrix, eye
from scipy.sparse.linalg import spsolve

if __package__:
    from .runtime import BODY
else:
    from runtime import BODY

PARTS = ('shoulder', 'upperArm', 'axilla', 'lateralChest')


def _ramp(x, a, b):
    t = np.clip((x-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def regions(coords, groups):
    """Separate anatomical observations with a continuous shoulder/arm cuff."""
    with np.load(BODY, allow_pickle=False) as ref:
        joint_names = ref['joint_names'].tolist()
        joints = ref['joint_regressor'] @ coords
        dominant = ref['skinning_weights'].argmax(0)
        waist = ref['template_joint_positions'][joint_names.index('spine_2'), 1]
        height = ref['template_vertex_positions'][:, 1]
    side = coords[:, 0] > 0.
    def joint(key):
        return np.where(side[:, None], joints[joint_names.index('left_'+key)],
                         joints[joint_names.index('right_'+key)])
    shoulder, elbow = joint('arm'), joint('elbow')
    x, y = np.abs(coords[:, 0]), coords[:, 1]
    start, stop = abs(shoulder[:, 0]), abs(elbow[:, 0])
    length = np.maximum(stop-start, 30.)
    along = (x-start)/length
    axis = shoulder[:, 1]+np.clip(along, 0., 1.)*(elbow[:, 1]-shoulder[:, 1])
    allowed = groups['skin_exterior'] & ~groups['head']
    for k in ('left_forearm', 'right_forearm', 'left_hand', 'right_hand'):
        allowed &= ~groups[k]
    held = [i for i, key in enumerate(joint_names)
            if key in ('neck','head','left_elbow','right_elbow') or 'hand' in key]
    allowed &= ~np.isin(dominant, held)
    allowed &= (height > waist) | np.isin(dominant, [joint_names.index('left_arm'),
                                                    joint_names.index('right_arm')])
    # Keep the sternum, clavicle roots, chest apices and abdominal wall fixed.
    inner = start*(.38+.27*_ramp(y-axis, 6., 68.))
    support = (_ramp(x, inner, inner+33.) * _ramp(stop-x, 9., 53.) *
               _ramp(y, 95., 132.) * _ramp(y-axis, 164., 103.)) * allowed
    # Do not generate a hard seam at the fixed neck cut or elbow.
    locked = (groups['skin_exterior'] & ~allowed)
    active = np.flatnonzero(support > 0.)
    if len(active) and locked.any():
        clearance = cKDTree(coords[locked]).query(coords[active])[0]
        support[active] *= _ramp(clearance, 0., 38.)
    # Partition of unity across the anatomical borders. The four fields
    # have separate observations and parameters, with shared seam vertices.
    arm = _ramp(along, .22, .54)
    top = _ramp(y-axis, 9., -21.)
    chest = _ramp(y-axis, 35., 83.)
    pit = 1.-top-chest
    masks = np.stack([(1.-arm)*top, arm, (1.-arm)*pit, (1.-arm)*chest])
    return masks*support, axis


def _basis(coords, support, parts):
    """Regularized field of overlapping controls, scaled to an upper limb."""
    ids = np.flatnonzero(support > 0.)
    _, k = np.unique(np.rint(coords[ids]/17.), axis=0, return_index=True)
    field = cKDTree(coords[ids]).sparse_distance_matrix(
        cKDTree(coords[ids[k]]), 62., output_type='coo_matrix')
    field.data = np.exp(-.5*(field.data/22.)**2)*_ramp(field.data, 62., 48.)
    b = field.tocsr()
    b = diags(support[ids]/np.maximum(1., b.sum(1).A1)) @ b
    # Distinct compact control sets per part, with the same smoothing at
    # their common margins. Normalize rows so shared areas are not doubled.
    blocks = []
    for mask in parts:
        local = mask[ids]/np.maximum(1.e-8, support[ids])
        piece = diags(local) @ b
        piece.eliminate_zeros()
        if piece.nnz:
            blocks.append(piece[:,np.unique(piece.indices)])
    return ids, hstack(blocks,format='csr')


def _views(photos, coords, surface):
    from body_silhouettes import _rotation, _span
    from body_projection import PerspectiveCamera, outline, boundary
    views = {}
    span = _span(photos[0])
    for slot, photo in sorted(photos.items()):
        orient = _rotation(slot, photo, span)
        if orient is None:
            continue
        c, s = orient
        R = np.array([[c,0.,s],[0.,1.,0.],[-s,0.,c]])
        cam = PerspectiveCamera(R, np.zeros(3), photo.step, 0.,
                                np.array([photo.cx, photo.top]))
        curve = outline(photo.mask)
        if len(curve)<50:
            continue
        # Register lateral offsets on the stationary ribcage, below the arm.
        if slot:
            projected = cam.project(coords)
            edge = boundary(projected, surface, photo.mask.shape)
            if not len(edge):
                continue
            row = np.rint(edge[:,1]).astype(int)
            low = np.full(len(photo.mask), np.inf)
            high = np.full(len(photo.mask), -np.inf)
            np.minimum.at(low, row, edge[:,0]); np.maximum.at(high, row, edge[:,0])
            y = photo.iy(np.arange(365, 470, 3))
            valid = (low[y] < high[y]) & (photo.rows[y, 0] >= 0)
            if valid.sum()<12:
                continue
            y = y[valid]
            offset = np.median(photo.rows[y].mean(1)-.5*(low[y]+high[y]))
            if abs(offset)>90*photo.step:
                continue
            cam.offset[0] += offset
        upper = (curve[:,1]-photo.top)/photo.step
        curve = curve[(upper>92.) & (upper<393.)]
        if len(curve)>20:
            views[slot] = (cam, photo, cKDTree(curve))
    return views


def arm_interval(mask, col, center):
    """Only the connected foreground interval that contains the arm axis.

    In particular a second foreground run near the hip cannot contribute
    to either arm edge. Use a half-open interval, like body.intervals.
    """
    is_arm = mask[center, col].astype(bool)
    y = np.arange(len(mask))[:, None]
    column = mask[:, col] != 0
    first = np.where((y<center) & ~column, y+1, 0).max(0)
    last = np.where((y>center) & ~column, y, len(mask)).min(0)
    return first, last, is_arm


def _samples(cam, photo, tree, pos, surface, ids, axis, slot):
    """Use the same projected triangle union as the face contour solver."""
    from body_projection import boundary
    proj = cam.project(pos)
    outline = boundary(proj, surface, photo.mask.shape)
    if not len(outline):
        return None
    near = cKDTree(outline).query(proj[ids])[0]/cam.scale
    local = np.flatnonzero(near<2.4)
    k = ids[local]
    if not len(k):
        return None
    dist, target = tree.query(proj[k])
    delta = (tree.data[target]-proj[k])/cam.scale
    # Explicitly pair upper and lower arm edges. A distant disconnected
    # thigh at the same X must never become an underside observation.
    if slot in (0,4):
        col = np.rint(proj[k,0]).astype(int).clip(0, photo.mask.shape[1]-1)
        center = photo.iy(axis[k])
        first, last, is_arm = arm_interval(photo.mask, col, center)
        upper = pos[k,1] < axis[k]
        end = np.where(upper, first, last)
        # Near a steep, curving armpit use the nearest point on the arc.
        good = is_arm & (upper | ((last-first)<135*cam.scale))
        direct = (end-proj[k,1])/cam.scale
        good &= abs(direct) < np.maximum(1.35*dist/cam.scale, 2.5)
        delta[good,0] = 0.
        delta[good,1] = direct[good]
    length = np.linalg.norm(delta,axis=1)
    gain = _ramp(near[local],2.4,1.)*_ramp(length,45.,24.)/np.sqrt(1.+(length/15.)**2)
    # Only anterior and posterior images see both folds without foreshortening.
    if slot==4:
        gain *= .68
    elif slot:
        gain *= .14 if slot%2 else .25
    use = gain>.003
    if not use.any():
        return None
    return local[use],delta[use],gain[use]


def _solve(pos, tri, supports, axis, photos, only=None):
    from body_projection import projected_rows, solve_field
    selected = supports.sum(0) if only is None else supports[PARTS.index(only)]
    if not np.any(selected):
        return np.zeros_like(pos), []
    parts = supports if only is None else [selected]
    ids, basis = _basis(pos, selected, parts)
    zones = supports[:,ids].argmax(0)
    views = _views(photos, pos, tri)
    logs = []
    result = pos.copy()
    for it in range(3):
        matrices, targets, counts = [], [], {}
        for slot,(cam,photo,tree) in views.items():
            data = _samples(cam, photo, tree, result, tri, ids, axis, slot)
            if data is None:
                continue
            active, gap, trust = data
            counts[slot] = np.bincount(zones[active],minlength=len(PARTS)).tolist()
            gain = np.repeat(np.sqrt(trust)[:, None], 2, axis=1)
            if slot not in (0,4):
                gain[:, 1] *= .50
            for block,target in projected_rows(cam, result[ids[active]], basis[active], gap, gain):
                matrices.append(block)
                targets.append(target)
        if not matrices:
            break
        delta = basis @ solve_field(matrices, targets, .26+.07*it)
        result[ids] += .88*delta
        logs.append(counts)
    return result-pos, logs


def propose(model, v, photos, only=None):
    scale = 1000./np.ptp(v[:,1])
    frame = np.array([scale, -scale, scale])
    p = (v.astype(float)-[0,v[:,1].max(),0])*frame
    supports, axis = regions(p,model.groups)
    skin = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    # Only include triangles needed to form the continuous upper silhouette.
    surface = skin[p[skin,1].min(1)<510.]
    delta, log = _solve(p, surface, supports, axis, photos, only)
    return delta/frame,supports,log


def _smooth(v,delta,tri,radius=11.,max_gradient=.48):
    allowed=np.any(delta!=0.,1)
    patch=tri[allowed[tri].any(1)]
    ids=np.unique(patch)
    local=np.searchsorted(ids,patch)
    edges=np.unique(np.sort(local[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),1),axis=0)
    a,b=edges.T
    distance=np.maximum(.5,np.linalg.norm(v[ids[a]]-v[ids[b]],axis=1))
    weights=1./distance**2
    movable=allowed[ids]
    average=csr_matrix((weights,(a,b)),shape=(len(ids),)*2)
    average=average+average.T
    lap=diags(average.sum(1).A1)-average
    system=eye(len(ids))+radius**2/3.*lap
    out=delta.copy()
    out[ids[movable]]=spsolve(system.tocsr()[movable][:,movable].tocsc(),delta[ids[movable]])
    # Bound the spatial gradient of the displacement. A conflict at a
    # pinned seam must be repaired on the moving side only.
    x=out[ids]
    for it in range(28):
        diff=x[b]-x[a]
        gain=1.-max_gradient*distance/np.maximum(np.linalg.norm(diff,axis=1),1.e-10)
        active=gain>1.e-4
        if not active.any():break
        force=np.zeros_like(x)
        update=diff[active]*gain[active,None]
        ia,ib=a[active],b[active]
        np.add.at(force,ia,update);np.add.at(force,ib,-update)
        degree=np.bincount(np.r_[ia,ib],minlength=len(ids))
        x[movable]+=force[movable]*(.65/np.maximum(degree[movable],1))[:,None]
    out[ids]=x
    return out


def _clearance(before,delta,tri,ref):
    """Restrict inward translation from the raised-arm fit in local humeral coordinates (mm)."""
    names=ref['joint_names'].tolist()
    arms=[names.index(k+'_arm') for k in ('right','left')]
    sign=np.where(before[:,0]>0.,1.,-1.)
    shoulder=(ref['joint_regressor'][arms]@before)[(sign>0.).astype(int)]
    scale=np.ptp(before[:,1])/1700.
    x=(np.abs(before[:,0])-np.abs(shoulder[:,0]))/scale
    y=(shoulder[:,1]-before[:,1])/scale
    arm=_ramp(ref['skinning_weights'][arms].sum(0).astype(float),.08,.85)
    keep=np.any(delta!=0.,axis=1)
    thick=(y>8.)&(x<128.)&(x>21.)&(arm>.4)&keep
    if not thick.any():return delta
    # A large downward expansion fills a T-pose hollow but may close
    # the axillary space in adduction. Redistribute part along the limb.
    down=max(0.,np.percentile(-delta[thick,1],95)/scale)
    risk=_ramp(down,2.,15.)
    high=_ramp(down,16.,28.)
    stretch=(17.-3.*high)*risk
    taper=(3.+high)*risk
    lift=(3.+12.*high)*risk
    ratio=(.50-.36*high)*risk
    cuff=_ramp(y,-35.,36.)*_ramp(x,209.,122.)*_ramp(x,-50.,4.)
    zone=_ramp(y,-32.,24.)*_ramp(x,139.,74.)*_ramp(x,-50.,-4.)
    out=delta.copy()
    out[:,1]-=np.minimum(out[:,1],0.)*zone*ratio
    out[:,0]+=sign*(stretch*arm*cuff-(1.-arm)*zone*_ramp(y,197.,124.)*taper)*scale
    out[:,1]+=scale*lift*_ramp(x,70.,127.)*_ramp(x,195.,145.)*_ramp(y,0.,52.)*arm
    out[:,1]+=scale*4.*risk*(1.-high)*zone*(4.*arm*(1.-arm))
    out[~keep]=0.
    return _smooth(before,out,tri,radius=0.,max_gradient=.44)



def _guard(before, trial, faces, moved):
    """Test the rounded mesh, including triangles across fixed boundaries."""
    from face_auto import dot, normals
    from body_guard import check_band
    patch = moved[faces].any(1)
    if not patch.any() or not np.isfinite(trial).all():
        return None
    local = faces[patch]
    a, b = normals(before, local), normals(trial, local)
    square = np.maximum(dot(a, a), 1.e-12)
    ratio = dot(a, b)/square
    if np.any((ratio < .55) | (ratio > 1.70) | (dot(b,b)>3.24*square)):
        return None
    def lengths(v):
        edges = v[local]-v[local[:, [1,2,0]]]
        return np.linalg.norm(edges, axis=2)
    change = lengths(trial)/np.maximum(lengths(before),1.e-9)
    if change.min() < .60 or change.max() > 1.60:
        return None
    safety = check_band(before, trial, faces, patch)
    if safety is not None:
        safety.update(minEdgeRatio=float(change.min()), maxEdgeRatio=float(change.max()))
    return safety


def _silhouette_error(vertices, tri, views, anchor, scale):
    """Check both directions of the outline error on front and rear views.

    Measure physical size before matching. Do not re-register a camera to
    the proposed result. Exclude the head cut, wrist and central chest.
    """
    from body_projection import boundary, outline
    points = (vertices - anchor)*[scale, -scale, scale]
    faces = tri[points[tri,1].min(1)<480.]
    values = {}
    for slot in (0, 4):
        if slot not in views:
            continue
        photo = views[slot]
        pixel = points[:, :2]*[photo.step*(1 if slot==0 else -1), photo.step]
        center = [photo.cx, photo.top]
        model = (boundary(pixel+center, faces, photo.mask.shape)-center)/photo.step
        target = (outline(photo.mask)-center)/photo.step
        if min(len(model), len(target)) < 50:
            continue
        for sign in (-1, 1):
            losses = []
            for src, dst in ((model, target), (target, model)):
                x, y = src.T
                use = (sign*x>60.) & (sign*x<222.) & (y>114.) & (y<332.)
                if use.sum()<20:
                    break
                losses.append(np.minimum(cKDTree(dst).query(src[use])[0], 35.).mean())
            if len(losses)==2:
                values[str(slot)+('L' if sign<0 else 'R')] = float(np.mean(losses))
    return values


def _notch(before, trial, tri, photos, allowed):
    """Locate the diagonal tangent where the arm and ribcage diverge.

    Nearest-point matching can slide along the chest instead of finding
    the tip of a narrow concavity. Preserve the two branches by measuring
    the gap from outside along the bisector, in both axial cameras.
    """
    from body_projection import boundary, outline
    scale = 1000./np.ptp(before[:, 1])
    photo = photos[0]
    offset = np.array([photo.cx, photo.top])
    pos = (trial-[0., before[:, 1].max(), 0.])*[scale, -scale, scale]
    faces = tri[pos[tri, 1].min(1)<440.]
    edge = (boundary(pos[:, :2]*photo.step+offset, faces, photo.mask.shape)-offset)/photo.step
    sources = []
    for view in (0,4):
        if view in photos:
            ref = photos[view]
            pts = (outline(ref.mask)-[ref.cx,ref.top])/ref.step
            if view==4:
                pts[:,0] *= -1.
            sources.append(pts)
    shift = np.zeros_like(before)
    with np.load(BODY, allow_pickle=False) as data:
        joints = data['joint_regressor']@pos
        names = data['joint_names'].tolist()
    for sign,side in ((1,'left'),(-1,'right')):
        x0,y0,_ = joints[names.index(side+'_arm')]
        def tangent(points):
            x,y = sign*points[:,0],points[:,1]
            use = (x>max(30.,abs(x0)-46.)) & (x<abs(x0)+85.) & (y>y0+9.) & (y<y0+123.)
            if use.sum()<12:
                return None
            path = points[use]
            r = path[:,0]*sign+path[:,1]
            return np.median(path[r<r.min()+1.9],axis=0)
        anchor = tangent(edge)
        observed = [q for q in map(tangent,sources) if q is not None]
        if anchor is None or not observed:
            continue
        gap = np.mean(observed,0)-anchor
        amount = -(sign*gap[0]+gap[1])
        if not 3. < amount < 27.:
            continue
        distance = (pos[:,:2]-anchor)/[9.,21.]
        weight = np.exp(-.5*(distance*distance).sum(1))*min(1., np.sqrt(amount/10.))
        shift[:,1] += weight*min(amount,.8*max(0.,-gap[1])+.2*amount,10.)/scale
        shift[:,0] += weight*np.clip(gap[0],-3.,3.)*.36/scale
    shift[~allowed] = 0.
    return shift


def refine(model, vertices, photos, only=None):
    """Fit native shoulder, arm, axillary fold and lateral chest controls."""
    info = dict(applied=False, method='multi-view-upper-contours', regions={})
    if 0 not in photos:
        return vertices, dict(info, reason='no-front')
    motion, masks, trace = propose(model, vertices, photos, only)
    info['samples'] = trace
    before = vertices.astype(float)*1000.
    if not trace or not np.isfinite(motion).all() or np.abs(motion).max()<.00005:
        return vertices, dict(info, reason='insufficient-contour')
    delta = _smooth(before, 1000.*motion, model.tri)
    if only is None:
        with np.load(BODY, allow_pickle=False) as ref:
            delta = _clearance(before, delta, model.tri, ref)
    # Limit the correction by subject height and retain exact fixed points.
    peak = float(np.linalg.norm(delta,axis=1).max())
    delta *= min(1., .025*np.ptp(before[:,1])/max(peak,1.e-8))
    selection = np.any(delta!=0.,axis=1)
    skin = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    anchor = [0., before[:,1].max(), 0.]
    scale = 1000./np.ptp(before[:,1])
    baseline = _silhouette_error(before, skin, photos, anchor, scale)
    if not baseline:
        return vertices, dict(info, reason='no-visible-outline')
    info['outlineBefore'] = baseline
    for strength in (1., .9, .8, .7, .55, .40, .25):
        trial = vertices.copy()
        trial[selection] = (before[selection]+strength*delta[selection])*.001
        rounded = trial.astype(float)*1000.
        moved = np.any(trial!=vertices,axis=1)
        check = _guard(before,rounded,model.tri,moved)
        if check is None:
            continue
        if only is None:
            relief = _notch(before, rounded, skin, photos, moved)
            if np.any(relief):
                for amount in (.64, .40, .25, .12):
                    lifted = trial.copy()
                    lifted[moved] = (rounded[moved]+amount*relief[moved])*.001
                    placed = lifted.astype(float)*1000.
                    checked = _guard(before, placed, model.tri, moved)
                    if checked is not None:
                        trial, rounded, check = lifted, placed, checked
                        info['foldReliefMm'] = float(amount*np.max(np.linalg.norm(relief,axis=1)))
                        break
        error = _silhouette_error(rounded, skin, photos, anchor, scale)
        if (error.keys()!=baseline.keys() or sum(error.values()) >= sum(baseline.values())
                or any(error[k] > baseline[k]+.25 for k in error)):
            continue
        info['outlineAfter'] = error
        length = np.linalg.norm(rounded-before,axis=1)
        owner = masks.argmax(0)
        for i, key in enumerate(PARTS):
            keep = moved & (owner==i)
            info['regions'][key] = dict(vertices=int(keep.sum()),
                peakMm=float(length[keep].max(initial=0.)))
        info.update(applied=True, strength=strength, guard=check,
                    vertices=int(moved.sum()), peakMm=float(length.max()))
        return trial, info
    return vertices, dict(info,reason='surface-or-outline-guard')
