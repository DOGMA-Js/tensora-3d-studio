import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeHairV10,hairV10Headers,labPanel,normalizeLab,limbHeaders,normalizeLimbs} from '../static/lab.js';

test('hair V10 starts off by default and rejects invalid stored values safely',()=>{
 for(const bad of [undefined,null,[],{enabled:'true',style:'x',parting:'y',color:'z',quality:'extreme'}]){
  const norm=normalizeHairV10(bad);
  assert.deepEqual(norm,{enabled:false,style:'bob',parting:'part50',color:'brown',quality:'standard'});
  assert.deepEqual(hairV10Headers(norm),{});
 }
 const row=labPanel().match(/<input id="lab-hairV10"[^>]*>/)?.[0];
 assert.ok(row,'missing lab-hairV10 switch');
 assert.match(row,/role="switch"/);
 assert.doesNotMatch(row,/checked/);
 for(const st of ['straight','bob','layered','equal30']){
  assert.ok(labPanel().includes(`name="lab-hair-style" value="${st}"`),'missing style option '+st);
 }
 for(const q of ['standard','high','ultra']){
  assert.ok(labPanel().includes(`name="lab-hair-quality" value="${q}"`),'missing quality option '+q);
 }
});

test('hair V10 emits headers only when enabled and restores cleanly when toggled off',()=>{
 const on=normalizeHairV10({enabled:true,style:'layered',parting:'part60-left',color:'blonde',quality:'high'});
 assert.deepEqual(on,{enabled:true,style:'layered',parting:'part60-left',color:'blonde',quality:'high'});
 assert.deepEqual(normalizeHairV10(JSON.parse(JSON.stringify(on))),on);
 assert.deepEqual(hairV10Headers(on),{
  'X-Studio-Hair-V10':'1',
  'X-Studio-Hair-Style':'layered',
  'X-Studio-Hair-Parting':'part60-left',
  'X-Studio-Hair-Color':'blonde',
  'X-Studio-Hair-Quality':'high'
 });
 assert.deepEqual(hairV10Headers({...on,enabled:false}),{});
 // Does not leak into preview or limb experiments
 assert.deepEqual(normalizeLab({hairV10:on}),{guide:false,light:false});
 assert.deepEqual(limbHeaders(normalizeLimbs({hairV10:on})),{});
});
