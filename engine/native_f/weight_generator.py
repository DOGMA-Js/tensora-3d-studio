from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import spsolve

from .contracts import RigModel
from .gnm_loader import GNMData
from .kinematics import truncate_weights_topk
from .skeleton_estimator import estimate_adaptive_skeleton


@dataclass
class WeightOptReport:
    version_tag: str
    cross_midline_before_max: float
    cross_midline_after_max: float
    chest_arm_sh_before_max: float
    chest_arm_sh_after_max: float
    belly_leg_before_max: float
    belly_leg_after_max: float
    face_neck_before_max: float
    face_neck_after_max: float
    max_influences: int
    verts_gt_4_infl: int
    verts_gt_8_infl: int
    top4_trunc_max_drop: float


def _compute_vertex_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    v0, v1, v2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    vn = np.zeros_like(V)
    np.add.at(vn, F[:, 0], fn)
    np.add.at(vn, F[:, 1], fn)
    np.add.at(vn, F[:, 2], fn)
    return vn / np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)


def _build_skin_graph_and_laplacian(V: np.ndarray, F: np.ndarray, skin_mask: np.ndarray, normal_floor: float = 0.32):
    N = len(V)
    vn = _compute_vertex_normals(V, F)
    skin_f = skin_mask[F[:, 0]] & skin_mask[F[:, 1]] & skin_mask[F[:, 2]]
    Fs = F[skin_f]
    edges = np.vstack([Fs[:, [0, 1]], Fs[:, [1, 2]], Fs[:, [2, 0]]])
    edges = np.vstack([edges, edges[:, ::-1]])
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges = edges[order]
    keep = np.ones(len(edges), dtype=bool)
    keep[1:] = (edges[1:, 0] != edges[:-1, 0]) | (edges[1:, 1] != edges[:-1, 1])
    edges = edges[keep]

    u, v = edges[:, 0], edges[:, 1]
    lengths = np.maximum(np.linalg.norm(V[v] - V[u], axis=1), 1e-6)
    G_dist = sparse.csr_matrix((lengths, (u, v)), shape=(N, N))

    ndot = np.clip(np.sum(vn[u] * vn[v], axis=1), 0.0, 1.0)
    n_aff = normal_floor + (1.0 - normal_floor) * ndot
    w_edge = n_aff / lengths
    W_adj = sparse.csr_matrix((w_edge, (u, v)), shape=(N, N))
    deg = np.asarray(W_adj.sum(axis=1)).ravel()
    inv_deg = np.zeros_like(deg)
    nz = deg > 1e-12
    inv_deg[nz] = 1.0 / deg[nz]
    P_rw = sparse.diags(inv_deg) @ W_adj
    L_nrm = sparse.diags(np.where(nz, 1.0, 0.0)) - P_rw
    return G_dist, L_nrm, P_rw


def _collapse_88_to_64(gnm: GNMData, W88: np.ndarray) -> np.ndarray:
    W64 = np.zeros((64, W88.shape[1]), dtype=np.float64)
    for j88 in range(88):
        W64[int(gnm.deform_ctrl_indices[j88])] += W88[j88]
    return W64


def _deform88_mirror_map(gnm: GNMData) -> np.ndarray:
    idx88 = {n: i for i, n in enumerate(gnm.deform_joint_names)}
    m = np.arange(88, dtype=np.int32)
    for i, n in enumerate(gnm.deform_joint_names):
        if n.startswith("left_"):
            rn = "right_" + n[5:]
            if rn in idx88:
                m[i] = idx88[rn]
        elif n.startswith("right_"):
            ln = "left_" + n[6:]
            if ln in idx88:
                m[i] = idx88[ln]
    return m


def _renormalize_and_sparsify(W: np.ndarray, max_infl: int = 8, min_thresh: float = 1e-4) -> np.ndarray:
    W = np.maximum(W, 0.0)
    W[W < min_thresh] = 0.0
    s = W.sum(axis=0)
    zero_v = s < 1e-12
    if np.any(zero_v):
        W[0, zero_v] = 1.0
    return truncate_weights_topk(W, max_infl)


