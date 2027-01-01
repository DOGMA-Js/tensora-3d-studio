"""Opt-in Track A-6 TEST. Regional chest attachments and upper trapezius.
All distances in metres except the internal height-normalised mm fields.
"""

from dataclasses import dataclass, replace

import numpy as np
from scipy import sparse

from .shoulder_a4 import _ease, _elevation
from .shoulder_a5 import _band, _links


@dataclass(frozen=True)
class Layer:
    ids: np.ndarray
    mean: sparse.csr_matrix
    upper: np.ndarray
    sternum: np.ndarray
    load: np.ndarray
    pectoral: np.ndarray
    hold: np.ndarray
    trap: np.ndarray
    relief: np.ndarray
    shelf: np.ndarray
    posterior: np.ndarray
    origin: int
    insertion: int
    length: float
    spine: int
    clavicle: int
    hinges: tuple
    wide_pec: np.ndarray
    wide_neck: np.ndarray


def _prepare(v, rig, s, e, skin, links, tri):
    idx = rig.name_to_index()
    p = rig.joint_positions[s.joints[0]]
    n = rig.joint_positions[idx["neck"]]
    scale = s.scale
    x = s.sign * v[:, 0] * 1000 / scale
    side = abs(p[0]) * 1000 / scale
    u = x - side
    h = (v[:, 1] - n[1]) * 1000 / scale
    z = (v[:, 2] - n[2]) * 1000 / scale
    allowed = (
        skin
        & (x > 0)
        & ~((np.abs(v[:, 0]) <= 0.030) & (z >= 0) & (v[:, 1] >= n[1] - 0.004))
    )
    # Two overlapping directions converge on the anterior axillary fold.
    ant = allowed * _ease((z - 4.0) / 58.0) * _band(u, -153.0, 70.0, 64.0)
    clav = ant * np.exp(-(((h + 10.0 + 0.42 * (x - 65.0)) / 49.0) ** 2))
    sternal = ant * np.exp(-(((h + 147.0 - 0.63 * (x - 45.0)) / 62.0) ** 2))
    fan = np.maximum(clav, sternal)
    load = np.clip(0.41 * clav + 0.17 * sternal, 0.0, 0.49) * _ease((x - 25.0) / 103.0)
    fair = (
        _band(u, -106, 62, 51) * _band(h, -208, 53, 77) * _ease((z + 1) / 46) * allowed
    )
    # Permit a longer, higher nuchal transition on the posterolateral neck.
    rear = (
        allowed * _ease((58 - z) / 46) * _ease((z + 104) / 49) * _ease((x - 8.0) / 42.0)
    )
    crest = (
        rear
        * np.exp(-(((h - 57.0 + 0.30 * (x - 72.0)) / 56.0) ** 2))
        * _ease((157.0 - x) / 99.0)
        * _ease((123.0 - h) / 65.0)
    )
    trap = (
        rear
        * np.exp(
            -(((h - 27.0 + 0.54 * (x - 76.0)) / 56.0) ** 2) - ((x - 87.0) / 62.0) ** 2
        )
        * _ease((182.0 - x) / 52.0)
        * _ease((116.0 - h) / 64.0)
    )
    back = _ease((10.0 - z) / 27.0)

    def locate(a, b, c):
        return np.argmin(
            np.where(allowed, (x - a) ** 2 + (h - b) ** 2 + (z - c) ** 2, np.inf)
        )

    origin = locate(25.0, 94.0, -28.0)
    insertion = locate(side - 23.0, 44.0, -6.0)
    dist = float(np.linalg.norm(v[origin] - v[insertion]))
    fold = (
        allowed * _band(u, -93, 76, 58) * _band(h, -229, 58, 81) * _ease((z - 3) / 50)
    )
    # A high bind elevation shifts the compressed anterior ring onto the
    # humeral side. Broaden the hand-off smoothly only for these bind poses.
    wide = _ease((np.degrees(s.elev0) - 66.0) / 23.0) * allowed
    wide_pec = (
        wide * _band(u, -45, 135, 58) * _band(h, -213, 50, 72) * _ease((z + 7) / 49.0)
    )
    wide_neck = (
        wide * _band(u, -102, 65, 68) * _band(h, -35, 98, 52) * _band(z, -95, 52, 48)
    )
    mask = (fan + fair + crest + trap + fold + wide_pec + wide_neck) > 1.0e-5
    indices = np.flatnonzero(mask)
    ids = np.union1d(indices, links[indices].indices)
    op = links[ids][:, ids]
    op = (sparse.diags(1.0 / np.maximum(op.sum(1).A1, 1.0e-14)) @ op).tocsr()
    ijkl, fader = _hinges(tri, fold)
    keep = fader > 0.005
    fold_data = np.searchsorted(ids, ijkl[:, keep]), fader[keep]
    return Layer(
        ids,
        op,
        clav[ids],
        sternal[ids],
        load[ids],
        fair[ids],
        fan[e.ids],
        trap[ids],
        (fair * _ease((-h + 12) / 60) * np.exp(-(((u - 0.03 * h + 1.0) / 33) ** 2)))[
            ids
        ],
        crest[ids],
        back[ids],
        origin,
        insertion,
        dist,
        e.spine,
        e.shoulder,
        fold_data,
        wide_pec[ids],
        wide_neck[ids],
    )


