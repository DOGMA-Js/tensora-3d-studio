import {atlasGait} from './atlas-v5-gait.js';
import {sliderFrames} from './sculpt-live.js';
import {installBrush,validateStrokes} from './atlas-v5-brush.js';
import {createAtlasMotion} from './atlas-v5-motion.js';

// Shape Atlas edits are always relative to the completed job, never to a preview.
const profiles={
 AtlasFit:'사진 자동 맞춤',Original:'원본',Custom:'자유 조형',
 Bell:'벨형',Upper:'상부 충실형',Shallow:'얕은형',Conical:'원추형',Wide:'넓은형',
 Outward:'바깥형',Slender:'슬림형',Low:'낮은형',Asym:'비대칭형',Round:'원형',Teardrop:'물방울형'
};
const controls={
 size:['크기',.55,2,1],strength:['적용 강도',0,1,1],spacing:['좌우 간격',-1,1,0],
 upper:['윗가슴 볼륨',-1,1,0],lift:['높이',-1,1,0],
 width:['가로 폭',-1,1,0],projection:['앞쪽 돌출',-1,1,0],lower:['아랫가슴 볼륨',-1,1,0],
 asymmetry:['좌우 부피 차이',-1,1,0],spread:['주변 확장 범위',0,1,.6],
 clavicle:['쇄골 아래',-1,1,0],flank:['옆가슴',-1,1,0],rib:['갈비뼈 앞쪽',-1,1,0]
};
const physicsControls={
 gravity:['중력',0,2,1],stiffness:['탄성 강도',0,1,.5],damping:['감쇠',0,1,.45]
};
const tabs={basic:'기본',detail:'세부 조형',region:'주변부',physics:'물리'};
const tabControls={basic:['size','strength','spacing','upper','lift'],
 detail:['width','projection','lower','asymmetry'],region:['spread','clavicle','flank','rib']};
const physicsPrefs=raw=>{
 const values={enabled:raw?.enabled===true};
 for(const [id,[,lo,hi,initial]] of Object.entries(physicsControls)){
  const v=raw?.[id];
  values[id]=Number.isFinite(v)&&v>=lo&&v<=hi?v:initial;
 }
 return values;
};
const defaults={profile:'AtlasFit',...Object.fromEntries(Object.entries(controls).map(([id,range])=>[id,range[3]]))};
const validRevision=revision=>typeof revision==='string'&&/^[a-f0-9]{64}$/.test(revision);
export const atlasCopy=job=>!!(job?.atlasV5||job?.editInfo?.atlasV5);

export function restoreAtlas(saved,revision){
 const settings=saved?.settings;
 if(!validRevision(revision)||saved?.revision!==revision||
    typeof settings?.profile!=='string'||!Object.hasOwn(profiles,settings.profile))return null;
 const result={profile:settings.profile};
 for(const [id,[,min,max]] of Object.entries(controls)){
  const v=settings[id];
  if(!Number.isFinite(v)||v<min||v>max)return null;
  result[id]=v;
 }
 if(settings.strokes?.length){
  if(!validateStrokes(settings.strokes))return null;
  result.strokes=settings.strokes;
 }
 if(settings.bodyValues!==undefined){
  const values=settings.bodyValues;
  if(!values||typeof values!=='object'||Array.isArray(values))return null;
  const keys=Object.keys(values);
  if(keys.some(key=>!Number.isFinite(values[key])||values[key]===0))return null;
  if(keys.length)result.bodyValues=Object.fromEntries(keys.map(key=>[key,values[key]]));
 }
 return result;
}

function sameBodyValues(a,b){
 const first=a.bodyValues||{},second=b.bodyValues||{};
 const keys=Object.keys(first);
 return keys.length===Object.keys(second).length&&keys.every(key=>first[key]===second[key]);
}

// Studio's SCP1 format holds positions and normals for *all* material groups.
// GLB seam duplicates have their own indices. Accessors shared by multiple
// materials appear once. Hair, eyes and other unrelated groups stay untouched.
function check(ok){
 if(!ok)throw Error('V5 미리보기와 원본 메시가 일치하지 않습니다.');
}
function accessor(base,positionId){
 check(base instanceof ArrayBuffer&&base.byteLength>=8&&Number.isInteger(positionId));
 const view=new DataView(base);
 check(view.getUint32(0)===0x53435031);
 let target;
 for(let off=8;off<view.byteLength;){
  check(off+8<=view.byteLength);
  const id=view.getUint32(off,true),count=view.getUint32(off+4,true);
  off+=8;
  check(count>0&&off+count*24<=view.byteLength);
  if(id===positionId){
   check(!target);
   target={xyz:new Float32Array(base,off,count*3),normal:new Float32Array(base,off+count*12,count*3)};
  }
  off+=count*24;
 }
 check(target);
 return target;
}

