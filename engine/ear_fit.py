"""Bilateral GNM pinna fit in the original calibrated photo coordinates."""
import cv2
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree


def _rim(projected, sign):
    # A support point is a true exterior point in this view, regardless of
    # rotation. Only the free rim, never the inner attachment, can constrain it.
    angle = np.linspace(-1.65, 1.95, 48)
    normal = np.column_stack((sign * np.cos(angle), np.sin(angle)))
    idx = (normal @ projected.T).argmax(1)
    return idx, normal


def _rim_matches(camera, xyz, sign, image, frontal):
    projected = camera.project(xyz)
    idx, normal = _rim(projected, sign)
    uv = projected[idx]
    scale = camera.scale
    if frontal:
        # Lookup on the measured outer contour avoids confusing the temple
        # or concha with the external helix.
        dist, nearest = image.query(uv)
        offset = image.data[nearest] - uv
        shift = np.einsum('ij,ij->i', offset, normal) / scale
        quality = np.exp(-.5 * (dist / (scale * 3.5)) ** 2)
        quality[(dist > scale * 6) | (sign * normal[:, 0] < .10)] = 0
    else:
        # Search for the outer light-to-shadow transition along each normal.
        # The nearest strong edge alone tends to lock onto the inner ridge.
        step = np.linspace(-4.5, 4.5, 37)
        pos = uv[:, None, :] + normal[:, None, :] * step[None, :, None] * scale
        sample = cv2.remap(image, pos.astype('f'), None, cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_REPLICATE)
        response = sample[:, :-4] - sample[:, 4:]
        offsets = step[2:-2]
        score = response * np.exp(-.5 * (offsets / 2.8)**2)
        hit = np.argmax(score, axis=1)
        shift = offsets[hit]
        quality = np.clip((np.max(score, axis=1) - 3) / 12, 0, 1)
    match = quality > .05
    return idx[match], normal[match], shift[match], quality[match]


def _fit(xyz, local, views, sign):
    # A single smooth transform preserves the high-frequency cartilage folds.
    # Basis coordinates in mm keep rotation, scale and shear priors comparable.
    rel = xyz - xyz.mean(0)
    # A quadratic in height and depth can adjust the lobe independently of
    # the helix without matching noisy measurements vertex by vertex.
    y, z = rel[:, 1], rel[:, 2]
    basis = np.column_stack((np.ones(len(xyz)), rel, y*y/24., y*z/19., z*z/17.))
    coeff = np.zeros((basis.shape[1], 3))
    ridge = np.repeat([.10, 13., 14., 14., 17., 21., 24.], 3)
    hits = [0, 0]
    for iteration in range(6):
        cur = xyz + basis @ coeff
        rows, targets = [np.diag(ridge)], [-ridge * coeff.ravel()]
        for view, (camera, measured, trust, image) in enumerate(views):
            pts = cur[local]
            err = (measured - camera.project(pts)) / camera.scale
            weight = np.sqrt(trust / np.maximum(1., np.linalg.norm(err - np.median(err, axis=0), axis=1) / 3.))
            jac = camera.jacobian(pts, normalized=True)
            rows.append(np.einsum('ijk,im,i->ijmk', jac, basis[local], weight).reshape(-1, coeff.size))
            targets.append((err * weight[:, None]).ravel())
            if iteration == 0:
                continue
            idx, direction, offset, confidence = _rim_matches(camera, cur, sign, image, view == 0)
            hits[view] = len(idx)
            if len(idx) < 8:
                continue
            jac = camera.jacobian(cur[idx], normalized=True)
            weight = np.sqrt(confidence * (1.8 if view == 0 else .70))
            rows.append(np.einsum('ij,ijk,im,i->imk', direction, jac, basis[idx], weight).reshape(-1, coeff.size))
            targets.append(offset * weight)
        coeff += np.linalg.lstsq(np.vstack(rows), np.concatenate(targets), rcond=None)[0].reshape(coeff.shape)
    return basis @ coeff, hits


def _ear_support(xyz, tri, ears):
    """Anchor the seam and taper entirely inside the pinna along mesh edges."""
    support = ears.astype(float)
    mixed = tri[ears[tri].any(1) & ~ears[tri].all(1)]
    roots = np.unique(mixed[ears[mixed]])
    if not len(roots):
        return support
    edges = tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    edges = edges[ears[edges].all(1)]
    a, b = np.unique(np.sort(edges, axis=1), axis=0).T
    length = np.linalg.norm(xyz[a] - xyz[b], axis=1)
    graph = csr_matrix((length, (a, b)), shape=(len(xyz), len(xyz)))
    distance = dijkstra(graph, directed=False, indices=roots, min_only=True)
    u = np.minimum(distance[ears] / 14., 1.)
    support[ears] = u*u*(3.-2.*u)
    return support


