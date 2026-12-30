import {decodeBodyClip} from './body-motion.js';

// Borrow the motion library's two neutral barefoot cycles without opening
// the motion desk. The rig is private to the current sculpt and never saved.
export function atlasGait({req,job,viewer,motion,restore,changed,failed}){
 let epoch=0,state=null,raf=0,rigData=null,catalog=null;
 const clips=new Map();
 function halt(){
  epoch++;
  if(raf)cancelAnimationFrame(raf);
  raf=0;
  if(!state)return;
  const current=state;state=null;
  current.player?.dispose();
  motion.reset();
 }
 function fail(){
  halt();restore();changed();failed();
 }
 function frame(now){
  raf=0;
  const s=state;
  if(!s||s.paused||!s.player)return;
  if(document.hidden){pause();return}
  try{
   const {clip,player}=s;
   const dt=s.last==null?1/60:Math.min(1/15,Math.max(0,(now-s.last)/1000));
   s.last=now;
   if(dt>0){
    s.seconds=dt;
    s.time+=dt*s.rate;
    s.wrap=s.time>=clip.duration;
    s.time%=clip.duration;
    const f=s.time*clip.fps,i=Math.floor(f);
    player.sample(clip.data,i,Math.min(i+1,clip.frames-1),f-i,s.time/clip.duration,false,s.options);
   }
   raf=requestAnimationFrame(frame);
  }catch{fail()}
 }
 function pause(){
  if(!state?.player)return;
  state.paused=!state.paused;state.last=null;
  if(raf)cancelAnimationFrame(raf);
  raf=state.paused?0:requestAnimationFrame(frame);
  changed();
 }
 function hidden(){if(document.hidden&&state?.player&&!state.paused)pause()}
 document.addEventListener?.('visibilitychange',hidden);
 async function start(kind){
  if(kind!=='walk'&&kind!=='run')return;
  if(state?.kind===kind&&!state.paused)return;
  if(state?.kind===kind){pause();return}
  halt();
  const stamp=epoch,id=kind==='walk'?'rw000':'rw009';
  const s=state={kind,paused:false,time:0,last:null};
  motion.pause(true);motion.reset();restore();changed();
  try{
   catalog??=req('body-motion/catalog').then(r=>r.json());
   const lib=await catalog;
   if(epoch!==stamp)return;
   const variant=lib.groups.flatMap(g=>g.variants).find(v=>v.id===id&&v.kind===kind);
   if(!variant||!Object.hasOwn(lib.hashes,id))throw Error('clip');
   if(!clips.has(id))clips.set(id,req('body-motion/'+id).then(r=>r.arrayBuffer()).then(decodeBodyClip));
   rigData??=req('rig/'+job.id+'/model/preview',{method:'POST',body:''}).then(r=>r.arrayBuffer());
   const [clip,data]=await Promise.all([clips.get(id),rigData]);
   if(epoch!==stamp)return;
   s.clip=clip;s.rate=variant.previewRate||1;s.options={id,kind,loop:true,heelCm:0};
   s.player=viewer.playSculpt(data,lib.reference,m=>motion.drive(m,s.seconds,s.wrap));
   changed();
   raf=requestAnimationFrame(frame);
  }catch{
   if(epoch!==stamp)return;
   catalog=rigData=null;clips.delete(id);fail();
  }
 }
 function release(){halt();clips.clear();rigData=catalog=null}
 return {start,pause,halt,release,
  get active(){return !!state},
  get kind(){return state?.kind},
  get paused(){return !!state?.paused},
  get loading(){return !!state&&!state.player},
  dispose(){release();document.removeEventListener?.('visibilitychange',hidden)}
 };
}
