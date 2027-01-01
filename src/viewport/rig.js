import {createPoseDriver} from './pose-driver.js';
import {rigInteractions} from './rig-tools.js';
import * as T from 'three';
import {createHeelShoes} from './heel-shoes.js';
// Decode only active morph deltas. Allocating all 735 targets on the GPU would exceed
// the WebGL texture array limit on many devices.
// Rebuild smooth normals in native GNM topology, not the UV-split render mesh.
function updateRigNormals(items,count){
 const native=new Float32Array(count*3);
 for(const {pack,index} of items){
  const ids=pack.ids,xyz=pack.xyz,tri=index.array;
  for(let j=0;j<tri.length;j+=3){
   const a=tri[j]*3,b=tri[j+1]*3,c=tri[j+2]*3;
   const ux=xyz[b]-xyz[a],uy=xyz[b+1]-xyz[a+1],uz=xyz[b+2]-xyz[a+2];
   const vx=xyz[c]-xyz[a],vy=xyz[c+1]-xyz[a+1],vz=xyz[c+2]-xyz[a+2];
   const x=uy*vz-uz*vy,y=uz*vx-ux*vz,z=ux*vy-uy*vx;
   for(let k=j;k<j+3;k++){
    const t=ids[tri[k]]*3;
    native[t]+=x;native[t+1]+=y;native[t+2]+=z;
   }
  }
 }
 for(let i=0;i<native.length;i+=3){
  const len=Math.hypot(native[i],native[i+1],native[i+2]);
  if(len>1e-20){native[i]/=len;native[i+1]/=len;native[i+2]/=len}
 }
 for(const {g,pack} of items){
  const normals=g.attributes.normal.array;
  for(let i=0;i<pack.ids.length;i++){
   const j=pack.ids[i]*3,k=i*3;
   // Degenerate or isolated vertex: retain skinned finite source normal.
   if(native[j]||native[j+1]||native[j+2]){
    normals[k]=native[j];normals[k+1]=native[j+1];normals[k+2]=native[j+2];
   }
  }
  g.attributes.normal.needsUpdate=true;
 }
}
function rigData(data){
 const size=new DataView(data).getUint32(12,true);
 const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,size)));
 const block=(i,C=Float32Array)=>{const v=doc.bufferViews[i];return new C(data,28+size+(v.byteOffset||0),v.byteLength/C.BYTES_PER_ELEMENT)};
 return {doc,block};
}
export function attachRig(model,data,camera,canvas,schedule,onPick,frame){
 const {doc,block}=rigData(data);
 const m=doc.extras.gnm, n=m.nativeCount, count=m.controlCount;
 const attr=(i,C)=>block(doc.accessors[i].bufferView,C);
 const joints=doc.skins[0].joints.map(i=>doc.nodes[i]), names=m.poseChannels??doc.meshes[0].extras.targetNames.slice(0,m.adaptive?.a12?.start);
 const angles=Array.from({length:count},()=>[0,0,0]),weights=Array(names.length).fill(0);
 const ctrl=block(m.controlWeights),groups=block(m.groups),dom=new Uint8Array(n);
 for(let k=1;k<count;k++)for(let i=0;i<n;i++)if(ctrl[k*n+i]>ctrl[dom[i]*n+i])dom[i]=k;
 const ranges=model.body?{torso:[0,3],neck:[4,4],right_arm:[8,10],right_palm:[11,31],left_arm:[32,34],left_palm:[35,55],right_leg:[56,57],right_foot:[58,59],left_leg:[60,61],left_foot:[62,63]}:{neck:[0,0],head:[1,3]};
 const has=(key,i)=>{
  const r=ranges[key];if(r)return dom[i]>=r[0]&&dom[i]<=r[1];
  if(key==='mouth')return ['upper_lip','lower_lip','teeth','tongue','mouth_sock','gums'].some(k=>has(k,i));
  return groups[m.groupNames.indexOf(key)*n+i]>.001;
 };
 const parts=[...new Set(['head','neck','eyes','left_eye','right_eye','nose_region','ears','mouth','upper_lip','lower_lip','teeth','tongue',...Object.keys(ranges),...m.groupNames])];
 const skinItems=model.items.filter(item=>!item.hair);
 const prims=doc.meshes.flatMap(x=>x.primitives),packs=new Map(),items=[];
 if(prims.length!==skinItems.length)throw Error('모델이 변경되었습니다.');
 skinItems.forEach(({mesh,positionId},i)=>{
  const g=mesh.geometry,p=prims[i],a=p.attributes,key=a.POSITION;
  if(!packs.has(key)){
   const ids=block(m.maps[key],Uint16Array);
   const slots=[0,1].filter(k=>a['JOINTS_'+k]!=null).map(k=>[attr(a['JOINTS_'+k],Uint8Array),attr(a['WEIGHTS_'+k])]);
   packs.set(key,{ids,slots,positionId,base:g.attributes.position.array.slice(),norm:g.attributes.normal.array.slice(),targets:p.targets,
    color:new T.BufferAttribute(new Float32Array(ids.length),1),geoms:new Set()});
  }
  const pack=packs.get(key);
  if(pack.ids.length!==g.attributes.position.count)throw Error('정점 순서가 일치하지 않습니다.');
  pack.geoms.add(g);items.push({mesh,g,pack,index:g.index});
 });
 // Late morph data only fills the channel bank. Never rebind the current
 // mesh, replace its painted material, or reset edits made while loading.
 let morphs=m.poseChannels?null:{doc,block};
 function installMorphs(buffer){
  const next=rigData(buffer),meta=next.doc.extras.gnm,source=next.doc.meshes.flatMap(x=>x.primitives);
  if(meta.poseChannels||meta.nativeCount!==n||meta.controlCount!==count||meta.adaptive?.version!==m.adaptive?.version||
     JSON.stringify(meta.centers)!==JSON.stringify(m.centers)||source.length!==prims.length||
     JSON.stringify(next.doc.meshes[0].extras.targetNames)!==JSON.stringify(names)||
     !source.every((p,i)=>p.attributes.POSITION===prims[i].attributes.POSITION&&
       p.targets?.length===names.length&&p.targets.every(a=>next.doc.accessors[a.POSITION]?.count===items[i].pack.ids.length)))
    throw Error('모델이 변경되었습니다.');
  source.forEach((p,i)=>{items[i].pack.targets=p.targets});
  morphs=next;
 }
 for(const {g,pack} of items)g.setAttribute('rigHighlight',pack.color);
 const scene=model.root.children[0],lines=new T.BufferGeometry(),dots=new T.BufferGeometry();
 let shoes;
 const sticks=new T.LineSegments(lines,new T.LineBasicMaterial({color:0x0586b5,depthTest:false,transparent:true,depthWrite:false}));
 const pivots=new T.Points(dots,new T.PointsMaterial({size:5,color:0x054362,depthTest:false,transparent:true,depthWrite:false}));
 for(const [i,o] of [sticks,pivots].entries()){o.visible=false;o.frustumCulled=false;o.renderOrder=10+i;scene.add(o)}
 let displayBones=false;const bones=(v)=>{displayBones=v;sticks.visible=pivots.visible=v&&!solo;if(!sticks.visible)tools.hide();schedule()};
 const solver=createPoseDriver({m,block,angles,weights,packs,dom,model,lines,dots});
 const {baseBind,adaptive,a13}=solver;
 if(model.body)model.wardrobe?.bindRig(m);
 // Preserve the 64-channel pose contract. Helpers are selectable skin
 // influences; their real rotation inputs come from the fitted rig.
 const boneMap=adaptive?joints.map(({name},i)=>{
  const driver=i<count?i:i<88?m.driver[i]:m.adaptive.helpers[i-88].driver;
  if(!Number.isInteger(driver)||!angles[driver])throw Error('Invalid rig driver '+i);
  return {name,driver};
 }):null;
 if(boneMap){
  const weighted=new Set();
  for(const p of packs.values())for(const [ids,w] of p.slots)
   for(let j=0;j<ids.length;j++)if(w[j]>.001)weighted.add(ids[j]);
  boneMap.forEach((b,i)=>{
   let area=i;
   while(area>=0&&!weighted.has(area))area=m.parents[area];
   b.area=area;
  });
 }
 let extendedPicking=false;
 let selected='',solo=false;
 const chest=m.control.indexOf(3);
 const manualWeights=weights;
 function deform(pose){
  const {mats,a12}=solver.evaluate(pose);
  const weights=a12?[...manualWeights,...a12]:manualWeights;
  model.lumiPose={mats,heels:!!pose?.heelCm,stride:pose?.stride};
  model.atelierHead=mats[model.body?5:1];
  for(const item of model.items)if(item.hair){
   item.mesh.matrixAutoUpdate=false;item.mesh.matrix.fromArray(model.atelierHead);
   item.mesh.matrixWorldNeedsUpdate=true;
  }
  // Apply the sparse rest-space deformation before skinning. Never feed
  // posed coordinates back into the bind mesh or the next simulation step.
  const soft=pose?.drive?.(mats[chest]);
  const morphing=weights.some(Boolean);
  for(const p of packs.values()){
   let base=morphing||a13?.active?p.base.slice():p.base,normal=p.norm;
   if(soft&&p.positionId===soft.positionId){
    base=(p.flex??=p.base.slice());
    base.set(p.base);
    normal=p.flexNormals??=p.norm.slice();
    for(let j=0;j<soft.ids.length;j++){
     const i=3*soft.ids[j],k=3*j;
     for(let a=0;a<3;a++){
      base[i+a]=p.base[i+a]+soft.delta[k+a];
      normal[i+a]=soft.normals[k+a];
     }
    }
   }
   const xyz=p.xyz??=new Float32Array(base.length),out=p.outputNormals??=new Float32Array(normal.length);
   xyz.fill(0);out.fill(0);
   weights.forEach((v,i)=>{
    if(!v)return;
    const a=morphs.doc.accessors[p.targets[i].POSITION],s=a.sparse;
    if(s){
     const ids=morphs.block(s.indices.bufferView,Uint16Array),values=morphs.block(s.values.bufferView);
     for(let k=0;k<ids.length;k++)for(let j=0;j<3;j++)base[ids[k]*3+j]+=v*values[k*3+j];
    }else{const values=morphs.block(a.bufferView);for(let j=0;j<base.length;j++)base[j]+=v*values[j]}
   });
   if(a13?.active)a13.add(p,base);
   for(const [ji,wt] of p.slots)for(let j=0;j<ji.length;j++){
    const v=wt[j];if(!v)continue;
    const b=mats[ji[j]],i=(j>>2)*3;
    for(let k=0;k<3;k++){
     xyz[i+k]+=v*(base[i]*b[k]+base[i+1]*b[k+4]+base[i+2]*b[k+8]+b[k+12]);
     out[i+k]+=v*(normal[i]*b[k]+normal[i+1]*b[k+4]+normal[i+2]*b[k+8]);
    }
   }
   for(const g of p.geoms){
    const a=g.attributes;
    a.position.array.set(xyz);a.normal.array.set(out);a.position.needsUpdate=a.normal.needsUpdate=true;
    g.boundingSphere=g.boundingBox=null;
   }
  }
  if(weights.some(Boolean)||a13?.active)updateRigNormals(items,n);
  if(pose?.heelCm&&pose.soles){
   shoes??=createHeelShoes(scene,baseBind,packs,dom);
   shoes.update(pose);
  }else shoes?.hide();
  schedule();
 }
 // Clip quaternions are relative to the GNM template. A fitted character
 // can have a different resting arm/leg angle. Rotate each segment in its
 // parent's corrected frame without modifying joint lengths or saved angles.
 function bodyPlayer(reference,drive){return solver.player(reference,drive,deform)}
 function select(key='',only=false){
  const bone=boneMap&&key.startsWith('bone:')?Number(key.slice(5)):-1;
  if(bone>=0&&!boneMap[bone])return;
  const area=bone>=0?boneMap[bone].area:-1;
  selected=key;solo=only&&!!key;model.atelierSolo=solo?key:'';bones(displayBones);
  for(const p of packs.values()){
   if(bone>=0){
    p.color.array.fill(0);
    for(const [ids,w] of p.slots)for(let j=0;j<ids.length;j++)
     if(ids[j]===area&&w[j]>.001)p.color.array[j>>2]=1;
    p.boneMask=p.color.array.slice();
   }else{
    p.boneMask=null;
    for(let j=0;j<p.ids.length;j++)p.color.array[j]=key&&has(key,p.ids[j])?1:0;
   }
   p.color.needsUpdate=true;
  }
  if(bone>=0&&![...packs.values()].some(p=>p.boneMask.includes(1))){
   solo=false;model.atelierSolo='';bones(displayBones);
  }
  for(const {g,index,pack} of items){
   if(!solo){g.setIndex(index);g.setDrawRange(0,Infinity);continue}
   const a=index.array,c=pack.color.array,out=[];
   for(let j=0;j<a.length;j+=3)if(c[a[j]]+c[a[j+1]]+c[a[j+2]]>=2)out.push(a[j],a[j+1],a[j+2]);
   if(!g.userData.rigIndex)g.userData.rigIndex=new T.BufferAttribute(new a.constructor(a.length),1);
   const scratch=g.userData.rigIndex;scratch.array.set(out);scratch.needsUpdate=true;
   g.setIndex(scratch);g.setDrawRange(0,out.length);
  }
  if(solo)for(const p of packs.values()){p.color.array.fill(0);p.color.needsUpdate=true}
  schedule();
 }
 function focus(){
  const box=new T.Box3(),point=new T.Vector3();
  for(const p of packs.values()){
   const a=p.geoms.values().next().value.attributes.position;
   for(let i=0;i<p.ids.length;i++)if(p.boneMask?p.boneMask[i]:!selected||has(selected,p.ids[i]))box.expandByPoint(point.fromBufferAttribute(a,i));
  }
  if(!box.isEmpty())frame(box.getBoundingSphere(new T.Sphere()));
 }
 function meshPick(e){
  const r=canvas.getBoundingClientRect(),cast=new T.Raycaster();
  cast.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);
  const hit=cast.intersectObjects(items.map(t=>t.mesh).filter(x=>x.visible),false)[0];
  if(!hit)return;
  const idx=items.find(t=>t.mesh===hit.object).pack.ids[hit.face.a],joint=dom[idx];
  const key=['left_eye','right_eye','upper_lip','lower_lip','tongue','teeth','ears','nose_region','chin_region','mouth','head'].find(k=>has(k,idx))||
   Object.keys(ranges).find(k=>has(k,idx))||'skin';
  onPick(key,joint);
 }
 function selectControl(index,editor){
  if(extendedPicking)return onPick('bone:'+index,boneMap[index].driver,editor);
  const key=({5:'head',6:'left_eye',7:'right_eye'})[index]||
   Object.keys(ranges).find(k=>index>=ranges[k][0]&&index<=ranges[k][1])||'skin';
  onPick(key,index,editor);
 }
 solver.evaluate();
 const tools=rigInteractions({drivers:boneMap?.map(b=>b.driver),nativeShoulder:!!m.adaptive?.a12?.controls,a13:a13?.state,canvas,camera,scene,dots,parents:m.parents,angles,adaptive:!!adaptive,
  visible:()=>pivots.visible,meshPick,select:selectControl,deform,schedule});
 function configureTools(flags,ui){
  const extended=tools.configure(flags,ui);
  extendedPicking=extended;
  const material=pivots.material;
  if(extended===material.vertexColors)return;
  if(extended&&!dots.attributes.color){
   const colors=new Float32Array(joints.length*3);
   joints.forEach((_,i)=>new T.Color(i<count?0x007da5:0x929ba0).toArray(colors,3*i));
   dots.setAttribute('color',new T.BufferAttribute(colors,3));
   // A corrective can sit exactly on its driver. Draw editable points last
   // without reordering the position array used for projection and picking.
   dots.setIndex(joints.map((_,i)=>(i+count)%joints.length));
  }
  material.vertexColors=extended;
  material.color.setHex(extended?0xffffff:0x054362);
  material.size=extended?7:5;material.needsUpdate=true;
 }
 return {boneMap,a13:a13?.state,setA13:a13?.set,tools,configureTools,parts,names,adaptive:m.adaptive?.version,a12:m.adaptive?.a12?.profile,joints:joints.slice(0,count).map(x=>x.name),jointCount:joints.length,exprCount:m.expressionCount,angles,weights,select,focus,bones,deform,bodyPlayer,
  get jointsOnly(){return !morphs},installMorphs,
  state:()=>solver.state(),dispose(){
   for(const item of model.items)if(item.hair){
    item.mesh.matrix.identity();item.mesh.matrixAutoUpdate=true;item.mesh.matrixWorldNeedsUpdate=true;
   }
   model.motionOrigin=null;model.lumiPose=null;model.atelierHead=null;tools.hide();select();
   for(const p of packs.values())for(const g of p.geoms){
    g.attributes.position.array.set(p.base);g.attributes.normal.array.set(p.norm);g.attributes.position.needsUpdate=g.attributes.normal.needsUpdate=true;
    g.boundingSphere=g.boundingBox=null;
   }
   shoes?.dispose();shoes=null;
   for(const o of [sticks,pivots]){scene.remove(o);o.geometry.dispose();o.material.dispose()}
  }};
}
