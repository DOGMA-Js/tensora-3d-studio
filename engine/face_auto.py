"""Conservative, per-portrait corrections in GNM's native millimetre frame."""
from __future__ import annotations

import json

import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree

from face_views import Silhouette, ramp, surface_guard
from face_outline import observe, errors, fit_rims


def length(a):
    return np.linalg.norm(a, axis=1)


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def normals(w, faces):
    a, b, c = w[faces].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def unit(a):
    return a / np.maximum(length(a)[:, None], 1.e-12)


def pierces(a, b):
    """Batched segment/triangle tests. Exclude shared-vertex neighbours upstream."""
    o = b[:, 0]
    u, v = b[:, 1] - o, b[:, 2] - o
    hit = np.zeros(len(a), dtype=bool)
    for i in range(3):
        d = a[:, (i + 1) % 3] - a[:, i]
        s = a[:, i] - o
        h, k = np.cross(d, v), np.cross(s, u)
        det = dot(u, h)
        det[abs(det) < 1.e-10] = np.nan
        x, y, z = dot(s, h) / det, dot(d, k) / det, dot(v, k) / det
        hit |= (x >= -1.e-9) & (y >= -1.e-9) & (x + y <= 1.000000001) & (z > 1.e-9) & (z < .999999999)
    return hit


def crossings(w, faces, changed):
    """Identify all non-adjacent through-crossings incident on the changed patch."""
    tris = w[faces]
    lo, hi = tris.min(1), tris.max(1)
    center = .5 * (hi + lo)
    radius = .5 * (hi - lo).max(1)
    tree = cKDTree(center)
    keys = set()
    # Search adaptively from the larger box of each pair, including stationary
    # triangles whose own box is larger than that of a moving triangle.
    for start in range(0, len(faces), 2048):
        ids = np.arange(start, min(start + 2048, len(faces)))
        neighbors = tree.query_ball_point(center[ids], radius[ids] * 2 + 1.e-8, p=np.inf)
        i = np.repeat(ids, [len(s) for s in neighbors])
        j = np.concatenate(neighbors).astype(np.intp)
        sel = ((radius[i] > radius[j]) | ((radius[i] == radius[j]) & (i < j))) & (changed[i] | changed[j])
        i, j = i[sel], j[sel]
        sel = ((hi[i] >= lo[j]) & (hi[j] >= lo[i])).all(1)
        i, j = i[sel], j[sel]
        sel = ~(faces[i, :, None] == faces[j, None, :]).any((1, 2))
        i, j = i[sel], j[sel]
        sel = pierces(tris[i], tris[j]) | pierces(tris[j], tris[i])
        keys.update(zip(np.minimum(i[sel], j[sel]), np.maximum(i[sel], j[sel])))
    return keys


def adjacency(t, quads):
    e = np.unique(np.sort(quads[:, [[0, 1], [1, 2], [2, 3], [3, 0]]].reshape(-1, 2), 1), axis=0)
    i, j = np.vstack([e, e[:, ::-1]]).T
    w = 1 / np.maximum(.2, length(t[i] - t[j]))
    graph = sparse.csr_matrix((w, (i, j)), shape=(len(t), len(t)))
    return graph.multiply(1 / np.maximum(graph.sum(1).A, 1.e-12)).tocsr()


def shared_edges(faces):
    e = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1)
    _, group, count = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    return group.ravel().argsort()[count.cumsum()[count == 2, None] + [-2, -1]].T // 3


def repair(xyz, t, faces, quads, groups):
    """Diffuse displacement over the quad cage only for visibly folded regions."""
    _, y, z = t.T
    ears = groups["ears"]
    throat = (groups["skin_exterior"] & ~ears & (y > 125) & (y < 250) & (z < 111) & (z > -25))
    weight = ramp(140, 180, y) * ramp(248, 217, y) * ramp(111, 92, z) * throat
    weight *= ramp(0, 14, cKDTree(t[ears]).query(t)[0])
    graph = adjacency(t, quads)
    a, b = shared_edges(faces)
    v = xyz.copy()
    changes = []
    for label, region, gain, limit in (("턱·목", throat, .62 * weight, 7.5), ("귀", ears, .82 * ears, 10.)):
        mask = region[faces].any(1)
        local = faces[mask]
        lookup = np.cumsum(mask) - 1
        near = mask[a] & mask[b]
        i, j = lookup[a[near]], lookup[b[near]]
        ref = normals(t, local)
        base = length(ref)
        guide = unit(ref)

        def measure(points):
            n = normals(points, local)
            ratio = length(n) / np.maximum(base, 1.e-10)
            u = unit(n)
            match = dot(u, guide)
            hinge = dot(u[i], u[j])
            return (int((hinge < 0).sum()), int((match < 0).sum()), match.min(),
                    ratio.min(), ratio.max(), np.quantile(hinge, .01))

        before = measure(v)
        if before[0] < 2 and not before[1]:
            continue
        # A natural ear rim can have high curvature even in the supplied
        # template. Never "fix" such a rim in the absence of distortion.
        if not before[1] and before[0] <= measure(t)[0] + 1:
            continue
        best = None
        w = v.copy()
        for step in range(1, 37):
            residual = w - t
            w += gain[:, None] * (graph @ residual - residual)
            if step not in (2, 4, 6, 8, 12, 16, 20, 24, 30, 36):
                continue
            proposal = w.copy()
            if region is ears:
                for _ in range(4):
                    proposal += (.27 * ears)[:, None] * (graph @ proposal - proposal)
            shift = length(proposal - v).max()
            if shift > limit:
                break
            after = measure(proposal)
            if (after[0] >= before[0] or after[1] or after[2] < .20 or after[3] < .13
                    or after[4] > 4. or after[5] < before[5]):
                continue
            if best is None or after[0] < best[0]:
                best = after[0], proposal
            if not after[0] and after[2] > .4:
                best = after[0], proposal
                break
        if best is not None:
            count, v = best
            changes.append(metric(label + " 90° 초과 접힘", before[0], count, "개"))
    return v, changes