def build_shoulder_a6(g, vertices, a5):
    """Create a new TEST rig without changing any stored A-5 weights."""
    if a5.shoulder_a5 is None or a5.shoulder_a6 is not None:
        raise ValueError("Expected an A-5 rig.")
    v = np.asarray(vertices, dtype=float)
    if (
        v.shape != (37105, 3)
        or g.triangles.shape != (74000, 3)
        or not np.isfinite(v).all()
    ):
        raise ValueError("Expected native GNM v4.0 topology")
    skin = g.vg_mask("skin_exterior")
    for group in ["hockey_mask", "chin_region", "ears"]:
        skin = skin & ~g.vg_mask(group)
    links = _links(v, g.triangles)
    pair = tuple(
        _prepare(v, a5, s, e, skin, links, g.triangles)
        for s, e in zip(a5.shoulder_a4, a5.shoulder_a5)
    )
    return replace(a5, shoulder_a6=pair, metadata={**a5.metadata, "a6_test": True})


def _flex(angle, fw):
    a = np.degrees(angle)
    return (
        _ease((fw - 0.10) / 0.62) * _ease((a - 56.0) / 41.0) * _ease((163.0 - a) / 34.0)
    )


def release_anchor(rig, s, e, angle, fw):
    layer = rig.shoulder_a6[int(s.sign < 0)]
    return 1.0 - 0.85 * layer.hold * _flex(angle, fw)


def redistribute_a6(rig, skin, weights, k):
    """Mix both pectoral paths locally while keeping the influence budget."""
    out = weights
    torso = skin[rig.name_to_index()["spine_3"]]
    for s, e in zip(rig.shoulder_a4, rig.shoulder_a6):
        angle, fw = _elevation(s, skin, torso)
        a = _flex(angle, fw)
        if a <= 0.0:
            continue
        m = e.ids
        fixed = weights[e.spine, m]
        shoulder = weights[e.clavicle, m]
        mobile = 1.0 - fixed
        smooth = mobile.copy()
        for _ in range(7):
            smooth += 0.67 * (e.mean @ smooth - smooth)
        # Keep the insertion mobile; move influence from thorax toward
        # the clavicle across the upper belly and less across the sternal fan.
        delta = (smooth - mobile) * 0.65 * e.pectoral + e.load * fixed * 0.22
        delta = np.clip(delta, -0.78 * shoulder, 0.73 * fixed)
        if k is not None:
            available = np.count_nonzero(out[:, m], axis=0) < k
            # Positive transfer consumes a clavicle slot, negative a spine slot.
            existing = np.where(delta >= 0.0, shoulder, fixed) > 0.0
            delta *= available | existing
        if out is weights:
            out = weights.copy()
        out[e.spine, m] -= a * delta
        out[e.clavicle, m] += a * delta
    return out


