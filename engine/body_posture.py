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


def observe(model, vertices, photos):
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
    targets = np.array(list(measured.values()))
    info = dict(applied=False, shiftMm=0., reference='body-02-06', beforeMm=native,
                observedMm=measured, afterMm=native)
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
