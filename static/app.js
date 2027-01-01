import {loadLayout} from './feature-layout.js';
import {confirmReset,installResetConfirmation,resetTitle} from './reset-confirm.js';
import {installAtelier} from './atelier-shell.js';
import {initMotion,enter,cameraMotion,settingsHeader,settingsPanel,attachSettings} from './ui-motion.js';
import {createLab,labPanel,rigPanel,generationTools,sculptTools,promotedExamples,setupExamples,earTraceEnabled} from './lab.js';
import {openFinish} from './finish-tools.js';
import {openRepair,leaveRepair,repairDirty} from './region-ui.js';
import {readPhotoZip} from './photo-zip.js';
import {installGuide} from './photo-guide.js';
import {rigDesk} from './rig-ui.js';
import {exportCharacter} from './character-export.js';
import {installOutfit} from './lumi/outfit.js';
import {motionDesk} from './body-motion.js';
import {sculptDesk} from './sculpt-ui.js';
import {assign,assignPortrait,dirs,faceDirs,drawSet,drawPortrait} from './combined.js';
import {installReview,defaultCameraDistance,savedCameraDistance} from './inspector.js';
import {R} from './review-text.js';
import {icons} from './icons.js';
import {createViewport,openNativeA12} from './viewport/index.js';

const {t,bind,current,setLanguage,renderShell}=window.GNM_LANG;
const $=s=>document.querySelector(s), all=s=>[...document.querySelectorAll(s)];
const key=(()=>{try{return sessionStorage.getItem('tensora.local-session.v1')||''}catch{return ''}})();
const icon=n=>'<svg viewBox="0 0 24 24" aria-hidden="true">'+(icons[n]||icons.Box)+'</svg>';
function drawIcons(element=document){element.querySelectorAll('[data-i]').forEach(i=>i.innerHTML=icon(i.dataset.i))}
drawIcons();
installResetConfirmation();
initMotion();
installGuide(() => req('head-prompt.md'));
let mode='face', files=[], item=null, demo=false, earWanted=true, legacyFace=false, selected='model', look='clay', busy='', polling, token=0, spin=false, focused=false;
let savingLook=false;
let checkingZip=false, exampleRead=null;
// Keep the eight body inputs in this tab while the portrait editor uses camera IDs 0/2/4/6.
let parkedBody=null;
let urls=[],modalUrls=[],timer,slot=0,history=[],samples={},viewer=null;
const viewNames=['정면','왼쪽 45°','왼쪽 90°','왼쪽 135°','후면','오른쪽 135°','오른쪽 90°','오른쪽 45°'];
let reviewTools;
const fmt=n=>Number(n).toLocaleString(current());
const titles={face:'얼굴',body:'전신',combined:'전신+얼굴'};
const defaultIdentityHint='0%는 T자 기본 얼굴을 유지합니다. 100%는 추적점 729개를 이용해 얼굴을 사진에 최대한 맞춥니다. 가려진 점은 적게 반영합니다.';
const defaultEarHint='반영률과 별개로 기준 측면의 귀 굴곡을 양쪽에 대칭으로 적용합니다. 귀 텍스처는 각 방향 사진을 그대로 사용합니다.';
let currentNote='',lastStage='',lastToast='',cancelLabel='생성 취소';
let appVersion='1.2.0',appBuild='';
let connState='online',userExited=false,healthTimer=0,probing=false;
let historyEpoch=0,loadingHistory=0,deletingHistory=false,switchingModel=false;
function updateHistoryCount(){
 $('#hCount').textContent=history.length;$('#hCount').hidden=!history.length;
}
const connLabel=()=>connState==='online'?'로컬 연결됨':connState==='stale'?'새 연결 필요':'연결 끊김';
function setConn(next){
 if(userExited&&next!=='offline')return;
 connState=next;
 $('#conn').classList.toggle('down',next!=='online');
 $('#connected').textContent=t(connLabel());
 if(next==='online'){clearTimeout(healthTimer);healthTimer=0;}
 else if(!userExited&&!healthTimer)scheduleProbe();
}
function offline(){setConn('offline')}
function stale(){setConn('stale')}
function online(){if(!userExited)setConn('online')}
async function checkHealth(){
 try{
  const r=await fetch('/health',{cache:'no-store'});
  if(!r.ok)return false;
  const data=await r.json();
  return typeof data.service==='string'&&data.service.startsWith('TENSORA-3D-Studio/');
 }catch{return false}
}
async function probeConnection(){
 if(userExited||probing)return;
 probing=true;
 try{
  const alive=await checkHealth();
  if(!alive){setConn('offline');return false}
  try{
   const epoch=historyEpoch;
   const r=await fetch('/api/state',{headers:{'X-Studio-Key':key},cache:'no-store'});
   if(r.ok){
    const state=await r.json();
    if(epoch===historyEpoch){history=state.jobs;samples=state.demos||{};updateHistoryCount()}
    online();
    return true;
   }
   if(r.status===403){stale();return false}
  }catch{
   setConn('offline');return false;
  }
  return false;
 }finally{
  probing=false;
  if(!userExited&&connState!=='online')scheduleProbe();
 }
}
function scheduleProbe(){
 clearTimeout(healthTimer);
 if(userExited||connState==='online')return;
 healthTimer=setTimeout(()=>{healthTimer=0;if(!document.hidden)probeConnection();else scheduleProbe()},5000);
}
const resumeConnection=()=>{if(!document.hidden&&!userExited)probeConnection()};
document.addEventListener('visibilitychange',resumeConnection);
window.addEventListener('online',resumeConnection);
window.addEventListener('focus',resumeConnection);
window.addEventListener('pageshow',resumeConnection);
function toast(text,ms=3900){clearTimeout(timer);lastToast=text;$('#toast').textContent=t(text);$('#toast').hidden=false;timer=setTimeout(()=>$('#toast').hidden=true,ms)}
function note(msg){currentNote=msg;$('#message').textContent=t(msg);$('#message').hidden=!msg}
function error(e){toast(e.message||String(e),6000)}
const safe=fn=>async(...a)=>{try{return await fn(...a)}catch(e){error(e)}};
function on(id,fn){$('#'+id).addEventListener('click',safe(fn))}
async function req(url,{headers={},...opt}={}){
 const method=String(opt.method||'GET').toUpperCase();
 let fitting;
 if((url.startsWith('rig/')||url.startsWith('bust-topology/')||
     (url.startsWith('atlas-v5/')&&url.endsWith('/rig')))&&!allowRig())throw Error(lab.offHint());
 if(url.startsWith('rig/')&&lab.adaptiveRig()&&item?.mode==='body'&&url.startsWith('rig/'+item.id+'/')){
  headers={...headers,'X-Tensora-Rig':'2.7.4'};
  if(refitActive()){
   headers['X-Tensora-Refit']='1';
   const id=item.id;
   headers['X-Tensora-Contour']=String(pecValue(id));
   if(url.endsWith('/preview')&&pendingContour.has(id))fitting={id,value:pecValue(id)};
  }
 }
 if(method==='POST'&&layout.enabled('exportFolder')&&$('#chooseExportFolder')?.checked&&
    /^(?:export\/[^/]+\/(?:glb|obj|base)|rig\/[^/]+\/(?:model|base)\/(?:export|blend)|bust-topology\/[^/]+|atlas-v5\/[^/]+\/(?:glb|obj|rig))$/.test(url)){
  headers={...headers,'X-Studio-Choose-Folder':'1'};
 }
 function finishFit(ok){
  if(!fitting||!pendingContour.has(fitting.id)||pecValue(fitting.id)!==fitting.value)return;
  const {id,value}=fitting;
  if(ok){
   try{localStorage.setItem(pecKey(id),JSON.stringify(value))}catch{}
  }else contourSettings.set(id,pendingContour.get(id));
  pendingContour.delete(id);
 }
 const send=()=>fetch('/api/'+url,{...opt,headers:{...headers,'X-Studio-Key':key},cache:'no-store'});
 let r;
 try{r=await send()}
 catch{
  finishFit(false);
  if(opt.signal?.aborted)throw opt.signal.reason;
  if(method==='GET'&&!userExited){
   await new Promise(ok=>setTimeout(ok,400));
   try{r=await send()}catch{r=null}
  }
  if(!r){
   if(opt.signal?.aborted)throw opt.signal.reason;
   offline();
   throw Error('로컬 실행기 연결을 확인한 후 다시 열어 주세요.');
  }
 }
 finishFit(r.ok);
 if(!r.ok){
  if(r.status===403){
   const alive=await checkHealth();
   if(alive){
    stale();
    throw Error('이 창의 로컬 연결 인증이 만료되었습니다. 미저장 변경을 보존하고 시작 파일로 새 창을 열어 주세요.');
   }
   offline();
  }
  throw Error((await r.json().catch(()=>({}))).error||'로컬 파일을 열 수 없습니다.');
 }
 online();
 return r;
}
function showBuildVersion(version,build){
 if(version)appVersion=String(version);
 if(build)appBuild=String(build);
 const badge=$('#appVersion');
 if(badge){
  badge.textContent='v'+appVersion+(appBuild?' · '+appBuild:'');
  badge.title='TENSORA 3D Studio v'+appVersion+(appBuild?' (build '+appBuild+')':'');
  badge.hidden=false;
 }
}
async function sync(){
 const epoch=historyEpoch,state=await (await req('state')).json();
 if(epoch!==historyEpoch)return {...state,jobs:history};
 history=state.jobs;samples=state.demos||{};
 showBuildVersion(state.version,state.build);
 online();
 updateHistoryCount();
 return state;
}
const get=(id,name)=>req('file/'+id+'/'+name);
const picture=async(record,i)=>{
 const name=i>=8?'head'+dirs[i]+'.png':i===0?'front.png':record.side&&i===2?'side.png':'view'+i+'.png';
 const blob=await (await get(record.id,name)).blob();
 blob._reuse={job:record.id,slot:name};
 return blob;
};
const viewIds=['front','left45','left','left135','back','right135','right','right45'];
function showDirection(i){
 const name=viewIds[i];viewer?.toggleSpin(false);viewer?.view(name);activate('[data-view]','view',name)
}
function clearURLs(list){for(const u of list)URL.revokeObjectURL(u);list.length=0}
function photo(f,list=urls){const u=URL.createObjectURL(f);list.push(u);return u}
function activate(sel,attr,v,cls='selected'){
 for(const b of all(sel)){const yes=b.dataset[attr]===v;b.classList.toggle(cls,yes);b.setAttribute('aria-pressed',String(yes))}
}
// Global preference for future jobs. Reading a past job must never change it.
const photoPrefKey='tensora.photo-preset.v1';
let photoEnabled=true,photoAreas=7,skinGradient=70;
try{
 const saved=JSON.parse(localStorage.getItem(photoPrefKey));
 if(typeof saved?.enabled==='boolean'&&Number.isInteger(saved.mask)&&saved.mask>0&&saved.mask<=7){
  photoEnabled=saved.enabled;photoAreas=saved.mask;
  if(Number.isInteger(saved.gradient)&&saved.gradient>=0&&saved.gradient<=100)skinGradient=saved.gradient;
 }
}catch{}
function photoMask(){
 return photoEnabled ? photoAreas & (mode==='combined'?7:mode==='face'?4:0) : 0;
}
function syncPresetActions(){
 const locked=!!busy||savingLook||checkingZip||mode==='body';
 $('#presetEnabled').disabled=locked;
 $('#skinGradient').disabled=locked||!photoMask();
 for(const el of all('#photoPrefs .presetAreas input'))el.disabled=locked||!photoEnabled||mode!=='combined';
 $('#presetApply').disabled=locked||$('#create').disabled;
}
function showPhotoPref(){
 $('#photoPrefs').hidden=mode==='body';
 $('#photoPrefs .presetAreas').hidden=mode!=='combined';
 $('#presetNote').hidden=$('#gradientHint').hidden=mode==='face';
 $('#crownNote').hidden=mode!=='face';
 $('#presetEnabled').setAttribute('aria-describedby',mode==='face'?'crownNote':'presetNote');
 $('#skinGradient').setAttribute('aria-describedby',mode==='face'?'crownNote':'gradientHint');
 $('#presetEnabled').checked=!!photoMask();
 $('#skinGradient').value=String(skinGradient);
 $('#skinGradientValue').textContent=skinGradient+'%';
 $('#presetSummary').textContent=photoMask()?skinGradient+'%':t('끔');
 for(const el of all('#photoPrefs .presetAreas input'))el.checked=!!(photoAreas&Number(el.value));
 syncPresetActions();
}
function bindPhotoPrefs(){
 const toggle=$('#presetEnabled'),areas=all('#photoPrefs .presetAreas input');
 const slider=$('#skinGradient'),link=$('#photoPrefLink'),options=$('#photoPrefOptions');
 link.onclick=()=>{
  options.hidden=!options.hidden;
  link.setAttribute('aria-expanded',String(!options.hidden));
  if(!options.hidden)$('#photoPrefs').scrollIntoView({block:'nearest'});
 };
 function store(){
  showPhotoPref();
  try{localStorage.setItem(photoPrefKey,JSON.stringify({enabled:photoEnabled,mask:photoAreas,gradient:skinGradient}))}
  catch{$('#presetSaveNote').textContent=t('이 브라우저에서는 설정을 저장할 수 없습니다.')}
 }
 slider.oninput=()=>{
  skinGradient=Number(slider.value);
  $('#presetSummary').textContent=$('#skinGradientValue').textContent=skinGradient+'%';
 };
 slider.onchange=()=>{skinGradient=Number(slider.value);store()};
 toggle.onchange=()=>{
  if(mode==='face'){
   // A face-only job can use the crown but must not clear arm/leg selections.
   if(toggle.checked){photoAreas|=4;photoEnabled=true}
   else if(photoAreas&3)photoAreas&=3;
   else photoEnabled=false;
  }else photoEnabled=toggle.checked;
  store();
 };
 for(const el of areas)el.onchange=()=>{
  const mask=areas.reduce((bits,box)=>box.checked?bits|Number(box.value):bits,0);
  if(mask)photoAreas=mask;
  else{photoEnabled=false;photoAreas=7}
  store();
 };
 $('#presetApply').onclick=safe(async()=>{
  if(busy||$('#create').disabled||savingLook||checkingZip)return;
  if(desk.dirty&&!await confirmUnsavedEdit())return;
  $('#create').click();
 });
}
const limbLabels={photo:'사진 유지',male:'남성 기본형',female:'여성 기본형'};
function limbInfo(record){
 if(!record.combined)return '';
 const detail=[['handTexture','손'],['footTexture','발']].map(([key,label])=>{
  const style=record[key];
  return style!=='photo'&&Object.hasOwn(limbLabels,style)?' · '+t(label)+' '+t(limbLabels[style]):'';
 }).join('');
 if(!detail)return '';
 const tag=record.limbPreset==='sculpt-v2'?' · '+t('손발 프리셋'):'';
 return tag+detail+' · '+t(record.limbShape?'모양과 텍스처':'텍스처만');
}
function restoreProjection(record){
 $('#textureMode').value=record?.textureMode??'auto';
 $('#textureDistance').value=record?.textureDistance??200;
 $('#textureFov').value=record?.textureFov??8;
}
function restoreHead(record,resetProjection=true){
 if(resetProjection)restoreProjection(record);
 $('#headPitch').value=record?.headPitch??0;
 $('#headOffset').value=record?.headOffset??0;
}
on('headReset',()=>{
 if(busy||mode!=='combined')return;
 restoreHead(null,false);
 reviewTools.update();
});
function restoreShape(nextMode,record,reset=false){
 mode=nextMode;
 const shape=record?.combined||record?.portrait;
 legacyFace=mode==='face'&&!!record&&!shape;
 $('#identityRange').value=shape?(record.identity??0):100;
 earWanted=!shape||(record.portrait&&![2,6].every(i=>record.views?.includes(i)))||record.earDetail===true;
 $('#profileSide').value=shape?(record.profileSide??'auto'):'auto';
 $('#distanceInput').value=savedCameraDistance(record,mode==='combined');
 $('#fitMode').value=record?.fitFov!=null?'manual':'auto';
 $('#fitFov').value=$('#fitRange').value=record?.fitFov??53.13;
}
$('#earCheck').addEventListener('change',()=>{earWanted=$('#earCheck').checked});
function shapeInputs(face){
 const profile=$('#profileSide'),ear=$('#earCheck');
 const available=i=>!face||!!files[i];
 for(const i of [2,6])profile.querySelector('[value="'+i+'"]').disabled=!available(i);
 if(profile.selectedOptions[0]?.disabled)profile.value='auto';
 profile.disabled=!!busy||(!available(2)&&!available(6));
 const both=available(2)&&available(6);
 ear.checked=both&&earWanted;ear.disabled=!!busy||!both;
 $('#identityRange').disabled=$('#distanceInput').disabled=!!busy;
 $('#identityHint').textContent=t(face?'0%는 T자 기본 얼굴입니다. 100%는 추적점 729개로 사진에 최대한 맞추며, 가려진 점은 적게 반영합니다.':defaultIdentityHint);
 $('#earHint').textContent=t(both?defaultEarHint:'좌측 02와 우측 06을 모두 넣으면 귀 굴곡과 양쪽 귀 텍스처를 보정할 수 있습니다.');
}
function bodyHistory(){
 const grid=$('#bodyPhotos');grid.replaceChildren();
 files.forEach((f,i)=>{
  if(!f)return;
  const b=document.createElement('button'),img=document.createElement('img');
  img.src=photo(f);img.alt=t(viewNames[i]);b.className='photoSlot';b.title=t('{0} 시점',img.alt);
  b.disabled=!item||!!busy;b.onclick=()=>showDirection(i);b.append(img);grid.append(b)
 });
}
function inputs(){
 showPhotoPref();
 clearURLs(urls);activate('[data-mode]','mode',mode,'active');
 const dual=mode==='combined',face=mode==='face',archived=mode==='body';
 $('.fields').classList.toggle('dual',dual);
 $('#modeHeading').textContent=t(face?'얼굴 모델링':dual?'전신 모델링':'저장된 모델');
 $('#addPhotos').hidden=archived||!!busy;
 $('#addZip').hidden=!dual||!!busy;
 $('#addPhotos span').textContent=t(dual?'폴더 선택':'사진 선택');
 const hint=dual&&demo
  ? '예시 C가 준비됐습니다. 메시 생성을 누르세요.'
  : dual
  ? (dirs.every((_,i)=>files[i])?'사진 12장이 준비됐습니다. 방향을 확인한 뒤 메시를 생성하세요.':'전신 8장과 얼굴 4장을 넣고 메시를 생성하세요.')
  : (files[0]?'메시 생성을 눌러 모델을 확인하세요.':'정면 사진 한 장으로 시작할 수 있습니다.');
 $('#emptyHint').textContent=t(busy?'메시를 만드는 동안 잠시 기다려 주세요.':hint);
 $('#portrait').hidden=!face;$('#combined').hidden=!dual;$('#bodyHistory').hidden=!archived;
 $('#reset').hidden=$('#identityOptions').hidden=archived;
 $('#headOptions').hidden=$('#skinOption').hidden=!dual;
 $('#texturePanel').hidden=archived;
 $('#textureRemove').hidden=$('#textureRemove').disabled=$('#textureRemoveHint').hidden=!dual;
 lab.syncLink(dual);
 generationRoot.hidden=archived;
 $('#axillaOption').hidden=!dual;
 for(const input of all('#generationTools input'))input.disabled=!!busy||(input.id==='lab-axillaGuard'&&(!dual||!$('#autoCheck').checked));
 for(const id of ['textureMode','textureDistance','textureDistanceValue','textureFov','textureFovValue','textureVertical','fitMode','fitRange','fitFov'])$('#'+id).disabled=!!busy||archived;
 $('#headPitch').disabled=$('#headOffset').disabled=!!busy||!dual;
 $('#skinCheck').disabled=!!busy||!dual;
 $('#reset').disabled=$('#demo').disabled=!!busy;
 $('#demo').hidden=!samples.face;
 all('.modes button').forEach(b=>b.disabled=!!busy);
 $('#create').hidden=!!busy||archived;
 $('#autoCheck').closest('label').hidden=archived;
 $('#combined').replaceChildren();$('#faceSlots').replaceChildren();$('#bodyPhotos').replaceChildren();
 if(archived)bodyHistory();
 else{
  shapeInputs(face);
  const options={files,photo,choose,bindDrop,busy,icon,remove:i=>{if(!busy){files[i]=null;demo=false;dirty()}}};
  if(dual)drawSet({...options,root:$('#combined'),demo,example:safe(chooseExample)});
  else{
   $('#faceCount').textContent=faceDirs.filter(i=>files[i]).length+'/4'+(demo?' · '+t('예시'):'');
   $('#faceLegacy').hidden=!legacyFace;
   drawPortrait({...options,root:$('#faceSlots')})
  }
 }
 zipControls();
 reviewTools?.update();
}
// Apply this level to the local viewport and to explicit Studio Look exports.
const shadowKey='gnm-studio.shadow-relief.v1';
let reliefLevel=0,lastRelief=53;
try{
 const state=JSON.parse(localStorage.getItem(shadowKey));
 if(Number.isInteger(state?.amount)&&state.amount>=1&&state.amount<=100){
  lastRelief=state.amount;
  if(state.enabled===true)reliefLevel=lastRelief;
 }
}catch{}
const layout=loadLayout();
const generationRoot=$('#generationTools'),sculptExtras=$('#sculptExtras');
generationRoot.innerHTML=generationTools();sculptExtras.innerHTML=sculptTools();
drawIcons(sculptExtras);
const translateGen=bind(generationRoot),translateExtras=bind(sculptExtras);
const refitActive=()=>layout.items.has('refitA12F')&&layout.enabled('refitA12F');
let priorRefit=refitActive();
const contourSettings=new Map(),pendingContour=new Map();
const pecKey=id=>'tensora.nativeContour.v1.'+id;
function pecValue(id){
 if(!contourSettings.has(id)){
  let value;
  try{value=JSON.parse(localStorage.getItem(pecKey(id)))}catch{}
  contourSettings.set(id,Number.isInteger(value)&&value>=0&&value<=150?value:100);
 }
 return contourSettings.get(id);
}
function syncContour(){
 const el=$('#nativePec');
 if(!el)return;
 el.hidden=!(item?.mode==='body'&&lab.adaptiveRig()&&refitActive()&&desk.attached);
 if(el.hidden)return;
 const slider=$('#pecContour'),val=pecValue(item.id);
 if(slider.dataset.job!==item.id||Number(slider.dataset.saved)!==val){
  slider.dataset.job=item.id;slider.dataset.saved=String(val);
  slider.value=String(val);$('#pecLevel').textContent=val+'%';
 }
 slider.disabled=!!(busy||switchingModel||desk.loading||savingLook||bodyMotion.active||sculpt.active||rigExporting||exportingTopo);
 $('#pecApply').disabled=slider.disabled||slider.valueAsNumber===val;
}
$('#pecContour').oninput=e=>{$('#pecLevel').textContent=e.target.value+'%';syncContour()};
on('pecApply',()=>{
 if($('#nativePec').hidden||$('#pecApply').disabled)return;
 const value=$('#pecContour').valueAsNumber;
 if(!Number.isInteger(value)||value<0||value>150)return;
 pendingContour.set(item.id,pecValue(item.id));
 contourSettings.set(item.id,value);
 changeBodyRig('adaptive');
});
const lab=createLab(()=>{
 const changed=priorRefit!==refitActive();
 priorRefit=refitActive();
 if(changed&&lab.adaptiveRig()&&desk.attached)changeBodyRig('adaptive');
 desk.refreshTools();sculpt.syncFit();showRelief();syncActions();hairAtelier.sync();reviewTools?.update()},{
 policy:layout,
 locked:()=>!!(busy||switchingModel||savingLook||checkingZip||desk.loading||desk.dirty||bodyMotion.active||sculpt.active||rigExporting||exportingTopo),
 loading:()=>desk.loading,
 changed:changeBodyRig
});
let rigExporting=false,pausedRig=null;
function allowRig(record=item){
 return record?.mode!=='body'||lab.rigMode()!=='none';
}
function restoreRig(record,which,stamp,showPanel=false,prepared=null){
 if(!allowRig(record))return;
 const resume=saved=>{
  if(stamp!==token||!allowRig(record)||item!==record||selected!==which||sculpt.active||bodyMotion.active||desk.loading||desk.attached)return;
  if(showPanel&&$('#rigPane').hidden)return;
  if(showPanel||saved)return desk.open(rigURL(),{showPanel,saved,stable:!!prepared||lab.stableRigLoading()});
 };
 if(!/^[a-f0-9]{32}$/.test(record.id))return resume(null);
 if(prepared)return prepared.error?error(prepared.error):resume(prepared.state);
 req('rig-state/'+record.id+'/'+which).then(r=>r.json()).then(res=>resume(res?.state)).catch(()=>resume(null));
}
function changeBodyRig(next){
 if(item?.mode!=='body'||item.status!=='done')return;
 // Keep the tab accessible even when the model has no attached skin.
 const stamp=++token,showPanel=!$('#rigPane').hidden;
 if(desk.attached){
  pausedRig={record:item,variant:selected,snapshot:desk.snapshot()};
  desk.close();
 }
 desk.enable(true);
 if(showPanel)desk.options();
 syncActions();
 if(next==='none')return;
 const resume=pausedRig;
 pausedRig=null;
 if(resume?.record===item&&resume.variant===selected){
  if(showPanel||!resume.snapshot?.clear){
   desk.open(rigURL(),{showPanel,saved:resume.snapshot?.clear?null:resume.snapshot});
  }
 }else restoreRig(item,selected,stamp,showPanel);
}
const wardrobe=installOutfit({notify:toast,onReady:()=>syncActions(),state:()=>({viewer,item,variant:selected,
 disabled:!!busy||switchingModel||sculpt.active||checkingZip||savingLook})});
