"""V30 local refinements on a frozen, registered GNM surface (millimetres)."""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from expression_fit import photo_vertices
from skull_guard import _new_contacts, _new_folds
from t_face import indices, ramp


def supports(template, groups, tri):
    """Assign disjoint patches. Keep the shared perimeter on both sides still."""
    names = {'leftEye': ('left_orbital_region',), 'rightEye': ('right_orbital_region',),
             'nose': ('nose_region',), 'lips': ('upper_lip_region', 'lower_lip_region')}
    regions = {k: v for k, v in groups.items() if k.endswith('_region')}
    outer = groups['skin_exterior'] & ~groups['eyes'] & ~groups['ears']
    lips = groups['upper_lip'] | groups['lower_lip']
    a, b = tri.ravel(), tri[:, [1, 2, 0]].ravel()
    length = np.linalg.norm(template[a]-template[b], axis=1)
    graph = csr_matrix((length, (a,b)), shape=(len(template),len(template)))
    graph = graph.maximum(graph.T)
    weights = {}
    for name, allowed in names.items():
        area = (lips if name == 'lips' else groups[allowed[0]]) & outer
        for key, other in regions.items():
            if key not in allowed:
                area &= ~other
        if name != 'lips':
            area &= ~lips
        boundary = np.unique(a[area[a] & ~area[b]])
        weight = np.zeros(len(area))
        if len(boundary):
            # Travel along the skin, not through nearby folds or across a lip seam.
            local = np.flatnonzero(area)
            dist = dijkstra(graph[local][:,local], directed=False,
                            indices=np.searchsorted(local,boundary), min_only=True)
            # Relative to this patch's depth, not a fixed face size.
            valid = np.isfinite(dist) & (dist>0.)
            if valid.any():
                width = max(.1, float(np.percentile(dist[valid], 60)))
                weight[local[valid]] = ramp(dist[valid], 0., width)
        weights[name] = weight
    if (np.count_nonzero(list(weights.values()), axis=0)>1).any():
        raise ValueError('GNM 얼굴 세부 영역이 겹칩니다.')
    return weights


def _evidence(head, xyz, ids, skin):
    """Cache observations in the calibrated views; never recalibrate per part."""
    from body_portrait import _camera_visibility
    samples = {}
    groups = head.surface[1]
    lips = (groups['upper_lip'] | groups['lower_lip'])[ids]
    for slot, camera in head.photo_cameras.items():
        if slot not in (0,2,6):
            continue
        obs = head.observed if slot == 0 else head.side_points.get(slot)
        if obs is None or obs.shape != (len(ids),2) or not np.isfinite(camera.scale) or camera.scale<=0.:
            continue
        points = photo_vertices(head, xyz, slot)
        uv = camera.project(points)
        visibility = _camera_visibility(uv, points@camera.R[2], skin, len(points))[ids]
        # At the vermilion seam both sides of a nearly closed mouth can be
        # within a millimetre of the visible surface. Use soft depth there.
        visible = visibility > np.where(lips, .65, .97)
        err = (obs-uv[ids])/camera.scale
        scale = np.linalg.norm(err,axis=1)
        good = visible & np.isfinite(scale) & (scale < 5.)
        confidence = np.ones(len(ids))
        if slot:
            sigma = head.side_sigma.get(slot)
            if sigma is not None:
                sd = sigma/camera.scale
                good &= np.isfinite(sd) & (sd < 3.)
                confidence = 1./np.sqrt(1.+(sd/1.5)**2)
        samples[slot] = camera, points, obs, good, confidence * visibility
    return samples


def _tracks(support, ids, template, samples, *, min_front=4):
    tracks = {}
    for slot, (cam, points, obs, valid, confidence) in samples.items():
        good = valid & (support[ids]>.05)
        if slot:
            good &= template[ids,0]*(1 if slot==2 else -1) >= -1.
        if good.sum() < (3 if slot else min_front):
            continue
        ix = ids[good]
        residual = (obs[good] - cam.project(points[ix])) / cam.scale
        norm = np.linalg.norm(residual,axis=1)
        if np.median(norm) > 3.25:
            continue
        trust = confidence[good] / np.sqrt(1.+(norm/1.7)**2)
        if slot:
            trust *= .7
        tracks[slot] = (ix, cam, points[ix], obs[good], trust)
    return tracks


