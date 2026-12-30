"""Photo-supported depth solve on the existing, protected GNM chest surface."""
import numpy as np
from scipy.ndimage import gaussian_filter1d

from body_camera import frame
from body_projection import ramp
from scipy.spatial import cKDTree
from runtime import BODY
from upper_contours import _guard, _smooth, regions, PARTS
from photo_depth import views, estimate, save


def _support(model, points):
    """Limit depth motion to anterior thoracic skin, away from the axillary seam."""
    groups = model.groups
    tx, ty, tz = model.template.T
    x, y, z = points.T
    with np.load(BODY, allow_pickle=False) as ref:
        names = ref['joint_names'].tolist()
        w = ref['skinning_weights']
        arm = w[[names.index(side+'_arm') for side in ('left','right')]].sum(0)
        shoulder = w[[names.index(side+'_shoulder') for side in ('left','right')]].sum(0)
        rib = w[[names.index(j) for j in ('spine_2','spine_3')]].sum(0)
    skin = groups['skin_exterior'] & ~groups['head']
    held = ((arm > 0.) | (shoulder > .40) | (rib < .55) |
            (abs(tx) < .014) | (abs(tx) > .166) | (tz < .074) |
            (ty <= 1.097) | (ty >= 1.357))
    # The upper-body fitter's soft axilla field extends onto the breast.
    # Protect its fold and shoulder side, but keep the anterior arc measurable.
    pit = regions(points, groups)[0][PARTS.index('axilla')]
    held |= (pit >= .5) & ((shoulder > .33) | (tz < .105))
    patch = skin & ~held
    anchors = patch & (abs(tx) > .040) & (abs(tx) < .128) & (ty > 1.18) & (ty < 1.30)
    peaks = []
    for sign in (-1.,1.):
        ids = np.flatnonzero(anchors & (sign*x>0.))
        if len(ids)<12:
            return None
        peaks.append(points[ids[np.argsort(z[ids])[-9:]]].mean(0))
    level = float(np.mean(peaks,axis=0)[1])
    radius = float((peaks[1][0]-peaks[0][0])*.5)
    if not (220.<level<320. and 22.<radius<83.):
        return None
    # Qualified breast relief on both sides and no support on the sternum.
    inner = skin & (abs(tx)<.008) & (abs(y-level)<14.) & (tz>.05)
    if not inner.any() or min(a[2] for a in peaks)-np.median(z[inner])<1.:
        return None
    depth = np.where(x>0.,peaks[1][2],peaks[0][2])
    support = (patch*ramp(abs(tx),.014,.043)*ramp(abs(tx),.166,.131)*
               ramp(tz,.074,.118)*ramp(ty,1.097,1.165)*ramp(ty,1.357,1.304)*
               ramp(z-depth,-63.,-29.)*
               ramp(shoulder,.40,.21)*ramp(rib,.55,.77))
    fixed = skin & held
    if fixed.any():
        pt = np.flatnonzero(support>0.)
        support[pt] *= ramp(cKDTree(points[fixed]).query(points[pt])[0],1.,12.)
    return support,level,radius


def _edge(uv, faces, levels):
    """Intersect projected triangles with scan lines and return the winning edge."""
    a,b = faces.ravel(),faces[:,[1,2,0]].ravel()
    # A one-sided boundary can have either winding (e.g. at a crop).
    # Order each edge by height before intersecting the scan line.
    ascending = uv[a,1] < uv[b,1]
    a,b = np.where(ascending,a,b),np.where(ascending,b,a)
    lo,hi = uv[a,1],uv[b,1]
    take = (lo<hi) & (lo<=levels[-1]) & (hi>levels[0])
    a,b = a[take],b[take]
    i,j = np.searchsorted(levels,uv[[a,b],1])
    count = j-i
    rows = np.repeat(i,count)+np.arange(count.sum())-np.repeat(count.cumsum()-count,count)
    a,b = np.repeat(a,count),np.repeat(b,count)
    frac = (levels[rows]-uv[a,1])/(uv[b,1]-uv[a,1])
    edge = uv[a,0]+frac*(uv[b,0]-uv[a,0])
    right = np.full(len(levels),-np.inf)
    np.maximum.at(right,rows,edge)
    owner = np.zeros(len(levels),int)
    if not len(rows):
        return None
    hits = edge==right[rows]
    owner[rows[hits]] = np.flatnonzero(hits)
    return right,a[owner],b[owner],frac[owner]