// Allocate a single output buffer per immutable reference. Physics frames use
// the accepted static sculpt as reference, never the preceding simulation step.
export function atlasWriter(base,positionId,ids){
 const original=accessor(base,positionId);
 const count=original.xyz.length/3;
 const array=v=>Array.isArray(v)||ArrayBuffer.isView(v);
 check(array(ids)&&ids.length<=count);
 const seen=new Uint8Array(count);
 for(const index of ids){
  check(Number.isInteger(index)&&index>=0&&index<count&&!seen[index]);
  seen[index]=1;
 }
 const buffer=base.slice(0),target=accessor(buffer,positionId);
 return data=>{
  const {delta,normals}=data;
  check(data.positionId===positionId&&data.ids?.length===ids.length&&array(delta)&&
        array(normals)&&delta.length===3*ids.length&&normals.length===delta.length);
  for(let i=0;i<ids.length;i++){
   check(data.ids[i]===ids[i]);
   for(let axis=0;axis<3;axis++){
    const k=3*i+axis,j=3*ids[i]+axis;
    check(Number.isFinite(delta[k])&&Number.isFinite(normals[k]));
    target.xyz[j]=original.xyz[j]+delta[k];target.normal[j]=normals[k];
    check(Number.isFinite(target.xyz[j])&&Number.isFinite(target.normal[j]));
   }
  }
  return buffer;
 };
}
export function atlasBuffer(base,data){
 return atlasWriter(base,data.positionId,data.ids)(data);
}

// Run one solve and keep only the newest pending value. Intermediate samples
// are display-only and must belong to the same uninterrupted gesture.
export function atlasQueue(request,accept,fail,sample){
 let active=false,next=null,serial=0;
 async function pump(){
  if(active||!next)return;
  const {token,settings,gesture}=next;
  active=true;next=null;
  try{
   const data=await request(settings);
   if(serial===token)accept(data,settings);
   else if(gesture&&gesture===next?.gesture)sample?.(data,settings,gesture);
  }catch(e){if(serial===token)fail(e)}
  finally{active=false;pump()}
 }
 function cancel(){serial++;next=null}
 return {cancel,send(settings,gesture=null){
  next={settings,gesture,token:++serial};pump();
 }};
}

function slider(id,source=controls){
 const [label,min,max,value]=source[id];
 return `<div class="av-range"><label for="av-${id}">${label}</label><output for="av-${id}"></output>
  <input id="av-${id}" type="range" min="${min}" max="${max}" step=".01" value="${value}"></div>`;
}
function physicsPanel(){
 return `<div class="av-bar av-physics"><label for="av-physicsEnabled">물리 미리보기</label>
  <input type="checkbox" role="switch" id="av-physicsEnabled" disabled></div>
  <p class="sub" id="av-motionNote" hidden>현재 메시에서는 물리 미리보기를 사용할 수 없습니다.</p>
  <div class="av-motion-actions av-gaits">
   <button type="button" id="av-walk" aria-pressed="false">걷기</button>
   <button type="button" id="av-run" aria-pressed="false">달리기</button>
   <button type="button" id="av-pause" disabled>일시 정지</button>
   <button type="button" id="av-rest" disabled>정지</button>
  </div>
  <p class="sub" id="av-gaitNote"></p>
  ${Object.keys(physicsControls).map(id=>slider(id,physicsControls)).join('')}
  <button id="av-jiggle" type="button">흔들기</button>
  <p class="sub">정면 기준으로 패드를 끌거나 방향키를 누른 뒤 놓으세요.</p>
  <div class="av-pads">${['L','R'].map(side=>`<button data-av-pad="${side}"><span>${side==='L'?'왼쪽':'오른쪽'}</span><i aria-hidden="true"></i></button>`).join('')}</div>`;
}
function panel(){
 const options=Object.entries(profiles).map(([value,label])=>`<option value="${value}">${label}</option>`).join('');
 const groups=Object.entries(tabs).map(([id,label])=>`<details class="av-section" id="av-group-${id}" ${id==='basic'?'open':''}>
  <summary>${label}</summary>
  ${id==='region'?'<label class="av-zone-toggle"><input id="av-showZones" type="checkbox" checked>모델에 영역 표시</label>':''}
  ${id==='detail'?'<p class="sub">좌우 부피 차이는 정면에서 보이는 방향을 기준으로 합니다.</p>':''}
  ${id==='physics'?physicsPanel():tabControls[id].map(name=>slider(name)).join('')}
  ${id==='region'?'<div id="av-neighbors"></div>':''}
 </details>`).join('');
 return `<div class="av-editor">
  <fieldset id="av-fields" disabled>
   <div class="av-scopes" role="group" aria-label="브러시 적용 범위">
    <button type="button" id="av-chest" aria-pressed="true">흉부 조형</button>
    <button type="button" id="av-body" aria-pressed="false">전신 조형</button>
   </div>
   <div class="av-bar"><label for="av-profile">형태</label>
    <button type="button" id="av-focus">흉부 확대</button></div>
   <select id="av-profile">${options}</select>
   <p class="sub" id="av-sourceNote" hidden>사진 자동 맞춤 없이 원본에서 바로 조형합니다.</p>
   <fieldset id="av-brush-tools"><div id="av-brush"></div></fieldset>
   <fieldset id="av-body-controls" hidden>
    <label for="av-body-part">바디 부위</label>
    <select id="av-body-part"></select>
    <div id="av-body-ranges"></div>
   </fieldset>
   ${groups}
  </fieldset>
  <section class="av-report"><h3>사진 자동 맞춤</h3>
   <div id="av-fit"></div><div id="av-metrics"></div><div id="av-mix"></div>
   <div id="av-result"><span id="av-volume"></span><span id="av-limit"></span></div>
  </section>
  <p class="sub">저장한 사본에서 이어서 조형할 수 있습니다.</p>
 </div>
 <div class="av-footer">
  <div class="av-state"><span role="status"></span><button id="av-retry" hidden>다시 시도</button></div>
  <div class="av-actions">
   <button type="button" id="av-compare" disabled>원본 보기</button>
   <button type="button" data-write="save" disabled>사본 저장</button>
  </div>
  <label class="chooseFolder"><input id="av-folder" type="checkbox">저장 폴더 직접 선택</label>
  <div class="av-downloads">
   <button data-write="glb" disabled>GLB</button><button data-write="obj" disabled>OBJ</button>
   <button data-write="rig" title="별도 헤어를 제외한 리깅 GLB" disabled>리깅 GLB</button>
  </div>
 </div>`;
}

