"""Shape Atlas V5 on the fitted native GNM Body 4.0 T-pose (metres, Y up, +Z front).

Asset: sparse native torso sample and kit deltas in 10 µm units. All edits are
evaluated against one immutable fit, never against the last slider result.
"""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares
from scipy.sparse import coo_matrix

SHAPES = ('Bell', 'Upper', 'Shallow', 'Conical', 'Wide', 'Outward', 'Slender',
          'Low', 'Asym', 'Round', 'Teardrop')
PROFILES = ('Original', 'AtlasFit', 'Custom') + SHAPES
_LIMITS = dict(size=(.55, 2., 1.), strength=(0., 1., 1.), spacing=(-1., 1., 0.),
               upper=(-1., 1., 0.), lift=(-1., 1., 0.))
_CAP = ('width', 'projection', 'lower', 'asymmetry')
_WALL = ('clavicle', 'flank', 'rib')
_LIMITS.update(dict.fromkeys(_CAP+_WALL, (-1., 1., 0.)), spread=(0., 1., .6))
_TOPOLOGY = 'c858a19e18ab59247776a77d04437666640def8471dd0b4388d9349c796b9aad'


def normalize(settings):
    if not isinstance(settings, dict) or settings.keys() - set(_LIMITS) - {'profile'}:
        raise ValueError('Invalid Shape Atlas settings')
    options = {'profile': settings.get('profile', 'AtlasFit')}
    if options['profile'] not in PROFILES:
        raise ValueError('Unknown Shape Atlas profile')
    for key, (lo, hi, default) in _LIMITS.items():
        value = settings.get(key, default)
        if type(value) not in (int, float) or not lo <= value <= hi:
            raise ValueError('Invalid Shape Atlas ' + key)
        options[key] = float(value)
    return options


@lru_cache(maxsize=1)
def _asset():
    with np.load(Path(__file__).with_name('atlas_v5.npz'), allow_pickle=False) as data:
        return {k: v.astype(float)*1e-5 if v.dtype.kind == 'i' else v
                for k, v in data.items()}


def _validate(vertices, triangles):
    v, f = np.asarray(vertices), np.asarray(triangles)
    if (v.shape != (37105, 3) or v.dtype.kind != 'f' or not np.isfinite(v).all()
            or not 1.1 <= np.ptp(v[:, 1]) <= 2.5 or f.shape != (74000, 3)
            or f.dtype.kind not in 'iu' or f.min() < 0 or f.max() >= len(v)
            or sha256(f.astype('<i4', copy=False).tobytes()).hexdigest() != _TOPOLOGY):
        raise ValueError('Shape Atlas V5 requires the native GNM Body 4.0 mesh')
    return v, f


def _ramp(x):
    u = np.clip(x, 0., 1.)
    return u*u*(3.-2.*u)


def _edges(faces):
    pairs = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    return np.unique(np.sort(pairs, axis=1), axis=0).T


def _mask_and_frame(p, data):
    # Estimate rib width and two shoulder/abdominal anchors outside the cap.
    u = data['reference'] + [0., 1.27, .08]
    x, y, z = u.T
    side = (abs(x) > .12) & (y > 1.245) & (y < 1.337)
    rim = (abs(x) < .125) & (z > .06)
    hi, lo = rim & (y > 1.39), rim & (y < 1.185)
    sx = np.median(p[side, 0]/x[side])
    sy = (p[hi, 1].mean()-p[lo, 1].mean())/(y[hi].mean()-y[lo].mean())
    if not (.55 < sx < 1.75 and .55 < sy < 1.75):
        raise ValueError('Cannot register anterior chest landmarks')
    scale = np.array([sx, sy, np.sqrt(sx*sy)])
    origin = np.median((p-u*scale)[hi | lo], axis=0)
    wall = u*scale + origin
    mask = (_ramp((.179-abs(x))/.042)*_ramp((y-1.158)/.048)
            *_ramp((1.408-y)/.066)*_ramp((z-.028)/.052)
            *_ramp((z+.7*(1.36-y)-.043)/.028)*data['allowed'])
    return (p-origin)/scale, wall, mask, scale