def _residual_field(name, template, support, tracks):
    """Regularized short-range fit to the residuals of just this feature."""
    ids = np.flatnonzero(support)
    controls = np.unique(np.concatenate([t[0] for t in tracks.values()]))
    # Smooth only within the visible patch of one eyelid or nose.
    radius = max(.5, float(np.ptp(template[ids,0])) * .13)
    dist = np.linalg.norm(template[ids,None]-template[controls],axis=2)/radius
    basis = np.exp(-.5*dist**2)*ramp(dist, 3., 2.)
    basis *= (support[ids]/np.maximum(1.,basis.sum(1)))[:,None]
    mats, goals = [], []
    for ix, cam, points, observed, trust in tracks.values():
        jac = cam.jacobian(points, normalized=True)
        b = basis[np.searchsorted(ids,ix)]
        mat = np.einsum('ij,ikl->iklj',b,jac)
        mats.append((mat*trust[:,None,None,None]).reshape(-1,3*len(controls)))
        goals.append(((observed-cam.project(points))/cam.scale*trust[:,None]).ravel())
    A, target = np.vstack(mats), np.concatenate(goals)
    coeff = np.linalg.solve(A.T@A + .12*np.eye(A.shape[1]), A.T@target)
    delta = np.zeros_like(template)
    delta[ids] = basis@coeff.reshape(3,-1).T
    if len(tracks)==1:
        axis = tracks[0][1].R[2]
        delta[ids] -= (delta[ids]@axis)[:,None]*axis
    return delta


def _errors(tracks, delta):
    result = {}
    for slot,(ix, cam, points, observed, trust) in tracks.items():
        gap = (cam.project(points+delta[ix])-observed)/cam.scale
        result[str(slot)] = float(np.average(np.linalg.norm(gap,axis=1),weights=trust))
    return result


def _safe_delta(before, shift, tri, allowed, origin, dtype):
    """Restrict any contact repair to this same feature and check stored precision."""
    from face_auto import normals, dot
    active = np.flatnonzero(allowed)
    zeros = np.zeros_like(shift)
    if not len(active) or not np.isfinite(shift).all():
        return zeros,0
    gain = np.ones(len(active))
    patch = tri[allowed[tri].any(1)]
    n = normals(before,patch)
    area2 = np.maximum(dot(n,n),1.e-12)
    for step in range(7):
        trial = before.copy()
        target = before[active] + shift[active]*gain[:,None]
        stored = ((target+origin)*.001).astype(dtype).astype(float)*1000.-origin
        trial[active] = stored
        new = normals(trial,patch)
        ratio = dot(n,new)/area2
        bad = patch[(ratio<.55)|(ratio>1.70)|(dot(new,new)>3.24*area2)]
        folds = _new_folds(before,trial,tri,allowed)
        hits = _new_contacts(before,trial,tri,allowed)
        if not len(bad) and not len(folds) and not len(hits):
            return trial-before,step
        # Pin the contacting vertices; soften only inward from this new boundary.
        conflict = np.unique(np.r_[bad.ravel(),tri[folds].ravel(),tri[hits].ravel()])
        dist = cKDTree(before[conflict]).query(before[active])[0]
        gain *= ramp(dist,0.,2.)
    return zeros,7


def _proposals(name, template, weights, tracks):
    # Frontal detail usually has many more reliable samples than a profile.
    # If this solution harms a view, try equal view influence without boosting
    # any weak view by more than 3x. The original errors still decide acceptance.
    limit = .7
    def proposal(rows):
        delta = _residual_field(name,template,weights,rows)
        delta[weights==0.] = 0.
        peak = np.linalg.norm(delta,axis=1).max()
        return delta * min(1.,limit/max(float(peak),1.e-9))

    primary = proposal(tracks)
    yield primary, 1., 'measured'
    balanced = None
    if len(tracks)>1:
        target = np.linalg.norm(tracks[0][-1])
        rows = {}
        for slot, (ix, cam, points, obs, trust) in tracks.items():
            factor = min(3., target/max(1.e-8,np.linalg.norm(trust)))
            rows[slot] = ix, cam, points, obs, trust*factor
        balanced = proposal(rows)
        yield balanced, 1., 'balanced'
    for gain in (.5,.25):
        yield primary, gain, 'measured'
        if balanced is not None:
            yield balanced, gain, 'balanced'


