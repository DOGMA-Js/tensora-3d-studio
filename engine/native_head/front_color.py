"""Front-photo residuals on directly visible GNM skin, in native atlas space."""
import numpy as np
from scipy.sparse import csr_matrix

from t_face import ramp


def _linear(rgb):
    c = np.asarray(rgb, dtype=np.float32)/255.
    return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)


def _encode(linear):
    c = np.clip(linear, 0., 1.)
    return 255.*np.where(c <= .0031308, 12.92*c, 1.055*c**(1./2.4)-.055)


def _protect_profiles(base, candidate, profiles):
    """Keep a front edit only to the degree that it respects visible profiles."""
    retain = np.ones(len(base), np.float32)
    source, revised = _linear(base), _linear(candidate)
    luma = np.array([.0722, .7152, .2126], dtype=np.float32)
    for matrix, target, confidence, fixed in profiles:
        if not matrix.shape[0]:
            continue
        a = matrix.astype(np.float32, copy=False)
        initial, after = _encode(a@source+fixed), _encode(a@revised+fixed)
        # Compare the actual exposure of this profile before and after editing.
        # A harmful displacement is discounted in proportion to the fraction
        # of the edit that increases the measured absolute error.
        harm = (abs(after-target)-abs(initial-target)).sum(1)
        motion = abs(after-initial).sum(1)
        brightness = abs((after-target)@luma)-abs((initial-target)@luma)
        light_risk = brightness/np.maximum(abs((after-initial)@luma), .25)
        risk = np.clip(np.maximum(harm/np.maximum(motion, .5), light_risk), 0., 1.)*confidence
        mass = a.sum(0).A1
        conflict = (a.T@risk)/np.maximum(mass, .03)
        np.minimum(retain, 1.-conflict, out=retain)
    return np.rint(base+retain[:, None]*(candidate.astype('f')-base)).clip(0, 255).astype(np.uint8)


def fit_visible(base, rays, target, confidence, *, profiles=(), iterations=3):
    """Undo part of bilinear filtering using only measured, frontmost rays.

    The adjoint splats each residual through exactly the same four texels that
    produced it. Normalize by ALL incident mass so a tiny or rejected sample
    cannot take ownership of a grazing texel. Unseen texels remain unchanged.
    """
    keep = np.asarray(confidence, dtype=np.float32).clip(0., 1.)
    info = dict(applied=False, rays=int(len(keep)), changedTexels=0)
    if not len(keep) or not np.any(keep > .001):
        return base, dict(info, reason='no-supported-rays')
    a = rays.astype(np.float32, copy=False)
    mass = a.sum(0).A1
    gain = (a.T@keep)/np.maximum(mass, .1)
    live = gain > .001
    if not live.any():
        return base, dict(info, reason='insufficient-coverage')
    current = _linear(base)
    goal = np.asarray(target, dtype=np.float32).clip(0., 255.)
    desired = _linear(goal)
    initial = a@current
    # Damped normalized back-projection is stable even when many source
    # pixels share a texel. Apply visibility once after solving the residual.
    inv = 1./np.maximum((a.T@keep), .1)
    colour = current.copy()
    predicted = initial
    for _ in range(iterations):
        residual = (desired-predicted)*keep[:, None]
        colour += .90*inv[:, None]*(a.T@residual)
        np.clip(colour, 0., 1., out=colour)
        predicted = a@colour
    candidate = np.asarray(base, dtype=np.uint8).copy()
    corrected = _encode(colour[live])
    candidate[live] = np.rint(base[live]+gain[live,None]*(corrected-base[live])).clip(0, 255)
    if profiles:
        before_protection = candidate
        candidate = _protect_profiles(base, candidate, profiles)
        info['profileProtectedTexels'] = int((candidate != before_protection).any(1).sum())
    def score(prediction):
        difference = np.mean(abs(_encode(prediction)-goal), axis=1)
        return float(np.average(difference, weights=keep))
    before, after = score(initial), score(a@_linear(candidate))
    info.update(beforeMae=round(before, 4), afterMae=round(after, 4))
    if not np.isfinite(after) or after >= before:
        return base, dict(info, reason='no-photometric-gain')
    changed = np.any(candidate != base, axis=1)
    return candidate, dict(info, applied=True, changedTexels=int(changed.sum()))


