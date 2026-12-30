"""Local, geometry-aware lighting reduction for upper-body skin.

Operate on the final body atlas only. Other cameras can supply evidence of
illumination, never replacement colour or a copy of a different garment.
All thresholds on geometry use thousandths of standing height.
"""
import cv2
import numpy as np
from scipy.sparse import csr_matrix, diags

if __package__:
    from .body_camera import frame
    from .body_projection import PerspectiveCamera, ramp
    from .body_views import depth_map
    from .runtime import BODY
    from .upper_atlas import _samples
else:
    from body_camera import frame
    from body_projection import PerspectiveCamera, ramp
    from body_views import depth_map
    from runtime import BODY
    from upper_atlas import _samples

_LUMA = np.array([.114, .587, .299], dtype=np.float32)  # OpenCV BGR


def _skin(colour, tone):
    """Adaptive chroma gate. Achromatic cloth and strongly dyed pixels are held."""
    b,g,r = colour.T
    y = colour @ _LUMA
    mid = max(1.,float(tone @ _LUMA))
    span = float(tone[2]-tone[0])
    warm = ramp(r-b, max(7.,.20*span), max(15.,.48*span))
    hue = (r-g)/np.maximum(r-b,1.)
    expected = (tone[2]-tone[1])/max(span,1.)
    # Melanin, colour temperature, and cast shadows affect saturation. Do not
    # assume that low luminance means dark fabric, or that all skin is pale.
    allowed = ramp(abs(hue-expected),.44,.18)*ramp(r-b,span*2.35,span*1.65)
    # A mixed garment/skin edge may still be warm. Protect dark neutral
    # fabric even under penumbra. Feather only on the skin side of the edge.
    fabric = (1.-ramp(y,128.,149.))*(1.-ramp(r-b,20.,31.))
    return warm*allowed*(1.-fabric)*ramp(y/mid,.29,.46)*ramp(y/mid,1.44,1.18)


def _tone(colours):
    """Estimate the subject's tone from independent bare arm and flank regions."""
    refs=[]
    for c in colours:
        if len(c)<24:
            continue
        b,g,r = c.T
        valid=(r>b+11.) & (r>g+2.) & (g>b-3.) & (r<252.) & (b>12.)
        if valid.sum()<max(20,.30*len(c)):
            continue
        light=c[valid]@_LUMA
        lo,hi=np.percentile(light,[35.,88.])
        refs.append(np.median(c[valid][(light>=lo)&(light<=hi)],axis=0))
    if len(refs)<2:
        return None
    centre=np.median(refs,axis=0)
    if centre@_LUMA<35. or centre[2]-centre[0]<12.:
        return None
    agreement=[v for v in refs if np.max(abs((v-v.mean())-(centre-centre.mean())))<16.
               and abs(float(v@_LUMA-centre@_LUMA))<.23*(centre@_LUMA)]
    if len(agreement)<2:
        return None
    return np.median(agreement,axis=0).astype('f')


def _zones(points, joints, skin):
    x,y,z=points.T
    centre=joints[(x>=0).astype(int)]
    u=abs(x)/np.maximum(55.,abs(centre[:,0]))
    dy=y-centre[:,1]
    # Restricted to medial arm, axillary vault, medial chest and lower chest.
    fold=(ramp(u,.44,.76)*ramp(u,2.12,1.41)*ramp(dy,-18.,15.)*
          ramp(dy,126.,62.)*ramp(z,-92.,-34.))
    midline=(ramp(abs(x),45.,12.)*ramp(z,22.,55.)*
             ramp(dy,-1.,45.)*ramp(dy,171.,119.))
    lower=(ramp(abs(x),8.,35.)*ramp(u,1.32,.90)*ramp(z,18.,48.)*
           ramp(dy,40.,84.)*ramp(dy,183.,129.))
    return np.maximum.reduce([fold,midline,lower])*skin


