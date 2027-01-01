"""Track A-3. A pose-space surface corrective on the unchanged GNM v4 topology.

Offsets are in the neutral torso axes (metres), independent of the bind weights.
The fitter samples the same four motions at both influence budgets. No solver or
mesh-neighbour operations run at playback time. This is a visual skin corrective,
not a model of tissue stress or a change in scapular joint positions.
"""

from __future__ import annotations
import hashlib
from .contracts import AxillaSurface
from .kinematics import axilla_gains

import numpy as np
from scipy import sparse
from scipy.optimize import minimize
from dataclasses import replace
from .kinematics import lbs_deform, resolve_local_rotations
from .pose_library import build_scapulohumeral_overhead_pose
from .anatomical_corrective import evaluate_corrective_transforms


def _ramp(u):
    t = np.clip(u, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _norm(u):
    return np.linalg.norm(u, axis=-1)


def _surfaces(v, b, ru):
    for angle in (180, 168):
        for plane in ("abduction", "flexion"):
            po = build_scapulohumeral_overhead_pose(angle, plane=plane, rig=b)
            r, t = evaluate_corrective_transforms(po, ru, auto_clavicle=False)
            world = resolve_local_rotations(b, r, local_translations_m=t)[0]
            for k in (8, 4):
                yield lbs_deform(v, b, world, max_influences=k)


def _solve(g, v, b, surfs, *, out=5.3):
    """Fit offsets in height-normalized millimetres, regularized on mesh edges."""
    drop, pull, stiff, cost, cap, iterations, bend = (
        18.0,
        0.009,
        0.6,
        28.0,
        2.01,
        95,
        7.0,
    )
    idx = b.name_to_index()
    j = b.joint_positions
    skin = g.vg_mask("skin_exterior")
    s = np.ptp(v[skin, 1]) / 1.708

    q = surfs[0]
    s2 = j[idx["spine_2"], 1]
    nk = j[idx["neck"], 1]
    z3 = j[idx["spine_3"], 2]
    ax = abs(j[[idx["left_arm"], idx["right_arm"]], 0]).mean()
    x, y, z = v.T
    x = abs(x)
    core = (
        skin
        & (y >= s2 - 0.02 * s)
        & (y <= nk - 0.046 * s)
        & (z >= z3 + 0.056 * s)
        & (x <= ax - 0.020 * s)
    )
    bust = (
        skin
        & (y >= s2 + 0.01)
        & (y <= nk - 0.050)
        & (z >= z3 + 0.062)
        & (x <= ax - 0.024)
    )
    tx, ty, tz = g.template_vertices.T
    tx = abs(tx)
    # Anchor the fold on the same registered upper-arm strip for every body.
    origin = (
        (tx > 0.189)
        & (tx < 0.249)
        & (ty > 1.247)
        & (ty < 1.34)
        & (abs(tz) < 0.05)
        & skin
    )
    scale = 0.001 * s
    if not origin.any():
        raise ValueError("Missing GNM upper-arm landmarks")
    height = np.median(q[origin, 1])
    Y = (q[:, 1] - height) / scale
    X = (abs(q[:, 0]) - ax) / scale
    Z = (q[:, 2] - z3) / scale
    side = np.sign(v[:, 0])
    # Preserve the low-motion chest, face and neck. The release blends farther
    # up the proximal arm than A-2, ending on the existing shoulder/arm surface.
    band = (
        (tx > 0.091) & (tx < 0.399) & (ty > 1.115) & (ty < 1.485) & (x > 0.083) & skin
    )
    band &= ~(g.vg_mask("hockey_mask") | g.vg_mask("chin_region") | g.vg_mask("ears"))
    band &= (Y > -355) & (Y < 197)
    drift = _norm(q - v) / scale
    band &= ~(bust | (core & (drift < 2.4)))
    band &= X > -110
    outer = _ramp((X + 84) / 87)
    field = (
        _ramp((X + 84) / 77) * _ramp((Y + 303) / 185) * (1.0 - _ramp((Y + 86) / 207))
    )
    lat = (
        outer
        * _ramp((Y + 240) / 185)
        * (1.0 - _ramp((Y + 12) / 151))
        * (1.0 - 0.18 * _ramp((Z - 7) / 55))
    )
    # A downward shift greatest at the fold increases the length available
    # higher up, while a broad lateral lobe rounds the silhouette.
    target = np.stack(
        (
            side * lat * out,
            -drop * field,
            -0.21 * out * lat * (1 - _ramp((Z + 26) / 65)),
        ),
        axis=1,
    )
    # Give the lateral fold a gently rounded edge near its narrowest point.
    target[:, 0] += (
        side
        * outer
        * out
        * (
            0.43 * np.exp(-(((Y + 37) / 25) ** 2))
            - 0.29 * np.exp(-(((Y - 7) / 25) ** 2))
        )
    )
    target[~band] = 0
    tri = g.triangles
    tri = tri[band[tri].any(1)]
    pts, tri = np.unique(tri, return_inverse=True)
    tri = tri.reshape(-1, 3)
    free = band[pts]
    n = len(pts)
    a, c = np.unique(np.sort(tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)), axis=0).T
    l0 = _norm(v[pts[a]] - v[pts[c]]) / scale
    P = surfs[:, pts].transpose(1, 0, 2) / scale
    edges = P[a] - P[c]
    baseline = _norm(edges) / l0[:, None]
    # Change of relative edge lengths is penalized when they exceed the envelope.
    cap = np.clip(0.93 * baseline[:, 0].max(), 1.74, cap)
    hinge = np.maximum(cap, baseline - 0.28)
    hinge[:, 1::2] = np.maximum(cap + 0.055, baseline[:, 1::2] - 0.09)
    focus = (baseline > cap - 0.52).any(1)
    penalty = np.array([1.0, 0.22, 0.92, 0.22, 0.35, 0.12, 0.35, 0.12])

    def diff(a, c, k):
        return sparse.csr_matrix(
            (
                np.stack([k, -k], axis=1).ravel(),
                np.stack([a, c], axis=1).ravel(),
                np.arange(0, len(a) * 2 + 1, 2),
            ),
            shape=(len(a), n),
        )[:, free]

    D = diff(a, c, 1 / np.minimum(l0, np.maximum(_norm(edges).min(1), 1)))
    L = (D.T @ D).tocsr()
    # Normalized field Laplacian for smooth blending near smaller faces.
    R = diff(a[focus], c[focus], 1 / l0[focus])
    ref = edges[focus] / l0[focus, None, None]
    hinge = hinge[focus]
    t = target[pts[free]]
    reg = stiff * (L + 2 * (L @ sparse.diags(1 / np.maximum(L.diagonal(), 0.01)) @ L))
    factor = (
        reg.diagonal() + pull + cost * 0.2 * np.asarray(R.power(2).sum(0)).ravel()
    )[:, None] ** (-0.5)
    from .metrics import _build_unique_edges_and_dihedrals

    _, i0, i1 = _build_unique_edges_and_dihedrals(tri)
    face_edge_a = tri[:, 1]
    face_edge_b = tri[:, 2]
    face_edge_c = tri[:, 0]

    def dot(x, y):
        return np.einsum("...i,...i->...", x, y)

    def angles(n):
        return np.arccos(np.clip(dot(n[i0], n[i1]), -1 + 1e-10, 1 - 1e-10))

    a0, b0, c0 = v[pts][tri].transpose(1, 0, 2)
    normals = np.cross(b0 - a0, c0 - a0)
    restang = angles(normals / np.maximum(_norm(normals), 1e-14)[:, None])[:, None]
    ref_poses = P[:, [0, 2], :]
    U = ref_poses[face_edge_a] - ref_poses[face_edge_c]
    V = ref_poses[face_edge_b] - ref_poses[face_edge_c]
    low = restang - np.radians(11.0)
    high = restang + np.radians(11.0)
    # Keep narrow shoulder folds open in all 8 calibration configurations.
    U0 = P[face_edge_a] - P[face_edge_c]
    V0 = P[face_edge_b] - P[face_edge_c]
    refN = np.cross(U0, V0)
    refA = _norm(refN)
    restA = _norm(normals)[:, None] / scale**2
    rel = refA / np.maximum(restA, 1e-9)
    # The dihedral loss should not try to flatten the inner deltoid crease.
    stable = (rel.min(1) > 0.36) & (tx[pts[tri]].mean(1) > 0.110)
    mask = stable[i0] & stable[i1]
    i0, i1, low, high = i0[mask], i1[mask], low[mask], high[mask]
    thin, k0 = np.where((rel < 0.49) & (restA > 1e-9))
    refNorm = (
        refN[thin, k0] / np.maximum(refA[thin, k0] * restA[thin, 0], 1.0e-12)[:, None]
    )
    minArea = np.minimum(0.235, 0.94 * rel[thin, k0])

    def loss(u):
        w = u.reshape(-1, 3) * factor
        diff = w - t
        ga = reg @ w
        val = (w * ga).sum() + pull * (diff**2).sum()
        grad = ga + pull * diff
        G = ref + (R @ w)[:, None, :]
        length = np.sqrt(np.einsum("ijk,ijk->ij", G, G) + 1e-16)
        excess = np.maximum(length - hinge, 0.0)
        val += cost * ((excess**2) * penalty).sum()
        grad += cost * (R.T @ np.einsum("ijk,ij->ik", G, excess * penalty / length))
        if bend:
            pts = np.zeros((n, 3))
            pts[free] = w
            U1 = U + (pts[face_edge_a] - pts[face_edge_c])[:, None, :]
            V1 = V + (pts[face_edge_b] - pts[face_edge_c])[:, None, :]
            N1 = np.cross(U1, V1)
            length = np.sqrt(dot(N1, N1) + 1e-20)
            N1 /= length[:, :, None]
            theta = angles(N1)
            gap = theta - np.clip(theta, low, high)
            val += bend * (gap**2).sum()
            fid, k = np.where(gap != 0)
            p0, p1 = i0[fid], i1[fid]
            ij = np.r_[p0, p1]
            ji = np.r_[p1, p0]
            kk = np.r_[k, k]
            th = theta[fid, k]
            weight = -bend * gap[fid, k] / np.maximum(np.sin(th), 1e-8)
            dn = (N1[ji, kk] - N1[ij, kk] * np.tile(np.cos(th), 2)[:, None]) * (
                np.tile(weight, 2) / length[ij, kk]
            )[:, None]
            gu = np.cross(V1[ij, kk], dn)
            gv = np.cross(dn, U1[ij, kk])
            pts.fill(0)
            for l, ga in enumerate((-gu - gv, gu, gv)):
                np.add.at(pts, tri[ij, l], ga)
            grad += pts[free]
        local = np.zeros((n, 3))
        local[free] = w
        ia, ib, ic = tri[thin].T
        u2 = U0[thin, k0] + local[ib] - local[ia]
        v2 = V0[thin, k0] + local[ic] - local[ia]
        gu = np.cross(v2, refNorm)
        gv = np.cross(refNorm, u2)
        gap = np.minimum(0.0, dot(u2, gu) - minArea)
        val += 60 * (gap**2).sum()
        local.fill(0)
        for ii, ga in ((ia, -gu - gv), (ib, gu), (ic, gv)):
            np.add.at(local, ii, ga * (60 * gap[:, None]))
        grad += local[free]
        return 0.5 * val, (grad * factor).ravel()

    res = minimize(
        loss,
        (t / factor).ravel(),
        method="L-BFGS-B",
        jac=True,
        options={"maxiter": iterations, "ftol": 1e-10, "maxls": 50},
    )
    if (
        not np.isfinite(res.fun)
        or not np.isfinite(res.x).all()
        or (not res.success and res.status != 1)
    ):
        raise RuntimeError("A-3 solver failed: " + str(res.message))
    delta = np.zeros_like(v)
    delta[pts[free]] = res.x.reshape(-1, 3) * factor * scale
    return delta


