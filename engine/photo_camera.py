"""Estimate small per-photo pose errors in GNM coordinates, without moving vertices."""
from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from photo_contours import boundary, outline, visible_ids
from body_head_camera import PerspectiveCamera, _euler_front


def angles(camera):
    """Invert _euler_front, including the sign convention for image roll."""
    r = camera.R
    yaw = np.arctan2(r[2, 0], r[2, 2])
    pitch = np.arcsin(np.clip(r[2, 1], -1., 1.))
    axes = _euler_front(yaw, pitch, 0.)
    return np.array([yaw, pitch, np.arctan2(r[0] @ axes[1], r[0] @ axes[0])])


def _move(camera, pose, delta):
    # Parameters are degrees, relative percent and image-plane millimetres.
    return PerspectiveCamera(
        _euler_front(*(pose + np.radians(delta[:3]))), camera.anchor,
        camera.scale * (1. + .01 * delta[3]), camera.inv_dist,
        camera.offset + camera.scale * delta[4:])


def _bands(points, top, height):
    # Hold back one of every four horizontal strips from the camera solve.
    return np.floor((points[:, 1]-top) * 24. / height).astype(int) % 4 == 1


def calibrate(vertices, template, groups, ids, skin, camera, mask, observed, slot, sigma=None):
    """Use tracked, camera-facing landmarks and the visible outline of a provisional head.

    Distance remains a prior: without a known sensor crop it cannot be separated
    reliably from scale. Validate the update against unused strips and landmarks.
    """
    def skip(reason):
        return camera, dict(applied=False, reason=reason)

    if slot not in (0, 2, 6) or not np.isfinite(camera.scale) or camera.scale < .5:
        return skip('unsupported-view')
    edge = outline(mask)
    if len(edge) < 100:
        return skip('missing-contour')
    base = camera.project(vertices)
    chin = base[groups['chin_region']]
    if not len(chin):
        return skip('missing-chin')
    scale = camera.scale
    stop = chin[:, 1].max() + 1.5*scale
    target = edge[edge[:, 1] < stop]
    if len(target) < 100 or np.ptp(target[:, 1]) < 90.*scale:
        return skip('partial-contour')
    top = target[:, 1].min()
    height = stop-top
    pose = angles(camera)
    good = visible_ids(template, groups, ids, slot) & ~groups['ears'][ids]
    good &= np.isfinite(observed).all(1)
    if slot:
        good &= template[ids, 0] * (1 if slot == 2 else -1) >= 0.
    idx = ids[good]
    key = (groups['eyes'] | groups['nose_region'] | groups['upper_lip'] | groups['lower_lip'])[idx]
    if len(idx) < 40 or key.sum() < 15:
        return skip('insufficient-tracks')
    conf = np.ones(len(idx))
    if sigma is not None:
        std = sigma[good]
        conf = np.where(np.isfinite(std), np.clip(1.5*scale/np.maximum(std, .1), .15, 1.), 0.)
    # Clipped confidence keeps unusually uncertain or spurious tracks from driving pose.
    seen = observed[good]
    gap = np.linalg.norm(seen-base[idx], axis=1) / scale
    conf *= 1. / np.sqrt(1. + (gap / 4.)**2)
    if conf.sum() < .3*len(idx):
        return skip('uncertain-tracks')
    train = np.arange(len(idx)) % 4 != 1
    # Balance the influence of the mouth and eyes against the much longer scalp edge.
    core = idx[key & train]
    normal = np.roll(edge, -5, axis=0) - np.roll(edge, 5, axis=0)
    normal = normal[:, ::-1] * [1., -1.]
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1.)
    tree = cKDTree(edge)
    exterior = np.flatnonzero(groups['skin_exterior'])
    if not len(exterior):
        return skip('missing-exterior')
    hold = _bands(target, top, height)

    if len(core) < 8:
        return skip('insufficient-anchors')

    def measure(projected, curve):
        line = curve[curve[:, 1] < stop]
        test = _bands(line, top, height)
        if min(len(line), len(target)) < 100 or min(test.sum(), hold.sum()) < 20:
            return None
        a = tree.query(line)[0]
        b = cKDTree(curve).query(target)[0]
        tracks = np.linalg.norm(projected[idx]-seen, axis=1)
        motion = np.linalg.norm(projected[idx[key]]-base[idx[key]], axis=1)
        return np.array([np.r_[a, b].mean(), np.r_[a[test], b[hold]].mean(),
                         np.average(tracks[~train], weights=conf[~train]+1.e-8),
                         np.percentile(motion, 90)]) / scale

    limits = np.array([12. if slot else 5., 5., 3., 5., 4., 4.])
    delta = np.zeros(6)
    first = None
    for iteration in range(4):
        projected = _move(camera, pose, delta).project(vertices)
        curve = boundary(projected, skin, mask.shape)
        if not iteration:
            first = measure(projected, curve)
            if first is None or first[0] > 8.:
                return skip('unreliable-contour')
        sample = curve[(curve[:, 1] < stop) & ~_bands(curve, top, height)]
        sample = sample[::max(1, round(len(sample)/600))]
        dist, hit = tree.query(sample)
        valid = (dist < 14.*scale) & ~_bands(edge[hit], top, height)
        if valid.sum() < 65:
            return skip('insufficient-overlap')
        sample, hit = sample[valid], hit[valid]
        # Local silhouette points move with the closest exterior vertex. Refresh
        # correspondences after each update so a hidden edge cannot take over.
        near = exterior[cKDTree(projected[exterior]).query(sample)[1]]
        remainder = sample - projected[near] - edge[hit]

        def loss(x):
            trial = _move(camera, pose, x)
            along_normal = ((trial.project(vertices[near])+remainder)*normal[hit]).sum(1)
            residual = (trial.project(vertices[idx[train]])-seen[train])*conf[train, None]
            drift = trial.project(vertices[core])-base[core]
            return np.r_[along_normal/scale, .85*residual.ravel()/scale,
                         2.4*drift.ravel()/scale, x*[.7, 1., 1.5, .75, 1.5, 1.5]]
        step = least_squares(loss, delta, bounds=(-limits, limits), loss='soft_l1',
                             f_scale=1., max_nfev=18).x
        if not np.isfinite(step).all():
            return skip('invalid-pose')
        change = np.linalg.norm(step-delta)
        delta = step
        if change < .015:
            break

    trial = _move(camera, pose, delta)
    p = trial.project(vertices)
    last = measure(p, boundary(p, skin, mask.shape))
    if last is None:
        return skip('insufficient-overlap')
    reason = None
    if last[0] >= first[0] - max(.01, first[0]*.012):
        reason = 'no-contour-gain'
    elif last[1] > first[1]:
        reason = 'validation-contour'
    elif last[2] > first[2]+.06 or last[3] > .75:
        reason = 'landmark-drift'
    elif p[exterior, 1].min() < 1. and base[exterior, 1].min() >= 1.:
        reason = 'clipped-crown'

    def describe(values):
        return dict(zip(('contour', 'heldContour', 'heldTracks', 'anchorDriftP90'),
                        values.round(4).tolist()))

    info = dict(applied=reason is None, reason=reason,
                proposedRotationDeg=delta[:3].round(5).tolist(),
                proposedScalePercent=round(float(delta[3]), 5),
                proposedShiftMm=delta[4:].round(5).tolist(),
                beforeMm=describe(first), candidateMm=describe(last))
    return (camera if reason else trial), info


