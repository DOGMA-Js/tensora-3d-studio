"""Multi-view photo registration and texture baking on the original GNM skin UVs."""
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
if __package__:
    from .body_silhouettes import _span, _rotation
else:
    from body_silhouettes import _span, _rotation

SIZE = 2048
PAD = 256   # Separate projection for the eyes and a reserved oral strip.
ORIGIN = 680


def ramp(x, lo, hi):
    a = np.clip((x-lo)/(hi-lo), 0., 1.)
    return a*a*(3-2*a)


def oral_strip(template, groups, src, pixels, strip, tri=None):
    """Keep hidden oral surfaces out of the photograph of the closed lips.

    The 512 x 192 BGR patch grades from gums to enamel along X so mixed
    triangles interpolate across the gum line. Y is depth in the neutral
    dental arch, independent of the camera and the animated jaw.
    """
    if tri is not None:
        if __package__: from .dental_shading import fill
        else: from dental_shading import fill
        return fill(template, groups, tri, src, pixels, strip)
    teeth, gums, tongue = (groups[k] for k in ("teeth", "gums", "tongue"))
    front = template[teeth, 2].max()
    depth = (front - template[src, 2]) / max(np.ptp(template[teeth, 2]), 1e-6)
    x = np.arange(512)
    enamel = ramp(x, 155, 208)[:, None]
    colors = (1. - enamel) * [66., 67., 142.] + enamel * [201., 215., 223.]
    colors[352:] = [75., 76., 155.]
    shade = .45 + .55 * np.exp(-2.9 * np.clip((np.arange(192) - 24.) / 144., 0., 1.))
    strip[:] = np.rint(shade[:, None, None] * colors[None]).astype(np.uint8)
    for mask, center in ((gums, 64), (teeth, 276), (tongue, 432)):
        keep = mask[src]
        pixels[keep, 0] = center + .5
        pixels[keep, 1] = 24.5 + 144. * np.clip(depth[keep], 0., 1.)


def pad_colors(image, mask):
    # Repeat the closest actual surface colour across silhouettes and UV gutters.
    _, labels = cv2.distanceTransformWithLabels(1-mask, cv2.DIST_L2, 5,
                                              labelType=cv2.DIST_LABEL_PIXEL)
    palette = np.zeros((int(labels.max())+1, 3), np.uint8)
    keep = mask != 0
    palette[labels[keep]] = image[keep]
    return palette[labels]


def bounds(mask):
    left = mask.argmax(1)
    right = mask.shape[1]-mask[:, ::-1].argmax(1)
    a = np.column_stack([left, right]).astype(float)
    a[~mask.any(1)] = np.nan
    return a


def depth_map(x, y, depth, faces):
    """Draw far to near. A tolerant depth band avoids rejecting grazing triangles."""
    xy = np.column_stack([x+ORIGIN, y])
    screen = np.rint(xy[faces]*16).astype(np.int32)
    z = depth[faces].mean(1)
    depth_buffer = np.full((1004, 2*ORIGIN), -10000., np.float32)
    for t, level in zip(screen[z.argsort()], np.sort(z).tolist()):
        cv2.fillConvexPoly(depth_buffer, t, level, shift=4)
    u, v = np.rint(xy).astype(int).T
    nearest = depth_buffer[v.clip(0,1003), u.clip(0,2*ORIGIN-1)]
    return depth_buffer > -9999, ramp(depth-nearest, -23., -6.)


