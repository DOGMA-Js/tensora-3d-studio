"""Use the photographed chin/neck boundary in addition to the outer silhouette."""
import cv2
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import diags, hstack, vstack
from scipy.sparse.linalg import lsmr
from photo_contours import boundary, outline
from t_face import ramp


def chin_trace(xyz, template, skin, camera, front):
    # The front mask continues into the neck, so use an occluding fold in
    # the actual rendered surface and find the corresponding skin shadow.
    from body_portrait import _camera_visibility
    pts = camera.project(xyz)
    x, y, z = template.T
    jaw = (abs(x) < 65.) & (y > 160.) & (y < 224.) & (z > 59.)
    tris = skin[jaw[skin].all(1)]
    a, b, c = pts[tris].transpose(1, 0, 2)
    facing = (b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1]) < (b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])
    k = np.intersect1d(tris[facing], tris[~facing])
    if len(k) < 8:
        return None
    visible = _camera_visibility(pts, xyz @ camera.R[2], skin, len(xyz))
    k = k[visible[k] > .8]
    if len(k) < 8:
        return None
    gray = cv2.cvtColor(front, cv2.COLOR_BGR2GRAY).astype('f')
    scale = camera.scale
    gray = cv2.GaussianBlur(gray, (0, 0), max(.8, scale*.30))
    offsets = np.arange(-8., 8.01, .25)
    xy = pts[k, None, :] + offsets[None, :, None]*np.array([0., scale])
    samples = cv2.remap(gray, xy.astype('f'), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    fall = samples[:, :-4]-samples[:, 4:]
    scores = np.maximum(fall, 0.)*np.exp(-.5*(offsets[2:-2]/4.5)**2)
    peak = scores.argmax(1)
    shift = offsets[peak+2]
    confidence = ramp(scores.max(1), 2., 9.)*ramp(abs(shift), 7.5, 5.)
    # Ignore isolated blemishes and flat or uncertain shadow transitions.
    support = np.exp(-.5*((pts[k, None, 0]-pts[None, k, 0])/(scale*6.))**2)
    support *= confidence[None, :]
    typical = support @ shift / np.maximum(support.sum(1), 1.e-6)
    confidence *= ramp(abs(shift-typical), 3., 1.)
    valid = confidence > .04
    if valid.sum() < 6:
        return None
    return k[valid], shift[valid], confidence[valid]


def match_jaw(vertices, template, groups, skin, cameras, masks, front, *, skull=None):
    """Fit the lower jaw jointly to the internal fold and visible outer arcs."""
    sides = [s for s in (2, 6) if s in cameras and s in masks]
    if not sides or 0 not in cameras or 0 not in masks:
        return vertices, {}
    x, y, z = template.T
    gate = (ramp(y, 153., 176.)*ramp(y, 224., 209.)*
            ramp(z, 35., 68.)*ramp(abs(x), 74., 58.))
    gate *= groups['skin_exterior'] & ~groups['lower_lip'] & ~groups['upper_lip']
    if skull is not None:
        gate *= skull
    eligible = groups['skin_exterior'] & (gate > .01)
    points = template[eligible]
    if len(points) < 12:
        return vertices, {}
    _, idx = np.unique(np.rint(points/8.), axis=0, return_index=True)
    centres = points[idx]
    basis = cKDTree(template).sparse_distance_matrix(cKDTree(centres), 25., output_type='coo_matrix')
    basis.data = np.exp(-.5*(basis.data/6.8)**2)*ramp(basis.data, 25., 19.)
    basis = basis.tocsr()
    basis = diags(gate/np.maximum(1., basis.sum(1).A1)) @ basis
    blocks, rhs = [], []
    trace = chin_trace(vertices, template, skin, cameras[0], front)
    if trace is not None:
        k, shift, confidence = trace
        jac = cameras[0].jacobian(vertices[k], normalized=True)[:, 1]
        weight = np.sqrt(confidence*10.)
        blocks.append(hstack([basis[k].multiply((weight*jac[:, i])[:, None]) for i in range(3)]))
        rhs.append(shift*weight)
    for slot in [0, *sides]:
        cam = cameras[slot]
        p = cam.project(vertices)
        ref = outline(masks[slot])
        edge = boundary(p, skin, masks[slot].shape)
        if min(len(edge), len(ref)) < 30:
            continue
        selected = np.flatnonzero(eligible)
        k = selected[cKDTree(edge).query(p[selected])[0] < max(1.5, .6*cam.scale)]
        if len(k) < 5:
            continue
        d, match = cKDTree(ref).query(p[k])
        gap = (ref[match]-p[k])/cam.scale
        trust = ramp(d/cam.scale, 7., 2.5)*gate[k]
        if slot:
            trust *= ramp(x[k]*(1 if slot == 2 else -1), -13., -5.)
        weight = np.sqrt(6.*trust)
        jac = cam.jacobian(vertices[k], normalized=True)
        for j in (0, 1):
            blocks.append(hstack([basis[k].multiply((weight*jac[:, j, i])[:, None]) for i in range(3)]))
            rhs.append(weight*gap[:, j])
    if not blocks:
        return vertices, {}
    solve = lsmr(vstack(blocks, format='csr'), np.concatenate(rhs), damp=.78,
                 atol=1.e-6, btol=1.e-6, maxiter=60)[0]
    delta = basis @ solve.reshape(3, -1).T
    if not np.isfinite(delta).all():
        return vertices, {}
    from alar_fit import _safe_step
    fraction = _safe_step(vertices, delta, skin)
    return vertices+fraction*delta, dict(frontSamples=len(trace[0]) if trace else 0,
                    fraction=fraction, peakMm=round(float(np.linalg.norm(delta, axis=1).max()*fraction), 4))
