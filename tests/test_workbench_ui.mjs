import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {faceDirs} from '../static/combined.js';
import vm from 'node:vm';
import {defaultCameraDistance,savedCameraDistance,verticalFov} from '../static/inspector.js';

// Minimal DOM doubles intentionally exercise only the controller contract,
// without adding a browser runtime dependency to Studio's distribution.
const script=readFileSync(new URL('../static/workbench.js',import.meta.url),'utf8');
function fixture(width=1440,height=900,hover=true){
 const nodes=[],observers=[];let active=null;
 const classes=()=>{const set=new Set;return {toggle(k,v){if(v===undefined)v=!set.has(k);v?set.add(k):set.delete(k);return v},contains:k=>set.has(k)}};
 const el=(id,dataset={},parent=null,rect={left:0,top:0,width:30,height:32})=>{const attr=new Map,handlers={};const node={
  id,dataset,parent,hidden:false,disabled:false,textContent:'',classList:classes(),style:{},
  setAttribute:(k,v)=>attr.set(k,String(v)),getAttribute:k=>attr.get(k)||null,
  addEventListener:(k,fn)=>{(handlers[k]??=[]).push(fn)},fire:(k,e={})=>handlers[k]?.forEach(fn=>fn(e)),
  contains(x){for(let p=x;p;p=p.parent)if(p===this)return true;return false},
  focus(){if(active!==this){active=this;this.fire('focus',{target:this})}},scrollIntoView(){this.scrolled=true},
  getBoundingClientRect(){const left=parseFloat(this.style.left??rect.left),top=parseFloat(this.style.top??rect.top);return {left,top,width:rect.width,height:rect.height,right:left+rect.width,bottom:top+rect.height}},
  closest(selector){for(let p=this;p;p=p.parent)if(match(p,selector))return p;return null},
  querySelectorAll(selector){return nodes.filter(x=>x!==this&&this.contains(x)&&match(x,selector))},
  click(event={}){if(!this.disabled){this.clicks=(this.clicks||0)+1;fireClick(this,event)}}
 };nodes.push(node);return node};
 function match(n,s){
  if(s==='.wb-menubar')return n.id==='menubar';
  if(s==='#compareBox button.selected')return n.id==='compareSelected';
  if(s==='#compareBox button')return n.id==='compareSelected';
  if(s.startsWith('#'))return n.id===s.slice(1);
  if(s==='[data-wb-menu]')return n.dataset.wbMenu!=null;
  if(s==='[data-wb-category]')return n.dataset.wbCategory!=null;
  if(s==='[data-wb-back]')return n.dataset.wbBack!=null;
  if(s==='[data-wb-action]')return n.dataset.wbAction!=null;
  if(s==='button[data-wb-tool]')return n.dataset.wbTool!=null&&n.id!=='body';
  if(s==='[data-wb-tool="generate"]')return n.dataset.wbTool==='generate';
  return false;
 }
 const body=el('body',{wbTool:'generate'}),bar=el('menubar',{},body);
 const logo=el('wbMenu-main',{wbMenu:'wbPanel-main'},bar,{left:12,top:8,width:36,height:39});
 const root=el('wbPanel-main',{},bar,{left:12,top:54,width:166,height:158});
 const file=el('wbCategory-file',{wbCategory:'wbSubmenu-file'},root,{left:17,top:59,width:154,height:35}),view=el('wbCategory-view',{wbCategory:'wbSubmenu-view'},root,{left:17,top:96,width:154,height:35});
 const fp=el('wbSubmenu-file',{},root,{left:177,top:54,width:236,height:124}),vp=el('wbSubmenu-view',{},root,{left:177,top:91,width:236,height:124});
 const fileBack=el('fileBack',{wbBack:''},fp),viewBack=el('viewBack',{wbBack:''},vp);fileBack.hidden=viewBack.hidden=true;
 const saveItem=el('saveItem',{wbAction:'#save'},fp),pastItem=el('pastItem',{wbAction:'#past'},fp);
 const fitItem=el('fitItem',{wbAction:'#fit'},vp);
 const tool={};for(const k of ['generate','sculpt-face','sculpt-body','rig','hair','compare','review','export'])tool[k]=el(k,{wbTool:k},body);
 const sculpt=el('sculptTab',{meshMode:''},body);sculpt.disabled=true;
 const mesh=el('meshTab',{},body),rig=el('rigToggle',{},body);mesh.setAttribute('aria-pressed','true');rig.setAttribute('aria-pressed','false');rig.disabled=true;
 const future=el('futurePane',{},body);future.hidden=true;el('futureTitle',{},future);el('futureDescription',{},future);el('futureReturn',{},future);
 const compare=el('compareBox',{},body);compare.hidden=true;el('compareSelected',{},compare);
 for(const id of ['save','past','fit','reviewOpen','connected','dimensions','titleplate','rigTabLabel','wbMode','wbGeometry','wbConnection','wbInspectorToggle'])el(id,{},body);
 const by=id=>nodes.find(n=>n.id===id);
 by('save').disabled=true;by('titleplate').hidden=true;by('connected').textContent='Ready';
 const document={body,readyState:'complete',get activeElement(){return active},querySelector:s=>nodes.find(x=>match(x,s))||null,querySelectorAll:s=>nodes.filter(x=>match(x,s)),getElementById:by};
 const handlers={};document.addEventListener=(k,fn)=>{(handlers[k]??=[]).push(fn)};
 function fireClick(target,details={}){const e={target,detail:1,...details};for(let p=target;p;p=p.parent)p.fire('click',e);handlers.click?.forEach(fn=>fn(e))}
 const key=(target,key)=>{const e={target,key,stopped:false,preventDefault(){},stopPropagation(){this.stopped=true}};handlers.keydown?.forEach(fn=>fn(e));return e};
 const window={innerWidth:width,innerHeight:height,matchMedia:q=>({matches:q==='(max-width: 920px)'?width<=920:hover}),GNM_LANG:{t:x=>x},addEventListener(){}};
 const ctx=vm.createContext({document,window,MutationObserver:class{constructor(fn){observers.push(fn)}observe(){}},queueMicrotask,setTimeout,clearTimeout});
 vm.runInContext(script,ctx);
 const tick=async()=>{observers.forEach(fn=>fn());await Promise.resolve()};
 return {by,tool,body,mesh,rig,future,root,logo,fp,vp,file,view,fileBack,viewBack,saveItem,pastItem,fitItem,key,tick,document,window};
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
test('logo opens categories only; ArrowRight enters submenu; two-level Escape and focus',()=>{
 const f=fixture();assert.equal(f.saveItem.disabled,true);
 f.logo.focus();f.key(f.logo,'ArrowDown');assert.equal(f.root.hidden,false);assert.equal(f.document.activeElement,f.file);assert.equal(f.fp.hidden,true);assert.equal(f.vp.hidden,true);
 f.key(f.file,'ArrowRight');assert.equal(f.fp.hidden,false);assert.equal(f.document.activeElement,f.pastItem);
 assert.equal(f.key(f.pastItem,'Escape').stopped,true);assert.equal(f.fp.hidden,true);assert.equal(f.root.hidden,false);assert.equal(f.document.activeElement,f.file);
 f.key(f.file,'Escape');assert.equal(f.root.hidden,true);assert.equal(f.document.activeElement,f.logo);
 f.logo.click();assert.equal(f.root.hidden,false);assert.equal(f.fp.hidden,true);f.logo.click();assert.equal(f.root.hidden,true);
});
test('hover flyout delay preserves crossing; enabled proxy defers original action',async()=>{
 const f=fixture();f.logo.click();f.file.fire('pointerenter',{pointerType:'mouse'});assert.equal(f.fp.hidden,false);assert.equal(f.fp.dataset.wbPlacement,'right');
 f.view.fire('pointerenter',{pointerType:'mouse'});f.fp.fire('pointerenter',{pointerType:'mouse'});await wait(195);assert.equal(f.fp.hidden,false);assert.equal(f.vp.hidden,true);
 f.view.fire('pointerenter',{pointerType:'mouse'});await wait(195);assert.equal(f.fp.hidden,true);assert.equal(f.vp.hidden,false);
 f.file.fire('pointerenter',{pointerType:'mouse'});await wait(195);assert.equal(f.fp.hidden,false);
 f.by('save').disabled=false;await f.tick();f.saveItem.click();assert.equal(f.by('save').clicks,undefined);assert.equal(f.root.hidden,true);await wait(0);assert.equal(f.by('save').clicks,1);
});
test('keyboard category movement and leaf navigation, outside dismissal',()=>{
 const f=fixture();f.logo.focus();f.key(f.logo,'ArrowDown');f.key(f.file,'ArrowDown');assert.equal(f.document.activeElement,f.view);assert.equal(f.vp.hidden,false);
 f.key(f.view,'ArrowRight');assert.equal(f.document.activeElement,f.fitItem);f.key(f.fitItem,'ArrowLeft');assert.equal(f.vp.hidden,true);assert.equal(f.document.activeElement,f.view);assert.equal(f.root.hidden,false);
 f.by('dimensions').click();assert.equal(f.root.hidden,true);
});
test('touch does not open on focus/hover; compact submenu back is reachable within viewport',()=>{
 const f=fixture(320,640,false);f.logo.fire('pointerdown',{pointerType:'touch'});f.logo.click({pointerType:'touch'});
 f.file.fire('pointerenter',{pointerType:'touch'});f.file.fire('pointerenter',{pointerType:'mouse'});f.file.focus();assert.equal(f.fp.hidden,true);
 f.file.fire('pointerdown',{pointerType:'touch'});f.file.focus();assert.equal(f.fp.hidden,true);
 f.file.click({pointerType:'touch'});assert.equal(f.fp.hidden,false);assert.equal(f.fp.dataset.wbPlacement,'compact');assert.equal(f.root.dataset.wbCompact,'true');assert.equal(f.fileBack.hidden,false);assert.ok(f.fp.getBoundingClientRect().right<=312);
 f.fileBack.click();assert.equal(f.fp.hidden,true);assert.equal(f.root.hidden,false);assert.equal(f.root.dataset.wbCompact,'false');assert.equal(f.document.activeElement,f.file);
 f.view.fire('pointerdown',{pointerType:'touch'});f.view.focus();f.view.click({pointerType:'touch'});assert.equal(f.vp.hidden,false);f.viewBack.click();assert.equal(f.vp.hidden,true);
});
test('both export entry points clear the overlay on narrow screens only',async()=>{
 for(const width of [390,920,921,1440]){
  const f=fixture(width,844,width>920);
  const save=f.by('save'),toggle=f.by('wbInspectorToggle');
  save.disabled=false;await f.tick();
  for(const source of ['rail','menu']){
   f.tool.generate.click();await wait(0);
   assert.equal(toggle.getAttribute('aria-expanded'),'true');
   const count=save.clicks||0;
   if(source==='rail')f.tool.export.click();
   else{f.logo.click();f.file.click();f.saveItem.click()}
   await wait(0);
   assert.equal(save.clicks,count+1);
   assert.equal(f.body.classList.contains('wb-inspector-open'),width>920,source+' at '+width);
   assert.equal(toggle.getAttribute('aria-expanded'),String(width>920));
  }
 }
});
test('unavailable export keeps the inspector open',async()=>{
 const f=fixture(390,844,false);
 f.tool.generate.click();await wait(0);
 f.tool.export.click();await wait(0);
 assert.equal(f.by('save').clicks,undefined);
 assert.equal(f.body.classList.contains('wb-inspector-open'),true);
});
test('hybrid touch logo suppresses compatibility mouse hover but explicit keyboard can open',()=>{
 const f=fixture(1440,900,true);f.logo.fire('pointerdown',{pointerType:'touch'});f.logo.click({pointerType:'mouse'});
 f.file.fire('pointerenter',{pointerType:'mouse'});f.file.focus();assert.equal(f.root.hidden,false);assert.equal(f.fp.hidden,true);
 f.key(f.file,'ArrowRight');assert.equal(f.fp.hidden,false);assert.equal(f.document.activeElement,f.pastItem);
 f.key(f.pastItem,'Escape');assert.equal(f.fp.hidden,true);assert.equal(f.root.hidden,false);
});
test('future pane is a placeholder; original rig state, footer and disabled controls mirror',async()=>{
 const f=fixture();assert.equal(f.tool.rig.disabled,true);assert.equal(f.tool.compare.disabled,true);
 f.tool.hair.click();assert.equal(f.future.hidden,false);assert.equal(f.body.dataset.wbTool,'hair');assert.equal(f.by('futureTitle').textContent,'헤어 디자인');
 f.by('connected').textContent='Recovered';f.by('titleplate').hidden=false;f.by('dimensions').textContent='123 triangles';await f.tick();
 assert.equal(f.by('wbConnection').textContent,'Recovered');assert.equal(f.by('wbGeometry').textContent,'123 triangles');assert.equal(f.body.dataset.wbTool,'hair');
 f.by('futureReturn').click();await new Promise(resolve=>setTimeout(resolve,0));assert.equal(f.future.hidden,true);assert.equal(f.by('meshTab').clicks,1);
 f.rig.disabled=false;f.rig.setAttribute('aria-pressed','true');f.mesh.setAttribute('aria-pressed','false');await f.tick();
 assert.equal(f.body.dataset.wbTool,'rig');assert.equal(f.tool.rig.disabled,false);
 f.rig.disabled=true;f.rig.setAttribute('aria-pressed','false');await f.tick();assert.equal(f.body.dataset.wbTool,'generate');assert.equal(f.tool.rig.disabled,true);
});

test('sculpt tools select the requested area and disable body mode on portraits',async()=>{
 const f=fixture(),tab=f.by('sculptTab'),face=f.tool['sculpt-face'],body=f.tool['sculpt-body'];
 assert.ok(face.disabled&&body.disabled);
 tab.disabled=false;tab.dataset.meshMode='face';await f.tick();
 assert.equal(face.disabled,false);assert.equal(body.disabled,true);
 tab.addEventListener('click',()=>{
  tab.dataset.sculptArea=tab.dataset.requestArea;tab.setAttribute('aria-pressed','true');
 });
 face.click();await f.tick();
 assert.equal(f.body.dataset.wbTool,'sculpt-face');assert.equal(face.getAttribute('aria-pressed'),'true');
 tab.dataset.meshMode='body';await f.tick();
 body.click();await f.tick();
 assert.equal(f.body.dataset.wbTool,'sculpt-body');assert.equal(tab.dataset.requestArea,undefined);
 assert.equal(body.getAttribute('aria-pressed'),'true');assert.equal(face.getAttribute('aria-pressed'),'false');
});

// User-facing navigation language is independent of the structural menu terms.
test('global menu labels use Main menu / 전체 메뉴 and an accessible return action',()=>{
 const html=readFileSync(new URL('../static/index.html',import.meta.url),'utf8');
 const i18n=readFileSync(new URL('../static/i18n.js',import.meta.url),'utf8');
 const menu=html.slice(html.indexOf('<div class="wb-menubar"'),html.indexOf('<div class="studioMark"'));
 assert.doesNotMatch(menu,/대메뉴|소메뉴|작업실 메뉴/);
 assert.match(menu,/class="wb-menubar" role="menubar" aria-label="전체 메뉴"/);
 assert.match(menu,/id="wbMenu-main"[^>]+aria-label="전체 메뉴" title="전체 메뉴"/);
 const back=[...menu.matchAll(/data-wb-back aria-label="전체 메뉴로 돌아가기" title="전체 메뉴로 돌아가기" hidden>[^\n]*?<span>전체 메뉴<\/span><\/button>/g)];
 assert.equal(back.length,4);
 assert.deepEqual([...menu.matchAll(/class="wb-menu-category"[^>]+><i[^>]+><\/i><span>([^<]+)<\/span>/g)].map(x=>x[1]),['파일','편집','보기','설정']);
 const actions=[...menu.matchAll(/data-wb-action="([^"]+)"/g)].map(m=>m[1]);
 assert.equal(actions.length,28);
 assert.equal(new Set(actions).size,26);
 assert.equal(actions.filter(id=>id==='#sculptTab').length,1);
 assert.equal(actions.filter(id=>id==='#conn').length,3);
 assert.match(menu,/data-wb-action="#conn" data-wb-lab>.*?<span>실험실<\/span>/);
 assert.match(menu,/data-wb-action="#conn" data-wb-motion>.*?<span>애니메이션<\/span>/);
 assert.match(i18n,/"전체 메뉴":\["Main menu", "メインメニュー", "主菜单"\]/);
 assert.match(i18n,/"전체 메뉴로 돌아가기":\["Back to main menu", "メインメニューに戻る", "返回主菜单"\]/);
 assert.doesNotMatch(i18n,/"대메뉴로 돌아가기"|"작업실 메뉴"/);
});

// Drive the same two mode-button handlers as the workbench, without saving images to disk.
function photoEditor(files, mode='combined') {
 const source=readFileSync(new URL('../static/app.js',import.meta.url),'utf8');
 const buttons=['combined','face'].map(mode=>({dataset:{mode}}));
 const nodes={'#textureMode':{},'#textureDistance':{},'#textureFov':{},'#headPitch':{value:4},'#headOffset':{value:-9},'#skinCheck':{checked:false},'#autoCheck':{},'.fields':{}};
 nodes['#distanceInput']={value:defaultCameraDistance(mode==='combined'),
  get valueAsNumber(){return Number(this.value)}};
 const ctx=vm.createContext({
  files,mode,faceDirs,defaultCameraDistance,parkedBody:null,busy:'',demo:false,accept:true,
  $:id=>nodes[id],all:()=>buttons,safe:fn=>fn,enter(){},dirty(){},
  restoreShape(m){ctx.mode=m},confirmUnsavedEdit:async()=>ctx.accept
 });
 vm.runInContext(source.slice(source.indexOf('function restoreProjection('),source.indexOf("on('headReset'")),ctx);
 vm.runInContext(source.slice(source.indexOf('function blank('),source.indexOf('async function saveRigState(')),ctx);
 vm.runInContext(source.slice(source.indexOf("all('[data-mode]').forEach(b=>b.onclick"),source.indexOf('function validate(f)')),ctx);
 return {ctx,go:m=>buttons.find(b=>b.dataset.mode===m).onclick(),nodes};
}
test('the portrait default uses 220 cm while explicit distances can be restored',async()=>{
 const {go,nodes}=photoEditor([]);
 assert.equal(nodes['#distanceInput'].value,200);
 await go('face');
 assert.equal(nodes['#distanceInput'].value,220);
 nodes['#distanceInput'].value=155.1;
 await go('combined');
 assert.equal(nodes['#distanceInput'].value,155.1);
 assert.equal(savedCameraDistance({distance:200},false),220);
 assert.equal(savedCameraDistance({distance:155,portraitLab:{cameraDistance:true}},false),155);
});

test('portrait reuses lens values and never inherits body removal',async()=>{
 const {ctx,go,nodes}=photoEditor([]);
 ctx.restoreProjection({textureMode:'project',textureDistance:220,textureFov:10});
 await go('face');
 assert.equal(nodes['#textureMode'].value,'project');
 assert.equal(nodes['#textureDistance'].value,220);
 assert.equal(nodes['#textureFov'].value,10);
 await go('combined');
 ctx.restoreProjection({textureMode:'remove'});
 await go('face');
 assert.equal(nodes['#textureMode'].value,'auto');
});

test('switching modes projects only head slots and preserves the original upload references',async()=>{
 const originals=Array.from({length:12},(_,i)=>({_reuse:{job:'history',slot:i}}));
 const {ctx,go,nodes}=photoEditor(originals);
 await go('face');
 assert.deepEqual(faceDirs.map(d=>ctx.files[d]),originals.slice(8));
 assert.equal(ctx.files.filter(Boolean).length,4);
 const replacement={name:'new-left.png'};
 ctx.files[2]=replacement;
 ctx.files[4]=null;
 await go('combined');
 for(let i=0;i<12;i++)assert.equal(ctx.files[i],i===9?replacement:i===10?undefined:originals[i]);
 assert.equal(nodes['#skinCheck'].checked,false);
 assert.equal(nodes['#headPitch'].value,4);
 assert.equal(nodes['#headOffset'].value,-9);
 await go('face');
 assert.equal(ctx.files[2],replacement);
 assert.equal(ctx.files[4],undefined);
 ctx.blank('face',true);
 await go('combined');
 assert.deepEqual(Array.from(ctx.files),originals.slice(0,8));
});
test('sparse photos retain camera direction without filling missing head slots from body photos',async()=>{
 const {ctx,go,nodes}=photoEditor(['body-front',,'body-side']);
 await go('face');
 assert.equal(ctx.files.filter(Boolean).length,0);
 ctx.files[6]='right';
 await go('combined');
 assert.equal(ctx.files[0],'body-front');
 assert.equal(ctx.files[2],'body-side');
 assert.equal(ctx.files[8],undefined);
 assert.equal(ctx.files[11],'right');
 ctx.blank('combined',true);
 assert.equal(nodes['#headPitch'].value,0);
 assert.equal(nodes['#textureMode'].value,'auto');
 ctx.restoreHead({textureMode:'project',textureDistance:145,textureFov:12});
 assert.equal(nodes['#textureDistance'].value,145);
 assert.equal(nodes['#textureFov'].value,12);
 assert.equal(nodes['#textureMode'].value,'project');
 assert.equal(nodes['#headOffset'].value,0);
 await go('face');await go('combined');
 assert.equal(ctx.files.filter(Boolean).length,0);
});
test('cancelled edits and in-progress generation leave the current input set untouched',async()=>{
 const originals=['front',,'left'];
 const {ctx,go}=photoEditor(originals,'face');
 ctx.accept=false;await go('combined');
 assert.equal(ctx.mode,'face');assert.equal(ctx.files,originals);
 ctx.accept=true;ctx.busy='fitting';await go('combined');
 assert.equal(ctx.mode,'face');assert.equal(ctx.files,originals);
 ctx.busy='';await go('combined');
 assert.deepEqual([ctx.files[8],ctx.files[9]],['front','left']);
 assert.equal(ctx.files[0],undefined);
});

test('photo fit and manual edits share a bounded undo stack with one entry per pointer drag',()=>{
 const src=readFileSync(new URL('../static/sculpt-ui.js',import.meta.url),'utf8');
 const boxes=vm.createContext({
  state:{values:{},strokes:[]},lastGesture:null,undo:[],redo:[],historyLimit:128,
  session:0,drag:null,brush:null,editable:()=>true,status(){},schedule(){},renderRows(){},showMarks(){}
 });
 vm.runInContext(src.slice(src.indexOf(' const snapshot='),src.indexOf(' function status()')),boxes);
 boxes.snapshot=vm.runInContext('snapshot',boxes);
 const write=(i,drag=null)=>{
  const before=boxes.snapshot();
  boxes.state.values.guideEarL=i;
  boxes.remember(before,drag);
 };
 const gesture={};
 for(let i=1;i<50;i++)write(i,gesture);
 assert.equal(boxes.undo.length,1);
 boxes.restore(boxes.undo,boxes.redo);
 assert.equal(boxes.state.values.guideEarL,undefined);
 boxes.restore(boxes.redo,boxes.undo);
 assert.equal(boxes.state.values.guideEarL,49);
 for(let i=1;i<=160;i++)write(i%100);
 assert.equal(boxes.undo.length,128);
 for(let i=159;i>=32;i--){
  boxes.restore(boxes.undo,boxes.redo);
  assert.equal(boxes.state.values.guideEarL,i%100);
 }
 assert.equal(boxes.redo.length,128);
 for(let i=33;i<=160;i++){
  boxes.restore(boxes.redo,boxes.undo);
  assert.equal(boxes.state.values.guideEarL,i%100);
 }
 boxes.restore(boxes.undo,boxes.redo);write(22);
 assert.equal(boxes.redo.length,0);
});

test('projection converts horizontal to vertical angles using the photo aspect ratio',()=>{
 for(const angle of [4,7.83,53.13,100]){
  assert.ok(Math.abs(verticalFov(angle,1254,1254)-angle)<1e-10);
  const portrait=verticalFov(angle,750,1000);
  assert.ok(portrait>angle);
  assert.ok(Math.abs(verticalFov(portrait,1000,750)-angle)<1e-10);
 }
});