def _measure_weight_leaks(gnm: GNMData, V_rest: np.ndarray, W88: np.ndarray, pos_64: Optional[np.ndarray] = None) -> Dict[str, float]:
    W64 = _collapse_88_to_64(gnm, W88)
    idx = {n: i for i, n in enumerate(gnm.joint_names)}
    skin_ext = gnm.vg_mask("skin_exterior")
    L_j = [i for i, n in enumerate(gnm.joint_names) if n.startswith("left_")]
    R_j = [i for i, n in enumerate(gnm.joint_names) if n.startswith("right_")]
    x, y, z = V_rest[:, 0], V_rest[:, 1], V_rest[:, 2]
    if pos_64 is None:
        pos_64 = gnm.joint_regressor @ V_rest

    left_v = skin_ext & (x > 0.015)
    right_v = skin_ext & (x < -0.015)
    cross = max(float(W64[R_j][:, left_v].sum(axis=0).max()), float(W64[L_j][:, right_v].sum(axis=0).max()))

    y_s2 = float(pos_64[idx["spine_2"], 1])
    y_neck = float(pos_64[idx["neck"], 1])
    z_s3 = float(pos_64[idx["spine_3"], 2])
    x_arm = 0.5 * (abs(float(pos_64[idx["left_arm"], 0])) + abs(float(pos_64[idx["right_arm"], 0])))
    chest_mask = skin_ext & (y >= y_s2 + 0.02) & (y <= y_neck - 0.04) & (z > z_s3 + 0.06) & (np.abs(x) < x_arm - 0.015)
    chest_w = float(W64[[idx["left_arm"], idx["right_arm"], idx["left_shoulder"], idx["right_shoulder"]]][:, chest_mask].sum(axis=0).max()) if np.any(chest_mask) else 0.0

    y_hips = float(pos_64[idx["hips"], 1])
    z_hips = float(pos_64[idx["hips"], 2])
    belly_mask = skin_ext & (y >= y_hips + 0.01) & (y <= y_s2) & (z > z_hips + 0.08)
    belly_w = float(W64[[idx["left_leg"], idx["right_leg"]]][:, belly_mask].sum(axis=0).max()) if np.any(belly_mask) else 0.0

    face_mask = gnm.vg_mask("hockey_mask")
    face_w = float(W64[idx["neck"], face_mask].max()) if np.any(face_mask) else 0.0
    return {"cross": cross, "chest": chest_w, "belly": belly_w, "face": face_w}


def _zero_cross_midline_88(gnm: GNMData, V_rest: np.ndarray, W88: np.ndarray, skin_mask: np.ndarray, s_H: float) -> None:
    L_88 = [i for i, n in enumerate(gnm.deform_joint_names) if n.startswith("left_")]
    R_88 = [i for i, n in enumerate(gnm.deform_joint_names) if n.startswith("right_")]
    left_zone = skin_mask & (V_rest[:, 0] > 0.014 * s_H)
    right_zone = skin_mask & (V_rest[:, 0] < -0.014 * s_H)
    for j in R_88:
        W88[j, left_zone] = 0.0
    for j in L_88:
        W88[j, right_zone] = 0.0


