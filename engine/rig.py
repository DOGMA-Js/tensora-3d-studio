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

def skeleton(pack,ref,vertices,mode,groups=None):
    if __package__:
        from . import cervical_rig
    else:
        import cervical_rig
    doc=pack.doc
    weights=ref['skinning_weights']
    joints=ref['template_joint_positions']
    template=ref['template_vertex_positions']
    parents=ref['joint_parent_indices']
    jnames_ctrl=ref['joint_names'].tolist()
    names=list(jnames_ctrl)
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
    # Build anatomical cervical biomechanics (C7-T1 & C0-C1/C1-C2 pivots, 3 cervical helper joints,
    # geodesic skinning weights, DQS blend mask, and 12 pose-space RBF cervical correctives).
    cerv_sys=None
    if groups is not None and 'neck' in jnames_ctrl and 'head' in jnames_ctrl:
        cerv_sys=cervical_rig.build_cervical_rig_system(
            vertices, ref['triangles'], groups, jnames_ctrl, centers, skin, mode
        )
        anat_c=cerv_sys['anatomy']
        centers[anat_c.neck_joint_idx]=cerv_sys['c7_pivot_m']
        centers[anat_c.head_joint_idx]=cerv_sys['c1_pivot_m']
        skin=cerv_sys['skin_weights']
        h_names=[s[0] for s in cervical_rig.CERVICAL_HELPER_SPECS]
        h_tw=[s[2] for s in cervical_rig.CERVICAL_HELPER_SPECS]
        names=names+h_names
        control=np.concatenate([control, np.full(3, anat_c.neck_joint_idx, dtype=control.dtype)])
        driver=np.concatenate([driver, np.full(3, anat_c.head_joint_idx, dtype=driver.dtype)])
        frac=np.concatenate([frac, np.asarray(h_tw, dtype=frac.dtype)])
    require(np.isfinite(centers).all())
    orientations=rotations@ref['bone_aligned_template_joint_orientations']
    if cerv_sys is not None:
        jointpos=np.vstack([centers[control[:-3]], cerv_sys['helper_pivots_m']])
    else:
        jointpos=centers[control]
    par=[int(p) for p in parents]+control[count:].tolist()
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
    if cerv_sys is not None:
        anat_c=cerv_sys['anatomy']
        c_priv=[]
        dqs_bv=pack.block(anat_c.dqs_blend_mask.astype('<f4'))
        c_priv.append(dqs_bv)
        corr_bvs=[]
        for cname in cerv_sys['corrective_names']:
            dv=cerv_sys['corrective_deltas_m'][cname]
            nz=np.flatnonzero(np.any(dv!=0,axis=1))
            if not len(nz):
                nz=np.array([0],dtype=np.int32)
            idx_bv=pack.block(nz.astype('<u2'))
            val_bv=pack.block(dv[nz].astype('<f4'))
            c_priv.extend([idx_bv,val_bv])
            corr_bvs.append({'name':cname,'indices':idx_bv,'values':val_bv,'count':int(len(nz))})
        meta['cervical']={
            'neckJoint':anat_c.neck_joint_idx,
            'headJoint':anat_c.head_joint_idx,
            'helperIndices':cerv_sys['helper_joint_indices'],
            'helperPivots':cerv_sys['helper_pivots_m'].tolist(),
            'twistFractions':[s[2] for s in cervical_rig.CERVICAL_HELPER_SPECS],
            'swingFractions':[s[3] for s in cervical_rig.CERVICAL_HELPER_SPECS],
            'limitsDeg':cerv_sys['limits_deg'],
            'dqsMask':dqs_bv,
            'correctives':corr_bvs,
        }
        meta['cervicalPrivateViews']=c_priv
    return meta,skin,rotations,cerv_sys

