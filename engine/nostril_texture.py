"""Depth-aware texture reconstruction on the GNM nose surface."""
import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import spsolve

from t_face import ramp
from nostril_fit import nasal_region
from front_color import fit_visible

_LUMA = np.array([.0722, .7152, .2126])  # BGR


def _project(camera, xyz, faces, uv, region, image, sampling=1, *, sample_photo=False):
    """Return visible chart coordinates in a small crop with a full skin depth test."""
    selected = region > .001
    if not selected.any():
        return None
    points = camera.project(xyz)
    height, width = image.shape[:2]
    lo = np.maximum(np.floor(points[selected].min(0)).astype(int)-2, 0)
    hi = np.minimum(np.ceil(points[selected].max(0)).astype(int)+3, [width, height])
    if np.any(hi <= lo):
        return None
    w, h = (hi-lo)*sampling
    if w*h > 2_000_000:
        return None
    screen = (points[faces]-lo+.5)*sampling-.5
    lower = np.maximum(np.ceil(screen.min(1)).astype(int), 0)
    upper = np.minimum(np.floor(screen.max(1)).astype(int), [w-1, h-1])
    a, b, c = screen.transpose(1, 0, 2)
    ab, ac = b-a, c-a
    det = ab[:, 0]*ac[:, 1]-ab[:, 1]*ac[:, 0]
    sizes = np.maximum(0, upper-lower+1)
    counts = sizes.prod(1) * (det < -1.e-9)
    end = counts.cumsum()
    start = end-counts
    hit = np.full(w*h, -1, int)
    nearest = np.full(w*h, -np.inf)
    bary = np.zeros((w*h, 3))
    depth = (xyz-camera.anchor) @ camera.R[2]
    inv = 1./np.clip(1.-depth*camera.inv_dist, .35, 2.5)
    for offset in range(0, int(end[-1]), 100_000):
        index = np.arange(offset, min(offset+100_000, end[-1]))
        tri = np.searchsorted(end, index, side='right')
        y, x = np.divmod(index-start[tri], sizes[tri, 0])
        x += lower[tri, 0]
        y += lower[tri, 1]
        dx, dy = x-a[tri, 0], y-a[tri, 1]
        u = (dx*ac[tri, 1]-dy*ac[tri, 0])/det[tri]
        v = (dy*ab[tri, 0]-dx*ab[tri, 1])/det[tri]
        inside = (u >= 0.) & (v >= 0.) & (u+v <= 1.)
        tri = tri[inside]
        px = (y*w+x)[inside]
        bc = np.column_stack((1.-u[inside]-v[inside], u[inside], v[inside])) * inv[faces[tri]]
        bc /= bc.sum(1, keepdims=True)
        z = (bc*depth[faces[tri]]).sum(1)
        np.maximum.at(nearest, px, z)
        take = z == nearest[px]
        hit[px[take]] = tri[take]
        bary[px[take]] = bc[take]

    pixels = np.flatnonzero(hit >= 0)
    tri = hit[pixels]
    bc = bary[pixels]
    blend = (bc*region[faces[tri]]).sum(1)
    valid = blend > .001
    if not valid.any():
        return None
    coords = np.einsum('ij,ijk->ik', bc[valid], uv[tri[valid]])
    if sampling > 1 and not sample_photo:
        return coords
    y, x = np.divmod(pixels[valid], w)
    if sampling == 1:
        return coords, image[y+lo[1], x+lo[0]], blend[valid]
    from scipy.ndimage import map_coordinates
    # Subpixel centres on the same photo grid as camera.project().
    grid = [(y+.5)/sampling-.5+lo[1], (x+.5)/sampling-.5+lo[0]]
    photo = np.column_stack([map_coordinates(channel, grid, order=1, output=float,
                                             mode='nearest') for channel in image.transpose(2, 0, 1)])
    return coords, photo, blend[valid]


def _footprint(coords, width):
    base = np.floor(coords).astype(int)
    tx, ty = (coords-base).T
    cells = (base[:, 1]*width+base[:, 0])[:, None]+[0, 1, width, width+1]
    weights = np.column_stack(((1-tx)*(1-ty), tx*(1-ty), (1-tx)*ty, tx*ty))
    return cells, weights


