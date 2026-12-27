"""Refine the visible jaw arc of a posed body without moving the throat."""
import numpy as np
from scipy.spatial import cKDTree
from photo_contours import boundary, outline
from t_face import ramp


def refine_arc(points, template, groups, tri, skull, cameras, masks):
    sides = [s for s in (2,6) if s in cameras and s in masks]
    if not sides:
        return points, dict(applied=False, reason='missing-profile')
    x,y,z = template.T
    gate = skull * ramp(y,223.,210.) * ramp(abs(x),48.,18.) * ramp(z,64.,85.)
    gate *= groups['skin_exterior'] & ~groups['lower_lip'] & ~groups['upper_lip']
    ids = np.flatnonzero(gate>0.)
    if len(ids)<15:
        return points, dict(applied=False, reason='missing-jaw')
    ref = {}
    for s in sides:
        curve = outline(masks[s])
        if len(curve)>50:
            ref[s] = cKDTree(curve)
    if not ref:
        return points, dict(applied=False,reason='missing-contour')
    skin = tri[groups['skin'][tri].all(1)]
    # One smooth sagittal displacement field serves both profiles. Never
    # change the frontal jaw width or allow the neck to drive this solve.
    yz = template[ids,1:]
    centers = np.unique(np.round(yz/6.),axis=0)*6.
    basis = np.exp(-.5*(((yz[:,None]-centers)/6.5)**2).sum(2))
    basis *= (gate[ids]/np.maximum(basis.sum(1),1.))[:,None]
    def measure(v):
        blocks, rhs, errors = [], [], {}
        for s,tree in ref.items():
            cam = cameras[s]
            p = cam.project(v)
            shell = boundary(p,skin,masks[s].shape)
            if len(shell)<30:
                continue
            dist = cKDTree(shell).query(p[ids])[0]/cam.scale
            pick = (dist<max(.65,1.35/cam.scale)) & (gate[ids]>.12)
            k = ids[pick]
            if len(k)<6:
                continue
            d,j = tree.query(p[k])
            gap = (tree.data[j]-p[k])/cam.scale
            err = d/cam.scale
            errors[s] = float(np.minimum(err,6.).mean())
            w = np.sqrt(ramp(err,8.,3.) * gate[k] / (1.+(err/3.)**2))
            jac = cam.jacobian(v[k],normalized=True)[:,:,1:]
            for i in range(2):
                blocks.append(np.hstack([basis[pick]*(w*jac[:,i,a])[:,None] for a in range(2)]))
                rhs.append(w*gap[:,i])
        return blocks, rhs, errors
    blocks,rhs,old = measure(points)
    if not old:
        return points,dict(applied=False,reason='no-visible-arc')
    result = points.copy()
    best = old
    for it in range(2):
        mat = np.vstack(blocks)
        coef = np.linalg.solve(mat.T@mat + .105*np.eye(mat.shape[1]),mat.T@np.concatenate(rhs))
        step = basis@coef.reshape(2,-1).T
        trial = result.copy()
        trial[ids,1:] += step * min(.86, 2./max(np.linalg.norm(step,axis=1).max(),1.e-9))
        blocks,rhs,new = measure(trial)
        if (new.keys()!=best.keys() or any(new[s]>best[s]+.08 for s in best)
                or sum(new.values())>=sum(best.values())-.015*len(best)):
            break
        best = new
        result = trial
    delta = np.linalg.norm(result-points,axis=1)
    return result,dict(applied=bool(delta.max()>0.),peakMm=float(delta.max()),
                       beforeMm=old,afterMm=best)


def jaw_mask(rgb, coarse):
    """Refine the conservative foreground border at the local colour transition.

    A broad mask is appropriate for camera registration. At the jaw even
    one blurred, nearly-background pixel moves the perceived silhouette.
    Look only within the validated component. Keep the original mask where
    low contrast or noise makes the unfiltered transition unreliable.
    """
    import cv2
    h,w = coarse.shape
    top = rgb[:max(1, h//100)].reshape(-1,3).astype('f')
    bg = np.median(top, axis=0)
    noise = np.percentile(np.max(abs(top-bg), axis=1), 90)
    contrast = np.max(abs(rgb.astype('f')-bg), axis=2)
    diameter = max(5, min(13, round(h/180.) | 1))
    nearby = cv2.dilate(contrast, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (diameter,diameter)))
    band = cv2.distanceTransform(coarse.astype('uint8'),cv2.DIST_L2,5) <= max(2., h/400.)
    threshold = np.maximum(3.*noise+2., .42*nearby)
    keep = (contrast>=threshold) | (nearby<max(20.,6.*noise)) | ~band
    return coarse.astype(bool) & keep
