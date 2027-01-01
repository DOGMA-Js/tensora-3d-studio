// Run with node --test tests/test_a13_muscles.mjs. No mesh asset required.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Quaternion,Vector3} from 'three';
import {createMuscleBank} from '../src/viewport/a13-muscles.js';

function fixture(scale=1, width=0.18) {
 const b=Array.from({length:64},()=>new Vector3()), parents=Array(64).fill(-1);
 b[3].set(0,1.20,0); b[4].set(0,1.40,0); parents[4]=3;
 for(const [arm,sign] of [[9,-1],[33,1]]){
  const c=arm-1;
  parents[c]=3; parents[arm]=c; parents[arm+1]=arm;
  b[c].set(sign*0.02,1.38,0);
  b[arm].set(sign*width,1.37,-0.015);
  b[arm+1].set(sign*(width+0.18),1.19,-0.015);
 }
 b.forEach(p=>p.multiplyScalar(scale));
 const bank=createMuscleBank(b);
 function sample(angles={}){
  const world=[],pos=[];
  for(let i=0;i<b.length;i++){
   const p=parents[i];
   const q=new Quaternion().setFromAxisAngle(new Vector3(0,0,1),(angles[i]||0)*Math.PI/180);
   world[i]=p<0?q:world[p].clone().multiply(q);
   pos[i]=p<0?b[i].clone():b[i].clone().sub(b[p]).applyQuaternion(world[p]).add(pos[p]);
  }
  const w=bank.evaluate(world,pos,b);
  assert.ok(w.every(x=>Number.isFinite(x)&&x>=0&&x<=1));
  return Object.fromEntries(bank.names.map((name,i)=>[name,w[i]]));
 }
 return {bank,sample};
}

test('Arm excursion changes the cap and anterior fold without generating a shrug',()=>{
 const {sample}=fixture();
 const rest=sample(), arm=sample({9:-75}), shrug=sample({8:-20});
 assert.ok(Object.values(rest).every(x=>x===0));
 assert.deepEqual(rest,sample({10:135,3:35}));
 assert.equal(arm.A13_R_TrapUpper,0);
 assert.equal(arm.A13_R_Levator,0);
 assert.ok(arm.A13_R_DeltoidMiddle>0 && arm.A13_R_PecTension>0);
 assert.ok(sample({9:30}).A13_R_PecSternal>0);
 assert.ok(shrug.A13_R_TrapUpper>0 && shrug.A13_R_Levator>0);
 assert.equal(shrug.A13_R_DeltoidMiddle,0);
 assert.deepEqual(arm,sample({9:-75}));
});

test('Shoulder response is side-local and invariant under common rigid motion and scale',()=>{
 const {sample}=fixture();
 const right=sample({9:-45}), left=sample({33:45});
 const moved=fixture(1.2).sample({3:-51,9:-45});
 for(const [key,value] of Object.entries(right)){
  if(key.startsWith('A13_L_'))assert.equal(value,0);
  else assert.ok(Math.abs(value-left[key.replace('_R_','_L_')])<1e-8);
  assert.ok(Math.abs(value-moved[key])<1e-8);
 }
 assert.notDeepEqual(right,fixture(1,0.14).sample({9:-45}));
});

test('Sparse pack indices retain UV duplicates and exclude protected anatomy',()=>{
 const {bank}=fixture();
 const samples=[
  [-0.20,1.35,0.052],[-0.10,1.24,0.16],[-0.20,1.35,0.052],
  [-0.20,1.35,0.052],[-0.20,1.35,0.052],[0,1.42,-0.08],
 ];
 const base=new Float32Array(samples.flat()), original=base.slice();
 const targets=bank.build(base,[0,1,0,2,3,4],[9,3,5,11,4]);
 assert.equal(targets.length,bank.names.length);
 assert.ok(targets.some(t=>t.indices.length===2));
 for(const {indices,values} of targets){
  if(!indices.length)continue;
  assert.deepEqual([...indices],[0,2]);
  assert.deepEqual(values.slice(0,3),values.slice(3,6));
  assert.ok(values.every(x=>Number.isFinite(x)&&Math.abs(x)<0.01));
 }
 assert.deepEqual(base,original);
});
