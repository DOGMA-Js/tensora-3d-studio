import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire,registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';

const require=createRequire(import.meta.url);
const three=new URL('./three.module.js',pathToFileURL(require.resolve('three'))).href;
const hooks=registerHooks({resolve(id,context,next){
 return id==='three'?{url:three,shortCircuit:true}:next(id,context);
}});
const {a12Driver}=await import('../src/viewport/refit-driver.js');
hooks.deregister();
const {Quaternion,Vector3}=await import(three);
const config={profile:'A12-F',angles:[25,45,70,90,115,130,150,165,180],count:32,planes:['abduction','flexion']};
const base=Array.from({length:64},()=>new Vector3());
base[10].x=-1;base[34].x=1;
const drive=a12Driver(config,base);
function pose(deg,az,mirror=false,tilt=0){
 const positions=base.map(v=>v.clone());
 const a=deg*Math.PI/180,b=az*Math.PI/180;
 const world=Array.from({length:64},()=>new Quaternion());
 world[3].setFromAxisAngle(new Vector3(1,0,0),tilt);
 positions[mirror?34:10].set((mirror?1:-1)*Math.sin(a)*Math.cos(b),-Math.cos(a),Math.sin(a)*Math.sin(b));
 for(const p of positions)p.applyQuaternion(world[3]).addScalar(5);
 return drive(positions,world);
}
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6);
test('rest and low elevations are neutral even after a large movement',()=>{
 assert.ok(pose(165,90).some(Boolean));
 for(const [a,b] of [[90,0],[0,90],[24,30]])assert.ok(pose(a,b).every(x=>x===0));
});
test('independent arms, moving chest and neighbouring native keys',()=>{
 const first=pose(140,90),other=pose(140,90,true);
 assert.ok(first.slice(16).every(x=>!x)&&other.slice(0,16).every(x=>!x));
 const index=config.angles.length-1+config.angles.indexOf(130)-1;
 near(first[index],.5);near(first[index+1],.5);
 const turned=pose(140,90,false,.58);
 first.slice(0,16).forEach((x,i)=>{near(x,other[16+i]);near(x,turned[i])});
});
test('pole and diagonal steering are continuous and bounded',()=>{
 const top=pose(180,90);
 near(top[7],.5);near(top[15],.5);
 for(let a=0;a<=180;a++)for(const b of [0,45,90]){
  const v=pose(a,b);
  assert.ok(v.every(k=>Number.isFinite(k)&&k>=0&&k<=1));
  assert.ok(v.reduce((x,y)=>x+y,0)<=1.000001);
 }
});
test('incompatible bank ordering cannot silently drive the wrong keys',()=>{
 assert.throws(()=>a12Driver({...config,count:33},base));
 assert.throws(()=>a12Driver({...config,planes:[...config.planes].reverse()},base));
});
