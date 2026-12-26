"""Registered photographic detail for the upper/inner arm, medial leg and crown.

Only fixed packaged plates are read. Body projections use native surface positions
before UV splitting. The crown uses the same GNM Head coordinates in both modes.
"""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d

ROOT=Path(__file__).resolve().parents[1]/'presets'/'skin'
ARM, LEG, CROWN = 1, 2, 4


def _ease(x,lo,hi):
    t=np.clip((x-lo)/(hi-lo),0.,1.)
    return t*t*(3.-2.*t)


@lru_cache(maxsize=3)
def _plate(name):
    if name not in ('arms','legs','crown'):
        raise ValueError('Unknown reference')
    path=ROOT/(name+'.png')
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<6*1024**2:
        raise ValueError('Missing reference plate')
    image=cv2.imdecode(np.fromfile(path,np.uint8),cv2.IMREAD_COLOR)
    if image is None or image.shape[:2] != {
            'arms':(887,1774),'legs':(1254,1254),'crown':(1254,1254)}[name]:
        raise ValueError('Unexpected reference dimensions')
    return image


def _detail(image,mask,amount):
    # Remove baked lighting and background without discarding the actual joint
    # creases, vein colour, pore detail or direction of growth in the reference.
    source=image.astype('f')
    support=mask.astype('f')
    def lowpass(a):
        return cv2.GaussianBlur(a,(0,0),sigmaX=22,sigmaY=22)
    local=lowpass(source*support[:,:,None])/np.maximum(lowpass(support)[:,:,None],.001)
    fine=source-cv2.GaussianBlur(source,(0,0),.9)
    result=(source-local)*amount+fine*.42
    result[~mask]=0.
    return np.clip(result,-62.,36.)


