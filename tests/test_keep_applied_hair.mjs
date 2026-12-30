import test from 'node:test';
import assert from 'node:assert/strict';
import {createAppliedHair} from '../static/applied-hair.js';
import {labPanel,createLab} from '../static/lab.js';

function fixture(){
 const prefs={enabled:true,keep:true},errors=[];
 const hair=createAppliedHair({enabled:()=>prefs.enabled,keepAppliedHair:()=>prefs.keep,notify:e=>errors.push(e)});
 const viewer={packet:null,setAtelier(packet){
  this.packet=null;
  if(packet?.broken)throw Error('test fit failure');
  this.packet=packet;
 }};
 const model=(id,selected='model',mode='body')=>({item:{id,mode,status:'done'},selected,viewer});
 const apply=(state,style='lumi',size=20)=>{
  const packet={style,data:{byteLength:size},indices:new Uint32Array([1,2,3])};
  hair.close(state,'apply',packet,{style});
  return packet;
 };
 return {hair,prefs,viewer,errors,model,apply};
}

test('Lab stores only a strict opt-in and generation stays independent',t=>{
 const row=labPanel().match(/<input id="lab-keepAppliedHair"[^>]*>/)?.[0];
 assert.match(row,/role="switch"/);assert.doesNotMatch(row,/checked/);
 const prior=['window','localStorage'].map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)]);
 t.after(()=>{for(const [key,desc] of prior){if(desc)Object.defineProperty(globalThis,key,desc);else delete globalThis[key]}});
 globalThis.window={addEventListener(){}};
 let value;
 Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:k=>k==='tensora.lab.settings.v1'?JSON.stringify({keepAppliedHair:value}):null}});
 const baseline=createLab(()=>{}).generationHeaders(true);
 for(value of [undefined,false,'true',1,null,true]){
  const lab=createLab(()=>{});
  assert.equal(lab.keepAppliedHair(),value===true);
  assert.equal(lab.atelierEnabled(),false);
  assert.deepEqual(lab.generationHeaders(true),baseline);
 }
});

test('only the last applied capture returns for the same result and variant, never a draft',()=>{
 const {hair,viewer,model,apply}=fixture();
 const a=model('a'),b=model('b'),base=model('a','base');
 const one=apply(a);hair.close(a,'close',undefined,{style:'unsaved'});
 hair.release();assert.equal(viewer.packet,null);assert.equal(hair.project,null);
 for(const other of [base,b,model('a','model','face'),model('copy')]){
  hair.restore(other);assert.equal(hair.applied,false);assert.equal(hair.project,null);
 }
 const two=apply(b,'pixie');hair.release();
 hair.restore(model('a'));assert.equal(viewer.packet,one);assert.deepEqual(hair.project,{style:'lumi'});
 const three=apply(a,'braid');hair.release();
 hair.restore(b);assert.equal(viewer.packet,two);hair.release();
 hair.restore(a);assert.equal(viewer.packet,three);hair.close(a,'remove',null,{style:'braid'});
 hair.release();hair.restore(a);assert.equal(viewer.packet,null);
 hair.restore(b);assert.equal(viewer.packet,two);
});

test('off, on, off clears cached and restored previews but respects a manual application',()=>{
 const {hair,prefs,viewer,model,apply}=fixture();
 const a=model('a'),b=model('b');
 prefs.keep=false;apply(a);hair.release();hair.restore(a);assert.equal(hair.applied,false);
 const manual=apply(a);prefs.keep=true;hair.sync();hair.release();
 apply(b,'pixie');hair.release();hair.restore(a);assert.equal(viewer.packet,manual);
 prefs.keep=false;hair.sync();assert.equal(viewer.packet,null);hair.release();
 prefs.keep=true;hair.sync();hair.restore(b);assert.equal(hair.applied,false);
 const direct=apply(a);prefs.keep=false;hair.sync();assert.equal(viewer.packet,direct);
 prefs.keep=true;hair.release();prefs.enabled=false;hair.sync();prefs.enabled=true;hair.restore(a);
 assert.equal(viewer.packet,null);
});

test('forget evicts only the deleted results and the idle buffer cap evicts oldest first',()=>{
 const {hair,viewer,model,apply}=fixture();
 for(const id of ['a','b','c']){apply(model(id),id,80*1024*1024);hair.release()}
 hair.restore(model('a'));assert.equal(hair.applied,false);
 hair.forget(new Set(['b']));hair.restore(model('b'));assert.equal(hair.applied,false);
 hair.restore(model('c'));assert.equal(viewer.packet.style,'c');
 hair.forget(new Set(['c']));hair.release();hair.restore(model('c'));assert.equal(hair.applied,false);
});

test('a failed replacement restores the previous display and a failed reattach is nonfatal',()=>{
 const {hair,viewer,model,apply,errors}=fixture();
 const state=model('a'),first=apply(state);
 assert.throws(()=>hair.close(state,'apply',{broken:true},{style:'bad'}),/fit failure/);
 assert.equal(viewer.packet,first);assert.equal(hair.project.style,'lumi');
 hair.release();first.broken=true;hair.restore(state);
 assert.equal(viewer.packet,null);assert.equal(hair.applied,false);assert.equal(hair.project.style,'lumi');
 assert.equal(errors.length,1);
});

test('saving a direct edit carries only the applied hair and rekeys its editor project',()=>{
 for(const keep of [false,true]){
  const {hair,viewer,model,prefs}=fixture();prefs.keep=keep;
  const original=model('a'),copy=model('b');
  copy.item.editOf='a';
  const packet={data:{byteLength:20},indices:new Uint32Array([1,2,3])};
  const project={model:'a-model.glb',state:{style:'lumi'},tint:'#935139'};
  hair.close(original,'apply',packet,project);
  hair.close(original,'close',undefined,{...project,tint:'#ffffff'});
  assert.equal(hair.forEdit(original,{...copy.item,editOf:'other'}),undefined);
  assert.equal(hair.forEdit(original,{...copy.item,mode:'face'}),undefined);
  const carry=hair.forEdit(original,copy.item);
  hair.release();hair.restore(copy);
  carry(model('other'));carry(model('b','base'));assert.equal(viewer.packet,null);
  carry(copy);hair.sync();assert.equal(viewer.packet,packet);
  assert.deepEqual(hair.project,{...project,model:'b-model.glb'});
  assert.equal(project.model,'a-model.glb');
  const child=model('c');child.item.editOf='b';
  const next=hair.forEdit(copy,child.item);
  hair.release();next(child);assert.equal(hair.project.model,'c-model.glb');
  hair.close(child,'remove');hair.release();hair.restore(child);assert.equal(hair.applied,false);
  hair.restore(original);assert.equal(hair.project,keep?project:null);
 }
});