def extend_axilla(g, vertices, a2, rules, *, strength=1.0, outward=1.0):
    """Build A-3 once from an A-2 rig. A-2, rest positions and rules remain intact."""
    if a2.axilla_a2 is None or a2.axilla_a2_four is None or a2.axilla_a3 is not None:
        raise ValueError(
            "A clean A-2 rig with both 4- and 8-bone endpoints is required"
        )
    if (
        vertices.shape != (37105, 3)
        or g.triangles.shape != (74000, 3)
        or not np.isfinite(vertices).all()
        or hashlib.sha256(np.asarray(g.triangles, dtype="<i4").tobytes()).hexdigest()
        != "c858a19e18ab59247776a77d04437666640def8471dd0b4388d9349c796b9aad"
    ):
        raise ValueError(
            "Expected registered GNM v4.0 rest coordinates and native faces"
        )
    samples = np.stack(list(_surfaces(vertices, a2, rules)))
    quiet = _solve(g, vertices, a2, samples, out=0.0)
    full = _solve(g, vertices, a2, samples)
    ids = np.flatnonzero(np.any((quiet != 0.0) | (full != 0.0), axis=1))
    if not len(ids):
        raise ValueError("Unregistered body or empty axillary band")
    layers = AxillaSurface(
        vertices=ids, right=vertices[ids, 0] < 0.0, share=quiet[ids], rounded=full[ids]
    )
    rig = replace(
        a2,
        axilla_a3=layers,
        metadata={
            **a2.metadata,
            "axilla_a3_runtime": True,
            "axilla_a3_vertices": len(ids),
        },
    )
    return tune_axilla_a3(rig, strength=strength, outward=outward)


