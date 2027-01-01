"""Apply the common photo solve to the native GNM Body head vertices.

The face and skull share a single similarity transform. Only the existing
jaw to neck band may deform to meet the fixed body. Dimensions below are mm.
"""
from copy import deepcopy

import numpy as np
from runtime import BODY
from skull_mask import skull_weights
from skull_guard import check_band
from jaw_fair import fair_jaw
from face_auto import normals, shared_edges, unit


def body_basis(mapping, skull, start, mirror, groups):
    """Fit the face modes and only the cranial part of the body modes.

    Body controls normally include global height and bulk. Project out
    overall skull translation, rotation and scale before solving. The
    photo may change width relative to depth but cannot resize the person.
    """
    with np.load(BODY, allow_pickle=False) as data:
        names = data['identity_names'].tolist()
        keys = [names.index(f'{family}_{i:03d}') for family in ('face', 'body') for i in range(100)]
        modes = data['vertex_identity_basis'][np.ix_(keys, mapping)].astype(float)
    modes *= 1000.
    reflected = modes[:, mirror]
    reflected[:, :, 0] *= -1.
    modes += reflected
    modes *= .5
    # Give each side of the skull equal influence, independent of local
    # tessellation density at the eyes and lips.
    sel = np.flatnonzero(groups['skin_exterior'] & (skull == 1.) & ~groups['ears'])
    sel = sel[np.unique(np.rint(start[sel]/8.), axis=0, return_index=True)[1]]
    centered = start - start[sel].mean(0)
    translations = np.broadcast_to(np.eye(3)[:, None], (3, len(start), 3))
    generators = np.concatenate([translations, np.cross(translations, centered), centered[None]])
    a = generators[:, sel].reshape(7, -1)
    coeff = np.linalg.solve(a@a.T, a@modes[:, sel].reshape(len(keys), -1).T)
    modes.reshape(len(keys), -1)[:] -= coeff.T @ generators.reshape(7, -1)
    modes *= skull[None, :, None]
    return modes



def _register(native, body, ids, weights):
    """Proper rotation, uniform size and translation in row-vector convention."""
    a, b = native[ids], body[ids]
    weight = weights/weights.sum()
    center, target = weight @ a, weight @ b
    u, values, vt = np.linalg.svd(((a-center)*weight[:, None]).T @ (b-target))
    if np.linalg.det(u @ vt) < 0:
        u[:, -1] *= -1.
        values[-1] *= -1.
    rotation = u @ vt
    scale = values.sum()/max(1.e-8, weight @ ((a-center)**2).sum(1))
    if not .6 < scale < 1.6:
        raise ValueError('전신 머리의 기준 크기를 확인해 주세요.')
    translation = target-scale*(center @ rotation)
    return scale, rotation, translation


def _seat(body, fitted, tri, patch, rim, core):
    """Resolve a large normal mismatch at the jaw/nape by translation only.

    A thick neck can extend past the fitted cranium. Treat sub-edge offsets
    as part of normal interpolation. The rest of the body never follows the
    correction. Limit the adjustment to 3 percent of cranial height.
    """
    faces = tri[np.isin(tri, rim).any(1)]
    a, b, c = body[faces].transpose(1, 0, 2)
    normals = np.zeros_like(body)
    area = np.cross(b-a, c-a)
    for column in faces.T:
        np.add.at(normals, column, area)
    n = normals[rim]
    n /= np.maximum(1.e-8, np.linalg.norm(n, axis=1))[:, None]
    gap = np.einsum('ij,ij->i', n, (fitted-body)[rim])
    spacing = np.median(np.linalg.norm(body[tri[patch, 0]]-body[tri[patch, 1]], axis=1))
    rms = np.sqrt(np.mean(gap**2))
    if rms <= spacing:
        return np.zeros(3)
    step = np.linalg.solve(n.T@n+.01*len(rim)*np.eye(3), -n.T@gap)
    strength = min(.8, 2.*(rms/spacing - 1.))
    limit = .03*np.ptp(body[core, 1])
    return step*min(strength, limit/max(np.linalg.norm(step), 1.e-8))


def _place_head(body, placed, tri, skull, core, band, fixed, dtype):
    displacement = (placed-body)*skull[:, None]
    field = fair_jaw(body, displacement, tri, band)
    result = body.copy()
    result[core] = placed[core]
    result[band] += field[band]
    rounded = (result*.001).astype(dtype).astype(float)*1000.
    rounded[fixed] = body[fixed]
    return rounded


