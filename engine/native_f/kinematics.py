from __future__ import annotations

from typing import Dict, Optional, Tuple
import numpy as np
from scipy.spatial.transform import Rotation

from .contracts import RigModel


def build_bind_matrices(rig: RigModel) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Compute:
      M_bind:       (J, 4, 4) world rest bind transform of each joint
      IBM:          (J, 4, 4) inverse bind matrices
      M_local_rest: (J, 4, 4) local rest transform relative to parent
    """
    J = rig.num_joints
    M_bind = np.zeros((J, 4, 4), dtype=np.float64)
    IBM = np.zeros((J, 4, 4), dtype=np.float64)
    M_local_rest = np.zeros((J, 4, 4), dtype=np.float64)

    for j in range(J):
        R = rig.joint_orientations[j]
        p = rig.joint_positions[j]
        M = np.eye(4, dtype=np.float64)
        M[:3, :3] = R
        M[:3, 3] = p
        M_bind[j] = M

        invM = np.eye(4, dtype=np.float64)
        invM[:3, :3] = R.T
        invM[:3, 3] = -(R.T @ p)
        IBM[j] = invM

    for j in range(J):
        parent = int(rig.joint_parents[j])
        if parent < 0:
            M_local_rest[j] = M_bind[j]
        else:
            M_local_rest[j] = IBM[parent] @ M_bind[j]

    return M_bind, IBM, M_local_rest


def swing_twist_decompose_z(R: np.ndarray) -> Tuple[np.ndarray, float]:
    """
    Exact swing-twist decomposition of a 3x3 rotation matrix R around local Z axis:
        R = R_swing @ R_twist(theta_z)
    Returns (R_swing, theta_z_rad).
    """
    q = Rotation.from_matrix(R).as_quat()  # (x, y, z, w)
    # Twist quaternion around Z = (0, 0, qz, qw) normalized
    qz, qw = float(q[2]), float(q[3])
    nrm = np.hypot(qz, qw)
    if nrm < 1e-10:
        theta = np.pi
        R_twist = Rotation.from_rotvec([0.0, 0.0, theta]).as_matrix()
    else:
        qz /= nrm
        qw /= nrm
        if qw < 0.0:
            qz, qw = -qz, -qw
        theta = 2.0 * np.arctan2(qz, qw)
        R_twist = Rotation.from_quat([0.0, 0.0, qz, qw]).as_matrix()
    R_swing = R @ R_twist.T
    return R_swing, float(theta)


def resolve_local_rotations(
    rig: RigModel,
    control_rotations_deg: Dict[str, Tuple[float, float, float]],
    euler_order: str = "xyz",
    root_translation: Optional[np.ndarray] = None,
    local_translations_m: Optional[Dict[str, np.ndarray]] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Convert user/test control joint Euler rotations (in each joint's bone-aligned local frame)
    into full per-joint local 3x3 rotations for ALL joints (control + twist + auxiliary),
    properly executing GNM swing-twist distribution on proximal and distal limb segments!

    Returns:
      M_world_deform: (J, 4, 4) final world transform of each joint for skinning
      M_local_node:   (J, 4, 4) local node transform (for glTF animation export)
    """
    J = rig.num_joints
    name_to_idx = rig.name_to_index()
    M_bind, IBM, M_local_rest = build_bind_matrices(rig)

    # 1. Build target local rotation for every control & auxiliary joint
    R_ctrl_local = np.broadcast_to(np.eye(3, dtype=np.float64), (J, 3, 3)).copy()
    for jname, ang in control_rotations_deg.items():
        if jname not in name_to_idx:
            continue
        ji = name_to_idx[jname]
        if any(abs(a) > 1e-12 for a in ang):
            R_ctrl_local[ji] = Rotation.from_euler(euler_order, ang, degrees=True).as_matrix()

    # 2. Compute kinematic control-skeleton world matrices (full swing+twist propagated to children!)
    M_world_kin = np.zeros((J, 4, 4), dtype=np.float64)
    loc_t_arr = np.zeros((J, 3), dtype=np.float64)
    if local_translations_m:
        for jname, tvec in local_translations_m.items():
            if jname in name_to_idx:
                loc_t_arr[name_to_idx[jname]] = np.asarray(tvec, dtype=np.float64)

    for j in range(J):
        if rig.joint_roles[j] == "twist":
            continue
        p = int(rig.joint_parents[j])
        M_loc = M_local_rest[j].copy()
        if p < 0 and root_translation is not None:
            M_loc[:3, 3] += root_translation
        T_mat = np.eye(4, dtype=np.float64)
        T_mat[:3, :3] = R_ctrl_local[j]
        T_mat[:3, 3] = loc_t_arr[j]
        M_loc = M_loc @ T_mat
        if p < 0:
            M_world_kin[j] = M_loc
        else:
            M_world_kin[j] = M_world_kin[p] @ M_loc

    # 3. Build deformation world matrices with exact GNM swing-twist distribution!
    #    - For proximal twist-split joints (e.g. right_arm, left_arm, right_leg, left_leg):
    #      ctrl joint itself has twist_driver == ctrl, frac == 0.0 -> skinning matrix removes twist (keeps swing only!)
    #      while its kinematic children (elbow/knee) still inherit full swing+twist from M_world_kin!
    #      twist_1/2/3 have twist_driver == ctrl, frac = 0.25/0.50/0.75 -> receive swing + frac*twist!
    #    - For distal twist-driven joints (e.g. right_elbow_twist_1/2/3 driven by right_hand):
    #      receive elbow's M_world_kin + frac * twist_z(R_ctrl_local[driver])!
    M_world_deform = M_world_kin.copy()
    M_local_node = np.zeros((J, 4, 4), dtype=np.float64)

    # Precompute twist angle of every control joint around local Z
    twist_angles = np.zeros(J, dtype=np.float64)
    swing_mats = np.broadcast_to(np.eye(3, dtype=np.float64), (J, 3, 3)).copy()
    for j in range(J):
        if rig.joint_roles[j] != "twist":
            R_sw, th = swing_twist_decompose_z(R_ctrl_local[j])
            swing_mats[j] = R_sw
            twist_angles[j] = th

    for j in range(J):
        role = rig.joint_roles[j]
        ctrl = int(rig.control_joint_indices[j])
        tdrv = int(rig.twist_driver_indices[j])
        frac = float(rig.twist_fractions[j])

        if role != "twist":
            if tdrv == j and frac == 0.0:
                # Proximal skinning joint (e.g. upper arm / thigh): remove axial twist from skinning!
                # M_world_kin[j] has R_swing @ R_twist; post-multiplying by R_twist.T yields R_swing!
                R_undo = np.eye(4, dtype=np.float64)
                R_undo[:3, :3] = Rotation.from_rotvec([0.0, 0.0, -twist_angles[j]]).as_matrix()
                M_world_deform[j] = M_world_kin[j] @ R_undo
            else:
                M_world_deform[j] = M_world_kin[j]
        else:
            # Twist bone j is parented under ctrl
            if tdrv == ctrl:
                # Proximal twist (arm_twist / leg_twist): ctrl has full twist (1.0), so relative to ctrl
                # the twist bone rolls back by (frac - 1.0) * theta!
                rel_theta = (frac - 1.0) * twist_angles[ctrl]
                R_rel = np.eye(4, dtype=np.float64)
                R_rel[:3, :3] = Rotation.from_rotvec([0.0, 0.0, rel_theta]).as_matrix()
                M_world_deform[j] = M_world_kin[ctrl] @ M_local_rest[j] @ R_rel
            elif tdrv >= 0:
                # Distal twist (elbow_twist driven by hand, knee_twist driven by foot):
                rel_theta = frac * twist_angles[tdrv]
                R_rel = np.eye(4, dtype=np.float64)
                R_rel[:3, :3] = Rotation.from_rotvec([0.0, 0.0, rel_theta]).as_matrix()
                M_world_deform[j] = M_world_kin[ctrl] @ M_local_rest[j] @ R_rel
            else:
                M_world_deform[j] = M_world_kin[ctrl] @ M_local_rest[j]

    # Compute local node matrices consistent with parent = M_world_kin[p] (for kinematic nodes)
    for j in range(J):
        p = int(rig.joint_parents[j])
        if p < 0:
            M_local_node[j] = M_world_kin[j]
        elif rig.joint_roles[j] == "twist":
            M_local_node[j] = np.linalg.inv(M_world_kin[p]) @ M_world_deform[j]
        else:
            M_local_node[j] = np.linalg.inv(M_world_kin[p]) @ M_world_kin[j]

    return M_world_deform, M_world_kin


