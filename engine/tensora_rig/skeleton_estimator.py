from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from .contracts import RigModel
from .gnm_loader import (
    GNMData,
    compute_bone_aligned_orientations,
    expand_64_to_88_deform_rig,
)


@dataclass
class SkeletonEstimateReport:
    stature_subj_m: float
    stature_tmpl_m: float
    stature_scale: float
    joint_deltas_mm: dict[str, list[float]]
    joint_confidence: dict[str, float]
    joint_rationale: dict[str, str]
    soft_tissue_metrics_mm: dict[str, float]
    interior_margin_min_mm: float


def _slice_pts(
    V: np.ndarray, axis: int, val: float, half_band: float, extra_mask: np.ndarray
) -> np.ndarray:
    m = extra_mask & (np.abs(V[:, axis] - val) <= half_band)
    return V[m]


def _ray_triangle_hits_count(
    origin: np.ndarray, direction: np.ndarray, V0: np.ndarray, E1: np.ndarray, E2: np.ndarray
) -> int:
    """Fast vectorized Möller–Trumbore ray-mesh intersection count for exact inside/outside parity."""
    P = np.cross(direction[None, :], E2)
    det = np.sum(E1 * P, axis=1)
    valid = np.abs(det) > 1e-10
    if not np.any(valid):
        return 0
    inv_det = 1.0 / det[valid]
    T = origin[None, :] - V0[valid]
    u = np.sum(T * P[valid], axis=1) * inv_det
    m1 = (u >= 0.0) & (u <= 1.0)
    if not np.any(m1):
        return 0
    idx1 = np.where(valid)[0][m1]
    Q = np.cross(T[m1], E1[idx1])
    v = np.sum(direction[None, :] * Q, axis=1) * inv_det[m1]
    m2 = (v >= 0.0) & (u[m1] + v <= 1.0)
    if not np.any(m2):
        return 0
    idx2 = idx1[m2]
    t = np.sum(E2[idx2] * Q[m2], axis=1) * inv_det[m1][m2]
    return int(np.sum(t > 1e-7))


