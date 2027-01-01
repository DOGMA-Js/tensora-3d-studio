"""Local T-pose deformations measured at corresponding GNM head landmarks.

Clean-room local R&D upgrades:
- Pinhole perspective camera estimation (inverse distance kappa = 1/D) for both
  frontal and lateral views, with analytical per-landmark Jacobians to remove
  foreshortening distortion between central features (nose/lips/chin) and
  recessed contours (jawline/temples/ears).
- Improved jawline (parotid/mandibular angle) fidelity and continuous
  jaw-to-neck silhouette transition with Laplacian smoothing.
"""
import json
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve

if __package__:
    from .runtime import GLR as MODELS
else:
    from runtime import GLR as MODELS


# Realistic portrait camera distance bounds in millimetres (60 cm .. infinity).
MAX_INV_DIST = 1.0 / 600.0
PRIOR_INV_DIST = 1.0 / 1800.0


@dataclass(frozen=True)
class PerspectiveCamera:
    """Weak-to-full pinhole perspective camera in millimetres.

    Camera frame rows of ``R`` (3x3 orthonormal):
    - ``R[0]``: image +u (right)
    - ``R[1]``: image +v (down)
    - ``R[2]``: optical axis pointing *toward* the camera (+depth closer to lens)

    For a 3D point ``X`` (in mm):
        q = (X - anchor) @ R.T   -> (qu, qv, qz)
        d = clip(1 - inv_dist * qz, 0.35, 2.5)
        uv = offset + scale * (qu, qv) / d

    When ``inv_dist == 0`` this reduces identically to orthographic projection.
    """

    R: np.ndarray
    anchor: np.ndarray
    scale: float
    inv_dist: float
    offset: np.ndarray

    @property
    def distance_mm(self) -> float | None:
        return None if self.inv_dist <= 1e-7 else float(1.0 / self.inv_dist)

    def project(self, points: np.ndarray) -> np.ndarray:
        q = (np.asarray(points, dtype=float) - self.anchor) @ self.R.T
        denom = np.clip(1.0 - self.inv_dist * q[:, 2], 0.35, 2.5)
        return self.offset + (self.scale / denom[:, None]) * q[:, :2]

    def jacobian(self, points: np.ndarray, *, normalized: bool = False) -> np.ndarray:
        """Exact analytical d(uv)/dX of shape (N, 2, 3) in px/mm (or mm/mm if normalized)."""
        q = (np.asarray(points, dtype=float) - self.anchor) @ self.R.T
        denom = np.clip(1.0 - self.inv_dist * q[:, 2], 0.35, 2.5)
        inv_d = 1.0 / denom
        gain = inv_d if normalized else (self.scale * inv_d)
        r0, r1, r2 = self.R[0], self.R[1], self.R[2]
        ku = (self.inv_dist * q[:, 0] * inv_d)[:, None]
        kv = (self.inv_dist * q[:, 1] * inv_d)[:, None]
        ju = gain[:, None] * (r0[None, :] + ku * r2[None, :])
        jv = gain[:, None] * (r1[None, :] + kv * r2[None, :])
        return np.stack((ju, jv), axis=1)


def indices(preset='vit_large'):
    doc = json.loads((MODELS/preset/'metadata.json').read_bytes())
    task = doc['signatures'][0]['tasks'][0]['landmarks']
    return np.asarray(task['landmark_indices'], dtype=np.int32)


def ramp(x, a, b):
    w = np.clip((x-a)/(b-a), 0., 1.)
    return w*w*(3.-2.*w)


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