def _neck_angles(points, faces, a, b, rear):
    normal = unit(normals(points, faces))
    cosine = np.einsum('ij,ij->i', normal[a], normal[b])
    angle = np.degrees(np.arccos(cosine.clip(-1., 1.)))
    back, front = angle[rear], angle[~rear]
    return np.array([np.percentile(back, 95), back.max(),
                     np.percentile(front, 95), front.max()])


def _refine_seating(body, result, placed, template, tri, patch, rim,
                    skull, core, band, fixed, dtype, guard):
    """Test a small sagittal shift to ease the rear seam without rotating the head."""
    rear_rim = rim[template[rim, 2] < -.013]
    if len(rear_rim) < 3:
        return result, np.zeros(3), guard
    incident = tri[np.isin(tri, rim).any(1)]
    n = np.zeros_like(body)
    area = normals(body, incident)
    for column in incident.T:
        np.add.at(n, column, area)
    # Do not adjust left/right alignment. Fit only vertical and depth movement.
    n = unit(n[rear_rim])
    gap = np.einsum('ij,ij->i', n, (result-body)[rear_rim])
    axes = n[:, 1:]
    step = np.linalg.solve(axes.T@axes+.05*len(axes)*np.eye(2), -axes.T@gap)
    size = np.linalg.norm(step)
    if not np.isfinite(size) or size < .1:
        return result, np.zeros(3), guard
    step = np.r_[0., step*min(1., 1.5/size)]

    # Include edges between a moving triangle and the fixed skin.
    ring = np.unique(tri[patch])
    local = np.isin(tri, ring).any(1)
    faces, active = tri[local], patch[local]
    a, b = shared_edges(faces)
    near = active[a] | active[b]
    a, b = a[near], b[near]
    depth = template[faces, 2].mean(1)
    rear = (depth[a]+depth[b])*.5 < -.013
    if not rear.any() or rear.all():
        return result, np.zeros(3), guard
    measures = _neck_angles(result, faces, a, b, rear)
    reference = _neck_angles(body, faces, a, b, rear)
    if measures[0] <= max(7., reference[0]+1.):
        return result, np.zeros(3), guard
    for factor in (1., .5):
        shift = factor*step
        trial = _place_head(body, placed+shift, tri, skull, core, band, fixed, dtype)
        turns = _neck_angles(trial, faces, a, b, rear)
        if (turns[0] > measures[0]-.2 or turns[1] > measures[1] or
                turns[2] > measures[2]+.25 or turns[3] > measures[3]+.5):
            continue
        checked = check_band(body, trial, tri, patch)
        if checked is None or checked['minProjectedAreaRatio'] < .9*guard['minProjectedAreaRatio']:
            continue
        if check_band(result, trial, tri, patch) is not None:
            return trial, shift, checked
    return result, np.zeros(3), guard


def _bridge(native, body, groups, tri, skull, dtype, *, template=None):
    """Keep the whole solved cranium rigid. Change only its placement on retry."""
    fixed, core = skull == 0., skull == 1.
    band = ~fixed & ~core
    patch = band[tri].any(1)
    joint = np.unique(tri[patch])
    rim = joint[core[joint]]
    shell = np.flatnonzero(core & groups['skin_exterior'] & ~groups['ears'])
    # Uniform spatial sampling avoids over-weighting densely tessellated lips.
    samples = shell[np.unique(np.rint(body[shell]/6.), axis=0, return_index=True)[1]]
    ids = np.r_[samples, rim]
    if len(rim) < 3 or len(samples) < 3:
        raise ValueError('GNM 머리와 목 연결부를 확인해 주세요.')
    for ratio in (0., .25, .55, .8, 1.):
        weights = np.r_[np.full(len(samples), (1.-ratio)/len(samples)),
                        np.full(len(rim), ratio/len(rim))]
        scale, rotation, translation = _register(native, body, ids, weights)
        skull_fit = scale*(native @ rotation)+translation
        seat = _seat(body, skull_fit, tri, patch, rim, core)
        for adjustment in ([seat, np.zeros(3)] if seat.any() else [seat]):
            placed = skull_fit+adjustment
            rounded = _place_head(body, placed, tri, skull, core, band, fixed, dtype)
            guard = check_band(body, rounded, tri, patch)
            if guard is not None:
                shift = np.zeros(3)
                if template is not None:
                    rounded, shift, guard = _refine_seating(
                        body, rounded, placed, template, tri, patch, rim, skull,
                        core, band, fixed, dtype, guard)
                placed += shift
                return rounded, dict(applied=True, appliedFraction=1., bandGuard=guard,
                                     scale=float(scale), rotation=rotation.tolist(),
                                     translationMm=(translation+adjustment+shift).tolist(), rimWeight=ratio,
                                     seatingMm=(adjustment+shift).tolist(),
                                     neckSeatingMm=shift.tolist(),
                                     matchedVertices=int(core.sum()),
                                     maxTransferErrorMm=float(np.linalg.norm(
                                         rounded[core]-placed[core], axis=1).max()))
    return body.copy(), dict(applied=False, appliedFraction=0., reason='body-surface-guard')


