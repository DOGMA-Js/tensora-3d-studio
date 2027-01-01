"""Conservative silhouette refinement of a native GNM head, anchored at view 0."""
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares


def ramp(a, b, x):
    u = np.clip((x-a)/(b-a),0.,1.)
    return u*u*(3.-2.*u)


def basis(template, groups):
    """Smooth deformation fields in mm. Keep eyelids, mouth and neck fixed."""
    x,y,z = template.astype(float).T * 1000
    ax = abs(x)
    profile = ramp(23,9,ax)*ramp(246,266,y)*ramp(309,280,y)*ramp(109,131,z)
    chin = ramp(146,185,y)*ramp(223,203,y)*ramp(51,22,ax)*ramp(63,98,z)
    jaw = ramp(160,194,y)*ramp(255,217,y)*ramp(13,48,ax)*ramp(-3,42,z)
    skull = ramp(211,285,y)*ramp(12,-42,z)
    parietal = ramp(245,317,y)*ramp(46,-25,z)*ramp(9,62,ax)
    b = np.zeros((len(x),3,5))
    b[:,2,0] = profile
    b[:,2,1] = chin
    b[:,0,2] = np.sign(x)*jaw
    b[:,2,3] = -skull
    b[:,0,4] = np.sign(x)*parietal
    b[~groups["skin"]] = 0.
    return b


class Silhouette:
    """Two exact horizontal mesh crossings at each height in native coordinates."""
    def __init__(self, xyz, faces, exterior):
        self.xyz = xyz
        self.top = xyz[exterior,1].max()
        self.depth = np.arange(12.,215.,2.)
        edges = np.unique(np.sort(faces[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),1),axis=0)
        edges = edges[exterior[edges].all(1)]
        i,j = edges.T
        y = self.top-xyz[:,1]
        lo = np.searchsorted(self.depth,np.minimum(y[i],y[j]))
        length = np.searchsorted(self.depth,np.maximum(y[i],y[j]))-lo
        self.row = np.arange(length.sum()) - np.repeat(length.cumsum()-length-lo,length)
        self.a,self.b = np.repeat(edges,length,axis=0).T
        self.factor = (self.depth[self.row]-y[self.a])/(y[self.b]-y[self.a])
        self.points = self.crossings(xyz)

    def crossings(self, value):
        t = self.factor.reshape((-1,)+(1,)*(value.ndim-1))
        return value[self.a]*(1-t)+value[self.b]*t

    def outline(self, axis, points=None):
        pts = self.points if points is None else points
        val = pts @ axis
        order = np.lexsort((val,self.row))
        cuts = np.flatnonzero(np.diff(self.row[order]))+1
        keep = np.column_stack((order[np.r_[0,cuts]],order[np.r_[cuts,len(order)]-1]))
        return val[keep], keep


