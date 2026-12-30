"""Per-photo camera registration for the posed GNM body, excluding the head.

All camera coordinates here use Y down, +Z towards the frontal camera,
and a standing height of 1,000. Distance is therefore not a physical EXIF value.
"""
import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

if __package__:
    from .body_silhouettes import _rotation, _span
    from .body_projection import PerspectiveCamera, outline, boundary
else:
    from body_silhouettes import _rotation, _span
    from body_projection import PerspectiveCamera, outline, boundary


def frame(vertices):
    scale = 1000./np.ptp(vertices[:, 1])
    return (vertices.astype(float)-[0.,vertices[:, 1].max(),0.])*[scale,-scale,scale]


def camera_record(cam):
    return dict(R=cam.R.tolist(), anchor=cam.anchor.tolist(), scale=float(cam.scale),
                inv_dist=float(cam.inv_dist), offset=cam.offset.tolist())


def _surface(model):
    tri = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    edges = np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1)
    key = edges[:,0].astype(np.int64)*len(model.template)+edges[:,1]
    order = key.argsort()
    match = np.flatnonzero(np.diff(key[order])==0)
    pairs = order[match]
    ids = edges[pairs]
    select = ~model.groups['head'][ids].any(1)
    return tri, ids[select], pairs[select]//3, order[match+1][select]//3


def _visible(pos, surface, cam, shape):
    """Sample genuine occluding edges only, excluding hidden limbs."""
    tri,edges,i,j = surface
    pixel = cam.project(pos)
    first,second,third = pixel[tri].transpose(1,0,2)
    a,b = second-first,third-first
    forward = a[:,0]*b[:,1]-a[:,1]*b[:,0]<0.
    pair = edges[forward[i]!=forward[j]]
    if not len(pair):
        return np.empty((0,3))
    # Test against the triangle union: rear limbs and the far shoulder
    # cannot vote through the silhouette of a closer surface.
    line = boundary(pixel, tri, shape)
    if len(line)<60:
        return np.empty((0,3))
    span = np.linalg.norm(pixel[pair[:,0]]-pixel[pair[:,1]],axis=1)
    count = np.clip(np.ceil(span/(cam.scale*3.5)),1,12).astype(int)
    idx = np.repeat(np.arange(len(count)),count)
    frac = (np.arange(len(idx))+.5-(count.cumsum()-count)[idx])/count[idx]
    v0,v1 = pos[pair[idx]].transpose(1,0,2)
    samples = v0+(v1-v0)*frac[:,None]
    q = cam.project(samples)
    distance = cKDTree(line).query(q)[0]
    near = (distance<1.85) & (samples[:,1]>105.) & (samples[:,1]<999.)
    return samples[near]


def _sdf(photo):
    fg = photo.mask.astype('uint8')
    outside = cv2.distanceTransform(1-fg, cv2.DIST_L2, 5)
    inside = cv2.distanceTransform(fg, cv2.DIST_L2, 5)
    return (outside-inside-.5*(1.-2.*fg))/photo.step


def _read(field, pixel):
    x,y = pixel.T
    px = np.clip(x,0,field.shape[1]-1.001)
    py = np.clip(y,0,field.shape[0]-1.001)
    ix,iy = px.astype(int),py.astype(int)
    dx,dy = px-ix,py-iy
    a = field[iy,ix]*(1.-dx)+field[iy,ix+1]*dx
    b = field[iy+1,ix]*(1.-dx)+field[iy+1,ix+1]*dx
    return a*(1.-dy)+b*dy+np.hypot(x-px,y-py)


