"""Four registered, photo-derived albedo and Blender relief presets for GNM v4.

UV coordinates, skin weights and triangle indices are never replaced. Offsets are
relative to the unrefined native T-pose in metres, not to a previously edited mesh.
"""
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / 'presets' / 'limbs'
STYLES = ('male', 'female')


def _load(part, style):
    if part not in ('hands','feet') or style not in STYLES:
        raise ValueError('Invalid limb preset')
    path = ROOT / f'{style}-{part}.npz'
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2*1024**2:
        raise ValueError('Missing or invalid limb preset')
    with np.load(path,allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def _sculpt(vertices, tri, ids, delta):
    # Test each part against this subject's actual mesh, including web and nail folds.
    if (delta.shape != (len(ids),3) or not np.isfinite(delta).all()
            or np.max(np.linalg.norm(delta,axis=1)) > .009):
        raise ValueError('Invalid sculpt')
    mask = np.zeros(len(vertices),bool)
    mask[ids] = True
    faces = tri[mask[tri].any(1)]
    def normals(v):
        a,b,c=v[faces].transpose(1,0,2)
        return np.cross(b-a,c-a)
    initial = normals(vertices)
    area = np.sum(initial*initial,1)
    floor = vertices[:,1].min()
    for strength in (1.,.8,.6,.4,.2):
        result = vertices.copy()
        result[ids] += delta*strength
        # Preserve the lowest original contacts. Otherwise the exporter's
        # uniform floor offset would translate the torso and the rig as well.
        blend=np.clip((vertices[ids,1]-floor)/.002,0.,1.)
        result[ids,1]=np.maximum(floor,vertices[ids,1]+delta[:,1]*strength*blend)
        after = normals(result)
        if (np.all(np.sum(initial*after,1) >= .35*area)
                and np.all(np.sum(after*after,1) <= 5*area)):
            return result,strength
    return vertices,0.


def _skin_colour(samples):
    valid = np.isfinite(samples).all(1) & (samples.max(1)>10) & (samples.min(1)<245)
    if valid.sum()<12:
        return None
    return np.median(samples[valid],axis=0)


def _ramp(x,lo,hi):
    u=np.clip((x-lo)/(hi-lo),0.,1.)
    return u*u*(3.-2.*u)


def _colour_field(part,points,anchor,samples,tone):
    """A smooth BGR offset in native T-pose coordinates (height = 1000)."""
    x,y,z=points.T
    x=np.abs(x)
    # Transfer the two broad colour slopes across the actual wrist or ankle.
    # Reject cloth, clipped skin and sharp shadows. A small ridge keeps a
    # partially visible ring from extrapolating a strong colour cast.
    ring=np.stack((y if part=='hands' else x,z),1)
    centre=np.median(ring[anchor],axis=0)
    span=np.maximum(np.percentile(abs(ring[anchor]-centre),90,axis=0),6.)
    uv=np.tanh((ring-centre)/span)
    diff=samples[anchor]-tone
    value=diff.mean(1)
    good=(abs(value)<34)&(np.max(abs(diff-value[:,None]),axis=1)<13)
    slope=np.zeros_like(points,dtype='f')
    if good.sum()>=12:
        basis=uv[anchor[good]]
        basis=basis-basis.mean(0)
        cov=basis.T@basis+np.eye(2)*(.12*len(basis))
        slope=np.clip(uv@np.linalg.solve(cov,basis.T@diff[good]),-12.,12.)

    # Broad pigmentation changes only. No view-dependent light or vein pattern.
    if part=='hands':
        start=np.median(x[anchor])
        length=max(np.max(x)-start,60.)
        u=(x-start)/length
        palm=_ramp(y,centre[0]-8.,centre[0]+7.)
        joint=np.exp(-((u-.53)/.115)**2)
        pad=_ramp(u,.67,.96)
        light=6.*palm+4.*np.sin(np.pi*np.clip(u,0,1))-4.*joint-4.*pad
        warmth=.25*palm+.77*joint+.97*pad+.25*_ramp(z,centre[1]+11.,centre[1]+34.)
        fade=_ramp(u,.01,.30)
    else:
        start=np.median(y[anchor])
        u=(y-start)/max(np.max(y)-start,45.)
        sole=_ramp(u,.74,.99)
        heel=1.-_ramp(z,centre[1]-18.,centre[1]+14.)
        toes=_ramp(z,centre[1]+52.,centre[1]+95.)
        light=5.*np.exp(-((z-centre[1]-40.)/32.)**2)+5.*sole-4.*toes-4.*heel
        warmth=.28*sole+.90*toes+.83*heel*_ramp(u,.44,.91)
        fade=_ramp(u,.08,.58)
    scale=np.clip(tone.mean()/165.,.35,1.12)
    blush=warmth[:,None]*np.array([-6.,-8.,6.])
    drift=(light[:,None]+blush)*scale
    return (fade[:,None]*drift+(1.-.68*fade[:,None])*slope).astype('f')


class LimbPresets:
    def __init__(self, hands, feet, sculpt=True):
        self.maps = {part:_load(part,style) for part,style in [('hands',hands),('feet',feet)]
                     if style!='photo'}
        self.sculpt = sculpt
        self.profiles={}
        self.info = dict(hands=hands,feet=feet,sculpt=sculpt,strength={},paintedTexels={})

    def shape(self, vertices, tri, photo_feet):
        result = vertices
        for part in ('feet','hands'):
            applied = 0.
            if self.sculpt and part in self.maps:
                data = self.maps[part]
                result,applied = _sculpt(result,tri,data['ids'],data['delta'])
                self.info['strength'][part]=applied
            # The reference sculpt already includes toe separation. Do not double it.
            if part=='feet' and not applied and photo_feet is not None:
                result=photo_feet.shape(result,tri)
        return result

    def adapt(self,samples,support,normals):
        if __package__:
            from .texture_transfer import fit_skin
        else:
            from texture_transfer import fit_skin
        self.profiles.clear()
        report={}
        for part,data in self.maps.items():
            for side in ('L','R'):
                anchor=data[side+'anchor']
                reliable=np.zeros(len(normals),bool)
                reliable[anchor]=support[anchor]>.32
                tone=_skin_colour(samples[0][reliable & (samples[2]>=2)])
                key=side+'_'+part
                profile=fit_skin(samples,reliable,normals,tone) if tone is not None else None
                report[key]=dict(samples=0) if profile is None else profile.report
                if profile is not None:
                    self.profiles[key]=profile
        self.info['transfer']=report

    def paint(self, atlas, samples, *, points=None, locate=None, gradient=0):
        if atlas.shape!=(2048,2048,3) or not atlas.flags.c_contiguous:
            raise ValueError('Unexpected body atlas layout')
        pixels=atlas.reshape(-1,3)
        for part,data in self.maps.items():
            count=0
            for side in ('L','R'):
                colour=_skin_colour(samples[data[side+'anchor']])
                if colour is None:
                    continue
                idx=data[side+'index']
                patch=data[side+'rgba'].astype('f')
                # BGR residuals retain nail, knuckle, sole and interdigital detail.
                # Match each wrist and ankle independently, fading into the original skin.
                residual=patch[:,:3]-128
                source=samples
                profile=self.profiles.get(side+'_'+part)
                if gradient and profile is not None:
                    fraction=gradient/100.
                    colour=colour+(profile.tone-colour)*fraction
                    residual=profile.detail(residual,fraction)
                    # Feed only observed, de-lit variation into the wrist/ankle
                    # slopes. Missing samples are neutral, never borrowed from
                    # the other hand or from another UV island.
                    source=np.broadcast_to(colour,samples.shape).copy()
                    source[profile.ids]+=profile.colour-profile.tone
                strength=np.clip(colour.mean()/170.,.33,1.18)
                target=colour+residual*strength
                if gradient:
                    offset=_colour_field(part,points,data[side+'anchor'],source,colour)
                    # Use the original UV rasterizer on both sides of every seam.
                    rows,faces,bary=locate(idx)
                    target[rows]+=np.einsum('ij,ijk->ik',bary,offset[faces])*(gradient/100.)
                alpha=patch[:,3:]/255.
                mixed=pixels[idx]*(1.-alpha)+target*alpha
                pixels[idx]=np.rint(mixed).clip(0,255).astype('uint8')
                count+=len(idx)
            self.info['paintedTexels'][part]=count
