"""Registered nail and forefoot sculpts with skin-relative colour for GNM v4.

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


def _skin_colour(samples, *, painted=False):
    """Prefer a skin consensus over clothing, clipping and silhouette padding."""
    valid = np.isfinite(samples).all(1) & (samples.min(1)>=0) & (samples.max(1)<=255)
    values = samples[valid].astype('f',copy=False)
    if len(values)<12:
        return None
    b,g,r = values.T
    # Relative channel limits retain dark skin. Neutral occluders (e.g. a
    # white backdrop or grey sleeve) must not outvote a visible sliver of skin.
    likely = ((r-b>np.maximum(2.,.025*r)) & (g>=b-.09*r) & (g<=r+.04*r)
              & (r-g<.54*r+3.) & (b>.19*r) & (r>13) & (b<245))
    if likely.sum()>=max(12,.05*len(samples)):
        return np.median(values[likely],axis=0)
    if painted:
        return None
    # A monochrome character can still supply a valid local vertex colour.
    neutral = (np.ptp(values,axis=1)<=7) & (g>10) & (g<245)
    return np.median(values[neutral],axis=0) if neutral.sum()>=12 else None


def _edge_colour(pixels, data, side, locate):
    """Read the just-baked, unmodified skin along this patch's own UV fade."""
    alpha=data[side+'rgba'][:,3]
    ids=data[side+'index'][(alpha>0)&(alpha<=110)]
    if len(ids)<12:
        return None
    if locate is not None:
        # The fade also covers UV cut edges. Reject those unless the
        # triangle actually touches this wrist/ankle on the native mesh.
        rows,faces,_=locate(ids)
        ids=ids[rows[np.isin(faces,data[side+'anchor']).any(axis=1)]]
    return _skin_colour(pixels[ids],painted=True)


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
    def __init__(self, hands, feet, sculpt=True, *, preset=None):
        self.maps = {part:_load(part,style) for part,style in [('hands',hands),('feet',feet)]
                     if style!='photo'}
        self.preset = preset
        self.sculpt = sculpt
        self.profiles={}
        self.foot_tones={}
        self.info = dict(hands=hands,feet=feet,sculpt=sculpt,strength={},paintedTexels={})
        if preset:
            self.info.update(preset=preset,toneSource={})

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

    def nail_tiles(self,texture):
        if not self.sculpt or self.preset!='sculpt-v2' or 'feet' not in self.maps:
            return
        # Columns 1024..2047 of the 256-pixel eye strip are reserved for
        # fitted nails. Keep a gutter at the oral strip and at the ear tiles.
        for i,side in enumerate('RL'):
            left=1088+480*i
            tone=self.foot_tones.get(side)
            if tone is None:
                # No reliable tone. Sample the same foot without borrowing
                # the opposite side or an authored complexion.
                patch=self.maps['feet']
                ids=patch[side+'index'][patch[side+'rgba'][:,3]==255]
                tone=np.median(texture[np.divmod(ids,2048)],axis=0)
            detail=self.maps['feet']['plateDetail']
            colour=tone+detail*np.clip(tone.mean()/170.,.33,1.18)*.72
            texture[2112:2232,left:left+432]=np.rint(colour).clip(0,255).astype('uint8')

    def paint(self, atlas, samples, *, points=None, locate=None, gradient=0):
        self.foot_tones.clear()
        if atlas.shape!=(2048,2048,3) or not atlas.flags.c_contiguous:
            raise ValueError('Unexpected body atlas layout')
        pixels=atlas.reshape(-1,3)
        for part,data in self.maps.items():
            count=0
            for side in ('L','R'):
                # Camera-space colours precede seam repair and the skin
                # underlay. Prefer the actual neighbouring skin in the atlas.
                edge=_edge_colour(pixels,data,side,locate)
                colour=edge if edge is not None else _skin_colour(samples[data[side+'anchor']])
                if self.preset:
                    self.info['toneSource'][side+'_'+part]=('atlas' if edge is not None else
                                                           'vertices' if colour is not None else 'unchanged')
                if colour is None:
                    continue
                idx=data[side+'index']
                patch=data[side+'rgba'].astype('f')
                # BGR residuals retain nail, knuckle, sole and interdigital detail.
                # Match each wrist and ankle independently, fading into the original skin.
                residual=patch[:,:3]-128
                if part=='feet' and self.sculpt and self.preset=='sculpt-v2':
                    # The mesh has separate nail plates. Do not paint a second
                    # copy across the curved skin under or beside the plate.
                    self.foot_tones[side]=colour.copy()
                    residual*=data[side+'skinOnly'][:,None]/255.
                source=samples
                profile=self.profiles.get(side+'_'+part)
                if gradient and profile is not None:
                    fraction=gradient/100.
                    if edge is None:
                        colour=colour+(profile.tone-colour)*fraction
                    residual=profile.detail(residual,fraction)
                    # Feed only observed, de-lit variation into the wrist/ankle
                    # slopes. Missing samples are neutral, never borrowed from
                    # the other hand or from another UV island.
                    source=np.broadcast_to(colour,samples.shape).copy()
                    source[profile.ids]+=profile.colour-profile.tone
                # A preset's residual is stored around 128, but the measured
                # full-opacity medians vary by style and limb. Shift the whole
                # field equally so relative nail/crease contrast is preserved.
                core=patch[:,3]==255
                alpha=patch[:,3:]/255.
                if core.sum()>=12:
                    residual-=np.median(residual[core],axis=0)
                    # At a cut let the underlying skin carry its own detail.
                    # Keep the preset's alpha and the gradient field intact.
                    residual*=_ramp(alpha,.25,.90)
                strength=np.clip(colour.mean()/170.,.33,1.18)
                target=colour+residual*strength
                if gradient:
                    offset=_colour_field(part,points,data[side+'anchor'],source,colour)
                    # Use the original UV rasterizer on both sides of every seam.
                    rows,faces,bary=locate(idx)
                    target[rows]+=np.einsum('ij,ijk->ik',bary,offset[faces])*(gradient/100.)
                mixed=pixels[idx]*(1.-alpha)+target*alpha
                pixels[idx]=np.rint(mixed).clip(0,255).astype('uint8')
                count+=len(idx)
            self.info['paintedTexels'][part]=count
