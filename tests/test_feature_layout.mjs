import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createLab} from '../static/lab.js';
import {loadLayout} from '../static/feature-layout.js';
import {issues} from '../tools/feature-manager.js';

const base=JSON.parse(readFileSync(new URL('../feature-registry.json',import.meta.url))).features;
function boot(t,patch,stored={}){
 const nodes=new Map();
 const by=id=>{
  if(!nodes.has(id))nodes.set(id,{querySelector:()=>by(id+'-child'),querySelectorAll:()=>[],replaceChildren(){}});
  return nodes.get(id);
 };
 const features=base.map(r=>({...r,native:r.state==='stable',...patch[r.id]}));
 const store=new Map(Object.entries(stored));
 const fake={
  window:{GNM_LANG:{t:key=>key},addEventListener(){}},
  document:{querySelector:()=>({content:JSON.stringify({features})}),createElement:()=>({}),getElementById:by},
  localStorage:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v)}
 };
 for(const [key,value] of Object.entries(fake)){
  const old=Object.getOwnPropertyDescriptor(globalThis,key);
  Object.defineProperty(globalThis,key,{configurable:true,value});
  t.after(()=>{if(old)Object.defineProperty(globalThis,key,old);else delete globalThis[key]});
 }
 const policy=loadLayout();
 const lab=createLab(()=>{},{policy:{...policy,refresh(){}}});
 lab.bindWorkspace();lab.attach();
 return {by,lab,store,policy};
}

test('stable defaults reach generation and survive a laboratory reset',t=>{
 const {lab,by}=boot(t,{photoDepth:{state:'stable',on:true},autoEars:{on:true},hairV10:{on:true},adaptiveRig:{state:'stable',on:true}});
 assert.equal(lab.generationHeaders(true)['X-Studio-Photo-Depth'],'1');
 assert.equal(lab.generationHeaders(false)['X-Studio-Photo-Depth'],undefined);
 assert.equal(lab.hairHeaders()['X-Studio-Hair-V10'],'1');
 by('labReset').onclick();
 assert.deepEqual(lab.hairHeaders(),{});
 assert.equal(lab.generationHeaders(true)['X-Studio-Photo-Depth'],'1');
 assert.equal(lab.earMode(),'auto');
 assert.equal(lab.adaptiveRig(),true);
});

test('disabled tools suppress saved options, shortcuts and generation headers without losing choices',t=>{
 const prefs='tensora.lab.settings.v1';
 const {lab,store}=boot(t,Object.fromEntries(base.map(r=>[r.id,{state:'off',on:false}])),{
  [prefs]:JSON.stringify({historyDelete:true,hairAtelier:true,photoDepth:true,autoEars:true,hairV10:{enabled:true},limbs:{enabled:true},chest:{axillaGuard:true},humanDelight:true}),
  'tensora.body-rig.v1':'"adaptive"','tensora.lab.atlas-v5.v1':'true'
 });
 lab.enableHistoryDelete();lab.setRigDirect(true);
 assert.equal(lab.historyDelete(),false);
 assert.equal(lab.rigTools().rigDirectManipulation,false);
 assert.equal(lab.atelierEnabled(),false);
 assert.equal(lab.rigMode(),'gnm');
 assert.equal(lab.earMode(),null);
 assert.deepEqual(lab.generationHeaders(true),{});
 assert.deepEqual(lab.hairHeaders(),{});
 assert.equal(JSON.parse(store.get(prefs)).photoDepth,true);
});

test('unmet dependencies and demotion block incompatible settings',()=>{
 const rows=[{id:'hairAtelier',state:'lab',on:false},{id:'keepAppliedHair',state:'stable',on:true}];
 const catalog={hairAtelier:{name:'헤어'},keepAppliedHair:{name:'유지',needs:'hairAtelier'}};
 assert.equal(issues(rows,catalog).length,1);
 rows[0].state='stable';assert.equal(issues(rows,catalog).length,1);
 rows[0].on=true;assert.deepEqual(issues(rows,catalog),[]);
});

test('portrait switches round trip and never change the combined head solve',t=>{
 const {lab,by}=boot(t,{});
 const headers={viewShape:'View-Shape',photoBlend:'Photo-Blend',neckTilt:'Neck-Tilt',clearCornea:'Clear-Cornea'};
 assert.equal(by('distanceOptions').hidden,true);
 assert.deepEqual(lab.portraitHeaders(false),{});
 for(const [id,name] of Object.entries(headers)){
  by('lab-'+id).onchange({target:{checked:true}});
  assert.deepEqual(lab.portraitHeaders(false),{['X-Studio-'+name]:'1'});
  assert.deepEqual(lab.portraitHeaders(true),{});
  by('lab-'+id).onchange({target:{checked:false}});
  assert.deepEqual(lab.portraitHeaders(false),{});
 }
 by('lab-cameraDistance').onchange({target:{checked:true}});
 assert.equal(by('distanceOptions').hidden,false);
 by('labReset').onclick();
 assert.equal(by('distanceOptions').hidden,true);
 assert.deepEqual(lab.portraitHeaders(false),{});
});
