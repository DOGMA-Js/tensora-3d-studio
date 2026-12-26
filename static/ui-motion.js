// One browser-local preference per surface. Number transitions run only on changes.
export const storageKey='tensora.ui-motion.v1';
const effects=['fade','rise','slide','zoom','spring','none'];
const labels=['페이드','떠오르기','슬라이드','확대','탄성','없음'];
const groups=[
 ['공통 동작',{menu:'전체 메뉴',buttons:'버튼 반응',dialog:'대화상자',view:'3D 시점 전환',look:'재질 전환'}],
 ['작업 탭',{generate:'메시 생성',combined:'전신+얼굴',face:'얼굴', 'sculpt-face':'얼굴 조형','sculpt-body':'신체 조형',hair:'헤어 디자인',rig:'부위 · 리깅',compare:'모델 비교',review:'AI 편집',export:'내보내기'}],
 ['화면',{history:'작업 기록',settings:'설정',guide:'사진 가이드',workspace:'작업실'}],
];
const scopes={all:'전체 기본값',...Object.assign({},...groups.map(([,items])=>items))};
const base={effect:'rise',ms:240};
export function normalize(raw){
 const result={enabled:raw?.enabled!==false,profiles:{all:{...base}}};
 for(const key of Object.keys(scopes)){
  const value=raw?.profiles?.[key];
  if(effects.includes(value?.effect)&&Number.isInteger(value.ms)&&value.ms>=100&&value.ms<=600)
   result.profiles[key]={effect:value.effect,ms:value.ms};
 }
 return result;
}
let prefs=normalize(),reduced,refreshMeter;
const active=new Map();
const by=id=>document.getElementById(id);
const t=key=>window.GNM_LANG.t(key);
function profile(key){return prefs.profiles[key]||prefs.profiles.all}
function enabled(){return prefs.enabled&&!reduced?.matches}
function stop(el){
 const anim=active.get(el);
 if(anim){active.delete(el);anim.cancel()}
}
function syncPreferences(){
 for(const el of active.keys())stop(el);
 const root=document.documentElement;
 root.classList.toggle('ui-still',!enabled());
 root.classList.toggle('ui-still-buttons',profile('buttons').effect==='none');
 root.classList.toggle('ui-still-menu',profile('menu').effect==='none');
 refreshMeter?.();
}
export function cameraMotion(){
 const {effect,ms}=profile('view');
 return {effect,duration:enabled()&&effect!=='none'?ms:0};
}
const easing='cubic-bezier(.2,.75,.24,1)';
function frames(effect,kind,left){
 if(kind==='button'){
  if(effect==='fade')return [{opacity:.62},{opacity:1}];
  if(effect==='slide')return [{translate:'-2px 0'},{translate:'0 0'}];
  if(effect==='rise')return [{translate:'0 2px'},{translate:'0 0'}];
  return effect==='spring'?[{scale:.94},{scale:1.035,offset:.56},{scale:1}]:[{scale:.95},{scale:1}];
 }
 const opacity=kind==='scene' ? .72 : .14;
 if(effect==='fade'||kind==='root')return [{opacity},{opacity:1}];
 const amount=kind==='scene'?5:12;
 if(effect==='slide')return [{opacity,translate:(left?-amount:amount)+'px 0'},{opacity:1,translate:'0 0'}];
 if(effect==='rise')return [{opacity,translate:'0 '+(kind==='menu'?-6:amount)+'px'},{opacity:1,translate:'0 0'}];
 const start={opacity,scale:kind==='scene' ? .99 : .955},end={opacity:1,scale:1};
 return effect==='spring'?[start,{opacity:1,scale:1.012,offset:.65},end]:[start,end];
}
export function enter(el,key,kind='panel',left=false){
 if(!el)return;
 stop(el);
 const {effect,ms}=profile(key);
 if(!enabled()||effect==='none'||el.hidden||document.hidden||!el.animate)return;
 const duration=kind==='button'?Math.min(230,ms):ms;
 const anim=el.animate(frames(effect,kind,left),{duration,easing:effect==='spring'?'ease-out':easing});
 active.set(el,anim);
 anim.onfinish=anim.oncancel=()=>{if(active.get(el)===anim)active.delete(el)};
}
export function initMotion(){
 try{prefs=normalize(JSON.parse(localStorage.getItem(storageKey)))}catch{}
 reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
 syncPreferences();
 reduced.addEventListener('change',()=>{syncPreferences();if(by('motionPrefs'))refreshSettings()});
 refreshMeter=installMeshMeter();
 document.addEventListener('visibilitychange',()=>{if(document.hidden)syncPreferences();else refreshMeter?.()});
 document.addEventListener('click',e=>{
  const b=e.target.closest?.('button');
  if(b&&!b.disabled&&!b.matches('[aria-disabled="true"],#wbMenu-main')&&e.isTrusted)enter(b,'buttons','button');
 },true);
 const targets=new Map();
 const popups=new Map([['wbPanel-main','menu'],['downloads','export'],['shadowPanel','menu']]);
 for(const el of document.querySelectorAll('[data-wb-submenu]'))popups.set(el.id,'menu');
 for(const [id,key] of popups)targets.set(by(id),key);
 // Limit observation to the state owners, never the canvas or changing slider labels.
 document.querySelector('button[data-wb-tool="compare"]')?.addEventListener('click',()=>enter(by('compareBox'),'compare'));
 const body=document.body,inspector=by('wbInspector');
 let tool=body.dataset.wbTool||'generate',opened=body.classList.contains('wb-inspector-open');
 const observer=new MutationObserver(records=>{
  for(const el of new Set(records.map(r=>r.target))){
   if(el===body){
    const next=body.dataset.wbTool||'generate',visible=body.classList.contains('wb-inspector-open');
    if(next!==tool||(!opened&&visible&&window.innerWidth<=920)){
     const pane=next==='generate'?inspector.querySelector('.fields'):by(next==='rig'?'rigPane':'futurePane');
     enter(pane,next);
    }
    tool=next;opened=visible;continue;
   }
   const key=targets.get(el);
   if(el.hidden){stop(el);continue}
   if(el.id==='wbPanel-main'){
    // A transformed parent would move its fixed-position flyout.
    enter(el,key,'root');
    for(const item of el.querySelectorAll('.wb-menu-category > span'))enter(item,key,'menu');
   }else enter(el,key,'menu',el.dataset.wbPlacement==='left');
  }
 });
 observer.observe(body,{attributes:true,attributeFilter:['data-wb-tool','class']});
 for(const el of targets.keys())if(el)observer.observe(el,{attributes:true,attributeFilter:['hidden']});
 document.addEventListener('toggle',e=>{
  if(e.target.matches?.('dialog[open]:not(#modal)'))enter(e.target,'guide');
 },true);
 window.addEventListener('gnm:language',()=>{if(by('motionPrefs'))refreshSettings()});
}