def _camera_light(points, normals, faces, ids, photos, records, tone, depth_views=None):
    """Find repeatable, well-lit samples of the same surface in visible views."""
    observations=[]
    for slot in (0,1,2,4,6,7):
        params=records.get(str(slot),{}).get('after')
        if slot not in photos or not params:
            continue
        photo=photos[slot]
        cam=PerspectiveCamera(np.asarray(params['R']),np.asarray(params['anchor']),
                              params['scale'],params['inv_dist'],np.asarray(params['offset']))
        facing=(normals[ids]*[1.,-1.,1.])@cam.R[2]
        pixel=cam.project(points)
        if depth_views and slot in depth_views:
            # Test against the final fitted surface, including sub-pixel occluders
            # from other body parts. A conflicting stereo observation abstains.
            view=depth_views[slot]
            h,w=view.depth.shape
            u,v=np.floor(pixel[ids]).astype(int).T
            i,j=v.clip(0,h-1),u.clip(0,w-1)
            z=(points[ids]-cam.anchor)@cam.R[2]
            surface=view.depth[i,j]
            clear=((view.support[i,j]>2.) & (abs(z-surface)<2.5) &
                   (abs(z-surface-view.offset[i,j])<3.5))
        else:
            uv=(pixel-[photo.cx,photo.top])/photo.step
            _,visible=depth_map(uv[:,0],uv[:,1],(points-cam.anchor)@cam.R[2],faces)
            clear=visible[ids]>.92
        px=pixel[ids]-.5
        h,w=photo.image.shape[:2]
        valid=((px[:,0]>2)&(px[:,1]>2)&(px[:,0]<w-3)&(px[:,1]<h-3)&
               (facing>.33)&clear)
        samples=np.zeros(len(ids),dtype='f')
        where=np.flatnonzero(valid)
        if len(where):
            remap=px[where,None].astype('f')
            image=cv2.GaussianBlur(photo.image,(5,5),1.1)
            rgb=cv2.remap(image,remap,None,cv2.INTER_LINEAR)[:,0].astype('f')
            valid_skin=_skin(rgb,tone)>.8
            samples[where[valid_skin]]=rgb[valid_skin]@_LUMA
        observations.append(samples)
    if len(observations)<2:
        return np.zeros(len(ids)),0
    values=np.sort(np.stack(observations),axis=0)
    # One bright image is insufficient. Outliers cannot be used as a donor.
    values=np.where(values[-2]>0.,.66*values[-2]+.34*values[-1],0.)
    return values,int(np.count_nonzero(values))


def _field(points,faces,active,local,tone,evidence):
    """Propagate a low-frequency illumination estimate along skin, not across UV seams."""
    ids=np.flatnonzero(active)
    ref=float(tone@_LUMA)
    u,v=faces.ravel(),faces[:,[1,2,0]].ravel()
    ok=active[u]&active[v]
    u,v=u[ok],v[ok]
    weight=1./np.maximum(2.,np.linalg.norm(points[u]-points[v],axis=1))
    graph=csr_matrix((weight,(u,v)),shape=(len(points),len(points)))[ids][:,ids]
    graph=graph+graph.T
    graph=diags(1./np.maximum(1.e-6,graph.sum(1).A1))@graph
    # Only reliable, non-dark vertices anchor the diffuse reference.
    observed=np.maximum(local[ids],evidence)
    mass=ramp(observed/ref,.73,.97)*ramp(observed/ref,1.34,1.12)
    light=np.clip(observed,.74*ref,1.09*ref)*mass
    for _ in range(12):
        mass=.35*mass+.65*(graph@mass)
        light=.35*light+.65*(graph@light)
    goal=(light+.09*ref*.94)/(mass+.09)
    result=np.zeros(len(points),dtype='f')
    result[ids]=np.clip(goal,.81*ref,1.04*ref)
    return result


def _correct(pixel, low, target, strength):
    """Lift only low-frequency deficits. Keep channel differences and residual detail."""
    target=np.maximum(target,1.)
    gap=target-low
    # Smooth onset, no global exposure boost, limited recovery of deep recesses.
    lift=np.maximum(0.,gap-.045*target)*ramp(gap/target,.045,.135)
    lift=np.minimum(lift*.73,target*.245)*strength
    # Preserve chroma exactly in byte space and prevent clipped highlights.
    shift=np.minimum(255.-pixel.max(axis=1),np.rint(lift)).clip(0.,255.)
    return (pixel+shift[:,None]).astype('uint8'),shift


