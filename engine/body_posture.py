"""Posture from paired full-body silhouettes. No portrait image enters this step."""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from runtime import BODY
from skull_mask import skull_weights
from skull_guard import check_band
from neck_pose import _section


def support(mapping):
    """Rigid cranium, smooth arc-length decay, fixed entire shoulder ring."""
    with np.load(BODY, allow_pickle=False) as data:
        t = data['template_vertex_positions'].astype(float)*1000.
        tri, quads = data['triangles'], data['quads']
    index = np.full(len(t), -1, int)
    index[mapping] = np.arange(len(mapping))
    ids = index[tri]
    mixed = (ids >= 0).any(1) & (ids < 0).any(1)
    rim = np.unique(ids[mixed])
    rim = rim[rim >= 0]
    a, b = quads.ravel(), np.roll(quads, -1, axis=1).ravel()
    valid = (index[a] >= 0) & (index[b] >= 0)
    a,b = a[valid], b[valid]
    lengths = np.linalg.norm(t[a]-t[b], axis=1)
    graph = csr_matrix((lengths, (index[a], index[b])), shape=(len(mapping),len(mapping)))
    rigid = skull_weights(mapping) == 1.
    def distance(sources):
        return dijkstra(graph, indices=sources, min_only=True, directed=False)
    base = distance(rim)
    top = distance(np.flatnonzero(rigid))
    u = np.ones(len(mapping))
    neck = ~rigid
    span = base[neck] + top[neck]
    if not np.all(np.isfinite(span)) or np.min(span)<1. or rigid[rim].any():
        raise ValueError('GNM 목과 어깨 경계를 확인해 주세요.')
    u[neck] = base[neck] / span
    return u*u*(3.-2.*u)


def _profile_offsets(model, vertices, photos, edges, levels, height, native, offset):
    """Estimate apparent head offset caused by the two body cameras alone.

    Fit on the torso and limbs, then reproject the unaltered model at the
    actual sample rows. Distances here use 1,000 units per standing height.
    The measured portrait distance never enters either body camera.
    """
    from body_camera import calibrate, frame
    cameras, records = calibrate(model, vertices, {i: photos[i] for i in (0, 2, 6)})
    pos = frame(vertices)
    adjustments, report = {}, {}
    for slot, sign in ((2, -1.), (6, 1.)):
        photo, cam, fit = photos[slot], cameras.get(slot), records[str(slot)]
        entry = report[str(slot)] = dict(method=fit.get('method', 'unavailable'),
            fovDeg=fit.get('fovDeg'), heldBefore=fit.get('heldBefore'), heldAfter=fit.get('heldAfter'))
        if cam is None or not fit['applied']:
            continue
        projected, _ = _section(cam.project(pos), edges, photo.iy(levels).astype(float))
        if not np.isfinite(projected).all():
            continue
        apparent = offset((projected-photo.cx)*sign*height/(1000.*photo.step))
        delta = native-apparent
        # Large corrections can be caused by an occluding arm, hair or crop.
        if abs(delta) <= .004*height:
            adjustments[slot] = float(delta)
            entry['offsetMm'] = float(delta)
    return adjustments, report