def metric(label, before, after, unit):
    return {"label": label, "before": round(before, 3), "after": round(after, 3), "unit": unit}


def profile(job, xyz, t, skin_faces, groups, cameras):
    """Fit depth only with a fixed camera per side. A frontal fit cannot observe it."""
    config = job / "settings.json"
    if not config.is_file():
        return xyz, [], []
    settings = json.loads(config.read_text("utf-8"))
    shell = Silhouette(xyz, skin_faces, groups["skin_exterior"])
    observations = []
    for slot, fit, confidence in cameras:
        if slot not in (2, 6):
            continue
        side = int(slot == 6)
        outline, keep = shell.outline(fit["axis"])
        idx = keep[:, side]
        error = (fit["target"][:, side] - outline[:, side]) * fit["axis"][2]
        valid = (np.abs(error) < 9.) & (shell.crossings(t)[idx, 2] > 104.)
        observations.append((slot, error, valid, confidence, idx))
    if not observations:
        return xyz, [], []
    # The two side views constrain the same Z envelope. Drop rows on which
    # they conflict, independent of user-defined confidence in either image.
    err = np.stack([obs[1] for obs in observations])
    strength = np.stack([valid * c for _, _, valid, c, _ in observations])
    if len(observations) == 2:
        strength *= ramp(5., 1.5, abs(err[0] - err[1]))
    support = strength.sum(0)
    target = (strength * err).sum(0) / np.maximum(support, 1.e-8)
    idx = observations[0][-1]
    x, y, z = t.T
    ax = np.abs(x)
    sy = shell.crossings(t)[idx, 1]
    face = groups["skin_exterior"] & ~groups["eye_sockets"] & ~groups["mouth_sock"]
    nose = ramp(24, 7, ax) * ramp(110, 130, z) * ramp(249, 256, y) * ramp(307, 292, y)
    lip = ramp(21, 6, ax) * ramp(119, 130, z) * ramp(210, 221, y) * ramp(252, 244, y)
    # Pin the upper/lower contact strip, feathering into the visible vermilion.
    lip *= ramp(1.8, 6., abs(y - 232.))
    chin = ramp(43, 13, ax) * ramp(95, 117, z) * ramp(175, 193, y) * ramp(219, 207, y)
    # Smooth basis functions define support, not a direction or amount.
    def bump(center, width):
        return np.exp(-((y - center) / width) ** 2)
    areas = [
        ("코", 251, 298, settings["nose"] / 100., [nose * bump(270, 12), nose * bump(287, 13), nose * bump(255, 7)]),
        ("입술", 215, 248, 1., [lip * bump(232, 12), lip * bump(245, 6), lip * bump(220, 7)]),
        ("턱", 186, 213, settings["jaw"] / 100., [chin * bump(198, 17)]),
    ]
    result = xyz.copy()
    changes = []
    for label, lo, hi, gain, basis in areas:
        rows = (sy >= lo) & (sy <= hi) & (support > .05)
        if gain <= 0 or rows.sum() < 6:
            continue
        matrix = face[:, None] * np.column_stack(basis)
        design = shell.crossings(matrix)[idx[rows]]
        w = support[rows] / (1 + (target[rows] / 6.) ** 2)
        coef = np.linalg.solve(design.T @ (w[:, None] * design) + np.eye(len(basis)) * .7,
                               design.T @ (w * target[rows]))
        delta = np.zeros_like(xyz)
        delta[:, 2] = matrix @ np.clip(coef, -3., 3.) * gain * min(1., support[rows].mean())
        delta = surface_guard(result, delta, skin_faces)
        if abs(delta[:, 2]).max() < .05:
            continue
        def scores(points):
            outline = shell.outline(np.array([0., 0., 1.]), shell.crossings(points))[0][:, 1]
            shift = outline - shell.points[idx, 2]
            return abs(err[:, rows] - shift[rows]).mean(1)
        before = scores(result)
        after = scores(result + delta)
        weights = np.array([c for _, _, _, c, _ in observations])
        if np.all(after <= before + 1.e-7) and np.average(before - after, weights=weights) > .015:
            result += delta
            changes.append(metric(label + " 측면 윤곽 오차", float(np.average(before, weights=weights)),
                                  float(np.average(after, weights=weights)), "mm"))
    return result, changes, [s for s, *_ in observations]