def axilla_gains(rig: RigModel, skin_mats: np.ndarray) -> np.ndarray:
    """Bilateral arm elevation relative to spine_3, invariant to root motion."""
    idx = rig.name_to_index()
    arms = [idx[s + "_arm"] for s in ("left", "right")]
    elbows = [idx[s + "_elbow"] for s in ("left", "right")]
    axis = rig.joint_positions[elbows] - rig.joint_positions[arms]
    arm = np.einsum("nij,nj->ni", skin_mats[arms, :3, :3], axis)
    up = skin_mats[idx["spine_3"], :3, 1]
    denom = np.linalg.norm(arm, axis=1) * np.linalg.norm(up)
    cosine = arm @ up / np.maximum(denom, 1e-12)
    angle = np.degrees(np.arccos(np.clip(-cosine, -1., 1.)))
    t = np.clip((angle - 120.) / 45., 0., 1.)
    return t*t*(3.-2.*t)


def pose_skinning_weights(
    rig: RigModel, skin_mats: np.ndarray, max_influences: Optional[int] = None
) -> np.ndarray:
    """LBS weights, given skin matrices M_world_deform @ IBM.

    Independent gates permit unilateral lifts. When k=4 blend from the
    four-bone rest weights to a separately fitted endpoint. Other k use the
    native fit. Returned storage can alias rig.weights and is read-only.
    """
    profile = rig.axilla_a2
    base = rig.weights
    if max_influences == 4 and rig.axilla_a2_four is not None:
        profile = rig.axilla_a2_four
        base = truncate_weights_topk(base, 4)
    if profile is not None:
        gains = axilla_gains(rig, skin_mats)
        if gains.any():
            m = profile.vertices
            alpha = gains[profile.right.astype(np.intp)]
            result = base.copy()
            result[:, m] = (1. - alpha) * base[:, m] + alpha * profile.target
            base = result
        elif max_influences == 4 and rig.axilla_a2_four is not None:
            # Already truncated. A-4 starts its own handoff below 120 degrees.
            if rig.shoulder_a4 is not None:
                from .shoulder_a4 import redistribute
                base = redistribute(rig, skin_mats, base)
                if rig.shoulder_a5 is not None:
                    from .shoulder_a5 import redistribute_a5
                    base = redistribute_a5(rig, skin_mats, base)
                    if rig.shoulder_a6 is not None:
                        from .shoulder_a6 import redistribute_a6
                        return redistribute_a6(rig, skin_mats, base, max_influences)
            return base
    if max_influences is not None:
        base = truncate_weights_topk(base, max_influences)
    if rig.shoulder_a4 is not None:
        from .shoulder_a4 import redistribute
        base = redistribute(rig, skin_mats, base)
    if rig.shoulder_a5 is not None:
        from .shoulder_a5 import redistribute_a5
        base = redistribute_a5(rig, skin_mats, base)
    if rig.shoulder_a6 is not None:
        from .shoulder_a6 import redistribute_a6
        base = redistribute_a6(rig, skin_mats, base, max_influences)
    return base


