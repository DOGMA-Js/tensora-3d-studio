import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {registerHooks} from 'node:module';

const baseCount=385,a12Count=2;
const legacyNames=Array.from({length:baseCount},(_,i)=>'legacy'+i);
const jointCount=108;
const fixtureModules={
 'three':'',
 './heel-shoes.js':'export const createHeelShoes=()=>{}',
 './strand-export.js':'export const exportHair=()=>{}',
 './pose-driver.js':`
  export function createPoseDriver({m,weights,angles}){
   if(weights.length!==385)throw Error('legacy solver weight count');
   const joints=m.control.map(()=>[0,0,0]);
   const rotation=joints.map(()=>[0,0,0,1]);
   const pivots=joints.map(()=>({x:0,y:0,z:0}));
   const evaluate=frame=>({
    rotation,translation:frame?[[frame,0,0],...joints.slice(1)]:joints,pivots,pose:{},
    a12:m.adaptive?.a12?new Float32Array([weights[0],frame??angles[10][0]/40]):undefined
   });
   return {evaluate:()=>evaluate(),player:()=>({sample:(data,i)=>evaluate(data[i])})};
  }
 `
};
const hooks=registerHooks({
 resolve(specifier,context,next){
  if(context.parentURL?.endsWith('/src/viewport/character.js')&&Object.hasOwn(fixtureModules,specifier)){
   return {url:'data:text/javascript,'+encodeURIComponent(fixtureModules[specifier]),shortCircuit:true};
  }
  return next(specifier,context);
 }
});
const {characterGLB}=await import('../src/viewport/character.js');
hooks.deregister();

function fixture(enabled){
 const bufferViews=[],accessors=[],parts=[];
 let length=0;
 function view(data){
  const bytes=Buffer.from(data.buffer,data.byteOffset,data.byteLength);
  const index=bufferViews.push({buffer:0,byteOffset:length,byteLength:bytes.length})-1;
  const pad=(4-bytes.length%4)%4;
  parts.push(bytes,Buffer.alloc(pad));length+=bytes.length+pad;
  return index;
 }
 function accessor(data,type,count,componentType=5126){
  return accessors.push({bufferView:view(data),componentType,count,type})-1;
 }
 const position=accessor(Float32Array.of(0,0,0,1,0,0,0,1,0),'VEC3',3);
 const indices=accessor(Uint16Array.of(0,1,2),'SCALAR',3,5123);
 const zero=accessor(new Float32Array(9),'VEC3',3);
 const joints=Array.from({length:jointCount},(_,i)=>i+2);
 const bind=accessor(new Float32Array(jointCount*16),'MAT4',jointCount);
 const targets=legacyNames.map(()=>({POSITION:zero}));
 const mesh=()=>({weights:Array(baseCount).fill(0),extras:{targetNames:legacyNames.slice()},
  primitives:[{attributes:{POSITION:position},indices,targets:targets.slice()}]});
 const meshes=[mesh(),mesh()];
 const m={mode:'body',controlCount:64,nativeCount:3,expressionCount:383,control:joints.map((_,i)=>i%64),
  maps:{[position]:view(Uint16Array.of(0,1,2))},controlWeights:view(new Float32Array(64*3)),adaptive:{version:'1.2'}};
 if(enabled){
  m.adaptive.a12={start:baseCount,count:a12Count};
  for(let i=0;i<a12Count;i++){
   const sparse={count:1,indices:{bufferView:view(Uint8Array.of(i)),componentType:5121},
    values:{bufferView:view(Float32Array.of(0,i+1,0))}};
   const index=accessors.push({componentType:5126,count:3,type:'VEC3',sparse})-1;
   meshes[0].primitives[0].targets.push({POSITION:index});
   meshes[0].extras.targetNames.push('A12_'+i);
   meshes[0].weights.push(0);
  }
 }
 const doc={asset:{version:'2.0'},extras:{gnm:m},buffers:[{byteLength:length}],bufferViews,accessors,
  meshes,nodes:[{mesh:1,skin:0},{mesh:0,skin:0},...joints.map(()=>({}))],
  scenes:[{nodes:[0,1,...joints]}],skins:[{joints,inverseBindMatrices:bind}],materials:[]};
 const json=Buffer.from(JSON.stringify(doc)),padded=Buffer.concat([json,Buffer.alloc((4-json.length%4)%4,32)]);
 const header=new Uint32Array([0x46546c67,2,28+padded.length+length,padded.length,0x4e4f534a]);
 const binHeader=new Uint32Array([length,0x004e4942]);
 return Uint8Array.from(Buffer.concat([Buffer.from(header.buffer),padded,Buffer.from(binHeader.buffer),...parts])).buffer;
}

const weights=Array(baseCount).fill(0);
weights[0]=.5;weights[384]=-.125;
const angles=Array.from({length:64},()=>[0,0,0]);
angles[10][0]=20;
const ids=['body-0','body-1'];
const motion=Float32Array.of(0,-.25,0);
const expressionMotion=Buffer.from(Float32Array.from({length:766},(_,i)=>i===383?.75:0).buffer).toString('base64');
const options={snapshot:{weights,angles},travel:false,catalog:{reference:[]},facial:'user',
 clips:ids.map(id=>({id,label:id})),loadClip:async()=>({data:motion,frames:motion.length,fps:24}),
 expressions:{presets:[]},library:{channels:legacyNames.slice(0,383),combos:[],tracks:{user:{frames:expressionMotion,fps:12}}}};

