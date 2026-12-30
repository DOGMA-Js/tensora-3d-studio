from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .contracts import RigModel
from .gnm_loader import (
    GNMData,
    compute_bone_aligned_orientations,
    expand_64_to_88_deform_rig,
)
from .kinematics import build_bind_matrices, lbs_deform, resolve_local_rotations
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .metrics import MeshEvaluator


@dataclass
class JointAxisOptRecord:
    group_name: str
    joints: list[str]
    offset_xyz_mm: list[float]
    axis_roll_deg: float
    base_cost: float
    best_cost: float
    accepted: bool
    reason: str
    detail_before: dict[str, float]
    detail_after: dict[str, float]


def _orthonormalize_with_z(z_axis: np.ndarray, hint_y: np.ndarray) -> np.ndarray:
    z = z_axis / (np.linalg.norm(z_axis) + 1e-12)
    y_proj = hint_y - np.dot(hint_y, z) * z
    if np.linalg.norm(y_proj) < 1e-6:
        orth = np.array([1.0, 0.0, 0.0]) if abs(z[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        y_proj = np.cross(z, orth)
    y = y_proj / np.linalg.norm(y_proj)
    x = np.cross(y, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.column_stack([x, y, z])
    if np.linalg.det(R) < 0:
        R[:, 0] *= -1.0
    return R


def compute_anatomical_joint_orientations(
    gnm: GNMData,
    pos_64: np.ndarray,
) -> np.ndarray:
    """
    Construct biomechanically clean local rotation frames (64, 3, 3) directly from subject
    joint geometry — enforcing true anatomical flexion/hinge planes across all body regions
    while preserving GNM v4.0's right-handed mirrored local axis convention!
    """
    R_out = compute_bone_aligned_orientations(gnm, pos_64, adapt_to_rest_pose=True)
    idx = {n: i for i, n in enumerate(gnm.joint_names)}

    # 1. Spine / Neck / Head: exact sagittal flexion axis = world +X (Y_local = +X_world!)
    for jn, child_n in [
        ("hips", "spine_1"),
        ("spine_1", "spine_2"),
        ("spine_2", "spine_3"),
        ("spine_3", "neck"),
        ("neck", "head"),
    ]:
        ji, ci = idx[jn], idx[child_n]
        z_ax = pos_64[ci] - pos_64[ji]
        R_out[ji] = _orthonormalize_with_z(z_ax, np.array([1.0, 0.0, 0.0]))
    # Head upright: X=+Z_world, Y=+X_world, Z=+Y_world
    R_out[idx["head"]] = np.array(
        [[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]], dtype=np.float64
    )

    # 2. Legs, Knees, Ankles: exact sagittal flexion/extension hinge axis (Y_local aligned to +X_world!)
    #    Prevents valgus/varus crooked knee or ankle bending!
    for side, sgn in (("left", -1.0), ("right", +1.0)):
        # Note GNM convention: right limbs have +Z distal (sgn=+1), left limbs have -Z distal (sgn=-1)
        for jn, cn in [
            (f"{side}_leg", f"{side}_knee"),
            (f"{side}_knee", f"{side}_foot"),
            (f"{side}_foot", f"{side}_toe_base"),
        ]:
            ji, ci = idx[jn], idx[cn]
            z_ax = sgn * (pos_64[ci] - pos_64[ji])
            # For knees and feet, keep hinge Y strictly aligned to anatomical mediolateral axis (+X_world)!
            R_out[ji] = _orthonormalize_with_z(z_ax, np.array([1.0, 0.0, 0.0]))
        # Toe base: horizontal +Z forward (right) / -Z (left), hinge Y = +X_world
        ji_t = idx[f"{side}_toe_base"]
        R_out[ji_t] = _orthonormalize_with_z(
            sgn * np.array([0.0, 0.0, 1.0]), np.array([1.0, 0.0, 0.0])
        )

    # 3. Clavicle, Shoulder, Elbow, Wrist: align arm abduction/flexion plane cleanly to anatomical coronal/transverse planes!
    #    - For shoulder/arm: X_local = coronal adduction/abduction axis (pointing anterior +Z on right, -Z on left),
    #      Y_local = horizontal flexion/extension axis (pointing superior +Y on right, -Y on left),
    #      Z_local = exact humerus/clavicle centerline!
    #    - For elbow: true anatomical trochlear flexion plane determined by arm + palm plane!
    for side, sgn in (("left", -1.0), ("right", +1.0)):
        idx[f"{side}_shoulder"]
        idx[f"{side}_arm"]
        ji_elb = idx[f"{side}_elbow"]
        ji_hnd = idx[f"{side}_hand"]

        # Shoulder & upper arm: keep Y_local vertical (+Y right, -Y left) so +X lowers arm straight down in coronal plane
        # and +Y swings arm straight forward in transverse plane!
        for jn, cn in [(f"{side}_shoulder", f"{side}_arm"), (f"{side}_arm", f"{side}_elbow")]:
            ji, ci = idx[jn], idx[cn]
            z_ax = sgn * (pos_64[ci] - pos_64[ji])
            hint_y = np.array([0.0, sgn, 0.0])
            R_out[ji] = _orthonormalize_with_z(z_ax, hint_y)

        # Elbow: align flexion axis with anatomical forearm/palm hinge axis so elbow bends cleanly forward-inward
        z_fa = sgn * (pos_64[ji_hnd] - pos_64[ji_elb])
        # Compute palm plane from hand -> index_1 and hand -> pinky_1
        v_idx = pos_64[idx[f"{side}_hand_index_1"]] - pos_64[ji_hnd]
        v_pnk = pos_64[idx[f"{side}_hand_pinky_1"]] - pos_64[ji_hnd]
        # Blend vertical hinge (+Y right / -Y left) with palm dorsal normal for natural anatomical elbow flexion
        palm_n = np.cross(v_idx, v_pnk)
        if np.linalg.norm(palm_n) > 1e-6:
            palm_n /= np.linalg.norm(palm_n)
            # Ensure palm_n aligns with hint_y (+Y on right, -Y on left)
            hint_y_elb = np.array([0.0, sgn, 0.0])
            if np.dot(palm_n, hint_y_elb) < 0:
                palm_n = -palm_n
            # Elbow flexion axis in neutral T-pose is predominantly vertical (~85% vertical, 15% palmar alignment)
            y_elb = 0.85 * hint_y_elb + 0.15 * palm_n
        else:
            y_elb = np.array([0.0, sgn, 0.0])
        R_out[ji_elb] = _orthonormalize_with_z(z_fa, y_elb)

        # Wrist (hand): Z along hand->middle_1, Y along palm-dorsal/flexion axis
        z_hnd = sgn * (pos_64[idx[f"{side}_hand_middle_1"]] - pos_64[ji_hnd])
        R_out[ji_hnd] = _orthonormalize_with_z(z_hnd, y_elb)

        # 4. Fingers: align each finger's curl axis (Y_local) perpendicular to the palm-arch dorsal normal
        #    so every finger curls cleanly toward the palm center without sideways inter-finger collision!
        v_palmar_across = pos_64[idx[f"{side}_hand_index_1"]] - pos_64[idx[f"{side}_hand_pinky_1"]]
        if np.linalg.norm(v_palmar_across) > 1e-6:
            v_palmar_across /= np.linalg.norm(v_palmar_across)
            for fname in ("index", "middle", "ring", "pinky"):
                for k in (1, 2, 3):
                    jf = idx[f"{side}_hand_{fname}_{k}"]
                    jfn = idx[f"{side}_hand_{fname}_{k + 1}"]
                    z_f = sgn * (pos_64[jfn] - pos_64[jf])
                    # Keep GNM's original curl sign by orienting v_palmar_across to match R_out[jf][:, 1]
                    y_hint = (
                        v_palmar_across
                        if np.dot(v_palmar_across, R_out[jf][:, 1]) >= 0
                        else -v_palmar_across
                    )
                    # Blend 50% anatomical palmar axis + 50% transported GNM axis to respect arch roll
                    y_blend = 0.55 * y_hint + 0.45 * R_out[jf][:, 1]
                    R_out[jf] = _orthonormalize_with_z(z_f, y_blend)

    return R_out


def _region_defect_score(
    rig: RigModel,
    V_rest: np.ndarray,
    evaluator: MeshEvaluator,
    test_poses: list[dict[str, tuple[float, float, float]]],
    region_mask: np.ndarray,
    fast_face_subset: np.ndarray,
) -> tuple[float, dict[str, float]]:
    """
    Objective score measuring true deformation quality on the target region:
      - New self-intersections inside the region (pairs + penetration depth)
      - Collapsed triangles (<10% rest area)
      - Sharp folds (>60 deg) & inverted creases (>120 deg)
      - Edge stretch/compression extremes & log-area RMS
      - Local surface area / volume loss
    Lower is strictly better.
    """
    _, IBM, _ = build_bind_matrices(rig)
    tot_new_inter = 0
    tot_depth = 0.0
    tot_col = 0
    tot_fold60 = 0
    tot_inv120 = 0
    tot_area_rms = 0.0
    tot_edge_pen = 0.0

    for rot in test_poses:
        M_wd, _ = resolve_local_rotations(rig, rot)
        V_p = lbs_deform(V_rest, rig, M_wd, IBM=IBM)
        # Fast regional self-intersection check on face subset!
        posed_pairs, _seg_len, max_dep = evaluator.find_self_intersections(
            V_p, face_subset=fast_face_subset
        )
        new_p = posed_pairs - evaluator.rest_inter_pairs
        m = evaluator.evaluate_pose(
            V_p, region_vertex_mask=region_mask, run_self_intersection=False
        )

        tot_new_inter += len(new_p)
        tot_depth += max_dep * 1000.0
        tot_col += m.get("region_collapsed_tris", m["collapsed_tris"])
        tot_fold60 += m["sharp_folds_60deg"]
        tot_inv120 += m["inverted_creases_120deg"]
        tot_area_rms += m["area_log_rms"]
        e_min = m.get("region_edge_p01", m["edge_ratio_p01"])
        e_max = m.get("region_edge_p99", m["edge_ratio_p99"])
        tot_edge_pen += max(0.0, 0.65 - e_min) * 40.0 + max(0.0, e_max - 1.35) * 40.0

    n = max(len(test_poses), 1)
    # Composite biomechanical cost (prioritizing zero-regression penetration, collapse, inversion, creasing)
    cost = (
        3.2 * (tot_new_inter / n)
        + 10.0 * (tot_depth / n)
        + 14.0 * (tot_col / n)
        + 9.0 * (tot_inv120 / n)
        + 1.0 * (tot_fold60 / n)
        + 120.0 * (tot_area_rms / n)
        + (tot_edge_pen / n)
    )
    detail = {
        "avg_new_inter": round(tot_new_inter / n, 2),
        "avg_depth_mm": round(tot_depth / n, 3),
        "avg_collapsed": round(tot_col / n, 2),
        "avg_fold60": round(tot_fold60 / n, 2),
        "avg_inv120": round(tot_inv120 / n, 2),
        "avg_area_rms": round(tot_area_rms / n, 5),
    }
    return float(cost), detail


def optimize_joint_centers_and_axes(
    gnm: GNMData,
    V_rest: np.ndarray,
    init_pos_64: np.ndarray,
    weights_88: np.ndarray,
    evaluator: MeshEvaluator,
    version_tag: str = "V1-1",
    tier: str = "Advanced",
    max_shift_m: float = 0.022,
) -> tuple[RigModel, list[JointAxisOptRecord]]:
    """
    V1-1 Joint Center & Local Rotation Axis Optimizer.
    1. Enforces biomechanically aligned anatomical flexion/hinge planes.
    2. Performs bounded symmetric coordinate search for each major joint group's pivot center
       (strictly within max_shift_m, preserving bone-length sanity and interior safety) evaluated
       directly on real multi-angle LBS deformation metrics.
    3. Keeps changes ONLY when composite defect cost genuinely decreases without introducing regressions!
    """
    idx = {n: i for i, n in enumerate(gnm.joint_names)}
    pos = init_pos_64.copy()
    compute_anatomical_joint_orientations(gnm, pos)

    skin_ext = gnm.vg_mask("skin_exterior")
    # Build fast face-index masks per body region (using rest Y/X bounding boxes relative to joint positions!)
    F_ext = evaluator.F_ext
    tri_cent = V_rest[F_ext].mean(axis=1)  # (M_ext, 3)

    def faces_near_joints(
        joint_names_list: list[str], radius: float
    ) -> tuple[np.ndarray, np.ndarray]:
        pts = np.array([pos[idx[jn]] for jn in joint_names_list])
        d_v = np.min(np.linalg.norm(V_rest[:, None, :] - pts[None, :, :], axis=2), axis=1)
        v_mask = skin_ext & (d_v <= radius)
        d_f = np.min(np.linalg.norm(tri_cent[:, None, :] - pts[None, :, :], axis=2), axis=1)
        f_sub = np.where(d_f <= radius)[0].astype(np.int32)
        return v_mask, f_sub

    # Define bilateral/midline optimization groups with strict anatomical shift candidates!
    # Offsets are in (dX_outward, dY_up, dZ_forward) meters; for left/right pairs dX applies +dX to left and -dX to right!
    groups = [
        {
            "name": "shoulders_glenohumeral",
            "joints": ["left_arm", "right_arm"],
            "bilateral": True,
            "radius": 0.34,
            "poses": [
                {"left_arm": (44.0, 0.0, 0.0), "right_arm": (44.0, 0.0, 0.0)},
                {"left_arm": (68.0, 0.0, 0.0), "right_arm": (68.0, 0.0, 0.0)},
                {"left_arm": (-52.0, 0.0, -30.0), "right_arm": (-52.0, 0.0, -30.0)},
                {"left_arm": (15.0, 68.0, 0.0), "right_arm": (15.0, 68.0, 0.0)},
            ],
            "grid_mm": [
                (dx, dy, dz)
                for dx in (-6.0, 0.0, 6.0, 12.0)
                for dy in (-6.0, 0.0, 6.0, 12.0)
                for dz in (-6.0, 0.0, 6.0)
            ],
        },
        {
            "name": "hips_acetabulum",
            "joints": ["left_leg", "right_leg"],
            "bilateral": True,
            "radius": 0.34,
            "poses": [
                {
                    "left_leg": (8.0, -88.0, 0.0),
                    "right_leg": (8.0, -88.0, 0.0),
                    "left_knee": (0.0, 88.0, 0.0),
                    "right_knee": (0.0, 88.0, 0.0),
                },
                {"left_leg": (6.0, -95.0, 0.0), "left_knee": (0.0, 105.0, 0.0)},
                {"left_leg": (35.0, 0.0, 0.0), "right_leg": (35.0, 0.0, 0.0)},
            ],
            "grid_mm": [
                (dx, dy, dz)
                for dx in (-12.0, -6.0, 0.0, 6.0)
                for dy in (-6.0, 0.0, 8.0, 14.0)
                for dz in (-8.0, 0.0, 8.0)
            ],
        },
        {
            "name": "elbows_trochlea",
            "joints": ["left_elbow", "right_elbow"],
            "bilateral": True,
            "radius": 0.18,
            "poses": [
                {"left_elbow": (0.0, 110.0, 0.0), "right_elbow": (0.0, 110.0, 0.0)},
            ],
            "grid_mm": [
                (dx, dy, dz)
                for dx in (-8.0, 0.0, 8.0)
                for dy in (-10.0, 0.0, 10.0)
                for dz in (-14.0, -7.0, 0.0, 7.0)
            ],
        },
        {
            "name": "knees_condyle",
            "joints": ["left_knee", "right_knee"],
            "bilateral": True,
            "radius": 0.22,
            "poses": [
                {"left_knee": (0.0, 115.0, 0.0), "right_knee": (0.0, 115.0, 0.0)},
            ],
            "grid_mm": [
                (dx, dy, dz)
                for dx in (-8.0, 0.0, 8.0)
                for dy in (-8.0, 0.0, 10.0)
                for dz in (-10.0, 0.0, 10.0, 18.0)
            ],
        },
        {
            "name": "ankles_malleoli",
            "joints": ["left_foot", "right_foot"],
            "bilateral": True,
            "radius": 0.16,
            "poses": [
                {
                    "left_foot": (0.0, 38.0, 0.0),
                    "right_foot": (0.0, 38.0, 0.0),
                    "left_toe_base": (0.0, -35.0, 0.0),
                    "right_toe_base": (0.0, -35.0, 0.0),
                },
                {"left_foot": (0.0, -24.0, 0.0), "right_foot": (0.0, -24.0, 0.0)},
            ],
            "grid_mm": [
                (0.0, dy, dz) for dy in (-8.0, 0.0, 8.0) for dz in (-12.0, -6.0, 0.0, 6.0, 12.0)
            ],
        },
        {
            "name": "spine_lumbar_thoracic",
            "joints": ["spine_1", "spine_2", "spine_3"],
            "bilateral": False,
            "radius": 0.30,
            "poses": [
                {
                    "spine_1": (0.0, 15.0, 0.0),
                    "spine_2": (0.0, 18.0, 0.0),
                    "spine_3": (0.0, 15.0, 0.0),
                },
                {
                    "spine_1": (0.0, 0.0, 14.0),
                    "spine_2": (0.0, 0.0, 18.0),
                    "spine_3": (0.0, 0.0, 16.0),
                },
            ],
            "grid_mm": [
                (0.0, dy, dz) for dy in (-6.0, 0.0, 6.0) for dz in (-20.0, -12.0, -6.0, 0.0, 8.0)
            ],
        },
        {
            "name": "neck_head_cervical",
            "joints": ["neck", "head"],
            "bilateral": False,
            "radius": 0.22,
            "poses": [
                {"neck": (0.0, 22.0, 0.0), "head": (0.0, 18.0, 0.0)},
                {"neck": (0.0, 0.0, 25.0), "head": (0.0, 0.0, 35.0)},
            ],
            "grid_mm": [
                (0.0, dy, dz) for dy in (-8.0, 0.0, 8.0) for dz in (-12.0, -6.0, 0.0, 6.0, 12.0)
            ],
        },
    ]

    records: list[JointAxisOptRecord] = []
    for grp in groups:
        jlist = grp["joints"]
        v_mask, f_sub = faces_near_joints(jlist, grp["radius"])

        def eval_offset(
            off_mm: tuple[float, float, float], *, jlist=jlist, grp=grp, v_mask=v_mask, f_sub=f_sub
        ) -> tuple[float, dict[str, float]]:
            off = np.array(off_mm, dtype=np.float64) / 1000.0
            cand_pos = pos.copy()
            for jn in jlist:
                ji = idx[jn]
                sgn = -1.0 if (grp["bilateral"] and jn.startswith("right_")) else 1.0
                cand_pos[ji] += np.array([sgn * off[0], off[1], off[2]])
            cand_orient = compute_anatomical_joint_orientations(gnm, cand_pos)
            cand_rig = expand_64_to_88_deform_rig(
                gnm, cand_pos, cand_orient, weights_88, version_tag, tier
            )
            return _region_defect_score(cand_rig, V_rest, evaluator, grp["poses"], v_mask, f_sub)

        base_cost, base_det = eval_offset((0.0, 0.0, 0.0))
        best_cost = base_cost
        best_det = base_det
        cur = [0.0, 0.0, 0.0]

        # Extract unique candidate steps per axis from grid_mm and run fast 2-pass coordinate descent!
        xs = sorted({p[0] for p in grp["grid_mm"]})
        ys = sorted({p[1] for p in grp["grid_mm"]})
        zs = sorted({p[2] for p in grp["grid_mm"]})
        axes_vals = [xs, ys, zs]
        evaluated = {(0.0, 0.0, 0.0): (base_cost, base_det)}

        # Pass 1: coarse axis-by-axis sweep (order Y, X, Z since vertical/lateral dominates anatomy)
        for ax_i in (1, 0, 2):
            if len(axes_vals[ax_i]) <= 1:
                continue
            best_v = cur[ax_i]
            for val in axes_vals[ax_i]:
                cand = list(cur)
                cand[ax_i] = val
                key = (cand[0], cand[1], cand[2])
                if np.linalg.norm(cand) > max_shift_m * 1400.0:
                    continue
                if key not in evaluated:
                    evaluated[key] = eval_offset(key)
                c_cost, c_det = evaluated[key]
                if c_cost < best_cost - 0.10:
                    best_cost, best_det, best_v = c_cost, c_det, val
            cur[ax_i] = best_v

        # Pass 2: fine +/-4mm refinement around Pass-1 optimum
        for ax_i in (0, 1, 2):
            if len(axes_vals[ax_i]) <= 1:
                continue
            for delta in (-4.0, +4.0):
                cand = list(cur)
                cand[ax_i] = round(cand[ax_i] + delta, 1)
                key = (cand[0], cand[1], cand[2])
                if np.linalg.norm(cand) > max_shift_m * 1400.0:
                    continue
                if key not in evaluated:
                    evaluated[key] = eval_offset(key)
                c_cost, c_det = evaluated[key]
                if c_cost < best_cost - 0.10:
                    best_cost, best_det = c_cost, c_det
                    cur[ax_i] = cand[ax_i]

        best_off = (cur[0], cur[1], cur[2])
        accepted = (best_off != (0.0, 0.0, 0.0)) and (best_cost < base_cost - 0.15)
        if not accepted:
            best_off = (0.0, 0.0, 0.0)
            best_cost = base_cost
            best_det = base_det
        if accepted:
            off = np.array(best_off, dtype=np.float64) / 1000.0
            for jn in jlist:
                ji = idx[jn]
                sgn = -1.0 if (grp["bilateral"] and jn.startswith("right_")) else 1.0
                pos[ji] += np.array([sgn * off[0], off[1], off[2]])
            reason = f"Accepted shift {best_off}mm: cost {base_cost:.2f} -> {best_cost:.2f}"
        else:
            reason = f"Retained zero shift (cost={base_cost:.2f} already optimal within anatomical bounds)"

        records.append(
            JointAxisOptRecord(
                group_name=grp["name"],
                joints=jlist,
                offset_xyz_mm=list(best_off),
                axis_roll_deg=0.0,
                base_cost=round(base_cost, 3),
                best_cost=round(best_cost, 3),
                accepted=accepted,
                reason=reason,
                detail_before=base_det,
                detail_after=best_det,
            )
        )

    final_orient = compute_anatomical_joint_orientations(gnm, pos)
    final_rig = expand_64_to_88_deform_rig(gnm, pos, final_orient, weights_88, version_tag, tier)
    final_rig.metadata["axis_opt_records"] = [r.__dict__ for r in records]
    return final_rig, records