def estimate(pos, surface, slot, photo, span):
    orientation = _rotation(slot,photo,span)
    if orientation is None:
        return None,dict(applied=False, reason='invalid-view')
    c,s = orientation
    R = np.array([[c,0.,s],[0.,1.,0.],[-s,0.,c]])
    anchor = np.array([0.,500.,0.])
    offset = np.array([photo.cx,photo.top+500.*photo.step])
    def make(params):
        dx,dy,zoom,yaw,pitch,roll,perspective = params
        transform = Rotation.from_euler('yxz',[yaw,pitch,roll],degrees=True).as_matrix()
        return PerspectiveCamera(transform@R, anchor, photo.step*(1.+zoom*.01),
                                 perspective*.001, offset+photo.step*np.array([dx,dy]))
    neutral = np.zeros(7)
    base = make(neutral)
    samples = _visible(pos,surface,base,photo.mask.shape)
    record = dict(before=camera_record(base),after=camera_record(base),applied=False,
                  n=int(len(samples)),baseYawDeg=float(np.degrees(np.arctan2(s,c))))
    if len(samples)<120 or np.ptp(samples[:,1])<500.:
        return base,dict(record,reason='insufficient-support')
    field = _sdf(photo)
    # Hold out entire spatial blocks, not adjacent samples of the same ray.
    uv = base.project(samples)/photo.step
    hold = (np.floor(uv[:,0]/31.)+2*np.floor(uv[:,1]/37.)).astype(int)%4==0
    if min(hold.sum(),(~hold).sum())<35:
        return base,dict(record,reason='insufficient-holdout')
    train,check = samples[~hold],samples[hold]
    regular = np.array([.35,.50,2.4,1.3,1.9,2.8,46.])
    limits = np.array([85.,28.,4.5,8.0,6.,4.,.32])
    def loss(params):
        e = _read(field,make(params).project(train))
        return np.r_[e, params*regular]
    def score(params):
        e = abs(_read(field,make(params).project(check)))
        return float(np.minimum(e,25.).mean())
    seed = neutral.copy()
    if slot:
        # Ribcage center compensates for the different origins of a side
        # portrait and the GNM frame; face and head landmarks are excluded.
        a = samples[(samples[:,1]>358.) & (samples[:,1]<480.)]
        if len(a)>8:
            x = base.project(a)[:,0]
            observed = photo.rows[photo.iy(a[:,1])].mean(1)
            seed[0] = np.clip((np.median(observed)-.5*(x.max()+x.min()))/photo.step,-75.,75.)
    history = [dict(method='prior',error=score(neutral))]
    for count,label in ((3,'registration'),(6,'rotation'),(7,'perspective')):
        def residual(partial):
            return loss(np.pad(partial,(0,7-count)))
        low = -limits[:count].copy()
        if count==7:
            low[-1]=0.
        fit = least_squares(residual,seed[:count],bounds=(low,limits[:count]),
                            loss='soft_l1',f_scale=3.,max_nfev=27,ftol=1.e-5)
        seed[:count] = fit.x
        value = score(seed)
        history.append(dict(method=label,error=value,params=seed.tolist()))

    # A large pose change can reveal a different occluding contour.
    # Re-rasterize, and check both directions against the actual mask.
    # In particular, do not accept a fit that loses a limb outside the crop.
    observed = outline(photo.mask)
    def non_face(points):
        x,y = ((points-offset)/photo.step).T
        return points[(y >= -345.) | ((abs(x)>125.) & (slot not in (2,6)))]
    observed = non_face(observed)
    def coverage(params):
        uv = make(params).project(pos)
        pad = 1+int(max(0., -uv.min(), (uv-photo.mask.shape[::-1]).max()))
        if pad>max(photo.mask.shape)//3:
            return np.inf
        line = non_face(boundary(uv+pad, surface[0], tuple(np.array(photo.mask.shape)+2*pad))-pad)
        if min(len(line),len(observed))<80:
            return np.inf
        return float(.5*(cKDTree(observed).query(line)[0].mean()+
                         cKDTree(line).query(observed)[0].mean())/photo.step)
    whole = coverage(neutral)
    history[0]['outline'] = whole if np.isfinite(whole) else None
    best,quality,method = neutral.copy(),history[0]['error'],'prior'
    for test in history[1:]:
        params = np.array(test['params'])
        value = coverage(params)
        test['outline'] = value if np.isfinite(value) else None
        if (value < whole-max(.08, .015*whole) and
                test['error'] < quality-max(.04, .015*quality)):
            best,quality,method,whole = params,test['error'],test['method'],value
    candidate = make(best)
    record.update(method=method,params=best.tolist(),trials=history,holdout=int(hold.sum()),
                  after=camera_record(candidate),applied=bool(method!='prior'),
                  heldBefore=history[0]['error'],heldAfter=quality,
                  fovDeg=(float(np.degrees(2*np.arctan(.5*photo.mask.shape[1]*candidate.inv_dist/candidate.scale)))
                          if candidate.inv_dist>1.e-7 else None))
    return candidate,record


