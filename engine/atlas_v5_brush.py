"""Bounded surface brushes on an immutable V5 settings result. Positions are in metres."""
import numpy as np


# Preserve eight-int V5 grabs. A surface gesture uses a ten-int first stamp
# (normal instead of travel, tool number and signed pressure) plus up to
# eleven further centre/normal pairs. Each gesture is one undo operation.
TOOLS = ('draw', 'smooth', 'inflate', 'pinch', 'crease', 'flatten')
MAX_SAMPLES = 12


def validate(strokes):
    if not isinstance(strokes, list) or len(strokes) > 32:
        raise ValueError('stroke count')
    for entry in strokes:
        body = isinstance(entry, dict)
        if body and set(entry) != {'body'}:
            raise ValueError('invalid scope')
        s = entry['body'] if body else entry
        if (not isinstance(s, list) or not 8 <= len(s) <= 10 + 6*(MAX_SAMPLES-1)
                or any(type(n) is not int for n in s)
                or not 25 <= s[6] <= 110 or s[7] not in (0, 1)):
            raise ValueError('invalid stroke')
        if body and len(s) == 11:
            n = s[8:]
            if max(map(abs, n)) > 1000 or not 995000 <= sum(x*x for x in n) <= 1005000:
                raise ValueError('invalid grab normal')
            s = s[:8]
        elif body and (len(s) == 8 or len(s) > 28):
            raise ValueError('invalid body path')
        if len(s) == 8:
            if max(map(abs, s[:3])) > 30000 or max(map(abs, s[3:6])) > 240:
                raise ValueError('invalid grab')
            continue
        if (len(s) < 10 or (len(s)-10) % 6 or not 1 <= s[8] <= len(TOOLS)
                or not 1 <= abs(s[9]) <= 100):
            raise ValueError('invalid tool')
        for i in (0, *range(10, len(s), 6)):
            if (max(map(abs, s[i:i+3])) > 30000 or max(map(abs, s[i+3:i+6])) > 1000
                    or not 995000 <= sum(n*n for n in s[i+3:i+6]) <= 1005000):
                raise ValueError('invalid surface hit')
    return strokes


def _surface_brush(edited, basis, weight):
    """Apply the Studio's sculpt tools in millimetres, masked to V5's patch."""
    from scipy.sparse import coo_matrix
    from . import mesh_edit, sculpt_detail
    ids = basis['ids']
    # Include the fixed neighbours so smoothing at a boundary is well defined.
    native, inv = np.unique(np.r_[ids, basis['active'].ravel()], return_inverse=True)
    local, faces = inv[:len(ids)], inv[len(ids):].reshape(-1, 3)
    v = edited[native].astype(float)*1000
    skin = np.zeros(len(v), bool)
    skin[local] = weight > 0
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    adj = coo_matrix((np.ones(len(edges)), edges.T), shape=(len(v), len(v))).tocsr()
    adj = adj + adj.T
    count = np.asarray(adj.sum(axis=1)).clip(1)

    def stamp(current, line, offset):
        v[local] = current*1000
        out = np.zeros_like(v)
        hit = np.asarray(line[offset:offset+3])*.0001
        normal = np.asarray(line[offset+3:offset+6])*.001
        command = dict(tool=TOOLS[line[8]-1], center=hit, normal=normal, delta=(0, 0, 0),
                       radius=line[6], strength=abs(line[9])*.01, mirror=bool(line[7]), invert=line[9]<0)
        normals = mesh_edit.vertex_normals(v, faces, mesh_edit.normals(v, faces))
        sculpt_detail._brush(v, out, normals, skin, lambda x: (adj @ x)/count, [command])
        return out[local]*.001
    return stamp


def _body_layer(base, edited, settings, report, paths, *, values=None):
    # At most four samples per gesture, within the manual sculpt limit of
    # 128 stamps. The standard surface masks and triangle checks still apply.
    from . import mesh_edit
    from .runtime import BODY
    stamps = []
    for line in paths:
        grab = len(line) == 11
        for offset in (0, *range(10, len(line) if not grab else 10, 6)):
            i = 8 if grab else offset+3
            stamps.append(dict(
                tool='grab' if grab else TOOLS[line[8]-1],
                center=[v/10000 for v in line[offset:offset+3]],
                normal=[v/1000 for v in line[i:i+3]],
                delta=[v/10000 for v in line[3:6]] if grab else [0, 0, 0],
                radius=line[6], mirror=bool(line[7]), invert=not grab and line[9] < 0,
                strength=1. if grab else abs(line[9])/100))
    with np.load(BODY, allow_pickle=False) as ref:
        groups = dict(zip(ref['vertex_group_names'].tolist(), ref['vertex_groups'] > .5))
        out = edited
        scale = report['safetyScale']
        if values:
            out, info = mesh_edit.sculpt(out, ref['triangles'], groups, 'body',
                                         dict(values=values, strokes=[]), manual_ref=ref)
            scale = min(scale, info['scale'])
        if stamps:
            result, info = mesh_edit.sculpt(out, ref['triangles'], groups, 'body',
                                            dict(values={}, strokes=stamps), manual_ref=ref)
            out = out + (result-out)*settings['strength']
            scale = min(scale, info['scale'])
    moved = int(np.count_nonzero(np.any(out != base, axis=1)))
    body_moved = int(np.count_nonzero(np.any(out != edited, axis=1)))
    return out, dict(report, moved=moved, bodyMoved=body_moved, safetyScale=scale)