def front_camera(body, template, groups, ids, xy, obs):
    # The chin and lower jaw are measurements, never calibration points.
    eyes = groups['eyes'][ids]
    left, right = [obs[eyes & (sign*template[ids,0] > 0)].mean(0) for sign in (-1,1)]
    u = right-left
    if u[0] < 5 or abs(u[1]) > .30*u[0]:
        raise ValueError('얼굴 정면 사진의 기울기를 확인해 주세요.')
    roll0 = float(np.arctan2(u[1], u[0]))
    u /= np.linalg.norm(u)
    rot = np.array([u,[-u[1],u[0]]])
    center = (left+right)/2.
    eye = body[ids[eyes]].mean(0)
    upper = groups['skin_exterior'] & ~groups['ears'] & (template[:,1] > 292.)
    q = (xy-center)@rot.T
    sy = -q[upper,1].min()/(body[upper,1].max()-eye[1])
    sx = np.ptp(q[upper,0])/np.ptp(body[upper,0])
    scale0 = float(.55*sy+.45*sx)
    if not (.72 < sy/sx < 1.34 and scale0 > .05):
        raise ValueError('이마와 눈이 모두 잘 보이는 정면 사진을 사용해 주세요.')

    # Calibrate pinhole perspective (yaw, pitch, roll, scale, inv_dist, offset)
    # on upper-face & mid-face calibration landmarks that span real depth (ears/
    # temples/forehead/orbital/nose bridge) while excluding jaw/chin/mouth.
    calib_mask = (
        groups['eyes'] | groups['left_orbital_region'] | groups['right_orbital_region'] |
        groups['left_brow_region'] | groups['right_brow_region'] | groups['middle_brow_region'] |
        groups['forehead_region'] | groups['left_temple_region'] | groups['right_temple_region'] |
        groups['left_zygomatic_region'] | groups['right_zygomatic_region'] |
        (groups['nose_region'] & (template[:, 1] > 268.0))
    )[ids] & (template[ids, 2] > 35.0)
    if calib_mask.sum() < 24:
        R0 = _euler_front(0.0, 0.0, roll0)
        return PerspectiveCamera(R=R0, anchor=eye, scale=scale0, inv_dist=PRIOR_INV_DIST, offset=center)

    pts3d = body[ids[calib_mask]]
    pts2d = obs[calib_mask]
    # Weight central orbital/brow/bridge landmarks higher than outer temples.
    w_cal = np.where((groups['eyes'] | groups['left_orbital_region'] | groups['right_orbital_region'])[ids[calib_mask]], 1.4, 1.0)

    def make_cam(v):
        yaw, pitch, roll, ratio, du, dv, inv_d = v
        R = _euler_front(yaw, pitch, roll)
        return PerspectiveCamera(
            R=R,
            anchor=eye,
            scale=scale0 * ratio,
            inv_dist=float(inv_d),
            offset=center + np.array([du, dv]) * scale0,
        )

    def loss(v):
        cam = make_cam(v)
        err = (cam.project(pts3d) - pts2d) / scale0
        err = err * w_cal[:, None]
        # Regularize pose angles and gently pull inverse distance toward
        # realistic portrait range when depth parallax is weak.
        reg = np.array([
            v[0] * 35.0,
            v[1] * 35.0,
            (v[2] - roll0) * 55.0,
            (v[3] - 1.0) * 60.0,
            v[4] * 2.5,
            v[5] * 2.5,
            (v[6] - PRIOR_INV_DIST) * 650.0,
        ])
        return np.r_[err.ravel(), reg]

    v0 = np.array([0.0, 0.0, roll0, 1.0, 0.0, 0.0, PRIOR_INV_DIST])
    lo = np.array([-0.22, -0.22, roll0 - 0.18, 0.85, -8.0, -8.0, 0.0])
    hi = np.array([0.22, 0.22, roll0 + 0.18, 1.15, 8.0, 8.0, MAX_INV_DIST])
    sol = least_squares(loss, v0, loss='soft_l1', f_scale=2.0, bounds=(lo, hi)).x
    return make_cam(sol)


def side_camera(body, template, groups, ids, points, slot, photo):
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
        az, pitch, roll, ratio, du, dv, inv_d = v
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
            (v[6] - PRIOR_INV_DIST) * 700.,
        ]

    v0 = np.array([.07, 0., 0., 1., 0., 0., PRIOR_INV_DIST])
    lo = np.array([-.18, -.21, -.22, .88, -5., -5., 0.0])
    hi = np.array([.45, .21, .22, 1.12, 5., 5., MAX_INV_DIST])
    sol = least_squares(loss, v0, loss='soft_l1', f_scale=2., bounds=(lo, hi)).x
    cam = make_cam(sol)
    reproj = np.linalg.norm((cam.project(p) - measured) / scale0, axis=1)
    if np.median(reproj) > 5.:
        return None
    return cam


