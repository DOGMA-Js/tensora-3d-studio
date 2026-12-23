"""Transfer the neutral GNM portrait onto the corresponding T-pose head (metres)."""
from pathlib import Path

import numpy as np


if __package__:
    from .runtime import HEAD as _HEAD
else:
    from runtime import HEAD as _HEAD



def _ramp(v, lo, hi):
    t = np.clip((v - lo) / (hi - lo), 0., 1.)
    return t * t * (3. - 2. * t)


def _normal(faces):
    a, b, c = faces.transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def _rotation(covariance):
    u, singular, vt = np.linalg.svd(covariance)
    if np.linalg.det(u @ vt) < 0.:
        u[:, -1] *= -1.
        singular[-1] *= -1.
    return u @ vt, singular.sum()


def _align(head, body, template, groups, tri):
    # Surface area weighting keeps densely tessellated eyes/lips from dictating
    # the size or pitch of the entire skull. Use one similarity, no axis warps.
    _, y, z = template.T
    area = np.linalg.norm(_normal(template[tri]), axis=1)
    w = np.bincount(tri.ravel(), np.repeat(area, 3), minlength=len(head))
    w *= groups["skin_exterior"] * _ramp(y, 192, 256)
    w *= .3 + .7 * _ramp(z, -46, 32)
    w /= w.sum()
    h, b = w @ head, w @ body
    centered = head - h
    rotation, trace = _rotation((centered * w[:, None]).T @ (body - b))
    scale = trace / max(w @ (centered ** 2).sum(1), 1e-12)
    if not .6 < scale < 1.6:
        raise ValueError("얼굴과 전신의 머리 크기를 맞출 수 없습니다.")
    # A full-skull least-squares fit alone raised the chin ~9 degrees in
    # the profile view. Match the neutral eye-to-chin axis of the T rig.
    # This is one rigid pitch correction, not an edit to facial proportions.
    def pitch(v):
        eye = v[groups['left_eye'] | groups['right_eye']].mean(0)
        chin = v[groups['chin_region']].mean(0)
        return np.arctan2(eye[2]-chin[2], eye[1]-chin[1])
    aligned = centered @ rotation * scale
    angle = np.clip(pitch(body)-pitch(aligned), -.18, .18)
    c, s = np.cos(angle), np.sin(angle)
    aligned[:, 1:] = aligned[:, 1:] @ np.array([[c, s], [-s, c]])
    return aligned + b, scale


def _target(body, aligned, template, groups):
    x, y, z = template.T
    target = aligned.copy()
    # The portrait model can distort very thin tooth faces. Transport the
    # upper and lower dental arches independently as rigid structures.
    for name in ("upper_teeth_and_gums", "lower_teeth_and_gums"):
        g = groups[name]
        b, h = body[g].mean(0), aligned[g].mean(0)
        rot, _ = _rotation((body[g] - b).T @ (aligned[g] - h))
        target[g] = (body[g] - b) @ rot + h

    # Follow fitted ear centres and axes while retaining the body's fine folds.
    # Blend into surrounding skin, not across a sharp ear-group boundary.
    for sign in (1, -1):
        g = groups["ears"] & (sign * x > 0)
        b, h = body[g].mean(0), aligned[g].mean(0)
        rot, _ = _rotation((body[g] - b).T @ (aligned[g] - h))
        local = (_ramp(x * sign, 52, 71) * _ramp(y, 220, 245)
                 * (1 - _ramp(y, 298, 328)) * (1 - _ramp(z, 20, 49))
                 * _ramp(z, -26, 1))
        target += (.72 * local[:, None]) * ((body - b) @ rot + h - target)

    # Full identity at eyes, nose, mouth, cheeks and chin. Fade over the
    # underside of the jaw, scalp and temples before reaching the neck seam.
    jaw = np.maximum(_ramp(y, 177, 235), _ramp(y, 166, 181) * _ramp(z, 42, 93))
    front = _ramp(z, -18, 39) * (1 - _ramp(y, 359, 402)) * jaw
    sides = (_ramp(abs(x), 46, 65) * _ramp(y, 214, 242)
             * (1 - _ramp(y, 307, 368)) * _ramp(z, -46, 0))
    weight = np.maximum(front, sides)
    weight[~groups["skin"] | groups["mouth_sock"]] = 1.
    return body + (target - body) * weight[:, None]