def _regions(v, data):
    # Use the same subject-specific fold protection as the local topology lab.
    if __package__:
        from .upper_contours import regions, PARTS, BODY
    else:
        from upper_contours import regions, PARTS, BODY
    from scipy.spatial import cKDTree

    with np.load(BODY, allow_pickle=False) as body:
        groups = dict(zip(body['vertex_group_names'], body['vertex_groups'] > .5))
        joints = body['joint_names'].tolist()
        skin = body['skinning_weights']
        shoulder = skin[[joints.index(side+'_shoulder') for side in ('left', 'right')]].sum(0)
        template = body['template_vertex_positions'].astype(float)
        dominant = body['joint_names'][skin.argmax(0)]
    coords = (v-[0., v[:, 1].max(), 0.])*[1., -1., 1.]*1000/np.ptp(v[:, 1])
    fold = regions(coords, groups)[0][PARTS.index('axilla')]
    locked = ((shoulder > .33) | (template[:, 2] < .105)) & (fold >= .5)

    # Locate neighbours in template space to avoid dragging a mask along with
    # the current projection. Reuse the kit's projection-band vertex IDs.
    core = data['ids'].astype(np.int32)
    local, _, _, scale = _mask_and_frame(template[core], data)
    origin = np.median(template[core]-local*scale, axis=0)
    frame = (template-origin)/scale
    x, y, z = frame.T
    a = abs(x)
    trunk = np.isin(dominant, ['spine_1', 'spine_2', 'spine_3'])
    collar = np.isin(dominant, ['left_shoulder', 'right_shoulder']) & (a < .122) & (z > .043)
    eligible = groups['skin_exterior'] & (trunk | collar) & ~locked
    extent = (_ramp((.179-a)/.039)*_ramp((y-1.096)/.049)*_ramp((1.450-y)/.046)
              *_ramp(z/.033)*_ramp((z+.73*(1.383-y)-.009)/.045)*eligible)
    extent[extent < 1e-5] = 0.
    extra = np.setdiff1d(data['torso'][extent[data['torso']] > 0], core)
    ids = np.r_[core, extra]
    # The field filters apply the taper at both input and output.
    distance = cKDTree(coords[locked]).query(coords[ids])[0]
    clearance = np.sqrt(_ramp(distance/34.))
    margin = cKDTree(coords[~eligible]).query(coords[ids])[0]
    broad = np.sqrt(extent[ids]*_ramp(margin/19.))*clearance
    broad[broad < 1e-5] = 0.
    return ids, clearance[:len(core)], broad, frame[ids]


def _sculpt(frame, scale, filt, extended):
    """Four cap controls and three overlapping chest-wall transition fields."""
    x, y, z = frame.T
    a = abs(x)
    side = np.tanh(x/.023)
    dx, dy, dz = np.eye(3)
    outward = side[:, None]*dx
    depth = _ramp((z-.043)/.074)

    def oval(cx, cy, rx, ry):
        return np.exp(-((a-cx)/rx)**2-((y-cy)/ry)**2)

    cap = (depth*oval(.073, 1.252, .082, .076))[:, None]
    rim = cap*np.tanh((a-.073)/.040)[:, None]*outward
    tip = (depth*oval(.074, 1.249, .040, .040))[:, None]
    low = (depth*oval(.078, 1.210, .065, .035))[:, None]
    shapes = [.014*rim, .018*tip*dz-.006*rim,
              low*(.013*dz-.007*dy), side[:, None]*cap*(.014*dz+.005*outward)]
    # Spread blends two independently smoothed supports. The small one
    # leaves every original boundary vertex fixed. The wide one follows
    # the same native skin into the collar, side wall, and anterior ribs.
    clavicle = (oval(.077, 1.375, .065, .061)*_ramp((z-.019)/.052))[:, None]
    flank = (oval(.142, 1.225, .041, .093)*_ramp((a-.071)/.051))[:, None]
    rib = (oval(.074, 1.157, .086, .051)*_ramp((z-.021)/.058))[:, None]
    wall = [clavicle*(.012*dz+.002*dy), flank*(.012*outward+.003*dz),
            rib*(.012*dz+.003*outward)]

    def fields(smooth, controls):
        return np.stack([smooth(offset*scale) for offset in controls])

    return fields(filt, shapes), np.stack([fields(filt, wall), fields(extended, wall)])


def _smooth_field(points, faces, mask):
    i, j = _edges(faces)
    i, j = np.r_[i, j], np.r_[j, i]
    w = 1./np.maximum(.001, np.linalg.norm(points[i]-points[j], axis=1))
    w /= np.bincount(i, weights=w, minlength=len(points))[i]
    mat = coo_matrix((w, (i, j)), shape=(len(points),)*2).tocsr()

    def filter_delta(d):
        d = d*mask[:, None]
        for k in (.56, .54, .46):
            d = (1-k)*d + k*(mat@d)
        return d*mask[:, None]
    return filter_delta


