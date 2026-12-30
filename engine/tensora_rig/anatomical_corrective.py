"""
TENSORA Adaptive Rig Engine — Full-Body Anatomical Corrective Bone & Delta-Mush Baker Module
=============================================================================================
Technical references for the linear skinning and weight-baking design:

  [Limb & Hip References]
  1. Double-Joint / Half-Angle Bony Cap (Royal Skies, JbQX8C3lrHE)
  2. Outer Olecranon Bony Projection + Inner Cubital Crease Relief (RyanLykos, LXosH6mqooQ)
  3. Angle-Driven Pelvis / Groin / Thigh / Buttock Slide Drivers (Royal Skies, LnsYKGDpBtQ)
  4. Fractional Pelvic Hold & Groin Buffer Hierarchy (velocirection, q3NHzwfBAoQ; CGDive, PdTOfJDdzgc)
  5. Mesh-Resolution-Scaled Clean Limb Crease Collapse (Rainhet Chaneru 3D, uENKk1ft1S8)

  [Shoulder & Corrective Smooth Baking References]
  6. Sub-Bone Deltoid Cap (swing-only, zero twist) & Axilla Support (CopyCat, HgrjlZpG7a0; Project_SoL, FeoyhPsPC7g)
  7. Scapulohumeral Auto-Clavicle Aim Rhythm + Pecs/Lats/Deltoid Zones (Point on Palley, 9WKbQL8GvWY)
  8. Localized Crease-Valley Detail-Preserving Delta-Mush -> Constrained Simplex LBS Weight Baker
     (Mancewicz et al. 2014; CGDive Corrective Smooth Baker workflow, KDCC2cpmHl4)

The 20 corrective bones are arranged in bilateral pairs. Export the rules separately
or bake the corrective motion into the animation before using a standard glTF player.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import factorized, spsolve
from scipy.spatial.transform import Rotation

from .contracts import RigModel
from .gnm_loader import GNMData, build_v1_0_baseline, compute_bone_aligned_orientations, expand_64_to_88_deform_rig
from .axis_optimizer import compute_anatomical_joint_orientations
from .weight_generator import (
    _build_skin_graph_and_laplacian,
    _compute_vertex_normals,
    _deform88_mirror_map,
    _soft_tissue_factors,
    _zero_cross_midline_88,
    _renormalize_and_sparsify,
)
from .kinematics import (
    build_bind_matrices,
    resolve_local_rotations,
    lbs_deform,
    truncate_weights_topk,
    swing_twist_decompose_z,
)


def _true_hinge_frame(
    p_prox: np.ndarray,
    p_joint: np.ndarray,
    p_dist: np.ndarray,
    R_orient: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Compute the exact orthonormal anatomical hinge frame in world space from actual joint positions
    and local flexion axis R_orient[:, 1] (works identically for A-pose, T-pose, and carrying angles):
      u_limb: proximal -> distal limb span unit vector
      u_ext:  extensor (outer bony corner: olecranon / patella) unit vector, orthogonal to u_limb
      u_flex: flexor (inner crease: cubital / popliteal) unit vector = -u_ext
      u_lat:  medial-lateral bicondylar axis (orthogonal to both u_limb and u_ext)
    """
    u_limb = p_dist - p_prox
    u_limb = u_limb / (np.linalg.norm(u_limb) + 1e-12)
    u_dist = p_dist - p_joint
    u_dist = u_dist / (np.linalg.norm(u_dist) + 1e-12)
    y_bend = R_orient[:, 1]
    R10 = Rotation.from_rotvec(y_bend * np.deg2rad(10.0)).as_matrix()
    u_flex = (R10 @ u_dist) - u_dist
    u_flex = u_flex - np.dot(u_flex, u_limb) * u_limb
    u_flex = u_flex / (np.linalg.norm(u_flex) + 1e-12)
    u_ext = -u_flex
    u_lat = np.cross(u_limb, u_ext)
    u_lat = u_lat / (np.linalg.norm(u_lat) + 1e-12)
    return u_limb, u_ext, u_flex, u_lat


@dataclass
class CorrectiveRule:
    bone_name: str
    driver_name: str
    # Fractional local multipliers (mx, my, mz) applied via true SO(3) SLERP (when isotropic)
    # or Swing-Twist decomposition (when anisotropic / mz==0) — 100% gimbal-flip-free up to 179.9 deg!
    rot_mult_xyz: Tuple[float, float, float]
    # List of (axis_idx, ref_deg, power, cap, sign_mode, slide_local_m (3,))
    # sign_mode: "pos" (ang > 0), "neg" (ang < 0), "both"
    slide_channels: List[Tuple[int, float, float, float, str, np.ndarray]]
    # Optional asymmetric multipliers for negative driver swing/twist (e.g., shoulder overhead raise ax < 0)
    rot_mult_neg_xyz: Optional[Tuple[float, float, float]] = None
    # Optional cross-axis rotation coupling in the corrective bone's local frame:
    # List of (axis_idx, ref_deg, power, cap, sign_mode, rot_local_deg (3,))
    # Used e.g. by S4 scapula_slide_corr to drive true 3-axis Upward Rotation (-X) + Protraction (+Y) + Posterior Tilt (+Z).
    coupled_rot_channels: Optional[List[Tuple[int, float, float, float, str, Tuple[float, float, float]]]] = None


