import {createAppliedHair} from './applied-hair.js';
// Keep third-party editor code and GPU buffers out of the initial page load.
export function installAtelier({optics=()=>false,experimental=()=>true,enabled, keepAppliedHair, notify, state, get, prepare}){
 const hair=createAppliedHair({optics,enabled,keepAppliedHair,notify});
 const rail=document.getElementById('atelierRail');
 let popup=null,editor=null,epoch=0;
 const t=label=>window.GNM_LANG?.t(label)??label;
 function sync(){
  rail.dataset.enabled=String(enabled());
  rail.title=rail.ariaLabel=t('헤어 편집')+(enabled()?'':' · '+t(experimental()?'실험실':'일반'));
  hair.sync();
  rail.classList.toggle('atelier-applied',hair.applied);
 }
 function exit(){
  epoch++;
  editor?.destroy();editor=null;
  if(popup){popup.close();popup.remove();popup=null;rail.focus({preventScroll:true})}
  rail.removeAttribute('aria-busy');
 }
 function release(){
  if(popup)exit();
  hair.release();sync();
 }
 function settings(){
  document.getElementById('conn').click();
  if(experimental())document.getElementById('labChoice')?.click();
  const group=document.getElementById('labGroup-head');
  if(group)group.open=true;
  const flag=document.getElementById('lab-hairAtelier');
  flag?.scrollIntoView({block:'center'});flag?.focus({preventScroll:true});
 }
 function showMessage(node,label,action){
  const text=document.createElement('p'),button=document.createElement('button');
  text.textContent=label;text.setAttribute('role','status');
  button.type='button';button.textContent=t('닫기');button.onclick=action;
  node.replaceChildren(text,button);button.focus();
 }
 async function open(){
  if(popup)return;
  if(!enabled()){settings();return}
  const before=state();
  if(!before.busy&&!prepare())return;
  const initial=state(),stamp=++epoch;
  const dialog=popup=document.createElement('dialog');
  dialog.id='atelierDialog';
  dialog.setAttribute('aria-label',t('헤어 편집'));
  const shell=document.createElement('div');shell.className='atelier-load';
  dialog.append(shell);document.body.append(dialog);
  dialog.oncancel=e=>{e.preventDefault();if(editor)editor.close();else exit()};
  dialog.showModal();rail.setAttribute('aria-busy','true');
  if(initial.busy){showMessage(shell,t('현재 작업이 끝나면 다시 열어 주세요.'),exit);return}
  showMessage(shell,t('헤어 편집을 준비하고 있습니다…'),exit);
  const model=initial.item?.status==='done'?initial.item:null;
  const name=model?model.id+'-'+initial.selected+'.glb':'Example C';
  const valid=()=>epoch===stamp&&enabled()&&state().item===initial.item&&state().selected===initial.selected;
  try{
   const [module,bytes]=await Promise.all([
    import('./atelier/editor.js'),
    model?get(model.id,initial.selected+'.glb').then(r=>r.arrayBuffer()):null
   ]);
   if(!valid()){if(epoch===stamp)exit();return}
   const host=document.createElement('div');host.className='atelier-host';
   dialog.replaceChildren(host);
   const root=host.attachShadow({mode:'open'});
   const instance=await module.mount(root,{
    name,bytes,optics:optics(),applied:hair.applied,project:hair.project,
    close(action,packet,next){
     if(!valid())throw Error(t('모델이 변경되었습니다. 다시 열어 주세요.'));
     try{hair.close(initial,action,packet,next)}
     finally{sync()}
     exit();
    }
   });
   if(!valid()){instance.destroy();if(epoch===stamp)exit();return}
   editor=instance;rail.removeAttribute('aria-busy');
  }catch(e){
   if(epoch!==stamp)return;
   dialog.replaceChildren(shell);
   showMessage(shell,t('헤어 편집을 열 수 없습니다.')+' '+String(e?.message||'').slice(0,230),exit);
  }
 }
 // The existing rail button still has a legacy preview action in older shells.
 rail.addEventListener('click',e=>{e.preventDefault();e.stopImmediatePropagation();open()},true);
 window.addEventListener('gnm:language',sync);
 sync();
 async function followEdit(copy,load){
  const carry=hair.forEdit(state(),copy);
  const result=await load(copy);
  if(carry){carry(state());sync()}
  return result;
 }
 return {sync,release,restore(){hair.restore(state());sync()},followEdit,forget:hair.forget};
}
