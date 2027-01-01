# Source: TrackA11Test/TrackA6Test/validate_track_a2.py::build and
# kit11/rebuild.py, using the original V2.7.4 + A5 + A6 package.
import numpy as np
from .gnm_loader import build_v1_0_baseline, expand_64_to_88_deform_rig, compute_bone_aligned_orientations
from .skeleton_estimator import build_v1_2_skeleton_rig
from .weight_generator import optimize_skinning_weights_v1_3, apply_anatomical_region_isolation_v1_4
from .anatomical_corrective import build_fullbody_anatomical_corrective_rig
from .a23_reference import attach_reference
from .shoulder_a4 import build_shoulder_a4
from .shoulder_a5 import build_shoulder_a5
from .shoulder_a6 import build_shoulder_a6

def build(g, v_m, tag):

    rig_std = build_v1_0_baseline(g, v_m, use_deform_88=True)
    idx64 = {n: i for i, n in enumerate(g.joint_names)}
    rig_v1_2, skel_rep = build_v1_2_skeleton_rig(
        g, v_m, weights_88=g.deform_weights_88, version_tag=f"{tag}_12", tier="Advanced"
    )
    pos_b = rig_std.joint_positions[:64].copy()
    for jn in [
        "left_eye",
        "right_eye",
        "head",
        "left_hand",
        "right_hand",
        "left_foot",
        "right_foot",
        "left_toe_base",
        "right_toe_base",
    ]:
        pos_b[idx64[jn]] = rig_v1_2.joint_positions[idx64[jn]]
    rig_base_p = expand_64_to_88_deform_rig(
        g,
        pos_b,
        compute_bone_aligned_orientations(g, pos_b, adapt_to_rest_pose=True),
        g.deform_weights_88,
        f"{tag}_12b",
        "Advanced",
    )
    rig_v1_3, _ = optimize_skinning_weights_v1_3(
        g, v_m, rig_base_p, version_tag=f"{tag}_13", tier="Advanced"
    )
    rig_v1_4, _ = apply_anatomical_region_isolation_v1_4(
        g, v_m, rig_v1_3, version_tag=f"{tag}_14", tier="Advanced"
    )
    _, a, rules = build_fullbody_anatomical_corrective_rig(
        g,
        v_m,
        rig_v1_4,
        soft_tissue_metrics=skel_rep.soft_tissue_metrics_mm,
        enable_deltamush_bake=True,
        version_tag=f"{tag}_TrackA",
        enable_axilla_dispersion=True,
        enable_axilla_a2=False,
    )
    return rig_std, a, rules


def reference(g, rest):
    _, track, rules = build(g, rest, "APose")
    a3 = attach_reference(g, rest, track)
    a4 = build_shoulder_a4(g, rest, a3)
    return build_shoulder_a6(g, rest, build_shoulder_a5(g, rest, a4)), rules


def crop(g, v):
    # Only compact the vertex indices in the browser's upper-body view.
    keep = (v[:, 1] > 1.112) | (np.abs(v[:, 0]) > 0.265)
    f = g.triangles
    faces = f[keep[f].all(1)]
    ids, indices = np.unique(faces, return_inverse=True)
    return ids, indices.reshape(-1, 3)


# kit7.shoulder_a7
LIMITS = (100, 100, 100, 150, 150)
DEFAULT = (65, 55, 50, 95, 100)
def coefficients(params=DEFAULT):
    p = np.asarray(params, dtype=float)
    if p.shape != (5,) or not (
        np.isfinite(p).all() and np.all(p >= 0) and np.all(p <= LIMITS)
    ):
        raise ValueError("A7 control range or length")
    u, b, r, d, c = p * 0.01
    return np.array([1.0, u, b, r, u * r, b * r, d, c])
