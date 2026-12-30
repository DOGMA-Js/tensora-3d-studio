import {atlasGait} from '../static/atlas-v5-gait.js';
import test from 'node:test';
import assert from 'node:assert/strict';
import {createAtlasMotion} from '../static/atlas-v5-motion.js';

// Two independent triangles, one duplicated UV corner, and a fixed rim.
// Static edits can be empty even when a physics preview is available.
function setup(t){
  const positions=new Float32Array([
    -.07,1.2,.14, -.03,1.2,.14, -.07,1.24,.14,
     .07,1.2,.14,  .11,1.2,.14,  .07,1.24,.14, -.07,1.2,.14,
  ]);
  const normals=Float32Array.from(positions,(_,i)=>+(i%3===2));
  const data={positionId:7,ids:[],delta:[],normals:[],settings:{size:1.5},
    motionIds:[0,1,2,3,4,5,6],motionNative:[10,11,12,13,14,15,10],
    motion:[1,.4,0,1,.4,0,1],motionTriangles:[10,11,12,13,14,15]};
  let next=null, time=0, outputs=0, latest;
  const oldRAF=globalThis.requestAnimationFrame, oldCancel=globalThis.cancelAnimationFrame;
  globalThis.requestAnimationFrame=f=>{assert.equal(next,null);next=f;return 1};
  globalThis.cancelAnimationFrame=()=>{next=null};
  const control=createAtlasMotion(frame=>{outputs++;latest=frame});
  t.after(()=>{
    control.dispose();
    if(oldRAF)globalThis.requestAnimationFrame=oldRAF;else delete globalThis.requestAnimationFrame;
    if(oldCancel)globalThis.cancelAnimationFrame=oldCancel;else delete globalThis.cancelAnimationFrame;
  });
  function step(n=1,dt=1000/60){
    while(n-- && next){const f=next;next=null;f(time+=dt)}
    return latest;
  }
  return {control,data,positions,normals,step,pending:()=>!!next,count:()=>outputs,
          bind:()=>control.bind(data,positions,normals)};
}

test('XPBD stays neutral on bind, moves one side, welds normals and restores the static pose',t=>{
  const {control,data,positions,normals,step,pending,bind,count}=setup(t);
  const before=structuredClone({data,positions,normals});
  control.settings({enabled:true});
  assert.equal(control.bind({ids:[]},positions,normals),false);
  assert.equal(bind(),true);
  step(10);
  assert.equal(count(),0);
  control.drag('L',.65,.7);
  const frame=step(16);
  assert.equal(frame.positionId,7);
  assert.equal(frame.ids,data.motionIds);
  assert.ok(frame.delta[0]>.002 && frame.delta[1]>.002);
  assert.ok(frame.delta.slice(6,18).every(x=>x===0));
  assert.deepEqual(frame.delta.slice(0,3),frame.delta.slice(18));
  assert.deepEqual(frame.normals.slice(0,3),frame.normals.slice(18));
  assert.notDeepEqual(frame.normals.slice(0,3),normals.slice(0,3));
  assert.ok(Math.abs(Math.hypot(...frame.normals.slice(0,3))-1)<1e-6);
  control.release('L');
  const settled=step(600);
  assert.equal(pending(),false);
  assert.ok(settled.delta.every(x=>x===0));
  assert.deepEqual(settled.normals,normals);
  assert.deepEqual({data,positions,normals},before);
});

test('XPBD handles simultaneous grabs, pause, resume, reset, disable, replacement and disposal',t=>{
  const {control,step,count,pending,bind}=setup(t);
  bind();
  control.jiggle();
  assert.equal(pending(),false);
  control.settings({enabled:true});
  control.drag('R',1,-1);
  control.drag('L',-1,1);
  const {delta}=step(25);
  assert.ok(delta[0]<0 && delta[1]>0 && delta[9]>0 && delta[10]<0);
  control.pause(true);
  const n=count();
  control.release('R');
  step(10);
  assert.equal(count(),n);
  control.pause(false);
  step(4);
  assert.ok(count()>n);
  control.reset();
  assert.equal(pending(),false);
  assert.ok(step().delta.every(x=>x===0));
  control.jiggle();
  assert.ok(step(3).delta[1]>0);
  control.settings({enabled:false});
  assert.ok(step().delta.every(x=>x===0));
  control.settings({enabled:true});
  control.jiggle();
  assert.ok(pending());
  bind();
  assert.equal(pending(),false);
  control.jiggle();
  control.dispose();
  assert.equal(pending(),false);
});

