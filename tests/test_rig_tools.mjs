import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {createLab,labPanel} from '../static/lab.js';

const read=path=>readFileSync(new URL('../'+path,import.meta.url),'utf8');
const ids=['rigDirectManipulation','rigLinkedMotion','rigPointEditor','rigExtendedPicking'];

test('rig sliders, picking, direct mode and point editor are opt-in, independent and resettable',t=>{
 const storage=new Map(),nodes=new Map();
 const by=id=>{
  if(!nodes.has(id))nodes.set(id,{querySelector:()=>by(id+'-child'),querySelectorAll:()=>[],replaceChildren(){}});
  return nodes.get(id);
 };
 for(const id of ['window','document','localStorage']){
  const prior=Object.getOwnPropertyDescriptor(globalThis,id);
  t.after(()=>{if(prior)Object.defineProperty(globalThis,id,prior);else delete globalThis[id]});
 }
 Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}});
 globalThis.window={GNM_LANG:{t:s=>s},addEventListener(){}};
 globalThis.document={getElementById:by};
 const boot=()=>{const lab=createLab(()=>{});lab.attach();return lab};
 const app=boot(),off=Object.fromEntries(ids.map(id=>[id,false]));
 const headers=app.generationHeaders(true);
 assert.deepEqual(app.rigTools(),off);
 for(const id of ids){
  const row=labPanel().split('id="lab-'+id+'"')[1].split('>')[0];
  assert.match(row,/role="switch"/);assert.doesNotMatch(row,/checked/);
  for(const checked of [true,false]){
   by('lab-'+id).onchange({target:{checked}});
   assert.deepEqual(app.rigTools(),{...off,[id]:checked});
   assert.deepEqual(app.generationHeaders(true),headers);
   assert.equal(app.rigMode(),'gnm');
  }
 }
 app.setRigDirect(true);assert.equal(by('lab-rigDirectManipulation').checked,true);
 const again=boot();assert.deepEqual(again.rigTools(),{...off,rigDirectManipulation:true});
 for(const id of ids.slice(1))by('lab-'+id).onchange({target:{checked:true}});
 again.setRigDirect(false);assert.deepEqual(Object.values(again.rigTools()),[false,true,true,true]);
 by('labReset').onclick();assert.deepEqual(boot().rigTools(),off);
 storage.set('tensora.lab.settings.v1',JSON.stringify(Object.fromEntries(ids.map(id=>[id,'true']))));
 assert.deepEqual(boot().rigTools(),off);
 assert.match(read('static/index.html'),/id="rigDirect" role="switch"/);
});

test('rig tools have labels and help in the four Studio languages',()=>{
 const window={dispatchEvent(){}};
 const document={documentElement:{},createTreeWalker:()=>({nextNode:()=>null})};
 vm.runInNewContext(read('static/i18n.js'),{window,document,NodeFilter:{SHOW_ELEMENT:1,SHOW_TEXT:4},CustomEvent:class {}});
 const {t,setLanguage}=window.GNM_LANG;
 const keys=['직접 조작','제어 {0} · 자동 보조 {1}','선택 관절만 · 0.1°'];
 for(const id of ids){
  const row=labPanel().split('for="lab-'+id+'">')[1].split('</div>')[0];
  keys.push(row.split('<')[0],row.split('id="hint-'+id+'">')[1].split('</p>')[0]);
 }
 for(const lang of ['en','ja','zh-CN']){
  setLanguage(lang);
  for(const key of keys)assert.doesNotMatch(t(key,64,44),/[가-힣{}]/,lang+' '+key);
 }
});

// Run the pure hit test and local-angle path without a GPU or a Three.js install.
const source=read('src/viewport/rig-tools.js');
const pure=source.slice(source.indexOf('const threshold='),source.indexOf('function dragPlan(')).replaceAll('export function','function');
const {controlHit,setJointAngle}=vm.runInNewContext(pure+';({controlHit,setJointAngle})',{
 clamp:(n,min,max)=>Math.min(max,Math.max(min,n))
});
test('picking resolves close fingers by screen distance, overlaps by depth and excludes torso drivers on limb roots',()=>{
 const points=[{index:0,x:12,y:1,z:0},{index:1,x:13,y:1,z:.1},{index:2,x:13,y:1,z:-.1}];
 const hit=(x,r=12)=>controlHit(points,[-1,0,0],x,1,r,true);
 assert.equal(hit(12).index,0);assert.equal(hit(13).index,2);
 assert.deepEqual([...hit(13).stack],[2,1]);
 assert.equal(hit(22,6),null);assert.equal(hit(22).index,2);
 const controls=Array.from({length:64},(_,index)=>({index,x:0,y:0,z:index===3||index===32?0:2}));
 controls[32].x=80;
 const parents=Array(64).fill(-1);parents[32]=3;
 const collar=controlHit(controls,parents,40,2,6,true);
 assert.equal(collar.dot,false);assert.equal(collar.index,32);
});
test('linked rotation leaves the opposing arm, fingers and legs fixed and is reversible with the same slider',()=>{
 const angles=Array.from({length:64},()=>[0,0,0]);
 const moved=()=>angles.flatMap((a,i)=>a.some(Boolean)?[i]:[]);
 for(const [index,affected] of [[34,[32,33,34,35]],[11,[8,9,10,11]],[5,[4,5]],[40,[40]],[60,[60]]]){
  for(const on of [false,true,false]){
   setJointAngle(angles,index,2,10,on);
   assert.deepEqual(moved(),on?affected:[index]);
   setJointAngle(angles,index,2,0,on);
   assert.deepEqual(moved(),[]);
  }
 }
 const face=angles.slice(0,4);
 setJointAngle(face,1,1,15,true);assert.deepEqual(moved(),[1]);
});