def _modes(local):
    """Smooth low-dimensional fit controls in the registered atlas frame."""
    x, y, z = local.T
    a = abs(x)
    bell = lambda t: np.exp(-t*t)
    mx = _ramp((a-.059)/.075)
    ax = _ramp((z-.052)/.075)
    flank = _ramp((z-.018)/.073)*_ramp((.188-a)/.026)*_ramp((a-.096)/.045)
    cap = bell((a-.071)/.058)*_ramp((z-.112)/.052)
    fold = bell((y-1.198)/.035)*bell((a-.078)/.070)*_ramp((z-.086)/.06)
    inner = bell(a/.037)*_ramp((z-.115)/.025)*bell((y-1.26)/.071)
    fan = bell((a-.115)/.046)*bell((y-1.25)/.081)*_ramp((z-.118)/.067)
    dx, dy, dz = np.eye(3)
    fields = [
        -.017*(mx*ax*bell((y-1.25)/.078))[:, None]*dz,
        .014*(np.sign(x)*flank*bell((y-1.253)/.052))[:, None]*dx,
        .009*(np.sign(x)*flank*bell((y-1.223)/.028))[:, None]*dx,
        .009*(cap*bell((y-1.25)/.052))[:, None]*dz,
        .009*(cap*bell((y-1.31)/.044))[:, None]*dz,
        .009*(cap*bell((y-1.208)/.034))[:, None]*dz,
        fold[:, None]*(.003*dz-.009*dy),
        -.011*(np.tanh(x/.021)*inner)[:, None]*dx
        + .010*(inner*(1-1.75*bell(a/.012)))[:, None]*dz,
        -.011*(np.sign(x)*fan)[:, None]*dx,
    ]
    core = bell((a-.075)/.058)*_ramp((z-.09)/.047)
    lower = bell((y-1.20)/.031)*core
    groove = bell((y-1.179)/.023)*bell((a-.075)/.059)*_ramp((z-.084)/.04)
    custom = (.01*bell((y-1.296)/.050)*core+.009*lower-.014*groove)[:, None]*dz
    return fields, custom - .006*lower[:, None]*dy + .36*fields[7]


def _views(v, f, photos, data):
    if __package__:
        from .body_silhouettes import _span, _rotation
    else:
        from body_silhouettes import _span, _rotation
    if not photos or photos.get(0) is None:
        return None
    span = _span(photos[0])
    rows = np.arange(220, 359, 2)
    angles, obs, steps, starts, slots = [], [], [], [], []
    for slot in (0, 1, 2, 6, 7):
        photo = photos.get(slot)
        if photo is None:
            continue
        direction = _rotation(slot, photo, span)
        if direction is None or photo.step <= 0:
            continue
        bounds = photo.rows[photo.iy(rows)]
        if not np.isfinite(bounds).all() or (bounds[:, 0] < 0).any():
            continue
        for sign in ((-1, 1) if slot == 0 else (-1 if slot < 4 else 1,)):
            angles.append(np.asarray(direction)*sign)
            steps.append(photo.step)
            starts.append(250 if not slot else 230 if slot % 2 else 220)
            slots.append(slot)
            u = sign*(bounds[:, int(sign > 0)]-photo.cx)/photo.step
            obs.append(gaussian_filter1d(u, .65))
    if 0 not in slots or not any(k in slots for k in (2, 6)):
        return None
    torso = data['torso']
    local = np.full(len(v), -1, int)
    local[torso] = np.arange(len(torso))
    t = local[f]
    b, c = _edges(t[(t >= 0).all(axis=1)])
    factor = 1000./np.ptp(v[:, 1])
    p = v[torso].astype(float)*factor
    top = v[:, 1].max()*factor
    active = local[data['ids']]
    p0 = p[active].copy()

    def project(delta):
        # Exact intersections with horizontal slices, measured on the mesh
        # rather than nearest vertices. Only anterior silhouette edges count.
        p[active] = p0 + delta*factor
        h = top-p[:, 1]
        lookup = np.searchsorted(rows, h)
        i, j = lookup[b], lookup[c]
        count = abs(i-j)
        edge = np.repeat(np.arange(len(b)), count)
        level = np.arange(len(edge))-np.repeat(count.cumsum()-count-np.minimum(i, j), count)
        u, w = b[edge], c[edge]
        r = (rows[level]-h[u])/(h[w]-h[u])
        x = p[u, 0]*(1-r)+p[w, 0]*r
        z = p[u, 2]*(1-r)+p[w, 2]*r
        out = np.full((len(angles), len(rows)), -1e5)
        for dest, (co, si) in zip(out, angles):
            np.maximum.at(dest, level, co*x+si*z)
        return out

    initial = project(0)
    reference = np.asarray(obs)
    if (initial < -1e4).any():
        return None
    reference += np.median((initial-reference)[:, rows >= 330], axis=1)[:, None]
    valid = ((rows >= np.asarray(starts)[:, None]) & (rows <= 306)
             & (abs(initial-reference) < 35))
    if valid.sum(1).min() < 18:
        return None
    scale = np.asarray(steps)[:, None]
    weight = np.array([.55 if k % 2 else 1. for k in slots])[:, None]

    def residual(delta, weighted=False):
        err = (project(delta)-reference)*scale
        return (err*weight if weighted else err)[valid]
    return residual, sorted(set(slots))


