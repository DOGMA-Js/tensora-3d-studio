"""Body-space triangle guards, including stationary vertices at the jaw."""
import numpy as np
from scipy.spatial import cKDTree
from face_auto import crossings, dot, length, normals, shared_edges, unit
from identity import _protect


def _overlap(before, after, faces, patch):
    # Keep one face index space across both tests. A remote triangle can
    # intersect the patch even when none of its own vertices was moved.
    ids = np.unique(faces[patch])
    bounds = np.vstack((before[ids], after[ids]))
    lo, hi = bounds.min(0), bounds.max(0)
    keep = np.zeros(len(faces), bool)
    for points in (before, after):
        t = points[faces]
        keep |= ((t.min(1) <= hi) & (t.max(1) >= lo)).all(1)
    return keep


def check_band(before, after, faces, patch):
    """Guard the actual body triangles, including contact with stationary skin."""
    if not np.isfinite(after).all() or not patch.any():
        return None
    keep = _overlap(before, after, faces, patch)
    local, active = faces[keep], patch[keep]
    old, new = normals(before, local), normals(after, local)
    n0, n1 = old[active], new[active]
    ratio = dot(n0, n1) / np.maximum(dot(n0, n0), 1.e-12)
    if (ratio < .095).any():
        return None
    a, b = shared_edges(local)
    near = active[a] | active[b]
    a, b = a[near], b[near]
    v0, v1 = unit(old), unit(new)
    if ((dot(v0[a], v0[b]) >= 0.) & (dot(v1[a], v1[b]) < 0.)).any():
        return None
    hits = crossings(after, local, active)
    if hits and hits - crossings(before, local, active):
        return None
    return dict(testedFaces=int(active.sum()), minProjectedAreaRatio=float(ratio.min()),
                maxProjectedAreaRatio=float(ratio.max()), addedFolds=0, addedCrossings=0)


def _new_contacts(source, final, tri, moved):
    """Return pairs newly intersecting after the area guard moves the face."""
    active = moved[tri].any(1)
    if not active.any():
        return np.empty((0, 2), int)
    keep = _overlap(source, final, tri, active)
    local, patch = tri[keep], active[keep]
    after = crossings(final, local, patch)
    if after:
        after -= crossings(source, local, patch)
    return np.flatnonzero(keep)[np.array(sorted(after), int).reshape(-1, 2)]


def _new_folds(source, final, tri, moved):
    """Check every changed facet against its neighbours, including held ones."""
    active = moved[tri].any(1)
    if not active.any():
        return np.empty((0, 2), int)
    ring = np.zeros(len(source), bool)
    ring[tri[active]] = True
    ids = np.flatnonzero(ring[tri].any(1))
    local = tri[ids]
    a, b = shared_edges(local)
    changed = active[ids[a]] | active[ids[b]]
    a, b = a[changed], b[changed]
    old = normals(source, local)
    new = normals(final, local)
    folded = (dot(old[a], old[b]) >= 0.) & (dot(new[a], new[b]) < 0.)
    return np.column_stack((ids[a[folded]], ids[b[folded]]))


def protect_contacts(body, goal, tri, non_ears, pins, dtype):
    """Retain the complete area guard without forcing adjacent lip sheets together."""
    held = np.zeros(len(goal), bool)
    constraints = goal.copy()
    count = 0
    peak_folds = 0

    def pin(points):
        points[pins] = body[pins]
        points[held] = constraints[held]

    for step in range(6):
        target = goal.copy()
        protected, minimum = _protect(body, target, non_ears, enforce=pin)
        # Include rounding to the body's export precision in the contact test.
        final = (target*.001).astype(dtype).astype(float)*1000.
        moved = np.any(target != goal, axis=1)
        pairs = _new_contacts(goal, final, tri, moved)
        folds = _new_folds(goal, final, tri, moved)
        peak_folds = max(peak_folds, len(folds))
        if not len(pairs) and not len(folds):
            report = dict(addedCrossings=0, addedFolds=0, rejectedFolds=peak_folds,
                          constrainedVertices=int(held.sum()),
                          initialNewCrossings=count, passes=step+1,
                          testedFaces=int(moved[tri].any(1).sum()),
                          maxAdjustmentMm=round(float(length(target-goal).max()), 6))
            return target, protected, minimum, report

        # A pair can already be in near contact in the unconstrained
        # solution. Restrict its largest adjustment, and let the area solver
        # re-distribute the correction to the other vertices of that patch.
        # A contact constraint can transfer strain to a neighbouring hinge.
        # Restrict each newly involved vertex relative to the unconstrained
        # solution, retaining earlier constraints until both tests pass.
        if step == 0:
            count = len(pairs)
            unrestricted = target - goal
        incident = tri[np.vstack((pairs, folds))].reshape(-1, 6)
        shift = length(target-goal)
        largest = np.unique(incident[np.arange(len(incident)), shift[incident].argmax(1)])
        fresh = largest[~held[largest]]
        constraints[largest] = goal[largest]
        constraints[fresh] += .75*unrestricted[fresh]
        held[largest] = True
    raise ValueError('얼굴 표면 교차를 안전하게 해소할 수 없습니다.')


def safe_skin(body, shift, groups, tri, skull):
    """Keep local movement continuous across the two sheets of a closed lip or eyelid."""
    skin=groups['skin_exterior']
    faces=tri[skin[tri].all(1)]
    flex=groups['skin'] & (skull==1.)
    changed=flex
    target=shift.copy()
    trace=[]
    for step in range(6):
        final=((body+target)*.001).astype('f').astype(float)*1000.
        pairs=_new_contacts(body,final,faces,changed)
        folds=_new_folds(body,final,faces,changed)
        trace.append((len(pairs),len(folds)))
        if not len(pairs) and not len(folds):
            break
        if step == 5:
            break
        bad=np.unique(faces[np.vstack((pairs,folds))])
        changed=np.zeros(len(body),bool)
        for region in [groups['upper_lip']|groups['lower_lip'],groups['left_orbital_region'],groups['right_orbital_region']]:
            if not region[bad].any():
                continue
            ids=np.flatnonzero(region)
            local=body[ids]-body[ids].mean(0)
            # Neighbouring vertices should travel together without suppressing
            # the motion of the mouth, or changing the rest of the face.
            A=np.column_stack([local,np.ones(len(ids))])
            M=np.linalg.lstsq(A,shift[ids],rcond=None)[0]
            if step >= 1:
                dst=local+shift[ids]-M[3]
                u,sv,vt=np.linalg.svd(local.T@dst)
                rot=u@np.diag([1.,1.,np.linalg.det(u@vt)])@vt
                M[:3] = rot*np.clip(sv.sum()/max((local*local).sum(),1.e-9),.85,1.15)-np.eye(3)
            gap=cKDTree(body[ids]).query(body)[0]
            ix=np.flatnonzero(flex & (gap < 10.+step))
            w=np.clip((10.+step-gap[ix])/9.,0.,1.)
            affine=(body[ix]-body[ids].mean(0))@M[:3]+M[3]
            target[ix]=shift[ix]+(affine-shift[ix])*(w*w*(3.-2.*w))[:,None]
            changed[ix]=True
        if not changed.any():
            break
    return target,trace
