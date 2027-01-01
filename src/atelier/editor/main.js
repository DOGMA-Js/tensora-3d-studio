import {fringeDefaults,fringeKeys,readFringe} from './hairline.js'
import {gripPalm,bendPalm,palmDelta,PalmMotion} from './palm.js'
import {Motion} from './motion.js'
import {redistribute} from './density.js'
import {flexCube,physicalDefaults} from './mechanics.js'
import {finishStroke,create,generate,preset,presets,brush,measure} from './groom.js'
import {parse,N} from './data.js'
import {initSurface} from './surface.js'
import {View} from './view.js'
import {archive} from './export.js'
import {captureHair} from './snapshot.js'
export async function mount(root,session){
const $=id=>root.getElementById(id), all=q=>Array.from(root.querySelectorAll(q))
const abort=new AbortController(),{signal}=abort
let observer,current=false,closed=false,activeLoad=0
function listen(target,key,fn){target.addEventListener(key,fn,{signal})}
root.innerHTML='<style>'+ATELIER_CSS+'</style><div class="salon">'+ATELIER_HTML+'</div>'
const studioModel=session.bytes?new File([session.bytes],session.name,{type:'model/gltf-binary'}):null
const studioState=()=>({schema:'TENSORA-ATELIER/5',model,state:JSON.parse(JSON.stringify(s)),tint})
function controls(){
 $('applyStudio').disabled=!current||!studioModel||working
 $('removeStudio').hidden=!session.applied
 $('returnModel').hidden=!studioModel||current
 $('applyStudio').title=current?'현재 모델에 헤어를 표시합니다. 원본 파일은 유지됩니다.':'스튜디오에서 선택한 모델을 불러와 주세요.'
}
function destroy(){
 if(closed)return
 closed=true;activeLoad++;abort.abort();observer?.disconnect()
 cancelAnimationFrame(anim);cancelAnimationFrame(frame);clearTimeout(timer)
 v?.dispose()
 root.replaceChildren()
}
function close(action){
 if(closed||working||drag)return
 if(comparison)compareMode(false)
 try{
  finish()
  const project=current||!studioModel&&model==='Example C'?studioState():null
  let packet
  if(action==='apply'){
   if(!current||!studioModel)return
   v.update(h,s.mask,tint,false)
   packet=captureHair(v,bind)
  }
  session.close(action,packet,project)
 }catch(e){msg('적용할 수 없습니다. '+e.message)}
}
const fmt=v=>v.toLocaleString('en-US'), clamp=(x,a,b)=>Math.max(a,Math.min(x,b))
const icons={
 apply:'M4 12l5 5L20 6',
 orbit:'M21 12a9 9 0 1 1-9-9c4 0 7 2 8 5m0-6v6h-6M4 12q8 5 16 0M12 3Q5 12 12 21Q19 12 12 3',
 undo:'M9 4 3 10l6 6M3 10h12a5 5 0 0 1 0 10h-3',
 redo:'M15 4l6 6-6 6m6-6H9a5 5 0 0 0 0 10h3',
 open:'M3 17V5h6l2 3h9v3M3 19h16l3-8H6Z',
 save:'M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-8h9v8',
 download:'M3 15v5h18v-5M12 3v12m-5-5 5 5 5-5',
 reset:'M4 10a8 8 0 1 1 1 7M4 4v6h6',
 tie:'M12 2v20M9 5l3-3 3 3M9 19l3 3 3-3M2 12h20M5 9l-3 3 3 3M19 9l3 3-3 3',
 palm:'M7.7 12.3V5a1.4 1.4 0 0 1 2.8 0v5.2V3.4a1.4 1.4 0 0 1 2.8 0v6.8V4.5a1.4 1.4 0 0 1 2.8 0v6.7V7a1.4 1.4 0 0 1 2.8 0v8.1c0 4.5-2.6 6.9-6.8 6.9-2.2 0-4.1-1.1-5.4-3.2L3.1 13a1.6 1.6 0 0 1 2.4-2.1l2.2 2.3',
 comb:'M3 17 17 3l3 3L6 20l-3-3Zm5 1 3 3m-1-5 3 3m-1-5 3 3m-1-5 3 3m-1-5 3 3m-1-5 3 3',
 cut:'M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8.2 8.2 21 21M8.2 15.8 21 3',
 smooth:'M3 7c6-10 12 9 18-1M3 13c6-10 12 9 18-1M3 19c6-10 12 9 18-1',
 home:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
 camera:'M3 7h4l2-3h6l2 3h4v13H3ZM8 13a4 4 0 1 0 8 0 4 4 0 1 0-8 0',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2q-2 1-2 3m0 3v.2'
}
for(const el of all('[data-icon]')){
 el.setAttribute('aria-label',el.title||el.innerText)
 el.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[el.dataset.icon]+'"/></svg>')
}
const decode=t=>{const s=atob(t),b=new Uint8Array(s.length);for(let i=0;i<b.length;i++)b[i]=s.charCodeAt(i);return b}
const raw=()=>decode(SCALP),headBytes=()=>decode(HEAD).buffer
const tick=()=>new Promise(r=>setTimeout(r,15))
const colors=['#dfd9d0','#241d1c','#593223','#733e2b','#935139','#b58660','#cfb592','#8a8281']
const referenceColors=['#633d2b','#36221c','#71452f','#251e1f','#533327']
const fringeRegions=[['edge','이마'],['burn','구레나룻'],['ear','귀 뒤'],['nape','뒷목']]
const volumeKeys=['volFront','volMiddle','volBack']
const specs={
 volFront:['앞머리',0,32,' mm'],volMiddle:['정수리',0,32,' mm'],volBack:['뒤통수',0,32,' mm'],
 cutSize:['가위 반경',6,80,' mm'],
 crown:['정수리 볼륨',0,34,' mm'],crest:['앞뿌리 볼륨',0,34,' mm'],curtain:['옆으로 넘김',0,100,'%'],
 napeBand:['뒷목 범위',0,1,''],veil:['가닥 보강',0,100,'%'],focus:['모근 배치',0,100,''],wind:['바람 세기',0,100,'%'],sway:['흔들림',0,100,'%'],
 bangs:['앞머리 양',0,100,'%'],bangCut:['기본 길이',4,24,' cm'],part:['가르마',-18,18,' mm'],
 diameter:['평균 굵기',45,115,' μm'],elasticity:['탄성계수',20,65,' GPa'],gravity:['중력',0,180,' g'],
 air:['부풀기',0,100,'%'],contact:['가닥 충돌',0,100,'%'],
 height:['묶는 높이',-47,62,'°'],shift:['좌우 위치',-28,28,'°'],pitch:['땋기 간격',68,155,' mm'],spread:['꼬리 볼륨',25,175,'%'],
 volume:['뿌리 볼륨',0,22,' mm'],wave:['웨이브',0,45,''],framing:['옆가닥 비율',0,55,'%'],loose:['잔머리',0,65,''],
 length:['전체 길이',16,58,' cm'],frameLength:['옆가닥 컷',0,35,' cm'],
 palmSize:['손 범위',22,100,' mm'],palmPower:['쓸기 강도',5,100,'%'],
 size:['브러시 반경',12,95,' mm'],strength:['강도',5,100,'%']
}
for(const [key,label] of fringeRegions){
 specs[key]=[label+' 잔머리 밀도',0,100,'%']
 specs[key+'Length']=[label+' 잔머리 길이',25,180,'%']
}
const groups=[['전체',1023],['앞',7],['관자',24],['옆',96],['뒤',896],['앞 왼쪽',1],['앞 중앙',2],['앞 오른쪽',4],['관자 왼쪽',8],['관자 오른쪽',16],['옆 왼쪽',32],['옆 오른쪽',64],['뒤 왼쪽',128],['뒤 중앙',256],['뒤 오른쪽',512]]
let original,d,h,v,bind,tool='orbit',s=preset(0),tint='#573325',audition=false,model='Example C',paint={cutSize:26,palmSize:59,palmPower:84,size:42,strength:67,mask:1023},undo=[],redo=[],timer,drag=null,working=true
let frame=0,partial=false,portrait=false
function msg(t){clearTimeout(timer);$('toast').textContent=t;$('toast').hidden=false;timer=setTimeout(()=>$('toast').hidden=true,3550)}
function busy(t){working=!!t;$('loading').textContent=t||'';$('loading').hidden=!t;root.querySelector('main').inert=!!t;root.querySelector('header').inert=!!t;controls();if(!t&&motion)scheduleAnim()}
const brushing=()=>tool==='comb'||tool==='smooth'||tool==='cut', down=()=>['down','source','straight','bob','dandy','sweep','pixie','french','lob','quiff','mermaid'].includes(s.style)
const editing=()=>brushing()||tool==='palm'
let palmMotion=null
const visiblePoints=()=>palmMotion?.points||(hasFrame&&motion?motion.points:h.points)
// Dynamic previews keep their own points. No playback position is baked into edits.
let motion,anim=0,lastFrame=0,turnX=0,turnY=0,hasFrame=false,distribution=-1
let live=true
function syncDistribution(){
 if(distribution===s.focus)return
 d=redistribute(original,s.focus,bind.roots===original.roots?null:bind.roots)
 d.lumiBack=bind.lumiBack
 v.anchors=d.roots;v.order=d.order;distribution=s.focus
}
function allowMotion(){return live&&motion&&!working&&!partial&&!v.hidden&&!brushing()&&!document.hidden&&!root.querySelector('dialog[open]')&&(s.sway>0||palmMotion)}
function resetAnim(){
 palmMotion=null
 $('lift').classList.remove('held')
 cancelAnimationFrame(anim);anim=0;lastFrame=0;turnX=turnY=0;hasFrame=false
 if(h&&!partial)motion=new Motion(h,s)
 else motion=null
}
function scheduleAnim(dx=0,dy=0){
 if(!allowMotion())return
 turnX+=dx;turnY+=dy
 if(!anim)anim=requestAnimationFrame(tickMotion)
}
function tickMotion(t){
 anim=0
 if(!allowMotion()){lastFrame=0;return}
 const dt=lastFrame?Math.min(.075,Math.max(.002,(t-lastFrame)/1000)):1/60
 const moved=!!(turnX||turnY)
 const moving=motion.step(dt,turnX,turnY,s.wind*.01,s.sway*.01)
 if(palmMotion&&!palmMotion.step(moving?motion.points:h.points,dt))palmMotion=null
 const wake=moving||!!palmMotion
 turnX=turnY=0
 if(wake||hasFrame)v.stream(palmMotion?.points||(moving?motion.points:h.points))
 else if(moved)v.draw()
 hasFrame=wake
 lastFrame=wake?t:0
 if((moving&&!motion.held)||(palmMotion&&!palmMotion.held))scheduleAnim()
}
function palmUI(){
 $('handMode').hidden=tool!=='palm'||v.hidden
 for(const id of ['holdStyle','letGo']){
  const current=(id==='letGo')===live
  $(id).classList.toggle('active',current);$(id).setAttribute('aria-pressed',String(current))
 }
 if(tool!=='palm')return
 $('tip').textContent=live?'손을 떼면 다시 내려옵니다':'손을 떼면 모양이 남습니다'
 $('palmNote').textContent=live?'실시간 · 머리카락을 잡아 옆이나 위로 쓸어 보세요. 손을 놓으면 다시 떨어집니다. 모양을 남기려면 먼저 실시간을 멈추세요.':'정지 · 기본 자세에서 쓸어넘긴 모양이 작업에 저장됩니다. 한 번의 드래그는 한 번의 실행 취소로 되돌립니다.'
}
function liveUI(){
 palmUI()
 $('play').classList.toggle('on',live)
 $('play').setAttribute('aria-pressed',String(live))
 $('play').innerHTML=live?'<i></i>실시간':'<i></i>일시 정지'
 $('breeze').classList.toggle('on',s.wind>0)
 $('breeze').setAttribute('aria-pressed',String(!!s.wind))
 all('[data-focus]').forEach(b=>b.classList.toggle('active',+b.dataset.focus===s.focus))
}
function resumeMotion(){
 if(frame||partial)finish()
 if(v.hidden)showScalp(false)
 if(brushing()||tool==='tie')setTool('orbit')
 if(s.sway===0){s.sway=70;ui()}
 live=true;liveUI();lastFrame=0
}
function motionButtons(){
 $('holdStyle').onclick=()=>{live=false;resetAnim();liveUI();updateView()}
 $('letGo').onclick=()=>{resumeMotion();scheduleAnim()}
 $('toggleVeil').onclick=()=>{const old=snapshot();s.veil=s.veil?0:84;h.veil=s.veil;remember(old);ui();updateView()}
 $('play').onclick=()=>{
  if(live){live=false;lastFrame=0;liveUI()}
  else{resumeMotion();if(!motion.awake&&!s.wind&&tool!=='palm'&&!palmMotion)motion.shake();scheduleAnim()}
 }
 $('shake').onclick=()=>{resumeMotion();motion.shake();scheduleAnim()}
 $('breeze').onclick=()=>{
  const before=snapshot();resumeMotion();s.wind=s.wind?0:33;remember(before);ui();scheduleAnim()
 }
 const lift=$('lift')
 function hold(){resumeMotion();motion.lift();lift.classList.add('held');scheduleAnim()}
 function drop(){
  if(!lift.classList.contains('held'))return
  lift.classList.remove('held');if(!motion?.held)return;motion.drop();lastFrame=0;scheduleAnim()
 }
 lift.onpointerdown=e=>{if(e.button)return;e.preventDefault();lift.setPointerCapture(e.pointerId);hold()}
 lift.onlostpointercapture=lift.onpointercancel=lift.onpointerup=drop
 lift.oncontextmenu=e=>e.preventDefault()
 lift.onkeydown=e=>{if(!e.repeat&&['Enter',' '].includes(e.key)){e.preventDefault();hold()}}
 lift.onkeyup=e=>{if(['Enter',' '].includes(e.key))drop()}
 lift.onclick=e=>{if(!e.detail&&!motion?.held){resumeMotion();motion.drop();scheduleAnim()}}
 lift.onblur=drop;listen(window,'blur',drop)
 listen(document,'visibilitychange',()=>{lastFrame=0;if(document.hidden)drop();else scheduleAnim()})
 for(const b of all('[data-focus]'))b.onclick=()=>{if(s.focus!==+b.dataset.focus)change(()=>s.focus=+b.dataset.focus)}
 for(const el of all('dialog'))el.addEventListener('close',()=>{lastFrame=0;scheduleAnim()})
 $('pose').onclick=async()=>{
  const frozen=visiblePoints()
  const clone={...h,points:frozen}
  if(!(measure(clone).length<.001)){msg('길이 검증 실패');return}
  const out=archive(clone,d,tint,bind.roots===original.roots?null:bind.transform.elements)
  fileSave('Atelier-'+s.style+'-pose-'+h.count+'.npz',out)
  $('out').close()
 }
}
function studioPortrait(){
 portrait=true;v.yaw=7;v.pitch=4;v.center.set(0,268,23);v.frame=438;v.draw()
}

