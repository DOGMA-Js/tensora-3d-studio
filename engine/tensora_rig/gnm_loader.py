from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

from .contracts import RigModel
from .model_file import model_path, verify


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class GNMData:
    template_vertices: np.ndarray  # (37105, 3) float64
    template_joints: np.ndarray  # (64, 3) float64
    triangles: np.ndarray  # (74000, 3) int32
    quads: np.ndarray  # (37000, 4) int32
    joint_names: list[str]  # 64
    joint_parents: np.ndarray  # (64,) int32
    template_orientations: np.ndarray  # (64, 3, 3) float64
    joint_regressor: np.ndarray  # (64, 37105) float64
    skinning_weights_64: np.ndarray  # (64, 37105) float64
    deform_joint_names: list[str]  # 88
    deform_ctrl_indices: np.ndarray  # (88,) int32
    deform_twist_drivers: np.ndarray  # (88,) int32
    deform_twist_fractions: np.ndarray  # (88,) float64
    deform_weights_88: np.ndarray  # (88, 37105) float64
    vertex_group_names: list[str]  # 53
    vertex_groups: np.ndarray  # (53, 37105) float32
    mirror_indices: np.ndarray  # (37105,) int32
    joint_identity_basis: np.ndarray  # (352, 64, 3) float32

    def vg_mask(self, name: str, thresh: float = 0.5) -> np.ndarray:
        return self.vertex_groups[self.vertex_group_names.index(name)] > thresh

    def joint_mirror_map(self) -> np.ndarray:
        m = np.arange(len(self.joint_names), dtype=np.int32)
        idx_map = {n: i for i, n in enumerate(self.joint_names)}
        for i, n in enumerate(self.joint_names):
            if n.startswith("left_"):
                rn = "right_" + n[5:]
                if rn in idx_map:
                    m[i] = idx_map[rn]
            elif n.startswith("right_"):
                ln = "left_" + n[6:]
                if ln in idx_map:
                    m[i] = idx_map[ln]
        return m


def load_gnm_v4(npz_path: str | None = None) -> GNMData:
    with np.load(verify(model_path(npz_path)), allow_pickle=False) as d:
        return GNMData(
            template_vertices=d["template_vertex_positions"].astype(np.float64),
            template_joints=d["template_joint_positions"].astype(np.float64),
            triangles=d["triangles"].astype(np.int32),
            quads=d["quads"].astype(np.int32),
            joint_names=[str(x) for x in d["joint_names"]],
            joint_parents=d["joint_parent_indices"].astype(np.int32),
            template_orientations=d["bone_aligned_template_joint_orientations"].astype(np.float64),
            joint_regressor=d["joint_regressor"].astype(np.float64),
            skinning_weights_64=d["skinning_weights"].astype(np.float64),
            deform_joint_names=[str(x) for x in d["deformation_rig/joint_names"]],
            deform_ctrl_indices=d["deformation_rig/control_joint_indices"].astype(np.int32),
            deform_twist_drivers=d["deformation_rig/twist_driver_indices"].astype(np.int32),
            deform_twist_fractions=d["deformation_rig/twist_fractions"].astype(np.float64),
            deform_weights_88=d["deformation_rig/skinning_weights"].astype(np.float64),
            vertex_group_names=[str(x) for x in d["vertex_group_names"]],
            vertex_groups=d["vertex_groups"].astype(np.float32),
            mirror_indices=d["mirror_indices"].astype(np.int32),
            joint_identity_basis=d["joint_identity_basis"].astype(np.float32),
        )


