"""Keep the oral lining inside the skin beside the mouth corners."""
import numpy as np
from trimesh.triangles import closest_point

from face_auto import crossings, dot, normals, unit
from skull_guard import check_band


def _intersections(xyz, tri, inner, exterior):
    """Only wall versus external skin. Closed lips and teeth can already touch."""
    subset = np.flatnonzero(inner | exterior)
    inside = inner[subset]
    pairs = crossings(xyz, tri[subset], inside)
    return [(subset[i], subset[j]) if inside[i] else (subset[j], subset[i])
            for i, j in pairs if inside[i] != inside[j]]


def _offsets(xyz, ids, outside):
    """Find the nearest exterior facet, including projections on its boundary."""
    # Only a handful of inner vertices touch the skin. For each, evaluate
    # all nearby facets, including long triangles whose centroid is far away.
    triangles = xyz[outside]
    lo, hi = triangles.min(1), triangles.max(1)
    points = xyz[ids]
    rows, cols = np.nonzero(((points[:, None] >= lo - 1.) &
                             (points[:, None] <= hi + 1.)).all(2))
    gap = np.full(len(ids), -np.inf)
    direction = np.zeros((len(ids), 3))
    if len(rows):
        target = closest_point(triangles[cols], points[rows])
        delta = points[rows] - target
        order = np.argsort(dot(delta, delta), kind='stable')
        unique, first = np.unique(rows[order], return_index=True)
        chosen = order[first]
        direction[unique] = unit(normals(xyz, outside[cols[chosen]]))
        gap[unique] = dot(delta[chosen], direction[unique])
    return gap, direction


def correct(vertices, template, groups, tri):
    """Return GNM Head vertices in metres. Never edit exterior skin or lips."""
    report = dict(applied=False, beforePairs=0, afterPairs=0, moved=0, maxShiftMm=0.,
                  addedCrossings=0, addedFolds=0)
    lip = groups['upper_lip'] | groups['lower_lip']
    outer = groups['skin_exterior']
    lining = groups['mouth_sock'] & groups['skin'] & ~outer & ~lip
    if not lip.any() or not lining.any():
        return vertices, report

    # Use neutral anatomy so the opening between the lips is never a target.
    x = template[:, 0]
    mid = .5 * (x[lip].max() + x[lip].min())
    corner = abs(x - mid) >= .7 * np.max(abs(x[lip] - mid))
    adjustable = lining & corner
    inner = lining[tri].all(1) & adjustable[tri].any(1)
    near = (groups['upper_lip_region'] | groups['lower_lip_region'] |
            groups['left_cheek_region'] | groups['right_cheek_region'])
    exterior = outer[tri].all(1) & near[tri].any(1) & ~lip[tri].all(1)
    xyz = vertices.astype(float) * 1000.
    pairs = _intersections(xyz, tri, inner, exterior)
    report.update(beforePairs=len(pairs), afterPairs=len(pairs))
    if not pairs:
        return vertices, report

    ids = np.unique(tri[[i for i, _ in pairs]])
    ids = ids[adjustable[ids]]
    gap, direction = _offsets(xyz, ids, tri[outer[tri].all(1) & near[tri].any(1)])
    # Resolve the exposed points first. A small additional inset accounts for
    # differences in curvature between the two independently tessellated sheets.
    for clearance in (.20, .35, .50):
        distance = np.maximum(0., gap + clearance)
        active = distance > 0.
        if not active.any() or distance.max() > 1.:
            continue
        moved = ids[active]
        trial = vertices.copy()
        trial[moved] = (xyz[moved] - direction[active] * distance[active, None]) * .001
        stored = trial.astype(float) * 1000.
        if _intersections(stored, tri, inner, exterior):
            continue

        # Test at export precision, including stationary teeth, gums and any
        # non-oral geometry. Existing contacts cannot excuse a new pair.
        changed = np.any(trial != vertices, axis=1)
        patch = changed[tri].any(1)
        safety = check_band(xyz, stored, tri, patch)
        if safety is None or safety['minProjectedAreaRatio'] < .55 or safety['maxProjectedAreaRatio'] > 1.7:
            continue
        report.update(safety)
        report.update(applied=True, afterPairs=0, moved=int(changed.sum()),
                      maxShiftMm=round(float(np.linalg.norm(stored[moved] - xyz[moved], axis=1).max()), 6))
        return trial, report

    report['reason'] = 'clearance-or-contact-guard'
    return vertices, report
