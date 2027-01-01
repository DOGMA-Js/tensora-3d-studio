"""Fit the native GNM identity, then resolve visible contours and ear cartilage.

The 729 GNM correspondences, foreground masks and texture projection share
one camera per trusted view. All geometry calculations use model millimetres.
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree

from runtime import HEAD
from body_head_camera import (
    PerspectiveCamera,
    _euler_front,
    indices,
    ramp,
    region_sets,
)


def _load_identity_basis():
    """Read native identity and facial expression modes in millimetres."""
    with np.load(HEAD, allow_pickle=False) as d:
        tpl_mm = d['template_vertex_positions'].astype(np.float64) * 1000.0
        basis_mm = d['vertex_identity_basis'].astype(np.float64) * 1000.0
        mirror = d['mirror_indices'].astype(np.int64)
        facial = [i for i, name in enumerate(d['expression_names'])
                  if name.startswith(('left_eye_region_', 'right_eye_region_', 'lower_face_region_'))]
        expr_mm = d['expression_basis'][facial]
        expr_mm *= 1000.
    return tpl_mm, basis_mm, expr_mm, mirror


def _front_mask(front_bgr):
    """Clean foreground binary mask of the frontal portrait photo."""
    border = np.median(
        np.vstack([front_bgr[0], front_bgr[: len(front_bgr) // 2, 0], front_bgr[: len(front_bgr) // 2, -1]]),
        axis=0,
    )
    diff = np.max(np.abs(front_bgr.astype(np.float32) - border.astype(np.float32)), axis=2)
    fg = (diff > 16.0).astype(np.uint8)
    n_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if n_labels <= 1:
        return fg
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mask = (labels == best).astype(np.uint8)
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))


# Initial reference rig in GNM millimetres. Scale and image centre are fitted
# in the native resolution of each photo, not shared between different crops.
PORTRAIT_DISTANCE_MM = 2200.
FRONT_PITCH = np.radians(2.)
PROFILE_YAW = np.radians(85.)
PROFILE_PITCH = np.radians(-2.)


def _register_pitch(vertices, template, ears, ids, observed, side_points, front, profiles):
    """Estimate head inclination relative to the rig from independent ear heights."""
    offsets = []
    for slot, sign in ((2, 1.), (6, -1.)):
        if slot not in profiles:
            continue
        use = ears[ids] & (template[ids, 0]*sign > 0.)
        if use.sum() < 6:
            continue
        xyz = vertices[ids[use]]
        lateral = profiles[slot]
        f = (front.project(xyz)-observed[use])[:, 1]/front.scale
        s = (lateral.project(xyz)-side_points[slot][use])[:, 1]/lateral.scale
        lever = (front.anchor-xyz) @ front.R[2]
        good = np.isfinite(f-s) & (lever > 40.)
        if good.sum() < 6:
            continue
        estimates = (f[good]-s[good])/lever[good]
        median = np.median(estimates)
        if np.median(abs(estimates-median)) < .025:
            offsets.append(float(median))
    # A single displaced helix is not a pose estimate. Do not let a missing
    # or conflicting profile change the inclination of the entire portrait.
    if (len(offsets) != 2 or offsets[0]*offsets[1] <= 0. or
            abs(offsets[0]-offsets[1]) > .055):
        return 0.
    shift = np.mean(offsets)
    reliability = ramp(abs(shift), .012, .048)
    return float(np.clip(.80*reliability*shift, -.12, .12))


def _fit_front_camera(verts_mm, template_mm, groups, ids, obs, *, fixed_inv_dist=None,
                      inclination=0.):
    """Solve pinhole perspective frontal camera (yaw, pitch, roll, scale, offset, inv_dist)."""
    eyes = groups['eyes'][ids]
    left, right = [obs[eyes & (sign * template_mm[ids, 0] > 0)].mean(0) for sign in (-1, 1)]
    u = right - left
    if u[0] < 5 or abs(u[1]) > 0.30 * u[0]:
        raise ValueError('얼굴 정면 사진의 기울기를 확인해 주세요.')
    roll0 = float(np.arctan2(u[1], u[0]))
    center = 0.5 * (left + right)
    eye = verts_mm[ids[eyes]].mean(0)
    eye_dist_3d = float(np.linalg.norm(
        verts_mm[ids[eyes & (template_mm[ids, 0] > 0)]].mean(0)[:2]
        - verts_mm[ids[eyes & (template_mm[ids, 0] < 0)]].mean(0)[:2]
    ))
    scale0 = float(np.linalg.norm(u) / max(eye_dist_3d, 20.0))

    # Calibrate on full visible facial features so front camera never drifts vertically on lips/chin.
    calib = (
        groups['eyes'] | groups['left_orbital_region'] | groups['right_orbital_region'] |
        groups['left_brow_region'] | groups['right_brow_region'] | groups['middle_brow_region'] |
        groups['forehead_region'] | groups['nose_region'] |
        groups['left_zygomatic_region'] | groups['right_zygomatic_region'] |
        groups['upper_lip'] | groups['lower_lip'] | groups['chin_region']
    )[ids] & (template_mm[ids, 2] > 40.0)
    pts3d = verts_mm[ids[calib]]
    pts2d = obs[calib]
    w_cal = np.where(
        (groups['eyes'] | groups['left_orbital_region'] | groups['right_orbital_region'] | groups['nose_region'])[ids[calib]],
        1.5, 0.9,
    )

    inv = 1./PORTRAIT_DISTANCE_MM if fixed_inv_dist is None else fixed_inv_dist

    def make_cam(v):
        roll, ratio, du, dv = v
        return PerspectiveCamera(
            R=_euler_front(0., FRONT_PITCH+inclination, roll),
            anchor=eye, scale=scale0*ratio, inv_dist=inv,
            offset=center+np.array([du, dv])*scale0,
        )

    def loss(v):
        roll, ratio, du, dv = v
        e = ((make_cam(v).project(pts3d)-pts2d)/scale0)*w_cal[:, None]
        return np.r_[e.ravel(), (roll-roll0)*55., (ratio-1.)*30., du*1.5, dv*1.5]

    sol = least_squares(loss, [roll0, 1., 0., 0.], loss='soft_l1', f_scale=2.,
                        bounds=([roll0-.14, .80, -10., -10.], [roll0+.14, 1.25, 10., 10.])).x
    return make_cam(sol)


def _native_side_camera(verts_mm, template_mm, groups, ids, points, slot, photo, *, fixed_inv_dist=None, front_fit=None):
    """Register image roll, centre and scale in the common lateral camera."""
    sign = 1.0 if slot == 2 else -1.0
    prefix = 'left_' if slot == 2 else 'right_'
    x, y, z = template_mm[ids].T
    upper_mask = (
        groups['forehead_region'] | groups[prefix + 'temple_region'] |
        groups[prefix + 'orbital_region'] | groups[prefix + 'brow_region'] |
        groups[prefix + 'eye'] | groups[prefix + 'zygomatic_region'] |
        (groups['nose_region'] & (template_mm[:, 1] > 250.0))
    )[ids] & (sign * x >= -5.0)
    lower_mask = (
        groups[prefix + 'cheek_region'] | groups['upper_lip'] | groups['lower_lip'] | groups['chin_region']
    )[ids] & (sign * x >= -6.0)
    ear_mask = groups["ears"][ids] & (sign * x > 0)
    mask = upper_mask | lower_mask | ear_mask
    eye = groups[prefix + 'eye'][ids]
    center = points[eye].mean(0)
    anchor = verts_mm[ids[eye]].mean(0)
    p = verts_mm[ids[mask]]
    measured = points[mask]
    w_pts = np.where(upper_mask[mask], 1.0, np.where(ear_mask[mask], .46, .50))

    if front_fit is not None and ear_mask.any():
        front_camera, frontal = front_fit
        # Ear height is also visible in front. This decouples small head roll
        # from a vertical shift of the pinna in a single side photograph.
        predicted = front_camera.project(verts_mm[ids[ear_mask]])
        dy = np.median(predicted[:, 1] - frontal[ear_mask, 1]) / front_camera.scale
        p[ear_mask[mask], 1] += np.clip(dy, -5., 5.)
        w_pts[ear_mask[mask]] = 1.52
        w_pts[groups['chin_region'][ids[mask]]] = 1.95

    first = np.flatnonzero(photo[1].any(1))[0]
    scale0 = float((center[1] - first) / max(verts_mm[:, 1].max() - anchor[1], 10.0))
    if scale0 < 0.1 or not np.isfinite(scale0):
        return None

    inv = 1./PORTRAIT_DISTANCE_MM if fixed_inv_dist is None else fixed_inv_dist

    def make_cam(v):
        roll, ratio, du, dv = v
        return PerspectiveCamera(
            R=_euler_front(sign*PROFILE_YAW, PROFILE_PITCH, roll),
            anchor=anchor, scale=scale0*ratio, inv_dist=inv,
            offset=center+np.array([du, dv])*scale0,
        )

    skull = groups['skin_exterior'] & ~groups['ears']
    local = verts_mm[skull]
    heights = verts_mm[:, 1].max() - verts_mm[skull, 1]
    rear_idx = np.array([
        np.argmin(np.where(np.abs(heights - h) < 3.0, local[:, 2], np.inf))
        for h in np.arange(25.0, 146.0, 4.0)
    ])
    rear = local[rear_idx]
    mask2 = photo[1]
    boundary = (mask2.shape[1] - 1 - mask2[:, ::-1].argmax(1)) if sign > 0 else mask2.argmax(1)

    def loss(v):
        cam = make_cam(v)
        e = ((cam.project(p) - measured) / scale0) * w_pts[:, None]
        q = cam.project(rear)
        side_err = (q[:, 0] - np.interp(q[:, 1], np.arange(len(boundary)), boundary)) / scale0
        roll, ratio, du, dv = v
        reg = [roll*68., (ratio-1.)*24., du*1.5, dv*1.5]
        return np.r_[e.ravel(), side_err*.25, reg]

    sol = least_squares(loss, [0., 1., 0., 0.], loss='soft_l1', f_scale=2.,
                        bounds=([-.085, .78, -12., -12.], [.085, 1.28, 12., 12.])).x
    cam = make_cam(sol)
    reproj = np.linalg.norm((cam.project(verts_mm[ids[upper_mask]]) - points[upper_mask]) / scale0, axis=1)
    if np.median(reproj) > 6.0:
        return None
    return cam


def _profile_contours(mask, slot):
    """Split lateral foreground contour into (anterior, posterior, crown_top)."""
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return np.empty((0, 2)), np.empty((0, 2)), np.empty((0, 2))
    contour = max(contours, key=cv2.contourArea)[:, 0, :].astype(float)
    h, w = mask.shape
    x, y = contour.T
    inside = (x > 1.5) & (x < w - 2.5) & (y > 1.5) & (y < h - 2.5)
    row_has = mask.any(1)
    left_edge = mask.argmax(1).astype(float)
    right_edge = (w - 1 - mask[:, ::-1].argmax(1)).astype(float)
    mid_x = 0.5 * (left_edge + right_edge)
    yi = np.clip(np.rint(y).astype(int), 0, h - 1)
    face_dir = 1.0 if slot == 6 else -1.0
    front_ok = inside & row_has[yi] & ((x - mid_x[yi]) * face_dir > 2.0)
    back_ok = inside & row_has[yi] & ((x - mid_x[yi]) * face_dir < -2.0)
    y_top = float(y[inside].min()) if inside.any() else 0.0
    crown_ok = inside & (y <= y_top + 0.14 * h)
    return contour[front_ok], contour[back_ok], contour[crown_ok]


def _silhouette_boundary_vertices(pts2d, valid_mask, bin_step=1.8, side='max'):
    """Select the outermost mesh vertices per vertical image bin."""
    idx = np.flatnonzero(valid_mask)
    if len(idx) < 8:
        return np.empty(0, dtype=int)
    v = pts2d[idx, 1]
    bins = np.floor((v - float(v.min())) / bin_step).astype(int)
    chosen = []
    for b in np.unique(bins):
        members = idx[bins == b]
        pick = int(np.argmax(pts2d[members, 0])) if side == 'max' else int(np.argmin(pts2d[members, 0]))
        chosen.append(members[pick])
    return np.asarray(chosen, dtype=int)


def _vertical_extremum_vertices(pts2d, valid_mask, bin_step=2.2, side='max'):
    """Select bottommost (side='max') or topmost (side='min') mesh vertices per u bin."""
    idx = np.flatnonzero(valid_mask)
    if len(idx) < 6:
        return np.empty(0, dtype=int)
    u = pts2d[idx, 0]
    bins = np.floor((u - float(u.min())) / bin_step).astype(int)
    chosen = []
    for b in np.unique(bins):
        members = idx[bins == b]
        pick = int(np.argmax(pts2d[members, 1])) if side == 'max' else int(np.argmin(pts2d[members, 1]))
        chosen.append(members[pick])
    return np.asarray(chosen, dtype=int)


def _front_scale_and_axes(verts_mm, pt_px, groups, ids):
    """Exact local frontal px/mm scale & image-plane axes from GNM's own projection."""
    eyes = groups['eyes'][ids]
    v_eye = verts_mm[ids[eyes]]
    p_eye = pt_px[ids[eyes]]
    left = v_eye[:, 0] < np.median(v_eye[:, 0])
    right = ~left
    dv = v_eye[right].mean(0) - v_eye[left].mean(0)
    dp = p_eye[right].mean(0) - p_eye[left].mean(0)
    dist3d = float(np.linalg.norm(dv[:2]))
    dist2d = float(np.linalg.norm(dp))
    scale = dist2d / max(dist3d, 10.0)
    u = dp / max(dist2d, 1.0)
    return scale, np.array([u, [-u[1], u[0]]])


