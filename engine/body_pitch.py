"""Paired full-body profiles constrain pitch only after skull registration."""
import numpy as np
from scipy.optimize import least_squares

from body_camera import calibrate, frame
from body_posture import manual_pose, _joint_pose, fair_nape, support
from neck_pose import _section
from skull_guard import check_band


def _consensus(left, right):
    # Positive means chin down. Bias slightly toward the second observation
    # only when both views call for lowering. Recheck each held-out contour.
    if (not np.isfinite([left, right]).all() or left * right <= 0.
            or abs(left - right) > 3.5 or max(abs(left), abs(right)) >= 7.9
            or min(abs(left), abs(right)) < .8):
        return 0.
    common = min(abs(left), abs(right))
    extra = min(.5, .25*abs(left-right)) if left > 0. else 0.
    return float(np.copysign(min(4., common+extra), left))


class _Profile:
    """Fit nuisance scale and framing independently on each calibrated view."""

    def __init__(self, photo, camera, points, edges):
        self.camera = camera
        self.edges = edges
        self.points = points
        self.center = points.mean(0)
        self.step = photo.step
        # Leave interleaved bands out of the fit. Keep rows fixed for every trial.
        rows = np.unique(photo.iy(np.arange(12, 118)))
        self.rows = rows.astype(float)
        self.hold = (np.arange(len(rows)) // 5) % 3 == 1
        self.target = photo.rows[rows].astype(float)
        self.valid = (len(rows) >= 55 and (self.target >= 0).all() and
                      np.all(np.diff(self.target, axis=1) > 0.))
        projected = camera.project(points)
        self.origin = projected.mean(0)
        self.origin[1] = projected[:, 1].min()
        self.start = np.array([self.target.mean(), photo.top])
        self.seed = np.zeros(3)

    def project(self, angle):
        # body_camera.frame has +Y down. Rotate in 3D before projection so
        # the two lateral cameras measure the same signed anatomical angle.
        c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
        rotation = np.array([[1., 0., 0.], [0., c, -s], [0., s, c]])
        return self.camera.project((self.points-self.center) @ rotation+self.center)

    def fit(self, projected=None, *, estimate=False):
        if projected is None:
            projected = self.project(0.)

        def residual(x):
            uv = self.project(x[3]) if estimate else projected
            pixels = (uv-self.origin)*(1.+.01*x[2]) + self.start + self.step*x[:2]
            outline, _ = _section(pixels, self.edges, self.rows)
            return (outline-self.target)/self.step

        limit = np.array([25., 9., 12., 8.] if estimate else [25., 9., 12.])
        seed = np.r_[self.seed, 0.] if estimate else self.seed
        result = least_squares(
            lambda x: np.nan_to_num(residual(x)[~self.hold], nan=30.).ravel(),
            seed, bounds=(-limit, limit), loss='soft_l1', ftol=1.e-5, xtol=1.e-5, max_nfev=48)
        err = residual(result.x)
        if (not result.success or not np.isfinite(err).all()
                or np.any(np.abs(result.x[:3]) >= limit[:3]-.01)):
            return None
        return result.x, float(np.mean(np.abs(err[self.hold])))

    def estimate(self):
        if not self.valid:
            return None
        initial = self.fit()
        if initial is None or initial[1] > 5.:
            return None
        self.seed, self.before = initial
        solved = self.fit(estimate=True)
        if solved is None:
            return None
        return dict(residualDeg=float(solved[0][3]), before=self.before, fitted=solved[1])


def _profiles(model, vertices, photos, info):
    if not all(i in photos for i in (0, 2, 6)):
        info['reason'] = 'missing-profiles'
        return None
    cameras, records = calibrate(model, vertices, {i: photos[i] for i in (0, 2, 6)})
    pos = frame(vertices)
    faces = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    faces = faces[(pos[faces, 1] < 170.).any(1)]
    ids, local = np.unique(faces.ravel(), return_inverse=True)
    edges = local.reshape(-1, 3)[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    profiles = {}
    for slot in (2, 6):
        if slot not in cameras or records[str(slot)].get('reason'):
            info['reason'] = 'uncertain-camera'
            return None
        profile = _Profile(photos[slot], cameras[slot], pos[ids], edges)
        estimate = profile.estimate()
        if estimate is None:
            info['reason'] = 'uncertain-outline'
            return None
        profiles[slot] = profile
        info['views'][str(slot)] = estimate
    return ids, profiles


def _improvement(vertices, ids, profiles):
    points = frame(vertices)[ids]
    errors = {}
    for slot, profile in profiles.items():
        result = profile.fit(profile.camera.project(points))
        if result is None or result[1] >= profile.before-max(.05, .025*profile.before):
            return None
        errors[str(slot)] = result[1]
    return errors


def finish_pose(model, vertices, head, photos, shape):
    """Keep the original manual-only result as the exact fallback."""
    skull = shape.get('bodySkull', {})
    pitch, offset = getattr(head, 'head_pitch', 0), getattr(head, 'head_offset', 0)
    base, manual = manual_pose(model, vertices, head.mapping, pitch, offset)
    shape['manualPosture'] = manual
    info = shape['autoPitch'] = dict(applied=False, pitchDeg=0., views={})
    if not skull.get('applied'):
        info['reason'] = 'unregistered'
        return base
    seated = any(skull.get('neckSeatingMm', ()))
    base, baseline = fair_nape(base, head, reseated=seated)
    shape['nape'] = baseline
    if not head.automatic or not head.percent:
        info['reason'] = 'disabled'
        return base
    rotation = np.asarray(skull['rotation'])
    # Report the bridge's contribution, but never subtract it twice.
    info['registrationPitchDeg'] = float(np.degrees(np.arctan2(-rotation[2, 1], rotation[2, 2])))
    observed = _profiles(model, vertices, photos, info)
    if observed is None:
        return base
    ids, profiles = observed
    angle = _consensus(*(info['views'][key]['residualDeg'] for key in ('2', '6')))
    if not angle:
        info['reason'] = 'no-consensus'
        return base

    # Include rigid skin under the chin in the final contact test, as well
    # as both flexible neck surfaces and their stationary neighbours.
    alpha = support(head.mapping)
    active = np.zeros(len(vertices), bool)
    template, groups, _, _ = head.surface
    lower = template[:, 1] < template[groups['eyes'], 1].mean()
    active[head.mapping] = (alpha > 0.) & ((alpha < 1.) | (lower & groups['skin_exterior']))
    patch = active[model.tri].any(1)
    for factor in (1., .5):
        posed, auto = _joint_pose(model, vertices, head.mapping, angle*factor, 0)
        if not auto['applied']:
            continue
        errors = _improvement(posed, ids, profiles)
        if errors is None:
            info['reason'] = 'no-paired-improvement'
            continue
        result, user = manual_pose(model, posed, head.mapping, pitch, offset)
        if user['fraction'] < manual['fraction']:
            info['reason'] = 'manual-priority'
            continue
        result, nape = fair_nape(result, head, reseated=seated)
        # A valid contact test alone cannot detect a deepening nape ridge.
        if any(nape.get('after'+key, nape.get('before'+key, 0.)) >
               baseline.get('after'+key, baseline.get('before'+key, 0.))+margin
               for key, margin in (('P95Deg', .25), ('PeakDeg', 1.))):
            info['reason'] = 'nape-bend-guard'
            continue
        guard = check_band(base.astype(float)*1000., result.astype(float)*1000., model.tri, patch)
        if guard is None:
            info['reason'] = 'jaw-neck-guard'
            continue
        info.pop('reason', None)
        info.update(applied=True, pitchDeg=auto['pitchDeg'], surfaceGuard=guard)
        for key, value in errors.items():
            info['views'][key]['after'] = value
        if user['applied']:
            # Manual input can intentionally reverse the photo correction.
            # Keep its residual separate from the automatic acceptance metric.
            final_points = frame(result)[ids]
            for slot, profile in profiles.items():
                fit = profile.fit(profile.camera.project(final_points))
                info['views'][str(slot)]['afterManual'] = None if fit is None else fit[1]
        shape.update(nape=nape, manualPosture=user)
        return result
    info.setdefault('reason', 'posture-surface-guard')
    return base