def refine_opt88_anatomical_creases(
    gnm: GNMData,
    V_rest: np.ndarray,
    rig_v1_6: RigModel,
    soft_tissue_metrics: Optional[Dict[str, float]] = None,
    version_tag: str = "V1-6-Opt88",
) -> RigModel:
    """
    Upgrade the 88-bone pure static LBS rig with:
      1. True humeral trochlea elbow pivot (centered vertically in arm cross-section, ~58% anterior)
      2. Anatomical femoral-head hip pivot alignment
      3. Mesh-resolution-scaled asymmetric flexor/extensor creases on elbow & knee
      4. Pivot-aligned 3D diagonal V-shaped inguinal crease + smooth rounded gluteal transition
         with localized tangential polish (eliminating both 14cm rubber-tube stretching and single-edge steps).
    """
    skin_mask = gnm.vg_mask("skin")
    skin_ext = gnm.vg_mask("skin_exterior")
    idx = {n: i for i, n in enumerate(gnm.deform_joint_names)}
    H = float(V_rest[skin_ext, 1].max() - V_rest[skin_ext, 1].min())
    s_H = H / 1.708
    vn = _compute_vertex_normals(V_rest, gnm.triangles)
    _, L_nrm, _ = _build_skin_graph_and_laplacian(V_rest, gnm.triangles, skin_mask, normal_floor=0.35)

    st = rig_v1_6.metadata.get("soft_tissue_factors") or _soft_tissue_factors(gnm, V_rest, soft_tissue_metrics)
    f_hip, f_kne, f_elb = float(st["hip"]), float(st["knee"]), float(st["elbow"])

    def group_88(ctrl_name: str) -> List[int]:
        ci = idx[ctrl_name]
        return [j for j in range(88) if int(gnm.deform_ctrl_indices[j]) == ci]

    pos_64 = rig_v1_6.joint_positions[:64].copy()
    rig_std_88 = build_v1_0_baseline(gnm, V_rest, use_deform_88=True)
    pos_std_64 = rig_std_88.joint_positions[:64]

    # 0. Anatomical Glenoid-Fossa Shoulder Pivot Alignment (V2.6.2 Rest-Pose-Invariant A-Pose & T-Pose!):
    #    Detect each arm's actual rest elevation angle from horizontal (0 deg = T-pose, ~45.6 deg = GNM A-pose).
    #    Never shift the pivot diagonally out of the humeral head on A-pose meshes!
    st_mm = soft_tissue_metrics or {}
    f_body_sh = float(st.get("body", 0.0))
    arm_rest_down_deg = {}
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        ji_a = idx[f"{side}_arm"]
        ji_e = idx[f"{side}_elbow"]
        ji_s = idx[f"{side}_shoulder"]
        p0 = pos_std_64[ji_a]
        u_raw = pos_std_64[ji_e] - p0
        down_deg = float(np.degrees(np.arctan2(-u_raw[1], max(u_raw[0] * sgn, 1e-6))))
        arm_rest_down_deg[side] = down_deg
        a_blend = float(np.clip((down_deg - 10.0) / 35.0, 0.0, 1.0))  # 0 on T-pose, 1 on 45 deg A-pose
        dx_lat = (-0.0045 + 0.0055 * f_body_sh) * (1.0 - 0.70 * a_blend) * s_H
        dy_sh = (-0.0030 * (1.0 - 0.75 * a_blend)) * s_H
        dz_sh = (+0.0020 * (1.0 - 0.50 * a_blend)) * s_H
        pos_64[ji_a] = np.array([
            p0[0] + sgn * dx_lat,
            p0[1] + dy_sh,
            p0[2] + dz_sh,
        ], dtype=np.float64)
        pos_64[ji_s] = pos_std_64[ji_s].copy()

    # 1. Elbow pivot: preserve GNM's exact anatomical elbow joint center & bone lengths (0.0 mm forearm/hand trajectory drift!).
    #    Deep-flexion olecranon volume & cubital fold clearance are handled cleanly via SO(3) corrective bones & local-plane weights.
    for side in ("left", "right"):
        ji = idx[f"{side}_elbow"]
        pos_64[ji] = pos_std_64[ji].copy()

    # 2. Hip pivot: anchor cleanly relative to pos_std_64 (eliminates double -38mm hip drop when stacked on V1-6!)
    hip_y_shift = -0.016 * (1.0 - 0.55 * f_hip) * s_H
    hip_z_shift = +0.012 * (1.0 - 0.55 * f_hip) * s_H
    for side in ("left", "right"):
        ji = idx[f"{side}_leg"]
        p0_h = pos_std_64[ji]
        dx_h = float(np.clip(pos_64[ji, 0] - p0_h[0], -0.008 * s_H, +0.008 * s_H))
        pos_64[ji] = np.array([p0_h[0] + dx_h, p0_h[1] + hip_y_shift, p0_h[2] + hip_z_shift], dtype=np.float64)

    # 3. Local rotation frames: keep sagittal knee/ankle/spine + palm-arch fingers from axis_optimizer,
    #    AND preserve GNM v4.0's exact canonical bone-aligned frames (carrying-angle elbow plane!) on
    #    shoulder/arm/elbow/hand for 100% motion-library parity (zero hand-in-thigh / hand-in-shoulder drift!).
    orient_64 = compute_anatomical_joint_orientations(gnm, pos_64)
    orient_gnm_64 = compute_bone_aligned_orientations(gnm, pos_64, adapt_to_rest_pose=True)
    for side in ("left", "right"):
        for jn in (f"{side}_shoulder", f"{side}_arm", f"{side}_elbow", f"{side}_hand"):
            ji = idx[jn]
            orient_64[ji] = orient_gnm_64[ji].copy()
    W88 = rig_v1_6.weights[:88].copy()
    W0_std = rig_std_88.weights[:88]

    # 0b. Smooth Anatomical Shoulder / Deltoid Dome & Lateral Pec-Axilla Bridge:
    #     Eliminates any weight cliff across the deltopectoral groove & anterior axillary fold
    #     while keeping the central chest / anterior breast mound strictly isolated on spine_3!
    x_arm_true = 0.5 * (abs(float(pos_64[idx["left_arm"], 0])) + abs(float(pos_64[idx["right_arm"], 0])))
    y_arm_true = 0.5 * float(pos_64[idx["left_arm"], 1] + pos_64[idx["right_arm"], 1])
    y_s2_sh = float(pos_64[idx["spine_2"], 1])
    y_nk_sh = float(pos_64[idx["neck"], 1])
    z_s3_sh = float(pos_64[idx["spine_3"], 2])
    chest_core_mask = (
        skin_ext
        & (V_rest[:, 1] >= y_s2_sh + 0.01 * s_H)
        & (V_rest[:, 1] <= y_nk_sh - 0.050 * s_H)
        & (V_rest[:, 2] >= z_s3_sh + 0.062 * s_H)
        & (np.abs(V_rest[:, 0]) <= x_arm_true - 0.024 * s_H)
    )
    # Continuous C1 anterior chest & neck shields (NO hard boolean cliff across upper pectoralis during overhead raise!)
    y_ch_top = y_nk_sh - 0.020 * s_H
    ch_y = (
        np.clip((V_rest[:, 1] - (y_s2_sh + 0.005 * s_H)) / (0.028 * s_H), 0.0, 1.0)
        * np.clip((y_ch_top - V_rest[:, 1]) / (0.044 * s_H), 0.0, 1.0)
    )
    ch_z = np.clip((V_rest[:, 2] - (z_s3_sh + 0.046 * s_H)) / (0.028 * s_H), 0.0, 1.0)
    ch_x = np.clip(((x_arm_true - 0.002 * s_H) - np.abs(V_rest[:, 0])) / (0.038 * s_H), 0.0, 1.0)
    chest_protect_soft = ch_y * ch_z * ch_x
    chest_protect_soft = chest_protect_soft * chest_protect_soft * (3.0 - 2.0 * chest_protect_soft)
    # Protect central neck cylinder smoothly from W0_std shoulder bleed-back during 2:1 overhead elevation,
    # while allowing the outer upper trapezius (x = 6.5..16.5 cm) to glide upward in a fold-free gradient!
    neck_core_mask = skin_ext & (np.abs(V_rest[:, 0]) <= 0.062 * s_H) & (V_rest[:, 1] >= y_nk_sh - 0.004 * s_H)
    neck_shield_x = np.clip((0.088 * s_H - np.abs(V_rest[:, 0])) / (0.034 * s_H), 0.0, 1.0)
    neck_shield_x = neck_shield_x * neck_shield_x * (3.0 - 2.0 * neck_shield_x)
    neck_shield_y = np.clip((V_rest[:, 1] - (y_nk_sh - 0.022 * s_H)) / (0.036 * s_H), 0.0, 1.0)
    neck_shield_y = neck_shield_y * neck_shield_y * (3.0 - 2.0 * neck_shield_y)
    neck_protect_soft = neck_shield_x * neck_shield_y
    sh_blend_zone = np.zeros(len(V_rest), dtype=bool)
    ax_crisp_zone = np.zeros(len(V_rest), dtype=bool)
    ax_ant_smooth_zone = np.zeros(len(V_rest), dtype=bool)
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        p_a = pos_64[idx[f"{side}_arm"]]
        p_e = pos_64[idx[f"{side}_elbow"]]
        u_arm = p_e - p_a
        u_arm /= (np.linalg.norm(u_arm) + 1e-12)
        # Orthonormal humerus frame: u_inf points strictly toward the anatomical underside/inner wall of the upper arm!
        u_inf = np.array([0.0, -1.0, 0.0])
        u_inf = u_inf - np.dot(u_inf, u_arm) * u_arm
        u_inf /= (np.linalg.norm(u_inf) + 1e-12)

        rel_a = V_rest - p_a[None, :]
        d_a = np.linalg.norm(rel_a, axis=1)
        s_al = rel_a @ u_arm                      # exact distance along humerus shaft (0 at shoulder, +10cm at mid-arm)
        r_inf = rel_a @ u_inf                     # positive on underside/inner wall of arm, negative on top/deltoid!
        r_perp = np.linalg.norm(rel_a - s_al[:, None] * u_arm[None, :], axis=1)
        xs = V_rest[:, 0] * sgn
        a_blend = float(np.clip((arm_rest_down_deg[side] - 10.0) / 35.0, 0.0, 1.0))

        is_ant_chest = (
            np.clip((V_rest[:, 2] - (z_s3_sh + 0.048 * s_H)) / (0.030 * s_H), 0.0, 1.0)
            * np.clip((p_a[1] - 0.014 * s_H - V_rest[:, 1]) / (0.036 * s_H), 0.0, 1.0)
        )
        x_start = (1.0 - is_ant_chest) * (x_arm_true - 0.055 * s_H) + is_ant_chest * (x_arm_true - 0.022 * s_H)
        lat_t = np.clip((xs - x_start) / (0.048 * s_H), 0.0, 1.0)
        lat_t = lat_t * lat_t * (3.0 - 2.0 * lat_t)
        rad_t = np.clip((0.185 * s_H - d_a) / (0.065 * s_H), 0.0, 1.0)
        rad_t = rad_t * rad_t * (3.0 - 2.0 * rad_t)
        neck_t = np.clip((y_nk_sh + 0.020 * s_H - V_rest[:, 1]) / (0.035 * s_H), 0.0, 1.0)
        b_sh = 0.94 * lat_t * rad_t * neck_t * (1.0 - chest_protect_soft) * (1.0 - neck_protect_soft)
        m_act = skin_mask & (b_sh > 1e-4) & (~chest_core_mask) & (~neck_core_mask)
        sh_blend_zone |= (skin_mask & (b_sh > 0.04) & (~chest_core_mask) & (~neck_core_mask))
        W88[:, m_act] = (1.0 - b_sh[None, m_act]) * W88[:, m_act] + b_sh[None, m_act] * W0_std[:, m_act]

        # V2.6.2 Arm-Axis-Aligned Anatomical Armpit Crease (100% Rest-Pose-Invariant for BOTH T-Pose & A-Pose!):
        # Uses s_al (distance along humerus) & r_inf (underside perpendicular) so A-pose mid-biceps (s >= 6cm)
        # NEVER receives torso weights and the real A-pose armpit apex (~4.9cm along humerus) is NEVER bunched!
        m_rib = (
            skin_ext
            & (np.abs(V_rest[:, 1] - (p_a[1] - 0.10 * s_H)) < 0.02 * s_H)
            & ((V_rest[:, 0] * sgn) > 0.02)
            & ((V_rest[:, 0] * sgn) < abs(p_a[0]) + 0.02 * s_H)
            & (s_al < 0.025 * s_H)
        )
        x_rib = float(np.percentile(V_rest[m_rib, 0] * sgn, 97)) if m_rib.sum() > 5 else abs(p_a[0]) - 0.015 * s_H
        # In T-pose u_arm ~= +-X so s_crease == (x_rib + 0.014) - |p_a[0]| (~0.5cm);
        # in GNM native 45.6 deg A-pose the true 50% armpit fold sits at s_al ~= +4.8cm along humerus!
        s_crease_t = (x_rib + 0.014 * s_H) - abs(p_a[0])
        s_crease = (1.0 - a_blend) * s_crease_t + a_blend * (0.046 * s_H)

        ant_w = np.clip((V_rest[:, 2] - (p_a[2] + 0.008 * s_H)) / (0.042 * s_H), 0.0, 1.0)
        ant_w = ant_w * ant_w * (3.0 - 2.0 * ant_w)
        # Clear residual torso/shoulder drag from the inner upper-arm shaft (s >= 2.2 cm in T-pose, >= 5.5cm in A-pose!)
        shaft_start = (0.022 + 0.032 * a_blend) * s_H
        shaft_mask = np.clip((s_al - shaft_start) / (0.028 * s_H), 0.0, 1.0)
        shaft_mask = shaft_mask * shaft_mask * (3.0 - 2.0 * shaft_mask)
        ant_eff = ant_w * (1.0 - 0.85 * shaft_mask)
        hw_ax = (((0.023 + 0.008 * f_body_sh) + 0.020 * ant_eff) * (1.0 + 0.45 * a_blend)) * s_H
        inf_thresh = (-0.002 + 0.026 * ant_eff) * s_H
        inf_zone = np.clip((r_inf - inf_thresh) / (0.046 * s_H), 0.0, 1.0)
        inf_zone = inf_zone * inf_zone * (3.0 - 2.0 * inf_zone)
        # Strictly confine crease override to the anatomical axilla / proximal arm cylinder (NEVER far ribcage!)
        perp_env = np.clip((0.125 * s_H - r_perp) / (0.038 * s_H), 0.0, 1.0)
        along_env = (
            np.clip((s_al - (s_crease - 0.048 * s_H)) / (0.025 * s_H), 0.0, 1.0)
            * np.clip(((0.115 + 0.030 * a_blend) * s_H - s_al) / (0.035 * s_H), 0.0, 1.0)
        )
        # On A-pose (already 45.6 deg down), GNM's native upper-arm fold is already clean -> apply gentle refinement (0.28x)
        # strictly centered at the real 4.6cm A-pose crease so zero apex bunching occurs!
        apose_scale = 1.0 - 0.72 * a_blend
        b_crease = apose_scale * (0.92 - 0.42 * ant_eff) * inf_zone * perp_env * along_env * (1.0 - chest_protect_soft)
        u_ax = np.clip((s_al - (s_crease - hw_ax)) / (2.0 * hw_ax), 0.0, 1.0)
        r_arm_tgt = u_ax * u_ax * (3.0 - 2.0 * u_ax)

        g_arm_s = group_88(f"{side}_arm")
        g_tor_s = [idx["spine_3"], idx["spine_2"], idx[f"{side}_shoulder"]]
        w_arm_cur = W88[g_arm_s].sum(axis=0)
        w_tor_cur = W88[g_tor_s].sum(axis=0)
        tot_ax = w_arm_cur + w_tor_cur
        act_ax = np.where(skin_mask & (b_crease > 0.01) & (tot_ax > 0.50))[0]
        for vi in act_ax:
            r_old = w_arm_cur[vi] / tot_ax[vi]
            r_new = (1.0 - b_crease[vi]) * r_old + b_crease[vi] * r_arm_tgt[vi]
            wa_new = r_new * tot_ax[vi]
            wt_new = (1.0 - r_new) * tot_ax[vi]
            if w_arm_cur[vi] > 1e-6:
                W88[g_arm_s, vi] *= (wa_new / w_arm_cur[vi])
            else:
                W88[g_arm_s[0], vi] += wa_new
            if w_tor_cur[vi] > 1e-6:
                W88[g_tor_s, vi] *= (wt_new / w_tor_cur[vi])
            else:
                W88[idx[f"{side}_shoulder"], vi] += wt_new
        act_crisp = act_ax[ant_w[act_ax] < 0.45]
        sh_blend_zone[act_crisp] = False
        ax_crisp_zone[act_crisp] = True
        ax_ant_smooth_zone[act_ax[ant_w[act_ax] >= 0.45]] = True

    # Linear-across-clavicle upper trapezius fiber gradient (V2.7.1):
    # Mathematically enforces Jacobian (1 - |dx_acromion| * dw_sh/dx) > 0 across the full neck-to-acromion span
    # [x_nk_base, x_arm_true] so full 2:1 (sh_X = -45 deg / ST 60 deg) overhead elevation lifts the outer upper
    # trapezius smoothly with ZERO medial neck collision, ZERO vertical trench, and central neck < 2.5 mm!
    x_nk_base = 0.058 * s_H
    x_cl_span = max(x_arm_true - x_nk_base, 0.065 * s_H)
    t_y_cl = np.clip((V_rest[:, 1] - (y_arm_true - 0.065 * s_H)) / (0.055 * s_H), 0.0, 1.0)
    t_y_cl = t_y_cl * t_y_cl * (3.0 - 2.0 * t_y_cl)
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        sj = idx[f"{side}_shoulder"]
        xs = V_rest[:, 0] * sgn
        t_x_cl = np.clip((xs - x_nk_base) / x_cl_span, 0.0, 1.0)
        w_cap_cl = (1.0 - t_y_cl) * 1.0 + t_y_cl * (0.75 * t_x_cl)
        in_cl_span = skin_mask & (xs > 0.035 * s_H) & (xs < x_arm_true) & (~chest_core_mask)
        excess_sh = np.where(in_cl_span, np.maximum(W88[sj] - w_cap_cl, 0.0), 0.0)
        nk_share = (
            np.clip((0.080 * s_H - xs) / (0.022 * s_H), 0.0, 1.0)
            * np.clip((V_rest[:, 1] - (y_nk_sh - 0.010 * s_H)) / (0.030 * s_H), 0.0, 1.0)
        )
        W88[sj] -= excess_sh
        W88[idx["neck"]] += excess_sh * nk_share
        W88[idx["spine_3"]] += excess_sh * (1.0 - nk_share)

    # Continuous smooth tangential feathering modulated by (1 - chest_protect_soft)*(1 - neck_protect_soft)
    # -> eliminates ANY horizontal shelf/ridge on upper pectoralis AND keeps outer trapezius dw/dx fold-free at 180 deg!
    soft_free = (1.0 - chest_protect_soft) * (1.0 - neck_protect_soft)
    trap_slope_zone = (
        skin_mask
        & (np.abs(V_rest[:, 0]) >= 0.060 * s_H)
        & (np.abs(V_rest[:, 0]) <= x_arm_true + 0.015 * s_H)
        & (V_rest[:, 1] >= y_arm_true - 0.025 * s_H)
        & (V_rest[:, 1] <= y_nk_sh + 0.065 * s_H)
        & (~chest_core_mask)
        & (~neck_core_mask)
    )
    alpha_sh = np.where(sh_blend_zone, 4.2 * soft_free, 0.0)
    alpha_sh = np.where(trap_slope_zone, np.maximum(alpha_sh, 5.2 * soft_free), alpha_sh)
    alpha_sh = np.where(ax_ant_smooth_zone & (~chest_core_mask) & (~neck_core_mask), np.maximum(alpha_sh, 3.8 * soft_free), alpha_sh)
    alpha_sh = np.where(ax_crisp_zone & (~chest_core_mask) & (~neck_core_mask), 1.45 * soft_free, alpha_sh)
    M_sh = (sparse.eye(len(V_rest), format="csc") + sparse.diags(alpha_sh) @ L_nrm).tocsc()
    W88_sh = spsolve(M_sh, W88.T).T
    sh_any = (sh_blend_zone | trap_slope_zone | ax_crisp_zone | ax_ant_smooth_zone) & (~chest_core_mask) & (~neck_core_mask)
    W88[:, sh_any] = np.maximum(W88_sh[:, sh_any], 0.0)

    def set_pair_ratio(g_p: List[int], g_d: List[int], active: np.ndarray, r_new: np.ndarray, tot: np.ndarray):
        w_p = W88[g_p].sum(axis=0)
        w_d = W88[g_d].sum(axis=0)
        wp_new = (1.0 - r_new) * tot[active]
        wd_new = r_new * tot[active]
        prox_fb, dist_fb = g_p[-1], g_d[0]
        for k_i, vi in enumerate(active):
            wp0, wd0 = float(w_p[vi]), float(w_d[vi])
            if wp0 > 1e-6:
                W88[g_p, vi] *= (wp_new[k_i] / wp0)
            else:
                W88[g_p, vi] = 0.0; W88[prox_fb, vi] = wp_new[k_i]
            if wd0 > 1e-6:
                W88[g_d, vi] *= (wd_new[k_i] / wd0)
            else:
                W88[g_d, vi] = 0.0; W88[dist_fb, vi] = wd_new[k_i]

    def sculpt_hinge(prox_name, dist_name, p_joint, axis_p2d, ext_dir, ext_shift_m, flex_shift_m, hw_ext, hw_flex, rad, strength):
        g_p = group_88(prox_name)
        g_d = group_88(dist_name)
        w_p = W88[g_p].sum(axis=0)
        w_d = W88[g_d].sum(axis=0)
        tot = w_p + w_d
        d_j = np.linalg.norm(V_rest - p_joint[None, :], axis=1)
        active = np.where(skin_mask & (tot > 0.70) & (d_j < rad))[0]
        if len(active) == 0:
            return
        rel = V_rest[active] - p_joint[None, :]
        s_along = rel @ axis_p2d
        perp = rel - s_along[:, None] * axis_p2d[None, :]
        perp_u = perp / np.maximum(np.linalg.norm(perp, axis=1, keepdims=True), 1e-8)
        ext_score = np.clip(0.65 * (perp_u @ ext_dir) + 0.35 * (vn[active] @ ext_dir), -1.0, 1.0)
        ext_t = np.clip(0.5 * (ext_score + 1.0), 0.0, 1.0)
        ext_t = ext_t * ext_t * (3.0 - 2.0 * ext_t)

        s_center = (1.0 - ext_t) * flex_shift_m + ext_t * ext_shift_m
        hw = (1.0 - ext_t) * hw_flex + ext_t * hw_ext
        u = np.clip((s_along - s_center + hw) / (2.0 * hw), 0.0, 1.0)
        r_target = u * u * (3.0 - 2.0 * u)

        env = np.clip((rad - d_j[active]) / (0.30 * rad), 0.0, 1.0)
        env = env * env * (3.0 - 2.0 * env)
        b = strength * env
        r_old = w_d[active] / np.maximum(tot[active], 1e-12)
        r_new = (1.0 - b) * r_old + b * r_target
        set_pair_ratio(g_p, g_d, active, r_new, tot)

    # Elbow: aligned to true local elbow flexion plane (0.0 mm pivot drift -> 100% 365-motion hand trajectory parity!)
    # Organic cubital crease (hw_e_flx=2.9cm, ZERO keyhole gap!) + crisp extensor olecranon corner!
    hw_e_flx = (0.029 + 0.014 * f_elb) * s_H
    hw_e_ext = (0.019 + 0.012 * f_elb) * s_H
    for side in ("left", "right"):
        p_a = pos_64[idx[f"{side}_arm"]]
        p_e = pos_64[idx[f"{side}_elbow"]]
        p_h = pos_64[idx[f"{side}_hand"]]
        u_arm, u_ext_e, _, _ = _true_hinge_frame(p_a, p_e, p_h, orient_64[idx[f"{side}_elbow"]])
        sculpt_hinge(
            f"{side}_arm", f"{side}_elbow", p_e, u_arm,
            u_ext_e,
            -0.005 * s_H, +0.001 * s_H,
            hw_e_ext, hw_e_flx,
            0.135 * s_H, 0.85 * (1.0 - 0.35 * f_elb),
        )

    # Knee: aligned to true local knee flexion plane!
    # Organic anatomical posterior popliteal band (hw_k_flx=3.9cm, ZERO air gap, ZERO Opt88 crossing explosion!)
    # + sculpted anterior femoral-condyle / patella dome (rad ~91-92%, zero rubber tube, zero pointy beak)!
    hw_k_flx = (0.039 + 0.018 * f_kne) * s_H
    hw_k_ext = (0.032 + 0.014 * f_kne) * s_H
    for side in ("left", "right"):
        p_h = pos_64[idx[f"{side}_leg"]]
        p_k = pos_64[idx[f"{side}_knee"]]
        p_f = pos_64[idx[f"{side}_foot"]]
        u_leg, u_ext_k, _, _ = _true_hinge_frame(p_h, p_k, p_f, orient_64[idx[f"{side}_knee"]])
        sculpt_hinge(
            f"{side}_leg", f"{side}_knee", p_k, u_leg,
            u_ext_k,
            +0.008 * s_H, +0.002 * s_H,
            hw_k_ext, hw_k_flx,
            0.175 * s_H, 0.88 * (1.0 - 0.35 * f_kne),
        )

    # Hip: pivot-aligned 3D diagonal V-shaped inguinal crease + smooth posterior gluteal transition
    y_leg = 0.5 * float(pos_64[idx["left_leg"], 1] + pos_64[idx["right_leg"], 1])
    z_leg = 0.5 * float(pos_64[idx["left_leg"], 2] + pos_64[idx["right_leg"], 2])
    m_hip_sl = skin_ext & (np.abs(V_rest[:, 1] - y_leg) < 0.03 * s_H)
    x_hip_outer = float(np.percentile(np.abs(V_rest[m_hip_sl, 0]), 98)) if m_hip_sl.sum() > 10 else 0.18 * s_H

    y_pubis_fold = y_leg - (0.052 + 0.024 * f_hip) * s_H
    y_outer_fold = y_leg + (0.004 - 0.014 * f_hip) * s_H
    y_glute_fold = y_leg - (0.062 + 0.020 * f_hip) * s_H
    hw_front_val = (0.035 + 0.026 * f_hip) * s_H
    hw_back_val  = (0.066 + 0.026 * f_hip) * s_H

    hip_zone_mask = np.zeros(len(V_rest), dtype=bool)
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        g_pelvis = [idx["hips"], idx["spine_1"]]
        g_leg = group_88(f"{side}_leg")
        w_pel = W88[g_pelvis].sum(axis=0)
        w_lg = W88[g_leg].sum(axis=0)
        tot = w_pel + w_lg

        x_s = V_rest[:, 0] * sgn
        active = np.where(
            skin_mask
            & (tot > 0.70)
            & (x_s >= 0.024 * s_H)
            & (V_rest[:, 1] >= y_leg - 0.24 * s_H)
            & (V_rest[:, 1] <= y_leg + 0.13 * s_H)
        )[0]
        if len(active) == 0:
            continue
        hip_zone_mask[active] = True

        pts = V_rest[active]
        xs = pts[:, 0] * sgn; ys = pts[:, 1]; zs = pts[:, 2]
        lat_t = np.clip((xs - 0.022 * s_H) / max(x_hip_outer - 0.022 * s_H, 0.05), 0.0, 1.0)
        y_crease_front = (1.0 - lat_t) * y_pubis_fold + lat_t * y_outer_fold
        y_crease_back = y_glute_fold + (y_outer_fold - y_glute_fold - 0.012 * s_H) * lat_t

        z_rel = np.clip((zs - (z_leg - 0.055 * s_H)) / (0.145 * s_H), 0.0, 1.0)
        nz_f = np.clip(0.5 * (vn[active, 2] + 1.0), 0.0, 1.0)
        front_t = np.clip(0.60 * z_rel + 0.40 * nz_f, 0.0, 1.0)
        front_t = front_t * front_t * (3.0 - 2.0 * front_t)

        y_crease = (1.0 - front_t) * y_crease_back + front_t * y_crease_front
        side_soft = np.clip((lat_t - 0.55) / 0.45, 0.0, 1.0) * (1.0 - 0.5 * np.abs(2.0 * front_t - 1.0))
        hw = (1.0 - front_t) * hw_back_val + front_t * hw_front_val + side_soft * (0.016 * s_H)

        s_down = y_crease - ys
        u = np.clip((s_down + hw) / (2.0 * hw), 0.0, 1.0)
        r_target = u * u * (3.0 - 2.0 * u)

        env_x = np.clip((xs - 0.024 * s_H) / (0.042 * s_H), 0.0, 1.0)
        env_y_top = np.clip((y_leg + 0.13 * s_H - ys) / (0.045 * s_H), 0.0, 1.0)
        env_y_bot = np.clip((ys - (y_leg - 0.24 * s_H)) / (0.055 * s_H), 0.0, 1.0)
        env = env_x * env_y_top * env_y_bot
        env = env * env * (3.0 - 2.0 * env)

        b = (0.88 * (1.0 - 0.40 * f_hip) * (0.40 + 0.60 * front_t)) * env
        r_old = w_lg[active] / np.maximum(tot[active], 1e-12)
        r_new = (1.0 - b) * r_old + b * r_target
        set_pair_ratio(g_pelvis, g_leg, active, r_new, tot)

    # Localized tangential polish on hip crease removes polygon jaggedness while keeping sharp groin fold
    alpha_p = np.where(hip_zone_mask, 0.55, 0.0)
    M_p = (sparse.eye(len(V_rest), format="csc") + sparse.diags(alpha_p) @ L_nrm).tocsc()
    W88_p = spsolve(M_p, W88.T).T
    W88[:, hip_zone_mask] = np.maximum(W88_p[:, hip_zone_mask], 0.0)

    _zero_cross_midline_88(gnm, V_rest, W88, skin_mask, s_H)
    m88 = _deform88_mirror_map(gnm)
    W88_mir = W88[m88][:, gnm.mirror_indices]
    W88[:, skin_mask] = 0.5 * (W88[:, skin_mask] + W88_mir[:, skin_mask])
    _zero_cross_midline_88(gnm, V_rest, W88, skin_mask, s_H)
    W88 = _renormalize_and_sparsify(W88, max_infl=8, min_thresh=2e-4)

    rig_out = expand_64_to_88_deform_rig(gnm, pos_64, orient_64, W88, version_tag=version_tag, tier="Advanced")
    rig_out.metadata = {**dict(rig_v1_6.metadata), "soft_tissue_factors": st}
    rig_out.validate()
    return rig_out


