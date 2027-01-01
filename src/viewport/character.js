// Portable GLB writer. Read the local Studio rig but only copy standard glTF
// references. Private native maps, fitting data and joint regressors stay local.
import * as T from 'three';
import {bakeA13} from './a13-export.js';
import {createPoseDriver} from './pose-driver.js';
import {createHeelShoes} from './heel-shoes.js';
import {credits} from './character-credits.js';
import {exportHair} from './strand-export.js';

const requireOK=(v,what)=>{if(!v)throw Error('Character GLB · '+what)};
const dimension={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16};
const arrays={5121:Uint8Array,5123:Uint16Array,5125:Uint32Array,5126:Float32Array};
const round=n=>(n+3)&~3;
const ident=[0,0,0,1];

function correctiveWeights(values,count){
 requireOK(values?.length===count&&values.every(Number.isFinite),'A12 weights');
 return values;
}

function loadSource(buffer,snapshot,wardrobe){
 const h=new DataView(buffer);
 requireOK(h.getUint32(0,true)===0x46546c67&&h.getUint32(8,true)===buffer.byteLength,'header');
 const n=h.getUint32(12,true),doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,n)));
 const m=doc.extras.gnm,skin=doc.skins[0],list=doc.meshes.flatMap(x=>x.primitives);
 requireOK(((m.mode==='body'&&m.controlCount===64)||(m.mode==='face'&&m.controlCount===4))&&!m.poseChannels&&list.length,'full body');
 const views=doc.bufferViews;
 function block(i,C=Float32Array){
  const v=views[i];requireOK(v&&v.buffer===0&&!v.byteStride,'buffer view');
  return new C(buffer,28+n+(v.byteOffset||0),v.byteLength/C.BYTES_PER_ELEMENT);
 }
 const attr=i=>block(doc.accessors[i].bufferView,arrays[doc.accessors[i].componentType]);
 const packs=new Map(),dom=new Uint8Array(m.nativeCount),ctrl=block(m.controlWeights);
 for(let k=1;k<64;k++)for(let i=0;i<dom.length;i++)if(ctrl[k*dom.length+i]>ctrl[dom[i]*dom.length+i])dom[i]=k;
 for(const p of list){
  const a=p.attributes,key=a.POSITION;
  if(!packs.has(key)){
   const slots=[0,1].filter(k=>a['JOINTS_'+k]!=null).map(k=>[attr(a['JOINTS_'+k]),attr(a['WEIGHTS_'+k])]);
   packs.set(key,{base:attr(key),ids:block(m.maps[key],Uint16Array),slots});
  }
 }
 const a12=m.adaptive?.a12,sourceWeights=doc.meshes[0].weights;
 const bodyNode=doc.nodes.findIndex(node=>node.mesh===0);
 if(a12)requireOK(Number.isInteger(a12.start)&&a12.start>=0&&Number.isInteger(a12.count)&&a12.count>0&&
  a12.start+a12.count===sourceWeights.length&&bodyNode>=0,'A12 targets');
 const baseCount=a12?a12.start:sourceWeights.length;
 const weights=snapshot?.weights?.slice()??sourceWeights.slice(0,baseCount);
 const angles=snapshot?.angles?.map(v=>v.slice())??Array.from({length:m.controlCount},()=>[0,0,0]);
 requireOK(weights.length===baseCount&&weights.every(Number.isFinite)&&angles.length===m.controlCount,'pose');
 const worn=wardrobe?.garmentData(m);
 const feet=[];
 if(worn?.feet){
  for(const [i,indices] of worn.feet.entries()){
   if(!indices.length)continue;
   const prim=list[i],a=prim.attributes;
   const p=packs.get(a.POSITION);
   const uv=attr(a.TEXCOORD_0);
   requireOK(indices.every(j=>j<p.ids.length),'foot mapping');
   const touched=new Set(indices);
   for(const j of touched)(p.footIDs??=new Set()).add(j);
   feet.push({p,indices,uv,material:prim.material});
  }
 }
 const solver=createPoseDriver({m,block,weights,angles,packs,dom,model:{wardrobe:worn}});
 if(snapshot?.a13)solver.a13?.set(snapshot.a13);
 const initial=solver.evaluate();
 for(const mesh of doc.meshes)mesh.weights=weights.slice();
 if(a12)doc.meshes[0].weights=[...weights,...correctiveWeights(initial.a12,a12.count)];
 for(const [j,node] of skin.joints.entries()){
  doc.nodes[node].rotation=initial.rotation[j];
  doc.nodes[node].translation=initial.translation[j];
 }
 // Rest pivots follow identity channels just like the interactive pose solver.
 const ibm=new Float32Array(16*skin.joints.length);
 for(let j=0;j<skin.joints.length;j++){
  const v=initial.pivots[m.control[j]],k=16*j;
  ibm[k]=ibm[k+5]=ibm[k+10]=ibm[k+15]=1;
  ibm[k+12]=-v.x;ibm[k+13]=-v.y;ibm[k+14]=-v.z;
 }
 const oldBind=doc.accessors[skin.inverseBindMatrices].bufferView;
 const refs=[...(doc.images||[])];
 for(const a of doc.accessors){
  if(a.bufferView!=null)refs.push(a);
  if(a.sparse)refs.push(a.sparse.indices,a.sparse.values);
 }
 const keep=new Set(refs.map(v=>v.bufferView)),remap=new Map();
 for(const i of [...Object.values(m.maps),m.controlWeights,m.groups,m.jointIdentity,m.fittedJointIdentity,m.skeletalPcaMapping,m.poseCorrectives]){
  if(i!=null)requireOK(!keep.has(i),'private buffer');
 }
 delete doc.extras;
 doc.bufferViews=[];doc.animations=[];
 doc.asset={version:'2.0',generator:'TENSORA 3D Studio 1.2',extras:{
   rig:m.adaptive?'TENSORA Rig '+m.adaptive.version:m.mode==='face'?'GNM Head v4':'GNM Body v4',credits,
   controls:m.controlCount,bones:skin.joints.length,expressions:m.expressionCount,wardrobe:worn?.worn||null}};
 const chunks=[];let size=0;
 function push(array,target){
  const row={buffer:0,byteOffset:size,byteLength:array.byteLength};
  if(target)row.target=target;
  chunks.push(array);size+=array.byteLength;
  if(size%4){const pad=round(size)-size;chunks.push(new Uint8Array(pad));size+=pad}
  return doc.bufferViews.push(row)-1;
 }
 for(let i=0;i<views.length;i++)if(keep.has(i)){
  const v=views[i],bytes=i===oldBind?ibm:block(i,Uint8Array);
  requireOK(bytes.byteLength===v.byteLength,'bind size');remap.set(i,push(bytes,v.target));
 }
 for(const r of refs){requireOK(remap.has(r.bufferView),'dangling view');r.bufferView=remap.get(r.bufferView)}
 function add(array,type,target=34962,bounds=false){
  const componentType=array instanceof Uint32Array?5125:array instanceof Uint16Array?5123:array instanceof Uint8Array?5121:5126;
  const row={bufferView:push(array,target),componentType,count:array.length/dimension[type],type};
  requireOK(row.count>0&&Number.isInteger(row.count),'array count');
  if(bounds){
   const dim=dimension[type],min=Array(dim).fill(Infinity),max=Array(dim).fill(-Infinity);
   for(let i=0;i<array.length;i++){
    const c=i%dim;min[c]=Math.min(min[c],array[i]);max[c]=Math.max(max[c],array[i]);
   }
   requireOK(min.every(Number.isFinite)&&max.every(Number.isFinite),'positions');
   row.min=min;row.max=max;
  }
  return doc.accessors.push(row)-1;
 }
 function addSparseWeights(indices,values,count){
  // Sparse animation outputs are flat, frame-major arrays with an implicit zero base.
  const Index=count<=256?Uint8Array:count<=65536?Uint16Array:Uint32Array;
  const componentType=count<=256?5121:count<=65536?5123:5125;
  return doc.accessors.push({componentType:5126,count,type:'SCALAR',sparse:{
   count:indices.length,
   indices:{bufferView:push(Index.from(indices)),componentType},
   values:{bufferView:push(Float32Array.from(values))}
  }})-1;
 }
 function material(name,rgb,roughnessFactor=.65,metallicFactor=0,glow=[0,0,0]){
  return doc.materials.push({name,doubleSided:true,pbrMetallicRoughness:{
   baseColorFactor:[...rgb.map(x=>T.MathUtils.clamp(x,0,1)),1],roughnessFactor,metallicFactor
  },emissiveFactor:glow.map(x=>T.MathUtils.clamp(x,0,1))})-1;
 }
 function mesh(name,primitives,options={}){
  const data={name,primitives};
  if(options.morphs){data.extras={targetNames:options.morphs};data.weights=options.morphs.map(()=>0)}
  const node={name,mesh:doc.meshes.push(data)-1};
  if(options.skin)node.skin=0;
  const id=doc.nodes.push(node)-1;
  if(options.parent!=null)(doc.nodes[skin.joints[options.parent]].children??=[]).push(id);
  else doc.scenes[doc.scene??0].nodes.push(id);
  return id;
 }
 function geometry(xyz,normals,indices,mat,colors){
  const attributes={POSITION:add(xyz,'VEC3',34962,true),NORMAL:add(normals,'VEC3')};
  if(colors)attributes.COLOR_0=add(colors,'VEC3');
  return {attributes,indices:add(indices,'SCALAR',34963),material:mat};
 }
 function finish(){
  if(!doc.animations.length)delete doc.animations;
  doc.buffers=[{byteLength:size}];
  const json=new TextEncoder().encode(JSON.stringify(doc)),total=round(json.length)+size+28;
  requireOK(total<0x7fffffff,'size');
  const head=new Uint32Array([0x46546c67,2,total,round(json.length),0x4e4f534a]);
  const blob=new Blob([head,json,new Uint8Array(round(json.length)-json.length).fill(32),new Uint32Array([size,0x004e4942]),...chunks],{type:'model/gltf-binary'});
  requireOK(blob.size===total,'length');
  return blob;
 }
 bakeA13(doc,packs,solver.a13,push);
 return {doc,skin,weights,m,solver,packs,dom,initial,worn,feet,add,material,mesh,geometry,finish,a12,bodyNode,addSparseWeights};
}

