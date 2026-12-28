const t=(...args)=>window.GNM_LANG.t(...args);
const $=id=>document.getElementById(id);
const labels={torso:'몸통',neck:'목',head:'머리',right_arm:'오른팔',left_arm:'왼팔',right_leg:'오른 다리',left_leg:'왼 다리',
 left_palm:'왼손 전체',right_palm:'오른손 전체',right_foot:'오른발',left_foot:'왼발',eyes:'양쪽 눈',left_eye:'왼눈',right_eye:'오른눈',nose_region:'코',
 ears:'귀',mouth:'입 전체',upper_lip:'윗입술',lower_lip:'아랫입술',tongue:'혀',teeth:'치아',gums:'잇몸',scleras:'공막',irises:'홍채',pupils:'동공',skin:'피부',
 mouth_sock:'구강',upper_teeth_and_gums:'윗니와 잇몸',lower_teeth_and_gums:'아랫니와 잇몸',forehead_region:'이마',chin_region:'턱',eye_sockets:'눈구멍',eye_exteriors:'각막',eye_interiors:'안구 내부',
 left_eye_region:'왼쪽 눈가',right_eye_region:'오른쪽 눈가',lower_face_region:'하안면',left:'왼쪽',right:'오른쪽',left_hand:'왼손',right_hand:'오른손',left_forearm:'왼쪽 아래팔',right_forearm:'오른쪽 아래팔',skin_exterior:'피부 외면',feet_bases:'발바닥'};