def calibrate(model, vertices, photos):
    points = frame(vertices)
    mesh = _surface(model)
    span = _span(photos[0])
    cameras,report = {},{}
    for slot,photo in sorted(photos.items()):
        cam,details = estimate(points, mesh, slot, photo, span)
        if cam is not None:
            cameras[slot] = cam
        report[str(slot)] = details
    return cameras,report


def _controls(pos, support):
    """Separate posed spatial basis; the cranium has exactly zero support."""
    from scipy.sparse import diags
    from body_projection import ramp
    ids = np.flatnonzero(support > 0.)
    _,ind = np.unique(np.rint(pos[ids]/21.),axis=0,return_index=True)
    centers = pos[ids[ind]]
    field = cKDTree(pos[ids]).sparse_distance_matrix(
        cKDTree(centers), 64., output_type='coo_matrix')
    field.data = np.exp(-.5*(field.data/25.)**2)*ramp(field.data,64.,48.)
    field = field.tocsr()
    return ids,diags(support[ids]/np.maximum(1.,field.sum(1).A1))@field


def _body_field(model, pos, photos, cameras):
    from body_projection import ramp
    from body_projection import projected_rows, solve_field
    g,tri = model.groups,model.tri
    skin = tri[g['skin_exterior'][tri].all(1)]
    x,y,z = pos.T
    # Held body and face boundaries. Linear pose-space restraint near the
    # thin extremities avoids pulling fingers toward a neighbouring digit.
    support = (g['skin_exterior'] & ~g['head']).astype(float)
    wrist = g['left_hand'] | g['right_hand']
    support[wrist] *= .18
    support *= ramp(y,100.,148.)*ramp(y,997.,957.)
    support *= 1.-.76*ramp(abs(x),42.,80.)*ramp(y,355.,292.)*ramp(abs(x),248.,203.)
    ids0 = np.flatnonzero(support>0.)
    dist = cKDTree(pos[g['head'] & g['skin_exterior']]).query(pos[ids0])[0]
    support[ids0] *= ramp(dist,0.,32.)
    ids,basis = _controls(pos,support)
    blocks,targets,checks = [],[],[]
    for slot,cam in cameras.items():
        photo = photos[slot]
        uv = cam.project(pos)
        contour = boundary(uv,skin,photo.mask.shape)
        target = outline(photo.mask)
        if len(contour)<80 or len(target)<80:
            continue
        dist = cKDTree(contour).query(uv[ids])[0]
        local = np.flatnonzero(dist < max(1.4,cam.scale*1.9))
        if len(local)<40:
            continue
        k = ids[local]
        tree = cKDTree(target)
        deviation,match = tree.query(uv[k])
        gap = (target[match]-uv[k])/cam.scale
        err = deviation/cam.scale
        # Reserve a different, fixed subset of the surface for each view.
        hold = ((k*17 + 3*slot)%7)<2
        if hold.sum()<10:
            continue
        checks.append((cam,tree,k[hold],err[hold]))
        weight = ramp(err,24.,10.)/np.sqrt(1.+(err/5.)**2)
        # Tangent silhouettes and axial views have greater confidence.
        weight *= np.where(wrist[k],.20,1.)*(.37 if slot%2 else 1.)
        train = ~hold & (weight>.005)
        if not train.any():
            continue
        for block,obs in projected_rows(cam,pos[k[train]],basis[local[train]],
                                         gap[train],np.sqrt(weight[train])):
            blocks.append(block)
            targets.append(obs)
    delta = np.zeros_like(pos)
    if len(checks)>=2 and blocks:
        shift = basis @ solve_field(blocks,targets,.72)
        magnitude = np.linalg.norm(shift,axis=1)
        limit = 2.35*support[ids]
        delta[ids] = shift*np.minimum(1.,limit/np.maximum(magnitude,1.e-9))[:,None]
    return delta,checks