def register(photo, mask, x, y, points, side, front):
    """Align the projected outline to the photograph without moving the mesh."""
    rows = np.arange(1000)
    a = bounds(mask[:1000])-ORIGIN
    b = (photo.rows[photo.iy(rows)]-photo.cx)/photo.step
    body = (rows>=250)&(rows<=956)
    head = (rows>=12)&(rows<=135)
    width = a[:,1]-a[:,0]
    data = np.isfinite(width)&(width>6)&(b[:,1]>b[:,0])
    valid = data & (body | head)
    def local(raw, lo, hi, sigma=5):
        use = np.flatnonzero(valid & np.isfinite(raw))
        if use.size < 10:return np.zeros_like(x)
        curve = np.interp(rows,use,raw[use].clip(lo,hi))
        return np.interp(y, rows, gaussian_filter1d(curve, sigma))
    delta = local((b-a).mean(1), -65, 65)
    cx = local(a.mean(1), -80, 80)
    scale = local((b[:,1]-b[:,0])/np.maximum(width,1.)-1., -.30, .30)
    px = x + delta + (x-cx)*scale
    if front:
        # Keep facial features and their alignment to the eyeball shells intact.
        px = x+(px-x)*ramp(y,113,156)
    py = y.copy()
    if side:
        # A slightly oblique profile exposes the far shin along the front of
        # the near one. Detect this from the ankle/calf width, then sample only
        # the near leg. Do not change the mesh or move the waistband.
        observed=b[:,1]-b[:,0]
        ankle=np.median(observed[850:896])
        calf=max(1.,np.median(observed[735:795]))
        overlap=ramp(ankle/calf,.56,.81)*ramp(ankle,39,60)
        if overlap>0:
            sign=photo.direction
            lo,hi=(np.interp(y,rows,gaussian_filter1d(b[:,k],4.)) for k in (0,1))
            fraction=.28+.17*ramp(y,661,812)
            # Apply the near-leg interval to the whole row. A hard clamp
            # stretched one freckle across most of a grazing shin.
            outer = hi if sign<0 else lo
            interior = px + fraction*(outer-px)
            # The far foot can appear well above the near foot. Borrow the
            # near ankle directly above the overlap until the heel becomes clear.
            heel=px*.20+.80*np.median((b[850:878,0]+b[850:878,1])*.5-sign*observed[850:878]*.18)
            t=ramp(y,870,912)*(1-ramp(y,948,983))
            interior+=t*(heel-interior)
            px+=overlap*ramp(y,473,528)*(1-ramp(y,948,987))*(interior-px)
            py-=t*overlap*np.maximum(y-870,0.)
    if not side:
        # Estimate the local position of the separate shins. A single affine fit
        # across both legs would project white pixels from the gap onto the skin.
        split = np.rint(photo.cx).astype(int)
        def leg_bounds(fg, centre):
            return (bounds(fg[:,:centre]),bounds(fg[:,centre:])+centre)
        reference = leg_bounds(mask[:1000],ORIGIN)
        target = leg_bounds(photo.mask,split)
        legs = ramp(y,518,665)*(1-ramp(y,925,996))
        for j in (0,1):
            src = reference[j]-ORIGIN
            dst = (target[j][photo.iy(rows)]-photo.cx)/photo.step
            good = (np.isfinite(src).all(1)&np.isfinite(dst).all(1)&
                    (rows>527)&(rows<955)&(np.abs(src[:,1]-src[:,0])>14)&
                    ((target[1][photo.iy(rows),0]-target[0][photo.iy(rows),1]) > 2))
            if good.sum()<30:continue
            def series(z):
                return np.interp(y,rows[good],gaussian_filter1d(z[good],4))
            mid = series(src.mean(1))
            off = series((dst-src).mean(1)).clip(-60,60)
            ratio = np.clip(series(dst[:,1]-dst[:,0])/np.maximum(12,series(src[:,1]-src[:,0])),.67,1.33)
            px += legs*((x>=0)==j)*(mid+off+(x-mid)*ratio-px)
        # Match fingertip span independently of the width of the ribcage.
        ax = np.abs(points[:,0])
        arm = ramp(ax,80,146)*(1-ramp(y,235,285))
        arm_rows = b[131:244]
        ext = np.array([arm_rows[:,0].min(),arm_rows[:,1].max()])
        pr = np.array([x.min(),x.max()])
        u = np.interp(x,pr,ext)
        px += arm*(u-px)
        dst = (photo.cols[photo.ix(px)]-photo.top)/photo.step
        sc = bounds(mask.T)[np.rint(x+ORIGIN).astype(int).clip(0,2*ORIGIN-1)]
        ok = (np.isfinite(sc).all(1)&(np.diff(sc,axis=1)[:,0]<112)&
              (dst[:,1]-dst[:,0]<112)&(dst[:,0]>92))
        py += arm*np.where(ok,(dst-sc).mean(1).clip(-28,28),0.)
    return np.column_stack([px*photo.step+photo.cx,py*photo.step+photo.top])


