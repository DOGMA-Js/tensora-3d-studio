"""Body rig assembly and verified exports for GNM Body v4."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .anatomical_corrective import (
    build_fullbody_anatomical_corrective_rig,
    evaluate_corrective_transforms,
    export_universal_constraint_manifest,
)
from .gnm_loader import (
    build_v1_0_baseline,
    compute_bone_aligned_orientations,
    expand_64_to_88_deform_rig,
    load_gnm_v4,
    sha256_file,
)
from .kinematics import build_bind_matrices, lbs_deform, resolve_local_rotations
from .skeleton_estimator import build_v1_2_skeleton_rig
from .weight_generator import (
    apply_anatomical_region_isolation_v1_4,
    optimize_skinning_weights_v1_3,
)


def build_rig(gnm, vertices, mode="adaptive"):
    """Return (rig, correction rules). All input positions are in metres."""
    if mode not in {"standard", "adaptive"}:
        raise ValueError("Mode must be standard or adaptive")
    if vertices.shape != gnm.template_vertices.shape or not np.isfinite(vertices).all():
        raise ValueError("Expected finite, canonical GNM Body v4 vertices")
    standard = build_v1_0_baseline(gnm, vertices, use_deform_88=True)
    if mode == "standard":
        return standard, {}
    skeleton, report = build_v1_2_skeleton_rig(
        gnm, vertices, weights_88=gnm.deform_weights_88, version_tag="V1-2", tier="Advanced"
    )
    centers = standard.joint_positions[:64].copy()
    for name in (
        "left_eye",
        "right_eye",
        "head",
        "left_hand",
        "right_hand",
        "left_foot",
        "right_foot",
        "left_toe_base",
        "right_toe_base",
    ):
        index = gnm.joint_names.index(name)
        centers[index] = skeleton.joint_positions[index]
    base_rig = expand_64_to_88_deform_rig(
        gnm,
        centers,
        compute_bone_aligned_orientations(gnm, centers, adapt_to_rest_pose=True),
        gnm.deform_weights_88,
        version_tag="V1-2b",
        tier="Advanced",
    )
    weighted, _ = optimize_skinning_weights_v1_3(gnm, vertices, base_rig)
    isolated, _ = apply_anatomical_region_isolation_v1_4(gnm, vertices, weighted)
    _, rig, rules = build_fullbody_anatomical_corrective_rig(
        gnm,
        vertices,
        isolated,
        soft_tissue_metrics=report.soft_tissue_metrics_mm,
        enable_deltamush_bake=True,
        version_tag="V2.7.4",
    )
    return rig, rules


def pose(rig, rules, angles):
    rotations, slides = evaluate_corrective_transforms(angles, rules, auto_clavicle=False)
    return resolve_local_rotations(rig, rotations, local_translations_m=slides)[0]


