from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import numpy as np


# Quantitative verification tolerances (Section 8, 11, 12)
WEIGHT_SUM_TOL: float = 1e-5
WEIGHT_NONNEG_TOL: float = -1e-7
UV_SPLIT_SYNC_TOL: float = 1e-6        # meters
REST_RETURN_TOL: float = 1e-6          # meters
ROUNDTRIP_POS_TOL: float = 1e-5        # meters
ROUNDTRIP_IBM_TOL: float = 1e-5
BONE_LENGTH_DRIFT_TOL: float = 1e-5    # meters
ORTHO_TOL: float = 1e-5


@dataclass
class AuxiliaryJointSpec:
    """Explicit specification for every manual auxiliary joint (Section 9)."""
    name: str
    parent_name: str
    purpose: str
    position: Tuple[float, float, float]
    orientation: np.ndarray            # (3, 3) world bone-aligned rotation matrix
    rom_euler_deg: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]
    controlled_region: str
    protected_region: str
    connection_method: str
    joint_index: int = -1


@dataclass(frozen=True)
class AxillaProfile:
    """High-elevation endpoint for the original GNM vertex order."""
    vertices: np.ndarray
    target: np.ndarray
    right: np.ndarray


@dataclass(frozen=True)
class AxillaSurface:
    """Sparse A-3 offsets in the neutral torso frame (metres)."""
    vertices: np.ndarray
    right: np.ndarray
    share: np.ndarray
    rounded: np.ndarray
    strength: float = 1.
    outward: float = 1.


@dataclass
class RigModel:
    """Unified static rig representation shared across Standard / Advanced / Professional tiers."""
    version_tag: str                   # e.g. "V1-0", "V1-1", ..., "V1-6"
    tier: str                          # "Standard", "Advanced", "Professional"
    joint_names: List[str]             # length J
    joint_parents: np.ndarray          # (J,) int32, -1 for root
    joint_positions: np.ndarray        # (J, 3) float64 world rest positions (meters, +Y up, +Z fwd, +X left)
    joint_orientations: np.ndarray     # (J, 3, 3) float64 world bone-aligned rotation matrices (det=+1)
    weights: np.ndarray                # (J, 37105) float64 canonical vertex skinning weights
    control_joint_indices: np.ndarray  # (J,) int32 maps each deform joint to its control joint (self for ctrl/aux)
    twist_driver_indices: np.ndarray   # (J,) int32 -1 if not twist-driven
    twist_fractions: np.ndarray        # (J,) float64 0.0 if not twist-driven
    joint_roles: List[str]             # "control", "twist", "auxiliary"
    aux_specs: List[AuxiliaryJointSpec] = field(default_factory=list)
    metadata: Dict[str, object] = field(default_factory=dict)

    axilla_a2: Optional[AxillaProfile] = field(default=None, repr=False)
    axilla_a2_four: Optional[AxillaProfile] = field(default=None, repr=False)

    axilla_a3: Optional[AxillaSurface] = field(default=None, repr=False)
    shoulder_a4: Optional[tuple] = field(default=None, repr=False)
    shoulder_a5: Optional[tuple] = field(default=None, repr=False)
    shoulder_a6: Optional[tuple] = field(default=None, repr=False)

    @property
    def num_joints(self) -> int:
        return len(self.joint_names)

    def name_to_index(self) -> Dict[str, int]:
        return {n: i for i, n in enumerate(self.joint_names)}

    def validate(self) -> Dict[str, float]:
        J = self.num_joints
        assert self.joint_parents.shape == (J,)
        assert self.joint_positions.shape == (J, 3)
        assert self.joint_orientations.shape == (J, 3, 3)
        assert self.weights.shape[0] == J
        assert np.all(np.isfinite(self.joint_positions)), "Non-finite joint positions"
        assert np.all(np.isfinite(self.joint_orientations)), "Non-finite joint orientations"
        assert np.all(np.isfinite(self.weights)), "Non-finite skinning weights"

        min_w = float(self.weights.min())
        assert min_w >= WEIGHT_NONNEG_TOL, f"Negative skinning weight: {min_w}"

        col_sums = self.weights.sum(axis=0)
        max_sum_dev = float(np.max(np.abs(col_sums - 1.0)))
        assert max_sum_dev <= WEIGHT_SUM_TOL, f"Weight sum deviation {max_sum_dev} > {WEIGHT_SUM_TOL}"

        # Check rotation matrices orthogonality and right-handedness
        ortho_errs = []
        dets = []
        for j in range(J):
            R = self.joint_orientations[j]
            ortho_errs.append(float(np.max(np.abs(R.T @ R - np.eye(3)))))
            dets.append(float(np.linalg.det(R)))
        max_ortho = max(ortho_errs)
        min_det = min(dets)
        assert max_ortho <= ORTHO_TOL, f"Non-orthogonal orientation matrix: {max_ortho}"
        assert min_det > 0.999, f"Left-handed orientation matrix det={min_det}"

        # Check DAG topological order (parent < child)
        for j in range(J):
            p = int(self.joint_parents[j])
            assert p < j, f"Joint {j} ({self.joint_names[j]}) has parent {p} >= {j}"

        nnz = (self.weights > 1e-6).sum(axis=0)
        return {
            "num_joints": int(J),
            "min_weight": min_w,
            "max_weight_sum_dev": max_sum_dev,
            "max_ortho_err": max_ortho,
            "min_det": min_det,
            "max_influences": int(nnz.max()),
            "verts_gt_4_infl": int((nnz > 4).sum()),
            "verts_gt_8_infl": int((nnz > 8).sum()),
        }
