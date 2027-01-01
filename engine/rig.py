"""GNM 4 native-index transfer to a fitted Studio GLB. No position matching."""
from pathlib import Path
import json, struct, sys
import numpy as np

if __package__:
    from .runtime import SHAPES as MODELS
else:
    from runtime import SHAPES as MODELS

def require(test,msg='GNM topology mismatch'):
    if not test:raise ValueError(msg)

class Pack:
    def __init__(self,src):
        raw=src.read_bytes()
        magic,version,length,size,kind=struct.unpack_from('<4sIII4s',raw)
        require(magic==b'glTF' and version==2 and length==len(raw) and kind==b'JSON')
        self.doc=json.loads(raw[20:20+size])
        self.data=bytearray(raw[size+28:])
        require(len(self.doc['buffers'])==1 and not any('uri' in x for k in ['images','buffers'] for x in self.doc.get(k,[])))
    def read(self,i):
        a=self.doc['accessors'][i]
        v=self.doc['bufferViews'][a['bufferView']]
        require(not v.get('byteStride'))
        off=v.get('byteOffset',0)+a.get('byteOffset',0)
        n=3 if a['type']=='VEC3' else 1
        return np.frombuffer(self.data,{5126:'<f4',5125:'<u4',5123:'<u2'}[a['componentType']],a['count']*n,off).copy().reshape(-1,n)
    def block(self,a,target=None):
        data=self.data
        data.extend(bytes(-len(data)%4))
        v=dict(buffer=0,byteOffset=len(data),byteLength=a.nbytes)
        if target:v['target']=target
        self.doc['bufferViews'].append(v)
        data.extend(a.tobytes())
        return len(self.doc['bufferViews'])-1
    def attr(self,a,kind,comp=5126,vertex=True,morph=False):
        desc=dict(type=kind,componentType=comp,count=len(a))
        if morph:
            used=np.flatnonzero(a.any(1))
            desc.update(min=a.min(0).tolist(),max=a.max(0).tolist())
            if not len(used):
                # glTF initializes a missing view with zeroes. Blender also accepts a single zero entry.
                used=np.array([0])
            if len(used)*14 < a.nbytes:
                desc['sparse']=dict(count=len(used),
                    indices=dict(bufferView=self.block(used.astype('<u2')),componentType=5123),
                    values=dict(bufferView=self.block(a[used])))
        if 'sparse' not in desc:desc['bufferView']=self.block(a,34962 if vertex else None)
        self.doc['accessors'].append(desc)
        return len(self.doc['accessors'])-1
    def save(self,dst):
        self.data.extend(bytes(-len(self.data)%4))
        self.doc['buffers'][0]['byteLength']=len(self.data)
        h=json.dumps(self.doc,separators=(',',':'),allow_nan=False).encode()
        h+=b' '*(-len(h)%4)
        with dst.open('xb') as f:
            f.write(struct.pack('<4sIII4s',b'glTF',2,len(h)+28+len(self.data),len(h),b'JSON'))
            f.write(h);f.write(struct.pack('<I4s',len(self.data),b'BIN\0'));f.write(self.data)

def sections(mode,tri,g):
    if mode=='body':
        zones=np.zeros(len(tri),int)
        for i,k in enumerate(['eye_interiors','irises','pupils','lip','eye_exteriors'],1):
            mask=(g['upper_lip']|g['lower_lip']) if k=='lip' else g[k]
            zones[mask[tri].sum(1)>=2]=i
        return [tri[zones==i] for i in range(6)]
    a,b,c=[g[k][tri].all(1) for k in ('skin','eye_interiors','eye_exteriors')]
    return [tri[k] for k in [a,b,c,~(a|b|c)]]