const hairAtelier=installAtelier({
 optics:()=>layout.items.has('hairOptics')&&layout.enabled('hairOptics'),
 experimental:()=>layout.experimental('hairAtelier'),enabled:lab.atelierEnabled, keepAppliedHair:lab.keepAppliedHair, notify:toast, get, state:()=>({item,selected,viewer,busy:!!busy||switchingModel||desk.loading||sculpt.saving||savingLook}),
 prepare(){
  if(!leaveRepair())return false;
  if(sculpt.active&&!sculpt.leave())return false;
  if(bodyMotion.active)bodyMotion.close();
  viewer?.toggleSpin(false);return true;
 }
});
window.addEventListener('gnm:language',()=>{translateGen();translateExtras()});
function shadowPanel(open){
 $('#shadowPanel').hidden=!open;
 $('#shadowOptions').setAttribute('aria-expanded',String(open));
}
function showRelief(){
 const active=look==='texture'&&!!item;
 const preview=lab.preview({item,look,selected,reliefLevel,build:appBuild||appVersion});
 $('#relief').hidden=!active||preview.override;
 if(preview.override)shadowPanel(false);
 if(!active)shadowPanel(false);
 $('#shadowToggle').setAttribute('aria-pressed',String(reliefLevel>0));
 $('#shadowToggle').title=t(reliefLevel?'그림자 완화 끄기':'그림자 완화 켜기 · {0}%',lastRelief);
 $('#shadowOptions span').textContent=reliefLevel?reliefLevel+'%':'';
 $('#shadowRange').value=String(reliefLevel);
 $('#shadowRange').setAttribute('aria-valuetext',reliefLevel+'%');
 $('#shadowValue').value=reliefLevel+'%';
 viewer?.setShadowRelief(preview.level/100);
}
function adjustRelief(n){
 reliefLevel=n;if(n)lastRelief=n;
 showRelief();
 try{localStorage.setItem(shadowKey,JSON.stringify({amount:lastRelief,enabled:n>0}))}catch{}
}
on('shadowToggle',()=>adjustRelief(reliefLevel?0:lastRelief));
on('shadowOptions',()=>{
 const open=$('#shadowPanel').hidden;
 shadowPanel(open);
 if(open)$('#shadowRange').focus({preventScroll:true});
});
$('#shadowRange').oninput=e=>adjustRelief(e.target.valueAsNumber);
on('shadowPreset',()=>adjustRelief(53));
document.addEventListener('click',e=>{if(!e.target.closest('#relief'))shadowPanel(false)});
$('#relief').addEventListener('focusout',e=>{
 if(e.relatedTarget&&!$('#relief').contains(e.relatedTarget))shadowPanel(false);
});
const comparesShape=r=>r?.portrait&&r.compare&&!r.autoReport;
function photoFitted(r){
 const edits=r.editInfo?.changes;
 return Object.keys(edits?.values??edits??{}).some(k=>k.startsWith('guide'));
}
function revisionName(r){
 const n=Number(r.editInfo.revision);
 if(r.editInfo.bodyFinish)return t(r.editInfo.bodyFinish.tool==='limbs'?'손발 프리셋':'인체 디라이팅')+' · '+n;
 if(r.editInfo.atlasV5)return '체형 조형 · '+n;
 if(r.editInfo.changes?.surface==='patch'){
  const count=r.editInfo.regionSteps;
  return t('부분 보정 {0}',n)+(Number.isSafeInteger(count)&&count>0?' · '+t('{0}회 적용',count):'');
 }
 return r.editInfo.manual?t(photoFitted(r)?'사진 맞춤 {0}':'조형 결과 {0}',n):R('edited',n);
}
function resultLabel(r,base){
 if(r?.editInfo)return R(base?'previousMesh':'updatedMesh');
 if(comparesShape(r))return t(base?'기본 두상':'반영 결과');
 return t(base?'보정 전':'보정 결과')
}
// Only a committed scene can supply a delivery or review target. OBJ and
// review operate on the saved result, never its base or a local rig pose.
function displayed(){return !switchingModel&&!busy&&!desk.loading&&!sculpt.active&&!bodyMotion.active&&item?.status==='done'?item:null}
function reviewTarget(){return selected==='model'&&!desk.posed?displayed():null}
function canExport(ext){
 if(!displayed())return false;
 if(ext==='rig'||ext==='rig-normal'||ext==='blend')return !desk.loadingChannels&&!savingLook&&(item.mode!=='body'||allowRig());
 return (desk.motion?!savingLook:!desk.posed)&&(ext==='glb'||(ext==='obj'&&selected==='model'));
}
function pendingEarTitle(record){
 const sides=record?.pendingEars||[];
 if(!sides.length)return '';
 return t(sides.length===2?'양쪽 귀 텍스처 대기':sides[0]==='L'?'왼쪽 귀 텍스처 대기':'오른쪽 귀 텍스처 대기');
}
function syncActions(){
 syncContour();
 const refitEnabled=refitActive();
 const referenceEnabled=layout.items.has('nativeA12F')&&layout.enabled('nativeA12F');
 const a12Button=$('#nativeA12Open');
 a12Button.textContent=t(refitEnabled?'현재 체형 비교':'기준 체형 비교');
 a12Button.hidden=!((referenceEnabled||refitEnabled)&&
  lab.adaptiveRig()&&item?.mode==='body'&&desk.attached&&!busy&&!switchingModel&&!bodyMotion.active);
 wardrobe.sync();
 lab.refreshRigLock();
 const options=$('#rigPane .rigOptions');
 if(options)options.hidden=item?item.mode!=='body':mode!=='combined';
 syncPresetActions();
 const permitted=allowRig();
 const whole=!switchingModel&&permitted&&item?.status==='done'&&item.mode==='body'&&selected==='model';
 $('#bodyMotionTab').disabled=!whole||!!busy||sculpt.saving||savingLook||checkingZip||(!bodyMotion.active&&desk.loading);
 $('#bodyMotionTab').title=!permitted?lab.offHint():t(whole?'전신 모션':'전신 결과 메시에서 사용할 수 있습니다.');
 $('#sculptTab').dataset.meshMode=item?.mode||'';
 $('#sculptTab').dataset.sculptArea=sculpt.active?sculpt.area:'';
 $('#sculptTab').disabled=sculpt.saving||(!bodyMotion.active&&!sculpt.active&&(!displayed()||selected!=='model'||savingLook||checkingZip));
 $('#sculptTab').title=t(selected==='base'?'결과 메시로 전환한 뒤 조형하세요.':!item?'완성된 모델을 열면 조형할 수 있습니다.':'형태 조절');
 $('#meshTab').disabled=$('#past').disabled=sculpt.saving;
 $('#reviewOpen').disabled=sculpt.active||bodyMotion.active;
 const waitingEar=pendingEarTitle(item);
 $('#earHoldNotice').hidden=!waitingEar||selected!=='model'||sculpt.active||bodyMotion.active;
 $('#earHoldTitle').textContent=waitingEar;
 $('#fitHeldEars').disabled=!displayed()||savingLook||checkingZip;
 $('#fitTracedEars').hidden=!earTraceEnabled()||!item||!!item.pendingEars?.length||mode==='body';
 $('#fitTracedEars').disabled=!displayed()||selected!=='model'||savingLook||checkingZip;
 for(const el of sculptExtras.querySelectorAll('[data-body-only]'))el.hidden=item?.mode!=='body';
 for(const name of ['openLimbs','openDelight']){
  const el=$('#'+name);
  el.disabled=!item?.combined||!repairReady();
  el.title=item?.combined?'':t('완료된 전신+얼굴 모델을 선택하세요.');
 }
 $('#openAtlasV5').disabled=!atlasReady();
 $('#openRepair').hidden=false;
 $('#openRepair').disabled=!sculpt.loaded||!repairReady();
 if(switchingModel)$('#rigToggle').disabled=true;
 else if(sculpt.active)$('#rigToggle').disabled=sculpt.saving;
 else if(!item)$('#rigToggle').disabled=mode!=='combined'||!!busy||checkingZip;
 $('#rigToggle').title=t('부위 · 리깅');
 if(!permitted&&sculpt.atlasActive){
  for(const b of all('#av-walk,#av-run,[data-write="rig"]')){b.disabled=true;b.title=lab.offHint()}
 }
 $('#compareBox').hidden=sculpt.active||bodyMotion.active||!item?.compare;
 const assembled=canCharacter();
 $('#save').disabled=!displayed()&&!assembled;
 $('#characterExport').disabled=!assembled;
 if($('#bmExport'))$('#bmExport').disabled=!assembled;
 $('#rigSave').disabled=!permitted||savingLook||desk.loadingChannels||!displayed()||!desk.attached;
 for(const b of all('[data-export]'))b.disabled=!canExport(b.dataset.export);
 if(item){
  const label=resultLabel(item,selected==='base');
  $('.popover [data-export=glb] small').textContent=desk.motion?t('모션 선택 시 리깅 GLB로 저장'):(item.compare?label:t('메시와 재질'))+' · '+t('텍스처 포함');
  $('.popover [data-export=obj] small').textContent=desk.motion?t('원본 OBJ + 모션 GLB · ZIP'):(item.compare?resultLabel(item,false):t('편집용 메시'))+' · '+t('형상만');
  $('.popover [data-export=blend] small').textContent=t(desk.motion?'조형실 재질과 표정 모션 · .blend':'조형실 재질과 리깅 · .blend');
 }
 if(!displayed())menu(false);
 if(!reviewTarget())for(const b of all('[data-grant]'))b.disabled=true;
}
function artState(){
 shadowPanel(false);showRelief();
 reviewTools?.update();
 $('[data-compare=base]').textContent=item?.editInfo||item?.autoReport||comparesShape(item)?resultLabel(item,true):t('정면 기준');
 $('[data-compare=model]').textContent=item?.autoReport?t('자동 보정 후'):resultLabel(item,false);
 syncActions();$('#empty').hidden=!!item;
 $('#titleplate').hidden=!item;
 $('#downloads').hidden=true;$('#save').setAttribute('aria-expanded','false');
 $('#canvas').style.visibility=item?'visible':'hidden';
 $('#scene').querySelectorAll('[data-look],.tools button,.directions button').forEach(b=>b.disabled=!item);
 if(!item)return;
 hairAtelier.restore();
 $('#kind').textContent=item.editInfo?revisionName(item):t(item.id===mode?'예시':'완료');
 if(mode==='body')$('#bodySettings').textContent=t('자동 보정')+' '+t(item.auto?'켬':'끔')+' · '+t('피부 채우기')+' '+t(item.skinFill?'켬':'끔');
 const label=resultLabel(item,selected==='base');
 $('.popover [data-export=rig] small').textContent=comparesShape(item)?label+' · '+t('포즈와 표정 포함'):t('포즈 · 표정 · 스키닝 포함');
 $('#modelTitle').textContent=t(titles[mode])+' · '+(comparesShape(item)?label:t(item.compare&&selected==='model'?'보정 메시':'메시'));
 const geometry=item.hairV10Stats||item.surfaceStats||item.stats;
 $('#dimensions').textContent=t('정점 {0}   ·   삼각형 {1}',fmt(geometry.vertices),fmt(geometry.triangles));
 $('#titleplate').title=t(item.stats.note||'');
 activate('[data-compare]','compare',selected);
}
function resetView(){viewer?.home();activate('[data-view]','view','three')}
function clearResult(){
 switchingModel=false;$('#rigPane').inert=false;
 hairAtelier.release();
 ++token;loadingHistory=0;pausedRig=null;item=null;selected='model';bodyMotion.close();sculpt.close();desk.close();artState();note('');
}
function dirty(){
 legacyFace=false;clearResult();inputs();
}
function viewport(){
 if(!viewer) viewer=createViewport($('#canvas'),{
   viewMotion:cameraMotion,
   onChange:s=>{spin=s.spin;$('#scale').textContent=s.zoom+'%';$('#spin').classList.toggle('selected',spin);$('#spin').setAttribute('aria-pressed',String(spin))},
   onError:msg=>{clearResult();note(msg)}
 });
 return viewer
}
async function show(record,which='model',preserve=false,historyInputs=null){
 const stable=lab.stableRigLoading();
 if(stable){
  ++token;switchingModel=true;
  if(desk.loading)desk.close();
  $('#rigPane').inert=true;
  desk.enable(false);syncActions();reviewTools?.update();
 }else clearResult();
 const stamp=token;loadingHistory=stamp;
 const valid=()=>stamp===token;
 note('메시 불러오는 중');
 // Fetch the small pose record alongside the mesh, but bind only after
 // this exact selection has committed. Never mutate inputs during decode.
 const prepared=stable&&allowRig(record)&&/^[a-f0-9]{32}$/.test(record.id)?
  req('rig-state/'+record.id+'/'+which).then(r=>r.json()).catch(error=>({error})):null;
 const beforeCommit=stable?()=>{
  hairAtelier.release();pausedRig=null;bodyMotion.close();sculpt.close();desk.close();
  historyInputs?.apply();
 }:undefined;
 try{
  const [buf]=await Promise.all([get(record.id,which+'.glb').then(r=>r.arrayBuffer()),historyInputs?.read()]);
  if(!valid())return false;
  const loaded=await viewport().load(buf,record.mode,{preserveView:preserve,isCurrent:valid,beforeCommit,smoothEars:!!(record.earHoldSides?.length||record.pendingEars?.length||record.editInfo?.projectedEars?.length)});
  if(!valid())return false;
  if(!loaded)throw Error('3D 모델을 열 수 없습니다. 결과 파일을 확인해 주세요.');
  if((record.combined||record.portrait)&&!preserve){look='texture';activate('[data-look]','look',look)}
  viewer.setMode(look);
  item=record;selected=which;wardrobe.restore(record);artState();if(!preserve)inputs();
  enter($('#canvas'),preserve?'compare':'workspace','scene');
  if(prepared)note('저장된 포즈를 확인하고 있습니다…');
  const pose=prepared?await prepared:null;
  if(!valid())return false;
  if(stable){
   switchingModel=false;$('#rigPane').inert=false;syncActions();reviewTools?.update();
  }
  desk.enable(!busy);if(!preserve)activate('[data-view]','view','three');note('');
  restoreRig(record,which,stamp,false,pose);
  return true;
 }catch(e){
  if(valid()){
   if(stable){
    switchingModel=false;$('#rigPane').inert=false;
    desk.enable(!!item&&!busy);artState();
   }else clearResult();
   note(e.message||'3D 모델을 열 수 없습니다. 결과 파일을 확인해 주세요.');
  }
  return false;
 }finally{if(loadingHistory===stamp)loadingHistory=0}
}
async function loadRecord(record,example=false){
 if(!record)return;
 const photos=[];const m=record.combined?'combined':record.mode;
 const ids=record.combined?dirs.map((_,i)=>i):m==='face'?
  faceDirs.filter(i=>i===0||((!example||record.portrait)&&record.views?.includes(i))):[0,...(record.side?[2]:record.views||[])];
 const read=()=>Promise.all(ids.map(async i=>photos[i]=await picture(record,i)));
 function apply(){
  parkedBody=null;
  if(record.combined)restoreHead(record);
  else if(m==='face')restoreProjection(record);
  restoreShape(m,example&&!record.portrait?null:record);files=photos;demo=example;
  $('#autoCheck').checked=record.auto??true;$('#skinCheck').checked=m==='combined'&&record.skinFill===true;
  $('.fields').scrollTop=0;
 }
 if(record.status==='done'&&lab.stableRigLoading())return show(record,'model',false,{read,apply});
 clearResult();const seq=token;
 note('메시 불러오는 중');
 loadingHistory=seq;
 try{await read()}
 catch(err){
  if(seq!==token)return;
  note('');throw err;
 }finally{if(loadingHistory===seq)loadingHistory=0}
 if(seq!==token)return;
 note('');apply();inputs();
 if(record.status==='done')await show(record);
 else if(record.status!=='running')toast(record.message);
}
function blank(m,reset=false){
 if(busy)return;
 if(m!=='face'||parkedBody?.example)parkedBody=null;
 files=[];demo=false;$('#autoCheck').checked=true;$('#skinCheck').checked=m==='combined';
 if(m==='combined'&&reset)restoreHead();
 else if(m==='face'&&reset)restoreProjection();
 restoreShape(m,null,reset);$('.fields').scrollTop=0;dirty()
}
function switchPhotoMode(next){
 if(busy||mode===next)return;
 if(mode==='body'){
  // Archived body-only views are not portrait photos.
  blank(next);
 }else{
  if(next==='face'){
   parkedBody={files:files.slice(0,8),skin:$('#skinCheck').checked,example:demo};
   if($('#textureMode').value==='remove')restoreProjection();
   const portrait=[];
   for(const [j,d] of faceDirs.entries())if(files[8+j])portrait[d]=files[8+j];
   files=portrait;
  }else{
   const combined=parkedBody?.files??[];
   for(const [j,d] of faceDirs.entries())if(files[d])combined[8+j]=files[d];
   files=combined;
   $('#skinCheck').checked=parkedBody?.skin??true;
   demo=demo&&!!parkedBody?.example;
   parkedBody=null;
  }
  const distance=$('#distanceInput');
  if(distance.valueAsNumber===defaultCameraDistance(mode==='combined'))
   distance.value=defaultCameraDistance(next==='combined');
  mode=next;
  $('.fields').scrollTop=0;
  dirty();
 }
 enter($(next==='face'?'#portrait':'#combined'),next);
}
async function saveRigState(jobId,variant){
 if(!/^[a-f0-9]{32}$/.test(jobId)||!desk.attached)return;
 const snap=desk.snapshot();
 if(!snap)return;
 await req('rig-state/'+jobId+'/'+variant,{method:'POST',body:JSON.stringify(snap),headers:{'Content-Type':'application/json'}});
}
function confirmUnsavedEdit(reset=false){
 if(!leaveRepair())return Promise.resolve(false);
 // A confirmed input reset closes sculpt via blank → clearResult. Asking
 // sculpt.leave() first would discard changes even if the reset is cancelled.
 if(reset&&(sculpt.active||!desk?.dirty)){
  return confirmReset(sculpt.dirty?'입력 사진과 설정을 지우고 저장하지 않은 조형을 버립니다.':'입력 사진과 설정 지우기');
 }
 if(sculpt.active)return Promise.resolve(sculpt.leave());
 if(!desk?.dirty)return Promise.resolve(true);
 return new Promise(resolve=>{
  let settled=false;
  const finish=ok=>{
   if(settled)return;
   settled=true;
   $('#modal').removeEventListener('close',onClose);
   resolve(ok);
  };
  const onClose=()=>finish(false);
  studioDialog(reset?resetTitle:'저장하지 않은 편집',(reset?'<p>입력 사진과 설정 지우기</p>':'')+'<p class="sub">현재 모델의 포즈·표정 변경이 아직 저장되지 않았습니다. 전환하면 변경 내용이 사라집니다.</p><div class="actionRow"><button class="cancelDim" id="unsavedCancel">취소</button><button class="cancelDim" id="unsavedDiscard">변경 버리기</button><button class="primary" id="unsavedSave">리깅 GLB 저장 후 계속</button></div>');
  $('#modal').addEventListener('close',onClose);
  $('#unsavedCancel').onclick=()=>{closeModal();finish(false)};
  $('#unsavedDiscard').onclick=()=>{desk.markSaved();closeModal();finish(true)};
  $('#unsavedSave').onclick=safe(async()=>{
   const btn=$('#unsavedSave');
   btn.disabled=true;
   try{
    const target=item;
    if(!target||!desk.attached)throw Error('저장할 리깅 모델이 없습니다.');
    const body=desk.state(false);
    const exported=await req('rig/'+target.id+'/'+selected+'/export',{method:'POST',body,headers:{'Content-Type':'application/json'}});
    if((await exported.json()).cancelled){btn.disabled=false;return}
    await saveRigState(target.id,selected);
    desk.markSaved();
    toast('리깅 GLB를 저장했습니다.');
    closeModal();
    finish(true);
   }catch(e){
    btn.disabled=false;
    error(e);
   }
  });
 });
}
window.addEventListener('beforeunload',e=>{
 if(desk?.dirty||sculpt.dirty||repairDirty()||$('#developerPrefs')?.dataset.dirty==='true'){e.preventDefault();e.returnValue=''}
});
on('reset',async()=>{
 if(busy||sculpt.saving||document.querySelector('dialog[open],#regionDialog'))return;
 if(!await confirmUnsavedEdit(true)||busy||sculpt.saving||$('#regionDialog'))return;
 blank(mode,true);
 window.dispatchEvent(new Event('gnm:input-reset'));
});
on('createExample',()=>{if(demo&&mode==='combined')$('#create').click()});
on('addZip',()=>{if(!busy&&!checkingZip&&mode==='combined')$('#zipInput').click()});
on('addPhotos',()=>{if(!busy){if(mode==='combined')$('#folderPick')?.click();else choose(0)}});
on('demo',async()=>{
 if(!busy&&samples.face&&await confirmUnsavedEdit()){
  await loadRecord(samples.face,true);
  if(mode==='face')enter($('#portrait'),'face');
 }
});
all('[data-mode]').forEach(b=>b.onclick=safe(async()=>{
 const next=b.dataset.mode;
 if(!busy&&mode!==next&&await confirmUnsavedEdit())switchPhotoMode(next);
}));
function validate(f){
 if(!f||!['image/jpeg','image/png','image/webp'].includes(f.type))throw Error('JPG, PNG 또는 WebP 사진을 선택해 주세요.');
 if(f.size>16*1024*1024)throw Error('사진 한 장은 최대 16MB까지 가능합니다.');
}
function choose(i){slot=i;$('#picker').value='';$('#picker').click()}
const zipErrors={
 format:'사진 ZIP 형식을 확인하세요. 일반 ZIP만 지원합니다.',
 layout:'ZIP에 Body 00~07과 Head 00·02·04·06 사진을 한 장씩만 넣어 주세요.',
 size:'ZIP 용량 또는 사진 크기 한도를 초과했습니다. 사진은 장당 최대 16MB, 2,600만 화소입니다.',
 image:'ZIP 안의 사진을 확인하세요. 각 변이 192~10,000px인 JPG, PNG, WebP 정지 사진만 지원합니다.',
 unsupported:'ZIP을 열 수 없습니다. 암호 없이 일반 ZIP으로 저장하거나 폴더를 선택하세요.',
 damaged:'ZIP을 읽지 못했습니다. 파일을 다시 받거나 폴더를 선택하세요.'
};
// Example C uses the same ZIP checks and camera ordering as a user import.
async function chooseExample(){
 if(busy||checkingZip||mode!=='combined'||exampleRead)return;
 if(!await confirmUnsavedEdit())return;
 if(demo){blank('combined',true);return}
 if(files.some(Boolean)&&!confirm(t('현재 입력을 예시 C로 바꿀까요? 저장된 작업은 유지됩니다.')))return;
 const epoch=token, previous=files, read={};
 const current=()=>exampleRead===read&&token===epoch&&files===previous&&mode==='combined'&&!busy&&!checkingZip;
 exampleRead=read;
 zipControls();
 try{
  const archive=await (await req('example-c.zip')).blob();
  if(!current())return;
  const photos=await readPhotoZip(archive);
  if(!current())return;
  const next=assign([],photos,-1,validate);
  restoreHead();
  restoreShape('combined',{combined:true,identity:100,earDetail:true});
  $('#autoCheck').checked=true;$('#skinCheck').checked=true;
  files=next;demo=true;
  dirty();
 }catch(e){
  if(current())toast('예시 사진을 열 수 없습니다. 내 사진이나 ZIP을 선택하세요.',6000);
 }finally{
  if(exampleRead===read)exampleRead=null;
  zipControls();
 }
}
function zipControls(){
 const pending=checkingZip&&mode==='combined';
 $('#create').disabled=!!busy||pending||mode==='body'||!files[0]||(mode==='combined'&&!dirs.every((_,i)=>files[i]));
 $('#addZip').disabled=!!busy||pending;
 $('#createExample').hidden=mode!=='combined'||!demo||!!busy;
 $('#createExample').disabled=$('#create').disabled;
 syncPresetActions();
 const example=$('#examplePick');
 if(example){
  example.disabled=!!busy||pending||!!exampleRead;
  example.textContent=t(exampleRead?'예시 준비 중…':demo?'예시 비우기':'예시 C 불러오기');
 }
 const btn=$('#zipPick');
 if(btn){
  btn.disabled=!!busy||pending;
  btn.textContent=t(pending?'ZIP 확인 중…':'ZIP 불러오기');
 }
 $('#combined').setAttribute('aria-busy',String(pending));
}
async function importZip(file){
 if(busy||checkingZip||mode!=='combined'||document.querySelector('dialog[open],aside.editing'))return;
 if(!await confirmUnsavedEdit())return;
 const epoch=token, previous=files;
 const current=()=>epoch===token&&previous===files&&mode==='combined'&&!busy;
 exampleRead=null;
 checkingZip=true;syncActions();
 zipControls();
 try{
  const photos=await readPhotoZip(file);
  // Any new selection, reset or history navigation supersedes this read.
  if(!current())return;
  const next=assign([],photos,-1,validate);
  if(demo)restoreShape('combined',null,true);
  files=next;
  demo=false;
  dirty();
  toast('ZIP에서 전신 8장과 얼굴 4장을 불러왔습니다.');
 }catch(e){
  if(current())toast(zipErrors[e.code]||zipErrors.damaged,6000);
 }finally{
  checkingZip=false;syncActions();
  zipControls();
 }
}
const isZip=f=>/\.zip$/i.test(f.name)||['application/zip','application/x-zip-compressed'].includes(f.type);
$('#zipInput').onchange=safe(e=>{
 const file=e.target.files[0];
 e.target.value='';
 if(file)return importZip(file);
});
async function putFiles(i,list){
 if(busy||!list.length||mode==='body')return;
 // File inputs and dropped files may be cleared while the edit prompt is open.
 list=Array.from(list);
 if(i!==-1&&list.some(isZip)){
  if(mode!=='combined')throw Error('사진 ZIP은 전신+얼굴에서 불러오세요.');
  if(list.length!==1)throw Error('사진 ZIP 한 개만 선택하세요.');
  return importZip(list[0]);
 }
 if(!await confirmUnsavedEdit())return;
 const next=mode==='combined'?assign(demo?[]:files,list,i,validate,i===-1):assignPortrait(demo?[]:files,list,i,validate);
 if(mode==='combined'&&demo)restoreShape('combined',null,true);
 if(mode==='face'&&demo)parkedBody=null;
 files=next;
 demo=false;dirty()
}
$('#folderInput').onchange=safe(e=>{try{if(mode==='combined')putFiles(-1,e.target.files)}finally{e.target.value=''}});
$('#picker').onchange=safe(()=>putFiles(slot,$('#picker').files));
function bindDrop(el,i){
 el.ondragover=e=>{e.preventDefault();if(!busy)el.classList.add('over')};
 el.ondragleave=()=>el.classList.remove('over');
 el.ondrop=safe(e=>{e.preventDefault();e.stopPropagation();el.classList.remove('over');return putFiles(i,e.dataTransfer.files)})
}
window.addEventListener('dragover',e=>e.preventDefault());
window.addEventListener('drop',safe(e=>{
 e.preventDefault();
 if(document.querySelector('dialog[open]')||$('.editing')||!e.dataTransfer)return;
 const list=e.dataTransfer.files;
 if(Array.from(list).some(isZip))return putFiles(0,list);
}));
function modal(title,content){
 layout.park();
 $('#dialogTitle').textContent=title;$('#dialogBody').innerHTML=content;drawIcons($('#dialogBody'));
 if(!$('#modal').open){
  $('#modal').showModal();
  const surface=$('#motionPrefs')?'settings':title===t('작업 기록')?'history':
    $('#reviewPanel')?'review':$('#destination')?'export':title===t('사용 가이드')?'guide':'dialog';
  enter($('#modal'),surface);
 }
 $('#modal').scrollTop=0
}
function studioDialog(title,content){
 modal(t(title),content);
 return bind($('#dialogBody'));
}
// Reopening Settings while detection or a native picker is active must
// reuse that request, not compete for the same local picker lock.
let pendingBlenderRequest=null;
function bindBlenderPrefs(){
 const status=$('#blenderStatus'),choose=$('#blenderChoose'),reset=$('#blenderReset');
 const messages={
  automatic:'Blender를 자동으로 찾았습니다.',
  environment:'TENSORA_BLENDER 환경 변수가 우선 적용됩니다.',
  selected:'직접 선택한 Blender를 사용합니다.',
  missing:'Blender를 찾지 못했습니다. Blender 4.5 이상의 blender.exe를 선택하세요.',
  invalid:'저장된 Blender 경로를 사용할 수 없습니다. 경로를 다시 확인하세요.',
  system:'운영체제의 Blender 설치 경로를 사용합니다.'
 };
 let message='',editable=false;
 const render=()=>{status.textContent=t(message)};
 async function change(action){
  choose.disabled=reset.disabled=true;
  message=action==='choose'?'Windows 선택 창에서 blender.exe를 선택하세요.':'Blender 경로를 확인하고 있습니다.';
  render();
  try{
   pendingBlenderRequest??=req('blender/'+action,{method:'POST',body:''})
    .then(response=>response.json())
    .finally(()=>{pendingBlenderRequest=null});
   const result=await pendingBlenderRequest;
   editable=result.editable;
   reset.hidden=!result.custom;
   choose.hidden=!editable;
   message=messages[result.mode]||messages.missing;
  }catch(err){message=err.message}
  finally{choose.disabled=reset.disabled=!editable;render()}
 }
 choose.onclick=()=>change('choose');
 reset.onclick=()=>change('reset');
 if(connState==='online')change('status');
 else{message='로컬 실행기 연결을 확인한 후 다시 열어 주세요.';render()}
 return render;
}
function mayLeaveSettings(){
 const panel=$('#developerPrefs');
 if(!panel)return true;
 if(panel.dataset.busy==='true')return false;
 if(panel.dataset.dirty!=='true')return true;
 if(!confirm('저장하지 않은 기능 설정을 버리고 닫을까요?'))return false;
 panel.dataset.dirty='false';return true;
}
function closeModal(){
 if(deletingHistory||!mayLeaveSettings())return false;
 $('#modal').close();return true;
}
$('#modal').addEventListener('cancel',e=>{if(deletingHistory||!mayLeaveSettings())e.preventDefault()});
function atlasReady(){
 const job=item;
 return layout.enabled('atlas')&&repairReady()&&sculpt.loaded&&job.mode==='body'&&
  /^[a-f0-9]{32}$/.test(job.id);
}
on('openAtlasV5',()=>{
 if(!atlasReady()||(!sculpt.atlasActive&&!canOpenSculptTool()))return;
 sculpt.toggleAtlas();
});
let exportingTopo=false;
on('topoExport',async()=>{
 const record=displayed();
 if(!allowRig()||exportingTopo||!lab.bustTopo()||mode!=='combined'||busy||checkingZip)return;
 if(!record?.combined||!record.auto||selected!=='model'||!/^[a-f0-9]{32}$/.test(record.id)){
  toast('전신+얼굴 자동 보정 완료 작업의 결과 메시를 선택하세요.');return;
 }
 const button=$('#topoExport');
 exportingTopo=true;button.disabled=true;
 try{
  const response=await req('bust-topology/'+record.id,{method:'POST',headers:{'X-Studio-Bust-Topology':'1'},body:''});
  if(response.headers.get('content-type')?.includes('application/json')){
   const result=await response.json();
   if(result.cancelled)return toast('저장을 취소했습니다.');
   return exportDialog(result,t('가슴 보강 GLB 저장'));
  }
  const file=await response.blob();
  if(!lab.bustTopo()||record.id!==displayed()?.id||selected!=='model')return;
  const a=document.createElement('a');a.href=URL.createObjectURL(file);
  a.download='TENSORA-'+record.id.slice(0,8)+'-topology-v4.glb';
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
 }catch(e){error(e)}finally{exportingTopo=false;button.disabled=false}
});
on('dismiss',closeModal);
$('#modal').onclose=()=>{if($('#modal').open)return;layout.park();clearURLs(modalUrls);$('#dialogBody').replaceChildren()};
$('#modal').onclick=e=>{if(e.target===$('#modal')){const b=e.target.getBoundingClientRect();if(e.clientX<b.x||e.clientX>b.right||e.clientY<b.y||e.clientY>b.bottom)closeModal()}};
function waiting(on){
 desk.enable(!on&&!!displayed());syncActions();
 $('#progress').hidden=$('#cancel').hidden=!on;$('#create').hidden=on;$('#modelTag').hidden=on;
 $('#cancel').disabled=false;$('#cancel').textContent=t(cancelLabel='생성 취소');inputs()
}
function stage(job){
 lastStage=job.message;$('#progressLabel').textContent=t(lastStage);$('#percent').textContent=job.progress+'%';$('progress').value=job.progress
}
async function poll(){
 clearTimeout(polling);
 if(!busy)return;
 const id=busy;
 try{
 const r=await (await req('jobs/'+id)).json();
 if(id!==busy)return;stage(r);
 if(r.status==='running'){polling=setTimeout(poll,750);return}
 busy='';waiting(false);const stamp=token;await sync();
 if(stamp!==token||busy)return;
 if(r.status==='done'){
  if(await show(r))toast(pendingEarTitle(r)||(r.autoEarSides?.length?t('뾰족귀 자동 복원 완료'):
   t('생성 완료 · {0}초',r.elapsed)+(r.reused?' · '+t('정면 피팅 재사용'):'')));
 }else{note('');toast(r.message,6500)}
 }catch(e){error(e);if(busy)polling=setTimeout(poll,4000)}
}
on('create',async()=>{
 const dual=mode==='combined';
 if(busy||(dual&&checkingZip)||mode==='body'||!files[0]||(dual&&!dirs.every((_,i)=>files[i])))return;
 const distance=$('#distanceInput');
 const cameraDistance=layout.enabled('cameraDistance');
 if(cameraDistance&&!distance.validity.valid){
  toast('촬영 거리는 20~1000cm 사이로 설정해 주세요.');
  distance.focus();
  return;
 }
 const manualFit=cameraDistance&&$('#fitMode').value==='manual';
 if(manualFit&&!$('#fitFov').reportValidity())return;
 if(layout.enabled('textureProjection')&&$('#textureMode').value==='project'){
  for(const id of ['textureDistanceValue','textureFovValue','textureVertical'])if(!$('#'+id).reportValidity())return;
 }
 const ids=dual?dirs.map((_,i)=>i).slice(1):faceDirs.slice(1);
 const slotIds=[0,...ids];
 const reuseJobs=new Set(slotIds.map(i=>files[i]?._reuse?.job).filter(Boolean));
 const sourceJob=reuseJobs.size===1?[...reuseJobs][0]:null;
 const reuseList=sourceJob?slotIds.map(i=>files[i]?._reuse?.job===sourceJob?files[i]._reuse.slot:''):null;
 const hasReuse=Boolean(reuseList&&reuseList.some(Boolean));
 const parts=[];
 if(!hasReuse||!reuseList[0])parts.push(files[0]);
 const headers={
  'Content-Type':'application/octet-stream',
  'X-Front-Size':hasReuse&&reuseList[0]?'0':String(files[0].size),
  'X-Studio-Mode':dual?'combined':'portrait','X-Studio-Auto':$('#autoCheck').checked?'1':'0',
  'X-Studio-Identity':$('#identityRange').value,'X-Studio-Ears':$('#earCheck').checked?'1':'0',
  'X-Studio-Profile':$('#profileSide').value,
  'X-Studio-Photo-Preset':String(photoMask()),
  'X-Studio-Skin-Gradient':String(photoMask()?skinGradient:0)
 };
 if(manualFit)headers['X-Studio-Fit-Fov']=String($('#fitFov').valueAsNumber);
 if(cameraDistance&&distance.valueAsNumber!==defaultCameraDistance(dual))headers['X-Studio-Distance']=String(distance.valueAsNumber);
 const earMode=lab.earMode();
 if(earMode)headers['X-Studio-Defer-Ears']=earMode;
 Object.assign(headers,lab.hairHeaders());
 if(hasReuse){
  headers['X-Studio-Source-Job']=sourceJob;
  headers['X-Studio-Reuse']=reuseList.join(',');
 }
 if(layout.enabled('textureProjection')){
  const action=$('#textureMode').value;
  if(dual&&action==='remove')headers['X-Studio-Texture-Projection']='remove';
  if(action==='project')headers['X-Studio-Texture-Projection']=$('#textureDistance').value+','+$('#textureFov').value;
 }
 if(dual){
  if($('#skinCheck').checked)headers['X-Studio-Skin-Fill']='1';
  headers['X-Studio-Head-Pitch']=$('#headPitch').value;
  headers['X-Studio-Head-Offset']=$('#headOffset').value;
  Object.assign(headers,lab.generationHeaders($('#autoCheck').checked));
 }
 headers['X-Studio-Views']=ids.map((i,idx)=>(hasReuse&&reuseList[idx+1])?'0':String(files[i]?.size||0)).join(',');
 for(let idx=0;idx<ids.length;idx++){
  const i=ids[idx];
  if(files[i]&&(!hasReuse||!reuseList[idx+1]))parts.push(files[i]);
 }
 let body=new Blob(parts);
 clearResult();busy='send';waiting(true);stage({message:'사진 전달 중',progress:1});$('#cancel').disabled=true;
 try{
 const r=await (await req('jobs',{method:'POST',body,headers})).json();busy=r.id;$('#cancel').disabled=false;stage(r);
 if(!item)note('메시 생성 중입니다. 이 창을 다시 열어도 작업은 계속됩니다.');
 poll()
 }catch(e){busy='';waiting(false);throw e}
});
on('cancel',async()=>{if(busy&&busy!=='send'){
 $('#cancel').disabled=true;$('#cancel').textContent=t(cancelLabel='중지하는 중');
 try{await req('jobs/'+busy+'/cancel',{method:'POST',body:''})}catch(e){$('#cancel').disabled=false;throw e}
}});
function historyBlocked(ids){
 if($('#regionDialog'))return '부분 보정을 닫은 뒤 다시 시도해 주세요.';
 if(busy||loadingHistory||desk.loading||checkingZip||exampleRead||sculpt.saving||savingLook||rigExporting||exportingTopo)
  return '진행 중인 작업이 끝나면 다시 시도해 주세요.';
 if(ids.has(item?.id)&&(sculpt.dirty||desk.dirty))return '현재 편집을 저장하거나 초기화한 뒤 삭제해 주세요.';
 const available=new Set(history.filter(r=>r.status!=='running').map(r=>r.id));
 if(!lab.historyDelete()||!ids.size||[...ids].some(id=>!available.has(id)))
  return '작업 기록이 변경되었습니다. 다시 열어 주세요.';
 return '';
}
function forgetHistory(ids){
 wardrobe.forget(ids);hairAtelier.forget(ids);
 // Keep independent in-memory photo edits, but never request a deleted PNG
 // from the server, including when a parked set is brought back later.
 for(const list of [files,parkedBody?.files||[]]){
  for(const file of list)if(ids.has(file?._reuse?.job))delete file._reuse;
 }
 if(ids.has(item?.id)){
  if(mode==='body')blank('combined');
  else{clearResult();inputs()}
 }
 ++historyEpoch;
 history=history.filter(r=>!ids.has(r.id));
 updateHistoryCount();
}
function historyControls(rows){
 const list=$('#historyList'),confirm=$('#historyConfirm'),issue=$('#historyIssue');
 const every=$('#historyAll'),remove=$('#historyRemove'),submit=$('#historySubmit'),cancel=$('#historyCancel');
 const selected=new Set(),checks=new Map(),labels=new Map();
 const update=()=>{
  every.disabled=!checks.size;
  every.checked=!!checks.size&&selected.size===checks.size;
  every.indeterminate=selected.size>0&&!every.checked;
  remove.disabled=!selected.size;
  remove.textContent=t('선택 삭제 ({0})',fmt(selected.size));
 };
 every.onchange=()=>{
  for(const [id,box] of checks){
   box.checked=every.checked;
   if(box.checked)selected.add(id);else selected.delete(id);
  }
  update();
 };
 remove.onclick=()=>ask(new Set(selected),remove);
 function ask(ids,trigger){
  if(deletingHistory||!list.isConnected||!confirm.hidden)return;
  const blocked=historyBlocked(ids);
  issue.textContent=t(blocked);
  if(blocked){$('#modal').scrollTop=0;return}
  const targets=$('#historyTargets');
  targets.replaceChildren();
  for(const id of ids){
   const line=document.createElement('li'),key=document.createElement('code');
   key.textContent=id;
   line.append(labels.get(id),key);targets.append(line);
  }
  $('#dialogTitle').textContent=t('정말 삭제하시겠습니까?');
  $('#historyTotal').textContent=t('선택한 작업 {0}개를 이 PC의 복구 폴더로 옮깁니다.',fmt(ids.size));
  $('#historyActive').hidden=!ids.has(item?.id);
  list.hidden=true;confirm.hidden=false;$('#modal').scrollTop=0;cancel.focus();
  cancel.onclick=()=>{
   if(deletingHistory)return;
   issue.textContent='';confirm.hidden=true;list.hidden=false;
   $('#dialogTitle').textContent=t('작업 기록');trigger.focus();
  };
  submit.onclick=async()=>{
   if(deletingHistory||!confirm.isConnected||confirm.hidden||!$('#modal').open)return;
   const blocked=historyBlocked(ids);
   if(blocked){issue.textContent=t(blocked);return}
   deletingHistory=submit.disabled=cancel.disabled=$('#dismiss').disabled=true;
   issue.textContent=t('작업을 옮기는 중…');
   try{
    const response=await req('history/delete',{method:'POST',headers:{
     'Content-Type':'application/json','X-Studio-History-Delete':'1'
    },body:JSON.stringify([...ids])});
    const result=await response.json();
    if(result.deleted?.length!==ids.size||result.deleted.some(id=>!ids.has(id)))throw Error('작업 기록이 변경되었습니다. 다시 열어 주세요.');
    forgetHistory(ids);
    renderHistory(t('작업 {0}개를 복구 폴더로 옮겼습니다.',fmt(ids.size)));
   }catch(e){
    // A lost response can follow a committed move. Reconcile without retrying the POST.
    try{
     await sync();
     const missing=new Set([...ids].filter(id=>!history.some(r=>r.id===id)));
     if(missing.size){forgetHistory(missing);renderHistory(t('작업 기록이 변경되었습니다. 다시 열어 주세요.'));return}
    }catch{}
    issue.textContent=t(e.message);
   }finally{
    deletingHistory=submit.disabled=cancel.disabled=$('#dismiss').disabled=false;
    if(cancel.isConnected)cancel.focus();
   }
  };
 }
 return (r,b,when,status)=>{
  const row=document.createElement('div'),box=document.createElement('input'),del=document.createElement('button');
  row.className='historyRow';
  const label=[when,t(r.combined?'전신+얼굴':titles[r.mode]),r.editInfo?revisionName(r):'',status].filter(Boolean).join(' · ');
  labels.set(r.id,label);
  const short=r.id.slice(0,8),title=label+' · '+short;
  box.type='checkbox';box.setAttribute('aria-label',t('{0} 선택',title));
  del.type='button';del.className='historyDelete';del.textContent=t('삭제');
  del.setAttribute('aria-label',t('{0} 삭제',title));
  box.disabled=del.disabled=!!busy||r.status==='running';
  if(!box.disabled)checks.set(r.id,box);
  box.onchange=()=>{if(box.checked)selected.add(r.id);else selected.delete(r.id);update()};
  del.onclick=()=>ask(new Set([r.id]),del);
  row.append(box,b,del);
  if(r===rows.at(-1))update();
  return row;
 };
}
const historyActions=`
 <div id="historyToolbar">
  <label><input type="checkbox" id="historyAll">전체 선택</label>
  <button type="button" class="historyDelete" id="historyRemove" disabled></button>
 </div>`;
