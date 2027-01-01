"""Native GNM A-5 shoulder, anterior fold and posterior neck correctives.

Work in the torso frame; never modify the bind transform or the input mesh.
The muscle paths estimate motion and surface fullness, not clinical force.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy import sparse

from .shoulder_a4 import _ease, _elevation, _frame


@dataclass(frozen=True)
class Envelope:
    ids: np.ndarray
    avg: sparse.csr_matrix
    chest: np.ndarray
    cap: np.ndarray
    crease: np.ndarray
    lever: np.ndarray
    trap: np.ndarray
    lat: np.ndarray
    posterior: np.ndarray
    tether: np.ndarray
    rest: np.ndarray
    left: np.ndarray
    right: np.ndarray
    length: np.ndarray
    opening: np.ndarray
    fullness: np.ndarray
    shoulder: int
    spine: int


def _links(v, f):
    # Mean-value coordinates reduce drift on unevenly tessellated skin.
    i, j, k = np.vstack([np.roll(f, r, axis=1) for r in range(3)]).T
    a, b = v[j] - v[i], v[k] - v[i]
    la = np.linalg.norm(a, axis=1)
    lb = np.linalg.norm(b, axis=1)
    cs = np.clip((a * b).sum(1) / np.maximum(1.0e-14, la * lb), -0.9999, 0.9999)
    half = np.sqrt((1.0 - cs) / (1.0 + cs))
    w = np.r_[half / np.maximum(la, 1.0e-6), half / np.maximum(lb, 1.0e-6)]
    return sparse.csr_matrix((w, (np.r_[i, i], np.r_[j, k])), shape=(len(v),) * 2)


def _band(a, low, high, fade):
    return _ease((a - low) / fade) * _ease((high - a) / fade)


def _region(g, v, rig, s, links, skin):
    idx = rig.name_to_index()
    name = "left" if s.sign > 0 else "right"
    arm = s.joints[0]
    scale = s.scale
    neck = rig.joint_positions[idx["neck"]]
    shoulder = rig.joint_positions[arm]
    # Coordinates in height-normalised mm in the bind pose.
    x = s.sign * v[:, 0] * 1000 / scale
    y = (v[:, 1] - shoulder[1]) * 1000 / scale
    z = (v[:, 2] - shoulder[2]) * 1000 / scale
    h = (v[:, 1] - neck[1]) * 1000 / scale
    depth = (v[:, 2] - neck[2]) * 1000 / scale
    side = 1000 * abs(shoulder[0]) / scale
    u = x - side
    pec = _band(u, -69, 52, 38) * _band(y, -156, 75, 53) * _ease((z - 23) / 34)
    cap = _band(u, -62, 103, 55) * _band(y, -48, 130, 55) * _ease((z + 80) / 60)
    crease = _band(u, -44, 111, 48) * _band(y, -162, 17, 51) * _ease((76 - z) / 46)
    # Two fiber envelopes, levator at the superomedial angle and trapezius
    # along the broader nuchal-to-lateral-clavicle line. Exclude the throat.
    posterior = _ease((18 - depth) / 57)
    limit = _ease((79 - h) / 43) * _ease((x + 2) / 61) * _ease((h + 115) / 65)
    lev = (
        limit
        * _ease((-depth - 3) / 33)
        * np.exp(-(((x - 59 + 0.54 * h) / 44) ** 2) - ((h + 3) / 65) ** 2)
    )
    trap = (
        limit
        * _ease((x + 3) / 66)
        * _ease((side + 16 - x) / 104)
        * _ease((57 - depth) / 55)
    )
    trap *= np.exp(-(((h + 0.31 * (x - 85)) / 84) ** 2))
    lat = _band(u, -81, 77, 55) * _band(y, -210, -14, 60) * _ease((67 - z) / 64)
    throat = (abs(v[:, 0]) <= 0.030) & (depth >= 0) & (v[:, 1] >= neck[1] - 0.004)
    allowed = (
        skin
        & (x > 0)
        & ~throat
        & (h < 80)
        & ~g.vg_mask("ears")
        & ~g.vg_mask("chin_region")
        & ~g.vg_mask("hockey_mask")
    )
    # Anchor the core and fade smoothly into the lateral pec.
    anchor = (
        _ease((12 - u) / 44)
        * _ease((-h + 8) / 54)
        * _ease((z - 19) / 46)
        * _ease((y + 246) / 60)
    )
    anchor[~allowed] = 0.0
    taper = 1.0 - (1.0 - _ease((u + 34) / 38)) * _ease((-h + 8) / 46) * _ease(
        (z - 18) / 31
    )
    cap *= taper
    crease *= taper
    lat *= taper
    trap *= taper
    fields = np.stack([pec, cap, crease, lev, trap, lat])
    fields[:, ~allowed] = 0.0
    active = np.flatnonzero((fields.max(0) + anchor) > 0.0)
    ids = np.union1d(active, links[active].indices)
    op = links[ids][:, ids]
    op = (sparse.diags(1.0 / np.maximum(1.0e-12, op.sum(1).A1)) @ op).tocsr()
    i, j = sparse.triu(op, k=1).nonzero()
    a, b = ids[i], ids[j]
    sel = (fields[:3, a].max(0) > 0.0) & (fields[:3, b].max(0) > 0.0)
    i, j = i[sel], j[sel]
    length = np.maximum(np.linalg.norm(v[ids[i]] - v[ids[j]], axis=1), 1e-6)
    # Ramp the opening onto the humeral side of the anterior fold. Keep
    # the volume term on the trunk side so compressed triangles can fan out.
    opening = _ease((u + 35) / 63) * np.maximum(crease, pec)
    # Spare the posterior humeral contour as the anterior fold opens.
    opening *= _ease((z + 66) / 103)
    fullness = np.exp(-(((u + 19) / 31) ** 2)) * pec * (1.0 - 0.82 * anchor)
    opening[~allowed] = fullness[~allowed] = 0.0
    return Envelope(
        ids,
        op,
        *fields[:, ids],
        posterior[ids],
        anchor[ids],
        v[ids],
        i,
        j,
        length,
        opening[ids],
        fullness[ids],
        idx[name + "_shoulder"],
        idx["spine_3"],
    )


def build_shoulder_a5(g, vertices, a4):
    if a4.shoulder_a4 is None or a4.shoulder_a5 is not None:
        raise ValueError("Expected a calibrated A-4 rig")
    v = np.asarray(vertices, dtype=np.float64)
    if (
        v.shape != (37105, 3)
        or g.triangles.shape != (74000, 3)
        or not np.isfinite(v).all()
    ):
        raise ValueError("Use native GNM Body v4.0 coordinates in metres")
    skin = g.vg_mask("skin_exterior")
    links = _links(v, g.triangles)
    pair = tuple(_region(g, v, a4, s, links, skin) for s in a4.shoulder_a4)
    return replace(
        a4, shoulder_a5=pair, metadata={**a4.metadata, "shoulder_a5_runtime": True}
    )


def _drive(s, theta, forward):
    # Keep bind, arm-down, and elbow-only animation invariant.
    a = np.degrees(theta)
    lift = _ease((a - 65.0) / 99.0) * _ease(np.degrees(theta - s.elev0) / 40.0)
    flex = _ease((forward - 0.12) / 0.64) * _ease((a - 54.0) / 41.0)
    return lift, flex


def blade(s, theta, forward):
    """Reduce the dynamic protraction component, leaving rest wrap unchanged."""
    lift, _ = _drive(s, theta, forward)
    u = theta / np.pi
    # Attenuate the two terms of A-4's 29 + 8*u + 10*forward guide.
    origin, rot = _frame(s, theta, forward - 0.18 * lift * (0.8 * u + forward))
    return origin + s.scale * lift * np.array([-0.0015 * s.sign, 0.012, 0.0]), rot


def redistribute_a5(rig, skin, weights):
    """Share the front fold load with neighbouring upper pec fibers.

    Transfer strictly inside the top-k support. Filtering a scalar attachment
    ratio avoids a global diffusion of different joint sets across seams.
    """
    out = weights
    T = skin[rig.name_to_index()["spine_3"]]
    for s, e in zip(rig.shoulder_a4, rig.shoulder_a5):
        angle, fw = _elevation(s, skin, T)
        rise, flex = _drive(s, angle, fw)
        a = max(rise, flex)
        if a <= 0.0:
            continue
        m = e.ids
        fixed = weights[e.spine, m]
        mobile = weights[e.shoulder, m]
        target = fixed.copy()
        for _ in range(8):
            target += 0.62 * e.chest * (e.avg @ target - target)
        dw = np.clip((fixed - target) * (0.38 * a), -mobile * 0.55, fixed * 0.55)
        dw *= ((fixed > 0.0) & (mobile > 0.0)) * (1.0 - e.tether)
        if out is weights:
            out = out.copy()
        out[e.spine, m] -= dw
        out[e.shoulder, m] += dw
    return out


def apply_shoulder_a5(q, rig, skin):
    T = skin[rig.name_to_index()["spine_3"]]
    R = T[:3, :3]
    out = q
    for s, e in zip(rig.shoulder_a4, rig.shoulder_a5):
        angle, fw = _elevation(s, skin, T)
        rise, flex = _drive(s, angle, fw)
        if max(rise, flex) <= 0.0:
            continue
        if out is q:
            out = q.copy()
        x = (out[e.ids] - T[:3, 3]) @ R
        # Pull each insertion up and toward the nape. Locally widen the
        # posterior muscle belly as its longitudinal extent shortens.
        levator = rise * e.lever
        t = rise * e.trap
        side = rise * e.lat
        mm = s.scale * 0.001
        x[:, 0] += s.sign * mm * (-2.6 * levator - 1.5 * t - 11.0 * side)
        x[:, 1] += mm * (12.0 * levator + 16.0 * t)
        x[:, 2] += mm * (-2.6 * levator - 3.4 * e.posterior * t + 1.8 * side)
        # Soft partial release: preserve a rounded transition into the trunk.
        support = np.maximum.reduce(
            [
                0.85 * e.cap * max(rise, flex),
                e.chest
                * max(0.37 * rise, 0.96 * flex)
                * (1.0 - 0.98 * e.tether ** (0.85 + 1.1 * flex)),
                0.34 * e.crease * rise,
                0.49 * e.trap * rise,
            ]
        )
        # Spread the remaining chest displacement, tapering back to the
        # thoracic rest surface toward the medial pectoral attachment.
        hold = e.tether * (0.23 * flex + 0.15 * rise)
        if rig.shoulder_a6 is not None:
            # Only the active pectoral fan releases its A-5 chest anchor.
            from .shoulder_a6 import release_anchor
            hold = hold * release_anchor(rig, s, e, angle, fw)
        x += hold[:, None] * (e.rest - x)
        # Slack at mid-flexion. Fade away before the overhead paths meet.
        elevation = np.degrees(angle)
        release = (
            flex * _ease((elevation - 65.0) / 24.0) * _ease((150.0 - elevation) / 29.0)
        )
        x[:, 0] += s.sign * mm * 21.0 * release * e.opening
        x[:, 2] += mm * 5.0 * release * e.fullness
        for _ in range(26):
            x += 0.54 * support[:, None] * (e.avg @ x - x)
        # Smooth the anterior depth independently, without dragging the
        # vertically stretched border towards the chest or rotating the arm.
        if release > 0.0:
            for _ in range(23):
                x[:, 2] += 0.45 * release * e.chest * (e.avg @ x[:, 2] - x[:, 2])
        changed = (support + levator + side + hold + release * e.opening) > 0.0
        # Relax abnormally long short edges in the moving fold, using
        # native links only. No force between opposite faces of a fold.
        i, j = e.left, e.right
        limit = e.length * 2.055
        for _ in range(26):
            gap = x[j] - x[i]
            dist = np.sqrt(np.einsum("ij,ij->i", gap, gap))
            hit = dist > limit
            if not hit.any():
                break
            split = (
                gap[hit]
                * (0.27 * max(rise, flex) * (1.0 - limit[hit] / dist[hit]))[:, None]
            )
            np.add.at(x, i[hit], split)
            np.add.at(x, j[hit], -split)
        out[e.ids[changed]] = x[changed] @ R.T + T[:3, 3]
    return out
