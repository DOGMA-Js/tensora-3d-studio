"""Match excess lateral neck width only where both portrait views support it."""
import numpy as np

from body_posture import support
from neck_pose import _section
from skull_guard import check_band


def _ratio(widths):
    # Distances are in portrait millimetres from the crown. Avoid ears,
    # shoulder flare and the chin by using the narrow part of the neck.
    temple, neck = widths[:26], widths[26:]
    if not np.isfinite(widths).all() or np.any(widths <= 0.):
        return None
    breadth = np.median(temple)
    width = np.percentile(neck, 20)
    if (np.ptp(temple) > .15*breadth or not .42*breadth < width < .92*breadth
            or np.count_nonzero(neck <= 1.05*width) < 9):
        return None
    return float(width/breadth)


def _observe(mask, camera, points, edges):
    occupied = np.flatnonzero(mask.any(1))
    if not len(occupied) or camera.scale < 1. or abs(camera.R[2, 2]) < .95:
        return None
    offsets = np.r_[60:86, 193:238]*camera.scale
    rows = np.rint(occupied[0]+offsets).astype(int)
    if rows[-1] >= len(mask):
        return None
    scan = mask[rows]
    if not scan.any(1).all() or scan[:, [0, -1]].any():
        return None
    widths = scan.shape[1]-scan.argmax(1)-scan[:, ::-1].argmax(1)
    if np.any(scan.sum(1) < widths*.90):
        return None
    target = _ratio(widths)
    if target is None:
        return None

    def measure(xyz):
        uv = camera.project(xyz)
        borders, _ = _section(uv, edges, uv[:, 1].min()+offsets)
        return _ratio(borders[:, 1]-borders[:, 0])

    current = measure(points)
    if current is None:
        return None
    return target, current, measure


def _amount(ratios):
    excess = [1.-target/current for target, current in ratios]
    if len(excess) != 2 or min(excess) < .018 or max(excess) > .18 or np.ptp(excess) > .065:
        return 0.
    return min(.085, float(np.mean(excess)))


def fit_width(model, vertices, head, shape):
    info = dict(applied=False)
    skull = shape.get('bodySkull', {})
    if not head.automatic or not head.percent or not skull.get('applied'):
        return vertices, dict(info, reason='disabled')
    cams = getattr(head, 'photo_cameras', {})
    if not {0, 4}.issubset(cams) or 4 not in head._aux_fits:
        return vertices, dict(info, reason='missing-front-or-back')
    from face_detail import _front_mask
    template, groups, tri, _ = head.surface
    faces = tri[groups['skin_exterior'][tri].all(1)]
    edges = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    xyz = vertices[head.mapping].astype(float)*1000.
    points, inverse, center = _portrait_frame(xyz, groups, shape)
    observed = []
    info['views'] = {}
    for slot, mask in ((0, _front_mask(head.front)), (4, head._aux_fits[4][1][1])):
        view = _observe(mask, cams[slot], points, edges)
        if view is None:
            return vertices, dict(info, reason='uncertain-neck-outline')
        target, current, measure = view
        observed.append(view)
        info['views'][str(slot)] = dict(targetRatio=target, beforeRatio=current)
    amount = _amount([(t, b) for t, b, _ in observed])
    if not amount:
        return vertices, dict(info, reason='no-paired-excess')

    # Smoothly vanish at the collar and the rigid skull. A lateral-only
    # displacement keeps the posterior midline and throat depth intact.
    alpha = support(head.mapping)
    def smooth(u):
        x = np.clip(u, 0., 1.)
        return x*x*(3.-2.*x)
    gain = smooth(alpha/.48)*smooth((1.-alpha)/.22)
    gain *= groups['skin_exterior'] & ~groups['ears']
    dx = -(xyz[:, 0]-center[0])*gain*amount
    dx *= min(1., 5./max(1.e-8, np.max(abs(dx))))
    changed = np.zeros(len(vertices), bool)
    changed[head.mapping] = gain > 0.
    patch = changed[model.tri].any(1)
    for fraction in (1., .65, .35):
        trial = vertices.copy()
        trial[head.mapping, 0] += dx*fraction*.001
        actual = trial[head.mapping].astype(float)*1000.-xyz
        after = [measure(points+actual @ inverse) for _, _, measure in observed]
        if any(a is None or abs(a-t) >= abs(b-t)-.002
               for (t, b, _), a in zip(observed, after)):
            continue
        guard = check_band(vertices.astype(float)*1000., trial.astype(float)*1000., model.tri, patch)
        if guard is None:
            continue
        for view, value in zip(info['views'].values(), after):
            view['afterRatio'] = value
        return trial, dict(info, applied=True, maxShiftMm=float(abs(actual).max()),
                           moved=int(changed.sum()), surfaceGuard=guard)
    return vertices, dict(info, reason='neck-surface-or-fit-guard')


