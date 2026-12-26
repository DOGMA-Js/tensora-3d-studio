"""Local photo alignment on the existing GNM surface. No new input or model files."""
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d


def _ramp(a, lo, hi):
    t = np.clip((a - lo) / (hi - lo), 0., 1.)
    return t*t*(3-2*t)


def _sample(image, coords):
    # OpenCV remap has a 32767 pixel dimension limit.
    n = len(coords)
    grid = np.zeros(((n+511)//512, 512, 2), np.float32)
    grid.reshape(-1, 2)[:n] = coords
    result = cv2.remap(image, grid, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return result.reshape((-1,) + image.shape[2:])[:n]


def _lab(bgr):
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype('f')


def _material_axis(samples, skin):
    # Reject printed, ambiguous and low-contrast areas rather than forcing two materials.
    if len(samples) < 20 or len(skin) < 25:
        return None
    a = np.median(skin, axis=0)
    b = np.median(samples, axis=0)
    axis = b-a
    length = np.linalg.norm(axis)
    if length < 38 or np.median(np.linalg.norm(samples-b, axis=1)) > length*.34:
        return None
    if np.percentile(np.linalg.norm(skin-a,axis=1),70) > length*.45:
        return None
    return (a+b)*.5, axis/length


def _field(lab, pair, origin, scale):
    # Signed distance to the local clothing contour in normalized image units.
    centre, axis = pair
    margin = ((lab-centre)*axis).sum(2)
    cloth = (cv2.GaussianBlur(margin,(3,3),.65)>0).astype('uint8')
    if not cloth.any() or cloth.all():
        return None
    dist = cv2.distanceTransform(cloth,cv2.DIST_L2,5) - cv2.distanceTransform(1-cloth,cv2.DIST_L2,5)
    dist -= np.sign(dist)*.5
    smooth = cv2.GaussianBlur(dist, (0,0), max(.8,1.2*scale))
    grad = np.stack([cv2.Sobel(smooth,cv2.CV_32F,a,b,ksize=3,scale=.125)
                     for a,b in [(1,0),(0,1)]],2)
    grad *= (scale/np.maximum(.8,np.linalg.norm(grad,axis=2)))[:,:,None]
    return origin, dist/scale, grad


class GarmentBoundary:
    """Resolve competing photos on the UV texel grid, not across atlas cuts."""
    def __init__(self, points, skin, photos, cameras, weights, confidence=None, faces=None):
        self.bands = []
        self.changed = 0
        slots = list(photos)
        if slots != [0,2,4,6]:
            return
        x,y,_ = points.T
        self.weights = weights.astype("f",copy=False)
        self.confidence = self.weights if confidence is None else confidence.astype("f")
        if faces is not None and len(faces):
            # Spread only camera confidence across connected surface neighbours.
            # This damps abrupt anchor changes without filtering the garment itself.
            a=faces.ravel()
            b=faces[:,[1,2,0]].ravel()
            degree=np.maximum(1,np.bincount(a,minlength=len(points)))[:,None]
            for _ in range(5):
                average=np.column_stack([np.bincount(a,weights=c[b],minlength=len(points))
                                         for c in self.confidence.T])/degree
                self.confidence=(.5*self.confidence+.5*average).astype('f')
        self.cameras = cameras
        self.front = np.array([1.38,1.,1.38,1.],dtype='f')
        support = skin & (np.abs(x)<133)
        # A reference patch on the front of each garment and bare skin on the same person.
        # Estimate two axes independently so the briefs and top can have different colours.
        for lo,hi,centre,half in [(192,326,253,15),(353,554,431,19)]:
            front = cameras[0]
            ref = support & (weights[:,0]>.70)
            cloth = ref & (abs(y-centre)<half) & (abs(x)<68)
            if lo<300:
                cloth &= abs(x)>18
            bare = ref & (((y>331)&(y<370)) | ((y>570)&(y<641)))
            if not cloth.any() or not bare.any():
                continue
            def sample(mask):
                return _lab(_sample(front[2],front[0][mask]).reshape(-1,1,3))[:,0]
            axis = _material_axis(sample(cloth),sample(bare))
            if axis is None:
                continue
            mask = support & (y>=lo) & (y<=hi)
            fields = []
            for (xy,_,image),photo in zip(cameras,photos.values()):
                margin = int(25*photo.step)+3
                start = np.maximum(xy[mask].min(0).astype(int)-margin,0)
                end = xy[mask].max(0).astype(int)+margin
                crop = image[start[1]:end[1],start[0]:end[0]]
                fields.append(_field(_lab(crop),axis,start,photo.step))
            if any(f is not None for f in fields[1::2]) and any(f is not None for f in fields[::2]):
                self.bands.append((mask,fields))

    def resolve(self, total, faces, bary):
        # Only change projected pixels where trusted cameras disagree on material.
        # Interpolate the signed offsets, so a seam follows a single curving contour
        # even where the front, back and oblique projections meet at different heights.
        for mask,fields in self.bands:
            inside = mask[faces].all(1)
            if not inside.any():
                continue
            rows = np.flatnonzero(inside)
            ids, b = faces[rows],bary[rows]
            w = np.einsum('ij,ijk->ik',b,self.weights[ids])
            mix = (w[:,0]+w[:,2]>.025)&(w[:,1]+w[:,3]>.025)
            if not mix.any():
                continue
            rows,ids,b,w = rows[mix],ids[mix],b[mix],w[mix]
            dist = np.zeros_like(w)
            coords = []
            for j,(field,cam) in enumerate(zip(fields,self.cameras)):
                uv = np.einsum('ij,ijk->ik',b,cam[0][ids])
                coords.append(uv)
                if field is None:
                    w[:,j]=0
                else:
                    origin,sdf,_ = field
                    dist[:,j] = _sample(sdf,uv-origin)
            # Follow the same edge in neighbouring photos, even where only one
            # photo has crossed it. A soft support margin avoids a second faint outline.
            reliable = w > .02
            nearest = np.min(np.where(reliable,abs(dist),np.inf),axis=1)
            ix = np.flatnonzero((nearest<17)&(reliable.sum(1)>1))
            if not len(ix):
                continue
            d = dist[ix]
            score = np.einsum('ij,ijk->ik',b[ix],self.confidence[ids[ix]]) * self.front
            score *= _ramp(w[ix],0.,.09)
            score = np.maximum(score,.01*w[ix])
            target = (score*np.clip(d,-24,24)).sum(1)/score.sum(1)
            band = (1-_ramp(abs(d),12.,24.))*(1-_ramp(abs(target[:,None]),12.,20.))
            shift = (target[:,None]-d).clip(-16.,16.)*band
            shifted = np.zeros((len(ix),4,3),'f')
            old = np.zeros((len(ix),3),'f')
            aligned = d.copy()
            for j,(field,cam) in enumerate(zip(fields,self.cameras)):
                if field is None:
                    continue
                origin,sdf,grad = field
                uv = coords[j][ix]
                adjusted = uv + _sample(grad,uv-origin)*shift[:,j,None]
                old += _sample(cam[2],uv)*w[ix,j,None]
                shifted[:,j] = _sample(cam[2],adjusted)
                aligned[:,j] = _sample(sdf,adjusted-origin)
            # Only mix across the edge within one sample. Keep the original
            # contribution of unrelated cameras and any local skin fill.
            match = _ramp(aligned*np.sign(target[:,None]),-1.2,1.0)
            chosen = w[ix]*match
            mass = chosen.sum(1)
            usable = mass>.015
            chosen[usable] *= (w[ix][usable].sum(1)/mass[usable])[:,None]
            chosen[~usable] = w[ix][~usable]
            corrected = np.einsum('ij,ijk->ik',chosen,shifted)
            strength = (1-_ramp(nearest[ix],8.,17.))*_ramp(np.partition(w[ix],-2,axis=1)[:,-2],.02,.08)
            total[rows[ix]] += (corrected-old)*strength[:,None]
            self.changed += int((strength>0).sum())

def _toe_photo(photo, side):
    """Find four ordered dark interdigital creases in a clear barefoot front view.
    Work from the inside towards the little toe, independently on each foot.
    """
    h,w = photo.foreground.shape
    top = max(0,int(photo.top+946*photo.step))
    mid = int(photo.cx)
    if top>=h or not 1<=mid<w-1:
        return None
    fg = photo.foreground[top:,mid:] if side>0 else photo.foreground[top:,:mid]
    yy,xx = np.nonzero(fg)
    if len(xx)<100:
        return None
    x0,x1 = int(xx.min()),int(xx.max())
    width = x1-x0+1
    if width < 32 or not 30 < width/photo.step < 90 or (side>0 and x0<=1) or (side<0 and x1>=mid-2):
        return None
    if side>0:
        x0+=mid
        x1+=mid
    bottom = top+int(yy.max())
    begin,end = bottom-round(.32*width),bottom-round(.115*width)
    if begin<0 or end-begin<6:
        return None
    band = photo.image[begin:end,x0:x1+1]
    if side<0:
        band=band[:,::-1]
    gray = cv2.cvtColor(band,cv2.COLOR_BGR2GRAY).astype('f')
    # Look for an extended valley, not a single isolated shadow or a nail highlight.
    smooth = gaussian_filter1d(gray,max(.55,width*.009),axis=1)
    contrast = gaussian_filter1d(gray,width*.049,axis=1)-smooth
    strength = np.maximum(contrast,0).mean(0)
    u = np.linspace(0,1,width)
    creases=[]
    for lo,hi in [(.235,.395),(.405,.575),(.58,.735),(.745,.90)]:
        cand = np.flatnonzero((u>lo)&(u<hi))
        k = cand[strength[cand].argmax()]
        if (strength[k]<7 or (contrast[:,k]>5).mean()<.30 or
                strength[k]<max(strength[k-1],strength[k+1])):
            return None
        creases.append(u[k])
    gaps=np.diff(creases)
    if min(gaps)<.09 or max(gaps)>.24:
        return None
    return dict(inner=x0 if side>0 else x1, width=width, bottom=bottom, creases=np.asarray(creases))


class FootDetail:
    """Small, topology-preserving relief. No new bones, meshes or inferred nail colours."""
    def __init__(self, model, points, front):
        self.parts=[]
        self.mm=0.
        for side in (1,-1):
            cue=_toe_photo(front,side)
            if cue is None:
                continue
            idx=np.flatnonzero(model.groups['skin_exterior']&(points[:,1]>932)&(points[:,0]*side>0))
            if len(idx)<250:
                continue
            x,y,z=points[idx].T
            x=x*side
            lo,hi=x.min(),x.max()
            width=hi-lo
            length=np.ptp(z)
            if not (28<width<85 and 90<length<210 and width*.65<cue['width']/front.step<width*1.6):
                continue
            u=(x-lo)/width
            q=(z-z.min())/length
            # Smooth the individual toe envelope across neighbouring slices.
            grid=np.linspace(0.,1.,41)
            rim=np.full(len(grid),-np.inf)
            np.maximum.at(rim,np.rint(u*40).astype(int),q)
            valid=np.isfinite(rim)
            rim=gaussian_filter1d(np.interp(grid,grid[valid],rim[valid]),1.45)
            depth=np.maximum(0,np.interp(u,grid,rim)-q)
            toe=_ramp(q,.65,.82)*(1-_ramp(depth,.025,.20))
            height=(y.max()-y)/width
            gap=np.min(abs(u[:,None]-cue['creases']),1)
            groove=np.exp(-.5*(gap/.031)**2)
            # Small neutral toe depressions follow measured separations. Preserve sole contact.
            delta=np.zeros((len(idx),3))
            delta[:,2]=-.0048*groove*toe*_ramp(height,.01,.085)
            delta[:,1]=-.0026*groove*toe*_ramp(height,.055,.17)
            self.parts.append((idx,side,cue,u,q,height,toe,delta))

    def shape(self, vertices, tri):
        if not self.parts:
            return vertices
        change=np.zeros_like(vertices)
        for idx,*_,delta in self.parts:
            change[idx]=delta
        selected=tri[np.any(np.any(change!=0,axis=1)[tri],axis=1)]
        if not len(selected):
            return vertices
        def cross(v):
            a,b,c=v[selected].transpose(1,0,2)
            return np.cross(b-a,c-a)
        normal=cross(vertices)
        area=np.sum(normal*normal,axis=1)
        for factor in (1.,.75,.5,.25):
            result=vertices+factor*change
            after=cross(result)
            if (np.all(np.sum(after*normal,axis=1)>=.35*area) and
                    np.all(np.sum(after*after,axis=1)<=5.*area) and
                    result[:,1].min()>=vertices[:,1].min()-1e-6):
                self.mm=float(np.linalg.norm(result-vertices,axis=1).max()*1000.)
                return result
        self.mm=0.
        return vertices

    def project(self, cameras, weights):
        """Restrict toe colour to the tips; keep dorsal skin and heels out of the toe strip."""
        uv=cameras[0][0]
        for idx,side,cue,u,q,height,toe,_ in self.parts:
            width=cue['width']-1
            fade=1-_ramp(height,.52,1.)
            # The T-pose projection flattens the top of the foot into a thin band.
            # Reserve the final rows of the front photo for the tips, not the ankle.
            band=_ramp(q,.58,.79)*_ramp(toe,.04,.92)
            band=np.maximum(band,.80*_ramp(q,.60,.93))
            target=cue['bottom']-width*(.43-.265*band+.62*(height-.14).clip(-.1,.50))
            cap=cue['bottom']-width*(.37-.28*band)
            uv[idx,1]+=fade*(np.minimum(uv[idx,1]*(1-band)+target*band,cap)-uv[idx,1])
            uv[idx,0]+=band*(cue['inner']+side*width*u-uv[idx,0])
            front=toe*_ramp(height,.035,.13)*.96
            weights[idx]*=(1-front[:,None])
            weights[idx,0]+=front
