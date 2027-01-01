import test from 'node:test';
import assert from 'node:assert/strict';
import {setImmediate as tick} from 'node:timers/promises';
import {atlasBuffer,atlasWriter,atlasCopy,atlasQueue,restoreAtlas,openAtlasV5} from '../static/atlas-v5.js';
import {createLab,labPanel,sculptTools} from '../static/lab.js';

const revision='a'.repeat(64);
const defaults={profile:'AtlasFit',size:1,strength:1,spacing:0,upper:0,lift:0,
 width:0,projection:0,lower:0,asymmetry:0,spread:.6,clavicle:0,flank:0,rib:0};
const patch={positionId:7,ids:[1],delta:[.25,.5,-1],normals:[0,1,0]};
function snapshot(){
 const buffer=new ArrayBuffer(8+2*8+3*24),view=new DataView(buffer);
 view.setUint32(0,0x53435031);view.setFloat32(4,1,true);
 view.setUint32(8,2,true);view.setUint32(12,1,true);
 new Float32Array(buffer,16,6).set([8,8,8,1,0,0]);
 view.setUint32(40,7,true);view.setUint32(44,2,true);
 new Float32Array(buffer,48,12).set([1,1,1,2,2,2,0,0,1,1,0,0]);
 return buffer;
}
test('V5 uses the correct accessor, keeps unrelated groups, and never stacks previews',()=>{
 const base=snapshot(),a=atlasBuffer(base,patch),b=atlasBuffer(base,patch);
 assert.deepEqual(base,snapshot());
 assert.deepEqual(a,b);
 assert.deepEqual(a.slice(0,48),base.slice(0,48));
 assert.deepEqual([...new Float32Array(a,48)],[1,1,1,2.25,2.5,1,0,0,1,0,1,0]);
 assert.deepEqual(atlasBuffer(base,{positionId:7,ids:[],delta:[],normals:[]}),base);
 for(const bad of [{positionId:6},{ids:[2]},{ids:[-1]},{normals:[]},{delta:[0,0,NaN]},
   {ids:[1,1],delta:[0,0,0,0,0,0],normals:[0,1,0,0,1,0]}]){
  assert.throws(()=>atlasBuffer(base,{...patch,...bad}));
 }
 assert.throws(()=>atlasBuffer(base.slice(0,-1),patch));
});
test('motion writes into reusable storage using the edited shape as rest',()=>{
 const edited=atlasBuffer(snapshot(),patch),write=atlasWriter(edited,7,[0,1]);
 const frame={positionId:7,ids:[0,1],delta:Float32Array.of(0,.5,0,0,-.25,0),
  normals:Float32Array.of(0,0,1,0,1,0)};
 const output=write(frame);
 assert.deepEqual([...new Float32Array(output,48,6)],[1,1.5,1,2.25,2.25,1]);
 assert.equal(write(frame),output);
 assert.deepEqual([...new Float32Array(output,48,6)],[1,1.5,1,2.25,2.25,1]);
 frame.delta.fill(0);
 assert.deepEqual(write(frame),edited);
 assert.deepEqual(edited,atlasBuffer(snapshot(),patch));
 assert.throws(()=>write({...frame,ids:[1,0]}));
});
test('only matching original revisions can restore approved V5 settings',()=>{
 const settings={...defaults,profile:'Teardrop',size:2,lift:-1,spacing:1,spread:1,width:1,asymmetry:-1,
  projection:-1,lower:1,flank:-1,clavicle:1,rib:-1,strokes:[[10,1000,250,12,0,1,65,1]]};
 assert.deepEqual(restoreAtlas({revision,settings:{...settings,extra:1}},revision),settings);
 assert.equal(restoreAtlas({revision,settings},'b'.repeat(64)),null);
 for(const bad of [{size:2.01},{size:.54},{strength:-.1},{lift:1.1},{spacing:-1.1},{upper:null},{profile:'__proto__'},
  {spread:-.1},{spread:1.1},{width:1.1},{projection:-1.1},{lower:1.5},{asymmetry:1.2},{flank:false},
  {clavicle:NaN},{rib:-2},{strokes:[[1,2,3,4,5,6,7,8]]}]){
  assert.equal(restoreAtlas({revision,settings:{...settings,...bad}},revision),null);
 }
 assert.equal(atlasCopy({}),false);
 assert.equal(atlasCopy({atlasV5:{}}),true);
 assert.equal(atlasCopy({editInfo:{atlasV5:{}}}),true);
});
test('preview queue collapses slider changes, ignores late responses and stops on close',async()=>{
 const sent=[],shown=[],errors=[],finish=[];
 const q=atlasQueue(v=>new Promise((res,rej)=>{sent.push(v);finish.push({res,rej})}),
  value=>shown.push(value),e=>errors.push(e));
 q.send(1);q.send(2);q.send(3);
 assert.deepEqual(sent,[1]);
 finish[0].res(1);await tick();
 assert.deepEqual(sent,[1,3]);assert.deepEqual(shown,[]);
 finish[1].res(3);await tick();assert.deepEqual(shown,[3]);
 q.send(4);q.cancel();finish[2].rej(Error('closed'));await tick();
 assert.deepEqual(errors,[]);
});
test('live drag starts immediately, samples only its own gesture and accepts only the last solve',async()=>{
 const calls=[],renders=[],accepted=[],finished=[];
 const q=atlasQueue(value=>new Promise(resolve=>{calls.push(value);finished.push(resolve)}),
  value=>accepted.push(value),assert.fail,value=>renders.push(value));
 const size={},width={};
 q.send(1,size);q.send(2,size);q.send(3,size);
 assert.deepEqual(calls,[1]);
 finished.shift()(1);await tick();
 assert.deepEqual(renders,[1]);assert.deepEqual(accepted,[]);
 assert.deepEqual(calls,[1,3]);
 q.send(4,width);finished.shift()(3);await tick();
 assert.deepEqual(renders,[1]);
 finished.shift()(4);await tick();
 assert.deepEqual(accepted,[4]);
 q.send(5,width);q.send(6,width);q.cancel();finished.shift()(5);await tick();
 assert.deepEqual(renders,[1]);assert.deepEqual(accepted,[4]);
});
function setup(t,document){
 const store=new Map();
 const env={document,window:{GNM_LANG:{bind(){return ()=>{}},t:s=>s},addEventListener(){}},
  localStorage:{getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)}};
 for(const [id,value] of Object.entries(env)){
  const old=Object.getOwnPropertyDescriptor(globalThis,id);
  Object.defineProperty(globalThis,id,{configurable:true,value});
  t.after(()=>{if(old)Object.defineProperty(globalThis,id,old);else delete globalThis[id]});
 }
 return store;
}
test('V5 starts off, gates pre-texture fitting by auto, restores legacy order and leaves V4 alone',t=>{
 const nodes=new Map();
 function by(id){
  if(!nodes.has(id))nodes.set(id,{querySelector:()=>by(id+'-child'),querySelectorAll:()=>[],replaceChildren(){},append(){}});
  return nodes.get(id);
 }
 const store=setup(t,{getElementById:by,createElement:()=>({})});
 store.set('tensora.lab.bust-lines.v5','true');
 const lab=createLab(()=>{});lab.bindWorkspace();lab.attach();
 assert.match(sculptTools(),/id="openAtlasV5"/);
 assert.doesNotMatch(labPanel(),/atlasV5Enabled/);
 assert.equal(by('atlasPrefit').checked,false);
 assert.deepEqual(lab.generationHeaders(true),{});
 by('atlasPrefit').onchange({target:{checked:true}});
 assert.equal(lab.bustTopo(),false);
 assert.deepEqual(lab.generationHeaders(false),{});
 assert.deepEqual(lab.generationHeaders(true),{'X-Studio-Atlas-Prefit':'1'});
 by('labReset').onclick();
 assert.deepEqual(createLab(()=>{}).generationHeaders(true),{'X-Studio-Atlas-Prefit':'1'});
 by('atlasPrefit').onchange({target:{checked:false}});
 assert.deepEqual(createLab(()=>{}).generationHeaders(true),{});
 by('lab-photoFit').onchange({target:{checked:true}});
 assert.equal(createLab(()=>{}).photoFit(),true);
 by('labReset').onclick();assert.equal(createLab(()=>{}).photoFit(),false);
});
test('V5 opens the job GLB, auto-fits, compares, restores and saves the accepted revision',async t=>{
 const nodes=new Map(),requests=[],frames=[],copies=[];
 function element(){
  return {setAttribute(){},dataset:{},classList:{toggle(){}},children:[],
   append(...items){this.children.push(...items);this.value??=items[0]?.value},
   replaceChildren(){this.children=[];delete this.value}};
 }
 function node(name){
  if(!nodes.has(name))nodes.set(name,{...element(),
    parentElement:{querySelector:()=>node(name+'-out')}});
  return nodes.get(name);
 }
 const save=node('save');save.dataset.write='save';
 const root={...node('panel'),querySelector:q=>q==='#av-brush'?null:node(q),querySelectorAll:q=>q==='[data-write]'?[save]:[],
  replaceChildren(){this.innerHTML=''}};
 const store=setup(t,{createElement:element});
 window.GNM_LANG.current=()=>'ko';
 const job={id:'1'.repeat(32)},copy={id:'2'.repeat(32)};
 const overlays=[];
 const viewer={sculptInteraction(){},sculptSnapshot:snapshot,sculptZones:frame=>overlays.push(frame),
  sculpt:buffer=>frames.push(buffer),dispose(){}};
 let editor;
 const api={viewer,root,onSaved:value=>{copies.push(value);editor.dispose()},
  get:async(id,name)=>{assert.equal(id,job.id);assert.equal(name,'model.glb');return {arrayBuffer:snapshot}},
  req:async(url,options)=>{
   assert.equal(options.method,'POST');assert.equal(options.headers['X-Studio-Atlas-V5'],'1');
   assert.equal(options.headers['Content-Type'],'application/json');
   const body=JSON.parse(options.body);
   requests.push({url,body});
   const {revision:_,...settings}=body;
   return {json:async()=>url.endsWith('/save')?copy:{...patch,revision,settings,
    regionMap:body.revision?undefined:{ids:[1],narrow:[100,0,0],broad:[255,0,0]},
    motion:[1,1],motionIds:[0,1],
    report:{status:'no-views',volumeRatio:1,safetyScale:1,peripheralMoved:42,moved:settings.profile==='Original'?0:1}}};
  }
 };
 const settings={...defaults,size:2,profile:'Round',spread:1,clavicle:.3,flank:.4,rib:-.4};
 store.set('tensora.atlas-v5.v1.'+job.id,JSON.stringify({revision,settings}));
 editor=openAtlasV5(job,api);await tick();
 assert.deepEqual(requests,[{url:'atlas-v5/'+job.id+'/preview',body:defaults},
  {url:'atlas-v5/'+job.id+'/preview',body:{...settings,revision}}]);
 assert.match(root.innerHTML,/id="av-size" type="range" min="0.55" max="2"/);
 assert.equal((root.innerHTML.match(/<option value=/g)||[]).length,14);
 assert.deepEqual(frames[0],atlasBuffer(snapshot(),patch));
 assert.doesNotMatch(root.innerHTML,/av-map|data-zone=/);
 const region=node('#av-group-region'),zones=node('#av-showZones');
 zones.checked=true;region.open=true;region.ontoggle();
 assert.equal(overlays.at(-1).channel,-1);assert.equal(overlays.at(-1).spread,1);
 for(const [channel,id] of ['clavicle','flank','rib'].entries()){
  const row=node('#av-'+id).parentElement;
  row.onpointerenter();assert.equal(overlays.at(-1).channel,channel);
  row.onpointerleave();assert.equal(overlays.at(-1).channel,-1);
 }
 zones.checked=false;zones.onchange();assert.equal(overlays.at(-1),null);
 zones.checked=true;zones.onchange();assert.equal(overlays.at(-1).positionId,7);
 assert.deepEqual(editor.counts,[0,0]);
 node('#av-compare').onclick();assert.equal(frames.at(-1),null);assert.equal(save.disabled,true);assert.equal(overlays.at(-1),null);
 node('#av-compare').onclick();assert.deepEqual(frames.at(-1),frames[0]);assert.equal(save.disabled,false);
 assert.equal(overlays.at(-1).channel,-1);
 region.open=false;region.ontoggle();assert.equal(overlays.at(-1),null);
 assert.doesNotMatch(root.innerHTML,/av-viewport|<dialog/);
 for(const group of ['basic','detail','region','physics'])assert.ok(root.innerHTML.includes('id="av-group-'+group+'"'));
 const physics=node('#av-group-physics');
 physics.open=true;physics.ontoggle();
 assert.match(node('#av-neighbors').textContent,/주변 메시/);
 const counts=node('#av-neighbors').textContent;
 assert.equal(node('#av-volume').textContent,'추정 부피 1.00×');
 const enabled=node('#av-physicsEnabled');
 assert.equal(enabled.disabled,false);
 enabled.checked=true;enabled.onchange();
 node('#av-stiffness').value=.7;node('#av-stiffness').oninput();
 assert.equal(requests.length,2);
 const state=JSON.parse(store.get('tensora.atlas-v5.v1.'+job.id));
 assert.deepEqual(state.physics,{enabled:true,gravity:1,stiffness:.7,damping:.45});
 assert.deepEqual(state.settings,settings);
 physics.open=false;physics.ontoggle();
 node('#av-profile').value='Original';node('#av-profile').onchange();
 assert.equal(node('#av-volume').textContent,'추정 부피 1.00×');
 assert.equal(node('#av-neighbors').textContent,counts);
 assert.equal(save.disabled,true);
 await tick();
 assert.equal(save.disabled,true);assert.equal(enabled.disabled,false);
 assert.ok(!node('#av-clavicle').disabled);
 assert.equal(frames.at(-1),null);
 node('#av-profile').value='Round';node('#av-profile').onchange();await tick();
 assert.equal(save.disabled,false);
 await save.onclick();
 assert.deepEqual(requests.at(-1),{url:'atlas-v5/'+job.id+'/save',body:{...settings,revision}});
 assert.deepEqual(copies,[copy]);
 assert.equal(root.innerHTML,'');
 // Reopen against the same revision: both kinds of controls must come back,
 // but reset must also stop physics and restore the default neighboring blend.
 editor=openAtlasV5(job,api);await tick();
 assert.equal(enabled.checked,true);
 assert.equal(node('#av-stiffness').value,.7);
 editor.reset();await tick();
 assert.deepEqual(requests.at(-1),{url:'atlas-v5/'+job.id+'/preview',body:{...defaults,revision}});
 assert.equal(enabled.checked,false);
 assert.equal(node('#av-stiffness').value,.5);
 assert.equal(node('#av-spread').value,.6);
 assert.equal(node('#av-rib').value,0);
 editor.dispose();
 const direct={...copy,editInfo:{atlasV5:{source:revision,settings}}};
 editor=openAtlasV5(direct,api);await tick();
 assert.deepEqual(requests.at(-1).body,settings);
 assert.equal(node('#av-size').value,2);
 editor.dispose();
 // A later manual edit inherited an Atlas marker, not the editable layer.
 editor=openAtlasV5({id:'3'.repeat(32),atlasV5:direct.editInfo.atlasV5},api);await tick();
 assert.deepEqual(requests.at(-1).body,{...defaults,profile:'Original'});
 editor.dispose();

 // Body controls keep their values when the user switches regions and round-trip
 // through the same state and revision as the original Atlas controls.
 const bodyGroups=[
  {id:'neck',label:'목',controls:[{key:'neckWidth',label:'목 폭',limit:8}]},
  {id:'waist',label:'허리',controls:[{key:'waistWidth',label:'허리 폭',limit:12}]}
 ];
 const full={...api,bodyGroups,stage:{clientWidth:800,clientHeight:600}};
 Object.assign(viewer,{home(){},view(){},zoom(){}});
 editor=openAtlasV5({id:'4'.repeat(32)},full);await tick();
 node('#av-body').onclick();
 const parts=node('#av-body-part'),ranges=node('#av-body-ranges');
 assert.equal(node('#av-body-controls').hidden,false);
 assert.deepEqual(parts.children.map(option=>option.value),['neck','waist']);
 ranges.children[0].children[2].value=4;
 ranges.children[0].children[2].oninput();
 ranges.children[0].children[2].onchange();
 await tick();
 assert.deepEqual(requests.at(-1).body.bodyValues,{neckWidth:4});
 parts.value='waist';parts.onchange();
 assert.equal(ranges.children[0].children[2].id,'av-body-waistWidth');
 ranges.children[0].children[2].value=-6;
 ranges.children[0].children[2].oninput();
 ranges.children[0].children[2].onchange();
 await tick();
 assert.deepEqual(requests.at(-1).body.bodyValues,{neckWidth:4,waistWidth:-6});
 editor.step('undo');await tick();
 assert.deepEqual(requests.at(-1).body.bodyValues,{neckWidth:4});
 editor.step('redo');await tick();
 assert.deepEqual(requests.at(-1).body.bodyValues,{neckWidth:4,waistWidth:-6});
 await save.onclick();
 const saved=requests.at(-1).body;
 assert.deepEqual(saved.bodyValues,{neckWidth:4,waistWidth:-6});
 assert.match(requests.at(-1).url,/\/save$/);
 const reopened={id:'5'.repeat(32),editInfo:{atlasV5:{source:revision,settings:saved}}};
 editor=openAtlasV5(reopened,full);await tick();
 assert.equal(node('#av-body-controls').hidden,false);
 assert.deepEqual(requests.at(-1).body.bodyValues,saved.bodyValues);
 editor.dispose();
});
