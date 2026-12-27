"""Fit a linear inset for mouth lining and gingiva at expression contacts.

All public geometry is in native GNM metres. Collision tests and safety
thresholds use millimetres. Only the supplied expression basis is writable.
"""
import numpy as np
from scipy.spatial import cKDTree

def _pierces(edges, triangles):
    """Segment/triangle tests with the same boundary tolerances as face_auto."""
    def dot(a, b):
        return np.einsum('ij,ij->i', a, b)

    origin = triangles[:, 0]
    u, v = triangles[:, 1] - origin, triangles[:, 2] - origin
    hit = np.zeros(len(edges), dtype=bool)
    for i in range(3):
        start = edges[:, i]
        ray = edges[:, (i + 1) % 3] - start
        offset = start - origin
        h, k = np.cross(ray, v), np.cross(offset, u)
        det = dot(u, h)
        det[abs(det) < 1.e-10] = np.nan
        x, y, z = dot(offset, h)/det, dot(ray, k)/det, dot(v, k)/det
        hit |= ((x >= -1.e-9) & (y >= -1.e-9) & (x + y <= 1.000000001) &
                (z > 1.e-9) & (z < .999999999))
    return hit


def _bounds(xyz, faces):
    lo, hi = xyz.min(0)[faces].min(1), xyz.max(0)[faces].max(1)
    return lo, hi, (lo + hi)*.5, (hi - lo).max(1)*.5


def _candidates(xyz, inside, outside):
    """Conservative swept boxes for a short run of expression samples."""
    lo, hi, centers, radii = _bounds(xyz, inside)
    a, b, targets, sizes = _bounds(xyz, outside)
    buckets = np.ceil(np.log2(np.maximum(sizes, .25))).astype(int)
    left, right = [], []
    for power in np.unique(buckets):
        ids = np.flatnonzero(buckets == power)
        near = cKDTree(targets[ids]).query_ball_point(
            centers, radii + 2.**power + 1.e-5, p=np.inf)
        i = np.repeat(np.arange(len(inside)), list(map(len, near)))
        j = ids[np.concatenate(near).astype(int)]
        overlap = ((hi[i] >= a[j]) & (lo[i] <= b[j])).all(1)
        left.append(i[overlap])
        right.append(j[overlap])
    return np.concatenate(left), np.concatenate(right)


def _hits(xyz, inside, outside):
    """Return (probe, interior triangle, skin triangle) for through-crossings."""
    hits = []
    for start in range(0, len(xyz), 48):
        points = xyz[start:start+48]
        i, j = _candidates(points, inside, outside)
        if not len(i):
            continue
        left, ii = np.unique(i, return_inverse=True)
        right, jj = np.unique(j, return_inverse=True)
        a, b = points[:, inside[left]], points[:, outside[right]]
        frame, pair = np.nonzero(((a.max(2)[:, ii] >= b.min(2)[:, jj]) &
                                  (a.min(2)[:, ii] <= b.max(2)[:, jj])).all(2))
        i, j = i[pair], j[pair]
        v, w = a[frame, ii[pair]].astype(float), b[frame, jj[pair]].astype(float)
        normal = np.cross(w[:, 1] - w[:, 0], w[:, 2] - w[:, 0])
        depth = np.einsum('ijk,ik->ij', v - w[:, :1], normal)
        sel = np.flatnonzero((depth.min(1) <= 0.) & (depth.max(1) >= 0.))
        v, w = v[sel], w[sel]
        pick = sel[_pierces(v, w) | _pierces(w, v)]
        if len(pick):
            hits.append(np.stack([frame[pick]+start, i[pick], j[pick]], axis=1))
    return np.concatenate(hits) if hits else np.empty((0, 3), int)


def _separation(a, b, direction):
    """Distance for two triangles to separate along a prescribed inward ray."""
    # The two facet normals and the nine edge cross products are separating
    # axes. After normalization an inward step d lowers the support by d.
    da, db = np.roll(a, -1, axis=1) - a, np.roll(b, -1, axis=1) - b
    axes = np.concatenate([np.cross(da[:, 0], da[:, 1])[:, None],
                           np.cross(db[:, 0], db[:, 1])[:, None],
                           np.cross(da[:, :, None], db[:, None]).reshape(-1, 9, 3)], 1)
    den = np.einsum('pki,pi->pk', axes, direction)
    valid = abs(den) > 1.e-10
    axes /= np.where(valid, den, 1.)[:, :, None]
    p = np.einsum('pki,pji->pkj', axes, a - b[:, :1]).max(2)
    q = np.einsum('pki,pji->pkj', axes, b - b[:, :1]).min(2)
    return np.where(valid, p - q, np.inf).min(1)