export function atlasHistory(limit=128){
 const undo=[],redo=[];
 let last=null,group=null;
 function end(){group=null}
 function seed(frame){last=frame;undo.length=redo.length=0;end()}
 function record(frame,gesture=null){
  if(!last){seed(frame);return}
  if(JSON.stringify(frame)===JSON.stringify(last))return;
  if(!gesture||group!==gesture){
   undo.push(last);
   if(undo.length>limit)undo.shift();
  }
  last=frame;group=gesture;redo.length=0;
 }
 function step(action){
  const [from,to]=action==='undo'?[undo,redo]:[redo,undo];
  if(!from.length)return null;
  end();to.push(last);last=from.pop();return last;
 }
 return {seed,record,step,end,get counts(){return [undo.length,redo.length]}};
}

function showReport($,report,t){
 const {status,beforePx,afterPx,confidence,weights}=report;
 const hasFit=status==='fit';
 const fit=confidence==='multi-view'?'다중 시점 맞춤':'제한된 시점 맞춤';
 const noFit=status==='original'?'원본 기준으로 조형 중입니다.':status==='no-views'?'사용할 사진이 없어 원본에서 조형합니다.':
  status==='safety-limit'?'안전 제한에 따라 원본에서 조형합니다.':'맞춤 개선이 없어 원본에서 조형합니다.';
 const prefit=status==='original'?null:report.prefit;
 $('#av-fit').textContent=t(prefit?(prefit.moved?'생성 시 사진 맞춤 완료 · 이 형상에서 조형합니다.':'생성 시 원래 형상을 유지했습니다.'):hasFit?fit:noFit);
 $('#av-metrics').textContent=Number.isFinite(beforePx)&&Number.isFinite(afterPx)?
  t('윤곽 오차')+' · '+beforePx.toFixed(2)+' → '+afterPx.toFixed(2)+' px':'';
 $('#av-mix').textContent=hasFit?Object.entries(weights||{}).filter(([k,v])=>Object.hasOwn(profiles,k)&&v>=.01)
  .sort((a,b)=>b[1]-a[1]).slice(0,3).map(([k,v])=>t(profiles[k])+' '+Math.round(v*100)+'%').join(' · '):'';
 showMeasures($,report,t);
}
function showMeasures($,report,t){
 const {volumeRatio,safetyScale}=report;
 const neighbors=$('#av-neighbors');
 const count=Number.isInteger(report.peripheralMoved)?
  t('주변 메시에서 정점 {0}개 이동',report.peripheralMoved.toLocaleString()):'';
 if(neighbors.textContent!==count)neighbors.textContent=count;
 const volume=$('#av-volume'),limit=$('#av-limit');
 const label=t('추정 부피')+' '+volumeRatio.toFixed(2)+'×';
 const warning=safetyScale<.99999?t('안전 제한')+' '+Math.round(safetyScale*100)+'%':'';
 if(volume.textContent!==label)volume.textContent=label;
 if(limit.textContent!==warning)limit.textContent=warning;
}