def apply_shoulder_a6(q, rig, skin):
    torso = skin[rig.name_to_index()["spine_3"]]
    rot = torso[:3, :3]
    out = q
    for s, e in zip(rig.shoulder_a4, rig.shoulder_a6):
        angle, fw = _elevation(s, skin, torso)
        a = _flex(angle, fw)
        length = np.linalg.norm(q[e.origin] - q[e.insertion])
        # Thickness gain follows shortening of the current nape-to-clavicle
        # path. Bound the volume-preserving radius proxy for stylised rigs.
        ratio = np.sqrt(e.length / max(0.60 * e.length, length))
        gain = np.clip((ratio - 1.0) / 0.18, 0.0, 1.18) * _ease(
            (np.degrees(angle) - 43.0) / 68.0
        )
        pitch = np.degrees(angle)
        forward = (
            _ease((fw - 0.035) / 0.18)
            * _ease((158.0 - pitch) / 36)
            * _ease((pitch - 48) / 28.0)
        )
        if gain + a + forward <= 0.0:
            continue
        if out is q:
            out = q.copy()
        x = (q[e.ids] - torso[:3, 3]) @ rot
        mm = s.scale * 0.001
        if a > 0.0:
            x[:, 0] += s.sign * mm * a * (4.0 * e.upper + 1.0 * e.sternum)
            x[:, 2] += mm * a * (1.0 * e.upper + 1.0 * e.sternum)
            x[:, 2] += mm * a * 9 * e.relief
            for _ in range(6):
                x += 0.49 * a * e.pectoral[:, None] * (e.mean @ x - x)
            for _ in range(17):
                x[:, 2] += 0.54 * a * e.pectoral * (e.mean @ x[:, 2] - x[:, 2])
            # Limit only local concave hinges. Keep the axillary fold visible.
            _bend(x, e.hinges, a)
        if gain > 0.0:
            x[:, 0] += mm * s.sign * gain * (9.0 * e.shelf - 0.5 * e.trap)
            x[:, 1] += mm * gain * (20.5 * e.shelf + 2.5 * e.trap)
            x[:, 2] += mm * gain * (2.2 - 11.5 * e.posterior) * e.trap
            for _ in range(17):
                x += (
                    0.36
                    * gain
                    * np.maximum(e.shelf, e.trap)[:, None]
                    * (e.mean @ x - x)
                )
        changed = (
            a * (e.pectoral + e.upper + e.sternum) + gain * (e.shelf + e.trap)
        ) > 1e-5
        if a > 0.0:
            changed[e.hinges[0].ravel()] = True
        if e.wide_pec.any() or e.wide_neck.any():
            reach = forward * (0.48 + 0.52 * _ease((125.0 - pitch) / 24.0)) * e.wide_pec
            cap = gain * e.wide_neck
            if reach.any():
                for _ in range(68):
                    x += 0.56 * reach[:, None] * (e.mean @ x - x)
            if cap.any():
                for _ in range(18):
                    x += 0.56 * cap[:, None] * (e.mean @ x - x)
            changed |= (reach + cap) > 0.0
        out[e.ids[changed]] = x[changed] @ rot.T + torso[:3, 3]
    return out


def _hinges(f, mask):
    # Both triangles share one native edge and face in opposite directions.
    trip = f[:, [[0, 1, 2], [1, 2, 0], [2, 0, 1]]].reshape(-1, 3)
    active = mask[trip[:, :2]].min(1) > 0.01
    faces = trip[active]
    key0 = faces[:, :2]
    key = key0.min(1).astype(np.int64) * len(mask) + key0.max(1)
    ix = np.argsort(key)
    at = np.flatnonzero(np.diff(key[ix]) == 0)
    i, j, k = faces[ix[at]].T
    l = faces[ix[at + 1], 2]
    e = np.array([i, j, k, l])
    return e, mask[e].min(0)


def _bend(p, fold, activation, limit=3.2, count=34, step=0.27, bias=1.0):
    (i, j, k, l), mask = fold
    dot = lambda a, b: np.einsum("ij,ij->i", a, b)
    for _ in range(count):
        a = p[i]
        axis = p[j] - a
        ku = p[k] - a
        lu = p[l] - a
        n = np.cross(axis, ku)
        m = np.cross(lu, axis)
        la = np.sqrt(np.maximum(1e-17, dot(n, n)))
        lb = np.sqrt(np.maximum(1e-17, dot(m, m)))
        cost = dot(n, m) / (la * lb)
        hit = (cost < np.cos(np.radians(limit))) & (dot(n, lu) > 0.0) & (mask > 0.002)
        if not hit.any():
            break
        nr = n[hit] / la[hit, None]
        ns = m[hit] / lb[hit, None]
        ang = np.arccos(np.clip(cost[hit], -1.0, 1.0))
        ax = axis[hit]
        den = np.maximum(dot(ax, ax), 1.0e-10)
        t = dot(ku[hit], ax) / den
        u = dot(lu[hit], ax) / den
        d = np.sqrt(den)
        dk = nr * (d / la[hit])[:, None]
        dl = ns * (d / lb[hit])[:, None]
        dj = dk * t[:, None] + dl * u[:, None]
        di = dk + dl - dj
        norm = dot(di, di) + dot(dj, dj) + bias * (dot(dk, dk) + dot(dl, dl))
        push = (
            (ang - np.radians(limit))
            * activation
            * step
            * mask[hit]
            / np.maximum(norm, 1.0e-9)
        )[:, None]
        np.add.at(p, i[hit], di * push)
        np.add.at(p, j[hit], dj * push)
        np.add.at(p, k[hit], -bias * dk * push)
        np.add.at(p, l[hit], -bias * dl * push)
