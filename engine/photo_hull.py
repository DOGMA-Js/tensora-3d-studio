"""Local orthographic photo envelopes for the fitted GNM mesh (coordinates in mm)."""
from pathlib import Path
from functools import lru_cache
from hashlib import sha256,file_digest
import math
import cv2
import numpy as np
from PIL import Image
if __package__:from .rig import require
else:from rig import require

# Positive percentages interpolate toward measured limits, including inward fits.
HEAD_KEYS=('guideEarL','guideEarR','guideNose','guideBack','guideCrown')
BODY_KEYS=('guideWaist','guideHip','guideChest','guideArms','guideThigh')
KEYS=HEAD_KEYS+BODY_KEYS


def sources(root,mode):
    import pipeline
    root=Path(root)
    out=[]
    for part in (['body','head'] if mode=='body' else ['head']):
        folder=root/'head' if mode=='body' and part=='head' else root
        for k in (range(8) if part=='body' else (0,2,4,6)):
            path=folder/('front.png' if k==0 else f'view{k}.png')
            if not path.exists():continue
            require(pipeline.plain_local(path) and 0<path.stat().st_size<=64*1024**2)
            out.append((part,k,path))
    return out


def fingerprint(root,mode):
    digest=sha256()
    for part,k,path in sources(root,mode):
        digest.update((part+str(k)).encode())
        with path.open('rb') as stream:
            digest.update(file_digest(stream,'sha256').digest())
    return digest.hexdigest()