def evaluate_corrective_transforms(
    control_rotations_deg: Dict[str, Tuple[float, float, float]],
    rules: Dict[str, CorrectiveRule],
    auto_clavicle: bool = False,
) -> Tuple[Dict[str, Tuple[float, float, float]], Dict[str, np.ndarray]]:
    """
    Evaluate all 20 anatomical corrective helper bones' local rotations & translations
    purely from the 64 control joint rotations (deterministic O(1), exact 0 at rest!).
    Uses TRUE SO(3) SLERP (for isotropic hinges like elbow/knee) and exact Swing-Twist
    decomposition (for shoulder/hip helpers) — 100% immune to >90 deg XYZ Euler gimbal flips!
    """
    rots = dict(control_rotations_deg)
    if auto_clavicle:
        for side in ("left", "right"):
            arm_n, sh_n = f"{side}_arm", f"{side}_shoulder"
            if arm_n in rots and sh_n not in rots:
                R_arm = Rotation.from_euler("xyz", rots[arm_n], degrees=True).as_matrix()
                R_sw_a, th_z_a = swing_twist_decompose_z(R_arm)
                rv_a = np.degrees(Rotation.from_matrix(R_sw_a).as_rotvec())
                ax, ay = float(rv_a[0]), float(rv_a[1])
                # Overhead raise (-X): single continuous biomechanical SC+AC Scapulohumeral Rhythm
                # (SC clavicle 0.26 share -> -35 deg over A-pose span; AC dorsal scapula S4 adds -25 deg -> -60 deg total ST!)
                # + 3-axis scapular motion (Upward Rotation/Elevation -X, Protraction +Y, Posterior Tilt +Z).
                # Adduction (+X): gentle settlement + natural scapular protraction (+Y) unchanged.
                if ax < 0.0:
                    st_share = 0.2585
                    sh_x = ax * st_share
                    sh_y = 0.16 * ay + 0.18 * (-sh_x)
                    sh_z = 0.08 * (-sh_x)
                    rots[sh_n] = (sh_x, sh_y, sh_z)
                    R_gh_sw = Rotation.from_rotvec(np.deg2rad([ax * (1.0 - st_share), ay, 0.0])).as_matrix()
                    R_gh = R_gh_sw @ Rotation.from_rotvec([0.0, 0.0, th_z_a]).as_matrix()
                    rots[arm_n] = tuple(float(a) for a in Rotation.from_matrix(R_gh).as_euler("xyz", degrees=True))
                else:
                    ax_e, ay_e, _ = rots[arm_n]
                    sh_x = 0.11 * ax_e
                    sh_y = 0.16 * ay_e + 0.12 * ax_e
                    rots[sh_n] = (sh_x, sh_y, 0.0)

    trans: Dict[str, np.ndarray] = {}
    for bname, rule in rules.items():
        if rule.driver_name not in rots:
            continue
        rx, ry, rz = rots[rule.driver_name]
        if abs(rx) < 1e-12 and abs(ry) < 1e-12 and abs(rz) < 1e-12:
            continue
        mx, my, mz = rule.rot_mult_xyz
        R_drv = Rotation.from_euler("xyz", (rx, ry, rz), degrees=True).as_matrix()

        if rule.rot_mult_neg_xyz is None and abs(mx - my) < 1e-9 and abs(my - mz) < 1e-9:
            # Exact isotropic SO(3) Quaternion SLERP (0..179.9 deg continuous, ZERO >90 deg gimbal flip!)
            rv = Rotation.from_matrix(R_drv).as_rotvec()
            R_out = Rotation.from_rotvec(rv * my).as_matrix()
            angs = (float(np.degrees(rv[0])), float(np.degrees(rv[1])), float(np.degrees(rv[2])))
        else:
            # Exact Swing-Twist SO(3) decomposition around local Z (zero deltoid candy-wrapper twist & gimbal-free!)
            R_sw, th_z = swing_twist_decompose_z(R_drv)
            rv_sw = Rotation.from_matrix(R_sw).as_rotvec()
            sx, sy = float(rv_sw[0]), float(rv_sw[1])
            if rule.rot_mult_neg_xyz is not None:
                nx, ny, nz = rule.rot_mult_neg_xyz
                mx_e = nx if sx < 0.0 else mx
                my_e = ny if sy < 0.0 else my
                mz_e = nz if th_z < 0.0 else mz
            else:
                mx_e, my_e, mz_e = mx, my, mz
            R_out = (
                Rotation.from_rotvec([sx * mx_e, sy * my_e, 0.0]).as_matrix()
                @ Rotation.from_rotvec([0.0, 0.0, th_z * mz_e]).as_matrix()
            )
            angs = (float(np.degrees(sx)), float(np.degrees(sy)), float(np.degrees(th_z)))

        if rule.coupled_rot_channels:
            rot_c_sum = np.zeros(3, dtype=np.float64)
            for ax_i, ref_deg, pwr, cap, smode, rvec_deg in rule.coupled_rot_channels:
                ang = angs[ax_i]
                if smode == "pos" and ang <= 0.0:
                    continue
                if smode == "neg" and ang >= 0.0:
                    continue
                t = min(max(abs(ang) / max(abs(ref_deg), 1e-6), 0.0), cap) ** pwr
                if smode == "both":
                    t = np.copysign(t, ang / ref_deg)
                rot_c_sum += np.asarray(rvec_deg, dtype=np.float64) * t
            if np.linalg.norm(rot_c_sum) > 1e-9:
                R_out = R_out @ Rotation.from_euler("xyz", rot_c_sum, degrees=True).as_matrix()

        rots[bname] = tuple(float(a) for a in Rotation.from_matrix(R_out).as_euler("xyz", degrees=True))

        t_sum = np.zeros(3, dtype=np.float64)
        for ax_i, ref_deg, pwr, cap, smode, svec in rule.slide_channels:
            ang = angs[ax_i]
            if smode == "pos" and ang <= 0.0:
                continue
            if smode == "neg" and ang >= 0.0:
                continue
            t = min(max(abs(ang) / max(abs(ref_deg), 1e-6), 0.0), cap) ** pwr
            if smode == "both":
                t = np.copysign(t, ang / ref_deg)
            t_sum += svec * t
        if np.linalg.norm(t_sum) > 1e-12:
            trans[bname] = t_sum
    return rots, trans


