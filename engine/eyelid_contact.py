"""Fit blink and wink directions to the two neutral GNM eyelid margins."""
import numpy as np
from scipy.linalg import null_space
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

if __package__:
    from .runtime import head_to_body
    from .t_face import indices
else:
    from runtime import head_to_body
    from t_face import indices

# GNM v4 tracker rows, medial to lateral. The second eye has its own rows.
_UPPER = np.array([185, 184, 183, 170, 171, 172, 173])
_LOWER = np.array([182, 181, 180, 179, 178, 177, 201])


def _drive(basis, probes, blink, top, bottom, preset_count):
    # Measure approach of the two margins. Near the end of the stroke the
    # same closure is needed for both a wink and a blink layered on a smile.
    coeff = (basis[:, bottom, 1] - basis[:, top, 1]).mean(1, dtype=float)
    amount = blink @ coeff
    if amount < .001:
        raise ValueError('Invalid GNM eyelid excursion')
    coeff /= amount
    active = probes[probes @ coeff > .94].astype(float)
    # Anchor the non-closing presets separately. Otherwise the far more
    # numerous blink samples damp smiles and can introduce asymmetry.
    standard = probes[:preset_count]
    free = standard[standard @ coeff < .8].astype(float)
    gram = active.T @ active + .5*np.eye(len(coeff)) + 15.*(free.T @ free)
    return coeff + np.linalg.solve(gram, active.T @ (1.007 - active @ coeff))


def _destination(v, top, bottom, corners, globe, hand, slots):
    # Compute the contact arc in a local system with +x towards the temple.
    # Keep a shallow slope in depth so the front lid covers the lid behind
    # it, without driving the two layers to a coincident line of vertices.
    pair = .5*(v[top]+v[bottom])
    fit = np.vstack([v[corners[0]], pair, v[corners[1]]])
    width = np.ptp(fit[:, 0])
    abscissa = hand*(fit[:, 0]-pair[3, 0])/(.5*width)
    xyz = v[slots]
    x = hand*(xyz[:, 0]-pair[3, 0])/(.5*width)
    arcs = np.polynomial.polynomial.polyfit(abscissa, fit[:, 1:], 3)
    mid, depth = np.polynomial.polynomial.polyval(x.clip(abscissa[0]-.08, abscissa[-1]+.08), arcs)
    height = (v[top, 1]-v[bottom, 1]).mean()
    dy = xyz[:, 1]-mid
    dz = xyz[:, 2]-depth
    # Fitted heads have different globe depths even for similar eye widths.
    lower = v[bottom]
    dx = np.abs(globe[:, None, 0]-lower[None, :, 0])
    depth_gap = (globe[:, None, 2]-np.maximum(dx-.75, 0)).max(0)-lower[:, 2]
    # Include the hollow below the lower lash line. Its depth often
    # differs from the visible margin on a portrait-only fit.
    near = (x > -.14) & (x < .61) & (dy < -.55*height) & (dy > -1.15*height)
    if near.any():
        gap = globe[:, None, 2] - xyz[None, near, 2]
        gap -= np.maximum(np.abs(globe[:, None, 0]-xyz[None, near, 0])-.75, 0)
        hollow = np.percentile(gap.max(0), 87)
    else:
        hollow = 0.
    advance = np.clip(2.15 + max(depth_gap[4], 1.3*hollow-.55), 1.65, 4.0)
    dst = xyz.copy()
    # Leave thickness at the medial canthus where the two margins join.
    # Compressing the tear duct like a free margin folds it during a wink.
    duct = np.clip((-x-.81)/.22, 0., 1.)
    keep = .082 + .28*duct*duct*(3.-2.*duct)
    dst[:, 1] = mid-height*(1.9-1.15*x**2)/7. + keep*dy-.54*dz
    # Spread the roll above the free margin instead of collapsing the
    # upper crease at maximum squint plus wink.
    upper = np.interp(x, hand*(v[top, 0]-pair[3, 0])/(.5*width), v[top, 1])
    dst[:, 1] += .36*np.maximum(xyz[:, 1]-upper, 0.)
    dst[:, 2] += advance+.135*dy
    return dst-xyz


def _rim_drive(probes, drive, preset_count):
    # The main drive includes the eyelid response to cheek and brow motion.
    # Fit the extra rim depth in the null space of every non-closing preset,
    # including the open side of a wink. Penalize leakage into weak motions.
    peak = probes @ drive
    free = probes[:preset_count][peak[:preset_count] < .8].astype(float)
    space = null_space(free)
    closing = np.unique(probes[peak > .78], axis=0)
    active = closing @ space
    quiet = probes[np.abs(peak) < .15] @ space
    gram = active.T @ active + 10.*(quiet.T @ quiet) + .0001*np.eye(space.shape[1])
    return space @ np.linalg.solve(gram, active.T @ (closing @ drive))


