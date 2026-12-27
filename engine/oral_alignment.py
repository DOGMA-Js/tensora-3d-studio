"""Local occlusion and oral rig alignment in the native GNM rest frame."""
import numpy as np

if __package__:
    from .oral_contact import _hits
else:
    from oral_contact import _hits


def _arches(groups, tri):
    return tuple(tri[groups[side+'_teeth_and_gums'][tri].all(1)]
                 for side in ('upper', 'lower'))


def _seam(tri, groups):
    lip = groups['upper_lip'] | groups['lower_lip']
    wall = groups['mouth_sock'][tri].any(1)
    touch = np.zeros(len(lip), bool)
    touch[tri[wall]] = True
    inner = lip & touch
    adjacent = np.zeros(len(lip), bool)
    adjacent[tri[inner[tri].any(1)]] = True
    return inner, adjacent & lip & ~inner


def _close_slit(v, groups, inner, facing):
    # Bring the front edge of the upper lip towards the inner lower rim.
    # Leave the outer vermilion, lip corners and all other skin alone.
    rows = []
    for mask in (facing & groups['upper_lip'], inner & groups['lower_lip']):
        indices = np.flatnonzero(mask)
        rows.append(indices[np.argsort(v[indices, 0])])
    if min(map(len, rows)) < 8:
        return 0.
    a, b = rows
    mid = .5*(v[a, 0].max()+v[a, 0].min())
    span = .5*np.ptp(v[a, 0])
    x = np.linspace(-.8, .8, 51)*span+mid
    yu, yl = (np.interp(x, v[row, 0], v[row, 1]) for row in rows)
    gap = yu-yl
    if np.max(gap) > 1.25 or np.median(gap[19:32]) <= 0.:
        return 0.
    center = .5*(yu+yl)
    center = np.convolve(np.pad(center, 2, mode='edge'), [.1, .2, .4, .2, .1], mode='valid')
    peak = 0.
    for mask, sign in [(facing & groups['upper_lip'], -.045),
                       (inner & groups['lower_lip'], .045),
                       (inner & groups['upper_lip'], .26),
                       (facing & groups['lower_lip'], -.26)]:
        coords = v[mask, 0]
        strength = np.clip((.68-np.abs(coords-mid)/span)/.17, 0., 1.)
        change = np.interp(coords, x, center)+sign-v[mask, 1]
        if abs(sign)>.1:
            change = np.maximum(0., change) if sign>0. else np.minimum(0., change)
        shift = strength * np.clip(change, -.62, .62)
        v[mask, 1] += shift
        peak = max(peak, np.max(abs(shift)))
    return float(peak)


def align(vertices, template, groups, tri):
    """Correct only a proven collision of opposing arches in the neutral mesh."""
    v = vertices.astype(float)*1000.
    t = template.astype(float)*1000.
    top, bottom = _arches(groups, tri)
    report = dict(applied=False, pairs=0)
    if not len(top) or not len(bottom):
        return vertices, report
    hits = _hits(v[None], top, bottom)
    report['pairs'] = len(hits)
    if not len(hits):
        return vertices, report
    inner, facing = _seam(tri, groups)
    if not inner.any() or not facing.any() or not groups['teeth'].any():
        return vertices, report
    center = np.median(t[inner, 0])
    span = .5*np.ptp(t[inner, 0])
    incisors = groups['teeth'] & (np.abs(t[:, 0]-center) < span*.25)
    incisors &= t[:, 2] > t[groups['teeth'], 2].max()-.5*span
    upper = groups['upper_teeth_and_gums']
    lower = groups['lower_teeth_and_gums']
    if not (incisors & upper).any() or not (incisors & lower).any():
        return vertices, report
    middle = facing & (abs(t[:, 0]-center) < .18*span)
    if not middle.any():
        return vertices, report

    def offsets(points):
        origin = np.median(points[middle], axis=0)
        inc = [points[incisors & mask]-origin for mask in (upper, lower)]
        return np.array([[np.percentile(p[:, 1], q), np.max(p[:, 2])]
                         for p, q in zip(inc, (5., 95.))])
    current, reference = offsets(v), offsets(t)
    # Teeth and gums move as coherent units. Restore relative overjet
    # without advancing the whole dental assembly through the lips.
    shift = reference-current
    dz = .5*(shift[0, 1]-shift[1, 1])
    shift[:, 1] = (dz, -dz)
    if np.linalg.norm(shift, axis=1).max()>5.:
        return vertices, dict(report, reason='arch-excursion')
    for clearance in (.05, .25, .5, .8, 1.2):
        proposal = shift.copy()
        proposal[:, 0] += [clearance, -clearance]
        trial = v.copy()
        trial[upper, 1:] += proposal[0]
        trial[lower, 1:] += proposal[1]
        if len(_hits(trial[None], top, bottom)):
            continue
        lip_shift = _close_slit(trial, groups, inner, facing)
        # Never trade an internal bite for a visible penetration.
        exterior = tri[groups['skin_exterior'][tri].all(1)]
        mouth = np.vstack([top, bottom])
        lo, hi = trial[mouth].min((0, 1)), trial[mouth].max((0, 1))
        nearby = ((trial[exterior].min(1) <= hi) & (trial[exterior].max(1) >= lo)).all(1)
        if nearby.any() and len(_hits(trial[None], mouth, exterior[nearby])):
            continue
        faces = tri[(groups['upper_lip'] | groups['lower_lip'])[tri].any(1)]
        def normals(points):
            a, b, c = points[faces].transpose(1,0,2)
            return np.cross(b-a, c-a)
        old, new = normals(v), normals(trial)
        if np.any((new*old).sum(1) < .35*(old*old).sum(1)):
            continue
        report.update(applied=True, shiftMm=proposal.round(5).tolist(),
                      maxRimMm=round(lip_shift, 5))
        return (trial*.001).astype(vertices.dtype), report
    return vertices, dict(report, reason='residual-bite')