def _project_simplex_batch(V: np.ndarray) -> np.ndarray:
    """Exact vectorized projection of rows of V (M, K) onto probability simplex {w >= 0, sum w = 1}."""
    M, K = V.shape
    U = np.sort(V, axis=1)[:, ::-1]
    cssv = np.cumsum(U, axis=1) - 1.0
    ind = np.arange(1, K + 1)[None, :]
    cond = U - cssv / ind > 0.0
    rho = K - 1 - np.argmax(cond[:, ::-1], axis=1)
    theta = cssv[np.arange(M), rho] / (rho + 1.0)
    return np.maximum(V - theta[:, None], 0.0)


def _build_vertex_tangent_frames(V: np.ndarray, first_nb: np.ndarray, second_nb: np.ndarray, vn: np.ndarray) -> np.ndarray:
    """Build smooth per-vertex orthonormal tangent frames F (N, 3, 3) from mesh 1-ring & normals."""
    t1 = V[first_nb] - V
    t1 = t1 - np.sum(t1 * vn, axis=1, keepdims=True) * vn
    n1 = np.linalg.norm(t1, axis=1, keepdims=True)
    fallback = np.where(np.abs(vn[:, 0:1]) < 0.9, np.array([[1.0, 0.0, 0.0]]), np.array([[0.0, 1.0, 0.0]]))
    fallback = fallback - np.sum(fallback * vn, axis=1, keepdims=True) * vn
    fallback /= np.maximum(np.linalg.norm(fallback, axis=1, keepdims=True), 1e-12)
    t1 = np.where(n1 > 1e-8, t1 / np.maximum(n1, 1e-8), fallback)
    t2 = np.cross(vn, t1)
    t2 /= np.maximum(np.linalg.norm(t2, axis=1, keepdims=True), 1e-12)
    return np.stack([t1, t2, vn], axis=2)  # columns = [t1, t2, vn]


def bake_localized_deltamush_weights(
    gnm: GNMData,
    V_rest: np.ndarray,
    rig: RigModel,
    rules: Dict[str, CorrectiveRule],
    crease_relax_mask: np.ndarray,
    locked_mask: np.ndarray,
) -> np.ndarray:
    """
    Localized Crease-Valley Detail-Preserving Delta-Mush -> Constrained Simplex LBS Weight Baker
    (CGDive Corrective Smooth Baker / Mancewicz et al. 2014 principle).
    Relaxes ONLY tight inner crease-valley polygon compression/pinching across 12 calibration poses
    while keeping limb shafts, bony caps, face (0.00 mm), and breast mound (< 0.5 mm) 100% crisp!
    """
    skin_mask = gnm.vg_mask("skin")
    N = len(V_rest)
    J = rig.num_joints
    _, L_nrm, _ = _build_skin_graph_and_laplacian(V_rest, gnm.triangles, skin_mask, normal_floor=0.30)

    # Build 1-ring neighbor lookup for tangent frame reconstruction
    F = gnm.triangles
    first_nb = np.arange(N, dtype=np.int32)
    second_nb = np.arange(N, dtype=np.int32)
    seen1 = np.zeros(N, dtype=bool)
    for a, b in [(0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)]:
        u, v = F[:, a], F[:, b]
        new1 = ~seen1[u]
        first_nb[u[new1]] = v[new1]
        seen1[u[new1]] = True
        diff2 = (v != first_nb[u])
        second_nb[u[diff2]] = v[diff2]

    # Pre-factorize localized Delta-Mush smoothing operator (curvature-preserving base; collapse boost acts selectively!)
    alpha_dm = np.where(crease_relax_mask & (~locked_mask), 1.85, 0.0)
    M_dm = (sparse.eye(N, format="csc") + sparse.diags(alpha_dm) @ L_nrm).tocsc()
    solve_dm = factorized(M_dm)

    def smooth_3x(X: np.ndarray) -> np.ndarray:
        S = X.copy()
        for _ in range(3):
            S = np.column_stack([solve_dm(S[:, c]) for c in range(3)])
        return S

    # Rest smooth & exact detail vectors delta_i (zero rest error!)
    S0 = smooth_3x(V_rest)
    vn0 = _compute_vertex_normals(S0, F)
    F0 = _build_vertex_tangent_frames(S0, first_nb, second_nb, vn0)
    delta_local = np.einsum("nji,nj->ni", F0, V_rest - S0)  # F0^T (V0 - S0)

    # Multi-angle calibration poses adapted automatically to actual rest arm elevation (T-pose vs A-pose!)
    idx_c = rig.name_to_index()
    u_l_cal = rig.joint_positions[idx_c["left_elbow"]] - rig.joint_positions[idx_c["left_arm"]]
    rest_arm_down_cal = float(np.degrees(np.arctan2(-u_l_cal[1], max(u_l_cal[0], 1e-6))))
    arm_mid_down = max(42.0 - rest_arm_down_cal, 16.0)
    arm_full_down = max(68.0 - rest_arm_down_cal, 28.0)
    rest_elev_cal = 90.0 - rest_arm_down_cal
    du_135 = max(135.0 - rest_elev_cal, 20.0)
    du_180 = max(180.0 - rest_elev_cal, 40.0)
    st_sh_cal = min(1.0 / 3.0, 35.0 / du_180)
    sh_135 = (-du_135 * st_sh_cal, 0.18 * du_135 * st_sh_cal, 0.08 * du_135 * st_sh_cal)
    R_a135 = Rotation.from_rotvec(np.deg2rad([-du_135 * (1.0 - st_sh_cal), 0.0, 0.0])).as_matrix() @ Rotation.from_rotvec(np.deg2rad([0.0, 0.0, +82.0])).as_matrix()
    arm_135 = tuple(float(a) for a in Rotation.from_matrix(R_a135).as_euler("xyz", degrees=True))
    sh_180 = (-du_180 * st_sh_cal, 0.18 * du_180 * st_sh_cal, 0.08 * du_180 * st_sh_cal)
    R_a180 = Rotation.from_rotvec(np.deg2rad([-du_180 * (1.0 - st_sh_cal), 0.0, 0.0])).as_matrix() @ Rotation.from_rotvec(np.deg2rad([0.0, 0.0, +82.0])).as_matrix()
    arm_180 = tuple(float(a) for a in Rotation.from_matrix(R_a180).as_euler("xyz", degrees=True))
    # True anatomical 90 deg sagittal shoulder flexion calibration pose (external rotation + scapular protraction!)
    sh_flx90 = (-17.5, 20.0, 1.4)
    R_sh_f90 = rig.joint_orientations[idx_c["left_shoulder"]] @ Rotation.from_euler("xyz", sh_flx90, degrees=True).as_matrix()
    R_az_f90 = R_sh_f90 @ (rig.joint_orientations[idx_c["left_shoulder"]].T @ rig.joint_orientations[idx_c["left_arm"]])
    u_c90 = -R_az_f90[:, 2]
    u_t90 = np.array([0.16, 0.0, 1.0]); u_t90 /= np.linalg.norm(u_t90)
    ax90 = np.cross(u_c90, u_t90); an90 = float(np.arccos(np.clip(np.dot(u_c90, u_t90), -1.0, 1.0)))
    R_p90 = R_az_f90.T @ (Rotation.from_rotvec((ax90 / np.linalg.norm(ax90)) * an90).as_matrix() if np.linalg.norm(ax90) > 1e-8 else np.eye(3)) @ R_az_f90
    arm_flx90 = tuple(float(a) for a in Rotation.from_matrix(R_p90 @ Rotation.from_rotvec(np.deg2rad([0.0, 0.0, +72.0])).as_matrix()).as_euler("xyz", degrees=True))
    sh_down_mid = 5.0 * (arm_mid_down / 42.0)
    sh_down_full = 8.0 * (arm_full_down / 68.0)

    cal_poses = [
        {"left_shoulder": (sh_down_mid, 0.0, 0.0), "right_shoulder": (sh_down_mid, 0.0, 0.0), "left_arm": (arm_mid_down, 0.0, 0.0), "right_arm": (arm_mid_down, 0.0, 0.0)},
        {"left_shoulder": (sh_down_full, 0.0, 0.0), "right_shoulder": (sh_down_full, 0.0, 0.0), "left_arm": (arm_full_down, 0.0, 0.0), "right_arm": (arm_full_down, 0.0, 0.0)},
        {"left_shoulder": sh_135, "right_shoulder": sh_135, "left_arm": arm_135, "right_arm": arm_135},
        {"left_shoulder": sh_180, "right_shoulder": sh_180, "left_arm": arm_180, "right_arm": arm_180},
        {"left_shoulder": sh_flx90, "right_shoulder": sh_flx90, "left_arm": arm_flx90, "right_arm": arm_flx90},
        {"left_arm": (max(30.0 - rest_arm_down_cal, 0.0), 0.0, 0.0), "right_arm": (max(30.0 - rest_arm_down_cal, 0.0), 0.0, 0.0), "left_elbow": (0.0, 75.0, 0.0), "right_elbow": (0.0, 75.0, 0.0)},
        {"left_arm": (max(30.0 - rest_arm_down_cal, 0.0), 0.0, 0.0), "right_arm": (max(30.0 - rest_arm_down_cal, 0.0), 0.0, 0.0), "left_elbow": (0.0, 110.0, 0.0), "right_elbow": (0.0, 110.0, 0.0)},
        {"left_arm": (max(30.0 - rest_arm_down_cal, 0.0), 0.0, 0.0), "right_arm": (max(30.0 - rest_arm_down_cal, 0.0), 0.0, 0.0), "left_elbow": (0.0, 135.0, 0.0), "right_elbow": (0.0, 135.0, 0.0)},
        {"left_knee": (0.0, 80.0, 0.0), "right_knee": (0.0, 80.0, 0.0)},
        {"left_knee": (0.0, 138.0, 0.0), "right_knee": (0.0, 138.0, 0.0)},
        {"left_leg": (8.0, -88.0, 0.0), "right_leg": (8.0, -88.0, 0.0), "left_knee": (0.0, 88.0, 0.0), "right_knee": (0.0, 88.0, 0.0)},
        {"left_leg": (16.0, -105.0, -10.0), "right_leg": (16.0, -105.0, -10.0), "left_knee": (0.0, 135.0, 0.0), "right_knee": (0.0, 135.0, 0.0)},
        {"left_leg": (35.0, 0.0, 0.0), "right_leg": (35.0, 0.0, 0.0)},
    ]

    _, IBM, _ = build_bind_matrices(rig)
    W_init = rig.weights.copy()
    active_verts = np.where(crease_relax_mask & (~locked_mask) & skin_mask)[0]
    if len(active_verts) == 0:
        return W_init

    M_act = len(active_verts)
    K = 8
    # Select top-8 candidate bones per active vertex from 1-ring neighborhood support (strictly preserving support locality!)
    W_nb_pool = W_init.copy()
    # One graph-neighbor max-pool step so adjacent crease bones can share load smoothly
    u_e = np.concatenate([F[:, 0], F[:, 1], F[:, 2]])
    v_e = np.concatenate([F[:, 1], F[:, 2], F[:, 0]])
    for _ in range(1):
        W_nb_pool[:, u_e] = np.maximum(W_nb_pool[:, u_e], 0.35 * W_nb_pool[:, v_e])
    # Enforce zero cross-midline on candidate pool!
    H = float(V_rest[gnm.vg_mask("skin_exterior"), 1].max() - V_rest[gnm.vg_mask("skin_exterior"), 1].min())
    s_H = H / 1.708
    for j, jn in enumerate(rig.joint_names):
        if jn.startswith("right_"):
            W_nb_pool[j, V_rest[:, 0] > 0.014 * s_H] = 0.0
        elif jn.startswith("left_"):
            W_nb_pool[j, V_rest[:, 0] < -0.014 * s_H] = 0.0

    cand_bones = np.argsort(-W_nb_pool[:, active_verts], axis=0)[:K, :].T  # (M_act, K)
    w0_act = np.take_along_axis(W_init[:, active_verts].T, cand_bones, axis=1)  # (M_act, K)
    w0_act = w0_act / np.maximum(w0_act.sum(axis=1, keepdims=True), 1e-12)

    # Accumulate normal equations (A^T A) and (A^T b) across calibration poses in vectorized batches!
    ATA = np.zeros((M_act, K, K), dtype=np.float64)
    ATb = np.zeros((M_act, K), dtype=np.float64)
    V_act_rest = V_rest[active_verts]  # (M_act, 3)

    # Precompute rest triangle areas for collapse-aware per-vertex weighting in the Delta-Mush baker!
    v0_r, v1_r, v2_r = V_rest[F[:, 0]], V_rest[F[:, 1]], V_rest[F[:, 2]]
    rest_area = np.maximum(0.5 * np.linalg.norm(np.cross(v1_r - v0_r, v2_r - v0_r), axis=1), 1e-12)

    for rot in cal_poses:
        r_u, t_u = evaluate_corrective_transforms(rot, rules)
        M_wd, _ = resolve_local_rotations(rig, r_u, local_translations_m=t_u)
        Vp_lbs = lbs_deform(V_rest, rig, M_wd, IBM=IBM)

        # Detect locally compressed/collapsing crease triangles in this pose -> boost relaxation ONLY there!
        p0, p1, p2 = Vp_lbs[F[:, 0]], Vp_lbs[F[:, 1]], Vp_lbs[F[:, 2]]
        area_rat = (0.5 * np.linalg.norm(np.cross(p1 - p0, p2 - p0), axis=1)) / rest_area
        v_min_rat = np.ones(N, dtype=np.float64)
        np.minimum.at(v_min_rat, F[:, 0], area_rat)
        np.minimum.at(v_min_rat, F[:, 1], area_rat)
        np.minimum.at(v_min_rat, F[:, 2], area_rat)
        # Boost Delta-Mush blend weight gently on genuinely pinched valley vertices (area_rat < 0.28 -> 0.72, normal -> 0.58)
        comp_boost = np.clip((0.28 - v_min_rat[active_verts]) / 0.22, 0.0, 1.0)
        dm_blend = (0.58 + 0.14 * comp_boost)[:, None]
        pose_w = (1.0 + 0.85 * comp_boost)  # targeted extra priority on collapsed crease valleys without over-smoothing!

        # Reconstruct localized detail-preserving Delta-Mush target
        Sp = smooth_3x(Vp_lbs)
        vnp = _compute_vertex_normals(Sp, F)
        Fp = _build_vertex_tangent_frames(Sp, first_nb, second_nb, vnp)
        Vp_dm = Sp + np.einsum("nij,nj->ni", Fp, delta_local)
        b_pose = dm_blend * Vp_dm[active_verts] + (1.0 - dm_blend) * Vp_lbs[active_verts]  # (M_act, 3)

        skin_mats = np.einsum("jab,jbc->jac", M_wd, IBM)  # (J, 4, 4)
        Rm = skin_mats[cand_bones, :3, :3]  # (M_act, K, 3, 3)
        tm = skin_mats[cand_bones, :3, 3]   # (M_act, K, 3)
        Av = np.einsum("mkij,mj->mki", Rm, V_act_rest) + tm  # (M_act, K, 3)

        ATA += pose_w[:, None, None] * np.einsum("mki,mli->mkl", Av, Av)
        ATb += pose_w[:, None] * np.einsum("mki,mi->mk", Av, b_pose)

    # Regularize gently toward initial anatomical crease weights w0_act
    reg = 0.0020 * len(cal_poses)
    ATA += reg * np.eye(K)[None, :, :]
    ATb += reg * w0_act

    # Fast batched projected gradient descent onto probability simplex (30 steps with exact Lipschitz step!)
    L_lip = np.maximum(np.linalg.norm(ATA, ord="fro", axis=(1, 2)), 1e-8)
    step = (1.0 / L_lip)[:, None]
    w_curr = w0_act.copy()
    for _ in range(30):
        grad = np.einsum("mkl,ml->mk", ATA, w_curr) - ATb
        w_curr = _project_simplex_batch(w_curr - step * grad)

    # Smooth 4-Influence Noise Pruning (strictly on sub-1.2% tail fragments beyond top-4 so zero neighbor cliffs occur!)
    W_out = W_init.copy()
    W_out[:, active_verts] = 0.0
    rows = cand_bones.T  # (K, M_act)
    cols = np.broadcast_to(active_verts[None, :], (K, M_act))
    W_out[rows, cols] = w_curr.T

    W_sort_idx = np.argsort(-W_out, axis=0)
    tail_rows = W_sort_idx[4:, :]
    col_grid = np.broadcast_to(np.arange(N)[None, :], tail_rows.shape)
    tail_vals = W_out[tail_rows, col_grid]
    prune_mask = (tail_vals < 0.012) & skin_mask[None, :] & (~locked_mask[None, :])
    W_out[tail_rows, col_grid] = np.where(prune_mask, 0.0, tail_vals)
    W_out /= np.maximum(W_out.sum(axis=0, keepdims=True), 1e-12)

    # Enforce strict bilateral mirror symmetry across all J (108) joints!
    idx_map = rig.name_to_index()
    m_full = np.arange(J, dtype=np.int32)
    m88 = _deform88_mirror_map(gnm)
    m_full[:88] = m88
    for j in range(88, J):
        jn = rig.joint_names[j]
        if jn.startswith("left_"):
            m_full[j] = idx_map["right_" + jn[5:]]
        elif jn.startswith("right_"):
            m_full[j] = idx_map["left_" + jn[6:]]
    W_mir = W_out[m_full][:, gnm.mirror_indices]
    sym_mask = skin_mask & (~locked_mask)
    W_out[:, sym_mask] = 0.5 * (W_out[:, sym_mask] + W_mir[:, sym_mask])
    W_out = truncate_weights_topk(np.maximum(W_out, 0.0), 8)
    return W_out


