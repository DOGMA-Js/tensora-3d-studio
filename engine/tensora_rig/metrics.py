from __future__ import annotations

import time

import numpy as np
from rtree import index as rtree_index


def _tri_normals_and_areas(V: np.ndarray, F: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    v0 = V[F[:, 0]]
    v1 = V[F[:, 1]]
    v2 = V[F[:, 2]]
    cr = np.cross(v1 - v0, v2 - v0)
    dbl = np.linalg.norm(cr, axis=1)
    area = 0.5 * dbl
    nrm = cr / np.maximum(dbl[:, None], 1e-12)
    return nrm, area


def _build_unique_edges_and_dihedrals(F: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Returns:
      edges: (E, 2) unique undirected edges
      adj_f0, adj_f1: (A,) interior edge adjacent triangle pairs
    """
    e0 = F[:, [0, 1]]
    e1 = F[:, [1, 2]]
    e2 = F[:, [2, 0]]
    all_e = np.vstack([e0, e1, e2])
    f_ids = np.tile(np.arange(len(F), dtype=np.int32), 3)
    sorted_e = np.sort(all_e, axis=1)
    # Lexicographical sort on (u, v)
    order = np.lexsort((sorted_e[:, 1], sorted_e[:, 0]))
    se = sorted_e[order]
    sf = f_ids[order]
    same_prev = np.zeros(len(se), dtype=bool)
    same_prev[1:] = (se[1:, 0] == se[:-1, 0]) & (se[1:, 1] == se[:-1, 1])
    unique_mask = ~same_prev
    edges = se[unique_mask]
    # Interior edges appear twice consecutively
    dup_idx = np.where(same_prev)[0]
    adj_f0 = sf[dup_idx - 1]
    adj_f1 = sf[dup_idx]
    return edges, adj_f0, adj_f1


def _moller_tri_tri_batch(
    V: np.ndarray,
    F: np.ndarray,
    pairs: np.ndarray,
    eps: float = 1e-7,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Exact vectorized Möller triangle-triangle intersection test for non-adjacent triangle pairs.
    Returns:
      hit_mask: (P,) bool — True if triangles strictly intersect (proper penetration, not boundary grazing)
      seg_len:  (P,) float64 — length of intersection segment (meters) for hitting pairs
      pen_depth:(P,) float64 — max perpendicular penetration depth of intersecting vertices past opposite plane (meters)
    """
    P = len(pairs)
    if P == 0:
        return np.zeros(0, dtype=bool), np.zeros(0, dtype=np.float64), np.zeros(0, dtype=np.float64)

    f1 = F[pairs[:, 0]]
    f2 = F[pairs[:, 1]]
    V0, V1, V2 = V[f1[:, 0]], V[f1[:, 1]], V[f1[:, 2]]
    U0, U1, U2 = V[f2[:, 0]], V[f2[:, 1]], V[f2[:, 2]]

    # Plane of T1: N1 . X + d1 = 0
    N1 = np.cross(V1 - V0, V2 - V0)
    n1_norm = np.linalg.norm(N1, axis=1)
    valid = n1_norm > 1e-12
    N1_u = N1 / np.maximum(n1_norm[:, None], 1e-12)
    d1 = -np.sum(N1_u * V0, axis=1)

    du0 = np.sum(N1_u * U0, axis=1) + d1
    du1 = np.sum(N1_u * U1, axis=1) + d1
    du2 = np.sum(N1_u * U2, axis=1) + d1
    # Reject if all U vertices strictly on same side of plane 1
    same_side_u = ((du0 > eps) & (du1 > eps) & (du2 > eps)) | (
        (du0 < -eps) & (du1 < -eps) & (du2 < -eps)
    )
    coplanar_u = (np.abs(du0) <= eps) & (np.abs(du1) <= eps) & (np.abs(du2) <= eps)

    # Plane of T2: N2 . X + d2 = 0
    N2 = np.cross(U1 - U0, U2 - U0)
    n2_norm = np.linalg.norm(N2, axis=1)
    valid &= n2_norm > 1e-12
    N2_u = N2 / np.maximum(n2_norm[:, None], 1e-12)
    d2 = -np.sum(N2_u * U0, axis=1)

    dv0 = np.sum(N2_u * V0, axis=1) + d2
    dv1 = np.sum(N2_u * V1, axis=1) + d2
    dv2 = np.sum(N2_u * V2, axis=1) + d2
    same_side_v = ((dv0 > eps) & (dv1 > eps) & (dv2 > eps)) | (
        (dv0 < -eps) & (dv1 < -eps) & (dv2 < -eps)
    )

    cand = valid & (~same_side_u) & (~same_side_v) & (~coplanar_u)
    hit_mask = np.zeros(P, dtype=bool)
    seg_len = np.zeros(P, dtype=np.float64)
    pen_depth = np.zeros(P, dtype=np.float64)

    idx = np.where(cand)[0]
    if len(idx) == 0:
        return hit_mask, seg_len, pen_depth

    # Direction of intersection line L = N1_u x N2_u
    D = np.cross(N1_u[idx], N2_u[idx])
    d_norm = np.linalg.norm(D, axis=1)
    non_par = d_norm > 1e-8
    idx = idx[non_par]
    if len(idx) == 0:
        return hit_mask, seg_len, pen_depth
    D_u = D[non_par] / d_norm[non_par, None]

    # Compute 1D interval [t_min, t_max] along D_u for triangle T1 and T2
    def tri_interval(P0, P1, P2, s0, s1, s2, Du):
        p0 = np.sum(Du * P0, axis=1)
        p1 = np.sum(Du * P1, axis=1)
        p2 = np.sum(Du * P2, axis=1)
        # Check which vertex is isolated on the opposite sign side!
        # Evaluate all 3 edges; keep edges crossing zero
        M = len(p0)
        tmin = np.full(M, np.inf, dtype=np.float64)
        tmax = np.full(M, -np.inf, dtype=np.float64)
        for pa, pb, sa, sb in ((p0, p1, s0, s1), (p1, p2, s1, s2), (p2, p0, s2, s0)):
            cross = (sa * sb <= 0.0) & (np.abs(sa - sb) > 1e-12)
            t = np.zeros(M, dtype=np.float64)
            t[cross] = pa[cross] + (pb[cross] - pa[cross]) * (sa[cross] / (sa[cross] - sb[cross]))
            tmin = np.where(cross, np.minimum(tmin, t), tmin)
            tmax = np.where(cross, np.maximum(tmax, t), tmax)
        return tmin, tmax

    t1_min, t1_max = tri_interval(V0[idx], V1[idx], V2[idx], dv0[idx], dv1[idx], dv2[idx], D_u)
    t2_min, t2_max = tri_interval(U0[idx], U1[idx], U2[idx], du0[idx], du1[idx], du2[idx], D_u)

    ov_min = np.maximum(t1_min, t2_min)
    ov_max = np.minimum(t1_max, t2_max)
    ov_len = ov_max - ov_min
    is_hit = (ov_len > 1e-6) & np.isfinite(ov_len)

    hit_idx = idx[is_hit]
    hit_mask[hit_idx] = True
    seg_len[hit_idx] = ov_len[is_hit]

    # Penetration depth: min of the smaller side distance across the two planes (true local depth past plane!)
    if len(hit_idx) > 0:
        dv_stack = np.stack([dv0[hit_idx], dv1[hit_idx], dv2[hit_idx]], axis=1)
        du_stack = np.stack([du0[hit_idx], du1[hit_idx], du2[hit_idx]], axis=1)
        # Depth of the minority side vertices past the opposite plane
        dv_pos = np.max(np.maximum(dv_stack, 0.0), axis=1)
        dv_neg = np.max(np.maximum(-dv_stack, 0.0), axis=1)
        du_pos = np.max(np.maximum(du_stack, 0.0), axis=1)
        du_neg = np.max(np.maximum(-du_stack, 0.0), axis=1)
        pen_depth[hit_idx] = np.minimum(np.minimum(dv_pos, dv_neg), np.minimum(du_pos, du_neg))

    return hit_mask, seg_len, pen_depth


class MeshEvaluator:
    """
    Fast, rigorous quantitative evaluator for deformation metrics on exterior skin.
    Strictly distinguishes pre-existing rest intersections from newly introduced pose intersections,
    and avoids over-counting full triangle areas as penetration area.
    """

    def __init__(self, V_rest: np.ndarray, F_all: np.ndarray, skin_ext_mask: np.ndarray):
        self.V_rest = V_rest.astype(np.float64)
        self.F_all = F_all.astype(np.int32)
        self.skin_ext_mask = skin_ext_mask.astype(bool)

        # Restrict self-intersection & surface distortion checks to skin_exterior triangles!
        # (Eyes/teeth/tongue inside mouth/sockets are checked separately for rigid protection!)
        ext_face_mask = (
            self.skin_ext_mask[F_all[:, 0]]
            & self.skin_ext_mask[F_all[:, 1]]
            & self.skin_ext_mask[F_all[:, 2]]
        )
        self.ext_face_indices = np.where(ext_face_mask)[0]
        self.F_ext = F_all[self.ext_face_indices].copy()

        # Rest normals, areas, edges, dihedrals
        self.nrm_rest, self.area_rest = _tri_normals_and_areas(self.V_rest, self.F_ext)
        self.edges, self.adj_f0, self.adj_f1 = _build_unique_edges_and_dihedrals(self.F_ext)
        self.edge_len_rest = np.linalg.norm(
            self.V_rest[self.edges[:, 1]] - self.V_rest[self.edges[:, 0]], axis=1
        )
        dots_rest = np.clip(
            np.sum(self.nrm_rest[self.adj_f0] * self.nrm_rest[self.adj_f1], axis=1), -1.0, 1.0
        )
        self.dihedral_rest = np.arccos(dots_rest)

        # Precompute 1-ring vertex adjacency for excluding shared-vertex triangle pairs
        # (Two triangles sharing a vertex cannot properly self-intersect in a manifold check.)
        # Also compute exact rest-pose self-intersections once!
        self.rest_inter_pairs, self.rest_seg_len, self.rest_pen_depth = (
            self.find_self_intersections(self.V_rest)
        )

    def find_self_intersections(
        self,
        V: np.ndarray,
        face_subset: np.ndarray | None = None,
    ) -> tuple[set[tuple[int, int]], float, float]:
        """
        BVH/R-tree accelerated exact Möller self-intersection detection on exterior skin faces.
        Returns: (set of (f_i, f_j) pairs with f_i < f_j, total intersection segment length (m), max penetration depth (m)).
        """
        F = self.F_ext if face_subset is None else self.F_ext[face_subset]
        M = len(F)
        tri_v = V[F]  # (M, 3, 3)
        bmin = tri_v.min(axis=1)
        bmax = tri_v.max(axis=1)

        # Fast bulk-loaded 3D R-tree
        p = rtree_index.Property()
        p.dimension = 3
        p.leaf_capacity = 32
        p.fill_factor = 0.8

        def gen():
            for i in range(M):
                yield (
                    i,
                    (bmin[i, 0], bmin[i, 1], bmin[i, 2], bmax[i, 0], bmax[i, 1], bmax[i, 2]),
                    None,
                )

        tree = rtree_index.Index(gen(), properties=p)

        cand_i = []
        cand_j = []
        F0, F1, F2 = F[:, 0], F[:, 1], F[:, 2]
        for i in range(M):
            a0, a1, a2 = int(F0[i]), int(F1[i]), int(F2[i])
            box = (bmin[i, 0], bmin[i, 1], bmin[i, 2], bmax[i, 0], bmax[i, 1], bmax[i, 2])
            for j in tree.intersection(box):
                if j <= i:
                    continue
                b0, b1, b2 = int(F0[j]), int(F1[j]), int(F2[j])
                if (
                    a0 == b0
                    or a0 == b1
                    or a0 == b2
                    or a1 == b0
                    or a1 == b1
                    or a1 == b2
                    or a2 == b0
                    or a2 == b1
                    or a2 == b2
                ):
                    continue
                cand_i.append(i)
                cand_j.append(j)

        if not cand_i:
            return set(), 0.0, 0.0

        pairs = np.column_stack(
            [np.array(cand_i, dtype=np.int32), np.array(cand_j, dtype=np.int32)]
        )
        hit, seg, depth = _moller_tri_tri_batch(V, F, pairs)
        hit_pairs = pairs[hit]
        if face_subset is not None:
            pair_set = {(int(face_subset[a]), int(face_subset[b])) for a, b in hit_pairs.tolist()}
        else:
            pair_set = {(int(a), int(b)) for a, b in hit_pairs.tolist()}
        total_seg = float(seg[hit].sum()) if np.any(hit) else 0.0
        max_depth = float(depth[hit].max()) if np.any(hit) else 0.0
        return pair_set, total_seg, max_depth

    def evaluate_pose(
        self,
        V_posed: np.ndarray,
        region_vertex_mask: np.ndarray | None = None,
        protected_checks: dict[str, tuple[np.ndarray, np.ndarray]] | None = None,
        run_self_intersection: bool = True,
    ) -> dict[str, float]:
        """
        Evaluate surface quality, volume preservation, protected-region stability, and self-intersection.
        - region_vertex_mask: if provided, also computes region-focused distortion stats.
        - protected_checks: dict name -> (vertex_mask, expected_rigid_4x4_transform)
          measures max & RMS non-rigid leakage displacement relative to the parent rigid frame!
        """
        t0 = time.perf_counter()
        nrm_p, area_p = _tri_normals_and_areas(V_posed, self.F_ext)

        area_ratio = area_p / np.maximum(self.area_rest, 1e-12)
        log_area = np.log(np.maximum(area_ratio, 1e-6))
        collapsed = int((area_ratio < 0.10).sum())

        # Edge stretch / compression
        elen_p = np.linalg.norm(V_posed[self.edges[:, 1]] - V_posed[self.edges[:, 0]], axis=1)
        edge_ratio = elen_p / np.maximum(self.edge_len_rest, 1e-12)

        # Dihedral angle change (sharp creasing / folding / inversion!)
        dots_p = np.clip(np.sum(nrm_p[self.adj_f0] * nrm_p[self.adj_f1], axis=1), -1.0, 1.0)
        dihedral_p = np.arccos(dots_p)
        dih_delta_deg = np.degrees(np.abs(dihedral_p - self.dihedral_rest))
        sharp_folds_60 = int((dih_delta_deg > 60.0).sum())
        inverted_creases_120 = int((dih_delta_deg > 120.0).sum())

        # Enclosed signed volume of exterior skin shell (total body volume preservation!)
        def signed_vol(V):
            v0 = V[self.F_ext[:, 0]]
            v1 = V[self.F_ext[:, 1]]
            v2 = V[self.F_ext[:, 2]]
            return float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)

        vol_rest = signed_vol(self.V_rest)
        vol_posed = signed_vol(V_posed)
        vol_ratio = vol_posed / vol_rest if abs(vol_rest) > 1e-9 else float("nan")

        out: dict[str, float] = {
            "collapsed_tris": collapsed,
            "sharp_folds_60deg": sharp_folds_60,
            "inverted_creases_120deg": inverted_creases_120,
            "dihedral_delta_p99_deg": float(np.percentile(dih_delta_deg, 99)),
            "dihedral_delta_max_deg": float(dih_delta_deg.max()),
            "area_ratio_p01": float(np.percentile(area_ratio, 1)),
            "area_ratio_p99": float(np.percentile(area_ratio, 99)),
            "area_log_rms": float(np.sqrt(np.mean(log_area**2))),
            "edge_ratio_p01": float(np.percentile(edge_ratio, 1)),
            "edge_ratio_p99": float(np.percentile(edge_ratio, 99)),
            "edge_compress_min": float(edge_ratio.min()),
            "edge_stretch_max": float(edge_ratio.max()),
            "total_volume_ratio": float(vol_ratio),
        }

        if region_vertex_mask is not None:
            rmask = region_vertex_mask.astype(bool)
            rf_mask = rmask[self.F_ext[:, 0]] | rmask[self.F_ext[:, 1]] | rmask[self.F_ext[:, 2]]
            re_mask = rmask[self.edges[:, 0]] | rmask[self.edges[:, 1]]
            if np.any(rf_mask):
                ar_r = area_ratio[rf_mask]
                out["region_area_ratio_p01"] = float(np.percentile(ar_r, 1))
                out["region_area_ratio_p99"] = float(np.percentile(ar_r, 99))
                out["region_collapsed_tris"] = int((ar_r < 0.10).sum())
                # Local regional area sum ratio (local surface/volume proxy!)
                out["region_area_sum_ratio"] = float(
                    area_p[rf_mask].sum() / max(self.area_rest[rf_mask].sum(), 1e-12)
                )
            if np.any(re_mask):
                er_r = edge_ratio[re_mask]
                out["region_edge_p01"] = float(np.percentile(er_r, 1))
                out["region_edge_p99"] = float(np.percentile(er_r, 99))

        if run_self_intersection:
            posed_pairs, seg_len, max_depth = self.find_self_intersections(V_posed)
            new_pairs = posed_pairs - self.rest_inter_pairs
            resolved_pairs = self.rest_inter_pairs - posed_pairs
            persisting_pairs = posed_pairs & self.rest_inter_pairs
            out["inter_total_pairs"] = len(posed_pairs)
            out["inter_new_pairs"] = len(new_pairs)
            out["inter_resolved_pairs"] = len(resolved_pairs)
            out["inter_persisting_pairs"] = len(persisting_pairs)
            out["inter_seg_length_mm"] = seg_len * 1000.0
            out["inter_max_depth_mm"] = max_depth * 1000.0

        if protected_checks:
            for pname, (pmask, M_rigid) in protected_checks.items():
                pts_rest = self.V_rest[pmask]
                pts_exp = pts_rest @ M_rigid[:3, :3].T + M_rigid[:3, 3]
                pts_act = V_posed[pmask]
                disp = np.linalg.norm(pts_act - pts_exp, axis=1) * 1000.0  # mm
                out[f"prot_{pname}_max_mm"] = float(disp.max()) if len(disp) else 0.0
                out[f"prot_{pname}_rms_mm"] = float(np.sqrt(np.mean(disp**2))) if len(disp) else 0.0

        out["eval_time_s"] = time.perf_counter() - t0
        return out
