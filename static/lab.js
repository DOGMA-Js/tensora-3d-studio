// Preview controls are transient. Generation settings are snapshotted only on Create.
const earKey='tensora.lab.ear-trace.v1';
export function earMode(settings){
 return settings?.autoEars===true?'auto':settings?.deferEars===true?'1':null;
}
export function earTraceEnabled(){
 try{return JSON.parse(localStorage.getItem(earKey))===true}catch{return false}
}
const settingsKey='tensora.lab.settings.v1',historyKey='tensora.lab.comparisons.v1';
const by=id=>document.getElementById(id);
const t=(...args)=>window.GNM_LANG.t(...args);
const features=[
 {id:'guide',name:'좌우 대칭 가이드',scope:'모든 보기',hint:'화면 중앙선과 눈금으로 양쪽 윤곽을 비교합니다.'},
 {id:'light',name:'텍스처 조명 비교',scope:'텍스처',hint:'조명을 뺀 원본 색상을 확인합니다. 이미 원본 색상이면 기본 조명으로 비교합니다.'}
];
export function normalizeLab(raw){
 return Object.fromEntries(features.map(({id})=>[id,raw?.[id]===true]));
}
export function labView(flags,after,look,reliefLevel){
 const override=after&&flags.light&&look==='texture';
 return {guide:after&&flags.guide,override,level:override?(reliefLevel===100?0:100):reliefLevel};
}
const limbLabels={photo:'사진 유지',female:'여성 기본형',male:'남성 기본형'};
const hairStyleLabels={straight:'단정한 생머리',bob:'시크 단발',layered:'살롱 레이어드',equal30:'균일 30cm'};
const hairPartingLabels={part50:'5:5 중앙','part60-left':'6:4 왼쪽','part60-right':'6:4 오른쪽'};
const hairColorLabels={brown:'다크브라운',black:'내추럴 블랙',blonde:'애쉬 블론드'};
const hairQualityLabels={standard:'표준 (경량)',high:'고품질 GPU (정밀 스트랜드)',ultra:'울트라 GPU (초정밀 스트랜드)'};
export function normalizeHairV10(raw){
 const pick=(labels,k,fallback)=>typeof raw?.[k]==='string'&&Object.hasOwn(labels,raw[k])?raw[k]:fallback;
 return {
  enabled:raw?.enabled===true,
  style:pick(hairStyleLabels,'style','bob'),
  parting:pick(hairPartingLabels,'parting','part50'),
  color:pick(hairColorLabels,'color','brown'),
  quality:pick(hairQualityLabels,'quality','standard')
 };
}
export function hairV10Headers(hair){
 if(!hair?.enabled)return {};
 return {
  'X-Studio-Hair-V10':'1',
  'X-Studio-Hair-Style':hair.style,
  'X-Studio-Hair-Parting':hair.parting,
  'X-Studio-Hair-Color':hair.color,
  'X-Studio-Hair-Quality':hair.quality
 };
}
function hairV10Panel(){
 const group=(id,label,labels)=>`<div class="limbRow" role="radiogroup" aria-label="${label}"><span>${label}</span>
    ${Object.entries(labels).map(([k,name])=>`<label><input type="radio" name="lab-hair-${id}" value="${k}"><span>${name}</span></label>`).join('')}</div>`;
 return `<div class="labOptions labGeneration">
  <div class="labRow"><div><label for="lab-hairV10">헤어 V10 물리 생성</label><span>다음 생성부터</span>
   <p class="sub" id="labHairV10Hint">물리 SDF 표면 슬라이딩과 3단 클럼핑으로 두상에 맞춘 독립 헤어 메시를 함께 생성합니다. 전신+얼굴과 얼굴 단독에 적용되며 원본 두상·리깅 메시는 유지됩니다. 다시 생성해야 합니다.</p></div>
   <input id="lab-hairV10" type="checkbox" role="switch" aria-describedby="labHairV10Hint"></div>
  <div id="labHairV10Options" hidden>
   ${group('style','스타일',hairStyleLabels)}
   ${group('parting','가르마',hairPartingLabels)}
   ${group('color','색상',hairColorLabels)}
   ${group('quality','뷰어 품질',hairQualityLabels)}
   <p class="sub">고품질 GPU는 4,096개 정밀 스트랜드와 이방성 모발 쉐이더를 사용합니다. 울트라 GPU는 10,240개 초정밀 가닥으로 외장 GPU가 권장됩니다.</p>
  </div></div>`;
}
export function normalizeLimbs(raw){
 const style=id=>typeof raw?.[id]==='string'&&Object.hasOwn(limbLabels,raw[id])?raw[id]:'female';
 const hand=style('hand'),foot=style('foot');
 return {enabled:raw?.enabled===true&&(hand!=='photo'||foot!=='photo'),hand,foot,shape:raw?.shape!==false};
}
export function limbHeaders(limbs){
 if(!limbs.enabled)return {};
 return {'X-Studio-Limb-Preset':'sculpt-v2','X-Studio-Hand-Texture':limbs.hand,
  'X-Studio-Foot-Texture':limbs.foot,'X-Studio-Limb-Shape':limbs.shape?'1':'0'};
}
const chestFeatures=[
 {id:'axillaGuard',name:'겨드랑이 음영 분리',header:'X-Studio-Axilla-Guard',
  hint:'가슴 쪽 피부와 옷을 보호해 겨드랑이 주름의 음영이 번지는 현상을 줄입니다.'},
];
export function normalizeChestLab(raw){
 return Object.fromEntries(chestFeatures.map(({id})=>[id,raw?.[id]===true]));
}
export function chestLabHeaders(chest,auto){
 return Object.fromEntries(chestFeatures.filter(f=>auto===true&&chest[f.id]===true).map(f=>[f.header,'1']));
}
function limbPanel(){
 return `<div class="labOptions labGeneration">
  <div class="labRow"><div><label for="lab-limbs">손발 프리셋</label><span>다음 전신 생성부터</span>
   <p class="sub" id="labLimbHint">손목과 발목에서 피부색을 자동으로 맞춥니다. 현재 모델은 유지됩니다.</p></div>
   <input id="lab-limbs" type="checkbox" role="switch" aria-describedby="labLimbHint"></div>
  <div id="labLimbOptions" hidden>
   ${[['hand','손'],['foot','발']].map(([part,label])=>`<div class="limbRow" role="radiogroup" aria-label="${label}"><span>${label}</span>
    ${Object.entries(limbLabels).map(([id,name])=>`<label><input type="radio" name="lab-${part}" value="${id}"><span>${name}</span></label>`).join('')}</div>`).join('')}
   <label class="limbSculpt"><input id="labLimbShape" type="checkbox"><span>프리셋 모양도 적용</span></label>
   <p class="sub">발 모양을 적용하면 발가락이 분리됩니다. 체크를 끄면 텍스처만 바뀝니다.</p>
  </div></div>`;
}
// The timeline refers to verified examples, not the user's current job.
// Keep the original controls mounted so closing a group never resets an option.
const comparisonLabels={
 earTrace:['기존 추정','윤곽 추적'],deferEars:['사진 투영 대기','맞춤 후 투영'],
 autoEars:['자동 복원 전','자동 복원 후'],hairV10:['원본 두상','V10 · 단발'],
 limbs:['사진 유지','발 프리셋'],light:['기본 조명','원본 색상'],
 region:['보정 전','주변색 보정'],
 bustTopo:['기존 GNM','V4 · 중앙 쿼드']
};
function experiment(id,body,date='',version=''){
 const [before,after]=comparisonLabels[id]||['적용 전','적용 후'];
 const picture=(side,label)=>`<figure><img loading="lazy" decoding="async" width="600" height="434"
     src="/static/lab-examples/${id}-${side}.${id==='bustTopo'&&side===1?'png':'jpg'}" alt="${label}"><figcaption>${label}</figcaption></figure>`;
 return `<div class="labExperiment" data-experiment="${id}"${id==='deferEars'?' id="manualEarRow"':''}>
  ${date?`<div class="labDate">${version?`<b>${version}</b>`:''}<time datetime="${date}+09:00">${date.slice(5,10).replace('-','.')} · ${date.slice(11)}</time></div>`:''}
  ${body}
  <details class="labExample">
   <summary><i data-i="Images" aria-hidden="true"></i><span>전후 비교</span><i data-i="ChevronDown" aria-hidden="true"></i></summary>
   <div class="labPictures">${picture(0,before)}${picture(1,after)}
    <input hidden type="range" min="0" max="100" value="50" aria-label="비교 경계 이동">
    <div class="labDivider" aria-hidden="true"></div>
   </div>
   <button type="button" class="labOverlay" data-no-i18n aria-pressed="false">겹쳐 보기</button>
  </details>
 </div>`;
}
function group(id,icon,title,hint,contents){
 return `<details class="labGroup" id="labGroup-${id}">
  <summary><i data-i="${icon}" aria-hidden="true"></i>
   <span class="labHeading"><strong>${title}</strong><small>${hint}</small></span>
   <span class="labCount" data-no-i18n></span><i data-i="ChevronDown" aria-hidden="true"></i>
  </summary><div class="labContents">${contents}</div>
 </details>`;
}
function photoControl(f){
 return `<div class="labRow">
   <div><label for="lab-${f.id}">${f.name}</label><span>${f.scope||'다음 전신+얼굴 자동 보정부터'}</span>
   <p class="sub" id="labHint-${f.id}">${f.hint}</p></div>
   <input type="checkbox" role="switch" id="lab-${f.id}" aria-describedby="labHint-${f.id}">
 </div>`;
}
export function labPanel(){
 return `<section id="labPrefs" hidden aria-labelledby="labChoice">
  <div class="labOverview">
   <strong id="labSummary" data-no-i18n></strong>
   <button type="button" id="labExpand" data-no-i18n aria-controls="labSections">모두 펼치기</button>
   <button type="button" id="labReset">실험실 초기화</button>
  </div>
  <p id="labError" class="sub" role="status" hidden></p>
  <div id="labSections">
  ${group('head','ScanFace','두상 · 귀 · 헤어','귀 윤곽과 자동 복원, 헤어 생성',`
   ${experiment('earTrace',`<div class="labRow">
   <div><label for="lab-earTrace">귀 윤곽 추적</label><span>다음 조형부터</span>
    <p class="sub" id="earTraceHint">사진에 맞추기에서 측면 사진의 귀 끝과 귓바퀴를 찾습니다. 귀 끝이 불분명하면 자동으로 늘리지 않습니다.</p></div>
   <input id="lab-earTrace" type="checkbox" role="switch" aria-describedby="earTraceHint">
  </div>`,'2026-12-28T15:13','')}
   ${experiment('deferEars',`<div class="labRow">
   <div><label for="lab-deferEars">귀 맞춤 후 텍스처 입히기</label><span>다음 생성부터</span>
    <p class="sub" id="deferEarsHint">뾰족한 귀를 감지하면 귀 사진을 보류합니다. 사진에 맞춘 뒤 사본을 저장하면 해당 귀에만 텍스처를 입힙니다.</p></div>
   <input id="lab-deferEars" type="checkbox" role="switch" aria-describedby="deferEarsHint">
  </div>`,'2026-12-28T17:54','')}
   ${experiment('autoEars',`<div class="labRow">
   <div><label for="lab-autoEars">뾰족귀 자동 복원</label><span>다음 생성부터</span>
    <p class="sub" id="autoEarsHint">뾰족한 귀를 감지하면 먼저 모양을 맞춘 뒤 귀에만 사진을 입힙니다. 자동으로 맞추기 어려운 귀는 직접 조절할 수 있습니다.</p></div>
   <input id="lab-autoEars" type="checkbox" role="switch" aria-describedby="autoEarsHint">
  </div>`,'2026-12-28T18:11','')}
   ${experiment('hairV10',hairV10Panel(),'2026-12-28T22:24','V10')}
  `)}
  ${group('body','PersonStanding','전신 · 손발','손발 프리셋과 다중 시점 깊이 추정',`
   ${experiment('limbs',limbPanel(),'2026-12-28T13:46','')}
   ${experiment('photoDepth',`<div class="labRow">
    <div><label for="lab-photoDepth">다중 시점 깊이 추정</label><span>다음 전신+얼굴 자동 보정부터</span>
     <p class="sub" id="labDepthHint">그림자 대신 정면·사선·측면의 윤곽으로 깊이를 추정합니다. 가려지거나 서로 맞지 않는 곳은 유지합니다. 겨드랑이 음영 분리와 디라이팅은 별도입니다. 다시 생성해야 합니다.</p>
    </div>
    <input id="lab-photoDepth" type="checkbox" role="switch" aria-describedby="labDepthHint">
   </div>`,'2026-12-28T15:19','')}
  `)}
  ${group('mesh','Layers3','가슴 메시와 내보내기','V4 토폴로지 · 별도 GLB 저장',`
   ${experiment('bustTopo',`<div class="labRow">
    <div><label for="lab-bustTopo">가슴 보강 토폴로지 복원</label><span>V4 · 전신+얼굴 완료 작업에서 별도 GLB 저장</span>
     <p class="sub" id="topoHint">자동 보정 결과와 원본 사진 00·01·02·06·07이 필요합니다. 원본은 유지합니다. 보강 사본은 골격 포즈 전용이며 표정·조형·기존 작업으로 다시 열기는 지원하지 않습니다.</p>
     <p class="sub" id="topoLimit">V4의 한계 · 체형에 비해 가슴이 매우 큰 경우 사진 속 크기와 형태를 그대로 복원하지 못합니다.</p>
    </div>
    <input id="lab-bustTopo" type="checkbox" role="switch" aria-describedby="topoHint topoLimit">
   </div>`,'2026-12-29T00:01','V4')}
   <div class="labOptions labGeneration" id="labChestNotice">
   <div class="labRow"><div><strong>가슴 입체 보정</strong>
    <p class="sub">실험적 기능이며 아직 구현이 충분하지 않습니다.</p>
   </div></div>
  </div>
  `)}
  ${group('skin','Sparkles','피부 · 텍스처','겨드랑이 음영, 부분 보정, 디라이팅',`
   ${experiment('axillaGuard',photoControl(chestFeatures.find(f=>f.id==='axillaGuard')),'2026-12-28T14:11','')}
   ${experiment('region',`<div class="labRow">
   <div><label for="lab-region">부분 텍스처 보정</label><span>사본 저장</span>
    <p class="sub" id="labRegionHint">완성된 모델에서 필요한 부분만 선택해 보정합니다. 메시 생성 탭에서 부분 보정을 여세요.</p></div>
   <input id="lab-region" type="checkbox" role="switch" aria-describedby="labRegionHint">
  </div>`,'2026-12-28T14:28','')}
   ${experiment('humanDelight',`<div class="labRow">
    <div><label for="lab-humanDelight">인체 디라이팅</label><span>다음 전신+얼굴 생성부터</span>
     <p class="sub" id="labDelightHint">피부 고유색과 옷 경계를 보호하며 겨드랑이와 가슴 중앙·아래 등 상체 피부의 촬영 그림자를 줄입니다. 자동 보정과 별개로 다시 생성해야 합니다.</p>
    </div>
    <input id="lab-humanDelight" type="checkbox" role="switch" aria-describedby="labDelightHint">
   </div>`,'2026-12-28T14:32','')}
  `)}
  ${group('preview','Eye','미리보기','좌우 대칭 가이드와 텍스처 조명 비교',`
   <p class="sub">다시 생성할 필요 없이 바로 적용됩니다. 원본과 내보내기는 그대로 유지됩니다.</p>
   ${features.map(f=>experiment(f.id,photoControl(f))).join('')}
   <p class="sub" id="labNote" role="status"></p>
  `)}
  </div>
  <details id="labLog"><summary>최근 비교 기록</summary><ol></ol></details>
 </section>`;
}
function labSections(){
 return [...by('labPrefs').querySelectorAll('.labGroup')];
}
function updateGroups(){
 let total=0,selected=0;
 for(const section of labSections()){
  const switches=[...section.querySelectorAll('input[role=switch]')];
  const checked=switches.filter(input=>input.checked&&!input.disabled).length;
  total+=switches.length;selected+=checked;
  const badge=section.querySelector('.labCount');
  badge.textContent=checked+' / '+switches.length;
  badge.setAttribute('aria-label',t('{0}개 중 {1}개 선택',switches.length,checked));
  section.classList.toggle('hasSelection',checked>0);
 }
 by('labSummary').textContent=t('전체 {0}개 · 선택 {1}개',total,selected);
}
function setupGroups(){
 const sections=labSections();
 if(!sections.length)return;
 const toggle=by('labExpand');
 const sync=()=>{
  const allOpen=sections.every(s=>s.open);
  toggle.textContent=t(allOpen?'모두 접기':'모두 펼치기');
  toggle.setAttribute('aria-expanded',String(allOpen));
 };
 toggle.onclick=()=>{
  const expand=sections.some(s=>!s.open);
  for(const section of sections)section.open=expand;
  sync();
 };
 for(const section of sections){
  section.ontoggle=sync;
  for(const example of section.querySelectorAll('.labExample')){
   const pictures=example.querySelector('.labPictures');
   const slider=pictures.querySelector('input');
   const overlay=example.querySelector('.labOverlay');
   overlay.textContent=t(slider.hidden?'겹쳐 보기':'나란히 보기');
   overlay.onclick=()=>{
    const active=pictures.classList.toggle('overlaid');
    overlay.setAttribute('aria-pressed',String(active));
    overlay.textContent=t(active?'나란히 보기':'겹쳐 보기');
    slider.hidden=!active;
    if(active)slider.focus({preventScroll:true});
   };
   slider.oninput=()=>pictures.style.setProperty('--split',slider.value+'%');
   example.ontoggle=()=>{
    if(example.open)example.scrollIntoView({block:'nearest'});
   };
  }
 }
 sync();
}
function openGroup(id){
 const section=by('labGroup-'+id);
 if(!section)return;
 section.open=true;
 section.scrollIntoView({block:'nearest'});
}
export function createLab(refresh){
 let error=false;
 function read(key){
  try{return JSON.parse(localStorage.getItem(key))}
  catch{error=true;return null}
 }
 function write(key,data){
  try{localStorage.setItem(key,JSON.stringify(data))}
  catch{error=true}
 }
 const regionKey='tensora.lab.region.v1';
 let regionEnabled=read(regionKey)===true;
 function setRegion(value){
  regionEnabled=value;
  write(regionKey,value);refresh();render();
 }
 const prefs=read(settingsKey);
 let deferEars=prefs?.deferEars===true,autoEars=prefs?.autoEars===true;
 let chest=normalizeChestLab(prefs?.chest),humanDelight=prefs?.humanDelight===true;
 const topoKey='tensora.lab.bust-topology.v1';
 let bustTopo=read(topoKey)===true;
 let photoDepth=prefs?.photoDepth===true;
 let flags=normalizeLab(prefs),limbs=normalizeLimbs(prefs?.limbs),hairV10=normalizeHairV10(prefs?.hairV10),after=true,combined=false;
 function syncLink(dual){
  combined=dual;
  const topo=by('topoExport');
  if(topo)topo.hidden=!dual||!bustTopo;
  const link=by('labLimbLink');link.hidden=!dual||!limbs.enabled;
  link.querySelector('output').textContent=[['손',limbs.hand],['발',limbs.foot]].filter(([,s])=>s!=='photo')
   .map(([part,s])=>t(part)+' '+t(limbLabels[s])).join(' · ');
 }
 const saved=read(historyKey);
 const log=Array.isArray(saved)?saved.filter(r=>r&&typeof r.id==='string'&&
  typeof r.build==='string'&&Number.isFinite(r.time)&&['texture','wire','clay'].includes(r.look)&&
  ['base','model'].includes(r.selected)&&Number.isInteger(r.level)&&r.level>=0&&r.level<=100).slice(0,40):[];
 const enabled=()=>features.some(f=>flags[f.id]);
 function describe(r){
  const names=features.filter(f=>r[f.id]===true).map(f=>t(f.name));
  const mode=t({texture:'텍스처',clay:'클레이',wire:'와이어'}[r.look]);
  return [names.join(' + ')||t('기본 보기'),mode+(r.look==='texture'?' '+r.level+'%':''),
   t(r.selected==='base'?'보정 전':'결과 메시')].join(' · ');
 }
 function render(){
  syncLink(combined);
  if(!by('labPrefs'))return;
  by('lab-limbs').checked=limbs.enabled;
  by('labLimbOptions').hidden=!limbs.enabled;
  by('labLimbShape').checked=limbs.shape;
  for(const input of by('labLimbOptions').querySelectorAll('input[type=radio]')){
   const key=input.name.slice(4),other=key==='hand'?'foot':'hand';
   input.checked=limbs[key]===input.value;
   input.disabled=input.value==='photo'&&limbs[other]==='photo';
  }
  by('lab-hairV10').checked=hairV10.enabled;
  by('labHairV10Options').hidden=!hairV10.enabled;
  for(const input of by('labHairV10Options').querySelectorAll('input[type=radio]')){
   const key=input.name.slice(9);
   input.checked=hairV10[key]===input.value;
  }
  for(const {id} of features)by('lab-'+id).checked=flags[id];
  for(const {id} of chestFeatures)by('lab-'+id).checked=chest[id];
  by('lab-humanDelight').checked=humanDelight;
  by('lab-photoDepth').checked=photoDepth;
  by('lab-bustTopo').checked=bustTopo;
  by('lab-region').checked=regionEnabled;
  by('lab-earTrace').checked=earTraceEnabled();
  by('lab-autoEars').checked=autoEars;
  by('manualEarRow').hidden=autoEars;
  by('lab-deferEars').disabled=autoEars;
  by('lab-deferEars').checked=deferEars;
  by('labReset').disabled=!bustTopo&&!autoEars&&!deferEars&&!earTraceEnabled()&&!regionEnabled&&!enabled()&&!limbs.enabled&&!hairV10.enabled&&!humanDelight&&!photoDepth&&!chestFeatures.some(f=>chest[f.id]);
  updateGroups();
  by('labError').hidden=!error;
  if(error)by('labError').textContent=t('이 브라우저에서는 실험 설정이나 기록을 저장할 수 없습니다.');
  by('labNote').textContent=t(
   enabled()?'모델 화면에서 기본 보기와 실험 보기를 전환하세요.':'비교할 기능을 켜면 모델 화면에 비교 버튼이 나타납니다.');
  const list=by('labLog').querySelector('ol');
  list.replaceChildren();
  if(!log.length)list.textContent=t('아직 비교 기록이 없습니다.');
  for(const r of log){
   const row=document.createElement('li'),info=document.createElement('small');
   row.textContent=describe(r);
   info.textContent=[new Date(r.time).toLocaleString(window.GNM_LANG.current()),r.id.slice(0,8),r.build].join(' · ');
   row.append(info);list.append(row);
  }
 }
 function update(next){
  flags=normalizeLab(next);after=true;
  write(settingsKey,{...flags,limbs,hairV10,deferEars,autoEars,chest,humanDelight,photoDepth});refresh();render();
 }
 function attach(){
  setupGroups();
  for(const {id} of features)by('lab-'+id).onchange=e=>update({...flags,[id]:e.target.checked});
  function saveGeneration(){write(settingsKey,{...flags,limbs,hairV10,deferEars,autoEars,chest,humanDelight,photoDepth});render()}
  function change(part){limbs=normalizeLimbs({...limbs,...part});saveGeneration()}
  function changeHair(part){hairV10=normalizeHairV10({...hairV10,...part});saveGeneration()}
  for(const {id} of chestFeatures)by('lab-'+id).onchange=e=>{chest[id]=e.target.checked;saveGeneration()};
  by('lab-humanDelight').onchange=e=>{humanDelight=e.target.checked;saveGeneration()};
  by('lab-bustTopo').onchange=e=>{bustTopo=e.target.checked;write(topoKey,bustTopo);render()};
  by('lab-photoDepth').onchange=e=>{photoDepth=e.target.checked;saveGeneration()};
  by('lab-limbs').onchange=e=>change({enabled:e.target.checked});
  by('labLimbShape').onchange=e=>change({shape:e.target.checked});
  for(const input of by('labLimbOptions').querySelectorAll('input[type=radio]')){
   input.onchange=()=>change({[input.name.slice(4)]:input.value});
  }
  by('lab-hairV10').onchange=e=>changeHair({enabled:e.target.checked});
  for(const input of by('labHairV10Options').querySelectorAll('input[type=radio]')){
   input.onchange=()=>changeHair({[input.name.slice(9)]:input.value});
  }
  by('lab-region').onchange=e=>setRegion(e.target.checked);
  by('lab-earTrace').onchange=e=>{write(earKey,e.target.checked);render()};
  by('lab-autoEars').onchange=e=>{autoEars=e.target.checked;saveGeneration()};
  by('lab-deferEars').onchange=e=>{deferEars=e.target.checked;saveGeneration()};
  by('labReset').onclick=()=>{bustTopo=false;write(topoKey,false);autoEars=false;deferEars=false;write(earKey,false);regionEnabled=false;write(regionKey,false);limbs=normalizeLimbs();hairV10=normalizeHairV10();chest=normalizeChestLab();humanDelight=false;photoDepth=false;update({})};
  render();
 }
 function preview({item,look,selected,reliefLevel,build}){
  const visible=!!item&&enabled();
  const view=labView(flags,after&&visible,look,reliefLevel);
  by('labGuide').hidden=!view.guide;
  by('labDock').hidden=!visible;
  const textureNeeded=flags.light&&look!=='texture';
  by('labTexture').hidden=!textureNeeded;
  for(const [id,on] of [['labBefore',!after],['labAfter',after]]){
   const b=by(id);
   b.hidden=textureNeeded&&!flags.guide;
   b.setAttribute('aria-pressed',String(on));
   b.classList.toggle('selected',on);
  }
  if(visible&&(flags.guide||!textureNeeded)){
   const entry={id:item.id,selected,look,build,guide:view.guide,light:view.override,level:view.level};
   if(Object.keys(entry).some(k=>entry[k]!==log[0]?.[k])){
    log.unshift({...entry,time:Date.now()});log.length=Math.min(log.length,40);
    write(historyKey,log);render();
   }
  }
  return view;
 }
 function annotate(container,id,generation,delight,depth,local,curves,six){
  if(six?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('가슴 6축 자동 피팅'),six.build].filter(Boolean).join(' · ');
   container.append(label);
   // A six-axis job superseded the independent fit.
   local=null;
  }else if(curves?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('사진 곡률 직접 피팅'),curves.build].filter(Boolean).join(' · ');
   container.append(label);
   // Older curve fits bypassed the other texture and depth passes.
   generation=delight=depth=local=null;
  }
  if(local?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('가슴 독립 보정'),local.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  if(depth?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('다중 시점 깊이 추정'),depth.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  if(delight?.enabled===true){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),t('인체 디라이팅'),delight.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  // Older saved jobs can still describe the retired contour pass.
  const selected=chestFeatures.filter(f=>generation?.[f.id]===true);
  if(generation?.chestContour===true&&!six?.enabled&&!local?.enabled)selected.push({name:'사선·측면 가슴 윤곽'});
  if(selected.length){
   const label=document.createElement('small');
   label.textContent=[t('실험실'),...selected.map(f=>t(f.name)),generation.build].filter(Boolean).join(' · ');
   container.append(label);
  }
  const last=log.find(r=>r.id===id&&(r.guide||r.light));
  if(!last)return;
  const label=document.createElement('small');
  label.textContent=t('최근 실험')+' · '+describe(last);
  container.append(label);
 }
 function annotateHair(container,hair){
  if(hair?.enabled!==true)return;
  const label=document.createElement('small');
  const styleName=Object.hasOwn(hairStyleLabels,hair.style)?t(hairStyleLabels[hair.style]):'';
  const partName=Object.hasOwn(hairPartingLabels,hair.parting)?t(hairPartingLabels[hair.parting]):'';
  const qualityName=Object.hasOwn(hairQualityLabels,hair.quality)?t(hairQualityLabels[hair.quality]):'';
  label.textContent=[t('실험실'),t('헤어 V10 물리 생성'),styleName,partName,qualityName,hair.build].filter(Boolean).join(' · ');
  container.append(label);
 }
 function openSettings(id){
  by('conn').click();by('labChoice')?.click();openGroup(id);
 }
 by('labOpen').onclick=()=>openSettings('preview');
 by('labLimbLink').onclick=()=>openSettings('body');
 by('labBefore').onclick=()=>{after=false;refresh()};
 by('labAfter').onclick=()=>{after=true;refresh()};
 by('labTexture').onclick=()=>{after=true;document.querySelector('[data-look="texture"]').click()};
 window.addEventListener('gnm:language',()=>{
  render();
  if(by('labPrefs'))setupGroups();
 });
 function generationHeaders(auto){
  const headers={...limbHeaders(limbs),...chestLabHeaders(chest,auto)};
  if(humanDelight)headers['X-Studio-Human-Delight']='1';
  if(auto===true&&photoDepth)headers['X-Studio-Photo-Depth']='1';
  return headers;
 }
 return {attach,preview,annotate,annotateHair,bustTopo:()=>bustTopo,earMode:()=>earMode({autoEars,deferEars}),regionEnabled:()=>regionEnabled,syncLink,generationHeaders,hairHeaders:()=>hairV10Headers(hairV10)};
}