function channel(ctx,clip,node,path,time,values,type){
 accessorChannel(clip,node,path,time,ctx.add(values,type,0));
}
function accessorChannel(clip,node,path,time,output){
 const sampler=clip.samplers.push({input:time,output,interpolation:'LINEAR'})-1;
 clip.channels.push({sampler,target:{node,path}});
}
const clip=name=>({name,samplers:[],channels:[]});

function bodyWeightTrack(ctx){
 const start=ctx.weights.length,count=ctx.a12?.count??0;
 const muscleCount=ctx.initial.muscle?.length??0;
 const width=start+count+muscleCount;
 requireOK(width===ctx.doc.meshes[0].weights.length&&ctx.bodyNode>=0,'corrective width');
 const indices=[],values=[];
 return {
  frame(i,base,result){
   const offset=i*width,extra=count?correctiveWeights(result.a12,count):[];
   for(let j=0;j<base.length;j++)if(base[j]){indices.push(offset+j);values.push(base[j])}
   for(let j=0;j<extra.length;j++)if(extra[j]){indices.push(offset+start+j);values.push(extra[j])}
   if(muscleCount){
    const muscle=correctiveWeights(result.muscle,muscleCount);
    for(let j=0;j<muscleCount;j++)if(muscle[j]){indices.push(offset+start+count+j);values.push(muscle[j])}
   }
  },
  write(animation,time,frames){
   // glTF requires at least one entry in a sparse accessor.
   if(!indices.length){indices.push(0);values.push(0)}
   accessorChannel(animation,ctx.bodyNode,'weights',time,ctx.addSparseWeights(indices,values,frames*width));
  }
 };
}