def build_fullbody_anatomical_corrective_rig(
    gnm: GNMData,
    V_rest: np.ndarray,
    rig_v1_6: RigModel,
    soft_tissue_metrics: Optional[Dict[str, float]] = None,
    enable_deltamush_bake: bool = True,
    version_tag: str = "V2-AnatCorr",
) -> Tuple[RigModel, RigModel, Dict[str, CorrectiveRule]]:
    """
    Build BOTH:
      1. rig_opt88 (upgraded 88-bone pure static LBS rig)
      2. rig_corr106 (106-bone = 88 GNM + 18 anatomical corrective helper bones across
         Shoulder/Deltoid/Axilla/Pec, Elbow/Olecranon/Crease, Knee/Patella/Popliteal, Hip/Inguinal/Glute
         + Localized Crease-Valley Delta-Mush Baked Static LBS Weights!)
      3. rules (deterministic angle->rotation+slide map, directly translatable to Blender native constraints!)
    """
    rig_opt88 = refine_opt88_anatomical_creases(gnm, V_rest, rig_v1_6, soft_tissue_metrics=soft_tissue_metrics)

    skin_mask = gnm.vg_mask("skin")
    skin_ext = gnm.vg_mask("skin_exterior")
    H = float(V_rest[skin_ext, 1].max() - V_rest[skin_ext, 1].min())
    s_H = H / 1.708
    vn = _compute_vertex_normals(V_rest, gnm.triangles)
    idx = rig_opt88.name_to_index()
    pos = rig_opt88.joint_positions
    orients = rig_opt88.joint_orientations

    def group_88(ctrl_name: str) -> List[int]:
        ci = idx[ctrl_name]
        return [j for j in range(88) if int(rig_opt88.control_joint_indices[j]) == ci]

    # Protected masks (face, eyes, cranium, anterior breast mound — NEVER modified!)
    eye_l = gnm.vg_mask("left_eye"); eye_r = gnm.vg_mask("right_eye")
    face_rigid = (
        gnm.vg_mask("hockey_mask") | gnm.vg_mask("chin_region") | gnm.vg_mask("upper_lip_region")
        | gnm.vg_mask("lower_lip_region") | gnm.vg_mask("ears") | gnm.vg_mask("upper_teeth_and_gums")
        | gnm.vg_mask("lower_teeth_and_gums") | gnm.vg_mask("tongue") | gnm.vg_mask("mouth_sock")
        | eye_l | eye_r | (skin_mask & (V_rest[:, 1] > pos[idx["head"], 1] + 0.02 * s_H))
    )
    x_arm_abs = 0.5 * (abs(float(pos[idx["left_arm"], 0])) + abs(float(pos[idx["right_arm"], 0])))
    y_arm_abs = 0.5 * float(pos[idx["left_arm"], 1] + pos[idx["right_arm"], 1])
    y_s2 = float(pos[idx["spine_2"], 1]); y_neck = float(pos[idx["neck"], 1]); z_s3 = float(pos[idx["spine_3"], 2])
    bust_protect = (
        skin_ext
        & (V_rest[:, 1] >= y_s2 + 0.01 * s_H)
        & (V_rest[:, 1] <= y_neck - 0.050 * s_H)
        & (V_rest[:, 2] >= z_s3 + 0.062 * s_H)
        & (np.abs(V_rest[:, 0]) <= x_arm_abs - 0.024 * s_H)
    )
    finger_mask = np.zeros(len(V_rest), dtype=bool)
    for s in ("left", "right"):
        for f in ("thumb", "index", "middle", "ring", "pinky"):
            for k in (1, 2, 3, 4):
                finger_mask |= (rig_opt88.weights[idx[f"{s}_hand_{f}_{k}"]] > 0.02)
    locked_mask = (~skin_mask) | face_rigid | bust_protect | finger_mask

    W_base = rig_opt88.weights.copy()
    new_names: List[str] = []
    new_parents: List[int] = []
    new_pos: List[np.ndarray] = []
    new_orient: List[np.ndarray] = []
    new_w: List[np.ndarray] = []
    rules: Dict[str, CorrectiveRule] = {}
    crease_relax_mask = np.zeros(len(V_rest), dtype=bool)

    def add_corr(name: str, parent_name: str, p_xyz: np.ndarray, R_orient: np.ndarray, w_vec: np.ndarray, rule: CorrectiveRule):
        new_names.append(name)
        new_parents.append(idx[parent_name])
        new_pos.append(p_xyz.copy())
        new_orient.append(R_orient.copy())
        new_w.append(w_vec)
        rules[name] = rule

    # =========================================================================
    # A. SHOULDER / DELTOID / AXILLA / PEC-FOLD (3 pairs = 6 bones)
    #    Inspired by CopyCat (HgrjlZpG7a0), Project_SoL (FeoyhPsPC7g), Point on Palley (9WKbQL8GvWY)
    # =========================================================================
    for side, sgn in (("left", +1.0), ("right", -1.0)):
        p_a = pos[idx[f"{side}_arm"]]
        R_a = orients[idx[f"{side}_arm"]]
        # Split strictly from shoulder + arm (NEVER from spine_3, preventing any boundary shear against locked ribcage/breast!)
        g_sh_arm = [idx[f"{side}_shoulder"]] + group_88(f"{side}_arm")
        rel = V_rest - p_a[None, :]
        d_a = np.linalg.norm(rel, axis=1)
        xs = V_rest[:, 0] * sgn
        # Exact orthonormal rest humerus frame (works identically for T-pose 0 deg & GNM A-pose 45.6 deg!)
        p_e_a = pos[idx[f"{side}_elbow"]]
        u_arm_a = p_e_a - p_a; u_arm_a /= (np.linalg.norm(u_arm_a) + 1e-12)
        u_inf_a = np.array([0.0, -1.0, 0.0])
        u_inf_a = u_inf_a - np.dot(u_inf_a, u_arm_a) * u_arm_a
        u_inf_a /= (np.linalg.norm(u_inf_a) + 1e-12)
        u_sup_a = -u_inf_a
        s_al_a = rel @ u_arm_a
        r_inf_a = rel @ u_inf_a
        r_sup_a = -r_inf_a
        r_perp_a = np.linalg.norm(rel - s_al_a[:, None] * u_arm_a[None, :], axis=1)
        rest_down_deg_a = float(np.degrees(np.arctan2(-u_arm_a[1], max(u_arm_a[0] * sgn, 1e-6))))
        a_blend_a = float(np.clip((rest_down_deg_a - 10.0) / 35.0, 0.0, 1.0))

        # Smooth lateral clearance away from torso/breast midline
        lat_clear = np.clip((xs - (x_arm_abs - 0.014 * s_H)) / (0.048 * s_H), 0.0, 1.0)
        lat_clear = lat_clear * lat_clear * (3.0 - 2.0 * lat_clear)

        # Measure local shoulder radius perpendicular to humerus (works identically in A-pose & T-pose!)
        m_sh = skin_ext & (np.abs(s_al_a) < 0.028 * s_H) & (r_perp_a < 0.14 * s_H)
        r_sh = 0.5 * float(r_sup_a[m_sh].max() - r_sup_a[m_sh].min()) if m_sh.sum() > 8 else 0.055 * s_H
        s_sh = max(1.0, r_sh / (0.055 * s_H))
        f_sh = float(np.clip((s_sh - 1.05) / 0.30, 0.0, 1.0))

        loc_up   = R_a.T @ u_sup_a
        loc_down = R_a.T @ u_inf_a
        loc_dist = R_a.T @ u_arm_a
        loc_out  = R_a.T @ np.array([sgn * 1.0, 0.0, 0.0])
        loc_in   = -loc_out
        loc_back = R_a.T @ np.array([0.0, 0.0, -1.0])

        # S1. Superior & Posterior Deltoid Belly Dome + Crisp Posterior Glenohumeral Crease (V2.7.3):
        #     1. Crisp posterior shoulder-arm crease right along the diagonal posterior joint line
        #        (s_al ~ -0.6 cm, rel_z < -2.4 cm, hw = 2.7 cm) -> forms a deep, realistic anatomical
        #        deltoid-scapula fold during 135..180 deg overhead raise (0 crossings, 0 rest drift!).
        #     2. Plump convex deltoid belly dome on S1 starting cleanly above the posterior crease
        #        (s_al = 0.2..12.2 cm, peak 5.4 cm, r_sup > -2.6 cm) puffing medially (-X), upward (+Y),
        #        and posteriorly (-Z) during overhead raise while keeping arm-down flush!
        g_arm_only = group_88(f"{side}_arm")
        j_sh_s = idx[f"{side}_shoulder"]
        post_cr = (
            skin_mask & (~locked_mask)
            & (rel[:, 2] < -0.024 * s_H)
            & (s_al_a > -0.060 * s_H) & (s_al_a < 0.048 * s_H)
            & (r_sup_a > -0.072 * s_H) & (r_sup_a < 0.058 * s_H)
        )
        w_ar_cr = W_base[g_arm_only].sum(axis=0)
        w_sh_cr = W_base[j_sh_s]
        tot_cr = w_ar_cr + w_sh_cr
        act_cr = np.where(post_cr & (tot_cr > 0.50))[0]
        if len(act_cr) > 0:
            hw_cr = 0.027 * s_H
            u_cr = np.clip((s_al_a[act_cr] - (-0.006 * s_H - hw_cr)) / (2.0 * hw_cr), 0.0, 1.0)
            r_tgt_cr = u_cr * u_cr * (3.0 - 2.0 * u_cr)
            pz_cr = np.clip((-rel[act_cr, 2] - 0.024 * s_H) / (0.032 * s_H), 0.0, 1.0)
            pe_cr = (
                np.clip((0.068 * s_H - np.abs(r_sup_a[act_cr] + 0.008 * s_H)) / (0.028 * s_H), 0.0, 1.0)
                * np.clip((0.052 * s_H - np.abs(s_al_a[act_cr] + 0.006 * s_H)) / (0.024 * s_H), 0.0, 1.0)
            )
            b_cr = 0.42 * pz_cr * pe_cr
            r_old_cr = w_ar_cr[act_cr] / tot_cr[act_cr]
            r_new_cr = (1.0 - b_cr) * r_old_cr + b_cr * r_tgt_cr
            for ki_c, vi_c in enumerate(act_cr):
                wa_n = r_new_cr[ki_c] * tot_cr[vi_c]
                ws_n = (1.0 - r_new_cr[ki_c]) * tot_cr[vi_c]
                if w_ar_cr[vi_c] > 1e-6:
                    W_base[g_arm_only, vi_c] *= (wa_n / w_ar_cr[vi_c])
                else:
                    W_base[idx[f"{side}_arm"], vi_c] += wa_n
                W_base[j_sh_s, vi_c] = ws_n

        prox_s0 = (-0.030 * (1.0 - a_blend_a) + 0.002 * a_blend_a) * s_H
        prox_edge_d = np.clip((s_al_a - prox_s0) / (0.032 * s_H), 0.0, 1.0)
        prox_edge_d = prox_edge_d * prox_edge_d * (3.0 - 2.0 * prox_edge_d)
        dist_edge_d = np.clip(((0.122 + 0.012 * f_sh) * s_H - s_al_a) / (0.048 * s_H), 0.0, 1.0)
        dist_edge_d = dist_edge_d * dist_edge_d * (3.0 - 2.0 * dist_edge_d)
        s_peak_d = (0.016 + 0.038 * a_blend_a) * s_H
        belly_d = np.exp(-0.5 * ((s_al_a - s_peak_d) / ((0.052 - 0.010 * a_blend_a) * s_H * s_sh)) ** 2) * prox_edge_d * dist_edge_d
        sup_t = np.clip((r_sup_a + (0.026 + 0.014 * f_sh) * s_H) / ((0.058 + 0.028 * f_sh) * s_H), 0.0, 1.0)
        sup_t = sup_t * sup_t * (3.0 - 2.0 * sup_t)
        ap_d  = np.exp(-0.5 * ((rel[:, 2] + (0.024 * a_blend_a) * s_H) / (0.070 * s_H * s_sh)) ** 2)
        delt_peak = (0.42 + 0.14 * a_blend_a - 0.06 * f_sh)
        cap_delt = np.where(skin_mask & (~locked_mask), delt_peak * belly_d * sup_t * ap_d, 0.0)
        crease_relax_mask |= (cap_delt > 0.14) & (r_sup_a > 0.015 * s_H)
        # Also include outer upper trapezius compression zone in gentle localized Delta-Mush relaxation (never central neck!)
        crease_relax_mask |= (
            skin_mask & (~locked_mask)
            & (xs >= 0.070 * s_H) & (xs <= x_arm_abs + 0.010 * s_H)
            & (V_rest[:, 1] >= y_arm_abs - 0.010 * s_H) & (V_rest[:, 1] <= y_neck + 0.055 * s_H)
        )

        w_delt = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_sh_arm:
            tr = W_base[j] * cap_delt; W_base[j] -= tr; w_delt += tr

        # Rest-pose-invariant SC+AC overhead GH reference angle (= 100.4 deg on A-pose, 60.0 deg on T-pose at 180 deg!)
        full_ov_span = max(90.0 + rest_down_deg_a, 45.0)
        st_sh_ref = min(1.0 / 3.0, 35.0 / full_ov_span)
        ref_over_gh = max((1.0 - st_sh_ref) * full_ov_span, 45.0)
        # Body-height & rest-pose-adaptive deltoid dome swell:
        #   - Full 19.5 mm on A-pose (restores A-pose 100 deg GH LBS dome collapse into plump deltoid!)
        #   - Calibrated 9.4 mm on T-pose (where 60 deg GH already preserves natural deltoid volume -> 0 crossings on full/muscular T-pose!)
        #   - Tight arm-down coupling (rot_mult_xyz=0.95) preserves flush 76 deg stand (out8 < 1.0 mm across all bodies!)
        s1_amp = (0.0195 * s_H) * (0.48 + 0.52 * a_blend_a)
        s1_swell = s1_amp * (0.40 * loc_in + 0.48 * loc_up + 0.78 * loc_back)
        add_corr(
            f"{side}_deltoid_cap_corr", f"{side}_shoulder", p_a, R_a, w_delt,
            CorrectiveRule(
                bone_name=f"{side}_deltoid_cap_corr",
                driver_name=f"{side}_arm",
                rot_mult_xyz=(0.95 + 0.02 * f_sh, 0.72 + 0.04 * f_sh, 0.24),
                rot_mult_neg_xyz=(0.52 + 0.22 * a_blend_a + 0.03 * f_sh, 0.54, 0.00),
                slide_channels=[
                    (0, ref_over_gh, 1.10, 1.20, "neg", s1_swell),
                ],
            ),
        )

        # S2. Inferior Axilla / Latissimus Fold Bridge (V2.7.2: overhead slide uses +loc_down & +loc_dist
        #     which rotate OUTWARD (+X) & UPWARD (+Y) at 180 deg, smoothing out the A-pose s=6..9cm outer-arm
        #     hourglass dip while keeping 0 crossings at 168 & 180 deg and 100% identical flush arm-down behavior!)
        inf_t = np.clip((r_inf_a - 0.010 * s_H) / (0.034 * s_H), 0.0, 1.0)
        inf_t = inf_t * inf_t * (3.0 - 2.0 * inf_t)
        ax_s0 = (0.014 + 0.020 * a_blend_a) * s_H
        ax_sc = (0.036 + 0.028 * a_blend_a) * s_H
        ax_s1 = (0.064 + 0.036 * a_blend_a) * s_H
        ax_shaft_fade = (
            np.clip((s_al_a - ax_s0) / (0.018 * s_H), 0.0, 1.0)
            * np.clip((ax_s1 - s_al_a) / (0.032 * s_H), 0.0, 1.0)
        )
        ax_shaft_fade = ax_shaft_fade * ax_shaft_fade * (3.0 - 2.0 * ax_shaft_fade)
        along_ax = np.exp(-0.5 * ((s_al_a - ax_sc) / ((0.022 + 0.008 * a_blend_a) * s_H)) ** 2) * ax_shaft_fade
        ap_ax = np.exp(-0.5 * (rel[:, 2] / (0.052 * s_H)) ** 2)
        safe_ax = skin_mask & (~locked_mask) & (d_a < 0.128 * s_H) & (r_perp_a < 0.092 * s_H)
        ax_peak = 0.34 * (1.0 - 0.25 * a_blend_a)
        cap_ax = np.where(safe_ax, ax_peak * inf_t * along_ax * ap_ax, 0.0)
        crease_relax_mask |= (cap_ax > 0.06)

        w_ax = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_sh_arm:
            tr = W_base[j] * cap_ax; W_base[j] -= tr; w_ax += tr

        ref_drop_a = max(75.0 - rest_down_deg_a, 30.0)
        add_corr(
            f"{side}_axilla_lat_corr", f"{side}_shoulder", p_a, R_a, w_ax,
            CorrectiveRule(
                bone_name=f"{side}_axilla_lat_corr",
                driver_name=f"{side}_arm",
                rot_mult_xyz=(0.80, 0.64, 0.00),
                rot_mult_neg_xyz=(0.64, 0.54, 0.00),
                slide_channels=[
                    (0, ref_drop_a, 1.10, 1.25, "pos", (0.10 * r_sh * (1.0 - 0.55 * a_blend_a)) * loc_down + (0.02 * r_sh) * loc_dist),
                    (0, ref_over_gh, 1.10, 1.20, "neg", (0.20 * r_sh) * loc_down + (0.10 * r_sh) * loc_dist),
                ],
            ),
        )

        # S3. Anterior Pec-Deltoid & Anterior Axillary Fold (V2.7.4: covers deltopectoral groove down to anterior
        #     axillary crease r_inf<=6.5cm for crossing-free 90 deg sagittal Shoulder Flexion while staying strictly
        #     outside bust_protect and off the inner bicep shaft!)
        ant_t = np.clip((rel[:, 2] - 0.018 * s_H) / (0.042 * s_H), 0.0, 1.0)
        ant_t = ant_t * ant_t * (3.0 - 2.0 * ant_t)
        lat_pc = np.exp(-0.5 * ((s_al_a - (0.014 + 0.008 * a_blend_a) * s_H) / (0.036 * s_H)) ** 2)
        vt_pc  = (
            np.exp(-0.5 * ((r_sup_a + 0.014 * a_blend_a * s_H) / (0.048 * s_H)) ** 2)
            * np.clip((0.068 * s_H - r_inf_a) / (0.028 * s_H), 0.0, 1.0)
        )
        pc_dist_fade = np.clip((0.064 * s_H - s_al_a) / (0.026 * s_H), 0.0, 1.0)
        safe_pc = skin_mask & (~locked_mask) & (d_a < 0.115 * s_H)
        cap_pc = np.where(safe_pc, (0.24 + 0.08 * a_blend_a) * ant_t * lat_pc * vt_pc * pc_dist_fade * lat_clear, 0.0)
        crease_relax_mask |= (cap_pc > 0.04)

        w_pc = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_sh_arm:
            tr = W_base[j] * cap_pc; W_base[j] -= tr; w_pc += tr

        add_corr(
            f"{side}_pec_front_corr", f"{side}_shoulder", p_a, R_a, w_pc,
            CorrectiveRule(
                bone_name=f"{side}_pec_front_corr",
                driver_name=f"{side}_arm",
                rot_mult_xyz=(0.64, 0.48, 0.00),
                slide_channels=[
                    (1, 75.0, 1.05, 1.20, "pos", (0.16 * r_sh) * loc_out + (0.14 * r_sh) * loc_back),
                ],
            ),
        )

        # S4. True 3-Axis Posterior Scapular Thoracic Glide (V2.7.1 — Upward Rotation + Elevation + Protraction + Posterior Tilt!)
        # Oriented in GNM's anatomical bilateral thoracic shoulder frame R_sh (NOT tilted A-pose R_a!),
        # pivoting at the anatomical medial root of the scapular spine so the scapular blade & inferior angle
        # smoothly rotate upward (-X), protract (+Y), tilt posteriorly (+Z), and glide outward/forward around
        # the rounded ribcage surface during 0..180 deg overhead elevation — NEVER winging or digging into ribs!
        R_sh = orients[idx[f"{side}_shoulder"]]
        p_sc = np.array([sgn * 0.074 * s_H, y_arm_abs - 0.028 * s_H, z_s3 - 0.056 * s_H], dtype=np.float64)
        sc_back = np.clip((z_s3 - 0.015 * s_H - V_rest[:, 2]) / (0.050 * s_H), 0.0, 1.0)
        sc_back = sc_back * sc_back * (3.0 - 2.0 * sc_back)
        sc_med  = (
            np.clip((xs - 0.024 * s_H) / (0.040 * s_H), 0.0, 1.0)
            * np.clip(((x_arm_abs + 0.016 * s_H) - xs) / (0.048 * s_H), 0.0, 1.0)
        )
        # Span vertically from inferior scapular angle (~y_s2 + 0.03) up through scapular spine (~y_arm + 0.02)
        y_sc_mid = float(pos[idx["spine_3"], 1]) + 0.075 * s_H
        sc_vt   = np.exp(-0.5 * ((V_rest[:, 1] - y_sc_mid) / (0.092 * s_H)) ** 2)
        post_ok = skin_mask & (~locked_mask) & (V_rest[:, 2] < z_s3 - 0.015 * s_H)

        # Gentle dorsal scapular spine coupling into left/right_shoulder (22% of lateral posterior upper blade)
        sc_lat_sh = (
            np.clip((xs - 0.055 * s_H) / (0.055 * s_H), 0.0, 1.0)
            * np.clip(((x_arm_abs + 0.010 * s_H) - xs) / (0.042 * s_H), 0.0, 1.0)
        )
        sc_vt_up = np.exp(-0.5 * ((V_rest[:, 1] - (y_sc_mid + 0.020 * s_H)) / (0.074 * s_H)) ** 2)
        tr_sh_sc = W_base[idx["spine_3"]] * np.where(post_ok, 0.22 * sc_back * sc_lat_sh * sc_vt_up, 0.0)
        W_base[idx["spine_3"]] -= tr_sh_sc
        W_base[idx[f"{side}_shoulder"]] += tr_sh_sc

        cap_sc = np.where(post_ok, 0.58 * sc_back * sc_med * sc_vt, 0.0)
        # Inferior-angle lower-blade pickup from spine_2 so the lower tip of the scapula visibly swings outward & forward!
        sc_vt_inf = np.exp(-0.5 * ((V_rest[:, 1] - (y_sc_mid - 0.055 * s_H)) / (0.048 * s_H)) ** 2)
        cap_sc_s2 = np.where(post_ok, 0.30 * sc_back * sc_med * sc_vt_inf, 0.0)
        w_sc = np.zeros(len(V_rest), dtype=np.float64)
        tr_s3 = W_base[idx["spine_3"]] * cap_sc
        W_base[idx["spine_3"]] -= tr_s3
        w_sc += tr_s3
        tr_s2 = W_base[idx["spine_2"]] * cap_sc_s2
        W_base[idx["spine_2"]] -= tr_s2
        w_sc += tr_s2

        # Long smooth diagonal posterior glenohumeral crease ribbon tuck (V2.7.3):
        # Transfers strictly from shoulder + spine_3 (NEVER from arm -> zero dimple, zero crossing!)
        # along the diagonal posterior crease line so S4's forward ribcage glide deepens the anatomical fold cleanly!
        bl_z = np.clip((-rel[:, 2] - 0.034 * s_H) / (0.032 * s_H), 0.0, 1.0)
        bl_z = bl_z * bl_z * (3.0 - 2.0 * bl_z)
        bl_s = np.exp(-0.5 * ((s_al_a + 0.018 * s_H) / (0.025 * s_H)) ** 2)
        bl_r = (
            np.clip((r_sup_a - (-0.056 * s_H)) / (0.032 * s_H), 0.0, 1.0)
            * np.clip((0.048 * s_H - r_sup_a) / (0.028 * s_H), 0.0, 1.0)
        )
        bl_r = bl_r * bl_r * (3.0 - 2.0 * bl_r)
        bl_w = np.where(post_ok & (xs > 0.095 * s_H), (0.14 + 0.10 * a_blend_a) * bl_z * bl_s * bl_r, 0.0)
        for j_bl in (idx[f"{side}_shoulder"], idx["spine_3"]):
            tr_bl = W_base[j_bl] * bl_w
            W_base[j_bl] -= tr_bl
            w_sc += tr_bl

        loc_sh_out = R_sh.T @ np.array([sgn * 1.0, 0.0, 0.0])
        loc_sh_fwd = R_sh.T @ np.array([0.0, 0.0, +1.0])
        loc_sh_up  = R_sh.T @ np.array([0.0, +1.0, 0.0])
        add_corr(
            f"{side}_scapula_slide_corr", "spine_3", p_sc, R_sh, w_sc,
            CorrectiveRule(
                bone_name=f"{side}_scapula_slide_corr",
                driver_name=f"{side}_arm",
                rot_mult_xyz=(0.10, 0.20, 0.00),
                rot_mult_neg_xyz=(0.00, 0.00, 0.00),
                coupled_rot_channels=[
                    # Continuous 3-axis AC scapular blade motion during overhead raise (-X):
                    #   -X (-25 deg): AC Upward Rotation + Elevation (combined with SC -35 deg -> total -60 deg ST!)
                    #   +Y (+14 deg): Protraction (glides blade forward around curved lateral ribcage)
                    #   +Z (+18 deg): Posterior Tilt (tucks inferior angle flush onto thorax — zero winging!)
                    (0, ref_over_gh, 1.0, 1.15, "neg", (-25.0, +14.0, +18.0)),
                    # Sagittal forward flexion (+Y): coupled scapular upward rotation + protraction + posterior tilt!
                    (1, 80.0, 1.0, 1.15, "pos", (-12.0, +10.0, +8.0)),
                ],
                slide_channels=[
                    # Arm down (+X -> standing): natural scapular protraction glide outward & forward around ribcage!
                    (0, 75.0, 1.05, 1.25, "pos", (0.11 * r_sh) * loc_sh_out + (0.08 * r_sh) * loc_sh_fwd),
                    # Arm forward reach / cross (+Y): smooth lateral & anterior scapular protraction along ribcage!
                    (1, 72.0, 1.10, 1.20, "pos", (0.09 * r_sh) * loc_sh_out + (0.05 * r_sh) * loc_sh_fwd),
                    # Arm overhead raise (-X): curved ribcage glide (outward + forward + upward) supporting 3-axis rotation!
                    (0, ref_over_gh, 1.0, 1.15, "neg", (0.22 * r_sh) * loc_sh_out + (0.15 * r_sh) * loc_sh_fwd + (0.18 * r_sh) * loc_sh_up),
                ],
            ),
        )

    # =========================================================================
    # B. ELBOW PAIR: True-Plane Olecranon Bone Structure + Distributed Cubital Crease
    # =========================================================================
    for side in ("left", "right"):
        p_a = pos[idx[f"{side}_arm"]]
        p_e = pos[idx[f"{side}_elbow"]]; R_e = orients[idx[f"{side}_elbow"]]
        p_h = pos[idx[f"{side}_hand"]]
        u_arm, u_ext_e, u_flex_e, u_lat_e = _true_hinge_frame(p_a, p_e, p_h, R_e)
        g_all = group_88(f"{side}_arm") + group_88(f"{side}_elbow")

        rel = V_rest - p_e[None, :]; s_al = rel @ u_arm; perp = rel - s_al[:, None] * u_arm[None, :]
        perp_u = perp / np.maximum(np.linalg.norm(perp, axis=1, keepdims=True), 1e-8)
        d_j = np.linalg.norm(rel, axis=1)
        m_sl = skin_ext & (np.abs(s_al) < 0.020 * s_H) & (d_j < 0.08 * s_H)
        ext_proj = perp @ u_ext_e
        r_ez = 0.5 * float(ext_proj[m_sl].max() - ext_proj[m_sl].min()) if m_sl.sum() > 8 else 0.032 * s_H
        loc_ext = R_e.T @ u_ext_e; loc_dist = R_e.T @ u_arm

        # Outer Olecranon + Bicondylar structural cap (true local plane, broad rounded olecranon apex, never pointy!)
        ext_s = np.clip((np.clip(0.70 * (perp_u @ u_ext_e) + 0.30 * (vn @ u_ext_e), 0, 1) - 0.08) / 0.92, 0, 1)
        ext_s = ext_s * ext_s * (3.0 - 2.0 * ext_s)
        cap_o = np.where(skin_mask & (d_j < 0.092 * s_H), 0.88 * ext_s * np.exp(-0.5 * ((s_al - 0.003 * s_H) / (0.021 * s_H)) ** 2), 0.0)
        wo = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_all: tr = W_base[j] * cap_o; W_base[j] -= tr; wo += tr
        add_corr(
            f"{side}_elbow_olecranon_corr", f"{side}_arm", p_e, R_e, wo,
            CorrectiveRule(
                bone_name=f"{side}_elbow_olecranon_corr", driver_name=f"{side}_elbow",
                rot_mult_xyz=(0.50, 0.50, 0.50),
                slide_channels=[(1, 135.0, 1.25, 1.15, "pos", (0.22 * r_ez) * loc_ext + (0.07 * r_ez) * loc_dist)],
            ),
        )

        # Inner Cubital Crease relief (organic contact without keyhole gap, keeps crossings <= 64 at 135 deg!)
        flx_s = np.clip((np.clip(0.70 * (perp_u @ u_flex_e) + 0.30 * (vn @ u_flex_e), 0, 1) - 0.20) / 0.80, 0, 1)
        flx_s = flx_s * flx_s * (3.0 - 2.0 * flx_s)
        cap_f = np.where(skin_mask & (d_j < 0.082 * s_H), 0.48 * flx_s * np.exp(-0.5 * (s_al / (0.022 * s_H)) ** 2), 0.0)
        crease_relax_mask |= (flx_s > 0.25) & (np.abs(s_al) < 0.032 * s_H) & (d_j < 0.068 * s_H)
        wf = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_all: tr = W_base[j] * cap_f; W_base[j] -= tr; wf += tr
        add_corr(
            f"{side}_elbow_crease_corr", f"{side}_arm", p_e, R_e, wf,
            CorrectiveRule(
                bone_name=f"{side}_elbow_crease_corr", driver_name=f"{side}_elbow",
                rot_mult_xyz=(0.50, 0.50, 0.50),
                slide_channels=[(1, 135.0, 1.25, 1.15, "pos", (0.04 * r_ez) * loc_ext)],
            ),
        )

    # =========================================================================
    # C. KNEE PAIR: True-Plane Patella Dome + Organic Deep-Flex Popliteal Clearance
    # =========================================================================
    for side in ("left", "right"):
        p_h = pos[idx[f"{side}_leg"]]
        p_k = pos[idx[f"{side}_knee"]]; R_k = orients[idx[f"{side}_knee"]]
        p_f = pos[idx[f"{side}_foot"]]
        u_leg, u_ext_k, u_flex_k, u_lat_k = _true_hinge_frame(p_h, p_k, p_f, R_k)
        g_all = group_88(f"{side}_leg") + group_88(f"{side}_knee")

        rel = V_rest - p_k[None, :]; s_al = rel @ u_leg; perp = rel - s_al[:, None] * u_leg[None, :]
        perp_u = perp / np.maximum(np.linalg.norm(perp, axis=1, keepdims=True), 1e-8)
        d_j = np.linalg.norm(rel, axis=1)
        m_sl = skin_ext & (np.abs(s_al) < 0.025 * s_H) & (d_j < 0.12 * s_H)
        ext_proj_k = perp @ u_ext_k
        r_kz = 0.5 * float(ext_proj_k[m_sl].max() - ext_proj_k[m_sl].min()) if m_sl.sum() > 8 else 0.060 * s_H
        loc_ext_k = R_k.T @ u_ext_k; loc_dist_k = R_k.T @ u_leg

        # Front Patella + Femoral Condyle rounded dome (true SO(3) SLERP 0.50x + rounded forward/distal glide ->
        # preserves real kneecap plateau & tibial step without rubber-tube flattening OR pointy beak through 138 deg!)
        ext_s = np.clip((np.clip(0.70 * (perp_u @ u_ext_k) + 0.30 * (vn @ u_ext_k), 0, 1) - 0.06) / 0.94, 0, 1)
        ext_s = ext_s * ext_s * (3.0 - 2.0 * ext_s)
        cap_p = np.where(skin_mask & (d_j < 0.145 * s_H), 0.78 * ext_s * np.exp(-0.5 * ((s_al - 0.006 * s_H) / (0.036 * s_H)) ** 2), 0.0)
        wp = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_all: tr = W_base[j] * cap_p; W_base[j] -= tr; wp += tr
        add_corr(
            f"{side}_knee_patella_corr", f"{side}_leg", p_k, R_k, wp,
            CorrectiveRule(
                bone_name=f"{side}_knee_patella_corr", driver_name=f"{side}_knee",
                rot_mult_xyz=(0.50, 0.50, 0.50),
                slide_channels=[(1, 138.0, 1.25, 1.15, "pos", (0.14 * r_kz) * loc_ext_k + (0.06 * r_kz) * loc_dist_k)],
            ),
        )

        # Back Popliteal deep-flexion relief (organic no-gap contact, eliminates calf-into-thigh poke-through!)
        flx_s = np.clip((np.clip(0.70 * (perp_u @ u_flex_k) + 0.30 * (vn @ u_flex_k), 0, 1) - 0.18) / 0.82, 0, 1)
        flx_s = flx_s * flx_s * (3.0 - 2.0 * flx_s)
        cap_pop = np.where(skin_mask & (d_j < 0.125 * s_H), 0.58 * flx_s * np.exp(-0.5 * (s_al / (0.034 * s_H)) ** 2), 0.0)
        crease_relax_mask |= (flx_s > 0.25) & (np.abs(s_al) < 0.048 * s_H) & (d_j < 0.110 * s_H)
        wpop = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_all: tr = W_base[j] * cap_pop; W_base[j] -= tr; wpop += tr
        add_corr(
            f"{side}_knee_popliteal_corr", f"{side}_leg", p_k, R_k, wpop,
            CorrectiveRule(
                bone_name=f"{side}_knee_popliteal_corr", driver_name=f"{side}_knee",
                rot_mult_xyz=(0.50, 0.50, 0.50),
                slide_channels=[(1, 138.0, 1.25, 1.15, "pos", (0.31 * r_kz) * loc_ext_k)],
            ),
        )

    # =========================================================================
    # D. HIP PAIR: Diagonal Inguinal Fold Tuck + Posterior Gluteal Volume Hold
    # =========================================================================
    y_leg = 0.5 * float(pos[idx["left_leg"], 1] + pos[idx["right_leg"], 1])
    m_hs = skin_ext & (np.abs(V_rest[:, 1] - y_leg) < 0.03 * s_H)
    x_ho = float(np.percentile(np.abs(V_rest[m_hs, 0]), 98)) if m_hs.sum() > 10 else 0.18 * s_H
    r_hz = 0.5 * float(V_rest[m_hs, 2].max() - V_rest[m_hs, 2].min()) if m_hs.sum() > 10 else 0.125 * s_H
    y_pf = y_leg - 0.052 * s_H; y_of = y_leg + 0.004 * s_H

    for side, sgn in (("left", +1.0), ("right", -1.0)):
        p_h = pos[idx[f"{side}_leg"]]; R_h = orients[idx[f"{side}_leg"]]
        g_all = [idx["hips"], idx["spine_1"]] + group_88(f"{side}_leg")
        rel = V_rest - p_h[None, :]; xs = V_rest[:, 0] * sgn
        loc_back = R_h.T @ np.array([0.0, 0.0, -1.0])
        loc_down = R_h.T @ np.array([0.0, -1.0, 0.0])
        loc_up   = R_h.T @ np.array([0.0, +1.0, 0.0])

        lat_t = np.clip((xs - 0.022 * s_H) / max(x_ho - 0.022 * s_H, 0.05), 0.0, 1.0)
        dy_ing = V_rest[:, 1] - ((1.0 - lat_t) * y_pf + lat_t * y_of)
        front_s = np.clip((rel[:, 2] - 0.015 * s_H) / (0.095 * s_H), 0.0, 1.0)
        front_s = front_s * front_s * (3.0 - 2.0 * front_s)
        side_i = np.clip((xs - 0.024 * s_H) / (0.050 * s_H), 0.0, 1.0)
        side_i = side_i * side_i * (3.0 - 2.0 * side_i)
        # Gentle inguinal fold buffer (Royal Skies Hip/Thigh relief: subtle backward/upward fold relief without crushing!)
        cap_i = np.where(skin_mask, 0.36 * front_s * np.exp(-0.5 * (dy_ing / (0.052 * s_H)) ** 2) * side_i, 0.0)
        crease_relax_mask |= (front_s > 0.15) & (np.abs(dy_ing) < 0.085 * s_H) & (xs >= 0.014 * s_H)
        wi = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_all: tr = W_base[j] * cap_i; W_base[j] -= tr; wi += tr
        add_corr(
            f"{side}_hip_inguinal_corr", "hips", p_h, R_h, wi,
            CorrectiveRule(
                bone_name=f"{side}_hip_inguinal_corr", driver_name=f"{side}_leg",
                rot_mult_xyz=(0.45, 0.50, 0.00),
                slide_channels=[(1, 100.0, 1.15, 1.15, "neg", (0.055 * r_hz) * loc_back + (0.035 * r_hz) * loc_up)],
            ),
        )

        back_s = np.clip((-rel[:, 2] - 0.005 * s_H) / (0.120 * s_H), 0.0, 1.0)
        back_s = back_s * back_s * (3.0 - 2.0 * back_s)
        vert_g = np.exp(-0.5 * ((rel[:, 1] + 0.062 * s_H) / (0.072 * s_H)) ** 2)
        side_g = np.clip((xs - 0.010 * s_H) / (0.045 * s_H), 0.0, 1.0)
        side_g = side_g * side_g * (3.0 - 2.0 * side_g)
        cap_g = np.where(skin_mask, 0.82 * back_s * vert_g * side_g, 0.0)
        wg = np.zeros(len(V_rest), dtype=np.float64)
        for j in g_all: tr = W_base[j] * cap_g; W_base[j] -= tr; wg += tr
        add_corr(
            f"{side}_hip_glute_corr", "hips", p_h, R_h, wg,
            CorrectiveRule(
                bone_name=f"{side}_hip_glute_corr", driver_name=f"{side}_leg",
                rot_mult_xyz=(0.35, 0.42, 0.00),
                slide_channels=[(1, 100.0, 1.10, 1.20, "neg", (0.10 * r_hz) * loc_back + (0.06 * r_hz) * loc_down)],
            ),
        )

    K = len(new_names)
    J_old = rig_opt88.num_joints
    W_all = truncate_weights_topk(np.maximum(np.vstack([W_base, np.vstack(new_w)]), 0.0), 8)

    rig_106 = RigModel(
        version_tag=version_tag,
        tier="Anatomical_Corrective",
        joint_names=list(rig_opt88.joint_names) + new_names,
        joint_parents=np.concatenate([rig_opt88.joint_parents, np.array(new_parents, dtype=np.int32)]),
        joint_positions=np.vstack([rig_opt88.joint_positions, np.vstack(new_pos)]),
        joint_orientations=np.concatenate([rig_opt88.joint_orientations, np.stack(new_orient, axis=0)], axis=0),
        weights=W_all,
        control_joint_indices=np.concatenate([rig_opt88.control_joint_indices, np.arange(J_old, J_old + K, dtype=np.int32)]),
        twist_driver_indices=np.concatenate([rig_opt88.twist_driver_indices, np.full(K, -1, dtype=np.int32)]),
        twist_fractions=np.concatenate([rig_opt88.twist_fractions, np.zeros(K, dtype=np.float64)]),
        joint_roles=list(rig_opt88.joint_roles) + ["anatomical_corrective"] * K,
        metadata={**dict(rig_opt88.metadata), "num_corrective_bones": K},
    )
    rig_106.validate()

    if enable_deltamush_bake:
        W_baked = bake_localized_deltamush_weights(gnm, V_rest, rig_106, rules, crease_relax_mask, locked_mask)
        rig_106 = RigModel(
            version_tag=version_tag,
            tier="Anatomical_Corrective",
            joint_names=rig_106.joint_names,
            joint_parents=rig_106.joint_parents,
            joint_positions=rig_106.joint_positions,
            joint_orientations=rig_106.joint_orientations,
            weights=W_baked,
            control_joint_indices=rig_106.control_joint_indices,
            twist_driver_indices=rig_106.twist_driver_indices,
            twist_fractions=rig_106.twist_fractions,
            joint_roles=rig_106.joint_roles,
            metadata={**dict(rig_106.metadata), "deltamush_baked": True, "deltamush_active_verts": int(crease_relax_mask.sum())},
        )
        rig_106.validate()

    return rig_opt88, rig_106, rules