def read_photo(path,slot):
    error = f"{slot}번 사진은 머리 전체와 턱선이 보이도록 여백을 두고 단색 배경에서 촬영해 주세요."
    if path.is_symlink() or path.resolve().parent != path.parent.resolve():
        raise ValueError(error)
    image = cv2.imdecode(np.fromfile(path,np.uint8),cv2.IMREAD_COLOR)
    if image is None or min(image.shape[:2])<100 or max(image.shape[:2])>2048:
        raise ValueError(error)
    h,w = image.shape[:2]
    # Estimate background from the top corners and sides above the shoulders.
    border = np.vstack((image[:max(1,h//100)].reshape(-1,3),
                        image[:int(.67*h),:max(1,w//100)].reshape(-1,3),
                        image[:int(.67*h),-max(1,w//100):].reshape(-1,3)))
    bg = np.median(border,axis=0)
    spread = np.percentile(np.abs(border-bg).max(1),85)
    if spread>42:
        raise ValueError(error)
    diff = cv2.absdiff(cv2.GaussianBlur(image,(3,3),0),tuple(bg)+(0.,))
    mask = (diff.max(2)>max(10,spread*1.45+4.)).astype("uint8")
    size = max(3,round(h/270)|1)
    mask = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(size,size)))
    contours = cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    if not contours:
        raise ValueError(error)
    contour = max(contours,key=cv2.contourArea)
    x,top,width,height = cv2.boundingRect(contour)
    if height<max(110,h*.48) or top<1 or cv2.contourArea(contour)<.105*h*w:
        raise ValueError(error)
    mask.fill(0)
    cv2.drawContours(mask,[contour],-1,1,cv2.FILLED)
    rows = np.column_stack((mask.argmax(1),w-1-mask[:,::-1].argmax(1))).astype(float)
    upper = rows[top+int(height*.12):top+int(height*.44)]
    if upper[:,0].min()<1 or upper[:,1].max()>=w-1:
        raise ValueError(error)
    head_width = np.percentile(upper[:,1]-upper[:,0],83)
    if not .35<head_width/height<1.16:
        raise ValueError(error)
    rows[:top] = rows[top]
    rows[top+height:] = rows[top+height-1]
    rows = gaussian_filter1d(rows,max(.8,h/690),axis=0)
    return cv2.cvtColor(image,cv2.COLOR_BGR2RGB),mask,rows,top,head_width


def calibrated(photo, shell, angle):
    image,mask,rows,top,width = photo
    theta = np.deg2rad(angle)
    axis = np.array([np.cos(theta),0.,-np.sin(theta)])
    camera = np.array([np.sin(theta),0.,np.cos(theta)])
    outline,keep = shell.outline(axis)
    depth = shell.depth
    crown = (depth>=52)&(depth<100)
    scale0 = width / np.percentile(np.diff(outline[crown],axis=1),80)
    centre0 = np.average(rows[np.clip((top+depth[crown]*scale0).astype(int),0,len(rows)-1)])
    centre0 -= np.mean(outline[crown])*scale0
    row_index = np.arange(len(rows))
    def evaluate(p):
        scale = scale0*p[0]
        centre = centre0+scale*p[1]
        y = top+scale*(depth+p[2])
        target = np.column_stack([np.interp(y,row_index,a) for a in rows.T])
        target = (target-centre)/scale - p[3]*(depth[:,None]-105.)
        return target,scale,centre,y
    def residual(p):
        target,scale,centre,y = evaluate(p)
        error = (target-outline)
        return np.r_[error.ravel(),(p[0]-1.)*105.,p[1]*.25,p[2]*2.,p[3]*110.]
    fit = least_squares(residual,[1.,0.,0.,0.],bounds=([.74,-35.,-10.,-.09],[1.26,35.,10.,.09]),
                        loss="soft_l1",f_scale=3.5,max_nfev=24)
    target,scale,centre,y = evaluate(fit.x)
    error = target-outline
    score = np.mean(np.minimum(abs(error),14.))
    return dict(score=score,outline=outline,target=target,error=error,keep=keep,
                axis=axis,camera=camera,scale=scale,centre=centre,shift=fit.x[2],tilt=fit.x[3],
                y=y,angle=angle)


def capture(job,slot,shell):
    photo = read_photo(job/f"view{slot}.png",slot)
    angle = slot*45
    choices = [angle] if slot%2==0 else [angle,angle-13,angle+13]
    fit = min((calibrated(photo,shell,a) for a in choices),key=lambda f:f["score"])
    if slot in (2,6):
        mirror = calibrated(photo,shell,-angle)
        if mirror["score"]+.55<fit["score"]:
            direction = "왼쪽" if slot==2 else "오른쪽"
            raise ValueError(f"{slot}번 옆면은 코가 화면 {direction}을 향한 사진을 넣어 주세요.")
    if fit["score"]>9.8 or fit["y"][-1]>len(photo[0])*1.02:
        raise ValueError(f"{slot}번 사진의 윤곽이 맞지 않습니다. 방향과 머리 전체가 보이는 구도를 확인해 주세요.")
    return fit,photo[:2]


def surface_guard(v,delta,faces):
    """Bound vertex motion, reject flips and excessive local area change."""
    def cross(a):
        i,j,k = a[faces].transpose(1,0,2)
        return np.cross(j-i,k-i)
    sel = np.any(np.linalg.norm(delta,axis=1)[faces]>1e-8,axis=1)
    if not np.any(sel):
        return np.zeros_like(delta)
    faces = faces[sel]
    before = cross(v)
    magnitude = np.linalg.norm(before,axis=1)
    valid = magnitude>1.e-8
    delta *= min(1.,2.8/max(1.e-10,np.linalg.norm(delta,axis=1).max()))
    def stable(amount):
        after = cross(v+amount*delta)
        area = np.linalg.norm(after,axis=1)
        ratio = area[valid]/magnitude[valid]
        dot = np.sum(after[valid]*before[valid],axis=1)/(area[valid]*magnitude[valid]+1.e-30)
        return np.all((ratio>.69)&(ratio<1.42)&(dot>.955))
    if stable(1.):
        return delta
    # Saturate at the safe boundary instead of snapping an entire slider
    # down by half when a single triangle reaches the limit.
    lo,hi = 0.,1.
    for _ in range(16):
        mid = (lo+hi)*.5
        if stable(mid):
            lo = mid
        else:
            hi = mid
    return delta*lo


def tint(photo,fit,shell,normals,template,skin,*,projection=None):
    image,mask = photo
    calibrated_profile = projection is not None and abs(fit["camera"][0]) > .85
    if projection is None:
        lift = shell.top-shell.xyz[:,1]
        u = fit["centre"]+fit["scale"]*(shell.xyz@fit["axis"]+fit["tilt"]*(lift-105.))
        v = fit["y"][0]+fit["scale"]*(lift-shell.depth[0])
        projection = np.column_stack((u, v))
    mapping = projection.astype(np.float32)[:, None, :]
    def sample(a):
        return cv2.remap(a,mapping,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)[:,0]
    depth = sample(cv2.distanceTransform(mask,cv2.DIST_L2,3))/fit["scale"]
    tx,ty,tz = template.T
    facing = normals@fit["camera"]
    # Keep rear camera strictly on rear-facing occiput/nape (facing >= 0.28) so its
    # protruding left/right ears NEVER wrap forward onto the retroauricular scalp!
    is_back_cam = fit["camera"][2] < -0.5
    f_lo, f_hi = (0.28, 0.85) if is_back_cam else (0.20, 0.82)
    alpha = ramp(f_lo, f_hi, facing) * ramp(1.2, 6.5, depth) * ramp(.072, .112, ty)
    front_cut = np.where(ty > .205, ramp(.045, .107, tz), ramp(.068, .115, tz))
    if calibrated_profile:
        # Preserve the upper temple and lateral cheek when a calibrated
        # profile is available. Eyelids and lips remain frontal anchors.
        front_cut = ramp(.090, .124, tz)
    alpha *= 1 - front_cut
    alpha *= skin
    color = sample(image).astype(float)
    # Strongly shadowed brow pixels drift sideways when an auxiliary camera
    # does not exactly match the frontal expression. Reject using relative
    # luminance so that darker skin is handled consistently.
    temple = ramp(.27,.298,ty)*ramp(.369,.344,ty)*ramp(.018,.06,tz)
    luminance = color @ np.array([.213,.715,.072])
    reference = (alpha>.16)&(ty>.25)&(ty<.37)
    if np.count_nonzero(reference)>25:
        mid = max(1.,np.median(luminance[reference]))
        alpha *= 1.-temple*(1.-ramp(.57,.91,luminance/mid))
        alpha *= 1.-ramp(.251,.208,ty)*(1.-ramp(.39,.78,luminance/mid))
    return color,alpha


def refine(job,vertices,normals,faces,groups,template):
    job = Path(job)
    rgb = np.zeros(vertices.shape,dtype=np.float32)
    alpha = np.zeros(len(vertices),dtype=np.float32)
    file = job/"settings.json"
    if not file.is_file():
        return vertices.copy(),rgb,alpha,""
    settings = json.loads(file.read_text(encoding="utf-8-sig"))
    views = settings["views"]
    slots = [(i,views[i]/100.) for i in range(1,8)
             if views[i]>0 and (job/f"view{i}.png").is_file()]
    if not slots:
        return vertices.copy(),rgb,alpha,""
    xyz = vertices.astype(float)*1000.
    skin = groups["skin_exterior"]
    shell = Silhouette(xyz,faces,skin)
    fields = basis(template,groups)
    basis_at_edges = shell.crossings(fields)
    gain = np.array([settings[k] for k in ("nose","jaw","jaw","back","back")])/100.
    texture = settings["texture"]/100.
    colour_sum = np.zeros_like(xyz)
    coverage = np.zeros(len(xyz))
    accum = np.zeros(fields.shape[-1])
    denom = np.zeros_like(accum)
    observations = []
    for slot,weight in slots:
        fit,photo = capture(job,slot,shell)
        # Solve each anatomical control from actual profile residuals in millimetres.
        J = np.einsum("...ij,i->...j",basis_at_edges[fit["keep"]],fit["axis"]).reshape(-1,len(gain))
        residual = fit["error"].ravel()
        confidence = 1./(1.+(residual/9.)**2)
        information = (confidence[:,None]*J**2).sum(0)
        design = J.T@(confidence[:,None]*J)
        effect = np.linalg.solve(design+np.eye(len(gain))*.65,J.T@(confidence*residual))
        support = information/(information+1.7)
        accum += weight*support*np.clip(effect,-3.8,3.8)
        denom += weight*support
        observations.append((fit,weight))
        if texture>0:
            color,opacity = tint(photo,fit,shell,normals,template,skin)
            coverage += opacity*weight
            colour_sum += (opacity*weight)[:,None]*color
    coefficients = gain*accum/(.65+denom)
    delta = surface_guard(xyz,fields@coefficients,faces)
    # Keep the robust measured outline objective monotonic under the chosen settings.
    def objective(points):
        score = 0.
        for fit,weight in observations:
            actual = shell.outline(fit["axis"],points)[0]
            score += weight*np.mean(np.log1p(((actual-fit["target"])/9.)**2))
        return score
    if np.any(delta):
        start = objective(shell.points)
        for _ in range(6):
            if objective(shell.crossings(xyz+delta))<=start+1.e-9:
                break
            delta *= .5
        else:
            delta.fill(0.)
    rgb[:] = np.clip(colour_sum/np.maximum(coverage[:,None],1.e-8),0,255)
    alpha[:] = texture*.94*(1.-np.exp(-1.6*coverage))
    updated = vertices+(delta*.001).astype(vertices.dtype)
    note = f"정면과 추가 사진 {len(slots)}장을 사용했습니다. 보이지 않는 부분과 실제 크기는 추정값입니다."
    return updated,rgb,alpha,note
