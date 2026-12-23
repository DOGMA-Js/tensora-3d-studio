"""Auxiliary T-pose observations in normalized image-height coordinates."""
import numpy as np


def _span(photo):
    rows = photo.rows[photo.iy(np.arange(105, 265))]
    # Ignore a few bright/dark outlier rows near a fingertip.
    return np.percentile(rows[:, 1] - rows[:, 0], 95) / photo.step


def _rotation(slot, photo, front_span):
    angle = -slot * np.pi / 4
    c, s = np.cos(angle), np.sin(angle)
    if slot % 2:
        # The two extended arms approximate a horizontal ruler. Do not force
        # a nominal 45-degree projection on a slightly rotated shoulder line.
        ratio = _span(photo) / max(front_span, 1.)
        if not .34 <= ratio <= 1.03:
            return None
        c = np.copysign(np.clip(.90 * ratio + .10 * abs(c), .50, .89), c)
        s = np.copysign(np.sqrt(1. - c*c), s)
    return c, s


def _observations(fitter, photos):
    if not photos or len(photos) <= 2:
        return []
    front_span = _span(fitter.front)
    samples = []
    for slot, photo in sorted(photos.items()):
        if not 0 <= slot <= 7 or photo is None:
            continue
        direction = _rotation(slot, photo, front_span)
        if direction is None:
            continue
        side = slot in (2, 6)
        # The primary side fit in body.py only samples below the arm.
        # Keep the head from that view. Skip its already fitted torso and legs.
        # A strong frontal head anchor prevents a deeper profile from
        # unintentionally broadening the face in all the other views.
        head_weight = 1.15 if slot == 0 else (.65 if side else .27)
        parts = [(19, 115, 4, head_weight, 40, 170)]
        if slot and photo is not fitter.side:
            parts += [(266, 541, 6, .30 if side else .24, 46, 316),
                      (558, 904, 9, .115, 25, 365)]
        for start, end, step, weight, low, high in parts:
            levels = np.arange(start, end, step)
            edges = photo.rows[photo.iy(levels)]
            widths = (edges[:, 1] - edges[:, 0]) / photo.step
            valid = (edges[:, 0] >= 0) & (widths >= low) & (widths <= high)
            if np.count_nonzero(valid) < .72 * len(levels):
                continue
            target = (edges[valid] - photo.cx) / photo.step
            samples.append((direction, levels[valid], target, weight))
    return samples if any(s[0] != (1., 0.) for s in samples) else []


def _center(a):
    # Translation along the image plane is a nuisance parameter. Recenter
    # each body region separately because the subject may lean between shots.
    # Keep a small center cue so the depth relative to the torso is observable.
    return a - .84 * a.mean(axis=0, keepdims=True)