function addWardrobe(ctx){
 const {worn,doc,add,geometry,mesh,material}=ctx;
 if(!worn)return;
 let j=0;
 for(const m of doc.meshes){
  const kept=[];
  for(const p of m.primitives){
   const cut=worn.masks[j++];
   requireOK(cut&&cut.length%3===0,'clothing mask');
   if(cut.length){p.indices=add(cut,'SCALAR',34963);kept.push(p)}
  }
  requireOK(kept.length,'empty body');m.primitives=kept;
 }
 const suit=[],gloves=[],shoes=[];
 for(const part of worn.layers){
  const {rgb,metal,rough,glow,rail}=part.material;
  const normals=Float32Array.from(part.normals,x=>x/127),xyz=part.xyz.slice();
  for(let k=0;k<normals.length;k+=3){
   const n=Math.hypot(normals[k],normals[k+1],normals[k+2]);
   if(!n)normals[k+1]=1;
   for(let c=0;c<3;c++){
    normals[k+c]/=n||1;xyz[k+c]+=rail*normals[k+c];
   }
  }
  const prim=geometry(xyz,normals,part.indices,material(part.name,rgb,rough,metal,glow));
  const joint=part.joints.slice(),weight=part.weights.slice();
  for(let i=0;i<joint.length;i+=4){
   let total=0;
   for(let a=i;a<i+4;a++){
    if(weight[a]<=1e-8){joint[a]=0;weight[a]=0;continue}
    requireOK(joint[a]<ctx.skin.joints.length,'wearable joint');
    for(let b=i;b<a;b++)if(weight[b]&&joint[b]===joint[a]){
     weight[b]+=weight[a];weight[a]=0;joint[a]=0;break;
    }
   }
   for(let a=i;a<i+4;a++)total+=weight[a];
   requireOK(Math.abs(total-1)<.00001,'wearable weight');
   for(let a=i;a<i+4;a++)weight[a]/=total;
  }
  prim.attributes.JOINTS_0=add(joint,'VEC4');
  prim.attributes.WEIGHTS_0=add(weight,'VEC4');
  if(part.curl?.some(x=>x!==0)){
   prim.targets=[1,-1].map(s=>{
    const d=part.curl.slice();
    for(let i=0;i<xyz.length;i+=3)if(xyz[i]*s<0)d.fill(0,i,i+3);
    return {POSITION:add(d,'VEC3',34962,true)};
   });
   gloves.push(prim);
  }else if(part.id>=30)shoes.push(prim);
  else suit.push(prim);
 }
 if(suit.length)mesh('Lumi · Suit',suit,{skin:true});
 if(gloves.length)ctx.gloves=mesh('Lumi · Gloves',gloves,{skin:true,morphs:['Grip.L','Grip.R']});
 if(shoes.length){
  // Hide running shoes only on clips with an authored pump. A weight channel
  // works on skinned meshes, whose node transforms glTF players ignore.
  for(const p of shoes){
   const layer=worn.layers.find(x=>x.name===doc.materials[p.material].name);
   const delta=layer.xyz.slice();
   for(let i=0;i<delta.length;i+=3){
    const ankle=ctx.m.centers[delta[i]>0?62:58];
    for(let k=0;k<3;k++)delta[i+k]=ankle[k]-delta[i+k];
   }
   p.targets=[{POSITION:add(delta,'VEC3',34962,true)}];
  }
  ctx.shoes=mesh('Lumi · Running shoes',shoes,{skin:true,morphs:['Hide for heels']});
 }
}

