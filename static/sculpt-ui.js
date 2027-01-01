import {openAtlasV5} from './atlas-v5.js';
import {glyph} from './sculpt-icons.js';
import {earTraceEnabled} from './lab.js';
import {mountHull} from './photo-hull.js';
import {sliderFrames} from './sculpt-live.js';

const tools={
 pan:['화면 이동','Pan view'],
 select:['부위 조절','Adjust'],grab:['잡아당기기','Grab'],draw:['쌓기','Draw'],smooth:['다듬기','Smooth'],
 inflate:['부풀리기','Inflate'],pinch:['모으기','Pinch'],crease:['주름','Crease'],flatten:['평탄화','Flatten']
};
const sideLabels={both:['대칭','Mirror'],pos:['왼쪽','Left'],neg:['오른쪽','Right']};
const areas={head:['두상','Head'],face:['얼굴','Face'],body:['바디','Body']};
const clamp=(v,min,max)=>Math.max(min,Math.min(v,max));
const fresh=()=>({values:{},strokes:[]});
const detailKey='tensora.sculpt.details.v1';
const byId=id=>document.getElementById(id);
const words=(ko,en)=>window.GNM_LANG.current()==='ko'?ko:en;
const label=o=>words(o.label,o.en||o.label);
const pressed=(el,state)=>el.setAttribute('aria-pressed',String(state));
const button=(id,name,text)=>'<button type="button" id="'+id+'" title="'+text+'" aria-label="'+text+'">'+glyph(name)+'</button>';