def fit_body(head, model, v):
    from body_portrait_surface import solve_portrait
    from oral_alignment import align
    from body_head_camera import select_side
    from profile_symmetry import frame, refine_ears
    template, groups, tri, _ = head.surface
    mapping = head.mapping
    if not hasattr(head, 'skull'):
        head.skull = skull_weights(mapping)
    skull = head.skull
    pins = skull == 0.
    status = dict(applied=False, method='shared-native-portrait', pinnedVertices=int(pins.sum()),
                  bandVertices=int(((skull > 0.) & (skull < 1.)).sum()), neckMaxMm=0.,
                  appliedFraction=0.)
    info = dict(mode='combined-gnm-body-skull', percent=head.percent, earDetail=head.detail,
                bodySkull=status, neckPose=dict(applied=False, reason='body-neck-locked'),
                nativeAuto=dict(enabled=head.automatic, applied=False, reason='zero-strength'))
    result = v.copy()
    if not head.percent and not head.detail:
        status.update(reason='zero-strength')
        return result, info
    body = v[mapping].astype(float)*1000.
    if not head.percent:
        # Zero keeps the body even when ear-only adjustment is selected.
        ref = template.astype(float)*1000.
        anchor = groups['skin_exterior'] & (skull == 1.) & ~groups['ears']
        origin = np.median(body[anchor]-ref[anchor], axis=0)
        start = body-origin
        normal, plane = frame(start, ref, groups, head.mirror)
        side, profile = select_side(head, start)
        profile.update(planeNormal=normal.tolist(), offsetMm=float(plane))
        info['profile'] = profile
        refine_ears(head, model, result, side, normal, head.mirror, info)
        result[mapping[pins]] = v[mapping[pins]]
        status.update(reason='zero-strength')
        head.align_cameras((result[mapping].astype(float)*1000.-origin)*.001)
        return result, info

    # The body auto pass may export twice. Keep one immutable local solution
    # per input portrait; register it anew on each actual body and posture.
    key = (head.percent, head.detail, head.profile_side, head.automatic,
           getattr(head, 'camera_distance_mm', None))
    memo = getattr(head, '_native_portrait', None)
    if memo is None or memo[0] != key:
        photo, report, _, auto = solve_portrait(head, head.automatic)
        native, dental = align(photo, template, groups, tri)
        memo = (key, photo.copy(), native.copy(), deepcopy(report), deepcopy(auto), dental)
        head._native_portrait = memo
        status['cacheHit'] = False
    else:
        status['cacheHit'] = True
    _, photo, native, report, auto, dental = memo
    for item in ('profile', 'face', 'ears', 'oralClearance'):
        if item in report:
            info[item] = deepcopy(report[item])
    if auto is not None:
        info['nativeAuto'] = dict(auto, enabled=True)
    status['dentalAlignment'] = dental
    status['portraitCenter'] = native[groups['hockey_mask']].astype(float).mean(0).tolist()
    fitted, quality = _bridge(native.astype(float)*1000., body, groups, tri, skull, v.dtype, template=template)
    status.update(quality)
    if quality['applied']:
        result[mapping[~pins]] = fitted[~pins]*.001
    if not np.array_equal(v[mapping[pins]], result[mapping[pins]]):
        raise ValueError('전신 목 고정 영역이 변경되었습니다.')
    movement = np.linalg.norm(result[mapping].astype(float)*1000.-body, axis=1)
    info['face']['tracking']['movedMm'] = movement[info['face']['tracking']['vertexIds']].round(5).tolist()
    info['face']['maxMm'] = float(movement.max())
    # All texture cameras operate in the native solve frame, just like the
    # portrait. Never project the registered (scaled and pitched) body as if
    # it had been photographed by the face cameras.
    head.align_cameras(photo)
    return result, info
