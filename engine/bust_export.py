"""Build a portable skinned copy. No overwrite of native projects or editing buffers."""
from pathlib import Path
import copy
import numpy as np
if __package__:
 from . import rig, bust_topology as bt, bust_refit
else:
 import rig, bust_topology as bt, bust_refit

def attr(pack,i):
 a=pack.doc['accessors'][i];v=pack.doc['bufferViews'][a['bufferView']]
 n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
 if v.get('byteStride'):raise ValueError('interleaved buffer')
 return np.frombuffer(pack.data,{5123:'<u2',5125:'<u4',5126:'<f4',5121:'u1'}[a['componentType']],a['count']*n,offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(-1,n).copy()

def build(folder,dest):
 m=bt.asset();src=rig.Pack(folder/'model.glb')
 with np.load(bt.BODY,allow_pickle=False) as ref:
  groups=dict(zip(ref['vertex_group_names'],ref['vertex_groups']>.5))
  v,maps=rig.correspondence(src,'body',ref,groups)
  tris=ref['triangles'].astype(int)
  height=np.ptp(v[:,1]);top=v[:,1].max()
  native=(v.astype(float)-[0,top,0])*[1,-1,1]*1000/height
  pit=bt.regions(native,groups)[0][bt.PARTS.index('axilla')]
  joints=ref['joint_names'].tolist()
  shoulder=ref['skinning_weights'][[joints.index(s+'_shoulder') for s in ('left','right')]].sum(0)
  guard=(pit>=.5)&((shoulder>.33)|(ref['template_vertex_positions'][:,2]<.105))
  if guard[m['old']].any():raise ValueError('protected axilla overlaps patch')
  base=bt.restore(m,v,ref["template_vertex_positions"])
  q=bt.target.estimate(folder)
  # Generate the reference cap from this input. No cached demo geometry.
  old=bt.asset(anchor=True)
  old_base=bt.restore(old,v,ref["template_vertex_positions"])
  obs=bt.target.read_views(folder)[0]
  trial=bt.solve(old,old_base,q)
  fixed=bt.refine_profiles(old,old_base,trial,obs,q)
  source=bust_refit.transfer(m,fixed)
  p=bust_refit.adjust(m,source,q,obs)
  faces=m['patch']
  n0=bt.orient(base,faces);n1=bt.orient(p,faces)
  if not np.isfinite(p).all() or np.any((n0*n1).sum(1)<=0):raise ValueError('invalid patch')
  bt.guard_intersections(p,m)
  final=((p*[1,-1,1])*height/1000+[0,top,0]).astype('<f4')
  final[m['outside']]=v[m['outside']]
  # Store no GNM identity or private authoring blocks in the portable file.
  _,skin,_=rig.skeleton(src,ref,v,'body')
  inherited=bt.weights(m,skin)
  doc=src.doc;pr=doc['meshes'][0]['primitives'];a=pr[0]['attributes']
  if len(maps)!=1 or any(u['attributes']!=a for u in pr):raise ValueError('unsupported body layout')
  remap=maps[a['POSITION']]
  if len(np.unique(remap[np.isin(remap,m['old'])]))!=len(m['old']):raise ValueError('missing patch')
  # All UV copies outside the patch retain their original GLB slots.
  gl=np.full(len(p),-1,dtype=int);gl[remap]=np.arange(len(remap));gl[len(v):]=len(remap)+np.arange(len(p)-len(v))
  if np.sum(np.isin(remap,np.r_[m['old'],m['boundary']]))!=len(m['old'])+len(m['boundary']):raise ValueError('UV seam in patch')
  if np.any(gl<0):raise ValueError('missing index')
  native_ids=np.r_[remap,np.arange(len(v),len(p))]
  first=attr(src,pr[0]['indices']).reshape(-1,3)
  # Native triangles are grouped by material. Retain all original primitive orders.
  keep=~np.isin(remap[first],m['old']).any(1)
  lookup=np.full(len(v),False);lookup[np.r_[m['old'],m['boundary']]]=True
  patch_occ=np.flatnonzero(lookup[remap[first]].all(1))
  cut={tuple(f) for f in tris[m['cut']]}
  keep[patch_occ]=[tuple(t) not in cut for t in remap[first[patch_occ]]]
  if (~keep).sum()!=len(cut):raise ValueError('patch topology mismatch')
  joined=np.vstack([first[keep],gl[faces]])
  pos=final[native_ids];norm=np.zeros_like(final)
  area=bt.orient(final,m['tri'])
  for i in range(3):np.add.at(norm,m['tri'][:,i],area)
  norm/=np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1.e-12)
  outn=norm[native_ids];preserve=~np.isin(remap,np.r_[m['old'],m['boundary']])
  outn[:len(remap)][preserve]=attr(src,a['NORMAL'])[preserve]
  uv=bt.inherit(m,attr(src,a['TEXCOORD_0'])[gl[:len(v)]])[native_ids]
  uv[:len(remap)][preserve]=attr(src,a['TEXCOORD_0'])[preserve]
  packet=copy.copy(src);packet.doc=copy.deepcopy(doc);packet.data=bytearray()
  result=packet.doc
  result['bufferViews']=[];result['accessors']=[];result.pop('extras',None)
  for image in result['images']:
   view=doc['bufferViews'][image['bufferView']];i=view.get('byteOffset',0)
   image['bufferView']=packet.block(np.frombuffer(src.data,dtype='u1',count=view['byteLength'],offset=i))
  for s in result['skins']:
   s['inverseBindMatrices']=packet.attr(attr(src,s['inverseBindMatrices']),'MAT4',vertex=False)
  attrs=dict(POSITION=packet.attr(pos,'VEC3'),NORMAL=packet.attr(outn,'VEC3'),TEXCOORD_0=packet.attr(uv,'VEC2'))
  result['accessors'][attrs['POSITION']].update(min=pos.min(0).tolist(),max=pos.max(0).tolist())
  weights=inherited[native_ids]
  order=np.argsort(-weights,axis=1,kind='stable')
  for j in range(0,int(np.max((weights>0).sum(1))),4):
   ji=order[:,j:j+4];values=np.take_along_axis(weights,ji,axis=1)
   attrs['JOINTS_'+str(j//4)]=packet.attr(np.where(values>0,ji,0).astype('<u2'),'VEC4',5123)
   attrs['WEIGHTS_'+str(j//4)]=packet.attr(values.astype('<f4'),'VEC4')
  for i,prim in enumerate(result['meshes'][0]['primitives']):
   prim['attributes']=attrs
   ix=joined if not i else attr(src,prim['indices'])
   prim['indices']=packet.attr(ix.astype('<u4').ravel(),'SCALAR',5125,vertex=False)
   result['bufferViews'][-1]['target']=34963
  result['extras']={'tensoraBustTopology':dict(version=int(m["version"]),fitVersion=4,bridgeShape=list(m["bridge"].shape),quadIndices=gl[m["quads"]].tolist(),viewRoles="front-span/profile-depth/oblique-curvature",nativeCount=len(p),sourceCount=len(v),mode='portable-skin',sourceHash=str(m['source']))}
  packet.save(dest)
  return dict(count=len(p),renderCount=len(native_ids),joints=len(weights[0]),fit=q.tolist(),boundary=len(m['boundary']))