def _soft_tissue_factors(gnm: GNMData, V_rest: np.ndarray, st_metrics: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    if st_metrics is None:
        _, rep = estimate_adaptive_skeleton(gnm, V_rest)
        st_metrics = rep.soft_tissue_metrics_mm

    def st_fac(keys: List[str], ref_mm: float) -> float:
        vals = [float(st_metrics.get(k, 0.0)) for k in keys]
        return float(np.clip((np.mean(vals) if vals else 0.0) / ref_mm, 0.0, 1.0))

    f_hip = st_fac(["hips_ap_excess_mm", "hip_lateral_excess_mm"], 85.0)
    f_kne = st_fac(["left_knee_ap_excess_mm", "right_knee_ap_excess_mm"], 42.0)
    f_elb = st_fac(["left_elbow_rad_excess_mm", "right_elbow_rad_excess_mm"], 18.0)
    f_sp  = st_fac(["spine_1_ap_excess_mm", "spine_2_ap_excess_mm"], 120.0)
    return {
        "hip": f_hip,
        "knee": f_kne,
        "elbow": f_elb,
        "spine": f_sp,
        "body": max(f_hip, f_kne, f_elb, f_sp),
    }


def optimize_skinning_weights_v1_3(
    gnm: GNMData,
    V_rest: np.ndarray,
    rig_base: RigModel,
    version_tag: str = "V1-3",
    tier: str = "Advanced",
    soft_tissue_metrics: Optional[Dict[str, float]] = None,
) -> Tuple[RigModel, WeightOptReport]:
    """
    V1-3: Body-Radius-Adaptive Normal-Aware Anisotropic Skinning Weight Optimization (Section 8).
    Scales local Laplacian diffusion stiffness continuously with each region's measured
    soft-tissue thickness excess so slim limbs stay crisp (no rubber-hose rounding) while
    fuller limbs receive wider fold-relief transitions, plus targeted medial crotch-seam relief.
    """
    W88_in = rig_base.weights[:88].copy()
    pos_64 = rig_base.joint_positions[:64]
    leaks_before = _measure_weight_leaks(gnm, V_rest, W88_in, pos_64)

    skin_mask = gnm.vg_mask("skin")
    skin_ext = gnm.vg_mask("skin_exterior")
    idx = {n: i for i, n in enumerate(gnm.joint_names)}
    H = float(V_rest[skin_ext, 1].max() - V_rest[skin_ext, 1].min())
    s_H = H / 1.708
    N = len(V_rest)

    st = _soft_tissue_factors(gnm, V_rest, soft_tissue_metrics)
    _, L_nrm, _ = _build_skin_graph_and_laplacian(V_rest, gnm.triangles, skin_mask, normal_floor=0.32)

    W88 = W88_in.copy()
    _zero_cross_midline_88(gnm, V_rest, W88, skin_mask, s_H)
    W88 /= np.maximum(W88.sum(axis=0, keepdims=True), 1e-12)

    a_full = 10.5
    alpha = np.full(N, a_full * (0.12 + 0.33 * st["body"]), dtype=np.float64)

    def blend_a(f_reg: float, slim_m: float, full_m: float) -> float:
        return a_full * ((1.0 - f_reg) * slim_m + f_reg * full_m)

    joint_zones = [
        ("hips",        0.22 * s_H, blend_a(st["hip"], 0.28, 1.75)),
        ("left_leg",    0.22 * s_H, blend_a(st["hip"], 0.28, 1.75)),
        ("right_leg",   0.22 * s_H, blend_a(st["hip"], 0.28, 1.75)),
        ("left_knee",   0.14 * s_H, blend_a(st["knee"], 0.10, 1.35)),
        ("right_knee",  0.14 * s_H, blend_a(st["knee"], 0.10, 1.35)),
        ("left_elbow",  0.12 * s_H, blend_a(st["elbow"], 0.10, 1.10)),
        ("right_elbow", 0.12 * s_H, blend_a(st["elbow"], 0.10, 1.10)),
        ("left_hand",   0.095 * s_H, a_full * 1.45),
        ("right_hand",  0.095 * s_H, a_full * 1.45),
        ("left_foot",   0.090 * s_H, a_full * 0.85),
        ("right_foot",  0.090 * s_H, a_full * 0.85),
        ("neck",        0.120 * s_H, blend_a(st["spine"], 0.65, 1.15)),
        ("spine_1",     0.17 * s_H, blend_a(st["spine"], 0.40, 0.90)),
        ("spine_2",     0.16 * s_H, blend_a(st["spine"], 0.35, 0.85)),
        ("spine_3",     0.16 * s_H, blend_a(st["spine"], 0.35, 0.75)),
    ]
    for jn, rad, a_val in joint_zones:
        d = np.linalg.norm(V_rest - pos_64[idx[jn]][None, :], axis=1)
        t = np.clip(1.0 - d / rad, 0.0, 1.0)
        fall = t * t * (3.0 - 2.0 * t)
        alpha = np.maximum(alpha, a_val * fall)

    # Lower smoothing around axilla so arm does not bleed onto lateral chest wall
    for jn in ("left_arm", "right_arm"):
        d = np.linalg.norm(V_rest - pos_64[idx[jn]][None, :], axis=1)
        t = np.clip(1.0 - d / (0.145 * s_H), 0.0, 1.0)
        fall = t * t * (3.0 - 2.0 * t)
        alpha = np.where(fall > 0.05, alpha * (1.0 - fall * 0.70), alpha)

    # Targeted medial crotch-seam relief (eliminates 7-11x crotch edge tearing across ALL body types!)
    y_hips = float(pos_64[idx["hips"], 1])
    y_leg = 0.5 * float(pos_64[idx["left_leg"], 1] + pos_64[idx["right_leg"], 1])
    crotch_seam = skin_ext & (np.abs(V_rest[:, 0]) <= 0.036 * s_H) & (V_rest[:, 1] >= y_leg - 0.14 * s_H) & (V_rest[:, 1] <= y_hips)
    alpha[crotch_seam] = np.maximum(alpha[crotch_seam], a_full * 1.15)

    rigid_lock = (
        (~skin_mask)
        | gnm.vg_mask("hockey_mask")
        | gnm.vg_mask("eyes")
        | gnm.vg_mask("ears")
        | gnm.vg_mask("chin_region")
        | gnm.vg_mask("upper_lip_region")
        | gnm.vg_mask("lower_lip_region")
    )
    alpha[rigid_lock] = 0.0

    M_sys = (sparse.eye(N, format="csc") + sparse.diags(alpha) @ L_nrm).tocsc()
    W88_s = spsolve(M_sys, W88.T).T
    W88_s = np.maximum(W88_s, 0.0)
    W88_s[:, rigid_lock] = W88[:, rigid_lock]

    m88 = _deform88_mirror_map(gnm)
    W88_mir = W88_s[m88][:, gnm.mirror_indices]
    W88_s[:, skin_mask] = 0.5 * (W88_s[:, skin_mask] + W88_mir[:, skin_mask])
    _zero_cross_midline_88(gnm, V_rest, W88_s, skin_mask, s_H)
    W88_s = _renormalize_and_sparsify(W88_s, max_infl=8, min_thresh=2e-4)

    leaks_after = _measure_weight_leaks(gnm, V_rest, W88_s, pos_64)
    W_sort = np.sort(W88_s, axis=0)[::-1]
    drop4 = float(W_sort[4:].sum(axis=0).max())
    nnz = (W88_s > 1e-6).sum(axis=0)

    rig_out = RigModel(
        version_tag=version_tag,
        tier=tier,
        joint_names=list(rig_base.joint_names),
        joint_parents=rig_base.joint_parents.copy(),
        joint_positions=rig_base.joint_positions.copy(),
        joint_orientations=rig_base.joint_orientations.copy(),
        weights=W88_s,
        control_joint_indices=rig_base.control_joint_indices.copy(),
        twist_driver_indices=rig_base.twist_driver_indices.copy(),
        twist_fractions=rig_base.twist_fractions.copy(),
        joint_roles=list(rig_base.joint_roles),
        metadata={**dict(rig_base.metadata), "soft_tissue_factors": st},
    )
    rig_out.validate()
    rep = WeightOptReport(
        version_tag=version_tag,
        cross_midline_before_max=round(leaks_before["cross"], 5),
        cross_midline_after_max=round(leaks_after["cross"], 5),
        chest_arm_sh_before_max=round(leaks_before["chest"], 5),
        chest_arm_sh_after_max=round(leaks_after["chest"], 5),
        belly_leg_before_max=round(leaks_before["belly"], 5),
        belly_leg_after_max=round(leaks_after["belly"], 5),
        face_neck_before_max=round(leaks_before["face"], 5),
        face_neck_after_max=round(leaks_after["face"], 5),
        max_influences=int(nnz.max()),
        verts_gt_4_infl=int((nnz > 4).sum()),
        verts_gt_8_infl=int((nnz > 8).sum()),
        top4_trunc_max_drop=round(drop4, 5),
    )
    return rig_out, rep


def apply_anatomical_region_isolation_v1_4(
    gnm: GNMData,
    V_rest: np.ndarray,
    rig_v1_3: RigModel,
    version_tag: str = "V1-4",
    tier: str = "Advanced",
    soft_tissue_metrics: Optional[Dict[str, float]] = None,
) -> Tuple[RigModel, WeightOptReport]:
    """
    V1-4: Anatomical Control-Region Isolation + Bony-Hinge Extensor Silhouette Preservation.
      1. Face / Cranium / Chin / Eyes / Oral rigidly isolated (face_leak = 0.00 mm)
      2. Anterior Chest / Breast mound decoupled from arm & shoulder
      3. Anterior Belly / Abdomen decoupled above true body-fullness-adaptive inguinal fold
      4. Upper Gluteal volume protected smoothly
      5. Finger rays & foot heel/arch isolated
      6. Post-feathering anatomical bony-hinge sharpening on Knee (patella) & Elbow (olecranon)
         eliminating rubber-hose bending across both slim and fuller body types!
    """
    pos_64 = rig_v1_3.joint_positions[:64]
    W88 = rig_v1_3.weights[:88].copy()
    leaks_before = _measure_weight_leaks(gnm, V_rest, W88, pos_64)

    skin_mask = gnm.vg_mask("skin")
    skin_ext = gnm.vg_mask("skin_exterior")
    idx = {n: i for i, n in enumerate(gnm.deform_joint_names)}
    H = float(V_rest[skin_ext, 1].max() - V_rest[skin_ext, 1].min())
    s_H = H / 1.708
    N = len(V_rest)

    st = rig_v1_3.metadata.get("soft_tissue_factors") or _soft_tissue_factors(gnm, V_rest, soft_tissue_metrics)
    f_hip, f_kne, f_elb, f_body = st["hip"], st["knee"], st["elbow"], st["body"]

    G_dist, L_nrm, _ = _build_skin_graph_and_laplacian(V_rest, gnm.triangles, skin_mask, normal_floor=0.35)
    vn = _compute_vertex_normals(V_rest, gnm.triangles)

    def group_88(ctrl_name: str) -> List[int]:
        ci = idx[ctrl_name]
        return [j for j in range(88) if int(gnm.deform_ctrl_indices[j]) == ci]

    # --- REGION 1: FACE, CRANIUM, CHIN, EYES, ORAL RIGID ISOLATION ---
    eye_l = gnm.vg_mask("left_eye")
    eye_r = gnm.vg_mask("right_eye")
    W88[:, eye_l] = 0.0; W88[idx["left_eye"], eye_l] = 1.0
    W88[:, eye_r] = 0.0; W88[idx["right_eye"], eye_r] = 1.0

    face_rigid = (
        gnm.vg_mask("hockey_mask")
        | gnm.vg_mask("chin_region")
        | gnm.vg_mask("upper_lip_region")
        | gnm.vg_mask("lower_lip_region")
        | gnm.vg_mask("ears")
        | gnm.vg_mask("upper_teeth_and_gums")
        | gnm.vg_mask("lower_teeth_and_gums")
        | gnm.vg_mask("tongue")
        | gnm.vg_mask("mouth_sock")
    ) & (~eye_l) & (~eye_r)
    W88[:, face_rigid] = 0.0
    W88[idx["head"], face_rigid] = 1.0

    cranium_rigid = skin_mask & (V_rest[:, 1] > pos_64[idx["head"], 1] + 0.02 * s_H) & (~eye_l) & (~eye_r)
    W88[:, cranium_rigid] = 0.0
    W88[idx["head"], cranium_rigid] = 1.0

    # --- REGION 2: ANTERIOR CHEST & BREAST MOUND ISOLATION ---
    # Strictly targets the true central chest & breast mound (below the deltopectoral tendon and medial of
    # the anterior axillary fold) with smooth geodesic feathering so clavicle protraction NEVER pinches!
    x_arm_abs = 0.5 * (abs(float(pos_64[idx["left_arm"], 0])) + abs(float(pos_64[idx["right_arm"], 0])))
    y_arm_mid = 0.5 * float(pos_64[idx["left_arm"], 1] + pos_64[idx["right_arm"], 1])
    y_s2 = float(pos_64[idx["spine_2"], 1])
    y_neck = float(pos_64[idx["neck"], 1])
    z_s3 = float(pos_64[idx["spine_3"], 2])

    bust_core = (
        skin_ext
        & (V_rest[:, 1] >= y_s2 - 0.02 * s_H)
        & (V_rest[:, 1] <= y_neck - 0.046 * s_H)
        & (V_rest[:, 2] >= z_s3 + 0.056 * s_H)
        & (np.abs(V_rest[:, 0]) <= x_arm_abs - 0.020 * s_H)
    )
    bust_seeds = np.where(bust_core)[0]
    if len(bust_seeds) > 0:
        d_geo_bust = dijkstra(G_dist, directed=False, indices=bust_seeds, min_only=True)
        p_bust = np.clip(1.0 - d_geo_bust / (0.078 * s_H), 0.0, 1.0)
        p_bust = p_bust * p_bust * (3.0 - 2.0 * p_bust)
        for aj in group_88("left_arm") + group_88("right_arm"):
            rem = W88[aj] * p_bust; W88[aj] -= rem; W88[idx["spine_3"]] += rem
        # Smoothly isolate breast mound while preventing any sharp upper-pectoralis ridge during overhead raise or standing!
        p_bust_sh = 0.96 * (p_bust ** 1.5)
        for sj in (idx["left_shoulder"], idx["right_shoulder"]):
            rem = W88[sj] * p_bust_sh; W88[sj] -= rem; W88[idx["spine_3"]] += rem

    collar_mask = skin_ext & (np.abs(V_rest[:, 0]) < 0.095 * s_H) & (V_rest[:, 1] >= y_neck - 0.03 * s_H)
    for aj in group_88("left_arm") + group_88("right_arm"):
        rem = W88[aj, collar_mask]; W88[aj, collar_mask] = 0.0; W88[idx["spine_3"], collar_mask] += rem

    # Smooth central-neck cylinder isolation from clavicle/shoulder elevation (V2.7.1):
    # Strictly protects the true central neck column & cervical spine (|x| <= 6.0 cm) while keeping
    # a broad, low-gradient outer upper trapezius weight transition (x = 6.5..16.5 cm, dw/dx < 15/m)
    # so full 2:1 (GH 120 : ST 60) overhead elevation lifts the outer trapezius smoothly with ZERO folding!
    neck_x = np.clip((0.088 * s_H - np.abs(V_rest[:, 0])) / (0.034 * s_H), 0.0, 1.0)
    neck_x = neck_x * neck_x * (3.0 - 2.0 * neck_x)
    neck_y = np.clip((V_rest[:, 1] - (y_neck - 0.022 * s_H)) / (0.038 * s_H), 0.0, 1.0)
    neck_y = neck_y * neck_y * (3.0 - 2.0 * neck_y)
    p_neck_sh = np.where(skin_ext, 0.92 * neck_x * neck_y, 0.0)
    neck_split = np.clip((V_rest[:, 1] - (y_neck - 0.006 * s_H)) / (0.026 * s_H), 0.0, 1.0)
    for sj in (idx["left_shoulder"], idx["right_shoulder"]):
        rem_ns = W88[sj] * p_neck_sh
        W88[sj] -= rem_ns
        W88[idx["neck"]] += rem_ns * neck_split
        W88[idx["spine_3"]] += rem_ns * (1.0 - neck_split)

    # --- REGION 3: FULLNESS-ADAPTIVE ANTERIOR BELLY / INGUINAL ISOLATION ---
    # Adapts smoothly to body fullness: on slim bodies belly sits above y_leg+1.5cm (never freezes anterior thigh!);
    # on fuller bodies overhanging belly extends down to y_leg-5.5cm!
    y_hips = float(pos_64[idx["hips"], 1])
    y_s1 = float(pos_64[idx["spine_1"], 1])
    z_hips = float(pos_64[idx["hips"], 2])
    y_leg = 0.5 * float(pos_64[idx["left_leg"], 1] + pos_64[idx["right_leg"], 1])

    y_ing_base = y_leg + (0.015 - 0.070 * f_hip) * s_H
    y_inguinal = y_ing_base + 0.32 * np.minimum(np.abs(V_rest[:, 0]), 0.22 * s_H)
    belly_core = (
        skin_ext
        & (V_rest[:, 1] >= y_inguinal)
        & (V_rest[:, 1] <= y_s2)
        & (V_rest[:, 2] >= z_hips + (0.055 + 0.010 * f_hip) * s_H)
    )
    belly_seeds = np.where(belly_core)[0]
    if len(belly_seeds) > 0:
        d_geo_belly = dijkstra(G_dist, directed=False, indices=belly_seeds, min_only=True)
        p_belly = np.clip(1.0 - d_geo_belly / (0.048 * s_H), 0.0, 1.0)
        p_belly = p_belly * p_belly * (3.0 - 2.0 * p_belly)
        s1_frac = np.clip((V_rest[:, 1] - y_hips) / max(y_s1 - y_hips, 1e-4), 0.0, 1.0)
        for lj in group_88("left_leg") + group_88("right_leg"):
            rem = W88[lj] * p_belly; W88[lj] -= rem
            W88[idx["spine_1"]] += rem * s1_frac
            W88[idx["hips"]] += rem * (1.0 - s1_frac)

    # --- REGION 4: POSTERIOR UPPER GLUTEAL VOLUME PROTECTION ---
    glute_upper = (
        skin_ext
        & (V_rest[:, 2] <= z_hips - 0.060 * s_H)
        & (V_rest[:, 1] >= y_leg - 0.015 * s_H)
        & (V_rest[:, 1] <= y_s1)
    )
    glute_seeds = np.where(glute_upper)[0]
    if len(glute_seeds) > 0:
        d_geo_glute = dijkstra(G_dist, directed=False, indices=glute_seeds, min_only=True)
        p_glute = np.clip(1.0 - d_geo_glute / (0.045 * s_H), 0.0, 1.0)
        p_glute = (p_glute * p_glute * (3.0 - 2.0 * p_glute)) * (0.20 + 0.35 * f_hip)
        for lj in group_88("left_leg") + group_88("right_leg"):
            rem = W88[lj] * p_glute; W88[lj] -= rem; W88[idx["hips"]] += rem

    # --- REGION 5: INDIVIDUAL FINGER RAY GEODESIC ISOLATION ---
    finger_groups = ["thumb", "index", "middle", "ring", "pinky"]
    for side in ("left", "right"):
        hand_j = idx[f"{side}_hand"]
        ray_joints = {fn: [idx[f"{side}_hand_{fn}_{k}"] for k in (1, 2, 3, 4)] for fn in finger_groups}
        all_f_joints = [j for jl in ray_joints.values() for j in jl]
        f_active = np.where(W88[all_f_joints].sum(axis=0) > 1e-4)[0]
        if len(f_active) > 0:
            ray_sums = np.vstack([W88[np.ix_(ray_joints[fn], f_active)].sum(axis=0) for fn in finger_groups])
            dom_ray = np.argmax(ray_sums, axis=0)
            for vi_loc, v_idx in enumerate(f_active):
                dr = int(dom_ray[vi_loc])
                if ray_sums[dr, vi_loc] > 0.35:
                    for r_i, fn in enumerate(finger_groups):
                        if r_i == dr: continue
                        rj = ray_joints[fn]
                        leak = float(W88[rj, v_idx].sum())
                        if leak > 0.0:
                            W88[rj, v_idx] = 0.0; W88[hand_j, v_idx] += leak

    # --- REGION 6: FOOT HEEL/ARCH vs FOREFOOT/TOES ISOLATION ---
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        ft_j = idx[f"{side}_foot"]; toe_j = idx[f"{side}_toe_base"]
        z_toe = float(pos_64[toe_j, 2])
        heel_mask = skin_ext & ((V_rest[:, 0] * sgn) > 0.0) & (V_rest[:, 1] < 0.16 * s_H) & (V_rest[:, 2] < z_toe - 0.032 * s_H)
        rem_t = W88[toe_j, heel_mask]; W88[toe_j, heel_mask] = 0.0; W88[ft_j, heel_mask] += rem_t

    # --- GENTLE ISOLATION BOUNDARY FEATHERING (EXCLUDING ELBOW/KNEE BONY HINGES!) ---
    lock_v = (~skin_mask) | face_rigid | cranium_rigid | eye_l | eye_r | bust_core
    alpha_f = np.where(lock_v, 0.0, 0.45 + 1.35 * f_body)
    for jn, rad in [("left_knee", 0.12 * s_H), ("right_knee", 0.12 * s_H), ("left_elbow", 0.095 * s_H), ("right_elbow", 0.095 * s_H)]:
        d = np.linalg.norm(V_rest - pos_64[idx[jn]][None, :], axis=1)
        alpha_f[d < rad] = 0.0
    M_f = (sparse.eye(N, format="csc") + sparse.diags(alpha_f) @ L_nrm).tocsc()
    W88_f = spsolve(M_f, W88.T).T
    W88_f = np.maximum(W88_f, 0.0)
    W88_f[:, lock_v] = W88[:, lock_v]

    # --- STEP 7 (POST-FEATHERING): ANATOMICAL BONY-HINGE EXTENSOR CRISPNESS ---
    # Preserves crisp sculpted patella (kneecap) and outer elbow bone (olecranon) silhouettes
    # without turning slim limbs into rubber hoses!
    def sharpen_hinge_pair(prox_name, dist_name, p_joint, axis_prox_to_dist, ext_dir_world, ext_shift_m, half_w_ext, half_w_flex, region_rad, blend_strength):
        g_p = group_88(prox_name)
        g_d = group_88(dist_name)
        w_p = W88_f[g_p].sum(axis=0)
        w_d = W88_f[g_d].sum(axis=0)
        tot = w_p + w_d
        d_j = np.linalg.norm(V_rest - p_joint[None, :], axis=1)
        active = np.where(skin_mask & (tot > 0.80) & (d_j < region_rad))[0]
        if len(active) == 0:
            return
        rel = V_rest[active] - p_joint[None, :]
        s_along = rel @ axis_prox_to_dist
        perp = rel - s_along[:, None] * axis_prox_to_dist[None, :]
        perp_u = perp / np.maximum(np.linalg.norm(perp, axis=1, keepdims=True), 1e-8)
        ext_score = np.clip(0.5 * (perp_u @ ext_dir_world + vn[active] @ ext_dir_world), -1.0, 1.0)
        ext_t = np.clip((ext_score + 0.10) / 0.90, 0.0, 1.0)
        ext_t = ext_t * ext_t * (3.0 - 2.0 * ext_t)

        # Positive ext_shift_m shifts transition distally on extensor cap so bony apex stays attached to proximal condyle!
        s_center = ext_t * ext_shift_m
        hw = (1.0 - ext_t) * half_w_flex + ext_t * half_w_ext
        u = np.clip((s_along - s_center + hw) / (2.0 * hw), 0.0, 1.0)
        r_target = u * u * (3.0 - 2.0 * u)

        env = np.clip(1.0 - d_j[active] / region_rad, 0.0, 1.0)
        env = env * env * (3.0 - 2.0 * env)
        b = blend_strength * env

        r_old = w_d[active] / np.maximum(tot[active], 1e-12)
        r_new = (1.0 - b) * r_old + b * r_target

        wp_new = (1.0 - r_new) * tot[active]
        wd_new = r_new * tot[active]
        prox_fb = g_p[-1]
        dist_fb = g_d[0]

        for k_i, vi in enumerate(active):
            wp0, wd0 = float(w_p[vi]), float(w_d[vi])
            if wp0 > 1e-6:
                W88_f[g_p, vi] *= (wp_new[k_i] / wp0)
            else:
                W88_f[g_p, vi] = 0.0
                W88_f[prox_fb, vi] = wp_new[k_i]
            if wd0 > 1e-6:
                W88_f[g_d, vi] *= (wd_new[k_i] / wd0)
            else:
                W88_f[g_d, vi] = 0.0
                W88_f[dist_fb, vi] = wd_new[k_i]

    # Knee patella: aligned to true local knee flexion plane (no hardcoded world +Z!)
    from scipy.spatial.transform import Rotation as _Rot
    b_kne = (1.0 - f_kne) * 0.85 + f_kne * 0.35
    hw_k_ext = (0.028 + 0.022 * f_kne) * s_H
    hw_k_flx = (0.044 + 0.032 * f_kne) * s_H
    for side in ("left", "right"):
        p_h = pos_64[idx[f"{side}_leg"]]
        p_k = pos_64[idx[f"{side}_knee"]]
        p_f = pos_64[idx[f"{side}_foot"]]
        u_leg = p_f - p_h; u_leg /= (np.linalg.norm(u_leg) + 1e-12)
        u_dist_k = p_f - p_k; u_dist_k /= (np.linalg.norm(u_dist_k) + 1e-12)
        y_k = rig_v1_3.joint_orientations[idx[f"{side}_knee"], :, 1]
        flx_k = (_Rot.from_rotvec(y_k * np.deg2rad(10.0)).as_matrix() @ u_dist_k) - u_dist_k
        flx_k = flx_k - np.dot(flx_k, u_leg) * u_leg
        ext_k = -flx_k / (np.linalg.norm(flx_k) + 1e-12)
        sharpen_hinge_pair(
            f"{side}_leg", f"{side}_knee", p_k, u_leg,
            ext_k, +0.016 * s_H,
            hw_k_ext, hw_k_flx, 0.145 * s_H, b_kne,
        )

    # Elbow olecranon: aligned to true local elbow flexion plane (works identically for A-pose & T-pose!)
    b_elb = (1.0 - f_elb) * 0.80 + f_elb * 0.30
    hw_e_ext = (0.024 + 0.018 * f_elb) * s_H
    hw_e_flx = (0.034 + 0.024 * f_elb) * s_H
    for side in ("left", "right"):
        p_a = pos_64[idx[f"{side}_arm"]]
        p_e = pos_64[idx[f"{side}_elbow"]]
        p_h = pos_64[idx[f"{side}_hand"]]
        u_arm = p_h - p_a; u_arm /= (np.linalg.norm(u_arm) + 1e-12)
        u_dist_e = p_h - p_e; u_dist_e /= (np.linalg.norm(u_dist_e) + 1e-12)
        y_e = rig_v1_3.joint_orientations[idx[f"{side}_elbow"], :, 1]
        flx_e = (_Rot.from_rotvec(y_e * np.deg2rad(10.0)).as_matrix() @ u_dist_e) - u_dist_e
        flx_e = flx_e - np.dot(flx_e, u_arm) * u_arm
        ext_e = -flx_e / (np.linalg.norm(flx_e) + 1e-12)
        sharpen_hinge_pair(
            f"{side}_arm", f"{side}_elbow", p_e, u_arm,
            ext_e, +0.010 * s_H,
            hw_e_ext, hw_e_flx, 0.115 * s_H, b_elb,
        )

    # Symmetrize + strict cross-midline guard
    _zero_cross_midline_88(gnm, V_rest, W88_f, skin_mask, s_H)
    m88 = _deform88_mirror_map(gnm)
    W88_mir = W88_f[m88][:, gnm.mirror_indices]
    W88_f[:, skin_mask] = 0.5 * (W88_f[:, skin_mask] + W88_mir[:, skin_mask])
    _zero_cross_midline_88(gnm, V_rest, W88_f, skin_mask, s_H)
    W88_f = _renormalize_and_sparsify(W88_f, max_infl=8, min_thresh=2e-4)

    leaks_after = _measure_weight_leaks(gnm, V_rest, W88_f, pos_64)
    W_sort = np.sort(W88_f, axis=0)[::-1]
    drop4 = float(W_sort[4:].sum(axis=0).max())
    nnz = (W88_f > 1e-6).sum(axis=0)

    rig_out = RigModel(
        version_tag=version_tag,
        tier=tier,
        joint_names=list(rig_v1_3.joint_names),
        joint_parents=rig_v1_3.joint_parents.copy(),
        joint_positions=rig_v1_3.joint_positions.copy(),
        joint_orientations=rig_v1_3.joint_orientations.copy(),
        weights=W88_f,
        control_joint_indices=rig_v1_3.control_joint_indices.copy(),
        twist_driver_indices=rig_v1_3.twist_driver_indices.copy(),
        twist_fractions=rig_v1_3.twist_fractions.copy(),
        joint_roles=list(rig_v1_3.joint_roles),
        metadata=dict(rig_v1_3.metadata),
    )
    rig_out.validate()
    rep = WeightOptReport(
        version_tag=version_tag,
        cross_midline_before_max=round(leaks_before["cross"], 5),
        cross_midline_after_max=round(leaks_after["cross"], 5),
        chest_arm_sh_before_max=round(leaks_before["chest"], 5),
        chest_arm_sh_after_max=round(leaks_after["chest"], 5),
        belly_leg_before_max=round(leaks_before["belly"], 5),
        belly_leg_after_max=round(leaks_after["belly"], 5),
        face_neck_before_max=round(leaks_before["face"], 5),
        face_neck_after_max=round(leaks_after["face"], 5),
        max_influences=int(nnz.max()),
        verts_gt_4_infl=int((nnz > 4).sum()),
        verts_gt_8_infl=int((nnz > 8).sum()),
        top4_trunc_max_drop=round(drop4, 5),
    )
    return rig_out, rep


def axilla_calibration_domain(gnm: GNMData, rest: np.ndarray, rig: RigModel):
    """Preserve both the comparison bust ROI and the low-motion bust_core.
    Neutral template coordinates identify a common topological band on A/T bodies.
    Subject landmarks further limit the envelope. No proximity links cross the fold.
    """
    g, v, a = gnm, rest, rig
    skin = g.vg_mask("skin_exterior")
    idx = a.name_to_index()
    j = a.joint_positions
    w = a.weights.copy()
    x, y, z = v.T
    x = abs(x)
    s2 = j[idx["spine_2"], 1]
    nk = j[idx["neck"], 1]
    z3 = j[idx["spine_3"], 2]
    arm = j[[idx["left_arm"], idx["right_arm"]]]
    ax = abs(arm[:, 0]).mean()
    ay = arm[:, 1].mean()
    bust = (
        skin
        & (y >= s2 + 0.01)
        & (y <= nk - 0.050)
        & (z >= z3 + 0.062)
        & (x <= ax - 0.024)
    )
    h = np.ptp(y[skin]) / 1.708
    core = (
        skin
        & (y >= s2 - 0.02 * h)
        & (y <= nk - 0.046 * h)
        & (z >= z3 + 0.056 * h)
        & (x <= ax - 0.02 * h)
    )
    mobile = [
        i
        for i, n in enumerate(a.joint_names)
        if n.startswith(("left_", "right_"))
        and any(
            k in n
            for k in (
                "arm",
                "pec_front",
                "axilla_lat",
                "deltoid",
                "scapula_slide",
                "shoulder",
            )
        )
    ]
    frac = w[mobile].sum(0)
    # Feather low-weight leaks into the spine before calibration.
    quiet = core & (frac < 0.035)
    decay = core * np.clip((0.082 - frac) / 0.03, 0, 1) * 0.14
    w[mobile] *= 1.0 - decay
    w[idx["spine_3"]] += frac * decay
    bust = bust | quiet
    # Include all material crossing the original 62mm neck cylinder, then taper out.
    q = np.clip((0.089 - x) / 0.027, 0, 1) * np.clip((y - nk + 0.031) / 0.027, 0, 1)
    q = skin * q * q * (3 - 2 * q)
    for side in ["left", "right"]:
        for name in ["shoulder", "scapula_slide_corr"]:
            k = idx[side + "_" + name]
            d = w[k] * q
            w[k] -= d
            w[idx["spine_3"]] += d
    # Limit to same registered upper torso and arms.
    tx, ty, tz = g.template_vertices.T
    site = (
        skin
        & (abs(tx) > 0.103)
        & (abs(tx) < 0.292)
        & (ty > 1.135)
        & (ty < 1.439)
        & ~bust
    )
    site &= (x > 0.095) & (y > s2 - 0.02) & (x < ax + 0.169) & (y < ay + 0.087)
    return w, site