def tune_axilla_a3(rig, *, strength=None, outward=None):
    """Return a shallow copy with new 0..1 controls. No refitting is needed.

    strength=0 reproduces A-2. outward=0 keeps the additional strain sharing
    but removes the outward styling target. Both default to 1 when built.
    """
    profile = rig.axilla_a3
    if profile is None:
        raise ValueError("Build an A-3 rig first")
    s = profile.strength if strength is None else float(strength)
    o = profile.outward if outward is None else float(outward)
    if not (0.0 <= s <= 1.0 and 0.0 <= o <= 1.0):
        raise ValueError("A-3 strength and outward must be finite values in [0, 1]")
    return replace(rig, axilla_a3=replace(profile, strength=s, outward=o))


def apply_axilla_a3(posed, rig, skin_mats):
    """Add the torso-space surface layer exactly once to freshly skinned positions.

    Called by lbs_deform. Use on fresh positions if implementing LBS elsewhere.
    skin_mats = M_world_deform @ IBM. Never add offsets to last frame's result.
    """
    layer = rig.axilla_a3
    if layer is None or layer.strength == 0.0:
        return posed
    # Gate inside A-2's smooth, root-invariant arm elevation curve.
    mix = _ramp((axilla_gains(rig, skin_mats) - 0.15) / 0.85)
    if not np.any(mix):
        return posed
    alpha = layer.strength * mix[layer.right.astype(np.intp)]
    local = (1.0 - layer.outward) * layer.share + layer.outward * layer.rounded
    frame = skin_mats[rig.name_to_index()["spine_3"], :3, :3]
    result = posed.copy()
    result[layer.vertices] += (local * alpha[:, None]) @ frame.T
    return result
