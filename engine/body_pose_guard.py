"""Pose-only proximity check in memory. No GLB, filesystem or viewport access."""
import numpy as np
from scipy.spatial.transform import Rotation
from types import SimpleNamespace


def pose_hits(vertices_mm,tri,moved,ref,degrees=60.):
    """Count nonadjacent penetrating pairs involving the corrected patch at arm adduction."""
    if __package__:
        from .rig import skeleton
        from .face_auto import crossings
    else:
        from rig import skeleton
        from face_auto import crossings
    # Keep skeleton's regressor and A-to-T basis exactly as in the exporter, discard GLB payloads.
    sink=SimpleNamespace(doc={'nodes':[],'scenes':[{'nodes':[]}]},
                         attr=lambda *a,**kw:0,block=lambda *a:None)
    v=(vertices_mm*.001).astype('<f4')
    meta,weights,_=skeleton(sink,ref,v,'body')
    weights=weights.T
    names=ref['joint_names'].tolist()
    arms=[names.index(side+'_arm') for side in ('right','left')]
    bind=np.asarray(meta['centers'],float)
    axes=np.asarray(meta['axes'],float)
    axes/=np.linalg.norm(axes,axis=1)[:,None]
    local=np.zeros_like(bind)
    local[arms,2]=np.radians([degrees,-degrees])
    local=Rotation.from_rotvec(local)
    world=[];placed=[]
    for i,parent in enumerate(meta['parents'][:len(bind)]):
        if parent<0:
            world.append(local[i]);placed.append(bind[i])
        else:
            world.append(world[parent]*local[i])
            placed.append(placed[parent]+world[parent].apply(bind[i]-bind[parent]))
    rot=[];offset=[]
    for i,c in enumerate(meta['control']):
        r=world[c];driver=meta['driver'][i]
        if driver>=0:
            a=local[driver].as_quat()
            axis=axes[c]
            theta=2.*np.arctan2(a[:3]@axis,a[3])
            angle=np.arctan2(np.sin(theta),np.cos(theta))
            r=r*Rotation.from_rotvec(axis*angle*(meta['fraction'][i]-(driver==c)))
        rot.append(r.as_matrix());offset.append(placed[c]-r.apply(bind[c]))
    rot,offset=np.asarray(rot),np.asarray(offset)
    order=np.argsort(-weights,axis=1,kind='stable')[:,:int((weights>0).sum(1).max())]
    out=np.zeros_like(v)
    for j in order.T:
        w=weights[np.arange(len(v)),j].astype(float)
        out+=w[:,None]*(np.einsum('ijk,ik->ij',rot[j],v.astype(float))+offset[j])
    active=moved[tri].any(1)
    if not active.any():return 0
    points=out.astype(float)*1000.
    band=points[tri[active].ravel()]
    # Reject only AABBs strictly outside the union box of every queried face.
    all_tri=points[tri]
    near=((all_tri.max(1)>=band.min(0)).all(1)&(all_tri.min(1)<=band.max(0)).all(1))
    return len(crossings(points,tri[near],active[near]))


def upper_contacts(vertices_mm,ref,tri,degrees=60.):
    """Return the fixed upper-region count, regardless of the local optimization support."""
    names=ref['joint_names'].tolist()
    ids=[names.index(key) for key in ('spine_2','spine_3','right_shoulder','right_arm',
                                      'left_shoulder','left_arm')]
    upper=np.isin(ref['skinning_weights'].argmax(0),ids)
    return pose_hits(vertices_mm,tri,upper,ref,degrees)
