"""Independent local registration of the nasal dorsum, tip, alae and outer rims."""
import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

from nostril_fit import nasal_region


PARTS = ('bridge', 'tip', 'leftAla', 'rightAla', 'leftNostril', 'rightNostril')


def regions(template, groups, tri, support):
    """Use the neutral skin's distance to each cavity. Never unlock the inner ring."""
    skin = tri[groups['skin'][tri].all(1)]
    inner, _, signed = nasal_region(template, groups, skin)
    nose = groups['nose_region']
    active = (support > 0.) & nose & groups['skin_exterior'] & ~inner
    if not inner.any() or not active.any():
        return {k: np.zeros(len(template), bool) for k in PARTS}
    mid, base, _ = np.median(template[inner], axis=0)
    radius = .5*np.ptp(template[nose, 0])
    x = template[:, 0]-mid
    y = template[:, 1]-base
    rim = active & (-signed <= .205*radius)
    bridge = active & ~rim & (y > .60*radius)
    wings = active & ~rim & ~bridge & ((abs(x) > .51*radius) |
                                        ((y < -.16*radius) & (abs(x) > .21*radius)))
    return dict(bridge=bridge, tip=active & ~(rim | bridge | wings),
                leftAla=wings & (x > 0.), rightAla=wings & (x <= 0.),
                leftNostril=rim & (x > 0.), rightNostril=rim & (x <= 0.))


def _aperture(image, projected, scale):
    """Accept only a compact dark component surrounded by lighter skin in this rim."""
    import cv2
    if image is None or image.ndim != 3 or image.shape[2] != 3 or not len(projected):
        return None
    if not np.isfinite(projected).all() or scale < 1.:
        return None
    lo, hi = projected.min(0), projected.max(0)
    center, span = .5*(lo+hi), hi-lo
    if span.min() < 4. or span.max() > 256.:
        return None
    start, stop = np.floor(lo-.28*span).astype(int), np.ceil(hi+.28*span).astype(int)
    if np.any(start < 0) or np.any(stop > image.shape[1::-1]):
        return None
    crop = image[start[1]:stop[1], start[0]:stop[0]]
    grey = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    grey = cv2.GaussianBlur(grey, (3, 3), .55)
    dark, light = np.percentile(grey, [5., 80.])
    if light-dark < 18.:
        return None
    binary = (grey < dark+.41*(light-dark)).astype(np.uint8)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    good = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if x < 1 or y < 1 or x+w >= grey.shape[1] or y+h >= grey.shape[0]:
            continue
        ratio = cv2.contourArea(contour)/np.prod(span)
        if not .07 < ratio < .82 or w < .25*span[0] or h < .14*span[1]:
            continue
        points = contour[:, 0].astype(float)+start
        if np.linalg.norm((points.mean(0)-center)/span) < .42:
            good.append(points)
    return good[0] if len(good) == 1 else None


def _rim_rows(head, xyz, mask, support, camera):
    """Measure the visible outer arc, excluding the buried wall and the fixed seam."""
    from expression_fit import photo_vertices
    if getattr(head, 'front', None) is None:
        return None
    ix = np.flatnonzero(mask)
    points = photo_vertices(head, xyz, 0)[ix]
    uv = camera.project(points)
    contour = _aperture(head.front, uv, camera.scale)
    if contour is None:
        return None
    # Only the top, exposed arc is a skin-to-air silhouette. The dark floor
    # of the photographed opening is a shadow on the wall, not a skin edge.
    dist, nearest = cKDTree(contour).query(uv)
    keep = ((uv[:, 1] <= np.median(uv[:, 1])) & (support[ix] > .035) &
            (dist < 1.55*camera.scale))
    if keep.sum() < 3:
        return None
    return ix[keep], camera, points[keep], contour[nearest[keep]], np.full(keep.sum(), .32)


def _local(tracks, mask):
    rows = {}
    for slot, (ix, camera, points, obs, trust) in tracks.items():
        use = mask[ix]
        if use.any():
            rows[slot] = ix[use], camera, points[use], obs[use], trust[use]
    return rows


