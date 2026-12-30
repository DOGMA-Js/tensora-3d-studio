import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createLab, labPanel, generationTools, sculptTools} from '../static/lab.js';

test('multi-view depth persists independently, requires auto-correction, resets and annotates generated jobs',t=>{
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


 const field='X-Studio-Photo-Depth';
 assert.match(labPanel(),/lab-photoDepth/);
 const first=open();
 for(const auto of [false,true])assert.deepEqual(first.generationHeaders(auto),{});
 toggle('photoDepth',true);
 assert.equal(el('labReset').disabled,false);
 assert.deepEqual(first.generationHeaders(false),{});
 assert.deepEqual(first.generationHeaders(true),{[field]:'1'});
 toggle('axillaGuard',true);toggle('humanDelight',true);
 toggle('limbs',true);toggle('guide',true);
 const live=open(),all=live.generationHeaders(true);
 assert.ok(sculptTools().includes('openRepair'));
 for(const key of [field,'X-Studio-Axilla-Guard','X-Studio-Human-Delight'])assert.equal(all[key],'1');
 assert.equal(all['X-Studio-Limb-Preset'],'sculpt-v2');
 assert.equal(live.generationHeaders(false)[field],undefined);
 assert.equal(live.generationHeaders(false)['X-Studio-Human-Delight'],'1');
 assert.equal(el('lab-photoDepth').checked,true);
 toggle('photoDepth',false);
 const { [field]:removed,...others }=all;
 assert.deepEqual(open().generationHeaders(true),others);
 toggle('photoDepth',true);el('labReset').onclick();
 assert.deepEqual(open().generationHeaders(true),others);
 const history=el('history');
 live.annotate(history,'legacy');
 assert.equal(history.children.length,0);
 live.annotate(history,'new',{axillaGuard:true,build:'deadbeef'},{enabled:true,build:'abc12345'},{enabled:true,build:'00f1abcd'});
 assert.equal(history.children.length,3);
 assert.ok(history.children.some(l=>/다중 시점 깊이 추정.*00f1abcd/.test(l.textContent)));
 store.set('tensora.lab.settings.v1',JSON.stringify({photoDepth:'true'}));
 assert.deepEqual(open().generationHeaders(true),{});
});