async function render(enabled,extra={}){
 const {blob,stats}=await characterGLB({},null,{...options,buffer:fixture(enabled),...extra});
 const bin=Buffer.from(await blob.arrayBuffer()),jsonLength=bin.readUInt32LE(12);
 const doc=JSON.parse(bin.subarray(20,20+jsonLength).toString('utf8'));
 function read(ref,index,type){
  const view=doc.bufferViews[ref.bufferView];
  return bin[type](28+jsonLength+view.byteOffset+(ref.byteOffset||0)+index);
 }
 function expand(acc){
  const sparse=acc.sparse;
  if(!sparse)return Array.from({length:acc.count},(_,i)=>read(acc,i*4,'readFloatLE'));
  const output=Array(acc.count).fill(0),width={5121:1,5123:2,5125:4}[sparse.indices.componentType];
  const indexRead={1:'readUInt8',2:'readUInt16LE',4:'readUInt32LE'}[width];
  let previous=-1;
  for(let i=0;i<sparse.count;i++){
   const index=read(sparse.indices,i*width,indexRead);
   assert.ok(index>previous&&index<acc.count);
   output[index]=read(sparse.values,i*4,'readFloatLE');previous=index;
  }
  return output;
 }
 return {doc,bin,stats,expand};
}

function framesOf(doc,animation,expand,width){
 const list=animation.channels.filter(c=>c.target.path==='weights');
 assert.deepEqual(list.map(c=>c.target.node),[1]);
 const sampler=animation.samplers[list[0].sampler],acc=doc.accessors[sampler.output];
 assert.equal(acc.type,'SCALAR');
 assert.equal(acc.count,doc.accessors[sampler.input].count*width);
 assert.equal(acc.bufferView,undefined);
 assert.ok(acc.sparse);
 const flat=expand(acc);
 return Array.from({length:flat.length/width},(_,i)=>flat.slice(i*width,(i+1)*width));
}

test('A12 preserves initial weights and places sparse corrections on the body at each key',async()=>{
 const {doc,stats,expand}=await render(true,{facial:null});
 const width=baseCount+a12Count;
 assert.equal(stats.channels,width);
 assert.deepEqual(doc.meshes[0].weights,[...weights,.5,.5]);
 assert.deepEqual(doc.meshes[1].weights,weights);
 assert.deepEqual(doc.meshes[0].extras.targetNames,[...legacyNames,'A12_0','A12_1']);
 for(const target of doc.meshes[0].primitives[0].targets.slice(baseCount)){
  const acc=doc.accessors[target.POSITION];
  assert.ok(doc.bufferViews[acc.sparse.indices.bufferView]);
  assert.ok(doc.bufferViews[acc.sparse.values.bufferView]);
 }
 assert.deepEqual(doc.animations.map(a=>a.extras.clipId),ids);
 for(const animation of doc.animations){
  assert.deepEqual(framesOf(doc,animation,expand,width),Array.from(motion,x=>[...weights,.5,x]));
 }
 assert.equal(weights.length,baseCount);
});

test('A12 facial keys share one sparse channel and preserve legacy non-facial shapes',async()=>{
 const {doc,expand}=await render(true,{clips:[]});
 const width=baseCount+a12Count;
 const [face]=doc.animations;
 assert.equal(face.name,'Face · user');
 const neutral=weights.slice(),user=weights.slice();neutral[0]=0;user[0]=.75;
 assert.deepEqual(framesOf(doc,face,expand,width),[[...neutral,0,.5],[...user,.75,.5]]);
 assert.equal(weights[0],.5);
});

test('A12 zero frames and a missing snapshot use valid sparse output and default pose',async()=>{
 const {doc,expand}=await render(true,{snapshot:undefined,facial:null,clips:options.clips.slice(0,1),
  loadClip:async()=>({data:Float32Array.of(0,0),frames:2,fps:24})});
 const width=baseCount+a12Count,zero=Array(width).fill(0);
 assert.deepEqual(doc.meshes[0].weights,zero);
 assert.deepEqual(framesOf(doc,doc.animations[0],expand,width),[zero,zero]);
});

test('OFF keeps the existing portable bytes',async()=>{
 const {doc,bin}=await render(false);
 assert.deepEqual(doc.meshes[0].weights,weights);
 assert.equal(createHash('sha256').update(bin).digest('hex'),'d9c8c6966d6ffa65d354779a9396850148d08cc9107e7ab41758b18897952fe0');
});

test('366 bundled clips carry one sparse body track each at a bounded size',async t=>{
 const clips=Array.from({length:366},(_,i)=>({id:'clip'+i,label:'clip'+i}));
 const frames=180, data=new Float32Array(frames);
 data[frames-1]=-.25;
 const {doc,bin,expand}=await render(true,{facial:null,clips,loadClip:async()=>({data,frames,fps:24})});
 assert.equal(doc.animations.length,366);
 for(const animation of doc.animations){
  const tracks=animation.channels.filter(c=>c.target.path==='weights');
  assert.deepEqual(tracks.map(c=>c.target.node),[1]);
  const accessor=doc.accessors[animation.samplers[tracks[0].sampler].output];
  assert.equal(accessor.count,frames*(baseCount+a12Count));
  assert.equal(accessor.sparse.indices.componentType,5125);
  assert.equal(accessor.sparse.count,frames*3+1);
 }
 assert.deepEqual(framesOf(doc,doc.animations.at(-1),expand,baseCount+a12Count).at(-1),[...weights,.5,-.25]);
 const denseWeightsBytes=clips.length*frames*(baseCount+a12Count)*Float32Array.BYTES_PER_ELEMENT;
 assert.ok(bin.length<denseWeightsBytes/20,'the full fixture stays below 5% of dense weights alone');
 t.diagnostic('GLB bytes '+bin.length+' / dense weights bytes '+denseWeightsBytes);
});
