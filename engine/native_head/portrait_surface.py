"""Combined portraits. Preserve the body topology, split UVs only at ear seams."""
import json
import cv2
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from body_views import bake, ramp
from body import normals

TILE=1024
ROW=2304


def _fit_similarity(src_mm, dst_mm, weights=None):
    """Weighted Kabsch similarity transform: dst ~= s * (src @ R.T) + t."""
    if weights is None:
        w = np.ones(len(src_mm), dtype=float)
    else:
        w = np.asarray(weights, dtype=float)
    w = w / np.maximum(w.sum(), 1e-12)
    mu_s = (w[:, None] * src_mm).sum(0)
    mu_d = (w[:, None] * dst_mm).sum(0)
    cs = src_mm - mu_s
    cd = dst_mm - mu_d
    cov = (cs * w[:, None]).T @ cd
    u, svals, vt = np.linalg.svd(cov)
    d_sign = np.linalg.det(vt.T @ u.T)
    R = vt.T @ np.diag([1.0, 1.0, 1.0 if d_sign >= 0 else -1.0]) @ u.T
    var_s = float(np.sum(w * np.sum(cs ** 2, axis=1)))
    trace_cov = float(svals[0] + svals[1] + (1.0 if d_sign >= 0 else -1.0) * svals[2])
    scale = float(np.clip(trace_cov / max(var_s, 1e-9), 0.72, 1.38))
    t = mu_d - scale * (mu_s @ R.T)
    return scale, R, t


def _neck_collar_blend(template_mm, groups, tri):
    """C2-smooth neck collar mask: 0.0 at body boundary (y<=135mm) -> 1.0 above mid-neck (y>=175mm)."""
    y = template_mm[:, 1]
    alpha = ramp(y, 138.0, 174.0)
    skin_tri = tri[groups['skin'][tri].all(1)]
    a = skin_tri.ravel(); b = skin_tri[:, [1, 2, 0]].ravel()
    elen = np.linalg.norm(template_mm[a] - template_mm[b], axis=1)
    ew = 1.0 / np.clip(elen, 0.5, 8.0)
    graph = coo_matrix((ew, (a, b)), shape=(len(template_mm), len(template_mm))).tocsr()
    graph = graph + graph.T
    deg = np.maximum(np.asarray(graph.sum(1)).ravel(), 1e-9)
    pin_zero = y <= 135.5
    pin_one = (y >= 176.0) | (~groups['skin_exterior'] & (y > 165.0))
    for _ in range(8):
        alpha = 0.5 * alpha + 0.5 * ((graph @ alpha) / deg)
        alpha[pin_zero] = 0.0
        alpha[pin_one] = 1.0
    return np.clip(alpha, 0.0, 1.0)