def refine_features(head, coords, origin, *, fraction=1., only=None):
    """Input and output are GNM head-order metres; body coordinates keep their origin."""
    report = dict(regions={}, alarFit={}, outsideMaxMm=0.)
    strength = float(head.percent)/100.*fraction
    if strength<=0. or 0 not in getattr(head,'photo_cameras',{}):
        return coords,report
    ref,groups,tri,_ = head.surface
    template = ref.astype(float)*1000.
    xyz = coords.astype(float)*1000.-origin
    skin = tri[groups['skin'][tri].all(1)]
    ids = indices()
    supports_by_name = supports(template,groups,tri)
    samples = _evidence(head,xyz,ids,skin)
    from lip_fit import PARTS as lip_parts, refine as refine_lips, refine_profile
    from lip_curve import fit_arc
    from nose_fit import PARTS as nose_parts, refine as refine_nose
    parts = {'lips':lip_parts,'nose':nose_parts}
    from eyelid_fit import part_names, refine as refine_lids
    for eye in ('leftEye','rightEye'):
        parts[eye] = tuple(part_names(eye).values())
    output = coords.copy()
    union = np.zeros(len(coords),bool)
    for name, weight in supports_by_name.items():
        if only is not None and name not in only:
            if not any(part in only for part in parts.get(name,())):
                continue
        allowed = weight>0.
        info = dict(applied=False,allowed=int(allowed.sum()),outsideMaxMm=0.)
        report['regions'][name] = info
        tracks = _tracks(weight,ids,template,samples,min_front=2 if name in parts else 4)
        if 0 not in tracks:
            info['reason']='insufficient-visible-tracks'
            continue
        info['tracks'] = {str(s):len(t[0]) for s,t in tracks.items()}
        if name=='lips':
            move,report['regions'][name] = refine_lips(
                xyz,template,groups,tri,weight,tracks,origin,coords.dtype,strength,only)
            lip_info = report['regions'][name]
            if lip_info['applied']:
                move = refine_profile(head, xyz, move, template, groups, tri, weight,
                                      ids, origin, coords.dtype, strength, lip_info)
                move = fit_arc(head, xyz, move, template, groups, tri, weight, ids,
                               origin, coords.dtype, strength, lip_info)
            if move[~allowed].any():
                raise ValueError('입술 보정 영역 밖의 정점이 변경되었습니다.')
            changed = np.any(move!=0.,axis=1)
            output[changed] = (xyz[changed]+move[changed]+origin)*.001
            union |= changed
            continue
        if name=='nose':
            move,details = refine_nose(head,xyz,template,groups,tri,weight,ids,
                                       tracks,origin,coords.dtype,strength,only)
            if not np.isfinite(move).all() or move[~allowed].any():
                raise ValueError('코 세부 보정 영역과 정점을 확인해 주세요.')
            report['regions'][name] = details
            report['alarFit'] = details.get('alarFit',{})
            changed = np.any(move!=0.,axis=1)
            output[changed] = (xyz[changed]+move[changed]+origin)*.001
            union |= changed
            continue
        # Register the orbit first. An explicit single-part fit starts
        # with the given frozen surface, with no shared eye displacement.
        initial = np.zeros_like(xyz)
        before = _errors(tracks,initial)
        info['beforeMm'] = before
        if only is None or name in only:
            for delta, gain, policy in _proposals(name,template,weight,tracks):
                change = delta*(gain*strength)
                if not np.isfinite(change).all() or np.linalg.norm(change,axis=1).max()<.001:
                    continue
                trial, passes = _safe_delta(xyz,change,tri,allowed,origin,coords.dtype)
                after = _errors(tracks,trial)
                if after['0']>=before['0'] or any(after[s]>before[s] for s in before):
                    continue
                initial = trial
                info.update(guardPasses=passes,gain=gain,policy=policy)
                break
        info['registeredMm'] = _errors(tracks,initial)
        move,info['parts'] = refine_lids(name,xyz,initial,template,groups,tri,weight,tracks,
                                        origin,coords.dtype,strength,only)
        if not np.isfinite(move).all() or move[~allowed].any():
            raise ValueError('눈꺼풀 보정 영역 밖의 정점이 변경되었습니다.')
        changed = np.any(move!=0.,axis=1)
        if not changed.any():
            info['reason']='contact-or-reprojection-guard'
            continue
        output[changed]=(xyz[changed]+move[changed]+origin)*.001
        union |= changed
        info.update(applied=True,afterMm=_errors(tracks,move),moved=int(changed.sum()),
                    maxMm=float(np.linalg.norm(move[changed],axis=1).max()),
                    refinement='independent-lids-and-canthus')

    report['outsideMaxMm'] = float(np.linalg.norm(
        coords[~union].astype(float)-output[~union],axis=1).max(initial=0.)*1000.)
    if not np.array_equal(coords[~union],output[~union]):
        raise ValueError('얼굴 세부 보정 범위를 확인해 주세요.')
    return output,report
