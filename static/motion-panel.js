// Full-body motion list. Playback and pose restoration live in body-motion.
const armPose=arms=>'<circle cx="13" cy="4" r="2.25"/><path d="M9 8h8m-4 0v7l-4 8m4-8 4 8M9 8'+arms+'"/>';
const figures={
 natural:armPose(' 7 12l-1 5M17 8l2 4 1 5'),
 power:'<circle cx="14" cy="4" r="2.25"/><path d="m3 14 5-5 5-1 4 4 6-2M13 8l-2 7-6 7m6-7 5 1 4 6"/>',
 hipR:armPose(' 4 13l6 2M17 8l2 4 1 5'),
 hipL:armPose(' 7 12l-1 5M17 8l5 5-6 2'),
 hips:armPose(' 4 13l6 2M17 8l5 5-6 2'),
 pocketR:armPose(' 6 12l4 5M17 8l2 4 1 5M7 17l4-2'),
 pockets:armPose(' 6 12l4 5M17 8l3 4-4 5M7 17l4-2m4 0 4 2'),
 arms:armPose(' 4 6 2 10M17 8l5-2 2 4'),
 walk:'<circle cx="14" cy="3.5" r="2"/><path d="M6 14l4-6h7l3 7m-9-7 1.5 6.5L10 23m5-15-2.5 6.5 4 8M3 23h4m12 0h4"/>',
 turn:'<circle cx="13" cy="4" r="2"/><path d="M7 10l5-2 6 1m-6-1 1 7-4 8m4-8 3 8M4 13c-6 6 24 6 18 0m-1 4 2-4-4-1"/>',
 pose:'<circle cx="13" cy="4" r="2"/><path d="M10 8 5 12l5 4m0-8h6l4 8M10 8l2 5-2 3 5 7m1-15-2 5 1 3-7 7"/>',
 all:'<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="15" y="3" width="8" height="8" rx="2"/><rect x="3" y="15" width="8" height="8" rx="2"/><rect x="15" y="15" width="8" height="8" rx="2"/>',
 jog:'<circle cx="17" cy="4" r="2.1"/><path d="M6 11l4-4 5 1-3 7 5 2 2 6M15 8l3 4 5-1M12 15l-3 5H3M3 14h4M2 17h2"/>',
 star:'<path d="m13 2.5 3.3 6.7 7.4 1-5.4 5.2 1.3 7.3-6.6-3.5-6.6 3.5 1.3-7.3-5.4-5.2 7.4-1z"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 6 6"/>',
 close:'<path d="M6 6l14 14M20 6 6 20"/>',
 play:'<path fill="currentColor" d="M8 4.5v17L22 13z"/>',
 pause:'<path stroke-width="4" d="M9 6v14m8-14v14"/>',
 stop:'<rect x="6" y="6" width="14" height="14" rx="1.5" fill="currentColor"/>',
 loop:'<path d="m17 2 4 4-4 4m4-4H8a5 5 0 0 0-5 5v1m6 12-4-4 4-4m-4 4h13a5 5 0 0 0 5-5v-1"/>',
 travel:'<path d="M4 13h18m-6-6 6 6-6 6M4 6v14"/>',
 still:'<path d="m3 9 5 4-5 4m20-8-5 4 5 4M13 5v16"/>',
 soundless:'<path stroke-width="2.8" d="M5 10v6M10 5v16M15 9v8M20 6v14"/>'
};
const icon=key=>'<svg viewBox="0 0 26 26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(figures[key]||figures.play)+'</svg>';
const favoritesKey='tensora.body-motion.favorites.v1';
const norm=t=>String(t||'').normalize('NFKC').toLowerCase().replace(/[\s·_\-./]+/g,'');
const clock=seconds=>{
 const tenths=Math.max(0,Math.floor((Number(seconds)||0)*10+.0001));
 return Math.floor(tenths/600)+':'+String(Math.floor(tenths/10)%60).padStart(2,'0')+'.'+tenths%10;
};
function title(el,text){el.title=text;el.setAttribute('aria-label',text)}
function pressed(el,v){el.setAttribute('aria-pressed',String(!!v))}
function button(name,text){
 const b=document.createElement('button');b.type='button';b.innerHTML=icon(name);title(b,text);return b;
}
function label(value,kind){
 const el=document.createElement('span');el.textContent=value;el.className=kind;return el;
}
function option(value,label){
 const el=document.createElement('option');el.value=value;el.textContent=label;return el;
}
// Playback belongs to motionDesk. Rebuild labels on a language change without
// reloading the clip, changing timeline position or losing the current filters.
export function createMotionPanel(options){
 let panel=mountMotionPanel(options);
 function translate(){
  const snapshot=panel.snapshot();
  panel.destroy();
  panel=mountMotionPanel(options,snapshot);
 }
 window.addEventListener('gnm:language',translate);
 return {
  sync(state){panel.sync(state)},
  destroy(){window.removeEventListener('gnm:language',translate);panel.destroy()}
 };
}

