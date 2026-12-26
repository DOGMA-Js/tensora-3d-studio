import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('../static/photo-guide.js',import.meta.url),'utf8');
const {views,promptFor,labels}=vm.runInNewContext(source.slice(0,source.indexOf('function element('))+';({views,promptFor,labels})');
test('core prompt and packing instructions remain twelve views',()=>{
 assert.equal(views.length,12);
 for(const prompt of [promptFor(null,''),promptFor('zip','')]){
  assert.equal(prompt.match(/(?:Body|Head)\/0\d\.png —/g).length,12);
  assert.doesNotMatch(prompt,/Hands-|Feet-/);
 }
 for(const v of views.filter(v=>v.group==='Body')){
  assert.match(promptFor(v,''),/five anatomically distinct toes/);
  assert.match(promptFor(v,''),/palms face down/i);
 }
});
test('detail prompt keeps the same subject and four references outside the input ZIP',()=>{
 const s=promptFor('detail','adult reference A');
 assert.ok(s.startsWith(promptFor(null,'adult reference A')));
 assert.match(s,/separately outside the ZIP/);
 for(const name of ['Hands-Back','Hands-Palm','Feet-Top','Feet-Front'])assert.ok(s.includes(name+'.png'));
 for(const k of ['hands','feet']){
  const separate=promptFor(k,'adult reference A');
  assert.match(separate,/adult reference A/);
  assert.match(separate,/Body\/00.png/);
  assert.match(separate,/outside TENSORA-12-Inputs.zip/);
 }
 for(const t of Object.values(labels))assert.ok(t.hands&&t.feet&&t.detail&&t.extraHint);
});

test('head capture uses the 2.20 m protocol independently of the eight body angles',()=>{
 for(const v of views){
  const single=promptFor(v,'');
  if(v.group==='Body'){
   if([2,6].includes(v.angle))assert.match(single,/Exact profile, 90 degrees/);
   assert.doesNotMatch(single,/2\.20 m|85 degrees/);
   continue;
  }
  for(const token of ['2.20 m','0 degrees of roll','5%','80%','4096 × 4096','16 MB'])assert.ok(single.includes(token),token);
  assert.doesNotMatch(single,/eye-level|90 degrees|turn the whole person/i);
  if(v.angle===0)assert.match(single,/7\.7 cm above.*2 degrees down/);
  if(v.angle===4)assert.match(single,/180 degrees.*ear centers.*horizontally, 0 degrees/);
  if([2,6].includes(v.angle)){
   assert.match(single,/85 degrees.*7\.7 cm below.*2 degrees up/);
   assert.ok(single.includes(v.angle===2?'screen left':'screen right'));
  }
  for(const group of [null,'detail','zip'])assert.ok(promptFor(group,'').includes(v.file+' — '+v.direction));
 }
 for(const lang of Object.values(labels)){
  assert.match(lang.portrait,/2\.20 m/);
  assert.match(lang.heights,/7\.7 cm/);
  assert.equal(lang.aim.length,4);
  assert.ok(lang.attachment.includes('.md'));
 }
});
test('printable guides match all current core prompts and link the head protocol',()=>{
 const expected=[null,...views,'zip'].map(view=>promptFor(view,''));
 for(const name of ['photo-guide.ko.md','photo-guide.md']){
  const s=readFileSync(new URL('../docs/'+name,import.meta.url),'utf8').replaceAll('\r\n','\n');
  assert.ok(s.includes('(head-prompt.ko.md)'));
  const copied=Array.from(s.matchAll(/```text\n([\s\S]*?)\n```/g),m=>m[1]);
  assert.deepEqual(copied.slice(0,14),expected);
 }
});

test('resolution fallback is per file for every generation path, never for ZIP-only',()=>{
 const sizes=['4K (4096 × 4096)','2K (2048 × 2048)','1K (1024 × 1024)'];
 for(const v of [null,'detail','hands','feet',...views]){
  const text=promptFor(v,'test adult');
  assert.ok(text.includes('test adult'));
  assert.ok(text.includes('16 MB per file'));
  assert.match(text,/each view as its own square PNG/);
  assert.match(text,/Never split a grid.*upscale/);
  assert.match(text,/If 4K is unavailable.*use 2K/);
  assert.match(text,/If 2K is also unavailable.*generate at 1K/);
  assert.ok(sizes.every(s=>text.split(s).length===2));
  assert.ok(text.indexOf(sizes[0])<text.indexOf(sizes[1])&&text.indexOf(sizes[1])<text.indexOf(sizes[2]));
 }
 assert.doesNotMatch(promptFor('zip',''),/4K|2K|1K/);
 assert.match(promptFor('zip',''),/Do not generate, edit or resize/);
 for(const tip of Object.values(labels)){
  assert.match(tip.framing,/4K.*4096 × 4096.*2K.*2048 × 2048.*1K.*1024 × 1024/);
 }
 const original=readFileSync(new URL('../docs/head-prompt.ko.md',import.meta.url),'utf8');
 assert.match(original,/4K\(4096 × 4096\)[\s\S]+2K\(2048 × 2048\)[\s\S]+1K\(1024 × 1024\)/);
 assert.ok(original.includes('16 MB')&&original.includes('한 장씩')&&original.includes('확대해'));
 for(const name of ['photo-guide.ko.md','photo-guide.md']){
  const guide=readFileSync(new URL('../docs/'+name,import.meta.url),'utf8');
  const extra=Array.from(guide.replaceAll('\r\n','\n').matchAll(/```text\n([\s\S]*?)\n```/g),m=>m[1]).slice(14);
  assert.equal(extra.length,2);
  for(const [i,kind] of ['hands','feet'].entries()){
   assert.ok(promptFor(kind,'').includes(extra[i]));
   assert.ok(sizes.every(size=>extra[i].includes(size)));
  }
 }
});