function frame(viewer,stage,name){
 viewer.home();
 viewer.view(name==='full'?'front':name);
 if(name==='full')return;
 // Keep the upper torso centered in Studio's height-normalized GNM T pose.
 const w=stage.clientWidth,h=stage.clientHeight;
 const pixels=Math.min(.84*(h-Math.min(75,.19*h)),.895*w);
 const factor=Math.min(6,Math.min(2.55*h,3.3*w)/pixels);
 if(factor>1)viewer.zoom(factor,0,-.23*pixels/(1-1/factor));
}

// Pointer capture is per pad, allowing two independent touches. The UI uses
// left and right as seen from the front, independent of the orbit camera.
function attachPad(button,motion){
 const side=button.dataset.avPad;
 let pointer=null,held=false;
 function set(x,y){
  x=Math.max(-1,Math.min(1,x));y=Math.max(-1,Math.min(1,y));
  held=true;button.classList.add('av-held');
  button.style.setProperty('--pad-x',(50+x*39)+'%');
  button.style.setProperty('--pad-y',(50-y*35)+'%');
  motion.drag(side,x,y);
 }
 function move(e){
  if(pointer!==e.pointerId||button.disabled)return;
  const box=button.getBoundingClientRect();
  set(((e.clientX-box.left)/box.width-.5)/.39,(.5-(e.clientY-box.top)/box.height)/.35);
 }
 function stop(e){
  if(!held||(e&&pointer!==e.pointerId))return;
  const captured=pointer;
  pointer=null;held=false;
  if(captured!==null&&button.hasPointerCapture(captured))button.releasePointerCapture(captured);
  button.classList.remove('av-held');
  button.style.removeProperty('--pad-x');button.style.removeProperty('--pad-y');
  motion.release(side);
 }
 button.onpointerdown=e=>{
  if(button.disabled||pointer!==null||e.button!==0)return;
  e.preventDefault();pointer=e.pointerId;
  button.setPointerCapture(pointer);move(e);
 };
 button.onpointermove=move;
 button.onpointerup=button.onpointercancel=button.onlostpointercapture=stop;
 const keys={ArrowUp:[0,.65],ArrowDown:[0,-.65],ArrowLeft:[-.65,0],ArrowRight:[.65,0],' ':[0,.7],Enter:[0,.7]};
 button.onkeydown=e=>{
  if(pointer!==null||!Object.hasOwn(keys,e.key)||button.disabled)return;
  e.preventDefault();if(!e.repeat)set(...keys[e.key]);
 };
 button.onkeyup=e=>{if(pointer===null&&Object.hasOwn(keys,e.key))stop()};
 button.onblur=()=>{if(pointer===null)stop()};
 button.stopDrag=stop;
}