def calibrate_bite(template, groups, basis, probes):
    """Keep the lower arch on its opening path when lip controls lift molars.

    Learn an opening direction from the rig's own clear downward strokes.
    For close-contact expressions, retain the incisor excursion without the
    lift through the opposing arch. Fit the original channels, no new tracks.
    """
    jaw = groups['lower_teeth_and_gums']
    active = np.flatnonzero((basis[:, jaw] != 0.).any((1, 2)))
    if not len(active):
        return False
    source = basis[np.ix_(active, jaw)].reshape(len(active), -1).astype(float)
    weights = probes[:, active].astype(float)
    motion = (weights @ source).reshape(len(weights), -1, 3)*1000.
    front = template[jaw, 2] > np.percentile(template[jaw, 2], 90)
    if not front.any():
        return False
    lift = motion[:, :, 1].max(1)
    opening = -motion[:, front, 1].mean(1)
    clear = (lift < -.5) & (opening > .5)
    if not clear.any():
        return False
    hinge = motion[clear].sum(0)/opening[clear].sum()
    blend = np.clip(lift+.2, 0., 1.)[:, None, None]
    desired = np.maximum(opening, 0.)[:, None, None]*hinge
    change = (blend*(desired-motion)).reshape(len(weights), -1)*.001
    normal = weights.T @ weights + .002*np.eye(len(active))
    result = source + np.linalg.solve(normal, weights.T @ change)
    if not np.isfinite(result).all():
        raise ValueError('Invalid jaw articulation')
    basis[np.ix_(active, jaw)] = result.reshape(len(active), -1, 3)
    return True


def update_pack(pack, vertices, updated, maps, tri):
    """Write all copies on both sides of UV seams and refresh local normals."""
    changed = np.any(vertices != updated, axis=1)
    if not changed.any():
        return
    adjacent = np.zeros_like(changed)
    adjacent[tri[changed[tri].any(1)]] = True
    a, b, c = updated[tri].astype(float).transpose(1, 0, 2)
    face_normals = np.cross(b-a, c-a)
    normals = np.zeros_like(updated, dtype=float)
    for col in tri.T:
        np.add.at(normals, col, face_normals)
    lengths = np.linalg.norm(normals, axis=1)
    good = lengths > 1.e-14
    normals[good] /= lengths[good, None]
    seen = set()
    for mesh in pack.doc['meshes']:
        for prim in mesh['primitives']:
            attrs = prim['attributes']
            for field in ('POSITION', 'NORMAL'):
                key = attrs[field]
                if key in seen:
                    continue
                seen.add(key)
                ids = maps[attrs['POSITION']]
                desc = pack.doc['accessors'][key]
                view = pack.doc['bufferViews'][desc['bufferView']]
                offset = view.get('byteOffset', 0)+desc.get('byteOffset', 0)
                values = np.frombuffer(pack.data, '<f4', len(ids)*3, offset).reshape(-1, 3)
                if field == 'POSITION':
                    mask = changed[ids]
                    values[mask] = updated[ids[mask]]
                    desc.update(min=values.min(0).tolist(), max=values.max(0).tolist())
                else:
                    mask = (adjacent & good)[ids]
                    values[mask] = normals[ids[mask]]
