import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {labPanel, normalizeHairV10, hairV10Headers} from '../static/lab.js';
import {parse,N} from '../src/atelier/editor/data.js';
import {redistribute} from '../src/atelier/editor/density.js';
import {create,generate,measure,preset,presets,K} from '../src/atelier/editor/groom.js';
import {initSurface} from '../src/atelier/editor/surface.js';
import {archive} from '../src/atelier/editor/export.js';
import {retarget} from '../src/atelier/editor/rebind.js';
import {BufferAttribute,BufferGeometry,Mesh} from 'three';
import {unzipSync} from 'three/addons/libs/fflate.module.js';

const read=name=>readFileSync(new URL('../'+name,import.meta.url));
const source=name=>read('src/atelier/editor/'+name);
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
test('Atelier is an independent opt-in and preserves the V10 generation contract',()=>{
 const row=labPanel().match(/<input id="lab-hairAtelier"[^>]*>/)?.[0];
 assert.match(row,/role="switch"/);assert.doesNotMatch(row,/checked/);
 assert.deepEqual(hairV10Headers(normalizeHairV10({hairAtelier:true})),{});
 assert.match(read('static/index.html').toString(),/data-wb-tool="hair" id="atelierRail"/);
 const module=read('static/atelier-shell.js').toString();
 assert.ok(module.indexOf('if(!enabled())')<module.indexOf("import('./atelier/editor.js')"));
 assert.ok(read('static/atelier/editor.js').includes('Google GNM v4.0'));
});
test('Lumi is additive and the fixed GNM roots survive volume and tie changes',()=>{
 assert.equal(N,128577);assert.equal(K,65);
 assert.equal(presets.length,18);
 const keys=[8,1,0,4,5,12,13,14,15,16,17].map(i=>preset(i).style);
 assert.deepEqual(keys,['straight','low','high','braid','bun','pixie','french','lob','quiff','mermaid','lumi']);
 assert.equal(preset(17).length,74);
 const input=source('roots.bin'),before=digest(input);
 const initial=parse(input);initSurface(source('surface.bin'));
 const s=preset(17),d=redistribute(initial,s.focus),anchors=digest(d.roots);
 const h=generate(d,s,create(d,s,3072));
 const check=measure(h);assert.ok(check.tied>2000&&check.length<.001);
 const other={...s,length:65,shift:9,volMiddle:7};
 const edited=generate(d,other,create(d,other,3072));
 assert.notEqual(digest(edited.points),digest(h.points));
 assert.equal(digest(d.roots),anchors);assert.equal(digest(input),before);
 assert.ok(measure(edited).length<.001);
 const files=unzipSync(archive(h,d,'#dfd9d0',null));
 assert.ok(files['points.npy'].length>=3072*65*12);
 assert.ok(files['root_id.npy'].length>=3072*4);
});

test('replacing the forefeet keeps every fitted scalp root and still rejects a damaged scalp',()=>{
 // Use the shipped example, never a saved character. Embed its actual scalp
 // triangles at the Studio skin rows and cut the same number of non-head
 // faces before each hemisphere that the bilateral foot installer removes.
 const glb=read('src/atelier/head.glb'),end=20+glb.readUInt32LE(12);
 const doc=JSON.parse(glb.toString('utf8',20,end));
 const skin=doc.meshes[0].primitives[0];
 const attr=(id,Type,n)=>{
  const a=doc.accessors[id],v=doc.bufferViews[a.bufferView];
  return new Type(glb.buffer,glb.byteOffset+end+8+(v.byteOffset||0)+(a.byteOffset||0),a.count*n);
 };
 const positions=attr(skin.attributes.POSITION,Float32Array,3);
 const head=attr(skin.indices,Uint32Array,1);
 assert.equal(head.length,24820*3);
 const table=source('rebind.js').toString().split('const ranges = [')[1].split('];')[0];
 const rows=table.match(/-?\d+/g).map(Number);
 const native=new Uint32Array(70396*3);
 let count=0;
 for(let r=0;r<rows.length;r+=4){
  const a=rows[r],b=rows[r+1],first=a+rows[r+2]+rows[r+3];
  native.set(head.subarray(a*3,(b+1)*3),3*first);count+=b-a+1;
 }
 assert.equal(count,5154);
 const detail=new Uint32Array(68324*3);
 detail.set(native.subarray(1036*3,40000*3));
 detail.set(native.subarray(41036*3),(40000-1036)*3);
 const roots=parse(source('roots.bin'));
 function fit(index){
  const g=new BufferGeometry();
  g.setAttribute('position',new BufferAttribute(positions,3));
  g.setIndex(new BufferAttribute(index,1));
  return retarget(new Mesh(g),roots);
 }
 const before=fit(native),after=fit(detail);
 assert.equal(after.body,true);
 assert.deepEqual(after.roots,before.roots);
 assert.deepEqual(after.transform.elements,before.transform.elements);
 for(const row of [18871,53033]){
  const broken=detail.slice();
  broken[row*3+1]=broken[row*3];
  assert.throws(()=>fit(broken),/두피 삼각형/);
 }
 assert.throws(()=>fit(detail.slice(3)),/표면을 찾지 못했습니다/);
});
