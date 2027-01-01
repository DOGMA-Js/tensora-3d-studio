"""Track A12-F kit strict segment/triangle test, in millimetres. Coplanar and boundary contact excluded."""
import numpy as np
from scipy.spatial import cKDTree


def bounds(p, elements):
    lo = p[elements[:, 0]]
    hi = lo
    for col in elements[:, 1:].T:
        point = p[col]
        lo = np.minimum(lo, point)
        hi = np.maximum(hi, point)
    return lo, hi


def buckets(low, high, selected):
    diam = (high[selected] - low[selected]).max(axis=1)
    groups = np.floor(np.log2(np.maximum(2., diam)))
    for group in np.unique(groups):
        use = groups == group
        ids = selected[use]
        centers = (low[ids] + high[ids]) * 0.5
        yield ids, 0.5 * diam[use].max(), cKDTree(centers)


def region_candidates(a, b, first_ids, second_mask=None):
    """Exact AABB overlap after a conservative bucket-pair radius query."""
    al, ah = a
    bl, bh = b
    if not len(first_ids):
        return
    region = ((bl <= ah[first_ids].max(0)) & (bh >= al[first_ids].min(0))).all(1)
    if second_mask is not None:
        region &= second_mask
    others = list(buckets(bl, bh, np.flatnonzero(region)))
    for i, ri, ki in buckets(al, ah, first_ids):
        for j, rj, kj in others:
            pairs = ki.sparse_distance_matrix(
                kj, ri + rj + 1e-9, p=np.inf, output_type="coo_matrix"
            )
            u, w = i[pairs.row], j[pairs.col]
            overlap = ((al[u] <= bh[w]) & (bl[w] <= ah[u])).all(1)
            yield u[overlap], w[overlap]


def strict_intersections(p, edges, faces, ei, fi):
    edge, face = edges[ei], faces[fi]
    free = ~((edge[:, 0, None] == face) | (edge[:, 1, None] == face)).any(1)
    if not free.any():
        return {}
    # Moller-Trumbore, two sided. Same determinant floor as A-2 expressed in mm^3.
    start, end = p[edge[free]].transpose(1, 0, 2)
    origin, b, c = p[face[free]].transpose(1, 0, 2)
    d, e, f, r = end - start, b - origin, c - origin, start - origin
    h, k = np.cross(d, f), np.cross(r, e)
    def dot(a, b):
        return np.einsum("ij,ij->i", a, b)
    det = dot(e, h)
    ok = np.abs(det) > 1e-6
    u, v, t = (x[ok] / det[ok] for x in (dot(r, h), dot(d, k), dot(f, k)))
    margin = np.minimum.reduce([u, v, 1-u-v, t, 1-t])
    hit = margin > 1e-5
    if not hit.any():
        return {}
    return {(int(i), int(j)): float(m) for i, j, m in zip(
        ei[free][ok][hit], fi[free][ok][hit], margin[hit]
    )}


class Contacts:
    def __init__(self, tri, ids, nv):
        self.faces = f = np.asarray(tri, dtype=np.int32)
        self.edges = e = np.unique(
            np.sort(f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)), axis=0
        )
        self.moving = np.zeros(nv, dtype=bool)
        self.moving[ids] = True
        self.active_e = self.moving[e].any(1)
        self.active_f = self.moving[f].any(1)

    def check(self, p):
        if p.shape != (len(self.moving), 3) or not np.isfinite(p).all():
            raise ValueError("Expected finite (nv, 3) viewer positions")
        p = np.asarray(p, dtype=np.float64)
        e, f = self.edges, self.faces
        be, bf = bounds(p, e), bounds(p, f)
        pairs = list(region_candidates(be, bf, np.flatnonzero(self.active_e)))
        pairs += [(u, v) for v, u in region_candidates(
            bf, be, np.flatnonzero(self.active_f), ~self.active_e
        )]
        if not pairs:
            return {}
        ei, fi = map(np.concatenate, zip(*pairs))
        return strict_intersections(p, e, f, ei, fi)

    def vertices(self, contact):
        i, j = contact
        return tuple(map(int, (*self.edges[i], *self.faces[j])))

    def normals(self, p):
        a, b, c = p[self.faces[self.active_f]].transpose(1, 0, 2)
        return np.cross(b - a, c - a)
