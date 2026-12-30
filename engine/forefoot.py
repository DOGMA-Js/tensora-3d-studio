# Fitted Session 3 forefeet. Keep the registration mesh private for GNM solves.
from functools import lru_cache
from pathlib import Path

import numpy as np
from .rig import Pack, correspondence, require, sections
from .runtime import BODY

ASSET = Path(__file__).resolve().parents[1]/'presets'/'limbs'/'forefoot.npz'


@lru_cache(maxsize=1)
def template():
    with np.load(ASSET, allow_pickle=False) as data:
        return {k:data[k] for k in data.files}


def enabled(record):
    return (record.get('combined') and record.get('limbPreset') == 'sculpt-v2'
            and record.get('limbShape') and record.get('limbShapes',{}).get('feet',record.get('footTexture')) in ('male','female'))


def _smooth_join(full, model):
    # The Blender stencil spans the welded forefoot and the native instep.
    # Its weights taper over four rings. Neither the nails nor the tips move.
    from scipy.sparse import csr_matrix
    data = template()
    ids, rings = data['joinIds'], data['joinRings']
    rows, cols = data['joinRows'], data['joinCols']
    native = model['native']
    lookup = np.full(int(native.max())+1, -1, dtype=np.int32)
    lookup[ids] = np.arange(len(ids))
    local = lookup[native]
    original = ids < len(full)
    xyz = np.empty((len(ids), 3), dtype='f')
    present = local >= 0
    xyz[local[present]] = model['xyz'][present]
    xyz[original] = full[ids[original]]
    weights = csr_matrix((data['joinWeights'], (rows, cols)), shape=(len(ids), len(ids)))
    active = rings <= 3
    for _ in range(int(data['joinSteps'])):
        xyz[active] = (weights @ xyz)[active]
    # Rebuild shared normals one ring farther than the moved surface. Use
    # complete vertex fans, including the faces on the other side of the cut.
    faces = data['joinFaces']
    a, b, c = xyz[faces].transpose(1, 0, 2)
    area = np.cross(b-a, c-a)
    normals = np.zeros_like(xyz)
    for corner in faces.T:
        np.add.at(normals, corner, area)
    length = np.linalg.norm(normals,axis=1)
    require(np.isfinite(xyz).all() and np.all(length[rings<=4]>1e-12), 'Invalid foot join')
    normals /= np.maximum(length[:,None],1e-12)
    moved = present & (rings[local]<=3)
    shaded = present & (rings[local]<=4)
    model['xyz'][moved] = xyz[local[moved]]
    model['normal'][shaded] = normals[local[shaded]]
    body = original & (rings<=4)
    model['join'] = (ids[body], xyz[body], normals[body])


def _write_join(pack, first, old, skin, model):
    # Update every UV copy of the native ring without moving the reference
    # used by fitting, jaw calibration, bones, or the photo projection.
    ids, xyz, normals = model['join']
    mask = np.isin(skin, ids)
    dest, src = old[mask], np.searchsorted(ids, skin[mask])
    for field, values in [('POSITION',xyz), ('NORMAL',normals)]:
        acc = pack.doc['accessors'][first['attributes'][field]]
        view = pack.doc['bufferViews'][acc['bufferView']]
        require(acc['type']=='VEC3' and acc['componentType']==5126 and not view.get('byteStride'))
        offset = view.get('byteOffset',0) + acc.get('byteOffset',0)
        arr = np.frombuffer(pack.data, '<f4', count=acc['count']*3, offset=offset).reshape(-1,3)
        arr[dest] = values[src]
        if field=='POSITION':
            acc.update(min=arr.min(0).tolist(),max=arr.max(0).tolist())


def surface(full, normals=None, *, rig=False):
    data = template()
    positions, directions, indices, uvs, donor, native = [], [], [], [], [], []
    names, offsets = [], []
    start, new_id = 0, len(full)
    for side in 'RL':
        def part(key):
            return data[side+key]
        ring = full[part('patch')]
        centre = ring.mean(axis=0)
        matrix = part('inv') @ (ring-centre)
        require(np.isfinite(matrix).all() and np.linalg.det(matrix)>0, 'Invalid forefoot registration')
        # The fitted foot supplies independent length, width, height and rotation.
        pos = part('points') @ matrix + centre
        norm = part('normal') @ np.linalg.inv(matrix).T
        norm /= np.maximum(1e-8,np.linalg.norm(norm,axis=1,keepdims=True))
        driver = part('driver')
        edge = part('edge')
        faces = part('tri').astype('i')
        # Fade from the exact native cut to the fitted surface over the first rings.
        weld = part('weld').astype('i')
        fix = np.zeros((weld.max()+1,3),'f')
        fix[weld[edge]] = full[driver[edge]]-pos[edge]
        a,b = weld[faces].ravel(),weld[faces[:,[1,2,0]]].ravel()
        degree = np.maximum(1,np.bincount(a,minlength=len(fix)))[:,None]
        for _ in range(8):
            smooth = np.column_stack([np.bincount(a,weights=f,minlength=len(fix)) for f in fix[b].T])/degree
            smooth[weld[edge]] = fix[weld[edge]]
            fix = smooth
        pos += fix[weld]
        # Leave the native cut fixed and ramp the sole up to the source floor.
        # A global translation would also shift the rig and the opposite foot.
        lift=max(0.,float(full[:,1].min()-pos[:,1].min()))
        if lift:
            from scipy.spatial import cKDTree
            distance=cKDTree(pos[edge]).query(pos)[0]
            fade=np.clip(distance/.018,0.,1.)
            pos[:,1]+=lift*fade*fade*(3.-2.*fade)
            pos[:,1]=np.maximum(pos[:,1],full[:,1].min())
        pos[edge] = full[driver[edge]]
        if normals is not None:
            norm[edge] = normals[driver[edge]]
        require(np.isfinite(pos).all() and np.isfinite(norm).all())
        # UV copies share a skin vertex. Seam vertices use the body's exact joint weights.
        ids = np.full(len(fix),-1,'i')
        ids[weld[edge]] = driver[edge]
        unique = np.flatnonzero(ids<0)
        ids[unique] = np.arange(new_id,new_id+len(unique))
        new_id += len(unique)
        native.append(ids[weld])
        positions.append(pos)
        directions.append(norm)
        indices.append(faces+start)
        uvs.append(part('uv'))
        donor.append(driver)
        if rig:
            names.extend(part('names').tolist())
            delta = part('morph') @ matrix
            delta[:,edge] = 0
            offsets.append((start,delta))
        start += len(pos)
    model = dict(xyz=np.vstack(positions).astype('<f4'),normal=np.vstack(directions).astype('<f4'),
                tri=np.vstack(indices),uv=np.vstack(uvs),driver=np.concatenate(donor),
                native=np.concatenate(native),names=names,offsets=offsets)
    _smooth_join(full,model)
    return model


