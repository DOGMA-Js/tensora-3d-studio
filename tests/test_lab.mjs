import test from 'node:test';
import assert from 'node:assert/strict';
import {createLab,generationTools,sculptTools,promotedExamples,normalizeLab,labView,labPanel,normalizeLimbs,limbHeaders,earMode} from '../static/lab.js';

test('floating tools and continuous painting are opt-in, persist and reset without changing generation',t=>{
 const store=new Map(),nodes=new Map();
 function by(id){
  if(!nodes.has(id))nodes.set(id,{querySelector:()=>by(id+'-child'),querySelectorAll:()=>[],replaceChildren(){}});
  return nodes.get(id);
 }
 const prior=['window','document','localStorage'].map(id=>[id,Object.getOwnPropertyDescriptor(globalThis,id)]);
 t.after(()=>{for(const [id,v] of prior){if(v)Object.defineProperty(globalThis,id,v);else delete globalThis[id]}});
 Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v)}});
 globalThis.window={GNM_LANG:{t:s=>s},addEventListener(){}};
 globalThis.document={getElementById:by};
 let enabled;
 by('wbInspector').toggleAttribute=(name,value)=>{assert.equal(name,'data-wb-popups');enabled=value};
 const boot=()=>{const lab=createLab(()=>{});lab.bindWorkspace();lab.attach();return lab};
 const lab=boot(),headers=lab.generationHeaders(true);
 assert.equal(lab.stableRigLoading(),false);
 by('lab-stableRigLoading').onchange({target:{checked:true}});
 assert.equal(boot().stableRigLoading(),true);
 assert.equal(by('labReset').disabled,false);
 by('labReset').onclick();
 assert.equal(boot().stableRigLoading(),false);
 assert.deepEqual(lab.generationHeaders(true),headers);
 assert.equal(enabled,false);
 assert.equal(lab.continuousRegionPaint(),false);
 by('lab-continuousRegionPaint').onchange({target:{checked:true}});
 assert.equal(by('labReset').disabled,false);
 assert.equal(boot().continuousRegionPaint(),true);
 by('lab-floatingPanels').onchange({target:{checked:true}});
 assert.equal(enabled,true);assert.equal(by('labReset').disabled,false);
 assert.deepEqual(boot().generationHeaders(true),headers);assert.equal(enabled,true);
 by('labReset').onclick();assert.equal(enabled,false);
 assert.equal(boot().continuousRegionPaint(),false);assert.equal(by('lab-floatingPanels').checked,false);
 store.set('tensora.lab.settings.v1',JSON.stringify({floatingPanels:'true',continuousRegionPaint:'true'}));
 assert.equal(boot().continuousRegionPaint(),false);assert.equal(enabled,false);
 boot();assert.equal(by('lab-floatingPanels').checked,false);
 store.set('tensora.lab.settings.v1',JSON.stringify({floatingPanels:'true',stableRigLoading:'true'}));
 assert.equal(boot().stableRigLoading(),false);assert.equal(enabled,false);
});

test('only known, explicitly enabled experiments survive a restart',()=>{
 for(const bad of [undefined,null,[],{light:1,guide:'true',other:true}]){
  assert.deepEqual(normalizeLab(bad),{guide:false,light:false});
 }
 const both=normalizeLab({guide:true,light:true});
 assert.deepEqual(normalizeLab(JSON.parse(JSON.stringify(both))),both);
 assert.ok(sculptTools().includes('id="lab-guide"'));
 assert.doesNotMatch(labPanel(),/id="lab-(guide|light)"/);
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
 assert.ok(sculptTools().includes('id="lab-limbs"'));
});

test('legacy chest correction is a notice, never an interactive experiment',()=>{
 const notice=labPanel().split('id="labChestNotice">')[1]?.split('</div></div>')[0];
 assert.match(notice,/가슴 입체 보정/);
 assert.match(notice,/실험적 기능이며 아직 구현이 충분하지 않습니다/);
 assert.doesNotMatch(notice,/<(?:input|button|select|a)\b|role="switch"/);
 assert.equal(normalizeLab({chest:true}).chest,undefined);
});

