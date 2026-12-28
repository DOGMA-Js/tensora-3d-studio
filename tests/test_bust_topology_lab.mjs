import {test} from 'node:test';
import assert from 'node:assert/strict';
import {labPanel,createLab} from '../static/lab.js';

test('topology exposes a separate button only in combined mode, never a generation header',t=>{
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
 assert.match(labPanel(),/id="lab-bustTopo"[^>]+role="switch"/);
 const boot=()=>{const app=createLab(()=>{});app.syncLink(true);app.attach();return app};
 store.set('tensora.lab.bust-lines.v5','true');
 assert.doesNotMatch(labPanel(),/lab-bustLines|라인 보강 V5/);
 let a=boot();
 assert.equal(by('topoExport').hidden,true);
 assert.equal(a.bustTopo(),false);
 const before=a.generationHeaders(true);
 by('lab-bustTopo').onchange({target:{checked:true}});
 assert.equal(by('topoExport').hidden,false);
 assert.deepEqual(a.generationHeaders(true),before);
 a=boot();assert.equal(a.bustTopo(),true);
 a.syncLink(false);assert.equal(by('topoExport').hidden,true);
 a.syncLink(true);assert.equal(by('topoExport').hidden,false);
 by('lab-bustTopo').onchange({target:{checked:false}});
 assert.equal(by('topoExport').hidden,true);assert.deepEqual(a.generationHeaders(true),before);
 by('lab-bustTopo').onchange({target:{checked:true}});
 by('labReset').onclick();assert.equal(boot().bustTopo(),false);
 assert.equal(by('topoExport').hidden,true);
});