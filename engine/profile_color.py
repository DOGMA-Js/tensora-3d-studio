"""Local photo selection for the GNM head. Geometry is held fixed."""
import cv2
import numpy as np
from body_views import ramp


def soften_lobe_shadow(image, ear_points, scale):
    """Gently attenuate cast light loss below the lobe, retaining contact."""
    if len(ear_points) < 3 or not np.isfinite(ear_points).all() or scale < .5:
        return image
    h, w = image.shape[:2]
    left = ear_points[:, 0].min()
    right, bottom = ear_points.max(0)
    x0 = max(0, int(left-6*scale))
    x1 = min(w, int(right+6*scale)+1)
    y0 = max(0, int(bottom-13*scale))
    y1 = min(h, int(bottom+19*scale)+1)
    if min(x1-x0, y1-y0) < 10 or bottom+13*scale >= h:
        return image
    # Measure distance outside the projected ear. The photograph itself
    # supplies the reference tone from skin below the shadow in each column.
    edge = np.zeros((y1-y0, x1-x0), np.uint8)
    hull = cv2.convexHull(np.rint(ear_points - [x0, y0]).astype(np.int32))
    cv2.fillConvexPoly(edge, hull, 1)
    dist = cv2.distanceTransform(1-edge, cv2.DIST_L2, 5) / scale
    rows = (np.arange(y0, y1)[:, None]-bottom)/scale
    roi = image[y0:y1, x0:x1].astype('f')
    light = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    base = cv2.GaussianBlur(light, (0, 0), max(.7, scale*1.1))
    baseline_rows = (rows[:, 0] > 9.) & (rows[:, 0] < 13.)
    if not baseline_rows.any():
        return image
    floor = np.median(base[baseline_rows], axis=0)
    deficit = np.clip((floor-base) / np.maximum(floor, 1.), 0., .48)
    blend = (ramp(dist, .50, 2.5) * ramp(dist, 10., 4.)
             * ramp(rows, -10., -3.) * ramp(rows, 11., 5.))
    gain = 1. + .21 * blend * deficit
    result = image.copy()
    result[y0:y1, x0:x1] = np.rint(roi * gain[:, :, None]).clip(0, 255).astype('uint8')
    return result


def _retain_grain(camera, coefficient, scale):
    """Offset the attenuation from the two bilinear sampling passes.

    Only enhance measured, low-amplitude luma variations near reliable
    profile samples. Reject high-contrast contours to avoid ringing.
    """
    image, points, weight = camera
    h, w = image.shape[:2]
    selected = ((coefficient > .05) & (points >= 0).all(1)
                & (points < [w-1, h-1]).all(1))
    if not selected.any():
        return camera
    factor = max(w, h) / 256.
    mask = np.zeros((int(np.ceil(h/factor)), int(np.ceil(w/factor))), np.float32)
    x, y = (points[selected] / factor).astype(int).T
    np.maximum.at(mask, (y, x), coefficient[selected])
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    mask = cv2.resize(cv2.GaussianBlur(mask, (0, 0), 1.6), (w, h))
    lum = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype('f')
    detail = lum - cv2.GaussianBlur(lum, (0, 0), np.clip(scale*.35, .7, 1.5))
    strength = mask * ramp(abs(detail), 14., 6.) * .62
    enhanced = np.rint(image + (strength * detail)[:, :, None]).clip(0, 255)
    return enhanced.astype(np.uint8), points, weight


def refine_sources(head, weights, normals, visibility, temples):
    """Use only calibrated, unoccluded pixels of each matching profile."""
    cameras = getattr(head, 'photo_cameras', {})
    if 0 not in cameras:
        return {}
    template, groups, _, _ = head.surface
    x, y, z = template.T * 1000.
    front = np.clip(normals @ cameras[0].R[2], 0., 1.)
    stats = {}
    head.lobe_source = np.zeros_like(front)
    for slot, sign in ((2, 1), (6, -1)):
        if slot not in cameras or slot not in visibility:
            continue
        col = slot // 2
        lateral = np.clip(normals @ cameras[slot].R[2], 0., 1.)
        valid = visibility[slot] * head.ear_valid[col - 1] * (sign*x > 0)
        quality = front * head.front_visibility
        # The chin casts over the neck in front, yet the same surface is
        # often unobstructed in profile. Restore detail after the jaw fade
        # only on the near, visible side, with a soft falloff at the throat.
        jaw_band = (groups['skin_exterior'] * ramp(y, 153., 177.) * ramp(y, 236., 212.)
                    * ramp(z, 16., 43.) * ramp(sign*x, 12., 33.))
        jaw = (jaw_band * valid * ramp(lateral, .20, .51)
               * ramp(quality, .72, .31))
        # The convex ear exclusion mask also covers visible skin below
        # the lobe. Both copies of the UV seam must use the same exposure
        # and source coefficient, including in the combined body export.
        lobe = np.zeros_like(front)
        if head.detail:
            local = (ramp(y, 214., 232.) * ramp(y, 269., 251.)
                     * ramp(z, -16., 4.) * ramp(z, 55., 37.) * ramp(sign*x, 40., 58.))
            lobe = local * valid * ramp(lateral, .16, .58) * groups['skin_exterior']
            head.lobe_source += lobe
        # Outside the ear, the upper rim and its cast shadow are often
        # missing from the side atlas, while the rear camera still sees
        # the ear itself. Use the same local lateral image up to this seam.
        if head.detail and hasattr(head, 'ear_border'):
            pinna = groups['ears'] & (sign*x > 0)
            if pinna.sum() >= 12:
                uv = head.cameras[col][1]
                from scipy.spatial import cKDTree
                dist = cKDTree(uv[pinna]).query(uv)[0] / cameras[slot].scale
                edge = (ramp(dist, 13., 5.) * valid * ramp(lateral, .15, .43) * ramp(quality, .42, .06)
                        * groups['skin_exterior'] * ~groups['ears'])
                head.lobe_source += (1.-head.lobe_source)*edge
                lobe = np.maximum(lobe, edge)
        blend = np.maximum(jaw, lobe * ~groups['ears'])
        weights *= 1. - blend[:, None]
        weights[:, col] += blend
        confidence = np.maximum(blend, temples[slot])
        head.cameras[col] = _retain_grain(head.cameras[col], confidence, cameras[slot].scale)
        stats[str(slot)] = dict(jawVertices=int((jaw > .5).sum()),
                                lobeVertices=int((lobe > .5).sum()),
                                templeVertices=int((temples[slot] > .5).sum()))
    return stats