def _inset(xyz, inside, outside, hits, movable, lip, height, weights):
    k, i, j = hits.T
    a = xyz[k[:, None], inside[i]].astype(float)
    b = xyz[k[:, None], outside[j]].astype(float)
    normals = np.cross(b[:, 1] - b[:, 0], b[:, 2] - b[:, 0])
    normals /= np.maximum(1.e-10, np.linalg.norm(normals, axis=1)[:, None])
    # The rolled lip can face back into the mouth. Separate the adjacent
    # lining towards its own jaw, with a shallow posterior component. The
    # template identifies the jaw even as the two lip margins approach.
    rolled = lip[outside[j]].all(1)
    vertical = np.sign(height[inside[i[rolled]]].mean(1))
    normals[rolled] = np.column_stack([np.zeros(rolled.sum()), -vertical,
                                       np.full(rolled.sum(), .2)])/np.sqrt(1.04)
    # One vertex can touch the cheek in a smile and the underside of a lip
    # in a pucker. Keep the two contact directions independent during fitting.
    ids, corners = np.unique(inside[i], return_inverse=True)
    corners = corners.reshape(-1, 3)
    direction = np.zeros((len(xyz), len(ids), 3))
    np.add.at(direction, (k[:, None], corners), normals[:, None])
    direction /= np.maximum(1.e-10, np.linalg.norm(direction, axis=2, keepdims=True))
    depth = _separation(a, b, direction[k[:, None], corners].mean(1))
    # Retain clearance at edge-edge contacts. Vertices already behind the
    # local skin plane need no additional movement, especially near teeth.
    projected = np.einsum('pij,pj->pi', a - b[:, :1], normals)
    amount = np.minimum(depth[:, None] + .12, np.maximum(0., projected + .12))
    amount[rolled] = depth[rolled, None] + .12
    goal = np.zeros((len(xyz), len(ids)))
    np.maximum.at(goal, (k[:, None], corners), amount)
    keep = movable[ids] & (goal.max(0) > 0.)
    if not keep.any() or not np.isfinite(goal[:, keep]).all():
        return None
    # Fit the entire drive library at once. Extra weight on intersecting
    # samples limits bleed into unrelated motions. Zero weights stay neutral.
    selected = np.zeros_like(movable)
    selected[ids[keep]] = True
    contact = weights[goal[:, keep].max(1) > 0.]
    target = (goal[:, keep, None]*direction[:, keep]).reshape(len(xyz), -1)
    gram = weights.T @ weights + 6.*(contact.T @ contact)
    gram.flat[::len(gram)+1] += .2
    gains = np.linalg.solve(gram, 7.*(weights.T @ target))
    return selected, -gains.reshape(len(gains), -1, 3)*.001


def _area_range(vertices, tri, ids, channels, basis, trial, weights):
    """Measure the projected area of every incident face, including lip seams."""
    incident = tri[np.isin(tri, ids).any(1)]
    local, inv = np.unique(incident, return_inverse=True)
    faces = inv.reshape(incident.shape)
    source = basis[np.ix_(channels, local)]
    result = source.copy()
    result[:, np.searchsorted(local, ids)] = trial
    def normals(delta):
        shift = (weights @ delta.reshape(weights.shape[1], -1)).reshape(len(weights), -1, 3)
        coords = vertices[local] + shift*1000.
        a, b, c = (coords[:, side] for side in faces.T)
        return np.cross(b - a, c - a)
    before, after = normals(source), normals(result)
    ratio = (before*after).sum(2)/np.maximum((before*before).sum(2), 1.e-15)
    return float(ratio.min()), float(ratio.max())


def calibrate(vertices, template, groups, tri, basis, probes):
    """Prevent an unrelated rolled-lip failure from blocking cheek clearance."""
    report = _fit(vertices, template, groups, tri, basis, probes)
    if (not report['applied'] and report.get('exteriorPairs', 0) > 0
            and report['beforePairs'] > report['exteriorPairs']):
        retry = _fit(vertices, template, groups, tri, basis, probes, separate=True)
        if retry['applied']:
            retry['jointFitReason'] = report.get('reason')
            return retry
    return report


