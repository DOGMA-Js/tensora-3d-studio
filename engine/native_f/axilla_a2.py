"""Build-time calibration for native GNM Body v4.0, Track A-2."""

import hashlib
import numpy as np
from scipy import sparse
from scipy.optimize import minimize
from dataclasses import replace
from .kinematics import (
    build_bind_matrices,
    resolve_local_rotations,
    truncate_weights_topk,
)
from .pose_library import build_scapulohumeral_overhead_pose


def calibrate_axilla(g, v, a, ru):
    """Fit independent high-elevation endpoints for native and four-bone LBS.

    The second fit starts with exactly the four-bone Track A rest weights.
    The first fit supplies a position and normal reference to keep fine edges
    smooth after reduction. No calibration is performed during playback.
    """
    eight = _fit_profile(g, v, a, ru)
    reference = a.weights.copy()
    reference[:, eight.vertices] = eight.target
    four_rest = replace(a, weights=truncate_weights_topk(a.weights, 4))
    four = _fit_profile(g, v, four_rest, ru, reference)
    return replace(
        a,
        axilla_a2=eight,
        axilla_a2_four=four,
        metadata={
            **a.metadata,
            "axilla_a2_vertices": len(eight.vertices),
            "axilla_a2_vertices_four": len(four.vertices),
            "axilla_a2_runtime": True,
        },
    )