def _rotation_between_vectors(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Minimal-angle 3x3 rotation matrix mapping unit vector u to unit vector v."""
    u = u / (np.linalg.norm(u) + 1e-12)
    v = v / (np.linalg.norm(v) + 1e-12)
    c = float(np.clip(np.dot(u, v), -1.0, 1.0))
    if c > 1.0 - 1e-10:
        return np.eye(3, dtype=np.float64)
    if c < -1.0 + 1e-10:
        # 180 deg around orthogonal axis
        orth = np.array([1.0, 0.0, 0.0]) if abs(u[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        axis = np.cross(u, orth)
        axis /= np.linalg.norm(axis)
        return 2.0 * np.outer(axis, axis) - np.eye(3)
    cross = np.cross(u, v)
    s = np.linalg.norm(cross)
    K = np.array(
        [
            [0.0, -cross[2], cross[1]],
            [cross[2], 0.0, -cross[0]],
            [-cross[1], cross[0], 0.0],
        ],
        dtype=np.float64,
    )
    return np.eye(3) + K + (K @ K) * ((1.0 - c) / (s * s))


def _orthonormalize_polar(R: np.ndarray) -> np.ndarray:
    U, _, Vt = np.linalg.svd(R)
    Rn = U @ Vt
    if np.linalg.det(Rn) < 0:
        U[:, -1] *= -1.0
        Rn = U @ Vt
    return Rn


def compute_bone_aligned_orientations(
    gnm: GNMData,
    joint_positions: np.ndarray,
    adapt_to_rest_pose: bool = True,
) -> np.ndarray:
    """
    Compute bone-aligned world orientations (64, 3, 3) preserving GNM v4.0's exact local-axis
    convention (+Z distal on center/right, -Z distal on left; +Y flexion/abduction; det=+1)
    by parallel-transporting each GNM template bone frame onto the subject's rest bone vector.
    """
    if not adapt_to_rest_pose:
        return gnm.template_orientations.copy()

    J = len(gnm.joint_names)
    parents = gnm.joint_parents
    children_map: dict[int, list[int]] = {j: [] for j in range(J)}
    for j in range(J):
        if parents[j] >= 0:
            children_map[int(parents[j])].append(j)

    R_out = np.zeros((J, 3, 3), dtype=np.float64)
    for j in range(J):
        name = gnm.joint_names[j]
        R_tmpl = gnm.template_orientations[j]
        kids = children_map[j]
        # Primary bone vector in template vs subject:
        # For multi-child hubs (hips, spine_3, head, left_hand, right_hand), pick the primary anatomical axis!
        if name == "hips":
            child_idx = gnm.joint_names.index("spine_1")
        elif name == "spine_3":
            child_idx = gnm.joint_names.index("neck")
        elif name == "left_hand":
            child_idx = gnm.joint_names.index("left_hand_middle_1")
        elif name == "right_hand":
            child_idx = gnm.joint_names.index("right_hand_middle_1")
        elif name == "head":
            # Keep head aligned upright with face forward (+Z_world -> local X, +X_world -> local Y, +Y_world -> local Z)
            R_out[j] = _orthonormalize_polar(R_tmpl)
            continue
        elif len(kids) == 1:
            child_idx = kids[0]
        else:
            # Leaf joints (eyes, finger tips, toe_base): inherit parent transport
            p = int(parents[j])
            if p >= 0:
                R_delta_p = R_out[p] @ gnm.template_orientations[p].T
                R_out[j] = _orthonormalize_polar(R_delta_p @ R_tmpl)
            else:
                R_out[j] = _orthonormalize_polar(R_tmpl)
            continue

        d_tmpl = gnm.template_joints[child_idx] - gnm.template_joints[j]
        d_subj = joint_positions[child_idx] - joint_positions[j]
        if np.linalg.norm(d_tmpl) < 1e-6 or np.linalg.norm(d_subj) < 1e-6:
            R_out[j] = _orthonormalize_polar(R_tmpl)
            continue

        R_transport = _rotation_between_vectors(d_tmpl, d_subj)
        R_cand = _orthonormalize_polar(R_transport @ R_tmpl)

        # Verify exact longitudinal alignment (column 2 = ±bone_dir for non-hand single-child joints)
        if name not in ("left_hand", "right_hand"):
            sign = -1.0 if name.startswith("left_") else 1.0
            z_axis = sign * (d_subj / np.linalg.norm(d_subj))
            # Re-orthogonalize X and Y cleanly around exact z_axis
            y_proj = R_cand[:, 1] - np.dot(R_cand[:, 1], z_axis) * z_axis
            if np.linalg.norm(y_proj) > 1e-6:
                y_axis = y_proj / np.linalg.norm(y_proj)
                x_axis = np.cross(y_axis, z_axis)
                x_axis /= np.linalg.norm(x_axis)
                y_axis = np.cross(z_axis, x_axis)
                R_cand = np.column_stack([x_axis, y_axis, z_axis])
        R_out[j] = _orthonormalize_polar(R_cand)

    return R_out


def expand_64_to_88_deform_rig(
    gnm: GNMData,
    pos_64: np.ndarray,
    orient_64: np.ndarray,
    weights_88: np.ndarray,
    version_tag: str,
    tier: str,
) -> RigModel:
    """Build the 88-joint GNM deformation rig (64 control + 24 twist joints) cleanly."""
    J = 88
    names = list(gnm.deform_joint_names)
    parents = np.full(J, -1, dtype=np.int32)
    parents[:64] = gnm.joint_parents

    pos = np.zeros((J, 3), dtype=np.float64)
    pos[:64] = pos_64
    orients = np.zeros((J, 3, 3), dtype=np.float64)
    orients[:64] = orient_64
    roles = ["control"] * 64 + ["twist"] * 24

    # Place each twist joint along its control bone segment at twist_fraction!
    # Parent of every twist joint 64..87 is its control joint (d_ctrl[j]) so standard GLTF hierarchy stays clean.
    child_lookup = {
        "right_leg": "right_knee",
        "left_leg": "left_knee",
        "right_knee": "right_foot",
        "left_knee": "left_foot",
        "right_arm": "right_elbow",
        "left_arm": "left_elbow",
        "right_elbow": "right_hand",
        "left_elbow": "left_hand",
    }
    idx64 = {n: i for i, n in enumerate(gnm.joint_names)}

    for j in range(64, 88):
        ctrl = int(gnm.deform_ctrl_indices[j])
        frac = float(gnm.deform_twist_fractions[j])
        ctrl_name = gnm.joint_names[ctrl]
        child_name = child_lookup[ctrl_name]
        child_idx = idx64[child_name]
        parents[j] = ctrl
        pos[j] = (1.0 - frac) * pos_64[ctrl] + frac * pos_64[child_idx]
        orients[j] = orient_64[ctrl].copy()

    rig = RigModel(
        version_tag=version_tag,
        tier=tier,
        joint_names=names,
        joint_parents=parents,
        joint_positions=pos,
        joint_orientations=orients,
        weights=weights_88.copy(),
        control_joint_indices=gnm.deform_ctrl_indices.copy(),
        twist_driver_indices=gnm.deform_twist_drivers.copy(),
        twist_fractions=gnm.deform_twist_fractions.copy(),
        joint_roles=roles,
    )
    rig.validate()
    return rig


def build_v1_0_baseline(
    gnm: GNMData,
    canon_positions: np.ndarray,
    use_deform_88: bool = True,
) -> RigModel:
    """V1-0: Pure GNM v4.0 baseline using joint_regressor + GNM skinning weights on subject mesh."""
    pos_64 = gnm.joint_regressor @ canon_positions
    orient_64 = compute_bone_aligned_orientations(gnm, pos_64, adapt_to_rest_pose=True)
    if use_deform_88:
        return expand_64_to_88_deform_rig(
            gnm,
            pos_64,
            orient_64,
            gnm.deform_weights_88,
            version_tag="V1-0",
            tier="Standard",
        )
    rig = RigModel(
        version_tag="V1-0-64",
        tier="Standard",
        joint_names=list(gnm.joint_names),
        joint_parents=gnm.joint_parents.copy(),
        joint_positions=pos_64,
        joint_orientations=orient_64,
        weights=gnm.skinning_weights_64.copy(),
        control_joint_indices=np.arange(64, dtype=np.int32),
        twist_driver_indices=np.full(64, -1, dtype=np.int32),
        twist_fractions=np.zeros(64, dtype=np.float64),
        joint_roles=["control"] * 64,
    )
    rig.validate()
    return rig