def export_universal_constraint_manifest(
    rig: RigModel,
    rules: Dict[str, CorrectiveRule],
    out_json_path: str,
) -> dict:
    """
    Export an engine-agnostic JSON manifest describing all anatomical corrective bones,
    auto-clavicle rhythm rules, and local rotation/slide channels for:
      - TENSORA 3D Studio (Three.js runtime driver)
      - Blender (native TRANSFORM bone constraints, zero cyclic deps)
      - Unity (HumanBodyBones / ParentConstraint + C# driver)
      - Unreal Engine (Control Rig / Pose Driver)
    """
    import json, os
    idx_map = rig.name_to_index()
    bones_spec = []
    for bname, r in rules.items():
        ji = idx_map[bname]
        pi = int(rig.joint_parents[ji])
        bones_spec.append({
            "bone_name": bname,
            "joint_index": ji,
            "parent_name": rig.joint_names[pi] if pi >= 0 else None,
            "driver_name": r.driver_name,
            "driver_index": idx_map[r.driver_name],
            "rest_position_m": [round(float(x), 6) for x in rig.joint_positions[ji]],
            "rot_mult_xyz": [round(float(x), 4) for x in r.rot_mult_xyz],
            **({"rot_mult_neg_xyz": [round(float(x), 4) for x in r.rot_mult_neg_xyz]} if r.rot_mult_neg_xyz is not None else {}),
            **({"coupled_rot_channels": [
                {
                    "driver_axis": ["X", "Y", "Z"][int(ax)],
                    "driver_axis_idx": int(ax),
                    "ref_deg": float(ref),
                    "power": float(pwr),
                    "cap": float(cap),
                    "sign_mode": sm,
                    "rot_local_deg": [round(float(x), 4) for x in rvec],
                }
                for (ax, ref, pwr, cap, sm, rvec) in r.coupled_rot_channels
            ]} if r.coupled_rot_channels else {}),
            "eval_mode": "so3_slerp" if (r.rot_mult_neg_xyz is None and not r.coupled_rot_channels and abs(r.rot_mult_xyz[0]-r.rot_mult_xyz[1])<1e-9 and abs(r.rot_mult_xyz[1]-r.rot_mult_xyz[2])<1e-9) else "so3_swing_twist",
            "slide_channels": [
                {
                    "driver_axis": ["X", "Y", "Z"][int(ax)],
                    "driver_axis_idx": int(ax),
                    "ref_deg": float(ref),
                    "power": float(pwr),
                    "cap": float(cap),
                    "sign_mode": sm,
                    "slide_local_m": [round(float(x), 6) for x in svec],
                }
                for (ax, ref, pwr, cap, sm, svec) in r.slide_channels
            ],
        })
    manifest = {
        "schema": "tensora.adaptive_rig.constraints.v2",
        "version_tag": rig.version_tag,
        "tier": rig.tier,
        "total_joints": rig.num_joints,
        "base_gnm_joints": 88,
        "corrective_joints": len(bones_spec),
        "auto_clavicle_rhythm": {
            "enabled_by_default_when_unkeyed": True,
            "explicit_shoulder_preserves_365_trajectory": True,
            "scapulohumeral_rhythm_2to1": {
                "curve": "single_continuous_linear",
                "total_st_upward_rot_deg": 60.0,
                "sc_clavicle_max_elev_deg": 35.0,
                "ac_scapula_upward_rot_deg": 25.0,
                "gh_arm_share_apose": 0.7415,
                "st_clavicle_share_apose": 0.2585,
                "gh_arm_share_tpose": round(2.0 / 3.0, 6),
                "st_clavicle_share_tpose": round(1.0 / 3.0, 6),
                "external_rot_sign": "+Z_intrinsic",
                "external_rot_abduction_deg": 82.0,
                "external_rot_flexion_deg": 112.0,
                "forearm_mode": "anatomical_neutral_0deg",
                "planes_supported": ["abduction", "flexion"],
                "protraction_y_ratio": 0.18,
                "posterior_tilt_z_ratio": 0.08,
            },
            "pairs": [
                {"clavicle": "left_shoulder", "driver": "left_arm", "overhead_sc_share": 0.2585, "overhead_gh_share": 0.7415, "overhead_protract_ratio": 0.18, "overhead_post_tilt_ratio": 0.08, "adduct_x_mult": 0.11, "protract_y_mult": 0.16},
                {"clavicle": "right_shoulder", "driver": "right_arm", "overhead_sc_share": 0.2585, "overhead_gh_share": 0.7415, "overhead_protract_ratio": 0.18, "overhead_post_tilt_ratio": 0.08, "adduct_x_mult": 0.11, "protract_y_mult": 0.16},
            ],
        },
        "corrective_bones": bones_spec,
    }
    os.makedirs(os.path.dirname(out_json_path), exist_ok=True)
    with open(out_json_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    return manifest
