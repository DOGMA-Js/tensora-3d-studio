"""Reproject the visible axillary fold onto the final upper-body surface."""
import cv2
import numpy as np

if __package__:
    from .body_views import depth_map, ramp
    from .runtime import BODY
else:
    from body_views import depth_map, ramp
    from runtime import BODY


def _samples(coords, faces, dims):
    # Fixed UV indices can be split at seams. Interpolate using the native
    # triangle at each atlas location rather than interpolating screen rows.
    h,w = dims
    loc = np.full((h,w),-1,np.int32)
    for j,t in enumerate(np.rint(coords*16.).astype(np.int32)):
        cv2.fillConvexPoly(loc,t,j,shift=4)
    y,x = np.nonzero(loc>=0)
    idx = loc[y,x]
    a,b,c = coords.transpose(1,0,2)
    b,c = b-a,c-a
    det = b[:,0]*c[:,1]-b[:,1]*c[:,0]
    valid = abs(det[idx])>1.e-7
    x,y,idx=x[valid],y[valid],idx[valid]
    dx,dy = (np.column_stack([x,y])-a[idx]).T
    u = (dx*c[idx,1]-dy*c[idx,0])/det[idx]
    v = (dy*b[idx,0]-dx*b[idx,1])/det[idx]
    weights = np.clip(np.column_stack([1.-u-v,u,v]),0.,1.)
    weights /= weights.sum(1,keepdims=True)
    return y,x,faces[idx],weights


