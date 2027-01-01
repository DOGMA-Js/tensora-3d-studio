// A13: the motion and surface paths have independent ownership. Keep this
// adapter small so newer Studio branches can retain their own A12-F sampler.
import {createMuscleBank} from './a13-muscles.js';
import {Euler,MathUtils} from 'three';

export function createA13({m,baseBind,packs,dom,angles}){
 if(!m.adaptive || m.controlCount!==64 || m.adaptive.bind.length!==108 || m.nativeCount!==37105)return null;
 const state={mode:'linked',axis:2};
 let bank,values=null,frozen=null,driven=null;
 function set({mode,axis}){
  if(!['linked','isolated','muscle'].includes(mode)||!Number.isInteger(axis)||axis<0||axis>2)
   throw Error('A13 관절 모드 또는 축을 확인하세요.');
  // Capture the pose that is actually on screen. Hand, elbow and roll can
  // already include live SC compensation. Switching surface alone is a no-op.
  if(state.mode==='linked' && mode!=='linked' && driven){
   const raw=angles.map(row=>row.slice());
   for(const [i,row] of driven) angles[i].splice(0,3,...row);
   frozen={raw,solved:angles.map(row=>row.slice())};
  }else if(state.mode!=='linked' && mode==='linked' && frozen){
   // Unedited limbs round-trip exactly without reapplying automatic rotation.
   for(const first of [8,32]){
    const same=angles.slice(first,first+4).every((r,j)=>r.every((v,k)=>v===frozen.solved[first+j][k]));
    if(same)for(let i=first;i<first+4;i++)angles[i].splice(0,3,...frozen.raw[i]);
   }
   frozen=null;
  }
  state.mode=mode;state.axis=axis;
  if(mode!=='muscle')values=null;
 }
 function capture(input,solved){
  driven=[];
  for(const i of [8,9,10,11,32,33,34,35]){
   if(1-Math.abs(input[i].dot(solved[i]))<1e-14)continue;
   const e=new Euler().setFromQuaternion(solved[i],'XYZ');
   driven.push([i,[e.x,e.y,e.z].map(MathUtils.radToDeg)]);
  }
 }
 function evaluate(world,pos,bind){
  values=null;
  if(state.mode!=='muscle')return;
  if(!bank){
   bank=createMuscleBank(baseBind);
   for(const p of packs.values())p.a13Targets=bank.build(p.base,p.ids,dom);
  }
  values=bank.evaluate(world,pos,bind);
 }
 function add(p,out){
  if(!values)return;
  values.forEach((gain,i)=>{
   if(!gain)return;
   const {indices,values:d}=p.a13Targets[i];
   for(let k=0;k<indices.length;k++){
    const off=indices[k]*3;
    for(let j=0;j<3;j++)out[off+j]+=gain*d[3*k+j];
   }
  });
 }
 function encode(){
  if(!values?.some(Boolean))return;
  // Transmit only the current pose residual to the standard GLB exporter.
  // Weld UV duplicates by native ID. No source mesh or morph table in JSON.
  const n=m.nativeCount,d=new Float32Array(3*n);
  for(const p of packs.values()){
   const q=new Float32Array(p.base.length);
   add(p,q);
   for(let i=0;i<p.ids.length;i++)for(let j=0;j<3;j++)d[3*p.ids[i]+j]=q[3*i+j];
  }
  const bytes=new Uint8Array(n*8),v=new DataView(bytes.buffer);
  let at=0;
  for(let i=0;i<n;i++){
   const x=Math.round(d[i*3]*1e6),y=Math.round(d[i*3+1]*1e6),z=Math.round(d[i*3+2]*1e6);
   if(!Number.isFinite(x+y+z)||Math.max(Math.abs(x),Math.abs(y),Math.abs(z))>32767)
    throw Error('A13 변위 저장 범위를 벗어났습니다.');
   if(!(x||y||z))continue;
   v.setUint16(at,i,true);v.setInt16(at+2,x,true);v.setInt16(at+4,y,true);v.setInt16(at+6,z,true);
   at+=8;
  }
  if(!at)return;
  let raw='';
  for(let k=0;k<at;k+=8192)raw+=String.fromCharCode(...bytes.subarray(k,Math.min(at,k+8192)));
  return btoa(raw);
 }
 return {state,set,capture,evaluate,add,encode,get independent(){return state.mode!=='linked'},
  get active(){return !!values?.some(Boolean)},get values(){return values},get names(){return bank?.names}};
}
