import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createAppliedHair} from '../static/applied-hair.js';
import {fiberIndex,familySize} from '../src/atelier/editor/fibers.js';
import {captureHair} from '../src/atelier/editor/snapshot.js';

test('Optional fibers use 1–4 complete strands, stable across streamed positions and selection',()=>{
 const data=new Float32Array(4*66*4);
 const seeds=[.04,.22,.66,.95];
 for(let i=0;i<4;i++)data[i*264+11]=seeds[i]+24;
 const original=data.slice(), index=fiberIndex(data,4);
 assert.deepEqual(data,original);
 assert.equal(index.length,10*65*6);
 const slots=[0,11,12,23,24,25,36,37,38,39];
 slots.forEach((slot,j)=>{
  const first=132*slot;
  const strip=index.subarray(j*390,(j+1)*390);
  assert.equal(strip[0],first);
  assert.equal(strip.at(-2),first+131);
  assert.equal(strip.at(-1),first+130);
  assert.ok(strip.every(v=>v>=first&&v<first+132));
 });
 for(let i=0;i<4;i++){
  data[i*264+11]+=128*61+1;
  data[i*264+7]=-1;
  for(let k=0;k<66;k++)data[i*264+k*4]=k*4;
 }
 assert.deepEqual(fiberIndex(data,4),index);
 assert.deepEqual(seeds.map(s=>familySize(s,-1,1)),[1,1,1,2]);
});

test('Display indices do not leak into a stored guide packet',()=>{
 const data=new Float32Array(1024*4),indices=Uint32Array.of(0,1,2);
 data[11]=.97;
 const u={base:{value:{toArray:()=>[1,1,1]}},widthMM:{value:.4},boost:{value:1},layers:{value:1},shaped:{value:1}};
 const view={baseIndices:indices,mesh:{geometry:{index:{array:fiberIndex(data,1)}}},n:1,
  mat:{uniforms:u,vertexShader:'void main(){mat3(viewMatrix);gl_Position=projectionMatrix*vec4(v,1.);}',fragmentShader:''},
  tex:{image:{width:1024,height:1,data}},bands:{children:[]}};
 const bind={body:true,transform:{clone:()=>({invert:()=>({toArray:()=>[]})})}};
 const packet=captureHair(view,bind);
 assert.equal(packet.count,1);assert.deepEqual(packet.data,data);assert.deepEqual(packet.indices,indices);
 assert.notEqual(packet.indices,indices);
});

test('Lab off → on → off immediately redraws an applied style, independent of history retention',()=>{
 const row=JSON.parse(readFileSync(new URL('../feature-registry.json',import.meta.url))).features.find(r=>r.id==='hairOptics');
 assert.equal(row.state,'lab');assert.equal(row.on,false);
 let enabled=false;
 const history=[],packet={},state={item:{id:'A',mode:'body',status:'done'},selected:'model',
  viewer:{setAtelier(p,mode){assert.equal(p,packet);history.push(mode)}}};
 const applied=createAppliedHair({optics:()=>enabled,enabled:()=>true,keepAppliedHair:()=>false,notify:assert.fail});
 applied.close(state,'apply',packet,{style:'pixie'});
 enabled=true;applied.sync();applied.sync();
 enabled=false;applied.sync();
 assert.deepEqual(history,[false,true,false]);
 assert.deepEqual(applied.project,{style:'pixie'});
});
