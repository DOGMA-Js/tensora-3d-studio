"""Local depth correction from two registered sagittal face silhouettes."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks


def _ramp(v, a, b):
    t = np.clip((v - a) / (b - a), 0., 1.)
    return t * t * (3. - 2. * t)


def _outline(xyz, tri, rows):
    # Exact intersections with horizontal planes, using exterior skin only.
    edges = tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    a, b = xyz[edges].transpose(1, 0, 2)
    lo = np.searchsorted(rows, np.minimum(a[:, 1], b[:, 1]))
    count = np.searchsorted(rows, np.maximum(a[:, 1], b[:, 1])) - lo
    i = np.repeat(np.arange(len(a)), count)
    r = np.arange(len(i)) - np.repeat(count.cumsum() - count - lo, count)
    t = (rows[r] - a[i, 1]) / (b[i, 1] - a[i, 1])
    result = np.full(len(rows), -np.inf)
    np.maximum.at(result, r, a[i, 2] + t * (b[i, 2] - a[i, 2]))
    return result


def _profile(photo, fit, rows, anchors, depths):
    mask = photo[1]
    scale = float(fit["scale"])
    side = np.sign(fit["axis"][2])
    pixel = mask.argmax(1) if side < 0 else mask.shape[1] - 1 - mask[:, ::-1].argmax(1)
    d = (np.arange(len(pixel)) - fit["y"][0]) / scale + 12.
    z = side * ((pixel - fit["centre"]) / scale - fit["tilt"] * (d - 105.))
    z = gaussian_filter1d(z, max(.65, scale * .65))
    nose, seam, chin = anchors
    window = (d > nose - 15) & (d < chin + 13)
    if window.sum() < 40 or not mask[window].any(1).all():
        return None
    d, z = d[window], z[window]
    # Find both lip lobes surrounding the oral fissure. A missing lobe or
    # obscured profile is not evidence for a more prominent lip.
    peaks = find_peaks(z, prominence=.30)[0]
    nose_peaks = peaks[np.abs(d[peaks] - nose) < 12.]
    if not len(nose_peaks):
        return None
    n = nose_peaks[z[nose_peaks].argmax()]
    candidates = []
    for u, l in zip(peaks, peaks[1:]):
        if not 13 < d[u] - d[n] < 34 or not 7 < d[l] - d[u] < 21:
            continue
        m = u + z[u:l].argmin()
        if min(z[u], z[l]) - z[m] < .4 or abs(d[m] - seam) > 10:
            continue
        candidates.append((abs(d[m] - seam), u, m, l))
    if not candidates:
        return None
    _, u, m, l = min(candidates)
    expected = chin + (d[m] - seam)
    chin_window = np.flatnonzero((abs(d - expected) <= 8.) & (d > d[l] + 11.))
    if not len(chin_window):
        return None
    c = chin_window[np.argmax(z[chin_window])]
    if not 40 < d[c] - d[n] < 78:
        return None
    # Match nose, lip seam and chin vertically. Subtract the profile's own
    # nose-to-chin chord, which cancels horizontal translation and linear pitch.
    observed = np.interp(rows, anchors, d[[n, m, c]])
    chord = np.interp(observed, d[[n, c]], z[[n, c]])
    ratio = (chin - nose) / (d[c] - d[n])
    if not .77 < ratio < 1.27:
        return None
    target = np.interp(rows, [nose, chin], depths) + (np.interp(observed, d, z) - chord) * ratio
    return target, dict(noseMm=float(d[n]), seamMm=float(d[m]), chinMm=float(d[c]),
                        scale=float(ratio), upperReliefMm=float(z[u] - z[m]),
                        lowerReliefMm=float(z[l] - z[m]))


def _guard(points, change, allowed, tri):
    # A z-only edit is linear in the oriented normal. Project corrections onto
    # each affected face's feasible range without touching protected anatomy.
    idx = tri[allowed[tri].any(1)]
    a, b, c = points[idx].transpose(1, 0, 2)
    n = np.cross(b-a, c-a)
    norm = np.maximum(np.linalg.norm(n, axis=1), 1.e-12)
    edges = np.stack((c-b, a-c, b-a), axis=1)
    derivative = np.stack((edges[:,:,1], -edges[:,:,0], np.zeros_like(edges[:,:,0])),axis=2)
    derivative /= norm[:,None,None]
    base = n / norm[:,None]
    for _ in range(60):
        after = base + (derivative * change[idx,None]).sum(1)
        projected = (after*base).sum(1)
        area = np.linalg.norm(after,axis=1)
        low = projected < .26
        high = area > 2.85
        bad = low | high
        if not bad.any():
            return change
        direction = np.where(low[:,None],base,after/np.maximum(area[:,None],1.e-10))
        grad = (derivative[bad] * direction[bad,None]).sum(2) * allowed[idx[bad]]
        residual = np.where(low,.30-projected,2.77-area)[bad]
        step = grad * (residual / np.maximum((grad**2).sum(1),1.e-12))[:,None]
        active = idx[bad]
        count = np.bincount(active.ravel(),minlength=len(change))
        np.add.at(change,active,step / count[active])
    return np.zeros_like(change)


def refine(vertices, template, groups, tri, profiles):
    """Return an additive metre displacement. Leave unsupported features intact."""
    delta = np.zeros_like(vertices, dtype=float)
    report = dict(applied=False, views={}, maxMm=0.)
    xyz = np.asarray(vertices, dtype=float) * 1000.
    tx, ty, tz = np.asarray(template, dtype=float).T * 1000.
    skin = groups["skin_exterior"]
    xyz[:, 1] = xyz[skin, 1].max() - xyz[:, 1]
    near = abs(tx) < 6.
    seam = .5 * (xyz[near & groups["upper_lip"], 1].max()
                 + xyz[near & groups["lower_lip"], 1].min())
    rows = np.arange(seam - 45., seam + 45., .25)
    faces = tri[skin[tri].all(1) & (tz[tri] > 65).all(1)]
    base = _outline(xyz, faces, rows)
    if not np.isfinite(base).all():
        return delta, report
    nose = np.argmax(np.where(rows < seam - 15, base, -np.inf))
    chin = np.argmax(np.where((rows > seam + 17) & (rows < seam + 36), base, -np.inf))
    anchors = np.array([rows[nose], seam, rows[chin]])
    aligned = []
    for slot in (2, 6):
        if slot not in profiles:
            return delta, report
        side = _profile(*profiles[slot], rows, anchors, base[[nose, chin]])
        if side is None:
            return delta, report
        aligned.append(side[0])
        report["views"][str(slot)] = side[1]
    band = (rows >= seam - 12) & (rows <= seam + 12)
    mismatch = float(np.sqrt(np.mean((aligned[0][band] - aligned[1][band]) ** 2)))
    report["viewDifferenceMm"] = mismatch
    if mismatch > 4.:
        return delta, report
    target = np.mean(aligned, axis=0)
    error = gaussian_filter1d(target - base, 5.)
    curve = np.clip(error, -2.5, 7.) * _ramp(abs(aligned[0] - aligned[1]), 5., 1.)
    weight = (_ramp(abs(tx), 29., 7.) * _ramp(ty, 202., 218.) * _ramp(ty, 252., 242.)
              * _ramp(tz, 126., 132.) * skin * ~groups["nose_region"])
    change = weight * np.interp(xyz[:, 1], rows, curve)
    delta[:, 2] = _guard(xyz, change, weight > 0, tri) / 1000.
    after = _outline(xyz + delta * 1000., faces, rows)
    report.update(applied=bool(np.any(delta)), maxMm=float(np.max(np.abs(delta)) * 1000),
                  beforeRmsMm=float(np.sqrt(np.mean((base[band] - target[band]) ** 2))),
                  afterRmsMm=float(np.sqrt(np.mean((after[band] - target[band]) ** 2))))
    return delta, report

def _side_curve(photo, fit):
    """Express profile pixels in millimetres in the captured head camera."""
    mask = photo[1]
    scale = float(fit["scale"])
    side = np.sign(fit["axis"][2])
    if scale < 1. or float(fit.get("score", 0.)) > 9.8:
        return None
    x = mask.argmax(1) if side < 0 else mask.shape[1]-1-mask[:, ::-1].argmax(1)
    d = (np.arange(len(x))-fit["y"][0])/scale + 12.
    use = (d > 25.) & (d < 223.)
    if (use.sum() < 140 or not mask[use].any(1).all() or
            x[use].min() <= 0 or x[use].max() >= mask.shape[1]-1):
        return None
    z = side * ((x - fit["centre"])/scale - fit["tilt"]*(d - 105.))
    d, z = d[use], gaussian_filter1d(z[use], max(.75, scale * .8))
    peak = np.argmax(np.where((d > 120) & (d < 160), z, -np.inf))
    if (not 124 < d[peak] < 158 or z[peak] - np.interp(d[peak]-23., d, z) < 3.
            or z[peak] - np.interp(d[peak]+16., d, z) < 3.):
        return None
    return d, z, d[peak]


def _register(rows, base, side, size, nose):
    """Robust 2D similarity with weak local registration around each region."""
    from scipy.optimize import least_squares
    d, z, tip = side
    model_z = base - np.median(base[(rows > 75) & (rows < 145)])
    photo_z = z - np.median(z[(d > 75) & (d < 145)])
    def transform(p):
        # Coordinates are centred so an arbitrary T-pose translation cancels.
        dy, dz, theta, scale = p
        c, s = np.cos(theta), np.sin(theta)
        y = rows - 130.
        return (130. + dy + scale*(c*y + s*model_z),
                dz + scale*(c*model_z - s*y))
    def data(p):
        py, pz = transform(p)
        return np.interp(py, d, photo_z) - pz
    selected = ((rows >= 47) & (rows <= 148) & ((rows < 98) | (rows > 114))
                | (rows >= 192) & (rows <= 205))
    lower = np.array([-12., -15., -.23, .84])
    upper = np.array([12., 15., .23, 1.16])
    start = np.array([np.clip(tip - nose, -9., 9.), 0., 0., 1.])
    def objective(p):
        py, _ = transform(p)
        return np.r_[data(p)[selected], (np.interp(nose, rows, py)-tip)*3.,
                     (p-start)*[.45, .23, 29., 72.]]
    fit = least_squares(objective, start, bounds=(lower, upper),
                        loss="soft_l1", f_scale=1.6, max_nfev=32)
    residual = data(fit.x)
    rms = float(np.sqrt(np.mean(residual[selected]**2)))
    if rms > 5.5:
        return None
    def local(center, width):
        # Fit the adjacent portions, so the region being measured cannot
        # explain away its own depth discrepancy as camera translation.
        near = selected & (abs(rows-center) < width+41.) & (abs(rows-center) > width)
        def objective(p):
            return np.r_[data(p)[near], (p-fit.x)*[6., 9., 240., 270.]]
        p = least_squares(objective, fit.x, bounds=(lower, upper), loss="soft_l1",
                          f_scale=1.5, max_nfev=14).x
        return data(p) * size / p[3]
    return local, dict(residualRmsMm=rms, pitchDeg=float(np.degrees(fit.x[2])),
                       scale=float(fit.x[3]), verticalShiftMm=float(fit.x[0]))


def refine_contours(vertices, template, groups, tri, profiles):
    """Refine only measured front-to-back offsets on a registered T-pose head."""
    delta, lips = refine(vertices, template, groups, tri, profiles)
    report = dict(applied=lips["applied"], maxMm=lips["maxMm"], lips=lips,
                  regions={}, views={}, eyesMoved=False)
    xyz = np.asarray(vertices, dtype=float)*1000.
    tx, ty, tz = np.asarray(template, dtype=float).T*1000.
    skin = groups["skin_exterior"]
    xyz[:, 1] = xyz[skin, 1].max() - xyz[:, 1]
    center = abs(tx) < 6
    seam = .5*(xyz[center & groups["upper_lip"], 1].max()
               + xyz[center & groups["lower_lip"], 1].min())
    size = seam/173.
    if not .76 < size < 1.25:
        return delta, report
    # If the T-pose cranium is taller/shorter than the captured portrait,
    # register the local mouth in normalized vertical coordinates as well.
    if not lips["applied"] and abs(size - 1.) > .035:
        normalized, metrics = refine(np.asarray(vertices)/size, template, groups, tri, profiles)
        if metrics["applied"]:
            delta = normalized*size
            for key in ("maxMm", "beforeRmsMm", "afterRmsMm", "viewDifferenceMm"):
                metrics[key] *= size
            report.update(applied=True, lips=metrics, maxMm=metrics["maxMm"])
    rows = np.arange(38., 212., .5)
    faces = tri[skin[tri].all(1) & (tz[tri] > 25.).all(1)]
    base = _outline(xyz, faces, rows*size)/size
    if not np.isfinite(base).all():
        return delta, report
    tip = rows[np.argmax(np.where((rows > 118.) & (rows < 159.), base, -np.inf))]
    registered = []
    for slot in (2, 6):
        if slot not in profiles:
            return delta, report
        curve = _side_curve(*profiles[slot])
        solution = None if curve is None else _register(rows, base, curve, size, tip)
        if solution is None:
            return delta, report
        registered.append(solution[0])
        report["views"][str(slot)] = solution[1]

    # Each field has a separate anatomical footprint, evidence check and cap.
    # Eyelashes may form an entirely different outline from the nasal root.
    # Exclude the eyes, lateral eyelids and the interior of the mouth.
    ax = abs(tx)
    areas = (
        ("forehead", 71., 22., 3.1, 4., _ramp(ax, 57., 20.)*_ramp(ty, 373., 350.)*_ramp(ty, 310., 329.)),
        ("glabella", 101., 10., 1.6, 4., _ramp(ax, 22., 6.)*_ramp(ty, 330., 313.)*_ramp(ty, 294., 306.)),
        ("bridge", tip-20., 11., 2.5, 2.7, _ramp(ax, 17., 6.)*_ramp(ty, 310., 297.)*_ramp(ty, 268., 281.)),
        ("tip", tip, 8., 3., 2.5, _ramp(ax, 22., 7.)*_ramp(ty, 281., 269.)*_ramp(ty, 251., 261.)),
        ("chin", 198., 9., 3., 3.5, _ramp(ax, 39., 13.)*_ramp(ty, 177., 190.)*_ramp(ty, 215., 202.)),
    )
    surface = (skin & ~groups["eyes"] & ~groups["eye_sockets"]) * _ramp(tz, 74., 107.)
    correction = np.zeros(len(xyz))
    influence = np.zeros(len(xyz))
    bands = {}
    for name, mid, width, cap, blur, field in areas:
        section = abs(rows-mid) <= width
        estimates = np.stack([f(mid, width) for f in registered])
        diff = float(np.sqrt(np.mean((estimates[0, section] - estimates[1, section])**2)))
        expected = gaussian_filter1d(estimates.mean(0), blur/.5)
        evidence = float(np.sqrt(np.mean(expected[section]**2)))
        entry = dict(viewDifferenceMm=diff, beforeRmsMm=evidence, applied=False, limitMm=cap)
        report["regions"][name] = entry
        if diff >= 3.4 or evidence > 6. or evidence < .13:
            continue
        confidence = _ramp(diff, 3.4, 1.) * _ramp(abs(estimates[0]-estimates[1]), 4., 1.)
        # Reject narrow isolated spikes at the brow, including visible lashes.
        if name == "glabella":
            confidence *= .65 * _ramp(abs(estimates.mean(0)-expected), 2.4, .7)
        smooth = gaussian_filter1d(np.clip(expected, -cap, cap)*confidence, 3.)
        w = field*surface
        value = np.interp(xyz[:, 1]/size, rows, smooth)
        correction += value*w
        influence += w
        bands[name] = (section, expected, w)
    correction /= np.maximum(1., influence)
    change = delta[:, 2]*1000. + correction
    moved = _guard(xyz, change, (influence > 0.) | (delta[:, 2] != 0.), tri)
    if not np.any(moved) or np.max(abs(moved)) > 8.:
        return delta, report
    delta[:, 2] = moved / 1000.
    actual = _outline(xyz + delta*1000., faces, rows*size) - base*size
    for name, (sel, expected, w) in bands.items():
        report["regions"][name].update(
            applied=bool(np.any(abs(moved[w > .25]) > .01)),
            afterRmsMm=float(np.sqrt(np.mean((actual[sel]-expected[sel])**2))),
            maxMm=float(np.max(abs(moved[w > .25]), initial=0.)))
    report.update(applied=True, maxMm=float(np.max(abs(moved))))
    return delta, report
