import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {installResetConfirmation,resetTitle} from '../static/reset-confirm.js';

const read=name=>readFileSync(new URL('../static/'+name,import.meta.url),'utf8');

// Exercise the production capture listener and its one-click approval, with
// a tiny top-layer fixture. The browser suite also drives native Esc/focus.
function fixture(t){
 let click,dialog;
 const window={dispatchEvent(){}};
 const document={
  documentElement:{},createTreeWalker:()=>({nextNode:()=>null}),
  addEventListener(type,fn,capture){assert.equal(type,'click');assert.equal(capture,true);click=fn},
  body:{append(el){dialog=el;el.isConnected=true}},
  getElementById:id=>id==='resetConfirm'?dialog:null,
  createElement(tag){
   assert.equal(tag,'dialog');
   const cancel={},accept={},title={},label={};
   return {cancel,accept,title,label,setAttribute(){},
    querySelector:s=>s==='h2'?title:label,querySelectorAll:()=>[cancel,accept],
    showModal(){this.open=true},close(){this.open=false},remove(){this.isConnected=false;dialog=null}};
  }
 };
 vm.runInNewContext(read('i18n.js'),{window,document,NodeFilter:{SHOW_ELEMENT:1,SHOW_TEXT:4},CustomEvent:class {}});
 globalThis.document=document;globalThis.window=window;
 t.after(()=>{delete globalThis.document;delete globalThis.window});
 installResetConfirmation();
 function button(id,group=''){
  const host=group==='atelier'?{closest:s=>s==='#atelierDialog'}:null;
  return {id,localName:'button',isConnected:true,disabled:false,count:0,
   getRootNode:()=>({host}),closest:s=>group==='atlas'&&s==='.atlas-active',
   matches(s){return s===':disabled'?this.disabled:s.includes('[data-sculpt-reset]')?group==='row':s.includes('.hullReset')&&group==='hull'},
   getAttribute:()=>window.GNM_LANG.t('{0} 초기화','X'),
   click(){
    let prevented=false,stopped=false;
    const result=click({composedPath:()=>[{localName:'path'},this,document,window],
     preventDefault(){prevented=true},stopImmediatePropagation(){stopped=true}});
    assert.equal(prevented,stopped);
    if(!stopped)this.count++;
    return result;
   }};
 }
 return {button,get dialog(){return dialog},lang:window.GNM_LANG};
}

test('explicit resets prompt once, translate on each open and keep the click on cancellation from reaching the action',async t=>{
 const f=fixture(t);
 const buttons=['scale','headReset','sculptReset','rigReset','rigRest','rigZero','bmWalkReset',
  'rpResetPhoto','rpEmpty','labReset','motionDefault','motionReset','blenderReset'].map(id=>f.button(id));
 buttons.push(f.button('sculptReset','atlas'),f.button('','row'),f.button('','hull'));
 for(const id of ['reset','volumeReset','fringeReset','defaultPhys','clearStrokes','still'])buttons.push(f.button(id,'atelier'));
 for(const lang of ['ko','en','ja','zh-CN']){
  f.lang.setLanguage(lang);
  for(const b of buttons){
   const before=b.count,first=b.click();
   assert.equal(f.dialog.title.textContent,f.lang.t(resetTitle));
   const text=[f.dialog.title,f.dialog.label,f.dialog.cancel,f.dialog.accept].map(e=>e.textContent);
   assert.ok(text.every(Boolean),b.id);
   if(lang!=='ko')assert.doesNotMatch(text.join(' '),/[가-힣]/);
   const original=f.dialog;await b.click();assert.equal(f.dialog,original);
   original.oncancel({preventDefault(){}});await first;
   assert.equal(b.count,before);
   const again=b.click();f.dialog.cancel.onclick();await again;assert.equal(b.count,before);
   const last=b.click();f.dialog.accept.onclick();await last;
   assert.equal(b.count,before+1);assert.equal(f.dialog,null);
  }
 }
});

test('ordinary navigation, replay stop and unrelated buttons bypass confirmation, stale targets never replay',async t=>{
 const f=fixture(t);
 for(const id of ['fit','spin','av-rest','av-focus','rpHome','rigFocus','sculptUndo','shadowPreset','unknownReset','reset']){
  const b=f.button(id);await b.click();assert.equal(b.count,1);assert.equal(f.dialog,undefined);
 }
 for(const attr of ['disabled','isConnected']){
  const b=f.button('labReset'),pending=b.click();b[attr]=!b[attr];f.dialog.accept.onclick();await pending;
  assert.equal(b.count,0);
 }
});

test('input reset preserves unsaved sculpt on cancel, uses the rig save choice once and blocks during a save',async()=>{
 const source=read('app.js');
 let reset,asks=0,clears=0,leaves=0,approve=false;
 const buttons={};
 const $=s=>s==='#regionDialog'?null:buttons[s]??=(s==='#modal'?{addEventListener(){},removeEventListener(){}}:{});
 const ctx=vm.createContext({$,resetTitle,leaveRepair:()=>true,mode:'combined',busy:'',document:{querySelector:()=>null},
  window:{addEventListener(){},dispatchEvent(){}},Event,safe:fn=>fn,
  sculpt:{active:true,dirty:true,saving:false,leave(){leaves++}},desk:{dirty:false,markSaved(){this.dirty=false}},
  confirmReset:async label=>{asks++;assert.match(label,/조형/);return approve},
  studioDialog(title){assert.equal(title,resetTitle);asks++},closeModal(){},
  on(id,fn){if(id==='reset')reset=fn},dismissExample(){},blank(){clears++}});
 vm.runInContext(source.slice(source.indexOf('function confirmUnsavedEdit('),source.indexOf("on('createExample'")),ctx);
 ctx.sculpt.saving=true;await reset();assert.equal(asks,0);
 ctx.sculpt.saving=false;ctx.leaveRepair=()=>false;
 await reset();assert.deepEqual([asks,leaves,clears],[0,0,0]);
 ctx.leaveRepair=()=>true;await reset();assert.deepEqual([asks,leaves,clears],[1,0,0]);
 approve=true;await reset();assert.deepEqual([asks,leaves,clears],[2,0,1]);
 ctx.sculpt.active=ctx.sculpt.dirty=false;ctx.desk.dirty=true;
 const cancel=reset();buttons['#unsavedCancel'].onclick();await cancel;
 assert.deepEqual([asks,ctx.desk.dirty,clears],[3,true,1]);
 const discard=reset();buttons['#unsavedDiscard'].onclick();await discard;
 assert.deepEqual([asks,ctx.desk.dirty,clears],[4,false,2]);
});