def _basis(p, support, level, radius, asymmetry=.42):
    # Smooth influences shared across the two sides plus weaker asymmetric freedom.
    ids=np.flatnonzero(support>0.)
    x,y,z=p[ids].T
    centers=np.linspace(-52.,52.,8)
    vertical=np.exp(-.5*((y[:,None]-level-centers)/12.)**2)
    radial=np.exp(-.5*((abs(x[:,None])/radius-np.array([.55,1.,1.45,1.9]))/.31)**2)
    basis=(vertical[:,:,None]*radial[:,None,:]).reshape(len(ids),-1)
    basis*= (support[ids]/np.maximum(basis.sum(1),.01))[:,None]
    return ids,np.column_stack((basis,basis*np.sign(x[:,None])*asymmetry))


def _scan(view, p, faces, support, level, sign):
    cam,ph=view.camera,view.photo
    flip=np.array([sign,1.])
    def project(q):
        return (cam.project(q)-[ph.cx,ph.top])*flip/ph.step
    cy=project(np.array([[0.,level,90.]]))[0,1]
    y=np.arange(round(cy)-56,round(cy)+58,dtype=float)
    result=_edge(project(p),faces,y)
    if result is None:
        return None
    envelope,a,b,t=result
    rows=ph.rows[ph.iy(y)]
    target=sign*(rows[:,int(sign>0)]-ph.cx)/ph.step
    # The foreground at a T-pose sleeve may connect the torso to a hand.
    # Keep the full surface in the ray test and ignore rows owned by the arm.
    valid=((target>18.)&(target<174.)&(abs(target-envelope)<25.)&
           (rows[:,0]>=0)&((1.-t)*support[a]+t*support[b]>.01))
    valid &= np.convolve(valid.astype(int),np.ones(5,int),'same')==5
    if valid.sum()<20:return None
    observed=gaussian_filter1d(np.interp(y,y[valid],target[valid]),1.3)
    valid &= abs(target-observed)<3.
    if valid.sum()<20:return None
    held=valid & (((np.arange(len(y))//5+view.slot)%5)==1)
    train=valid&~held
    if held.sum()<4 or train.sum()<15:return None
    curve=gaussian_filter1d(np.interp(y,y[train],target[train]),1.85)
    return dict(y=y,valid=valid,held=held,train=train,curve=curve,
                photograph=target,project=project,view=view,sign=sign)


def _exclusion(view,faces,support):
    """Classify rays, not colours. 1 = background, 2 = fixed surface in front.
    Zero is undecided or a possible chest ray, never a request to fill a void.
    """
    fixed=support[faces].max(1)==0.
    mask=np.zeros(view.owner.shape,'uint8')
    mask[(view.owner>=0)&fixed[np.maximum(view.owner,0)]]=2
    mask[view.photo.foreground==0]=1
    return mask


def _limits(p,faces,atlas,support,ids):
    # Interior anchors are derived from the same native surface in several
    # cameras. A covered point never votes through the foreground arm.
    numerator=np.zeros(len(ids))
    mass=np.zeros(len(ids))
    protected=[]
    for slot in (0,1,2,6,7):
        view=atlas[slot]
        cam=view.camera
        xy=cam.project(p[ids])
        h,w=view.depth.shape
        u,v=np.floor(xy).astype(int).T
        valid=(u>=1)&(v>=1)&(u<w-1)&(v<h-1)
        i,j=np.clip(v,0,h-1),np.clip(u,0,w-1)
        visible=view.owner[i,j]
        z=(p[ids]-cam.anchor)@cam.R[2]
        depth=view.depth[i,j]
        foreground=view.photo.foreground[i,j]>0
        visible_point=valid&foreground&(visible>=0)&(abs(depth-z)<3.)
        if slot in (0,1,7):
            view.exclusion=_exclusion(view,faces,support)
            visible_point &= view.exclusion[i,j]==0
        if slot in (0,1,7):
            weight=(view.confidence[i,j]/255.)**2*visible_point
            # A signed camera displacement is projected onto body Z. Avoid
            # inverse amplification when the tangent is nearly sideways.
            dz=view.offset[i,j]*cam.R[2,2]
            numerator+=weight*dz
            mass+=weight
        # Bounds against the measured photograph and against nearer, fixed
        # geometry are distinct. Missing pixels are not additional evidence.
        if slot in (1,7):
            frozen=view.exclusion[i,j]==2
            occluded=valid&foreground&frozen&(depth-z>2.)
            protected.append((view,occluded,depth-z))
    return numerator/np.maximum(mass,.01),np.minimum(mass,1.),protected


def _metrics(p,faces,scans):
    metrics={}
    for q in scans:
        edge=_edge(q['project'](p),faces,q['y'])
        if edge is None:return None
        value=edge[0]
        use=q['valid']
        if not np.isfinite(value[use]).all():return None
        err=value-q['photograph']
        above=np.maximum(0.,err[use]-.5)
        key=str(q['view'].slot)+('R' if q['sign']>0 else 'L')
        good=use[:-1]&use[1:]
        turn=np.diff(value)-np.diff(q['curve'])
        metrics[key]=dict(samples=int(use.sum()),outside=float(above.sum()),
            maximum=float(above.max()),error=float(abs(err[use]).mean()),
            held=float(abs(err[q['held']]).mean()),slope=float(abs(turn[good]).mean()))
    return metrics


def _safe_view_scores(before,after):
    if after is None:return False
    def avg(v,metric,slots):
        return float(np.mean([row[metric] for k,row in v.items() if k[0] in slots]))
    if any(after[k]['error']>row['error']+.23 for k,row in before.items()):return False
    if any(after[k]['maximum']>row['maximum']+.38 for k,row in before.items()):return False
    for slots in ('17','26'):
        if avg(after,'outside',slots)>avg(before,'outside',slots)+.15:return False
        if avg(after,'error',slots)>avg(before,'error',slots)+.025:return False
    return (avg(after,'held','1267')<avg(before,'held','1267')-.025 and
            avg(after,'slope','1267')<avg(before,'slope','1267')+.012)


def _fit(model,vertices,p,faces,atlas,region):
    support,level,radius=region
    scans=[]
    for slot in (1,2,6,7):
        sign=-1. if slot in (1,2) else 1.
        q=_scan(atlas[slot],p,faces,support,level,sign)
        if q is None:return vertices,dict(applied=False,reason='occluded-'+str(slot))
        scans.append(q)
    ids,work=_basis(p,support,level,radius,asymmetry=.85)
    stereo,trust,shields=_limits(p,faces,atlas,support,ids)
    native=np.full(len(p),-1,int)
    native[ids]=np.arange(len(ids))
    basis=np.vstack((work,np.zeros(work.shape[1])))
    confidence=trust**.5
    baseline=_metrics(p,faces,scans)
    if not baseline:return vertices,dict(applied=False,reason='missing-contour')
    delta=np.zeros_like(p)
    # Two independent terms: profile matching and an asymmetric penalty for
    # leaving the observed silhouette. Search is in body depth only.
    for _ in range(4):
        trial=p+delta
        blocks=[work*(.32*confidence[:,None])]
        rhs=[(stereo-delta[ids,2])*.32*confidence]
        for q in scans:
            view=q['view'];cam=view.camera
            current=_edge(q['project'](trial),faces,q['y'])
            if current is None:return vertices,dict(applied=False,reason='edge-unavailable')
            edge,a,b,t=current
            use=q['train']&np.isfinite(edge)
            both=np.r_[a[use],b[use]]
            J=cam.jacobian(trial[both])[:,:,2]/view.photo.step
            tangent=np.clip(np.gradient(q['curve'])[use],-2.,2.)
            proj=J[:,0]*q['sign']-J[:,1]*np.tile(tangent,2)
            u,v=np.split(basis[native[both]]*proj[:,None],2)
            H=(1.-t[use,None])*u+t[use,None]*v
            gap=q['curve'][use]-edge[use]
            # Prefer contraction when the photo excludes a protrusion, even
            # when the opposite camera is requesting more depth.
            weight=1./np.sqrt(1.+(gap/7.)**2)
            weight*=np.where(gap<-.4,1.8,1.)
            weight*=1.+1.8*np.exp(-.5*(gap/1.35)**2)
            if view.slot in (2,6):weight*=1.2
            blocks.append(H*weight[:,None])
            rhs.append(np.clip(gap,-9.,9.)*weight)
            dist=q['y'][use]
            i=np.flatnonzero(dist[6:]-dist[:-6]==6.)
            j=i+6
            diff=gap[j]-gap[i]
            w=3.3/np.sqrt(1.+(diff/4.)**2)
            blocks.append((H[j]-H[i])*w[:,None])
            rhs.append(np.clip(diff,-5.,5.)*w)
        system=np.vstack(blocks)
        coeff=np.linalg.solve(system.T@system+np.eye(work.shape[1])*4.,system.T@np.concatenate(rhs))
        delta[ids,2]+=work@coeff
        delta[ids,2]=np.clip(delta[ids,2],-6.*support[ids],6.*support[ids])
    # Bound each exposed ray independently. An oblique view may support
    # filling an outer arc while a near-perfect side forbids extending its apex.
    front_cap=np.full(len(ids),np.inf)
    for q in scans:
        image=q['project'](p[ids])
        valid=np.interp(image[:,1],q['y'],q['valid'].astype(float),left=0,right=0)>.99
        target=np.interp(image[:,1],q['y'],q['curve'])
        derivative=q['view'].camera.jacobian(p[ids])[:,0,2]*q['sign']/q['view'].photo.step
        headroom=(target-image[:,0])/np.maximum(.25,derivative)
        front_cap=np.minimum(front_cap,np.where(valid,np.maximum(0.,headroom),np.inf))
    delta[ids,2]=np.minimum(delta[ids,2],front_cap)
    # Avoid retracting a profile that is already shorter than photographed.
    # Only the tangent band has veto power; deeper points may still move.
    floor=np.full(len(ids),-np.inf)
    for q in scans:
        if q['view'].slot not in (2,6):continue
        image=q['project'](p[ids])
        valid=np.interp(image[:,1],q['y'],q['valid'].astype(float),left=0,right=0)>.99
        now=_edge(q['project'](p),faces,q['y'])[0]
        dist=np.interp(image[:,1],q['y'],now)-image[:,0]
        target=np.interp(image[:,1],q['y'],q['curve'])
        protect=valid & (dist<3.) & (target>=image[:,0]-.6)
        floor[protect]=np.maximum(floor[protect],-np.maximum(0.,dist[protect]))
    delta[ids,2]=np.maximum(delta[ids,2],floor)
    base=vertices.astype(float)*1000.
    change=_smooth(base,delta*np.ptp(vertices[:,1]),model.tri,radius=6.,max_gradient=.19)
    # Smoothing can push isolated points back across the photographed
    # boundary. Backtrack only those rays and keep all other arcs intact.
    change=_clip_new_background(vertices,change,ids,[atlas[k] for k in (0,1,2,6,7)])
    # Restore a smooth displacement field without relaxing a ray limit.
    smooth=_smooth(base,change,model.tri,radius=4.,max_gradient=.16)
    change[:,2]=np.clip(smooth[:,2],np.minimum(0.,change[:,2]),np.maximum(0.,change[:,2]))
    moving=np.abs(change[:,2])>.005
    info=dict(applied=False,before=baseline,
              protected=int(np.count_nonzero(support==0)),stereoAnchors=int((trust>.05).sum()),
              occluded=int(sum(np.count_nonzero(x[1]) for x in shields)))
    if not moving.any():return vertices,dict(info,reason='negligible-change')
    for gain in (1.,.8,.55,.35,.2):
        trial=vertices.copy()
        trial[moving,2]+=gain*change[moving,2]*.001
        q=frame(trial)
        result=_metrics(q,faces,scans)
        if not _safe_view_scores(baseline,result):continue
        # Re-evaluate the front mask and the occluding surface at the *new*
        # projection. Do not allow previously covered tissue to cross a nearer arm.
        if any(not _front_safe(p,q,ids,atlas[k]) for k in (0,1,2,6,7)):continue
        if any(_crosses_cover(q,ids,view,frozen) for view,frozen,_ in shields):continue
        guard=_guard(base,trial.astype(float)*1000.,model.tri,moving)
        if guard is None:continue
        if not np.array_equal(trial[support==0],vertices[support==0]) or not np.array_equal(trial[:,:2],vertices[:,:2]):
            raise ValueError('깊이 보호 경계를 확인해 주세요.')
        return trial,dict(info,applied=True,after=result,gain=gain,guard=guard,
                          changed=int(moving.sum()),maxMm=float(abs(trial[:,2]-vertices[:,2]).max()*1000.))
    return vertices,dict(info,reason='view-or-geometry-guard')


def _outside(pos,ids,view):
    col,row=np.floor(view.camera.project(pos[ids])).astype(int).T
    h,w=view.depth.shape
    return ((col<0)|(row<0)|(col>=w)|(row>=h)|
            (view.photo.foreground[row.clip(0,h-1),col.clip(0,w-1)]==0))


def _front_safe(p,q,ids,front):
    return not np.any(_outside(q,ids,front)&~_outside(p,ids,front))


def _clip_new_background(vertices,change,ids,cameras):
    current=frame(vertices)
    keep=[~_outside(current,ids,view) for view in cameras]
    change=change.copy()
    for step in range(6):
        trial=vertices.copy()
        trial[ids,2]+=change[ids,2]*.001
        q=frame(trial)
        bad=np.logical_or.reduce([_outside(q,ids,view)&held for view,held in zip(cameras,keep)])
        if not bad.any():break
        change[ids[bad],2]*=.5 if step<5 else 0.
    return change


def _crosses_cover(q,ids,view,frozen):
    points=q[ids[frozen]]
    if not len(points):return False
    u,v=np.floor(view.camera.project(points)).astype(int).T
    h,w=view.depth.shape
    if np.any((u<0)|(v<0)|(u>=w)|(v>=h)):return True
    z=(points-view.camera.anchor)@view.camera.R[2]
    return bool(np.any(~np.isfinite(view.depth[v,u])|(z>view.depth[v,u]+.4)))


def refine(model,vertices,photos,records,folder):
    p=frame(vertices)
    tri=model.tri
    faces=tri[model.groups['skin_exterior'][tri].all(1)]
    maps=views(p,faces,photos,records.get('views',{}))
    if not {0,1,2,6,7}.issubset(maps):
        return vertices,dict(applied=False,reason='insufficient-cameras'),{}
    estimate(maps)
    region=_support(model,p)
    if region is None:
        trial,info=vertices,dict(applied=False,reason='uncertain-torso')
    else:
        trial,info=_fit(model,vertices,p,faces,maps,region)
    if info['applied']:
        # Recompute visibility, ownership and stereo on the final shape. This
        # is also the depth seen by the subsequent texture and de-lighting passes.
        maps.clear()
        maps=views(frame(trial),faces,photos,records['views'])
        estimate(maps)
    _save_visibility(folder, maps, faces, region, info)
    return trial,info,maps


def refresh_visibility(model, vertices, photos, records, folder, previous, info):
    """Update occlusion on the V5 surface without running the depth fit a second time."""
    p = frame(vertices)
    faces = model.tri[model.groups['skin_exterior'][model.tri].all(1)]
    previous.clear()
    maps = views(p, faces, photos, records['views'])
    estimate(maps)
    _save_visibility(folder, maps, faces, _support(model, p), info)
    return maps


def _save_visibility(folder, maps, faces, region, info):
    if region is not None:
        for slot in (0,1,2,6,7):
            maps[slot].exclusion=_exclusion(maps[slot],faces,region[0])
        info['exclusionCodes']={'1':'photo-background','2':'fixed-surface'}
    info.update(views=save(folder,maps),method='calibrated-visibility-stereo',
                units='height/1000, camera z positive toward lens',file='photo-depth.npz')