def _samples(lookup, footprint):
    """Sparse bilinear sampling restricted to texels in the local solve."""
    cells, weight = footprint
    column = np.searchsorted(lookup, cells.ravel())
    valid = lookup[np.minimum(column, len(lookup)-1)] == cells.ravel()
    row = np.repeat(np.arange(len(cells)), 4)
    return csr_matrix((weight.ravel()[valid], (row[valid], column[valid])),
                      shape=(len(cells), len(lookup)))


def _neighbours(indices, width):
    """Finite differences of the correction, leaving the original grain intact."""
    next_cell = indices[:, None] + [1, width]
    linked = np.isin(next_cell, indices)
    linked[:, 0] &= indices % width != width-1
    a, axis = np.nonzero(linked)
    b = np.searchsorted(indices, next_cell[a, axis])
    rows = np.tile(np.arange(len(a)), 2)
    return csr_matrix((np.repeat([1., -1.], len(a)), (rows, np.r_[a, b])),
                      shape=(len(a), len(indices)))


def _chart(faces, uv, region, shape):
    """Rasterize only triangles in the native skin chart around the nose."""
    use = np.flatnonzero((region[faces] > 0.).any(1))
    if not len(use):
        return None
    points = uv[use].astype(float)
    left = np.floor(points.min(1)).astype(int)
    size = np.maximum(np.ceil(points.max(1)).astype(int)-left+1, 0)
    count = size.prod(1)
    if count.sum() > 2_000_000:
        return None
    k = np.repeat(np.arange(len(use)), count)
    index = np.arange(len(k))-np.repeat(count.cumsum()-count, count)
    y, x = np.divmod(index, size[k, 0])
    x += left[k, 0]
    y += left[k, 1]
    a, b, c = points.transpose(1, 0, 2)
    b, c = b-a, c-a
    det = b[:, 0]*c[:, 1]-b[:, 1]*c[:, 0]
    dx, dy = x-a[k, 0], y-a[k, 1]
    valid = abs(det[k]) > 1.e-7
    d = np.where(valid, det[k], 1.)
    u = (dx*c[k, 1]-dy*c[k, 0])/d
    v = (dy*b[k, 0]-dx*b[k, 1])/d
    bary = np.column_stack([1.-u-v, u, v])
    ok = valid & (bary.min(1) >= -1.e-5)
    if not ok.any():
        return None
    h, w = shape[:2]
    if (x[ok].min() < 0 or y[ok].min() < 0 or x[ok].max() >= w or y[ok].max() >= h):
        raise ValueError('Nose chart lies outside the skin atlas.')
    lookup, order = np.unique(y[ok]*w+x[ok], return_index=True)
    return lookup, faces[use[k[ok][order]]], bary[ok][order]


def _observation(camera, xyz, faces, uv, extent, image, lookup, width, side, slot):
    # Gather actual visible rays, not values projected through an occluding tip.
    step = 2
    hit = _project(camera, xyz, faces, uv, extent, image, step, sample_photo=True)
    if hit is None:
        return None
    coords, colours, _ = hit
    matrix = _samples(lookup, _footprint(coords, width))
    valid = matrix.sum(1).A1 > .999
    if slot:
        valid &= (matrix@side)*(1 if slot == 2 else -1) > 0.
    if not valid.any():
        return None
    matrix = matrix[valid]
    return matrix, colours[valid], matrix.sum(0).A1/(step*step)


def _palette(front, side, depth):
    """Measure diffuse skin and deep shadow separately for both openings."""
    matrix, samples, _ = front
    signed, dist = matrix@side, matrix@depth
    levels = samples@_LUMA
    dark = np.zeros((len(side), 3))
    light = dark.copy()
    for sign in (-1, 1):
        local = signed*sign > 0.
        inside = local & (dist > 0.)
        rim = local & (dist < -.4) & (dist > -1.3)
        if inside.sum() < 8 or rim.sum() < 8:
            return None
        cut = np.percentile(levels[inside], 10.)
        selected = sign*side >= 0.
        dark[selected] = np.median(samples[inside & (levels <= cut)], axis=0)
        light[selected] = np.median(samples[rim], axis=0)
    if np.any((light-dark)@_LUMA < 12.):
        return None
    return dark, light


# One order for every portrait. Never select a different recipe by source name.
NOSE_ORDER = (2, 6, 0)


def _over(colour, coverage, layer, alpha):
    """Accumulate premultiplied colour in draw order. Later views cover earlier ones."""
    colour *= 1.-alpha[:, None]
    colour += layer*alpha[:, None]
    coverage[:] = alpha + coverage*(1.-alpha)