def _fit(vertices, template, groups, tri, basis, probes, separate=False):
    """Correct interior expression offsets in place after a float32 replay."""
    report = dict(applied=False, beforePairs=0, afterPairs=0, moved=0, maxShiftMm=0.,
                  probeCount=len(probes), uniquePoses=0, iterations=0)
    lip = groups['upper_lip'] | groups['lower_lip']
    protect = groups['skin_exterior'] | lip | groups['teeth'] | groups['tongue']
    wall, gums = groups['mouth_sock'], groups['gums']
    movable = (wall | gums) & ~protect
    outer = tri[groups['skin_exterior'][tri].all(1)]
    if not movable.any() or not len(outer) or not len(probes):
        return report

    # Limit the fit to the near-surface band. Deep palate, tooth roots and
    # the seam connecting the lining to the lips are never contact targets.
    v = vertices.astype(float)*1000.
    ids = np.flatnonzero(movable)
    distance = cKDTree(v[np.unique(outer)]).query(v[ids])[0]
    band = np.zeros(len(v), bool)
    band[ids[distance < 7.]] = True
    inner = tri[(wall[tri].all(1) | gums[tri].any(1)) & band[tri].any(1)]
    if not len(inner):
        return report
    near = cKDTree(v[band]).query(v[outer].mean(1))[0]
    outer = outer[near < 15.]
    if not len(outer):
        return report
    local = np.unique(np.concatenate([inner, outer]))
    remap = np.empty(len(v), int)
    remap[local] = np.arange(len(local))
    inner, outer = remap[inner], remap[outer]
    active = np.flatnonzero((basis[:, local] != 0.).any((1, 2)))
    if not len(active):
        return report
    p = probes[:, active].astype(np.float32)
    _, first, counts = np.unique(p, axis=0, return_index=True, return_counts=True)
    order = np.argsort(first)
    p, counts = p[first[order]], counts[order]
    report['uniquePoses'] = len(p)
    channels = (basis[np.ix_(active, local[movable[local]])] != 0.).any((1, 2))
    if not channels.any():
        return report
    drive = p[:, channels].astype(float)
    y = template[:, 1]
    height = y[local] - (y[lip].mean() if lip.any() else np.median(y[local]))
    original = basis[np.ix_(active, local)]
    trial = original.copy()
    xyz = v[local] + (p @ original.reshape(len(active), -1)).reshape(len(p), -1, 3)*1000.
    changed = np.zeros(len(local), bool)
    candidates = inner
    lip_only = lip[local[outer]].all(1)
    original_lip_hits = None
    for iteration in range(5):
        hits = _hits(xyz, candidates, outer)
        if not iteration:
            report['beforePairs'] = report['afterPairs'] = int(counts[hits[:, 0]].sum())
            if not len(hits):
                return report
            rolled = lip_only[hits[:, 2]]
            report['exteriorPairs'] = int(counts[hits[~rolled, 0]].sum())
            if separate:
                original_lip_hits = set(map(tuple, hits[rolled]))
        if separate:
            hits = hits[~lip_only[hits[:, 2]]]
        if not len(hits):
            break
        if iteration == 4:
            report['reason'] = 'residual-contact'
            return report
        delta = _inset(xyz, candidates, outer, hits, movable[local], lip[local], height, drive)
        if delta is None:
            report['reason'] = 'unresolvable-contact'
            return report
        selected, offset = delta
        trial[np.ix_(channels, selected)] += offset
        changed |= selected
        moved = (p @ trial[:, selected].reshape(len(active), -1)).reshape(len(p), -1, 3)
        xyz[:, selected] = v[local[selected]] + moved*1000.
        candidates = inner[changed[inner].any(1)]
        report['iterations'] = iteration + 1

    ids = local[changed]
    change = trial[:, changed] - original[:, changed]
    step = (p @ change.reshape(len(active), -1)).reshape(len(p), -1, 3)
    peak = float(np.linalg.norm(step, axis=2).max())*1000.
    lo, hi = _area_range(v, tri, ids, active, basis, trial[:, changed], p)
    report.update(minProjectedAreaRatio=round(lo, 6), maxProjectedAreaRatio=round(hi, 6))
    if not np.isfinite([peak, lo, hi]).all() or peak > 1.5 or lo < .55 or hi > 1.7:
        report['reason'] = 'displacement-or-fold-guard'
        return report
    remaining = 0
    if separate:
        # Recheck all original faces, including the lip margins. Never
        # introduce a new face pair or accept an unresolved exterior hit.
        final_hits = _hits(xyz, inner, outer)
        if not set(map(tuple, final_hits)).issubset(original_lip_hits):
            report['reason'] = 'new-or-unresolved-contact'
            return report
        remaining = int(counts[final_hits[:, 0]].sum())
        report['retainedLipPairs'] = remaining
    basis[np.ix_(active, ids)] = trial[:, changed]
    report.update(applied=True, afterPairs=remaining, exteriorAfterPairs=0, moved=len(ids), maxShiftMm=round(peak, 6),
                  liningVertices=int(wall[ids].sum()), gumVertices=int(gums[ids].sum()))
    return report