def _guard(xyz, change, tri, template, ears):
    """Use native pinna normals and pre-fit adjacent skin normals to reject folds."""
    active = tri[(np.linalg.norm(change, axis=1)[tri] > 1.e-6).any(1)]
    if not len(active) or not np.isfinite(change).all():
        return 0.
    def cross(p):
        a, b, c = p[active].transpose(1, 0, 2)
        return np.cross(b-a, c-a)
    start = cross(xyz)
    rim = ears[active].any(1)
    start[rim] = cross(template)[rim]
    sq = np.einsum('ij,ij->i', start, start)
    valid = sq > 1.e-14
    limit = min(1., 16. / max(np.linalg.norm(change, axis=1).max(), 1.e-8))
    for _ in range(12):
        finish = cross(xyz + change * limit)
        area = np.einsum('ij,ij->i', start, finish)
        if np.all((area[valid] > .35*sq[valid]) & (area[valid] < 2.2*sq[valid])):
            return limit
        limit *= .8
    return 0.


def fit_ears(head, xyz_mm, template_mm, groups, tri, ids, front_cam, side_cams):
    """Align the visible pinna in each calibrated view, independently, in mm."""
    report = {}
    if not getattr(head, 'detail', False) or front_cam is None:
        return xyz_mm, report
    from face_detail import _front_mask
    contours, _ = cv2.findContours(_front_mask(head.front), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return xyz_mm, {str(s): dict(slot=s, applied=False, reason='no-front-contour') for s in (2, 6)}
    outline = cKDTree(max(contours, key=cv2.contourArea)[:, 0])
    change = np.zeros_like(xyz_mm, dtype=float)
    ears = groups['ears']
    tracks = {}
    for slot, sign in ((2, 1.), (6, -1.)):
        info = report[str(slot)] = dict(slot=slot, applied=False, moved=0, scaleApplied=0., maxAppliedMm=0.,
                                        shapeSource=slot, mirrored=False, textureSource=slot)
        cam = side_cams.get(slot)
        points = head.side_points.get(slot)
        if cam is None or points is None or slot not in head.profiles or cam.scale < 1:
            info['reason'] = 'uncalibrated-profile'
            continue
        mask = ears & (template_mm[:, 0] * sign > 0)
        where = mask[ids]
        observed = points[where]
        front = head.observed[where]
        sigma = getattr(head, 'side_sigma', {}).get(slot)
        spread = np.ones(len(observed)) if sigma is None else sigma[where] / cam.scale
        error = (observed - cam.project(xyz_mm[ids[where]])) / cam.scale
        if (where.sum() < 6 or not np.isfinite(front).all() or not np.isfinite(error).all()
                or not np.isfinite(spread).all()
                or np.median(spread) > 4.5 or np.median(np.linalg.norm(error, axis=1)) > 18.
                or np.median(np.linalg.norm(error - np.median(error, axis=0), axis=1)) > 6.):
            info['reason'] = 'weak-ear-tracks'
            continue
        rgb, foreground = head.profiles[slot]
        inside = cv2.remap(foreground.astype('uint8'), observed.astype('f')[:,None], None, cv2.INTER_NEAREST)
        if (inside > 0).mean() < .80:
            info['reason'] = 'off-profile'
            continue
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype('f')
        gray = cv2.GaussianBlur(gray, (0, 0), max(.7, cam.scale*.4))
        local = np.searchsorted(np.flatnonzero(mask), ids[where])
        views = [(front_cam, front, np.full(len(front), 1.6), outline),
                 (cam, observed, np.clip((2./np.maximum(spread, .5))**2, .3, 1.6), gray)]
        # Retain the solved position and restore the native cartilage before
        # fitting the person's free rim. The raw PCA field can invert thin
        # triangles along the helix; smoothing xyz would erase the folds.
        native = template_mm[mask]
        clean = native + (xyz_mm[mask] - native).mean(0)
        fitted, hits = _fit(clean, local, views, sign)
        change[mask] = clean + fitted - xyz_mm[mask]
        tracks[slot] = mask, ids[where], views
        info.update(outerSamples=hits[1], frontSamples=hits[0], landmarks=int(where.sum()))
    if not tracks:
        return xyz_mm, report
    skin_tri = tri[groups['skin'][tri].all(1)]
    support = _ear_support(xyz_mm, skin_tri, ears)
    result = xyz_mm.copy()
    for slot, (mask, track, views) in tracks.items():
        info = report[str(slot)]
        # Neither a difficult rim nor its safety limit can affect the other ear.
        local = np.zeros_like(change)
        local[mask] = change[mask] * support[mask, None]
        fraction = _guard(xyz_mm, local, skin_tri, template_mm, ears)
        if fraction:
            result[mask] = xyz_mm[mask] + fraction * local[mask]
        moved = np.linalg.norm(result[mask] - xyz_mm[mask], axis=1)
        if fraction == 0.:
            info['reason'] = 'geometry-guard'
        info.update(applied=bool((moved > .001).any()), moved=int((moved > .001).sum()),
                    scaleApplied=round(float(fraction), 4), maxAppliedMm=round(float(moved.max()), 4))
        for name, (cam, measured, _, _) in zip(('front', 'side'), views):
            for stage, points in (('Before', xyz_mm), ('After', result)):
                residual = np.linalg.norm(measured - cam.project(points[track]), axis=1) / cam.scale
                info[name+stage+'Mm'] = round(float(np.median(residual)), 4)
    return result, report