def extra_profiles(fitter, photos, profile):
    """Return a residual callback for the same bone/identity solve as body.py."""
    samples = _observations(fitter, photos)
    if samples:
        body = fitter.body
        surface = body.tri[body.groups['skin_exterior'][body.tri].all(axis=1)]
        pairs = surface[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        edges = np.unique(np.sort(pairs, axis=1), axis=0)
        rows = np.unique(np.concatenate([s[1] for s in samples]))
        # No interpolated row is shared between distinct anatomical bands.
        by_angle = {}
        for rotation, y, target, strength in samples:
            by_angle.setdefault(rotation, []).append((np.searchsorted(rows, y), target, strength))

    def residuals(points, jac=None):
        errors = []
        derivatives = []
        if samples:
            projected = points.copy()
            for (c, s), bands in by_angle.items():
                projected[:, 0] = c * points[:, 0] + s * points[:, 2]
                val, row, a, b, alpha, slope = profile(edges, 1, 0, rows, projected)
                # A profile consists of matched left and right intersections.
                indices = np.full(len(rows), -1, dtype=int)
                indices[row[::2]] = np.arange(0, len(val), 2)
                if jac is not None:
                    def dx(idx):
                        return (c*jac[idx, 0] + s*jac[idx, 2] -
                                slope[:, None]*jac[idx, 1])
                    dv = dx(a)*(1-alpha[:, None]) + dx(b)*alpha[:, None]
                for ids, target, weight in bands:
                    valid = indices[ids] >= 0
                    if valid.sum() < 3:
                        continue
                    ix = (indices[ids[valid], None] + [0, 1]).ravel()
                    error = _center(val[ix] - target[valid].ravel())
                    # A smooth bounded residual limits influence of mismatched
                    # proportions, estimated yaw, clothing, hair and occlusions.
                    robust = 1. / np.sqrt(1. + (error / 10.)**2)
                    errors.append(weight * error * robust)
                    if jac is not None:
                        derivatives.append((weight * robust**3)[:, None] * _center(dv[ix]))
        e = np.concatenate(errors) if errors else np.empty(0)
        if jac is None:
            return e, None
        return e, (np.vstack(derivatives) if derivatives else np.empty((0, jac.shape[-1])))
    return residuals


def hidden_shape(model,photos,points,v,n):
    """A silhouette may correct only skin occluded in every supplied axial view.
    Use the fixed primary fit; no oblique color, normals or camera coordinates
    enter the texture baker. Units are thousandths of projected height.
    """
    from body_auto import safe_surface
    from body_views import depth_map,ramp,ORIGIN
    import cv2
    eligible = model.groups['skin_exterior'].copy()
    surface = model.tri[eligible[model.tri].all(1)]
    x,y,z = points.T
    eligible &= (y>145)&(y<947)&~model.groups['head']
    eligible &= ~model.groups['left_hand']&~model.groups['right_hand']
    span = _span(photos[0])
    def project(c,s):
        u = c*x+s*z
        mask,vis = depth_map(u,y,c*z-s*x,surface)
        return u,mask,vis,c*n[:,2]-s*n[:,0]
    for slot in photos:
        if slot%2:continue
        c,s=_rotation(slot,photos[slot],span)
        _,_,vis,facing=project(c,s)
        # The depth band used by the texture camera is soft. Require a
        # near-surface hit for a primary camera, not the tail of a 23-unit band.
        eligible &= ~((vis>=.98)&(facing>0))
    support = np.zeros(len(v))
    shift = np.zeros(len(v))
    for slot,photo in photos.items():
        if not slot%2:continue
        rot=_rotation(slot,photo,span)
        if rot is None:continue
        c,s=rot
        u,mask,vis,facing=project(c,s)
        # Compare silhouette distances. Reject gross pose discrepancies, and
        # reject points hidden in the diagonal itself or far from an outline.
        tangent=np.sqrt(np.maximum(0.,1-facing**2))
        valid=eligible&(vis>.55)&(facing>0)&(tangent>.55)
        ii=np.flatnonzero(valid)
        if not ii.size:continue
        dist=cv2.distanceTransform(mask.astype('uint8'),cv2.DIST_L2,5)
        near=dist[np.rint(y[ii]).astype(int),np.rint(u[ii]+ORIGIN).astype(int)]
        fg=photo.foreground
        sdf=cv2.distanceTransform(fg,cv2.DIST_L2,5)-cv2.distanceTransform(1-fg,cv2.DIST_L2,5)
        here=sdf[photo.iy(y[ii]),photo.ix(u[ii])]/photo.step
        diff=here-near
        vote=(1-ramp(near,2,14))*(1-ramp(abs(diff),5,18))*vis[ii]*tangent[ii]
        shift[ii]+=vote*np.clip(diff,-3.,3.)
        support[ii]+=vote
    measured=eligible&(support>0)
    shift/=np.maximum(support,1.)
    a,b=surface.ravel(),surface[:,[1,2,0]].ravel()
    degree=np.maximum(np.bincount(a,minlength=len(v)),1)
    for _ in range(3):
        shift=.48*shift+.52*np.bincount(a,weights=shift[b],minlength=len(v))/degree
        shift[~measured]=0.
    offset=(n*np.clip(shift[:,None]*.00045,-.0012,.0012)).astype(v.dtype)
    for gain in (1.,.5,.25,.125):
        change=offset*gain
        if safe_surface(v,v+change,model.tri):break
    else:change=np.zeros_like(v)
    length=np.linalg.norm(change,axis=1)
    report=dict(hiddenVertices=int(eligible.sum()),adjusted=int(np.count_nonzero(length)),
                maxOffsetMm=round(float(length.max()*1000),4),visibleAdjusted=int(np.count_nonzero(length[~eligible])))
    return change,report