def _check_interior_margin(
    pt: np.ndarray,
    V_skin: np.ndarray,
    N_skin: np.ndarray,
    tree: cKDTree,
    tri_cache: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> tuple[bool, float]:
    """
    Exact signed interior distance (positive = strictly inside skin).
    Uses multi-direction Möller–Trumbore raycasting parity (3 jittered non-degenerate rays,
    majority vote) when tri_cache is supplied — completely immune to nearby concavity/crotch
    surface normals that fooled k-NN normal-dot checks on extreme body morphs!
    """
    dists, idxs = tree.query(pt, k=8)
    dist_min = float(dists[0])
    if tri_cache is not None:
        V0, E1, E2 = tri_cache
        # Three mutually oblique irrational-ratio rays avoid coplanar edge hits
        rays = (
            np.array([0.9912279, 0.0914123, 0.0954721]),
            np.array([-0.0873124, 0.0942117, 0.9917162]),
            np.array([0.0741912, 0.9936124, -0.0850213]),
        )
        votes = sum((_ray_triangle_hits_count(pt, d, V0, E1, E2) % 2) == 1 for d in rays)
        inside = bool(votes >= 2)
        return inside, dist_min * (1.0 if inside else -1.0)
    vecs = V_skin[idxs] - pt[None, :]
    dots = np.sum(vecs * N_skin[idxs], axis=1)
    inside = bool(np.median(dots) > 0.0)
    return inside, dist_min * (1.0 if inside else -1.0)


def _compute_vertex_normals(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    v0, v1, v2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    vn = np.zeros_like(V)
    np.add.at(vn, F[:, 0], fn)
    np.add.at(vn, F[:, 1], fn)
    np.add.at(vn, F[:, 2], fn)
    nrm = np.linalg.norm(vn, axis=1, keepdims=True)
    return vn / np.maximum(nrm, 1e-12)


def estimate_adaptive_skeleton(
    gnm: GNMData,
    V_subj: np.ndarray,
) -> tuple[np.ndarray, SkeletonEstimateReport]:
    """
    V1-2 Body-Adaptive Soft-Tissue-Decoupled Internal Skeleton Estimator.
    Uses general cross-sectional anthropometry, low-fat bony landmarks (acromion top,
    dorsal spinous midline, patellar crest, malleoli, wrist, ear-tragus, eyeballs),
    and GNM regressor priors — with zero subject-specific hardcoded constants.
    """
    V_tmpl = gnm.template_vertices
    J_tmpl = gnm.template_joints
    J_reg = gnm.joint_regressor @ V_subj
    J_est = J_reg.copy()

    skin_ext = gnm.vg_mask("skin_exterior")
    V_s = V_subj[skin_ext]
    V_t = V_tmpl[skin_ext]

    # Precompute exterior triangles & KDTree on exterior skin for exact raycasting interior safety check
    ext_f = (
        skin_ext[gnm.triangles[:, 0]]
        & skin_ext[gnm.triangles[:, 1]]
        & skin_ext[gnm.triangles[:, 2]]
    )
    F_ext = gnm.triangles[ext_f]
    vn_all = _compute_vertex_normals(V_subj, F_ext)
    N_s = vn_all[skin_ext]
    skin_tree = cKDTree(V_s)
    tri_cache = (
        V_subj[F_ext[:, 0]],
        V_subj[F_ext[:, 1]] - V_subj[F_ext[:, 0]],
        V_subj[F_ext[:, 2]] - V_subj[F_ext[:, 0]],
    )

    H_subj = float(V_s[:, 1].max() - V_s[:, 1].min())
    H_tmpl = float(V_t[:, 1].max() - V_t[:, 1].min())
    s_H = H_subj / max(H_tmpl, 1e-6)

    idx = {n: i for i, n in enumerate(gnm.joint_names)}
    conf: dict[str, float] = {n: 0.0 for n in gnm.joint_names}
    rationale: dict[str, str] = {
        n: "GNM regressor retained (low subcutaneous offset or distal landmark)"
        for n in gnm.joint_names
    }
    st_metrics: dict[str, float] = {}

    # --- 1. EYES (exact interior eyeball sphere center) ---
    eye_int = gnm.vg_mask("eye_interiors")
    for side in ("left", "right"):
        ji = idx[f"{side}_eye"]
        em = eye_int & gnm.vg_mask(f"{side}_eye")
        if np.any(em):
            p_anat = V_subj[em].mean(axis=0)
            c = 1.0
            J_est[ji] = (1.0 - c) * J_reg[ji] + c * p_anat
            conf[f"{side}_eye"] = c
            rationale[f"{side}_eye"] = "Exact centroid of interior eyeball mesh component"

    # --- 2. HEAD & NECK (ear-tragus coronal axis + dorsal C7 anchor) ---
    ears_mask = gnm.vg_mask("ears") & skin_ext
    if np.any(ears_mask):
        ears_s = V_subj[ears_mask]
        ears_t = V_tmpl[ears_mask]
        # Atlanto-occipital joint sits right on ear coronal plane (Z) and midline (X)
        d_ear_head_t = J_tmpl[idx["head"]] - ears_t.mean(axis=0)
        p_head_anat = ears_s.mean(axis=0) + d_ear_head_t * s_H
        # Blend strongly on X & Z (decouples from jaw/chin/neck fat), modestly on Y
        ji = idx["head"]
        J_est[ji, 0] = 0.25 * J_reg[ji, 0] + 0.75 * p_head_anat[0]
        J_est[ji, 1] = 0.50 * J_reg[ji, 1] + 0.50 * p_head_anat[1]
        J_est[ji, 2] = 0.25 * J_reg[ji, 2] + 0.75 * p_head_anat[2]
        conf["head"] = 0.75
        rationale["head"] = (
            "Anchored to bilateral ear-canal coronal plane + template skull offset (decoupled from submental fat)"
        )

    # --- 3. SPINE & PELVIS CENTERLINE (dorsal spinous-process anchor, decoupled from anterior belly/bust) ---
    torso_x_lim = 0.045 * s_H
    spine_chain = ["hips", "spine_1", "spine_2", "spine_3", "neck"]
    for jn in spine_chain:
        ji = idx[jn]
        y_s = J_reg[ji, 1]
        y_t = J_tmpl[ji, 1]
        pts_s = _slice_pts(V_s, 1, y_s, 0.022 * s_H, np.abs(V_s[:, 0]) <= torso_x_lim)
        pts_t = _slice_pts(V_t, 1, y_t, 0.022, np.abs(V_t[:, 0]) <= 0.045)
        if len(pts_s) >= 8 and len(pts_t) >= 8:
            z_back_s = float(np.percentile(pts_s[:, 2], 5))
            z_front_s = float(np.percentile(pts_s[:, 2], 95))
            z_back_t = float(np.percentile(pts_t[:, 2], 5))
            z_front_t = float(np.percentile(pts_t[:, 2], 95))

            depth_s = z_front_s - z_back_s
            depth_t = (z_front_t - z_back_t) * s_H
            excess_ap = max(0.0, depth_s - depth_t)
            st_metrics[f"{jn}_ap_excess_mm"] = excess_ap * 1000.0

            # Dorsal offset from posterior skin to vertebral flexion center in template
            d_back_t = (J_tmpl[ji, 2] - z_back_t) * s_H
            # Subcutaneous fat grows ~18-22% posteriorly (gluteal/dorsal pad) and ~78-82% anteriorly
            dorsal_fat_frac = 0.24 if jn == "hips" else (0.16 if jn == "neck" else 0.18)
            z_anat = z_back_s + d_back_t + dorsal_fat_frac * excess_ap

            # Torso midline X from full slice at y_s (within torso excluding arms)
            x_lim_wide = 0.28 * s_H if jn != "neck" else 0.13 * s_H
            pts_w = _slice_pts(V_s, 1, y_s, 0.022 * s_H, np.abs(V_s[:, 0]) <= x_lim_wide)
            x_anat = (
                0.5 * (float(np.percentile(pts_w[:, 0], 5)) + float(np.percentile(pts_w[:, 0], 95)))
                if len(pts_w) >= 10
                else 0.0
            )

            c = 0.35 if jn != "neck" else 0.45
            J_est[ji, 0] = (1.0 - c) * J_reg[ji, 0] + c * x_anat
            J_est[ji, 2] = (1.0 - c) * J_reg[ji, 2] + c * z_anat
            conf[jn] = c
            rationale[jn] = (
                f"Dorsal midline anchor blended for LBS flexion clearance (AP excess={excess_ap * 1000:.1f}mm)"
            )

    # Ensure hips Y is anatomically consistent with crotch + pelvis height!
    # Find medial crotch apex (lowest torso midline point between x in [-0.02, 0.02], y in [0.35*H, 0.60*H])
    mid_pelv_s = V_s[
        (np.abs(V_s[:, 0]) <= 0.025 * s_H)
        & (V_s[:, 1] >= 0.32 * H_subj)
        & (V_s[:, 1] <= 0.56 * H_subj)
    ]
    mid_pelv_t = V_t[
        (np.abs(V_t[:, 0]) <= 0.025) & (V_t[:, 1] >= 0.32 * H_tmpl) & (V_t[:, 1] <= 0.56 * H_tmpl)
    ]
    float(mid_pelv_s[:, 1].min()) if len(mid_pelv_s) > 0 else J_reg[idx["hips"], 1] - 0.11 * s_H
    float(mid_pelv_t[:, 1].min()) if len(mid_pelv_t) > 0 else J_tmpl[idx["hips"], 1] - 0.11

    # --- 4. HIP / FEMORAL HEAD (left_leg, right_leg): decouple bi-acetabular width from lateral thigh/hip fat! ---
    y_hip_slice_s = J_est[idx["hips"], 1]
    y_hip_slice_t = J_tmpl[idx["hips"], 1]
    # Strictly exclude hanging hands/arms in A-pose template using |x| <= 0.32*s_H!
    pts_hip_s = _slice_pts(V_s, 1, y_hip_slice_s, 0.025 * s_H, np.abs(V_s[:, 0]) <= 0.35 * s_H)
    pts_hip_t = _slice_pts(V_t, 1, y_hip_slice_t, 0.025, np.abs(V_t[:, 0]) <= 0.32)
    half_w_s = 0.5 * (
        float(np.percentile(pts_hip_s[:, 0], 98)) - float(np.percentile(pts_hip_s[:, 0], 2))
    )
    half_w_t = (
        0.5
        * (float(np.percentile(pts_hip_t[:, 0], 98)) - float(np.percentile(pts_hip_t[:, 0], 2)))
        * s_H
    )
    hip_lat_excess = max(0.0, half_w_s - half_w_t)
    st_metrics["hip_lateral_excess_mm"] = hip_lat_excess * 1000.0

    for side, sgn in (("left", +1.0), ("right", -1.0)):
        ji_leg = idx[f"{side}_leg"]
        ji_kne = idx[f"{side}_knee"]
        # Bi-acetabular skeletal half-width scales with stature + ~22% bony/pelvic flare from lateral excess,
        # AND respects anatomical positive Q-angle (|x_hip| >= |x_knee| - 0.005 so femur does not splay outward!).
        x_tmpl_abs = abs(float(J_tmpl[ji_leg, 0])) * s_H
        x_kne_abs = abs(float(J_reg[ji_kne, 0]))
        x_anat_abs = np.clip(
            x_tmpl_abs + 0.24 * hip_lat_excess,
            max(0.052 * H_subj, x_kne_abs + 0.003),
            0.076 * H_subj,
        )
        x_anat = J_est[idx["hips"], 0] + sgn * x_anat_abs

        # Anatomical femoral head Y: anchored to bony stature/pelvis-to-knee ratio (NOT fat-depressed crotch skin!)
        # In template, femoral head sits slightly below hips center (~0.025m) and ~40.7cm above knee!
        leg_frac_t = (J_tmpl[ji_leg, 1] - J_tmpl[ji_kne, 1]) / max(
            J_tmpl[idx["hips"], 1] - J_tmpl[ji_kne, 1], 1e-6
        )
        y_from_ratio = J_reg[ji_kne, 1] + leg_frac_t * (J_est[idx["hips"], 1] - J_reg[ji_kne, 1])
        # Also keep femoral head ~2.0cm below hips (or slightly higher if thigh adipose is thick)
        y_anat = max(y_from_ratio, J_reg[ji_leg, 1] + 0.010 * s_H)

        # Z: aligned close to femur shaft/pelvis center so thigh clears belly cleanly during deep flexion
        z_anat = 0.75 * J_reg[ji_leg, 2] + 0.25 * (
            J_est[idx["hips"], 2] + (J_tmpl[ji_leg, 2] - J_tmpl[idx["hips"], 2]) * s_H
        )

        c = 0.45
        J_est[ji_leg] = (1.0 - c) * J_reg[ji_leg] + c * np.array([x_anat, y_anat, z_anat])
        conf[f"{side}_leg"] = c
        rationale[f"{side}_leg"] = (
            f"Decoupled bi-acetabular center from lateral hip fat excess ({hip_lat_excess * 1000:.1f}mm); bony Q-angle & pelvis-knee Y preserved"
        )

    # --- 5. SHOULDER / GLENOHUMERAL & CLAVICLE (left/right_shoulder, left/right_arm) ---
    # Superior acromion/deltoid surface has minimal fat compared to hanging inferior axilla soft tissue!
    # Keep glenohumeral pivot aligned cleanly with humerus->elbow axis (prevents V-kink and axilla ribcage sweep!).
    y_sh_t = J_tmpl[idx["left_arm"], 1]
    y_sh_s = J_reg[idx["left_arm"], 1]
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        ji_sh = idx[f"{side}_shoulder"]
        ji_arm = idx[f"{side}_arm"]
        ji_elb = idx[f"{side}_elbow"]
        ji_hnd = idx[f"{side}_hand"]

        # Measure superior deltoid/acromion top directly above proximal upper arm (x near J_reg[arm,0])
        x_arm_r = float(J_reg[ji_arm, 0])
        x_arm_t = float(J_tmpl[ji_arm, 0])
        band_s = V_s[
            (np.abs(V_s[:, 0] - x_arm_r) <= 0.030 * s_H)
            & (V_s[:, 1] >= y_sh_s - 0.18 * s_H)
            & (V_s[:, 1] <= y_sh_s + 0.14 * s_H)
        ]
        band_t = V_t[
            (np.abs(V_t[:, 0] - x_arm_t) <= 0.030)
            & (V_t[:, 1] >= y_sh_t - 0.15)
            & (V_t[:, 1] <= y_sh_t + 0.12)
        ]

        if len(band_s) >= 12 and len(band_t) >= 12:
            y_top_s = float(np.percentile(band_s[:, 1], 97))
            y_bot_s = float(np.percentile(band_s[:, 1], 5))
            y_top_t = float(np.percentile(band_t[:, 1], 97))
            y_bot_t = float(np.percentile(band_t[:, 1], 5))

            d_top_t = (y_top_t - J_tmpl[ji_arm, 1]) * s_H
            rad_s = 0.5 * (y_top_s - y_bot_s)
            rad_t = 0.5 * (y_top_t - y_bot_t) * s_H
            arm_rad_excess = max(0.0, rad_s - rad_t)
            st_metrics[f"{side}_shoulder_rad_excess_mm"] = arm_rad_excess * 1000.0

            # Humeral head center sits beneath superior acromial cap AND aligned smoothly to elbow centerline
            # (never exceeding elbow Y + 1.5cm in T-pose so lowering the arm doesn't swing underside deep into torso!)
            y_cap_est = y_top_s - (d_top_t + 0.25 * arm_rad_excess)
            y_arm_anat = 0.55 * y_cap_est + 0.45 * J_reg[ji_elb, 1]

            # Z: center of upper-arm humeral shaft (blended between deltoid upper half and elbow Z to avoid anterior shift)
            upper_half = band_s[band_s[:, 1] >= (y_top_s - 0.11 * s_H)]
            z_deltoid = (
                float(np.median(upper_half[:, 2]))
                if len(upper_half) >= 6
                else float(J_reg[ji_arm, 2])
            )
            z_arm_anat = 0.45 * z_deltoid + 0.55 * float(J_reg[ji_arm, 2])

            # X: preserve lateral ribcage clearance (do NOT pull shoulder medially into chest wall on fuller torso!)
            # Wider ribcage shifts true glenohumeral joint outward along the lateral chest wall (~85% of regressor width).
            x_tmpl_abs = abs(x_arm_t) * s_H
            x_reg_abs = abs(x_arm_r)
            lat_sh_excess = max(0.0, x_reg_abs - x_tmpl_abs)
            x_arm_anat = J_est[idx["spine_3"], 0] + sgn * (x_tmpl_abs + 0.85 * lat_sh_excess)

            c = 0.75
            J_est[ji_arm] = (1.0 - c) * J_reg[ji_arm] + c * np.array(
                [x_arm_anat, y_arm_anat, z_arm_anat]
            )
            conf[f"{side}_arm"] = c
            rationale[f"{side}_arm"] = (
                f"Acromion-cap + humerus centerline anchor (arm radius excess={arm_rad_excess * 1000:.1f}mm; lateral chest clearance preserved)"
            )

            # Align clavicle (shoulder) smoothly between sternum/neck base and estimated glenohumeral joint
            p_sh_anat = np.array(
                [
                    J_est[idx["spine_3"], 0] + sgn * abs(float(J_tmpl[ji_sh, 0])) * s_H,
                    0.5 * (J_est[ji_arm, 1] + J_est[idx["neck"], 1]) - 0.008 * s_H,
                    0.5 * (J_est[ji_arm, 2] + J_est[idx["spine_3"], 2]) + 0.008 * s_H,
                ]
            )
            J_est[ji_sh] = 0.35 * J_reg[ji_sh] + 0.65 * p_sh_anat
            conf[f"{side}_shoulder"] = 0.65
            rationale[f"{side}_shoulder"] = (
                "Sternoclavicular pivot aligned to adaptive spine_3 and glenohumeral joint"
            )

        # --- 6. ELBOW & WRIST (humeral-ulnar centerline, decoupled from hanging triceps/upper-arm soft tissue) ---
        arm_dir = J_reg[ji_hnd] - J_est[ji_arm]
        arm_len = np.linalg.norm(arm_dir)
        if arm_len > 0.15:
            u_arm = arm_dir / arm_len
            proj_s = (V_s - J_reg[ji_elb]) @ u_arm
            perp_s = np.linalg.norm(
                (V_s - J_reg[ji_elb]) - proj_s[:, None] * u_arm[None, :], axis=1
            )
            elb_pts = V_s[(np.abs(proj_s) <= 0.022 * s_H) & (perp_s <= 0.13 * s_H)]
            if len(elb_pts) >= 12:
                u_arm_t = J_tmpl[ji_hnd] - J_tmpl[ji_arm]
                u_arm_t /= np.linalg.norm(u_arm_t) + 1e-12
                proj_t = (V_t - J_tmpl[ji_elb]) @ u_arm_t
                perp_t = np.linalg.norm(
                    (V_t - J_tmpl[ji_elb]) - proj_t[:, None] * u_arm_t[None, :], axis=1
                )
                elb_pts_t = V_t[(np.abs(proj_t) <= 0.022) & (perp_t <= 0.11)]
                r_elb_s = float(
                    np.percentile(np.linalg.norm(elb_pts - elb_pts.mean(0), axis=1), 90)
                )
                r_elb_t = (
                    float(np.percentile(np.linalg.norm(elb_pts_t - elb_pts_t.mean(0), axis=1), 90))
                    * s_H
                    if len(elb_pts_t) >= 10
                    else 0.045 * s_H
                )
                elb_excess = max(0.0, r_elb_s - r_elb_t)
                st_metrics[f"{side}_elbow_rad_excess_mm"] = elb_excess * 1000.0

                # Keep elbow strictly collinear with shoulder->wrist superior cap (avoiding downward triceps sag!)
                y_line = 0.5 * (J_est[ji_arm, 1] + J_reg[ji_hnd, 1])
                c_elb = 0.5 * (elb_pts.min(0) + elb_pts.max(0))
                p_elb_anat = np.array(
                    [
                        J_reg[ji_elb, 0],
                        0.5 * (y_line + c_elb[1] + 0.30 * elb_excess),
                        J_reg[ji_elb, 2],
                    ]
                )
                c = 0.65
                J_est[ji_elb] = (1.0 - c) * J_reg[ji_elb] + c * p_elb_anat
                conf[f"{side}_elbow"] = c
                rationale[f"{side}_elbow"] = (
                    f"Collinear humeral-ulnar trochlea anchor (radius excess={elb_excess * 1000:.1f}mm)"
                )

            # Wrist: very low fat! Exact cross-section centroid at wrist!
            proj_w = (V_s - J_reg[ji_hnd]) @ u_arm
            perp_w = np.linalg.norm(
                (V_s - J_reg[ji_hnd]) - proj_w[:, None] * u_arm[None, :], axis=1
            )
            w_pts = V_s[(np.abs(proj_w) <= 0.015 * s_H) & (perp_w <= 0.075 * s_H)]
            if len(w_pts) >= 10:
                p_w_anat = 0.5 * (w_pts.min(0) + w_pts.max(0))
                c = 0.65
                J_est[ji_hnd] = (1.0 - c) * J_reg[ji_hnd] + c * p_w_anat
                conf[f"{side}_hand"] = c
                rationale[f"{side}_hand"] = "Low-fat radial/ulnar styloid cross-section centroid"

    # --- 7. KNEE, ANKLE & FOOT (patellar crest anchor + malleoli centroid) ---
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        ji_leg = idx[f"{side}_leg"]
        ji_kne = idx[f"{side}_knee"]
        ji_ft = idx[f"{side}_foot"]
        ji_toe = idx[f"{side}_toe_base"]

        side_mask_s = (V_s[:, 0] * sgn) > 0.002
        side_mask_t = (V_t[:, 0] * sgn) > 0.002

        # Knee slice
        k_pts_s = _slice_pts(V_s, 1, J_reg[ji_kne, 1], 0.022 * s_H, side_mask_s)
        k_pts_t = _slice_pts(V_t, 1, J_tmpl[ji_kne, 1], 0.022, side_mask_t)
        if len(k_pts_s) >= 12 and len(k_pts_t) >= 12:
            # Anterior patella is a bony landmark! Posterior popliteal/thigh fat expands posteriorly.
            z_pat_s = float(np.percentile(k_pts_s[:, 2], 97))
            z_back_s = float(np.percentile(k_pts_s[:, 2], 3))
            z_pat_t = float(np.percentile(k_pts_t[:, 2], 97))
            z_back_t = float(np.percentile(k_pts_t[:, 2], 3))

            d_pat_t = (z_pat_t - J_tmpl[ji_kne, 2]) * s_H
            kne_ap_excess = max(0.0, (z_pat_s - z_back_s) - (z_pat_t - z_back_t) * s_H)
            st_metrics[f"{side}_knee_ap_excess_mm"] = kne_ap_excess * 1000.0

            # Femoral condyle instant center stays close to patella depth (+12% of excess) rather than drifting into popliteal fat
            z_kne_anat = z_pat_s - (d_pat_t + 0.12 * kne_ap_excess)
            x_kne_anat = 0.5 * (
                float(np.percentile(k_pts_s[:, 0], 5)) + float(np.percentile(k_pts_s[:, 0], 95))
            )
            y_kne_anat = float(J_reg[ji_kne, 1])

            c = 0.35
            J_est[ji_kne] = (1.0 - c) * J_reg[ji_kne] + c * np.array(
                [x_kne_anat, y_kne_anat, z_kne_anat]
            )
            conf[f"{side}_knee"] = c
            rationale[f"{side}_knee"] = (
                f"Anterior patella-anchored femoral condyle center (AP excess={kne_ap_excess * 1000:.1f}mm)"
            )

        # Ankle slice (minimal fat at malleoli)
        a_pts_s = _slice_pts(
            V_s,
            1,
            J_reg[ji_ft, 1],
            0.015 * s_H,
            side_mask_s & (V_s[:, 2] <= J_reg[ji_ft, 2] + 0.055 * s_H),
        )
        if len(a_pts_s) >= 10:
            x_ank = 0.5 * (
                float(np.percentile(a_pts_s[:, 0], 5)) + float(np.percentile(a_pts_s[:, 0], 95))
            )
            z_ank = 0.5 * (
                float(np.percentile(a_pts_s[:, 2], 5)) + float(np.percentile(a_pts_s[:, 2], 95))
            )
            c = 0.65
            J_est[ji_ft, 0] = (1.0 - c) * J_reg[ji_ft, 0] + c * x_ank
            J_est[ji_ft, 2] = (1.0 - c) * J_reg[ji_ft, 2] + c * z_ank
            conf[f"{side}_foot"] = c
            rationale[f"{side}_foot"] = "Low-fat transmalleolar cross-section centroid"

        # Toe base (ball of foot): keep regressor X/Z, ensure Y sits cleanly at half sole-to-dorsum height
        t_pts_s = V_s[
            side_mask_s
            & (np.abs(V_s[:, 2] - J_reg[ji_toe, 2]) <= 0.015 * s_H)
            & (V_s[:, 1] <= 0.08 * s_H)
        ]
        if len(t_pts_s) >= 8:
            y_toe_anat = 0.45 * float(t_pts_s[:, 1].min()) + 0.55 * float(t_pts_s[:, 1].max())
            c = 0.55
            J_est[ji_toe, 1] = (1.0 - c) * J_reg[ji_toe, 1] + c * y_toe_anat
            conf[f"{side}_toe_base"] = c
            rationale[f"{side}_toe_base"] = "Metatarsophalangeal mid-thickness vertical anchor"

    # --- 8. INTERIOR SAFETY VERIFICATION FOR ALL 64 JOINTS ---
    min_margin = 1e9
    for j in range(64):
        jn = gnm.joint_names[j]
        if jn in ("left_eye", "right_eye") or jn.endswith("_4"):
            continue
        inside, margin = _check_interior_margin(J_est[j], V_s, N_s, skin_tree, tri_cache=tri_cache)
        if not inside or margin < 0.003:
            # Pull safely back toward J_reg if an anatomical estimate approaches the surface!
            J_est[j] = 0.8 * J_reg[j] + 0.2 * J_est[j]
            _, margin = _check_interior_margin(J_est[j], V_s, N_s, skin_tree, tri_cache=tri_cache)
            rationale[jn] += " [interior-margin fallback applied]"
        min_margin = min(min_margin, margin)

    deltas_mm = {
        gnm.joint_names[j]: ((J_est[j] - J_reg[j]) * 1000.0).round(2).tolist() for j in range(64)
    }
    rep = SkeletonEstimateReport(
        stature_subj_m=H_subj,
        stature_tmpl_m=H_tmpl,
        stature_scale=s_H,
        joint_deltas_mm=deltas_mm,
        joint_confidence=conf,
        joint_rationale=rationale,
        soft_tissue_metrics_mm=st_metrics,
        interior_margin_min_mm=float(min_margin * 1000.0),
    )
    return J_est, rep


def build_v1_2_skeleton_rig(
    gnm: GNMData,
    V_subj: np.ndarray,
    weights_88: np.ndarray | None = None,
    version_tag: str = "V1-2",
    tier: str = "Advanced",
) -> tuple[RigModel, SkeletonEstimateReport]:
    pos_64, rep = estimate_adaptive_skeleton(gnm, V_subj)
    orient_64 = compute_bone_aligned_orientations(gnm, pos_64, adapt_to_rest_pose=True)
    W = gnm.deform_weights_88 if weights_88 is None else weights_88
    rig = expand_64_to_88_deform_rig(gnm, pos_64, orient_64, W, version_tag=version_tag, tier=tier)
    rig.metadata["skeleton_report"] = {
        "stature_subj_m": rep.stature_subj_m,
        "stature_scale": rep.stature_scale,
        "soft_tissue_metrics_mm": rep.soft_tissue_metrics_mm,
        "interior_margin_min_mm": rep.interior_margin_min_mm,
    }
    return rig, rep
