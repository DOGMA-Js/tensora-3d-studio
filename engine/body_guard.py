"""Validate changed body triangles against their stationary neighbours."""
import numpy as np

from face_auto import crossings, dot, normals, shared_edges, unit


def _overlap(before, after, faces, patch):
    # Keep one face index space across both tests. A remote triangle can
    # intersect the patch even when none of its own vertices was moved.
    ids = np.unique(faces[patch])
    bounds = np.vstack((before[ids], after[ids]))
    lo, hi = bounds.min(0), bounds.max(0)
    keep = np.zeros(len(faces), bool)
    for points in (before, after):
        t = points[faces]
        keep |= ((t.min(1) <= hi) & (t.max(1) >= lo)).all(1)
    return keep


def check_band(before, after, faces, patch):
    """Guard the actual body triangles, including contact with stationary skin."""
    if not np.isfinite(after).all() or not patch.any():
        return None
    keep = _overlap(before, after, faces, patch)
    local, active = faces[keep], patch[keep]
    old, new = normals(before, local), normals(after, local)
    n0, n1 = old[active], new[active]
    ratio = dot(n0, n1) / np.maximum(dot(n0, n0), 1.e-12)
    if (ratio < .095).any():
        return None
    a, b = shared_edges(local)
    near = active[a] | active[b]
    a, b = a[near], b[near]
    v0, v1 = unit(old), unit(new)
    if ((dot(v0[a], v0[b]) >= 0.) & (dot(v1[a], v1[b]) < 0.)).any():
        return None
    hits = crossings(after, local, active)
    if hits and hits - crossings(before, local, active):
        return None
    return dict(testedFaces=int(active.sum()), minProjectedAreaRatio=float(ratio.min()),
                maxProjectedAreaRatio=float(ratio.max()), addedFolds=0, addedCrossings=0)


def _new_contacts(source, final, tri, moved):
    """Return pairs newly intersecting after the area guard moves the face."""
    active = moved[tri].any(1)
    if not active.any():
        return np.empty((0, 2), int)
    keep = _overlap(source, final, tri, active)
    local, patch = tri[keep], active[keep]
    after = crossings(final, local, patch)
    if after:
        after -= crossings(source, local, patch)
    return np.flatnonzero(keep)[np.array(sorted(after), int).reshape(-1, 2)]


def _new_folds(source, final, tri, moved):
    """Check every changed facet against its neighbours, including held ones."""
    active = moved[tri].any(1)
    if not active.any():
        return np.empty((0, 2), int)
    ring = np.zeros(len(source), bool)
    ring[tri[active]] = True
    ids = np.flatnonzero(ring[tri].any(1))
    local = tri[ids]
    a, b = shared_edges(local)
    changed = active[ids[a]] | active[ids[b]]
    a, b = a[changed], b[changed]
    old = normals(source, local)
    new = normals(final, local)
    folded = (dot(old[a], old[b]) >= 0.) & (dot(new[a], new[b]) < 0.)
    return np.column_stack((ids[a[folded]], ids[b[folded]]))
