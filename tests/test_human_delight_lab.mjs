import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createLab, labPanel, generationTools, sculptTools} from '../static/lab.js';

test('de-lighting persists independently, requires regeneration and leaves a job label',t=>{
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

 const field='X-Studio-Human-Delight';
 assert.match(sculptTools(),/lab-humanDelight/);
 const first=open();
 for(const auto of [false,true])assert.deepEqual(first.generationHeaders(auto),{});
 toggle('humanDelight',true);
 assert.equal(el('labReset').disabled,true);
 assert.deepEqual(first.generationHeaders(false),{[field]:'1'});
 toggle('axillaGuard',true);toggle('limbs',true);toggle('guide',true);
 const live=open(),all=live.generationHeaders(true);
 for(const key of [field,'X-Studio-Axilla-Guard'])assert.equal(all[key],'1');
 assert.equal(all['X-Studio-Limb-Preset'],'sculpt-v2');
 assert.equal(live.generationHeaders(false)[field],'1');
 assert.equal(el('lab-humanDelight').checked,true);
 toggle('humanDelight',false);
 const { [field]:removed,...others }=all;
 assert.deepEqual(open().generationHeaders(true),others);
 toggle('humanDelight',true);el('labReset').onclick();
 assert.deepEqual(open().generationHeaders(true),all);
 const history=el('history');
 live.annotate(history,'legacy');
 assert.equal(history.children.length,0);
 live.annotate(history,'new',{axillaGuard:true,build:'deadbeef'},{enabled:true,build:'abc12345'});
 assert.equal(history.children.length,2);
 assert.match(history.children[0].textContent,/인체 디라이팅.*abc12345/);
 assert.match(history.children[1].textContent,/겨드랑이 음영 분리.*deadbeef/);
 store.set('tensora.lab.settings.v1',JSON.stringify({humanDelight:'true'}));
 assert.deepEqual(open().generationHeaders(true),{});
});