def _fit_profile(g, v, a, ru, reference8=None):
    """Calibrate a second LBS endpoint once at build time, never per frame.

    g is GNMData, v is the native rest surface (m), a and ru are the completed
    Track A rig and its corrective rules. The four training poses use the same
    scapulohumeral driver and the S2/S4 transforms used in playback.
    """
    cut, lam, rad, its, pen, bend, area, tip = (
        1.73,
        0.023,
        0.12,
        170,
        0.03,
        0.82,
        4.0,
        0.26,
    )
    from .weight_generator import axilla_calibration_domain
    from .contracts import AxillaProfile

    topology = hashlib.sha256(
        np.asarray(g.triangles, dtype="<i4").tobytes()
    ).hexdigest()
    if (
        v.shape != (37105, 3)
        or g.triangles.shape != (74000, 3)
        or topology
        != "c858a19e18ab59247776a77d04437666640def8471dd0b4388d9349c796b9aad"
    ):
        raise ValueError(
            "Track A-2 requires native GNM Body v4.0 vertex and triangle order"
        )
    if a.axilla_a2 is not None:
        raise ValueError("Expected a clean Track A rig")
    f = g.triangles
    if not np.isfinite(v).all():
        raise ValueError("Invalid rest coordinates")
    w, site = axilla_calibration_domain(g, v, a)
    skin = g.vg_mask("skin_exterior")
    idx = a.name_to_index()
    tx, ty, tz = g.template_vertices.T
    if not np.any(site):
        raise ValueError("Unable to locate the axillary band")
    # Leave existing weights and support unchanged except for local adjustments.
    f = f[site[f].any(1) & skin[f].all(1)]
    points, tri = np.unique(f, return_inverse=True)
    tri = tri.reshape(-1, 3)
    E = np.unique(np.sort(tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)), axis=0)
    ii = np.flatnonzero(site[points])
    N = len(points)
    p = points[ii]
    vert = v[points]
    l = np.linalg.norm(vert[E[:, 0]] - vert[E[:, 1]], axis=1)
    if np.any(l < 1.0e-10):
        raise ValueError("Zero length edge in calibration band")
    D = sparse.csr_matrix(
        (
            np.column_stack([1 / l, -1 / l]).ravel(),
            E.ravel(),
            np.arange(0, len(E) * 2 + 1, 2),
        ),
        shape=(len(E), N),
    )
    DT = D.T.tocsr()
    # Precompute bone samples for a batch of calibration poses.
    from .anatomical_corrective import evaluate_corrective_transforms

    _, inv, _ = build_bind_matrices(a)

    def pose(pd):
        r, t = evaluate_corrective_transforms(pd, ru, auto_clavicle=False)
        return (resolve_local_rotations(a, r, local_translations_m=t)[0] @ inv)[
            :, :3, :
        ]

    motions = [
        (180, "abduction"),
        (180, "flexion"),
        (168, "flexion"),
        (168, "abduction"),
    ]
    mats = np.array(
        [
            pose(build_scapulohumeral_overhead_pose(deg, plane=pl, rig=a))
            for deg, pl in motions
        ]
    )
    K = len(mats)
    H = np.column_stack((vert, np.ones(N)))
    base = np.einsum("ij,kjbd,id->ikb", w[:, points].T, mats, H, optimize=True).reshape(
        N, K * 3
    )
    if reference8 is not None:
        area, pen, bend = 32.0, 0.45, 0.10
        ideal = np.einsum(
            "ij,kjbd,id->ikb", reference8[:, points].T, mats, H, optimize=True
        ).reshape(N, K * 3)
        gap0 = base[ii] - ideal[ii]
    else:
        gap0 = 0.0
    # Variables in largest four slots. Retain tail at original values.
    L = 4
    order = np.argsort(-w[:, p].T, axis=1, kind="stable")
    J = order[:, :L].copy()
    for n in range(1, L):
        for target in [
            idx["spine_3"],
            np.where(v[p, 0] > 0, idx["left_shoulder"], idx["right_shoulder"]),
        ]:
            target = np.broadcast_to(target, len(p))
            add = (w[J[:, n], p] < 1.0e-9) & ~(J == target[:, None]).any(1)
            J[add, n] = target[add]
    W = w[J, p[:, None]]
    # Do not add an absent arbitrary joint.
    valid = (
        (W > 0)
        | (J == idx["spine_3"])
        | (
            J
            == np.where(v[p, 0] > 0, idx["left_shoulder"], idx["right_shoulder"])[
                :, None
            ]
        )
    )
    floor = w[order[:, L], p, None]
    rem = (W - floor).sum(1, keepdims=True)
    A = (
        np.einsum("knibd,nd->nibk", mats[:, J], H[ii])
        .transpose(0, 1, 3, 2)
        .reshape(len(p), L, K * 3)
    )
    A -= A[:, :1].copy()
    # Target a mild transfer from the arm to the shoulder and trunk.
    Q = J == np.where(v[p, 0] > 0, idx["left_arm"], idx["right_arm"])[:, None]
    S = (J == idx["spine_3"]) * 0.4 + (
        J == np.where(v[p, 0] > 0, idx["left_shoulder"], idx["right_shoulder"])[:, None]
    ) * 0.6
    gate = np.exp(
        -(((abs(tx[p]) - 0.208) / 0.052) ** 2)
        - ((ty[p] - 1.292) / 0.065) ** 2
        - ((tz[p] - 0.00) / 0.077) ** 2
    )
    transfer = gate[:, None] * tip * Q * (W - floor)
    target = (
        transfer.sum(1, keepdims=True) * S / np.maximum(S.sum(1, keepdims=True), 0.1)
        - transfer
    )
    target[S.sum(1) == 0] = 0
    scale = (
        np.clip(
            1 / np.sqrt(np.asarray(D.power(2).sum(axis=0)).ravel()[ii]), 0.0006, 0.008
        )[:, None]
        * 12
    )
    x0 = (W - floor) / scale
    alphas = np.array([1.0, 0.80, 0.40, 0.35])
    # Track signed projected areas for triangles near the collapse threshold.
    r1, r2, r3 = vert[tri].transpose(1, 0, 2)
    a0 = np.linalg.norm(np.cross(r2 - r1, r3 - r1), axis=1)
    base4 = np.einsum(
        "ij,kjbd,id->ikb",
        truncate_weights_topk(w[:, points], 4).T,
        mats,
        H,
        optimize=True,
    ).reshape(N, K * 3)
    areas = []
    for reference, ratio in [
        (base, np.ones((len(p), 1))),
        (base4, 1.0 / W.sum(axis=1, keepdims=True)),
    ]:
        r1, r2, r3 = reference.reshape(N, K, 3)[tri].transpose(1, 0, 2, 3)
        normal = np.cross(r2 - r1, r3 - r1)
        size = np.linalg.norm(normal, axis=-1)
        if reference8 is not None:
            u1, u2, u3 = ideal.reshape(N, K, 3)[tri].transpose(1, 0, 2, 3)
            normal = np.cross(u2 - u1, u3 - u1)
            mag = np.linalg.norm(normal, axis=-1)
            use = np.minimum(
                np.einsum("ijk,ijk->ij", np.cross(r2 - r1, r3 - r1), normal)
                / np.maximum(mag, 1.0e-15),
                mag,
            )
            size = mag
        else:
            use = size
        select, cols = np.where(
            (
                use < 5 * a0[:, None]
                if reference8 is not None
                else use < 0.48 * a0[:, None]
            )
            & (a0[:, None] > 1e-10)
        )
        abc = tri[select] * K + cols[:, None]
        ref = (
            normal[select, cols]
            / (np.maximum(size[select, cols], 1e-15) * a0[select])[:, None]
        )
        areas.append((reference, ratio, abc, ref))
        if reference8 is not None:
            break
    from .metrics import _build_unique_edges_and_dihedrals

    _, ad0, ad1 = _build_unique_edges_and_dihedrals(tri)
    t1, t2, t3 = vert[tri].transpose(1, 0, 2)
    n0 = np.cross(t2 - t1, t3 - t1) / np.maximum(a0[:, None], 1.0e-14)

    def dot(a, b):
        return np.einsum("...i,...i->...", a, b)

    refang = np.arccos(np.clip(dot(n0[ad0], n0[ad1]), -1, 1))
    # Preserve the smoothness of the fold. Penalize deviations beyond 12 degrees.
    tol = np.deg2rad(12.0)
    hiang = np.minimum(np.pi, refang + tol)
    loang = np.maximum(0, refang - tol)
    subset = (ty[points[tri[ad0, 0]]] < 1.39) & (ty[points[tri[ad0, 0]]] > 1.173)
    ee0, ee1 = ad0[subset], ad1[subset]
    hiang = hiang[subset, None]
    loang = loang[subset, None]

    # Normalized free mass keeps each vertex in the simplex. Keep the fifth
    # coefficient as the lower bound to avoid replacing the four dominant bones.
    # Minimize edge overstretch, thin-triangle area loss, dihedral change and
    # deviation from a soft arm-to-thorax transfer. All spatial derivatives
    # are evaluated on the original triangle adjacency.
    def loss(X):
        P = X.reshape(-1, L) * scale
        sums = np.maximum(P.sum(1, keepdims=True), 1.0e-8)
        U = P / sums
        dW = U * rem + floor - W
        Y = np.einsum("ij,ijk->ik", dW, A)
        B = base.copy()
        B[ii] += Y
        G = (D @ B).reshape(-1, K, 3)
        length = np.sqrt(np.einsum("ijk,ijk->ij", G, G) + 1.0e-14)
        err = np.maximum(length - cut, 0.0)
        val = np.sum((err**2 + err**4 * 3) * alphas)
        grad = DT @ (
            G * ((alphas * err * (1 + 6 * err**2) / length)[:, :, None])
        ).reshape(-1, 3 * K)
        for reference, ratio, abc, ref in areas:
            if not len(abc):
                continue
            ia, ib, ic = abc.T
            tmp = reference.copy()
            tmp[ii] += Y * ratio
            pts = tmp.reshape(-1, 3)
            gg0 = np.zeros_like(pts)
            ab = pts[ib] - pts[ia]
            ac = pts[ic] - pts[ia]
            gb = np.cross(ac, ref)
            gc = np.cross(ref, ab)
            gap = np.minimum(
                0.0,
                np.einsum("ij,ij->i", ab, gb)
                - (0.235 if reference8 is not None else 0.19),
            )
            val += area * np.sum(gap**2)
            for nn, gg in ((ia, -gb - gc), (ib, gb), (ic, gc)):
                np.add.at(gg0, nn, area * gap[:, None] * gg)
            grad[ii] += gg0.reshape(N, -1)[ii] * ratio
        if bend:
            pts = B.reshape(N, K, 3)
            u = pts[tri[:, 1]] - pts[tri[:, 0]]
            v = pts[tri[:, 2]] - pts[tri[:, 0]]
            norm = np.cross(u, v)
            sz = np.sqrt(dot(norm, norm) + 1.0e-25)
            un = norm / sz[:, :, None]
            co = np.clip(dot(un[ee0], un[ee1]), -1 + 1e-10, 1 - 1e-10)
            angle = np.arccos(co)
            gap = angle - np.clip(angle, loang, hiang)
            val += bend * np.sum(gap**2)
            e0, kl = np.where(gap != 0)
            i = ee0[e0]
            j = ee1[e0]
            df = -bend * gap[e0, kl] / np.sqrt(1 - co[e0, kl] ** 2)
            ids = np.r_[i, j]
            zid = np.r_[kl, kl]
            dc = (
                un[np.r_[j, i], zid] - un[ids, zid] * np.tile(co[e0, kl], 2)[:, None]
            ) * (np.tile(df, 2) / sz[ids, zid])[:, None]
            du = np.cross(v[ids, zid], dc)
            dv = np.cross(dc, u[ids, zid])
            for ll, dv0 in enumerate((-du - dv, du, dv)):
                np.add.at(grad.reshape(N, K, 3), (tri[ids, ll], zid), dv0)
        grad = grad[ii]
        val += pen * np.sum(((Y + gap0) / 0.01) ** 2) + lam * np.sum(
            ((dW - target) / 0.08) ** 2
        )
        grad += pen * (Y + gap0) / 0.01**2
        dw = np.einsum("ik,ijk->ij", grad, A) + lam * (dW - target) / 0.08**2
        return 0.5 * val, (
            (dw - (dw * U).sum(1, keepdims=True)) * scale * rem / sums
        ).ravel()

    lim = rad / scale
    hi = np.where(valid, x0 + lim, x0)
    lo = np.maximum(0, x0 - lim)
    lo[:, 0] = np.maximum(lo[:, 0], x0[:, 0] * 0.33)
    lo = np.where(floor > 0, np.maximum(lo, np.minimum(0.00001 / scale, 0.8 * x0)), lo)
    res = minimize(
        loss,
        x0.ravel(),
        method="L-BFGS-B",
        jac=True,
        bounds=list(zip(lo.ravel(), hi.ravel())),
        options={"maxls": 80, "maxiter": its, "ftol": 1e-10},
    )
    P = res.x.reshape(-1, L) * scale
    w[J, p[:, None]] = P / np.maximum(P.sum(1, keepdims=True), 1.0e-8) * rem + floor
    if not np.isfinite(res.fun) or (not res.success and res.status != 1):
        raise RuntimeError("Axilla calibration failed: " + str(res.message))
    if (
        np.max(np.abs(w.sum(0) - 1)) > 1.0e-7
        or not np.isfinite(w).all()
        or w.min() < -1.0e-10
    ):
        raise ValueError("Invalid A-2 weights")
    ids = np.flatnonzero(np.any(w != a.weights, axis=0))
    if (((w[:, ids] > 1.0e-10) | (a.weights[:, ids] > 1.0e-10)).sum(0) > 8).any():
        raise ValueError("A-2 exceeds 8 influences")
    profile = AxillaProfile(vertices=ids, target=w[:, ids], right=v[ids, 0] < 0)
    return profile