def _fit(ref, modes, profiles, views):
    # Do not infer asymmetry from the silhouette alone. Normalize candidate
    # depths before mixing, leaving the fitted Studio body as our fallback.
    prior = np.array([.02, .17, .05, .12, .02, .02, .06, .02, 0., .12, .40])
    report = dict(status='no-views', beforePx=None, afterPx=None,
                  confidence='none', views=[])
    if views is None:
        return np.zeros_like(ref), prior, report
    errors, slots = views
    before = float(np.mean(abs(errors(0))))
    report.update(status='no-gain', beforePx=before, afterPx=before, views=slots)
    if before < .35:
        return np.zeros_like(ref), prior, report
    fields = np.concatenate([.76*profiles, modes]).reshape(len(prior)+len(modes), -1)
    init = np.r_[prior, [.65, .4, .0, 0, 0, 0, .4, .7, .45]]
    lo = np.r_[prior*0, [0, -.5, -.5, -1.5, -1, -1.5, 0, 0, 0]]
    hi = np.r_[prior*0+1, [1.35, 1.3, 1, 1.5, 1, 1.5, 1.1, 1.1, 1.35]]
    hi[SHAPES.index('Asym')] = 1e-7

    def weights(a):
        mix = a[:len(prior)]
        return mix/max(mix.sum(), 1e-12)

    def change(a):
        pars = np.r_[weights(a), a[len(prior):]]
        return np.einsum('i,ij->j', pars, fields).reshape(ref.shape)-.76*ref

    def residual(a):
        return np.r_[errors(change(a), True), (a-init)*10., (a[:len(prior)].sum()-1)*100.]

    result = least_squares(residual, init, bounds=(lo, hi), ftol=1e-4,
                           xtol=1e-4, max_nfev=14, diff_step=.0002)
    d = change(result.x)
    candidates = [1., .75, .5, .25] if len(slots) >= 4 else [.5, .25]
    after, gain = min((float(np.mean(abs(errors(g*d)))), g) for g in candidates)
    if after >= before*.99:
        return np.zeros_like(ref), prior, report
    report.update(status='fit', afterPx=after, confidence='multi-view' if len(slots) >= 4 else 'limited')
    return d*gain, weights(result.x), report


def _volume(v, f):
    # Signed swept volume in m³. Only differences on the same fixed rim
    # have meaning. This is a geometric proxy, not a tissue measurement.
    a, b, c = v[f].astype(float, copy=False).transpose(1, 0, 2)
    return np.einsum('ij,ij->', a, np.cross(b, c))/6.


def _guard(v, f, ids, delta):
    a, b, c = v[f].transpose(1, 0, 2)
    normal = np.cross(b-a, c-a)
    area2 = np.einsum('ij,ij->i', normal, normal)
    if (area2 < 1e-24).any() or not np.isfinite(delta).all():
        raise ValueError('Degenerate Shape Atlas patch')
    work = v.copy()
    for k in (1., .875, .75, .625, .5, .375, .25, .125):
        work[ids] = v[ids]+delta*k
        a, b, c = work[f].transpose(1, 0, 2)
        n = np.cross(b-a, c-a)
        if (np.all(np.einsum('ij,ij->i', n, normal) > .14*area2)
                and np.all(np.einsum('ij,ij->i', n, n) < 9.*area2)):
            return k
    return 0.


def _signature(v):
    return sha256(v.astype('<f4', copy=False).tobytes()).hexdigest()