def observe(model, vertices, photos, *, calibrate=False):
    """Compare head relative to the upper torso. Cancel framing and lateral offset."""
    if not all(slot in photos for slot in (2,6)):
        return dict(applied=False, shiftMm=0., reason='need-paired-body-profiles')
    xyz = vertices.astype(float)*1000.
    height = float(np.ptp(xyz[:,1]))
    levels = np.r_[np.arange(34,81,2),np.arange(205,240,2)]
    upper = levels < 100
    faces = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    edges = np.unique(np.sort(faces[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    rows = xyz[:,1].max()-height*levels/1000.
    projected,_ = _section(xyz[:,[2,1]],edges,rows[::-1])
    projected = projected[::-1]
    if not np.isfinite(projected).all():
        return dict(applied=False,shiftMm=0.,reason='incomplete-body')
    expected = np.diff(projected,axis=1).ravel()
    def offset(points):
        centre = points.mean(1)
        return float(np.median(centre[upper])-np.median(centre[~upper]))
    native = offset(projected)
    measured = {}
    for slot in (2,6):
        photo = photos[slot]
        samples = photo.rows[photo.iy(levels)]
        mm = (samples-photo.cx)*height/(1000.*photo.step)
        if slot==2:
            mm = -mm[:,::-1]
        ratio = np.diff(mm,axis=1).ravel()/expected
        if ((samples[:,0]<0).any() or np.percentile(abs(ratio-1.),85)>.36 or
                np.ptp(mm[upper].mean(1))>.038*height):
            return dict(applied=False,shiftMm=0.,reason='unstable-body-outline')
        measured[str(slot)] = offset(mm)
    extra = {}
    if calibrate and 0 in photos:
        shifts, cameras = _profile_offsets(model, vertices, photos, edges, levels, height, native, offset)
        extra = dict(bodyCameras=cameras, rawObservedMm=measured, cameraAdjusted=False)
        # Never let a single uncertain view override the paired observation.
        if len(shifts) == 2:
            trial = {str(i): measured[str(i)]+shifts[i] for i in (2,6)}
            spread = np.ptp(list(measured.values()))
            if (spread <= .014*height and max(measured.values()) < native-2.
                    and np.ptp(list(trial.values())) <= spread):
                measured = trial
                extra['cameraAdjusted'] = True
    targets = np.array(list(measured.values()))
    info = dict(applied=False, shiftMm=0., reference='body-02-06', beforeMm=native,
                observedMm=measured, afterMm=native,**extra)
    if np.ptp(targets)>.014*height or targets.max()>=native-2.:
        return dict(info,reason='no-consistent-forward-excess')
    # Both images must support the direction and magnitude. Limit the shift
    # relative to the person's stature and never push a head further forward.
    amount = min(.011*height, .84*(native-targets.mean()), native-targets.max())
    if amount<1.5:
        return dict(info,reason='within-margin')
    return dict(info,applied=True,shiftMm=-float(amount),afterMm=native-float(amount))


def correct(model, vertices, head, observation):
    if not observation['applied']:
        return vertices,observation
    mapping = head.mapping
    alpha = support(mapping)
    before = vertices[mapping].astype(float)*1000.
    tri = head.surface[2]
    band = ((alpha>0.) & (alpha<1.))[tri].any(1)
    for fraction in (1., .75, .5, .25):
        shift = fraction*observation['shiftMm']
        result = vertices.copy()
        result[mapping,2] += alpha * shift * .001
        final = result[mapping].astype(float)*1000.
        guard = check_band(before,final,tri,band)
        if guard is not None:
            return result,dict(observation,shiftMm=shift,afterMm=observation['beforeMm']+shift,
                               surfaceGuard=guard)
    return vertices,dict(observation,applied=False,shiftMm=0.,afterMm=observation['beforeMm'],
                         reason='posture-surface-guard')


def manual_pose(model, vertices, mapping, pitch, offset):
    """Add a sagittal rotation at the subject's GNM head joint after auto pose.

    Rotation is about +X in Y-up / Z-forward coordinates. Therefore a positive
    pitch lowers the chin. Keep the face rigid and attenuate the *angle*, not
    the final rotated positions, between the skull and the collar ring.
    """
    if type(pitch) is not int or type(offset) is not int or not (-6 <= pitch <= 8 and -15 <= offset <= 15):
        raise ValueError('머리 숙임 각도 또는 앞뒤 위치가 허용 범위를 벗어났습니다.')
    return _joint_pose(model, vertices, mapping, pitch, offset)


def _joint_pose(model, vertices, mapping, pitch, offset):
    """Shared deformation for manual input and fractional automatic pitch."""
    report = dict(requestedPitchDeg=pitch, requestedOffsetMm=offset, applied=False,
                  pitchDeg=0., offsetMm=0., fraction=0.)
    if not pitch and not offset:
        return vertices, dict(report, reason='neutral')
    with np.load(BODY, allow_pickle=False) as data:
        index = data['joint_names'].tolist().index('head')
        regressor = data['joint_regressor'][index].astype(float)
    src = vertices.astype(float)*1000.
    pivot = regressor @ src
    alpha = support(mapping)
    band = np.zeros(len(src), bool)
    band[mapping] = (alpha>0.) & (alpha<1.)
    patch = band[model.tri].any(1)
    moving = mapping[alpha>0.]
    weight = alpha[alpha>0.]
    y,z = (src[moving,1:] - pivot[1:]).T
    for fraction in (1., .875, .75, .625, .5, .375, .25):
        angle = np.deg2rad(pitch*fraction) * weight
        c, s = np.cos(angle), np.sin(angle)
        trial = vertices.copy()
        trial[moving,1] = (pivot[1] + c*y - s*z)*.001
        trial[moving,2] = (pivot[2] + s*y + c*z + weight*offset*fraction)*.001
        guard = check_band(src, trial.astype(float)*1000., model.tri, patch)
        if guard is not None:
            return trial, dict(report, applied=True, pitchDeg=pitch*fraction,
                               offsetMm=offset*fraction, pivotMm=pivot.tolist(),
                               fraction=fraction, surfaceGuard=guard)
    return vertices, dict(report, reason='posture-surface-guard')


def fair_nape(vertices, head, *, reseated=False):
    """Ease a crease in the posed neck after the skull and shoulders are fixed.

    Only the upper posterior part of the existing posture falloff is free.
    Use the original v4 Head frame for selection, never the posed model's Z.
    """
    from face_auto import shared_edges, normals, unit, dot
    from jaw_fair import fair_jaw

    template, groups, tri, _ = head.surface
    alpha = support(head.mapping)
    free = ((alpha > 2./3.) & (alpha < 1.) & (template[:, 2] < -.013)
            & groups['skin_exterior'] & ~groups['ears'])
    patch = free[tri].any(1)
    if not patch.any():
        return vertices, dict(applied=False, reason='no-nape-band')
    # Measure all adjacent facets, including the joins to stationary skin.
    ring = np.zeros(len(template), bool)
    ring[tri[patch]] = True
    local = tri[ring[tri].any(1)]
    a, b = shared_edges(local)
    touching = free[local].any(1)
    near = touching[a] | touching[b]
    a, b = a[near], b[near]

    def bends(points):
        n = unit(normals(points, local))
        turns = np.degrees(np.arccos(np.clip(dot(n[a], n[b]), -1., 1.)))
        return float(np.percentile(turns, 95)), float(turns.max())

    source = vertices[head.mapping].astype(float)*1000.
    before, peak = bends(source)
    report = dict(applied=False, beforeP95Deg=before, beforePeakDeg=peak)
    # The unbridged v4 bodies stay below 5 degrees at the 95th percentile.
    # A corrective rigid placement may have moved the same ridge just below
    # the trigger. Check the remaining bend against the clean-body range.
    if before <= (5. if reseated else 6.):
        return vertices, dict(report, reason='within-margin')
    # Minimize jumps of the actual surface tangent. The bridge has already
    # regularized displacement, which alone does not prevent a visible ridge.
    target = fair_jaw(source, source, tri, free)
    delta = target[free] - source[free]
    limit = np.linalg.norm(delta, axis=1).max()
    if not np.isfinite(limit) or limit <= 1.e-6:
        return vertices, dict(report, reason='no-safe-improvement')
    trial = source.copy()
    trial[free] += delta * min(1., 2.5/limit)
    ids = head.mapping[free]
    result = vertices.copy()
    result[ids] = trial[free]*.001
    final = result[head.mapping].astype(float)*1000.
    after, top = bends(final)
    if after >= before or top > peak:
        return vertices, dict(report, reason='no-safe-improvement')
    guard = check_band(source, final, tri, patch)
    if guard is None:
        return vertices, dict(report, reason='nape-surface-guard')
    distance = np.linalg.norm(final[free]-source[free], axis=1)
    return result, dict(report, applied=True, afterP95Deg=after, afterPeakDeg=top,
                        maxShiftMm=float(distance.max()), moved=int((distance > 0.).sum()),
                        surfaceGuard=guard)