def correspondence(pack,mode,ref,groups):
    primitives=[p for m in pack.doc['meshes'] for p in m['primitives']]
    parts=sections(mode,ref['triangles'],groups)
    require(len(primitives)==len(parts))
    maps={}
    full=np.full_like(ref['template_vertex_positions'],np.nan)
    for prim,native in zip(primitives,parts):
        key=prim['attributes']['POSITION']
        pos=pack.read(key)
        ids=pack.read(prim['indices']).reshape(-1,3)
        require(ids.shape==native.shape)
        remap=maps.setdefault(key,np.full(len(pos),-1,np.int32))
        remap[ids]=native
        full[native]=pos[ids]
    require(np.isfinite(full).all())
    for prim,native in zip(primitives,parts):
        key=prim['attributes']['POSITION']
        remap=maps[key]
        require(np.all(remap>=0) and len(remap)<65536)
        require(np.array_equal(remap[pack.read(prim['indices']).reshape(-1,3)],native))
        require(np.allclose(full[remap],pack.read(key),atol=1e-6))
    return full,maps

def skeleton(pack,ref,vertices,mode,*,adaptive=False,context=None):
    doc=pack.doc
    weights=ref['skinning_weights']
    joints=ref['template_joint_positions']
    template=ref['template_vertex_positions']
    parents=ref['joint_parent_indices']
    names=ref['joint_names'].tolist()
    count=len(names)
    if mode=='body':
        names,skin,control,driver,frac=[ref['deformation_rig/'+k] for k in ('joint_names','skinning_weights','control_joint_indices','twist_driver_indices','twist_fractions')]
        names=names.tolist()
    else:
        skin=weights;control=np.arange(count);driver=np.full(count,-1);frac=np.zeros(count)
    require(np.array_equal(control[:count],np.arange(count)) and np.allclose(skin.sum(0),1,atol=1e-5))
    # GNM joint regression with a local rigid residual for the A -> T change of basis.
    reg=ref['joint_regressor']
    centers=reg@vertices
    residual=joints-reg@template
    rotations=[]
    for i,w in enumerate(weights):
        keep=w>.025
        if keep.sum()<4:rotations.append(rotations[parents[i]] if parents[i]>=0 else np.eye(3));continue
        a,b=template[keep],vertices[keep];wt=w[keep,None]
        a=a-(a*wt).sum(0)/wt.sum();b=b-(b*wt).sum(0)/wt.sum()
        u,_,vt=np.linalg.svd((b*wt).T@a)
        rotations.append(u@np.diag([1.,1.,np.linalg.det(u@vt)])@vt)
    rotations=np.array(rotations,dtype='f')
    centers+=np.einsum('ijk,ik->ij',rotations,residual)
    require(np.isfinite(centers).all())
    orientations=rotations@ref['bone_aligned_template_joint_orientations']
    jointpos=centers[control]
    par=[int(p) for p in parents]+control[count:].tolist()
    if adaptive:
        require(mode=='body' and count==64)
        from .adaptive_rig import fit
        fitted,adaptive_meta=fit(vertices,ref,context=context)
        centers=fitted.joint_positions[:count]
        orientations=fitted.joint_orientations[:count]
        jointpos=fitted.joint_positions
        names=fitted.joint_names
        par=fitted.joint_parents.tolist()
        skin=fitted.weights
        # Twist and corrective joints have individual bind pivots.
        control=np.arange(len(names))
        driver=fitted.twist_driver_indices
        frac=fitted.twist_fractions
    nodes=doc['nodes'];base=len(nodes)
    for node in nodes:
        if 'mesh' in node:node['skin']=0
    for i,(name,parent) in enumerate(zip(names,par)):
        local=jointpos[i]-(jointpos[parent] if parent>=0 else 0.)
        nodes.append(dict(name=name,translation=local.tolist()))
        if parent>=0:nodes[base+parent].setdefault('children',[]).append(base+i)
        else:doc['scenes'][doc.get('scene',0)]['nodes'].append(base+i)
    inv=np.tile(np.eye(4,dtype='<f4'),(len(names),1,1))
    inv[:,3,:3]=-jointpos
    doc['skins']=[dict(name='GNM v4',joints=list(range(base,len(nodes))),skeleton=base,inverseBindMatrices=pack.attr(inv,'MAT4',vertex=False))]
    meta=dict(version=1,mode=mode,controlCount=count,parents=par,control=control.tolist(),driver=driver.tolist(),fraction=frac.tolist(),
              centers=centers.tolist(),axes=orientations[:,:,2].tolist(),orientation=orientations.tolist(),
              controlWeights=pack.block(weights.astype('<f4')),jointIdentity=pack.block(ref['joint_identity_basis'].astype('<f4')))
    if 'pose_correctives_regressor' in ref:meta['poseCorrectives']=pack.block(ref['pose_correctives_regressor'].astype('<f4'))
    if adaptive:
        meta['adaptive']=adaptive_meta
        doc['skins'][0]['name']='TENSORA Rig V2.7.4'
    return meta,skin,rotations

