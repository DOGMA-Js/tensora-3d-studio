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
const id=[0,0,0,1];
function bank(){
 const out=structuredClone(config);
 out.controls=[-1,1].map(side=>Array.from({length:16},()=>{
  const swing=r=>new Quaternion().setFromAxisAngle(new Vector3(0,0,1),side*r).toArray();
  return [swing(.33),swing(.65),id,id];
 }));
 return a12Driver(out,base);
}
test('upper-arm lift drives only its own clavicle, in both pose and clip paths',()=>{
 for(const animated of [true,false]){
  const original=base.map(()=>new Quaternion());
  original[9].setFromAxisAngle(new Vector3(0,0,1),-Math.PI*75/180);
  const local=original.slice(),driver=bank();
  const weights=driver.applyPose(local,animated);
  near(weights[6],1);
  near(local[8].z,Math.sin(-.33/2));
  assert.ok(local[32].equals(new Quaternion()));
  assert.ok(original[8].equals(new Quaternion()));
  const again=original.slice();
  assert.deepEqual(driver.applyPose(again,animated),weights);
  assert.deepEqual(again,local);
  const neutral=base.map(()=>new Quaternion());
  assert.ok(driver.applyPose(neutral,animated).every(k=>k===0));
  assert.ok(neutral.every(q=>q.equals(new Quaternion())));
 }
});
test('incomplete native controls cannot be interpreted as a full rig',()=>{
 assert.throws(()=>a12Driver({...config,controls:[[]]},base));
});
function near(a,b){assert.ok(Math.abs(a-b)<1e-6)}