def region_sets(groups):
    areas = {k:groups[k+'_region'] for k in ('forehead','nose','chin','middle_brow')}
    for key in ('orbital','brow','zygomatic','cheek','parotid','temple','infraorbital'):
        areas[key]=groups['left_'+key+'_region']|groups['right_'+key+'_region']
    areas['brow'] |= areas.pop('middle_brow')
    areas['lips']=groups['upper_lip']|groups['lower_lip']
    areas['mouth']=groups['upper_lip_region']|groups['lower_lip_region']
    return areas


def diffuse(body, template, groups, tri, ids, residual, trust):
    # Solve for displacements on the existing T mesh. Relaxed bending weight
    # lets jawline and cheek contours track measured landmarks cleanly while
    # preserving T-pose micro-topology and zero displacement on the collar seam.
    x,y,z=template.T
    nasal_wall=groups['skin'] & (abs(x)<25.) & (y>246.) & (y<302.) & (z>100.)
    surface=groups['skin_exterior'] | nasal_wall
    chart=tri[surface[tri].all(1)]
    edges=np.sort(np.stack((chart.ravel(),chart[:,[1,2,0]].ravel()),1))
    edge,count=np.unique(edges,axis=0,return_counts=True)
    seam=np.unique(edge[count==1])
    seam=seam[y[seam]<148.]
    live=surface.copy()
    live[seam]=False
    if not live[ids[groups['skin'][ids]]].all():
        raise ValueError('피부 기준점이 메시 연결 범위를 벗어났습니다.')
    a,b=edge.T
    length=np.linalg.norm(body[a]-body[b],axis=1)
    w=1./np.clip(length,.65,6.)
    adj=coo_matrix((w,(a,b)),shape=(len(body),)*2).tocsr()
    adj=adj+adj.T
    L=diags(adj.sum(1).A1)-adj
    normalized=diags(1./np.maximum(adj.sum(1).A1,.01))@L
    regularizer=(1.85*(normalized.T@normalized)+.040*L).tocsr()[live][:,live]
    output=np.zeros_like(body)
    for k in range(3):
        pin=np.zeros(len(body))
        rhs=np.zeros(len(body))
        pin[ids]=trust[:,k]
        rhs[ids]=trust[:,k]*residual[:,k]
        output[live,k]=spsolve(regularizer+diags(.0025+pin[live]),rhs[live])
    fade=ramp(cKDTree(template[seam]).query(template)[0],0.,14.)
    output*=fade[:,None]
    return output


# Rows in the canonical GNM head ordering, from the submental surface to
# the lower anterior neck. Row 336 lies on the collar and is often cropped.
NECK_ROWS=np.array([102,107,282,342,341,345])