def _basis(template, tri, mask, support, controls, zone):
    """Screened bending energy with Dirichlet conditions along the patch boundary."""
    active = np.flatnonzero(mask)
    if zone in ('bridge', 'tip'):
        from scipy.spatial.distance import cdist
        radius = np.ptp(template[support>0.,0]) * (.16 if zone=='bridge' else .09)
        width = 5.8 if zone=='bridge' else 3.
        kernel = np.exp(-.5*(cdist(template[active],template[controls])/radius)**2)
        distance = cKDTree(template[~mask]).query(template[active])[0]
        u = np.clip(distance/width,0.,1.)
        gate = np.minimum(1.,1.6*support[active])*u*u*(3.-2.*u)
        pick = np.searchsorted(active,controls)
        field = kernel*gate[:,None]*gate[pick][None,:]/.065
        return field,field[pick]
    faces = tri[mask[tri].any(1)]
    a, b = faces.ravel(), faces[:, [1, 2, 0]].ravel()
    length = np.linalg.norm(template[a]-template[b], axis=1)
    w = 1./np.maximum(length, .25)**2
    edges = csr_matrix((w, (a, b)), shape=(len(mask), len(mask)))
    edges = edges.maximum(edges.T)[active]
    lap = diags(np.asarray(edges.sum(axis=1)).ravel())-edges[:, active]
    # Finer triangles near the nostril require more restraint. Preserve the
    # taper of the shared support without losing the first visible samples.
    q = .018*(lap.T@lap) + .038*lap + diags(.003/np.maximum(support[active], .04))
    pick = np.searchsorted(active, controls)
    rhs = np.zeros((len(active), len(controls)))
    rhs[pick, np.arange(len(controls))] = 1.
    field = splu(q.tocsc()).solve(rhs)
    return field, field[pick]


