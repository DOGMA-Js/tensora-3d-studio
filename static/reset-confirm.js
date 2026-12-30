// Only explicit user actions are guarded. View changes and internal resets
// (opening a model, switching tools, loading a photo) must stay independent.
export const resetTitle='정말 초기화하시겠습니까?';
const studio=new Map([
 ['scale','배율 초기화'],['headReset','머리 위치와 각도 초기화'],
 ['rigReset','포즈 · 표정'],['rigRest','관절 회전'],['rigZero','선택한 블렌드셰이프 강도'],
 ['bmWalkReset','맨발과 원래 팔 동작으로 복원'],
 ['rpResetPhoto','사진 마스크와 대응점'],['rpEmpty','모델에서 선택한 영역'],
 ['labReset','실험실 초기화'],['motionDefault','애니메이션 개별 설정'],
 ['motionReset','화면 애니메이션 전체 설정'],['blenderReset','Blender 실행 파일 · 자동 탐색으로 복원']
]);
const atelier=new Map([
 ['reset','헤어 스타일'],['volumeReset','부위별 볼륨'],['fringeReset','부위별 잔머리'],
 ['defaultPhys','모발 물성'],['clearStrokes','모든 손질'],['still','모발 움직임']
]);
function scope(button){
 const {host}=button.getRootNode();
 // The open Atelier shadow tree has its own #reset, unrelated to Studio inputs.
 if(host)return host.closest('#atelierDialog')?atelier.get(button.id):null;
 if(button.id==='sculptReset')return button.closest('.atlas-active')?'Shape Atlas':'조형';
 if(button.matches('button[data-sculpt-reset]'))return button.getAttribute('aria-label');
 if(button.matches('#hullPanel .hullReset'))return '사진 맞춤';
 return studio.get(button.id);
}

// A separate top-layer dialog keeps Settings, repair and Atelier mounted.
// The input reset uses this directly, or the existing unsaved-rig decision.
export function confirmReset(label){
 if(document.getElementById('resetConfirm'))return Promise.resolve(false);
 const {t}=window.GNM_LANG;
 const dialog=document.createElement('dialog');
 dialog.id='resetConfirm';
 dialog.setAttribute('aria-labelledby','resetTitle');
 dialog.setAttribute('aria-describedby','resetScope');
 dialog.innerHTML=`<h2 id="resetTitle"></h2><p class="sub" id="resetScope"></p>
  <div class="actionRow"><button type="button" class="cancelDim" autofocus></button>
  <button type="button" class="primary"></button></div>`;
 dialog.querySelector('h2').textContent=t(resetTitle);
 dialog.querySelector('p').textContent=t(label);
 const [cancel,accept]=dialog.querySelectorAll('button');
 cancel.textContent=t('취소');accept.textContent=t('확인');
 return new Promise(resolve=>{
  function finish(ok){
   if(!dialog.isConnected)return;
   dialog.close();dialog.remove();resolve(ok);
  }
  cancel.onclick=()=>finish(false);
  accept.onclick=()=>finish(true);
  dialog.oncancel=e=>{e.preventDefault();finish(false)};
  dialog.onclose=()=>finish(false);
  dialog.onkeydown=dialog.onclick=e=>e.stopPropagation();
  document.body.append(dialog);dialog.showModal();
 });
}

export function installResetConfirmation(){
 let approved=null;
 document.addEventListener('click',async e=>{
  const button=e.composedPath().find(el=>el.localName==='button');
  if(!button||button.matches(':disabled'))return;
  if(button===approved){approved=null;return}
  const label=scope(button);
  if(!label)return;
  e.preventDefault();e.stopImmediatePropagation();
  if(!await confirmReset(label)||!button.isConnected||button.matches(':disabled')||scope(button)!==label)return;
  // Replay exactly one click on the same control, including dynamically
  // rebuilt rows. Retain the original listener's busy checks and undo logic.
  approved=button;
  try{button.click()}finally{approved=null}
 },true);
}