def _lookup(field,coords):
    n=len(coords)
    if n==0:
        return np.empty((0,3),'f')
    data=np.zeros(((n+511)//512,512,2),'f')
    data.reshape(-1,2)[:n]=coords
    return cv2.remap(field,data,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE).reshape(-1,3)[:n]


@lru_cache(maxsize=3)
def _strip(name,underside):
    photo=_plate(name)
    if name=='arms':
        half=photo.shape[0]//2
        photo=photo[half:] if underside else photo[:half]
    else:
        # Vein-free skin swatch. Keep texel density comparable along both axes.
        size=photo.shape[1]
        field=.52*_detail(photo,np.ones(photo.shape[:2],bool),.80)
        return field,np.full(size,.31*size),np.full(size,.69*size)
    mask=(photo[:,:,0]<222)&(photo[:,:,2].astype(int)-photo[:,:,0]>10)
    margin=cv2.erode(mask.astype('uint8'),np.ones((11,11),np.uint8)).astype(bool)
    lo=gaussian_filter1d(margin.argmax(0).astype('f'),5)
    hi=gaussian_filter1d((len(photo)-1-margin[::-1].argmax(0)).astype('f'),5)
    return _detail(photo,margin,.78),lo,hi


def _section(axis,z,domain):
    # Use the actual near and far borders of each limb, not the width of the torso.
    pos=np.rint(axis).astype(int).clip(0,1000)
    hi=np.full(1001,-np.inf)
    lo=np.full(1001,np.inf)
    np.maximum.at(hi,pos[domain],z[domain])
    np.minimum.at(lo,pos[domain],z[domain])
    # A one-unit row can hold only one vertex on a low-density surface.
    # Estimate both silhouettes over a neighbourhood before interpolating.
    lo=minimum_filter1d(lo,23)
    hi=maximum_filter1d(hi,23)
    ok=np.flatnonzero(np.isfinite(hi)&(hi-lo>=4.))
    if len(ok)<3:
        return np.zeros_like(z)
    def envelope(a):
        return gaussian_filter1d(np.interp(np.arange(1001),ok,a[ok]),7)[pos]
    a,b=envelope(lo),envelope(hi)
    transverse=(a+b-2*z)/np.maximum(b-a,4)
    # Bound smoothly even at the last ring, where only one silhouette may be known.
    return transverse/(1.+transverse**8)**.125


class LimbProjection:
    def __init__(self,region,axis,domain,z,normals,sw,sign,gradient=0):
        self.gradient=gradient/100.
        self.profile=None
        self.region=region
        self.sign=sign
        self.cross=_section(axis,z,domain).astype('f')
        self.up=normals[:,1].astype('f')
        # Bone transitions identify the elbow or knee even on unusual proportions.
        proximal,distal=sw[0],sw[1]
        ring=domain & (proximal>.13) & (distal>.13)
        joint=float(np.median(axis[ring])) if ring.sum()>=3 else (244. if region=='arm' else 710.)
        if region=='arm':
            joint=np.clip(joint,178.,308.)
            self.u=np.interp(axis,[58.,joint,389.],[.015,.456,.965]).astype('f')
        else:
            joint=np.clip(joint,618.,787.)
            self.u=np.interp(axis,[485.,joint,942.],[.012,.425,.972]).astype('f')

    def sample(self,ids,bary):
        def interp(v):
            return np.einsum('ij,ij->i',bary,v[ids])
        u=interp(self.u)
        transverse=interp(self.cross)
        up=interp(self.up)
        result=np.zeros((len(u),3),'f')
        for underside in ((False,True) if self.region=='arm' else (False,)):
            rows=(up<0)==underside if self.region=='arm' else np.ones(len(up),bool)
            if not np.any(rows):
                continue
            field,lo,hi=_strip(self.region+'s',underside)
            width=field.shape[1]
            px=u[rows]*(width-1)
            col=np.rint(px).astype(int)
            c=transverse[rows]
            if underside:
                c=-c
            # Stay inside the silhouette to avoid white matte and dark edge shadows.
            py=lo[col]+(.50+.408*c)*(hi[col]-lo[col])
            result[rows]=_lookup(field,np.column_stack([px,py]))
        if self.profile is not None:
            result=self.profile.detail(result,self.gradient)
        if self.gradient:
            # The joint is registered to the subject's bone weights. Fade the
            # colour towards both silhouettes before compositing the photos.
            arm=self.region=='arm'
            joint=np.exp(-((u-(.456 if arm else .425))/(.098 if arm else .088))**2)
            centre=np.maximum(0.,1.-transverse**2)
            if arm:
                light=7.*np.sin(np.pi*u)+6.*up-10.*joint-4.*transverse
                warm=1.20*joint+.55*(1.-_ease(u,.04,.29))
            else:
                root=1.-_ease(u,.02,.34)
                # Inner thigh to knee, then the fuller belly of the calf.
                belly=np.exp(-((u-.24)/.12)**2)+.86*np.exp(-((u-.64)/.13)**2)
                light=11.*belly-13.*root-6.*joint-6.*transverse
                warm=1.02*joint+.87*root
            tint=light[:,None]+warm[:,None]*np.array([-5.,-7.,6.])
            # A measured colour profile already contains the main gradient.
            weight=.52 if self.profile is not None else 1.
            result+=tint*(self.gradient*weight*centre)[:,None]
        return result


@lru_cache(maxsize=1)
def _scalp():
    image=_plate('crown')
    mask=image[:,:,0]<218
    field=_detail(image,mask,1.12)
    # A broad whorl, with the source highlights removed. Keep the subject's own colour.
    diffuse=cv2.GaussianBlur(image.astype('f'),(0,0),10)
    field+=np.clip((diffuse-diffuse[320:780,425:845].mean((0,1)))*.25,-10.,7.)
    return field


class CrownProjection:
    def __init__(self,template,groups,visible,index=None,gradient=0):
        self.gradient=gradient/100.
        x,y,z=template.T
        # Registered top projection: photo nose is at the bottom (+Z in GNM).
        radius=np.sqrt((x/.073)**2+((z-.021)/.091)**2)
        self.alpha=(_ease(y,.345,.385)*(1.-_ease(radius,.66,1.04))*
                    (1.-_ease(z,.067,.097))).astype('f')
        self.alpha[~groups['skin_exterior']|groups['forehead_region']|groups['ears']]=0.
        # Head weights already exclude the interpolated fill. Interpolate
        # coverage separately so a clear photo always owns its texel.
        self.visible=np.clip(visible,0.,1.).astype('f')
        self.xy=np.stack([625.+x*5220.,599.+(z-.021)*5590.],axis=1).astype('f')
        self.index=index
        self.count=int((self.alpha>.01).sum())
        self.profile=None
        if self.gradient:
            self.donors=((y>.314)&(y<.385)&(visible>.72)&groups['skin_exterior']&
                         ~groups['forehead_region']&~groups['ears']&(z<.075))
            direction=template-[0.,.311,.021]
            self.normals=direction/np.maximum(np.linalg.norm(direction,axis=1,keepdims=True),1.e-6)

    def adapt(self,projection):
        if __package__:
            from .texture_transfer import fit_skin
        else:
            from texture_transfer import fit_skin
        samples=projection.samples(len(self.alpha),self.index)
        valid=self.donors&(samples[2]>=2)
        if valid.sum()>=12:
            tone=np.median(samples[0][valid],axis=0)
            self.profile=fit_skin(samples,valid,self.normals,tone)

    @property
    def report(self):
        return self.profile.report if self.profile is not None else dict(samples=0)

    def composite(self,total,faces,bary):
        ids=self.index[faces] if self.index is not None else faces
        if np.any(ids<0):
            raise ValueError('Unexpected crown mapping')
        active=np.flatnonzero(self.alpha[ids].max(1)>0)
        if not len(active):
            return
        tri=ids[active]
        b=bary[active]
        weight=np.einsum('ij,ij->i',b,self.alpha[tri])
        xy=np.einsum('ij,ijk->ik',b,self.xy[tri])
        if __package__:
            from .photo_layer import photo_over
        else:
            from photo_layer import photo_over
        original=total[active]
        base=original.copy()
        coverage=np.einsum('ij,ij->i',b,self.visible[tri])
        tint=np.clip(original.mean(1)/160.,.42,1.17)
        detail=_lookup(_scalp(),xy)
        if self.profile is not None:
            detail=self.profile.detail(detail,self.gradient)
            # The centre already contains a harmonic extension from the head.
            # Limit the correction in case the donor band contains hair.
            limit=np.clip(.13*original.mean(1),6.,19.)[:,None]
            correction=np.clip(self.profile.tone-original,-limit,limit)
            base+=correction*(weight*self.gradient*.76)[:,None]
        if self.gradient:
            # Broad, slightly cooler stubble towards the back, fading through
            # the same scalp mask as the photographic grain.
            x,z=(xy-[625.,599.]).T
            whorl=np.exp(-((x/255.)**2+((z+88.)/242.)**2))
            detail+=self.gradient*(5.-whorl[:,None]*np.array([12.,16.,19.]))
        base+=detail*(weight*tint)[:,None]
        total[active]=photo_over(base,original,coverage)