def refine_native_detail(
    head, head_mm, template_mm, groups, tri, side, normal, mirror,
    *, fixed_inv_dist=None, use_expr=True,
):
    """Fit the 253-D identity, testing observed expression separately from shape."""
    from copy import copy
    from expression_fit import estimate, separate

    ids = indices()
    if (ids.shape != (729,) or not np.array_equal(ids, indices('edge_xxs'))
            or head.observed.shape != (len(ids), 2) or not np.isfinite(head.observed).all()):
        raise ValueError('GNM 기준점의 대응 정보를 확인해 주세요.')

    tpl_mm, basis_mm, expression, mirror_idx = _load_identity_basis()
    head.expression_offsets_mm = {}
    evidence, info = None, dict(applied=False, reason='disabled', channels=[])
    if use_expr:
        source_cam = _fit_front_camera(head_mm, tpl_mm, groups, ids, head.observed,
                                       fixed_inv_dist=fixed_inv_dist)
        evidence, info = estimate(head_mm, tpl_mm, basis_mm, expression, groups, ids,
                                  head.observed, source_cam, tri=tri)
    del expression

    # Keep the original camera/contour solution and symmetry prior. The second
    # solve changes only landmarks with confirmed temporary movement.
    reflected = basis_mm[:, mirror_idx, :].copy()
    reflected[:, :, 0] *= -1.
    basis = .5 * (basis_mm + reflected)
    del basis_mm, reflected

    def solve(subject):
        return _fit_identity(subject, tpl_mm, groups, tri, side, ids, basis, fixed_inv_dist)

    fitted, report = solve(head)
    report['expressionSeparation'] = info
    if evidence is not None:
        motion, field = evidence
        alternate = copy(head)
        alternate.cameras = list(head.cameras)
        alternate.observed = head.observed.astype(float) - motion
        try:
            candidate, _ = solve(alternate)
            fitted = separate(head, fitted, candidate, motion, field, ids, info, tpl_mm, tri)
        except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
            info.update(applied=False, reason='unstable-counterfit', error=type(exc).__name__)
    return fitted, report