export function openAtlasV5(job,{req,viewer,root,stage,bodyGroups=[],onSaved,onChange=()=>{}}){
 // Only a direct Atlas revision has a matching pre-edit mesh. Other tools
 // retain the ancestor marker, but their current geometry is the new base.
 const savedEdit=job.editInfo?.atlasV5;
 const initial=savedEdit?restoreAtlas({revision:savedEdit.source,settings:savedEdit.settings},savedEdit.source):null;
 const {t,bind}=window.GNM_LANG;
 root.innerHTML=panel();
 const translate=bind(root);
 const $=q=>root.querySelector(q),all=q=>root.querySelectorAll(q);
 const profile=$('#av-profile'),compare=$('#av-compare');
 const status=$('[role=status]'),retry=$('#av-retry');
 const key='tensora.atlas-v5.v1.'+job.id;
 const history=atlasHistory();
 let base,revision,preview,accepted,brush,writing=false,comparing=false,visible=true,disposed=false;
 let physics=physicsPrefs(),motionReady=false,drawMotion,simulating=false;
 let previousShape=null,initialized=false,edited=false,bodyValues={};
 const bodyControls=$('#av-body-controls'),bodyPart=$('#av-body-part'),bodyRanges=$('#av-body-ranges');
 const bodyLabel=entry=>window.GNM_LANG.current()==='ko'?entry.label:entry.en||entry.label;
 function renderBodyRanges(){
  bodyRanges.replaceChildren();
  for(const control of bodyGroups.find(group=>group.id===bodyPart.value)?.controls||[]){
   const {key,limit,baseMm,unit='mm'}=control;
   const slider=document.createElement('input');
   const row=document.createElement('label');
   const name=document.createElement('span');
   const readout=document.createElement('output');
   const value=bodyValues[key]||0;
   const center=baseMm??0;
   row.className='av-range';
   name.textContent=bodyLabel(control);
   slider.type='range';slider.id='av-body-'+key;slider.step='0.1';
   slider.min=Math.min(baseMm==null?-limit:0,center+value);
   slider.max=Math.max(limit,center+value);
   slider.value=center+value;
   readout.htmlFor=slider.id;
   const update=()=>{
    const formatted=Number(slider.value).toFixed(1)+' '+unit;
    readout.value=formatted;
    slider.setAttribute('aria-valuetext',formatted);
   };
   update();
   slider.oninput=()=>{
    const next=Math.round((Number(slider.value)-center)*1000)/1000;
    if(next)bodyValues[key]=next;
    else delete bodyValues[key];
    update();
    record(slider.id);refresh();
   };
   slider.onchange=slider.onblur=()=>history.end();
   row.append(name,readout,slider);
   bodyRanges.append(row);
  }
 }
 function renderBodyParts(){
  const current=bodyPart.value;
  bodyPart.replaceChildren();
  for(const group of bodyGroups){
   const option=document.createElement('option');
   option.value=group.id;option.textContent=bodyLabel(group);
   bodyPart.append(option);
  }
  if(bodyGroups.some(group=>group.id===current))bodyPart.value=current;
  renderBodyRanges();
 }
 bodyPart.onchange=renderBodyRanges;
 if(bodyGroups.length)renderBodyParts();
 const physicsGroup=$('#av-group-physics');
 const regionGroup=$('#av-group-region'),zoneToggle=$('#av-showZones');
 let zones=null,hovered=null,focused=null,painted=null;
 const toggle=$('#av-physicsEnabled');
 const motion=createAtlasMotion(data=>{
  if(!simulating||!drawMotion||!visible)return;
  try{viewer.sculpt(drawMotion(data))}
  catch(e){
   motionReady=false;syncMotion();
   message(e.message,true);
  }
 });
 const gait=atlasGait({req,job,viewer,motion,restore:()=>viewer.sculpt(preview),changed:updateButtons,
  failed:()=>message('모션을 불러오지 못했습니다.',true)});
 function remember(){
  if(!accepted||brush?.busy||!visible)return;
  try{localStorage.setItem(key,JSON.stringify({revision,settings:accepted,physics,editor:2}))}
  catch{message('이 브라우저에서는 조절값을 저장할 수 없습니다.',true)}
 }
 function syncMotion(){
  const available=visible&&motionReady&&!!accepted&&!writing&&!comparing;
  const play=available&&physics.enabled&&physicsGroup.open;
  toggle.checked=physics.enabled;toggle.disabled=!available;
  $('#av-motionNote').hidden=!accepted||motionReady;
  for(const id of Object.keys(physicsControls)){
   const input=$('#av-'+id),v=physics[id];
   input.disabled=!play;input.value=v;
   const value=id==='gravity'?v.toFixed(2)+'×':Math.round(v*100)+'%';
   input.parentElement.querySelector('output').textContent=value;
   input.setAttribute('aria-valuetext',value);
  }
  if(!play&&gait.active)gait.halt();
  for(const kind of ['walk','run']){
   const b=$('#av-'+kind);
   b.disabled=!available||!!brush?.busy;
   b.setAttribute('aria-pressed',String(gait.kind===kind));
  }
  $('#av-pause').disabled=!gait.active||gait.loading;
  $('#av-pause').textContent=t(gait.loading?'준비 중…':gait.paused?'재생':'일시 정지');
  $('#av-rest').disabled=!play;
  $('#av-gaitNote').textContent=t(gait.loading?'모션을 준비하고 있습니다.':'제자리에서 반복 재생합니다. 저장할 때는 정지 형상만 적용됩니다.');
  for(const b of all('[data-av-pad],#av-jiggle'))b.disabled=!play||gait.active;
  const wasPlaying=simulating;
  simulating=play;
  if(!play){
   if(wasPlaying){
    releasePads();motion.reset();
    if(!comparing&&viewer&&base)viewer.sculpt(preview);
   }
   motion.pause(true);
  }else motion.pause(gait.active);
  motion.settings({...physics,enabled:play});
 }
 function releasePads(){
  for(const b of all('[data-av-pad]'))b.stopDrag();
 }
 function syncZones(){
  const active=visible&&!disposed&&!comparing&&!gait.active&&regionGroup.open&&zoneToggle.checked&&zones;
  const channel=tabControls.region.indexOf(hovered??focused??'spread')-1;
  const spread=Number($('#av-spread').value);
  const key=active?channel+'/'+spread:null;
  if(key===painted)return;
  painted=key;
  viewer.sculptZones?.(active?{...zones,channel,spread}:null);
 }
 function attachSections(){
  physicsGroup.ontoggle=()=>{if(!disposed&&visible)updateButtons()};
  regionGroup.ontoggle=()=>{
   if(!regionGroup.open)hovered=focused=null;
   syncZones();
  };
  zoneToggle.onchange=syncZones;
  for(const id of tabControls.region){
   const input=$('#av-'+id),row=input.parentElement;
   row.onpointerenter=()=>{hovered=id;syncZones()};
   row.onpointerleave=()=>{hovered=null;syncZones()};
   input.onfocus=()=>{focused=id;syncZones()};
   input.addEventListener?.('blur',()=>{focused=null;syncZones()});
  }
 }
 function post(action,settings){
  return req('atlas-v5/'+job.id+'/'+action,{
   method:'POST',headers:{'Content-Type':'application/json','X-Studio-Atlas-V5':'1'},
   body:JSON.stringify({...settings,revision})
  });
 }
 function message(text,error=false){
  const label=t(text);
  if(status.textContent!==label)status.textContent=label;
  status.classList.toggle('av-error',error);
 }
 function updateButtons(){
  if(disposed||!visible)return;
  $('#av-fields').disabled=!revision||writing;
  syncMotion();
  zoneToggle.disabled=!zones||gait.active;
  syncZones();
  const enabled=!comparing&&!writing&&!simulating&&!!revision;
  $('#av-brush-tools').disabled=!enabled;
  bodyControls.disabled=!enabled;
  brush?.enable(enabled);
  compare.disabled=!accepted||writing||!preview;
  compare.textContent=t(comparing?'조정 보기':'원본 보기');
  for(const b of all('[data-write]')){
   b.disabled=writing||comparing||!accepted||brush?.busy||(!preview&&b.dataset.write==='save');
  }
  onChange();

 }
 function fromPanel(){
  const settings={profile:profile.value};
  $('#av-sourceNote').hidden=profile.value!=='Original';
  for(const id of Object.keys(controls)){
   const input=$('#av-'+id),v=Number(input.value);
   settings[id]=v;
   let label=(v>0?'+':'')+v.toFixed(2);
   if(id==='size')label=v.toFixed(2)+'×';
   if(id==='strength'||id==='spread')label=Math.round(100*v)+'%';
   if(id==='asymmetry'&&v!==0)label=t(v<0?'왼쪽':'오른쪽')+' '+Math.abs(v).toFixed(2);
   if(id==='spacing'&&v!==0)label=t(v<0?'모으기':'벌리기')+' '+label;
   input.parentElement.querySelector('output').textContent=label;
   input.setAttribute('aria-valuetext',label);
  }
  if(brush?.strokes.length)settings.strokes=brush.strokes.slice();
  if(Object.keys(bodyValues).length)settings.bodyValues={...bodyValues};
  return settings;
 }
 function fill(settings){
  brush?.restore(settings.strokes||[]);
  bodyValues={...settings.bodyValues};
  if(bodyGroups.length)renderBodyRanges();
  profile.value=settings.profile;
  for(const id of Object.keys(controls))$('#av-'+id).value=settings[id];
  fromPanel();
 }
 function fail(e){
  if(disposed||!visible)return;
  endLive();
  accepted=null;preview=null;comparing=false;
  if(viewer&&base)try{viewer.sculpt(null)}catch{}
  for(const id of ['fit','metrics','mix','volume','limit','neighbors'])$('#av-'+id).textContent='';
  message(e.message,true);retry.hidden=!base;updateButtons();
 }
 function checked(data,requested){
  const settings=restoreAtlas(data,data.revision);
  if(!settings||(revision&&revision!==data.revision)||
     Object.keys(defaults).some(id=>settings[id]!==requested[id])||
     JSON.stringify(settings.strokes||[])!==JSON.stringify(requested.strokes||[])||
     !sameBodyValues(settings,requested)){
   throw Error('원본이 변경되었습니다. V5를 다시 열어 주세요.');
  }
  return settings;
 }
 function receive(data,requested){
  if(!visible)return;
  const settings=checked(data,requested);
  endLive();
  if(!revision){
   if(data.regionMap&&viewer.sculptZones){
    const {ids,narrow,broad}=data.regionMap;
    const count=accessor(base,data.positionId).xyz.length/3;
    check(Array.isArray(ids)&&ids.every((id,i)=>Number.isInteger(id)&&id>=0&&id<count&&(!i||id>ids[i-1])));
    for(const field of [narrow,broad])check(Array.isArray(field)&&field.length===ids.length*3&&
      field.every(x=>Number.isInteger(x)&&x>=0&&x<=255));
    zones={positionId:data.positionId,ids,narrow,broad};
   }
   revision=data.revision;
   let saved,cacheVersion;
   try{
    const cache=JSON.parse(localStorage.getItem(key));
    saved=restoreAtlas(cache,revision);cacheVersion=cache?.editor;
    if(saved)physics=physicsPrefs(cache.physics);
   }catch{}
   if(saved&&(!sameBodyValues(saved,settings)||
      JSON.stringify(saved.strokes||[])!==JSON.stringify(settings.strokes||[])||
      Object.keys(defaults).some(id=>saved[id]!==settings[id]))){
    if(saved.profile==='Original'&&!cacheVersion)saved={...defaults,profile:'Original'};
    fill(saved);
    if(saved.bodyValues)scope(true,false);
    history.seed(snapshot());initialized=true;refresh();return;
   }
  }
  const buffer=atlasBuffer(base,data);
  // The server reports total movement from the original basis, while the
  // viewer is already displaying the saved copy. Only apply relative changes.
  const changed=data.changed??((data.report.moved??data.ids.length)>0);
  preview=changed?buffer:null;
  viewer.sculpt(preview);
  const rest=preview||base,target=accessor(rest,data.positionId);
  motionReady=motion.bind(data,target.xyz,target.normal);
  drawMotion=motionReady?atlasWriter(rest,data.positionId,data.motionIds??data.ids):null;
  showReport($,data.report,t);
  accepted=settings;
  if(!initialized){
   const current=snapshot(),lines=current.settings.strokes;
   if(initial&&lines?.length){
    // Previous brush strokes can be removed even if the saved copy hit the cap.
    for(let n=0;n<lines.length;n++){
     const state={...current.settings,strokes:lines.slice(0,n)};
     if(!n)delete state.strokes;
     history.record({...current,settings:state});
    }
    history.record(current);
   }else history.seed(current);
   initialized=true;
  }
  message(preview?'미리보기 준비 완료':savedEdit?'저장한 조형을 불러왔습니다.':'원본과 동일합니다.');
  remember();
  updateButtons();
 }
 let live=null;
 function endLive(){
  live?.frames?.cancel();live=null;
 }
 function sample(data,requested,gesture){
  if(disposed||!visible||live!==gesture||writing||comparing)return;
  checked(data,requested);
  const mesh=atlasBuffer(base,data);
  if(gesture.frames)gesture.frames.sample(requested[gesture.key],mesh);
  else viewer.sculpt(mesh);
  showMeasures($,data.report,t);
 }
 const queue=atlasQueue(async settings=>(await post('preview',settings)).json(),receive,fail,sample);
 function refresh(key=null){
  if(disposed||!visible||writing)return;
  if(!key||live?.key!==key){
   endLive();
   if(key){
    const frames=key!=='brush'&&accepted&&!comparing&&!simulating?
     sliderFrames(preview||base,accepted[key],buffer=>viewer.sculpt(buffer)):null;
    live={key,frames};
   }
  }
  const settings=fromPanel();
  live?.frames?.move(settings[key]);
  comparing=false;accepted=null;retry.hidden=true;
  message('미리보기 계산 중');updateButtons();
  queue.send(settings,live);
 }
 compare.onclick=()=>{
  if(!accepted||writing)return;
  gait.halt();comparing=!comparing;
  try{viewer.sculpt(comparing?null:preview);updateButtons()}catch(e){fail(e)}
 };
 function snapshot(){return {settings:fromPanel(),physics:{...physics}}}
 function record(group=null){
  history.record(snapshot(),group);edited=true;updateButtons();
 }
 function step(action){
  if(writing||brush?.busy||!visible||!revision)return;
  const frame=history.step(action);
  if(!frame)return;
  physics={...frame.physics};previousShape=null;
  fill(frame.settings);edited=true;refresh();
 }
 function reset(){
  if(!revision||writing)return;
  physics=physicsPrefs();previousShape=null;
  fill(profile.value==='Original'?{...defaults,profile:'Original'}:defaults);
  record();refresh();
 }
 function gesture(phase){
  if(phase==='end')record();
  refresh(phase==='move'?'brush':null);
 }
 function shortcut(action){
  if(action==='undo'||action==='redo')step(action);
  else if(action==='pan')brush?.select('pan');
  else if(/^(radius|strength)(Up|Down)$/.test(action))brush?.adjust(action.startsWith('strength'),action.endsWith('Up')?1:-1);
 }
 function syncLanguage(){
  translate();brush?.translate?.();if(bodyGroups.length)renderBodyParts();fromPanel();updateButtons();
  if(accepted)refresh();
 }
 function suspend(){
  if(disposed||!visible||writing)return;
  gait.release();visible=false;hovered=focused=null;syncZones();endLive();history.end();queue.cancel();comparing=false;
  simulating=false;releasePads();motion.pause(true);motion.reset();
  brush?.enable(false);viewer.sculptInteraction(null);viewer.sculpt(null);
 }
 function resume(){
  if(disposed||visible)return;
  translate();brush?.translate?.();
  visible=true;
  if(accepted){viewer.sculpt(preview);fromPanel();updateButtons()}
  else refresh();
 }
 function dispose(){
  if(disposed)return;
  disposed=true;visible=false;gait.dispose();syncZones();simulating=false;
  endLive();queue.cancel();releasePads();motion.dispose();brush?.dispose();
  viewer.sculptInteraction(null);viewer.sculpt(null);root.replaceChildren();
 }
 profile.onchange=()=>{
  const chosen=profile.value;
  if(chosen==='Original'){
   previousShape=fromPanel();
   fill({...defaults,profile:'Original'});
  }else if(previousShape){
   fill({...previousShape,profile:chosen});previousShape=null;
  }
  record();refresh();
 };
 attachSections();
 function sliderChange(input,change){
  input.oninput=()=>{change();record(input.id)};
  input.onchange=input.onblur=()=>{history.end();endLive()};
 }
 for(const id of Object.keys(controls))sliderChange($('#av-'+id),()=>refresh(id));
 for(const id of Object.keys(physicsControls)){
  const slider=$('#av-'+id);
  sliderChange(slider,()=>{physics[id]=Number(slider.value);syncMotion();remember()});
 }
 toggle.onchange=()=>{physics.enabled=toggle.checked;record();remember()};
 $('#av-jiggle').onclick=()=>motion.jiggle();
 for(const kind of ['walk','run'])$('#av-'+kind).onclick=()=>{
  if(!accepted||!motionReady||writing||comparing||!visible||brush?.busy)return;
  releasePads();
  if(!physics.enabled){physics.enabled=true;record();remember()}
  return gait.start(kind);
 };
 $('#av-pause').onclick=gait.pause;
 $('#av-rest').onclick=()=>{gait.halt();releasePads();motion.reset();updateButtons()};
 for(const b of all('[data-av-pad]'))attachPad(b,motion);
 function scope(full,reframe=true){
  if(reframe){
   if(writing||brush?.busy)return;
   if(comparing)compare.onclick();
   physicsGroup.open=false;
   updateButtons();
   frame(viewer,stage,full?'full':'front');
  }
  bodyControls.hidden=!full||!bodyGroups.length;
  $('#av-body').setAttribute('aria-pressed',String(full));
  $('#av-chest').setAttribute('aria-pressed',String(!full));
  brush?.scope(full);
 }
 $('#av-body').onclick=()=>scope(true);
 $('#av-chest').onclick=()=>scope(false);
 $('#av-focus').onclick=()=>frame(viewer,stage,'front');
 const folder=$('#av-folder'),sharedFolder=document.getElementById?.('chooseExportFolder');
 if(sharedFolder){
  const syncFolder=()=>{folder.checked=sharedFolder.checked};
  syncFolder();
  folder.onchange=()=>{sharedFolder.checked=folder.checked;sharedFolder.dispatchEvent(new Event('change'));syncFolder()};
 }
 retry.onclick=()=>refresh();
 for(const b of all('[data-write]'))b.onclick=async()=>{
  if(disposed||!visible||!accepted||writing||comparing||b.disabled)return;
  const action=b.dataset.write;
  writing=true;updateButtons();message('저장 중');
  try{
   const response=await post(action,accepted);
   if(action==='save'){
    const copy=await response.json();
    edited=false;writing=false;
    await onSaved(copy);
   }else if(response.headers?.get('content-type')?.includes('application/json')){
    const result=await response.json();
    if(result.cancelled)message('저장을 취소했습니다.');
    else{message('내보내기 완료');status.textContent+=' · '+result.path}
   }else{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(await response.blob());
    a.download='TENSORA-Atlas-V5'+(action==='rig'?'-rig':'')+(action==='obj'?'.obj':'.glb');
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
    message('내보내기 완료');
   }
  }catch(e){message(e.message,true)}
  finally{writing=false;updateButtons()}
 };
 brush=installBrush(root,viewer,gesture);
 if(initial?.bodyValues||initial?.strokes?.at(-1)?.body)scope(true,false);
 fill(initial||(atlasCopy(job)?{...defaults,profile:'Original'}:defaults));message('메시 불러오는 중');
 try{
  base=viewer.sculptSnapshot();
  if(!base)throw Error('V5 미리보기와 원본 메시가 일치하지 않습니다.');
  refresh();
 }catch(e){fail(e)}
 return {suspend,resume,dispose,step,reset,shortcut,syncLanguage,
  get saving(){return writing},
  get dirty(){return edited},
  get counts(){return history.counts},
  get busy(){return !!brush?.busy},
  get ready(){return !!revision}
 };
}