def sculpt(atlas, base, edited, basis, settings, report, strokes, *, body_values=None):
    validate(strokes)
    chest = [s for s in strokes if isinstance(s, list)]
    body = [s['body'] for s in strokes if isinstance(s, dict)]
    if chest:
        edited, report = _chest_layer(atlas, base, edited, basis, settings, report, chest)
    if body or body_values:
        edited, report = _body_layer(base, edited, settings, report, body, values=body_values)
    return edited, dict(report, brushCount=len(strokes))


def _chest_layer(atlas, base, edited, basis, settings, report, strokes):
    """Replay a short history in object space. No direct edits to shared buffers."""
    ids = basis['ids']
    points = edited[ids].astype(float)
    delta = np.zeros_like(points)
    core = basis['coreMask']
    # At zero extension the old protected border remains locked.
    weight = core + (basis['mask'] - core) * settings['spread']
    fraction = np.divide(core, weight, out=np.zeros_like(core), where=weight > 0)
    weight = np.clip(weight, 0, 1) * settings['strength']
    sides = [atlas._ramp(sign * base[ids, 0] / .014) for sign in (-1., 1.)]
    mirror = np.array([-1., 1., 1.])
    stamp = None
    for stroke in strokes:
        if len(stroke) > 8:
            if stamp is None:
                stamp = _surface_brush(edited, basis, weight)
            for offset in (0, *range(10, len(stroke), 6)):
                hit = np.asarray(stroke[offset:offset+3])*.0001
                current = points + delta
                distance = np.linalg.norm(current-hit, axis=1)
                nearest = distance.argmin()
                if distance[nearest] > .035 or weight[nearest] < 1.e-4:
                    continue
                push = stamp(current, stroke, offset)
                if not stroke[7]:
                    push *= sides[int(hit[0] >= 0)][:, None]
                delta += push * weight[:, None]
            continue
        hit = np.asarray(stroke[:3]) * .0001
        vec = np.asarray(stroke[3:6]) * .0001
        vec *= min(1., .024 / max(np.linalg.norm(vec), 1.e-10))
        radius = stroke[6] * .001
        current = points + delta
        # An off-patch hit must not tug the chest through a nearby limb.
        dist = np.linalg.norm(current - hit, axis=1)
        if dist.min() > .035 or weight[dist.argmin()] < 1.e-4:
            continue
        falloff = np.maximum(0., 1 - (dist / radius)**2)**3
        push = falloff[:, None] * vec
        if stroke[7]:
            other = np.linalg.norm(current - hit * mirror, axis=1)
            reflected = np.maximum(0., 1 - (other / radius)**2)**3
            push += reflected[:, None] * (vec * mirror)
            push /= np.maximum(1., falloff + reflected)[:, None]
        else:
            push *= sides[int(hit[0] >= 0)][:, None]
        delta += push * weight[:, None]
    delta *= np.minimum(1., .038 / np.maximum(1.e-10, np.linalg.norm(delta, axis=1)))[:, None]
    if not np.any(delta):
        return edited, report
    # Redistribute the change in the central volume along the original
    # smooth projection field. The surrounding chest remains independently editable.
    cap = basis['coreActive']
    out = edited.copy()
    # Only integrate motion that belongs to the original core. Its border
    # must remain fixed even when the true surface extends past that border.
    anchor = atlas._volume(edited, cap)
    for side in sides:
        selected = side > 0
        if not np.any(delta[selected]):
            continue
        trial = delta * (fraction * selected)[:, None]
        out[ids] = points + trial
        post = atlas._volume(out, cap)
        gradient = basis['grad'] * side
        out[ids, 2] += gradient
        slope = atlas._volume(out, cap) - post
        if slope > 1.e-10:
            delta[:, 2] += (anchor - post) / slope * gradient
    safe = atlas._guard(base, basis['active'], ids, points - base[ids] + delta)
    # Keep the accepted preset intact if only the additional brush stroke is unsafe.
    if safe < 1.:
        for scale in (.875, .75, .625, .5, .375, .25, .125, 0.):
            if atlas._guard(base, basis['active'], ids, points - base[ids] + scale * delta) == 1.:
                safe = scale
                break
        else:
            safe = 0.
    out[ids] = points + safe * delta
    moved = np.any(out[ids] != base[ids], axis=1)
    return out, dict(report, moved=int(moved.sum()), peripheralMoved=int((moved & (core == 0)).sum()),
                     brushCount=len(strokes), safetyScale=min(safe, report['safetyScale']))