def _fit_identity(head, tpl_mm, groups, tri, side, ids, B, fixed_inv_dist, *, skull=None):
    """Fit identity against 729 landmarks and the trusted photo contours."""
    K = B.shape[0]
    B_T = np.transpose(B, (1, 2, 0))  # (N, 3, K) for fast Jacobian contractions

    regions = region_sets(groups)
    skin_ext = groups['skin_exterior']
    ears = groups['ears']
    tx, ty, tz = tpl_mm.T

    # Prepare frontal silhouette contour tree.
    obs = head.observed.astype(float)
    fg_f = _front_mask(head.front)
    hf, wf = fg_f.shape
    cnts_f, _ = cv2.findContours(fg_f, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c_front = np.empty((0, 2))
    if cnts_f:
        c_front = max(cnts_f, key=cv2.contourArea)[:, 0, :].astype(float)
        in_c = (c_front[:, 0] > 2.0) & (c_front[:, 0] < wf - 3.0) & (c_front[:, 1] > 2.0) & (c_front[:, 1] < hf - 3.0)
        c_front = c_front[in_c]
    f_tree = cKDTree(c_front) if len(c_front) >= 40 else None

    # Auto can use both validated profiles. Explicit selection stays single-sided.
    side_slots = []
    if side in (2, 6) and head.side_points.get(side) is not None and side in head.profiles:
        side_slots.append((side, 1.0))
        other = 8 - side
        if (head.profile_side == 'auto' and other in head.profiles
                and other in getattr(head, 'validated_profiles', head.profiles)
                and head.side_points.get(other) is not None
                and head.detections.get(str(other), {}).get('detected')):
            side_slots.append((other, .90))
    side_data = {}
    for sl, sl_w in side_slots:
        s_mask = head.profiles[sl][1]
        h_s, w_s_img = s_mask.shape
        ant_c, post_c, crown_c = _profile_contours(s_mask, sl)
        side_data[sl] = dict(
            weight=sl_w,
            h=h_s,
            w=w_s_img,
            ant_curve=ant_c,
            post_curve=post_c,
            crown_curve=crown_c,
            ant_tree=cKDTree(ant_c) if len(ant_c) >= 40 else None,
            post_tree=cKDTree(post_c) if len(post_c) >= 40 else None,
            crown_tree=cKDTree(crown_c) if len(crown_c) >= 20 else None,
            face_dir=(1.0 if sl == 6 else -1.0),
            sign=(1.0 if sl == 2 else -1.0),
        )

    # Landmark weights for frontal view (eyes, brows, nose, lips, cheeks, jawline, chin, ears).
    x_id, y_id, z_id = tpl_mm[ids].T
    f_lm_mask = skin_ext[ids] & ((z_id > 25.0) | ears[ids]) & (y_id > 165.0)
    w_flm = f_lm_mask.astype(float) * np.where(ears[ids], 1.7, ramp(z_id, 25.0, 65.0))
    w_flm[regions['lips'][ids]] *= 3.2
    w_flm[regions['mouth'][ids]] *= 1.7
    w_flm[regions['chin'][ids]] *= 2.6
    w_flm[regions['nose'][ids]] *= 2.5
    w_flm[regions['orbital'][ids]] *= 2.4
    w_flm[regions['brow'][ids]] *= 2.0
    w_flm[regions['forehead'][ids]] *= 1.6
    w_flm[regions['cheek'][ids]] *= 1.9
    w_flm[regions['parotid'][ids]] *= 2.0

    # Centroid-centered ear vertex sets: preserve smooth fold-free ear cartilage anatomy
    # WITHOUT freezing the ears' world (X, Y, Z) position (which previously clamped skull/jaw PCA!).
    ear_L_ids = np.flatnonzero(ears & (tx > 0.0))[::4]
    ear_R_ids = np.flatnonzero(ears & (tx < 0.0))[::4]
    tpl_ear_L_rel = tpl_mm[ear_L_ids] - tpl_mm[ear_L_ids].mean(0, keepdims=True)
    tpl_ear_R_rel = tpl_mm[ear_R_ids] - tpl_mm[ear_R_ids].mean(0, keepdims=True)
    B_ear_L_rel = (B_T[ear_L_ids] - B_T[ear_L_ids].mean(0, keepdims=True)).reshape(-1, K)
    B_ear_R_rel = (B_T[ear_R_ids] - B_T[ear_R_ids].mean(0, keepdims=True)).reshape(-1, K)

    # Prepare back view (view4) outer silhouette if available to lock parietal skull roundness!
    has_back = 4 in head._aux_fits
    b_tree = None
    c_back = np.empty((0, 2))
    fit4_ref = None
    if has_back:
        fit4_ref, photo4, _, _ = head._aux_fits[4]
        b_mask = photo4[1]
        hb, wb = b_mask.shape
        cnts_b, _ = cv2.findContours(b_mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if cnts_b:
            c_back = max(cnts_b, key=cv2.contourArea)[:, 0, :].astype(float)
            in_cb = (c_back[:, 0] > 2.0) & (c_back[:, 0] < wb - 3.0) & (c_back[:, 1] > 2.0) & (c_back[:, 1] < hb - 3.0)
            c_back = c_back[in_cb]
        b_tree = cKDTree(c_back) if len(c_back) >= 40 else None

    eff_inv_dist = 1./PORTRAIT_DISTANCE_MM if fixed_inv_dist is None else fixed_inv_dist

    # Frequency-aware L2 prior on PCA identity coefficients:
    # Retain a smoothness prior while allowing the photo to select the range of each mode.
    idx_id = np.arange(K, dtype=float)
    prior_diag = 0.85 + 0.032 * idx_id + 0.00052 * (idx_id ** 2)

    if skull is not None:
        # Two independent, frequency-ordered GNM Body families.
        prior_diag[100:] = 1.4 * prior_diag[:100]
    beta = np.zeros(K, dtype=np.float64)
    cur_mm = tpl_mm.copy()
    fcam = None
    scams = {}
    sil_metrics = {}

    from photo_contours import boundary
    skin = tri[groups['skin'][tri].all(1)]

    # 8 fast alternating Gauss-Newton iterations (camera pose <-> 3DMM identity).
    for it in range(8):
        fcam = _fit_front_camera(cur_mm, tpl_mm, groups, ids, obs, fixed_inv_dist=eff_inv_dist)
        scams = {}
        for sl, _ in side_slots:
            sc = _native_side_camera(
                cur_mm, tpl_mm, groups, ids, head.side_points[sl], sl, head.profiles[sl],
                fixed_inv_dist=eff_inv_dist,
            )
            if sc is not None:
                scams[sl] = sc

        H_mat = np.diag(prior_diag)
        g_vec = -prior_diag * beta  # Pull beta smoothly toward 0 prior

        def accum(v_ids, err_mm_2d, J_norm_2x3, w_pts, huber_mm=3.5):
            """Accumulate weighted normal equations for 2D reprojection residuals."""
            nonlocal H_mat, g_vec
            if len(v_ids) == 0:
                return
            Jb = np.einsum('mij,mjk->mik', J_norm_2x3, B_T[v_ids])  # (M, 2, K)
            Jb_flat = Jb.reshape(-1, K)
            r_flat = err_mm_2d.reshape(-1)
            if skull is not None:
                # No neck profile or shoulder observation contributes to identity.
                w_pts = w_pts * (skull[v_ids] == 1.)
            w_flat = np.repeat(w_pts, 2)
            huber = 1.0 / np.sqrt(1.0 + (r_flat / huber_mm) ** 2)
            wt = w_flat * huber
            H_mat += (Jb_flat * wt[:, None]).T @ Jb_flat
            g_vec += (Jb_flat * wt[:, None]).T @ r_flat

        # 1) Frontal 729 landmarks
        f_proj = fcam.project(cur_mm)
        f_J = fcam.jacobian(cur_mm, normalized=True)
        f_err = (obs - f_proj[ids]) / fcam.scale
        sel_f = w_flm > 0.05
        accum(ids[sel_f], f_err[sel_f], f_J[ids[sel_f]], w_flm[sel_f] * 1.5, huber_mm=3.5)

        # Centroid-centered internal ear cartilage shape prior (ZERO global skull/jaw freeze!).
        w_ear_rel = 0.70
        cur_ear_L_rel = cur_mm[ear_L_ids] - cur_mm[ear_L_ids].mean(0, keepdims=True)
        cur_ear_R_rel = cur_mm[ear_R_ids] - cur_mm[ear_R_ids].mean(0, keepdims=True)
        r_ear_L = (tpl_ear_L_rel - cur_ear_L_rel).reshape(-1)
        r_ear_R = (tpl_ear_R_rel - cur_ear_R_rel).reshape(-1)
        H_mat += w_ear_rel * (B_ear_L_rel.T @ B_ear_L_rel + B_ear_R_rel.T @ B_ear_R_rel)
        g_vec += w_ear_rel * (B_ear_L_rel.T @ r_ear_L + B_ear_R_rel.T @ r_ear_R)

        # 2) Frontal outer silhouette (cranium, temples, cheekbones, jawline, chin bottom, neck)
        if f_tree is not None and it >= 1:
            in_f = (f_proj[:, 0] > 3) & (f_proj[:, 0] < wf - 4) & (f_proj[:, 1] > 3) & (f_proj[:, 1] < hf - 4)
            f_sil_ids = []
            ear_v_f = f_proj[ears, 1]
            ear_lo_f, ear_hi_f = float(ear_v_f.min()) - 4.0, float(ear_v_f.max()) + 4.0
            for sgn, st in ((-1.0, 'min'), (1.0, 'max')):
                pool_skin = (
                    skin_ext & ~ears & in_f & (tx * sgn > 12.0) & (ty > 122.0)
                    & ((f_proj[:, 1] < ear_lo_f) | (f_proj[:, 1] > ear_hi_f))
                )
                b_ids = _silhouette_boundary_vertices(f_proj, pool_skin, bin_step=1.6, side=st)
                if len(b_ids):
                    f_sil_ids.append(b_ids)
                pool_ear = ears & in_f & (tx * sgn > 40.0)
                e_ids = _silhouette_boundary_vertices(f_proj, pool_ear, bin_step=2.5, side=st)
                if len(e_ids):
                    f_sil_ids.append(e_ids)
            # Frontal crown top curve (locks egg-shaped upper skull height & roundness!)
            # Note: Do NOT match central chin bottom against c_front (foreground mask continues down neck).
            crown_f_pool = skin_ext & ~ears & in_f & (ty > 322.0)
            cf_ids = _vertical_extremum_vertices(f_proj, crown_f_pool, bin_step=1.8, side='min')
            if len(cf_ids):
                f_sil_ids.append(cf_ids)

            if f_sil_ids:
                fs_ids = np.unique(np.concatenate(f_sil_ids))
                # A vertex can win a sparse row bin while still being well
                # inside the rendered cheek. Only the visible shell may vote.
                edge = boundary(f_proj, skin, fg_f.shape)
                if len(edge):
                    fs_ids = fs_ids[cKDTree(edge).query(f_proj[fs_ids])[0] < .55*fcam.scale]
                dists_f, near_f = f_tree.query(f_proj[fs_ids])
                gap_f_mm = (c_front[near_f] - f_proj[fs_ids]) / fcam.scale
                dist_mm = dists_f / fcam.scale
                if it == 1:
                    sil_metrics['frontalBeforeMm'] = round(float(np.median(dist_mm)), 3)
                zone_w = np.where(
                    ears[fs_ids], 2.4,
                    np.where(
                        ty[fs_ids] > 322.0, 4.4,
                        np.where(
                            ty[fs_ids] > 275.0, 4.4,
                            np.where(ty[fs_ids] > 165.0, 4.8, 2.8),
                        ),
                    ),
                )
                wf_s = ramp(dist_mm, 24.0, 8.0) * ramp(ty[fs_ids], 122.0, 136.0) * zone_w
                accum(fs_ids, gap_f_mm, f_J[fs_ids], wf_s, huber_mm=2.4)

        # 2B) Back view (view4) outer silhouette with consistent perspective scale matching fcam!
        # Using fcam.scale + eff_inv_dist (instead of stale orthographic fit4_ref['scale'])
        # guarantees Front 00 and Back 04 agree 1:1 on parietal skull width without inflating temples!
        if b_tree is not None and fit4_ref is not None and it >= 1:
            scale_b = float(fcam.scale)
            z_anc_b = float(cur_mm[ears, 2].mean())
            denom_b = np.clip(1.0 - eff_inv_dist * (-(cur_mm[:, 2] - z_anc_b)), 0.5, 2.0)
            top_b = float(cur_mm[skin_ext, 1].max())
            cx_b = float(np.median(c_back[:, 0]))
            top_px_b = float(c_back[:, 1].min())
            bu = cx_b - scale_b * cur_mm[:, 0] / denom_b
            bv = top_px_b + scale_b * (top_b - cur_mm[:, 1]) / denom_b
            b_proj = np.column_stack((bu, bv))
            hb_i, wb_i = head._aux_fits[4][1][1].shape
            in_b = (bu > 3) & (bu < wb_i - 4) & (bv > 3) & (bv < hb_i - 4)
            ear_vb = bv[ears]
            ear_lo_b, ear_hi_b = float(ear_vb.min()) - 4.0, float(ear_vb.max()) + 4.0
            b_sil_ids = []
            for sgn, st in ((-1.0, 'max'), (1.0, 'min')):
                pool_b = (
                    skin_ext & ~ears & in_b & (tx * sgn > 16.0) & (ty > 126.0)
                    & ((bv < ear_lo_b) | (bv > ear_hi_b))
                )
                bids = _silhouette_boundary_vertices(b_proj, pool_b, bin_step=2.0, side=st)
                if len(bids):
                    b_sil_ids.append(bids)
            if b_sil_ids:
                bs_ids = np.unique(np.concatenate(b_sil_ids))
                dists_b, near_b = b_tree.query(b_proj[bs_ids])
                gap_bx = (c_back[near_b, 0] - b_proj[bs_ids, 0]) / scale_b
                gap_by = (c_back[near_b, 1] - b_proj[bs_ids, 1]) / scale_b
                dist_b_mm = dists_b / scale_b
                J_back = np.zeros((len(bs_ids), 2, 3), dtype=float)
                inv_db = 1.0 / denom_b[bs_ids]
                J_back[:, 0, 0] = -inv_db
                J_back[:, 1, 1] = -inv_db
                w_b = ramp(dist_b_mm, 24.0, 8.0) * np.where(ty[bs_ids] > 275.0, 2.8, 1.6)
                accum(bs_ids, np.column_stack((gap_bx, gap_by)), J_back, w_b, huber_mm=2.6)

        # 3) Lateral 729 landmarks + full brow-to-front-of-neck, submental, occiput/nape, and crown silhouettes
        #    jointly across ALL valid lateral views (primary side + opposite side when both exist!).
        side_weight_norm = sum(side_data[sl]['weight'] for sl in scams) if scams else 1.0
        for sl, scam_sl in scams.items():
            sd = side_data[sl]
            view_w = sd['weight'] / max(side_weight_norm, 1.0) * (1.25 if len(scams) > 1 else 1.0)
            s_proj = scam_sl.project(cur_mm)
            s_J = scam_sl.jacobian(cur_mm, normalized=True)
            pts_s = head.side_points[sl]
            sign_sl = sd['sign']
            face_dir_sl = sd['face_dir']
            h_s, w_s_img = sd['h'], sd['w']

            s_err = (pts_s - s_proj[ids]) / scam_sl.scale
            s_vis = skin_ext[ids] & (sign_sl * x_id >= -6.0) & ((z_id > 15.0) | ears[ids]) & (y_id > 165.0)
            w_slm = s_vis.astype(float) * np.where(ears[ids] & (sign_sl * x_id > 0), 1.4, ramp(sign_sl * x_id, -6.0, 12.0))
            w_slm[regions['lips'][ids]] *= 3.4
            # Downweight noisy lateral chin landmarks so exact pixel silhouette governs chin tip!
            w_slm[regions['chin'][ids]] *= 0.40
            w_slm[regions['nose'][ids]] *= 2.8
            w_slm[regions['orbital'][ids]] *= 2.2
            w_slm[regions['brow'][ids]] *= 2.0
            w_slm[regions['forehead'][ids]] *= 2.0
            w_slm[regions['parotid'][ids]] *= 2.0
            w_slm[regions['cheek'][ids]] *= 1.8
            sel_s = w_slm > 0.05
            accum(ids[sel_s], s_err[sel_s], s_J[ids[sel_s]], w_slm[sel_s] * 1.45 * view_w, huber_mm=3.2)

            if it >= 1:
                in_s = (s_proj[:, 0] > 3) & (s_proj[:, 0] < w_s_img - 4) & (s_proj[:, 1] > 3) & (s_proj[:, 1] < h_s - 4)
                ant_tree_sl = sd['ant_tree']
                post_tree_sl = sd['post_tree']
                crown_tree_sl = sd['crown_tree']
                ant_curve_sl = sd['ant_curve']
                post_curve_sl = sd['post_curve']
                crown_curve_sl = sd['crown_curve']

                outline_sl = boundary(s_proj, skin, head.profiles[sl][1].shape)
                if not len(outline_sl):
                    continue
                edge_tree = cKDTree(outline_sl)

                # 3A) Full Anterior Profile: Forehead -> Brow -> Nasal Bridge/Tip -> Lips -> Chin -> Front of Neck!
                # Exclude flared clavicle/shoulder stump below ty=122 mm.
                if ant_tree_sl is not None:
                    ant_pool = skin_ext & ~ears & in_s & (np.abs(tx) < 36.0) & (tz > 12.0) & (ty > 122.0)
                    ant_ids = _silhouette_boundary_vertices(
                        s_proj, ant_pool, bin_step=1.1, side=('max' if face_dir_sl > 0 else 'min')
                    )
                    ant_ids = ant_ids[edge_tree.query(s_proj[ant_ids])[0] < .55*scam_sl.scale]
                    if len(ant_ids) >= 12:
                        dists_a, near_a = ant_tree_sl.query(s_proj[ant_ids])
                        gap_a = (ant_curve_sl[near_a] - s_proj[ant_ids]) / scam_sl.scale
                        dist_a_mm = dists_a / scam_sl.scale
                        if it == 1 and sl == side:
                            sil_metrics['anteriorBeforeMm'] = round(float(np.median(dist_a_mm)), 3)
                        ya = ty[ant_ids]
                        band_w = np.where(
                            ya >= 292.0, 5.2,           # Forehead & brow curve
                            np.where(
                                ya >= 246.0, 5.4,       # Nasal bridge & tip
                                np.where(
                                    ya >= 210.0, 5.4,   # Philtrum & upper/lower lips
                                    np.where(
                                        ya >= 176.0, 6.4,  # Mentolabial groove & chin tip
                                        4.4,            # Front of neck / throat
                                    ),
                                ),
                            ),
                        )
                        wa = ramp(dist_a_mm, 24.0, 9.0) * ramp(ya, 122.0, 134.0) * band_w * view_w
                        accum(ant_ids, gap_a, s_J[ant_ids], wa, huber_mm=2.0)

                    # 3B) Submental Under-Chin Jawline strictly anterior to the throat (tz > 42, ty > 164)
                    # so mid-neck vertices NEVER get mistaken for the under-chin silhouette!
                    sub_pool = (
                        skin_ext & ~ears & in_s
                        & (np.abs(tx) < 62.0) & (ty > 164.0) & (ty < 226.0)
                        & (tz > 42.0) & (tz < 124.0)
                    )
                    sub_ids = _vertical_extremum_vertices(s_proj, sub_pool, bin_step=1.3, side='max')
                    sub_ids = sub_ids[edge_tree.query(s_proj[sub_ids])[0] < .55*scam_sl.scale]
                    if len(sub_ids) >= 6:
                        dists_su, near_su = ant_tree_sl.query(s_proj[sub_ids])
                        gap_su = (ant_curve_sl[near_su] - s_proj[sub_ids]) / scam_sl.scale
                        dist_su_mm = dists_su / scam_sl.scale
                        if it == 1 and sl == side:
                            sil_metrics['submentalBeforeMm'] = round(float(np.median(dist_su_mm)), 3)
                        w_su = ramp(dist_su_mm, 24.0, 9.0) * 5.8 * view_w
                        accum(sub_ids, gap_su, s_J[sub_ids], w_su, huber_mm=2.2)

                # 3C) Posterior Occiput & Nape (back of cranium down to lower nape, excluding shoulder stump)
                if post_tree_sl is not None:
                    post_pool = skin_ext & ~ears & in_s & (np.abs(tx) < 52.0) & (tz < 16.0) & (ty > 122.0)
                    post_ids = _silhouette_boundary_vertices(
                        s_proj, post_pool, bin_step=1.6, side=('min' if face_dir_sl > 0 else 'max')
                    )
                    post_ids = post_ids[edge_tree.query(s_proj[post_ids])[0] < .55*scam_sl.scale]
                    if len(post_ids) >= 12:
                        dists_p, near_p = post_tree_sl.query(s_proj[post_ids])
                        gap_p = (post_curve_sl[near_p] - s_proj[post_ids]) / scam_sl.scale
                        dist_p_mm = dists_p / scam_sl.scale
                        if it == 1 and sl == side:
                            sil_metrics['posteriorBeforeMm'] = round(float(np.median(dist_p_mm)), 3)
                        wp = ramp(dist_p_mm, 24.0, 9.0) * ramp(ty[post_ids], 122.0, 134.0) * 4.4 * view_w
                        accum(post_ids, gap_p, s_J[post_ids], wp, huber_mm=2.4)

                # 3D) Crown Dome (exact top-of-skull curve -> eliminates low crown!)
                if crown_tree_sl is not None:
                    crown_pool = skin_ext & ~ears & in_s & (ty > 322.0)
                    crown_ids = _vertical_extremum_vertices(s_proj, crown_pool, bin_step=1.6, side='min')
                    crown_ids = crown_ids[edge_tree.query(s_proj[crown_ids])[0] < .55*scam_sl.scale]
                    if len(crown_ids) >= 6:
                        dists_c, near_c = crown_tree_sl.query(s_proj[crown_ids])
                        gap_c = (crown_curve_sl[near_c] - s_proj[crown_ids]) / scam_sl.scale
                        dist_c_mm = dists_c / scam_sl.scale
                        if it == 1 and sl == side:
                            sil_metrics['crownBeforeMm'] = round(float(np.median(dist_c_mm)), 3)
                        wc = ramp(dist_c_mm, 24.0, 9.0) * 5.2 * view_w
                        accum(crown_ids, gap_c, s_J[crown_ids], wc, huber_mm=2.4)

        # Solve damped Gauss-Newton update for identity vector beta.
        step_beta = np.linalg.solve(H_mat, g_vec)
        # Allow unusual identities. Damping and the measured contours supply
        # a continuous prior without clipping each mode to a generic range.
        beta += .85*step_beta
        cur_mm = tpl_mm + np.tensordot(beta, B, axes=([0], [0]))

    scam = scams.get(side)
    if scam is not None:
        sd_p = side_data[side]
        ant_tree = sd_p['ant_tree']
        post_tree = sd_p['post_tree']
        crown_tree = sd_p['crown_tree']
        face_dir = sd_p['face_dir']
        h_s, w_s_img = sd_p['h'], sd_p['w']
    else:
        ant_tree = post_tree = crown_tree = None
        face_dir = 1.0
        h_s = w_s_img = 0

    # Estimate the remaining neck tilt on the primary profile.
    if skull is None and scam is not None and ant_tree is not None and post_tree is not None:
        s_proj_n = scam.project(cur_mm)
        s_mask_n = head.profiles[side][1]
        h_sn, w_sn = s_mask_n.shape
        y_samples = np.linspace(112.0, 172.0, 10)
        z_obs_mid, y_valid = [], []
        for yv in y_samples:
            band = skin_ext & ~ears & (np.abs(ty - yv) < 4.5) & (np.abs(tx) < 48.0)
            if band.sum() < 12:
                continue
            v_row = int(np.clip(round(float(np.median(s_proj_n[band, 1]))), 2, h_sn - 3))
            row_px = np.flatnonzero(s_mask_n[v_row] > 0)
            if len(row_px) < 20:
                continue
            u_obs_mid = 0.5 * (float(row_px[0]) + float(row_px[-1]))
            u_mesh_mid = 0.5 * (float(s_proj_n[band, 0].min()) + float(s_proj_n[band, 0].max()))
            dz_mid = (u_obs_mid - u_mesh_mid) * face_dir / scam.scale
            if abs(dz_mid) < 16.0:
                z_obs_mid.append(dz_mid)
                y_valid.append(yv)
        if len(y_valid) >= 4:
            yv_arr = np.asarray(y_valid, dtype=float)
            dz_arr = np.asarray(z_obs_mid, dtype=float)
            pivot_y = 182.0
            dy_rel = pivot_y - yv_arr
            slope = float(np.sum(dy_rel * dz_arr) / max(np.sum(dy_rel ** 2), 1.0))
            slope = float(np.clip(slope, -0.14, 0.14))
            neck_w = 1.0 - ramp(ty, 132.0, 184.0)
            dz_neck = np.clip(slope * np.maximum(pivot_y - ty, 0.0) * neck_w, -6.5, 6.5)
            cur_mm[:, 2] += dz_neck

    from photo_contours import camera_record, fair_crown, refine, select_camera
    inclination = _register_pitch(cur_mm, tpl_mm, ears, ids, obs, head.side_points, fcam, scams)
    masks = {0: fg_f}
    observations = {0: obs}
    cams = {}
    trials = {}
    for slot in [0, *scams]:
        if slot:
            masks[slot] = head.profiles[slot][1]
            observations[slot] = head.side_points[slot]

        def fit(inv):
            if slot == 0:
                return _fit_front_camera(cur_mm, tpl_mm, groups, ids, obs, fixed_inv_dist=inv, inclination=inclination)
            return _native_side_camera(cur_mm, tpl_mm, groups, ids, observations[slot],
                                       slot, head.profiles[slot], fixed_inv_dist=inv,
                                       front_fit=(cams[0], obs))

        chosen, sweep = select_camera(cur_mm, tpl_mm, groups, ids, skin, slot,
                                      observations[slot], masks[slot], fit, eff_inv_dist)
        if chosen is not None:
            cams[slot] = chosen
            trials[str(slot)] = sweep

    # The coarse identity separates camera errors from individual anatomy.
    # Refine each trusted view before solving the local displacement field.
    from photo_camera import calibrate, angles, check_views
    from jaw_fit import match_jaw
    from photo_contours import register_crop

    calibration = {}

    def fit_views(vertices, views, stage):
        for sl, cam in views.items():
            views[sl], info = calibrate(vertices, tpl_mm, groups, ids, skin, cam,
                                        masks[sl], observations[sl], sl, head.side_sigma.get(sl))
            calibration.setdefault(str(sl), {})[stage] = info

    def solve_detail(seed, views):
        laterals = {s: c for s, c in views.items() if s}
        points, contour = refine(seed, tpl_mm, groups, ids, skin, views,
                                 masks, observations, head.side_sigma, head.front, skull=skull)
        points, jaw = match_jaw(points, tpl_mm, groups, skin, views, masks, head.front, skull=skull)
        points, crown = fair_crown(points, tpl_mm, groups, skin, views, masks)
        for sl in laterals:
            views[sl] = register_crop(points, groups, skin, views[sl], masks[sl])
        return points, views, contour, jaw, crown

    proposed = cams.copy()
    fit_views(cur_mm, proposed, 'beforeDetail')
    changed = any(proposed[sl] is not cams[sl] for sl in cams)
    selected = solve_detail(cur_mm, cams)
    accepted, scores = False, {}
    if changed:
        candidate = solve_detail(cur_mm, proposed)
        accepted, scores = check_views(selected[:2], candidate[:2], groups, skin, masks)
        if accepted:
            selected = candidate
    cur_mm, cams, contour_info, jaw_info, crown_info = selected
    # Choose and freeze the skull before fitting either pinna. Ear motion
    # cannot select a different contour solution or feed back into the crown.
    ear_info = {}
    laterals = {sl: cams[sl] for sl in (2, 6) if sl in cams}
    if head.detail and laterals:
        from ear_fit import fit_ears
        cur_mm, ear_info = fit_ears(head, cur_mm, tpl_mm, groups, tri, ids, cams[0], laterals)
    for info in calibration.values():
        if info['beforeDetail']['applied'] and not accepted:
            info['beforeDetail'].update(applied=False, reason='cross-view-regression')
    # Freeze the shared shape. Small residual pose changes now affect texture
    # registration only and must independently pass the same acceptance tests.
    fit_views(cur_mm, cams, 'afterDetail')
    rear_info = None
    if has_back:
        from rear_profile import rear_camera
        rear = rear_camera(cur_mm, tpl_mm, groups, skin, photo4[1], fit4_ref, fixed_inv_dist=eff_inv_dist)
        rear_info = dict(applied=False, mode='texture-only', registered=rear is not None)
        if rear is not None:
            masks[4] = photo4[1]
            cams[4] = register_crop(cur_mm, groups, skin, rear, masks[4])
    for sl, cam in cams.items():
        calibration.setdefault(str(sl), {})['anglesDeg'] = np.degrees(angles(cam)).round(5).tolist()
    fcam = cams[0]
    scams = {sl: cams[sl] for sl in (2, 6) if sl in cams}
    scam = scams.get(side)
    head.photo_cameras = cams
    f_proj = fcam.project(cur_mm)
    lip_m = regions['lips'][ids]
    front_lip_err = float(np.median(np.linalg.norm((obs[lip_m] - f_proj[ids[lip_m]]) / fcam.scale, axis=1)))
    if f_tree is not None:
        ear_v = f_proj[ears, 1]
        ear_lo, ear_hi = float(ear_v.min()) - 6.0, float(ear_v.max()) + 6.0
        in_f = (f_proj[:, 0] > 3) & (f_proj[:, 0] < wf - 4) & (f_proj[:, 1] > 3) & (f_proj[:, 1] < hf - 4)
        fs_all = []
        for sgn, st in ((-1.0, 'min'), (1.0, 'max')):
            pool = skin_ext & ~ears & in_f & (tx * sgn > 12.0) & (ty > 105.0) & ((f_proj[:, 1] < ear_lo) | (f_proj[:, 1] > ear_hi))
            b_ids = _silhouette_boundary_vertices(f_proj, pool, bin_step=2.0, side=st)
            if len(b_ids):
                fs_all.append(f_tree.query(f_proj[b_ids])[0] / fcam.scale)
        if fs_all:
            sil_metrics['frontalAfterMm'] = round(float(np.median(np.concatenate(fs_all))), 3)

    side_lip_err = None
    if scam is not None:
        s_proj = scam.project(cur_mm)
        pts_s = head.side_points[side]
        side_lip_err = float(np.median(np.linalg.norm((pts_s[lip_m] - s_proj[ids[lip_m]]) / scam.scale, axis=1)))
        in_s = (s_proj[:, 0] > 3) & (s_proj[:, 0] < w_s_img - 4) & (s_proj[:, 1] > 3) & (s_proj[:, 1] < h_s - 4)
        if ant_tree is not None:
            ant_ids = _silhouette_boundary_vertices(
                s_proj, skin_ext & ~ears & in_s & (np.abs(tx) < 36.0) & (tz > 12.0) & (ty > 122.0),
                bin_step=1.2, side=('max' if face_dir > 0 else 'min'),
            )
            if len(ant_ids) >= 10:
                sil_metrics['anteriorAfterMm'] = round(float(np.median(ant_tree.query(s_proj[ant_ids])[0]) / scam.scale), 3)
            sub_ids = _vertical_extremum_vertices(
                s_proj, skin_ext & ~ears & in_s & (np.abs(tx) < 62.0) & (ty > 164.0) & (ty < 226.0) & (tz > 42.0) & (tz < 124.0),
                bin_step=1.5, side='max',
            )
            if len(sub_ids) >= 6:
                sil_metrics['submentalAfterMm'] = round(float(np.median(ant_tree.query(s_proj[sub_ids])[0]) / scam.scale), 3)
        if post_tree is not None:
            post_ids = _silhouette_boundary_vertices(
                s_proj, skin_ext & ~ears & in_s & (np.abs(tx) < 52.0) & (tz < 16.0) & (ty > 122.0),
                bin_step=1.8, side=('min' if face_dir > 0 else 'max'),
            )
            if len(post_ids) >= 10:
                sil_metrics['posteriorAfterMm'] = round(float(np.median(post_tree.query(s_proj[post_ids])[0]) / scam.scale), 3)
        if crown_tree is not None:
            crown_ids = _vertical_extremum_vertices(s_proj, skin_ext & ~ears & in_s & (ty > 322.0), bin_step=1.8, side='min')
            if len(crown_ids) >= 6:
                sil_metrics['crownAfterMm'] = round(float(np.median(crown_tree.query(s_proj[crown_ids])[0]) / scam.scale), 3)

    # align_cameras reprojects again after mesh protection and any repair.
    head.pt = f_proj.astype('f')
    head.cameras[0] = (head.cameras[0][0], head.pt, head.cameras[0][2])

    report = dict(
        method='native-gnm-3dmm-253-multiview',
        frontScale=round(float(fcam.scale), 4),
        frontDistanceMm=round(fcam.distance_mm, 1) if fcam.distance_mm else None,
        frontLipMedianMm=round(front_lip_err, 3),
        sideLipMedianMm=round(side_lip_err, 3) if side_lip_err is not None else None,
        betaNorm=round(float(np.linalg.norm(beta)), 3),
        betaMaxAbs=round(float(np.max(np.abs(beta))), 3),
        exprNorm=0.0,  # No expression coefficients baked into the identity basis.
        sideViewsUsed=sorted(scams.keys()),
        cameras={str(sl): camera_record(cam, masks[sl].shape[1]) for sl, cam in cams.items()},
        referenceRig=dict(distanceMm=round(1./eff_inv_dist, 3) if eff_inv_dist else None,
                           frontPitchDeg=float(np.degrees(FRONT_PITCH)),
                           profileYawDeg=float(np.degrees(PROFILE_YAW)),
                           profilePitchDeg=float(np.degrees(PROFILE_PITCH)),
                           headInclinationDeg=round(float(np.degrees(inclination)), 4)),
        photoCalibration=calibration,
        detailSelection=dict(attempted=changed, applied=accepted, contourMm=scores),
        distanceTrials=trials, contourFit=contour_info, earFit=ear_info, rearFit=rear_info,
        views=({str(sl): dict(scale=round(float(sc.scale), 4),
                              distanceMm=round(sc.distance_mm, 1) if sc.distance_mm else None)
                for sl, sc in sorted(scams.items())}),
        alarFit={}, jawFit=jaw_info, crownFit=crown_info, silhouettes=sil_metrics,
        regions={},
        tracking=dict(count=len(ids), vertexIds=ids.tolist()),
    )
    if skull is not None:
        report.update(method='gnm-body-face-100', coefficientDelta=beta[:100].tolist(), cranialDelta=beta[100:].tolist())
    diff_tpl = cur_mm - tpl_mm
    for key, area in regions.items():
        q = area[ids] & skin_ext[ids]
        if q.any():
            report['regions'][key] = dict(
                front=int(q.sum()),
                side=int(q.sum()),
                meanShiftMm=round(float(np.linalg.norm(diff_tpl[ids[q]], axis=1).mean()), 3),
            )
    return cur_mm, report