def check_views(reference, proposal, groups, skin, masks):
    """Reject a change in shared 3D shape that spoils another camera's outline."""
    original, cameras = reference
    updated, proposed = proposal
    if not cameras or cameras.keys() != proposed.keys():
        return False, {}
    scores = {}
    for slot, camera in cameras.items():
        mask = masks[slot]
        photo = outline(mask)
        stop = camera.project(original[groups['chin_region']])[:, 1].max() + camera.scale
        target = photo[photo[:, 1] < stop]
        if len(target) < 100:
            return False, scores
        tree = cKDTree(photo)

        def error(xyz, cam):
            contour = boundary(cam.project(xyz), skin, mask.shape)
            face = contour[contour[:, 1] < stop]
            if len(face) < 100:
                return None
            return float(np.mean(np.r_[tree.query(face)[0], cKDTree(contour).query(target)[0]]))/camera.scale

        before, after = error(original, camera), error(updated, proposed[slot])
        if before is None or after is None:
            return False, scores
        scores[str(slot)] = [before, after]
    errors = np.array(list(scores.values()))
    # A mean gain must not conceal a regression in another view. Tolerate
    # subpixel raster noise up to a tenth of a pixel in each source image.
    diff = errors[:, 1]-errors[:, 0]
    pixels = diff * np.array([cam.scale for cam in cameras.values()])
    return bool(diff.mean() < 0. and pixels.max() <= .1), scores
