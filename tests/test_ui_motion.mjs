import {test} from 'node:test';
import assert from 'node:assert/strict';
import {normalize,enter,cameraMotion,initMotion,storageKey} from '../static/ui-motion.js';

test('malformed preferences do not override safe defaults',()=>{
 const profile={effect:'fade',ms:320};
 const raw={enabled:0,profiles:{all:{effect:'unsafe',ms:140},bad:profile,rig:profile,
   menu:{effect:'slide',ms:0},history:{effect:'fade',ms:Infinity}}};
 assert.deepEqual(normalize(raw),{enabled:true,profiles:{all:{effect:'rise',ms:240},rig:profile}});
 assert.equal(normalize({enabled:false}).enabled,false);
});
test('each workbench tool can override the global transition without changing the others',()=>{
 const ids=['generate','combined','face','sculpt-face','sculpt-body','hair','rig','compare','review','export','history','settings','guide','workspace','menu','buttons','view','look','dialog'];
 for(const k of ids){
  const profile={effect:'none',ms:600};
  const {profiles}=normalize({profiles:{[k]:profile}});
  assert.deepEqual(profiles[k],profile);
  assert.equal(profiles.all.effect,'rise');
  assert.deepEqual(Object.keys(profiles),['all',k]);
 }
});
test('motion restarts on repeated actions, respects reduced motion and cancels when hidden',()=>{
 const events={},media={matches:false,addEventListener:(key,fn)=>events[key]=fn};
 globalThis.window={matchMedia:()=>media,addEventListener(){}};
 globalThis.document={body:{classList:{contains:()=>false},dataset:{}},
  documentElement:{classList:{toggle(){}}},getElementById:()=>null,querySelector:()=>null,
  querySelectorAll:()=>[],addEventListener:(key,fn)=>events[key]=fn};
 globalThis.MutationObserver=class{observe(){}};
 globalThis.localStorage={getItem:key=>{
  assert.equal(key,storageKey);
  return JSON.stringify({profiles:{rig:{effect:'slide',ms:580},view:{effect:'fade',ms:420},menu:{effect:'none',ms:120}}});
 }};
 initMotion();
 const calls=[];
 let cancelled=0;
 const el={animate:(frames,opts)=>{calls.push(opts.duration);return {cancel(){cancelled++}}}};
 enter(el,'menu');enter(el,'rig');enter(el,'generate');
 assert.deepEqual(calls,[580,240]);assert.equal(cancelled,1);
 assert.equal(cameraMotion().duration,420);
 media.matches=true;events.change();assert.equal(cancelled,2);
 assert.equal(cameraMotion().duration,0);
 enter(el,'rig');assert.equal(calls.length,2);
 media.matches=false;enter(el,'rig');document.hidden=true;events.visibilitychange();
 assert.equal(cancelled,3);enter(el,'rig');assert.equal(calls.length,3);
});
