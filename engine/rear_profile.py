"""Use the rear photograph to separate the neck tangent from the jaw angle."""
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from photo_contours import boundary, outline
from body_head_camera import PerspectiveCamera, _euler_front, ramp


def rear_camera(v, template, groups, skin, mask, fit, *, fixed_inv_dist=None):
    """Texture pose for view 04. Keep the original fit when it is reliable."""
    return _register(v, groups, skin, mask, fit, fixed_inv_dist, recover=True)


def _register(v, groups, skin, mask, fit, fixed_inv_dist=None, *, recover=False):
    """Fit rear pose to uniformly sampled contour arcs above the collar."""
    curve = outline(mask)
    if len(curve) < 100 or fit['scale'] < .75:
        return None
    tree = cKDTree(curve)
    scale = float(fit['scale'])
    top = v[groups['skin_exterior'], 1].max()
    anchor = v[groups['ears']].mean(0)
    offset = np.array([fit['centre'], fit['y'][0] + scale*(top - anchor[1] - 12.)])
    def camera(q):
        roll, pitch, ratio, u, w = q[:5]
        inv = q[5]/1800. if fixed_inv_dist is None else fixed_inv_dist
        return PerspectiveCamera(_euler_front(np.pi, pitch, roll), anchor,
                                 scale * ratio, inv, offset + scale*np.array([u, w]))

    q = np.array([0., 0., 1., 0., 0., 1.])
    lower = np.array([-.06, -.065, .92, -6., -7., .5])
    upper = np.array([.06, .065, 1.08, 6., 7., 1.8])
    if fixed_inv_dist is not None:
        q, lower, upper = q[:5], lower[:5], upper[:5]
    for _ in range(2):
        pts = camera(q).project(v)
        line = boundary(pts, skin, mask.shape)
        if len(line) < 60:
            return None
        # Sampling by arc length avoids dense ear triangles dominating the pose.
        samples = line[line[:, 1] < offset[1] + 110.*scale][::max(2, round(scale))]
        if len(samples) < 50:
            return None
        ids = cKDTree(pts).query(samples)[1]
        remainder = samples - pts[ids]
        def objective(a):
            projected = camera(a).project(v[ids]) + remainder
            gap = tree.query(projected)[0] / scale
            # A rear view alone does not identify focal length or pitch uniquely.
            base = np.r_[gap, a[0]*130., a[1]*120., (a[2]-1.)*75., a[3:5]]
            return base if fixed_inv_dist is not None else np.r_[base, (a[5]-1.)*5.]
        q = least_squares(objective, q, loss='soft_l1', f_scale=1.5, max_nfev=25,
                          bounds=(lower, upper)).x
    cam = camera(q)
    gap = np.median(tree.query(cam.project(v[ids]) + remainder)[0])/cam.scale
    if gap <= 3.5:
        return cam
    # The initial orthographic fit can predate a substantial change in head
    # width. Only retry a scale-limited solve, and never for nape sculpting.
    if not recover or not np.isclose(q[2], [lower[2], upper[2]]).any():
        return None
    line = boundary(cam.project(v), skin, mask.shape)
    cutoff = cam.offset[1] + 35.*cam.scale

    def head_span(points):
        head = points[points[:, 1] < cutoff]
        if len(head) < 100 or head.min() <= 2 or head[:, 0].max() >= mask.shape[1]-3:
            return None
        # Reject isolated extrema and exclude the shoulders from the span.
        left, right = np.percentile(head[:, 0], [10, 90])
        if right-left < 1.:
            return None
        return right-left, np.array([.5*(left+right), np.percentile(head[:, 1], 1)])

    source, target = head_span(line), head_span(curve)
    if source is None or target is None:
        return None
    ratio = target[0]/source[0]
    if (q[2]-1.)*(ratio-1.) <= 0. or not lower[2] <= ratio <= upper[2]:
        return None
    # Re-anchor at the observed crown so a scale change also moves the ears.
    size = cam.scale*ratio
    centre = target[1] + ratio*(cam.offset-source[1])
    seed = dict(scale=size, centre=centre[0], y=[centre[1]-size*(top-anchor[1]-12.)])
    retry = _register(v, groups, skin, mask, seed, fixed_inv_dist)
    if retry is None:
        return None
    # Check the newly rendered boundary both ways. Reusing the nearest-vertex
    # samples alone can accept a partial match or a missing side of the head.
    rendered = boundary(retry.project(v), skin, mask.shape)
    if head_span(rendered) is None:
        return None
    cutoff = retry.offset[1] + 80.*retry.scale
    for src, dst in ((rendered, tree), (curve, cKDTree(rendered))):
        distances = dst.query(src[src[:, 1] < cutoff])[0]/retry.scale
        if np.median(distances) > 3.5 or np.percentile(distances, 90) > 7.:
            return None
    return retry