def _portrait_frame(xyz, groups, shape):
    skull = shape['bodySkull']
    # Invert the rigid placement only for projection. The input photos do
    # not see the registration or the later automatic and manual rotations.
    angle = np.deg2rad(shape['autoPitch']['pitchDeg']+shape['manualPosture']['pitchDeg'])
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.asarray(skull['rotation']) @ [[1., 0., 0.], [0., c, s], [0., -s, c]]
    inverse = rotation.T/skull['scale']
    center = xyz[groups['hockey_mask']].mean(0)
    points = (xyz-center) @ inverse + np.asarray(skull['portraitCenter'])*1000.
    return points, inverse, center


def attach_neck(head, vertices, shape):
    # Exports can share a Portrait instance. Always start from current geometry.
    head.attached_neck = None
    if (head.automatic and head.percent and shape.get('bodySkull', {}).get('applied')
            and 4 in getattr(head, 'photo_cameras', {})):
        xyz = vertices[head.mapping].astype(float)*1000.
        head.attached_neck = _portrait_frame(xyz, head.surface[1], shape)[0]


def _guard_rows(pixels, shift, faces):
    """Limit local vertical displacement before a rear projection can invert."""
    # With fixed horizontal samples, signed double area is linear in Y.
    a, b, c = faces.T
    x = pixels[:, 0].astype(float)
    def area(y):
        return (x[b]-x[a])*(y[c]-y[a])-(x[c]-x[a])*(y[b]-y[a])
    original = area(pixels[:, 1].astype(float))
    valid = abs(original) > 1.e-6
    def ratios(delta):
        return 1.+area(delta)[valid]/original[valid]
    scale = np.ones(len(shift))
    for _ in range(10):
        ratio = ratios(shift*scale)
        bad = ratio < .10
        if not bad.any():
            break
        # Attenuate only the affected vertices, then recheck adjacent faces.
        local = np.ones_like(scale)
        np.minimum.at(local, faces[valid][bad], (.88/(1.-ratio[bad]))[:, None])
        scale *= local
    minimum = ratios(shift*scale).min(initial=1.)
    if minimum < .10:
        scale *= .88/(1.-minimum)
    return shift*scale


def nape_samples(head, pixels, weight):
    """Sample rear texture at the physical height of the attached neck."""
    import cv2
    from body_views import ramp
    template, groups, _, _ = head.surface
    x, y, z = template.T
    cam = head.photo_cameras[4]
    target = cam.project(head.attached_neck)[:, 1]
    mask = head._aux_fits[4][1][1]
    coords = np.column_stack((pixels[:, 0], target)).astype('f')
    margin = cv2.remap(cv2.distanceTransform(mask, cv2.DIST_L2, 5), coords[:, None],
                       None, cv2.INTER_LINEAR).ravel()/cam.scale
    gain = (ramp(y, .130, .173)*ramp(y, .258, .246)*ramp(abs(x), .063, .038)
            * ramp(z, -.010, -.030)*groups['skin_exterior']*(~groups['ears'])
            * head.rear_visibility*ramp(np.minimum(head.rear_margin, margin), .5, 3.))
    # Do not drag out-of-frame or badly registered samples into the hairline.
    gain *= ramp(abs(target-pixels[:, 1])/cam.scale, 55., 34.)
    tri = head.surface[2]
    contributing = (weight[tri] > 0.).any(1) & (gain[tri] > 0.).any(1)
    shift = _guard_rows(pixels, gain*(target-pixels[:, 1]), tri[contributing])
    out = pixels.copy()
    out[:, 1] += shift
    delta = abs(out[:, 1]-pixels[:, 1])
    head.coverage['napeProjection'] = dict(vertices=int((delta > .1).sum()),
                                           maxShiftPx=float(delta.max()))
    return out