def _profile_rays(head, uv, faces, domain, lookup, atlas):
    from body import normals
    from expression_fit import photo_vertices
    from nostril_texture import _project, _footprint, _samples
    cameras = head.photo_cameras
    template, _, triangles, _ = head.surface
    for slot in (2, 6):
        camera = cameras.get(slot)
        if camera is None or slot not in head.profiles:
            continue
        xyz = photo_vertices(head, head.active_vertices.astype(float)*1000., slot)
        facing = normals(xyz, triangles)@camera.R[2]
        near = (template[:, 0] > 0.) == (slot == 2)
        support = domain*near*ramp(facing, .0, .27)
        cached = getattr(head, '_photo_images', ())
        img = cached[slot//2] if len(cached)>slot//2 else head.profiles[slot][0][:, :, ::-1]
        hit = _project(camera, xyz, faces, uv, support, img)
        if hit is None:
            continue
        coords, rgb, trust = hit
        h, w = atlas.shape[:2]
        safe = ((coords >= 0.).all(1) & (coords < [w-1, h-1]).all(1))
        cells, weights = _footprint(coords[safe], w)
        matrix = _samples(lookup, (cells, weights))
        valid = matrix.sum(1).A1 > .001
        if valid.any():
            # Low-resolution front photos may cover only a fraction of a
            # profile's filter footprint. Include its fixed neighbours.
            pixels = atlas.reshape(-1, 3)
            a = matrix[valid].astype('f')
            full = np.einsum('ij,ijk->ik', weights[valid].astype('f'), _linear(pixels[cells[valid]]))
            fixed = full - a@_linear(pixels[lookup])
            yield a, rgb[safe][valid], trust[safe][valid], fixed


def bake_front(head, atlas, uv, faces):
    """Recover measured facial detail without cancelling Studio's profile lighting."""
    from body import normals
    from expression_fit import photo_vertices
    from nostril_texture import _project, _footprint
    camera = getattr(head, 'photo_cameras', {}).get(0)
    if camera is None:
        head.coverage['frontTexture'] = dict(applied=False, reason='no-front-camera')
        return
    template, groups, triangles, margin = head.surface
    xyz = photo_vertices(head, head.active_vertices.astype(float)*1000., 0)
    facing = normals(xyz, triangles) @ camera.R[2]
    # Stay off the nostril chart, oral/eye interiors, ear tiles and neck seam.
    domain = ((groups['hockey_mask'] | groups['forehead_region']) & groups['skin_exterior']
              & ~groups['ears'] & ~groups['nose_region']
              & ~groups['upper_lip'] & ~groups['lower_lip'])
    strength = domain*ramp(facing, .28, .68)*ramp(margin, 2., 8.)
    # The exported scalar is subtracted by Studio when viewed frontally.
    # Preserve this side-only luminance field, including its interpolation.
    lighting = getattr(head, 'profile_luma', np.zeros(len(template)))*255.
    attr = np.dstack((uv, lighting[faces]))
    hit = _project(camera, xyz, faces, attr, strength, head.front)
    if hit is None:
        head.coverage['frontTexture'] = dict(applied=False, reason='no-visible-skin')
        return
    coords, samples, support = hit
    h, w = atlas.shape[:2]
    use = ((coords[:, :2] >= 0.).all(1) & (coords[:, :2] < [w-1, h-1]).all(1)
           & (support > .02))
    cells, weights = _footprint(coords[use, :2], w)
    lookup, columns = np.unique(cells.ravel(), return_inverse=True)
    matrix = csr_matrix((weights.ravel().astype('f'), columns, np.arange(0, cells.size+1, 4)),
                        shape=(len(cells), len(lookup)))
    pixels = atlas.reshape(-1, 3)
    target = samples[use].astype('f') + coords[use, 2:3].astype('f')
    profiles = _profile_rays(head, uv, faces, strength>.001, lookup, atlas) if len(lookup) else ()
    result, report = fit_visible(pixels[lookup], matrix, target, support[use], profiles=profiles)
    if report['applied']:
        pixels[lookup] = result
    head.coverage['frontTexture'] = report