function heelPair(ctx,result,cm){
 const {packs,dom,solver,material,mesh,geometry}=ctx;
 const group=new T.Group(),heels=createHeelShoes(group,solver.baseBind,packs,dom);
 // Build the fitted shoe at an actual contact pose. Save in ankle space.
 for(const p of packs.values()){
  p.xyz=new Float32Array(p.base.length);
  for(let j=0;j<p.ids.length;j++){
   const joint=dom[p.ids[j]];
   if(![58,59,62,63].includes(joint)&&!p.footIDs?.has(j))continue;
   const k=j*3,x=p.base[k],y=p.base[k+1],z=p.base[k+2];
   for(const [ids,w] of p.slots)for(let i=j*4;i<j*4+4;i++){
    if(!w[i])continue;
    const a=result.mats[ids[i]];
    for(let c=0;c<3;c++)p.xyz[k+c]+=w[i]*(a[c]*x+a[c+4]*y+a[c+8]*z+a[c+12]);
   }
  }
 }
 heels.update(result.pose);
 const mat=material('TENSORA · Pumps '+cm+' cm',[1,1,1],.37);
 const nodes=group.children[0].children.map((shoe,i)=>{
  const bone=i?62:58;
  const inv=new T.Matrix4().fromArray(result.mats[bone]).invert();
  const p=result.pivots[bone];
  const toLocal=new T.Matrix4().makeTranslation(-p.x,-p.y,-p.z).multiply(inv);
  const g=shoe.geometry.clone().applyMatrix4(toLocal),a=g.attributes;
  const prim=geometry(a.position.array,a.normal.array,g.index.array,mat,a.leather.array);
  const primitives=[prim];
  for(const {p:body,indices,uv,material:skinMaterial} of ctx.feet){
   const map=new Map(),triangles=[],points=[],st=[];
   for(let k=0;k<indices.length;k+=3){
    if((body.base[indices[k]*3]>0)!==!!i)continue;
    for(const j of indices.subarray(k,k+3)){
     if(!map.has(j)){
      map.set(j,map.size);
      points.push(body.xyz[3*j],body.xyz[3*j+1],body.xyz[3*j+2]);
      st.push(uv[2*j],uv[2*j+1]);
     }
     triangles.push(map.get(j));
    }
   }
   if(!triangles.length)continue;
   const foot=new T.BufferGeometry();
   foot.setIndex(triangles);foot.setAttribute('position',new T.Float32BufferAttribute(points,3));
   foot.applyMatrix4(toLocal);foot.computeVertexNormals();
   const part=geometry(foot.attributes.position.array,foot.attributes.normal.array,foot.index.array,skinMaterial);
   part.attributes.TEXCOORD_0=ctx.add(Float32Array.from(st),'VEC2');
   primitives.push(part);foot.dispose();
  }
  const id=mesh('Heels '+cm+'cm '+(i?'L':'R'),primitives,{parent:bone});
  g.dispose();return id;
 });
 heels.dispose();
 for(const p of packs.values())delete p.xyz;
 return nodes;
}