export function sculptDesk({req,viewport,saved,onFrame,onChange,icon,photoFitEnabled,atlasSaved}){
 const {t}=window.GNM_LANG;
 const pane=byId('sculptPane'),tab=byId('sculptTab'),aside=pane.closest('aside');
 const extras=byId('sculptExtras');
 let guideRequested=false,atlas=null,atlasActive=false;
 function atlasStatus(){
  const [back,forward]=atlas?.counts||[0,0];
  const idle=!atlas?.ready||atlas.saving||atlas.busy;
  for(const [name,n] of [['Undo',back],['Redo',forward]]){
   const button=byId('sculpt'+name);
   button.disabled=idle||!n;
   button.title=button.getAttribute('aria-label')+' ('+n+')';
  }
  byId('sculptReset').disabled=!!idle;
 }
 function toggleAtlas(){
  if(!record||!catalog||record.mode!=='body'||saving||atlas?.saving||dirty()||drag||brush)return;
  hideMenu();endSlide();session++;version++;cancelAnimationFrame(timer);timer=0;
  const panel=byId('atlasV5Panel');
  if(atlasActive){
   atlas.suspend();atlasActive=false;
   viewport().sculpt(null);
  }else{
   hull?.hide();viewport().toggleSpin(false);
   viewport().sculptInteraction(null);viewport().sculpt(null);
   atlasActive=true;
  }
  pane.classList.toggle('atlas-active',atlasActive);
  byId('openAtlasV5').setAttribute('aria-expanded',String(atlasActive));
  panel.hidden=!atlasActive;
  main.scrollTop=0;
  if(atlasActive){
   if(atlas)atlas.resume();
   else atlas=openAtlasV5(record,{req,viewer:viewport(),root:panel,stage:byId('canvas'),bodyGroups:catalog.groups.filter(g=>g.area==='body'),
    onSaved:atlasSaved,onChange:()=>{if(atlasActive){atlasStatus();onChange()}}});
   atlasStatus();
  }else{
   updateTool();interaction();status();
  }
  onChange();
 }
 function syncFit(){
  if(!record||!hull)return;
  const allowed=guideRequested||photoFitEnabled();
  if(!allowed&&hull.showing())hull.hide();
  pane.querySelector('.hullSwitch').hidden=!allowed;
 }
 const menu=document.createElement('div');
 menu.id='sculptMenu';menu.hidden=true;menu.setAttribute('role','dialog');document.body.append(menu);
 let hull=null,priorLook=null,traceEars=false;
 let record=null,catalog=null,area='face',part=null,activeKey='',pin=false,detail=false;
 let tool='pan',side='both',radius=25,strength=45;
 const historyLimit=128;
 let state=fresh(),undo=[],redo=[],drag=null,brush=null,lastGesture=null;
 let preview=null,original=false,failure='',scale=1,version=0,session=0,timer=0,loading=false,saving=false;
 let slide=null,prepareTimer=0;
 let controls,parts,buttons,main,notice,save,compare,menuOpener;
 try{detail=localStorage.getItem(detailKey)==='on'}catch{}
 const dirty=()=>!!(state.strokes.length||Object.keys(state.values).length);
 const editable=()=>record&&catalog&&!saving&&!atlasActive;
 const control=()=>part?.controls.find(c=>c.key===activeKey);
 const shown=()=>part.controls.filter(c=>detail||c.basic);
 const snapshot=()=>({values:{...state.values},strokes:state.strokes.slice()});
 function remember(before,gesture=null){
  if(JSON.stringify(before)===JSON.stringify(state))return;
  // Only parameters and references to completed strokes, never geometry.
  if(gesture&&gesture===lastGesture){
   if(undo.length&&JSON.stringify(undo[undo.length-1])===JSON.stringify(state)){
    undo.pop();lastGesture=null;
   }
  }else{
   undo.push(before);if(undo.length>historyLimit)undo.shift();
   lastGesture=gesture;
  }
  redo=[];status();
 }
 function change(fn){const before=snapshot();fn();remember(before);schedule()}
 function restore(history,inverse){
  if(!editable()||!history.length||drag||brush)return;
  lastGesture=null;inverse.push(snapshot());state=history.pop();session++;schedule();renderRows();showMarks();
 }
 function status(){
  if(!record||!save)return;
  if(atlasActive){atlasStatus();return}
  hull?.refresh(original);
  byId('hullTab').disabled=!editable()||!!drag||!!brush;
  const n=Object.keys(state.values).length,m=state.strokes.length;
  const pending=!!(drag||brush);
  const matching=hull?.showing();
  const hasFit=Object.keys(state.values).some(k=>k.startsWith('guide'));
  save.querySelector('span').textContent=t(hasFit||matching&&!dirty()?'사진 맞춤 저장':'조형 결과 저장');
  save.title=t('원본은 유지하고 새 모델을 작업 기록에 저장합니다.');
  for(const [name,count] of [['Undo',undo.length],['Redo',redo.length]]){
   const btn=byId('sculpt'+name);
   btn.title=btn.getAttribute('aria-label')+' ('+count+')';
  }
  byId('sculptUndo').disabled=!undo.length||saving||pending;
  byId('sculptRedo').disabled=!redo.length||saving||pending;
  byId('sculptReset').disabled=!dirty()||saving||pending;
  compare.disabled=!preview||saving||pending;
  pressed(compare,original);
  compare.querySelector('span').textContent=t(original?'조형 보기':'원본 보기');
  save.disabled=!preview||saving||pending||original;
  main.inert=saving;
  notice.classList.toggle('sc-error',!!failure);
  notice.textContent=saving?t('조형 결과 저장 중…'):failure?t(failure):
   !catalog?words('부위 불러오는 중…','Loading regions…'):
   original?t('원본을 보고 있습니다.'):
   !dirty()?t(matching?'사진에 맞출 부위를 선택하세요.':'원본은 유지하고 새 모델을 작업 기록에 저장합니다.'):
   hasFit&&preview&&scale===1?t('맞춘 모델을 작업 기록에 저장합니다. 원본은 유지됩니다.'):
   !preview?t('형태 계산 중…'):
   scale<1?t('메시 보호를 위해 조절량의 {0}%를 적용했습니다.',+(scale*100).toFixed(1)):
   words('조절 '+n+'개  ·  브러시 지점 '+m+' / 128','Adjustments '+n+'  ·  Brush points '+m+' / 128');
 }
 function fill(){
  hull?.dispose();hull=null;
  pane.innerHTML=`
  <div class="sc-head">
   <div class="sc-heading"><h1>${t('조형')}</h1>
   ${button('sculptUndo','undo',words('실행 취소','Undo')+' · Ctrl+Z')}
   ${button('sculptRedo','redo',words('다시 실행','Redo')+' · Ctrl+Y')}
   <button id="sculptReset">${glyph('reset')}${t('전체 초기화')}</button>
   </div>
   <div class="hullSwitch">
    <button id="sculptManual" aria-pressed="true">${words('직접 조형','Sculpt')}</button>
    <button id="hullTab" aria-pressed="false" aria-controls="hullPanel" disabled></button>
   </div>
   <div class="sc-tools">
    ${button('sculptPan','pan',words('손바닥 · 화면 이동','Hand · Pan view')+' (H)')}
    <button id="sculptTools" aria-haspopup="dialog" aria-expanded="false" aria-controls="sculptMenu"></button>
    <button id="sculptSide"></button>
   </div>
   <div id="sculptBrush"></div>
  </div>
  <div id="sculptMain">
   <div id="sculptAreas" role="group" aria-label="${t('조형 부위')}"></div>
   <div id="sculptParts"></div>
   <div class="sc-subhead"><h2 id="sculptPartTitle"></h2>
    <button type="button" id="sculptDetails" role="switch">${words('세부 설정','Details')}<b></b></button>
   </div>
   <div id="sculptRanges"></div>
  </div>
  <div id="hullPanel" hidden></div>
  <div class="sc-foot">
   <div id="sculptStatus" role="status"></div>
   <div><button id="sculptBefore"><i>${icon('Eye')}</i><span></span></button>
   <button id="sculptSave"><i>${icon('Layers3')}</i><span>${t('조형 결과 저장')}</span></button></div>
  </div>`;
  controls=byId('sculptRanges');parts=byId('sculptParts');buttons=byId('sculptAreas');main=byId('sculptMain');
  main.prepend(extras);
  notice=byId('sculptStatus');compare=byId('sculptBefore');save=byId('sculptSave');
  hull=mountHull({
   req,viewport,traceEars,current:()=>record,get:()=>state.values,lock:()=>!editable(),
   history:()=>({undo:undo.length,redo:redo.length}),
   step:shortcut,
   set:(patch,key,gesture)=>{
    if(!key)return change(()=>applyPatch(patch));
    const before=snapshot();
    beginSlide('photo/'+key,state.values[key]||0);
    applyPatch(patch);remember(before,gesture);schedule(patch[key]);
   },
   frame:which=>{
    if(record.mode==='body')viewport().frameSculpt(which==='head');else viewport().view('front');
    onFrame();
   },
   enter:()=>{
    hideMenu();viewport().sculptInteraction(null);
    pressed(byId('sculptManual'),false);pane.classList.add('matching');
    priorLook=document.querySelector('[data-look].selected')?.dataset.look;
    document.querySelector('[data-look="clay"]')?.click();
    if(original){original=false;if(preview)viewport().sculpt(preview.buffer)}
    status();
   },
   restore:()=>{
    pane.classList.remove('matching');pressed(byId('sculptManual'),true);
    if(priorLook)document.querySelector('[data-look="'+priorLook+'"]')?.click();
    priorLook=null;
    interaction();status();
   }
  });
  syncFit();
  byId('sculptManual').onclick=()=>{if(editable()){hull.hide();updateTool();renderGroups();interaction()}};
  byId('sculptReset').onclick=()=>{if(atlasActive)return atlas.reset();session++;change(()=>state=fresh());renderRows();showMarks()};
  byId('sculptUndo').onclick=()=>atlasActive?atlas.step('undo'):restore(undo,redo);
  byId('sculptRedo').onclick=()=>atlasActive?atlas.step('redo'):restore(redo,undo);
  byId('sculptDetails').onclick=()=>{
   detail=!detail;
   try{localStorage.setItem(detailKey,detail?'on':'off')}catch{}
   renderRows();
  };
  byId('sculptPan').setAttribute('aria-keyshortcuts','H');
  byId('sculptPan').onclick=()=>{hideMenu();setTool('pan')};
  byId('sculptTools').onclick=byId('sculptSide').onclick=e=>{
   if(!menu.hidden){hideMenu();return}
   const r=e.currentTarget.getBoundingClientRect();
   showMenu({x:r.right-276,y:r.bottom+4},e.currentTarget);
  };
  compare.onclick=()=>{
   original=!original;
   viewport().sculpt(original?null:preview.buffer);
   status();
  };
  save.onclick=commit;
  updateTool();renderGroups();status();
 }
 function updateTool(){
  const choice=byId('sculptTools'),mirror=byId('sculptSide'),brushBox=byId('sculptBrush');
  const pan=byId('sculptPan');
  pressed(pan,tool==='pan');
  choice.innerHTML=(tool==='pan'?'<span>'+words('조형 도구','Sculpt tools')+'</span>':glyph(tool)+'<span>'+words(...tools[tool])+'</span>')+'<i>'+icon('ChevronDown')+'</i>';
  choice.title=words('조형 도구 · 모델 우클릭','Sculpt tools · Right-click the model');
  mirror.innerHTML=glyph(side)+words(...sideLabels[side]);
  mirror.title=words('대칭 / 비대칭 · 모델 기준','Symmetry · model space');
  choice.disabled=mirror.disabled=pan.disabled=!editable();
  brushBox.replaceChildren();
  if(tool==='pan'){
   brushBox.textContent=words('드래그로 화면 이동 · 우클릭으로 도구 선택','Drag to pan · Right-click to choose a tool');
  }else if(tool==='select'){
   brushBox.textContent=words('클릭으로 선택 · 드래그로 조절 · 우클릭 도구','Click to select · Drag to adjust · Right-click for tools');
  }else{
   addBrushSettings(brushBox,'sculpt');
  }
 }
 function addBrushSettings(root,prefix){
  for(const [key,title,min,max,value,unit] of [
   ['Radius',words('반경','Radius'),2,180,radius,' mm'],['Strength',words('강도','Strength'),1,100,strength,'%']
  ]){
   const line=document.createElement('label');
   line.className='sc-adjust';
   line.innerHTML='<span>'+title+'</span><input type="range" id="'+prefix+key+'" min="'+min+'" max="'+max+'" value="'+value+'"><output>'+value+unit+'</output>';
   line.querySelector('input').oninput=e=>adjust(key,e.target.valueAsNumber);
   root.append(line);
  }
 }
 function adjust(key,value){
  if(key==='Strength')strength=clamp(value,1,100);else radius=clamp(value,2,180);
  for(const prefix of ['sculpt','scMenu']){
   const el=byId(prefix+key);if(!el)continue;
   el.value=key==='Radius'?radius:strength;
   el.nextElementSibling.value=el.value+(key==='Radius'?' mm':'%');
  }
  interaction();
 }
 function renderGroups(){
  if(!catalog)return;
  buttons.replaceChildren();parts.replaceChildren();
  for(const [key,name] of Object.entries(areas)){
   if(!catalog.groups.some(g=>g.area===key))continue;
   const b=document.createElement('button'); b.dataset.sculptGroup=key;
   b.textContent=words(...name);pressed(b,area===key);b.onclick=()=>selectArea(key);buttons.append(b);
  }
  for(const g of catalog.groups.filter(g=>g.area===area)){
   const b=document.createElement('button');b.dataset.part=g.id;
   b.innerHTML=glyph(g.id)+'<span></span>';b.lastElementChild.textContent=label(g);
   b.title=label(g);pressed(b,g===part);
   b.onclick=()=>{
    if(tool!=='select'&&tool!=='pan')setTool('select');
    if(part!==g){part=g;activeKey='';pin=false;renderGroups()}
   };
   parts.append(b);
  }
  showMarks();renderRows();
 }
 function showMarks(){
  if(!catalog)return;
  const keys=new Set(Object.keys(state.values).map(k=>k.split(':')[0]));
  for(const b of parts.children){
   const g=catalog.groups.find(g=>g.id===b.dataset.part);
   b.classList.toggle('sc-changed',g.controls.some(c=>keys.has(c.key)));
  }
 }
 function selectArea(next){
  if(atlasActive&&atlas?.saving)return;
  if(atlasActive)toggleAtlas();
  hull?.hide();
  const last=area;
  area=next==='body'&&record.mode!=='body'?'face':next;
  if(!catalog)return;
  part=catalog.groups.find(g=>g.area===area)||catalog.groups[0];area=part.area;
  activeKey='';pin=false;
  if(tool!=='select'&&tool!=='pan')setTool('select');
  renderGroups();main.scrollTop=0;
  if(record.mode==='body'&&(last===area||(last==='body')!==(area==='body'))){
   viewport().frameSculpt(area!=='body');onFrame();
  }
  onChange();
 }
 const centered=key=>part?.controls.some(c=>c.key===key&&c.centered);
 function valueFor(key){
  const v=state.values;
  if(side==='both'||centered(key)){
   if(key in v)return v[key];
   return Math.round(((v[key+':pos']||0)+(v[key+':neg']||0))*5)/10;
  }
  return v[key+':'+side]??v[key]??0;
 }
 function applyPatch(patch){
  for(const [k,v] of Object.entries(patch)){if(v)state.values[k]=v;else delete state.values[k]}
 }
 function setValue(key,x,v=state.values){
  if(side==='both'||centered(key)){
   delete v[key+':pos'];delete v[key+':neg'];
   if(x)v[key]=x;else delete v[key];
  }else{
   if(key in v){v[key+':pos']=v[key+':neg']=v[key];delete v[key]}
   if(x)v[key+':'+side]=x;else delete v[key+':'+side];
   if(v[key+':pos']&&v[key+':pos']===v[key+':neg']){
    v[key]=v[key+':pos'];delete v[key+':pos'];delete v[key+':neg'];
   }
  }
 }
 function focusRow(key,scroll=false){
  activeKey=key;
  for(const row of controls.children){
   const active=row.dataset.key===key;
   row.classList.toggle('sc-selected',active);
   if(active&&scroll)row.scrollIntoView({block:'nearest'});
  }
 }
 function rowValue(row){
  const key=row.dataset.key,input=row.querySelector('input'),value=valueFor(key);
  const mixed=side==='both'&&((key+':pos') in state.values||(key+':neg') in state.values);
  const base=Number(input.dataset.base||0);
  input.value=value+base;
  const readout=input.hasAttribute('data-base')?(value+base).toFixed(1):
   mixed?words('좌우 다름','Mixed'):(value>0?'+':'')+value.toFixed(1);
  row.querySelector('output').value=readout;
  input.setAttribute('aria-valuetext',mixed?readout:readout+' '+row.querySelector('small').textContent);
  row.querySelector('button').disabled=!mixed&&!value;
  const length=Number(input.max)-Number(input.min);
  row.style.setProperty('--sc-pct',Math.abs(value)*100/length+'%');
  if(input.hasAttribute('data-base')){
   row.style.setProperty('--sc-start',Math.min(base,base+value)*100/length+'%');
   input.style.backgroundPosition=(base*100/length)+'% center, center, center';
  }
  row.classList.toggle('sc-negative',value<0);
 }
 function renderRows(){
  if(!part)return;
  byId('sculptPartTitle').textContent=label(part);
  const details=byId('sculptDetails');details.setAttribute('aria-checked',String(detail));
  details.querySelector('b').textContent=detail?'ON':'OFF';
  controls.replaceChildren();
  const group=shown();
  if(!group.some(c=>c.key===activeKey)){activeKey=group[0]?.key;pin=false}
  for(const c of group){
   const row=document.createElement('div'),id='shape-'+c.key;
   row.className='sc-row';row.dataset.key=c.key;
   row.innerHTML='<label></label><output></output><small>mm</small><button type="button" data-sculpt-reset>'+glyph('reset')+'</button><input type="range" step="0.1">';
   const input=row.querySelector('input'),reset=row.querySelector('button'),text=row.querySelector('label');
   input.min=c.baseMm==null?-c.limit:0;input.max=c.limit;input.id=id;
   if(c.baseMm!=null){
    input.dataset.base=c.baseMm;
    row.title=words('가운데 골의 깊이입니다. 좌우를 함께 조절합니다.','Midline depth. Both sides move together.');
   }
   if(c.unit==='%'){
    row.querySelector('small').textContent='%';
    row.title=words('중앙 골을 유지하며 양쪽 곡면을 부드럽게 합니다.','Smooth both sides while keeping the central fold.');
   }
   text.textContent=label(c);text.htmlFor=id;row.querySelector('output').htmlFor.add(id);
   reset.title=t('{0} 초기화',label(c));reset.setAttribute('aria-label',reset.title);
   let before=null;
   const selectRow=()=>{pin=true;focusRow(c.key)};
   row.onpointerdown=e=>{if(!reset.contains(e.target))selectRow()};
   input.onfocus=selectRow;
   input.onpointerenter=()=>{
    clearTimeout(prepareTimer);
    prepareTimer=setTimeout(()=>{if(input.isConnected&&input.matches(':hover'))prepareSlide(c)},80);
   };
   input.onpointerleave=()=>clearTimeout(prepareTimer);
   input.oninput=()=>{
    before??=snapshot();beginSlide(side+'/'+c.key,valueFor(c.key));
    const v=Math.round((input.valueAsNumber-(c.baseMm??0))*10)/10;
    setValue(c.key,v);rowValue(row);showMarks();schedule(v);
   };
   input.onchange=input.onblur=()=>{if(before){remember(before);settle()}before=null};
   reset.onclick=()=>{selectRow();change(()=>setValue(c.key,0));rowValue(row);showMarks()};
   controls.append(row);rowValue(row);
  }
  focusRow(activeKey);
 }

 function hideMenu(returnFocus=false){
  menu.hidden=true;byId('sculptTools')?.setAttribute('aria-expanded','false');
  if(returnFocus)menuOpener?.focus({preventScroll:true});
  menuOpener=null;
 }
 function showMenu({x,y,hit},opener=null){
  if(!editable())return;
  if(hit&&tool!=='pan')pick(hit,false);
  menuOpener=opener;menu.hidden=false;
  menu.setAttribute('aria-label',words('조형 도구','Sculpt tools'));
  const choices=Object.entries(tools).map(([key,name])=>
   '<button data-brush="'+key+'" aria-pressed="'+(key===tool)+'">'+glyph(key)+words(...name)+'</button>').join('');
  const sides=Object.entries(sideLabels).map(([key,name])=>
   '<button data-side="'+key+'" aria-pressed="'+(key===side)+'">'+glyph(key)+words(...name)+'</button>').join('');
  menu.innerHTML=`
   <header>${words('조형 도구','Sculpt tools')}<button aria-label="${words('닫기','Close')}" id="scMenuClose"><i>${icon('X')}</i></button></header>
   <div class="sc-palette">${choices}</div>
   <h3>${words('X축 대칭 / 비대칭','X symmetry / Asymmetric')}</h3>
   <div class="sc-sides">${sides}</div>
   <p>${words('슬라이더는 모델의 좌우 기준 · 브러시는 닿은 쪽 기준','Side refers to model anatomy. Brushes follow contact.')}</p>
   <div id="scMenuAdjust"></div>
   <div class="sc-hints"><span>Shift</span>${words('다듬기','Smooth')}<span>Ctrl</span>${words('반전','Invert')}<span>Alt</span>${words('회전','Orbit')}</div>`;
  if(tool!=='pan')addBrushSettings(byId('scMenuAdjust'),'scMenu');
  byId('scMenuClose').onclick=()=>hideMenu(true);
  for(const b of menu.querySelectorAll('[data-brush]')){
   b.onclick=()=>{setTool(b.dataset.brush);hideMenu(true)};
  }
  for(const b of menu.querySelectorAll('[data-side]')){
   b.onclick=()=>{
    side=b.dataset.side;
    for(const a of menu.querySelectorAll('[data-side]'))pressed(a,a===b);
    updateTool();renderRows();interaction();
   };
  }
  byId('sculptTools').setAttribute('aria-expanded','true');
  const rect=menu.getBoundingClientRect();
  menu.style.left=clamp(x,6,Math.max(6,innerWidth-rect.width-6))+'px';
  menu.style.top=clamp(y,6,Math.max(6,innerHeight-rect.height-6))+'px';
  menu.scrollTop=0;
  menu.querySelector('[data-brush][aria-pressed=true]').focus({preventScroll:true});
 }
 function outside(e){
  if(!menu.hidden&&!menu.contains(e.target)&&!e.target.closest?.('#sculptTools,#sculptSide'))hideMenu();
 }
 document.addEventListener('pointerdown',outside,true);
 document.addEventListener('focusin',outside);
 window.addEventListener('resize',()=>hideMenu());
 window.addEventListener('keydown',e=>{
  if(atlasActive){
   if(!atlas||e.defaultPrevented||e.isComposing||e.altKey||document.querySelector('dialog[open]')||
      e.target.closest?.('textarea,input:not([type=range]):not([type=checkbox]),[contenteditable=true]'))return;
   const k=/^Key[ZYH]$/.test(e.code)?e.code.slice(3).toLowerCase():e.key.toLowerCase();
   let action=null;
   if(e.ctrlKey||e.metaKey){
    if(k==='z'||k==='y')action=k==='y'||e.shiftKey?'redo':'undo';
   }else if(k==='h')action='pan';
   else if(e.code==='BracketLeft'||e.code==='BracketRight')
    action=(e.shiftKey?'strength':'radius')+(e.code==='BracketRight'?'Up':'Down');
   if(action){e.preventDefault();e.stopPropagation();atlas.shortcut(action)}
   return;
  }
  if(hull?.showing()&&editable()&&!e.defaultPrevented&&!e.isComposing&&!e.altKey&&
     (e.ctrlKey||e.metaKey)&&!document.querySelector('dialog[open]')&&
     !e.target.closest?.('textarea,select,input:not([type=range]),[contenteditable=true]')){
   const k=e.key.toLowerCase();
   if(k==='z'||k==='y'){
    e.preventDefault();shortcut(k==='y'||e.shiftKey?'redo':'undo');return;
   }
  }
  if((e.code==='KeyH'||e.key?.toLowerCase()==='h')&&!e.repeat&&!e.isComposing&&
     !e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.defaultPrevented&&
     editable()&&!drag&&!brush&&!hull?.showing()&&!document.querySelector('dialog[open]')&&
     !e.target.closest?.('textarea,select,input:not([type=range]),[contenteditable]:not([contenteditable=false])')){
   e.preventDefault();e.stopPropagation();hideMenu(true);setTool('pan');return;
  }
  if(menu.hidden)return;
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();hideMenu(true);return}
  if(e.target.type==='range'||!menu.contains(e.target))return;
  const steps={ArrowUp:-2,ArrowDown:2,ArrowLeft:-1,ArrowRight:1};
  if(!Object.hasOwn(steps,e.key))return;
  const items=Array.from(menu.querySelectorAll('button:not(:disabled)'));
  e.preventDefault();e.stopPropagation();
  items[(items.indexOf(e.target)+steps[e.key]+items.length)%items.length].focus();
 },true);
 function setTool(next){
  tool=next;updateTool();interaction();
 }
 function interaction(){
  if(!editable()||hull?.showing())return;
  viewport().sculptInteraction({tool,radius,onPick:pick,onDrag:dragControl,
   onStroke:stroke,onMenu:showMenu,onShortcut:shortcut});
 }
 function shortcut(action){
  if(!editable()||drag||brush)return;
  if(action==='undo')restore(undo,redo);
  else if(action==='redo')restore(redo,undo);
  else if(action.startsWith('radius'))adjust('Radius',radius+(action.endsWith('Up')?3:-3));
  else if(action.startsWith('strength'))adjust('Strength',strength+(action.endsWith('Up')?5:-5));
 }
 function pick(hit,start=true){
  if(!editable()||!hit||tool==='pan')return;
  hideMenu();
  const [x,y,z]=hit.center;
  let best=null,distance=Infinity;
  for(const a of catalog.anchors){
   const d=Math.hypot(a.center[0]-x,a.center[1]-y,a.center[2]-z)/a.radius;
   if(d<distance){distance=d;best=a}
  }
  if(!best)return;
  const g=catalog.groups.find(g=>g.id===best.group);
  if(!g)return;
  const previousArea=area;
  if(side!=='both'&&Math.abs(x)>.001)side=x>0?'pos':'neg';
  // Keep a manually chosen channel while dragging its own region.
  if(part!==g)pin=false;
  if(!pin||!activeKey)activeKey=best.key;
  part=g;area=g.area;
  if(!shown().some(c=>c.key===activeKey))activeKey=shown()[0]?.key;
  renderGroups();updateTool();focusRow(activeKey,true);
  if(previousArea!==area)onChange();
  if(start&&control()){
   drag={before:snapshot(),key:activeKey,limit:control().limit,base:control().baseMm,value:valueFor(activeKey),x,changed:false};
   status();
  }
 }
 function dragControl({dx,dy,phase}){
  if(!drag||!editable())return;
  const d=drag,done=phase!=='move';
  if(done)drag=null;
  if(phase==='cancel'){
   if(d.changed){state=d.before;session++;renderRows();showMarks();schedule()}
   status();return;
  }
  if(Math.hypot(dx,dy)>=2||d.changed){
   const signedX=/(Width|Spread|Spacing|Radius|Size|Out|Slant|WidthUpper)$/i.test(d.key)&&d.x<-.001?-dx:dx;
   const movement=Math.abs(dx)>Math.abs(dy)?signedX:-dy;
   const lo=d.base==null?-d.limit:-d.base,hi=d.limit-(d.base??0);
   const v=Math.round(clamp(d.value+movement*d.limit/95,lo,hi)*10)/10;
   if(valueFor(d.key)!==v){
    d.changed=true;beginSlide(side+'/'+d.key,valueFor(d.key));setValue(d.key,v);
    const row=byId('shape-'+d.key)?.parentElement;
    if(row)rowValue(row);
    showMarks();schedule(v);
   }
  }
  if(done&&d.changed){remember(d.before);settle()}
  if(done)status();
 }
 function stroke({tool:kind,center,normal,delta,phase,invert,samples}){
  if(!editable()||tool==='pan')return;
  if(!brush){
   if(phase==='cancel')return;
   if(state.strokes.length>=128){
    failure=words('브러시 지점 128개를 사용했습니다. 조형 결과를 저장하고 이어서 작업하세요.','Brush point limit reached. Save a copy to continue.');status();return;
   }
   brush={before:snapshot(),radius,strength:strength/100,mirror:side==='both'};
  }
  const b=brush;
  if(phase!=='move')brush=null;
  const length=Math.hypot(...delta);
  if(phase==='cancel'||(kind==='grab'&&length<.0001)){
   if(b.changed){state=b.before;session++;schedule();b.changed=false}
   status();return;
  }
  const points=kind==='grab'||!samples?.length?[{center,normal}]:samples;
  const count=Math.min(points.length,128-b.before.strokes.length);
  // Repeated pointermoves between brush stamps need no extra server work.
  if(kind!=='grab'&&b.count===count){
   if(phase==='end'){remember(b.before);status()}
   return;
  }
  b.count=count;
  const stamps=points.slice(0,count).map(p=>({
   tool:kind,center:p.center,normal:p.normal,delta:kind==='grab'?delta:[0,0,0],
   radius:b.radius,strength:b.strength,mirror:b.mirror,invert:!!invert
  }));
  state.strokes=b.before.strokes.concat(stamps);b.changed=true;
  if(phase==='end')remember(b.before);
  schedule();
 }
 function endSlide(){
  clearTimeout(prepareTimer);slide?.frames?.cancel();slide=null;
 }
 function beginSlide(id,value){
  clearTimeout(prepareTimer);
  if(slide?.id===id)return;
  endSlide();
  const base=preview?.buffer||(!dirty()?viewport().sculptSnapshot?.():null);
  slide={id,value,frames:base?sliderFrames(base,value,b=>viewport().sculpt(b)):null};
 }
 // Prime just the hovered range, using the normal authenticated preview
 // route. Never publish a probe as a saved result, or queue multiple probes.
 async function prepareSlide(c){
  if(!editable()||loading||timer||drag||brush||original||dirty())return;
  if(slide?.id===side+'/'+c.key&&slide.frames?.ready)return;
  beginSlide(side+'/'+c.key,0);
  const active=slide,epoch=session;
  if(!active.frames)return;
  const values={},probe=c.baseMm==null?c.limit:(c.baseMm>c.limit/2?-c.baseMm:c.limit-c.baseMm);
  if(!probe)return;
  setValue(c.key,probe,values);
  loading=true;
  try{
   const {buffer}=await requestFrame(editPayload({values,strokes:[]}));
   if(epoch===session&&slide===active)active.frames.sample(probe,buffer);
  }catch{/* A probe is optional. The next real edit reports any error. */}
  finally{
   loading=false;
   if(record&&dirty()&&!timer&&!preview)run();
  }
 }
 function editPayload(value){
  const {guideEarL,guideEarR}=value.values;
  return JSON.stringify(traceEars&&(guideEarL||guideEarR)?{...value,traceEars:true}:value);
 }
 async function requestFrame(body){
  const res=await req('sculpt/'+record.id+'/preview',{method:'POST',body,headers:{'Content-Type':'application/json'}});
  return {buffer:await res.arrayBuffer(),source:res.headers.get('X-Studio-Source')};
 }
 function settle(){
  if(!dirty()||preview||loading)return;
  cancelAnimationFrame(timer);timer=0;run();
 }
 function schedule(value){
  if(value===undefined)endSlide();
  else if(slide){slide.value=value;slide.frames?.move(value)}
  version++;preview=null;original=false;failure='';
  if(!dirty()){
   endSlide();session++;cancelAnimationFrame(timer);timer=0;viewport().sculpt(null);
  }else if(!timer&&!loading){
   // Keep solving throughout a drag, including photo guides and primed sliders.
   // A frame can gather many input events without restarting a quiet-period timer.
   timer=requestAnimationFrame(run);
  }
  status();
 }
 async function run(){
  timer=0;
  if(loading||!editable()||!dirty())return;
  const stamp=version,epoch=session,body=editPayload(state),active=slide,at=slide?.value,stroke=brush;
  loading=true;
  try{
   const {buffer,source}=await requestFrame(body);
   if(epoch!==session)return;
   if(stamp!==version){
    if(active&&active===slide){
     if(active.frames)active.frames.sample(at,buffer);
     else{
      viewport().sculpt(buffer);
      active.frames=sliderFrames(buffer,at,b=>viewport().sculpt(b));
      active.frames?.move(active.value);
     }
    }else if(!active&&!slide&&stroke&&stroke===brush)viewport().sculpt(buffer);
    return;
   }
   endSlide();scale=viewport().sculpt(buffer);
   preview={buffer,body,source};
  }catch(e){
   if(stamp===version){endSlide();viewport().sculpt(null);failure=e.message}
  }finally{
   loading=false;
   if(stamp===version)status();
   else if(record&&dirty()&&!timer)run();
  }
 }
 async function commit(){
  if(!preview||original||saving||drag||brush)return;
  const target=record;
  saving=true;hideMenu();viewport().sculptInteraction(null);status();updateTool();onChange();
  let copy;
  try{
   const headers={'Content-Type':'application/json','X-Studio-Source':preview.source};
   copy=await (await req('sculpt/'+target.id+'/save',{method:'POST',headers,body:preview.body})).json();
  }catch(e){failure=e.message}
  finally{saving=false}
  if(target!==record)return;
  if(!copy){status();updateTool();interaction();onChange();return}
  close();
  await saved(copy);
 }
 function close(){
  if(!record)return;
  atlasActive=false;atlas?.dispose();atlas=null;
  pane.classList.remove('atlas-active');
  byId('openAtlasV5').setAttribute('aria-expanded','false');
  byId('atlasV5Panel').hidden=true;
  hull?.dispose();hull=null;
  endSlide();session++;version++;cancelAnimationFrame(timer);timer=0;
  hideMenu();viewport().sculptInteraction(null);viewport().sculpt(null);
  guideRequested=false;record=null;catalog=null;part=null;activeKey='';pin=false;state=fresh();undo=[];redo=[];drag=null;brush=null;lastGesture=null;
  preview=null;failure='';original=false;tool='pan';side='both';
  pane.hidden=true;tab.setAttribute('aria-pressed','false');
  aside.classList.remove('editing','sculpting');
  byId('meshTab').setAttribute('aria-pressed','true');
  onChange();
 }
 async function open(item,next){
  if(record){selectArea(next||area);return}
  traceEars=!!item.pendingEars?.length||!!item.autoEarSides?.length||earTraceEnabled();
  record=item;area=next||(item.mode==='body'?'body':'head');
  pane.hidden=false;pressed(tab,true);aside.classList.add('editing','sculpting');pressed(byId('meshTab'),false);
  viewport().toggleSpin(false);fill();onChange();
  const stamp=++session;
  try{
   const data=await (await req('sculpt/'+item.id+'/catalog')).json();
   if(stamp!==session)return;
   catalog=data;
   selectArea(area);
   updateTool();status();interaction();onChange();
  }catch(e){
   if(stamp===session){failure=e.message;status()}
  }
 }
 window.addEventListener('gnm:language',()=>{
  if(record){hideMenu();fill();if(atlasActive)atlas.syncLanguage()}
 });
 return {open,selectArea,close,syncFit,toggleAtlas,get loaded(){return !!catalog},get atlasActive(){return atlasActive},
  openGuide(){
   if(atlasActive)toggleAtlas();
   if(!record||!catalog||!editable())return;
   guideRequested=!photoFitEnabled();syncFit();
   if(!hull.showing())byId('hullTab').click();
  },
  leave(){
   if(saving||atlas?.saving||(dirty()||atlasActive&&atlas?.dirty)&&!window.confirm(t('저장하지 않은 조형을 버리고 전환할까요?')))return false;
   close();return true;
  },
  get active(){return !!record},get dirty(){return dirty()||!!(atlasActive&&atlas?.dirty)},get saving(){return saving||!!atlas?.saving},get area(){return area}
 };
}