def profile_border(mask, slot):
    """Trace the connected outside edge, including the undercut below the jaw."""
    import cv2
    contours,_=cv2.findContours(mask.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    if not contours:return np.empty((0,2))
    contour=max(contours,key=cv2.contourArea)[:,0,:]
    h,w=mask.shape
    x,y=contour.T
    mid=(mask.argmax(1)+w-1-mask[:,::-1].argmax(1))*.5
    ok=(x>1)&(x<w-2)&(y>1)&(y<h-2)&((x-mid[y])*(1 if slot==6 else -1)>0.)
    if not ok.any():return np.empty((0,2))
    split=int(np.argmin(ok))
    run=np.roll(ok,-split)
    a,b=np.flatnonzero(np.diff(np.r_[False,run,False])).reshape(-1,2).T
    longest=np.argmax(b-a)
    return np.roll(contour,-split,axis=0)[a[longest]:b[longest]].astype(float)


def fit_neck(body, template, groups, tri, ids, delta, cameras, photos, side_points, length_error):
    """Fit the chain of actual throat observations with continuous jaw-to-neck transition."""
    if not cameras:
        return dict(applied=False, reason='no-profile')
    chain=ids[NECK_ROWS]
    q=(body+delta)[chain]
    moves=[]; weights=[]
    for slot,cam in cameras:
        mask=photos[slot][1]
        h,w=mask.shape
        border=profile_border(mask,slot)
        if len(border)<12:return dict(applied=False, reason='no-profile')
        uv=side_points[slot][NECK_ROWS]
        px=cam.scale
        dist,nearest=cKDTree(border).query(uv)
        normal_gap=(border[nearest]-uv)
        # Balanced pull toward the verified silhouette along the submental-to-throat curve.
        target=uv+.56*normal_gap
        proj_q=cam.project(q)
        J=cam.jacobian(q)  # (K, 2, 3)
        displacement=np.zeros((len(chain),2))
        for k_idx in range(len(chain)):
            j_yz=J[k_idx,:,1:]  # (2, 2) for (dy, dz)
            displacement[k_idx]=(target[k_idx]-proj_q[k_idx])@np.linalg.pinv(j_yz).T
        inside=((uv>[2.,2.])&(uv<[w-3.,h-3.])).all(1)
        weight=inside*ramp(dist/px,9.,3.)*ramp(np.linalg.norm(displacement,axis=1),26.,12.)
        moves.append(displacement)
        weights.append(weight)
    weight=weights[0]
    agree=weight[:,None]*np.array([[1.,.95],[1.,.95],[1.,.95],[.88,.85],[.62,.62],[.35,.35]])
    if np.count_nonzero(weight[:4]>.15)<3:
        return dict(applied=False,reason='occluded-or-cropped')
    shift=moves[0]*agree
    shift=np.clip(shift,[-7.5,-6.5],[9.5,7.0])
    # Smooth continuous support along the submental-to-neck surface so the jaw
    # flows smoothly into the throat without a step or crease.
    x,y,z=template.T
    a=template[chain,1:]
    distance=np.linalg.norm(template[:,None,1:]-a[None,:,:],axis=2)
    blend=np.exp(-.5*(distance/12.5)**2)
    field=(blend@shift)/np.maximum(blend.sum(1,keepdims=True),1.e-8)
    skin=groups['skin_exterior'] & ~groups['ears']
    fade=(skin*ramp(abs(x),48.,16.)*ramp(y,114.,142.)*ramp(y,206.,184.)*
          ramp(z,22.,48.)*ramp(z,116.,90.)*ramp(distance.min(1),36.,15.))
    neck_step=np.zeros_like(delta)
    neck_step[:,1:]=field*fade[:,None]
    tip=np.clip(.85*length_error,-1.0,1.0)
    neck_step[:,1]+=tip*skin*ramp(abs(x),46.,12.)*ramp(y,166.,180.)*ramp(z,79.,105.)*ramp(y,208.,189.)
    # Graph-Laplacian smoothing on the neck adjustment field so under-jaw normals stay clean.
    neck_region=fade>1e-3
    if neck_region.any():
        chart=tri[skin[tri].all(1)]
        ea=chart.ravel(); eb=chart[:,[1,2,0]].ravel()
        graph=coo_matrix((np.ones(len(ea)),(ea,eb)),shape=(len(body),)*2).tocsr()
        graph=graph+graph.T
        deg=np.maximum(np.asarray(graph.sum(1)).ravel(),1.0)
        for _ in range(6):
            avg=(graph@neck_step)/deg[:,None]
            neck_step[neck_region]=.58*neck_step[neck_region]+.42*avg[neck_region]
        # Keep the collar boundary strictly pinned.
        neck_step*=ramp(y,114.,136.)[:,None]
    delta+=neck_step
    return dict(applied=True, rows=NECK_ROWS.tolist(), strength=agree.round(3).tolist(),
                chinLiftMm=float(tip), shiftsMm=(delta[chain,1:]).round(3).tolist())


def all_observations(body,template,groups,ids,xy,observed,front_cam,front_size,
                     cameras,photos,side_points,side_sigma):
    """Triangulate the full 729-landmark set with analytical perspective Jacobians."""
    x,y,z=template[ids].T
    n=len(ids)
    lhs=np.zeros((n,3,3))
    rhs=np.zeros((n,3))
    weights={}
    estimates={}
    pts_id=body[ids]
    for slot,cam in [(0,front_cam),*cameras]:
        uv=side_points[slot] if slot else observed
        px=cam.scale
        error=(uv-cam.project(pts_id))/px  # (n, 2) in normalized mm
        J=cam.jacobian(pts_id, normalized=True)  # (n, 2, 3)
        if slot:
            near=ramp(x*(1 if slot==2 else -1),-18.,9.)
            sigma=side_sigma.get(slot,np.zeros(n))/px
            w=(.045+.955*near)/(1.+(sigma/3.)**2)
            bounds=photos[slot][1].shape[::-1]
        else:
            w=(.07+.93*ramp(z,-8.,68.))/(1.+(np.linalg.norm(uv-xy[ids],axis=1)/(px*5.))**2)
            bounds=front_size
        w/=1.+np.sum(error**2,axis=1)/100.
        estimates[str(slot)]=(w.copy(),J,error)
        if bounds is not None:w*=((uv>=0)&(uv<bounds)).all(1)
        # Normal equations: sum_views w_i * J_i^T J_i * dX = sum_views w_i * J_i^T e_i
        lhs+=w[:,None,None]*np.einsum('nij,nik->njk',J,J)
        rhs+=w[:,None]*np.einsum('nij,ni->nj',J,error)
        weights[str(slot)]=w
    inferred=np.trace(lhs,axis1=1,axis2=2)==0.
    if inferred.any():
        zsum=np.sum([e[0][inferred] for e in estimates.values()],axis=0)
        for key,(w,J,error) in estimates.items():
            prior=.055*w[inferred]/np.maximum(zsum,1.e-12)
            step=np.clip(error[inferred],-4.,4.)
            Ji=J[inferred]
            lhs[inferred]+=prior[:,None,None]*np.einsum('nij,nik->njk',Ji,Ji)
            rhs[inferred]+=prior[:,None]*np.einsum('nij,ni->nj',Ji,step)
            weights[key][inferred]=prior
    v=np.linalg.solve(lhs+.075*np.eye(3),rhs[...,None])[...,0]
    return v,np.diagonal(lhs,axis1=1,axis2=2),weights,np.flatnonzero(inferred)


def solve(body,template,groups,tri,xy,observed,photos,side_points,side_sigma=None,front_size=None):
    ids=indices()
    if (ids.shape!=(729,) or not np.array_equal(ids,indices('edge_xxs')) or
        observed.shape!=(len(ids),2) or not np.isfinite(observed).all()):
        raise ValueError('GNM 기준점의 대응 정보를 확인해 주세요.')
    regions=region_sets(groups)
    keep=np.logical_or.reduce(list(regions.values()))[ids] & groups['skin_exterior'][ids]
    x,y,z=template[ids].T
    keep &= (z>42.) & (y>170.)
    fcam=front_camera(body,template,groups,ids,xy,observed)
    scale=fcam.scale
    pts_id=body[ids]
    f_err=observed-fcam.project(pts_id)  # (729, 2) px
    f_J=fcam.jacobian(pts_id)  # (729, 2, 3) px/mm
    # Solve in-plane (dx, dy) using the local perspective Jacobian (dz=0 initially).
    front=np.zeros((len(ids),3))
    for i in range(len(ids)):
        j_xy=f_J[i,:,:2]
        front[i,:2]=f_err[i]@np.linalg.pinv(j_xy).T
    quality=ramp(np.linalg.norm(observed-xy[ids],axis=1)/scale,7.5,1.8)
    valid=keep & (quality>.01)
    if valid.sum()<160:
        raise ValueError('정면에서 신뢰할 수 있는 얼굴 기준점이 부족합니다.')
    strength=quality*keep*ramp(z,42.,78.)
    # Preserve jawline (parotid) fidelity instead of crushing it like temples.
    strength[regions['temple'][ids]]*=.45
    strength[regions['parotid'][ids]]*=.75
    strength[regions['lips'][ids]]*=1.45
    strength[regions['chin'][ids]]*=3.2
    strength[regions['cheek'][ids]]*=1.2
    report=dict(
        method='T-local-729-perspective',
        frontCount=int(valid.sum()),
        frontScale=float(scale),
        frontDistanceMm=round(fcam.distance_mm, 1) if fcam.distance_mm else None,
        views={},
        regions={},
    )
    trust=np.column_stack([strength,strength,np.zeros_like(strength)])
    if sum(v is not None for v in side_points.values())>1:
        raise ValueError('형상에는 기준 측면 하나만 사용할 수 있습니다.')
    shifts=[];weights=[];vertical=[];cameras=[]
    for slot in (2,6):
        pts=side_points.get(slot)
        if pts is None:continue
        scam=side_camera(body,template,groups,ids,pts,slot,photos[slot])
        if scam is None:continue
        sign=1. if slot==2 else -1.
        vis=keep & (sign*x>=-4.) & (z>50.)
        error=pts-scam.project(pts_id)
        s_J=scam.jacobian(pts_id)  # (729, 2, 3)
        # Solve depth (dz) and vertical (dy) from the perspective Jacobian.
        rem_xy=error-np.einsum('nij,nj->ni',s_J[:,:,:2],front[:,:2])
        jz=s_J[:,:,2]
        change=np.einsum('ni,ni->n',rem_xy,jz)/np.maximum(np.einsum('ni,ni->n',jz,jz),1e-12)
        rem_xz=error-s_J[:,:,0]*front[:,0:1]-jz*change[:,None]
        jy=s_J[:,:,1]
        height=np.einsum('ni,ni->n',rem_xz,jy)/np.maximum(np.einsum('ni,ni->n',jy,jy),1e-12)
        w=vis*ramp(abs(change),16.,6.)*ramp(abs(height-front[:,1]),16.,6.)
        report['views'][str(slot)]=dict(
            used=int(np.count_nonzero(w)),
            scale=float(scam.scale),
            distanceMm=round(scam.distance_mm, 1) if scam.distance_mm else None,
        )
        cameras.append((slot,scam))
        shifts.append(change);weights.append(w);vertical.append(height)
    if weights:
        total=np.sum(weights,axis=0)
        shift=np.sum(np.array(weights)*shifts,axis=0)/np.maximum(total,1.e-8)
        height=np.sum(np.array(weights)*vertical,axis=0)/np.maximum(total,1.e-8)
        conf=np.minimum(total,1.)
        for key in ('orbital','brow','nose','lips','chin'):
            mask=regions[key][ids] & (conf>.05)
            if not mask.any():continue
            dy=height[mask]-front[mask,1]
            if key in ('orbital','brow'):
                correction=.37*np.clip(dy,-2.0,2.0)
            else:
                correction=.35*np.clip(dy-np.median(dy),-2.5,2.5)
                if key=='chin':
                    correction+=.28*np.clip(np.median(dy),-2.8,2.8)
                if key=='lips':
                    correction+=.10*np.clip(np.median(dy),-3.,3.)
            front[mask,1]+=conf[mask]*correction
        ring=regions['mouth'][ids] & ~regions['lips'][ids]
        front[ring,1]+=.15*conf[ring]*np.clip(height[ring]-front[ring,1],-3.,3.)
        # Jawline & mandibular angle vertical/depth alignment from profile view.
        side_jaw=(regions['cheek']|regions['parotid']|regions['zygomatic'])[ids]
        balance=side_jaw*conf*ramp(abs(x),18.,50.)*ramp(y,282.,238.)
        front[:,1]+=.90*balance*np.clip(height-front[:,1],-10.,10.)
        trust[:,1]=np.maximum(trust[:,1],2.0*balance)
        front[:,2]=shift
        trust[:,2]=conf*quality
        trust[regions['orbital'][ids],2]*=.75
        trust[regions['parotid'][ids],2]*=1.15
    fit,information,weights,inferred=all_observations(body,template,groups,ids,xy,observed,
        fcam,front_size,cameras,photos,side_points,side_sigma or {})
    skin=groups['skin'][ids]
    ears=groups['ears'][ids]
    auxiliary=skin & ~keep
    bound=np.full_like(fit,[2.8,3.2,3.2])
    bound[y<180.]=[2.8,3.8,3.6]
    bound[ears]=[2.2,3.2,3.2]
    bound[groups['skin'][ids]&~groups['skin_exterior'][ids]]=[3.,4.,3.]
    robust=bound*np.tanh(fit/bound)
    amount=np.where(auxiliary,.60,.065)[:,None]*np.minimum(information,1.)
    amount[~skin]=0.
    amount[NECK_ROWS]*=.28
    support=trust+amount
    front=np.divide(front*trust+robust*amount,support,out=front.copy(),where=support>0.)
    trust=support
    summed=np.sum(list(weights.values()),axis=0)
    route=np.full(len(ids),'',dtype='U20')
    route[skin]='skin'
    route[keep]='face'
    route[ears]='ear'
    route[NECK_ROWS]='neck'
    parts=['left_eye','right_eye','upper_teeth_and_gums','lower_teeth_and_gums','tongue']
    for key in parts:route[groups[key][ids]]=key
    if np.any(route=='') or len(np.unique(ids))!=len(ids):
        raise ValueError('GNM 추적점 부위와 번호를 확인해 주세요.')
    report['tracking']=dict(count=len(ids),contributing=int((summed>0.).sum()),
        routes={k:int((route==k).sum()) for k in np.unique(route).tolist()},
        rowMethods=route.tolist(),vertexIds=ids.tolist(),inferredOnly=inferred.tolist(),
        viewWeights={k:v.round(6).tolist() for k,v in weights.items()})
    size=np.clip(np.ptp(body[groups['pupils'],0])/66.,.8,1.25)
    limit=np.full_like(front,[7.5,8.5,6.5])
    limit[regions['orbital'][ids],2]=3.0
    limit[regions['brow'][ids],2]=3.5
    limit[regions['temple'][ids]]=[4.0,4.5,3.0]
    limit[regions['parotid'][ids]]=[6.5,7.5,5.5]
    limit[regions['chin'][ids],1]=11.0
    limit[regions['chin'][ids],2]=7.5
    front=np.clip(front,-limit*size,limit*size)
    delta=diffuse(body,template,groups,tri,ids,front,trust)
    def rigid_offset(key):
        rows=groups[key][ids]
        w=summed[rows]
        return (fit[rows]*w[:,None]).sum(0)/max(w.sum(),1.e-8)
    for prefix in ('left','right'):
        eye=groups[prefix+'_eye']
        center=front[eye[ids],:2].mean(0)
        orbit=groups[prefix+'_orbital_region']
        center[1]=.6*np.median(delta[orbit,1])+.4*center[1]
        anchor=np.r_[np.clip(center,-3.,3.),np.median(delta[orbit,2])]
        delta[eye]=anchor+.21*np.clip(rigid_offset(prefix+'_eye')-anchor,-1.8,1.8)
    jaw=[]
    for key in ('upper','lower'):
        name=key+'_teeth_and_gums'
        anchor=.60*np.median(delta[groups[key+'_lip']],axis=0)
        jaw.append(anchor+.22*np.clip(rigid_offset(name)-anchor,-2.,2.))
    teeth=np.mean(jaw,axis=0)
    delta[groups['upper_teeth_and_gums']|groups['lower_teeth_and_gums']]=teeth
    delta[groups['tongue']]=teeth+.16*np.clip(rigid_offset('tongue')-teeth,-2.,2.)
    wall=groups['mouth_sock'] & ~groups['skin_exterior']
    rim=groups['skin_exterior'] & (groups['upper_lip']|groups['lower_lip'])
    if wall.any():
        dist,ind=cKDTree(body[rim]).query(body[wall],k=8)
        delta[wall]=delta[rim][ind].mean(1)*ramp(dist[:,0],26.,0.)[:,None]
    def jaw_length(uv):
        return uv[96,1] - uv[[226,233],1].mean()
    dy=(jaw_length(fcam.project((body+delta)[ids]))-jaw_length(observed))/scale
    report['jaw']=fit_neck(body,template,groups,tri,ids,delta,cameras,photos,side_points,dy)
    for key,area in regions.items():
        q=area[ids]&valid
        if not q.any():continue
        report['regions'][key]=dict(front=int(q.sum()),side=int(np.count_nonzero(trust[q,2])),
          meanShiftMm=round(float(np.linalg.norm(delta[ids[q]],axis=1).mean()),3))
    return body+delta,report
