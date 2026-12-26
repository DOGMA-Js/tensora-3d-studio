"""Subject-matched base layer for grazing and occluded limb surfaces.

Use camera confidence before the existing visibility diffusion and normalization.
The stored UVs, topology, joints and positions are never modified.
"""
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import csr_matrix, diags
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import spsolve


def _ease(x, low, high):
    t=np.clip((x-low)/(high-low),0.,1.)
    return t*t*(3.-2.*t)


def _skin_match(samples, tone):
    offset=samples-tone
    light=offset.mean(axis=-1)
    chroma=np.max(np.abs(offset-light[...,None]),axis=-1)
    return (chroma<20.) & (abs(light)<np.clip(tone.mean()*.38,34.,64.))


def _shaded_skin(samples,tone):
    # A cast shadow mostly scales all three channels. Permit a proportional
    # drop in brightness while still rejecting neutral/dyed fabric and black.
    ratio=samples.mean(1)/tone.mean()
    difference=np.max(abs(samples-ratio[:,None]*tone),axis=1)
    tolerance=np.clip(.14*samples.mean(1),9.,19.)
    return (ratio>.36)&(ratio<1.02)&(difference<tolerance)


def _fabric_protection(photo,tone,coverage=None):
    """Protect actual projected fabric even if the nearest vertex is in shadow."""
    level=photo.mean(1)
    ratio=level/max(tone.mean(),1.)
    mismatch=np.max(abs(photo-ratio[:,None]*tone),axis=1)
    # Include dark achromatic cloth. A lightness test alone would mistake
    # deep skin tones or the underside of an elbow for black material.
    span=np.ptp(photo,axis=1)
    neutral=1.-_ease(span,6.,18.)
    black=neutral*(1.-_ease(ratio,.36,.68))
    # Partly sampled white backdrop has low saturation. It is not evidence
    # for a fabric boundary in an otherwise unobserved patch.
    colour_range=max(26.,np.ptp(tone))
    dye=_ease(span,.54*colour_range,.94*colour_range)*_ease(mismatch,17.,32.)
    if coverage is not None:
        # A black pixel extrapolated inside a closed thigh gap is not cloth.
        # Require a real camera observation for achromatic fabric protection.
        black*=_ease(coverage,.02,.55)
    return np.maximum(black,dye)


def _graph(points, faces, mask):
    # Split by limb and side before any diffusion. Never join UV neighbours or
    # surface points merely because they are close in space.
    a,b=faces.ravel(),faces[:,[1,2,0]].ravel()
    valid=mask[a]&mask[b]
    a,b=a[valid],b[valid]
    length=np.maximum(np.linalg.norm(points[a]-points[b],axis=1),.01)
    graph=csr_matrix((length,(a,b)),shape=(len(mask),len(mask)))
    return graph.maximum(graph.T)


def _distance(graph, mask, limit):
    if not np.any(mask):
        return np.full(graph.shape[0],np.inf)
    return dijkstra(graph,indices=np.flatnonzero(mask),min_only=True,limit=limit)


