"""Combined portraits. Preserve the body topology, split UVs only at ear seams."""
import sys
import cv2
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from body_views import bake, ramp
from body import normals

TILE=1024
ROW=2304


def apply_shape(head, model, v):
    """The combined path edits the existing posed body in place on a copy."""
    from body_skull import fit_body
    return fit_body(head, model, v)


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


def automatic_shape(head, vertices, quads):
    """Run the same optional portrait repair on the original head photo set."""
    from face_auto import correct, unchanged
    template, groups, faces, _ = head.surface
    try:
        updated, report = correct(head.folder, vertices, faces, quads, groups, template)
        if report['applied']:
            if updated.shape != vertices.shape or not np.isfinite(updated).all():
                raise ValueError('Invalid automatic portrait repair')
            return updated, report
    except (ValueError, ArithmeticError, IndexError, np.linalg.LinAlgError) as exc:
        print('접힘 검사 보류', type(exc).__name__, file=sys.stderr)
        report = unchanged('안전 검사를 통과하지 못해 기존 형상을 유지했습니다.')
    return vertices, report


def apply_shape_native(head, base_vertices):
    """Refine directly on the native GNM Head mesh (17,821 verts) without Body T-pose."""
    result = base_vertices.astype(float).copy()
    report = dict(mode='native-gnm-head', percent=head.percent, earDetail=head.detail)
    target = None
    if not (head.percent or head.detail):
        return result, report
    from body_head_camera import select_side
    from profile_symmetry import frame
    from identity import _protect
    template, groups, tri, _ = head.surface
    template_mm = template.astype(float) * 1000.
    head_mm = result * 1000.
    mirror = head.mirror
    normal, origin = frame(head_mm, template_mm, groups, mirror)
    side, profile = select_side(head, head_mm)
    # A distorted initial single-view estimate can reject both valid lateral
    # cameras before the native solver even starts. Retry using its actual
    # neutral starting geometry and the SAME tracking and reprojection tests.
    if side is None and head.percent and any(
            entry.get('reason') == 'camera_solve_failed'
            for entry in profile['sides'].values()):
        retry, checked = select_side(head, template_mm)
        if retry is not None:
            checked['initialRejections'] = profile['sides']
            checked['cameraSeed'] = 'neutral-gnm-head'
            side, profile = retry, checked
    report['profile'] = profile
    profile.update(planeNormal=normal.tolist(), offsetMm=float(origin))
    if head.percent:
        from face_detail import refine_native_detail
        # Native Head uses mm. A missing measurement retains its legacy camera.
        distance = getattr(head, 'camera_distance_mm', None)
        if distance is not None:
            head.validated_profiles = {int(k) for k, item in profile['sides'].items()
                                       if item.get('available')}
        target, face = refine_native_detail(
            head, head_mm, template_mm, groups, tri, side, normal, mirror,
            fixed_inv_dist=None if distance is None else 1. / distance)
        if distance is not None:
            face['referenceRig'].update(source='portrait-input', initialFovDeg=head.initial_fov_deg)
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


def fit_shape(head):
    """Solve directly on the native GNM Head mesh without full-body T-pose dilution."""
    import face
    base = head.vertices.astype(float)
    result, report = apply_shape_native(head, base)
    if not np.isfinite(result).all():
        raise face.InputError('얼굴 정점 위치를 확인할 수 없습니다.')
    return result.astype('f'), report


def solve_portrait(head, automatic):
    """Fit a neutral head in its local frame before attaching it to the body.

    Keep the photo frame separate from arch repair and body registration.
    No pose, neck width or body PCA coefficient can enter this solve.
    """
    template, groups, faces, _ = head.surface
    vertices, shape = fit_shape(head)
    from runtime import HEAD
    with np.load(HEAD, allow_pickle=False) as ref:
        quads = ref['quads']

    uncorrected = report = None
    if automatic:
        uncorrected = vertices.copy()
        vertices, report = automatic_shape(head, vertices, quads)

    from neck_pose import correct_neck
    vertices, shape['neckPose'] = correct_neck(head, vertices, native_frame=True)
    if head.percent:
        from feature_fit import refine_features
        vertices, local = refine_features(head, vertices, np.zeros(3))
        shape['face'].update(localFeatures=local, alarFit=local['alarFit'])
        # In a standalone fit the inner oral wall can cross the exterior
        # at the commissures. Keep all visible face vertices unchanged.
        from oral_clearance import correct as clear_oral_lining
        vertices, shape['oralClearance'] = clear_oral_lining(vertices, template, groups, faces)
        if automatic:
            uncorrected, shape['baseOralClearance'] = clear_oral_lining(
                uncorrected, template, groups, faces)
        tracking = shape['face']['tracking']
        tracked = tracking['vertexIds']
        movement = np.linalg.norm(vertices[tracked] - head.vertices[tracked], axis=1)
        tracking['movedMm'] = (1000.*movement).round(5).tolist()
    return vertices, shape, uncorrected, report
