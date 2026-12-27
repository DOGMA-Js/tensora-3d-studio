"""Estimate a low-frequency luminance residual from each registered profile."""
import cv2
import numpy as np
from body_views import ramp


def _soft_luma(image, points, scale):
    # Average before differencing so a small parallax error cannot duplicate
    # freckles, pores or fine facial hair in the correction.
    y = cv2.transform(image, np.array([[.0722, .7152, .2126]], np.float32)).astype('f')
    y = cv2.GaussianBlur(y, (0, 0), np.clip(1.25*scale, 1., 18.))
    return cv2.remap(y, points[:, None].astype('f'), None, cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)[:, 0].astype(float)


def match_profiles(head, weights, fill, active, normals, visibility, ear_distance):
    from scipy.spatial import cKDTree
    template, groups, _, _ = head.surface
    cameras = getattr(head, 'photo_cameras', {})
    head.profile_luma = np.zeros(len(template), dtype=np.float32)
    if 0 not in cameras or not visibility:
        return {}
    t = template.astype(float)*1000.
    x, y, z = t.T
    protected = np.logical_or.reduce([groups[k] for k in (
        'nose_region', 'upper_lip', 'lower_lip', 'left_orbital_region',
        'right_orbital_region', 'left_brow_region', 'right_brow_region', 'middle_brow_region')])
    area = active & groups['skin_exterior'] & ~protected & ~groups['ears']
    if not protected.any() or not area.any():
        return {}
    distance = cKDTree(t[protected]).query(t)[0]
    area_weight = (area*ramp(distance, .6, 5.)*ramp(ear_distance, 3., 12.)
                   * ramp(y, 158., 185.)*ramp(y, 404., 362.)*ramp(z, -18., 15.))
    facing = np.maximum(0., normals @ cameras[0].R[2])
    # The fill also carries the original interpolation below the jaw.
    value = fill @ np.array([.0722, .7152, .2126])
    for col, (image, points, _) in enumerate(head.cameras):
        if np.any(weights[:, col] > 0.):
            cam = cameras.get(col*2, cameras[0])
            value += weights[:, col]*_soft_luma(image, points, cam.scale)
    # Equal vertex weights over-represent densely sampled regions. Integrate
    # the remaining low-frequency error by projected skin area instead.
    skin = groups['skin']
    triangles = head.surface[2]
    triangles = triangles[skin[triangles].all(1)]
    a, b, c = head.active_vertices[triangles].astype(float).transpose(1, 0, 2)
    face_area = np.linalg.norm(np.cross(b-a, c-a), axis=1)
    area3d = np.bincount(triangles.ravel(), weights=np.repeat(face_area/6., 3),
                         minlength=len(template))
    stats = {}
    for slot, sign in ((2, 1.), (6, -1.)):
        if slot not in cameras or slot not in visibility:
            continue
        camera = cameras[slot]
        lateral = np.clip(normals @ camera.R[2], 0., 1.)
        valid = visibility[slot]*head.ear_valid[slot//2-1]
        # Balance by view angle, independently of the high-frequency source
        # selected for the albedo. Never move a profile shadow onto the midline.
        ratio = lateral/np.maximum(lateral+facing, 1.e-8)
        gain = (area_weight*ramp(sign*x, 6., 24.)*ramp(lateral, .18, .48)
                *ramp(ratio, .24, .49)*ramp(valid, .15, .85))
        take = np.flatnonzero(gain > .001)
        if len(take) < 12:
            continue
        image = head._photo_images[slot//2]
        profile = _soft_luma(image, head.cameras[slot//2][1][take], camera.scale)
        residual = profile-value[take]
        # Use neighbouring skin to suppress registration outliers around
        # eyelashes, shadows, and silhouetted edges without changing hue.
        tree = cKDTree(t[take])
        kernel = tree.sparse_distance_matrix(tree, 12., output_type='coo_matrix')
        kernel.data = np.exp(-.5*(kernel.data/4.)**2)
        kernel = kernel.tocsr()
        trust = (ramp(abs(residual), 55., 28.)*ramp(profile, 8., 26.)*
                 ramp(profile, 253., 234.)*ramp(value[take], 8., 25.))
        mass = kernel@trust
        average = (kernel@(trust*residual))/np.maximum(mass, 1.e-8)
        safe = ramp(mass/np.maximum(kernel.sum(1).A1, 1.e-8), .12, .60)
        shift = gain[take]*safe*np.clip(average, -35., 35.)
        measure = area3d[take]*lateral[take]*trust*safe*gain[take]
        denom = measure @ (shift*shift)
        # A single bounded coefficient per photograph restores contrast lost
        # to spatial averaging. No adjustments depend on the person's name.
        contrast = 1.
        if denom > 1.e-9:
            mean = (measure @ residual)/measure.sum()
            spread = np.sqrt((measure @ ((residual-mean)**2))/measure.sum())
            # A spatially uniform offset has no lost contrast to recover.
            estimate = np.clip((measure @ (residual*shift))/denom, .95, 1.1)
            contrast += float(ramp(spread, .25, 2.))*(estimate-1.)
        shift = np.clip(shift*contrast, -35., 35.)
        fill[take] += shift[:, None]
        # The file carries the corrected side colours. Store only the scalar
        # change so Studio can recover the original front illumination.
        head.profile_luma[take] = shift/255.
        stats[str(slot)] = dict(vertices=int(len(take)), contrast=round(contrast, 4),
                                meanDelta=round(float(np.mean(shift)), 4))
    # Soften only the light field across the outer brow/temple boundary.
    # Retain source weights and the true frontal eye material.
    orbit = groups['left_orbital_region'] | groups['right_orbital_region']
    brow = groups['left_brow_region'] | groups['right_brow_region']
    patch = active & groups['skin_exterior'] & (np.abs(x)>24.) & (y>255.) & (y<372.)
    if np.any(orbit | brow) and patch.any():
        edge = cKDTree(t[orbit | brow]).query(t)[0]
        edge[orbit | brow] = -cKDTree(t[area]).query(t[orbit | brow])[0]
        amount = (ramp(np.abs(x), 30., 46.) * ramp(y, 274., 298.) *
                  ramp(y, 358., 335.) * ramp(np.abs(edge), 20., 10.))
        selected = np.flatnonzero(patch & (amount>0.))
        if len(selected):
            src = np.flatnonzero(patch)
            mat = cKDTree(t[selected]).sparse_distance_matrix(cKDTree(t[src]), 22., output_type='coo_matrix')
            mat.data = np.exp(-.5*(mat.data/7.)**2)*area3d[src[mat.col]]
            mat = mat.tocsr()
            initial = head.profile_luma*255.
            soft = (mat@initial[src])/np.maximum(mat.sum(1).A1,1.e-12)
            correction = (soft-initial[selected])*amount[selected]
            fill[selected] += correction[:, None]
            head.profile_luma[selected] += correction/255.
    return stats