def select_temples(head, weights, normals, visibility, protected):
    """Keep a clear lateral hairline from getting mixed with grazing front pixels."""
    cameras = getattr(head, 'photo_cameras', {})
    selected = {}
    if 0 not in cameras:
        return selected
    template, groups, _, _ = head.surface
    x, y, z = template.T * 1000.
    front = np.clip(normals @ cameras[0].R[2], 0., 1.)
    skin = groups['skin_exterior'] & ~groups['ears'] & ~protected
    band = (skin * ramp(y, 277., 300.) * ramp(y, 347., 326.) *
            ramp(z, 22., 46.) * ramp(z, 97., 78.))
    for slot, sign in ((2, 1), (6, -1)):
        if slot not in cameras or slot not in visibility:
            continue
        col = slot // 2
        lateral = normals @ cameras[slot].R[2]
        visible = visibility[slot] * head.ear_valid[col - 1]
        strength = (band * visible * ramp(sign*x, 45., 62.)
                    * ramp(lateral, .79, .95) * ramp(front, .45, .24))
        weights *= 1. - strength[:, None]
        weights[:, col] += strength
        selected[slot] = strength
    return selected


def append_crown_detail(head, native, attributes, images):
    """Carry only fine rear scalp texture onto the unobserved top of the head."""
    from body import normals
    cameras = getattr(head, 'photo_cameras', {})
    if not all(slot in cameras for slot in (0, 2, 4, 6)):
        return
    template, groups, faces, _ = head.surface
    surface = head.active_vertices.astype(float)*1000.
    normal = normals(surface, faces)
    facing = np.maximum.reduce([normal @ cameras[s].R[2] for s in (0, 2, 4, 6)])
    amount = (groups['skin_exterior'] * ramp(template[:, 1], .373, .396) *
              ramp(facing, .50, .23))
    if not np.any(amount > .01):
        return

    # A top-facing texel has no reliable colour sample in any horizontal
    # camera. Keep the interpolated colour and transport just the small-scale
    # luminance residual in a continuous tangent plane across the UV seams.
    camera = cameras[4]
    rgb, mask = head._aux_fits[4][1]
    donor = np.argmin(np.linalg.norm(template-[0., .357, -.060], axis=1))
    centre = camera.project(surface[donor:donor+1])[0]
    top = np.argmax(template[:, 1])
    points = centre - (surface[:, [0, 2]]-surface[top, [0, 2]])*(.88*camera.scale)
    scale = np.clip(camera.scale*.52, .8, 4.)
    pad = int(np.ceil(4.*scale))+2
    use = points[amount > 0.]
    lo = np.maximum(0, np.floor(use.min(0)).astype(int)-pad)
    hi = np.minimum(rgb.shape[1::-1], np.ceil(use.max(0)).astype(int)+pad)
    if np.any(hi-lo < 2*pad):
        return
    crop = np.s_[lo[1]:hi[1], lo[0]:hi[0]]
    gray = cv2.cvtColor(rgb[crop], cv2.COLOR_RGB2GRAY).astype('f')
    detail = gray-cv2.GaussianBlur(gray, (0, 0), scale)
    valid = cv2.distanceTransform(mask[crop].astype(np.uint8), cv2.DIST_L2, 5)
    detail *= ramp(valid, scale*2., scale*4.)
    detail = np.clip(detail, -19., 19.)
    strength = amount*.80
    attributes.append(np.column_stack((points-lo, strength))[native].astype('f'))
    images.append(cv2.cvtColor(detail, cv2.COLOR_GRAY2BGR))
    head.coverage['crownDetailVertices'] = int((strength > .01).sum())
