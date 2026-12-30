import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {motionBundle} from '../static/character-export.js';
import {decodeBodyClip} from '../static/body-motion.js';

test('verified motion bundle is indexed by clip ID, independent of menu order',()=>{
 const load=id=>readFileSync(new URL('../presets/body-motion/'+id,import.meta.url));
 const {hashes}=JSON.parse(load('catalog.json'));
 const ids=['rw365','rw000','rw041'];
 const small=Object.fromEntries(ids.map(id=>[id,hashes[id]]));
 const blocks=ids.slice().sort().map(id=>{
  const bytes=load(id+'.bin'),size=Buffer.alloc(4);
  size.writeUInt32LE(bytes.length);
  return Buffer.concat([Buffer.from(id),size,Buffer.from(hashes[id],'hex'),bytes]);
 });
 const packed=Uint8Array.from(Buffer.concat(blocks)).buffer;
 const get=motionBundle(packed,small);
 for(const id of ids){
  assert.deepEqual(Buffer.from(get(id)),load(id+'.bin'));
  assert.ok(decodeBodyClip(get(id)).duration>0);
 }
 assert.throws(()=>motionBundle(packed,{...small,rw041:'bad'}));
 assert.throws(()=>motionBundle(packed.slice(0,-1),small));
 assert.throws(()=>motionBundle(packed,{}));
 const altered=packed.slice(0);
 new Uint8Array(altered)[2]=0;
 assert.throws(()=>motionBundle(altered,small));
});

test('a complete export is accessible from the workspace and motion panel',()=>{
 const read=file=>readFileSync(new URL('../static/'+file,import.meta.url),'utf8');
 assert.match(read('index.html'),/id="characterExport"/);
 assert.match(read('motion-panel.js'),/id="bmExport"/);
 assert.match(read('app.js'),/on\('characterExport',characterSave\)/);
 assert.match(read('app.js'),/bodyMotion\.exportSelection\(\)/);
 const registry=JSON.parse(readFileSync(new URL('../feature-registry.json',import.meta.url),'utf8'));
 assert.equal(registry.features.find(x=>x.id==='adaptiveRig').on,true);
});
