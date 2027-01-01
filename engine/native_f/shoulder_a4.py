"""A-4. Native-mesh deltoid handoff and scapulothoracic surface driver.

Coordinates are in metres (Y up, +Z anterior, +X subject left). The proxy
is a geometric guide, not digitised patient landmarks. No added joints.
"""

from __future__ import annotations
from dataclasses import dataclass, replace
import numpy as np
from scipy import sparse
from scipy.spatial.transform import Rotation


def _ease(t):
    u = np.clip(t, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def _unit(v):
    return v / max(np.linalg.norm(v), 1.0e-10)


@dataclass(frozen=True)
class Side:
    sign: int
    joints: tuple
    shaft: np.ndarray
    elev0: float
    pivot: np.ndarray
    scale: float
    radii: tuple
    cap: np.ndarray
    transfer: np.ndarray
    back: np.ndarray
    slip: np.ndarray
    rest: np.ndarray
    band: np.ndarray
    fair: np.ndarray
    average: sparse.csr_matrix
    fold: np.ndarray
    glide: np.ndarray


def _prepare(g, v, rig, side, sign, skin, links):
    idx = rig.name_to_index()
    joints = tuple(
        idx[side + "_" + n]
        for n in (
            "arm",
            "elbow",
            "deltoid_cap_corr",
            "arm_twist_1",
            "scapula_slide_corr",
        )
    )
    arm, elbow, cap, twist, scap = joints
    p = rig.joint_positions[arm]
    shaft = _unit(rig.joint_positions[elbow] - p)
    elev0 = np.arccos(np.clip(-shaft[1], -1.0, 1.0))
    lateral = _unit(np.array([-sign * shaft[1], sign * shaft[0], 0.0]))
    s = np.ptp(v[skin, 1]) / 1.708
    x, y, z = v.T
    X = sign * x / s
    Y = (y - p[1]) / s
    Z = (z - p[2]) / s
    r = (v - p) / s
    t = r @ shaft
    rho = r @ lateral
    # Fade through the cap-to-shaft transition, sparing the axillary fold.
    c = np.flatnonzero(skin & (X > 0.09) & (rig.weights[cap] > 0.0) & (rho > -0.008))
    transfer = (
        0.65
        * np.exp(-(((t[c] - 0.101) / 0.035) ** 2))
        * _ease((rho[c] + 0.008) / 0.045)
    )
    # Native-edge fairing. Include one neighbour ring as a fixed boundary.
    smooth = (
        _ease((X - 0.145) / 0.064)
        * _ease((0.198 - t) / 0.058)
        * _ease((t + 0.008) / 0.054)
        * _ease((Y + 0.205) / 0.075)
        * _ease((rho + 0.006) / 0.038)
    )
    fold = (
        _ease((X - 0.115) / 0.046)
        * _ease((0.32 - X) / 0.075)
        * _ease((Y + 0.177) / 0.054)
        * _ease((0.041 - Y) / 0.060)
        * _ease((0.146 - Z) / 0.025)
    )
    glide = (
        _ease((X - 0.147) / 0.072)
        * _ease((0.383 - X) / 0.14)
        * _ease((0.060 - Y) / 0.10)
        * _ease((Y + 0.28) / 0.10)
    )
    active = np.flatnonzero(skin & ((smooth + fold + glide) > 0))
    band = np.unique(links[active].indices.tolist() + active.tolist())
    op = links[band][:, band]
    op = (sparse.diags(1.0 / np.maximum(1.0e-10, op.sum(1).A1)) @ op).tocsr()
    fair = np.where(np.isin(band, active), smooth[band], 0.0)
    # Scapular muscle envelope. Protected neck strip, midline and anterior chest
    # are out of support. Link the response to existing S4 helper weights.
    w = (
        _ease((X - 0.030) / 0.042)
        * _ease((0.185 - X) / 0.050)
        * _ease((Y + 0.214) / 0.080)
        * _ease((0.056 - Y) / 0.055)
        * _ease((-Z - 0.030) / 0.045)
        * (
            1.0
            - _ease((y - rig.joint_positions[idx["neck"], 1] + 0.032 * s) / (0.024 * s))
            * (1.0 - _ease((sign * x - 0.063) / 0.025))
        )
    )
    back = np.flatnonzero(skin & (w > 0.0))
    slip = w[back] * (0.38 + 0.62 * _ease(rig.weights[scap, back] / 0.32))
    # Fit the horizontal rib ellipse to the posterior trunk at the blade level.
    centre = np.array([0.0, p[1] - 0.014 * s, rig.joint_positions[idx["spine_3"], 2]])
    slab = skin & (Y > -0.125) & (Y < -0.045) & (X > 0.026) & (X < 0.117)
    rx = np.clip(0.97 * abs(p[0]) / s, 0.14, 0.205) * s
    rz = (
        0.102 * s
        if not slab.any()
        else np.clip(
            np.quantile(
                (centre[2] - z[slab]) / np.sqrt(1.0 - (x[slab] / rx) ** 2), 0.91
            )
            - 0.014 * s,
            0.073 * s,
            0.138 * s,
        )
    )
    return Side(
        sign,
        joints,
        shaft,
        elev0,
        centre,
        s,
        (rx, rz),
        c,
        transfer,
        back,
        slip,
        v[back].copy(),
        band,
        fair,
        op,
        fold[band] * skin[band],
        glide[band] * skin[band],
    )


def build_shoulder_a4(g, vertices, a3):
    """Attach two independent shoulder drivers to a calibrated A-3 rig."""
    if a3.axilla_a3 is None or a3.shoulder_a4 is not None:
        raise ValueError("An A-3 rig without an existing A-4 layer is required")
    f = g.triangles
    v = np.asarray(vertices, dtype=np.float64)
    if v.shape != (37105, 3) or f.shape != (74000, 3) or not np.isfinite(v).all():
        raise ValueError("Expected native GNM Body 4.0 coordinates and faces")
    skin = g.vg_mask("skin_exterior")
    e = np.unique(np.sort(f[:, [[0, 1], [0, 2], [1, 2]]].reshape(-1, 2)), axis=0)
    i, j = e.T
    wt = 1.0 / np.maximum(np.linalg.norm(v[i] - v[j], axis=1), 1.0e-5)
    links = sparse.csr_matrix((wt, (i, j)), shape=(len(v),) * 2)
    links = (links + links.T).tocsr()
    layers = tuple(
        _prepare(g, v, a3, k, sgn, skin, links)
        for k, sgn in (("left", 1), ("right", -1))
    )
    return replace(
        a3, shoulder_a4=layers, metadata={**a3.metadata, "shoulder_a4_runtime": True}
    )


def _elevation(side, skin, torso):
    direction = torso[:3, :3].T @ skin[side.joints[0], :3, :3] @ side.shaft
    angle = np.arccos(np.clip(-direction[1], -1.0, 1.0))
    # Forward component vanishes smoothly as the paths meet overhead.
    forward = max(
        0.0, direction[2] - side.shaft[2] * np.sin(angle) / max(0.1, np.sin(side.elev0))
    )
    forward = np.clip(forward, 0.0, 1.0) * _ease((angle - side.elev0 + 0.30) / 0.60)
    return angle, forward


def _frame(side, angle, forward):
    """A rigid blade on an elliptic guide. Columns = lateral, up, anterior.

    Positive local in-plane rotation takes the glenoid up. Negative rotation
    about local lateral tips the upper blade posteriorly. Reflection is applied
    after the rotations so that left and right have the same physical signs.
    """
    rx, rz = side.radii
    u = angle / np.pi
    upward = 54.0 * u**1.13
    tilt = 22.0 * u**1.42
    wrap = np.deg2rad(29.0 + 8.0 * u + 10.0 * forward)
    st, ct = np.sin(wrap), np.cos(wrap)
    origin = side.pivot + np.array(
        [side.sign * rx * st, 0.046 * side.scale * u**1.45, -rz * ct]
    )
    along = _unit(np.array([rx * ct, 0.0, rz * st]))
    up = np.array([0.0, 1.0, 0.0])
    basis = np.stack([along, up, np.cross(along, up)], axis=1)
    rot = Rotation.from_euler("ZX", [upward, -tilt], degrees=True).as_matrix()
    return origin, np.diag([side.sign, 1.0, 1.0]) @ basis @ rot


def _points(side, frame):
    # Acromion proxy, medial root of spine, inferior angle.
    ref = (
        np.array(
            [[0.075, 0.033, 0.026], [-0.045, 0.033, 0.012], [-0.029, -0.080, 0.003]]
        )
        * side.scale
    )
    return frame[0] + ref @ frame[1].T


def blade_landmarks(rig, skin_mats, side="right"):
    """Return three approximate landmark positions in world space."""
    if side not in ("left", "right"):
        raise ValueError("side must be left or right")
    s = rig.shoulder_a4[int(side == "right")]
    chest = skin_mats[rig.name_to_index()["spine_3"]]
    elevation, forward = _elevation(s, skin_mats, chest)
    blade = _frame(s, elevation, forward)
    if rig.shoulder_a5 is not None:
        from .shoulder_a5 import blade as elevated_blade
        blade = elevated_blade(s, elevation, forward)
    guide = _points(s, blade) @ chest[:3, :3].T + chest[:3, 3]
    # The acromial tip is guided by the clavicle end so it cannot float above
    # the shoulder. This overlay is a three-point guide, not a bone-length test.
    arm = s.joints[0]
    gh = skin_mats[arm, :3, :3] @ rig.joint_positions[arm] + skin_mats[arm, :3, 3]
    tip = (
        np.array([-0.022 * s.sign, 0.020 - 0.025 * elevation / np.pi, -0.013]) * s.scale
    )
    guide[0] = gh + chest[:3, :3] @ tip
    return guide


def redistribute(rig, skin, weights):
    """Transfer within the active support, after the top-k operation."""
    chest = skin[rig.name_to_index()["spine_3"]]
    out = weights
    for side in rig.shoulder_a4:
        angle, _ = _elevation(side, skin, chest)
        gain = _ease((np.degrees(angle) - 105.0) / 60.0)
        if gain == 0.0:
            continue
        if out is weights:
            out = weights.copy()
        arm, _, cap, twist, _ = side.joints
        c = side.cap
        dest = np.where(weights[twist, c] > 0.0, twist, arm)
        delta = weights[cap, c] * side.transfer * gain * (weights[dest, c] > 0.0)
        out[cap, c] -= delta
        out[dest, c] += delta
    return out


def _fold_release(out, s, R, strength, clearance):
    # The anterior fold and the inner arm approach one another at low angles.
    # Follow native connectivity only. Never average across a contact.
    x = out[s.band].copy()
    x += (clearance * s.scale * s.sign * s.glide[:, None]) * R[:, 0]
    for _ in range(9):
        x += (0.62 * strength) * s.fold[:, None] * (s.average @ x - x)
    out[s.band] = x


def apply_shoulder_a4(q, rig, skin, *, inspection=None):
    """Evaluate from the current A-3 result, never from the last animation frame."""
    chest = skin[rig.name_to_index()["spine_3"]]
    R, b = chest[:3, :3], chest[:3, 3]
    out = q
    for s in rig.shoulder_a4:
        angle, forward = _elevation(s, skin, chest)
        activation = _ease((np.degrees(angle - s.elev0) - 0.2) / 35.0)
        deg = np.degrees(angle)
        # For arbitrary animation clips, correct forward-elevation bunching
        # only when the shaft is measurably ahead of its bind direction.
        release = (
            _ease((deg - 65.0) / 22.0)
            * (1.0 - _ease((deg - 127.0) / 24.0))
            * _ease((forward - 0.13) / 0.35)
        )
        gap = 0.0
        if inspection is not None:
            target, plane = inspection
            # The explicit bilateral sweep includes a relaxed lowered pose.
            # Keep other motion clips and their authored contacts untouched.
            if plane == "abduction":
                release = 1.0 - _ease(target / 24.0)
                gap = 0.030 * release
            else:
                release = 1.0 - _ease((target - 127.0) / 24.0)
                gap = 0.030 * (1.0 - _ease((target - 37.0) / 71.0))
        if release > 0.0:
            if out is q:
                out = q.copy()
            _fold_release(out, s, R, release, gap)
        if activation == 0.0:
            continue
        if out is q:
            out = q.copy()
        before = _frame(s, s.elev0, 0.0)
        now = _frame(s, angle, forward)
        if rig.shoulder_a5 is not None:
            from .shoulder_a5 import blade
            now = blade(s, angle, forward)
        current = (out[s.back] - b) @ R
        target = now[0] + (s.rest - before[0]) @ before[1] @ now[1].T
        # Bounded residual rather than applying the full shoulder rotation twice.
        residual = target - current
        limit = 0.036 * s.scale
        residual /= np.sqrt(1.0 + np.sum(residual**2, axis=1, keepdims=True) / limit**2)
        out[s.back] += ((0.23 * activation * s.slip[:, None]) * residual) @ R.T
        gain = _ease((np.degrees(angle) - 86.0) / 74.0)
        if gain > 0.0:
            x = out[s.band].copy()
            start = x.copy()
            # Tapered diffusion with a smaller reverse pass for volume retention.
            for _ in range(10):
                x += 0.54 * s.fair[:, None] * (s.average @ x - x)
                x -= 0.18 * s.fair[:, None] * (s.average @ x - x)
            out[s.band] += gain * (x - start)
    return out


def evaluate_shoulder_pose(
    vertices, rig, rules, degrees, plane="abduction", forearm="neutral", k=8
):
    """Canonical bilateral inspection sweep. Return posed vertices and markers."""
    from .pose_library import build_shoulder_a4_pose
    from .kinematics import build_bind_matrices, resolve_local_rotations, lbs_deform
    from .anatomical_corrective import evaluate_corrective_transforms

    if rig.shoulder_a4 is None:
        raise ValueError("Build an A-4 rig first")
    pose = build_shoulder_a4_pose(rig, degrees, plane, forearm)
    rot, trans = evaluate_corrective_transforms(pose, rules, auto_clavicle=False)
    world = resolve_local_rotations(rig, rot, local_translations_m=trans)[0]
    ibm = build_bind_matrices(rig)[1]
    q = lbs_deform(
        vertices,
        rig,
        world,
        IBM=ibm,
        max_influences=k,
        shoulder_inspection=(float(degrees), plane),
    )
    return q, blade_landmarks(rig, world @ ibm)
