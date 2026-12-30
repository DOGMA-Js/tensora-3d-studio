// Outfit choices belong to the selected body job, never the global template.
const t=s=>window.GNM_LANG.t(s);
const by=id=>document.getElementById(id);
const looks=['off','black','ivory'];
const neutral=()=>({suit:'off',shoes:'off'});
const storage=id=>'tensora.lumi.wear.1.'+id;
function read(id){
 try{
  const value=JSON.parse(localStorage.getItem(storage(id)));
  if(looks.includes(value?.suit)&&looks.includes(value?.shoes))return value;
 }catch{}
 return neutral();
}
export function installOutfit({state,notify,onReady}){
 const button=by('lumiWear'),panel=by('lumiWardrobe');
 let selection=neutral(),job=null,epoch=0,loading=false,error=false;
 const icon=button.innerHTML;
 function close(){
  panel.hidden=true;button.setAttribute('aria-expanded','false');
 }
 function sync(){
  const {item,disabled,variant}=state();
  button.disabled=disabled||item?.mode!=='body'||item?.status!=='done';
  if(button.disabled||job!==item)close();
  button.title=t(button.disabled?'전신 모델에서 의상을 선택하세요.':'루미 의상과 신발');
  button.setAttribute('aria-label',button.title);
  button.classList.toggle('wearing',job===item&&(selection.suit!=='off'||selection.shoes!=='off'));
 }
 function paint(){
  for(const b of panel.querySelectorAll('[data-wear]')){
   const id=b.dataset.wear,active=id==='set'?selection.suit===b.value&&selection.shoes===b.value:selection[id]===b.value;
   b.setAttribute('aria-pressed',String(active));
   b.disabled=loading;
  }
  const empty=selection.suit==='off'&&selection.shoes==='off';
  by('lumiSave').disabled=empty||loading;
  by('lumiClear').disabled=empty||loading;
  by('lumiStatus').textContent=t(loading?'루미 의상을 체형에 맞추고 있습니다…':
      error?'의상을 불러오지 못했습니다. 다시 선택하세요.':
      '착용 GLB에는 기본 자세의 의상과 신발이 포함됩니다. 원본과 리깅 저장은 그대로 유지됩니다.');
  sync();
 }
 function build(){
  const group=(key,label,options)=>`<fieldset><legend>${t(label)}</legend><div class="lumiChoices">${options.map(k=>
   `<button type="button" data-wear="${key}" value="${k}" aria-pressed="false"><i class="lumi-${k}"></i>${t(k==='ivory'?'아이보리':k==='black'?'블랙':'벗기')}</button>`).join('')}</div></fieldset>`;
  panel.innerHTML=`<div class="lumiHead">${icon}<strong id="lumiHeading">${t('루미 의상과 신발')}</strong><button type="button" id="lumiClose" aria-label="${t('닫기')}">×</button></div>
   ${group('set','한 벌로 입기',['black','ivory'])}
   ${group('suit','슈트 · 장갑',looks)}
   ${group('shoes','러닝화',looks)}
   <div class="lumiFooter"><button type="button" id="lumiClear">${t('모두 벗기')}</button><button type="button" id="lumiSave">${t('착용 GLB 저장')}</button></div>
   <p id="lumiStatus" role="status"></p>`;
 }
 async function apply(next,persist){
  const id=++epoch,{item,viewer}=state();
  if(!viewer||item!==job||item?.mode!=='body')return;
  loading=true;error=false;paint();onReady?.();
  try{
   const applied=await viewer.wearLumi(next,()=>import('./runner.js'));
   if(!applied||epoch!==id||item!==state().item)return;
   selection=next;
   if(persist)try{
    if(next.suit==='off'&&next.shoes==='off')localStorage.removeItem(storage(job.id));
    else localStorage.setItem(storage(job.id),JSON.stringify(next));
   }catch{notify(t('이 브라우저에서는 의상 선택을 저장할 수 없습니다.'))}
  }catch(e){
   if(epoch===id){error=true;notify(t('의상을 불러오지 못했습니다. 다시 선택하세요.'))}
  }finally{if(epoch===id){loading=false;paint();onReady?.()}}
 }
 button.onclick=()=>{
  if(!panel.hidden)return close();
  if(button.disabled)return;
  panel.hidden=false;button.setAttribute('aria-expanded','true');paint();
  const r=button.getBoundingClientRect();
  panel.style.left=Math.max(6,Math.min(r.right+14,innerWidth-panel.offsetWidth-8))+'px';
  panel.style.top=Math.max(8,Math.min(r.top,innerHeight-panel.offsetHeight-10))+'px';
 };
 panel.onclick=e=>{
  const b=e.target.closest('button');if(!b||b.disabled)return;
  if(b.id==='lumiClose'){close();button.focus();return}
  if(b.id==='lumiSave'){
   try{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(state().viewer.dressedGLB());
    a.download='TENSORA-'+job.id.slice(0,8)+'-Lumi-'+selection.suit+'-'+selection.shoes+'.glb';
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
   }catch{notify(t('착용 GLB를 저장하지 못했습니다.'))}
   return;
  }
  if(b.id==='lumiClear')return apply(neutral(),true);
  const key=b.dataset.wear;
  if(key)return apply(key==='set'?{suit:b.value,shoes:b.value}:{...selection,[key]:b.value},true);
 };
 document.addEventListener('pointerdown',e=>{if(!panel.contains(e.target)&&!button.contains(e.target))close()});
 document.addEventListener('keydown',e=>{if(!panel.hidden&&e.key==='Escape'){e.stopImmediatePropagation();close();button.focus()}},true);
 window.addEventListener('resize',close);
 window.addEventListener('gnm:language',()=>{close();build();paint()});
 build();
 return {sync,get loading(){return loading},restore(item){
   ++epoch;job=item;selection=neutral();loading=false;error=false;close();
   if(item?.mode==='body')apply(read(item.id),false);
   else paint();
  },forget(ids){for(const key of ids)try{localStorage.removeItem(storage(key))}catch{}}
 };
}
