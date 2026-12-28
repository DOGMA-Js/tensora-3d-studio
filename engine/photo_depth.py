"""Relative full-body depth for the Lab, in units of 1/1000 standing height.

A fitted body gives a starting surface, not a measured depth. For each
photographed visible surface point compare a short search along its camera
ray in the two neighbouring cameras. No evidence is claimed for the
background, occluded surfaces or ambiguous/flat image patches.
"""
from dataclasses import dataclass

import cv2
import numpy as np

from body_projection import PerspectiveCamera, ramp
from photo_depth_raster import rasterize


@dataclass
class View:
    slot: int
    camera: PerspectiveCamera
    photo: object
    depth: np.ndarray
    owner: np.ndarray
    feature: np.ndarray
    support: np.ndarray
    offset: np.ndarray = None
    confidence: np.ndarray = None
    exclusion: np.ndarray = None


def _unproject(cam, pixel, z):
    """Undo perspective at a known camera-space depth, including crop/roll."""
    scale = np.clip(1.-cam.inv_dist*z,.35,2.5)/cam.scale
    xy = (pixel-cam.offset)*scale[:,None]
    return np.column_stack((xy,z))@cam.R+cam.anchor


def _features(photo):
    # A single pixel's darkness never determines its depth. Use local
    # contrast and chroma as correspondence cues, robust to exposure changes.
    lab = cv2.cvtColor(photo.image,cv2.COLOR_BGR2LAB).astype('f')
    light = lab[:,:,0]
    band = cv2.GaussianBlur(light,(0,0),.8)-cv2.GaussianBlur(light,(0,0),3.2)
    lab[:,:,0] = np.clip(band,-24.,24.)
    return cv2.GaussianBlur(lab,(3,3),.6)


def views(points, faces, photos, records):
    result = {}
    for slot,photo in sorted(photos.items()):
        record = records.get(str(slot),{}).get('after')
        if not record:
            continue
        cam = PerspectiveCamera(np.asarray(record['R']),np.asarray(record['anchor']),
                                record['scale'],record['inv_dist'],np.asarray(record['offset']))
        depth,owner = rasterize(points,faces,cam,photo.mask.shape)
        margin = cv2.distanceTransform(photo.foreground,cv2.DIST_L2,3)
        result[slot] = View(slot,cam,photo,depth,owner,_features(photo),margin)
    return result


def _remap(image, uv):
    shape = (len(uv)+511)//512
    p = np.zeros((shape*512,2),'f')
    p[:len(uv)] = uv-.5
    return cv2.remap(image,p.reshape(-1,512,2),None,cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT).reshape((-1,)+image.shape[2:])[:len(uv)]


def _match(view, peers, row, col):
    z = view.depth[row,col].astype(float)
    uv = np.column_stack((col+.5,row+.5))
    origin = _unproject(view.camera,uv,z)
    ray = _unproject(view.camera,uv,z+1.)-origin
    reference = view.feature[row,col]
    trials = np.arange(-6.,6.01,3.)
    total = np.zeros((len(z),len(trials)),float)
    votes = np.zeros(len(z),float)
    sign = np.zeros(len(z),float)
    centered = np.zeros(len(z),int)
    for peer in peers:
        cam=peer.camera
        mapped=cam.project(origin)
        h,w=peer.depth.shape
        x,y=np.floor(mapped).astype(int).T
        ix,iy=x.clip(0,w-1),y.clip(0,h-1)
        surface=peer.depth[iy,ix]
        delta=abs((origin-cam.anchor)@cam.R[2]-surface)
        valid=((x>=0)&(y>=0)&(x<w)&(y<h)&np.isfinite(surface)&
               (delta<4.)&(peer.support[iy,ix]>2.))
        if not valid.any():
            continue
        pos=origin[valid,None]+trials[None,:,None]*ray[valid,None]
        xy=cam.project(pos.reshape(-1,3))
        sampled=_remap(peer.feature,xy).reshape(-1,len(trials),3)
        diff=sampled-reference[valid,None]
        cost=np.sum(np.minimum(abs(diff),18.),axis=2)
        inside=_remap(peer.support,xy).reshape(cost.shape)>1.
        # The displaced ray may cross a limb boundary even though the
        # original sample was visible. Reject uncovered or hidden trials.
        px,py=np.floor(xy).astype(int).T
        good=(px>=0)&(py>=0)&(px<w)&(py<h)
        px,py=px.clip(0,w-1),py.clip(0,h-1)
        predicted=(pos.reshape(-1,3)-cam.anchor)@cam.R[2]
        near=peer.depth[py,px]
        good &= (peer.owner[py,px]>=0)&np.isfinite(near)&(near-predicted<4.)
        inside &= good.reshape(cost.shape)
        # An occluded candidate cannot improve the agreement merely
        # because its competitor disappeared behind another surface.
        cost[~inside]=60.
        eligible=np.flatnonzero(valid)[inside[:,2]]
        cost=cost[inside[:,2]]
        total[eligible]+=cost
        votes[eligible]+=1.
        chosen=trials[cost.argmin(1)]
        sign[eligible]+=np.sign(chosen)
        centered[eligible]+=(chosen==0.)
    total/=np.maximum(1.,votes[:,None])
    best=total.argmin(1)
    idx=np.arange(len(z))
    min_cost=total[idx,best]
    separation=total[:,2]-min_cost
    # A hidden sample is not photometric contrast.
    contrast=np.std(np.where(total>=30.,total[:,2:3],total).clip(0.,22.),axis=1)
    # Require two independent views agreeing on the direction of a correction.
    evidence=(votes>=2.)*ramp(min_cost,14.,3.)*ramp(contrast,.25,2.25)
    margin=ramp(view.support[row,col],2.,6.)
    confidence=margin*evidence*((abs(sign)==2.)|(centered==2))
    trust=confidence*ramp(separation,.6,3.5)*(abs(sign)==2.)
    shift=trials[best]*trust
    return shift.astype('f'),np.rint(255.*confidence).astype('uint8')


def estimate(atlas):
    for k,view in atlas.items():
        peers=[atlas[p] for p in ((k-1)%8,(k+1)%8) if p in atlas]
        visible=(view.owner>=0)&(view.photo.foreground>0)
        view.offset=np.zeros(visible.shape,'f')
        view.confidence=np.zeros(visible.shape,'uint8')
        if len(peers)<2:
            continue
        row,col=np.nonzero(visible&(view.support>2.))
        for start in range(0,len(row),48000):
            i,j=row[start:start+48000],col[start:start+48000]
            shift,confidence=_match(view,peers,i,j)
            view.offset[i,j]=shift
            view.confidence[i,j]=confidence


def save(folder, atlas):
    fields={}
    stats={}
    for k,view in atlas.items():
        key=f'{k:02d}'
        valid=(view.owner>=0)&(view.photo.foreground>0)
        z=np.where(valid,view.depth+view.offset,np.nan)
        fields['depth_'+key]=z.astype('<f4')
        fields['confidence_'+key]=view.confidence
        if view.exclusion is not None:
            fields['exclude_'+key]=view.exclusion
        stats[str(k)]=dict(foreground=int(np.count_nonzero(view.photo.foreground)),
            visible=int(valid.sum()),supported=int((view.confidence>0).sum()),
            matched=int(np.count_nonzero(view.offset)),height=valid.shape[0],width=valid.shape[1])
    if fields:
        np.savez_compressed(folder/'photo-depth.npz',**fields)
    return stats
