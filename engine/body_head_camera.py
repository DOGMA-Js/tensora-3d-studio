"""Perspective registration for head photos in a combined body job."""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

if __package__:
    from .body_projection import PerspectiveCamera as Projection
    from .t_face import indices, ramp, region_sets
else:
    from body_projection import PerspectiveCamera as Projection
    from t_face import indices, ramp, region_sets


class PerspectiveCamera(Projection):
    """The native head solve uses millimetres, unlike the scaled body frame."""
    @property
    def distance_mm(self):
        return None if self.inv_dist <= 1e-7 else float(1.0 / self.inv_dist)


MAX_INV_DIST = 1.0 / 600.0
PRIOR_INV_DIST = 1.0 / 1800.0


def _euler_front(yaw, pitch, roll):
    cy, sy = np.cos(yaw), np.sin(yaw)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cr, sr = np.cos(roll), np.sin(roll)
    # Base frontal frame: +u = +X (right), +v = -Y (down), +depth = +Z (toward lens).
    r0 = np.array([cy, 0.0, -sy])
    r2 = np.array([sy * cp, sp, cy * cp])
    r1 = np.cross(r0, r2)
    r1 /= max(np.linalg.norm(r1), 1e-12)
    r0 = np.cross(r2, r1)
    # Apply in-plane roll around optical axis r2.
    u = cr * r0 + sr * r1
    v = -sr * r0 + cr * r1
    return np.vstack((u, v, r2))


def side_camera(body, template, groups, ids, points, slot, photo, *, distance_mm=None):
    # Use the visible brow, orbit, forehead, temple and zygomatic area plus
    # occipital silhouette to solve a full pinhole perspective camera.
    # Keep mouth, nose tip and chin out of this calibration estimate.
    sign = 1 if slot==2 else -1
    prefix='left_' if slot==2 else 'right_'
    x,y,z=template[ids].T
    mask=(groups['forehead_region'] | groups[prefix+'temple_region'] |
          groups[prefix+'orbital_region'] | groups[prefix+'brow_region'] |
          groups[prefix+'eye'] | groups[prefix+'zygomatic_region'])[ids] & (sign*x>=-4)
    eye=groups[prefix+'eye'][ids]
    center=points[eye].mean(0)
    anchor=body[ids[eye]].mean(0)
    p=body[ids[mask]]
    measured=points[mask]
    first=np.flatnonzero(photo[1].any(1))[0]
    scale0=float((center[1]-first)/(body[:,1].max()-anchor[1]))
    if scale0 < .1 or not np.isfinite(scale0):
        return None

    def make_cam(v):
        az, pitch, roll, ratio, du, dv = v[:6]
        inv_d = v[6] if distance_mm is None else 1. / distance_mm
        # Base lateral frame:
        # +u points along facial forward/backward direction on the image,
        # +v points downward, +depth points *toward* the side camera (+sign*X).
        u = np.array([np.sin(az), 0.0, -sign * np.cos(az)])
        rem = np.array([sign * np.cos(az), 0.0, np.sin(az)])
        down = rem * np.sin(pitch) + np.array([0.0, -np.cos(pitch), 0.0])
        depth = rem * np.cos(pitch) + np.array([0.0, np.sin(pitch), 0.0])
        a, b = np.cos(roll), np.sin(roll)
        u_rot = a * u - b * down
        v_rot = b * u + a * down
        R = np.vstack((u_rot, v_rot, depth))
        return PerspectiveCamera(
            R=R,
            anchor=anchor,
            scale=scale0 * ratio,
            inv_dist=float(inv_d),
            offset=center + np.array([du, dv]) * scale0,
        )

    skull = groups['skin_exterior'] & ~groups['ears']
    local = body[skull]
    heights=body[:,1].max()-body[skull,1]
    rear_idx = np.array([np.argmin(np.where(abs(heights-h)<3.,local[:,2],np.inf))
                         for h in np.arange(17.,146.,4.)])
    rear = local[rear_idx]
    mask2 = photo[1]
    boundary = (mask2.shape[1]-1-mask2[:,::-1].argmax(1)) if sign>0 else mask2.argmax(1)

    def loss(v):
        cam = make_cam(v)
        e = (cam.project(p) - measured) / scale0
        q = cam.project(rear)
        side = (q[:, 0] - np.interp(q[:, 1], np.arange(len(boundary)), boundary)) / scale0
        return np.r_[
            e.ravel(),
            side * .48,
            v[:3] * [38., 60., 48.],
            (v[3] - 1.) * 95.,
            v[4:6] * 3.,
            (v[6] - PRIOR_INV_DIST) * 700. if distance_mm is None else 0.,
        ]

    v0 = np.array([.07, 0., 0., 1., 0., 0., PRIOR_INV_DIST])
    lo = np.array([-.18, -.21, -.22, .88, -5., -5., 0.0])
    hi = np.array([.45, .21, .22, 1.12, 5., 5., MAX_INV_DIST])
    if distance_mm is not None:
        # Match the native solve, including close-ups inside the free-fit bound.
        v0, lo, hi = v0[:6], lo[:6], hi[:6]
    sol = least_squares(loss, v0, loss='soft_l1', f_scale=2., bounds=(lo, hi)).x
    cam = make_cam(sol)
    reproj = np.linalg.norm((cam.project(p) - measured) / scale0, axis=1)
    if not np.isfinite(reproj).all() or np.median(reproj) > 5.:
        return None
    return cam


def select_side(head, base):
    request=head.profile_side
    template,groups,_,_=head.surface
    sides=(2,6) if request=='auto' else (int(request),)
    costs={}
    side_info={}
    for slot in (2,6):
        meta=head.detections.get(str(slot),{})
        if slot not in head.profiles:
            side_info[str(slot)]=dict(used=False,available=False,reason='missing_photo')
            continue
        pts=head.side_points.get(slot)
        if pts is None or not meta.get('detected'):
            side_info[str(slot)]=dict(used=False,available=False,reason=str(meta.get('reason') or 'not_found'))
            continue
        if slot not in sides:
            side_info[str(slot)]=dict(used=False,available=True,reason=None)
            continue
        if side_camera(base,template.astype(float)*1000.,groups,indices(),pts,slot,head.profiles[slot],
                       distance_mm=getattr(head, 'camera_distance_mm', None)) is None:
            side_info[str(slot)]=dict(used=False,available=False,reason='camera_solve_failed')
            continue
        # Rank usable photos, never mix their 3D constraints. Prefer a
        # true lateral view with reliable lips, eyes, chin and nose.
        uncertainty=np.mean([r['medianSigmaPx']/meta['scalePxPerMm'] for r in meta['regions'].values()])
        costs[slot]=float(uncertainty+.045*abs(abs(meta['yawDeg'])-90.)+
                          .04*abs(meta['tiltDeg'])+.10*meta['alignmentMedianMm'])
        side_info[str(slot)]=dict(used=False,available=True,reason=None)
    chosen=min(costs,key=costs.get) if costs else None
    if chosen in (2,6):
        side_info[str(chosen)]['used']=True
    return chosen,dict(requested=request,selected=chosen,
                       score={str(s):round(v,5) for s,v in costs.items()},
                       sides=side_info,
                       fallback=None if chosen else 'front-only')
