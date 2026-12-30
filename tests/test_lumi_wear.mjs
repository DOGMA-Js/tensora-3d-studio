import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {parts,packed} from '../static/lumi/runner.js';
import {decodeBodyClip} from '../static/body-motion.js';
import {sprintAt} from '../src/viewport/lumi-stride.js';

test('Lumi equipment pack contains only the 25 wearable materials and bounded triangle indices',()=>{
 const bytes=gunzipSync(Buffer.from(packed,'base64'));
 let offset=0,triangles=0;
 assert.deepEqual(parts.map(p=>p.id),Array.from({length:25},(_,i)=>i+12));
 for(const p of parts){
  assert.match(p.name,/^[KAS]12_/);
  assert.equal(p.offset,offset);
  offset+=9*p.points;
  const size=p.points>=65536?4:2;
  assert.equal(p.indices%3,0);
  triangles+=p.indices/3;
  for(let i=0;i<p.indices;i++,offset+=size){
   if(bytes.readUIntLE(offset,size)>=p.points)assert.fail('garment index out of range');
  }
 }
 assert.equal(triangles,554988);
 assert.equal(offset,bytes.length);
});
test('Lumi sprint preserves cadence, distance, loop, flight phase and alternating grip',()=>{
 const read=name=>readFileSync(new URL('../presets/body-motion/'+name,import.meta.url));
 const catalog=JSON.parse(read('catalog.json')),group=catalog.groups.find(g=>g.id==='lumi-sprint');
 assert.equal(group.category,'jog');
 const bytes=read(group.variants[0].id+'.bin');
 const {data,duration,frames}=decodeBodyClip(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length));
 assert.equal(frames,193);assert.ok(Math.abs(duration-4*.43)<1e-6);
 const stride=48*259;
 for(let k=0;k<frames-48;k++){
  const offset=k*259;
  assert.ok(Math.abs(data[offset+stride+2]-data[offset+2]-3.72)<2e-6);
  for(let j=3;j<259;j+=4){
   let dot=0;
   for(let i=0;i<4;i++)dot+=data[offset+j+i]*data[offset+stride+j+i];
   assert.ok(Math.abs(Math.abs(dot)-1)<1e-5);
  }
 }
 assert.equal(sprintAt(0).height,0);assert.ok(sprintAt(15/48).height>.18);
 assert.deepEqual(sprintAt(0),sprintAt(1));
 assert.deepEqual(sprintAt(.25).grip,sprintAt(.75).grip.reverse());
});
