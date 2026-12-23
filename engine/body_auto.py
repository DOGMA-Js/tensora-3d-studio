"""Bounded cross-section correction after the statistical GNM fit.

All fitting coordinates are thousandths of projected height. The report uses
the supplied image's pixels and the mesh's millimetres, never real-world size.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d


LABELS = {"torso": "정면 몸통 윤곽 오차", "left": "화면 왼쪽 다리 오차",
          "right": "화면 오른쪽 다리 오차", "side": "옆면 윤곽 오차"}
MAX_MM = 5.


def measure(regions, points, profile):
    readings = {}
    for name, (edges, axis, coord, levels, target, _) in regions.items():
        values, rows, *_ = profile(edges, axis, coord, levels, points)
        if not np.array_equal(rows, np.repeat(np.arange(len(levels)), 2)):
            return None
        bounds = values.reshape(-1, 2)
        if not np.isfinite(bounds).all() or not np.isfinite(target).all():
            return None
        readings[name] = (levels, bounds, target - bounds)
    return readings


def fade(distance):
    u = np.clip(distance, 0., 1.)
    return u*u*(3.-2.*u)


def displacement(fitter, points, readings):
    # The odd scanlines are reserved for validation of this second pass.
    # Apply a smooth transverse stretch around each fitted section centre,
    # retaining most of the original centre even with a tilted reference.
    groups = fitter.body.groups
    x, y, _ = points.T
    movable = ~(groups["head"] | groups["left_hand"] | groups["right_hand"] |
                groups["left_forearm"] | groups["right_forearm"] | groups["feet_bases"])
    delta = np.zeros_like(points)
    for name, (levels, bounds, error) in readings.items():
        levels, bounds, error = levels[::2], bounds[::2], error[::2]
        coord = 2 if name == "side" else 0
        leg = name in ("left", "right")
        use = movable & (y > levels[0]) & (y < levels[-1]) & (np.abs(x) < 165)
        if leg:
            use &= fitter.body.template[:, 0] * (-1 if name == "left" else 1) > 0
        if not use.any():
            continue
        # Moderate mismatches are downweighted. Large ones (hair, hems,
        # occlusion, merged thighs) must not drag nearby sections with them.
        width = bounds[:, 1] - bounds[:, 0]
        limit = np.clip(.18*width, 7., 18.)
        confidence = fade(2.-2.*np.abs(error).max(axis=1)/limit)
        def smooth(values):
            return gaussian_filter1d(values, 1.6, axis=0, mode="nearest")
        residual = smooth(np.clip(error, -4., 4.)*confidence[:, None])
        halfway = bounds.mean(axis=1)
        offset = .26*residual.mean(axis=1)
        slope = .78*(residual[:, 1]-residual[:, 0]) / np.maximum(width, 20.)
        height = y[use]
        def at(values):
            return np.interp(height, levels, values)
        change = at(offset) + (points[use, coord]-at(halfway))*at(np.clip(slope, -.07, .07))
        envelope = fade((height-levels[0])/38.)*fade((levels[-1]-height)/38.)
        envelope *= fade((165.-np.abs(x[use]))/35.)
        if leg:
            # Lock the inner contact area without altering the T-pose gap.
            envelope *= fade((np.abs(x[use])-3.5)/13.)
        delta[use, coord] = np.clip(change, -2.4, 2.4)*envelope
    return delta


def safe_surface(before, after, triangles):
    """Reject flips, near collapses, excessive stretch and large local bends."""
    if not np.isfinite(after).all():
        return False
    shift = np.linalg.norm(after-before, axis=1)
    if shift.max()*1000 > MAX_MM:
        return False
    touched = triangles[(shift[triangles] > 0).any(axis=1)]
    if len(touched) == 0:
        return False
    def geometry(v):
        a, b, c = v[touched].astype(float).transpose(1, 0, 2)
        normal = np.cross(b-a, c-a)
        return normal, np.linalg.norm(normal, axis=1), np.linalg.norm([b-a,c-b,a-c], axis=2)
    n0, a0, e0 = geometry(before)
    n1, a1, e1 = geometry(after)
    return bool((a0 > 1e-13).all() and
                (np.sum(n0*n1, axis=1) >= .98*a0*a1).all() and
                (a1 >= .82*a0).all() and (a1 <= 1.18*a0).all() and
                (e1 >= .88*e0).all() and (e1 <= 1.12*e0).all())


def improved(before, after):
    # Guard every individual region, including its held-out rows.
    gain = 0.
    for name, (_, _, old) in before.items():
        new = after[name][2]
        for start, stride in ((0, 1), (1, 2)):
            a, b = old[start::stride], new[start::stride]
            if np.abs(b).mean() > np.abs(a).mean() or np.mean(b*b) > np.mean(a*a):
                return False
        gain += np.abs(old[1::2]).mean() - np.abs(new[1::2]).mean()
    return gain > .025*len(before)


def refine(fitter, vertices, points, profile):
    original = measure(fitter.contours, points, profile)
    def result(v, p, readings, applied, summary):
        changes = []
        for name, (_, _, base) in (original or {}).items():
            photo = fitter.side if name == "side" else fitter.front
            def value(err):
                return round(float(np.abs(err).mean()*photo.source_step), 3)
            changes.append(dict(label=LABELS[name], before=value(base),
                                after=value(readings[name][2]), unit="px"))
        move = np.linalg.norm(v-vertices, axis=1)*1000
        return v, p, dict(applied=applied, summary=summary, changes=changes,
                          maxShiftMm=round(float(move.max()), 3),
                          moved=int(np.count_nonzero(move > 0)))
    if original is None:
        return result(vertices,points,None,False,"윤곽을 충분히 측정할 수 없어 기본 결과를 유지했습니다.")
    scale = np.ptp(points[:, 0])/np.ptp(vertices[:, 0].astype(float))
    delta = displacement(fitter, points, original)/scale
    # Avoid amplifying numerical noise when the regular fit is already good.
    for strength in (1., .55, .25):
        candidate = (vertices+strength*delta).astype(vertices.dtype)
        if not safe_surface(vertices, candidate, fitter.body.tri):
            continue
        projection = points + (candidate.astype(float)-vertices)*scale
        updated = measure(fitter.contours, projection, profile)
        if updated is None or not improved(original, updated):
            continue
        views = "정면과 옆면" if fitter.side is not None else "정면"
        return result(candidate,projection,updated,True,
                      f"{views}에서 몸통과 다리의 평균 윤곽 오차를 줄였습니다.")
    return result(vertices,points,original,False,
                  "윤곽 오차와 표면 변형 기준을 함께 만족하지 못해 기본 결과를 유지했습니다.")
