"""Separate temporary action from the subject's own fitted GNM identity.

All 3D inputs and offsets use native Head millimetres. Camera projections use
source pixels. The material stays registered to the photographed expression.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

from t_face import ramp


def photo_vertices(head, vertices_mm, slot):
    """Recover the old sampling coordinates after the identity slider and stitching."""
    offsets = getattr(head, 'expression_offsets_mm', {})
    if slot not in offsets:
        return vertices_mm
    return vertices_mm + offsets[slot] * (head.percent / 100.)


def _decompose(vertices, template, identity, expression, groups, ids):
    """Invert the cached unposed skin on the native GNM bases.

    The fit cache retains vertices, not parameter vectors. The skin has no
    eyeball rotation or pupil/tongue modes. Solve the two subspaces together
    so a wide mouth or small eyelids in the identity basis are not an action.
    Sampling one in four skin vertices leaves independent reconstruction checks.
    """
    sample = np.flatnonzero(groups['skin'])[::4]
    rows = np.concatenate((identity[:, sample], expression[:, sample]), axis=0)
    rows = rows.reshape(len(rows), -1)
    gram = rows @ rows.T
    # A few modes have no support on the skin. Ridge is in squared mm.
    gram.flat[::len(gram)+1] += 1.e-6
    coeff = np.linalg.solve(gram, rows @ (vertices[sample] - template[sample]).ravel())
    beta, gamma = np.split(coeff, [len(identity)])
    rest = template[ids] + np.einsum('i,ijk->jk', beta, identity[:, ids])
    action = np.einsum('i,ijk->jk', gamma, expression[:, ids])
    check = groups['skin_exterior'][ids] & ~np.isin(ids, sample)
    error = np.linalg.norm((vertices[ids] - rest - action)[check], axis=1)
    return rest, action, float(np.percentile(error, 95)), float(np.linalg.norm(gamma))


def _probes(t, groups, ids):
    """Locate facing lip and eyelid edges on the template, before any action."""
    x, y, _ = t[ids].T
    lip = (groups['upper_lip'] | groups['lower_lip'])[ids]
    half = np.max(abs(x[lip]))

    def pairs(upper, lower, tolerance):
        a, b = np.flatnonzero(upper), np.flatnonzero(lower)
        dist, nearest = cKDTree(t[ids[b]]).query(t[ids[a]])
        keep = dist < tolerance
        return a[keep], b[nearest[keep]]

    seam = pairs(groups['upper_lip'][ids] & (abs(x) < .48*half),
                 groups['lower_lip'][ids], 1.8)
    corners, lids = [], []
    for sign, name in ((-1, 'right'), (1, 'left')):
        corners.append(np.flatnonzero(lip & (sign*x > .92*half)))
        cx, cy = t[groups[name+'_eye'], :2].mean(0)
        center = groups[name+'_orbital_region'][ids] & (abs(x-cx) < 6.)
        lids.append(pairs(center & (y > cy) & (y < cy+5.),
                          center & (y < cy), 11.))
    return seam, corners, lids


def _features(points, probes):
    """Local signed heights and widths, independent of crop and translation."""
    seam, corners, lids = probes
    center = np.median(points[np.r_[seam[0], seam[1]]], axis=0)
    left, right = [np.median(points[ix], axis=0) - center for ix in corners]

    def gap(edges):
        return np.median(points[edges[0], 1] - points[edges[1], 1])

    return np.array([gap(seam), left[1], right[1], -left[0], right[0],
                     gap(lids[0]), gap(lids[1])])


def _channels(neutral, predicted, observed):
    # Both the independent landmark measurements and the cached model must
    # agree about the direction and approximate size of each change in mm.
    fit, seen = predicted - neutral, observed - neutral
    agree = (abs(fit-seen) <= 1.0 + .30*abs(fit)) & (fit*seen > 0.)
    common = np.where(agree, np.minimum(abs(fit), abs(seen)) * np.sign(fit), 0.)
    opening = min(predicted[0], observed[0]) > 2. and common[0] > 2.
    smile = common[1:3].min() > 1.8 and common[3:5].min() > 1.4
    lids = common[5:]
    eyes = (lids[0]*lids[1] > 0. and
            np.all(abs(lids) > np.maximum(2., .22*neutral[5:])))
    return [name for name, on in (('opening', opening), ('smile', smile), ('eyelids', eyes)) if on]


def estimate(vertices, template, identity, expression, groups, ids, observed, camera, *, tri=None):
    """Return a local source-pixel displacement only for confirmed motion."""
    info = dict(applied=False, reason='insufficient-evidence', channels=[])
    rest, action, error, norm = _decompose(vertices, template, identity, expression, groups, ids)
    info.update(reconstructionP95Mm=round(error, 5), fitExpressionNorm=round(norm, 4))
    if error > .10 or not np.isfinite(error):
        info.update(reason='incompatible-source-fit')
        return None, info

    calm = camera.project(rest)
    posed = camera.project(rest + action)
    probes = _probes(template, groups, ids)
    # Undo image roll and screen Y direction for all three measurements.
    neutral, predicted, measured = [_features(p @ camera.R[:2, :2] / camera.scale, probes)
                                    for p in (calm, posed, observed)]
    channels = _channels(neutral, predicted, measured)
    info.update(channels=channels, lipGapMm=round(float(measured[0]), 3),
                cornerLiftMm=(measured-neutral)[1:3].round(3).tolist(),
                halfWidthChangeMm=(measured-neutral)[3:5].round(3).tolist(),
                eyelidChangeMm=(measured-neutral)[5:].round(3).tolist())
    if not channels:
        return None, info

    # Compact support protects the silhouette, ears, bridge, nostrils and
    # eyeballs. Keep the motion estimate within the confirmed channels.
    controls = []
    if 'opening' in channels or 'smile' in channels:
        controls.append(template[groups['upper_lip'] | groups['lower_lip']])
    if 'eyelids' in channels:
        controls.append(template[ids[np.concatenate([i for pair in probes[2] for i in pair])]])
    distance = cKDTree(np.vstack(controls)).query(template)[0]
    clearance = cKDTree(template[groups['nose_region']]).query(template)[0]
    field = ramp(distance, 13., 2.) * ramp(clearance, 0., 5.)
    field *= groups['skin'] & ~groups['ears']
    if tri is not None:
        # The counterfit must not move the philtrum, chin or brows either.
        from feature_fit import supports
        regions = supports(template, groups, tri)
        gate = np.zeros_like(field)
        if 'opening' in channels or 'smile' in channels:
            gate += regions['lips']
        if 'eyelids' in channels:
            gate += regions['leftEye'] + regions['rightEye']
        field *= gate
    active = field[ids] > .5
    if active.sum() < 4:
        info.update(reason='insufficient-local-evidence')
        return None, info
    mismatch = np.linalg.norm((observed - posed) / camera.scale, axis=1)
    info['landmarkMedianMm'] = round(float(np.median(mismatch[active])), 3)
    if np.median(mismatch[active]) > 2. or np.percentile(mismatch[active], 90) > 4.:
        info.update(reason='inconsistent-landmarks')
        return None, info

    motion = (posed - calm) * field[ids, None]
    motion *= np.minimum(.75, 6.*camera.scale / np.maximum(np.linalg.norm(motion, axis=1), 1.e-8))[:, None]
    return (motion, field), info



def separate(head, fitted, candidate, motion, field, ids, info, template, tri):
    """Keep only locally supported identity leakage in the fixed photo rig."""
    cam = head.photo_cameras[0]
    offset = (fitted - candidate) * field[:, None]
    # Keep the observed profile depth, including vermilion projection.
    offset[:, 2] = 0.
    peak = float(np.linalg.norm(offset, axis=1).max())
    if not np.isfinite(peak) or peak < .03:
        info.update(reason='no-measurable-leakage')
        return fitted
    offset *= min(1., 2.5 / peak)
    source, offset = _guard(fitted, offset, template, tri, info, head.percent / 100.)
    if offset is None:
        info.update(reason='unsafe-local-motion')
        return fitted
    clean = source - offset
    active = field[ids] > .5
    k = ids[active]
    removed = cam.project(source[k]) - cam.project(clean[k])
    expected = motion[active]
    # A changed camera or contour branch must not count as recovered action.
    before = float(np.linalg.norm(expected))
    after = float(np.linalg.norm(expected - removed))
    if after >= .99 * before:
        info.update(reason='unconfirmed-leakage')
        return fitted
    offsets = {0: offset}
    for slot in (2, 6):
        side = head.photo_cameras.get(slot)
        if side is None:
            continue
        visible = fitted[k, 0] * (1 if slot == 2 else -1) >= -2.
        obs = head.side_points[slot][active][visible]
        if len(obs) < 4:
            continue
        original = side.project(source[k[visible]])
        corrected = side.project(clean[k[visible]])
        if np.median(np.linalg.norm(original-obs, axis=1)) < np.median(np.linalg.norm(corrected-obs, axis=1)):
            offsets[slot] = offset
    head.expression_offsets_mm = offsets
    info.update(applied=True, reason='verified-motion', samplingViews=sorted(offsets),
                peakCorrectionMm=round(float(np.linalg.norm(offset, axis=1).max()), 4),
                actionResidualRatio=round(after / before, 4))
    return clean


def _pierces(a, b):
    """Strict segment/triangle crossings. Coplanar contact is not penetration."""
    def dot(u, v):
        return np.einsum('ij,ij->i', u, v)

    base = b[:, 0]
    u, v = b[:, 1] - base, b[:, 2] - base
    hit = np.zeros(len(a), bool)
    for i in range(3):
        origin = a[:, i] - base
        edge = a[:, (i+1) % 3] - a[:, i]
        h = np.cross(edge, v)
        q = np.cross(origin, u)
        det = dot(u, h)
        side, size = np.sign(det), abs(det)
        x, y, z = dot(origin, h)*side, dot(edge, q)*side, dot(v, q)*side
        hit |= ((x > 1.e-8) & (y > 1.e-8) & (x+y < size-1.e-8) &
                (z > 1.e-8) & (z < size-1.e-8))
    return hit


def _crossings(vertices, tri, affected):
    """Non-neighbour crossings involving moved triangles, including hidden parts."""
    faces = vertices[tri]
    lo, hi = faces.min(1), faces.max(1)
    mid = (lo+hi)*.5
    radius = np.max(hi-lo, axis=1)*.5
    # Bucket bounding boxes by size to avoid comparing every eyelid to the skull.
    bins = np.ceil(np.log2(np.maximum(radius, .1)))
    hits = set()
    for k in np.unique(bins):
        index = np.flatnonzero(bins == k)
        near = cKDTree(mid[index]).query_ball_point(mid[affected], radius[affected]+2.**k, p=np.inf)
        i = np.repeat(affected, [len(line) for line in near])
        if not len(i):
            continue
        j = index[np.concatenate(near).astype(int)]
        overlap = np.all((hi[i] >= lo[j]) & (hi[j] >= lo[i]), axis=1)
        i, j = i[overlap], j[overlap]
        separate = ~(tri[i, :, None] == tri[j, None, :]).any(axis=(1, 2))
        i, j = i[separate], j[separate]
        hit = _pierces(faces[i], faces[j]) | _pierces(faces[j], faces[i])
        hits.update(zip(np.minimum(i[hit], j[hit]), np.maximum(i[hit], j[hit])))
    return hits


def _guard(fitted, offset, template, tri, info, fraction=1.):
    """Damp risky vertices; never introduce a new lip/eye crossing or fold."""
    from identity import _protect

    source = fitted.copy()
    repaired, _ = _protect(template, source, tri)
    affected = np.flatnonzero(np.any(offset[tri] != 0., axis=(1, 2)))
    prior = _crossings(source, tri, affected)
    # Native export blends the protected mesh against the template before
    # float32 packing. Contact at the selected slider position can differ
    # from contact at full strength, even when orientation stays valid.
    def at_slider(points):
        blended = template + fraction*(points - template)
        return (blended / 1000.).astype('f').astype(float) * 1000.

    slider_prior = _crossings(at_slider(source), tri, affected) if fraction < 1. else None
    info.update(sourceProtectedTriangles=repaired, sourceContactPairs=len(prior),
                checkedIdentityPercent=round(100.*fraction, 3))
    gain = np.ones(len(offset))
    for step in range(6):
        move = offset * gain[:, None]
        proposed = source - move
        checked = proposed.copy()
        fixed, minimum = _protect(template, checked, tri)
        extra = _crossings(checked, tri, affected) - prior
        if slider_prior is not None:
            extra |= _crossings(at_slider(checked), tri, affected) - slider_prior
        if not extra and not fixed:
            info.update(guardSteps=step+1, newCrossings=0, minimumAreaRatio=round(minimum, 5))
            return source, move
        if fixed:
            at_risk = np.any(checked != proposed, axis=1)
            distance = cKDTree(source[at_risk]).query(source)[0]
            gain *= .3 + .7*ramp(distance, 0., 4.)
        if extra:
            pin = np.unique(tri[np.asarray(list(extra))])
            distance = cKDTree(source[pin]).query(source)[0]
            gain = np.minimum(gain, ramp(distance, 0., 2.5))
    return source, None