function timeAccessor(ctx,times){
 return ctx.add(times,'SCALAR',0,true);
}
function addTrack(ctx,anim,node,path,time,data,rest){
 const dim=rest.length;
 let different=false;
 for(let k=0;k<data.length;k++){
  requireOK(Number.isFinite(data[k]),'non-finite keyframe');
  if(Math.abs(data[k]-rest[k%dim])>1e-6)different=true;
 }
 if(!different)return;
 channel(ctx,anim,node,path,time,data,dim===4?'VEC4':'VEC3');
}

function bake(ctx,player,v,clipData,travel,speed){
 const {doc,skin,solver}=ctx;
 const {frames,fps,data}=clipData;
 const times=Float32Array.from({length:frames},(_,i)=>i/(fps*speed));
 const animation=clip(v.id+' · '+(v.clip||v.label));
 const time=timeAccessor(ctx,times);
 animation.extras={clipId:v.id,label:v.label,loop:!!v.loop,travel,heelCm:v.heelCm||0};
 const rotations=skin.joints.map(()=>new Float32Array(frames*4));
 const translations=skin.joints.map(()=>new Float32Array(frames*3));
 const grip=ctx.gloves!=null?new Float32Array(frames*2):null;
 const bodyWeights=ctx.a12||ctx.initial.muscle?bodyWeightTrack(ctx):null;
 const options={...v,heelCm:v.heelCm||0};
 for(let i=0;i<frames;i++){
  const result=player.sample(data,i,i,0,i/(frames-1),travel,options);
  bodyWeights?.frame(i,ctx.weights,result);
  if(v.heelCm&&!ctx.pumps.has(v.heelCm)){
   ctx.pumps.set(v.heelCm,heelPair(ctx,result,v.heelCm));
  }
  if(grip&&result.pose.stride)grip.set(result.pose.stride.grip,i*2);
  for(let j=0;j<skin.joints.length;j++){
   const q=result.rotation[j],r=rotations[j],k=4*i;
   const sign=i&&q[0]*r[k-4]+q[1]*r[k-3]+q[2]*r[k-2]+q[3]*r[k-1]<0?-1:1;
   for(let a=0;a<4;a++)r[k+a]=q[a]*sign;
   translations[j].set(result.translation[j],i*3);
  }
 }
 for(let j=0;j<skin.joints.length;j++){
  const id=skin.joints[j],n=doc.nodes[id];
  addTrack(ctx,animation,id,'rotation',time,rotations[j],n.rotation);
  addTrack(ctx,animation,id,'translation',time,translations[j],n.translation);
 }
 if(grip)channel(ctx,animation,ctx.gloves,'weights',time,grip,'SCALAR');
 bodyWeights?.write(animation,time,frames);
 doc.animations.push(animation);
 return {animation,cm:v.heelCm||0,time,duration:times[frames-1]};
}
function shoesForClips(ctx,clips){
 if(!ctx.pumps.size)return;
 const visible=[1,1,1],hidden=[1e-6,1e-6,1e-6];
 for(const [height,nodes] of ctx.pumps){
  for(const id of nodes)ctx.doc.nodes[id].scale=clips.length===1?visible:hidden;
 }
 if(ctx.shoes!=null&&clips.length===1)ctx.doc.meshes[ctx.doc.nodes[ctx.shoes].mesh].weights=[1];
 for(const {animation,cm,duration} of clips){
  const time=timeAccessor(ctx,new Float32Array([0,duration]));
  for(const [height,nodes] of ctx.pumps){
   const scale=height===cm?visible:hidden;
   for(const id of nodes)channel(ctx,animation,id,'scale',time,new Float32Array([...scale,...scale]),'VEC3');
  }
  if(ctx.shoes!=null)channel(ctx,animation,ctx.shoes,'weights',time,new Float32Array([+!!cm,+!!cm]),'SCALAR');
 }
}
function faceClips(ctx,expressions,library,mode){
 if(!mode)return 0;
 const {doc,weights,m}=ctx;
 const target=doc.nodes.findIndex(n=>n.mesh===0);
 const names=doc.meshes[0].extras.targetNames;
 requireOK(target>=0&&m.expressionCount===383&&library.channels.length===383&&library.channels.every((n,i)=>n===names[i]),'facial channels');
 let count=0;
 function append(name,times,values){
  const animation=clip('Face · '+name);
  if(ctx.a12||ctx.initial.muscle){
   const track=bodyWeightTrack(ctx),saved=weights.slice();
   try{
    for(let i=0;i<times.length;i++){
     for(let j=0;j<383;j++)weights[j]=values[i*383+j];
     track.frame(i,weights,ctx.solver.evaluate());
    }
   }finally{
    for(let j=0;j<383;j++)weights[j]=saved[j];
   }
   track.write(animation,timeAccessor(ctx,times),times.length);
   doc.animations.push(animation);count++;
   return;
  }
  const output=new Float32Array(weights.length*times.length);
  for(let i=0;i<times.length;i++){
   output.set(weights,i*weights.length);
   output.set(values.subarray(i*383,(i+1)*383),i*weights.length);
  }
  channel(ctx,animation,target,'weights',timeAccessor(ctx,times),output,'SCALAR');
  doc.animations.push(animation);count++;
 }
 const rows=[...expressions.presets,...library.combos];
 if(mode==='all'||mode==='library'||mode==='pulse'){
  for(const row of mode==='pulse'?[{id:'current',weights:weights.slice(0,383)}]:rows){
   if(mode==='library'&&!library.bank.includes(row.id))continue;
   const values=new Float32Array(4*383);
   values.set(row.weights,383);values.set(row.weights,766);
   append(row.id,Float32Array.from(library.pulse),values);
  }
 }
 for(const [id,t] of Object.entries(library.tracks)){
  if(mode!=='all'&&mode!==id)continue;
  const frames=new Float32Array(Uint8Array.from(atob(t.frames),c=>c.charCodeAt(0)).buffer);
  requireOK(frames.length%383===0&&t.fps>0,'facial track');
  append(id,Float32Array.from({length:frames.length/383},(_,i)=>i/t.fps),frames);
 }
 return count;
}
export async function characterGLB(model,hair,{buffer,snapshot,catalog,clips,loadClip,travel,speed=1,
 expressions,library,facial,progress=()=>{},signal}){
 const ctx=loadSource(buffer,snapshot,model.wardrobe);
 ctx.pumps=new Map();
 const {doc,solver}=ctx;
 addWardrobe(ctx);exportHair(ctx,hair,model.items);
 const player=clips.length?solver.player(catalog.reference):null;
 const exports=[];
 for(let i=0;i<clips.length;i++){
  signal?.throwIfAborted();
  const v=clips[i];progress(i,clips.length,v.label);
  const data=await loadClip(v.id);
  requireOK(data.frames>1&&Number.isFinite(data.fps),'motion');
  exports.push(bake(ctx,player,v,data,travel,speed));
  if(i%3===0)await new Promise(resolve=>setTimeout(resolve,0));
 }
 signal?.throwIfAborted();
 shoesForClips(ctx,exports);
 const face=faceClips(ctx,expressions,library,facial);
 doc.asset.extras.bodyClips=clips.length;
 doc.asset.extras.faceClips=face;
 progress(clips.length,clips.length,'GLB');
 return {blob:ctx.finish(),stats:{body:clips.length,face,bones:ctx.skin.joints.length,hair:doc.asset.extras.hair,
  clothing:!!ctx.worn,channels:doc.meshes[0].weights.length}};
}