def read_photo(path):
    with Image.open(path,formats=['PNG']) as im:
        require(100<=min(im.size) and max(im.size)<=4096)
        im.thumbnail((1280,1280),Image.Resampling.LANCZOS)
        rgb=np.asarray(im.convert('RGB'))
    h,w=rgb.shape[:2]
    border=np.concatenate([rgb[:3].reshape(-1,3),rgb[:h//3,:3].reshape(-1,3),rgb[:h//3,-3:].reshape(-1,3)])
    tint=np.median(border,0)
    contrast=np.max(np.abs(rgb.astype('f')-tint.astype('f')),axis=2)
    binary=(contrast>np.clip(np.percentile(abs(border-tint).max(1),90)*2+12,20,55)).astype('uint8')
    count,labels,stats,_=cv2.connectedComponentsWithStats(binary)
    if count<2:return None
    j=1+np.argmax(stats[1:,4])
    x,y,width,height,area=stats[j]
    if area<.025*w*h or height<.36*h or area>.93*w*h:return None
    mask=(labels==j).astype('uint8')
    # Fill interior holes but retain negative space between the limbs and ear tips.
    curves,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(mask,curves,-1,1,cv2.FILLED)
    return mask,int(y),int(height)


class View:
    def __init__(self,k,mask,top,scale,centre,height):
        self.k=k
        self.mask=mask
        self.origin=centre
        self.profile=None
        self.top=top
        self.scale=float(scale)
        self.height=height
        theta=k*np.pi/4
        self.c=math.cos(theta)
        self.s=math.sin(theta)

    def centre_at(self,y):
        if self.profile is None:return self.origin
        return self.origin+self.scale*np.interp(y,*self.profile)

    def px(self,x,y,z):
        return self.centre_at(y)+self.scale*(x*self.c-z*self.s), self.top+self.scale*(self.height-y)

    def extent(self,y):
        row=int(round(self.top+self.scale*(self.height-y)))
        if not 0<=row<len(self.mask):return None
        xx=np.flatnonzero(self.mask[row])
        if len(xx)<3:return None
        return (xx[[0,-1]]-self.centre_at(y))/self.scale


def central(mask,row):
    line=mask[int(np.clip(row,0,len(mask)-1))]
    mid=len(line)//2
    if not line[mid]:return None
    return (mid-int(line[:mid][::-1].argmin()),mid+int(line[mid:].argmin()))


def align_profiles(cams,v,g):
    # A fitted T pose and the side photographs can have different posture.
    # Register centre lines without stretching either side of a camera row.
    top=v[:,1].max()
    height=np.ptp(v[:,1])
    skin=g['skin_exterior']&~g['ears']
    y=v[:,1]
    for k in (2,6):
        if k not in cams:continue
        cam=cams[k]
        along=v[:,0]*cam.c-v[:,2]*cam.s
        rows=[]
        # Sample the skull, torso and lower body. Arms, neck and toes can
        # dominate silhouette width and are deliberately not registration anchors.
        for t in (.062,.110,.295,.367,.442,.515,.59,.685,.77,.865,.92):
            scores=[]
            for f in np.linspace(t-.017,t+.017,9):
                level=top-f*height
                pair=cam.extent(level)
                if pair is None:continue
                band=skin&(abs(y-level)<.006*height)
                if band.sum()<8:continue
                span=along[band]
                if np.ptp(span)<12:continue
                scores.append(pair.mean()-.5*(span.max()+span.min()))
            if len(scores)>=4:
                rows.append((top-t*height,float(np.clip(np.median(scores),-.065*height,.065*height))))
        if len(rows)>=4:cam.profile=np.array(rows[::-1]).T

def cameras(data,v,g,part):
    top=v[:,1].max()
    eyes=v[g['eyes']].mean(0)
    h=top-v[:,1].min()
    result={}
    if 0 not in data:return result
    img,y0,high=data[0]
    if part=='head':
        cap=v[(v[:,1]>eyes[1]+8)&(v[:,1]<top-18)]
        if len(cap)<8:return result
        width=np.ptp(cap[:,0])
        # Use the central cranial cross section above the ears. A long ear
        # must not shrink the entire skull by changing the image bounding box.
        widths=[central(img,y0+high*t) for t in np.linspace(.13,.30,24)]
        widths=np.asarray([p for p in widths if p is not None and p[1]>p[0]+10])
        if len(widths)<8 or width<60:return result
        scale=float(np.percentile(np.diff(widths,axis=1),92)/width)
        if not .35<scale<12:return result
    for k,(mask,t,span) in data.items():
        if part=='body':
            s=span/h
            rows=[central(mask,t+span*u) for u in (.31,.34,.38,.42,.46)]
            cols=[(p[0]+p[1])*.5 for p in rows if p is not None]
            if not cols:continue
            centre=float(np.median(cols))
            base=v[(v[:,1]>top-.46*h)&(v[:,1]<top-.31*h)]
            u=base[:,0]*np.cos(k*np.pi/4)-base[:,2]*np.sin(k*np.pi/4)
            centre-=s*float((u.min()+u.max())/2)
        else:
            # Match magnification between the four head close-ups without
            # normalizing profile length (that is the quantity to recover).
            s=scale*np.clip(span/high,.88,1.12)
            if k in (0,4):
                rows=[central(mask,t+span*u) for u in (.14,.16,.18,.20)]
                cols=[(p[0]+p[1])*.5 for p in rows if p is not None]
                if not cols:continue
                centre=float(np.median(cols))-s*eyes[0]*(1 if k==0 else -1)
            else:
                # Register to the forehead, independent of the nose and occiput.
                sign=-1 if k==2 else 1
                anchors=[]
                for y in np.linspace(top-76,top-38,15):
                    band=v[(abs(v[:,1]-y)<4)&(abs(v[:,0]-eyes[0])<30)]
                    row=int(t+(top-y)*s)
                    if not len(band) or row>=len(mask):continue
                    xx=np.flatnonzero(mask[row])
                    if len(xx)>8:anchors.append(xx[0 if k==2 else -1]-s*sign*band[:,2].max())
                if len(anchors)<6:continue
                centre=float(np.median(anchors))
        result[k]=View(k,mask,t,s,centre,top)
    if part=='body':align_profiles(result,v,g)
    return result


def sections(views,box):
    """Orthographic visual hull. Slice the intersection, preserving separate loops."""
    if not views:return []
    lower,upper=map(np.asarray,box)
    dims=np.maximum(18,np.ceil((upper-lower)/max(2.2,(upper-lower).max()/158))).astype(int)
    xx,yy,zz=[np.linspace(a,b,n) for a,b,n in zip(lower,upper,dims)]
    volume=np.ones((len(yy),len(zz),len(xx)),bool)
    for cam in views.values():
        # Side registration depends on height. Its horizontal coordinate
        # depends on Z only, so the grid still fits in a 2-D lookup table.
        if cam.profile is None:
            px,py=cam.px(xx[None,:],yy,zz[:,None])
            ix=np.rint(px).astype(int)[None,:,:]
        else:
            px,py=cam.px(0.,yy[:,None,None],zz[None,:,None])
            ix=np.rint(px).astype(int)
        iy=np.rint(py).astype(int).reshape(-1)
        h,w=cam.mask.shape
        softened=cv2.dilate(cam.mask,np.ones((3,3),np.uint8))
        valid=(ix>=0)&(ix<w)
        volume &= (softened[iy.clip(0,h-1)[:,None,None],ix.clip(0,w-1)]!=0)&valid&((iy>=0)&(iy<h))[:,None,None]
    if not volume.any():return []
    loops=[]
    for axis,rows,cols,levels in [(0,zz,xx,25),(1,yy,xx,12),(2,yy,zz,15)]:
        for i in np.unique(np.linspace(1,volume.shape[axis]-2,levels).astype(int)):
            m=np.take(volume,i,axis).astype('uint8')
            curves,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
            for curve in curves:
                if cv2.contourArea(curve)<4:continue
                q=cv2.approxPolyDP(curve,.75,True)[:,0]
                if len(q)<3:continue
                r,c=rows[q[:,1]],cols[q[:,0]]
                t=np.full_like(r,(yy,zz,xx)[axis][i])
                pts=np.stack([(c,t,r),(c,r,t),(t,r,c)][axis],axis=1)
                loops.append(np.round(pts,2).tolist())
    return loops


def _ramp(x,a,b):
    u=np.clip((x-a)/(b-a),0,1)
    return u*u*(3-2*u)


def _preserve_folds(vertices,tri,field,delta,peak,allowed,*,iterations=40):
    """Adjust the influence field locally, without blunting the tip.

    For a single drag, each vertex moves parallel to delta. Signed area
    projected onto the original normal is linear in the three weights.
    Project violating faces onto that constraint, pinning the root and tip.
    """
    tri=tri[allowed[tri].any(1)]
    a,b,c=vertices[tri].transpose(1,0,2)
    normal=np.cross(b-a,c-a)
    unit=normal/np.maximum((normal*normal).sum(1,keepdims=True),1.e-12)
    j=(unit*np.cross(delta,c-a)).sum(1)
    k=(unit*np.cross(b-a,delta)).sum(1)
    coef=np.column_stack([-j-k,j,k])
    movable=allowed.copy()
    movable[peak]=False
    adjust=coef*movable[tri]
    den=(adjust*adjust).sum(1)
    out=field.copy()
    for _ in range(iterations):
        signed=1.+(coef*out[tri]).sum(1)
        bad=np.flatnonzero((signed<.27)&(den>1.e-10))
        if not len(bad):break
        for row in bad:
            ids=tri[row]
            deficit=.73+np.dot(coef[row],out[ids])
            if deficit<0:
                out[ids]=np.clip(out[ids]-adjust[row]*deficit/den[row],0.,1.)
    return out


class Guide:
    def __init__(self,root,mode,vertices,tri,g,*,trace_ears=False,head_files=None):
        self.trace_ears=trace_ears
        self.ear_residuals={}
        self.ear_registration={}
        self.v=vertices.astype(float)*1000
        self.tri=tri
        self.g=g
        self.mode=mode
        self.views={}
        self.controls={}
        self.constraints={}
        self.loops={}
        self.notes=[]
        self.pictures={}
        files=sources(root,mode) if head_files is None else head_files
        self.ear_scan=head_files is not None
        for part in ('head','body'):
            data={}
            for tag,k,p in files:
                if tag==part:
                    obs=read_photo(p)
                    if obs is not None:data[k]=obs
                    self.pictures[part,k]=p
            if not data:continue
            cams=cameras(data,self.v,g,part)
            if not cams:continue
            if not (2 in cams or 6 in cams):
                self.notes.append(part)
                # Open contours are evidence, not permission to infer depth.
                self.loops[part]=self.flat(cams[0],part)
                self.views[part]=cams
                continue
            self.views[part]=cams
            if part=='head':self.head(cams)
            else:self.body(cams)

    def flat(self,cam,part):
        contour,_=cv2.findContours(cam.mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        q=cv2.approxPolyDP(max(contour,key=cv2.contourArea),1.,True)[:,0]
        y=cam.height-(q[:,1]-cam.top)/cam.scale
        u=(q[:,0]-cam.centre_at(y))/cam.scale
        return [np.column_stack([cam.c*u,y,-cam.s*u]).round(2).tolist()]

    def add(self,key,part,index,target,field,evidence,limit):
        start=self.v[index]
        d=np.asarray(target)-start
        dist=np.linalg.norm(d)
        if dist<.65 or not np.isfinite(dist):return
        d=d*min(1.,limit/dist)
        # Limit the target to the intersection of registered silhouettes,
        # allowing a small tolerance for subpixel errors and fixed landmarks.
        steps=np.linspace(0,1,81)
        path=start[None,:]+steps[:,None]*d
        for slot,cam in self.views[part].items():
            if slot%2 and part=='body':continue  # oblique poses are soft guides
            if key.startswith('guideEar') and slot in (2,6):
                # The far ear is occluded in the opposite profile.
                if (slot==2)!=(key=='guideEarL'):continue
            if key in ('guideWaist','guideHip','guideArms','guideThigh') and slot in (2,6):continue
            if key in ('guideChest','guideNose','guideBack') and slot in (0,4):continue
            if (part,slot) not in self.constraints:
                self.constraints[part,slot]=cv2.distanceTransform(1-cam.mask,cv2.DIST_L2,5)
            u,t=cam.px(*path.T)
            err=cv2.remap(self.constraints[part,slot],np.column_stack([u,t]).astype('f')[:,None,:],
                          None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=10000).ravel()/cam.scale
            # The shaft of an elf ear need not be straight. Only register
            # its tip; the smooth deformation is anchored to its original root.
            good=err<=max(3.,float(err[0])+.5)
            last=np.flatnonzero(good)[-1]
            if not key.startswith('guideEar') and not good.all():last=np.flatnonzero(~good)[0]-1
            d=d*steps[last]
            path=start[None,:]+steps[:,None]*d
        if np.linalg.norm(d)<.45:return
        self.controls[key]=(part,int(index),d,field.astype('f'),int(evidence))

    def head(self,cams):
        v,g=self.v,self.g
        x,y,z=v.T;top=y.max();mid=v[g['eyes']].mean(0)
        skin=g['skin_exterior']
        domain=skin & (y>top-262)
        side=[cams[k] for k in (2,6) if k in cams]
        front=[cams[k] for k in (0,4) if k in cams]
        rear_bound=min(z[domain].min()-140.,-165.)

        def depth(h,near):
            a=[]
            for cam in side:
                b=cam.extent(h)
                if b is not None:
                    b=b if cam.k==6 else -b[::-1]
                    a.append(b[1 if near else 0])
            return float(np.median(a)) if a else None
        # Register vertical position to the nose ridge before evaluating any
        # targets. Moving the registration also moves the 3D cage and traces.
        nose=np.flatnonzero(g['nose_region'])
        protected=np.zeros(len(v),bool)
        for region in ('eyes','eye_sockets','mouth_sock','upper_lip','lower_lip',
                       'teeth','gums','tongue','upper_teeth_and_gums','lower_teeth_and_gums'):
            if region in g:protected|=g[region]
        tip=nose[np.argmax(z[nose])]
        peaks=[]
        for cam in side:
            heights=np.arange(y[tip]-23,y[tip]+24)
            vals=[cam.extent(h) for h in heights]
            if any(b is None for b in vals):continue
            frontmost=np.array([b[1] if cam.k==6 else -b[0] for b in vals])
            j=int(np.argmax(frontmost))
            if 1<j<len(heights)-2:peaks.append(y[tip]-heights[j])
        lift=0.
        if peaks and np.ptp(peaks)<12:
            lift=float(np.clip(np.median(peaks),-19.,19.))
            for cam in cams.values():cam.height+=lift
        # The two silhouette tips can be much farther apart than GNM's ears.
        ear=g['ears']
        edges=self.tri[ear[self.tri].any(1)&~ear[self.tri].all(1)]
        boundary=np.unique(edges[ear[edges]])
        for sign,key in [(1,'guideEarL'),(-1,'guideEarR')]:
            m=ear&(x*sign>0)
            ids=np.flatnonzero(m)
            if not len(ids):continue
            cx,cy,cz=np.median(v[m],0)
            score=.68*(sign*x-abs(cx))+.20*(y-cy)-.22*(z-cz)
            peak=ids[np.argmax(score[ids])]
            rim=boundary[x[boundary]*sign>0]
            if not len(rim):continue
            low=score[rim].max()
            if score[peak]-low<2:continue
            tips=[]
            for cam in front:
                q=np.arange(top-167,top-46,.8)
                u=np.array([cam.extent(h) if cam.extent(h) is not None else [0.,0.] for h in q])
                lateral=sign*(1 if cam.k==0 else -1)
                width=(u[:,1] if lateral==1 else -u[:,0])
                j=np.argmax(width)
                if width[j]>abs(x[peak])+4:
                    tips.append((width[j],np.median(q[width>=width[j]-2.])))
            if not tips:continue
            tx,ty=np.median(tips,axis=0)
            if getattr(self,'trace_ears',False):
                if __package__:from .ear_trace import profile_tip, influence
                else:from ear_trace import profile_tip, influence
                slot=2 if sign==1 else 6
                cam=cams.get(slot)
                if cam is None or np.ptp(np.array(tips)[:,0])>14 or np.ptp(np.array(tips)[:,1])>20:
                    continue
                trace=profile_tip(self.pictures.get(('head',slot)),cam,np.array([cx,cy,cz]),ty,sign)
                if trace is None:continue
                tip_y,tz=trace[0]
                # Fuse the observed heights, keeping lateral width and
                # posterior reach independent. No width-to-depth multiplier.
                target=np.array([sign*tx,.60*ty+.40*tip_y,tz])
                if tz>z[peak]+5 or np.linalg.norm(target-v[peak])>155:continue
                allowed=m.copy();allowed[rim]=False
                strength=influence(v,m,rim,peak,score,low,trace)
                # Distribute the pull across adjacent helix vertices before
                # enforcing face orientation. Root, lobe and tip stay pinned.
                local=self.tri[m[self.tri].all(1)]
                a,b=local.ravel(),local[:,[1,2,0]].ravel()
                degree=np.maximum(1,np.bincount(a,minlength=len(v)))
                movable=allowed&(strength>.02)
                movable[peak]=False
                for _ in range(3):
                    mean=np.bincount(a,weights=strength[b],minlength=len(v))/degree
                    strength[movable]=.7*strength[movable]+.3*mean[movable]
                strength=_preserve_folds(v,self.tri,strength,target-v[peak],peak,allowed,iterations=350)
                self.add(key,'head',peak,target,strength,len(tips)+1,155.)
                if key in self.controls:
                    # Keep profile-to-front height differences out of the head
                    # registration. Restrict the photo correction to this ear.
                    self.ear_registration[slot]=(key,peak,trace[0],strength)
                continue
            lo=depth(ty,False)
            if lo is None:continue
            reach=tx-abs(x[peak])
            # Use the measured side silhouette as the posterior limit. In a
            # head-on overlap the ear cannot be localized behind the skull.
            # Profile tips that project behind the cranium provide a direct
            # rear limit. Ignore the hidden ear in the opposite profile.
            cam=cams.get(2 if sign==1 else 6)
            tz=max(lo+1.,z[peak]-1.45*reach)
            if cam is not None:
                b=cam.extent(ty)
                if b is not None:
                    measured=-b[1] if cam.k==2 else b[0]
                    if measured<z[domain&~ear].min()-4.:
                        tz=max(measured+1.,z[peak]-3.4*reach)
            strength=np.zeros(len(x));strength[m]=np.clip((score[m]-low)/(score[peak]-low),0,1)**1.55
            target=np.array([sign*tx,ty,tz])
            allowed=m.copy();allowed[rim]=False
            strength=_preserve_folds(v,self.tri,strength,target-v[peak],peak,allowed)
            self.add(key,'head',peak,target,strength,len(tips)+int(cam is not None),125.)
        if getattr(self,'ear_scan',False):return
        nz=depth(y[tip],True)
        if nz is not None:
            field=np.exp(-.5*np.sum(((v-v[tip])/[16.,18.,22.])**2,axis=1))
            # Move the interior and the outer nose together. A hard skin-only
            # mask would pinch the nostril boundary on a long nose.
            field*=_ramp(abs(x-x[tip]),27.,15.)*_ramp(y,y[tip]-21.,y[tip]-6.)
            field*=~(ear|protected)
            self.add('guideNose','head',tip,[x[tip],y[tip],nz],field,len(side),48.)
        skull=domain & ~ear & (y>top-140)&(abs(x)<42)
        back=np.flatnonzero(skull)[np.argmin(z[skull])]
        bz=depth(y[back],False)
        if bz is not None:
            field=_ramp(z,max(z[back]+25,mid[2]-65),z[back])*_ramp(y,top-221,top-130)
            field*=~(protected|ear)
            self.add('guideBack','head',back,[x[back],y[back],bz],field,len(side),140.)
        peak=int(np.argmax(y))
        if lift:
            self.add('guideCrown','head',peak,[x[peak],top+lift,z[peak]],
                     _ramp(y,top-90,top)*~(ear|protected),len(peaks),19.)
        self.loops['head']=sections(cams,([-199.,top-250.,rear_bound],[199.,max(top,top+lift)+4.,z[domain].max()+65.]))

    def body(self,cams):
        v,g=self.v,self.g;x,y,z=v.T;h=np.ptp(y);top=y.max()
        self.loops['body']=sections(cams,([-h*.58,y.min()-4,-.25*h],[h*.58,top+4,.25*h]))
        skin=g['skin_exterior']&~g['head']
        for key,t,spread in [('guideWaist',.39,.047),('guideHip',.493,.047),('guideThigh',.614,.065)]:
            height=top-t*h
            band=skin&(abs(y-height)<.013*h)&(x>0)
            if not band.any():continue
            i=np.flatnonzero(band)[np.argmax(x[band])]
            pairs=[cams[k].extent(y[i]) for k in (0,4) if k in cams]
            widths=[(b[1]-b[0])/2 for b in pairs if b is not None]
            if not widths:continue
            field=np.tanh(x/13)*np.exp(-.5*((y-y[i])/(spread*h))**2)
            field*=skin*_ramp(abs(x),8.,x[i]*.76)
            self.add(key,'body',i,[np.median(widths),y[i],z[i]],field,len(widths),.023*h)
        band=skin&(abs(y-(top-.28*h))<.033*h)&(abs(x)<h*.09)
        if band.any():
            i=np.flatnonzero(band)[np.argmax(z[band])]
            depths=[cams[k].extent(y[i]) for k in (2,6) if k in cams]
            dep=[(b[1]-b[0]) for b in depths if b is not None]
            section=skin&(abs(y-y[i])<.006*h)&(abs(x)<h*.09)
            if dep and section.any():
                field=_ramp(z,0.,z[i])*np.exp(-.5*((y-y[i])/(.05*h))**2)*skin
                self.add('guideChest','body',i,[x[i],y[i],z[i]+np.median(dep)-np.ptp(z[section])],field,len(dep),.02*h)
        j=np.argmax(x)
        span=[np.ptp(np.nonzero(cams[k].mask)[1])/cams[k].scale/2 for k in (0,4) if k in cams]
        field=_ramp(abs(x),.10*h,.44*h)*np.sign(x)
        self.add('guideArms','body',j,[np.median(span),y[j],z[j]],field,len(span),.035*h)

    def payload(self):
        traces={part:{k:self.flat(cam,part)[0] for k,cam in cams.items()} for part,cams in self.views.items()}
        return dict(loops=self.loops,traces=traces,views={k:sorted(cams) for k,cams in self.views.items()},
                    partial=self.notes,handles=[dict(key=k,group=part,point=self.v[i].round(3).tolist(),
                     target=(self.v[i]+d).round(3).tolist(),evidence=n) for k,(part,i,d,_,n) in self.controls.items()])

    def for_revision(self,vertices):
        # The photograph, camera and target never follow an edited feature.
        # Keep only the travel still available along each original handle.
        current=vertices.astype(float)*1000
        residual={}
        for key,(part,i,d,field,count) in self.controls.items():
            if getattr(self,'trace_ears',False) and key.startswith('guideEar'):
                # Older revisions may have overshot on a different axis.
                # Restore only the moving ear, keeping its attachment fixed.
                target=self.v[i]+d
                step=target-current[i]
                if np.linalg.norm(step)>=.45:
                    delta=self.v+field[:,None]*d-current
                    active=self.g['ears'] & (self.v[:,0]*self.v[i,0]>0)
                    boundary=self.tri[active[self.tri].any(1)&~active[self.tri].all(1)]
                    active[np.unique(boundary)]=False
                    delta[~active]=0.
                    self.ear_residuals[key]=delta
                    residual[key]=(part,i,step,field,count)
                continue
            remaining=1.-np.dot(current[i]-self.v[i],d)/np.dot(d,d)
            step=d*np.clip(remaining,0.,1.)
            if np.linalg.norm(step)>=.45:
                residual[key]=(part,i,step,field,count)
        self.v=current
        self.controls=residual
        return self

    def deform(self,xyz,values):
        start=xyz.astype('f8')*1000
        delta=np.zeros_like(start)
        for key,value in values.items():
            require(key in self.controls,'No measured target for this feature.')
            part,i,d,field,_=self.controls[key]
            # A slider may already have moved this handle towards its target.
            remaining=1.-np.dot(start[i]-self.v[i],d)/np.dot(d,d)
            field_delta=getattr(self,'ear_residuals',{}).get(key)
            if field_delta is None:field_delta=field[:,None]*d
            delta+=field_delta*(np.clip(remaining,0.,1.)*value/100.)
        norm=lambda v: np.cross(v[self.tri[:,1]]-v[self.tri[:,0]],v[self.tri[:,2]]-v[self.tri[:,0]])
        before=norm(start)
        mass=np.sum(before**2,1)
        for step in (1.,.94,.87,.8,.7,.55,.4,.25,.125,.0625):
            out=((start+step*delta)*.001).astype('<f4')
            after=norm(out.astype('f8')*1000)
            if np.isfinite(out).all() and np.all(np.sum(before*after,1)[mass>1.e-9]>.08*mass[mass>1.e-9]):
                return out,step
        raise ValueError('Unsafe contour')

@lru_cache(maxsize=1)
def _cached(source,mode,reference,stamp,trace_ears=False):
    from .mesh_edit import BODY,HEAD,Pack,correspondence
    pack=Pack(source)
    with np.load(BODY if mode=='body' else HEAD,allow_pickle=False) as ref:
        g=dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
        v,_=correspondence(pack,mode,ref,g)
        registered=v if reference==source else correspondence(Pack(reference),mode,ref,g)[0]
        guide=Guide(source.parent,mode,registered,ref['triangles'].copy(),g,trace_ears=trace_ears)
        return guide if reference==source else guide.for_revision(v)


def reference_mesh(source,mode,photos):
    # base.glb in a sculpt revision is the exact shape *before* that edit.
    # A generation's base.glb instead denotes the pre-auto fit. Never use it.
    import pipeline as pipe
    current=source.parent.name
    if source.parent.parent!=pipe.JOBS:return source
    reference=source
    seen=set()
    while current not in seen:
        seen.add(current)
        record=pipe.records.get(current)
        if not record or record.get('mode')!=mode:break
        if record.get('autoEarSides') and not record.get('editOf'):
            before=pipe.JOBS/current/'ear-before.glb'
            if pipe._local(before) and fingerprint(before.parent,mode)==photos:
                reference=before
            break
        parent=record.get('editOf')
        if not isinstance(parent,str) or not (pipe.VALID_ID.fullmatch(parent) or parent in ('face','body')):break
        snap=pipe.file_for(current,'base.glb')
        if snap is None:break
        if current!=source.parent.name and fingerprint(snap.parent,mode)!=photos:break
        reference=snap
        current=parent
    return reference


def get(source,mode,*,trace_ears=False):
    photos=fingerprint(source.parent,mode)
    ref=reference_mesh(source,mode,photos)
    def digest(path):
        with path.open('rb') as f:return file_digest(f,'sha256').hexdigest()
    return _cached(source,mode,ref,(digest(source),None if ref==source else digest(ref),photos),trace_ears)
