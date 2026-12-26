"""Transfer visible skin statistics from the photo-only UV pass to preset layers.

The projection is read once, after clothing registration but before padding or
preset compositing. Never use texture neighbours across seams as skin donors.
"""
import numpy as np
from scipy.ndimage import gaussian_filter1d


class Projection:
    def __init__(self, atlas, coords, faces, idmap):
        # Sample inside each incident triangle. A texel overwritten by another
        # island, a very small triangle or a UV gap contributes no evidence.
        centres=coords.mean(1)
        xy=np.rint(.72*coords+.28*centres[:,None,:]).astype(int)
        x,y=xy.transpose(2,0,1)
        h,w=atlas.shape[:2]
        keep=(x>=0)&(x<w)&(y>=0)&(y<h)
        x=x.clip(0,w-1)
        y=y.clip(0,h-1)
        keep &= idmap[y,x]==np.arange(len(faces))[:,None]
        self.ids=faces[keep]
        self.colours=atlas[y[keep],x[keep]].astype('f')

    def samples(self, size, index=None):
        ids=self.ids if index is None else index[self.ids]
        if np.any((ids<0)|(ids>=size)):
            raise ValueError('Invalid skin projection mapping')
        mass=np.bincount(ids,minlength=size)
        denom=np.maximum(1,mass)
        def mean(v):
            return np.bincount(ids,weights=v,minlength=size)/denom
        colour=np.stack([mean(c) for c in self.colours.T],1)
        # Local RMS inside a vertex fan measures fine detail, not the brightness
        # difference between the front and back of a limb.
        grey=self.colours.mean(1)
        rms=np.sqrt(np.maximum(0.,mean(grey**2)-mean(grey)**2))
        return colour,rms,mass


def fit_skin(samples, candidates, normals, reference):
    """Estimate reflected colour, suppressing directional light and cast shadows."""
    colour,rms,mass=samples
    ids=np.flatnonzero(candidates & (mass>=2) & np.isfinite(colour).all(1))
    if len(ids)<12:
        return None
    # Fix the reference direction before clipping. Otherwise one saturated
    # side moves the neutral point towards the darker views.
    neutral=np.median(normals[ids],axis=0)
    c=colour[ids]
    ref=np.asarray(reference,dtype=float)
    base=ref.mean()
    if not np.isfinite(ref).all() or not 16.<base<245.:
        return None
    # Compare colour at equal exposure. A dark reference must not be tested
    # against an absolute threshold tuned for a light complexion.
    light=c.mean(1)
    chroma=c-light[:,None]*(ref/base)
    ok=((light>.55*base)&(light<1.50*base)&(c.max(1)<253)&
        (np.max(abs(chroma),1)<np.clip(.16*base,10.,26.)))
    ids=ids[ok]
    if len(ids)<12:
        return None
    c=colour[ids]
    # A robust linear fit in log luminance estimates multiplicative light on
    # the visible surface. Never extrapolate it onto the hidden side.
    normal=normals[ids].astype(float)
    normal-=neutral
    design=np.column_stack([np.ones(len(ids)),normal])
    log_y=np.log(c.mean(1))
    weights=np.ones(len(ids))
    ridge=np.diag([0.,1.,1.,1.])*(.015*len(ids))
    for _ in range(4):
        lhs=design.T*weights
        coef=np.linalg.solve(lhs@design+ridge,lhs@log_y)
        residual=log_y-design@coef
        scale=np.clip(1.4826*np.median(abs(residual)),.025,.10)
        weights=1./(1.+(residual/(2.*scale))**2)
    log_light=np.clip(normal@coef[1:],-.28,.28)
    clean=c/np.exp(log_light[:,None])
    level=clean.mean(1)
    centre=np.median(level)
    # Reject cast shadows, glare and strong material edges. Avoid learning
    # photographic contrast from a seam or the colour of a dark crease.
    retain=(abs(np.log(level/centre))<min(.19,2.8*scale))&(rms[ids]<.095*centre)
    if retain.sum()<12:
        return None
    accepted=ids[retain]
    return Profile(accepted,clean[retain],rms[accepted],int(np.count_nonzero(candidates)),
                   float(np.std(log_light[retain])))


class Profile:
    def __init__(self, ids, colour, rms, offered, light):
        self.ids=ids
        self.colour=colour
        self.tone=np.median(colour,axis=0)
        # Bounded Weber contrast and chroma gains preserve the source texture
        # even when the capture is low resolution or contains small blemishes.
        level=self.tone.mean()
        self.contrast=float(np.clip(.70+.35*np.median(rms)/(.012*level),.72,1.32))
        self.chroma=float(np.clip(np.ptp(self.tone)/level/.44,.75,1.28))
        self.report=dict(samples=len(ids),excluded=int(offered-len(ids)),
                         rgb=np.rint(self.tone[::-1]).astype(int).tolist(),
                         contrast=round(self.contrast,3),chroma=round(self.chroma,3),
                         removedLogLightStd=round(light,4))

    def along(self,axis,targets,sigma):
        """Smooth the intrinsic colour along this limb only, in body coordinates."""
        bins=np.clip(np.rint(axis).astype(int),0,1000)
        donor=bins[self.ids]
        def profile(v):
            return gaussian_filter1d(np.bincount(donor,weights=v,minlength=1001),sigma)
        mass=profile(np.ones(len(donor)))
        sums=np.stack([profile(channel) for channel in self.colour.T],axis=1)
        # A weak prior avoids extrapolation beyond the last reliable sample.
        return ((sums+.04*self.tone)/(mass[:,None]+.04))[bins[targets]]

    def detail(self,delta,strength):
        value=delta.mean(1,keepdims=True)
        return delta+strength*((self.contrast-1.)*value+(self.chroma-1.)*(delta-value))
