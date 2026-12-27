"""Fit visible triangle silhouettes and GNM correspondences in the same cameras."""
from __future__ import annotations

import cv2
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import diags, hstack, vstack
from scipy.sparse.linalg import lsmr

from body_head_camera import ramp, PRIOR_INV_DIST


def outline(mask):
    curves = cv2.findContours(mask.astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    if not curves:
        return np.empty((0, 2))
    curve = max(curves, key=cv2.contourArea)[:, 0].astype(float)
    h, w = mask.shape
    return curve[((curve > 1) & (curve < [w - 2, h - 2])).all(1)]


def boundary(points, faces, shape):
    """Project the union, including the concave underside of the chin."""
    raster = np.zeros(shape, np.uint8)
    for triangle in np.rint(points).astype(np.int32)[faces]:
        cv2.fillConvexPoly(raster, triangle, 1)
    return outline(raster)


def visible_ids(template, groups, ids, slot):
    x, y, z = template[ids].T
    near = ((1 if slot == 2 else -1) * x > -3) if slot else (z > 0)
    return (groups['skin_exterior'] | groups['eyes'])[ids] & near & (y > 165)


def camera_record(camera, width):
    # Effective FOV for the cropped input, not an EXIF reading.
    return dict(scale=float(camera.scale), distanceMm=camera.distance_mm,
                horizontalFovDeg=float(np.degrees(2*np.arctan(.5*width*camera.inv_dist/camera.scale))),
                R=camera.R.tolist(), anchor=camera.anchor.tolist(), offset=camera.offset.tolist())


def select_camera(v, template, groups, ids, skin, slot, points, mask, fit, fixed):
    """Choose a bounded perspective hypothesis before any residual vertex edits."""
    inv = [fixed] if fixed is not None else [1/d for d in (1000., 1400., 1800., 2400., 3200.)]
    photo = outline(mask)
    near = visible_ids(template, groups, ids, slot)
    near &= ~groups['ears'][ids]
    tree = cKDTree(photo) if len(photo) > 50 else None
    best, trials = None, []
    for q in inv:
        camera = fit(q)
        if camera is None:
            continue
        p = camera.project(v)
        lm = np.linalg.norm(p[ids[near]] - points[near], axis=1) / camera.scale
        lm_cost = float(np.minimum(lm, 5.).mean())
        sil_cost = None
        if tree is not None:
            edge = boundary(p, skin, mask.shape)
            valid = edge[:, 1] < camera.offset[1] + 130 * camera.scale
            if valid.sum() > 25:
                dist = tree.query(edge[valid])[0] / camera.scale
                sil_cost = float(np.minimum(dist, 7.).mean())
        score = lm_cost + (sil_cost or 0.) + .12 * ((q / PRIOR_INV_DIST - 1.) ** 2)
        trials.append(dict(distanceMm=camera.distance_mm, landmarkCost=lm_cost,
                           contourCost=sil_cost, cost=score))
        if best is None or score < best[0]:
            best = score, camera
    return (best[1] if best else None), trials


def _field(template, active):
    """Smooth local offsets shared across adjacent skin, lips and eye components."""
    # Centroids of occupied cells prevent isolated per-vertex spikes on the cheek.
    _, idx = np.unique(np.rint(template[active] / 12.), axis=0, return_index=True)
    centers = template[active][idx]
    x, y, z = template.T
    jaw = active & (y > 170.) & (y < 226.) & (z > 75.) & (np.abs(x) < 49.)
    _, fine = np.unique(np.rint(template[jaw] / 7.), axis=0, return_index=True)
    centers = np.unique(np.vstack((centers, template[jaw][fine])), axis=0)
    basis = cKDTree(template).sparse_distance_matrix(cKDTree(centers), 34., output_type='coo_matrix')
    basis.data = np.exp(-.5*(basis.data/10.)**2) * ramp(basis.data, 34., 26.)
    basis = basis.tocsr()
    return diags(ramp(template[:, 1], 125., 160.) / np.maximum(basis.sum(1).A1, 1.)) @ basis


def _jaw_edge(p, template, skin, gray, scale):
    """Track the internal chin/neck boundary hidden by the foreground mask."""
    # Occluding edges separate front-facing and rear-facing triangles. Only
    # use the anterior jaw strip, where neck shadows can confirm a boundary.
    x, y, z = template.T
    zone = (y > 162.) & (y < 226.) & (z > 60.) & (abs(x) < 56.)
    faces = skin[zone[skin].any(1)]
    a, b, c = p[faces].transpose(1, 0, 2)
    facing = (b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1]) < (b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])
    k = np.intersect1d(faces[facing], faces[~facing])
    k = k[zone[k]]
    if not len(k):
        return k, np.empty((0, 2)), np.empty(0)
    offsets = np.linspace(-4., 4., 33)
    samples = p[k, None, :] + offsets[None, :, None] * np.array([0., scale])
    values = cv2.remap(gray, samples.astype('f'), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    contrast = (values[:, :-4] - values[:, 4:]) * np.exp(-.5 * (offsets[2:-2]/2.5)**2)
    best = np.argmax(contrast, axis=1)
    steps = offsets[2:-2][best]
    trust = ramp(contrast.max(1), 4., 14.) * ramp(np.abs(steps), 3.5, 2.)
    return k, np.column_stack((np.zeros_like(steps), steps)), trust


def projected_rows(camera, positions, basis, residual, gain):
    """One visible-contour observation system, shared by head and body."""
    jac = camera.jacobian(positions, normalized=True)
    for j in range(2):
        weight = gain if gain.ndim == 1 else gain[:, j]
        block = hstack([basis.multiply((weight * jac[:, j, axis])[:, None])
                        for axis in range(3)])
        yield block, weight * residual[:, j]


def solve_field(blocks, rhs, damping):
    """Solve bounded, damped least-squares offsets in all three axes."""
    solution = lsmr(vstack(blocks, format='csr'), np.concatenate(rhs),
                    damp=damping, maxiter=60, atol=1.e-5, btol=1.e-5)[0]
    return solution.reshape(3, -1).T


def refine(v, template, groups, ids, skin, cameras, masks, observed, sigma, front_bgr, *, skull=None):
    """Fit a regularized 3D field to visible contours and tracked facial features.

    Camera coordinates stay fixed during this solve. Hidden triangles and the
    shoulder cut cannot pull the solver toward the exterior of the photograph.
    """
    exterior = groups['skin_exterior'] & ~groups['ears'] & (template[:, 1] > 140.)
    if skull is not None:
        exterior &= skull == 1.
    basis = _field(template, exterior)
    if skull is not None:
        basis = diags(skull) @ basis
    available = {}
    for slot in cameras:
        edge = outline(masks[slot])
        if len(edge) > 50:
            available[slot] = cKDTree(edge)
    if not available:
        return v.copy(), {}
    gray = cv2.cvtColor(front_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray = cv2.GaussianBlur(gray, (0, 0), max(.6, cameras[0].scale * .3))
    out = v.copy()
    stats = {}
    for iteration in range(3):
        blocks, rhs = [], []
        for slot, tree in available.items():
            cam = cameras[slot]
            p = cam.project(out)
            edge = boundary(p, skin, masks[slot].shape)
            if len(edge) < 30:
                continue
            # Only vertices on the actual exterior silhouette have a contour vote.
            exterior_ids = np.flatnonzero(exterior)
            dist = cKDTree(edge).query(p[exterior_ids])[0]
            k = exterior_ids[dist < 1.55]
            match, nearest = tree.query(p[k])
            gap = (tree.data[nearest] - p[k]) / cam.scale
            error = match / cam.scale
            weight = ramp(error, 13., 5.) * ramp(template[k, 1], 140., 164.)
            if not slot:
                # Prevent matching the temple itself to the outer helix.
                ear_range = p[groups['ears'], 1]
                weight *= np.where((p[k, 1] > ear_range.min()-4) &
                                   (p[k, 1] < ear_range.max()+4), .08, 1.)
            else:
                weight *= .65 if len(cameras) > 2 else 1.
            weight *= 5. / np.sqrt(1. + (error / 3.0)**2)
            if slot == 0:
                jaw, shifts, reliability = _jaw_edge(p, template, skin, gray, cam.scale)
                k = np.r_[k, jaw]
                gap = np.vstack((gap, shifts))
                weight = np.r_[weight, reliability * 2.5]
            if skull is not None:
                weight *= skull[k] == 1.
            keep = weight > .01
            if np.count_nonzero(keep) < 15:
                continue
            lm = visible_ids(template, groups, ids, slot) & ~groups['ears'][ids]
            if skull is not None:
                lm &= skull[ids] == 1.
            # Facial features constrain the jaw behind the frontal neck silhouette.
            # Never force a visible contour to match an inferred hidden landmark.
            l = ids[lm]
            residual = (observed[slot][lm] - p[l]) / cam.scale
            w = 1 / np.sqrt(1 + (np.linalg.norm(residual, axis=1) / 2.5)**2)
            x, y, z = template[l].T
            if slot:
                w *= ramp(x * (1 if slot == 2 else -1), -4., 12.) * .5
                if slot in sigma:
                    w *= np.clip(1.5 * cam.scale / np.maximum(sigma[slot][lm], .1), .2, 1.)
                # The side views also constrain the depth of the jaw away from
                # the mid-line. Let the visible silhouette govern the chin tip.
                w *= np.where(groups['chin_region'][l], 1. + 10. * ramp(abs(x), 6., 18.), 1.)
            else:
                w *= np.where((y < 245) & (z > 58.) & (abs(x) > 18.), 1.85, 1.)
            w *= np.where(groups['eyes'][l], 3., 1.)
            use = np.r_[k[keep], l]
            gain = np.sqrt(np.r_[weight[keep], w])
            residuals = np.vstack((gap[keep], residual))
            for block, target in projected_rows(cam, out[use], basis[use], residuals, gain):
                blocks.append(block)
                rhs.append(target)
            stats[str(slot)] = dict(contourVertices=int(keep.sum()), tracked=int(lm.sum()))
        if not blocks:
            break
        step = basis @ solve_field(blocks, rhs, .55 + .18*iteration)
        # Use the regularized field directly. A global 6 mm clamp used to
        # flatten the larger corrections required by individual silhouettes.
        out += .88*step
    return out, stats


def _round_vault(vertices, template, groups, skin):
    """Fit one continuous cap to horizontal sections of the registered skull.

    For a drop h from the apex, each squared semi-axis is h*(a-b*h).
    The two axes share the apex and a medial plane. The fore-aft centre
    may drift smoothly with height to retain the occipital profile.
    """
    outer = groups['skin_exterior'] & ~groups['ears']
    ids = np.flatnonzero(outer & (template[:, 1] > 330.))
    if len(ids) < 100:
        return vertices, None
    top = vertices[ids, 1].max()
    # Intersect mesh edges, rather than using vertex bins. The latter bias
    # sections toward densely tessellated parts of the forehead.
    faces = skin[outer[skin].all(1) & (template[skin, 1].max(1) > 305.)]
    start = vertices[faces.ravel()]
    end = vertices[faces[:, [1, 2, 0]].ravel()]
    drops = np.arange(4., 77., 3.)
    lower, upper = [], []
    for h in drops:
        level = top-h
        crosses = (start[:, 1] <= level) & (end[:, 1] > level)
        if crosses.sum() < 12:
            return vertices, None
        p = start[crosses]
        edge = end[crosses]-p
        ring = p + edge*((level-p[:, 1])/edge[:, 1])[:, None]
        lower.append(ring[:, [0, 2]].min(0))
        upper.append(ring[:, [0, 2]].max(0))
    centre = .5*(np.array(upper)+lower)
    radius = .5*(np.array(upper)-lower)
    if np.any(radius <= 0.) or np.any(radius[0] >= radius[-1]):
        return vertices, None

    # Fit the overall width and depth, downweighting the larger low sections.
    basis = np.column_stack((drops, -drops**2))
    w = 1./np.sqrt(drops[:, None])
    a, b = np.linalg.lstsq(basis*w, radius**2*w, rcond=None)[0]
    # Partially equalize the two apex curvatures while keeping the section
    # 50 mm below the crown unchanged. Avoid imposing a spherical skull.
    adjust = .20*(a.mean()-a)
    a += adjust
    b += adjust/50.
    if np.any(a <= 0.) or np.any(b <= 0.) or np.any(a-drops[-1]*b < 30.):
        return vertices, None

    design = np.column_stack((np.ones(len(drops)), drops, drops**2))
    depth = centre[:, 1]
    linear = np.linalg.lstsq(design[:, :2], depth, rcond=None)[0]
    quadratic = np.linalg.lstsq(design, depth, rcond=None)[0]
    z0, slope, bend = .30*np.r_[linear, 0.] + .70*quadratic
    x0 = np.median(centre[:, 0])

    # Project onto the implicit cap along its normal. The cross term
    # retains some fullness on the diagonals without a seam between views.
    points = vertices[ids].copy()
    cross = .0035
    for _ in range(5):
        h = top-points[:, 1]
        offset = points[:, [0, 2]]-[x0, z0]
        offset[:, 1] -= h*(slope+h*bend)
        denom = np.maximum(a-h[:, None]*b, 40.)
        terms = offset**2/denom
        error = terms.sum(1)-h-cross*terms.prod(1)
        factor = 1.-cross*terms[:, ::-1]
        along = 2.*offset*factor/denom
        vertical = (1. + along[:, 1]*(slope+2.*h*bend)
                    - (terms*b*factor/denom).sum(1))
        gradient = np.column_stack((along[:, 0], vertical, along[:, 1]))
        points -= gradient*(error/np.maximum((gradient**2).sum(1), 1.e-8))[:, None]
    delta = (points-vertices[ids])*ramp(template[ids, 1], 330., 386.)[:, None]
    if not np.isfinite(delta).all():
        return vertices, None
    # Scale the whole field together so the bound cannot form a hard ridge.
    largest = np.linalg.norm(delta, axis=1).max()
    result = vertices.copy()
    result[ids] += delta * (3.5/max(3.5, largest))
    return result, dict(sections=len(drops), maxShiftMm=round(float(min(largest, 3.5)), 4),
                        apexRadiiMm=(a/2.).round(3).tolist())


def fair_crown(vertices, template, groups, skin, cameras, masks):
    """Regularize shape offsets above the brows while retaining measured silhouettes.

    A contour fit can lift a narrow strip directly under each camera outline.
    Use the native GNM surface as the curvature reference between those strips.
    All distances are in mm. The rear view remains a texture-only registration.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    slots = [s for s in (0, 2, 6) if s in cameras and s in masks]
    if 0 not in slots or len(slots) < 2:
        return vertices, {'applied': False}
    active = groups['skin_exterior'] & ~groups['ears'] & (template[:, 1] > 309.)
    ids = np.flatnonzero(active)
    faces = skin[active[skin].any(1)]
    if not len(faces) or not len(ids):
        return vertices, {'applied': False}

    # Cotangent Laplacian on the undeformed mesh. Include the stationary
    # one-ring in the differential so the forehead joins the brow smoothly.
    points = template[faces]
    a, b, c = points.transpose(1, 0, 2)
    twice_area = np.maximum(np.linalg.norm(np.cross(b-a, c-a), axis=1), 1.e-7)
    area = np.bincount(faces.ravel(), weights=np.repeat(twice_area/6., 3),
                       minlength=len(template))[ids]
    if np.any(area <= 0.):
        return vertices, {'applied': False}
    left, right = faces[:, [1, 2, 0]], faces[:, [2, 0, 1]]
    cot = ((template[left]-points)*(template[right]-points)).sum(2)/(2.*twice_area[:, None])
    graph = coo_matrix((cot.ravel(), (left.ravel(), right.ravel())),
                       shape=(len(template), len(template))).tocsr()
    graph = graph + graph.T
    lap = (diags(graph.sum(1).A1)-graph)[ids]
    local = lap[:, ids]
    height = template[ids, 1]
    weight = area/np.maximum(.002, ramp(height, 309., 338.))**2
    rhs = np.zeros((len(ids), 3))
    used = []
    for slot in slots:
        camera, mask = cameras[slot], masks[slot]
        projected = camera.project(vertices)
        edge = boundary(projected, skin, mask.shape)
        photo = outline(mask)
        if len(edge) < 30 or len(photo) < 40:
            continue
        # Match a point on the actual silhouette, never an interior vertex
        # directly to the photo. Spread each constraint over adjacent skin.
        distance, near = cKDTree(edge).query(projected[ids])
        sample = edge[near]
        gap, match = cKDTree(photo).query(sample)
        influence = np.exp(-.5*(distance/(.85*camera.scale))**2)
        influence *= ramp(gap/camera.scale, 4., 1.5)
        # The crown is observed tangentially by several cameras at once.
        influence *= 1. - .60*ramp(height, 375., 400.)
        if not np.any(influence > .05):
            continue
        confidence = 210.*area*influence
        weight += confidence
        shift = (photo[match]-sample)/camera.scale
        rhs += confidence[:, None]*(shift @ camera.R[:2])
        used.append(slot)
    if 0 not in used or len(used) < 2:
        return vertices, {'applied': False}

    # Minimize bending of the fitted displacement, not the head itself.
    # A 23 mm smoothing length spans several rings of the sparse scalp mesh.
    penalty = local.T @ diags(23.**4/area)
    rhs -= penalty @ (lap @ (vertices-template))
    step = spsolve((penalty @ local + diags(weight)).tocsc(), rhs)
    if not np.isfinite(step).all():
        return vertices, {'applied': False}
    largest = float(np.linalg.norm(step, axis=1).max())
    step *= 4.5/max(4.5, largest)
    result = vertices.copy()
    result[ids] += step
    result, vault = _round_vault(result, template, groups, skin)
    shift = np.linalg.norm(result[ids]-vertices[ids], axis=1).max()
    if shift > 4.5:
        result[ids] = vertices[ids] + (result[ids]-vertices[ids])*(4.5/shift)
    return result, dict(applied=True, views=used, maxShiftMm=round(float(min(4.5, shift)), 4),
                        vault=vault)


def register_crop(vertices, groups, skin, camera, mask):
    """Align the image plane after fitting. Keep optical axis and distance fixed."""
    from scipy.optimize import least_squares
    from body_head_camera import PerspectiveCamera

    projected = camera.project(vertices)
    # Some photos end at the neck and others include the upper torso.
    # Do not treat the mesh cut at the collar as a facial boundary.
    chin = projected[groups['chin_region']]
    if not len(chin) or camera.scale < .5:
        return camera
    bottom = chin[:, 1].max()+camera.scale
    photo = outline(mask)
    predicted = boundary(projected, skin, mask.shape)
    target = photo[photo[:, 1] < bottom]
    source = predicted[predicted[:, 1] < bottom]
    if min(len(target), len(source)) < 100:
        return camera
    source_tree, target_tree = cKDTree(source), cKDTree(target)
    centre, scale = camera.offset, camera.scale

    def rotation(theta):
        c, s = np.cos(theta), np.sin(theta)
        return np.array([[c, -s], [s, c]])

    def distances(params):
        ratio, tx, ty, angle = params
        rot = rotation(angle)
        delta = np.array([tx, ty])*scale
        forward = (source-centre) @ rot.T*ratio + centre+delta
        inverse = (target-centre-delta) @ rot/ratio + centre
        return np.r_[target_tree.query(forward)[0], source_tree.query(inverse)[0]*ratio]/scale

    def objective(params):
        ratio, tx, ty, angle = params
        return np.r_[distances(params), 20.*np.array([(ratio-1.)*200., tx, ty, angle*100.])]

    start = np.array([1., 0., 0., 0.])
    before = distances(start)
    if np.mean(before) < .45 or np.median(before) > 5.:
        return camera
    fit = least_squares(objective, start, loss='soft_l1', f_scale=.75, max_nfev=24,
                        bounds=([.94, -3., -3., -.025], [1.06, 3., 3., .025]))
    after = distances(fit.x)
    if not np.isfinite(after).all() or np.mean(after) >= .96*np.mean(before):
        return camera
    ratio, tx, ty, angle = fit.x
    axes = camera.R.copy()
    axes[:2] = rotation(angle) @ axes[:2]
    return PerspectiveCamera(axes, camera.anchor, scale*ratio, camera.inv_dist,
                             centre+scale*np.array([tx, ty]))
