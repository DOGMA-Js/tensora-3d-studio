"""Clean-room TENSORA Hair V10 physical SDF surface-sliding and 3-tier clumping engine.

Adapts Hair V10.10 directly to any fitted Studio 1.2 portrait or combined full-body
GNM v4.0 mesh on CPU without modifying the native GNM registration mesh:
  1. Anchors progressive stratified barycentric scalp follicles onto the fitted
     24,820-triangle GNM head skin topology (portrait directly, combined via head_to_body).
  2. Builds a character-adapted 3D Head + Neck + Shoulder/Torso Signed Distance Field
     with the V10.9 pure-NumPy LogSumExp smooth lateral ear-curtain bridge.
  3. Runs V10.10 pure-gravity Euler-Bernoulli elastic-rod surface-sliding integration
     and Guide-First SDF-safe 3-tier multi-scale clumping across 4 equal-area scalp groups.
  4. Meshes an opaque inner scalp shadow veil + sculpted 3D V-ridge tapered ribbons with
     linear vertex colors (COLOR_0) for real-time Studio Three.js and Blender display,
     plus standalone hair-v10.glb and hair-v10-curves.npz exports.
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import struct

import numpy as np
from scipy.spatial import cKDTree

from .rig import Pack, correspondence, require
from .runtime import BODY, HEAD, head_to_body

ASSET = Path(__file__).resolve().parents[1] / "presets" / "hair" / "v10-scalp.npz"

STYLES = ("straight", "bob", "layered", "equal30")
PARTINGS = ("part50", "part60-left", "part60-right")
COLORS = ("brown", "black", "blonde")
QUALITIES = ("standard", "high", "ultra")

TAU = 2.0 * np.pi
PARENTS = np.asarray(["Front", "FrontSide", "Lateral", "Back"])
NAMES = np.asarray([
    "Front_L", "Front_C", "Front_R",
    "FrontSide_L", "FrontSide_R",
    "Lateral_L", "Lateral_R",
    "Back_L", "Back_C", "Back_R",
])
PARENT_OF = np.array([0, 0, 0, 1, 1, 2, 2, 3, 3, 3], dtype=np.uint8)

# Linear-space RGB palettes (root, mid-shaft, sunlit tip) for glTF 2.0 COLOR_0 + finish.js
PALETTES = {
    "brown": (
        np.array([0.042, 0.022, 0.012], dtype=np.float32),
        np.array([0.098, 0.052, 0.028], dtype=np.float32),
        np.array([0.138, 0.076, 0.040], dtype=np.float32),
    ),
    "black": (
        np.array([0.006, 0.006, 0.007], dtype=np.float32),
        np.array([0.014, 0.013, 0.014], dtype=np.float32),
        np.array([0.022, 0.020, 0.021], dtype=np.float32),
    ),
    "blonde": (
        np.array([0.125, 0.088, 0.052], dtype=np.float32),
        np.array([0.325, 0.255, 0.155], dtype=np.float32),
        np.array([0.435, 0.355, 0.228], dtype=np.float32),
    ),
}

# Smooth studio head-only bust continuation (when portrait mode has no full body below y=0.108)
_BUST_PROXY = {
    "shoulders_center": (0.0, 0.068, -0.012),
    "shoulders_radii": (0.158, 0.060, 0.076),
    "neck_center": (0.0, 0.145, -0.008),
    "neck_radii": (0.046, 0.072, 0.048),
    "torso_center": (0.0, -0.050, -0.008),
    "torso_radii": (0.140, 0.145, 0.095),
}


def validate_options(style: str, parting: str, color: str, quality: str = "standard") -> tuple[str, str, str, str]:
    if style not in STYLES or parting not in PARTINGS or color not in COLORS or quality not in QUALITIES:
        raise ValueError("헤어 V10 설정을 확인해 주세요.")
    return style, parting, color, quality


def enabled(record: dict) -> bool:
    cfg = record.get("hairV10")
    return bool(isinstance(cfg, dict) and cfg.get("enabled") is True and (record.get("combined") or record.get("portrait")))


@lru_cache(maxsize=1)
def scalp_template() -> dict[str, np.ndarray]:
    with np.load(ASSET, allow_pickle=False) as data:
        return {k: data[k] for k in data.files}


@lru_cache(maxsize=1)
def _canonical_head_ref():
    with np.load(HEAD, allow_pickle=False) as ref:
        v = ref["template_vertex_positions"].astype(np.float64)
        tri = ref["triangles"].astype(np.int32)
        groups = dict(zip(ref["vertex_group_names"].tolist(), ref["vertex_groups"] > 0.5))
    skin_tris = tri[groups["skin"][tri].all(1)]
    # Upper skull + mid-face skin anchor vertices for stable Procrustes alignment
    align_mask = groups["skin"] & (v[:, 1] > 0.195) & (~groups["ears"])
    return v, skin_tris, groups, align_mask


def _smoothstep(e0, e1, x) -> np.ndarray:
    t = np.clip((x - e0) / np.maximum(e1 - e0, 1e-8), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _norm(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-10)


def _gauss1d(arr: np.ndarray, sigma: float, axis: int) -> np.ndarray:
    rad = max(1, int(round(3.0 * sigma)))
    x = np.arange(-rad, rad + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / max(sigma, 1e-4)) ** 2)
    k /= k.sum()
    pad = [(0, 0)] * arr.ndim
    pad[axis] = (rad, rad)
    ap = np.pad(arr, pad, mode="edge")
    out = np.zeros_like(arr, dtype=np.float32)
    n = arr.shape[axis]
    sl = [slice(None)] * arr.ndim
    for i, w in enumerate(k):
        sl[axis] = slice(i, i + n)
        out += float(w) * ap[tuple(sl)]
    return out


def _smin(a: np.ndarray, b: np.ndarray, k: float = 0.016) -> np.ndarray:
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return (b * (1.0 - h) + a * h - k * h * (1.0 - h)).astype(np.float32)


def _vertex_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    acc = np.zeros_like(verts, dtype=np.float64)
    v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    fn = np.cross(v1 - v0, v2 - v0)
    for c in range(3):
        np.add.at(acc, faces[:, c], fn)
    return _norm(acc).astype(np.float32)


def _similarity_align(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, float, np.ndarray, np.ndarray]:
    """Compute Umeyama similarity transform: P_dst ~= (P_src - mu_s) @ R * scale + mu_d."""
    mu_s = src.mean(axis=0)
    mu_d = dst.mean(axis=0)
    xs = src - mu_s
    xd = dst - mu_d
    cov = (xs.T @ xd) / len(src)
    u, s, vt = np.linalg.svd(cov)
    d = np.eye(3, dtype=np.float64)
    if np.linalg.det(u @ vt) < 0:
        d[2, 2] = -1.0
    rot = u @ d @ vt
    var_s = float(np.sum(xs * xs) / len(src))
    scale = float(np.sum(s * np.diag(d)) / max(var_s, 1e-12))
    require(np.isfinite(scale) and 0.5 <= scale <= 2.0 and np.isfinite(rot).all(), "Invalid head alignment")
    return rot, scale, mu_s, mu_d


class CharacterSDF:
    """Pure-NumPy/SciPy character-adapted 3D Head + Upper-Body SDF with V10.9 ear-curtain bridge."""

    def __init__(self, surf_pts: np.ndarray, surf_nrm: np.ndarray, *, has_body: bool):
        self.surf_pts = surf_pts.astype(np.float32)
        self.surf_nrm = surf_nrm.astype(np.float32)
        self.tree = cKDTree(self.surf_pts)

        xs = np.linspace(-0.24, 0.24, 69, dtype=np.float32)
        ys = np.linspace(-0.14, 0.46, 86, dtype=np.float32)
        zs = np.linspace(-0.20, 0.22, 61, dtype=np.float32)
        gx, gy, gz = np.meshgrid(xs, ys, zs, indexing="ij")
        grid = np.stack([gx, gy, gz], axis=-1).reshape(-1, 3)

        dist, idx = self.tree.query(grid, k=1, workers=-1)
        near_p = self.surf_pts[idx]
        near_n = self.surf_nrm[idx]
        delta = grid - near_p
        dot_n = np.sum(delta * near_n, axis=-1)
        inside = dot_n < 0.0

        # Conservative inner skull core guarantees deep skull interior never flips positive
        skull_core = (
            (grid[:, 0] / 0.056) ** 2
            + ((grid[:, 1] - 0.300) / 0.072) ** 2
            + ((grid[:, 2] - 0.015) / 0.068) ** 2
        ) < 1.0
        inside |= skull_core

        if not has_body:
            # Open bottom rim of portrait head.glb below y=0.115: guard hollow underside flips
            open_under = (grid[:, 1] < 0.115) & (delta[:, 1] < -0.002)
            inside &= ~open_under
        else:
            # Conservative upper-torso & neck core prevents deep torso sign flips
            neck_core = (
                (grid[:, 0] / 0.036) ** 2
                + ((grid[:, 1] - 0.165) / 0.055) ** 2
                + ((grid[:, 2] + 0.005) / 0.038) ** 2
            ) < 1.0
            torso_core = (
                (grid[:, 0] / 0.110) ** 2
                + ((grid[:, 1] - 0.010) / 0.105) ** 2
                + ((grid[:, 2] + 0.005) / 0.065) ** 2
            ) < 1.0
            inside |= neck_core | torso_core

        sdf_mesh = np.where(inside, -dist, dist).astype(np.float32).reshape(len(xs), len(ys), len(zs))

        if not has_body:
            def ellip(c, r):
                qx = (gx - c[0]) / r[0]
                qy = (gy - c[1]) / r[1]
                qz = (gz - c[2]) / r[2]
                k0 = np.sqrt(qx * qx + qy * qy + qz * qz + 1e-12)
                k1 = np.sqrt((qx / r[0]) ** 2 + (qy / r[1]) ** 2 + (qz / r[2]) ** 2 + 1e-12)
                return (k0 * (k0 - 1.0) / k1).astype(np.float32)

            d_sh = ellip(_BUST_PROXY["shoulders_center"], _BUST_PROXY["shoulders_radii"])
            d_nk = ellip(_BUST_PROXY["neck_center"], _BUST_PROXY["neck_radii"])
            d_to = ellip(_BUST_PROXY["torso_center"], _BUST_PROXY["torso_radii"])
            qx_b = gx / 0.103
            qz_b = (gz + 0.012) / 0.080
            k0_b = np.sqrt(qx_b * qx_b + qz_b * qz_b + 1e-12)
            k1_b = np.sqrt((qx_b / 0.103) ** 2 + (qz_b / 0.080) ** 2 + 1e-12)
            d_cyl = (k0_b * (k0_b - 1.0) / k1_b).astype(np.float32)
            d_cap = (gy - 0.102).astype(np.float32)
            d_ext = (
                np.maximum(d_cyl, d_cap)
                + np.sqrt(np.maximum(d_cyl, 0.0) ** 2 + np.maximum(d_cap, 0.0) ** 2)
                - np.maximum(np.maximum(d_cyl, d_cap), 0.0)
            ).astype(np.float32)
            sdf_body = _smin(_smin(_smin(d_sh, d_nk, 0.022), d_to, 0.025), d_ext, 0.016)
            w_head = _smoothstep(0.085, 0.108, gy)
            sdf_clean = sdf_mesh * w_head + sdf_body * (1.0 - w_head)
        else:
            sdf_body = None
            sdf_clean = sdf_mesh

        # V10.9 Smooth Lateral Ear-Curtain Bridge (pure-NumPy LogSumExp along Y & Z)
        tau = 0.0055
        sdf_clip = np.clip(sdf_clean, -0.04, 0.08)
        dy_g = float(ys[1] - ys[0])
        dz_g = float(zs[1] - zs[0])
        exp_f = np.exp(-sdf_clip / tau).astype(np.float32)
        exp_blur = _gauss1d(_gauss1d(exp_f, 0.016 / dy_g, axis=1), 0.030 / dz_g, axis=2)
        sdf_env = (-tau * np.log(np.maximum(exp_blur, 1e-12))).astype(np.float32)

        w_lat = (
            _smoothstep(0.060, 0.076, np.abs(gx))
            * _smoothstep(0.180, 0.225, gy)
            * (1.0 - _smoothstep(0.325, 0.365, gy))
            * _smoothstep(-0.072, -0.038, gz)
            * (1.0 - _smoothstep(0.038, 0.074, gz))
        )
        sdf_curtain = sdf_clean * (1.0 - w_lat) + _smin(sdf_clean, sdf_env, 0.005) * w_lat
        self.sdf_all = _smin(sdf_curtain, sdf_body, 0.012) if sdf_body is not None else sdf_curtain

        dx_g = float(xs[1] - xs[0])
        gx_d, gy_d, gz_d = np.gradient(self.sdf_all, dx_g, dy_g, dz_g)
        gn = np.sqrt(gx_d * gx_d + gy_d * gy_d + gz_d * gz_d + 1e-12)
        self.grad = np.stack([gx_d / gn, gy_d / gn, gz_d / gn], axis=-1).astype(np.float32)

        self.x0, self.dx = float(xs[0]), dx_g
        self.y0, self.dy = float(ys[0]), dy_g
        self.z0, self.dz = float(zs[0]), dz_g
        self.nx, self.ny, self.nz = self.sdf_all.shape

    def query(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        orig = pts.shape[:-1]
        p = pts.reshape(-1, 3)
        fx = np.clip((p[:, 0] - self.x0) / self.dx, 0.0, self.nx - 1.0001)
        fy = np.clip((p[:, 1] - self.y0) / self.dy, 0.0, self.ny - 1.0001)
        fz = np.clip((p[:, 2] - self.z0) / self.dz, 0.0, self.nz - 1.0001)

        ix = fx.astype(np.int32)
        iy = fy.astype(np.int32)
        iz = fz.astype(np.int32)
        wx, wy, wz = fx - ix, fy - iy, fz - iz
        ix1, iy1, iz1 = ix + 1, iy + 1, iz + 1

        f = self.sdf_all
        c00 = f[ix, iy, iz] * (1.0 - wz) + f[ix, iy, iz1] * wz
        c01 = f[ix, iy1, iz] * (1.0 - wz) + f[ix, iy1, iz1] * wz
        c10 = f[ix1, iy, iz] * (1.0 - wz) + f[ix1, iy, iz1] * wz
        c11 = f[ix1, iy1, iz] * (1.0 - wz) + f[ix1, iy1, iz1] * wz
        d = (c00 * (1.0 - wy) + c01 * wy) * (1.0 - wx) + (c10 * (1.0 - wy) + c11 * wy) * wx

        G = self.grad
        g00 = G[ix, iy, iz] * (1.0 - wz)[:, None] + G[ix, iy, iz1] * wz[:, None]
        g01 = G[ix, iy1, iz] * (1.0 - wz)[:, None] + G[ix, iy1, iz1] * wz[:, None]
        g10 = G[ix1, iy, iz] * (1.0 - wz)[:, None] + G[ix1, iy, iz1] * wz[:, None]
        g11 = G[ix1, iy1, iz] * (1.0 - wz)[:, None] + G[ix1, iy1, iz1] * wz[:, None]
        g = (g00 * (1.0 - wy)[:, None] + g01 * wy[:, None]) * (1.0 - wx)[:, None] + (
            g10 * (1.0 - wy)[:, None] + g11 * wy[:, None]
        ) * wx[:, None]
        g = _norm(g).astype(np.float32)
        return d.reshape(orig), g.reshape(*orig, 3)

    def enforce_exact_surface(self, pts: np.ndarray, min_head: float = 0.0014, min_body: float = 0.0022) -> np.ndarray:
        """Push any ribbon vertex cleanly outside both the SDF curtain and exact mesh surface."""
        out = pts.copy()
        d, g = self.query(out)
        t_body = 1.0 - _smoothstep(0.155, 0.215, out[:, 1])
        margin = (min_head * (1.0 - t_body) + min_body * t_body).astype(np.float32)
        pen = d < margin
        if np.any(pen):
            out[pen] += (margin[pen] - d[pen])[:, None] * g[pen]
        dist, idx = self.tree.query(out, k=1, workers=-1)
        near_p = self.surf_pts[idx]
        near_n = self.surf_nrm[idx]
        signed = np.sum((out - near_p) * near_n, axis=-1)
        # Push only if actually inside or closer than min clearance in outward normal direction
        too_close = (dist < margin) & (signed < margin)
        if np.any(too_close):
            # Project cleanly to near_p + margin * near_n when inside or grazing skin
            push_need = np.maximum(margin[too_close] - signed[too_close], 0.0)
            out[too_close] += push_need[:, None] * near_n[too_close]
        return out


def _select_clump_guides(mid_pts: np.ndarray, bucket: np.ndarray, n_total: int, rng: np.random.Generator):
    n = len(mid_pts)
    guide_ids = []
    assign = np.zeros(n, dtype=np.int32)
    for b in np.unique(bucket):
        sel = np.flatnonzero(bucket == b)
        if len(sel) == 0:
            continue
        k_b = min(len(sel), max(2, int(round(n_total * (len(sel) / float(n))))))
        pool_n = min(len(sel), max(k_b * 12, 320))
        pool = sel[rng.choice(len(sel), pool_n, replace=False)] if len(sel) > pool_n else sel
        pts_p = mid_pts[pool]
        chosen = [int(rng.integers(0, len(pool)))]
        d2 = np.sum((pts_p - pts_p[chosen[0]]) ** 2, axis=1)
        for _ in range(1, k_b):
            nxt = int(np.argmax(d2))
            chosen.append(nxt)
            d2 = np.minimum(d2, np.sum((pts_p - pts_p[nxt]) ** 2, axis=1))
        g_global = pool[np.array(chosen, dtype=np.int32)]
        base = len(guide_ids)
        guide_ids.extend(g_global.tolist())
        _, nn = cKDTree(mid_pts[g_global]).query(mid_pts[sel], k=1)
        assign[sel] = base + nn.astype(np.int32)
    return np.array(guide_ids, dtype=np.int32), assign


def _push_outside(q: np.ndarray, sdf: CharacterSDF, min_head: float = 0.0025, min_body: float = 0.0040, strict: bool = False):
    d_all, g_all = sdf.query(q[:, 1:])
    y_sub = q[:, 1:, 1]
    t_body = 1.0 - _smoothstep(0.155, 0.215, y_sub)
    margin = (min_head * (1.0 - t_body) + min_body * t_body).astype(np.float32)
    margin[:, 0] = 0.0016
    pen = d_all < margin
    if np.any(pen):
        g_mod = g_all.copy()
        in_sh = pen & (y_sub < 0.172)
        if np.any(in_sh) and not strict:
            g_mod[in_sh, 0] *= 0.24
            g_mod[in_sh] = _norm(g_mod[in_sh])
        dot_g = np.maximum(np.sum(g_mod * g_all, axis=-1), 0.45)
        q[:, 1:][pen] += ((margin - d_all) / dot_g)[pen, None] * g_mod[pen]
    return q


def _resample_polylines(q: np.ndarray, targets: np.ndarray, k: int) -> np.ndarray:
    n, m, _ = q.shape
    seg = np.linalg.norm(np.diff(q, axis=1), axis=-1)
    cum = np.concatenate([np.zeros((n, 1), dtype=np.float32), np.cumsum(seg, axis=1)], axis=1)
    short = cum[:, -1] < (targets + 0.004)
    if np.any(short):
        q = q.copy()
        need = (targets[short] + 0.010 - cum[short, -1])[:, None]
        q[short, -1] += _norm(q[short, -1] - q[short, -2]) * need
        seg = np.linalg.norm(np.diff(q, axis=1), axis=-1)
        cum = np.concatenate([np.zeros((n, 1), dtype=np.float32), np.cumsum(seg, axis=1)], axis=1)
    frac = np.linspace(0.0, 1.0, k, dtype=np.float32)[None, :]
    t_eval = targets[:, None] * frac
    row_base = (np.arange(n, dtype=np.float64) * 10.0)[:, None]
    hi = np.searchsorted((cum.astype(np.float64) + row_base).ravel(), (t_eval.astype(np.float64) + row_base).ravel(), side="right")
    row_idx = np.repeat(np.arange(n, dtype=np.int32), k)
    hi = np.clip(hi - row_idx * m, 1, m - 1)
    lo = hi - 1
    c_lo = cum[row_idx, lo]
    c_hi = cum[row_idx, hi]
    alpha = np.clip((t_eval.ravel() - c_lo) / np.maximum(c_hi - c_lo, 1e-9), 0.0, 1.0).astype(np.float32)
    return (q[row_idx, lo] + (q[row_idx, hi] - q[row_idx, lo]) * alpha[:, None]).reshape(n, k, 3)


def _straight_hairline_y(x: np.ndarray, part_x: float) -> np.ndarray:
    """Smooth oval raised forehead hairline (+11.5mm at center) merging seamlessly into natural temples."""
    oval_raise = 0.0115 * np.exp(-((x / 0.034) ** 2))
    part_apex = 0.0028 * np.exp(-(((x - part_x) / 0.014) ** 2))
    base_y = 0.3595 - 0.032 * _smoothstep(0.038, 0.066, np.abs(x))
    return (base_y + oval_raise + part_apex).astype(np.float32)


def _solve_v10_curves(
    sdf: CharacterSDF,
    anchor: np.ndarray,
    normal: np.ndarray,
    pid: np.ndarray,
    style: str,
    parting: str,
    n_points: int = 32,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run V10.10 pure-gravity elastic-rod surface-sliding + 3-tier clumping on canonical follicles."""
    n = len(anchor)
    rng_attr = np.random.default_rng(63129)
    rng_sim = np.random.default_rng(20261228)

    cx, cz = -0.006, 0.011
    front_w = (_smoothstep(0.018, 0.068, anchor[:, 2]) * _smoothstep(0.316, 0.356, anchor[:, 1])).astype(np.float32)
    crown_w = (
        np.exp(-(((anchor[:, 0] - cx) / 0.046) ** 2 + ((anchor[:, 2] - cz) / 0.048) ** 2))
        * _smoothstep(0.357, 0.397, anchor[:, 1])
    ).astype(np.float32)

    eligible = front_w > 0.25
    if parting == "part50":
        part_x = 0.0
    elif parting == "part60-left":
        part_x = 0.0165
    else:
        part_x = -0.0165

    part_jitter = rng_attr.normal(0.0, 1.0, n).astype(np.float32)
    layer_jitter = rng_attr.normal(0.0, 1.0, n).astype(np.float32)

    # Graceful natural diagonal salon parting curve: starts at part_x on the forehead hairline (z~0.095)
    # and sweeps smoothly back toward the crown apex (z~0.00) with a super subtle organic S-flow!
    def _part_curve_x(z_val: np.ndarray) -> np.ndarray:
        t_z = _smoothstep(-0.010, 0.095, z_val)
        diag = part_x * (0.22 + 0.78 * t_z)
        gentle_s = (0.0007 if parting == "part50" else 0.0012) * np.sin((z_val - 0.03) * 30.0) * t_z
        return (diag + gentle_s).astype(np.float32)

    # Target lengths per flagship V10 preset
    z_norm = np.clip((anchor[:, 2] + 0.067) / 0.179, 0.0, 1.0)
    y_norm = np.clip((anchor[:, 1] - 0.222) / 0.185, 0.0, 1.0)
    is_straight = style == "straight"
    if is_straight:
        # Neat long straight hair (단정한 생머리): even, silky, long straight drape past the shoulders
        # Compute by smooth target hemline (y_tip ~ 0.015..0.045m) so top crown and lower layers align cleanly!
        y_hem = 0.022 + 0.014 * _smoothstep(0.45, 1.0, z_norm) + 0.008 * _smoothstep(0.040, 0.075, np.abs(anchor[:, 0]))
        arc_down = np.maximum(0.24, anchor[:, 1] - y_hem) * 1.06 + 0.016 * _smoothstep(0.35, 0.405, anchor[:, 1])
        target_lens = np.clip(arc_down + rng_sim.normal(0.0, 0.0032, n), 0.265, 0.395).astype(np.float32)
        wave_m = 0.0016
        clump_strength = 0.46
    elif style == "equal30":
        target_lens = np.full(n, 0.300, dtype=np.float32)
        wave_m = 0.0050
        clump_strength = 0.72
    elif style == "layered":
        base = 0.345 - 0.120 * _smoothstep(0.42, 0.96, z_norm)
        base += 0.022 * (y_norm - 0.5) * (1.0 - 0.65 * _smoothstep(0.60, 1.0, z_norm))
        base -= 0.018 * (np.abs(anchor[:, 0]) / 0.08) * (1.0 - z_norm)
        target_lens = np.clip(base + rng_sim.normal(0.0, 0.006, n), 0.17, 0.38).astype(np.float32)
        wave_m = 0.0062
        clump_strength = 0.76
    else:  # bob
        base = 0.135 + 0.095 * y_norm - 0.016 * _smoothstep(0.75, 1.0, z_norm)
        target_lens = np.clip(base + rng_sim.normal(0.0, 0.0045, n), 0.105, 0.255).astype(np.float32)
        wave_m = 0.0042
        clump_strength = 0.74

    max_raw = float(max(target_lens.max() + 0.055, 0.36))
    n_steps = 76 if is_straight else 72
    ds = max_raw / float(n_steps)
    rootp = (anchor + normal * 0.0014).astype(np.float32)

    part_center_z = _part_curve_x(anchor[:, 2])
    if is_straight:
        # Clean, calm salon-combed parting along the graceful diagonal curve (zero tangled crossover!)
        part_local = part_center_z + 0.0003 * part_jitter
    else:
        part_local = part_center_z + 0.0010 * part_jitter
    dx_part = anchor[:, 0] - part_local
    side_sign = np.where(dx_part >= 0.0, 1.0, -1.0).astype(np.float32)
    dist_part = np.abs(dx_part)

    elev = _smoothstep(0.222, 0.405, anchor[:, 1]).astype(np.float32)
    near_part_w = np.exp(-((dist_part / 0.036) ** 2)) * _smoothstep(-0.015, 0.065, anchor[:, 2]) * _smoothstep(0.340, 0.382, anchor[:, 1])
    if is_straight:
        vol_boost = (0.0038 * front_w + 0.0048 * crown_w + 0.0032 * near_part_w).astype(np.float32)
        temple_fill = 0.0026 * _smoothstep(0.042, 0.072, np.abs(anchor[:, 0])) * _smoothstep(0.24, 0.36, anchor[:, 1])
        layer_head = (0.0028 + 0.0058 * (elev ** 1.08) + 0.52 * vol_boost + temple_fill + 0.00025 * layer_jitter).astype(np.float32)
        layer_body = (0.0048 + 0.0135 * (elev ** 1.05) + 0.65 * vol_boost + 0.0012 * layer_jitter).astype(np.float32)
    else:
        vol_boost = (0.0032 * front_w + 0.0045 * crown_w + 0.0020 * near_part_w).astype(np.float32)
        layer_head = (0.0024 + 0.0052 * (elev ** 1.15) + 0.48 * vol_boost + 0.0010 * layer_jitter).astype(np.float32)
        layer_body = (0.0045 + 0.0135 * (elev ** 1.05) + 0.65 * vol_boost + 0.0020 * layer_jitter).astype(np.float32)

    grav = np.zeros((n, 3), dtype=np.float32)
    grav[:, 1] = -1.0
    g_tan = _norm(grav - normal * np.sum(grav * normal, axis=-1, keepdims=True))

    lat_vec = np.zeros((n, 3), dtype=np.float32)
    lat_vec[:, 0] = side_sign
    front_zone = _smoothstep(-0.015, 0.055, anchor[:, 2]) * _smoothstep(0.265, 0.335, anchor[:, 1])
    brow_back = ((-0.16 if is_straight else -0.42) * front_zone * (1.0 - 0.60 * _smoothstep(0.042, 0.074, np.abs(anchor[:, 0])))).astype(np.float32)
    near_part = np.exp(-((dist_part / 0.048) ** 2))
    part_strength = (
        (0.92 * front_zone + 0.62 * near_part * _smoothstep(-0.035, 0.025, anchor[:, 2]))
        * _smoothstep(0.255, 0.310, anchor[:, 1])
    ).astype(np.float32)
    if is_straight:
        # Keep temple/sideburn follicles flowing smoothly downward/forward so sides never look empty!
        is_temple_s = (np.abs(anchor[:, 0]) > 0.046) & (anchor[:, 2] > -0.025) & (anchor[:, 1] < 0.355)
        part_strength[is_temple_s] *= 0.25
    lat_vec[:, 2] = brow_back
    lat_tan = _norm(lat_vec - normal * np.sum(lat_vec * normal, axis=-1, keepdims=True))

    rx_w = anchor[:, 0] - cx
    rz_w = anchor[:, 2] - cz
    whorl_tan = _norm(np.stack([-rz_w, np.zeros(n, dtype=np.float32), rx_w], axis=-1))
    whorl_tan = _norm(whorl_tan - normal * np.sum(whorl_tan * normal, axis=-1, keepdims=True))

    lift = np.clip(
        (0.12 if is_straight else 0.07)
        + (0.22 if is_straight else 0.12) * np.exp(-((dist_part / 0.020) ** 2)) * _smoothstep(-0.012, 0.045, anchor[:, 2])
        + 0.12 * np.clip(vol_boost / 0.008, 0.0, 1.5),
        0.06,
        0.38 if is_straight else 0.28,
    ).astype(np.float32)
    # Near the parting crease itself, let roots emerge slightly more upward first before curving smoothly outward
    # (prevents creating a wide bald parting trench right at s=0!)
    part_init_scale = (1.0 - 0.35 * np.exp(-((dist_part / 0.014) ** 2)) * front_zone) if is_straight else 1.0
    v0_tan = _norm(
        (1.0 - 0.56 * np.clip(part_strength * part_init_scale, 0.0, 1.0))[:, None] * g_tan
        + (0.80 * part_strength * part_init_scale)[:, None] * lat_tan
        + ((0.11 if is_straight else 0.175) * crown_w)[:, None] * whorl_tan
    )
    v = _norm(v0_tan + lift[:, None] * normal)

    q = np.empty((n, n_steps + 1, 3), dtype=np.float32)
    q[:, 0] = rootp
    p_cur = rootp.copy()

    for k in range(1, n_steps + 1):
        s_arc = k * ds
        w_root = float(np.exp(-s_arc / 0.022))
        w_part_s = float(np.exp(-((s_arc - 0.024) / 0.044) ** 2))

        steer = np.zeros((n, 3), dtype=np.float32)
        steer[:, 1] = -1.0

        in_brow_y = _smoothstep(0.240, 0.310, p_cur[:, 1]) * (1.0 - _smoothstep(0.378 if is_straight else 0.375, 0.412, p_cur[:, 1]))
        front_face = _smoothstep(0.040, 0.098, p_cur[:, 2])
        if is_straight:
            # Graceful salon opening: delicate ~5mm teardrop at parting apex, sweeping smoothly to symmetric
            # cheekbone framing (±56mm) on both sides — never rips open a wide trench or exposes the ear on 6:4!
            t_fore = _smoothstep(0.388, 0.310, p_cur[:, 1])
            p_line_cur = _part_curve_x(p_cur[:, 2])
            x_target = (p_line_cur + side_sign * 0.0055) * (1.0 - t_fore) + (side_sign * 0.056) * t_fore
            gap_to_target = (x_target - p_cur[:, 0]) * side_sign
            need_out = np.clip(gap_to_target / 0.036, 0.0, 1.0) * in_brow_y * front_face
            steer[:, 0] += side_sign * (0.64 * w_part_s * part_strength + 1.08 * need_out)
            steer[:, 2] += -0.08 * need_out
            # Keep temples & side strands softly draped forward beside cheeks/neck (zero empty side gaps!)
            m_side = (np.abs(anchor[:, 0]) > 0.040) & (anchor[:, 2] > -0.025)
            cheek_y = _smoothstep(0.160, 0.235, p_cur[m_side, 1]) * (1.0 - _smoothstep(0.310, 0.360, p_cur[m_side, 1]))
            z_pull = np.clip((0.038 - p_cur[m_side, 2]) / 0.045, -0.25, 1.0) * cheek_y
            steer[m_side, 2] += 0.24 * z_pull
        else:
            need_out = np.clip((0.080 - np.abs(p_cur[:, 0])) / 0.052, 0.0, 1.0) * in_brow_y * front_face
            steer[:, 0] += side_sign * (0.72 * w_part_s * part_strength + 1.25 * need_out)
            steer[:, 2] += -0.35 * need_out

        # V10.7 pure-gravity shoulder anticipation
        d_cur, g_cur = sdf.query(p_cur)
        t_sh_y = 1.0 - _smoothstep(0.165, 0.225, p_cur[:, 1])
        w_soft = _smoothstep(0.034, 0.003, d_cur) * t_sh_y
        if np.any(w_soft > 0.005):
            steer[:, 2] += 0.55 * w_soft * g_cur[:, 2]
            steer[:, 0] += 0.14 * w_soft * g_cur[:, 0]
        low_y = 1.0 - _smoothstep(0.08, 0.20, p_cur[:, 1])
        x_lim = ((0.114 if is_straight else 0.124) + 0.018 * elev).astype(np.float32)
        over_x = np.maximum(np.abs(p_cur[:, 0]) - x_lim, 0.0)
        steer[:, 0] += -np.sign(p_cur[:, 0]) * np.clip(over_x / 0.035, 0.0, 1.0) * 0.45 * low_y

        v_des = _norm(w_root * v + (1.0 - w_root) * _norm(steer))
        v = _norm((0.74 if s_arc < 0.08 else 0.76) * v + (0.26 if s_arc < 0.08 else 0.24) * v_des)
        p_next = p_cur + ds * v

        d_sdf, g_sdf = sdf.query(p_next)
        t_ramp = _smoothstep(0.002, 0.022, s_arc)
        t_body = 1.0 - _smoothstep(0.155, 0.225, p_next[:, 1])
        h_target = np.maximum(
            0.0014 * (1.0 - t_ramp) + t_ramp * (layer_head * (1.0 - t_body) + layer_body * t_body),
            0.0024 if k >= 2 else 0.0014,
        )
        hit = d_sdf < h_target
        if np.any(hit):
            g_h = g_sdf[hit].copy()
            sh_h = p_next[hit, 1] < 0.172
            if np.any(sh_h):
                g_h[sh_h, 0] *= 0.12
                g_h[sh_h] = _norm(g_h[sh_h])
            dot_gh = np.maximum(np.sum(g_h * g_sdf[hit], axis=-1), 0.45)
            p_next[hit] += ((h_target[hit] - d_sdf[hit]) / dot_gh)[:, None] * g_h
            vn = np.sum(v[hit] * g_sdf[hit], axis=-1, keepdims=True)
            v[hit] = _norm(v[hit] - np.minimum(vn, 0.0) * g_sdf[hit])
            if np.any(sh_h):
                idx_sh = np.flatnonzero(hit)[sh_h]
                v[idx_sh, 0] *= 0.22
                v[idx_sh] = _norm(v[idx_sh])

        fy_c = (p_next[:, 1] - (0.262 if is_straight else 0.268)) / (0.066 if is_straight else 0.072)
        in_face_z = (p_next[:, 2] > (0.072 if is_straight else 0.068)) & (np.abs(fy_c) < 1.0)
        if np.any(in_face_z):
            x_win = (0.048 if is_straight else 0.058) + (0.015 if is_straight else 0.020) * np.sqrt(np.maximum(1.0 - fy_c[in_face_z] ** 2, 0.0))
            abs_x = np.abs(p_next[in_face_z, 0])
            intr = abs_x < x_win
            if np.any(intr):
                idx_f = np.flatnonzero(in_face_z)[intr]
                p_next[idx_f, 0] += side_sign[idx_f] * (x_win[intr] - abs_x[intr]) * 0.42
                d2, g2 = sdf.query(p_next[idx_f])
                h2 = h_target[idx_f]
                hit2 = d2 < h2
                if np.any(hit2):
                    p_next[idx_f[hit2]] += (h2[hit2] - d2[hit2])[:, None] * g2[hit2]

        q[:, k] = p_next
        p_cur = p_next

    # V10.8 14-pass Euler-Bernoulli elastic-rod relaxation
    s_arr = np.arange(n_steps + 1, dtype=np.float32) * ds
    w_bend = _smoothstep(0.025, 0.085, s_arr)[None, 1:-1, None]
    for it in range(14):
        q_mid = 0.25 * q[:, :-2] + 0.50 * q[:, 1:-1] + 0.25 * q[:, 2:]
        q[:, 1:-1] = q[:, 1:-1] * (1.0 - w_bend) + q_mid * w_bend
        if (it + 1) % 2 == 0 or it == 13:
            q = _push_outside(q, sdf, min_head=0.0028, min_body=0.0044)

    # Guide-First SDF-Safe 3-Tier Multi-Scale Clumping
    m = q.shape[1]
    t = np.linspace(0.0, 1.0, m, dtype=np.float32)[None, :]
    bucket = (side_sign > 0).astype(np.int32)
    avg_step = float(np.mean(np.linalg.norm(np.diff(q[:min(512, n), :12], axis=1), axis=-1)))
    mid_idx = int(np.clip(round(0.115 / max(avg_step, 0.002)), 8, m - 1))
    match_pts = q[:, mid_idx].copy()
    match_pts[:, 1] *= 2.2

    n_macro = min(64, max(16, n // 16))
    macro_ids, macro_assign = _select_clump_guides(match_pts, bucket, n_macro, rng_sim)
    q_macro = q[macro_ids].copy()
    nm = len(macro_ids)
    if is_straight:
        azim_m = np.arctan2(anchor[macro_ids, 0], anchor[macro_ids, 2] - 0.012).astype(np.float32)
        m_phase = (0.5 + 1.8 * np.abs(azim_m) + rng_sim.normal(0.0, 0.25, nm)).astype(np.float32)
    else:
        m_phase = rng_sim.uniform(0.0, TAU, nm).astype(np.float32)
    m_freq = rng_sim.uniform(0.80, 1.15, nm).astype(np.float32) if is_straight else rng_sim.uniform(1.10, 1.60, nm).astype(np.float32)
    m_ax = (wave_m * rng_sim.uniform(0.70, 1.30, nm)).astype(np.float32)
    m_az = (wave_m * rng_sim.uniform(0.45, 0.85, nm)).astype(np.float32)
    w_env = _smoothstep(0.16, 0.50, t) * (1.0 - 0.15 * _smoothstep(0.82, 1.0, t))
    q_macro[:, :, 0] += m_ax[:, None] * np.sin(TAU * m_freq[:, None] * t + m_phase[:, None]) * w_env
    q_macro[:, :, 2] += m_az[:, None] * np.cos(TAU * (m_freq[:, None] * 0.90) * t + m_phase[:, None] + 0.6) * w_env

    c_curl = 0.0085 if style == "bob" else (0.0055 if style == "layered" else (0.0075 if is_straight else 0.0032))
    tip_env = _smoothstep(0.66, 1.0, t) ** 1.8
    q_macro[:, :, 0] += (-c_curl * side_sign[macro_ids])[:, None] * tip_env
    m_z_dir = np.where(q_macro[:, -1, 2] >= 0.025, 1.0, -1.0).astype(np.float32)
    q_macro[:, :, 2] += (-0.35 * c_curl * m_z_dir)[:, None] * tip_env
    q_macro = _push_outside(q_macro, sdf, min_head=0.0036, min_body=0.0052)

    s_var = rng_sim.uniform(0.84, 1.06, n).astype(np.float32) if is_straight else rng_sim.uniform(0.78, 1.08, n).astype(np.float32)
    t_clump0 = 0.14 if style == "bob" else 0.25
    a_macro = (clump_strength * 0.64 * s_var)[:, None] * (_smoothstep(t_clump0, 0.88, t) ** 1.10)
    gm = q_macro[macro_assign]
    q_out = q.copy()
    q_out[:, :, 0] = q[:, :, 0] * (1.0 - a_macro) + gm[:, :, 0] * a_macro
    q_out[:, :, 2] = q[:, :, 2] * (1.0 - a_macro) + gm[:, :, 2] * a_macro
    q_out[:, :, 1] = q[:, :, 1] + 0.25 * a_macro * np.clip(gm[:, :, 1] - q[:, :, 1], -0.006, 0.006)

    # Tier 2 sub-ribbons
    n_sub = min(480 if n >= 4096 else 280, max(32, n // 4))
    match_sub = q_out[:, mid_idx].copy()
    match_sub[:, 1] *= 2.2
    sub_ids, sub_assign = _select_clump_guides(match_sub, bucket, n_sub, rng_sim)
    q_sub = q_out[sub_ids].copy()
    ns = len(sub_ids)
    s_phase = rng_sim.uniform(0.0, TAU, ns).astype(np.float32)
    sub_wave = (0.24 * wave_m * rng_sim.uniform(0.6, 1.30, ns)).astype(np.float32)
    w_env_s = _smoothstep(0.12, 0.44, t) * (1.0 - 0.20 * _smoothstep(0.80, 1.0, t))
    q_sub[:, :, 0] += sub_wave[:, None] * np.sin(TAU * 1.85 * t + s_phase[:, None]) * w_env_s
    q_sub[:, :, 2] += (0.60 * sub_wave)[:, None] * np.cos(TAU * 1.65 * t + s_phase[:, None] + 1.0) * w_env_s
    q_sub = _push_outside(q_sub, sdf, min_head=0.0030, min_body=0.0046)

    a_sub = (clump_strength * 0.42 * rng_sim.uniform(0.80, 1.10, n).astype(np.float32))[:, None] * _smoothstep(0.12, 0.84, t)
    gs = q_sub[sub_assign]
    q_out[:, :, 0] = q_out[:, :, 0] * (1.0 - a_sub) + gs[:, :, 0] * a_sub
    q_out[:, :, 2] = q_out[:, :, 2] * (1.0 - a_sub) + gs[:, :, 2] * a_sub
    q_out[:, :, 1] = q_out[:, :, 1] + 0.20 * a_sub * np.clip(gs[:, :, 1] - q_out[:, :, 1], -0.004, 0.004)

    # Tier 3 micro-separation and delicate rim-catching flyaways on high-density strand solves
    if n >= 2048:
        f_phase = rng_sim.uniform(0.0, TAU, n).astype(np.float32)
        f_s = 0.00024 if is_straight else 0.00055
        f_ax = rng_sim.normal(0.0, f_s, n).astype(np.float32)
        f_az = rng_sim.normal(0.0, f_s * 0.87, n).astype(np.float32)
        m_env = _smoothstep(0.10, 0.45, t) * (1.0 - 0.35 * _smoothstep(0.75, 1.0, t))
        q_out[:, :, 0] += f_ax[:, None] * np.sin(TAU * 2.4 * t + f_phase[:, None]) * m_env
        q_out[:, :, 2] += f_az[:, None] * np.cos(TAU * 2.1 * t + f_phase[:, None]) * m_env
        is_fly = rng_sim.random(n) < (0.007 if is_straight else 0.022)
        if np.any(is_fly):
            nf = int(is_fly.sum())
            fly_out = rng_sim.uniform(0.0014, 0.0028 if is_straight else 0.0048, nf).astype(np.float32)
            fly_ph = rng_sim.uniform(0.0, TAU, nf).astype(np.float32)
            fly_env = (np.maximum(np.sin(np.pi * t), 0.0) ** 1.35) * (1.0 - 0.45 * _smoothstep(0.70, 1.0, t))
            rad_dir = _norm(q_out[is_fly] - np.array([0.0, 0.28, 0.025], dtype=np.float32)[None, None, :])
            q_out[is_fly] += rad_dir * (fly_out[:, None] * fly_env)[:, :, None]
            q_out[is_fly, :, 0] += (0.0010 if is_straight else 0.0016) * np.sin(TAU * 1.9 * t + fly_ph[:, None]) * fly_env

    q_out[:, 0] = q[:, 0]
    q_out = _push_outside(q_out, sdf, min_head=0.0028, min_body=0.0052)
    for it_s in range(4):
        q_out[:, 1:-1] = 0.22 * q_out[:, :-2] + 0.56 * q_out[:, 1:-1] + 0.22 * q_out[:, 2:]
        q_out = _push_outside(q_out, sdf, min_head=0.0028, min_body=0.0054, strict=(it_s >= 2))

    curves = _resample_polylines(q_out, target_lens, k=n_points)

    # ── Soft Rounded Salon Parting Arch & Light Airy Root Volume (`︵ ︵`) ──
    # Uses a broad dome-preserving lift along blended outward normal + gentle up + soft brow pillow so
    # the silhouette stays a silky rounded Korean salon double-arch (`︵ ︵`) with ZERO pointy peaks!
    t_c = np.linspace(0.0, 1.0, n_points, dtype=np.float32)[None, :]  # (1, K)
    s_real = target_lens[:, None] * t_c  # exact arc length in meters (N, K)
    u_arch = np.clip(s_real / 0.120, 0.0, 1.0)
    # Broad smooth C1 envelope: 0 at root (s=0 tucked in parting), soft airy crest at s~3.8cm, 0 by 12.0cm
    arch_env = (np.maximum(np.sin(np.pi * (u_arch ** 0.72)), 0.0) ** 1.35).astype(np.float32)

    # Broad lateral dome support prevents cliff-drops/cat-ears next to the parting; gentle +28% parting accent
    top_dome_z = _smoothstep(-0.025, 0.048, anchor[:, 2]) * _smoothstep(0.332, 0.372, anchor[:, 1])
    top_dome_x = np.exp(-((anchor[:, 0] / 0.074) ** 2))
    part_accent = (0.72 + 0.28 * np.exp(-((dist_part / 0.038) ** 2))).astype(np.float32)
    # Balanced salon asymmetry on 6:4: fuller side sweeps gracefully higher (+8.0mm), narrower side rounds smoothly (+7.1mm)
    if abs(part_x) > 0.004:
        asym_w = np.where((part_x * side_sign) < 0.0, 1.15, 1.02).astype(np.float32)
    else:
        asym_w = np.ones(n, dtype=np.float32)

    lift_amp = (0.0070 if is_straight else 0.0048) * top_dome_z * top_dome_x * part_accent * asym_w
    front_pillow = _smoothstep(0.020, 0.090, anchor[:, 2])
    up_v = np.broadcast_to(np.array([[0.0, 1.0, 0.0]], dtype=np.float32), normal.shape)
    fwd_v = np.broadcast_to(np.array([[0.0, 0.0, 1.0]], dtype=np.float32), normal.shape)
    fwd_scale = np.where((part_x * side_sign) < 0.0, 0.36, 0.26).astype(np.float32) if abs(part_x) > 0.004 else 0.28
    lift_dir = _norm(0.48 * normal + 0.52 * up_v + (fwd_scale * front_pillow)[:, None] * fwd_v)
    curves += lift_dir[:, None, :] * (lift_amp[:, None] * arch_env)[:, :, None]

    # Delicate crisp parting separation (0.7mm/side -> fine ~1.4mm natural parting line, zero stray crossovers!)
    near_front_part = (top_dome_z > 0.15) & (dist_part < 0.018)
    if np.any(near_front_part):
        idx_p = np.flatnonzero(near_front_part)
        sub_c = curves[idx_p, 1:].copy()
        p_line_sub = _part_curve_x(sub_c[:, :, 2])
        ss_sub = side_sign[idx_p, None]
        s_sub = s_real[idx_p, 1:]
        w_clean = _smoothstep(0.003, 0.014, s_sub) * (1.0 - _smoothstep(0.050, 0.080, s_sub))
        min_gap = 0.0007 * w_clean
        signed_sub = (sub_c[:, :, 0] - p_line_sub) * ss_sub
        crossed = (w_clean > 0.05) & (signed_sub < min_gap)
        if np.any(crossed):
            sub_c[:, :, 0][crossed] = (p_line_sub + ss_sub * min_gap)[crossed]
            sm = sub_c.copy()
            sm[:, 1:-1] = 0.18 * sub_c[:, :-2] + 0.64 * sub_c[:, 1:-1] + 0.18 * sub_c[:, 2:]
            w_sm = (1.0 - _smoothstep(0.070, 0.110, s_sub))[:, :, None]
            curves[idx_p, 1:] = sub_c * (1.0 - w_sm) + sm * w_sm

    if is_straight:
        # Ultra-clean gentle inward glide on the bottom 25% of straight ends so tips lie sleekly over shoulders
        tip_g = _smoothstep(0.68, 1.0, t_c) ** 1.7
        rx = curves[:, :, 0]
        rz = curves[:, :, 2] - 0.012
        rl = np.sqrt(rx * rx + rz * rz + 1e-8)
        curves[:, :, 0] += (-0.009 * rx / rl) * tip_g
        curves[:, :, 2] += (-0.005 * rz / rl) * tip_g

    curves = _push_outside(curves, sdf, min_head=0.0028, min_body=0.0052)
    return curves, target_lens, macro_assign, np.array([part_x], dtype=np.float32)


def _build_scalp_veil(
    head_v_canon: np.ndarray,
    skin_tris: np.ndarray,
    scalp_faces: np.ndarray,
    part_x: float,
    c_root: np.ndarray,
    raise_hairline: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Opaque sleek inner scalp shadow veil preventing bald-spot shine-through."""
    s_tris = skin_tris[scalp_faces]
    u_verts, inv = np.unique(s_tris.ravel(), return_inverse=True)
    veil_tris = inv.reshape(-1, 3).astype(np.int32)
    veil_base = head_v_canon[u_verts].astype(np.float32)
    head_nrm = _vertex_normals(head_v_canon, skin_tris)
    veil_nrm = head_nrm[u_verts]

    edges = np.vstack([
        veil_tris[:, [0, 1]], veil_tris[:, [1, 2]], veil_tris[:, [2, 0]],
        veil_tris[:, [1, 0]], veil_tris[:, [2, 1]], veil_tris[:, [0, 2]],
    ])
    edges_sorted = np.sort(edges, axis=1)
    _, e_idx, e_cnt = np.unique(edges_sorted, axis=0, return_index=True, return_counts=True)
    boundary_verts = np.unique(edges_sorted[e_idx[e_cnt == 1]].ravel())
    b_dist = cKDTree(veil_base[boundary_verts]).query(veil_base, k=1)[0].astype(np.float32)

    front_part = _smoothstep(0.000, 0.065, veil_base[:, 2]) * _smoothstep(0.320, 0.365, veil_base[:, 1])
    t_vz = _smoothstep(-0.010, 0.095, veil_base[:, 2])
    veil_part_x = part_x * (0.22 + 0.78 * t_vz)
    part_dip = np.exp(-((veil_base[:, 0] - veil_part_x) / 0.0036) ** 2) * front_part
    veil_lift = (0.0011 + 0.0014 * _smoothstep(0.002, 0.018, b_dist)) * (1.0 - 0.55 * part_dip)
    if raise_hairline:
        # Tuck the coarse scalp veil cleanly 9mm BEHIND the smooth oval forehead hairline (including temples)
        # so ZERO jagged dark triangle edge ever pokes out onto the forehead skin!
        y_line = _straight_hairline_y(veil_base[:, 0], part_x) + 0.0090
        low_fore = _smoothstep(0.036, 0.072, veil_base[:, 2]) * (1.0 - _smoothstep(y_line - 0.006, y_line + 0.008, veil_base[:, 1]))
        veil_lift = veil_lift * (1.0 - low_fore) - 0.0048 * low_fore
    veil_pos = veil_base + veil_nrm * veil_lift[:, None]
    veil_col = np.broadcast_to((c_root * 0.96)[None, :], veil_pos.shape).copy()
    veil_uv = np.tile(np.array([[0.5, 0.0]], dtype=np.float32), (len(veil_pos), 1))
    return veil_pos, veil_nrm, veil_col, veil_uv, veil_tris


def _build_hair_mesh_canonical(
    curves: np.ndarray,
    macro_assign: np.ndarray,
    sdf: CharacterSDF,
    head_v_canon: np.ndarray,
    skin_tris: np.ndarray,
    scalp_faces: np.ndarray,
    part_x: float,
    color_name: str,
    quality: str = "standard",
    style: str = "bob",
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build opaque scalp shadow veil + quality-appropriate 3D hair geometry in canonical space."""
    c_root, c_mid, c_tip = PALETTES[color_name]
    rng = np.random.default_rng(20261229)

    veil_pos, veil_nrm, veil_col, veil_uv, veil_tris = _build_scalp_veil(
        head_v_canon, skin_tris, scalp_faces, part_x, c_root,
        raise_hairline=(style == "straight"),
    )

    n_r = len(curves)

    # ── High GPU (4,096 fine strands) & Ultra GPU (10,240 ultra-fine micro-strands) ──
    # Pure geometric micro-strands with 2-vert rounded cross-section + apex (21 verts, 19 tris/strand)
    # get hardware 4x MSAA silk anti-aliasing with zero alpha-cutout stair-stepping and full OBJ parity.
    if quality in ("high", "ultra"):
        st_idx = np.linspace(0, curves.shape[1] - 1, 11).round().astype(np.int32)
        pts = curves[:, st_idx, :].copy()  # (N, 11, 3)
        m = pts.shape[1]  # 11
        n_rings = m - 1  # 10
        t_vals = np.linspace(0.0, 1.0, m, dtype=np.float32)

        tang = np.empty_like(pts)
        tang[:, 0] = _norm(pts[:, 1] - pts[:, 0])
        tang[:, -1] = _norm(pts[:, -1] - pts[:, -2])
        tang[:, 1:-1] = _norm(pts[:, 2:] - pts[:, :-2])

        _, g_all = sdf.query(pts)
        n_out = g_all - tang * np.sum(g_all * tang, axis=-1, keepdims=True)
        bad_n = np.linalg.norm(n_out, axis=-1) < 1e-4
        if np.any(bad_n):
            fb = np.array([0.0, 0.0, 1.0], dtype=np.float32)
            n_out[bad_n] = fb - tang[bad_n] * tang[bad_n, 2:3]
        n_out = _norm(n_out)
        b_side = _norm(np.cross(tang, n_out))

        is_outer = rng.random(n_r) < 0.48
        if quality == "high":
            # 4,096 fine strands: 0.85..1.45mm outer, 1.45..2.25mm inner volume -> lush coverage + fine tips
            base_hw = np.where(is_outer, rng.uniform(0.00085, 0.00145, n_r), rng.uniform(0.00145, 0.00225, n_r)).astype(np.float32)
        else:
            # 10,240 ultra-fine strands: 0.55..1.05mm outer, 1.05..1.65mm inner -> Cycles-like silk fibers
            base_hw = np.where(is_outer, rng.uniform(0.00055, 0.00105, n_r), rng.uniform(0.00105, 0.00165, n_r)).astype(np.float32)
        radial_offset = np.where(is_outer, rng.uniform(0.0006, 0.0022, n_r), rng.uniform(-0.0003, 0.0005, n_r)).astype(np.float32)

        w_prof = (0.48 + 0.52 * _smoothstep(0.0, 0.06, t_vals)) * (1.0 - (_smoothstep(0.68, 1.0, t_vals) ** 1.35))
        hw = base_hw[:, None] * w_prof[None, :]
        center_line = pts + n_out * (radial_offset[:, None] * _smoothstep(0.04, 0.20, t_vals)[None, :])[:, :, None]

        v_left = center_line[:, :n_rings] - b_side[:, :n_rings] * hw[:, :n_rings, None]
        v_right = center_line[:, :n_rings] + b_side[:, :n_rings] * hw[:, :n_rings, None]
        v_tip = center_line[:, -1:]
        rings = np.stack([v_left, v_right], axis=2).reshape(n_r, n_rings * 2, 3)
        rib_pos = np.concatenate([rings, v_tip], axis=1).reshape(-1, 3).astype(np.float32)

        v_per = n_rings * 2 + 1  # 21
        local_idx = np.tile(np.arange(v_per, dtype=np.int32), n_r)
        non_root = local_idx >= 2
        rib_pos[non_root] = sdf.enforce_exact_surface(rib_pos[non_root], min_head=0.0011, min_body=0.0019)

        # Outward-wound quads + tip triangle: (a0, a1, b0), (a1, b1, b0), (last0, last1, tip)
        base_tris = []
        for k in range(n_rings - 1):
            a0, a1 = 2 * k, 2 * k + 1
            b0, b1 = 2 * (k + 1), 2 * (k + 1) + 1
            base_tris.extend([(a0, a1, b0), (a1, b1, b0)])
        base_tris.append((2 * (n_rings - 1), 2 * (n_rings - 1) + 1, n_rings * 2))
        base_tris_arr = np.array(base_tris, dtype=np.int32)  # (19, 3)
        offsets = (np.arange(n_r, dtype=np.int32) * v_per)[:, None, None]
        rib_tris = (base_tris_arr[None, :, :] + offsets).reshape(-1, 3)

        # Rounded micro-cylinder normals across each fine strand for sparkling GPU Kajiya-Kay sheen
        n_left = _norm(n_out[:, :n_rings] - 0.35 * b_side[:, :n_rings])
        n_right = _norm(n_out[:, :n_rings] + 0.35 * b_side[:, :n_rings])
        n_tip = n_out[:, -1:]
        rib_nrm = np.concatenate(
            [np.stack([n_left, n_right], axis=2).reshape(n_r, n_rings * 2, 3), n_tip],
            axis=1,
        ).reshape(-1, 3).astype(np.float32)

        macro_tone = rng.uniform(0.84, 1.16, int(macro_assign.max()) + 1).astype(np.float32)[macro_assign]
        strand_tone = rng.uniform(0.78, 1.22, n_r).astype(np.float32) * np.where(is_outer, 1.08, 0.90)
        tone = (macro_tone * strand_tone)[:, None]

        t_mid = _smoothstep(0.0, 0.45, t_vals)
        t_end = _smoothstep(0.55, 1.0, t_vals)
        ramp = (
            c_root[None, :] * (1.0 - t_mid[:, None])
            + c_mid[None, :] * (t_mid[:, None] * (1.0 - t_end[:, None]))
            + c_tip[None, :] * t_end[:, None]
        )
        root_ao = (0.66 + 0.34 * _smoothstep(0.0, 0.14, t_vals))[:, None]
        ramp = (ramp * root_ao).astype(np.float32)

        ring_col = ramp[None, :n_rings, :] * tone[:, :, None]
        c_tip_v = (ramp[None, -1:, :] * tone[:, :, None]).astype(np.float32)
        rib_col = np.concatenate(
            [np.stack([ring_col * 0.90, ring_col * 1.04], axis=2).reshape(n_r, n_rings * 2, 3), c_tip_v],
            axis=1,
        ).reshape(-1, 3)
        rib_col = np.clip(rib_col, 0.0, 1.0).astype(np.float32)

        uv_ring = np.zeros((n_rings, 2, 2), dtype=np.float32)
        uv_ring[:, 0, 0] = 0.0
        uv_ring[:, 1, 0] = 1.0
        uv_ring[:, :, 1] = t_vals[:n_rings, None]
        uv_one = np.vstack([uv_ring.reshape(-1, 2), np.array([[0.5, 1.0]], dtype=np.float32)])
        rib_uv = np.tile(uv_one, (n_r, 1))

        n_veil = len(veil_pos)
        return (
            np.vstack([veil_pos, rib_pos]).astype(np.float32),
            np.vstack([veil_nrm, rib_nrm]).astype(np.float32),
            np.vstack([veil_col, rib_col]).astype(np.float32),
            np.vstack([veil_uv, rib_uv]).astype(np.float32),
            np.vstack([veil_tris, rib_tris + n_veil]).astype(np.int32),
        )

    # ── Standard (1,024 solid V-ridge ribbons) ──
    st_idx = np.linspace(0, curves.shape[1] - 1, 13).round().astype(np.int32)
    pts = curves[:, st_idx, :].copy()  # (N, 13, 3)
    m = pts.shape[1]  # 13
    n_rings = m - 1  # 12
    t_vals = np.linspace(0.0, 1.0, m, dtype=np.float32)

    tang = np.empty_like(pts)
    tang[:, 0] = _norm(pts[:, 1] - pts[:, 0])
    tang[:, -1] = _norm(pts[:, -1] - pts[:, -2])
    tang[:, 1:-1] = _norm(pts[:, 2:] - pts[:, :-2])

    _, g_all = sdf.query(pts)
    n_out = g_all - tang * np.sum(g_all * tang, axis=-1, keepdims=True)
    bad_n = np.linalg.norm(n_out, axis=-1) < 1e-4
    if np.any(bad_n):
        fallback = np.array([0.0, 0.0, 1.0], dtype=np.float32)
        n_out[bad_n] = fallback - tang[bad_n] * tang[bad_n, 2:3]
    n_out = _norm(n_out)
    b_side = _norm(np.cross(tang, n_out))

    is_outer = rng.random(n_r) < 0.52
    base_hw = np.where(is_outer, rng.uniform(0.0024, 0.0038, n_r), rng.uniform(0.0050, 0.0070, n_r)).astype(np.float32)
    radial_offset = np.where(is_outer, rng.uniform(0.0009, 0.0020, n_r), 0.0).astype(np.float32)
    root_taper = 0.58 + 0.42 * _smoothstep(0.0, 0.10, t_vals)
    tip_taper = 1.0 - (_smoothstep(0.64, 1.0, t_vals) ** 1.30)
    w_prof = root_taper * (0.92 + 0.14 * np.sin(np.pi * np.clip(t_vals * 0.90, 0.0, 1.0))) * tip_taper
    ridge_scale = np.where(is_outer, 0.20, 0.14).astype(np.float32)

    hw = base_hw[:, None] * w_prof[None, :]
    ridge_h = hw * ridge_scale[:, None]
    center_line = pts + n_out * (radial_offset[:, None] * _smoothstep(0.04, 0.20, t_vals)[None, :])[:, :, None]

    v_left = center_line[:, :n_rings] - b_side[:, :n_rings] * hw[:, :n_rings, None]
    v_mid = center_line[:, :n_rings] + n_out[:, :n_rings] * ridge_h[:, :n_rings, None]
    v_right = center_line[:, :n_rings] + b_side[:, :n_rings] * hw[:, :n_rings, None]
    v_tip = center_line[:, -1:]

    rings = np.stack([v_left, v_mid, v_right], axis=2).reshape(n_r, n_rings * 3, 3)
    rib_pos = np.concatenate([rings, v_tip], axis=1).reshape(-1, 3).astype(np.float32)

    v_per = n_rings * 3 + 1  # 37
    local_idx = np.tile(np.arange(v_per, dtype=np.int32), n_r)
    non_root = local_idx >= 3
    rib_pos[non_root] = sdf.enforce_exact_surface(rib_pos[non_root], min_head=0.0012, min_body=0.0020)

    base_tris = []
    for k in range(n_rings - 1):
        a0, a1, a2 = 3 * k, 3 * k + 1, 3 * k + 2
        b0, b1, b2 = 3 * (k + 1), 3 * (k + 1) + 1, 3 * (k + 1) + 2
        base_tris.extend([
            (a0, a1, b0), (a1, b1, b0),
            (a1, a2, b1), (a2, b2, b1),
        ])
    last0, last1, last2 = 3 * (n_rings - 1), 3 * (n_rings - 1) + 1, 3 * (n_rings - 1) + 2
    tip_i = n_rings * 3
    base_tris.extend([(last0, last1, tip_i), (last1, last2, tip_i)])
    base_tris_arr = np.array(base_tris, dtype=np.int32)

    offsets = (np.arange(n_r, dtype=np.int32) * v_per)[:, None, None]
    rib_tris = (base_tris_arr[None, :, :] + offsets).reshape(-1, 3)

    n_left = _norm(n_out[:, :n_rings] - 0.28 * b_side[:, :n_rings])
    n_mid = n_out[:, :n_rings]
    n_right = _norm(n_out[:, :n_rings] + 0.28 * b_side[:, :n_rings])
    n_tip = n_out[:, -1:]
    shell_nrm = np.concatenate(
        [np.stack([n_left, n_mid, n_right], axis=2).reshape(n_r, n_rings * 3, 3), n_tip],
        axis=1,
    ).reshape(-1, 3)
    geom_nrm = _vertex_normals(rib_pos, rib_tris)
    rib_nrm = _norm(0.80 * shell_nrm + 0.20 * geom_nrm).astype(np.float32)

    macro_tone = rng.uniform(0.84, 1.16, int(macro_assign.max()) + 1).astype(np.float32)[macro_assign]
    strand_tone = rng.uniform(0.88, 1.12, n_r).astype(np.float32) * np.where(is_outer, 1.07, 0.91)
    tone = (macro_tone * strand_tone)[:, None]

    t_mid = _smoothstep(0.0, 0.45, t_vals)
    t_end = _smoothstep(0.55, 1.0, t_vals)
    ramp = (
        c_root[None, :] * (1.0 - t_mid[:, None])
        + c_mid[None, :] * (t_mid[:, None] * (1.0 - t_end[:, None]))
        + c_tip[None, :] * t_end[:, None]
    )
    root_ao = (0.55 + 0.45 * _smoothstep(0.0, 0.16, t_vals))[:, None]
    ramp = (ramp * root_ao).astype(np.float32)

    ring_col = ramp[None, :n_rings, :] * tone[:, :, None]
    c_left = ring_col * 0.80
    c_cent = ring_col * 1.06
    c_right = ring_col * 0.80
    c_tip_v = (ramp[None, -1:, :] * tone[:, :, None]).astype(np.float32)
    rib_col = np.concatenate(
        [np.stack([c_left, c_cent, c_right], axis=2).reshape(n_r, n_rings * 3, 3), c_tip_v],
        axis=1,
    ).reshape(-1, 3)
    rib_col = np.clip(rib_col, 0.0, 1.0).astype(np.float32)

    uv_ring = np.zeros((n_rings, 3, 2), dtype=np.float32)
    uv_ring[:, 0, 0] = 0.0
    uv_ring[:, 1, 0] = 0.5
    uv_ring[:, 2, 0] = 1.0
    uv_ring[:, :, 1] = t_vals[:n_rings, None]
    uv_one = np.vstack([uv_ring.reshape(-1, 2), np.array([[0.5, 1.0]], dtype=np.float32)])
    rib_uv = np.tile(uv_one, (n_r, 1))

    n_veil = len(veil_pos)
    all_pos = np.vstack([veil_pos, rib_pos]).astype(np.float32)
    all_nrm = np.vstack([veil_nrm, rib_nrm]).astype(np.float32)
    all_col = np.vstack([veil_col, rib_col]).astype(np.float32)
    all_uv = np.vstack([veil_uv, rib_uv]).astype(np.float32)
    all_tris = np.vstack([veil_tris, rib_tris + n_veil]).astype(np.int32)
    return all_pos, all_nrm, all_col, all_uv, all_tris


def _sample_follicles(
    tpl: dict[str, np.ndarray],
    n_target: int,
    head_ref: np.ndarray | None = None,
    skin_tris: np.ndarray | None = None,
    style: str = "bob",
    parting: str = "part50",
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (root_face, bary, pid, sid) for any count; lifts front hairline & fills parting/temples for 'straight'."""
    rf_all = tpl["root_face"].astype(np.int32)
    b_ab_all = tpl["bary_ab"].astype(np.float32) / 65535.0
    b_c_all = np.maximum(1.0 - b_ab_all[:, 0] - b_ab_all[:, 1], 0.0)
    bary_all = np.stack([b_ab_all[:, 0], b_ab_all[:, 1], b_c_all], axis=1)
    pid_all = tpl["pid"]
    sid_all = tpl["sid"]

    if style == "straight" and head_ref is not None and skin_tris is not None:
        # Smooth oval raised forehead hairline merging cleanly into natural temples (zero corner stair-step!)
        # Clamped ±0.9mm organic scatter prevents stray isolated roots from floating below the hairline.
        anc = np.einsum("ni,nij->nj", bary_all, head_ref[skin_tris[rf_all]])
        p_x0 = 0.0 if parting == "part50" else (0.0165 if parting == "part60-left" else -0.0165)
        rng = np.random.default_rng(2026122908)
        y_cut = _straight_hairline_y(anc[:, 0], p_x0) + np.clip(rng.normal(0.0, 0.0005, len(anc)), -0.0009, 0.0009)
        keep = ~((anc[:, 2] > 0.050) & (anc[:, 1] < y_cut))
        rf_k = rf_all[keep]
        bary_k = bary_all[keep]
        pid_k = pid_all[keep]
        sid_k = sid_all[keep]
        anc_k = anc[keep]

        w = np.ones(len(rf_k), dtype=np.float64)
        # Lush temple & side coverage (compensates lower raw side density)
        w += 0.95 * _smoothstep(0.036, 0.068, np.abs(anc_k[:, 0])) * _smoothstep(-0.032, 0.028, anc_k[:, 2])
        # Dense silky root coverage directly along the diagonal parting line -> crisp pretty parting, zero dark trench!
        t_pz = _smoothstep(-0.010, 0.095, anc_k[:, 2])
        p_line_k = p_x0 * (0.22 + 0.78 * t_pz)
        w += 1.45 * np.exp(-(((anc_k[:, 0] - p_line_k) / 0.018) ** 2)) * _smoothstep(-0.012, 0.055, anc_k[:, 2]) * _smoothstep(0.345, 0.382, anc_k[:, 1])
        # Full upper-front parting coverage along the raised oval hairline
        w += 0.50 * _smoothstep(0.030, 0.088, anc_k[:, 2]) * _smoothstep(0.352, 0.395, anc_k[:, 1])
        p = w / w.sum()
        n_k = len(rf_k)
        if n_target <= n_k:
            idx = rng.choice(n_k, size=n_target, replace=False, p=p)
            return rf_k[idx], bary_k[idx], pid_k[idx], sid_k[idx]
        extra = n_target - n_k
        src = rng.choice(n_k, size=extra, replace=True, p=p)
        r1 = np.sqrt(rng.random(extra, dtype=np.float32))
        r2 = rng.random(extra, dtype=np.float32)
        bary_ex = np.stack([1.0 - r1, r1 * (1.0 - r2), r1 * r2], axis=1).astype(np.float32)
        return (
            np.concatenate([rf_k, rf_k[src]]),
            np.vstack([bary_k, bary_ex]),
            np.concatenate([pid_k, pid_k[src]]),
            np.concatenate([sid_k, sid_k[src]]),
        )

    n_base = len(rf_all)
    n_use = min(n_target, n_base)
    rf = rf_all[:n_use]
    bary = bary_all[:n_use]
    pid = pid_all[:n_use]
    sid = sid_all[:n_use]

    if n_target <= n_base:
        return rf, bary, pid, sid

    # Deterministic extra follicles jittered uniformly inside the same parent-balanced scalp triangles
    extra = n_target - n_base
    rng = np.random.default_rng(2026122902)
    src = np.arange(extra, dtype=np.int32) % n_base
    rf_ex = rf[src]
    pid_ex = pid[src]
    sid_ex = sid[src]
    r1 = np.sqrt(rng.random(extra, dtype=np.float32))
    r2 = rng.random(extra, dtype=np.float32)
    bary_ex = np.stack([1.0 - r1, r1 * (1.0 - r2), r1 * r2], axis=1).astype(np.float32)
    return (
        np.concatenate([rf, rf_ex]),
        np.vstack([bary, bary_ex]),
        np.concatenate([pid, pid_ex]),
        np.concatenate([sid, sid_ex]),
    )


def generate_hair_geometry(
    full_verts: np.ndarray,
    mode: str,
    *,
    style: str = "bob",
    parting: str = "part50",
    color: str = "brown",
    quality: str = "standard",
    strand_count: int | None = None,
) -> dict[str, object]:
    """Generate character-fitted Hair V10 world-space mesh and curves from native GNM vertices."""
    validate_options(style, parting, color, quality)
    require(mode in ("face", "body"), "Unsupported mode for Hair V10")

    default_counts = {"standard": 1024, "high": 4096, "ultra": 10240}
    n_target = int(strand_count) if strand_count is not None else default_counts[quality]

    head_ref, skin_tris, _, align_mask = _canonical_head_ref()
    tpl = scalp_template()

    if mode == "body":
        mapping = head_to_body()
        head_world = full_verts[mapping].astype(np.float64)
    else:
        require(len(full_verts) == len(head_ref), "GNM head vertex count mismatch")
        head_world = full_verts.astype(np.float64)

    rot, scale, mu_w, mu_c = _similarity_align(head_world[align_mask], head_ref[align_mask])

    def to_canon(p: np.ndarray) -> np.ndarray:
        return ((p.astype(np.float64) - mu_w) @ rot * scale + mu_c).astype(np.float32)

    def to_world_pts(p: np.ndarray) -> np.ndarray:
        return (((p.astype(np.float64) - mu_c) @ rot.T) / scale + mu_w).astype(np.float32)

    def to_world_nrm(n: np.ndarray) -> np.ndarray:
        return _norm(n.astype(np.float64) @ rot.T).astype(np.float32)

    head_canon = to_canon(head_world)
    head_nrm_c = _vertex_normals(head_canon, skin_tris)

    if mode == "body":
        with np.load(BODY, allow_pickle=False) as b_ref:
            b_tris = b_ref["triangles"].astype(np.int32)
            b_groups = dict(zip(b_ref["vertex_group_names"].tolist(), b_ref["vertex_groups"] > 0.5))
        b_skin = b_tris[b_groups["skin"][b_tris].all(1)]
        body_canon = to_canon(full_verts)
        body_nrm_c = _vertex_normals(body_canon, b_skin)

        tri_c = body_canon[b_skin].mean(axis=1)
        keep_t = (tri_c[:, 1] >= -0.18) & (np.abs(tri_c[:, 0]) <= 0.28)
        sub_t = b_skin[keep_t]
        u_v = np.unique(sub_t.ravel())
        tri_fn = _norm(np.cross(body_canon[sub_t[:, 1]] - body_canon[sub_t[:, 0]], body_canon[sub_t[:, 2]] - body_canon[sub_t[:, 0]])).astype(np.float32)
        surf_pts = np.vstack([body_canon[u_v], tri_c[keep_t]])
        surf_nrm = np.vstack([body_nrm_c[u_v], tri_fn])
        has_body = True
    else:
        tri_c = head_canon[skin_tris].mean(axis=1)
        u_v = np.unique(skin_tris.ravel())
        tri_fn = _norm(np.cross(head_canon[skin_tris[:, 1]] - head_canon[skin_tris[:, 0]], head_canon[skin_tris[:, 2]] - head_canon[skin_tris[:, 0]])).astype(np.float32)
        surf_pts = np.vstack([head_canon[u_v], tri_c])
        surf_nrm = np.vstack([head_nrm_c[u_v], tri_fn])
        has_body = False

    sdf = CharacterSDF(surf_pts, surf_nrm, has_body=has_body)
    rf, bary, pid, sid = _sample_follicles(tpl, n_target, head_ref=head_ref, skin_tris=skin_tris, style=style, parting=parting)

    tri_idx = skin_tris[rf]
    anchor = np.sum(head_canon[tri_idx] * bary[:, :, None], axis=1).astype(np.float32)
    normal = _norm(np.sum(head_nrm_c[tri_idx] * bary[:, :, None], axis=1)).astype(np.float32)

    curves_c, target_lens, macro_assign, part_x_arr = _solve_v10_curves(
        sdf, anchor, normal, pid, style=style, parting=parting, n_points=32,
    )
    pos_c, nrm_c, col, uv, tris = _build_hair_mesh_canonical(
        curves_c, macro_assign, sdf, head_canon, skin_tris, tpl["scalp_faces"].astype(np.int32),
        float(part_x_arr[0]), color, quality=quality, style=style,
    )

    pos_w = to_world_pts(pos_c)
    nrm_w = to_world_nrm(nrm_c)
    curves_w = to_world_pts(curves_c.reshape(-1, 3)).reshape(curves_c.shape)
    require(np.isfinite(pos_w).all() and np.isfinite(nrm_w).all() and np.isfinite(col).all(), "Non-finite Hair V10 mesh")

    return dict(
        xyz=pos_w.astype("<f4"),
        normal=nrm_w.astype("<f4"),
        color=col.astype("<f4"),
        uv=uv.astype("<f4"),
        tri=tris.astype("<u4"),
        curves=curves_w.astype("<f4"),
        pid=pid,
        sid=sid,
        target_lengths=target_lens.astype("<f4"),
        style=style,
        parting=parting,
        color_name=color,
        quality=quality,
        strand_count=len(rf),
    )


def _hair_material(doc: dict, *, quality: str = "standard") -> int:
    mats = doc.setdefault("materials", [])
    mats.append({
        "name": f"TENSORA_Hair_V10_{quality}",
        "doubleSided": True,
        "pbrMetallicRoughness": {
            "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
            "metallicFactor": 0.0,
            "roughnessFactor": 0.52,
        },
    })
    return len(mats) - 1


def write_standalone_glb(path: Path, hair: dict[str, object]) -> None:
    """Write standalone TENSORA_Hair_V10 GLB 2.0 (single embedded BIN chunk)."""
    xyz = np.ascontiguousarray(hair["xyz"], dtype="<f4")
    nrm = np.ascontiguousarray(hair["normal"], dtype="<f4")
    col = np.ascontiguousarray(hair["color"], dtype="<f4")
    uv = np.ascontiguousarray(hair["uv"], dtype="<f4")
    tri = np.ascontiguousarray(hair["tri"].ravel(), dtype="<u4")

    data = bytearray()
    doc = {
        "asset": {"version": "2.0", "generator": "TENSORA Hair V10"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "TENSORA_Hair_V10", "mesh": 0}],
        "materials": [],
        "meshes": [],
        "buffers": [{"byteLength": 0}],
        "bufferViews": [],
        "accessors": [],
    }

    def add_attr(arr, kind, comp, target=34962, bounds=False):
        data.extend(bytes(-len(data) % 4))
        doc["bufferViews"].append(dict(buffer=0, byteOffset=len(data), byteLength=arr.nbytes, **({"target": target} if target else {})))
        data.extend(arr.tobytes())
        desc = dict(bufferView=len(doc["bufferViews"]) - 1, componentType=comp, count=len(arr), type=kind)
        if bounds:
            desc["min"] = arr.min(0).tolist()
            desc["max"] = arr.max(0).tolist()
        doc["accessors"].append(desc)
        return len(doc["accessors"]) - 1

    p_i = add_attr(xyz, "VEC3", 5126, 34962, bounds=True)
    n_i = add_attr(nrm, "VEC3", 5126, 34962)
    c_i = add_attr(col, "VEC3", 5126, 34962)
    u_i = add_attr(uv, "VEC2", 5126, 34962)
    i_i = add_attr(tri, "SCALAR", 5125, 34963)

    mat_idx = _hair_material(doc, quality=str(hair.get("quality", "standard")))

    doc["meshes"].append({
        "name": "TENSORA_Hair_V10",
        "primitives": [{
            "attributes": {"POSITION": p_i, "NORMAL": n_i, "COLOR_0": c_i, "TEXCOORD_0": u_i},
            "indices": i_i,
            "material": mat_idx,
            "mode": 4,
        }],
    })
    data.extend(bytes(-len(data) % 4))
    doc["buffers"][0]["byteLength"] = len(data)
    head = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode("utf-8")
    head += b" " * (-len(head) % 4)
    with path.open("xb") as f:
        f.write(struct.pack("<4sIII4s", b"glTF", 2, len(head) + 28 + len(data), len(head), b"JSON"))
        f.write(head)
        f.write(struct.pack("<I4s", len(data), b"BIN\0"))
        f.write(data)


def append_to_pack(pack: Pack, hair: dict[str, object]) -> int:
    """Append TENSORA_Hair_V10 primitive cleanly to an existing Studio GLB Pack."""
    xyz = np.ascontiguousarray(hair["xyz"], dtype="<f4")
    nrm = np.ascontiguousarray(hair["normal"], dtype="<f4")
    col = np.ascontiguousarray(hair["color"], dtype="<f4")
    uv = np.ascontiguousarray(hair["uv"], dtype="<f4")
    tri = np.ascontiguousarray(hair["tri"].ravel(), dtype="<u4")

    pos_key = pack.attr(xyz, "VEC3")
    pack.doc["accessors"][pos_key].update(min=xyz.min(0).tolist(), max=xyz.max(0).tolist())
    nrm_key = pack.attr(nrm, "VEC3")
    col_key = pack.attr(col, "VEC3")
    uv_key = pack.attr(uv, "VEC2")
    idx_key = pack.attr(tri, "SCALAR", 5125, vertex=False)
    mat_idx = _hair_material(pack.doc, quality=str(hair.get("quality", "standard")))
    pack.doc["meshes"][0]["primitives"].append({
        "attributes": {
            "POSITION": pos_key,
            "NORMAL": nrm_key,
            "COLOR_0": col_key,
            "TEXCOORD_0": uv_key,
        },
        "indices": idx_key,
        "material": mat_idx,
        "mode": 4,
    })
    return pos_key


def _append_obj(base_obj: Path, out_obj: Path, hair: dict[str, object]) -> tuple[int, int]:
    """Copy existing OBJ and append the Hair V10 group with valid 1-based vertex/normal indices."""
    v_count = 0
    vn_count = 0
    f_count = 0
    lines_out = []
    with base_obj.open("r", encoding="utf-8-sig") as src:
        for line in src:
            lines_out.append(line)
            words = line.split("#", 1)[0].split()
            if not words:
                continue
            tag = words[0]
            if tag == "v":
                v_count += 1
            elif tag == "vn":
                vn_count += 1
            elif tag == "f":
                f_count += 1
    xyz = np.asarray(hair["xyz"], dtype=np.float64)
    nrm = np.asarray(hair["normal"], dtype=np.float64)
    tri = np.asarray(hair["tri"], dtype=np.int64)
    v_off = v_count + 1
    vn_off = vn_count + 1
    with out_obj.open("xb") as dst:
        raw_base = "".join(lines_out)
        if raw_base and not raw_base.endswith("\n"):
            raw_base += "\n"
        dst.write(raw_base.encode("ascii"))
        dst.write(b"g TENSORA_Hair_V10\n")
        np.savetxt(dst, xyz, fmt="v %.6f %.6f %.6f")
        np.savetxt(dst, nrm, fmt="vn %.6f %.6f %.6f")
        f_cols = np.column_stack([
            tri[:, 0] + v_off, tri[:, 0] + vn_off,
            tri[:, 1] + v_off, tri[:, 1] + vn_off,
            tri[:, 2] + v_off, tri[:, 2] + vn_off,
        ])
        np.savetxt(dst, f_cols, fmt="f %d//%d %d//%d %d//%d")
    return v_count + len(xyz), f_count + len(tri)


def write_hair_surfaces(folder: Path, record: dict) -> None:
    """Build hair-v10.glb, hair-v10-curves.npz, hair-model.glb, and hair-model.obj."""
    if not enabled(record):
        return
    cfg = record["hairV10"]
    style, parting, color, quality = validate_options(
        cfg.get("style", "bob"),
        cfg.get("parting", "part50"),
        cfg.get("color", "brown"),
        cfg.get("quality", "standard"),
    )
    mode = record["mode"]
    native_src = folder / "model.glb"
    with np.load(BODY if mode == "body" else HEAD, allow_pickle=False) as ref:
        groups = dict(zip(ref["vertex_group_names"].tolist(), ref["vertex_groups"] > 0.5))
        full, _ = correspondence(Pack(native_src), mode, ref, groups)

    hair = generate_hair_geometry(full, mode, style=style, parting=parting, color=color, quality=quality)

    # 1. Save standalone Hair V10 curves NPZ (Blender Curves / archival format)
    np.savez_compressed(
        folder / "hair-v10-curves.npz",
        curves=hair["curves"],
        parent_ids=hair["pid"],
        section_ids=hair["sid"],
        parent_names=PARENTS,
        section_names=NAMES,
        parent_of=PARENT_OF,
        target_lengths_m=hair["target_lengths"],
        style=style,
        parting=parting,
        color=color,
        quality=quality,
    )

    # 2. Save standalone Hair V10 GLB
    write_standalone_glb(folder / "hair-v10.glb", hair)

    # 3. Compose display GLB & OBJ on top of detail-model (if forefoot active) or native model
    base_glb = folder / "detail-model.glb" if record.get("surfaceStats") else folder / "model.glb"
    base_obj = folder / "detail-model.obj" if record.get("surfaceStats") else folder / "model.obj"
    pack = Pack(base_glb)
    pos_key = append_to_pack(pack, hair)
    pack.save(folder / "hair-model.glb")
    total_v, total_t = _append_obj(base_obj, folder / "hair-model.obj", hair)

    record["hairV10Stats"] = dict(
        vertices=int(total_v),
        triangles=int(total_t),
        hairVertices=int(len(hair["xyz"])),
        hairTriangles=int(len(hair["tri"])),
        strandCount=int(hair["strand_count"]),
        positionKey=int(pos_key),
        style=style,
        parting=parting,
        color=color,
        quality=quality,
    )