def _protect(body, target, tri, enforce=None):
    # Signed projected area along a linear slider is quadratic. Constrain its
    # minimum over [0,1], including any interior minimum, not just the endpoints.
    base = body[tri]
    n = _normal(base)
    area = np.maximum(np.linalg.norm(n, axis=1), 1.e-10)
    n /= area[:, None] ** 2
    affected = np.zeros(len(tri), bool)
    for step_index in range(88):
        if enforce is not None:enforce(target)
        delta = target[tri] - base
        quadratic = (_normal(delta) * n).sum(1)
        final_n = _normal(base + delta)
        end = (final_n * n).sum(1)
        t = np.where(quadratic > 1e-10,
                     np.clip((1. + quadratic - end) / np.maximum(2. * quadratic, 1e-10), 0., 1.),
                     1.)
        ratio = 1. + t * ((end - quadratic - 1.) + t * quadratic)
        # Bound local stretching too, particularly along the vermilion border.
        stretched = np.linalg.norm(final_n, axis=1) / area
        large = (stretched > 3.75) & (ratio >= .095)
        bad = (ratio < .095) | large
        if not bad.any():
            return int(affected.sum()), float(ratio.min())
        affected |= bad
        if step_index in (36, 52, 68):
            # Limit only the affected one-ring when a thin lip/corner cannot
            # safely satisfy the observation. Keep all other constraints.
            ids = np.unique(tri[bad])
            ring = np.unique(tri[np.isin(tri,ids).any(1)])
            target[ring] += .12 * (body[ring] - target[ring])
            target[ids] += .20 * (body[ids] - target[ids])
            continue
        # Project just the offending vertices along the area gradient. Average
        # contributions at shared vertices before testing all triangles again.
        indices = tri[bad]
        step = np.where(large[bad], 1., t[bad])[:, None, None]
        points = base[bad] + delta[bad] * step
        edges = points[:, [1, 2, 0]] - points[:, [2, 0, 1]]
        direction = n[bad].copy()
        direction[large[bad]] = final_n[large] / (area[large] ** 2 * stretched[large])[:, None]
        gradient = np.cross(edges, direction[:, None]) * step
        norm2 = (gradient ** 2).sum((1, 2))
        residual = np.where(large[bad], 3.6 - stretched[bad], .11 - ratio[bad])
        correction = gradient * (residual / np.maximum(norm2, 1e-12))[:, None, None]
        counts = np.bincount(indices.ravel(), minlength=len(body))
        np.add.at(target, indices, correction * (1.25 / counts[indices, None]))
    raise ValueError("얼굴 형상을 안전하게 연결할 수 없습니다. 다른 정면 사진을 사용해 주세요.")


def _front_view(body, aligned, projected, template, groups):
    """Map portrait image landmarks onto the T-pose head without its camera scale."""
    xy = np.asarray(projected, dtype=float) * [1., -1.]
    if xy.shape != (len(body), 2) or not np.isfinite(xy).all():
        raise ValueError("정면 얼굴 기준점을 확인해 주세요.")
    x, y, z = template.T
    chin, pupils = groups['chin_region'], groups['pupils']
    skin = groups['skin_exterior']
    axis = xy[pupils & (x > 0)].mean(0) - xy[pupils & (x < 0)].mean(0)
    if axis[0] <= 0 or abs(axis[1]) > .30 * axis[0]:
        raise ValueError("얼굴 정면 사진의 기울기를 확인해 주세요.")
    axis /= np.linalg.norm(axis)
    xy = (xy - xy[pupils].mean(0)) @ np.array([axis, [-axis[1], axis[0]]]).T
    def height(v):
        return v[skin, 1].max() - v[chin, 1].min()
    h = height(body)
    if not height(xy) > 0:
        raise ValueError("정면 얼굴 높이를 확인해 주세요.")
    xy *= h / height(xy)
    xy[:, 0] += body[pupils, 0].mean()
    xy[:, 1] += body[skin, 1].max() - xy[skin, 1].max()

    # Use the neutral fit for depth, with the eyes seated on the T-pose rig.
    # The camera projects the nose and lips at a different scale than the
    # temples. A single skull-width multiplier would shrink the eyes twice.
    target = aligned.copy()
    target[:, :2] = body[:, :2] + np.clip(xy - body[:, :2], -13., 13.)
    offset = np.clip(np.mean(body[pupils, 2] - aligned[pupils, 2]), -19., 19.)
    target[:, 2] += offset
    # Rigid transport of gum/teeth instead of flattening internal mouth geometry.
    for key in ('upper_teeth_and_gums','lower_teeth_and_gums'):
        mask = groups[key]
        target[mask] = body[mask] + (target[mask] - body[mask]).mean(0)
    front = _ramp(z, 36., 94.) * (1. - _ramp(y, 341., 399.))
    front *= np.maximum(_ramp(y, 175., 224.), _ramp(y, 166., 182.) * _ramp(z, 47., 91.))
    front[~groups['skin'] | groups['mouth_sock']] = 1.
    front[groups['ears']] = 0.
    # Preserve the cranium, occiput and neck attachment of the full-body rig.
    return body + (target - body) * front[:, None]