// Tile each strip twice so the grains travel without a jump at the loop seam.
// Only the two strips move. We never allocate particles in the frame loop.
function goldStrip(id,count,seed){
 const noise=()=>((seed=seed*16807%2147483647)/2147483647);
 let dust='';
 for(let i=0;i<count;i++){
  const x=(noise()*340).toFixed(1),y=(noise()*8).toFixed(1);
  const radius=(.35+noise()**3*.94).toFixed(2);
  dust+='<circle cx="'+x+'" cy="'+y+'" r="'+radius+'" opacity="'+(.32+.68*noise()).toFixed(2)+'"/>';
 }
 return `<svg class="meshDust" viewBox="0 0 680 8" preserveAspectRatio="none">
  <defs><pattern id="${id}" patternUnits="userSpaceOnUse" width="340" height="8">${dust}</pattern></defs>
  <rect width="680" height="8" fill="url(#${id})"/>
 </svg>`;
}

// Reflect the existing job progress, including jobs restored after a reload.
// Polls at the same percentage never restart the counter or invent more progress.
function installMeshMeter(){
 const empty=by('empty'),panel=by('progress'),label=by('progressLabel'),conn=by('conn');
 const bar=panel?.querySelector('progress');
 if(!empty||!bar||!label)return;
 const meter=document.createElement('div');
 meter.id='meshMeter';meter.hidden=true;
 meter.innerHTML=`<div class="meshStage"></div>
 <div class="meshReadout" aria-hidden="true"><span>0</span><small>%</small></div>
 <div class="meshTrack" aria-hidden="true">
  <div class="meshFill">${goldStrip('meshGold',210,37)}${goldStrip('meshSpark',78,79)}<div class="meshGlint"></div></div>
 </div>`;
 empty.prepend(meter);
 const number=meter.querySelector('.meshReadout span'),fill=meter.querySelector('.meshFill');
 const phase=meter.querySelector('.meshStage');
 bar.setAttribute('aria-labelledby','progressLabel');
 let visible=true,frame=0,value=0,target=-1;
 function paint(next){
  value=next;
  number.textContent=String(Math.floor(next));
  fill.style.width=next+'%';
 }
 function cancel(){if(frame)cancelAnimationFrame(frame);frame=0}
 function refresh(){
  const running=!panel.hidden&&!empty.hidden;
  if(!running){
   if(!meter.hidden){
    cancel();meter.hidden=true;empty.classList.remove('buildingMesh');target=-1;paint(0);
   }
   return;
  }
  meter.hidden=false;empty.classList.add('buildingMesh');
  const offline=conn?.classList.contains('down');
  const text=offline?by('connected').textContent:label.textContent;
  if(phase.textContent!==text)phase.textContent=text;
  const next=Math.max(0,Math.min(100,Math.floor(bar.value)));
  const animate=visible&&!document.hidden&&!offline&&enabled()&&profile('generate').effect!=='none';
  meter.classList.toggle('moving',animate&&next<100);
  if(!animate){cancel();target=next;paint(next);return}
  if(next===target)return;
  cancel();target=next;
  if(target<=value){paint(target);return}
  const from=value,start=performance.now(),duration=Math.min(540,220+12*(target-from));
  function tick(now){
   const t=Math.max(0,Math.min(1,(now-start)/duration));
   paint(t===1?target:from+(target-from)*(1-(1-t)**2));
   frame=t<1?requestAnimationFrame(tick):0;
  }
  frame=requestAnimationFrame(tick);
 }
 // These nodes and their observers live for the lifetime of the Studio page.
 const changes=new MutationObserver(refresh);
 changes.observe(panel,{attributes:true,attributeFilter:['hidden','value'],childList:true,subtree:true});
 changes.observe(empty,{attributes:true,attributeFilter:['hidden']});
 if(conn)changes.observe(conn,{attributes:true,attributeFilter:['class'],childList:true,subtree:true});
 if('IntersectionObserver' in window){
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;refresh()}).observe(empty);
 }
 refresh();
 return refresh;
}