def unchanged(reason):
    return {"applied": False, "summary": reason, "changes": [], "maxShiftMm": 0., "moved": 0}


def correct(job, vertices, faces, quads, groups, template):
    xyz = vertices.astype(float) * 1000.
    t = template.astype(float) * 1000.
    skin_faces = faces[groups["skin"][faces].all(1)]
    clean, repairs = repair(xyz, t, faces, quads, groups)
    cameras = observe(job, xyz, skin_faces, groups)
    weights = [confidence for _, _, confidence in cameras]
    original_error = np.array([abs(fit["error"]).mean() for _, fit, _ in cameras])
    shape = clean
    if cameras and np.any(clean[groups["ears"]] != xyz[groups["ears"]]):
        candidate = fit_rims(clean, t, skin_faces, groups, cameras, adjacency(t, quads))
        if candidate is not clean:
            i, j = shared_edges(faces)
            mask = groups["ears"][faces].any(1)
            near = mask[i] & mask[j]
            def folds(points):
                n = unit(normals(points, faces))
                return (dot(n[i[near]], n[j[near]]) < 0).sum()
            baseline = errors(clean, skin_faces, groups, cameras)
            for fraction in (1., .75, .5, .25):
                rim = clean + fraction * (candidate - clean)
                if length(rim - xyz).max() > 9.95 or folds(rim) != folds(clean):
                    continue
                score = errors(rim, skin_faces, groups, cameras)
                if np.average(score - baseline, weights=weights) < -.002:
                    shape = rim
                    break
    sculpt, profiles, slots = profile(job, shape, t, skin_faces, groups, cameras)
    # Reject a failed profile independently, retaining any verified fold repair.
    candidates = []
    if profiles:
        candidates.append((sculpt, repairs + profiles, True))
    candidates.append((shape, repairs, False))
    if shape is not clean:
        candidates.append((clean, repairs, False))
    for points, metrics, has_profile in candidates:
        if not metrics:
            continue
        out = (points * .001).astype(vertices.dtype)
        final = out.astype(float) * 1000.
        moved = np.any(out != vertices, axis=1)
        shift = length(final - xyz)
        pins = (groups["eyes"] | groups["eye_sockets"] | groups["teeth"] |
                groups["gums"] | groups["tongue"] | groups["mouth_sock"])
        if not np.isfinite(final).all() or shift.max() > 10.001 or moved[pins].any() or not moved.any():
            continue
        outline = {}
        if cameras:
            score = errors(final, skin_faces, groups, cameras)
            if np.average(score - original_error, weights=weights) > 1.e-6:
                continue
            outline = {"outlineMaeMm": {"before": round(float(np.average(original_error, weights=weights)), 4),
                                        "after": round(float(np.average(score, weights=weights)), 4)},
                       "outlineSlots": [s for s, *_ in cameras]}
        changed = moved[faces].any(1)
        # Previously inverted jaw and ear facets may rotate >90 degrees to
        # recover their orientation. Forbid new inversions or collapsed faces.
        local = faces[changed]
        ref = normals(t, local)
        prior, current = normals(xyz, local), normals(final, local)
        orientation = dot(unit(current), unit(ref))
        inverted = (dot(prior, ref) >= 0) & (orientation < 0)
        reversed_badly = (dot(prior, current) < 0) & (orientation < .2)
        collapsed = length(current) < np.minimum(.10 * length(ref), .65 * length(prior))
        if np.any(inverted | reversed_badly | collapsed):
            continue
        before = crossings(xyz, faces, changed)
        after = crossings(final, faces, changed)
        if after - before:
            continue
        if len(before) > len(after):
            metrics = metrics + [metric("변경 부위 교차 면 쌍", len(before), len(after), "개")]
        summary = []
        if repairs:
            summary.append("·".join(m["label"].split(" ")[0] for m in repairs) + "의 접힘을 줄였습니다.")
        if has_profile:
            summary.append("측면 사진과의 윤곽 차이를 줄였습니다.")
        return out, {**outline, "applied": True, "summary": " ".join(summary), "changes": metrics,
                     "maxShiftMm": round(float(shift.max()), 3), "moved": int(moved.sum()),
                     "profileSlots": slots if has_profile else [],
                     "testedFaces": int(changed.sum()), "addedCrossings": 0}
    return vertices, unchanged("안전하게 개선할 부분을 확인하지 못해 기존 형태를 유지했습니다.")