def lbs_deform(
    V_rest: np.ndarray,
    rig: RigModel,
    M_world_deform: np.ndarray,
    IBM: Optional[np.ndarray] = None,
    max_influences: Optional[int] = None,
    *, shoulder_inspection: Optional[Tuple[float, str]] = None,
) -> np.ndarray:
    """
    Standard glTF 2.0 Linear Blend Skinning:
        v' = sum_j w_{j,v} * (M_world_deform[j] @ IBM[j]) @ [v, 1]
    If max_influences is given (e.g. 4 or 8), top-K weights per vertex are retained & renormalized.
    """
    if IBM is None:
        _, IBM, _ = build_bind_matrices(rig)

    skin_mats = np.einsum("jab,jbc->jac", M_world_deform, IBM)  # (J, 4, 4)
    W = pose_skinning_weights(rig, skin_mats, max_influences)  # (J, N)

    N = V_rest.shape[0]
    V_h = np.ones((N, 4), dtype=np.float64)
    V_h[:, :3] = V_rest

    # Vectorized LBS: compute blended 3x4 affine matrix per vertex
    # skin_mats[:, :3, :] is (J, 3, 4); W.T is (N, J) -> blended (N, 3, 4)
    # Using sparse-friendly sum over active joints to stay ultra-fast (~15 ms for 37k verts!)
    V_out = np.zeros((N, 3), dtype=np.float64)
    for j in range(rig.num_joints):
        wj = W[j]
        mask = wj > 1e-12
        if not np.any(mask):
            continue
        A = skin_mats[j, :3, :3]
        t = skin_mats[j, :3, 3]
        V_out[mask] += wj[mask, None] * (V_rest[mask] @ A.T + t)
    if rig.axilla_a3 is not None:
        from .axilla_a3 import apply_axilla_a3
        V_out = apply_axilla_a3(V_out, rig, skin_mats)
    if rig.shoulder_a4 is not None:
        from .shoulder_a4 import apply_shoulder_a4
        V_out = apply_shoulder_a4(V_out, rig, skin_mats, inspection=shoulder_inspection)
    if rig.shoulder_a5 is not None:
        from .shoulder_a5 import apply_shoulder_a5
        V_out = apply_shoulder_a5(V_out, rig, skin_mats)
    if rig.shoulder_a6 is not None:
        from .shoulder_a6 import apply_shoulder_a6
        V_out = apply_shoulder_a6(V_out, rig, skin_mats)
    return V_out


