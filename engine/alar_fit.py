"""Refine the outside of each nasal wing using its visible camera observations."""
import numpy as np
from t_face import ramp
from nostril_fit import nasal_region


def _safe_step(vertices, delta, skin):
    """Keep orientation, area and surface separation on all affected triangles."""
    from face_auto import normals, crossings
    moved = np.any(delta != 0., axis=1)
    if not moved.any():
        return 0.
    changed = moved[skin].any(1)
    lower = np.minimum(vertices[moved], vertices[moved]+delta[moved]).min(0)-1.
    upper = np.maximum(vertices[moved], vertices[moved]+delta[moved]).max(0)+1.
    relevant = (changed | (((vertices[skin].max(1) >= lower) &
                            (vertices[skin].min(1) <= upper)).all(1)))
    local, active = skin[relevant], changed[relevant]
    prior = crossings(vertices, local, active)
    reference = normals(vertices, skin[changed])
    square = np.maximum((reference*reference).sum(1), 1.e-12)
    for fraction in (1., .8, .6, .4, .2):
        trial = vertices+fraction*delta
        after = normals(trial, skin[changed])
        ratio = (after*reference).sum(1)/square
        if ratio.min() < .55 or ratio.max() > 1.65:
            continue
        if not (crossings(trial, local, active)-prior):
            return fraction
    return 0.


def refine_alae(vertices, template, groups, ids, skin, cameras, observations, sigma, *, gate=None):
    """One smooth field per wing. The septum, tip and cavity walls stay fixed."""
    from body_portrait import _camera_visibility
    views = [s for s in (0, 2, 6) if s in cameras and s in observations]
    nose = groups['nose_region']
    if 0 not in views or len(views) < 2 or not nose.any():
        return vertices, {}
    inner, _, signed = nasal_region(template, groups, skin)
    if not inner.any():
        return vertices, {}
    x, y, z = template.T
    origin = np.median(template[inner], axis=0)
    radius = .5*np.ptp(x[nose])
    if radius < 1.e-6 or np.ptp(y[inner]) < 1.e-6:
        return vertices, {}
    start = np.max(abs(x[inner]-origin[0]))
    # Identify each outer wall relative to the two openings and bridge.
    across = abs(x-origin[0])
    height = (y-origin[1])/radius
    near_tip = (z[nose].max()-z)/radius
    band = (nose & (across > start+.10*radius) & (height > -.25) &
            (height < .65) & (near_tip > .42) & (-signed > .22*radius))
    support = (groups['skin_exterior'] * ramp(across, start-.09*radius, start+.24*radius)
               * ramp(across, 1.17*radius, .98*radius) * ramp(height, -.54, -.14)
               * ramp(height, 1.10, .57) * ramp(near_tip, .3, .63)
               * ramp(near_tip, 1.80, 1.25) * ramp(-signed, .08*radius, .36*radius))
    support *= nose
    if gate is not None:
        support *= gate
    visible = {}
    for slot in views:
        cam = cameras[slot]
        projected = cam.project(vertices)
        vis = _camera_visibility(projected, vertices @ cam.R[2], skin, len(template))
        visible[slot] = vis[ids] > .99
    delta = np.zeros_like(vertices)
    report = {}
    for slot, sign in ((2, 1.), (6, -1.)):
        if slot not in views:
            continue
        points = np.flatnonzero(band[ids] & (sign*(x[ids]-origin[0]) > 0))
        if len(points) < 3 or visible[slot][points].sum() < 3:
            continue
        centres = template[ids[points]]
        # Radial basis over the anatomical patch. No fixed landmark indices.
        dist = np.linalg.norm(template[:, None, :] - centres, axis=2)/radius
        basis = np.exp(-.5*(dist/.315)**2)*ramp(dist, .82, .52)*support[:, None]
        basis[sign*(x-origin[0]) <= 0.] = 0.
        basis /= np.maximum(1., basis.sum(1, keepdims=True))
        rows, targets = [], []
        used = {}
        for view in (slot, 0):
            cam = cameras[view]
            p = points[visible[view][points]]
            if not len(p):
                continue
            index = ids[p]
            gap = (observations[view][p]-cam.project(vertices[index]))/cam.scale
            residual = np.linalg.norm(gap, axis=1)
            valid = np.isfinite(residual) & (residual < .21*radius)
            uncertainty = np.ones(len(p))
            if view in sigma:
                sd = sigma[view][p]/cam.scale
                valid &= np.isfinite(sd) & (sd < .125*radius)
                uncertainty = 1./np.sqrt(1.+(sd/1.6)**2)
            if valid.sum() < (3 if view else 1):
                continue
            index = index[valid]
            jac = cam.jacobian(vertices[index], normalized=True)
            weights = uncertainty[valid]/np.sqrt(1.+(residual[valid]/2.8)**2)
            mat = np.einsum('np,nij->nijp', basis[index], jac)
            rows.append((mat*weights[:, None, None, None]).reshape(-1, 3*len(points)))
            targets.append((gap[valid]*weights[:, None]).ravel())
            used[view] = int(len(index))
        if slot not in used:
            continue
        A, target = np.vstack(rows), np.concatenate(targets)
        coeff = np.linalg.solve(A.T@A + .085*np.eye(A.shape[1]), A.T@target)
        step = basis@coeff.reshape(3, -1).T
        if not np.isfinite(step).all():
            continue
        step *= min(1., .08*radius/max(1.e-8, np.linalg.norm(step, axis=1).max()))
        delta += step
        report[str(slot)] = dict(visible={str(k): n for k, n in used.items()})
    if not report:
        return vertices, {}
    factor = _safe_step(vertices, delta, skin)
    return vertices+factor*delta, dict(views=report, stepFraction=factor,
                maxShiftMm=round(float(np.linalg.norm(delta*factor, axis=1).max()), 5))
