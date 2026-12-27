"""Camera geometry and contour sampling for the full-body solver.

Coordinates are measured in thousandths of standing height. The projection
distance describes the fit in these units, not a physical lens measurement.
"""
from __future__ import annotations
from dataclasses import dataclass

import cv2
import numpy as np
from scipy.sparse import hstack, vstack
from scipy.sparse.linalg import lsmr


@dataclass(frozen=True)
class PerspectiveCamera:
    """Weak-to-full pinhole perspective camera in body coordinates.

    Camera frame rows of ``R`` (3x3 orthonormal):
    - ``R[0]``: image +u (right)
    - ``R[1]``: image +v (down)
    - ``R[2]``: optical axis pointing *toward* the camera (+depth closer to lens)

    For a 3D point ``X``:
        q = (X - anchor) @ R.T   -> (qu, qv, qz)
        d = clip(1 - inv_dist * qz, 0.35, 2.5)
        uv = offset + scale * (qu, qv) / d

    When ``inv_dist == 0`` this reduces identically to orthographic projection.
    """

    R: np.ndarray
    anchor: np.ndarray
    scale: float
    inv_dist: float
    offset: np.ndarray

    def project(self, points: np.ndarray) -> np.ndarray:
        q = (np.asarray(points, dtype=float) - self.anchor) @ self.R.T
        denom = np.clip(1.0 - self.inv_dist * q[:, 2], 0.35, 2.5)
        return self.offset + (self.scale / denom[:, None]) * q[:, :2]

    def jacobian(self, points: np.ndarray, *, normalized: bool = False) -> np.ndarray:
        """Exact analytical d(uv)/dX of shape (N, 2, 3) in pixels per body unit (or unitless if normalized)."""
        q = (np.asarray(points, dtype=float) - self.anchor) @ self.R.T
        denom = np.clip(1.0 - self.inv_dist * q[:, 2], 0.35, 2.5)
        inv_d = 1.0 / denom
        gain = inv_d if normalized else (self.scale * inv_d)
        r0, r1, r2 = self.R[0], self.R[1], self.R[2]
        ku = (self.inv_dist * q[:, 0] * inv_d)[:, None]
        kv = (self.inv_dist * q[:, 1] * inv_d)[:, None]
        ju = gain[:, None] * (r0[None, :] + ku * r2[None, :])
        jv = gain[:, None] * (r1[None, :] + kv * r2[None, :])
        return np.stack((ju, jv), axis=1)


def ramp(x, a, b):
    w = np.clip((x-a)/(b-a), 0., 1.)
    return w*w*(3.-2.*w)


def outline(mask):
    curves = cv2.findContours(mask.astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    if not curves:
        return np.empty((0, 2))
    curve = max(curves, key=cv2.contourArea)[:, 0].astype(float)
    h, w = mask.shape
    return curve[((curve > 1) & (curve < [w - 2, h - 2])).all(1)]


def boundary(points, faces, shape):
    """Project the union, including concave arm and torso boundaries."""
    raster = np.zeros(shape, np.uint8)
    for triangle in np.rint(points).astype(np.int32)[faces]:
        cv2.fillConvexPoly(raster, triangle, 1)
    return outline(raster)


def projected_rows(camera, positions, basis, residual, gain):
    """One visible-contour observation system, in body space."""
    jac = camera.jacobian(positions, normalized=True)
    for j in range(2):
        weight = gain if gain.ndim == 1 else gain[:, j]
        block = hstack([basis.multiply((weight * jac[:, j, axis])[:, None])
                        for axis in range(3)])
        yield block, weight * residual[:, j]


def solve_field(blocks, rhs, damping):
    """Solve bounded, damped least-squares offsets in all three axes."""
    solution = lsmr(vstack(blocks, format='csr'), np.concatenate(rhs),
                    damp=damping, maxiter=60, atol=1.e-5, btol=1.e-5)[0]
    return solution.reshape(3, -1).T