def replace_image(pack,index,png):
    img=pack.doc['images'][index]
    buf=pack.doc['bufferViews'][img['bufferView']]
    start=buf.get('byteOffset',0);end=start+buf['byteLength']
    require(img.get('mimeType')=='image/png' and start>=0 and end<=len(pack.data))
    require(png.startswith(b'\x89PNG\r\n\x1a\n') and len(png)<=80*1024**2)
    difference=len(png)-buf['byteLength']
    pad=(-difference)%4
    pack.data[start:end]=png+bytes(pad)
    buf['byteLength']=len(png)
    for other in pack.doc['bufferViews']:
        if other.get('byteOffset',0)>=end:other['byteOffset']+=difference+pad


def expression_directions(ref, vertices, groups, mode):
    """Calibrate once on the welded neutral mesh, before creating UV splits.

    Preview, pose export and animation clips then consume identical position
    deltas. Identity PCA, joint regression, skin weights and rest pose stay
    unchanged. Never persist a fit in the shared model archive.
    """
    if __package__:
        from . import expression_motion, eyelid_contact, oral_contact
    else:
        import expression_motion, eyelid_contact, oral_contact

    channels, bank, combos, tracks, _ = expression_motion.library()
    require(channels == ref['expression_names'].tolist(), 'GNM expression order mismatch')
    presets = [v for key, v in bank.items() if not key.startswith('E')]
    combinations = [row['weights'] for row in combos if row['level'] == 100]
    probes = np.vstack([presets, combinations, tracks['demo'][1],
                        tracks['speech'][1]]).astype('<f4')
    tri = ref['triangles']
    directions = ref['expression_basis']
    eyes = eyelid_contact.calibrate(vertices, groups, tri, directions, probes,
                                    np.asarray(bank['blink']), mode, len(presets))
    if __package__:
        from .oral_alignment import calibrate_bite
    else:
        from oral_alignment import calibrate_bite
    bite = calibrate_bite(ref['template_vertex_positions'], groups, directions, probes)
    mouth = oral_contact.calibrate(vertices, ref['template_vertex_positions'],
                                   groups, tri, directions, probes)
    require(np.isfinite(directions).all(), 'Invalid fitted expression basis')
    return directions, dict(eyelids=eyes, oral=mouth, jawMotion=bite)