def _grain(photo, coords, valid, tone):
    """Take fine luminance variation from a reliable patch on this limb only."""
    half=int(np.clip(round(photo.step*13),7,24))
    image=photo.image
    h,w=image.shape[:2]
    best=None
    score=0.
    indices=np.flatnonzero(valid)
    for k in indices[::max(1,len(indices)//48)]:
        x,y=np.rint(coords[k]).astype(int)
        if not (half<x<w-half and half<y<h-half):
            continue
        region=np.s_[y-half:y+half,x-half:x+half]
        if not np.all(photo.foreground[region]):
            continue
        patch=image[region].astype('f')
        if not np.all(_skin_match(patch,tone)):
            continue
        light=patch.mean(2)
        fine=light-cv2.GaussianBlur(light,(0,0),1.05)
        s=float(np.std(fine))
        # Avoid repeating a blemish, wrinkle or an edge of a shadow.
        if not .24<s<3.5 or np.percentile(abs(fine),99)>4*s:
            continue
        contrast=1./(1.+abs(s-1.05)+.05*np.std(light))
        if contrast>score:
            best=fine.clip(-2.5,2.5)
            score=contrast
    return best


def _extend(points, faces, domain, samples, matched, support, axis, limit, *, shaded=None):
    """Solve a smooth colour field with local, same-height tone as a soft prior."""
    donors=domain & matched & (support>.48)
    if donors.sum()<12:
        return None
    # Reliable samples belonging to cloth or background are barriers, not donors.
    barrier=domain & ~matched & (support>.075)
    if shaded is not None:
        # Let the colour field pass through shadow, without making the shadow
        # itself a new source of colour.
        barrier &= ~shaded
    graph=_graph(points,faces,domain)
    to_cloth=_distance(graph,barrier,17.)
    allowed=domain & ~barrier
    graph=_graph(points,faces,allowed)
    dist=_distance(graph,donors,limit)
    valid=allowed & (dist<limit)
    if not valid.any():
        return None
    local=np.flatnonzero(valid)
    anchor=donors[local]
    coord=np.clip(np.rint(axis).astype(int),0,1000)
    bins=coord[donors]
    mass=gaussian_filter1d(np.bincount(bins,minlength=1001).astype(float),18.)
    sums=np.stack([gaussian_filter1d(np.bincount(bins,weights=ch,minlength=1001),18.)
                   for ch in samples[donors].T],axis=1)
    prior=sums[coord[local]]/np.maximum(mass[coord[local],None],1e-6)
    prior[mass[coord[local]]<.025]=np.median(samples[donors],axis=0)
    links=graph[local][:,local].tocsr()
    links.data=1./np.maximum(links.data,1.)
    degree=np.asarray(links.sum(1)).ravel()
    # Match the local boundary without spreading the edge shadows of an
    # orthographic projection back around the entire limb.
    pins=anchor*.75
    regularizer=.045
    lhs=diags(degree+pins+regularizer)-links
    rhs=pins[:,None]*samples[local]+regularizer*prior
    colours=spsolve(lhs.tocsc(),rhs)
    # Feather at the last donor ring, and again near independently detected fabric.
    confidence=_ease(to_cloth[local],3.,16.)*(1.-_ease(dist[local],.76*limit,limit))
    return local,colours,confidence,donors


def _match_edge(points,faces,idx,observed,support,skin,base):
    """Continue the colour at the last observed ring into the hidden surface.

    Solve only for the low-frequency difference. Distances are measured on the
    masked mesh, not in the atlas, so opposite thighs cannot exchange colours.
    """
    pins=skin[idx]*_ease(support[idx],.038,.145)
    if np.count_nonzero(pins)<8:
        return base
    mask=np.zeros(len(points),bool)
    mask[idx]=True
    graph=_graph(points,faces,mask)[idx][:,idx].tocsr()
    graph.data=16./np.maximum(graph.data,1.5)**2
    degree=np.asarray(graph.sum(1)).ravel()
    # Hold the edge tightly and decay towards the existing de-lit preset.
    pins*=6.
    limit=np.clip(.54*base.mean(1),15.,60.)[:,None]
    diff=np.clip(observed[idx]-base,-limit,limit)
    lhs=diags(degree+pins+.015)-graph
    return base+spsolve(lhs.tocsc(),pins[:,None]*diff)


class SkinBase:
    def __init__(self,groups,points,faces,normals,raw,pixels,model_path,cameras,photo,*,photo_preset=0,fill_other=True,gradient=0):
        self.points=points.astype('f')
        self.colour=np.zeros_like(self.points)
        self.alpha=np.zeros(len(points),'f')
        self.patches=[]
        self.projections=[]
        self.regions=[]
        self.normals=normals
        self.faces=faces
        self.edges=[]
        self.gradient=gradient/100.
        self.counts={}
        self.density=float(photo.step)
        x,y,_=points.T
        best=raw.argmax(1)
        support=raw.max(1)
        samples=pixels[np.arange(len(points)),best]
        skin=groups['skin_exterior'] & ~groups['head'] & ~groups['left_hand'] & ~groups['right_hand']
        # The median of clear views of forearms is more reliable than a face with makeup.
        ref=skin & (abs(x)>220) & (y<280) & (support>.62)
        if ref.sum()<20:
            return
        reference=samples[ref]
        tone=np.median(reference,axis=0)
        if not 20<tone.mean()<244 or np.median(np.abs(reference-tone).max(1))>31:
            return
        matched=_skin_match(samples,tone)
        shaded=_shaded_skin(samples,tone)
        self.observed=samples
        self.support=support
        self.edge_skin=matched|shaded
        with np.load(model_path,allow_pickle=False) as model:
            names=list(model['joint_names'])
            joints=model['skinning_weights']
        for label,sign in [('left',1),('right',-1)]:
            side=sign*x>0
            for region,bones in [('arm',('shoulder','arm','elbow','hand')),('leg',('leg','knee'))]:
                use_photo=photo_preset & (1 if region=='arm' else 2)
                if not use_photo and not fill_other:
                    continue
                sw=joints[[names.index(label+'_'+k) for k in bones]]
                amount=sw.sum(0)
                limb=skin & side & (amount>.10)
                if region=='arm':
                    domain=limb & (y>120) & (y<259)
                    side_facing=np.abs(normals[:,1])
                    zone=_ease(amount,.12,.60)*_ease(abs(x),44,84)*(1.-_ease(y,217,253))
                    axis=abs(x)
                    limit=80.
                else:
                    domain=limb & (y>484) & (y<924)
                    side_facing=-sign*normals[:,0]
                    zone=_ease(amount,.22,.68)*_ease(y,500.,533.)*(1.-_ease(y,875.,917.))
                    axis=y
                    limit=100.
                adapt=bool(use_photo and gradient)
                field=_extend(points,faces,domain,samples,matched,support,axis,limit,
                              shaded=(shaded | ((support<.32)&(side_facing>.63))) if adapt else None)
                if field is None:
                    continue
                idx,colour,safe,donors=field
                # Favour the base at the silhouette and when depth rejects the
                # camera. Preserve genuine frontal and outer-leg details.
                factor=_ease(side_facing,.28,.78)*(1.-_ease(support,.08,.58))
                if adapt:
                    # At grazing angles a few bright background pixels can be
                    # stretched into long streaks across a forearm or thigh.
                    edge=_ease(side_facing,.23,.76)*(1.-_ease(support,.14,.94))
                    factor+=min(1.,self.gradient*1.55)*(edge-factor)
                if region=='arm':
                    # Some armpit triangles face the camera but land outside
                    # the photographed silhouette. Cover those gaps too.
                    missing=(1.-_ease(support,.002,.075))*_ease(abs(x),78.,104.)
                    factor=np.maximum(factor,missing)
                amount=zone[idx]*factor[idx]*safe
                self.alpha[idx]=amount
                if region=='arm':
                    # Retain a gentle transition to the underside rather than
                    # repeating the projected edge shadows along the wrist.
                    shade=np.maximum(0.,-normals[idx,1])*(.038+.055*_ease(abs(x[idx]),136.,85.))
                else:
                    shade=np.maximum(0.,-sign*normals[idx,0])*(.035+.065*_ease(y[idx],669.,501.))
                self.colour[idx]=colour*(1.-shade[:,None])
                self.edges.append(idx)
                key=label+'_'+region
                self.counts[key]=int((amount>.01).sum())
                if use_photo:
                    if __package__:
                        from .photo_skin import LimbProjection
                    else:
                        from photo_skin import LimbProjection
                    pair=sw[1:3] if region=='arm' else sw[:2]
                    projection=LimbProjection(region,axis,domain,points[:,2],normals,pair,sign,gradient)
                    self.projections.append(projection)
                    if gradient:
                        self.regions.append((key,idx,axis,donors,tone,projection))
                    continue
                patch=_grain(photo,cameras[0][0],donors&(raw[:,0]>.52),tone)
                if patch is not None:
                    self.patches.append((sign,region,patch))

    def adapt(self,samples):
        if __package__:
            from .texture_transfer import fit_skin
        else:
            from texture_transfer import fit_skin
        report={}
        for key,idx,axis,donors,tone,layer in self.regions:
            profile=fit_skin(samples,donors,self.normals,tone)
            if profile is None:
                report[key]=dict(samples=0)
                continue
            # Keep the measured boundary. Towards the hidden centre, replace
            # extrapolated camera shadows with local diffuse colour.
            intrinsic=profile.along(axis,idx,21. if layer.region=='arm' else 26.)
            confidence=_ease(self.alpha[idx],.02,.86)
            gain=self.gradient*(.35+.65*confidence)
            self.colour[idx]+=(intrinsic-self.colour[idx])*gain[:,None]
            layer.profile=profile
            report[key]=profile.report
        return report

    def match_edges(self):
        for idx in self.edges:
            self.colour[idx]=_match_edge(self.points,self.faces,idx,self.observed,
                                         self.support,self.edge_skin,self.colour[idx])

    def composite(self,total,faces,bary,*,coverage=None):
        rows=np.flatnonzero(self.alpha[faces].max(1)>0)
        if not len(rows):
            return
        fi,b=faces[rows],bary[rows]
        share=b*self.alpha[fi]
        alpha=share.sum(1)
        base=np.einsum('ij,ijk->ik',share,self.colour[fi])
        p=np.einsum('ij,ijk->ik',b,self.points[fi])
        # Apply the measured microtexture in continuous surface coordinates,
        # never in UV space, so seams and neighbouring UV islands do not bleed.
        for projection in getattr(self,'projections',()):
            k=(p[:,0]*projection.sign>0)&((p[:,1]<350) if projection.region=='arm' else (p[:,1]>350))
            if k.any():
                relief=projection.sample(fi[k],b[k])
                tone=np.clip(base[k].mean(1)/np.maximum(alpha[k],1.e-5)/165.,.44,1.22)
                base[k]+=relief*(alpha[k]*tone)[:,None]
        for sign,region,patch in self.patches:
            k=(p[:,0]*sign>0)&((p[:,1]<350) if region=='arm' else (p[:,1]>350))
            if not k.any():
                continue
            x,y,z=p[k].T
            axis=x if region=='arm' else y
            # Two incommensurate sampling directions break repeated tile edges.
            def micro(u,v):
                loc=np.stack([u,v],1).astype('f')*self.density
                field=cv2.remap(patch,np.resize(loc,(((len(loc)+511)//512),512,2)),None,
                                cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
                return field.ravel()[:len(loc)]
            detail=micro(.86*axis-.35*z,.86*z+.35*axis)+.64*micro(.48*axis+.71*z,.48*z-.71*axis)
            base[k]+=detail[:,None]*alpha[k,None]
        # Premultiplied underlay + registered photos, after clothing edge alignment.
        if getattr(self,'gradient',0):
            # The closest registered vertex can miss a narrow garment hem.
            # Check the actual projected texels before expanding the underlay.
            correction=np.zeros(len(rows),'f')
            for layer in self.projections:
                if layer.profile is None:
                    continue
                area=(p[:,0]*layer.sign>0)&((p[:,1]<350) if layer.region=='arm' else (p[:,1]>350))
                nearby=(abs(p[:,0])<162) if layer.region=='arm' else (p[:,1]<640)
                k=area&nearby
                observed=None if coverage is None else coverage[rows[k]].astype('f')/255.
                correction[k]=_fabric_protection(total[rows[k]],layer.profile.tone,observed)
            alpha*=1.-correction
            base*=1.-correction[:,None]
        total[rows]=base+total[rows]*(1.-alpha[:,None])
