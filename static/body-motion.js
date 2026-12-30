import {createMotionPanel} from './motion-panel.js';

// Body playback is transient. A motion never writes rig angles, saved jobs,
// or the history database. A late request can only affect its original panel.
export function decodeBodyClip(buffer){
 if(!(buffer instanceof ArrayBuffer)||buffer.byteLength<16)throw Error('모션 데이터가 없습니다.');
 const h=new DataView(buffer),frames=h.getUint32(4,true),fps=h.getFloat32(8,true);
 if(h.getUint32(0)!==0x54534d31||h.getUint32(12,true)!==64||frames<2||frames>16000||
  !(fps>=1&&fps<=120)||buffer.byteLength!==16+frames*259*4)throw Error('지원하지 않는 모션 형식입니다.');
 const data=new Float32Array(buffer,16);
 for(let i=0;i<data.length;i+=259){
  for(let j=i;j<i+3;j++)if(!(Math.abs(data[j])<1000))throw Error('이동 범위를 확인해 주세요.');
  for(let j=i+3;j<i+259;j+=4){
   const norm=data[j]**2+data[j+1]**2+data[j+2]**2+data[j+3]**2;
   if(!(norm>.995&&norm<1.005))throw Error('잘못된 관절 회전 정보입니다.');
  }
 }
 return {frames,fps,data,duration:(frames-1)/fps};
}