// Settings use the same profiles and preview path as the workbench.
const glyphs=[
 'M4 12h2m3 0h3m3 0h6M5 8v8M10 6v12M18 4v16',
 'M5 18h14M12 15V4M7 9l5-5 5 5',
 'M4 12h16m-5-5 5 5-5 5M4 7v10',
 'M9 5H5v4m10-4h4v4M9 19H5v-4m10 4h4v-4M9 9h6v6H9z',
 'M3 16c5 0 5-12 9-12s3 12 6 12 2-6 4-6M3 20h18',
 'M5 5l14 14M19 5 5 19'
];
export function settingsHeader(){
 return `<div class="motionTabs" role="group" aria-label="설정">
  <button type="button" aria-pressed="true" aria-controls="generalPrefs" id="generalChoice">일반</button>
  <button type="button" aria-pressed="false" aria-controls="motionPrefs" id="motionChoice">애니메이션</button>
 </div>`;
}
export function settingsPanel(){
 return `<section id="motionPrefs" hidden>
  <div class="motionTop"><label for="motionEnabled">화면 애니메이션</label>
   <input type="checkbox" id="motionEnabled" role="switch"></div>
  <div class="motionRow"><label for="motionScope">적용 대상</label><select id="motionScope" data-no-i18n></select></div>
  <div id="motionStage"><div id="motionSample" aria-hidden="true"><i></i><span></span><span></span><span></span></div>
   <button type="button" id="motionReplay"><i data-i="Play"></i><span>미리보기</span></button></div>
  <div class="motionCaption"><span>전환 효과</span><small id="motionSource"></small></div>
  <div class="motionEffects" role="group" aria-label="전환 효과">${effects.map((id,i)=>
   `<button type="button" data-effect="${id}" aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${glyphs[i]}"/></svg><span>${labels[i]}</span></button>`).join('')}</div>
  <div class="motionRow"><label for="motionTime">재생 시간</label>
   <input id="motionTime" type="range" min="100" max="600" step="20">
   <output for="motionTime" id="motionMs"></output>
  </div>
  <p class="sub" id="motionNote" role="status"></p>
  <div class="motionReset"><button type="button" id="motionDefault">기본값 따르기</button>
   <button type="button" id="motionReset">전체 초기화</button></div>
 </section>`;
}
function refreshSettings(){
 const sel=by('motionScope'),key=sel.value||'all';
 const option=(id)=>new Option(t(scopes[id])+(id!=='all'&&prefs.profiles[id]?'  •':''),id);
 sel.replaceChildren(option('all'));
 for(const [name,items] of groups){
  const group=document.createElement('optgroup');group.label=t(name);
  for(const id of Object.keys(items))group.append(option(id));
  sel.append(group);
 }
 sel.value=key;
 const {effect,ms}=profile(key);
 by('motionEnabled').checked=prefs.enabled;
 by('motionTime').value=ms;
 by('motionMs').textContent=ms+' ms';
 by('motionReplay').disabled=!enabled()||effect==='none';
 by('motionDefault').disabled=key==='all'||!prefs.profiles[key];
 by('motionSource').textContent=t(key==='all'?'공통':prefs.profiles[key]?'개별 설정':'기본값 사용 중');
 by('motionNote').textContent=t(reduced?.matches?'기기의 동작 줄이기가 켜져 있어 애니메이션을 재생하지 않습니다.':
  !prefs.enabled?'애니메이션이 꺼져 있습니다. 설정값은 유지됩니다.':
  key==='view'?'시점 전환에는 선택한 효과의 속도 곡선과 재생 시간이 적용됩니다.':
  key==='buttons'?'버튼은 빠른 조작을 위해 최대 230ms로 짧게 반응합니다.':
  '변경 사항은 이 브라우저에 저장됩니다. • 표시는 개별 설정입니다.');
 for(const b of by('motionPrefs').querySelectorAll('[data-effect]'))b.setAttribute('aria-pressed',String(b.dataset.effect===effect));
}
export function attachSettings(){
 const sel=by('motionScope'),time=by('motionTime'),sample=by('motionSample');
 function switchTo(motion){
  by('motionPrefs').hidden=!motion;by('generalPrefs').hidden=motion;
  by('generalChoice').setAttribute('aria-pressed',String(!motion));
  by('motionChoice').setAttribute('aria-pressed',String(motion));
  by('modal').scrollTop=0;
  enter(by(motion?'motionPrefs':'generalPrefs'),'settings');
 }
 by('generalChoice').onclick=()=>switchTo(false);
 by('motionChoice').onclick=()=>switchTo(true);
 function preview(){enter(sample,sel.value,sel.value==='buttons'?'button':'panel')}
 function save(){
  syncPreferences();refreshSettings();
  try{localStorage.setItem(storageKey,JSON.stringify(prefs))}
  catch{by('motionNote').textContent=t('이 브라우저에서는 설정을 저장할 수 없습니다.')}
  preview();
 }
 function change(part){
  const key=sel.value;
  prefs.profiles[key]={...profile(key),...part};
  save();
 }
 by('motionEnabled').onchange=e=>{prefs.enabled=e.target.checked;save()};
 sel.onchange=()=>{refreshSettings();preview()};
 time.oninput=()=>{by('motionMs').textContent=time.value+' ms'};
 time.onchange=()=>change({ms:Number(time.value)});
 for(const b of by('motionPrefs').querySelectorAll('[data-effect]'))b.onclick=()=>change({effect:b.dataset.effect});
 by('motionDefault').onclick=()=>{delete prefs.profiles[sel.value];save()};
 by('motionReset').onclick=()=>{prefs=normalize();save()};
 by('motionReplay').onclick=preview;
 refreshSettings();
}