const word={hips:'골반',spine:'척추',neck:'목',head:'머리',eye:'눈',arm:'위팔',leg:'허벅지',elbow:'팔꿈치',shoulder:'어깨',hand:'손목',thumb:'엄지',index:'검지',middle:'중지',ring:'약지',pinky:'새끼',knee:'무릎',foot:'발목',toe:'발가락',base:'기저부',left:'왼쪽',right:'오른쪽',brow:'눈썹',temple:'관자놀이',orbital:'눈가',zygomatic:'광대',cheek:'볼',parotid:'귀밑',infraorbital:'눈 밑',lip:'입술',upper:'위',lower:'아래',region:'영역',body:'체형',face:'얼굴',teeth:'치아',skel:'골격',pupils:'동공',tongue:'혀'};
const label=s=>s.split('_').map(x=>t(word[x]||x)).join(' ');
const option=(el,v,text)=>el.add(new Option(t(text),v));
const sections=['전체','왼쪽 눈가','오른쪽 눈가','하안면','혀·동공','형태','발가락'];
function toeLabel(name){
 const [side,,digit,action]=name.split('_');
 return [t(side==='Left'?'왼발':'오른발'),
  t(({Big:'엄지발가락',Second:'둘째 발가락',Third:'셋째 발가락',Fourth:'넷째 발가락',Little:'새끼발가락'})[digit]),
  t(({Lift:'들기',Down:'내리기',Curl:'구부리기',Spread:'벌리기'})[action])].join(' ');
}
function category(i,s,total){
 if(s.includes('_Toe_'))return 6;
 if(i>=total)return 5;
 if(s.startsWith('left_eye'))return 1;
 if(s.startsWith('right_eye'))return 2;
 return s.startsWith('lower_face')?3:4;
}
function expressionMap(data,rig,ids){
 const {channels,presets}=data;
 if(data.version!==1||rig.exprCount!==383||!Array.isArray(channels)||channels.length!==rig.exprCount||
    new Set(channels).size!==channels.length||!channels.every((name,i)=>typeof name==='string'&&name&&name===rig.names[i])||
    !Array.isArray(presets)||presets.length!==ids.length||!presets.every((p,i)=>p.id===ids[i]&&
     Array.isArray(p.weights)&&p.weights.length===channels.length&&p.weights.every(w=>Number.isFinite(w)&&Math.abs(w)<=3)))return null;
 return new Map(presets.map(p=>[p.id,p.weights]));
}
export function rigDesk({req,viewport,safe,onChange,onFailure}){
 let rig=null,seq=0,loading=false,ready=false,edited=false;
 const part=$('rigPart'),joint=$('rigBone'),channel=$('rigKey'),group=$('rigGroup'),amount=$('rigValue'),find=$('rigSearch'),isolate=$('rigSolo'),toggle=$('rigToggle');
 const preset=$('rigPreset'),strength=$('rigStrength'),presetError=$('rigPresetError');
 const presetIds=[...preset.options].map(o=>o.value).filter(id=>id!=='neutral'&&id!=='custom');
 let expressions=null,pendingSaved=null;
 const motion=$('rigMotion'),play=$('rigPlay'),info=$('rigMotionInfo');
 let library=null,animation=0;
 function buildGroups(){
  const current=preset.value;
  preset.querySelectorAll('optgroup').forEach(el=>el.remove());
  if(!library)return;
  const names=new Map([...preset.options].map(o=>[o.value,o.text]));
  const groups=new Map();
  for(const row of library.combos){
   const eye=names.get(row.eye),mouth=names.get(row.mouth);
   const key=row.pick?t('추천'):t('실험')+' · '+eye;
   if(!groups.has(key)){
    const group=document.createElement('optgroup');group.label=key;
    groups.set(key,group);preset.append(group);
   }
   groups.get(key).append(new Option(row.id+' · '+eye+' + '+mouth+' · '+row.level+'%'+(row.risk?' ⚠':''),row.id));
  }
  preset.value=current;
 }
 function updateMotion(){
  const empty=!rig?.weights.slice(0,383).some(Boolean);
  motion.disabled=!library;motion.options[1].disabled=empty;
  if(empty&&motion.value==='pulse')motion.value='';
  play.disabled=!motion.value;
  play.textContent=t(animation?'정지':'재생');
  $('rigRisk').hidden=!library?.combos.find(r=>r.id===preset.value)?.risk;
  info.textContent=motion.value==='demo'||motion.value==='speech'?'Tears of Steel · CC BY 3.0':
   motion.value==='library'?t('각 표정을 별도 클립으로 저장합니다.'):empty?t('표정을 선택하면 2초 모션을 만들 수 있습니다.'):'';
 }
 function stop(){
  if(animation){cancelAnimationFrame(animation);animation=0;rig.deform()}
  updateMotion();
 }
 motion.onchange=()=>{stop();edited=true;onChange()};
 play.onclick=()=>{
  if(animation)return stop();
  const mode=motion.value,track=library.tracks[mode],start=performance.now();
  const {pulse,bank}=library,duration=track?(track.frames.length/383-1)/track.fps:pulse[3]*(mode==='library'?bank.length:1);
  const original=rig.weights.slice(0,383);
  let last=-100;
  function tick(now){
   const time=Math.max(0,(now-start)/1000);
   if(time>=duration)return stop();
   animation=requestAnimationFrame(tick);
   if(now-last<32)return;
   last=now;
   const id=mode==='library'?bank[Math.floor(time/pulse[3])]:null;
   const local=time%pulse[3],scale=Math.min(1,local/pulse[1],(pulse[3]-local)/(pulse[3]-pulse[2]));
   const values=id?expressions.get(id):original;
   const pos=track?time*track.fps:0,index=Math.floor(pos),mix=pos-index;
   try{
    for(let i=0;i<383;i++){
     const k=index*383+i;
     rig.weights[i]=track?track.frames[k]*(1-mix)+track.frames[k+383]*mix:values[i]*scale;
    }
    rig.deform();
   }finally{original.forEach((v,i)=>{rig.weights[i]=v})}
   info.textContent=(id?preset.querySelector('[value="'+id+'"]').text+' · ':'')+time.toFixed(1)+' / '+duration+' s';
  }
  animation=requestAnimationFrame(tick);updateMotion();
 };
 const xyz=['X','Y','Z'].map(k=>$('rig'+k));
 function showPreset(){
  updateMotion();
  preset.disabled=!expressions;
  strength.disabled=!expressions?.has(preset.value);
  $('rigStrengthOut').textContent=strength.disabled?'—':strength.value+'%';
 }
 async function loadPresets(){
  const stamp=seq;
  presetError.hidden=true;
  try{
   const data=await (await req('expressions')).json();
   if(stamp!==seq)return;
   expressions=expressionMap(data,rig,presetIds);
   if(expressions){
    showPreset();
    const lib=await (await req('expression-motion')).json();
    if(stamp!==seq)return;
    if(JSON.stringify(lib.channels)!==JSON.stringify(data.channels)||lib.combos.length!==90||
       !lib.combos.every(r=>r.weights.length===383&&r.weights.every(Number.isFinite)))throw Error();
    for(const track of Object.values(lib.tracks)){
     track.frames=new Float32Array(Uint8Array.from(atob(track.frames),c=>c.charCodeAt(0)).buffer);
    }
    for(const r of lib.combos)expressions.set(r.id,r.weights);
    library=lib;buildGroups();
   }
  }catch{
   if(stamp!==seq)return;
   library=null;
  }
  presetError.hidden=!!library;
  presetError.querySelector('small').textContent=t(expressions?'추가 표정과 모션을 불러올 수 없습니다.':'기본 표정을 불러올 수 없습니다. 블렌드셰이프는 직접 조절할 수 있습니다.');
  if(pendingSaved&&stamp===seq){
   if([...preset.options].some(o=>o.value===pendingSaved.preset))preset.value=pendingSaved.preset;
   strength.value=String(pendingSaved.strength??100);
   if(pendingSaved.motion&&[...motion.options].some(o=>o.value===pendingSaved.motion))motion.value=pendingSaved.motion;
   pendingSaved=null;
  }
  showPreset();
 }
 function deform(){stop();rig.deform();edited=true;onChange()}
 function applyPreset(){
  if(!rig||!expressions)return;
  const weights=expressions.get(preset.value);
  if(preset.value==='neutral'){
   rig.weights.fill(0,0,rig.exprCount);strength.value=100;
  }else if(weights){
   const scale=+strength.value/100;
   weights.forEach((w,i)=>{rig.weights[i]=w*scale});
  }else return;
  showPreset();shape();deform();
 }
 preset.onchange=()=>{if(/^E\d+$/.test(preset.value))strength.value=100;applyPreset()};
 strength.oninput=applyPreset;
 $('rigRetry').onclick=loadPresets;
 function panel(v){
  $('rigPane').hidden=!v;document.querySelector('aside').classList.toggle('editing',v);
  toggle.setAttribute('aria-pressed',v);$('meshTab').setAttribute('aria-pressed',!v);
 }
 function close(){
  stop();edited=false;pendingSaved=null;motion.value='';library=null;buildGroups();
  seq++;loading=false;ready=false;$('rigTabLabel').textContent=t('부위 · 리깅');toggle.disabled=true;
  expressions=null;presetError.hidden=true;showPreset();
  if(rig){viewport().closeRig();rig=null}
  panel(false);
 }
 function select(){
  isolate.disabled=!part.value;if(!part.value)isolate.checked=false;
  rig.select(part.value,isolate.checked);
 }
 function bone(){
  xyz.forEach((el,i)=>{el.value=rig.angles[+joint.value][i];$(el.id+'Out').textContent=el.value+'°'});
  joint.title=rig.joints[+joint.value];
 }
 function shape(){
  amount.disabled=!channel.value;
  const name=rig.names[+channel.value],skeletal=name?.startsWith('skel_'),toe=name?.includes('_Toe_');
  amount.min=toe?0:skeletal?-.35:-3;amount.max=toe?1:(skeletal ? .35 : 3);
  amount.value=channel.value?rig.weights[+channel.value]:0;
  $('rigWeight').textContent=(+amount.value).toFixed(2);
  $('rigZero').disabled=!channel.value;
 }
 function filter(){
  const old=channel.value,q=find.value.toLowerCase().trim();channel.replaceChildren();
  rig.names.forEach((s,i)=>{
   const c=category(i,s,rig.exprCount);
   if(group.value&&+group.value!==c)return;
   const title=c===6?toeLabel(s):s;
   if(q&&!((s+' '+title+' '+label(s)+' '+t(sections[c])).toLowerCase().includes(q)))return;
   option(channel,i,title);
  });
  if(old&&[...channel.options].some(o=>o.value===old))channel.value=old;
  if(!channel.length)option(channel,'','검색 결과 없음');
  shape();
 }
 function pick(key,b){
  part.value=key;joint.value=String(b);bone();select();
  const region=key==='left_eye'?1:key==='right_eye'?2:['mouth','upper_lip','lower_lip','chin_region','nose_region'].includes(key)?3:['tongue','pupils'].includes(key)?4:0;
  if(region||group.value){group.value=region?String(region):'';find.value='';filter()}
 }
 function stats(){
  $('rigStats').textContent=t('{0}개 관절',rig.joints.length)+(rig.jointCount>rig.joints.length?' + '+t('보조 {0}',rig.jointCount-rig.joints.length):'');
  $('rigStats2').textContent=t('표정 {0}  ·  형태 {1}',rig.exprCount,rig.names.length-rig.exprCount);
 }
 window.addEventListener('gnm:language',()=>{
  // The app translates the original option labels in its own language listener.
  queueMicrotask(()=>{buildGroups();updateMotion()});
  $('rigTabLabel').textContent=t(loading?'준비 중…':'부위 · 리깅');
  if(!rig)return;
  for(const o of part.options)o.text=o.value?t(labels[o.value]||label(o.value)):t('전체 메시');
  for(const o of joint.options)o.text=label(rig.joints[+o.value]);
  for(const o of group.options)o.text=t(sections[+o.value]);
  if(rig.names.some(name=>name.includes('_Toe_')))filter();
  if(channel.options[0]?.value==='')channel.options[0].text=t('검색 결과 없음');
  stats();
 });
 function init(){
  stop();edited=false;motion.value='';
  preset.value='neutral';strength.value=100;showPreset();
  part.replaceChildren();option(part,'','전체 메시');
  for(const k of rig.parts)option(part,k,labels[k]||label(k));
  joint.replaceChildren();rig.joints.forEach((s,i)=>option(joint,i,label(s)));
  group.replaceChildren();sections.forEach((s,i)=>{if(i!==6||rig.names.some(n=>n.includes('_Toe_')))option(group,i||'',s)});
  find.value='';$('rigBones').checked=false;isolate.checked=false;
  stats();
  select();bone();filter();$('rigPane').scrollTop=0;
 }
 $('meshTab').onclick=()=>{
  stop();
  if(loading){close();ready=true;toggle.disabled=false;onChange();return}
  panel(false);if(rig){rig.select();rig.bones(false)}};
 part.onchange=()=>{
  const k=part.value;
  const b=({mouth:'head',torso:'hips',right_palm:'right_hand',left_palm:'left_hand',right_forearm:'right_elbow',left_forearm:'left_elbow',eyes:'left_eye'})[k]||k;
  const i=rig.joints.indexOf(b);pick(k,i>=0?i:Math.max(0,rig.joints.indexOf('head')));
 };
 isolate.onchange=select;
 $('rigFocus').onclick=()=>part.value?rig.focus():viewport().home();
 $('rigBones').onchange=e=>rig.bones(e.target.checked);
 joint.onchange=bone;
 xyz.forEach((el,i)=>el.oninput=()=>{rig.angles[+joint.value][i]=+el.value;bone();deform()});
 $('rigRest').onclick=()=>{rig.angles[+joint.value].fill(0);bone();deform()};
 group.onchange=filter;find.oninput=filter;channel.onchange=shape;
 amount.oninput=()=>{
  if(!channel.value)return;
  rig.weights[+channel.value]=+amount.value;
  if(+channel.value<rig.exprCount){preset.value='custom';showPreset()}
  shape();deform();
 };
 $('rigZero').onclick=()=>{amount.value=0;amount.oninput()};
 $('rigReset').onclick=()=>{rig.angles.forEach(v=>v.fill(0));rig.weights.fill(0);init();rig.bones(false);deform();edited=false;viewport().home()};
 function applySaved(saved){
  if(!rig||!saved||!Array.isArray(saved.angles)||!Array.isArray(saved.weights))return;
  if(saved.angles.length!==rig.angles.length||saved.weights.length!==rig.weights.length)return;
  saved.angles.forEach((row,i)=>{for(let k=0;k<3;k++)rig.angles[i][k]=Number(row[k])||0});
  saved.weights.forEach((v,i)=>{rig.weights[i]=Number(v)||0});
  pendingSaved=saved;
  if([...preset.options].some(o=>o.value===saved.preset))preset.value=saved.preset;
  strength.value=String(saved.strength??100);
  if(saved.motion&&[...motion.options].some(o=>o.value===saved.motion))motion.value=saved.motion;
  rig.deform();
  bone();shape();showPreset();
  edited=false;
  onChange();
 }
 return {close,
  suspendForBody(){
   stop();panel(false);
   if(rig){rig.select();rig.bones(false)}
  },
  async bodyPlayer(path,reference){
   if(!rig)await this.open(path,{showPanel:false,forPlayback:true});
   if(!rig)throw Error('리그를 불러오지 못했습니다. 모델을 확인해 주세요.');
   stop();rig.select();rig.bones(false);
   return rig.bodyPlayer(reference);
  },
  endPlayback(){
   if(loading&&!rig){close();ready=true;toggle.disabled=false}
  },
  get attached(){return !!rig},
  get loading(){return loading},
  get posed(){return !!rig&&(!!motion.value||rig.weights.some(Boolean)||rig.angles.some(axis=>axis.some(Boolean)))},
  get dirty(){return edited&&this.posed},
  markSaved(){edited=false},
  snapshot(){
   if(!rig)return null;
   stop();
   if(!this.posed)return {clear:true};
   return {
    angles:rig.angles.map(row=>[+row[0],+row[1],+row[2]]),
    weights:Array.from(rig.weights,v=>+v),
    preset:preset.value||'neutral',
    strength:+strength.value||100,
    motion:motion.value||''
   };
  },
  enable(ok){ready=ok;toggle.disabled=!ok||loading},
  get motion(){return rig?motion.value:''},
  state(includeObj=false){
   if(!rig)return '';
   stop();
   return JSON.stringify({...rig.state(),motion:motion.value||undefined,includeObj:includeObj||undefined});
  },
  open:safe(async(path,{showPanel=true,saved=null,forPlayback=false}={})=>{
   if(loading||!ready)return;
   if(rig){
    if(saved)applySaved(saved);
    if(showPanel){panel(true);select();rig.bones($('rigBones').checked)}
    return;
   }
   const stamp=++seq;loading=true;toggle.disabled=true;$('rigTabLabel').textContent=t('준비 중…');onChange();
   try{
    const buf=await (await req(path+'preview',{method:'POST',body:''})).arrayBuffer();
    if(stamp!==seq||!ready)return;
    const view=viewport();if(showPanel)view.toggleSpin(false);
    rig=view.openRig(buf,(k,i)=>{if(!$('rigPane').hidden)pick(k,i)});
    if(!forPlayback)panel(showPanel);
    init();
    if(saved)applySaved(saved);
    loadPresets();
   }catch(e){
    if(stamp!==seq)return;
    if(!forPlayback)onFailure();throw e;
   }finally{
    if(stamp===seq){toggle.disabled=!ready;$('rigTabLabel').textContent=t('부위 · 리깅');loading=false;onChange()}
   }
  })};
}