def apply_shape(head,model,v):
    """Attach the independent Multi-View 253-D GNM 3DMM head cleanly onto the full-body mesh."""
    result=v
    report=dict(mode='combined-detached-3dmm-head', percent=head.percent, earDetail=head.detail)
    if not (head.percent or head.detail):
        return result,report
    from profile_symmetry import select_side,frame
    from identity import _protect
    template,groups,tri,_=head.surface
    template_mm=template.astype(float)*1000.
    body_head_mm=v[head.mapping].astype(float)*1000.
    mirror=head.mirror
    normal,origin=frame(body_head_mm,template_mm,groups,mirror)
    side,profile=select_side(head,body_head_mm)
    report['profile']=profile
    profile.update(planeNormal=normal.tolist(),offsetMm=float(origin))
    result=v.copy()
    align_xform=None
    if head.percent:
        cache = getattr(head, '_native_detail_cache', None)
        if cache is None:
            from face_detail import refine_native_detail
            head_mm_native = head.vertices.astype(float) * 1000.
            normal_native, _ = frame(head_mm_native, template_mm, groups, mirror)
            target_native_mm, face_raw = refine_native_detail(
                head, head_mm_native, template_mm, groups, tri, side, normal_native, mirror
            )
            if not np.isfinite(target_native_mm).all():
                raise ValueError('얼굴 정점 위치를 확인해 주세요.')
            _protect(template_mm, target_native_mm, tri)
            cache = (target_native_mm.copy(), head.pt.copy(), json.loads(json.dumps(face_raw)))
            head._native_detail_cache = cache
        target_native_mm, cached_pt, face = cache[0].copy(), cache[1].copy(), json.loads(json.dumps(cache[2]))
        head.pt = cached_pt
        head.cameras[0] = (head.cameras[0][0], head.pt, head.cameras[0][2])

        # Align the solved standalone 253-D GNM head onto the full-body head frame
        # via weighted similarity (scale, rotation, translation) preserving body-to-head proportions.
        ty = template_mm[:, 1]
        anchor = groups['skin_exterior'] & ~groups['ears'] & (ty > 152.0) & (ty < 385.0)
        w_anc = np.where((ty[anchor] > 185.0) & (ty[anchor] < 355.0), 1.4, 0.8)
        scale_b, R_b, t_b = _fit_similarity(target_native_mm[anchor], body_head_mm[anchor], weights=w_anc)
        align_xform = (scale_b, R_b, t_b)
        aligned_native_mm = scale_b * (target_native_mm @ R_b.T) + t_b

        # Blend smoothly from 0% at the lower neck/clavicle body boundary (y<=135.5mm)
        # to 100% across the entire upper neck, jaw, chin, lips, ears and skull (y>=176mm).
        neck_alpha = _neck_collar_blend(template_mm, groups, tri)
        blend = neck_alpha * (head.percent / 100.)
        target_body_mm = body_head_mm + blend[:, None] * (aligned_native_mm - body_head_mm)
        if not np.isfinite(target_body_mm).all():
            raise ValueError('얼굴 정점 위치를 확인해 주세요.')
        non_ear_tri = tri[~groups['ears'][tri].any(1)]
        fixed, minimum = _protect(body_head_mm, target_body_mm, non_ear_tri)
        delta = target_body_mm - body_head_mm
        result[head.mapping] = target_body_mm / 1000.
        face.update(
            percent=head.percent,
            bodyScale=round(float(scale_b), 4),
            protectedTriangles=fixed,
            minProjectedAreaRatio=minimum,
            maxMm=float(np.linalg.norm(delta, axis=1).max()),
            detection=head.detections,
        )
        report['face'] = face
    if head.detail and not head.percent:
        from profile_symmetry import refine_ears
        refine_ears(head, model, result, side, normal, mirror, report)
    elif head.detail:
        report['ears'] = face.get('earFit', {})
    if head.percent:
        _profile_usage(profile, face)
    if head.percent or head.detail:
        # Transform the final stitched head back into native GNM coordinates so
        # 360-degree side/rear camera alignment & smooth under-jaw blending match standalone mode.
        stitched_mm = result[head.mapping].astype(float) * 1000.
        if align_xform is not None:
            scale_b, R_b, t_b = align_xform
            solved_native = ((stitched_mm - t_b) @ R_b) / scale_b / 1000.
        else:
            s0, R0, t0 = _fit_similarity(body_head_mm, template_mm)
            solved_native = (s0 * (stitched_mm @ R0.T) + t0) / 1000.
        head.align_cameras(solved_native)
    if head.percent:
        source=head.mapping[face['tracking']['vertexIds']]
        moved=np.linalg.norm(result[source].astype(float)-v[source],axis=1)*1000.
        face['tracking']['movedMm']=moved.round(5).tolist()
    return result,report


def _profile_usage(profile, face):
    for slot, item in profile['sides'].items():
        item['used'] = int(slot) in face['sideViewsUsed']
        if item['used']:
            item.update(available=True, reason=None)
        elif item.get('available') and profile['requested'] in ('auto', slot):
            item.update(available=False, reason='camera_solve_failed')
    if profile['selected'] not in face['sideViewsUsed']:
        profile['selected'] = next(iter(face['sideViewsUsed']), None)
        profile['fallback'] = None if profile['selected'] else 'front-only'