test('XPBD changes with material, keeps bounded displacements, and handles long frame gaps',t=>{
  const {control,step,bind,pending}=setup(t);
  bind();
  function response(stiffness,damping,gravity){
    control.reset();
    control.settings({enabled:true,gravity,stiffness,damping});
    control.jiggle();
    const {delta}=step(12);
    assert.ok(delta.every(x=>Number.isFinite(x) && Math.abs(x)<.024));
    return delta[1];
  }
  assert.notEqual(response(0,.5,1),response(1,.5,1));
  assert.notEqual(response(.5,0,1),response(.5,1,1));
  for(const g of [0,2]){
    control.reset();
    control.settings({gravity:g,stiffness:.5,damping:.45});
    step(8,15000);
    const {delta}=step(600);
    assert.ok(g ? delta[1]<0 : delta[1]>0);
    assert.equal(pending(),false);
    control.reset();
    assert.equal(pending(),false);
  }
});

test('XPBD guards a narrow triangle at maximum drag without changing the saved pose',t=>{
  const {control,data,positions,bind,step}=setup(t);
  positions[3]=positions[0]+.001;
  data.motion[1]=0;
  bind();
  control.settings({enabled:true});
  control.drag('L',1,0);
  const {delta}=step(18);
  const span=positions[3]-positions[0];
  assert.ok(delta[0]>0);
  assert.ok((span-delta[0])/span>=.11999);
  assert.deepEqual(data.delta,[]);
});

test('chest acceleration drives welded rest-space patches without a second animation loop',t=>{
 const {control,bind,pending,positions}=setup(t),original=positions.slice();
 assert.ok(bind());
 control.settings({enabled:true});control.pause(true);
 const m=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
 const sample=(y,reset=false)=>{m[13]=y;return control.drive(m,1/60,reset).delta.slice()};
 assert.ok(sample(0).every(x=>x===0));
 assert.ok(sample(.002).every(x=>x===0));
 const rise=sample(.01);
 assert.ok(rise[1]<0&&rise[10]<0);
 assert.equal(rise[1],rise[19]);
 assert.ok(rise.every(x=>Number.isFinite(x)&&Math.abs(x)<.024));
 assert.equal(pending(),false);assert.deepEqual(positions,original);
 control.reset();assert.ok(sample(1,true).every(x=>x===0));
 control.settings({enabled:false});assert.equal(control.drive(m,1/60),null);
});

test('a stopped clip cannot attach a late rig or restart after closing',async t=>{
 const old=globalThis.document;
 globalThis.document={};t.after(()=>{if(old)globalThis.document=old;else delete globalThis.document});
 const lib={groups:[{variants:[{id:'rw000',kind:'walk'}]}],hashes:{rw000:'test'}};
 const buf=new ArrayBuffer(16+2*259*4),view=new DataView(buf);
 view.setUint32(0,0x54534d31);view.setUint32(4,2,true);view.setFloat32(8,30,true);view.setUint32(12,64,true);
 const data=new Float32Array(buf,16);
 for(const off of [0,259])for(let j=6;j<259;j+=4)data[off+j]=1;
 let resolve,attached=0,failures=0;
 const ready=new Promise(r=>{resolve=r});
 const req=async url=>({json:async()=>lib,arrayBuffer:()=>url.endsWith('/preview')?ready:buf});
 const gait=atlasGait({req,job:{id:'job'},viewer:{playSculpt(){attached++}},
  motion:{pause(){},reset(){}},restore(){},changed(){},failed(){failures++}});
 const attempt=gait.start('walk');
 await new Promise(r=>setImmediate(r));assert.equal(gait.loading,true);
 gait.dispose();resolve(new ArrayBuffer(1));await attempt;
 assert.equal(attached,0);assert.equal(failures,0);assert.equal(gait.active,false);
});
