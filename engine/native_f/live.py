"""Native Track A pose-space deformation for the Studio's fixed glTF skin."""
from functools import lru_cache

import numpy as np
from scipy.spatial.transform import Rotation

from ..runtime import BODY
from .solver import PLANES, DEFAULT, digest, reference_rig
from .refit import for_body
from .pose_library import build_shoulder_a4_pose
from .kinematics import build_bind_matrices, resolve_local_rotations
from .anatomical_corrective import evaluate_corrective_transforms

ANGLES = (25, 45, 70, 90, 105, 115, 130, 150, 165, 175, 180)


def native_rig(vertices, faces):
    return for_body(reference_rig(BODY), vertices, faces)


def _controls(rig, pose):
    """Convert the author's local XYZ rotations to Studio's identity-bind frame."""
    keys = []
    for start in (8,32):
        side = []
        for j in range(start,start+4):
            frame = Rotation.from_matrix(rig.joint_orientations[j])
            rot = Rotation.from_euler('xyz',pose.get(rig.joint_names[j], (0.,0.,0.)),degrees=True)
            side.append((frame*rot*frame.inv()).as_quat().tolist())
        keys.append(side)
    return keys


def _support_overhead(posed, final, faces):
    """Recover area at compressed shoulder creases without smoothing the dome.

    Project along the native final normal, not the uncorrected LBS normal:
    the latter can face the opposite way inside a fold. Limit this to faces
    affected by the correction and accumulate shared-vertex updates.
    """
    delta = np.max(np.abs(final-posed),axis=1)>2e-7
    tri = faces[delta[faces].any(axis=1)]
    def normals(points, indices):
        a,b,c = points[indices].transpose(1,0,2)
        return np.cross(b-a,c-a)
    start = np.linalg.norm(normals(posed,tri),axis=1)
    ref = normals(final,tri)
    area = np.linalg.norm(ref,axis=1)
    # Reserve room for user roll beyond the inspection pose.
    if np.all(area>=.19*start):
        return final
    unit = ref/np.maximum(area[:,None],1.e-16)
    out = final.copy()
    for _ in range(12):
        deficit = .195*start - np.einsum('ij,ij->i',normals(out,tri),unit)
        bad = deficit>1.e-10
        if not bad.any():
            break
        ix = tri[bad]
        a,b,c = out[ix].transpose(1,0,2)
        g = np.cross(np.stack([b-c,c-a,a-b],axis=1),unit[bad,None,:])
        step = deficit[bad]/np.maximum(np.sum(g*g,axis=(1,2)),1.e-16)
        counts = np.bincount(ix.ravel(),minlength=len(out))
        np.add.at(out,ix,(g*step[:,None,None])/counts[ix,None])
    if (np.max(np.linalg.norm(out-final,axis=1))>.0005 or
            np.any(np.linalg.norm(normals(out,tri),axis=1)<.18*start)):
        raise ValueError('Unstable native shoulder fold')
    return out


def bind_delta(fit, plane, angle, contour):
    # Compare the *whole* native result with the same skeleton under plain
    # static LBS. Subtracting A11 here would cancel the A2..A11 anatomy.
    params = (*DEFAULT[:4],contour)
    _, final = fit.pose(plane,angle,params=params,sampled=True)
    pose = build_shoulder_a4_pose(fit.rig,angle,plane,'neutral')
    rot, trans = evaluate_corrective_transforms(pose,fit.rules,auto_clavicle=False)
    world = resolve_local_rotations(fit.rig,rot,local_translations_m=trans)[0]
    matrices = world @ build_bind_matrices(fit.rig)[1]
    affine = (fit.rig.weights.T @ matrices[:,:3].reshape(108,12)).reshape(-1,3,4)
    skin = affine[:,:,:3]
    posed = np.einsum('ijk,ik->ij',skin,fit.rest)+affine[:,:,3]
    target = final.astype(float)
    if angle>=175:
        target = _support_overhead(posed,target,fit.faces)
    delta = target-posed
    # Omit pure float32 round-off. Keep original vertex IDs through UV splits.
    ids = np.flatnonzero(np.max(np.abs(delta),axis=1)>2e-7)
    local = np.zeros_like(fit.rest,dtype='<f4')
    local[ids] = np.linalg.solve(skin[ids],delta[ids,:,None])[:,:,0]
    check = np.einsum('ijk,ik->ij',skin,local)
    if (not np.isfinite(local).all() or np.max(np.abs(local))>.30 or
            np.max(np.abs(check-delta))>1e-6):
        raise ValueError('Unsafe native shoulder inverse')
    return local,_controls(fit.rig,pose)


@lru_cache(maxsize=2)
def _bank(raw,contour):
    rest = np.frombuffer(raw,'<f4').reshape(37105,3)
    fit = native_rig(rest,reference_rig(BODY).faces)
    samples = [bind_delta(fit,plane,a,contour) for plane in PLANES for a in ANGLES[1:]]
    fields = np.stack([v for v,_ in samples])
    rotations = np.asarray([q for _,q in samples]).transpose(1,0,2,3)
    if not np.any(fields) or not np.isfinite(rotations).all():
        raise ValueError('Invalid native shoulder bank')
    # Both sides share the midline. Bilateral lift must reconstruct exactly
    # one field there, while unilateral movement must taper across the spine.
    x = rest[:,0] - fit.rig.joint_positions[3,0]
    t = np.clip(.5+x/.04,0.,1.)
    left = t*t*(3.-2.*t)
    return fields,rotations.tolist(),left


def install(pack,ref,vertices,maps,sets,names,meta,context):
    engine = reference_rig(BODY)
    if (vertices.shape!=(37105,3) or not np.isfinite(vertices).all()
            or digest(ref['triangles'],'<i4')!=engine.face_hash
            or len(meta['adaptive']['bind'])!=108):
        raise ValueError('Unregistered A12-F body')
    contour = context['contour']
    if type(contour) is not int or not 0<=contour<=150:
        raise ValueError('Invalid pectoral contour')
    fields,rotations,left = _bank(np.ascontiguousarray(vertices,dtype='<f4').tobytes(),contour)
    start = len(names)
    for side,share in enumerate((1.-left,left)):
        for i,field in enumerate(fields):
            plane, index = divmod(i,len(ANGLES)-1)
            names.append(f'TENSORA_A12F_{side}_{PLANES[plane]}_{ANGLES[index+1]}')
            delta = (field*share[:,None]).astype('<f4')
            for key,remap in maps.items():
                accessor = pack.attr(delta[remap],'VEC3',morph=True)
                sets[key][1].append({'POSITION':accessor})
    meta['adaptive']['a12'] = dict(profile='A12-F',start=start,count=len(names)-start,
                                  angles=ANGLES,planes=PLANES,bindHash=digest(vertices,'<f4'),
                                  controls=rotations,contour=contour)