def refine(model, vertices, photos):
    """Calibrate and test a small residual body correction with fixed cameras."""
    from upper_contours import _smooth, _guard
    if 0 not in photos or len(photos)<2:
        return vertices,dict(applied=False,reason='need-multiple-views')
    cameras,records = calibrate(model,vertices,photos)
    info = dict(applied=False, views=records)
    pos = frame(vertices)
    delta,checks = _body_field(model,pos,photos,cameras)
    if not np.any(delta) or len(checks)<2:
        return vertices,dict(info,reason='insufficient-contour')
    scale = 1000./np.ptp(vertices[:,1])
    before=vertices.astype(float)*1000.
    move = _smooth(before,delta*[1000./scale,-1000./scale,1000./scale],model.tri,
                   radius=13.,max_gradient=.15)
    # A localized high-curvature seam can reject an otherwise valid fit.
    # Protect existing creases and ease the displacement around them.
    from body_guard import _new_folds, _new_contacts
    # Two cervical anchor vertices are outside the exported head map on
    # GNM v4. Keep these bind vertices locked along with the mapped head.
    from runtime import BODY
    with np.load(BODY, allow_pickle=False) as ref:
        neck = ref['joint_names'].tolist().index('neck')
        pins = model.groups['head'] | (ref['skinning_weights'].argmax(0)==neck)
    move[pins] = 0.
    active = np.linalg.norm(move,axis=1)>.005
    for _ in range(2):
        pred = before.copy()
        pred[active] = ((before[active]+move[active])*.001).astype(vertices.dtype).astype(float)*1000.
        folds = _new_folds(before,pred,model.tri,active)
        hits = _new_contacts(before,pred,model.tri,active)
        if not len(folds) and not len(hits):
            break
        from body_projection import ramp
        conflicts = np.unique(model.tri[np.r_[folds.ravel(),hits.ravel()]])
        distance = cKDTree(before[conflicts]).query(before[active])[0]
        move[active] *= ramp(distance,2.,32.)[:,None]
        active = np.linalg.norm(move,axis=1)>.005
    if not active.any():
        return vertices,dict(info,reason='negligible-change')
    old = [np.minimum(dist,20.).mean() for _,_,_,dist in checks]
    info['heldBefore'] = float(np.mean(old))
    for gain in (1.,.7,.4,.2):
        trial = vertices.copy()
        trial[active] = (before[active]+gain*move[active])*.001
        if not np.array_equal(trial[pins],vertices[pins]):
            raise ValueError('머리 보호 범위를 확인해 주세요.')
        test = frame(trial)
        actual = [np.minimum(tree.query(cam.project(test[k]))[0]/cam.scale,20.).mean()
                  for cam,tree,k,_ in checks]
        if np.mean(actual)>=np.mean(old)-.01 or (np.array(actual)-old).max()>.2:
            continue
        safety = _guard(before,trial.astype(float)*1000.,model.tri,active)
        if safety is None:
            continue
        info.update(applied=True,strength=gain,heldAfter=float(np.mean(actual)),guard=safety,
                    maxMm=float(gain*np.linalg.norm(move,axis=1).max()),vertices=int(active.sum()))
        return trial,info
    return vertices,dict(info,reason='body-camera-guard')