def install(pack, full, ref, groups, *, rig=False):
    # The original mesh is still used for all camera, pose and expression solves.
    first = pack.doc['meshes'][0]['primitives'][0]
    tri = ref['triangles']
    keep = np.ones(len(tri),bool)
    keep[template()['remove']] = False
    skin = sections('body',tri,groups)[0]
    rows = np.searchsorted(np.flatnonzero(_skin_mask(tri,groups)),template()['remove'])
    require(np.array_equal(skin[rows],tri[~keep]))
    old = pack.read(first['indices']).reshape(-1,3)
    keep_skin = np.ones(len(old),bool)
    keep_skin[rows] = False
    normal = np.zeros_like(full)
    normal[skin] = pack.read(first['attributes']['NORMAL'])[old]
    model = surface(full,normal,rig=rig)
    _write_join(pack,first,old,skin,model)
    first['indices'] = pack.attr(old[keep_skin].astype('<u4').ravel(),'SCALAR',5125,vertex=False)
    uv = model['uv'].copy()
    # The full body occupies the top left 2048 square of the combined atlas.
    image = pack.doc['images'][0]
    view = pack.doc['bufferViews'][image['bufferView']]
    start = view.get('byteOffset',0)
    width,height = np.frombuffer(pack.data,dtype='>u4',count=2,offset=start+16)
    require(width>=2048 and height>=2048)
    uv[:,1] = 1.-uv[:,1]
    uv *= [2048./width,2048./height]
    # Map only the ten independent plates to the two dedicated UV charts.
    # GNM skin stays on the body tile, including the webs between toes.
    offset=0
    for i,side in enumerate('RL'):
        ids=template()[side+'plate'].astype('i')+offset
        chart=template()[side+'chart']
        uv[ids]=(chart[:,::-1]*[432.,120.]+[1088.+480*i,2112.])/[width,height]
        offset+=len(template()[side+'points'])
    xyz = model['xyz']
    key = pack.attr(xyz,'VEC3')
    pack.doc['accessors'][key].update(min=xyz.min(0).tolist(),max=xyz.max(0).tolist())
    attrs = dict(POSITION=key,NORMAL=pack.attr(model['normal'],'VEC3'),TEXCOORD_0=pack.attr(uv,'VEC2'))
    pack.doc['meshes'][0]['primitives'].append(dict(attributes=attrs,material=first['material'],
        indices=pack.attr(model['tri'].astype('<u4').ravel(),'SCALAR',5125,vertex=False)))
    model.update(key=key,kept=tri[keep])
    return model


def _skin_mask(tri,groups):
    other=np.zeros(len(tri),bool)
    for k in ('eye_interiors','irises','pupils','lip','eye_exteriors'):
        group=groups['upper_lip']|groups['lower_lip'] if k=='lip' else groups[k]
        other |= group[tri].sum(1)>=2
    return ~other


def write_surfaces(folder, record):
    if not enabled(record):
        return
    with np.load(BODY,allow_pickle=False) as ref:
        groups=dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
        for variant in (('model','base') if record.get('compare') else ('model',)):
            pack=Pack(folder/(variant+'.glb'))
            full,_=correspondence(pack,'body',ref,groups)
            model=install(pack,full,ref,groups)
            pack.save(folder/('detail-'+variant+'.glb'))
            if variant!='model':
                continue
            ids=model['native']
            vertices=np.empty((ids.max()+1,3),'f')
            vertices[ids]=model['xyz']
            vertices[:len(full)]=full
            join_ids, join_xyz, _ = model['join']
            vertices[join_ids]=join_xyz
            faces=np.vstack((model['kept'],ids[model['tri']]))
            used,inv=np.unique(faces,return_inverse=True)
            with (folder/'detail-model.obj').open('x',encoding='ascii',newline='\n') as f:
                f.write('# TENSORA body with fitted toes, metres\n')
                np.savetxt(f,vertices[used],fmt='v %.7f %.7f %.7f')
                np.savetxt(f,inv.reshape(-1,3)+1,fmt='f %d %d %d')
            record['surfaceStats']=dict(vertices=len(used),triangles=len(faces),toeControls=40,
                                        positionKey=model['key'])