def fitted_directions(ref, vertices, groups, mode, frame):
    """Fit contacts in the photographic frame and transport motion once."""
    if mode != 'body' or frame is None:
        return expression_directions(ref, vertices, groups, mode)
    if __package__:
        from .skull_mask import head_to_body, skull_weights
    else:
        from skull_mask import head_to_body, skull_weights
    scale = float(frame['scale'])
    rotation = np.asarray(frame['rotation'], dtype=float)
    center = np.asarray(frame['center'], dtype=float)
    require(.6 < scale < 1.6 and rotation.shape == (3, 3) and
            center.shape == (3,) and np.isfinite(center).all() and
            np.linalg.norm(center) < 2. and
            np.allclose(rotation.T @ rotation, np.eye(3), atol=1.e-6) and
            np.linalg.det(rotation) > 0., 'Invalid portrait registration')
    mapping = head_to_body()
    weight = skull_weights(mapping)
    with np.load(MODELS/'gnm_head.npz', allow_pickle=False) as head:
        require(np.array_equal(head['expression_names'], ref['expression_names']))
        g = dict(zip(head['vertex_group_names'], head['vertex_groups'] > .5))
        skull = vertices[mapping].astype(float)
        local = (skull-skull[g['hockey_mask']].mean(0)) @ rotation.T/scale + center
        basis, report = expression_directions(head, local.astype('<f4'), g, 'face')
    directions = ref['expression_basis']
    moving = weight > 0.
    ids = mapping[moving]
    influence = weight[moving, None]
    # Use bounded batches instead of a second dense body-size motion bank.
    for start in range(0, len(directions), 16):
        block = slice(start, start+16)
        prior = directions[block, ids]
        transformed = (basis[block, moving] @ rotation)*scale
        directions[block, ids] = prior + influence*(transformed-prior)
    report['portraitSpace'] = True
    return directions, report