def transfer(body_vertices, head_vertices, mapping, percent, projected=None, profiles=None):
    """Return a new full-body vertex array and JSON-safe quality metrics."""
    if isinstance(percent, (bool, np.bool_)) or not isinstance(percent, (int, np.integer)) or not 0 <= percent <= 100:
        raise ValueError("얼굴 반영률은 0~100 사이의 정수여야 합니다.")
    result = np.asarray(body_vertices).copy()
    report = dict(percent=int(percent), scale=1., vertices=0, maxMm=0., faceRmsMm=0.,
                  protectedTriangles=0, minProjectedAreaRatio=1.)
    if not percent:
        return result, report

    with np.load(_HEAD, allow_pickle=False) as model:
        template = model["template_vertex_positions"].astype(float) * 1000.
        groups = dict(zip(model["vertex_group_names"], model["vertex_groups"] > .5))
        tri = model["triangles"]
    ids = np.asarray(mapping)
    head = np.asarray(head_vertices, dtype=float) * 1000.
    if (result.ndim != 2 or result.shape[1] != 3 or result.dtype.kind != "f"
            or head.shape != template.shape or ids.shape != (len(template),)
            or ids.dtype.kind not in "iu" or ids.min() < 0 or ids.max() >= len(result)
            or len(np.unique(ids)) != len(ids) or not np.isfinite(head).all()
            or not np.isfinite(result).all()):
        raise ValueError("얼굴과 전신 모델의 정점 대응을 확인할 수 없습니다.")

    body = result[ids].astype(float) * 1000.
    aligned, scale = _align(head, body, template, groups, tri)
    if projected is None:
        target = _target(body, aligned, template, groups)
    else:
        target = _front_view(body, aligned, projected, template, groups)
        report['frontProjection'] = True
        if profiles:
            from profile_lips import refine_contours
            change, report['profile'] = refine_contours(target / 1000., template / 1000.,
                                                        groups, tri, profiles)
            if change.shape != body.shape or not np.isfinite(change).all():
                raise ValueError("측면 얼굴 깊이를 확인해 주세요.")
            target[:, 2] += change[:, 2] * 1000.
    # Taper the displacement itself across the underside of the jaw. Direct
    # position smoothing would erase skin detail and shrink the jaw line.
    from scipy.sparse import coo_matrix
    x,y,z=template.T
    feather=(_ramp(y,166.,175.)*(1-_ramp(y,186.,206.))*
             _ramp(z,10.,45.)*(1-_ramp(z,85.,106.))*groups['skin_exterior'])
    if projected is not None:
        # The underside has no frontal correspondences. Extending the image
        # warp through it produces a pointed shelf where the jaw meets the neck.
        center = (1 - _ramp(abs(x), 19., 53.)) * groups['skin_exterior']
        blind = center * (1 - _ramp(y, 181., 195.)) * (1 - _ramp(z, 88., 117.))
        target[:,1] += blind * (body[:,1] - target[:,1])
        feather = np.maximum(feather, center * _ramp(y, 168., 178.) *
                             (1 - _ramp(y, 190., 204.)) * _ramp(z, 55., 87.))
    under=feather>0
    a,b=tri.ravel(),tri[:,[1,2,0]].ravel()
    edge=np.linalg.norm(body[a]-body[b],axis=1)
    lap=coo_matrix((1./np.maximum(edge,.25),(a,b)),shape=(len(head),len(head))).tocsr()[under]
    degree=np.maximum(lap.sum(1).A1,1.e-8)
    delta=target-body
    for _ in range(10):
        delta[under]+=.62*feather[under,None]*((lap@delta)/degree[:,None]-delta[under])
    target[under]=body[under]+delta[under]
    if projected is not None:
        # Blend the chin cap with the mandibular curve prior to area checks.
        cap = center * _ramp(z, 83., 110.) * _ramp(y, 174., 183.) * (1.-_ramp(y, 197., 210.))
        active = cap[under,None]
        for _ in range(5):
            target[under,1:] += .44*active*((lap@target[:,1:])/degree[:,None]-target[under,1:])
    corrected, minimum = _protect(body, target, tri)
    delta = (target - body) * (int(percent) / 100.)
    result[ids] += delta / 1000.
    distance = np.linalg.norm(delta, axis=1)
    report.update(scale=float(scale), vertices=int((distance > 1e-5).sum()),
                  maxMm=float(distance.max()),
                  faceRmsMm=float(np.sqrt(np.mean(distance[groups["hockey_mask"]] ** 2))),
                  protectedTriangles=corrected, minProjectedAreaRatio=minimum)
    return result, report