def _clear_shell(v, slots, shell, socket, steps, fitted, drive, probes, preset_count):
    # Estimate a smooth front envelope from the local corneal vertices.
    # Only add depth where the moving skin would be behind that envelope.
    peak = probes @ drive
    gaze = shell[shell[:, 2].argmax()]
    central = np.abs(v[slots, 0]-gaze[0]) < 9.
    surface = ~socket[slots] & (steps[slots] >= 2) & (steps[slots] <= 8)
    rim = steps[slots] == 0
    # First clear the visible skin at full closure. Then test the inner
    # edge throughout the approach, while it may still be behind the cornea.
    for inner, zone in ((False, surface), (True, rim)):
        near = central & zone
        closed = np.unique(probes[peak > (.78 if inner else .93)], axis=0)
        if not len(closed) or not near.any():
            continue
        motion = _rim_drive(probes, drive, preset_count) if inner else drive
        points = v[slots[near]] + (closed @ fitted[:, near].reshape(len(drive), -1)).reshape(len(closed), -1, 3)
        gap = np.zeros(near.sum())
        for pose, strength in zip(points, closed @ motion):
            if strength <= .5:
                continue
            dist = ((pose[:, None, :2]-shell[None, :, :2])**2).sum(2)
            height = (shell[:, 2]-.20*dist).max(1)
            # Allow for partial activation on opening and closing frames.
            residual = (height+.24-pose[:, 2]) / (strength if inner else 1.)
            gap = np.maximum(gap, residual)
        need = gap > .04
        if not need.any():
            continue
        # Use one depth column across both margins to keep their relative
        # layering. Fade the residual out before the fixed orbital boundary.
        dx = v[slots, None, 0]-v[slots[near][need], 0]
        start = 2.5 if inner else 5.
        t = np.clip((steps[slots]-start)/(10.-start), 0., 1.)
        envelope = np.exp(-dx**2/28.)*(1.-t*t*(3.-2.*t))[:, None]
        amount = np.minimum(2.8 if inner else 1.15, (envelope*gap[need]).max(1))
        fitted[:, :, 2] += motion[:, None]*amount


def calibrate(vertices, groups, tri, basis, probes, blink, mode, preset_count):
    """Modify eye channels in place. Keep the rest pose and all UV splits."""
    tracking = indices()
    if mode == 'body':
        tracking = head_to_body()[tracking]
    v = vertices.astype(float)*1000.
    outer = groups['skin_exterior']
    orbital = (groups['left_orbital_region'] | groups['right_orbital_region']) & outer
    rim = orbital & groups['eye_sockets']
    sub = tri[orbital[tri].all(1)]
    i, j = sub.ravel(), sub[:, [1, 2, 0]].ravel()
    graph = csr_matrix((np.ones(len(i)), (i, j)), shape=(len(v), len(v)))
    steps = dijkstra(graph, indices=np.flatnonzero(rim), unweighted=True,
                     directed=False, min_only=True, limit=10)
    stats = {}
    for side, hand, offset, start in (('left', 1, 0, 0), ('right', -1, 371, 100)):
        region = groups[side+'_orbital_region'] & orbital
        slots = np.flatnonzero(region & (steps < 10))
        if not len(slots):
            raise ValueError('Missing GNM orbital rim')
        top, bottom = tracking[_UPPER+offset], tracking[_LOWER+offset]
        corners = tracking[np.array([186, 175])+offset]
        if not region[np.r_[top, bottom, corners]].all():
            raise ValueError('GNM eyelid landmark mismatch')
        globe = v[groups[side+'_eye'] & groups['eye_interiors']]
        segment = slice(start, start+100)
        reference = blink[segment].astype(float)
        drive = _drive(basis[segment], probes[:, segment], reference, top, bottom, preset_count)
        # A malformed input must never amplify a nearly collapsed fit.
        width = hand*(v[corners[1], 0]-v[corners[0], 0])
        height = np.mean(v[top, 1]-v[bottom, 1])
        if width < 5. or height < .5 or height > width:
            stats[side] = 0
            continue
        goal = _destination(v, top, bottom, corners, globe, hand, slots)
        before = basis[segment][:, slots].astype(float)*1000.
        center = before[:, steps[slots] <= 2].mean(1)
        translation = center-drive[:, None]*(reference @ center)
        target = drive[:, None, None]*goal[None]+translation[:, None]
        t = np.clip((steps[slots]-2.5)/7.5, 0., 1.)
        influence = (1.-t*t*(3.-2.*t))[:, None]
        # Keep all other components (including eyeballs and brows) untouched.
        fitted = before + influence*(target-before)
        shell = v[groups[side+'_eye'] & groups['eye_exteriors']]
        _clear_shell(v, slots, shell, groups['eye_sockets'], steps, fitted, drive, probes[:, segment], preset_count)
        basis[segment, slots] = fitted*.001
        stats[side] = int(len(slots))
    return stats
