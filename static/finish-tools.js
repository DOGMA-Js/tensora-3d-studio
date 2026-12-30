// Preview requests always start from the opened job. Coalesce rapid selections.
export async function openFinish(job,tool,{req,createViewport,done}){
 const {t,bind}=window.GNM_LANG;
 const limbs=tool==='limbs',dialog=document.createElement('dialog');
 dialog.id='finishDialog';dialog.setAttribute('aria-labelledby','finishHeading');
 const picker=(part,label)=>`<fieldset><legend>${label}</legend><div class="finishOptions">
   ${[['keep','현재 유지'],['female','여성 기본형'],['male','남성 기본형']].map(([id,name])=>
   `<label><input type="radio" name="${part}" value="${id}" ${id==='keep'?'checked':''}><span>${name}</span></label>`).join('')}
  </div></fieldset>`;
 dialog.innerHTML=`<div class="finishHead"><h2 id="finishHeading">${limbs?'손발 프리셋':'인체 디라이팅'}</h2>
  <button type="button" id="finishClose" aria-label="닫기">×</button></div>
  <div class="finishMain">
   <div class="finishView"><div id="finishStage"></div><div class="finishActions">
   <button type="button" data-focus="all">전신</button>
   ${limbs?'<button type="button" data-focus="hand">손</button><button type="button" data-focus="foot">발</button>':'<button type="button" data-focus="torso">상체</button>'}
   <button type="button" id="finishCompare" aria-pressed="false" disabled>원본 보기</button></div></div>
   <section class="finishControls">
    ${limbs?picker('hand','손')+picker('foot','발')+`
     <label class="scGuide"><input id="finishShape" type="checkbox" checked>프리셋 모양도 적용</label>
     <p class="sub">손목과 발목 색에 맞춰 바로 미리 봅니다. 모양을 끄면 텍스처만 바뀝니다.</p>`:
     '<p class="sub">피부 고유색과 옷 경계를 보호하며 겨드랑이와 가슴 중앙·아래 등 상체 피부의 촬영 그림자를 줄입니다.</p>'}
    <div class="finishBottom"><p role="status" aria-live="polite" id="finishStatus"></p>
    <button type="button" id="finishSave" class="primary" disabled>사본 저장</button></div>
   </section>
  </div>`;
 document.body.append(dialog);bind(dialog);
 const get=id=>dialog.querySelector('#'+id);
 const stage=get('finishStage'),status=get('finishStatus'),save=get('finishSave'),compare=get('finishCompare'),close=get('finishClose');
 const url='finish/'+job.id+'/';
 let serial=0,active=false,queued=null,accepted=null,original=null,preview=null,writing=false;
 let currentFocus=limbs?'foot':'torso',framed=false;
 const setStatus=msg=>{status.textContent=t(msg)};
 const post=(op,values)=>req(url+op,{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Finish':'1'},body:JSON.stringify(values)});
 dialog.showModal();
 const viewer=createViewport(stage,{onChange:()=>{},onError:setStatus,viewMotion:()=>({duration:0})});
 function focus(part){
  currentFocus=part;
  for(const b of dialog.querySelectorAll('[data-focus]'))b.setAttribute('aria-pressed',String(b.dataset.focus===part));
  if(!framed)return;
  viewer.home();viewer.view(part==='foot'?'three':'front');
  const w=stage.clientWidth,h=stage.clientHeight,pixels=Math.min(.84*(h-Math.min(75,.19*h)),.895*w);
  const [x,y,z]={all:[0,0,1],hand:[.431,-.292,5],foot:[.008,.467,5.2],torso:[0,-.226,2.4]}[part];
  if(z>1)viewer.zoom(z,x*pixels/(1-1/z),y*pixels/(1-1/z));
 }
 for(const b of dialog.querySelectorAll('[data-focus]'))b.onclick=()=>focus(b.dataset.focus);
 async function show(bytes,id,part){
  if(!dialog.open||id!==serial)return false;
  const ok=await viewer.load(bytes.slice(0),'body',{preserveView:framed,isCurrent:()=>dialog.open&&id===serial});
  if(!ok||!dialog.open||id!==serial)return false;
  viewer.setMode('texture');
  if(!framed||part!==currentFocus){framed=true;focus(part)}
  return true;
 }
 function selected(){
  if(!limbs)return {tool};
  const selectedValue=key=>dialog.querySelector('input[name="'+key+'"]:checked').value;
  const hand=selectedValue('hand'),foot=selectedValue('foot');
  return hand==='keep'&&foot==='keep'?null:{tool,hand,foot,shape:get('finishShape').checked};
 }
 async function update(part=currentFocus){
  if(writing||!dialog.open)return;
  queued={part,id:++serial,settings:selected()};accepted=null;
  save.disabled=compare.disabled=true;compare.setAttribute('aria-pressed','false');compare.textContent=t('원본 보기');
  setStatus('미리보기 준비 중…');
  if(active)return;
  active=true;
  try{
   while(queued&&dialog.open){
    const {part,id,settings}=queued;queued=null;
    try{
     if(!original)original=await (await req('file/'+job.id+'/model.glb')).arrayBuffer();
     if(id!==serial)continue;
     if(!framed)await show(original,id,part);
     if(!settings){
      if(preview)await show(original,id,part);
      if(id===serial)setStatus('손이나 발의 프리셋을 선택하세요.');
      continue;
     }
     const response=await post('preview',settings);
     const bytes=await response.arrayBuffer();
     if(!await show(bytes,id,part))continue;
     preview=bytes;
     accepted={...settings,preview:response.headers.get('X-Studio-Source')};
     save.disabled=compare.disabled=false;setStatus('저장하면 작업 기록에 새 사본이 추가됩니다.');
    }catch(e){
     if(id!==serial||!dialog.open)continue;
     if(original&&framed)await show(original,id,part);
     setStatus(e.message);
    }
   }
  }finally{active=false}
 }
 dialog.onchange=e=>{if(e.target.matches('input'))update(e.target.name||currentFocus)};
 compare.onclick=async()=>{
  if(writing||!accepted)return;
  const before=compare.getAttribute('aria-pressed')!=='true',id=serial;
  compare.disabled=save.disabled=true;
  try{
   if(!await show(before?original:preview,id,currentFocus))return;
   compare.setAttribute('aria-pressed',String(before));compare.textContent=t(before?'결과 보기':'원본 보기');
   save.disabled=before;
  }catch(e){setStatus(e.message)}
  finally{if(id===serial)compare.disabled=false}
 };
 save.onclick=async()=>{
  if(!accepted||writing||save.disabled)return;
  writing=true;close.disabled=save.disabled=compare.disabled=true;setStatus('저장 중');
  for(const el of dialog.querySelectorAll('input'))el.disabled=true;
  try{
   const copy=await (await post('save',accepted)).json();
   dialog.close();await done(copy);
  }catch(e){
   writing=false;close.disabled=save.disabled=compare.disabled=false;
   for(const el of dialog.querySelectorAll('input'))el.disabled=false;
   setStatus(e.message);
  }
 };
 close.onclick=()=>{if(!writing)dialog.close()};
 dialog.oncancel=e=>{if(writing)e.preventDefault()};
 dialog.onclose=()=>{serial++;queued=null;viewer.dispose();dialog.remove()};
 await update();
}
