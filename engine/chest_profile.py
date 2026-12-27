"""Optional lower chest envelope fit from a calibrated pair of side photos."""
import numpy as np
from scipy.ndimage import gaussian_filter1d

from body_camera import frame
from chest import profile_curve, ramp, rows
from body_projection import PerspectiveCamera
from upper_contours import _guard, _smooth


def refine(model, vertices, photos, cameras, initial):
    """Use the measured return, with zero motion on an off or unsupported slider."""
    skip=dict(applied=False,reason='insufficient-paired-profile')
    if not (initial and initial.get('applied') and initial.get('percent',0)>0 and
            set(initial.get('profileSlots',[]))=={2,6} and {2,6}.issubset(photos)):
        return vertices,skip
    p=frame(vertices)
    level=initial['peak']
    radius=initial['radius']
    drop=initial['drop']
    x,y,z=p.T
    tx,ty,tz=model.template.T
    levels=np.arange(int(round(level))-37,int(round(level))+int(drop)+17)
    obs=[]
    axes=[]
    for slot in (2,6):
        info=cameras.get('views',{}).get(str(slot),{}).get('after')
        if info is None:
            return vertices,skip
        camera=PerspectiveCamera(np.array(info['R']),np.array(info['anchor']),
                                 info['scale'],info['inv_dist'],np.array(info['offset']))
        photo=photos[slot]
        if abs(camera.R[0,2])<.965:
            return vertices,skip
        target=(rows(photo)[levels]*photo.direction).max(1)
        def contour(pos,cam=camera,ph=photo):
            image=(cam.project(pos)-[ph.cx,ph.top])/ph.step
            projected=np.column_stack([pos[:,0],image[:,1],ph.direction*image[:,0]])
            return profile_curve(model,projected,levels)
        axes.append((camera.project(p)[:,1]-photo.top)/photo.step)
        old=contour(p)
        if not np.isfinite(old).all():
            return vertices,skip
        obs.append((contour,target,old))
    def residual(pos):
        curves=[]
        for project,target,old in obs:
            edge=old if pos is None else project(pos)
            curves.append(gaussian_filter1d(target,3.8)-gaussian_filter1d(edge,.65))
        return np.array(curves)
    gap=residual(None)
    # The two silhouettes constrain a common anterior envelope, not two
    # unrelated volumes. The camera offsets are kept fixed over the fit.
    matched=ramp(abs(gap[0]-gap[1]),7.,2.)
    support=(model.groups['skin_exterior'] & ~model.groups['head'] &
             (abs(tx)<.155)&(ty>1.05)&(ty<1.395)&(tz>.035))
    peak_depth=np.max(z[support & (abs(y-level)<20.)],initial=-np.inf)
    if not np.isfinite(peak_depth):
        return vertices,skip
    mask=(support*ramp(abs(x)/radius,.15,.66)*ramp(abs(x)/radius,1.94,1.27)*
          ramp(z,peak_depth-42.,peak_depth-15.)*ramp(ty,1.06,1.14)*ramp(ty,1.38,1.30))
    if not mask.any():return vertices,skip
    offsets=levels-level
    window=ramp(offsets,-26.,3.)*ramp(offsets,drop+12.,drop-2.)
    judge=(offsets>6)&(offsets<drop+5.)
    if np.mean(matched[judge])<.40:return vertices,skip
    move=np.zeros_like(p)
    for _ in range(3):
        err=residual(p+move)
        correction=gaussian_filter1d(np.clip(err.mean(0),-3.,3.)*matched*window,1.4)
        move[:,2]+=mask*np.interp(np.mean(axes,axis=0),levels,correction,left=0.,right=0.)*.85
    move[:,2]=np.clip(move[:,2],-3.,3.)
    mm=np.ptp(vertices[:,1])
    delta=_smooth(vertices.astype(float)*1000.,move*mm,model.tri,radius=3.,max_gradient=.22)
    active=np.linalg.norm(delta,axis=1)>.005
    if not active.any():return vertices,skip
    baseline=np.array([np.mean(abs((q-old)[judge])) for project,q,old in obs])
    for gain in (1.,.65,.35):
        trial=vertices.copy()
        trial[active]+=delta[active]*(.001*gain*initial['percent']/100.)
        pp=frame(trial)
        score=np.array([np.mean(abs((q-project(pp))[judge])) for project,q,old in obs])
        if (not np.isfinite(score).all() or np.any(score>baseline+.035) or
                score.mean()>baseline.mean()-.04):
            continue
        check=_guard(vertices.astype(float)*1000.,trial.astype(float)*1000.,model.tri,active)
        if check is None:continue
        return trial,dict(applied=True,before=baseline.tolist(),after=score.tolist(),
                          vertices=int(active.sum()),maxMm=float(abs(trial-vertices).max()*1000.),guard=check)
    return vertices,dict(applied=False,reason='no-consistent-improvement')
