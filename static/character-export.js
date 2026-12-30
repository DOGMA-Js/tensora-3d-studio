import {decodeBodyClip} from './body-motion.js';

const by=id=>document.getElementById(id);
const t=(key,...args)=>window.GNM_LANG.t(key,...args);
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');

// All payloads come from the active local Studio session. No remote URLs,
// job attachments, local paths or editing state are posted by this dialogue.
export function motionBundle(bytes,hashes){
 const result=new Map(),view=new DataView(bytes);
 let at=0;
 for(const id of Object.keys(hashes).sort()){
  const name=new TextDecoder().decode(new Uint8Array(bytes,at,5)),n=view.getUint32(at+5,true);
  const hash=Array.from(new Uint8Array(bytes,at+9,32),x=>x.toString(16).padStart(2,'0')).join('');
  at+=41;
  if(id!==name||hash!==hashes[id]||n<16||at+n>bytes.byteLength)throw Error('Motion bundle mismatch');
  result.set(id,[at,at+n]);at+=n;
 }
 if(at!==bytes.byteLength)throw Error('Motion bundle size mismatch');
 return id=>{const [start,end]=result.get(id);return bytes.slice(start,end)};
}

export async function exportCharacter({req,record,variant,viewer,pose,selected,rigName,valid,done}){
 if(by('characterDialog'))return;
 const b=record.mode==='body',features=viewer.characterInfo();
 const dialog=document.createElement('dialog');dialog.id='characterDialog';
 dialog.setAttribute('aria-labelledby','characterTitle');
 const text=key=>escapeHTML(t(key));
 dialog.innerHTML=`<div class="chHeader"><h2 id="characterTitle">${text('캐릭터 GLB 내보내기')}</h2>
  <button type="button" id="chClose" aria-label="${text('닫기')}">×</button></div>
 <div class="chBody">
  <div class="chIncludes"></div>
  <label id="chBodyRow">${text('전신 모션')}<select id="chWhich"></select></label>
  <label id="chPickRow">${text('동작 선택')}<select id="chPick"></select></label>
  <label>${text('표정 모션')}<select id="chFace"><option value="all">${text('모든 표정과 대사')}</option>
   <option value="current">${text('선택한 표정 모션')}</option>
   <option value="off">${text('현재 표정만 유지')}</option></select></label>
  <label id="chTravelRow"><input type="checkbox" id="chTravel">${text('앞으로 이동')}</label>
  <p class="chHint"></p><progress value="0" max="1" hidden></progress>
  <p id="chStatus" role="status"></p>
  <div class="chActions"><button id="chCancel">${text('취소')}</button>
   <button id="chMake" class="primary" disabled>${text('GLB 저장')}</button></div>
 </div>`;
 document.body.append(dialog);dialog.showModal();
 const $=key=>dialog.querySelector(key);
 const ctrl=new AbortController(),signal=ctrl.signal;
 const which=$('#chWhich'),pick=$('#chPick'),face=$('#chFace'),travel=$('#chTravel'),
  result=$('#chStatus'),bar=$('progress'),button=$('#chMake');
 let working=false,finished=false;
 const stop=()=>{ctrl.abort();dialog.close()};
 $('#chCancel').onclick=$('#chClose').onclick=stop;
 dialog.oncancel=e=>{e.preventDefault();stop()};
 dialog.onclose=()=>{ctrl.abort();dialog.remove();done()};
 for(const label of [rigName,features.outfit,features.hair].filter(Boolean)){
  const node=document.createElement('span');node.textContent=label;$('.chIncludes').append(node);
 }
 function fail(e){
  if(signal.aborted)return;
  result.textContent=e.message||String(e);result.className='failure';bar.hidden=true;
 }
 const read=async(url,opts={})=>{
  if(!valid())throw Error(t('모델이 변경되었습니다. 다시 열어 주세요.'));
  signal.throwIfAborted();
  const r=await req(url,{...opts,signal});signal.throwIfAborted();return r;
 };
 result.textContent=t('목록을 준비하고 있습니다…');
 try{
  const catalog=b?await (await read('body-motion/catalog')).json():{groups:[]};
  const clips=catalog.groups.flatMap(g=>g.variants.map(v=>({...v,kind:v.kind||g.category,group:g.title})));
  if(b){
   which.add(new Option(t('모든 동작 ({0}개)',clips.length),'all'));
   which.add(new Option(t('동작 한 개'),'one'));
   which.add(new Option(t('현재 포즈만 유지'),'rest'));
   for(const v of clips)pick.add(new Option(t(v.group)+(v.group===v.label?'':' · '+t(v.label)),v.id));
   const active=clips.find(v=>v.id===selected?.clipId);
   if(active){pick.value=active.id;which.value='one'}
   travel.checked=selected?.travel??false;
  }else{
   for(const id of ['#chBodyRow','#chPickRow','#chTravelRow'])$(id).hidden=true;
  }
  face.options[1].disabled=!pose?.motion;
  if(pose?.motion&&pose.motion!=='library')face.value='current';
  function options(){
   $('#chPickRow').hidden=which.value!=='one';
   $('#chTravelRow').hidden=!b||which.value==='rest';
   $('.chHint').textContent=t(which.value==='all'?'모션을 각각 분리된 클립으로 한 파일에 저장합니다. 모델에 따라 수백 MB가 필요합니다.':'현재 적용한 의상과 헤어, 리그와 표정 키를 함께 저장합니다.');
  }
  which.onchange=options;options();
  result.textContent=t('원본은 유지됩니다. 헤어는 머리 본을 따라 움직입니다.');
  button.disabled=false;
  button.onclick=async()=>{
   if(working||finished)return;
   const all=which.value==='all';
   const list=all?clips:which.value==='one'?clips.filter(v=>v.id===pick.value):[];
   const facial=face.value==='current'?pose.motion:face.value==='all'?'all':null;
   const name='TENSORA-'+record.id.slice(0,8)+'-'+(all?'all':list[0]?.id||'character')+'.glb';
   working=true;result.className='';button.disabled=true;
   for(const el of dialog.querySelectorAll('select,input'))el.disabled=true;
   try{
    let handle=null;
    if(window.showSaveFilePicker&&by('chooseExportFolder')?.checked){
     handle=await window.showSaveFilePicker({suggestedName:name,types:[{description:'glTF Binary',accept:{'model/gltf-binary':['.glb']}}]});
    }
    bar.hidden=false;bar.removeAttribute('value');
    result.textContent=t('리그와 표정 데이터를 준비하고 있습니다…');
    const buffer=await (await read('rig/'+record.id+'/'+variant+'/preview',{method:'POST',body:''})).arrayBuffer();
    const expressions=facial?await (await read('expressions')).json():null;
    const library=facial?await (await read('expression-motion')).json():null;
    if(!valid())throw Error(t('모델이 변경되었습니다. 다시 열어 주세요.'));
    const bundle=all?motionBundle(await (await read('body-motion/bundle')).arrayBuffer(),catalog.hashes):null;
    const loadClip=async id=>{
     const clip=bundle?bundle(id):await (await read('body-motion/'+id)).arrayBuffer();
     return decodeBodyClip(clip);
    };
    const progress=(i,total,label)=>{
     if(!valid())throw Error(t('모델이 변경되었습니다. 다시 열어 주세요.'));
     bar.max=total||1;bar.value=total?i:1;
     result.textContent=label==='GLB'?t('GLB 파일을 만들고 있습니다…'):(i+1)+' / '+total+'  ·  '+t(label);
    };
    const {blob,stats}=await viewer.characterFile({buffer,snapshot:pose,catalog,clips:list,loadClip,travel:travel.checked,
      speed:!all&&list.length&&list[0].id===selected?.clipId?selected.speed:1,expressions,library,facial,progress,signal});
    signal.throwIfAborted();
    if(handle){
     const stream=await handle.createWritable();
     try{await stream.write(blob);signal.throwIfAborted();await stream.close()}catch(e){await stream.abort().catch(()=>{});throw e}
    }else{
     const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=name;
     link.click();setTimeout(()=>URL.revokeObjectURL(link.href),120000);
    }
    finished=true;bar.hidden=true;
    result.textContent=t('전신 {0}개 · 표정 {1}개 · {2}본',stats.body,stats.face,stats.bones)+' · '+(blob.size/1048576).toFixed(1)+' MB';
    button.hidden=true;$('#chCancel').textContent=t('닫기');
   }catch(e){fail(e)}finally{
    working=false;
    if(!finished){
     button.disabled=false;for(const el of dialog.querySelectorAll('select,input'))el.disabled=false;
    }
   }
  };
 }catch(e){fail(e)}
}