function snapshot(){return JSON.stringify({state:s,tint})}
function remember(old){
 if(old!==snapshot()){undo.push(old);if(undo.length>48)undo.shift();redo=[]}
 historyUI()
}
function historyUI(){$('undo').disabled=!undo.length;$('redo').disabled=!redo.length;$('clearStrokes').disabled=!s.strokes.length}
function rewind(from,to){
 if(!from.length||working||drag)return
 to.push(snapshot());const o=JSON.parse(from.pop());s=o.state;tint=o.tint
 if(tool==='tie'&&down())tool='orbit'
 ui();rebuild()
}
function showScalp(yes){
 v.showScalp(yes);palmUI();if(!yes)scheduleAnim();$('scalp').textContent=yes?'머리 보기':'두피 보기'
 $('scalp').classList.toggle('active',yes);$('scalp').setAttribute('aria-pressed',String(yes))
 handles()
}
function change(fn){const pre=snapshot();fn();remember(pre);ui();rebuild()}
const index=()=>presets.findIndex(a=>a[0]===s.style)
function look(i){
 if(v.hidden)showScalp(false)
 change(()=>{
  const old=s;s=preset(i)
  if(i===17)tint='#dfd9d0';else if(i>=12)tint=referenceColors[i-12]
  for(const k of ['diameter','elasticity','gravity','contact','air','sway','wind','veil',...fringeKeys])s[k]=old[k]
  if(tool!=='palm')tool='orbit'
  if(down()&&tool==='tie')tool='orbit'
  audition=false
 })
 home(true)
}
// The turnaround sheet has irregular gutters. Crop only the active cell
// at native resolution and leave the full sheet available in its dialog.
const refX=[0,285,566,831,1122],refY=[0,258,536,821,1056,1402]
const refAngles=[0,-90,180,90]
let comparison=null
function referenceSheet(){
 const sheet=$('bookImage')
 if(!sheet.hasAttribute('src'))sheet.src='data:image/webp;base64,'+LOOKBOOK
 return sheet
}
function cropReference(col){
 const row=index()-12,c=$('referenceCrop'),sheet=referenceSheet()
 if(!comparison||row<0||!sheet.naturalWidth)return
 comparison.col=col
 c.width=refX[col+1]-refX[col];c.height=refY[row+1]-refY[row]
 c.getContext('2d').drawImage(sheet,refX[col],refY[row],c.width,c.height,0,0,c.width,c.height)
 const name=presets[index()][1]
 $('compareTitle').textContent='3D · '+name
 all('[data-compare-angle]').forEach((button,i)=>{
  button.classList.toggle('active',i===col);button.setAttribute('aria-pressed',String(i===col))
  if(i===col)c.setAttribute('aria-label',name+' '+button.textContent+' 참고 이미지')
 })
}
function fitComparison(col=0){
 if(!comparison||index()<12||index()>16)return
 const host=$('viewport'),W=host.clientWidth,H=host.clientHeight,c=$('referenceCrop')
 if(!W||!H)return
 if(comparison.style!==s.style){
  // Measure once on entry so hair editing doesn't cause the framing to drift.
  const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity],p=h.points
  for(let i=0;i<p.length;i+=3)for(let j=0;j<3;j++){
   lo[j]=Math.min(lo[j],p[i+j]);hi[j]=Math.max(hi[j],p[i+j])
  }
  comparison.bounds=hi.map((x,i)=>x-lo[i])
  comparison.center=hi.map((x,i)=>(x+lo[i])*.5)
  comparison.style=s.style
 }
 cropReference(col)
 const [width,height,depth]=comparison.bounds
 // The painted hair fills a different fraction of each row's height.
 const fill=[.86,.84,.88,.87,.95][index()-12]
 const size=Math.min(H,W*c.height/c.width,W*height/(fill*(col%2?depth:width)))*.94
 c.style.height=size+'px'
 v.frame=height*Math.min(H,W/.88)/(size*fill)
 v.center.fromArray(comparison.center)
 v.yaw=refAngles[col];v.pitch=0;portrait=false
 v.resize()
}
function compareMode(on){
 if(on===!!comparison)return
 $('comparison').hidden=!on
 $('stage').classList.toggle('comparing',on)
 $('compareToggle').setAttribute('aria-pressed',String(on))
 $('ring').style.display='none'
 if(on){
  if(v.hidden)showScalp(false)
  const saved={yaw:v.yaw,pitch:v.pitch,frame:v.frame,center:v.center.clone()}
  comparison={saved,portrait,original:s.style,col:0}
  referenceSheet().decode().then(()=>fitComparison(0)).catch(()=>{
   compareMode(false);msg('참고 이미지를 열 수 없습니다.')
  })
 }else{
  const old=comparison;comparison=null
  if(old.original===s.style){Object.assign(v,old.saved);portrait=old.portrait}
  else home(true)
  v.resize()
 }
}
function home(orient=false){
 if(comparison)return fitComparison(comparison.col)
 portrait=false
 if(orient)v.yaw=[62,113,118,145,149,112,20,31,177,-26,25,38,-48,-28,-30,-42,-24,66][index()]
 v.pitch=5
 const i=index(),length=s.length*10
 const cam=[[545,207,-35],[566,181,-37],[616,167,-23],[536,200,-23],[584,172,-26],[408,303,-14],[477,228,10],[450,240,10],[692,119,0],[365,286,21],[342,293,25],[348,292,24],[340,300,20],[355,295,20],[440,250,20],[340,300,20],[680,155,10],[1210,-50,-68]][i]
 const grow=Math.max(0,length-preset(i).length*10)
 v.frame=i===17?cam[0]+grow*1.35:cam[0]+grow
 v.center.set(0,cam[1]-grow*.5,cam[2]);v.draw()
}
function handles(){
 const el=$('handles');if(v.hidden||tool!=='tie'||!h?.tie.length||!h.pin.some(Boolean)){el.replaceChildren();return}
 if(el.childElementCount!==h.tie.length)el.innerHTML='<span class="handle">✥</span>'.repeat(h.tie.length)
 h.tie.forEach((t,i)=>{const [x,y]=v.project(t);Object.assign(el.children[i].style,{left:x+'px',top:y+'px'})})
}
function updateView(){
 v.update(hasFrame||palmMotion?{...h,points:visiblePoints()}:h,editing()?paint.mask:s.mask,tint,audition)
}
function stats(){
 let m=measure(h)
 $('stat').textContent=fmt(m.count)+'가닥'+(h.tie.length?'  ·  묶임 '+(100*m.tied/m.count).toFixed(1)+'%':'')
 $('drift').textContent='길이 고정  ·  '+(m.length<.001?'오차 < 0.001 mm':'오차 '+m.length.toFixed(4)+' mm')
}
function rebuild(fast=false){
 if(frame)cancelAnimationFrame(frame)
 frame=0;const count=fast?Math.min(1536,+$('density').value):+$('density').value
 syncDistribution()
 h=generate(d,s,create(d,s,count));partial=fast
 resetAnim();updateView();if(!fast&&s.wind)scheduleAnim()
 if(!fast)stats()
 if(comparison&&comparison.style!==s.style)fitComparison(comparison.col)
}
function schedule(){
 if(frame)return
 frame=requestAnimationFrame(()=>{frame=0;rebuild(true)})
}
function finish(){if(frame||partial)rebuild();else stats()}
function sliders(host,keys,obj){
 const node=typeof host==='string'?$(host):host
 node.replaceChildren()
 for(const k of keys){
  const [label,min,max,unit]=k==='length'&&obj.style==='lumi'?['꼬리 길이',16,80,' cm']:specs[k]
  const row=document.createElement('label');row.className='slider'
  row.innerHTML='<span>'+label+'</span><input type="range" id="ctrl-'+k+'" min="'+min+'" max="'+max+'" value="'+obj[k]+'"><output></output>'
  const el=row.children[1];let start=snapshot()
  el.setAttribute('aria-label',label)
  if(fringeKeys.includes(k))el.setAttribute('aria-describedby','fringeHint')
  const refresh=()=>{
   row.lastChild.textContent=(k==='frameLength'&&!obj[k])?'해제':(k==='elasticity'?(obj[k]*.1).toFixed(1):k==='gravity'?(obj[k]*.01).toFixed(2):obj[k])+unit
   el.setAttribute('aria-valuetext',row.lastChild.textContent)
   if(obj===s)materialUI()
   el.style.setProperty('--fill',100*(obj[k]-min)/(max-min)+'%')
   $('lengthValue').textContent=s.length+' cm'+(s.frameLength?' / 옆 '+Math.min(s.frameLength,s.length)+' cm':'')
  };refresh()
  el.onfocus=el.onpointerdown=()=>start=snapshot()
  el.oninput=()=>{obj[k]=+el.value;refresh();if(obj===s){
   if(k==='veil'){h.veil=s.veil;veilUI();updateView()}else if(k==='wind'||k==='sway'){
    live=true;liveUI()
    if(!s.sway){resetAnim();updateView()}
    else{if(k==='wind'&&s.wind&&!s.sway){s.sway=70;const slider=$('ctrl-sway');slider.value=70;slider.nextSibling.textContent='70%';slider.style.setProperty('--fill','70%')}if(!s.wind&&k==='sway'&&motion&&!motion.awake)motion.shake();scheduleAnim()}
   }else schedule()
  }}
  el.onchange=()=>{if(obj===s){remember(start);start=snapshot();finish()}}
  const settleRange=()=>{if(obj===s&&(frame||partial)){remember(start);start=snapshot();finish()}}
  el.onpointercancel=el.onblur=settleRange
  el.onpointerup=()=>{if(obj===s&&(frame||partial))setTimeout(()=>{if(!closed)settleRange()},0)}
  node.append(row)
 }
}
function syncZones(){
 const obj=editing()?paint:s
 all('#zones button').forEach((b,i)=>{const mask=groups[i][1];b.classList.toggle('active',(mask&obj.mask)===mask)})
 $('highlight').classList.toggle('active',audition)
 $('highlight').textContent=audition?'색 숨기기':'색으로 확인'
}
function paintUI(){
 $('tint').value=tint
 all('#swatch button').forEach((el,j)=>el.classList.toggle('picked',colors[j]===tint))
 $('custom').classList.toggle('picked',!colors.includes(tint))
}
const fibreTypes=[[55,35],[79,40],[105,45]]
function materialUI(){
 const bend=Math.cbrt(flexCube(s.diameter,s.elasticity)*100/(s.gravity||1))
 $('explain').textContent=s.gravity?'중력과 굽힘 강성이 균형을 이루는 길이 약 '+(bend*.1).toFixed(1)+' cm':'중력을 껐습니다. 기본 곡률과 접촉이 남습니다.'
 all('[data-fiber]').forEach((el,i)=>el.classList.toggle('active',s.diameter===fibreTypes[i][0]&&s.elasticity===fibreTypes[i][1]))
}
function veilUI(){
 $('toggleVeil').textContent=s.veil?'보강 켜짐':'보강 꺼짐'
 $('toggleVeil').classList.toggle('off',!s.veil)
 $('toggleVeil').setAttribute('aria-pressed',String(!!s.veil))
}
function fringeUI(){
 const table=$('fringeRows')
 table.replaceChildren()
 for(const [key,name] of fringeRegions){
  const row=document.createElement('div'),region=document.createElement('strong')
  region.textContent=name
  row.className='fringeLine'
  sliders(row,[key+'Length',key],s)
  row.prepend(region)
  table.append(row)
 }
 for(const el of all('[data-band]')){
  const on=+el.dataset.band===s.napeBand
  el.classList.toggle('active',on)
  el.setAttribute('aria-pressed',String(on))
 }
}
function ui(){
 const eligible=index()>=12&&index()<=16
 $('compareToggle').disabled=!eligible
 $('compareToggle').title=eligible?'선택한 머리와 참고 이미지를 나란히 봅니다.':'아래 이미지 조형 스타일을 먼저 선택하세요.'
 if(!eligible&&comparison)compareMode(false)
 veilUI()
 fringeUI()
 sliders('veilControls',['veil'],s)
 historyUI();paintUI();syncZones();liveUI()
 for(const el of all('[data-style],[data-tool]')){
  const on=el.dataset.style?el.dataset.style===s.style:el.dataset.tool===tool
  el.classList.toggle('active',on);el.setAttribute('aria-pressed',String(on))
 }
 const b=editing(),free=down(),palm=tool==='palm',cut=tool==='cut'
 const tools=$('subhead').closest('.inset'),sidebar=tools.parentElement
 if(b&&tools!==sidebar.firstElementChild){sidebar.prepend(tools);sidebar.scrollTop=0}
 if(!b&&tools===sidebar.firstElementChild){$('volumeZones').after(tools);sidebar.scrollTop=0}
 $('subhead').textContent=cut?'커트':palm?'손으로 쓸기':b?(tool==='comb'?'빗질':'결 정돈'):free?'자연스러운 결':'묶음 조절'
 $('controls').hidden=b;$('brush').hidden=!b
 $('sectionTitle').textContent=cut?'커트할 영역':tool==='smooth'?'정돈할 영역':palm?'쓸어넘길 영역':b?'빗질할 영역':'묶을 영역'
 $('zones').parentElement.hidden=free&&!b
 $('release').hidden=b;$('release').textContent=free?'포니테일로 묶기':'풀기'
 const keys=free?[]:['height','shift']
 if(s.style==='braid')keys.push('pitch')
 if(['high','low','twin','half','lumi'].includes(s.style))keys.push('spread')
 if(s.style!=='source')keys.push('volume')
 if(s.style!=='bun')keys.push('wave')
 if(s.style!=='source')keys.push('framing')
 keys.push('loose')
 sliders('volumeControls',volumeKeys,s)
 sliders('bangsControls',['part','curtain','bangs','bangCut'],s)
 sliders('motionControls',['sway','wind'],s)
 sliders('physControls',['gravity','air','contact','diameter','elasticity'],s)
 sliders('controls',keys,s);sliders('lengthControls',['length','frameLength'],s);sliders('brushControls',palm?['palmSize','palmPower']:cut?['cutSize']:['size','strength'],paint)
 $('help').textContent=b?'모근 위치로 영역을 선택합니다. 묶인 가닥은 고무줄 아래에서만 편집됩니다.':'선택한 부위를 묶습니다. 단추를 끄면 해당 부위가 풀립니다. 고무줄까지 닿지 않는 가닥은 자동으로 빠집니다.'
 $('brushNote').textContent=cut?'원 가운데를 자를 높이에 맞추고 누르거나 옆으로 쓸어 주세요.':tool==='smooth'?'누르거나 쓸면 주변 가닥을 따라 결이 정돈됩니다.':''
 $('brushNote').hidden=!$('brushNote').textContent
 $('tip').textContent=cut?'클릭 또는 드래그로 커트   ·   Ctrl + Z로 취소':b?'드래그로 편집   ·   Alt + 드래그로 회전':tool==='tie'?'고무줄의 원을 끌어서 이동하세요':'드래그로 회전   ·   휠로 확대   ·   우클릭으로 이동'
 $('palmNote').hidden=!palm;palmUI()
 $('ring').classList.toggle('palm',palm)
 $('ring').classList.toggle('cut',cut)
 $('ring').style.display='none';$('viewport').style.cursor=brushing()?'crosshair':'grab'
 handles()
}
function setTool(t){
 if(working||drag)return
 if(v.hidden && t!=='orbit')showScalp(false)
 if(t==='tie'&&down())look(0)
 if(t==='tie'&&!s.mask)change(()=>s.mask=1023)
 const keepPlaying=live&&!brushing()&&t==='palm'
 tool=t;audition=false;if(brushing())live=false
 if(!keepPlaying)resetAnim()
 ui();updateView();if(keepPlaying||s.wind)scheduleAnim()
}
async function destination(name){
 if(typeof window.showSaveFilePicker!=='function')return null
 const ext=name.slice(name.lastIndexOf('.'))
 const mime=ext==='.json'?'application/json':ext==='.png'?'image/png':'application/octet-stream'
 try{return await window.showSaveFilePicker({suggestedName:name,types:[{description:'헤어 편집 '+ext,accept:{[mime]:[ext]}}]})}
 catch(e){if(e.name==='SecurityError'||e.name==='NotSupportedError')return null;throw e}
}
async function fileSave(name,part,type='application/octet-stream',handle){
 try{
  if(handle===undefined)handle=await destination(name)
  if(closed)return false
  if(!part)throw Error('파일을 만들지 못했습니다.')
  const file=new Blob([part],{type})
  if(handle){
   const fileStream=await handle.createWritable()
   try{await fileStream.write(file);await fileStream.close()}
   catch(e){await fileStream.abort().catch(()=>{});throw e}
   if(!closed)msg('저장 완료 · '+name)
  }else{
   const url=URL.createObjectURL(file),a=document.createElement('a')
   a.href=url;a.download=name;root.append(a);a.click();a.remove()
   setTimeout(()=>URL.revokeObjectURL(url),45000)
   msg('브라우저 다운로드 목록에서 확인하세요.')
  }
  return true
 }catch(e){if(!closed)msg(e.name==='AbortError'?'저장을 취소했습니다.':'저장 실패 · '+e.message);return false}
}
async function shot(){
 finish()
 const name='Atelier-'+s.style+'.png'
 let target
 try{target=await destination(name)}catch(e){msg(e.name==='AbortError'?'저장을 취소했습니다.':e.message);return}
 if(closed)return
 const c=document.createElement('canvas'),src=v.r.domElement
 c.width=src.width;c.height=src.height
 const ctx=c.getContext('2d');ctx.fillStyle='#e3dcd4';ctx.fillRect(0,0,c.width,c.height)
 const old=audition;audition=false;updateView();ctx.drawImage(src,0,0);audition=old;updateView()
 c.toBlob(x=>fileSave(name,x,'image/png',target),'image/png')
}
async function saveCurves(full){
 $('out').close();finish();busy('모발 데이터를 준비하고 있습니다…')
 try{
  const name='Atelier-'+s.style+'-'+(full?N:h.count)+'.npz'
  const target=await destination(name)
  if(closed)return
  await tick()
  let data=h
  if(full){
   data=create(d,s,N)
   for(let a=0;a<N;a+=4096){
    if(a+4096>=N){busy('모발 부피와 가닥 접촉 계산 중…');await tick()}
    generate(d,s,data,a,Math.min(a+4096,N))
    busy('전체 가닥 계산 중  '+Math.round(100*Math.min(a+4096,N)/N)+'%')
    await tick()
   }
  }
  const check=measure(data)
  if(!Number.isFinite(check.length)||check.length>.001)throw Error('길이를 검증하지 못해 저장을 취소했습니다.')
  busy('Blender용 곡선을 저장하고 있습니다…');await tick()
  await fileSave(name,archive(data,d,tint,bind.roots===original.roots?null:bind.transform.elements),'application/octet-stream',target)
 }catch(e){msg(e.name==='AbortError'?'저장을 취소했습니다.':e.message)}finally{if(!closed)busy('')}
}
function readState(o){
 if(!['TENSORA-ATELIER/1','TENSORA-ATELIER/2','TENSORA-ATELIER/3','TENSORA-ATELIER/4','TENSORA-ATELIER/5'].includes(o.schema)||!/^#[a-f0-9]{6}$/i.test(o.tint))throw Error('Hair Atelier 작업 파일을 선택해 주세요.')
 if(o.model!==model)throw Error('먼저 같은 모델을 열어 주세요. '+String(o.model).slice(0,80))
 const n=presets.findIndex(a=>a[0]===o.state?.style);if(n<0)throw Error('스타일을 확인해 주세요.')
 const b=preset(n)
 for(const k of Object.keys(b)){
  if(k==='style'||k==='strokes')continue
  const x=o.state[k]??physicalDefaults[k]??b[k];let [,a,z]=specs[k]||['',0,1023]
  if(n===17&&k==='length')z=80
  if(!Number.isInteger(x)||x<a||x>z)throw Error('작업 설정을 확인해 주세요.')
  b[k]=x
 }
 Object.assign(b,readFringe(o.state))
 if(o.schema==='TENSORA-ATELIER/1')b.bangs=0
 const strokes=o.state.strokes
 if(!Array.isArray(strokes)||strokes.length>5000||strokes.some(a=>!Array.isArray(a)||a.length!==9||!a.every(x=>Number.isFinite(x)&&Math.abs(x)<4096)||a[6]<=0||a[6]>100||![0,1,2,3].includes(a[8])))throw Error('손질 데이터를 확인해 주세요.')
 b.strokes=strokes
 if(v.hidden)showScalp(false)
 change(()=>{s=b;tint=o.tint;tool='orbit';audition=false});home(true)
}
async function load(file){
 if(working&&h)return
 const generation=++activeLoad
 busy('헤드와 모근을 맞추고 있습니다…')
 try{
  if(file?.name.toLowerCase().endsWith('.json')){readState(JSON.parse(await file.text()));return}
  const bytes=file?await file.arrayBuffer():headBytes()
  if(closed||generation!==activeLoad)return
  bind=await v.load(bytes,original,!!file)
  if(closed||generation!==activeLoad)return
  current=file===studioModel&&!!studioModel
  distribution=-1
  model=file?.name||'Example C'
  $('headName').textContent=current?(bind.body?'현재 전신 모델':'현재 얼굴 모델'):model==='Example C'?'기본 모델':model
  $('headName').title=$('headName').textContent
  if(current&&session.name)$('headName').title='스튜디오의 '+(bind.body?'전신':'얼굴')+' · 정지 자세'
  $('loading').dataset.roots=String(bind.roots.length/3)
  $('loading').dataset.rms=String(bind.rmsMM)
  undo=[];redo=[];audition=false
  ui();rebuild();if(s.style==='down')studioPortrait();else home(true)
  if(file&&!current)msg((bind.body?'바디':'헤드')+'에 모근 128,577개 연결  ·  정지 자세')
 }catch(e){if(!h)throw e;msg('열기 실패  ·  '+e.message)}
 finally{busy('')}
}
function wire(){
 const note=document.createElement('p');note.id='palmNote';note.hidden=true
 $('brushControls').before(note)
 const info=document.createElement('p');info.id='brushNote';$('brushControls').after(info)
 const click=(id,fn)=>$(id).onclick=fn
 click('compareToggle',()=>compareMode(!comparison))
 click('compareClose',()=>compareMode(false))
 all('[data-compare-angle]').forEach((button,i)=>button.onclick=()=>fitComparison(i))
 click('volumeReset',()=>change(()=>{for(const key of volumeKeys)s[key]=0}))
 function bookZoom(wide){
  $('bookImage').classList.toggle('wide',wide)
  $('zoomBook').setAttribute('aria-pressed',String(wide))
  $('zoomBook').textContent=wide?'맞춤':'확대'
  const pos=clamp(index()-12,0,4)
  $('bookScroll').scrollTo(0,$('bookImage').clientHeight*refY[pos]/1402)
 }
 click('lookbookButton',()=>{
  referenceSheet()
  $('lookbook').showModal();bookZoom(false)
  $('bookImage').decode().then(()=>{if($('lookbook').open&&!$('bookImage').classList.contains('wide'))bookZoom(false)}).catch(()=>msg('참고 이미지를 열 수 없습니다.'))
 })
 click('zoomBook',()=>bookZoom(!$('bookImage').classList.contains('wide')))
 const brief={4:'세 갈래 땋기',14:'레이어드 로브',16:'머메이드'}
 ;[17,8,1,0,4,5,12,13,14,15,16].forEach(i=>{
  const [key,label]=presets[i]
  const el=document.createElement('button')
  el.innerHTML='<img alt="" src="data:image/webp;base64,'+THUMBS[i]+'">'+(brief[i]||label)
  el.dataset.index=i;el.dataset.style=key;el.title=label;el.setAttribute('aria-label',label);el.onclick=()=>look(i);$(i===17?'lumiLook':i>=12?'photoLooks':'looks').append(el)
 })
 for(let c of colors){const el=document.createElement('button');el.style.background=c;el.title=c;el.onclick=()=>{const old=snapshot();tint=c;remember(old);paintUI();updateView()};$('swatch').append(el)}
 let before
 $('tint').onclick=()=>before=snapshot()
 $('tint').oninput=e=>{if(!before)before=snapshot();tint=e.target.value;paintUI();updateView()}
 $('tint').onchange=()=>{if(before)remember(before);before=null}
 for(const [label,bits] of groups){
  const el=document.createElement('button');el.textContent=label
  el.onclick=()=>{
   const o=editing()?paint:s,old=snapshot()
   o.mask=(o.mask&bits)===bits?o.mask&~bits:o.mask|bits
   if(!o.mask)msg('영역 선택을 해제했습니다. 원하는 부위를 눌러 주세요.')
   syncZones()
   if(o===s){remember(old);rebuild()}else updateView()
  };$('zones').append(el)
 }
 motionButtons()
 click('still',()=>{const old=snapshot();s.wind=0;remember(old);resetAnim();ui();updateView()})
 const backDetail=()=>{
  compareMode(false)
  showScalp(false);portrait=true
  v.yaw=s.style==='bun'?179:119;v.pitch=-5
  v.center.set(0,249,s.style==='bun'?-22:1);v.frame=226;v.draw()
 }
 click('napeView',backDetail)
 click('fringeReset',()=>change(()=>Object.assign(s,fringeDefaults)))
 click('onlyNape',()=>{
  change(()=>Object.assign(s,{edge:0,burn:0,ear:0,nape:s.nape||fringeDefaults.nape,napeBand:1}))
  backDetail()
 })
 for(const el of all('[data-band]'))el.onclick=()=>{
  if(s.napeBand!==+el.dataset.band)change(()=>s.napeBand=+el.dataset.band)
 }
 click('frontView',()=>{compareMode(false);showScalp(false);portrait=true;v.yaw=-26;v.pitch=13;v.center.set(0,313,33);v.frame=306;v.draw()})
 click('scalp',()=>showScalp(!v.hidden))
 click('defaultPhys',()=>change(()=>{for(let k of ['diameter','elasticity','gravity','air','contact'])s[k]=physicalDefaults[k]}))
 all('[data-fiber]').forEach((el,i)=>el.onclick=()=>change(()=>{[s.diameter,s.elasticity]=fibreTypes[i]}))
 click('highlight',()=>{audition=!audition;syncZones();updateView()})
 click('clearStrokes',()=>change(()=>s.strokes=[]))
 click('release',()=>look(down()?0:8));click('reset',()=>{change(()=>{s=preset(index());tint=index()===17?'#dfd9d0':referenceColors[index()-12]||colors[2];paint.mask=1023;audition=false});home(true)})
 click('undo',()=>rewind(undo,redo));click('redo',()=>rewind(redo,undo))
 click('open',()=>$('file').click());$('file').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)load(f)}
 click('question',()=>$('about').showModal());click('demo',()=>{$('about').close();load()})
 click('shot',shot);click('image',()=>{$('out').close();shot()})
 click('applyStudio',()=>close('apply'));click('returnModel',()=>load(studioModel));click('removeStudio',()=>close('remove'));click('closeStudio',()=>close('close'))
 click('save',()=>fileSave('Atelier-'+s.style+'.atelier.json',JSON.stringify(studioState()),'application/json'))
 click('export',()=>{finish();$('outNote').textContent=model==='Example C'?'기본 헤드는 NPZ를 Open-Salon.cmd 위에 놓으세요.':'사용한 원본 GLB와 NPZ를 함께 Open-Salon.cmd 위에 놓으세요.';$('out').showModal()})
 click('preview',()=>saveCurves(false));click('full',()=>saveCurves(true))
 all('.close').forEach(el=>el.onclick=()=>el.closest('dialog').close())
 click('hairPortrait',()=>{compareMode(false);portrait=false;v.pitch=3;v.frame=585;v.center.set(0,292,-31);v.draw()})
 click('home',()=>home(true));$('density').onchange=()=>rebuild()
 all('[data-angle]').forEach(el=>el.onclick=()=>{const a=el.dataset.angle;if(portrait&&a!=='0')home(false);v.yaw=a==='top'?0:+a;v.pitch=a==='top'?87:1;v.draw()})
 all('[data-tool]').forEach(el=>el.onclick=()=>setTool(el.dataset.tool))
 listen(root,'keydown',e=>{
  e.stopPropagation()
  if(working||drag||root.querySelector('dialog[open]')||e.target.closest?.('input[type=text],textarea'))return
  if(e.key==='Escape'){e.preventDefault();if(comparison)compareMode(false);else close('close');return}
  const k=e.key.toLowerCase()
  if(e.ctrlKey||e.metaKey){
   if(k==='z'||k==='y'){e.preventDefault();(k==='y'||e.shiftKey?$('redo'):$('undo')).click()}
   if(k==='s'){e.preventDefault();$('save').click()}
  }else if(!e.altKey){const t={v:'orbit',t:'tie',h:'palm',b:'comb',c:'cut',s:'smooth'}[k];if(t)setTool(t)}
 })
 const area=$('stage');area.ondragover=e=>e.preventDefault();area.ondrop=e=>{e.preventDefault();if(!working&&e.dataTransfer.files[0])load(e.dataTransfer.files[0])}
}
function gesture(){
 const a=$('viewport'),pts=new Map()
 a.oncontextmenu=e=>e.preventDefault()
 function xy(e){const rect=a.getBoundingClientRect();return [e.clientX-rect.left,e.clientY-rect.top]}
 const radius=type=>type==='cut'?paint.cutSize:type==='palm'?paint.palmSize:paint.size
 function strokeAt(hit,move){
  if(s.strokes.length>=5000){msg('손질 기록이 가득 찼습니다. 작업을 저장해 주세요.');return 0}
  const mode=drag.type==='cut'?3:drag.type==='smooth'?1:0
  const delta=mode===1?[paint.strength/100,0,0]:mode===3?move.toArray():move.clone().multiplyScalar(paint.strength*.015).toArray()
  const stroke=[...hit.toArray(),...delta,radius(drag.type),paint.mask,mode]
  const touched=brush(h,stroke)
  if(touched)s.strokes.push(stroke)
  return touched
 }
 function ring(x,y){
  const r=$('ring');const diameter=radius(tool)*2/v.unit
  Object.assign(r.style,{width:diameter+'px',height:diameter+'px',left:x+'px',top:y+'px',display:editing()?'block':'none'})
 }
 a.onwheel=e=>{e.preventDefault();v.frame=clamp(v.frame*Math.exp(e.deltaY*.001),96,s.style==='lumi'?1500:1200);v.draw();ring(...xy(e))}
 a.onpointerleave=()=>{$('ring').style.display='none'}
 // Sample the palm once, then bend the same locks from the start pose.
 // Recording one displacement per gesture makes replay independent of
 // pointer event frequency and preserves the pre-contact edit cache.
 function catchPalm(x,y){
  const visible=visiblePoints(),r=paint.palmSize,mask=paint.mask
  const hit=v.pick({...h,points:visible},x,y,mask,r)
  if(!hit)return
  const stroke=[...hit.toArray(),0,0,0,r,mask,2]
  const source=drag.live?visible:(h.preContact||h.points)
  const grip=gripPalm(h,source,stroke)
  if(!grip.length)return
  Object.assign(drag,{hit,origin:[x,y],stroke,grip,base:drag.live?null:h.points.slice()})
 }
 function sweep(x,y){
  drag.attempt=true
  if(!drag.hit)catchPalm(drag.x,drag.y)
  if(!drag.hit)return
  const {origin,hit,stroke,grip,base}=drag
  const delta=palmDelta(v,hit,x-origin[0],y-origin[1],paint.palmPower)
  if(drag.live){
   if(!drag.playback){
    drag.playback=palmMotion=new PalmMotion(h,grip,s)
    palmMotion.points.set(hasFrame?motion.points:h.points)
   }
   drag.playback.move(delta,performance.now())
   scheduleAnim()
  }else{
   stroke.splice(3,3,...delta)
   h.points.set(base)
   drag.moved=bendPalm(grip,h.preContact||base,h.points,...delta)
   v.stream(h.points)
  }
 }
 function pair(){let [[x,y],[u,w]]=Array.from(pts.values());return [(x+u)/2,(y+w)/2,Math.hypot(x-u,y-w)]}
 a.onpointerdown=e=>{
  if(working||e.button>2)return
  e.preventDefault();a.setPointerCapture(e.pointerId)
  const [x,y]=xy(e);pts.set(e.pointerId,[x,y])
  if(pts.size>1){
   stop();drag={type:'pair',p:pair()};return
  }
  let type=e.button===2||e.shiftKey?'pan':v.hidden||e.button===1||e.altKey?'orbit':tool
  let hit=null
  if(type==='tie'){
   let distance=1e9
   for(let b of h.tie){let [mx,my]=v.project(b);distance=Math.min(distance,Math.hypot(x-mx,y-my))}
   if(distance>42)type='orbit'
  }
  if(type==='comb'||type==='smooth'||type==='cut')hit=v.pick(h,x,y,paint.mask,radius(type))
  drag={type,x,y,id:e.pointerId,hit,old:snapshot(),offset:s.strokes.length,moved:0,attempt:false}
  if(type==='cut')drag.beforeLength=h.len.slice()
  if(type==='smooth')drag.beforeShape=h.points.slice()
  if(type==='palm'){
   if(!live&&s.strokes.length>=5000){msg('손질 기록이 가득 찼습니다.');drag=null;return}
   if(!live&&hasFrame){resetAnim();updateView()}
   drag.live=live
   a.style.cursor='grabbing';catchPalm(x,y)
  }
  ring(x,y)
 }
 a.onpointermove=e=>{
  const [x,y]=xy(e);ring(x,y)
  if(pts.has(e.pointerId))pts.set(e.pointerId,[x,y])
  if(!drag||working)return
  if(drag.type==='pair'){
   if(pts.size<2)return
   const p=pair(),q=drag.p;v.center.sub(v.move(p[0]-q[0],p[1]-q[1]))
   v.frame=clamp(v.frame*q[2]/Math.max(5,p[2]),96,s.style==='lumi'?1500:1200);drag.p=p;v.draw();return
  }
  if(e.pointerId!==drag.id)return
  let dx=x-drag.x,dy=y-drag.y
  if(dx*dx+dy*dy<1)return
  switch(drag.type){
   case 'palm':sweep(x,y);break
   case 'pan':v.center.sub(v.move(dx,dy));v.draw();break
   case 'orbit':{
    const oldPitch=v.pitch;v.yaw-=dx*.43;v.pitch=clamp(v.pitch+dy*.37,-85,87)
    if(comparison){
     const col=((Math.round(-v.yaw/90)%4)+4)%4
     if(col!==comparison.col)cropReference(col)
    }
    if(allowMotion())scheduleAnim(-dx*.43*Math.PI/180,(v.pitch-oldPitch)*Math.PI/180)
    else v.draw()
    break
   }
   case 'tie':{
    if(drag.a===undefined){drag.a=s.height;drag.b=s.shift}
    drag.a=clamp(drag.a-dy*v.unit*.48,-47,62)
    const side=Math.cos(v.yaw*Math.PI/180)>=0?1:-1
    drag.b=clamp(drag.b+dx*v.unit*.52*side,-28,28)
    s.height=Math.round(drag.a);s.shift=Math.round(drag.b)
    for(let key of ['height','shift']){
     const el=$('ctrl-'+key);el.value=s[key];el.nextSibling.textContent=s[key]+'°'
     el.style.setProperty('--fill',100*(s[key]-el.min)/(el.max-el.min)+'%')
    }
    schedule();break
   }
   default:{
    const move=v.move(dx,dy),R=radius(drag.type)
    drag.attempt=true
    if(!drag.hit)drag.hit=v.pick(h,drag.x,drag.y,paint.mask,R)
    if(!drag.hit){
     // Crossing the silhouette in a single event can start outside the hair.
     if(drag.type==='comb')break
     drag.hit=v.pick(h,x,y,paint.mask,R)
     if(!drag.hit)break
     drag.moved+=strokeAt(drag.hit,move)
     if(drag.moved)updateView()
     break
    }
    const times=Math.min(drag.type==='cut'?24:5,Math.max(1,Math.ceil(move.length()/Math.min(R*.4,10))))
    const step=move.clone().divideScalar(times)
    let count=0
    for(let i=0;i<times;i++){
     count+=strokeAt(drag.hit,drag.type==='cut'?move:step)
     drag.hit.add(step)
    }
    if(drag.type==='cut')count+=strokeAt(drag.hit,move)
    if(count){drag.moved+=count;updateView()}
    else drag.hit=null
   }
  }
  drag.x=x;drag.y=y
 }
 function stop(tap=false){
  if(!drag)return
  // Apply a tap only on release, so a second finger can begin a pinch safely.
  if(tap&&!drag.attempt&&(drag.type==='cut'||drag.type==='smooth')){
   drag.attempt=true
   if(drag.hit)drag.moved=strokeAt(drag.hit,v.move(0,0))
  }
  if(drag.type==='palm'){
   a.style.cursor='grab'
   if(drag.playback){drag.playback.release(performance.now());lastFrame=0;scheduleAnim()}
   if(drag.moved)s.strokes.push(drag.stroke)
   if(drag.attempt&&!drag.hit)msg('풀린 가닥이나 고무줄 아래를 잡고 쓸어 보세요.')
   drag.attempt=false
  }
  if(comparison&&drag.type==='orbit')fitComparison(comparison.col)
  if(drag.old){
   if(drag.attempt&&!drag.moved)msg('선택한 영역에서 풀린 가닥이나 고무줄 아래를 손질해 주세요.')
   remember(drag.old)
   if(drag.type==='tie')finish()
   if(drag.type==='cut'&&drag.moved){
    rebuild()
    let shortened=0
    for(let m=0;m<h.count;m++)if(h.len[m]<drag.beforeLength[m]-.00015)shortened++
    msg(shortened?fmt(shortened)+'가닥 커트 · 실행 취소로 복구할 수 있습니다.':'이 높이에서 잘리는 가닥이 없습니다.')
   }else if(drag.moved){
    finishStroke(h,s,drag.offset);resetAnim();updateView();stats()
    if(drag.type==='smooth'){
     let moved=0
     const old=drag.beforeShape,p=h.points
     for(let i=0;i<p.length;i+=195){
      for(let j=i+3;j<i+195;j+=3){
       if((p[j]-old[j])**2+(p[j+1]-old[j+1])**2+(p[j+2]-old[j+2])**2>.01){moved++;break}
      }
     }
     msg(moved?fmt(moved)+'가닥의 결이 달라졌습니다.':'결이 거의 같습니다. 반경이나 강도를 높여 보세요.')
    }
   }
  }
  drag=null
 }
 function up(e){pts.delete(e.pointerId);if(!pts.size)stop(e.type==='pointerup');if(e.pointerType==='touch')$('ring').style.display='none'}
 a.onpointerup=a.onlostpointercapture=a.onpointercancel=up
 listen(window,'blur',()=>{pts.clear();stop()})
}
busy('헤어 편집 · 모근 128,577개를 준비하고 있습니다…')
await tick()
try{
 v=new View($('viewport'),session.optics===true);v.onDraw=handles
 original=parse(raw());initSurface(decode(FIELD))
 if(matchMedia('(max-width:760px)').matches)$('density').value='3072'
 s=preset(17);tint='#dfd9d0'
 wire();gesture()
 await load(studioModel||undefined)
 if(session.project){readState(session.project);undo=[];redo=[];historyUI()}
 controls()
 observer=new ResizeObserver(()=>{if(!closed){if(comparison)fitComparison(comparison.col);else v.resize()}})
 observer.observe($('viewport'))
 $('closeStudio').focus({preventScroll:true})
 return {destroy,close:()=>close('close'),get working(){return working}}
}catch(error){destroy();throw error}
}