def _lookup(image,x,y):
    width = 512
    buf = np.zeros(((len(x)+width-1)//width*width,2),np.float32)
    buf[:len(x)] = np.column_stack([x,y])
    return cv2.remap(image,buf.reshape(-1,width,2),None,cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE).reshape(-1,3)[:len(x)]


def _arm_coverage(influence, incidence):
    """Reserve axial photo transfer for arm-supported, camera-facing skin.

    A silhouette sample at grazing incidence spans many texels. Its source may
    belong to the fold even when its destination is on the outer chest. Use
    the native humeral influence to keep support continuous across UV cuts.
    """
    return ramp(influence,.01,.18)*ramp(np.abs(incidence),.38,.65)


def reproject(model, vertices, normals, photos, uv, render_faces, png, sources, *, axilla_guard=False, depth_views=None):
    """Use the final silhouette in each axial camera, only on visible skin."""
    t = model.tri
    g = model.groups
    scale = 1000./np.ptp(vertices[:,1])
    p = (vertices.astype(float)-[0.,vertices[:,1].max(),0.])*[scale,-scale,scale]
    x,y,z = p.T
    with np.load(BODY,allow_pickle=False) as ref:
        names = ref['joint_names'].tolist()
        arms = [names.index(k+'_arm') for k in ('right','left')]
        joint = ref['joint_regressor'][arms] @ p
        if axilla_guard:
            influence = ref['skinning_weights'][arms].sum(axis=0, dtype=float)
    shoulder = joint[(x>0).astype(int)]
    u = np.abs(x)/np.maximum(45.,abs(shoulder[:,0]))
    v = y-shoulder[:,1]
    amount = (ramp(u,.41,.76)*ramp(abs(x),242.,183.)*
              ramp(v,-60.,-15.)*ramp(v,147.,95.))
    amount *= g['skin_exterior'] & ~g['head'] & ~g['left_forearm'] & ~g['right_forearm']
    patch = (amount[t].max(1)>.001) & g['skin_exterior'][t].all(1)
    if not patch.any():
        return png,dict(applied=False)
    screen = g['skin_exterior'][t].all(1) & (y[t].min(1)<440.)
    atlas = cv2.imdecode(np.frombuffer(png,np.uint8),cv2.IMREAD_COLOR)
    tex = uv[render_faces[patch]]*atlas.shape[1::-1]-.5
    yy,xx,ids,w = _samples(tex,t[patch],atlas.shape[:2])
    if not len(xx):
        return png,dict(applied=False)
    position = np.einsum('ij,ijk->ik',w,p[ids])
    normal = np.einsum('ij,ij->i',w,normals[ids,2])
    # Use evidence from the true profile cameras before weight diffusion.
    # A grazing frontal sample cannot displace a reliable lateral photograph.
    lateral = sources.get('profileSupport')
    preserve = (ramp(np.einsum('ij,ij->i',w,lateral[ids]),.04,.30)
                if lateral is not None else np.zeros(len(ids)))
    fade = np.einsum('ij,ij->i',w,amount[ids])
    report = {}
    if axilla_guard:
        strength = _arm_coverage(np.einsum('ij,ij->i',w,influence[ids]),normal)
        # Apply after the legacy coverage ramp. Scaling alpha earlier would
        # saturate again and allow a weak fold to overwrite the breast.
        report['guard'] = dict(
            method='arm-incidence', samples=int(len(ids)),
            protectedVertices=int(np.count_nonzero((amount>.001)&(influence<=.01))),
            protectedSamples=int(np.count_nonzero(strength==0.)), views={})
    changed = {}
    for slot,side in ((0,1.),(4,-1.)):
        if slot not in photos:
            continue
        photo = photos[slot]
        _,vis = depth_map(side*x,y,side*z,t[screen])
        alpha = (fade*ramp(side*normal,.015,.28)*
                 ramp(np.einsum('ij,ij->i',w,vis[ids]),.20,.88))
        use = alpha>.002
        if not use.any():
            continue
        # The arms and ribcage must not share the same width correction.
        # Use the actual final position for this part of the UV island.
        px = side*position[use,0]*photo.step+photo.cx-.5
        py = position[use,1]*photo.step+photo.top-.5
        # Move one sample continuously across the camera seam. Mixing
        # two colours across a displaced garment edge creates a second edge.
        # Reuse the original camera's unblurred foreground pad so a narrow
        # white wedge between arm and torso cannot enter the UV island.
        original, cleaned = sources[slot]
        registered = np.einsum('ij,ijk->ik', w[use], original[ids[use]])
        blend = ramp(fade[use], .02, .92)
        xy = registered + blend[:,None]*(np.column_stack([px,py])-registered)
        source = _lookup(cleaned,xy[:,0],xy[:,1])
        key = (yy[use],xx[use])
        base = atlas[key].astype(float)
        coverage = ramp(alpha[use],0.,.36)*(1.-preserve[use])
        if axilla_guard:
            gain = strength[use]
            would_change = np.rint(base+coverage[:,None]*(source-base))
            previous = np.any(would_change!=base,axis=1)
            coverage *= gain
        if depth_views and slot in depth_views:
            # Do not paint through a nearer surface. Keep the protected
            # registered atlas where the calibrated camera cannot see skin.
            view = depth_views[slot]
            cam = view.camera
            xyz = position[use]
            col,row = np.floor(cam.project(xyz)).astype(int).T
            h,width = view.depth.shape
            i,j = row.clip(0,h-1),col.clip(0,width-1)
            z_cam = (xyz-cam.anchor)@cam.R[2]
            gap = np.abs(z_cam-view.depth[i,j])
            visible = ((col>=0)&(row>=0)&(col<width)&(row<h)&
                       (view.owner[i,j]>=0)&np.isfinite(gap))
            valid = np.where(visible,ramp(gap,3.5,1.)*ramp(view.support[i,j],.5,3.),0.)
            report.setdefault('depthVeto',{})[str(slot)] = int(((coverage>0.)&(valid==0.)).sum())
            coverage *= valid
        color = base+coverage[:,None]*(source-base)
        atlas[key] = np.clip(np.rint(color),0,255).astype('uint8')
        changed[str(slot)] = int(np.any(base!=atlas[key],axis=1).sum())
        if axilla_guard:
            diff = np.abs(atlas[key].astype(float)-base)
            report['guard']['views'][str(slot)] = dict(
                protected=int(np.count_nonzero(previous&(gain==0.))),
                feathered=int(np.count_nonzero(previous&(gain>0.)&(gain<1.))),
                changed=changed[str(slot)], originalChanged=int(previous.sum()),
                maxProtectedDelta=int(diff[gain==0.].max(initial=0.)))
    if not any(changed.values()):
        return png,dict(applied=False,**report)
    ok,buf = cv2.imencode('.png',atlas,[cv2.IMWRITE_PNG_COMPRESSION,3])
    if not ok:
        raise ValueError('겨드랑이 사진 재투영 결과를 저장하지 못했습니다.')
    return buf.tobytes(), dict(applied=True, texels=changed, **report)
