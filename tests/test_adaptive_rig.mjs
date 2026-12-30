import {test} from 'node:test';
import assert from 'node:assert/strict';
import {labPanel,createLab,rigPanel} from '../static/lab.js';

test('adaptive rig is local, opt-in, reversible and locked during edits',t=>{
 const store=new Map(),nodes=new Map();
 function by(id){
  if(!nodes.has(id))nodes.set(id,{querySelector:()=>by(id+'-child'),querySelectorAll:()=>[],replaceChildren(){},append(){}});
  return nodes.get(id);
 }
 const prior=['window','document','localStorage'].map(id=>[id,Object.getOwnPropertyDescriptor(globalThis,id)]);
 t.after(()=>{for(const [id,v] of prior){if(v)Object.defineProperty(globalThis,id,v);else delete globalThis[id]}});
 Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)}});
 globalThis.window={GNM_LANG:{t:s=>s},addEventListener(){}};
 globalThis.document={getElementById:by,createElement:()=>({})};
 assert.match(rigPanel('pane'),/id="paneDefaultRig".+role="switch"/);
 assert.match(rigPanel('pane'),/id="paneAdaptiveRig".+role="switch"/);
 assert.match(rigPanel(),/id="rigDefault".+role="switch"/);
 assert.match(rigPanel(),/id="rigAdaptive".+role="switch"/);
 assert.match(labPanel(),/id="lab-adaptiveRig"[^>]+role="switch"/);
 let locked=false,changes=0;
 const check=(app,mode)=>{
  assert.equal(app.rigMode(),mode);
  for(const [id,choice] of [['paneDefaultRig','gnm'],['paneAdaptiveRig','adaptive'],['rigDefault','gnm'],['rigAdaptive','adaptive'],['labDefaultRig','gnm'],['lab-adaptiveRig','adaptive']]){
   assert.equal(by(id).checked,choice===mode,id);
  }
 };
 const boot=()=>{const app=createLab(()=>{},{locked:()=>locked,changed:()=>++changes});app.syncLink(true);app.attach();return app};
 const app=boot();check(app,'gnm');assert.equal(app.adaptiveRig(),false);
 const initial=app.generationHeaders(true);
 by('lab-adaptiveRig').onchange({target:{checked:true}});
 assert.equal(app.adaptiveRig(),true);assert.equal(changes,1);
 assert.deepEqual(app.generationHeaders(true),initial);
 locked=true;const pending=boot();assert.equal(pending.adaptiveRig(),true);
 by('labReset').onclick();assert.equal(pending.adaptiveRig(),true);
 locked=false;by('labReset').onclick();check(boot(),'gnm');
 const toggle=(id,checked)=>by(id).onchange({target:{checked}});
 toggle('rigDefault',false);check(boot(),'none');
 toggle('rigAdaptive',true);check(boot(),'adaptive');
 toggle('labDefaultRig',true);check(boot(),'gnm');
 toggle('lab-adaptiveRig',true);check(boot(),'adaptive');
 toggle('lab-adaptiveRig',false);check(boot(),'none');
 assert.equal(by('labReset').disabled,false);
 by('labReset').onclick();check(boot(),'gnm');
 toggle('paneDefaultRig',false);check(boot(),'none');
 toggle('paneAdaptiveRig',true);check(boot(),'adaptive');
 toggle('paneDefaultRig',true);check(boot(),'gnm');
 store.delete('tensora.body-rig.v1');
 store.set('tensora.lab.rig.274','true');check(boot(),'adaptive');
 store.set('tensora.lab.rig.274','false');check(boot(),'gnm');
});