def build(src,dst,mode,*,toes=False,adaptive=False,joints_only=False,a12=False,contour=100):
    if a12:
        require(adaptive and mode=='body','A12-F needs a TENSORA body rig')
        joints_only=False
    require(mode in ('face','body'))
    pack=Pack(src)
    with np.load(MODELS/('gnm_'+('head' if mode=='face' else mode)+'.npz'),allow_pickle=False) as ref:
        group_names=ref['vertex_group_names'].tolist()
        group=ref['vertex_groups'].astype('<f4')
        g=dict(zip(group_names,group>.5))
        full,maps=correspondence(pack,mode,ref,g)
        if a12:native_rest=full.copy()
        extras=pack.doc.get('extras',{})
        frame=extras.get('studioPortraitFrame')
        combined=mode=='body' and (frame is not None or extras.get('studioCombined') is True)
        if combined:
            if __package__:
                from . import oral_alignment, oral_atlas, dental_shading
            else:
                import oral_alignment, oral_atlas, dental_shading
            aligned,bite=oral_alignment.align(full,ref['template_vertex_positions'],g,ref['triangles'])
            oral_alignment.update_pack(pack,full,aligned,maps,ref['triangles'])
            full=aligned
            lining=oral_atlas.repair_pack(pack,maps,g)
            strip=dental_shading.upgrade(pack,maps,g,ref['template_vertex_positions'],ref['triangles'])
        context=dict(rest=native_rest,contour=contour) if a12 else None
        meta,skin,rot=skeleton(pack,ref,full,mode,adaptive=adaptive,context=context)
        if combined:
            meta.update(oralAlignment=bite,oralAtlas=lining,dentalSurface=strip)
        expr=ref['expression_names'].tolist()
        names=expr+ref['identity_names'].tolist()
        require(len(set(names))==len(names))
        detail=None
        count=len(full)
        if toes:
            from .forefoot import install
            require(combined)
            detail=install(pack,full,ref,g,rig=True)
            # Keep GNM identity regression on the native vertices only. New
            # skin vertices inherit their closest donor's controls and groups.
            count=int(detail['native'].max())+1
            require(count<65536)
            donor=np.arange(count)
            donor[detail['native']]=detail['driver']
            group=group[:,donor]
            meta.update(controlWeights=pack.block(ref['skinning_weights'][:,donor].astype('<f4')),
                        toeCount=len(detail['names']))
            maps[detail['key']]=donor[detail['native']]
        meta.update(groupNames=group_names,groups=pack.block(group),nativeCount=count,expressionCount=len(expr),
                    parts=ref['mesh_component_names'].tolist(),maps={})
        sets={}
        for key,remap in maps.items():
            native=detail['native'] if detail and key==detail['key'] else remap
            meta['maps'][key]=pack.block(native.astype('<u2'))
            w=skin[:,remap].T
            ix=np.argsort(-w,axis=1,kind='stable')
            require(np.all(np.take_along_axis(w,ix[:,8:],axis=1)==0))
            attrs={};targets=[]
            for a in range(0,8,4):
                if a>=w.shape[1] or not np.any(np.take_along_axis(w,ix[:,a:a+4],axis=1)):break
                ji=ix[:,a:a+4]
                values=np.take_along_axis(w,ji,axis=1)
                attrs['JOINTS_'+str(a//4)]=pack.attr(np.where(values>0,ji,0).astype('u1'),'VEC4',5121)
                attrs['WEIGHTS_'+str(a//4)]=pack.attr(values.astype('<f4'),'VEC4')
            sets[key]=attrs,targets
        # Keep every expression delta and transport arm/hand shape directions to T-pose.
        pose=(ref['skinning_weights'].T@rot.reshape(-1,9)).reshape(-1,3,3)
        # Transport identity around each pivot, then propagate changed bone lengths
        # along the fitted tree. A global shoulder shift must not rotate with the wrist.
        raw=ref['joint_identity_basis']
        fitted=raw.copy()
        if mode=='body':
            for i,parent in enumerate(ref['joint_parent_indices']):
                if parent>=0:
                    fitted[:,i]=fitted[:,parent]+(raw[:,i]-raw[:,parent])@rot[parent].T
            meta['skeletalPcaMapping']=pack.block(ref['skeletal_pca_mapping'].astype('<f4'))
        meta['fittedJointIdentity']=pack.block(fitted.astype('<f4'))
        if joints_only:
            # A pose has the exact same joint fit and skin as a full export.
            # Keep the channel order for snapshots, but don't advertise
            # unavailable morph targets as GLTF accessors.
            meta['poseChannels']=names+(detail['names'] if detail else [])
            for mesh in pack.doc['meshes']:
                for p in mesh['primitives']:
                    p['attributes'].update(sets[p['attributes']['POSITION']][0])
            pack.doc.setdefault('extras',{})['gnm']=meta
            pack.save(dst)
            return
        pivot_delta=fitted-np.einsum('jab,ijb->ija',rot,raw)
        blend=ref['skinning_weights'].T
        if combined:
            calibrated,meta['expressionContact']=fitted_directions(ref,full,g,mode,frame)
        for field in ('expression_basis','vertex_identity_basis'):
            values=calibrated if combined and field=='expression_basis' else ref[field]
            for row,v in enumerate(values):
                if field=='vertex_identity_basis' and mode=='body':
                    v=np.einsum('nij,nj->ni',pose,v)+np.einsum('nj,jk->nk',blend,pivot_delta[row])
                for key,remap in maps.items():
                    ai=pack.attr(v[remap].astype('<f4'),'VEC3',morph=True)
                    sets[key][1].append({'POSITION':ai})
        if detail:
            names.extend(detail['names'])
            for key,remap in maps.items():
                targets=sets[key][1]
                zero=np.zeros((len(remap),3),'<f4')
                if key!=detail['key']:
                    ai=pack.attr(zero,'VEC3',morph=True)
                    targets.extend({'POSITION':ai} for _ in detail['names'])
                    continue
                for start,series in detail['offsets']:
                    for delta in series:
                        values=zero.copy()
                        values[start:start+len(delta)]=delta
                        targets.append({'POSITION':pack.attr(values,'VEC3',morph=True)})
        if a12:
            from .native_f.live import install as install_a12
            install_a12(pack,ref,native_rest,maps,sets,names,meta,context)
        for m in pack.doc['meshes']:
            m.setdefault('extras',{})['targetNames']=names
            m['weights']=[0]*len(names)
            for p in m['primitives']:
                extra,targets=sets[p['attributes']['POSITION']]
                p['attributes'].update(extra)
                p['targets']=targets
        pack.doc.setdefault('extras',{})['gnm']=meta
        pack.save(dst)

if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