def _layer(observation, facing, depth, low, span, *, front=False):
    """Resample a single visible surface, independently of any other layer."""
    matrix, rgb, density = observation
    projected = matrix@depth
    contrast = (rgb@_LUMA-matrix@low)/(matrix@span)
    spill = ramp(projected, -.02, -.32)*ramp(contrast, .66, .32)
    hidden = ramp(projected, .40, .82)*ramp(contrast, .40, .88)
    valid = (1.-spill)*(1.-hidden)*(1.-ramp(contrast, 1.25, 1.55))
    if front:
        # The aperture palette cannot predict the brightness of the bridge.
        # Trust actual frontal rays on outward skin facing the calibrated
        # camera. Keep the original exposure rejection near rims and cavities.
        outer = ramp(projected, -1.3, -2.0) * ramp(matrix@facing, .62, .88)
        valid += (1.-valid) * outer
    weights = matrix.T@valid
    sample = matrix.T@(rgb*valid[:, None])
    layer = sample/np.maximum(weights[:, None], 1.e-9)
    # Normalize sample density using this camera's observed footprint.
    strong = density[(density > 0.) & (facing > .25)]
    reference = np.percentile(strong, 65.) if len(strong) else 1.
    visibility = weights/(4.*max(reference, 1.e-8))
    # Fade grazing areas in every layer, using the same angle rule on both
    # sides and the front. A rejected ray must not regain opacity through
    # normalization of a nearly empty sample.
    reliability = weights/np.maximum(4.*density, 1.e-8)
    alpha = ramp(visibility, .001, .20)*ramp(facing, .0, .78)*reliability
    return layer, alpha


def _compose(base, lookup, width, depth, side, strength, observations, incidence, *, report=None):
    """Project both profiles first, then overlay only what the front can see."""
    palette = _palette(observations[0], side, depth)
    if palette is None:
        if report is not None:
            report.update(applied=False, reason="insufficient-aperture-contrast")
        return base
    dark, light = palette
    low = dark@_LUMA
    span = (light-dark)@_LUMA
    colour = np.zeros_like(base, dtype=float)
    coverage = np.zeros(len(base))
    for slot in NOSE_ORDER:
        if slot in observations:
            source, alpha = _layer(observations[slot], incidence[slot], depth, low, span,
                                   front=slot == 0)
            _over(colour, coverage, source, alpha)

    # Only holes in the combined coverage need extrapolation. Do not sample
    # the camera-facing skin through the far side of the nose.
    gradient = _neighbours(lookup, width)
    fade = .00001+.90*(1.-strength)
    missing = 1.-coverage
    fill = missing*(.038*ramp(depth, .15, .70)+.005*ramp(depth, -1.2, -.35))
    shade = light+(dark-light)*ramp(depth, -.38, 1.)[:, None]
    smooth = .04+.12*ramp(abs(gradient)@depth, -.25, .25)
    system = diags(coverage+fade+fill)+gradient.T@diags(smooth)@gradient
    rhs = colour+fade[:, None]*base+fill[:, None]*shade
    colour = spsolve(system.tocsc(), rhs)
    if not np.isfinite(colour).all():
        if report is not None:
            report.update(applied=False, reason="nonfinite-solve")
        return base

    # Keep an occlusion gradient in the interior even when a lip projects
    # bright skin across part of the opening. Both endpoints come from this face.
    value = (colour@_LUMA-low)/span
    cap = 1.19-1.065*ramp(depth, -.06, .85)
    floor = .88*ramp(depth, 0., -.28)
    high = np.clip((value-cap)/np.maximum(value, .001), 0., 1.)
    raised = np.clip((floor-value)/np.maximum(1.-value, .001), 0., 1.)
    high *= ramp(depth, -.20, .24)*(.12+.88*np.maximum(missing, ramp(depth, .34, .80)))
    raised *= ramp(depth, -1.1, -.75)*(.75+.25*missing)
    colour += (dark-colour)*high[:, None]+(light-colour)*raised[:, None]
    inside = ramp(depth, -.10, .51)*(1.-.82*coverage)
    if np.any(inside):
        adjacent = abs(gradient)
        degree = adjacent.sum(0).A1[:, None]
        inside *= degree[:, 0] > 0
        anchor = colour.copy()
        for _ in range(5):
            mean = (adjacent.T@(adjacent@colour)-degree*colour)/np.maximum(1., degree)
            colour = anchor+(.80*inside)[:, None]*(mean-anchor)
    result = np.rint(base+strength[:, None]*(colour-base)).clip(0, 255).astype(np.uint8)
    profiles = [(a, colour, ramp(a@incidence[slot], .06, .40), 0.)
                for slot, (a, colour, _) in observations.items() if slot]
    result = _refine_front(result, observations[0], depth, strength, incidence[0], low, span, report, profiles)
    corrected = _attenuate_inner_highlight(result, depth, strength, dark, low, span)
    if report is not None:
        report['innerHighlightTexels'] = int((corrected != result).any(1).sum())
    return corrected