function mountMotionPanel({root,groups,onSelect,onToggle,onStop,onSeek,onSpeed,onLoop,onTravel,onClose},prior={}){
 const {t,bind}=window.GNM_LANG;
 const caption=value=>value?.split(' · ').map(part=>t(part)).join(' · ');
 groups=groups.map(g=>({...g,title:t(g.title),description:t(g.description),
  tags:[...g.tags,g.title,t(g.description)],variants:g.variants.map(v=>({...v,
   label:caption(v.label),armLabel:t(v.armLabel),description:t(v.description)
  }))
 }));
 const index=new Map(),saved=new Set(),byGroup=new Set(),keywords=new Map(),categoryButtons=new Map();
 for(const g of groups){
  byGroup.add(g.id);
  for(const v of g.variants)index.set(v.id,{group:g,variant:v});
  keywords.set(g.id,norm([g.title,...g.tags,...g.variants.flatMap(v=>[v.label,v.source,v.clip])].join(' ')));
 }
 try{
  const initial=JSON.parse(localStorage.getItem(favoritesKey)||'[]');
  if(Array.isArray(initial))for(const id of initial)if(byGroup.has(id))saved.add(id);
 }catch{/* An unavailable browser store still permits in-memory favorites. */}
 let state={clipId:null,playing:false,loading:false,time:0,duration:0,speed:1,loop:true,travel:false,error:''};
 let {category='all',favorites=false,mood='all',gaitOpen=false,heelCm=7,walkHeight=0,walkArm='signature'}=prior;
 let visible=[],destroyed=false;
 const rows=new Map();
 const get=id=>root.querySelector('#'+id);
 root.innerHTML=`
  <div class="bm-header">
   <div class="bm-heading"><h1>전신 모션</h1><span id="bmCount" role="status"></span>
    <button type="button" id="bmFavorites" aria-pressed="false">${icon('star')}즐겨찾기</button>
    <button type="button" id="bmClose" title="메시 생성으로 돌아가기" aria-label="메시 생성으로 돌아가기">${icon('close')}</button>
   </div>
   <label class="bm-query">${icon('search')}<input type="search" id="bmSearch" aria-label="모션 검색" autocomplete="off" spellcheck="false"></label>
   <div id="bmCategories" role="group" aria-label="동작 분류"></div>
   <div id="bmMoods" role="group" aria-label="걷기 스타일" hidden></div>
   <div id="bmHeels" hidden>
    <div class="bm-height-heading"><strong>굽 높이</strong><span>팔 동작 7종</span></div>
    <div id="bmHeights" role="group" aria-label="굽 높이"></div>
   </div>
  </div>
  <div id="bmList" aria-label="모션 목록" role="group"></div>
  <div class="bm-player">
   <div id="bmError" role="alert" hidden></div>
   <div class="bm-selection"><strong id="bmNow"></strong><select id="bmVariant" aria-label="모션 버전"></select>
    <button type="button" hidden id="bmGait" aria-controls="bmGaitPanel" aria-expanded="false">보행 주기</button>
   </div>
   <div id="bmOrigin"></div>
   <div id="bmWalkMix" hidden>
    <div class="bm-mix-row"><span>굽 높이</span><div id="bmWalkHeights" role="group" aria-label="걷기 굽 높이"></div></div>
    <div class="bm-mix-row"><label for="bmWalkArm">팔 동작</label><div class="bm-arm-row">
     <select id="bmWalkArm"></select><button id="bmWalkReset" type="button" title="맨발과 원래 팔 동작으로 복원">기본값</button>
    </div></div>
   </div>
   <div id="bmGaitPanel" hidden>
    <div class="bm-gait-head"><strong id="bmSupport"></strong><span id="bmPhaseName"></span></div>
    <div class="bm-foot-line"><span>오른발</span><div class="bm-foot-track"><span>입각기 60%</span><span>유각기 40%</span></div></div>
    <div class="bm-foot-line"><span>왼발</span><div class="bm-foot-track bm-foot-left"><span></span><span>유각기</span><span>입각기</span></div></div>
    <div id="bmPhaseSteps" role="group" aria-label="오른발 기준 단계별 일시 정지"></div>
   </div>
   <div class="bm-time"><span id="bmAt"></span><input id="bmSeek" type="range" min="0" max="0" step="0.01" value="0" aria-label="재생 위치"><span id="bmEnd"></span></div>
   <div class="bm-actions">
    <button type="button" id="bmToggle"></button>
    <button type="button" id="bmStop" aria-label="정지하고 원래 자세로" title="정지하고 원래 자세로">${icon('stop')}</button>
    <select id="bmSpeed" aria-label="재생 속도" title="재생 속도"></select>
    <button type="button" id="bmLoop" aria-label="반복 재생" title="반복 재생">${icon('loop')}</button>
    <button type="button" id="bmTravel"></button>
   </div>
   <button type="button" id="bmExport">캐릭터 GLB 내보내기</button>
  </div>`;
 bind(root);
 const query=get('bmSearch'),list=get('bmList'),variant=get('bmVariant'),favorite=get('bmFavorites');
 const timeline=get('bmSeek'),at=get('bmAt'),end=get('bmEnd'),speed=get('bmSpeed'),loop=get('bmLoop');
 const now=get('bmNow'),origin=get('bmOrigin'),travel=get('bmTravel'),toggle=get('bmToggle'),stop=get('bmStop'),error=get('bmError');
 query.value=prior.query||'';
 const autoRate=option('0',t('자동'));
 speed.append(autoRate);
 for(const value of [.25,.5,.75,1,1.1,1.15,1.2,1.25,1.5,2])speed.append(option(value,value+'×'));
 get('bmClose').onclick=()=>onClose();
 const cats=get('bmCategories'),moods=get('bmMoods');
 const heels=get('bmHeels'),heights=get('bmHeights');
 const mix=get('bmWalkMix'),walkHeights=get('bmWalkHeights'),armSelect=get('bmWalkArm'),walkReset=get('bmWalkReset');
 const combos=groups.find(g=>g.variants[0]?.styleId)?.variants||[];
 const walkVariant=g=>g.variants.find(v=>v.heelCm===walkHeight&&v.arm===walkArm);
 function setMix(cm,arm){
  const entry=index.get(state.clipId);
  if(!entry?.variant.styleId)return;
  const next=entry.group.variants.find(v=>v.heelCm===cm&&v.arm===arm);
  if(!next||next.id===state.clipId)return;
  onSelect(next.id);
 }
 for(const v of combos){
  if(v.heelCm===0)armSelect.append(option(v.arm,v.armLabel));
  if(v.arm!=='signature')continue;
  const b=document.createElement('button');b.type='button';b.dataset.walkCm=v.heelCm;
  b.textContent=v.heelCm?v.heelCm+'cm':t('맨발');b.onclick=()=>setMix(v.heelCm,walkArm);
  walkHeights.append(b);
 }
 armSelect.onchange=()=>setMix(walkHeight,armSelect.value);
 walkReset.onclick=()=>setMix(0,'signature');
 function syncMix(v){
  mix.hidden=!v?.styleId;
  if(mix.hidden)return;
  walkHeight=v.heelCm;walkArm=v.arm;armSelect.value=walkArm;
  for(const b of walkHeights.children)pressed(b,Number(b.dataset.walkCm)===walkHeight);
  walkReset.disabled=walkHeight===0&&walkArm==='signature';
  for(const [id,row] of rows)if(row.g.variants[0]?.styleId)rowState(id);
 }
 const heelOptions=groups.find(g=>g.category==='arms')?.variants||[];
 function switchHeight(cm){
  const current=index.get(state.clipId);
  const arm=current?.group.category==='arms'?current.group:groups.find(g=>g.category==='arms');
  const next=arm?.variants.find(v=>v.heelCm===cm);
  if(!next)return;
  heelCm=cm;
  if(next.id!==state.clipId){
   const match=current?.group===arm&&!state.loading;
   onSelect(next.id,match?{ratio:state.duration?state.time/state.duration:0,playing:state.playing,posed:true}:null);
  }
  renderList();
 }
 for(const v of heelOptions){
  const b=document.createElement('button');b.type='button';b.textContent=v.label;
  b.dataset.heelCm=v.heelCm;b.onclick=()=>switchHeight(v.heelCm);
  title(b,v.heelCm?t('굽 높이 {0}',v.label):t('맨발로 걷기'));heights.append(b);
 }
 for(const [id,text] of [['all','전체'],['chic','도도한'],['grace','우아한']]){
  const b=button('walk',t(text));b.textContent=t(text);b.dataset.mood=id;
  b.onclick=()=>{mood=id;renderList()};moods.append(b);
 }
 const phasePanel=get('bmGaitPanel'),phaseButton=get('bmGait'),stepBar=get('bmPhaseSteps');
 // Each row gives the event boundary and a representative inspection point.
 const stages=[[0,0,'뒤꿈치 접촉'],[2,6,'체중 받기'],[12,20,'중간 디딤'],[31,40,'뒤꿈치 들기'],
               [50,50,'밀어내기'],[60,60,'발끝 떼기'],[75,78,'발 넘기기'],[87,94,'착지 준비']];
 for(const [,at,name] of stages){
  const b=document.createElement('button');b.type='button';b.dataset.phase=at;
  b.append(label(at+'%',''),label(t(name),''));title(b,t('오른발 {0}% · {1}에서 정지',at,t(name)));
  b.onclick=()=>{
   const period=index.get(state.clipId)?.variant.strideSeconds;
   if(!period||state.loading)return;
   const start=state.time>=period?period:0;
   onSeek(start+period*at/100,true);
  };
  stepBar.append(b);
 }
 function syncGait(variant,seconds){
  const period=variant?.strideSeconds;
  phaseButton.hidden=!period;
  phaseButton.disabled=state.loading||!state.duration;
  phasePanel.hidden=!period||!gaitOpen||phaseButton.disabled;
  phaseButton.setAttribute('aria-expanded',String(!phasePanel.hidden));
  if(phasePanel.hidden)return;
  const p=seconds>=state.duration?100:(seconds/period*100+1e-6)%100;
  const stage=stages.findLastIndex(([from])=>p>=from);
  const support=t(p<10||p>=50&&p<60||p===100?'양발 지지':p<50?'오른발 지지':'왼발 지지');
  const phaseName=t('오른발 {0}% · {1}',Math.floor(p),t(stages[stage][2]));
  if(get('bmSupport').textContent!==support)get('bmSupport').textContent=support;
  if(get('bmPhaseName').textContent!==phaseName)get('bmPhaseName').textContent=phaseName;
  if(stepBar.dataset.active!==String(stage)){
   stepBar.dataset.active=stage;
   for(let i=0;i<stages.length;i++)stepBar.children[i].setAttribute('aria-current',String(i===stage));
  }
  phasePanel.style.setProperty('--phase',p+'%');
 }
 phaseButton.onclick=()=>{gaitOpen=!gaitOpen;syncGait(index.get(state.clipId)?.variant,state.time)};
 const initialHint=t('동작을 선택하면 재생됩니다. 정지하면 이전 자세로 돌아갑니다.');
 query.placeholder=t('걷기, 주머니, 옆으로 서기…');
 const categories={all:'전체',walk:'걷기',arms:'팔 동작',pose:'포즈',turn:'회전',jog:'달리기'};
 function initCategories(){
  for(const [id,text] of Object.entries(categories)){
   const b=button(id,t(text));b.dataset.bmCat=id;b.append(label(t(text),'bm-cat-name'));
   b.onclick=()=>{
    category=id;mood='all';renderList();
    if(category==='arms'&&index.get(state.clipId)?.group.category!=='arms'){
     const start=visible[0]&&selectedVariant(visible[0]);
     if(start)onSelect(start.id,{ratio:.22,posed:true,playing:state.playing});
    }
   };cats.append(b);categoryButtons.set(id,b);
  }
  origin.textContent=initialHint;origin.title=origin.textContent;
  renderList();
 }
 function starState(el,g){
  pressed(el,saved.has(g.id));title(el,t(saved.has(g.id)?'{0} 즐겨찾기 해제':'{0} 즐겨찾기 추가',g.title));
 }
 function selectedVariant(group){
  const entry=index.get(state.clipId);
  if(group.variants[0]?.styleId)return walkVariant(group)||group.variants[0];
  if(group.category==='arms')return group.variants.find(v=>v.heelCm===heelCm)||group.variants[0];
  return entry?.group===group?entry.variant:group.variants[0];
 }
 function choose(g){
  const clip=selectedVariant(g);
  if(!clip)return;
  if(clip.id===state.clipId&&!state.loading&&!state.error)onToggle();
  else onSelect(clip.id);
 }
 function rowState(id){
  const row=rows.get(id);if(!row)return;
  const {g,play,marker,duration}=row;
  const v=selectedVariant(g),active=v.id===state.clipId;
  pressed(play,active);play.parentElement.classList.toggle('bm-current',active);
  marker.innerHTML=icon(active&&state.playing?'soundless':(v.styleId?g.category:v.arm||g.category));
  play.dataset.bmClip=v.id;
  duration.textContent=t('{0}초',(v.duration||0).toFixed(1));
  if(g.category==='arms')play.querySelector('.bm-versions').textContent=v.label;
  if(v.styleId)play.querySelector('.bm-versions').textContent=walkHeight?walkHeight+'cm':t('맨발');
  title(play,g.title+' · '+(g.description||v.source+' · '+v.clip));
 }
 function renderList(){
  const words=query.value.trim().split(/\s+/).map(norm).filter(Boolean);
  moods.hidden=category!=='walk';
  heels.hidden=category!=='arms';
  for(const b of heights.children)pressed(b,Number(b.dataset.heelCm)===heelCm);
  for(const b of moods.children)pressed(b,mood===b.dataset.mood);
  visible=groups.filter(g=>(category==='all'||g.category===category)&&(!favorites||saved.has(g.id))&&
   (moods.hidden||mood==='all'||g.mood===mood)&&
   words.every(word=>keywords.get(g.id).includes(word)));
  for(const [key,b] of categoryButtons)pressed(b,category===key);
  pressed(favorite,favorites);
  get('bmCount').textContent=visible.length===groups.length?t('{0}종',groups.length):visible.length+' / '+groups.length;
  const fragment=document.createDocumentFragment();
  rows.clear();
  for(const g of visible){
   const entry=document.createElement('div');entry.className='bm-row';
   const play=button('play',g.title);play.className='bm-play';play.dataset.bmClip=g.variants[0].id;
   const marker=label('','bm-play-mark'),name=label(g.title,'bm-title'),duration=label('','bm-seconds');
   play.replaceChildren(marker,name);
   if(g.variants.length>1)play.append(label(t('{0}종',g.variants.length),'bm-versions'));
   play.append(duration);play.onclick=()=>choose(g);
   play.onkeydown=e=>{
    if(e.key!=='ArrowUp'&&e.key!=='ArrowDown')return;
    e.preventDefault();const sib=e.key==='ArrowUp'?entry.previousElementSibling:entry.nextElementSibling;
    sib?.querySelector('.bm-play')?.focus();
   };
   const star=button('star','');star.className='bm-star';star.dataset.bmStar=g.id;starState(star,g);
   star.onclick=()=>{
    saved.has(g.id)?saved.delete(g.id):saved.add(g.id);
    try{localStorage.setItem(favoritesKey,JSON.stringify([...saved]))}catch{}
    if(favorites)renderList();else starState(star,g);
   };
   entry.append(play,star);rows.set(g.id,{g,play,marker,duration});
   rowState(g.id);fragment.append(entry);
  }
  if(!visible.length){
   const empty=document.createElement('div');empty.className='bm-empty';
   empty.append(label(t(favorites&&!saved.size?'별을 눌러 모션을 모아 보세요.':'조건에 맞는 모션이 없습니다.'),''));
   const clear=button('all',t('전체 모션 보기'));clear.textContent=t('전체 모션 보기');
   clear.onclick=()=>{query.value='';category='all';mood='all';favorites=false;renderList()};
   empty.append(clear);fragment.append(empty);
  }
  list.replaceChildren(fragment);list.scrollTop=0;
  if(!state.clipId)toggle.disabled=!visible.length||state.loading;
 }
 favorite.onclick=()=>{favorites=!favorites;renderList()};
 query.oninput=renderList;
 query.onkeydown=e=>{
  if(e.isComposing)return;
  if(e.key==='Enter'&&visible.length){e.preventDefault();choose(visible[0])}
  if(e.key==='Escape'&&query.value){e.preventDefault();e.stopPropagation();query.value='';renderList()}
 };
 variant.onchange=()=>{
  const selected=index.get(variant.value);if(!selected)return;
  if(selected.group.category==='arms'){switchHeight(selected.variant.heelCm);return}
  onSelect(variant.value);
 };
 toggle.onclick=()=>{
  if(state.clipId){if(state.error)onSelect(state.clipId);else onToggle()}
  else if(visible.length)choose(visible[0]);
 };
 stop.onclick=()=>onStop();
 timeline.oninput=()=>onSeek(timeline.valueAsNumber);
 speed.onchange=()=>onSpeed(Number(speed.value));loop.onclick=()=>onLoop(!state.loop);
 travel.onclick=()=>onTravel(!state.travel);
 function sync(next){
  if(destroyed)return;
  const previous=state;state={...state,...next};
  const entry=index.get(state.clipId),has=!!entry;
  const changed=previous.clipId!==state.clipId;
  const duration=state.duration||entry?.variant.duration||0;
  if(changed||previous.loading!==state.loading||previous.playing!==state.playing||previous.error!==state.error||!now.textContent){
   if(changed||!now.textContent){
    syncMix(entry?.variant);
    variant.replaceChildren();variant.hidden=!has||entry.group.variants.length<2||!!entry.variant.styleId;
    if(has){
     if(!entry.variant.styleId)for(const v of entry.group.variants)variant.append(option(v.id,v.label));
     variant.value=state.clipId;
     origin.textContent=entry.variant.description||entry.group.description||entry.variant.source+' · '+entry.variant.clip;
     origin.title=origin.textContent;variant.title=entry.variant.label;
    }else{origin.textContent=initialHint;origin.title=origin.textContent}
    travel.disabled=!has||entry.variant.travel===false;
   }
   now.textContent=state.loading?t('불러오는 중…'):has?entry.group.title:t('모션을 선택하세요');
   now.title=has?entry.group.title:'';
   toggle.innerHTML=icon(state.playing?'pause':'play');
   title(toggle,t(state.playing?'일시 정지':state.error?'다시 불러오기':'재생'));
   toggle.disabled=state.loading||(!has&&!visible.length);
   stop.disabled=!has&&!state.loading;
   error.hidden=!state.error;error.textContent=t(state.error||'');
   const prior=index.get(previous.clipId)?.group; if(prior&&prior!==entry?.group)rowState(prior.id);
   if(has)rowState(entry.group.id);
  }
  const rate=String(state.autoSpeed?0:state.speed);
  const rateLabel=t('자동')+' '+(state.defaultSpeed||1)+'×';
  if(autoRate.textContent!==rateLabel)autoRate.textContent=rateLabel;
  if(speed.value!==rate)speed.value=rate;
  if(loop.getAttribute('aria-pressed')!==String(state.loop))pressed(loop,state.loop);
  if(travel.getAttribute('aria-pressed')!==String(state.travel)){
   pressed(travel,state.travel);
   travel.innerHTML=icon(state.travel?'travel':'still');travel.append(label(t(state.travel?'이동':'제자리'),''));
   title(travel,t(state.travel?'이동 경로 켜짐 · 제자리로 전환':'제자리 재생 · 이동 경로로 전환'));
  }
  timeline.disabled=!has||state.loading||!duration||!!state.error;
  if(timeline.max!==String(duration))timeline.max=String(duration);
  const pos=Math.max(0,Math.min(duration,state.time||0)),stamp=clock(pos),total=clock(duration);
  syncGait(entry?.variant,pos);
  if(at.textContent!==stamp){at.textContent=stamp;timeline.setAttribute('aria-valuetext',stamp+' / '+total)}
  if(end.textContent!==total)end.textContent=total;
  if(timeline.valueAsNumber!==pos)timeline.value=String(pos);
  timeline.style.setProperty('--bm-pct',(duration?pos*100/duration:0)+'%');
 }
 initCategories();sync(prior.state||state);
 list.scrollTop=prior.scrollTop||0;
 const snapshot=()=>({state,category,favorites,mood,gaitOpen,heelCm,walkHeight,walkArm,query:query.value,scrollTop:list.scrollTop});
 return {sync,snapshot,destroy(){destroyed=true;rows.clear();index.clear();keywords.clear();categoryButtons.clear();byGroup.clear();root.replaceChildren()}};
}