def garment_edges(photo):
    # Match strong horizontal colour transitions (e.g. a short hem). Work in
    # normalized height so that small differences in crop do not leave two edges.
    rows=photo.iy(np.arange(1000))
    fg=cv2.erode(photo.foreground,np.ones((7,7),np.uint8))[rows]
    avg=(photo.image[rows]*fg[:,:,None]).sum(1)/np.maximum(fg.sum(1)[:,None],1)
    gradient=gaussian_filter1d(avg,2.,axis=0,order=1)
    return gradient


def align_edges(xy,points,photo,reference):
    gradient=garment_edges(photo)
    power=np.linalg.norm(reference,axis=1)
    shift=np.zeros(len(xy))
    for lo,hi in [(285,482),(490,730),(745,928)]:
        k=int(np.argmax(power[lo:hi]))+lo
        if power[k]<10:continue
        match=gradient[k-13:k+14]@(reference[k]/power[k])
        j=int(np.argmax(match))
        if match[j]<max(8.,power[k]*.35):continue
        shift+=(j-13)*(1-ramp(abs(points[:,1]-k),12,56))
    xy[:,1]+=shift*photo.step


def camera(model, photo, slot, points, n, skin, span, reference=None, *, margins=None):
    rot = _rotation(slot,photo,span)
    c,s = rot if rot is not None else (np.cos(-slot*np.pi/4),np.sin(-slot*np.pi/4))
    x,y,z = points.T
    side = slot in (2,6)
    u = c*x+s*z
    depth = c*z-s*x
    mask, visible = depth_map(u,y,depth,skin)
    xy = register(photo,mask,u,y,points,side,slot==0)
    if slot and reference is not None:
        align_edges(xy,points,photo,reference)
    h,w=photo.mask.shape
    xy = xy.clip([1,1],[w-2,h-2]).astype('f')
    # Reject true background even when there is a closed white area between legs.
    # The silhouette is intentionally blurred for fitting. Texture samples must
    # instead come from unblurred source pixels inside that boundary.
    bg=np.median(np.vstack((photo.image[0],photo.image[-1],photo.image[:,0],photo.image[:,-1])),axis=0)
    clean=(cv2.absdiff(photo.image,tuple(bg)+(0.,)).max(2)>22).astype(np.uint8)
    radius=max(1,round(1.7*photo.step))
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,)*2)
    interior=cv2.erode(photo.foreground & clean,kernel)
    if not np.any(interior):interior=photo.foreground
    image = pad_colors(photo.image,interior)
    dist = cv2.distanceTransform(interior,cv2.DIST_L2,3)
    at = np.rint(xy).astype(int)
    if margins is not None:
        margins.append(dist/photo.step)
    margin = dist[at[:,1],at[:,0]]/photo.step
    facing = (c*n[:,2]-s*n[:,0]).clip(0.,1.)
    quality = visible*(.16+.84*ramp(margin,0,6))
    weight = quality*facing**3
    # In side photographs the hand sits in front of the shoulder. Do not
    # project fingertips over the deltoid or stretch them along the forearm.
    arms = ramp(abs(x),76,132)*(1-ramp(y,230,325))
    if side:
        weight *= 1-ramp(y,125,151)*(1-ramp(y,222,256))
        weight *= 1-arms
    # Use the frontal camera for sharp eyes, nose and lips. Turn toward the
    # side beyond the outer eye, keeping the ears and skull in their own views.
    face = (1-ramp(y,113,132))*(1-ramp(abs(x),21,32))*ramp(z,32,52)
    face *= (1-ramp(abs(x),14,27)*ramp(y,72,101))
    if slot==0:
        weight = weight*(1-face)+face*3.0
    else:
        weight *= 1-face
    return xy,weight,image