def apply_shape_native(head, base_vertices):
    """Refine directly on the native GNM Head mesh (17,821 verts) without Body T-pose."""
    result = base_vertices.astype(float).copy()
    report = dict(mode='native-gnm-head', percent=head.percent, earDetail=head.detail)
    if not (head.percent or head.detail):
        return result, report
    from profile_symmetry import select_side, frame
    from identity import _protect
    template, groups, tri, _ = head.surface
    template_mm = template.astype(float) * 1000.
    head_mm = result * 1000.
    mirror = head.mirror
    normal, origin = frame(head_mm, template_mm, groups, mirror)
    side, profile = select_side(head, head_mm)
    report['profile'] = profile
    profile.update(planeNormal=normal.tolist(), offsetMm=float(origin))
    if head.percent:
        from face_detail import refine_native_detail
        distance = getattr(head, 'camera_distance_mm', None)
        target, face = refine_native_detail(head, head_mm, template_mm, groups, tri, side, normal, mirror,
                                            fixed_inv_dist=1./distance if distance else None)
        if not np.isfinite(target).all():
            raise ValueError('얼굴 정점 위치를 확인해 주세요.')
        fixed, minimum = _protect(template_mm, target, tri)
        _profile_usage(profile, face)
        delta = (target - template_mm) * (head.percent / 100.)
        result = (template_mm + delta) / 1000.
        face.update(percent=head.percent, protectedTriangles=fixed, minProjectedAreaRatio=minimum,
                    maxMm=float(np.linalg.norm(delta, axis=1).max()), detection=head.detections)
        report['face'] = face
    if head.detail:
        report['ears'] = report.get('face', {}).get('earFit') or {
            str(k): dict(applied=False, reason='no-trusted-profile' if side is None else 'identity-zero')
            for k in (2, 6)}
    if head.percent:
        source = face['tracking']['vertexIds']
        moved = np.linalg.norm(result[source] - base_vertices[source], axis=1) * 1000.
        face['tracking']['movedMm'] = moved.round(5).tolist()
    return result, report


def visibility(xy,z,tri):
    """Depth of the nearest incident profile surface at each sample, in mm."""
    # Query the projected triangles at vertex positions, avoiding fixed-pixel
    # z-buffer bias on the steep, self-occluding rim of the auricle.
    from scipy.spatial import cKDTree
    tree=cKDTree(xy)
    front=z.copy()
    a,b,c=xy[tri].transpose(1,0,2)
    u=b-a;v=c-a
    det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    center=(a+b+c)/3
    radius=np.linalg.norm(xy[tri]-center[:,None],axis=2).max(1)
    near=tree.query_ball_point(center,radius+1.e-5)
    which=np.repeat(np.arange(len(near)),list(map(len,near)))
    idx=np.concatenate(near.tolist()).astype(int)
    good=abs(det[which])>1.e-8
    idx,which=idx[good],which[good]
    d=xy[idx]-a[which]
    s=(d[:,0]*v[which,1]-d[:,1]*v[which,0])/det[which]
    t=(u[which,0]*d[:,1]-u[which,1]*d[:,0])/det[which]
    bary=np.column_stack([1-s-t,s,t])
    valid=bary.min(1)>-1.e-5
    depth=(z[tri[which]]*bary).sum(1)
    np.maximum.at(front,idx[valid],depth[valid])
    return 1-ramp(front-z,.35,1.8)


def profile_border(head):
    """Give both copies of each UV seam the same local, profile-only colour."""
    template,groups,tri,_=head.surface
    ears=groups['ears']
    rim=np.zeros(len(ears),bool)
    rim[tri[ears[tri].any(1)].ravel()]=True
    rim &= ~ears
    colour=np.zeros_like(template,dtype=float)
    for sign,col in ((1,1),(-1,3)):
        image,xy,_=head.cameras[col]
        side=template[:,0]*sign>0
        ear=side&ears
        lo,hi=xy[ear].min(0),xy[ear].max(0)
        center=(lo+hi)/2
        extent=np.maximum(hi-lo,1.)
        # Estimate the adjacent skin just outside the pinna, in the same
        # photograph. Avoid the rim and the ear canal when filling its back.
        q=(xy-center)/extent
        ring=np.linalg.norm(q,axis=1)
        samples=side&~ears&groups['skin_exterior']&(ring>.58)&(ring<.96)&(head.ear_valid[col-1]>.65)
        if samples.sum()<8:samples=ear
        bgr=cv2.remap(image,xy[samples,None,:].astype('f'),None,cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)[:,0].astype(float)
        median=np.median(bgr,axis=0)
        near=q[side&rim,None,:]-q[samples][None,:,:]
        weight=np.exp(-np.sum(near**2,axis=2)/.45)
        colour[side&rim]=(weight@np.clip(bgr,median-28,median+28)+median*3)/(weight.sum(1)[:,None]+3)
    return rim,colour


