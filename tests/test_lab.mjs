import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeLab,labView,labPanel,normalizeLimbs,limbHeaders,earMode} from '../static/lab.js';

test('only known, explicitly enabled experiments survive a restart',()=>{
 for(const bad of [undefined,null,[],{light:1,guide:'true',other:true}]){
  assert.deepEqual(normalizeLab(bad),{guide:false,light:false});
 }
 const both=normalizeLab({guide:true,light:true});
 assert.deepEqual(normalizeLab(JSON.parse(JSON.stringify(both))),both);
 for(const id of Object.keys(both))assert.ok(labPanel().includes('id="lab-'+id+'"'));
});
test('the two experiments are independent and bypass restores the original light',()=>{
 const both=normalizeLab({guide:true,light:true});
 const base={guide:false,override:false,level:53};
 assert.deepEqual(labView(normalizeLab(),true,'texture',53),base);
 assert.deepEqual(labView(both,true,'texture',53),{guide:true,override:true,level:100});
 assert.deepEqual(labView(both,false,'texture',53),base);
 assert.deepEqual(labView(normalizeLab({light:true}),true,'texture',100),{guide:false,override:true,level:0});
 for(const mode of ['clay','wire']){
  assert.deepEqual(labView(both,true,mode,53),{...base,guide:true});
 }
 assert.deepEqual(labView(normalizeLab({guide:true}),true,'texture',53),{...base,guide:true});
});

test('limb experiment is opt-in, can target one limb and never enables both photo slots',()=>{
 for(const raw of [null,{enabled:'true'},{enabled:true,hand:'photo',foot:'photo'}]){
  assert.deepEqual(limbHeaders(normalizeLimbs(raw)),{});
 }
 const selected=normalizeLimbs({enabled:true,hand:'photo',foot:'male',shape:false});
 assert.deepEqual(limbHeaders(selected),{'X-Studio-Limb-Preset':'sculpt-v2',
  'X-Studio-Hand-Texture':'photo','X-Studio-Foot-Texture':'male','X-Studio-Limb-Shape':'0'});
 assert.deepEqual(normalizeLimbs(JSON.parse(JSON.stringify(selected))),selected);
 assert.deepEqual(limbHeaders({...selected,enabled:false}),{});
 assert.ok(labPanel().includes('id="lab-limbs"'));
});

test('legacy chest correction is a notice, never an interactive experiment',()=>{
 const notice=labPanel().split('id="labChestNotice">')[1]?.split('</div></div>')[0];
 assert.match(notice,/가슴 입체 보정/);
 assert.match(notice,/실험적 기능이며 아직 구현이 충분하지 않습니다/);
 assert.doesNotMatch(notice,/<(?:input|button|select|a)\b|role="switch"/);
 assert.equal(normalizeLab({chest:true}).chest,undefined);
});

test('region repair starts off and does not add generation or preview flags',()=>{
 const row=labPanel().match(/<input id="lab-region"[^>]*>/)?.[0];
 assert.match(row,/role="switch"/);
 assert.doesNotMatch(row,/checked/);
 assert.deepEqual(normalizeLab({region:true}),{guide:false,light:false});
 assert.deepEqual(limbHeaders(normalizeLimbs({region:true})),{});
});

test('delayed ear photography is opt-in and is independent of preview flags',()=>{
 const row=labPanel().match(/<input id="lab-deferEars"[^>]*>/)?.[0];
 assert.match(row,/role="switch"/);
 assert.doesNotMatch(row,/checked/);
 assert.deepEqual(normalizeLab({deferEars:true}),{guide:false,light:false});
});

test('automatic ear fitting is opt-in and temporarily takes priority over manual holding',()=>{
 assert.equal(earMode({}),null);
 assert.equal(earMode({autoEars:'true'}),null);
 assert.equal(earMode({deferEars:true}),'1');
 assert.equal(earMode({deferEars:true,autoEars:true}),'auto');
 assert.equal(earMode({autoEars:true}),'auto');
 const row=labPanel().match(/<input id="lab-autoEars"[^>]*>/)?.[0];
 assert.match(row,/role="switch"/);
 assert.doesNotMatch(row,/checked/);
});

test('Lab groups keep every experiment reachable once, with ordered versions and paired local renders',async()=>{
 const {readFileSync}=await import('node:fs');
 const html=labPanel();
 const groups=[...html.matchAll(/<details class="labGroup" id="labGroup-(\w+)">/g)];
 assert.deepEqual(groups.map(m=>m[1]),['head','body','mesh','skin','preview']);
 const ids=[...html.matchAll(/<input\b(?=[^>]*role="switch")[^>]*\bid="lab-([a-zA-Z0-9]+)"/g)].map(m=>m[1]);
 assert.equal(ids.length,12);
 assert.equal(new Set(ids).size,ids.length);
 const cards=[...html.matchAll(/data-experiment="(\w+)"/g)].map(m=>m[1]);
 assert.deepEqual(cards,ids);
 for(const [i,m] of groups.entries()){
  const section=html.slice(m.index,groups[i+1]?.index);
  const dates=[...section.matchAll(/datetime="([^"]+)"/g)].map(x=>Date.parse(x[1]));
  assert.deepEqual(dates,dates.slice().sort((a,b)=>a-b));
 }
 assert.ok(cards.includes('bustTopo'));
 for(const id of ['chestContour','localChest','photoCurves','bustSix','sphereStudy','bustLines']){
  assert.ok(!cards.includes(id),id);
 }
 assert.ok(html.includes('<b>V4</b>')&&!html.includes('<b>V5</b>'));
 const pictures=[...html.matchAll(/src="\/static\/lab-examples\/([a-zA-Z0-9]+-[01]\.(?:jpg|png))"/g)].map(m=>m[1]);
 assert.equal(pictures.length,2*cards.length);
 for(const id of cards){
  const pair=[0,1].map(side=>{
   const diagram=id==='bustTopo'&&side===1;
   const file=id+'-'+side+(diagram?'.png':'.jpg');
   assert.ok(pictures.includes(file));
   const bytes=readFileSync(new URL('../static/lab-examples/'+file,import.meta.url));
   if(diagram){
    assert.equal(bytes.readUInt32BE(0),0x89504e47);
    assert.deepEqual([bytes.readUInt32BE(16),bytes.readUInt32BE(20)],[715,562]);
   }else assert.equal(bytes.readUInt16BE(0),0xffd8);
   return bytes;
  });
  assert.ok(!pair[0].equals(pair[1]),id);
 }
});