test('promoted tools live in the workspace, independent of the experimental photo switch',()=>{
 const compose=sculptTools(),generate=generationTools(),lab=labPanel();
 for(const id of ['openLimbs','openRepair','openDelight','openAtlasV5','lab-guide']){
  assert.ok(compose.includes('id="'+id+'"'));
  assert.ok(!lab.includes('id="'+id+'"'));
 }
 for(const id of ['lab-earTrace','lab-autoEars','lab-axillaGuard']){
  assert.ok(generate.includes('id="'+id+'"'));
  assert.ok(!lab.includes('id="'+id+'"'));
 }
 assert.doesNotMatch(lab+generate+compose,/lab-deferEars|lab-region|atlasV5Enabled/);
 assert.match(lab,/id="lab-photoFit"/);
 assert.deepEqual(normalizeLab({region:true,deferEars:true}),{guide:false,light:false});
 assert.deepEqual(limbHeaders(normalizeLimbs({region:true})),{});
});

test('manual ear holding cannot be revived by an old saved preference',()=>{
 assert.equal(earMode({deferEars:true}),null);
 assert.equal(earMode({deferEars:true,autoEars:true}),'auto');
});

test('automatic ear fitting remains opt-in in generation',()=>{
 assert.equal(earMode({}),null);
 assert.equal(earMode({autoEars:'true'}),null);
 assert.equal(earMode({deferEars:true}),null);
 assert.equal(earMode({deferEars:true,autoEars:true}),'auto');
 assert.equal(earMode({autoEars:true}),'auto');
 const row=generationTools().match(/<input id="lab-autoEars"[^>]*>/)?.[0];
 assert.match(row,/role="switch"/);
 assert.doesNotMatch(row,/checked/);
});

test('Lab groups keep every experiment reachable once, with ordered dates and functional labels and paired local renders',async()=>{
 const {readFileSync}=await import('node:fs');
 const html=labPanel();
 const groups=[...html.matchAll(/<details class="labGroup" id="labGroup-(\w+)">/g)];
 assert.deepEqual(groups.map(m=>m[1]),['head','body','mesh','sculpt','history','workspace']);
 const ids=[...html.matchAll(/<input\b(?=[^>]*role="switch")[^>]*\bid="lab-([a-zA-Z0-9]+)"/g)].map(m=>m[1]);
 assert.deepEqual(ids,['cameraDistance','textureProjection','viewShape','photoBlend','neckTilt','clearCornea','hairV10','hairAtelier','keepAppliedHair','photoDepth','adaptiveRig','rigDirectManipulation','rigLinkedMotion','rigPointEditor','rigExtendedPicking','bustTopo','photoFit','continuousRegionPaint','historyDelete','stableRigLoading','floatingPanels','exportFolder']);
 assert.equal(new Set(ids).size,ids.length);
 const cards=[...html.matchAll(/data-experiment="(\w+)"/g)].map(m=>m[1]);
 assert.deepEqual(cards,ids.filter(id=>!['cameraDistance','textureProjection','viewShape','photoBlend','neckTilt','clearCornea','keepAppliedHair','rigDirectManipulation','rigLinkedMotion','rigPointEditor','rigExtendedPicking','photoFit','continuousRegionPaint','historyDelete','stableRigLoading','floatingPanels','exportFolder'].includes(id)));
 const gallery=promotedExamples();
 cards.push(...Array.from(gallery.matchAll(/data-experiment="(\w+)"/g),m=>m[1]));
 assert.equal(cards.length,13);
 assert.equal(new Set(cards).size,cards.length);
 for(const [i,m] of groups.entries()){
  const section=html.slice(m.index,groups[i+1]?.index);
  const dates=[...section.matchAll(/datetime="([^"]+)"/g)].map(x=>Date.parse(x[1]));
  assert.deepEqual(dates,dates.slice().sort((a,b)=>a-b));
 }
 assert.ok(cards.includes('bustTopo'));
 for(const id of ['chestContour','localChest','photoCurves','bustSix','sphereStudy','bustLines']){
  assert.ok(!cards.includes(id),id);
 }
 const visible=(html+gallery+sculptTools()+generationTools()).replace(/<[^>]+>/g,' ');
 assert.doesNotMatch(visible,/루미|TENSORA|GNM|Shape Atlas|A1[123]-?F?|\bV\d+\b|\b\d+\.\d+\.\d+\b/i);
 for(const name of ['기본 리그','체형 맞춤 리그','전체 관절 선택','체형 조형','헤어 편집','헤어 물리 생성'])assert.ok(visible.includes(name),name);
 const pictures=[...(html+gallery).matchAll(/src="\/static\/lab-examples\/([a-zA-Z0-9]+-[01]\.(?:jpg|png))"/g)].map(m=>m[1]);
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