def prepare(vertices, triangles, photos=None):
    """Prepare once for a fitted body. Returned arrays can be saved without pickle."""
    v, f = _validate(vertices, triangles)
    data = _asset()
    ids = data['ids'].astype(np.int32)
    p = v[ids].astype(float)
    local, wall, mask, scale = _mask_and_frame(p, data)
    expanded, clearance, broad, frame = _regions(v, data)
    mask *= clearance
    mask[mask < 1e-5] = 0
    if not (mask > 0).any():
        raise ValueError('Empty Shape Atlas patch')
    indices = np.full(len(v), -1, int)
    indices[ids] = np.arange(len(ids))
    local_f = indices[f]
    filt = _smooth_field(p, local_f[(local_f >= 0).all(1)], mask)
    raw = data['profiles']
    amp = .030/raw[:, :, 2].max(axis=1, keepdims=True)[:, :, None]
    profiles = np.stack([filt(x) for x in raw*amp*scale])
    fields, custom = _modes(local)
    residual = filt(p-wall)
    views = _views(v, f, photos, data) if photos else None
    change, weights, meta = _fit(residual, [filt(x*scale) for x in fields], profiles, views)
    support = ids[mask > 0]
    touched = np.zeros(len(v), bool)
    touched[support] = True
    active = f[touched[f].any(axis=1)]
    gain = _guard(v, active, ids, change)
    if gain < 1:
        change *= gain
        if views:
            meta['afterPx'] = float(np.mean(abs(views[0](change))))
            if meta['afterPx'] >= meta['beforePx']:
                change.fill(0)
                meta.update(status='safety-limit', confidence='none', afterPx=meta['beforePx'])
    meta.update(weights=dict(zip(SHAPES, weights.tolist())), support=len(support),
                autoSafetyScale=gain)
    avg = np.einsum('i,ijk->jk', weights, profiles)
    regular = .84*(profiles-avg)
    special = .69*(filt(data['custom']*amp[SHAPES.index('Round')]*scale)-avg)+.92*filt(custom*scale)
    forms = np.concatenate([np.zeros_like(avg)[None], special[None], regular])

    def growth(key):
        steps = np.stack([filt(x) for x in data[key]*amp*scale])
        mix = np.einsum('i,ijk->jk', weights, steps)
        return np.concatenate([mix[None], (.34*mix+.66*steps[SHAPES.index('Round')])[None],
                               .35*mix+.65*steps])

    def measure(d):
        work = v.copy()
        work[ids] = p+d
        return _volume(work, active)

    # Anchor thin or almost neutral torsos to a nonzero local prior so the
    # manual size control remains usable when image evidence is missing.
    estimated = measure(change)-measure(-residual)
    unit = measure(avg)-measure(0)
    if unit <= 0:
        raise ValueError('Bad Shape Atlas volume orientation')
    proxy = float(np.clip(estimated, .45*unit, 1.45*unit))
    meta['volumeLimited'] = bool(abs(estimated-proxy) > 1e-9)
    # Preserve the legacy fit, core weights, and exact volume integration rim.
    extra = len(expanded)-len(ids)
    core = np.pad(mask, (0, extra))
    full = np.maximum(core, broad)
    indices[expanded] = np.arange(len(expanded))
    faces = indices[f]
    smooth = _smooth_field(v[expanded], faces[(faces >= 0).all(1)], broad)

    def pad(d):
        return np.pad(d, [(0, 0)]*(d.ndim-2)+[(0, extra), (0, 0)])

    def compact(d):
        return pad(filt(d[:len(ids)]))

    cap, wall_fields = _sculpt(frame, scale, compact, smooth)
    touched[expanded[full > 0]] = True
    meta.update(coreSupport=len(support), support=int(touched.sum()))
    return dict(ids=expanded, mask=full, coreMask=core, auto=pad(change), weights=weights,
                active=f[touched[f].any(axis=1)], coreActive=active, cap=cap, wall=wall_fields,
                forms=pad(forms), grow=pad(growth('grow')), shrink=pad(growth('shrink')),
                sliders=np.stack([pad(filt(x*scale)) for x in data['sliders']]),
                grad=np.pad(avg[:, 2], (0, extra)), proxy=np.asarray(proxy), model=np.asarray(_signature(v)),
                meta=np.asarray(json.dumps(meta, allow_nan=False)))