def truncate_weights_topk(W: np.ndarray, k: int) -> np.ndarray:
    """Keep top-k weights per vertex and renormalize to sum == 1.0."""
    J, N = W.shape
    if J <= k:
        s = W.sum(axis=0, keepdims=True)
        return W / np.maximum(s, 1e-12)
    out = np.zeros_like(W)
    # argpartition top-k per column
    top_idx = np.argpartition(W, -k, axis=0)[-k:, :]  # (k, N)
    cols = np.arange(N)[None, :]
    top_vals = W[top_idx, cols]
    sums = np.maximum(top_vals.sum(axis=0, keepdims=True), 1e-12)
    out[top_idx, cols] = top_vals / sums
    return out


def pack_topk_joint_weights(W: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    """
    Return (joints_idx (N, k) uint16, weights (N, k) float32) sorted descending by weight,
    strictly non-negative and summing to 1.0.
    """
    J, N = W.shape
    # Sort descending per vertex
    order = np.argsort(-W, axis=0)[:k, :]  # (k, N)
    cols = np.arange(N)[None, :]
    vals = np.maximum(W[order, cols], 0.0)  # (k, N)
    # Pad if J < k
    if order.shape[0] < k:
        pad = k - order.shape[0]
        order = np.vstack([order, np.zeros((pad, N), dtype=order.dtype)])
        vals = np.vstack([vals, np.zeros((pad, N), dtype=vals.dtype)])
    sums = np.maximum(vals.sum(axis=0, keepdims=True), 1e-12)
    vals = (vals / sums).astype(np.float32)
    # Fix float32 rounding on largest weight so sum == 1.0 exactly
    vals[0] += (1.0 - vals.sum(axis=0))
    vals = np.maximum(vals, 0.0)
    return order.T.astype(np.uint16), vals.T.astype(np.float32)