def apply(model,vertices,normals,photos,views,uv,render_faces,png,depth_views=None):
    """Return an independent PNG and a small audit record. No geometry changes."""
    def skip(reason):
        return png,dict(applied=False,reason=reason)
    g,tri=model.groups,model.tri
    skin=(g['skin_exterior'] & ~g['head'] & ~g['left_hand'] & ~g['right_hand'] &
          ~g['left_forearm'] & ~g['right_forearm'])
    points=frame(vertices)
    x,y,z=points.T
    with np.load(BODY,allow_pickle=False) as ref:
        names=ref['joint_names'].tolist()
        anchors=ref['joint_regressor'][[names.index(k+'_arm') for k in ('right','left')]]@points
    zone=_zones(points,anchors,skin)
    if not np.any(zone>.1):
        return skip('no-upper-skin')
    atlas=cv2.imdecode(np.frombuffer(png,np.uint8),cv2.IMREAD_COLOR)
    if atlas is None:
        return skip('atlas-unavailable')
    native=skin & (y>115.) & (y<414.) & (abs(x)<285.)
    selected=native[tri].all(1)
    if not selected.any():
        return skip('empty-coverage')
    tex=uv[render_faces[selected]]*atlas.shape[1::-1]-.5
    yy,xx,ids,bary=_samples(tex,tri[selected],atlas.shape[:2])
    if not len(ids):
        return skip('no-texels')
    pixel=atlas[yy,xx].astype('f')
    xyz=np.einsum('ij,ijk->ik',bary,points[ids])
    u,h,depth=xyz.T
    arm=(abs(u)>158.) & (h>135.) & (h<235.) & (depth>0.)
    abdomen=(h>331.) & (h<383.) & (depth>20.) & (abs(u)<95.)
    tone=_tone([pixel[arm&(u<0.)],pixel[arm&(u>0.)],pixel[abdomen]])
    if tone is None:
        return skip('insufficient-skin-evidence')
    confidence=_skin(pixel,tone)
    # Discard cloth/skin mixtures at the native vertex scale.
    light=pixel@_LUMA
    idx=ids.ravel()
    weights=(confidence[:,None]*bary).ravel()
    mass=np.bincount(idx,weights,minlength=len(points))
    coverage=np.bincount(idx,bary.ravel(),minlength=len(points))
    local=np.bincount(idx,(light[:,None]*confidence[:,None]*bary).ravel(),minlength=len(points))
    local/=np.maximum(mass,1.e-6)
    active=native & (mass>.25*coverage) & (coverage>0.)
    if not active.any():
        return skip('no-reliable-skin')
    faces=tri[g['skin_exterior'][tri].all(1)]
    evidence,n_evidence=_camera_light(points,normals,faces,np.flatnonzero(active),photos,views,tone,depth_views)
    diffuse=_field(points,tri,active,local,tone,evidence)
    use=(confidence>.01)&(zone[ids].max(1)>0.)
    if not use.any():return skip('empty-skin-mask')
    # Work only on illumination. Split distant UV charts before smoothing;
    # no filtered colour is written back. Preserve the original detail layer.
    yy0,xx0=int(yy.min()),int(xx.min())
    rows,cols=yy-yy0,xx-xx0
    buf=np.zeros((int(rows.max())+1,int(cols.max())+1,2),'f')
    buf[rows,cols,0]=light*confidence
    buf[rows,cols,1]=confidence
    coverage=np.zeros(buf.shape[:2],'uint8')
    coverage[rows,cols]=1
    _,labels,boxes,_=cv2.connectedComponentsWithStats(coverage,connectivity=4)

    def blur_islands(values,sigma):
        result=np.zeros_like(values)
        for label,(a,b,width,height,area) in enumerate(boxes[1:],1):
            if area<8:
                continue
            rect=np.s_[b:b+height,a:a+width]
            region=labels[rect]==label
            section=cv2.GaussianBlur(values[rect]*region[:,:,None],(0,0),sigma,
                                      borderType=cv2.BORDER_CONSTANT)
            result[rect][region]=section[region]
        return result

    # Normalize at island edges so a UV split is not mistaken for garment.
    blurred=blur_islands(np.dstack((buf,coverage.astype('f'))),3.0)
    sampled=blurred[rows[use],cols[use]]
    low=sampled[:,0]/np.maximum(sampled[:,1],.001)
    f,w=ids[use],bary[use]
    mass=(w*active[f]).sum(1)
    target=(w*diffuse[f]).sum(1)/np.maximum(mass,.001)
    reliable=sampled[:,1]/np.maximum(sampled[:,2],.001)
    strength=(w*zone[f]).sum(1)*ramp(mass,.08,.65)*ramp(reliable,.18,.74)
    # Filter the exposure correction, not the RGB texture. Suppress the
    # correction on mixed edge pixels without making spots into hard outlines.
    _,lift=_correct(pixel[use],low,target,strength)
    buf.fill(0.)
    buf[rows[use],cols[use],0]=lift*confidence[use]
    buf[rows[use],cols[use],1]=confidence[use]
    spread=blur_islands(buf,2.1)[rows[use],cols[use]]
    gain=spread[:,0]/np.maximum(spread[:,1],.001)
    gain*=confidence[use]*ramp(reliable,.10,.57)*ramp(strength,0.,.10)
    lift=np.minimum(255.-pixel[use].max(1),np.rint(gain))
    result=(pixel[use]+lift[:,None]).astype('uint8')
    changed=lift>0
    if not changed.any():
        return skip('no-shadow-evidence')
    atlas[yy[use],xx[use]]=result
    ok,buf=cv2.imencode('.png',atlas,[cv2.IMWRITE_PNG_COMPRESSION,3])
    if not ok:raise ValueError('인체 디라이팅 결과를 저장하지 못했습니다.')
    info=dict(applied=True,method='surface-light-v1',changedTexels=int(changed.sum()),
              referenceBGR=tone.tolist(),pairedViewVertices=n_evidence,
              medianLift=float(np.median(lift[changed])),maxLift=int(lift.max()))
    if depth_views:info['visibility']='final-photo-depth'
    return buf.tobytes(),info
