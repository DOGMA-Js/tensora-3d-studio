"""Two-sided photo-camera depth at pixel centres, with native triangle ownership."""
from operator import index

import numpy as np


_BATCH = 160_000


def rasterize(points, faces, cam, shape):
    """Return camera-space z (larger is closer) and row IDs into the input faces.

    The image origin is its upper left corner, so pixel [y, x] samples
    (x + .5, y + .5). Uncovered pixels have NaN and -1. Equal depths keep
    the first input triangle, including across fragment batches.
    """
    h, w = map(index, shape)
    pts = np.asarray(points, dtype=np.float64)
    tri = np.asarray(faces)
    if h < 1 or w < 1 or h*w > 26_000_000:
        raise ValueError('Invalid depth image dimensions')
    if pts.ndim != 2 or pts.shape[1] != 3 or not np.isfinite(pts).all():
        raise ValueError('Expected finite XYZ points')
    if (tri.ndim != 2 or tri.shape[1] != 3 or tri.dtype.kind not in 'iu' or
            (tri.size and (tri.min() < 0 or tri.max() >= len(pts)))):
        raise ValueError('Invalid triangle indices')
    if not np.isfinite([cam.scale, cam.inv_dist]).all() or cam.scale <= 0:
        raise ValueError('Invalid depth camera')
    z = (pts - cam.anchor) @ cam.R[2]
    uv = cam.project(pts) - .5
    if not np.isfinite(uv).all() or not np.isfinite(z).all():
        raise ValueError('Non-finite depth projection')
    inverse_w = 1. / np.clip(1. - cam.inv_dist*z, .35, 2.5)
    # Clip floating bounds before conversion. Entirely off-screen boxes have
    # a zero side. Never allocate the sum of all projected bounding-box areas.
    projected = uv[tri]
    a, b, c = projected.transpose(1, 0, 2)
    u, v = b-a, c-a
    det = u[:, 0]*v[:, 1] - u[:, 1]*v[:, 0]
    lo = np.ceil(projected.min(1)).clip([0, 0], [w, h]).astype(np.int64)
    stop = (np.floor(projected.max(1))+1).clip([0, 0], [w, h]).astype(np.int64)
    width, height = np.maximum(0, stop-lo).T
    count = np.where(abs(det) > 1.e-10, width*height, 0)
    end = np.cumsum(count)
    begin = end-count
    depth = np.full(h*w, -np.inf, dtype=np.float32)
    owner = np.full(h*w, -1, dtype=np.int32)
    for start in range(0, int(count.sum()), _BATCH):
        fragment = np.arange(start, min(start+_BATCH, int(end[-1])))
        i = np.searchsorted(end, fragment, side='right')
        y, x = np.divmod(fragment-begin[i], width[i])
        x += lo[i, 0]
        y += lo[i, 1]
        dx, dy = x-a[i, 0], y-a[i, 1]
        s = (dx*v[i, 1] - dy*v[i, 0])/det[i]
        t = (dy*u[i, 0] - dx*u[i, 1])/det[i]
        inside = (s >= -1.e-9) & (t >= -1.e-9) & (s+t <= 1.+1.e-9)
        i, s, t = i[inside], s[inside], t[inside]
        pixel = y[inside]*w + x[inside]
        corners = tri[i]
        # Interpolate z/w and 1/w separately for the fitted pinhole camera.
        weights = np.column_stack((1.-s-t, s, t))*inverse_w[corners]
        distance = np.einsum('ij,ij->i', weights, z[corners])/weights.sum(1)
        # Compare at the precision of the returned map. Otherwise identical
        # faces of opposite winding can differ by a few floating-point ulps.
        distance = distance.astype(np.float32)
        closer = distance > depth[pixel]
        pixel, distance, i = pixel[closer], distance[closer], i[closer]
        np.maximum.at(depth, pixel, distance)
        front = distance == depth[pixel]
        p = pixel[front]
        owner[p] = np.iinfo(np.int32).max
        np.minimum.at(owner, p, i[front].astype(np.int32))
    depth[owner < 0] = np.nan
    return depth.reshape(h, w), owner.reshape(h, w)