const historyConfirmation=`
 <section id="historyConfirm" hidden>
  <strong id="historyTotal"></strong>
  <p class="sub" id="historyActive">현재 모델을 닫습니다. 입력 사진과 별도로 내보낸 파일은 유지됩니다.</p>
  <ol id="historyTargets"></ol>
  <div class="actionRow">
   <button type="button" class="cancelDim" id="historyCancel">취소</button>
   <button type="button" class="historyDelete" id="historySubmit">삭제</button>
  </div>
 </section>`;
on('past',async()=>{
 if($('#regionDialog'))return toast('부분 보정을 닫은 뒤 다시 시도해 주세요.');
 if(deletingHistory||sculpt.saving)return;
 await sync();
 if($('#regionDialog')||deletingHistory||sculpt.saving||$('#modal').open)return;
 renderHistory();
});
function renderHistory(message=''){
 clearURLs(modalUrls);
 const enabled=lab.historyDelete()&&history.length>0;
 const intro=history.length?'<p class="sub">이 PC에 저장된 작업입니다. 항목을 선택하면 입력 사진과 설정을 불러옵니다.</p>':'<p class="sub">아직 작업이 없습니다. 메시를 생성하면 이곳에 기록됩니다.</p>';
 studioDialog('작업 기록',`<p id="historyIssue" role="status"></p>
  <div id="historyList">${intro}${enabled?historyActions:history.length&&layout.enabled('historyDelete')&&layout.experimental('historyDelete')?'<button type="button" class="quiet" id="historyEnable">삭제 기능 켜기</button>':''}<div id="records"></div></div>
  ${enabled?historyConfirmation:''}`);
 layout.inHistory();
 const historySwitch=$('#historyList #lab-historyDelete');
 if(historySwitch)historySwitch.closest('.feature-slot').onchange=()=>renderHistory();
 $('#historyIssue').textContent=message;
 const enable=$('#historyEnable');
 if(enable)enable.onclick=()=>{
  lab.enableHistoryDelete();
  renderHistory();
  $('#historyAll')?.focus();
 };
 const wrap=enabled?historyControls(history):null;
 for(const r of history){
  const b=document.createElement('button');b.className='historyLine';b.disabled=!!busy;
  const when=new Date(r.created*1000).toLocaleString(current(),{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
  const used=r.stats?.profileUsed;
  const sides=r.stats?.profileSides;
  let sideNotes='';
  if(sides&&typeof sides==='object'){
   const parts=[];
   for(const [s,lbl] of [['2','sideLeft'],['6','sideRight']]){
    const info=sides[s];
    if(info&&!info.used&&info.reason)parts.push(R(lbl)+': '+R('sideReason_'+info.reason));
   }
   if(parts.length)sideNotes=' ('+parts.join(' · ')+')';
  }
  const profile=t(used===0?'측면 보정 생략':r.profileSide==='auto'&&used===2?'자동 · 좌측 02':r.profileSide==='auto'&&used===6?'자동 · 우측 06':r.profileSide==='2'?'좌측 02':r.profileSide==='6'?'우측 06':r.profileSide==='auto'?'자동(한쪽만)':'이전 방식 · 재생성 시 자동')+sideNotes;
  const shape=((r.combined||r.portrait)?'<small>'+t('얼굴 형상')+' '+Number(r.identity??0)+'% · '+t('귀 정밀 보정')+' '+t(r.earDetail?'켬':'끔')+'<br>'+t('형상 기준 측면')+' · '+profile+'</small>':'');
  const views=r.combined?'':' · '+(r.views?.length?t('{0}방향',1+r.views.length):t(r.side?'정면과 옆면':'정면'));
  const name=(r.editInfo?revisionName(r)+' · ':'')+t(r.combined?'전신 8 + 얼굴 4':titles[r.mode])+views+(r.auto?' · '+t('자동 보정'):'')+(r.skinFill?' · '+t('피부 채우기'):'');
  const status=t(({done:'완료',failed:'실패',running:'생성 중',cancelled:'취소됨'})[r.status]);
  b.innerHTML='<img alt=""><div>'+name+limbInfo(r)+(r.photoPreset?' · '+t('프리셋 텍스처')+(r.skinGradient?' · '+t('피부 그라데이션')+' '+Number(r.skinGradient)+'%':''):'')+shape+'<small>'+when+'  ·  '+status+'</small></div><i data-i="ChevronRight"></i>';
  if(enabled)b.querySelector('div>small:last-child').append(' · '+r.id.slice(0,8));
  if(r.autoEars||r.pendingEars?.length||r.editInfo?.projectedEars?.length){
   const ear=document.createElement('small');
   ear.textContent=pendingEarTitle(r)||(r.autoEarSides?.length?t('뾰족귀 자동 복원 완료'):
    r.autoEars?t('뾰족귀 자동 복원 · 대상 없음'):t('귀 텍스처 적용 완료'));
   b.querySelector('div').append(ear);
  }
  lab.annotate(b.querySelector('div'),r.id,r.chestLab,r.humanDelight,r.photoDepth,r.localChest,r.photoCurves,r.bustSix);
  if(r.atlasPrefit){
   const badge=document.createElement('small');
   badge.textContent=t(r.atlasPrefit.moved?'체형 조형 · 텍스처 전 맞춤':'체형 조형 · 원래 형상 유지');
   b.querySelector('div').append(badge);
  }
  lab.annotateHair(b.querySelector('div'),r.hairV10);
  drawIcons(b);b.onclick=safe(async()=>{
   if(busy||deletingHistory||sculpt.saving||$('#regionDialog'))return;
   closeModal();if(!await confirmUnsavedEdit()||$('#regionDialog'))return;await loadRecord(r);
  });
  $('#records').append(wrap?wrap(r,b,when,status):b);
  get(r.id,'front.png').then(res=>res.blob()).then(blob=>{if(b.isConnected)b.querySelector('img').src=photo(blob,modalUrls)}).catch(()=>{});
 }
}
const makerLinks=`<p class="sub studioCredit">TENSORA 3D Studio는 Google과 제휴 관계가 없는 비공식 도구입니다.</p>
<p class="studioRepo"><b>제작 및 개발</b><span data-no-i18n>CHIEFLEE</span></p>
<p class="studioRepo"><b>기여 개발자</b><a href="https://github.com/JS190-prog" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" data-no-i18n>JS190-prog</a><span>얼굴 형상 복원 및 텍스처 품질 개선</span></p>
<p class="studioRepo"><b>GitHub</b><a href="https://github.com/DOGMA-Js/tensora-3d-studio" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">github.com/DOGMA-Js/tensora-3d-studio</a></p>
<p class="studioSupport"><b>후원하기</b><a href="https://buymeacoffee.com/dogmajs" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">Buy Me a Coffee <span aria-hidden="true">↗</span></a></p>`;
on('help',()=>{studioDialog('사용 가이드',`
<h3>얼굴 · 1~4장</h3>
<p class="sub">한 사람의 얼굴이 선명하게 나온 정면 00이 필요합니다. 좌측 02, 후면 04, 우측 06은 있는 사진만 추가하세요. 파일 이름 앞에 00·02·04·06을 붙이면 한 번에 선택할 수 있습니다. 이전 8방향 작업을 다시 생성할 때도 이 네 방향만 사용하며 원본은 작업 기록에 남습니다.</p>
<h3>전신+얼굴 · 12장</h3>
<p class="sub">같은 사람의 전신 T자세 8장과 얼굴 근접 4장을 넣습니다. Body에는 00~07, Head에는 00·02·04·06을 넣고 두 폴더가 든 ZIP을 그대로 불러오세요. 상위 폴더를 선택해도 됩니다. 팔을 수평으로 펴고 발을 살짝 벌려 양손과 발끝까지 나오게 촬영하세요. 전신 사선은 가려진 형상만 보완하고 색상에 사용하지 않습니다. 이전 전신 단독 기록은 열람·리깅·내보내기가 가능합니다.</p>
<h3>얼굴 형상 반영률</h3>
<p class="sub">0%는 기본 얼굴을 유지합니다. 100%는 사진에서 추정한 얼굴 형상을 최대한 반영합니다. 전신+얼굴에서는 T자 기본 얼굴을 바탕으로 전신 비율에 맞춥니다. 가려진 부분은 추정하며 사진과 완전히 같아지지는 않습니다.</p>
<p class="sub">얼굴에서 자동 보정을 끄면 같은 텍스처로 기본 두상(형상 0%, 귀 보정 전)과 반영 결과를 비교합니다. 자동 보정을 켜면 자동 보정 직전과 이후를 비교합니다.</p>
<h3>형상 기준 측면</h3>
<p class="sub">정면과 한쪽 옆모습으로 좌우 형상을 대칭으로 맞춥니다. 자동은 추적이 더 안정적인 쪽을 고릅니다. 직접 고르려면 코가 화면 왼쪽을 향하는 좌측 02 또는 오른쪽을 향하는 우측 06을 넣으세요. 선택한 측면에서 추적이 어려우면 정면을 중심으로 맞춥니다. 좌우 텍스처에는 각 방향 사진을 사용합니다.</p>
<h3>귀 정밀 보정</h3>
<p class="sub">좌측 02와 우측 06이 모두 있으면 얼굴 형상 반영률이 0%여도 귀를 따로 보정할 수 있습니다. 기준 측면의 귀 굴곡은 양쪽에 대칭으로 반영하고, 고해상도 귀 텍스처에는 각각의 측면 사진을 사용합니다.</p>
<h3>사진과 출력</h3>
<p class="sub">JPG · PNG · WebP, 각 16MB와 2,600만 화소 이하, 한 변 192~10,000px을 지원합니다. GLB는 텍스처를, OBJ는 형상을 담습니다. 관절과 표정까지 보존하려면 리깅 GLB를 선택하세요. 머리카락과 의상은 별도 메시로 분리되지 않으며 보이지 않는 부분과 실제 치수는 추정합니다.</p>
<h3>리깅 GLB · 정밀 법선</h3><p class="sub">표정 변형의 법선 데이터를 함께 저장합니다. 지원하는 뷰어에서 조명 표현을 보완하지만 파일이 커지고 저장 시간이 늘어납니다. Blender는 가져오기 방식에 따라 법선 변형을 다르게 처리할 수 있습니다.</p><h3>부위 · 리깅</h3>
<p class="sub">모델을 클릭하거나 부위 목록에서 선택해 확대하고, 관절을 돌리거나 표정과 형태 키를 조절합니다. 선택만 보기는 화면에만 적용됩니다. 모델을 바꾸기 전 리깅 GLB로 저장하세요.</p>
<h3>3D 보기</h3>
<p class="sub">상단의 달·해 버튼으로 화면 모드를 전환합니다. 이 브라우저에 선택이 저장되며 모델의 조명과 내보내기에는 영향을 주지 않습니다.</p>
<p class="sub">드래그로 회전하고 휠이나 두 손가락으로 확대합니다. F 키로 화면을 맞춥니다. 생성 후 다른 사진을 넣어도 기존 결과는 작업 기록에 남습니다.</p>
${promotedExamples()}${makerLinks}`);setupExamples($("#dialogBody"))});
on('conn',()=>{
 const statusNote=connState==='stale'
  ? '<p class="sub" id="connHint">이 창의 로컬 연결 인증이 만료되었습니다. 미저장 변경을 보존하고 시작 파일로 새 창을 열어 주세요.</p>'
  : connState==='offline'
  ? '<p class="sub" id="connHint">로컬 실행기와 일시적으로 통신하지 못했습니다. 실행기가 켜져 있다면 연결을 다시 확인하세요.</p>'
  : '';
 const recoveryBtn=connState==='stale'
  ? '<button class="primary" id="retryConn">연결 다시 확인</button>'
  : connState==='offline'
  ? '<button class="primary" id="retryConn">연결 다시 확인</button>'
  : '';
 const render=studioDialog('설정',`
  ${settingsHeader(layout.editor)}<section id="generalPrefs">
  <div class="languageChoice"><label for="language"><i data-i="Globe"></i>언어</label>
   <select id="language" data-no-i18n>
    <option lang="ko" value="ko">한국어</option>
    <option lang="en" value="en">English</option>
    <option lang="ja" value="ja">日本語</option>
    <option lang="zh-CN" value="zh-CN">简体中文</option>
   </select>
  </div>
  <p class="sub" id="langNotice" role="status">선택한 언어는 이 브라우저에 저장됩니다.</p>
  ${rigPanel()}
  <section id="blenderPrefs" aria-labelledby="blenderTitle">
   <div class="between"><strong id="blenderTitle">내보내기 실행 파일</strong></div>
   <p class="sub" id="blenderStatus" role="status" data-no-i18n></p>
   <div class="actionRow">
    <button class="cancelDim" type="button" id="blenderChoose" disabled>실행 파일 선택</button>
    <button class="cancelDim" type="button" id="blenderReset" hidden>자동 탐색으로 복원</button>
   </div>
  </section>
  <h3><span>로컬 실행기</span></h3>
  ${statusNote}
  <p class="sub">사진과 결과는 이 컴퓨터에 보관됩니다. 창을 닫거나 절전 상태가 되어도 실행기는 유지됩니다. 사용을 마치면 실행기 종료를 누르세요.</p>
  <div class="actionRow" style="justify-content:flex-start"><button class="cancelDim" id="checkUpdate">업데이트 확인</button><span class="sub" id="updateStatus" role="status"></span></div>
  <div id="updateBox" hidden></div>
  ${makerLinks}</section>
  ${settingsPanel()}<div id="labSlot"></div>
  ${layout.editor?'<section id="developerPrefs" aria-labelledby="developerChoice" hidden data-no-i18n></section>':''}
  <div class="actionRow"><button class="cancelDim" id="end"><i data-i="Power"></i>실행기 종료</button>${recoveryBtn}<button class="${recoveryBtn?'cancelDim':'primary'}" id="done">확인</button></div>`);
 layout.settings();
 attachSettings();
 lab.attach();
 if(layout.editor){
  const host=$('#developerPrefs');
  $('#developerChoice').addEventListener('click',async()=>{
   if(host.childElementCount||host.dataset.loading)return;
   host.dataset.loading='1';host.textContent='기능 목록을 불러오는 중…';
   try{
    const {mountManager}=await import('/developer/feature-manager.js');
    if(host.isConnected)await mountManager(host,req,layout.revision);
   }catch(e){host.textContent=e.message||'기능 관리 화면을 열 수 없습니다.'}
   finally{delete host.dataset.loading}
  });
 }
 const refreshBlenderLabel=bindBlenderPrefs();
 const select=$('#language');
 select.value=current();
 select.onchange=()=>{
  const saved=setLanguage(select.value);
  $('#dialogTitle').textContent=t('설정');render();refreshBlenderLabel();
  $('#langNotice').textContent=t(saved?'선택한 언어는 이 브라우저에 저장됩니다.':'이 브라우저에서는 언어를 저장할 수 없습니다.');
 };
 on('done',closeModal);
 $('#checkUpdate').disabled=connState!=='online';
 on('checkUpdate',async()=>{
  const btn=$('#checkUpdate'),status=$('#updateStatus'),box=$('#updateBox');
  btn.disabled=true;
  status.textContent=t('업데이트 확인 중…');
  box.hidden=true;box.replaceChildren();
  try{
   const info=await (await req('update/check',{method:'POST',body:''})).json();
   const cur=info.current_version||appVersion;
   if(info.status==='up_to_date'){
    status.textContent=t('최신 버전입니다 (v{0}).',cur);
   }else if(info.status==='no_release'){
    status.textContent=t('현재 v{0}을(를) 사용 중입니다. 게시된 GitHub 릴리스가 아직 없습니다.',cur);
   }else if(info.status==='update_available'){
    status.textContent=t('새 버전 v{0}가 있습니다.',info.latest_version||info.latest_tag||'');
    if(info.notes){
     const p=document.createElement('p');
     p.className='sub';
     p.textContent=info.notes;
     box.append(p);
    }
    const row=document.createElement('div');
    row.className='actionRow';
    if(info.release_url&&info.release_url.startsWith('https://')){
     const a=document.createElement('a');
     a.href=info.release_url;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';
     a.className='cancelDim';a.textContent=t('릴리스 보기 ↗');
     row.append(a);
    }
    if(info.can_apply){
     const applyBtn=document.createElement('button');
     applyBtn.className='primary';applyBtn.id='applyUpdate';applyBtn.disabled=!!busy;
     applyBtn.textContent=t('지금 업데이트 후 재시작');
     applyBtn.onclick=safe(async()=>{
      if(desk?.dirty&&!confirm(t('저장하지 않은 포즈·표정 변경이 있습니다. 무시하고 업데이트를 진행할까요?')))return;
      applyBtn.disabled=true;
      status.textContent=t('업데이트를 적용하고 스튜디오를 다시 여는 중입니다…');
      await req('update/apply',{method:'POST',body:''});
      userExited=true;closeModal();offline();$('#create').disabled=true;
      note('업데이트를 적용하고 스튜디오를 다시 여는 중입니다…');
     });
     row.append(applyBtn);
    }
    if(row.childNodes.length){box.append(row);box.hidden=false;}
   }else{
    status.textContent=t('업데이트를 확인하지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.');
   }
  }finally{
   if(btn.isConnected)btn.disabled=connState!=='online';
  }
 });
 if($('#retryConn'))on('retryConn',async()=>{
  const ok=await probeConnection();
  if(ok){toast('로컬 실행기에 다시 연결됐습니다.');closeModal();}
  else toast(connState==='stale'?'이 창의 로컬 연결 인증이 만료되었습니다. 미저장 변경을 보존하고 시작 파일로 새 창을 열어 주세요.':'로컬 실행기 연결을 확인한 후 다시 열어 주세요.',5000);
 });
 $('#end').disabled=!!busy||sculpt.dirty||!!$('#regionDialog')||connState!=='online';
 on('end',async()=>{if(!mayLeaveSettings())return;await req('exit',{method:'POST',body:''});userExited=true;closeModal();offline();$('#create').disabled=true;note('실행기를 종료했습니다. 시작 파일로 다시 열어 주세요.')})
});
on('studio',()=>{if(focused)$('#expand').click();else{resetView();enter($('#canvas'),'workspace','scene')}});
all('[data-look]').forEach(b=>b.onclick=()=>{look=b.dataset.look;viewer?.setMode(look);enter($('#canvas'),'look','scene');showRelief();activate('[data-look]','look',look)});
all('[data-view]').forEach(b=>b.onclick=()=>{viewer?.toggleSpin(false);viewer?.view(b.dataset.view);activate('[data-view]','view',b.dataset.view)});
all('[data-compare]').forEach(b=>b.onclick=safe(()=>{if(b.dataset.compare!==selected&&item)return show(item,b.dataset.compare,true)}));
$('#canvas').onpointerdown=()=>activate('[data-view]','view','none');
on('fit',()=>{resetView();enter($('#canvas'),'view','scene')});on('scale',resetView);on('plus',()=>viewer?.zoom(1.2));on('minus',()=>viewer?.zoom(1/1.2));on('spin',()=>{viewer?.toggleSpin(!spin);activate('[data-view]','view','none')});
on('expand',()=>{focused=!focused;document.body.classList.toggle('wide',focused);enter($('#canvas'),'workspace','scene');$('#expand i').innerHTML=icon(focused?'Minimize2':'Maximize2');$('#expand').title=t(focused?'작업실로 돌아가기':'화면 넓히기')});
function menu(on){$('#downloads').hidden=!on;$('#save').setAttribute('aria-expanded',String(on))}
function canCharacter(){
 return !!viewer&&item?.status==='done'&&allowRig()&&!sculpt.active&&!switchingModel&&!busy&&!checkingZip&&
  !desk.loading&&!desk.loadingChannels&&!savingLook&&!rigExporting&&!wardrobe.loading;
}
async function characterSave(){
 if(!canCharacter())return;
 menu(false);
 const record=item,variant=selected,current=viewer,pose=desk.snapshot();
 const selection=bodyMotion.exportSelection();
 const rigName=record.mode==='face'?t('얼굴 리그'):lab.adaptiveRig()?t('체형 맞춤 리그'):t('기본 리그');
 rigExporting=true;syncActions();
 const done=()=>{rigExporting=false;syncActions()};
 try{
  await exportCharacter({req,record,variant,viewer:current,pose,selected:selection,rigName,
   valid:()=>record===item&&variant===selected&&current===viewer,done});
 }catch(error){done();throw error}
}
on('characterExport',characterSave);
$('#bodyMotionPane').addEventListener('click',safe(e=>{if(e.target.closest('#bmExport'))return characterSave()}));
on('save',()=>bodyMotion.active?characterSave():menu(!!displayed()&&$('#downloads').hidden));
document.addEventListener('click',e=>{if(!e.target.closest('#save,#downloads'))menu(false)});
document.addEventListener('keydown',e=>{if(document.querySelector('dialog[open]'))return;if(e.key==='Escape'){if(!$('#shadowPanel').hidden){shadowPanel(false);$('#shadowOptions').focus();return}if(!$('#downloads').hidden)menu(false);else if(focused)$('#expand').click()}if(!e.target.matches('input,textarea,select')&&e.key.toLowerCase()==='f'&&!e.ctrlKey&&!e.metaKey)resetView()});
const desk=rigDesk({req,viewport,safe,allowRig,rigTools:lab.rigTools,setRigDirect:lab.setRigDirect,stableLoading:()=>lab.stableRigLoading(),bodyRig:()=>item?.mode==='body',
 progress:note,refresh:syncActions,onChange:()=>{++token;syncActions()},onFailure:clearResult});
const bodyMotion=motionDesk({req,desk,viewport,refresh:()=>{syncActions();reviewTools?.update()}});
// Revisions get fresh job IDs. Transfer exactly the hair applied when saving.
async function openEditedCopy(copy){
 return hairAtelier.followEdit(copy,async next=>{
  await sync();demo=false;await loadRecord(next);
 });
}
const sculpt=sculptDesk({
 req,viewport,icon,photoFitEnabled:lab.photoFit,
 atlasSaved:safe(async copy=>{
  sculpt.close();await openEditedCopy(copy);
  if(item?.id===copy.id)toast('체형 조형 사본을 저장했습니다.');
 }),
 onFrame:()=>activate('[data-view]','view','front'),
 onChange:()=>{syncActions();showRelief();reviewTools?.update()},
 saved:safe(async copy=>{
  demo=false;
  const shown=await hairAtelier.followEdit(copy,next=>show(next,'model',true));
  await sync();
  if(shown){inputs();toast(pendingEarTitle(copy)||(copy.editInfo?.projectedEars?.length?t('귀 텍스처 적용 완료'):photoFitted(copy)?'사진에 맞춘 모델을 작업 기록에 저장했습니다.':'조형 결과를 작업 기록에 저장했습니다.'))}
 })
});
function repairReady(){
 return sculpt.active&&!sculpt.saving&&!$('#regionDialog')&&item?.status==='done'&&!busy&&selected==='model'&&!checkingZip&&!savingLook&&
  /^[a-f0-9]{32}$/.test(item.id);
}
function canOpenSculptTool(){
 if(!sculpt.dirty)return true;
 toast('먼저 조형 결과를 저장하거나 초기화하세요.');
 return false;
}
async function openSurfaceTool(tool){
 if(!layout.enabled(tool==='limbs'?'limbs':'humanDelight'))return;
 if(!repairReady()||!item.combined||!canOpenSculptTool())return;
 viewport().toggleSpin(false);
 await openFinish(item,tool,{req,createViewport,done:safe(async copy=>{
  sculpt.close();await openEditedCopy(copy);
  if(item?.id===copy.id)toast('보정 사본을 작업 기록에 저장했습니다.');
 })});
}
on('openLimbs',()=>openSurfaceTool('limbs'));
on('openDelight',()=>openSurfaceTool('delight'));
on('openRepair',async()=>{
 if(!layout.enabled('region'))return;
 const current=item;
 if(!sculpt.loaded||!repairReady()||!canOpenSculptTool())return;
 const restoreSpin=spin;
 if(restoreSpin)viewport().toggleSpin(false);
 await openRepair(current,req,async copy=>{
  await openEditedCopy(copy);
  if(item?.id===copy.id)toast(t('부분 텍스처를 사본으로 저장했습니다.'));
 },()=>{if(restoreSpin&&current===item)viewport().toggleSpin(true);syncActions()},lab.continuousRegionPaint());
});
async function launchFit(headOnly=false){
 if(!leaveRepair())return;
 if(sculpt.active){sculpt.openGuide();return}
 const target=displayed();
 if(!target||selected!=='model'||savingLook||checkingZip){toast('결과 메시로 전환한 뒤 조형하세요.');return}
 if(!await confirmUnsavedEdit()||displayed()!==target)return;
 ++token;desk.close();desk.enable(true);
 await sculpt.open(target,headOnly?'head':undefined);
 if(item===target&&sculpt.active)sculpt.openGuide();
}
on('fitTracedEars',()=>launchFit(true));
on('fitHeldEars',async()=>{
 const target=displayed();
 if(!target?.pendingEars?.length||selected!=='model'||!await confirmUnsavedEdit()||displayed()!==target)return;
 ++token;desk.close();desk.enable(true);
 await sculpt.open(target,'head');
 if(item===target&&sculpt.active)sculpt.openGuide();
});
on('sculptTab',async()=>{
 const area=$('#sculptTab').dataset.requestArea;
 if(sculpt.active){
  if(area&&!sculpt.saving)sculpt.selectArea(area);
  return;
 }
 if(!displayed()||selected!=='model'||(area==='body'&&item.mode!=='body'))return;
 const target=item;
 if(!await confirmUnsavedEdit()||displayed()!==target)return;
 ++token;desk.close();desk.enable(true);await sculpt.open(target,area);
});
$('#workTabs').addEventListener('click',e=>{
 if(e.target.closest('#meshTab,#rigToggle,#bodyMotionTab,#sculptTab')&&!leaveRepair()){
  e.preventDefault();e.stopImmediatePropagation();return;
 }
 if(sculpt.active&&e.target.closest('#meshTab,#rigToggle,#bodyMotionTab')&&!sculpt.leave())e.stopImmediatePropagation();
 if(bodyMotion.active&&e.target.closest('#meshTab,#rigToggle,#sculptTab'))bodyMotion.close();
},true);
const rigURL=()=>'rig/'+item.id+'/'+selected+'/';
async function openMotions(){
 if(!allowRig()||!displayed()||selected!=='model'||item.mode!=='body'||savingLook)return;
 ++token;
 activate('[data-view]','view','three');
 await bodyMotion.open(rigURL());
}
on('bodyMotionTab',openMotions);
on('rigToggle',()=>{
 if(!item&&mode==='combined'&&!busy&&!checkingZip)return desk.options();
 if(displayed())return desk.open(rigURL());
});
on('nativeA12Open',()=>{
 if(!$('#nativeA12Open').hidden)openNativeA12(req,item.id,t,{
  refit:refitActive(),contour:pecValue(item.id),
  reference:layout.items.has('nativeA12F')&&layout.enabled('nativeA12F')
 });
});
on('rigSave',()=>{if(desk.attached&&canExport('rig'))$('[data-export=rig]').click()});
function exportDialog(result,label,reveal){
 studioDialog('내보내기 완료','<p class="sub" id="signed"></p><div class="code" id="destination"></div><div class="actionRow"><button id="openFolder" class="cancelDim"><i data-i="FolderOpen"></i>폴더 열기</button><button id="ok" class="primary">확인</button></div>');
 $('#signed').textContent=label;
 $('#destination').textContent=result.path;
 if(result.bundle?.file){
  const zip=document.createElement('div');
  zip.textContent='ZIP · '+result.bundle.file;
  $('#destination').append(zip);
 }
 on('openFolder',result.folderTicket?()=>req('export-folder/'+result.folderTicket,{method:'POST',body:''}):reveal);
 on('ok',closeModal);
}
function revealLook(result){
 return req('reveal-look/'+result.file,{method:'POST'});
}
on('lookKit',async()=>{
 menu(false);
 const result=await (await req('studio-look/kit',{method:'POST'})).json();
 exportDialog(result,t('기존 GLB용 재질 도구 · ZIP'),()=>revealLook(result));
});
all('[data-export]').forEach(b=>b.onclick=safe(async()=>{
 const ext=b.dataset.export;
 if(!canExport(ext))return;
 menu(false);const target=item,stamp=token;
 const variant=ext==='glb'&&selected==='base'&&target.compare?'base':ext;
 const blend=ext==='blend',normalMorphs=ext==='rig-normal',rig=ext==='rig'||normalMorphs||blend||!!desk.motion,path=rig?rigURL():null;
 const objBundle=rig&&ext==='obj';
 const options={method:'POST',body:rig?desk.state(objBundle):'',headers:rig?{'Content-Type':'application/json'}:{}};
 if(normalMorphs)options.body=JSON.stringify({...JSON.parse(options.body||'{}'),normalMorphs:true});
 const longExport=blend||normalMorphs;
 const exportMessage=blend?'Blender에서 조형실 재질과 리깅을 저장하고 있습니다…':'정밀 법선과 블렌드셰이프를 계산하고 저장하고 있습니다…';
 if(blend)options.headers['X-Studio-Relief']=String(reliefLevel);
 if(longExport){
  savingLook=true;syncActions();
  toast(exportMessage,300000);
 }else if(rig)toast('리깅과 블렌드셰이프를 저장하고 있습니다…',3200);
 let result;
 try{
  if(rig){rigExporting=true;lab.refreshRigLock()}
  result=await (await req(rig?path+(blend?'blend':'export'):'export/'+target.id+'/'+variant,options)).json();
 }finally{
  if(rig){rigExporting=false;lab.refreshRigLock()}
  if(longExport){
   savingLook=false;syncActions();
   if(lastToast===exportMessage)$('#toast').hidden=true;
  }
 }
 if(result.cancelled){toast('저장을 취소했습니다.');return}
 if(stamp!==token||displayed()!==target)return;
 if(rig){
  saveRigState(target.id,selected).catch(()=>{});
  desk.markSaved();lab.refreshRigLock();
  $('#toast').hidden=true;
 }
 const label=(blend?t('재질과 리깅 저장'):normalMorphs?t('리깅 GLB · 정밀 법선'):rig?t('리깅 GLB'):ext.toUpperCase())+' · '+(result.bytes/1048576).toFixed(2)+' MB · '+t(rig?'관절과 블렌드셰이프 포함':ext==='glb'?'재질과 텍스처 포함':'형상만 저장')+(target.compare?' · '+resultLabel(target,rig?path.includes('/base/'):variant==='base'):'');
 const motion=rig&&options.body&&JSON.parse(options.body).motion;
 const detail=motion?' · '+$('#rigMotion').querySelector('[value="'+motion+'"]').text:'';
 const description=objBundle?t('원본 OBJ + 모션 GLB · ZIP')+' · '+(result.bundle.bytes/1048576).toFixed(2)+' MB':label;
 const reveal=async()=>{
  if(blend)return revealLook(result);
  if(!normalMorphs)return req(rig?path+'reveal':'reveal/'+target.id+'/'+variant,options);
  const message='저장된 정밀 법선 GLB와 ZIP을 확인하고 있습니다…';
  toast(message,300000);
  try{return await req(path+'reveal',options)}
  finally{if(lastToast===message)$('#toast').hidden=true}
 };
 exportDialog(objBundle?result.bundle:result,description+detail,reveal);
}));
async function start(){
 bindPhotoPrefs();
 $('#rigPane').insertAdjacentHTML('afterbegin',rigPanel('pane'));
 layout.mount(labPanel(),bind,drawIcons,()=>lab.refresh());
 lab.bindWorkspace();
 lab.attach();
 on('launchPhotoFit',async()=>{
  if(!lab.photoFit())return;
  if($('#modal').open&&!closeModal())return;
  await launchFit();
 });
 $('#autoCheck').addEventListener('change',()=>{$('#lab-axillaGuard').disabled=busy!==''||mode!=='combined'||!$('#autoCheck').checked});
 artState();inputs();
 const stamp=token,state=await sync();if(stamp!==token||busy)return;
 const running=history.find(r=>r.id===state.active);
 if(running){busy=running.id;await loadRecord(running);waiting(true);stage(running);poll()}
 else if(history.some(r=>r.status==='done'))await loadRecord(history.find(r=>r.status==='done'));
 else blank('face');
}
window.addEventListener('gnm:language',()=>{
 renderShell();
 $('#connected').textContent=t(connLabel());
 $('#expand').title=t(focused?'작업실로 돌아가기':'화면 넓히기');
 $('#cancel').textContent=t(cancelLabel);
 $('#progressLabel').textContent=t(lastStage);
 $('#toast').textContent=t(lastToast);
 note(currentNote);
 artState();inputs();
});
async function showRevision(record,previous){
 const seq=token;
 await sync();
 if(reviewTarget()?.id===previous&&seq===token)await show(record,'model',true);
 toast(R('newVersion'))
}
reviewTools=installReview({req,modal,closeModal,toast,createViewport,current:()=>item,reviewTarget,epoch:()=>token,busy:()=>Boolean(busy),showRevision,textureEnabled:()=>layout.enabled('textureProjection')});
start().catch(e=>{error(e);note('시작 파일로 스튜디오를 다시 열어 주세요.')});
