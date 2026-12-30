import assert from 'node:assert/strict';
import {test} from 'node:test';
import {normalizeChestLab, chestLabHeaders, createLab, labPanel, generationTools, sculptTools} from '../static/lab.js';

test('axilla protection is generation-only and retired contour options never generate headers',()=>{
 for(const raw of [undefined,null,true,{axillaGuard:1,chestContour:true}]){
  assert.deepEqual(chestLabHeaders(normalizeChestLab(raw),true),{});
 }
 const field=normalizeChestLab({axillaGuard:true,chestContour:true});
 assert.deepEqual(field,{axillaGuard:true});
 assert.deepEqual(chestLabHeaders(field,false),{});
 assert.deepEqual(chestLabHeaders(field,true),{'X-Studio-Axilla-Guard':'1'});
 assert.match(generationTools(),/id="lab-axillaGuard"/);
});

test('switches persist across reloads and reset without changing old history',t=>{
 const nodes=new Map(),store=new Map();
 function el(id){
  if(!nodes.has(id))nodes.set(id,{children:[],querySelector:()=>el(id+'Child'),querySelectorAll:()=>[],
   replaceChildren(){this.children=[]},append(...values){this.children.push(...values)}});
  return nodes.get(id);
 }
 const old={window:globalThis.window,document:globalThis.document,localStorage:Object.getOwnPropertyDescriptor(globalThis,'localStorage')};
 t.after(()=>{
  for(const id of ['window','document'])if(old[id]===undefined)delete globalThis[id];else globalThis[id]=old[id];
  if(old.localStorage)Object.defineProperty(globalThis,'localStorage',old.localStorage);else delete globalThis.localStorage;
 });
 globalThis.window={GNM_LANG:{t:s=>s},addEventListener(){}};
 globalThis.document={getElementById:el,createElement:()=>({})};
 Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)}});
 const open=()=>{const lab=createLab(()=>{});lab.bindWorkspace();lab.attach();return lab};
 const toggle=(id,checked)=>el('lab-'+id).onchange({target:{checked}});
 store.set('tensora.lab.settings.v1',JSON.stringify({chest:{chestContour:true},localChest:true,photoCurves:true,bustSix:true}));
 store.set('tensora.lab.sphere-study.v1','true');
 const first=open();assert.deepEqual(first.generationHeaders(true),{});
 toggle('axillaGuard',true);toggle('limbs',true);toggle('guide',true);
 const reload=open(),live=reload.generationHeaders(true);
 assert.equal(live['X-Studio-Axilla-Guard'],'1');assert.equal(live['X-Studio-Chest-Contour'],undefined);
 assert.equal(live['X-Studio-Limb-Preset'],'sculpt-v2');assert.equal(el('lab-guide').checked,true);
 assert.equal(reload.generationHeaders(false)['X-Studio-Axilla-Guard'],undefined);
 toggle('limbs',false);toggle('guide',false);
 assert.deepEqual(reload.generationHeaders(true),{'X-Studio-Axilla-Guard':'1'});
 assert.equal(el('labReset').disabled,true);
 el('labReset').onclick();assert.deepEqual(open().generationHeaders(true),{'X-Studio-Axilla-Guard':'1'});
 const history=el('history');
 reload.annotate(history,'legacy');assert.equal(history.children.length,0);
 reload.annotate(history,'latest',{axillaGuard:true,chestContour:true,build:'deadbeef'});
 assert.match(history.children[0].textContent,/겨드랑이 음영 분리.*사선·측면 가슴 윤곽.*deadbeef/);
});
