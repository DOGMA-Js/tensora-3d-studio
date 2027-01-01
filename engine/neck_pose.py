"""Standalone GNM neck. Fit posture separately from the open shoulder rim.

All fitting and safety tests are in millimetres in the solved head frame.
Neither the camera poses nor any facial landmarks are re-estimated here.
"""
from __future__ import annotations

import numpy as np

from face_auto import crossings, dot, length, normals, shared_edges, unit
from runtime import HEAD
from t_face import ramp


def _rig(template, faces, groups):
    with np.load(HEAD, allow_pickle=False) as model:
        names = list(model['joint_names'])
        joints = [names.index(n) for n in ('neck', 'head')]
        if (not np.array_equal(faces, model['triangles']) or
                not np.array_equal(template, model['template_vertex_positions'])):
            raise ValueError('GNM Head topology mismatch')
        weights = model['skinning_weights'][joints[0]].astype(float)
        reg = model['joint_regressor'][joints].astype(float)
        rest = model['template_joint_positions'][joints].astype(float) * 1000.
        quads = model['quads']
    skin = faces[groups['skin'][faces].all(1)]
    edges, count = np.unique(np.sort(skin[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1),
                             axis=0, return_counts=True)
    rim = np.unique(edges[count == 1])
    rim = rim[weights[rim] > .95]
    # The outline includes shoulders. Match two small midline arcs so their
    # different lateral flare cannot be mistaken for pitch of the cut.
    x, _, z = template[rim].T
    mid = abs(x) < .14 * abs(x).max()
    arcs = [rim[mid & (sign * (z * 1000. - rest[0, 2]) > 0.)] for sign in (1., -1.)]
    if any(len(a) < 3 for a in arcs):
        raise ValueError('Missing GNM collar')
    return weights, reg, rest, quads, edges, arcs


def _section(uv, edges, rows, labels=None):
    """Exact outer intersections of projected skin triangles at fixed rows."""
    a, b = uv[edges].transpose(1, 0, 2)
    start = np.searchsorted(rows, np.minimum(a[:, 1], b[:, 1]))
    span = np.searchsorted(rows, np.maximum(a[:, 1], b[:, 1])) - start
    edge = np.repeat(np.arange(len(edges)), span)
    row = np.arange(len(edge)) - np.repeat(span.cumsum() - span - start, span)
    u = (rows[row] - a[edge, 1]) / (b[edge, 1] - a[edge, 1])
    x = a[edge, 0] + u * (b[edge, 0] - a[edge, 0])
    # A missing scanline must fail the later test, never move into a new row.
    out = np.full((len(rows), 2), np.nan)
    if not len(x):
        return out, out.copy()
    order = np.lexsort((x, row))
    ids, begin = np.unique(row[order], return_index=True)
    sel = order[np.c_[begin, np.r_[begin[1:], len(order)] - 1]]
    out[ids] = x[sel]
    if labels is None:
        return out, None
    source = np.full_like(out, np.nan)
    i, j = edges[edge[sel]].transpose(2, 0, 1)
    source[ids] = labels[i] + u[sel] * (labels[j] - labels[i])
    return out, source


def _observe(slot, camera, mask, xyz, edges, weights, joints):
    """Find contiguous rows with both a throat and a nape, excluding the chin."""
    direction = -1 if slot == 2 else 1
    s = camera.scale
    if (mask.ndim != 2 or not .55 <= s <= 16. or
            not .78 < direction * camera.R[0, 2] <= 1.001 or camera.R[1, 1] > -.90):
        return None
    root, pivot = camera.project(joints)[:, 1]
    rows = np.unique(np.rint(np.arange(pivot, root + 5.*s, max(1., 1.5*s))).astype(int))
    rows = rows[(rows > 2) & (rows < len(mask)-3)]
    if len(rows) < 7:
        return None
    stripe = mask[rows] > 0
    width = stripe.shape[1]
    photo = np.c_[stripe.argmax(1), width - 1 - stripe[:, ::-1].argmax(1)]
    mesh, neck = _section(camera.project(xyz), edges, rows, weights)
    residual = (photo-mesh)/s
    # No clipped rows, multiple foreground islands, hair, shoulder flare or
    # large apparent changes in neck thickness. The old row set stays fixed.
    valid = ((photo[:, 0] > 2) & (photo[:, 1] < width-3) &
             (stripe.sum(1) == photo[:, 1]-photo[:, 0]+1) &
             (neck.min(1) > .23) & (abs(residual).max(1) < 10.) &
             (abs(residual[:, 0]-residual[:, 1]) < 12.))
    samples = np.flatnonzero(valid)
    runs = np.split(samples, np.flatnonzero(np.diff(samples) != 1) + 1)
    pick = max(runs, key=len)
    if len(pick) < 7 or np.ptp(rows[pick]) < 11.*s:
        return None
    # Average opposed margins to remove local radius, then solve the common
    # sagittal drift about the regressed head joint. Each side votes once.
    lever = (rows[pick]-pivot)/s
    dz = residual[pick].mean(1)/camera.R[0, 2]
    pitch = float(np.median(dz/np.maximum(lever, 15.)))
    if abs(pitch) > .10 or np.median(abs(dz-pitch*lever)) > 2.5:
        return None
    order = slice(None) if slot == 2 else slice(None, None, -1)
    return camera, rows[pick], photo[pick], pitch, abs(residual[pick, order]).mean(0)


def _fair(xyz, template, quads, gain):
    """Diffuse short changes in sagittal tangent along vertical quad strips."""
    a, b = quads.ravel(), np.roll(quads, -1, axis=1).ravel()
    dx, dy, _ = (template[b]-template[a]).T
    use = (abs(dy) > 1.5*abs(dx)) & (dy*(xyz[b, 1]-xyz[a, 1]) > 0.)
    # Only vertices with exactly one neighbour in each vertical direction.
    up, down = np.full((2, len(xyz)), -1, dtype=np.intp)
    for sign, lookup in ((1., up), (-1., down)):
        keep = use & (sign*dy > 0.)
        ii, first, counts = np.unique(a[keep], return_index=True, return_counts=True)
        lookup[ii[counts == 1]] = b[keep][first[counts == 1]]
    ids = np.flatnonzero((gain > 0.) & (up >= 0) & (down >= 0))
    hi, lo = up[ids], down[ids]
    y, z = xyz[:, 1], xyz[:, 2].copy()
    fraction = (y[ids]-y[lo])/(y[hi]-y[lo])
    for _ in range(6):
        chord = z[lo] + fraction*(z[hi]-z[lo])
        z[ids] += .48 * gain[ids] * (chord-z[ids])
    return np.clip(z-xyz[:, 2], -3.2, 3.2)


def _reconcile(xyz, delta, edges, observed, basis, prior):
    """Separate shared pitch and radius from opposing profile residuals.

    Project a 1 mm tangent step once. The two margins can then be solved
    independently while penalising a regression in either camera. The accepted
    candidate is always projected from scratch afterwards, without linearisation.
    """
    seed = xyz + delta
    plus = seed.copy()
    plus[:, 2] += basis
    steps = np.linspace(-2., 2., 41)
    cost = .06 * (steps[:, None] - prior)**2 * np.ones((1, 2))
    for slot, (camera, rows, photo, _, before) in observed.items():
        pred, _ = _section(camera.project(seed), edges, rows)
        test, _ = _section(camera.project(plus), edges, rows)
        error = pred[None] + (test-pred)[None] * steps[:, None, None] - photo[None]
        mae = abs(error).mean(1)/camera.scale
        if slot == 6:
            mae = mae[:, ::-1]
        cost += (mae + 6. * np.maximum(mae-before, 0.)**2) / len(observed)
    front, back = steps[cost.argmin(0)]
    return .5*(front+back), .5*(front-back)


def _safe(before, after, rest, faces, changed):
    local = faces[changed]
    ref, old, new = (normals(v, local) for v in (rest, before, after))
    projected = dot(old, new) / np.maximum(dot(old, old), 1.e-12)
    if ((projected < .52) | (projected > 1.75) |
            ((dot(old, ref) > 0) & (dot(new, ref) <= 0))).any():
        return False
    i, j = shared_edges(faces)
    near = changed[i] | changed[j]
    i, j = i[near], j[near]
    a, b = (unit(normals(v, faces)) for v in (before, after))
    if ((dot(a[i], a[j]) >= 0.) & (dot(b[i], b[j]) < 0.)).any():
        return False
    # Check against stationary geometry too, including the entire jaw.
    hits = crossings(after, faces, changed)
    return not hits or not (hits - crossings(before, faces, changed))


def _fit(head, vertices, views, info, *, rim_only=False):
    template, groups, faces, _ = head.surface
    weight, reg, rest, quads, edges, arcs = _rig(template, faces, groups)
    xyz = vertices.astype(float)*1000.
    t = template.astype(float)*1000.
    joints = reg @ xyz
    if not np.isfinite(joints).all() or not 45. < joints[1, 1]-joints[0, 1] < 120.:
        return vertices, dict(info, reason='unstable-joints')
    observed = {}
    for slot, camera in views.items():
        obs = _observe(slot, camera, head.profiles[slot][1], xyz, edges, weight, joints)
        if obs is not None:
            observed[slot] = obs
    if not observed:
        return vertices, dict(info, reason='unreliable-neck-contours')
    slopes = [obs[3] for obs in observed.values()]
    if np.ptp(slopes) > .08:
        return vertices, dict(info, reason='inconsistent-profiles')

    def arc_gap(v):
        return v[arcs[0]].mean(0)-v[arcs[1]].mean(0)

    _, gap, depth = arc_gap(xyz)
    if not 95. < depth < 245. or abs(gap) > .32 * depth:
        return vertices, dict(info, reason='unreliable-rim')
    # Compensate only the fore/aft component. A flat y=constant boundary
    # would remove the GNM clavicle and shoulder curvature.
    x, y, z = t.T
    root, pivot = rest[:, 1]
    active = groups['skin_exterior'] & ~groups['ears'] & ~groups['hockey_mask']
    influence = active * ramp(weight, .22, .76) * (1.-ramp(y, root + 18., pivot-28.))
    lower = 1.-ramp(y - .003*x*x, root-45., root-8.)
    tilt = np.clip(-.78*gap/depth, -.12, .12)
    dz = xyz[:, 2] - joints[0, 2]
    delta = np.zeros_like(xyz)
    delta[:, 1] = influence * lower * tilt * dz
    # Remove abrupt changes of tangent only on the cervical surface.
    gain = influence * ramp(y, root-40., root-20.) * ramp(abs(z), 12., 35.)
    angle = np.clip(np.mean(slopes), -.038, .038)
    # Standalone baseline only levels the open collar. The optional posture
    # control additionally fits depth against the trusted side contours.
    if not rim_only:
        delta[:, 2] = _fair(xyz+delta, t, quads, gain)
    span = joints[1, 1] - joints[0, 1]
    basis = influence * weight * (1.-ramp(y, root-12., pivot-32.))
    drift = radius = 0.
    if not rim_only:
        drift, radius = _reconcile(xyz, delta, edges, observed, basis, angle*span)
        delta[:, 2] += basis * (drift + radius * np.clip(dz/40., -1., 1.))
    info['rimOnly'] = rim_only

    strength = head.percent/100. * (1. if len(observed) == 2 else .5)
    strength *= min(1., 10./max(length(delta).max(), 1.e-6))
    info.update(slots=sorted(observed), jointSpanMm=round(float(joints[1, 1]-joints[0, 1]), 4),
                rimGapBeforeMm=round(float(abs(gap)), 4),
                rimPitchBeforeDeg=round(float(np.degrees(np.arctan2(gap, depth))), 4),
                fitPitchDeg=round(float(np.degrees(np.arctan(angle))), 4))
    for fraction in (1., .65, .4, .2):
        out = ((xyz + strength*fraction*delta)*.001).astype(vertices.dtype)
        moved = np.any(delta != 0., axis=1)
        out[~moved] = vertices[~moved]
        final = out.astype(float)*1000.
        peak = length(final-xyz).max()
        if peak < .01:
            return vertices, dict(info, reason='negligible-correction')
        if not np.isfinite(final).all():
            continue
        errors = {}
        for slot, (cam, rows, photo, pitch, prior) in observed.items():
            projected, _ = _section(cam.project(final), edges, rows)
            updated = abs(photo-projected).mean(0)/cam.scale
            if slot == 6:
                updated = updated[::-1]
            if (not np.isfinite(updated).all() or (updated-prior).max() > .20 or
                    (updated-prior).mean() > .10):
                break
            errors[str(slot)] = dict(rows=len(rows), pitchDeg=round(float(np.degrees(np.arctan(pitch))), 4),
                                     frontNapeBeforeMm=prior.round(4).tolist(),
                                     frontNapeAfterMm=updated.round(4).tolist())
        if len(errors) != len(observed):
            continue
        changed = moved[faces].any(1)
        if not _safe(xyz, final, t, faces, changed):
            continue
        _, dy, dz = arc_gap(final)
        info.update(applied=True, fraction=round(float(strength*fraction), 5),
                    appliedDriftMm=round(float(drift*strength*fraction), 4),
                    radiusMm=round(float(radius*strength*fraction), 4),
                    rimGapAfterMm=round(float(abs(dy)), 4),
                    rimPitchAfterDeg=round(float(np.degrees(np.arctan2(dy, dz))), 4),
                    views=errors, maxShiftMm=round(float(peak), 4),
                    moved=int(np.any(out != vertices, axis=1).sum()),
                    testedFaces=int(changed.sum()), addedCrossings=0, addedFolds=0)
        return out, info
    return vertices, dict(info, reason='projection-or-surface-guard')


def correct_neck(head, vertices, *, native_frame=False, rim_only=False):
    """Use only successfully registered profiles and the final shared cameras."""
    info = dict(applied=False, percent=head.percent)
    # Only the native head solve may use the open-cut posture model. Never
    # feed a rescaled, attached body surface back into the neck fitter.
    if not (native_frame or getattr(head, 'standalone', False)) or not head.percent:
        return vertices, dict(info, reason='combined-or-zero-strength')
    views = {}
    for slot in (2, 6):
        detection = getattr(head, 'detections', {}).get(str(slot), {})
        camera = getattr(head, 'photo_cameras', {}).get(slot)
        if (camera is not None and slot in getattr(head, 'profiles', {}) and detection.get('detected') and
                detection.get('count') == 729 and detection.get('confidence', 0.) >= .955):
            views[slot] = camera
    if not views:
        return vertices, dict(info, reason='no-trusted-profile')
    try:
        return _fit(head, vertices, views, info, rim_only=rim_only)
    except (ValueError, IndexError, KeyError, ArithmeticError, np.linalg.LinAlgError) as exc:
        return vertices, dict(info, reason='invalid-neck-data', error=type(exc).__name__)