def _distal(model, original, vertices, photos):
    """Preserve ankle width and finger spacing when matching endpoint slopes."""
    if not {0,4}.issubset(photos):
        return vertices,{}
    from arm_curve import _edges, _ramp
    from upper_contours import _guard
    pos=frame(vertices)
    x,y=pos[:,:2].T
    mm=np.ptp(vertices[:,1])/1000.
    skin=model.groups['skin_exterior']
    tri=model.tri[skin[model.tri].all(1)]
    delta=np.zeros_like(pos)
    log={}
    def trend(values,coord):
        valid=np.isfinite(values)
        if valid.sum()<.8*len(coord):
            return None
        a=coord[valid]
        b=a-a.mean()
        return float((b@values[valid])/(b@b))
    def consensus(source,target,grid):
        slopes=[trend(row,grid) for row in [source,*target]]
        if None in slopes:
            return 0.
        diff=np.array(slopes[1:])-slopes[0]
        if diff[0]*diff[1]<=0.:
            return 0.
        return float(np.sign(diff[0])*np.min(abs(diff)))
    for sign in (-1,1):
        u=sign*x
        samples=u[(u>0.)&(y>950.)&skin]
        if len(samples)<20:
            continue
        center=np.median(samples)
        level=np.arange(953.,980.)
        lateral=_edges(np.column_stack((y,u)),tri,1,level,center)[:,1]
        photoside=[]
        for slot in (0,4):
            ph=photos[slot]
            flip=sign*(-1 if slot else 1)
            row=ph.rows[ph.iy(level),int(flip>0)].astype(float)
            row[row<0]=np.nan
            photoside.append(flip*(row-ph.cx)/ph.step)
        slope=consensus(lateral,photoside,level)
        width=np.clip(slope*14.,-1.5,1.5)
        delta[:,0]+=sign*width*_ramp(u,center,center+10.)*_ramp(y,950.,983.)
        # Rotate the hand as a unit only if the contiguous centerline is
        # visible in both views. Never fit an isolated fingertip to the palm.
        grid=np.arange(407.,439.)
        points=y[skin&(u>=grid[0])&(u<=grid[-1])]
        pitch=0.
        if len(points):
            cy=np.median(points)
            band=_edges(pos,tri,sign,grid,cy)
            split=np.flatnonzero((abs(np.diff(band,axis=0))>3.5).any(1))
            centerline=band.mean(1)
            if len(split):
                centerline[split[0]+1:]=np.nan
            pair=[]
            for slot in (0,4):
                ph=photos[slot]
                col=ph.cols[ph.ix(sign*grid*(-1 if slot else 1))].astype(float)
                col[(col[:,0]<0)|(np.diff(col,axis=1).ravel()>75.*ph.step)]=np.nan
                pair.append((col.mean(1)-ph.top)/ph.step)
            mask=np.isfinite(centerline)
            if mask.sum()>=.65*len(grid):
                pitch=np.clip(consensus(centerline[mask],[z[mask] for z in pair],grid[mask])*.12,-.005,.005)
            delta[:,1]-=pitch*(u-grid.mean())*_ramp(u,387.,405.)*_ramp(u,465.,440.)
        log[str(sign)]=dict(footWidth=float(width),handSlope=float(pitch))
    move=skin&np.any(delta!=0.,axis=1)&~model.groups['head']
    if not move.any():
        return vertices,{}
    trial=vertices.copy()
    trial[move]+=mm*delta[move]
    if _guard(original.astype(float)*1000.,trial.astype(float)*1000.,
              model.tri,np.any(trial!=original,axis=1)) is None:
        return vertices,dict(applied=False,reason='surface')
    return trial,dict(applied=True,controls=log)