def _attenuate_inner_highlight(base, depth, strength, dark, low, span):
    """Keep bright projected skin from splitting the shadow inside an opening."""
    wall = ramp(depth, .18, .46)*ramp(depth, .92, .70)
    level = (base@_LUMA-low)/span
    excess = np.maximum(level-.19, 0.)/np.maximum(level, .001)
    weight = wall*strength*excess
    return np.rint(base+weight[:, None]*(dark-base)).clip(0, 255).astype(np.uint8)


def _refine_front(base, front, depth, strength, facing, low, span, report, profiles=()):
    """Let visible rays describe the opening, retaining unseen profile and wall colours."""
    matrix, rgb, _ = front
    z = matrix@depth
    level = (rgb@_LUMA-matrix@low)/(matrix@span)
    # Only reject spill away from the lip. A measured dark transition at the
    # rim need not line up with the template's definition of the inner wall.
    duplicate = ramp(z, -.34, -.78)*ramp(z, -1.65, -1.24)*ramp(level, .62, .32)
    bright_wall = ramp(z, .24, .75)*ramp(level, .40, .85)
    opening = ramp(z, -1.3, -.35)
    normal = matrix@facing
    angle = ramp(normal, .18, .68)*(1.-opening) + ramp(normal, 0., .24)*opening
    trust = (matrix@strength)*angle*(1.-duplicate)*(1.-bright_wall)
    result, stats = fit_visible(base, matrix, rgb, trust, profiles=profiles)
    if report is not None:
        report.update(stats)
        changed = (result != base).any(1)
        report.update(entranceTexels=int((changed & (abs(depth)<.65)).sum()),
                      wallTexels=int((changed & (depth>=.65)).sum()),
                      exteriorTexels=int((changed & (depth<=-.65)).sum()))
    return result


def bake_nose(head, atlas, uv, faces):
    """Reconstruct one chart from this head's actual cameras on each bake."""
    from body import normals
    cameras = getattr(head, 'photo_cameras', {})
    if 0 not in cameras:
        return
    template, groups, triangles, _ = head.surface
    xyz = head.active_vertices.astype(float)*1000.
    inner, extent, distance = nasal_region(template.astype(float)*1000., groups, faces)
    if not inner.any():
        return
    chart = _chart(faces, uv, extent, atlas.shape)
    if chart is None:
        return
    lookup, ids, bary = chart
    def interpolate(values):
        return np.einsum('ij,ij...->i...', bary, values[ids])
    side = interpolate(template[:, 0])
    depth = interpolate(distance)
    if not np.any(depth > 0.):
        return
    depth /= max(.01, np.percentile(depth[depth > 0.], 95))
    strength = ramp(interpolate(extent), 0., 5.)
    normal = interpolate(normals(xyz, triangles))
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1.e-8)
    width = atlas.shape[1]
    observations, incidence = {}, {}
    for slot in NOSE_ORDER:
        if slot not in cameras:
            continue
        # Use the clean foreground prepared by the portrait loader. Raw
        # profile pixels at the silhouette can include bright background.
        if slot:
            cached = getattr(head, '_photo_images', ())
            img = cached[slot//2] if len(cached) > slot//2 else head.profiles[slot][0][:, :, ::-1]
        else:
            img = head.front
        observation = _observation(cameras[slot], xyz, faces, uv, extent, img, lookup,
                                   width, side, slot)
        if observation is not None:
            observations[slot] = observation
            incidence[slot] = np.clip(normal@cameras[slot].R[2], 0., 1.)
    if 0 not in observations:
        return
    pixels = atlas.reshape(-1, 3)
    base = pixels[lookup].astype(float)
    report = {}
    result = _compose(base, lookup, width, depth, side, strength, observations, incidence, report=report)
    pixels[lookup] = result
    head.coverage['noseTexture'] = dict(order=list(observations), frontConsistency=report,
                                      changedTexels=int((result != base).any(1).sum()))