def _profile_rows(head, xyz, mask, tri, tracks):
    """Depth evidence comes from the photographed silhouette of the nose."""
    from neck_pose import _section
    from mandible import jaw_mask
    from expression_fit import photo_vertices
    from scipy.ndimage import gaussian_filter1d
    photos = getattr(head,'profiles',{})
    outer = tri[mask[tri].any(1)]
    edges = np.unique(np.sort(outer[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    active = np.flatnonzero(mask)
    result = []
    for slot in (2,6):
        if slot not in photos or slot not in tracks:
            continue
        cam = tracks[slot][1]
        if abs(cam.R[0,2])<.8 or cam.scale<.5:
            continue
        points = photo_vertices(head,xyz,slot)
        uv = cam.project(points)
        photo = jaw_mask(*photos[slot])
        rows = np.arange(len(photo))
        side = int(slot==6)
        edge = _section(uv,edges,rows)[0][:,side]
        target = photo.argmax(1) if not side else photo.shape[1]-1-photo[:,::-1].argmax(1)
        target = gaussian_filter1d(target.astype(float),max(.6,.4*cam.scale))
        y = uv[active,1]
        gap = abs(uv[active,0]-np.interp(y,rows,edge))/cam.scale
        dx = np.interp(y,rows,target)-uv[active,0]
        good = (gap<.48) & (abs(dx)<cam.scale*4.) & (y>1.) & (y<rows[-1]-1.)
        if good.sum()<3:
            continue
        ix = active[good]
        goal = uv[ix].copy()
        goal[:,0] += dx[good]
        trust = np.exp(-.5*(gap[good]/.22)**2)/np.sqrt(1.+(dx[good]/cam.scale/2.)**2)
        result.append((slot,(ix,cam,points[ix],goal,trust)))
    return result


def _proposals(template, tri, mask, support, tracks, contour, limit, strength, zone, profiles=()):
    """Solve at the observed controls, then interpolate along skin edges."""
    rows = list(tracks.items())
    if contour is not None:
        rows.append((0, contour))
    rows.extend(profiles)
    controls = np.unique(np.concatenate([r[0] for _, r in rows]))
    field, kernel = _basis(template, tri, mask, support, controls, zone)
    designs, goals, sides = [], [], []
    for j,(slot,(ix,camera,points,obs,trust)) in enumerate(rows):
        jac = camera.jacobian(points, normalized=True)
        at = np.searchsorted(controls, ix)
        design = np.einsum('ij,ikl->iklj', kernel[at], jac)
        if j>=len(tracks) and profiles:
            trust=trust*.15
        sides.extend([bool(slot)]*(2*len(ix)))
        designs.append((design*trust[:, None, None, None]).reshape(-1, 3*len(controls)))
        goals.append(((obs-camera.project(points))/camera.scale*trust[:, None]).ravel())
    mat, target = np.vstack(designs), np.concatenate(goals)
    prior = kernel.copy()
    if zone in ('bridge', 'tip'):
        prior += np.eye(len(kernel))*1.e-8
        # Penalize abrupt changes of slope along the median profile, including
        # both ends where the next part is fixed.
        ix = np.flatnonzero(mask)
        mid = np.flatnonzero((abs(template[:,0])<.25) & (template[:,2]>110.) &
                             (template[:,1]>255.) & (template[:,1]<312.))
        mid = mid[np.argsort(-template[mid,1])]
        if len(mid)>2:
            mid=mid[:np.argmax(template[mid,2])+2]
            base=np.zeros((len(mid),len(controls)))
            on=mask[mid]
            base[on]=field[np.searchsorted(ix,mid[on])]
            ds = np.maximum(np.linalg.norm(np.diff(template[mid],axis=0),axis=1),.5)
            bend=np.diff(np.diff(base,axis=0)/ds[:,None],axis=0)
            prior += 4.*(bend.T@bend)
    prior = np.kron(np.eye(3), prior)
    # Conflicting vertical observations are frequent across calibrated views.
    # Keep a modest frontal preference because each profile observes just one side.
    # Rank proposals using the original, unmodified trust weights.
    from feature_fit import _errors
    before = _errors(tracks, np.zeros_like(template))
    front_weight = 2.4 if zone in ('bridge','tip') else 1.5
    candidates = []
    balances = (.75, 1., 1.2, 1.45, 1.65, 1.85, 2.1)
    if zone in ('bridge','tip'):
        balances = (.25,.45,.6) + balances
    for balance in balances if len(tracks)>1 else (1.,):
        weighted = mat.T*np.where(sides, balance**2, 1.)
        coeff = np.linalg.solve(weighted@mat + prior, weighted@target)
        step = field@coeff.reshape(3, -1).T
        if len(tracks) == 1:
            axis = tracks[0][1].R[2]
            step -= (step@axis)[:, None]*axis
        peak = np.linalg.norm(step, axis=1).max()
        step *= min(1., limit/max(peak, 1.e-9))*strength
        temp = np.zeros_like(template)
        for gain in (1., .7, .4):
            temp[mask] = step*gain
            errors = _errors(tracks, temp)
            if any(errors[s] > v for s, v in before.items()):
                continue
            score = sum((front_weight if s == '0' else 1.)*v for s, v in errors.items())
            candidates.append((score, balance, gain, temp[mask]))
    for _, balance, gain, step in sorted(candidates, key=lambda c: c[0])[:5]:
        yield step, balance, gain


def refine(head, xyz, template, groups, tri, support, ids, tracks, origin, dtype, strength, only=None):
    """Fit each requested zone on the same frozen head, using fixed camera tracks."""
    from feature_fit import _errors, _safe_delta
    masks = regions(template, groups, tri, support)
    if only is not None and 'nose' not in only:
        masks = {k: m for k, m in masks.items() if k in only}
    zero = np.zeros_like(xyz)
    move = zero.copy()
    parts = {}
    info = dict(applied=False, parts=parts, allowed=int((support > 0.).sum()), outsideMaxMm=0.,
                tracks={str(s): len(t[0]) for s, t in tracks.items()},
                beforeMm=_errors(tracks, zero), alarFit={})
    active = np.zeros(len(xyz), bool)
    for name, mask in masks.items():
        local = _local(tracks, mask)
        before = _errors(local, zero)
        report = parts[name] = dict(applied=False, allowed=int(mask.sum()), beforeMm=before,
                                   tracks={str(s): len(t[0]) for s, t in local.items()})
        if 0 not in local or len(local[0][0]) < 2 or strength <= 0.:
            report['reason'] = 'insufficient-visible-tracks'
            continue
        if max(before.values()) < .001:
            report['reason'] = 'already-aligned'
            continue
        rim = name.endswith('Nostril')
        contour = _rim_rows(head, xyz, mask, support, local[0][1]) if rim else None
        if rim:
            report['contourSamples'] = 0 if contour is None else len(contour[0])
        limit = .55 if rim else 1.20 if name.endswith('Ala') else 1.55
        profiles = _profile_rows(head,xyz,mask,tri,local) if name in ('bridge','tip') else []
        if profiles:
            report['profileSamples'] = {str(sl):len(part[0]) for sl,part in profiles}
        for step, balance, gain in _proposals(template, tri, mask, support, local,
                                               contour, limit, strength, name, profiles):
            # Never change an already accepted part while repairing contacts.
            shift = zero.copy()
            shift[mask] = step
            trial, passes = _safe_delta(xyz+move, shift, tri, mask, origin, dtype)
            size = np.linalg.norm(trial[mask], axis=1)
            if size.max() < .001:
                continue
            after = _errors(local, trial)
            if after['0'] >= before['0'] or any(after[k] > v for k, v in before.items()):
                continue
            if contour is not None:
                old = _errors({0: contour}, zero)['0']
                new = _errors({0: contour}, trial)['0']
                if new > old:
                    continue
            move[mask] = trial[mask]
            active |= mask
            report.update(applied=True, afterMm=after, moved=int((size > 0.).sum()),
                          maxMm=float(size.max()), guardPasses=passes, gain=gain, profileMultiplier=balance)
            if contour is not None:
                report.update(contourBeforeMm=old, contourAfterMm=new)
            break
        if not report['applied']:
            report['reason'] = 'contact-or-reprojection-guard'
    if not active.any():
        info['reason'] = 'contact-or-reprojection-guard'
        return zero, info
    combined, _ = _safe_delta(xyz, move, tri, active, origin, dtype)
    if not np.array_equal(combined, move):
        # A cumulative strain failure invalidates the whole proposal.
        for name, report in parts.items():
            if report['applied']:
                parts[name] = dict(applied=False, allowed=report['allowed'], tracks=report['tracks'],
                                   beforeMm=report['beforeMm'], reason='combined-contact-guard')
        info['reason'] = 'combined-contact-guard'
        return zero, info
    if parts.get('bridge',{}).get('applied') and len(tracks)>1:
        # Work only on the accepted bridge. Tip, alae, rim, brow and camera
        # coordinates remain fixed even when the photographed views disagree.
        from bridge_fit import refine_bridge
        mask = masks['bridge']
        move, detail = refine_bridge(head,xyz,move,template,groups,tri,mask,
                                     _local(tracks,mask),origin,dtype,strength)
        parts['bridge']['refinement'] = detail
        if detail['applied']:
            size = np.linalg.norm(move[mask],axis=1)
            parts['bridge'].update(afterMm=detail['afterMm'],moved=int((size>0.).sum()),
                                   maxMm=float(size.max()))
    if move[~active].any():
        raise ValueError('코 세부 보정 영역 밖의 정점이 변경되었습니다.')
    wings = {str(slot): dict(visible=parts[k]['tracks'], gain=parts[k]['gain'],
                             maxShiftMm=parts[k]['maxMm'])
             for slot, k in ((2, 'leftAla'), (6, 'rightAla'))
             if k in parts and parts[k]['applied'] and str(slot) in parts[k]['tracks']}
    if wings:
        info['alarFit'] = dict(views=wings,
                               maxShiftMm=max(v['maxShiftMm'] for v in wings.values()),
                               stepFraction=min(v['gain'] for v in wings.values()))
    passes = max(v.get('guardPasses', 0) for v in parts.values())
    size = np.linalg.norm(move, axis=1)
    info.update(applied=True, moved=int((size > 0.).sum()), maxMm=float(size.max()),
                guardPasses=passes, afterMm=_errors(tracks, move), policy='independent-nasal-patches')
    return move, info