def apply(vertices, triangles, basis, settings, *, edit_original=False):
    """Apply one absolute edit. Original editing starts without the photo displacement."""
    v, f = _validate(vertices, triangles)
    opts = normalize(settings)
    if str(basis['model']) != _signature(v):
        raise ValueError('Shape Atlas basis does not match this body')
    ids, faces = basis['ids'], basis['coreActive']
    meta = json.loads(str(basis['meta']))
    meta.update(safetyScale=1., volumeRatio=1., moved=0, peripheralMoved=0)
    out = v.copy()
    source = opts['profile'] == 'Original'
    if (source and not edit_original) or opts['strength'] == 0:
        return out, meta
    idx = 0 if source else PROFILES.index(opts['profile'])-1
    auto, proxy = basis['auto'], float(basis['proxy'])
    if source:
        auto = np.zeros_like(auto)
        meta.update(status='original', beforePx=None, afterPx=None, confidence='none')
        if all(opts[k] == _LIMITS[k][2] for k in _LIMITS if k not in ('strength', 'spread')):
            return out, meta
    delta = basis['forms'][idx].copy()
    for j, name in enumerate(('spacing', 'upper', 'lift')):
        x = opts[name]
        if x:
            delta += abs(x)*basis['sliders'][2*j+int(x < 0)]
    for j, name in enumerate(_CAP):
        if opts[name]:
            delta += opts[name]*basis['cap'][j]
    size = opts['size']
    out[ids] = v[ids]+auto
    anchor = _volume(out, faces)
    target = anchor + (size-1.)*proxy
    if size != 1.:
        step = basis['grow' if size > 1. else 'shrink'][idx]
        out[ids] = v[ids]+auto+delta
        initial = _volume(out, faces)
        out[ids] += step
        dv = _volume(out, faces)-initial
        if abs(dv) > 1e-12:
            delta += np.clip((size-1.)*proxy/dv, 0., 1.8)*step
    # Correct the remaining volume error along +Z. Volume is exactly linear
    # in this displacement with XY fixed and zero motion along the rim.
    out[ids] = v[ids]+auto+delta
    before = _volume(out, faces)
    out[ids, 2] += basis['grad']
    slope = _volume(out, faces)-before
    if slope < 1e-10:
        raise ValueError('Ill-conditioned Shape Atlas volume')
    delta[:, 2] += (target-before)/slope*basis['grad']
    # Wall edits are independent of cap volume. Guard the combined surface
    # once, then report the actual cap ratio at the accepted strength.
    cap = (auto+delta)*opts['strength']
    combined = cap.copy()
    spread = opts['spread']
    for j, name in enumerate(_WALL):
        if opts[name]:
            narrow, broad = basis['wall'][:, j]
            combined += opts[name]*opts['strength']*((1.-spread)*narrow+spread*broad)
    safe = _guard(v, basis['active'], ids, combined)
    out[ids] = v[ids]+safe*cap
    ratio = float(1+(_volume(out, faces)-anchor)/proxy)
    out[ids] = v[ids]+safe*combined
    moved = np.any(out[ids] != v[ids], axis=1)
    meta.update(safetyScale=safe, moved=int(moved.sum()), volumeRatio=ratio,
                peripheralMoved=int(np.count_nonzero(moved & (basis['coreMask'] == 0))))
    return out, meta


def verify_output(vertices, triangles, basis, *, reference=None):
    """Check the edited patch against the full, rounded export geometry."""
    if __package__:
        from .bust_topology import guard_intersections
    else:
        from bust_topology import guard_intersections
    v, f = _validate(vertices, triangles)
    moving = np.zeros(len(v), bool)
    moving[basis['ids'][basis['mask'] > 0]] = True
    if reference is not None:
        moving |= np.any(v != reference, axis=1)
    touched = moving[f].any(axis=1)
    patch = f[touched]
    if not len(patch):
        raise ValueError('Empty Shape Atlas patch')
    mesh = dict(patch=patch, tri=np.concatenate([f[~touched], patch]))
    baseline = None if reference is None else reference.astype('<f4').astype(float)
    guard_intersections(v.astype('<f4').astype(float), mesh, reference=baseline)


def prefit(vertices, triangles, photos):
    """Run the editor's unmodified photo solve on the same float32 geometry as a GLB."""
    native = np.asarray(vertices, dtype='<f4')
    try:
        basis = prepare(native, triangles, photos)
        fitted, result = apply(native, triangles, basis, {'profile': 'AtlasFit'})
        if result['moved']:
            verify_output(fitted, triangles, basis)
            return fitted, result
        return vertices, result
    except (ValueError, ArithmeticError, np.linalg.LinAlgError):
        # A rejected fit must not touch the original mesh or texture cache.
        return vertices, dict(status='safety-limit', moved=0, beforePx=None, afterPx=None)