def jaw_trace(gray, mask, start, stop, scale):
    """Find a contiguous transition inside the silhouette just below one ear.

    The input runs from the background toward the centre on each row. Flat
    lighting, stray hair and discontinuous shadows should give no shape vote.
    """
    h, w = mask.shape
    rows = np.arange(max(1, int(start)), min(h-1, int(stop)))
    if len(rows) < 10 or scale < .75:
        return None
    edge = mask[rows].argmax(1)
    smooth = cv2.GaussianBlur(gray, (0, 0), max(.7, .3*scale), sigmaY=max(1., .55*scale))
    step = max(1, round(.72*scale))
    offsets = np.arange(max(step+2, round(1.5*scale)), round(8.5*scale)+1)
    x = edge[:, None] + offsets
    valid = (edge > 2) & (x[:, -1] < w//2-step)
    x = x.clip(step, w-1-step)
    diff = smooth[rows[:, None], x+step] - smooth[rows[:, None], x-step]
    peak = diff.argmax(1)
    pos = offsets[peak].astype(float)
    amplitude = diff.max(1)
    valid &= (amplitude > 10.) & (peak > 0) & (peak < len(offsets)-1)
    valid &= abs(pos-median_filter(pos, size=max(3, round(scale*2)|1), mode='nearest')) < scale*1.2
    valid &= mask[rows, x[:, -1]] > 0
    hits = np.flatnonzero(valid)
    if not len(hits):
        return None
    chunks = np.split(hits, np.flatnonzero(np.diff(hits) > max(2, scale*2.))+1)
    hits = max(chunks, key=len)
    if len(hits) < max(9, 10*scale) or np.ptp(hits) < .35*len(rows):
        return None
    r = rows[hits[0]:hits[-1]+1]
    widths = gaussian_filter1d(np.interp(r, rows[hits], pos[hits]), max(1., scale*1.3))
    return r, widths


def _sections(points, template, edges, rows, sign, centre):
    """Intersect projected skin edges with scanlines, separately on either side."""
    a, b = edges.T
    flip = points[a, 1] > points[b, 1]
    a, b = np.where(flip, b, a), np.where(flip, a, b)
    lo = np.searchsorted(rows, points[a, 1])
    counts = np.searchsorted(rows, points[b, 1]) - lo
    index = np.arange(counts.sum()) - np.repeat(counts.cumsum()-counts-lo, counts)
    a, b = np.repeat(a, counts), np.repeat(b, counts)
    u = (rows[index] - points[a, 1]) / (points[b, 1] - points[a, 1])
    x = (centre - ((1-u)*points[a, 0]+u*points[b, 0])) * sign
    z = (1-u)*template[a, 2]+u*template[b, 2]
    def extent(use):
        width = np.zeros(len(rows))
        np.maximum.at(width, index[use], x[use])
        return width
    return extent(z >= 38.), extent(z < 35.)


def _behind_ear(gray, p, template, side, pinna, scale, sign):
    """Find a sustained contrast edge between the ear and lateral scalp."""
    px_y = p[pinna, 1]
    top, height = px_y.min(), np.ptp(px_y)
    rows = np.arange(top+.20*height, top+.90*height, max(1., scale))
    # Interpolate the side surface immediately posterior to the ear root.
    support = side & (template[:, 2] < 6.) & (template[:, 2] > -25.)
    q = p[support]
    if len(q) < 12 or not len(rows):
        return 0.
    x = -q[:, 0]*sign
    predicted = np.max(x[None, :] - ((q[None, :, 1]-rows[:, None])/scale)**2, axis=1)
    offsets = np.linspace(-3., 5., 33)
    xy = np.empty((len(rows), len(offsets), 2), np.float32)
    xy[:, :, 0] = -sign*(predicted[:, None]-offsets*scale)
    xy[:, :, 1] = rows[:, None]
    samples = cv2.remap(gray, xy, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    response = samples[:, :-6]-samples[:, 6:]
    score = response * np.exp(-.5*(offsets[3:-3]/3.)**2)
    pick = np.argmax(score, axis=1)
    shift = offsets[3:-3][pick]
    valid = (score.max(1) > 12.) & (abs(shift-median_filter(shift, 7)) < 1.7)
    if valid.sum() < .32*len(rows):
        return 0.
    return float(np.clip(np.median(shift[valid]), 0., 2.5))


def _safe_fraction(v, delta, skin):
    """Do not introduce folded or intersecting triangles at the ear attachment."""
    from face_auto import crossings, normals
    changed = np.any(abs(delta[skin]) > 1.e-7, axis=(1, 2))
    if not changed.any():
        return 0.
    local = skin[changed]
    before = normals(v, local)
    mag = np.maximum(np.sum(before*before, axis=1), 1.e-12)
    existing = crossings(v, skin, changed)
    for fraction in (1., .8, .6, .4, .2):
        target = v + fraction*delta
        after = normals(target, local)
        area = np.sum(before*after, axis=1)/mag
        if area.min() < .32 or area.max() > 2.1:
            continue
        if not (crossings(target, skin, changed) - existing):
            return fraction
    return 0.


def adapt(v, template, groups, skin, photo, fit):
    """Preserve anterior face width. Adjust only the observed lateral nape."""
    rgb, mask = photo
    cam = _register(v, groups, skin, mask, fit)
    if cam is None:
        return v, None, dict(applied=False, reason='unreliable-rear-registration')
    p = cam.project(v)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype('f')
    x, y, z = template.T
    eligible = groups['skin_exterior'] & ~groups['ears'] & (y > 155.) & (y < 295.)
    faces = skin[eligible[skin].all(1)]
    edges = np.unique(np.sort(faces[:, [[0,1],[1,2],[2,0]]].reshape(-1,2), axis=1), axis=0)
    scale = cam.scale
    # A continuous support keeps the ear/skin seam and anterior jaw untouched.
    ear_dist = cKDTree(template[groups['ears']]).query(template)[0]
    support = (eligible * ramp(abs(x), 28., 54.) * ramp(ear_dist, 1., 12.)
               * ramp(z, -35., 5.) * ramp(z, 51., 33.) * ramp(y, 183., 207.) * ramp(y, 276., 247.))
    delta = np.zeros_like(v)
    traces = {}
    scalp = {}
    blurred = cv2.GaussianBlur(gray, (0, 0), max(.6, scale*.4))
    for sign, slot in ((1, '2'), (-1, '6')):
        ear = groups['ears'] & (x*sign > 0)
        low = p[ear, 1].max()
        trace = jaw_trace(gray[:, ::sign], mask[:, ::sign], low - 5.*scale, low + 38.*scale, scale)
        if trace is None:
            continue
        rows, width = trace
        jaw, neck = _sections(p, template, edges, rows, sign, cam.offset[0])
        valid = (jaw > 32.*scale) & (neck > 32.*scale)
        if valid.sum() < max(10, 10*scale):
            continue
        rows, width, jaw, neck = [a[valid] for a in (rows, width, jaw, neck)]
        boundary_x = mask[rows, ::sign].argmax(1)
        outside = (cam.offset[0] if sign == 1 else mask.shape[1] - 1 - cam.offset[0]) - boundary_x
        # Respect the observed neck width as well as the relative strip width.
        # Taper near the chin where a narrow neck itself becomes the silhouette.
        target = jaw + np.clip(outside - jaw, -scale, 1.7*scale)*.45
        excess = (width - (target-neck))/scale
        if np.median(excess) < .35:
            continue
        correction = gaussian_filter1d(np.clip(excess, 0., 6.5), 2.8*scale)
        row = p[:, 1]
        band = ramp(row, rows[0]-17*scale, rows[0]+2*scale) * ramp(row, rows[-1]+3*scale, rows[-1]-5*scale)
        inset = .76 * band * np.interp(row, rows, correction)
        # Account for the turn from the neck tangent into the underside of the jaw.
        inset *= 1. + .62*np.exp(-.5*((z-31.)/6.5)**2)
        delta[:, 0] -= sign * (sign*x > 0.) * support * np.minimum(inset, 7.)
        behind = _behind_ear(blurred, p, template, eligible & (sign*x > 45.), ear, scale, sign)
        if behind > 0.:
            posterior = (ramp(abs(x), 38., 62.) * ramp(z, -46., -11.) * ramp(z, 18., 4.)
                         * ramp(ear_dist, .5, 7.) * ramp(y, 226., 254.) * ramp(y, 314., 280.))
            delta[:, 0] -= sign * (sign*x > 0.) * groups['skin_exterior'] * posterior * behind
        scalp[slot] = behind
        traces[slot] = (rows, width, jaw, neck, sign)
    fraction = _safe_fraction(v, delta, skin)
    result = v + fraction * delta
    report = dict(applied=bool(fraction), fraction=fraction, sides={},
                  maxMm=round(float(abs(delta[:, 0]).max()*fraction), 4))
    for slot, (rows, width, jaw, neck, sign) in traces.items():
        j, n = _sections(cam.project(result), template, edges, rows, sign, cam.offset[0])
        report['sides'][slot] = dict(rows=len(rows), postAuricularInsetMm=scalp[slot]*fraction, photoPx=float(np.median(width)),
              beforePx=float(np.median(np.maximum(0., jaw-neck))),
              afterPx=float(np.median(np.maximum(0., j-n))))
    if not fraction:
        report['reason'] = 'geometry-guard' if traces else 'no-reliable-neck-edge'
    return result, cam, report