def profile_tile(head,slot,sign,native,faces,coords):
    """Blend each lateral pinna with its directly visible frontal rim."""
    image,pts,_=head.cameras[slot//2]
    xy=pts[native].astype(float)
    # Visibility is calibrated in the original photo space, before body deformation.
    pos=head.vertices.astype(float)
    ear=head.surface[1]['ears'][native]
    cam = getattr(head, 'photo_cameras', {}).get(slot)
    axis = cam.R[2] if cam is not None else np.array([sign, 0., 0.])
    surface_normals = normals(pos, head.surface[2])[native]
    normal = surface_normals @ axis
    visible = visibility(xy, (pos[native] @ axis)*1000, faces)
    lateral = visible * head.ear_valid[slot//2-1][native]
    confidence = lateral*ramp(normal, -.06, .22)
    # A profile cannot describe the far side. Extend muted local skin along
    # the mesh there rather than projecting a duplicate ear on the back.
    samples=cv2.remap(image,xy.astype('f')[:,None],None,cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)[:,0].astype(float)
    support=confidence>.7
    if not support.any():support=head.ear_valid[slot//2-1][native]>.1
    if not support.any():
        raise ValueError('귀가 보이는 측면 사진을 확인해 주세요.')
    prior=np.median(samples[support],axis=0)
    a=faces.ravel();b=faces[:,[1,2,0]].ravel()
    adj=coo_matrix((np.ones(len(a)),(a,b)),shape=(len(native),)*2).tocsr()
    adj=adj+adj.T
    force=(confidence**3)*8.
    base=diags(adj.sum(1).A1+force+.24)-adj
    smooth=spsolve(base,force[:,None]*samples+.24*prior)
    # Interpolating the strongly shifted profile UV over attachment triangles
    # would stretch an isolated strip of bright cartilage across the scalp.
    seam,border=head.ear_border
    connected=faces[seam[native][faces].any(1)]
    join=np.unique(connected)
    smooth[join]=confidence[join,None]*samples[join]+(1-confidence[join,None])*smooth[join]
    confidence[join]=0.
    if cam is not None and hasattr(head, 'lobe_source'):
        confidence[join] = head.lobe_source[native[join]]
    smooth[~ear]=border[native[~ear]]
    images = [image]
    attrs = []
    frontal = np.zeros_like(confidence)
    if cam is not None and hasattr(head, 'front_visibility'):
        # At the very front of a pinna the side photograph is highly oblique.
        # Use the calibrated front camera only where the cheek does not hide it.
        front = head.photo_cameras[0]
        incidence = surface_normals @ front.R[2]
        frontal = (head.front_visibility[native] * ramp(head.surface[3][native], .4, 3.)
                   * ramp(incidence, .025, .48) * (1. - ramp(normal, .52, .90)) * ear)
        lo, hi = np.percentile(pos[native[ear], 1], [2.,98.])
        height = (pos[native, 1]-lo)/max(hi-lo,1.e-6)
        bowl = ramp(height, .18, .32)*ramp(height, .73, .54)
        frontal *= 1.-lateral*ramp(normal, .01, .25)*bowl
        frontal[join] = 0.
        images.append(head.cameras[0][0])
        attrs.append(np.column_stack((head.pt[native], frontal)).astype('f'))
    back = np.zeros_like(confidence)
    rear = getattr(head, 'photo_cameras', {}).get(4)
    if rear is not None and hasattr(head, 'rear_visibility'):
        # Only the rear-facing cartilage gets view 04. Preserve each pinna's
        # existing lateral image for the concha and the near side of the helix.
        rear_image, rear_xy, _ = head.cameras[2]
        back = (head.rear_visibility[native] * ramp(head.rear_margin[native], .2, 2.)
                * ramp(surface_normals @ rear.R[2], .05, .50)
                * ramp(normal, .53, .08) * ear * (1. - frontal))
        back *= 1.-lateral*ramp(normal, .04, .30)
        back[join] = 0.
        images.append(rear_image)
        attrs.append(np.column_stack((rear_xy[native], back)).astype('f'))
    confidence *= 1. - frontal - back
    attrs.insert(0, np.column_stack((xy, confidence)).astype('f'))
    direct = confidence + frontal + back
    fill = (smooth * (1 - direct[:, None])).astype('f')
    tile = bake(coords[faces]-.5, faces, attrs, images, fill, size=TILE)
    return tile, dict(slot=slot, photoSize=list(image.shape[1::-1]), direct=int((ear & (direct > .5)).sum()),
                      frontRim=int((ear & (frontal > .5)).sum()), rearRim=int((ear & (back > .5)).sum()),
                      hidden=int((ear & (direct <= .5)).sum()), size=TILE)


def bake_ears(head,src,uv,faces,texture,*,native_head=False):
    # Keep the native UV chart (including its relief and back) but enlarge it
    # independently. Only the seam can duplicate vertices, never mesh faces.
    height,width=texture.shape[:2]
    row=height if native_head else ROW
    out=np.empty((max(height,row+TILE),width,3),np.uint8)
    out[:height]=texture
    if height<len(out):out[height:]=texture[-1:]
    if native_head:
        ids=src
    else:
        rev=np.full(int(max(src.max(),head.mapping.max()))+1,-1,int)
        rev[head.mapping]=np.arange(len(head.mapping))
        ids=rev[src]
    template,groups,_,_=head.surface
    xy=uv*[width,height]
    report=[]
    charts=np.zeros(len(faces),np.uint8)
    coords=[xy]
    for chart,(slot,sign) in enumerate(((2,1),(6,-1)),1):
        belongs=(ids>=0)&groups['ears'][ids]&(template[ids,0]*sign>0)
        select=belongs[faces].any(1)
        charts[select]=chart
        vertices,idx=np.unique(faces[select],return_inverse=True)
        if np.any(ids[vertices]<0) or (not native_head and np.any(xy[vertices,0]<2048)):
            raise ValueError('귀 영역의 정점 대응을 확인해 주세요.')
        local=xy[vertices].copy()
        local-=(local.min(0)+local.max(0))*.5
        local*=(TILE-40.)/np.ptp(local,axis=0).max()
        local+=TILE*.5
        if ('L' if sign==1 else 'R') in getattr(head,'pending_ears',()):
            from ear_projection import blank_tile
            tile,stats=blank_tile(head,ids[vertices],idx.reshape(-1,3),local,TILE)
        else:
            tile,stats=profile_tile(head,slot,sign,ids[vertices],idx.reshape(-1,3),local)
        left=(chart-1)*TILE
        out[row:row+TILE,left:left+TILE]=tile
        stats['bounds']=[left,row,TILE,TILE]
        report.append(stats)
        chartxy=xy.copy()
        chartxy[vertices]=local+[left,row]
        coords.append(chartxy)
    # Reindex only by chart and old export vertex. This also removes unused
    # duplicates, which would otherwise have no skinning correspondence.
    key=faces+charts.astype(np.int64)[:,None]*len(src)
    used,remap=np.unique(key,return_inverse=True)
    uv=np.vstack(coords)[used]/[width,len(out)]
    index=src[used%len(src)]
    remap=remap.reshape(faces.shape)
    if not np.array_equal(index[remap],src[faces]) or len(index)>=65536:
        raise ValueError('귀 보정 후 전신 정점 순서를 확인해 주세요.')
    return index,uv,remap,out,report