export function motionDesk({req,desk,viewport,refresh}){
 const root=document.getElementById('bodyMotionPane'),tab=document.getElementById('bodyMotionTab');
 const mesh=document.getElementById('meshTab'),aside=root.closest('aside');
 const cache=new Map();
 let catalog,session=null,epoch=0,raf=0,last=0,lastPaint=0;
 const active=()=>!!session;
 const sync=()=>session?.panel?.sync({...session.state});
 function pause(){
  if(raf)cancelAnimationFrame(raf);
  raf=0;last=0;
  if(session)session.state.playing=false;
 }
 function draw(){
  const {state,clip,player}=session;
  if(!clip||!player)return;
  const f=Math.max(0,Math.min(clip.frames-1,state.time*clip.fps)),i=Math.floor(f);
  player.sample(clip.data,i,Math.min(clip.frames-1,i+1),f-i,f/(clip.frames-1),state.travel,session.options);
  session.posed=true;
 }
 function frame(now){
  raf=0;
  if(!session?.state.playing)return;
  const s=session.state;
  if(document.hidden){pause();sync();return}
  if(!last)last=now;
  const dt=Math.max(0,(now-last)/1000);
  last=now;
  s.time+=dt*s.speed;
  if(s.time>=s.duration){
   if(s.loop)s.time%=s.duration;
   else{s.time=s.duration;pause()}
  }
  // Interpolate between recorded samples and retain the fractional display
  // interval so a high-refresh monitor does not round down to a slower beat.
  const tick=1000/60,elapsed=now-lastPaint;
  if(!s.playing||elapsed>=tick-.5){
   const fraction=elapsed%tick;
   lastPaint=now-(fraction<tick-.5?fraction:0);
   try{draw()}catch(e){stop();s.error=e.message}
   sync();
  }
  if(s.playing)raf=requestAnimationFrame(frame);
 }
 function play(){
  if(!session?.clip||session.state.loading)return;
  const s=session.state;
  if(s.time>=s.duration)s.time=0;
  s.playing=true;last=lastPaint=0;
  if(!raf)raf=requestAnimationFrame(frame);
  sync();
 }
 function stop(){
  if(!session)return;
  ++epoch;pause();
  session.state.time=0;session.state.loading=false;session.pendingWalk=null;
  if(session.posed)session.player?.restore();
  session.posed=false;sync();
 }
 async function fetchClip(id){
  if(cache.has(id))return cache.get(id);
  const response=await req('body-motion/'+id);
  const clip=decodeBodyClip(await response.arrayBuffer());
  if(cache.size>=8)cache.delete(cache.keys().next().value);
  cache.set(id,clip);
  return clip;
 }
 async function choose(id,resume=null){
  const here=session;
  if(!here||!catalog||!Object.hasOwn(catalog.hashes,id))return;
  const group=catalog.groups.find(g=>g.variants.some(v=>v.id===id));
  const variant=group.variants.find(v=>v.id===id);
  // Both cycles have the same normalized phase at every shoe height.
  // Retain the original snapshot even if a second click overtakes the fetch.
  if(!resume&&variant.styleId&&here.options?.styleId){
   const {time,duration,playing,loading}=here.state;
   resume=here.pendingWalk||{ratio:duration?time/duration:0,playing:playing||loading,posed:true};
  }
  here.pendingWalk=variant.styleId?resume:null;
  // Keep the current pose visible while swapping a height or an arm take.
  // A restore in between would briefly show the bind pose without shoes.
  const hold=!!(here.posed&&here.options?.arm&&variant.arm);
  if(!resume){
   here.state.loop=variant.loop??true;
   here.state.travel=false;
   here.state.defaultSpeed=variant.previewRate||1;
   if(here.state.autoSpeed)here.state.speed=here.state.defaultSpeed;
  }
  here.options={id,kind:variant.kind||group.category,
   loop:here.state.loop,heelCm:variant.heelCm||0,arm:variant.arm,styleId:variant.styleId};
  const stamp=++epoch;
  pause();
  const s=here.state;
  if(here.posed&&!hold)here.player?.restore();
  here.posed=hold;here.clip=null;
  Object.assign(s,{clipId:id,time:0,duration:0,loading:true,error:''});sync();
  try{
   if(!here.preparing){
    here.preparing=desk.bodyPlayer(here.path,catalog.reference).catch(err=>{
     here.preparing=null;throw err;
    });
   }
   const [clip,player]=await Promise.all([fetchClip(id),here.preparing]);
   if(session!==here||stamp!==epoch)return;
   here.player=player;here.clip=clip;here.pendingWalk=null;
   s.duration=clip.duration;s.loading=false;
   s.time=(resume?.ratio||0)*s.duration;
   if(!resume||resume.posed)draw();
   if(!resume||resume.playing)play();else sync();
   if(!resume&&window.innerWidth<=670&&!aside.hasAttribute('data-wb-floating')&&root.contains(document.activeElement)&&
     document.activeElement.closest('#bmList,#bmSearch')){
    document.body.classList.remove('wb-inspector-open');
    document.getElementById('wbInspectorToggle').setAttribute('aria-expanded','false');
    document.querySelector('button[data-wb-tool="motion"]')?.focus({preventScroll:true});
   }
  }catch(err){
   if(session!==here||stamp!==epoch)return;
   if(here.posed){here.player?.restore();here.posed=false}
   s.loading=false;s.playing=false;s.error=err.message||'모션을 불러오지 못했습니다.';
   here.clip=null;here.options=null;here.pendingWalk=null;s.clipId=null;sync();
  }
 }
 function toggle(){
  if(!session)return;
  if(session.state.playing){pause();sync()}
  else if(session.clip)play();
  else if(session.state.clipId)choose(session.state.clipId);
 }
 function close(){
  if(!session)return;
  stop();session.panel?.destroy();session=null;
  desk.endPlayback();root.replaceChildren();root.hidden=true;
  aside.classList.remove('body-motion','editing');
  tab.setAttribute('aria-pressed','false');mesh.setAttribute('aria-pressed','true');
  refresh();
 }
 async function open(path){
  if(session)return;
  const here=session={path,state:{clipId:null,playing:false,loading:false,time:0,duration:0,speed:1,defaultSpeed:1,autoSpeed:true,loop:true,travel:false,error:''}};
  const s=here.state;
  desk.suspendForBody();
  viewport().toggleSpin(false);viewport().home();
  aside.classList.add('body-motion','editing');root.hidden=false;
  mesh.setAttribute('aria-pressed','false');tab.setAttribute('aria-pressed','true');
  root.textContent=window.GNM_LANG.t('모션 목록을 준비하고 있습니다…');refresh();
  try{
   if(!catalog)catalog=await (await req('body-motion/catalog')).json();
   if(session!==here)return;
   root.replaceChildren();
   here.panel=createMotionPanel({
    root,groups:catalog.groups,
    onSelect:choose,onToggle:toggle,onStop:stop,onClose:close,
    onSeek:(t,freeze=false)=>{if(here!==session||!here.clip||!Number.isFinite(t))return;
     if(freeze)pause();
     s.time=Math.min(s.duration,Math.max(0,t));last=0;draw();sync()},
    onSpeed:n=>{if(here===session&&(n===0||n>=.1&&n<=4)){
     s.autoSpeed=n===0;s.speed=n||s.defaultSpeed;last=0;sync()
    }},
    onLoop:v=>{if(here===session){s.loop=!!v;if(here.options)here.options.loop=s.loop;sync()}},
    onTravel:v=>{
     if(here!==session||s.loading)return;
     s.travel=!!v;
     if(here.posed)draw();
     sync();
    }
   });
   sync();
  }catch(err){if(session===here){close();throw err}}
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&session){pause();sync()}});
 window.addEventListener('keydown',e=>{
  if(!session||e.defaultPrevented||e.repeat||e.altKey||e.metaKey||e.ctrlKey||
   e.target.closest?.('button,select,input,textarea,[contenteditable=true]')||document.querySelector('dialog[open]'))return;
  if(e.code==='Space'&&session.clip){e.preventDefault();toggle()}
 });
 function exportSelection(){
  if(!session)return null;
  pause();sync();
  const {clipId,travel,speed}=session.state;
  return {clipId,travel,speed};
 }
 return {open,close,exportSelection,get active(){return active()}};
}