def bake(coords, faces, attributes, images, fill=None, size=SIZE, *, boundary=None, underlay=None, limb_paint=None, measure=None, foreground=None, limb_finish=False):
    """Triangle barycentrics in the fixed UV atlas are shared by all cameras."""
    idmap = np.full((size,size),-1,np.int32)
    for i,tri in enumerate(np.rint(coords*16).astype(np.int32)):
        cv2.fillConvexPoly(idmap,tri,i,shift=4)
    p,a,b = coords.transpose(1,0,2)
    a,b=a-p,b-p
    det=a[:,0]*b[:,1]-a[:,1]*b[:,0]
    det[abs(det)<1.e-7]=1.
    dest = np.zeros((size,size,3),np.uint8)
    def interpolate(yy,xx):
        ind=idmap[yy,xx]
        d=np.column_stack((xx,yy)).astype('f')-p[ind]
        u=(d[:,0]*b[ind,1]-d[:,1]*b[ind,0])/det[ind]
        v=(d[:,1]*a[ind,0]-d[:,0]*a[ind,1])/det[ind]
        bary=np.column_stack((1-u-v,u,v)).clip(0,1)
        bary/=bary.sum(axis=1,keepdims=True)
        return faces[ind],bary

    def locate(indices):
        rows=np.flatnonzero(idmap.ravel()[indices]>=0)
        return rows,*interpolate(*np.divmod(indices[rows],size))

    # Keep the preset layer independent until photo statistics are known.
    # Only retain the unrounded photo values for pixels needing a second pass.
    pending=[]
    deferred=measure is not None or foreground is not None
    if deferred and underlay is not None:
        mapping=getattr(underlay,'index',None)
        native=faces if mapping is None else mapping[faces]
        affected=underlay.alpha[native].max(1)>0
    for top in range(0,size,96):
        yy,xx = np.nonzero(idmap[top:top+96]>=0)
        if not len(xx):continue
        yy += top
        fi,bary=interpolate(yy,xx)
        total=np.zeros((len(xx),3),np.float32)
        if fill is not None:
            total+=np.einsum('ij,ijk->ik',bary,fill[fi])
        if foreground is not None:
            mass=np.zeros(len(xx),'f')
        for slot,(attr,img) in enumerate(zip(attributes,images)):
            # A camera contributes only on triangles with at least one visible corner.
            valid=attr[:,2][fi].max(axis=1)>0
            if not np.any(valid):continue
            values=np.einsum('ij,ijk->ik',bary[valid],attr[fi[valid]])
            count=len(values)
            remap=np.zeros(((count+511)//512*512,2),np.float32)
            remap[:count]=values[:,:2]
            pixels=cv2.remap(img,remap.reshape(-1,512,2),None,cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REPLICATE).reshape(-1,3)[:count]
            total[valid]+=values[:,2:3]*pixels
            if foreground is not None:
                seen=foreground.visibility(slot,fi[valid],bary[valid],remap.reshape(-1,512,2))
                mass[valid]+=values[:,2]*seen
        if foreground is not None:
            foreground.store(yy,xx,mass)
        if boundary is not None:
            boundary.resolve(total,fi,bary)
        if underlay is not None:
            if not deferred:
                underlay.composite(total,fi,bary)
            else:
                selected=affected[idmap[yy,xx]]
                if selected.any():
                    pending.append((yy[selected],xx[selected],total[selected]))
        dest[yy,xx]=np.rint(total).clip(0,255).astype(np.uint8)
    if measure is not None:
        if __package__:
            from .texture_transfer import Projection
        else:
            from texture_transfer import Projection
        measure(Projection(dest,coords,faces,idmap))
    if foreground is not None and underlay is not None:
        underlay.match_edges()
    photo=dest.copy() if foreground is not None else None
    for yy,xx,total in pending:
        fi,bary=interpolate(yy,xx)
        if foreground is not None:
            underlay.composite(total,fi,bary,coverage=foreground.opacity[yy,xx])
        else:
            underlay.composite(total,fi,bary)
        dest[yy,xx]=np.rint(total).clip(0,255).astype(np.uint8)
    if limb_paint is not None and not limb_finish:
        limb_paint(dest,locate)
    if foreground is not None:
        foreground.composite(dest,photo)
    # Explicit sculpt presets sample the final skin and replace selected masks once.
    if limb_paint is not None and limb_finish:
        limb_paint(dest,locate)
    return pad_colors(dest,(idmap>=0).astype(np.uint8))


def adjacent_skin(groups, points, faces, raw, pixels):
    """Transport measured colour along short surface paths, never across UV islands."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    size=len(points)
    alpha=np.zeros(size,dtype='f')
    colour=np.zeros((size,3),dtype='f')
    # Calibrate against this subject's frontal cheek samples in BGR. No fixed
    # complexion. Ignore clipped, poorly aligned and low-confidence references.
    cheek=groups['left_zygomatic_region']|groups['right_zygomatic_region']
    ref=pixels[cheek&(raw[:,0]>.25),0]
    ref=ref[(ref.min(1)>5)&(ref.max(1)<252)]
    if len(ref)<16:return alpha,colour
    tone=np.median(ref,axis=0)
    if np.median(np.abs(ref-tone).max(1))>36:return alpha,colour
    best=raw.argmax(1)
    support=raw[np.arange(size),best]
    sample=pixels[np.arange(size),best]
    delta=sample-tone
    light=delta.mean(1)
    chroma=np.max(np.abs(delta-light[:,None]),axis=1)
    matched=(chroma<19)&(np.abs(light)<max(42.,tone.mean()*.42))
    # Before smoothing, a low weight indicates occlusion or a grazing view.
    # Only well observed points can donate. Confident non-skin blocks propagation.
    y=points[:,1]
    eligible=(groups['skin_exterior']&~groups['head']&~groups['left_hand']&
              ~groups['right_hand']&(y>148)&(y<945))
    strong=eligible&(support>=.10)
    source=strong&matched
    if not source.any():return alpha,colour
    a,b=faces.ravel(),faces[:,[1,2,0]].ravel()
    valid=eligible[a]&eligible[b]
    a,b=a[valid],b[valid]
    length=np.linalg.norm(points[a]-points[b],axis=1).clip(.01)
    graph=csr_matrix((length,(a,b)),shape=(size,size))
    graph=graph.maximum(graph.T)
    def distance(mask):
        return dijkstra(graph,indices=np.flatnonzero(mask),min_only=True,limit=42.)
    dist=distance(source)
    block=strong&~matched
    safe=eligible&(dist<34.)
    if block.any():
        clothes=distance(block)
        safe &= clothes>dist+6.
    # Seed a local colour field, keeping good samples fixed. Short edges get
    # more weight. A separate support channel avoids fading toward black.
    links=graph.copy()
    links.data=1./links.data
    links=links.multiply((1./np.maximum(links.sum(1).A1,1.e-8))[:,None]).tocsr()
    field=np.zeros((size,4))
    field[source,:3]=sample[source]
    field[source,3]=1.
    weak=safe&~strong
    local=links[weak]
    for _ in range(14):
        field[weak]=local@field
    reach=field[:,3]
    valid=weak&(reach>.005)&(support<.08)
    colour[valid]=field[valid,:3]/reach[valid,None]
    alpha[valid]=((1-ramp(support[valid],.003,.08))*
                  (1-ramp(dist[valid],22.,34.))*ramp(reach[valid],.005,.09))
    return alpha,colour


class BodyViews:
    def __init__(self,photos,model_path):
        self.head=None
        self.model_path=model_path
        self.skin_fill=False
        self.limbs=None
        self.photos={i:p for i,p in photos.items() if i%2==0}
        self.diagonals={i:p for i,p in photos.items() if i%2}
        self.info={'slots':sorted(photos),'textureSlots':sorted(self.photos),
                   'shapeOnlySlots':sorted(self.diagonals)}
        with np.load(model_path) as d:
            self.uv=d['triangle_uvs'].copy()
        self.cache=None
        self.feet=None

    def refine_limbs(self,model,points,vertices):
        if not {0,2,4,6}.issubset(self.photos):
            return vertices
        if self.feet is None:
            from surface_detail import FootDetail
            self.feet=FootDetail(model,points,self.photos[0])
        if self.limbs is not None:
            result=self.limbs.shape(vertices,model.tri,self.feet)
        else:
            result=self.feet.shape(vertices,model.tri)
        from toe_caps import round_toes
        rounded=round_toes(result,model.tri,points,model.groups['skin_exterior'],self.feet,self.limbs)
        offsets=np.linalg.norm(rounded-result,axis=1)
        self.info['footDetail']=dict(registered=len(self.feet.parts),
                                     maxOffsetMm=round(self.feet.mm,3),
                                     roundedVertices=int(np.count_nonzero(offsets>1e-6)),
                                     roundingMaxMm=round(float(offsets.max()*1000),3))
        return rounded

    def note(self):
        if self.head is not None:
            return "머리는 얼굴 4장, 몸은 정면·양측면·후면에서 색을 가져옵니다. 사선은 가려진 형상만 보완합니다."
        return (f"기본 {len(self.photos)}방향에서 색을 가져오고 사선은 가려진 형상만 보완합니다. "
                "가려진 면과 실측 크기는 추정값이며 머리카락과 옷은 별도 형상이 아닙니다.")

    def texture(self,model,points,v,n,projection_normals=None):
        # The optional contour pass moves anatomy within the same registered skin.
        # The before and after models must share identical material coordinates.
        if self.cache is not None:
            src,uv,faces,png=self.cache
            return v[src],n[src],uv,faces,png
        display_normals=n
        if projection_normals is not None:n=projection_normals
        tri=model.tri
        is_skin=model.groups['skin'][tri].all(1)
        skin=tri[is_skin]
        surface=model.tri[model.groups['skin_exterior'][tri].all(1)]
        front=self.photos[0]
        span=_span(front)
        edges=garment_edges(front)
        photo_preset=getattr(self.head,'photo_preset',0)&3
        gradient=getattr(self.head,'skin_gradient',0)
        layered=(self.head is not None and len(self.photos)==4 and
                 (self.skin_fill or photo_preset or (self.limbs is not None and self.limbs.maps)))
        margins=[] if layered else None
        cameras=[camera(model,photo,i,points,n,surface,span,edges,margins=margins) for i,photo in self.photos.items()]
        # Preserve the calibrated axial lookup and fully padded foreground.
        # The automatic pass can then repair its own upper-body texels only.
        self.upper_sources = {slot: (camera_data[0], camera_data[2])
                              for slot,camera_data in zip(self.photos,cameras)
                              if slot in (0,4)}
        profiles=[c[1] for slot,c in zip(self.photos,cameras) if slot in (2,6)]
        if profiles:
            self.upper_sources['profileSupport']=np.maximum.reduce(profiles)
        weights=np.column_stack([c[1] for c in cameras])
        if self.skin_fill or photo_preset or gradient or layered:
            raw=weights.copy()
        foreground=None
        if layered:
            from photo_layer import PhotoLayer
            foreground=PhotoLayer(raw,margins,SIZE,points,
                                  [photo.step for photo in self.photos.values()])
        # Interpolate confidence around occlusion boundaries. Narrow unobserved
        # areas such as armpits borrow the nearest supported camera on the mesh.
        a,b=skin.ravel(),skin[:,[1,2,0]].ravel()
        degree=np.maximum(np.bincount(a,minlength=len(v)),1)[:,None]
        for _ in range(4):
            smooth=np.column_stack([np.bincount(a,weights=w[b],minlength=len(v)) for w in weights.T])/degree
            confidence=ramp(weights.max(1),.002,.30)[:,None]*.78
            weights=weights*confidence+smooth*(1-confidence)
        weights[weights<.0006]=0
        confidence=weights.copy()
        missing=weights.sum(1)<1e-7
        weights[missing,0]=1.
        # Without a rear photo, avoid reproducing eyes or lips on the back.
        if 4 not in self.photos:
            head=(points[:,1]<135)&(n[:,2]<-.16)&(points[:,2]<20.)
            xy=cameras[0][0]
            xy[head,1]=front.top+front.step*18.
            xy[head,0]=front.cx+front.step*np.clip(points[head,0],-14.,14.)
        # Keep a single dominant source on material boundaries; nearby colours
        # still blend where they agree. This avoids doubling high-contrast hems.
        pixels=np.stack([img[tuple(np.rint(xy).astype(int).T[::-1])]
                         for xy,_,img in cameras],axis=1).astype('f')
        best=weights.argmax(1)
        contrast=np.max(abs(pixels-pixels[np.arange(len(v)),best,None]),axis=2)
        # A shadow gradient is not a garment boundary. Gate only strong
        # disagreements and soften the changeover in the overlap strip.
        preference=weights/np.maximum(weights.max(1,keepdims=True),1e-7)
        weights*=1-ramp(contrast,57,122)*(1-preference**2)
        weights/=weights.sum(1,keepdims=True)
        if self.feet is not None:
            self.feet.project(cameras,weights)
        self.info['meanInfluence']={str(i):round(float(w[model.groups['skin_exterior']].mean()),5)
                                    for i,w in zip(self.photos,weights.T)}
        self.info['meanInfluence'].update({str(i):0.0 for i in self.diagonals})
        fill=None
        underlay=None
        if foreground is not None:
            raw=foreground.vertex_support(cameras)
        if (self.skin_fill or photo_preset) and self.head is not None and len(self.photos)==4:
            from skin_base import SkinBase
            underlay=SkinBase(model.groups,points,surface,n,raw,pixels,self.model_path,cameras,front,
                              photo_preset=photo_preset,fill_other=self.skin_fill,gradient=gradient)
            self.info['skinFill']=dict(vertices=sum(underlay.counts.values()),method='limb-underlay',photoPreset=photo_preset,
                                       regions=underlay.counts,grainSources=len(underlay.patches))
        elif self.skin_fill:
            alpha,colours=adjacent_skin(model.groups,points,surface,raw,pixels)
            self.info['skinFill']=dict(vertices=int(np.count_nonzero(alpha)),method='local-surface')
            if alpha.any():
                fill=colours*alpha[:,None]
                weights*=1-alpha[:,None]
        coords=self.uv.copy()
        coords[:,:,1]=1-coords[:,:,1]
        if getattr(self.head,'defer_ears',False):
            from ear_projection import identify
            identify(self.head,self.head.folder,'body',v,tri,model.groups)
            for side in getattr(self.head,'pending_ears',()):
                held=model.groups['ears']&((v[:,0]>0)==(side=='L'))
                weights[held]=0.
        maps=[np.column_stack([c[0],w]).astype('f') for c,w in zip(cameras,weights.T)]
        from surface_detail import GarmentBoundary
        boundary=GarmentBoundary(points,model.groups['skin_exterior'],self.photos,cameras,weights,confidence,surface)
        def measure(projection):
            samples=projection.samples(len(points))
            if underlay is not None:
                self.info['skinFill']['transfer']=underlay.adapt(samples)
            if self.limbs is not None:
                self.limbs.adapt(samples,raw.max(1),n)
        def paint_limbs(atlas,locate):
            samples=np.einsum('ij,ijk->ik',weights,pixels)
            self.limbs.paint(atlas,samples,points=points,locate=locate,gradient=gradient)
            self.info['limbTexture']=self.limbs.info
        atlas=bake(coords[is_skin]*SIZE-.5,skin,maps,[c[2] for c in cameras],fill,
                   boundary=boundary,underlay=underlay,foreground=foreground,
                   limb_paint=paint_limbs if self.limbs is not None else None,
                   limb_finish=getattr(self.limbs,'preset',None)=='sculpt-v2',
                   measure=measure if gradient and (photo_preset or self.limbs is not None) else None)
        self.info['garmentBoundary']=dict(bands=len(boundary.bands),alignedTexels=boundary.changed)
        # GNM's eye, cornea and mouth components have their own overlapping UVs.
        # Give them a separate front-projection tile, not the body's skin UVs.
        eye=np.empty((PAD,SIZE,3),np.uint8)
        lo=np.array([front.cx,front.top])-np.array([79.,12.])*front.step
        scale=PAD/(158.*front.step)
        transform=np.column_stack([np.eye(2)*scale,-lo*scale])
        eye[:,:PAD]=cv2.warpAffine(cameras[0][2],transform,(PAD,PAD),borderMode=cv2.BORDER_REPLICATE)
        eye[:,PAD:]=eye[:,PAD-1:PAD]
        tile=((cameras[0][0]-lo)*scale).clip(1,PAD-2)
        coords*=SIZE
        coords[~is_skin]=tile[tri[~is_skin]]+[0,SIZE]
        coords/=[SIZE,SIZE+PAD]
        packed=np.column_stack((tri.ravel(),coords.reshape(-1,2)))
        pairs,remap=np.unique(packed,axis=0,return_inverse=True)
        src=pairs[:,0].astype(int)
        texture=np.vstack([atlas,eye])
        packed_uv=pairs[:,1:]
        if self.head is not None:
            packed_uv,texture,report=self.head.apply(model,src,packed_uv,remap.reshape(tri.shape),texture)
            if self.head.detail:
                src,packed_uv,remap,texture,ear_report=self.head.ear_tiles(
                    src,packed_uv,remap.reshape(tri.shape),texture)
                report['earTiles']=ear_report
                report['atlas']=list(texture.shape[1::-1])
            if getattr(self.head,'pending_ears',None):
                report['pendingEars']=self.head.pending_ears
            self.info['head']=report
        # Only the leftmost PAD columns below the body atlas contain photos.
        # The ear tiles start after this row and portraits occupy the right half.
        origin = np.array([512, SIZE + 32])
        extent = np.array(texture.shape[1::-1])
        oral = (model.groups['teeth'] | model.groups['gums'] | model.groups['tongue'])[src]
        coords = packed_uv * extent - origin
        oral_strip(model.template, model.groups, src, coords, texture[SIZE+32:SIZE+224, 512:1024], tri if self.head is not None else None)
        packed_uv[oral] = (coords[oral] + origin) / extent
        if __package__: from .oral_atlas import paint
        else: from oral_atlas import paint
        if self.head is not None and 'mouth_sock' in model.groups:
            paint(texture, packed_uv[remap.reshape(tri.shape)]*extent-.5,
                  model.groups['mouth_sock'][tri].any(1))
        if getattr(self.limbs,'preset',None)=='sculpt-v2':
            self.limbs.nail_tiles(texture)
        ok,encoded=cv2.imencode('.png',texture,[cv2.IMWRITE_PNG_COMPRESSION,3])
        if not ok:raise RuntimeError('texture encoding failed')
        self.cache=(src,packed_uv,remap.reshape(tri.shape),encoded.tobytes())
        return v[src],display_normals[src],*self.cache[1:]
