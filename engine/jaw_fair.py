"""Smooth only mandibular band displacement. Distances are in body millimetres."""
import numpy as np
from scipy.sparse import coo_matrix, eye
from scipy.sparse.linalg import spsolve


def fair_jaw(body, displacement, tri, band):
    """Fit a continuous displacement gradient with fixed data on both sides.

    A row per shared edge measures the jump in cross-edge slope after unfolding
    the two body triangles. Keep rows spanning the fixed neck and jaw as
    well. Penalize departure from the requested displacement in millimetres.
    """
    if not band.any() or not np.isfinite(displacement).all():
        return displacement
    ring = np.unique(tri[band[tri].any(1)])
    faces = tri[np.isin(tri, ring).any(1)]
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    pairs, group, count = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    shared = group.ravel().argsort()[count.cumsum()[count == 2, None] + [-2, -1]]
    a, b = pairs[count == 2].T
    c, d = faces[:, [2, 0, 1]].ravel()[shared].T
    edge = body[b] - body[a]
    width = np.maximum(np.linalg.norm(edge, axis=1), .25)
    direction = edge / width[:, None]

    def slope(vertex):
        side = body[vertex] - body[a]
        fraction = np.einsum('ij,ij->i', side, direction) / width
        height = np.linalg.norm(np.cross(side, direction), axis=1)
        return fraction, 1. / np.maximum(height, .25)

    p, u = slope(c)
    q, v = slope(d)
    coeff = np.column_stack((u, v, (p-1)*u + (q-1)*v, -p*u - q*v))
    rows = np.arange(len(a)).repeat(4)
    cols = np.column_stack((c, d, a, b)).ravel()
    jump = coo_matrix((coeff.ravel(), (rows, cols)), shape=(len(a), len(body))).tocsr()
    free = jump[:, band]
    system = free.T @ free + eye(free.shape[1]) / 360.
    change = spsolve(system.tocsc(), -free.T @ (jump @ displacement))
    if not np.isfinite(change).all():
        return displacement
    # Limit the whole correction together to avoid local clipping ridges.
    peak = np.linalg.norm(change, axis=1).max(initial=0.)
    result = displacement.copy()
    result[band] += change * (7.5 / max(peak, 7.5))
    return result