def build(src,dst,mode,*,include_cervical_morphs=False,include_oral_morphs=False):
    require(mode in ('face','body'))
    src=Path(src)
    dst=Path(dst)
    pack=Pack(src)
    with np.load(MODELS/('gnm_'+('head' if mode=='face' else mode)+'.npz'),allow_pickle=False) as ref:
        group_names=ref['vertex_group_names'].tolist()
        group=ref['vertex_groups'].astype('<f4')
        g=dict(zip(group_names,group>.5))
        full,maps=correspondence(pack,mode,ref,g)
        meta,skin,rot,cerv_sys=skeleton(pack,ref,full,mode,groups=g)
        oral_sys=None
        if mode=='face':
            if __package__:
                from . import oral_speech
            else:
                import oral_speech
            oral_sys=oral_speech.build_oral_speech_system(full)
            o_priv=[]
            o_entries=[]
            for oname in oral_sys['oral_morph_names']:
                dv=oral_sys['oral_morph_deltas_m'][oname]
                nz=np.flatnonzero(np.any(dv!=0,axis=1))
                if not len(nz):
                    nz=np.array([0],dtype=np.int32)
                idx_bv=pack.block(nz.astype('<u2'))
                val_bv=pack.block(dv[nz].astype('<f4'))
                o_priv.extend([idx_bv,val_bv])
                o_entries.append({'name':oname,'indices':idx_bv,'values':val_bv,'count':int(len(nz))})
            meta['oral']={
                'visemes':list(oral_speech.VISEME_NAMES),
                'tmjPivot':oral_sys['anatomy'].tmj_pivot_m.tolist(),
                'audit':oral_sys['audit'],
                'targets':o_entries,
            }
            meta['oralPrivateViews']=o_priv
        expr=ref['expression_names'].tolist()
        names=expr+ref['identity_names'].tolist()
        cervical_export_names=[]
        cervical_export_deltas=[]
        oral_export_names=[]
        oral_export_deltas=[]
        if include_cervical_morphs and cerv_sys is not None:
            cervical_export_names=list(cerv_sys['corrective_names'])
            cervical_export_deltas=[cerv_sys['corrective_deltas_m'][cn].astype('<f4') for cn in cervical_export_names]
        if include_oral_morphs and oral_sys is not None:
            oral_export_names=list(oral_sys['oral_morph_names'])
            oral_export_deltas=[oral_sys['oral_morph_deltas_m'][on].astype('<f4') for on in oral_export_names]
        if cervical_export_names:
            meta['cervicalTargetStart']=len(names)
            meta['cervicalTargetNames']=list(cervical_export_names)
            names=names+cervical_export_names
        if oral_export_names:
            meta['oralTargetStart']=len(names)
            meta['oralTargetNames']=list(oral_export_names)
            names=names+oral_export_names
        require(len(set(names))==len(names))
        meta.update(groupNames=group_names,groups=pack.block(group),nativeCount=len(full),expressionCount=len(expr),
                    parts=ref['mesh_component_names'].tolist(),maps={})
        sets={}
        for key,remap in maps.items():
            meta['maps'][key]=pack.block(remap.astype('<u2'))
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
        pivot_delta=fitted-np.einsum('jab,ijb->ija',rot,raw)
        blend=ref['skinning_weights'].T
        for field in ('expression_basis','vertex_identity_basis'):
            for row,v in enumerate(ref[field]):
                if field=='vertex_identity_basis' and mode=='body':
                    v=np.einsum('nij,nj->ni',pose,v)+np.einsum('nj,jk->nk',blend,pivot_delta[row])
                for key,remap in maps.items():
                    ai=pack.attr(v[remap].astype('<f4'),'VEC3',morph=True)
                    sets[key][1].append({'POSITION':ai})
        for cv in cervical_export_deltas:
            for key,remap in maps.items():
                ai=pack.attr(cv[remap].astype('<f4'),'VEC3',morph=True)
                sets[key][1].append({'POSITION':ai})
        for ov in oral_export_deltas:
            for key,remap in maps.items():
                ai=pack.attr(ov[remap].astype('<f4'),'VEC3',morph=True)
                sets[key][1].append({'POSITION':ai})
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
