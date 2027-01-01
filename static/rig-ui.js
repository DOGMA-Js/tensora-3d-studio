const t=(...args)=>window.GNM_LANG.t(...args);
const $=id=>document.getElementById(id);
const labels={torso:'몸통',neck:'목',head:'머리',right_arm:'오른팔',left_arm:'왼팔',right_leg:'오른 다리',left_leg:'왼 다리',
 left_palm:'왼손 전체',right_palm:'오른손 전체',right_foot:'오른발',left_foot:'왼발',eyes:'양쪽 눈',left_eye:'왼눈',right_eye:'오른눈',nose_region:'코',
 ears:'귀',mouth:'입 전체',upper_lip:'윗입술',lower_lip:'아랫입술',tongue:'혀',teeth:'치아',gums:'잇몸',scleras:'공막',irises:'홍채',pupils:'동공',skin:'피부',
 mouth_sock:'구강',upper_teeth_and_gums:'윗니와 잇몸',lower_teeth_and_gums:'아랫니와 잇몸',forehead_region:'이마',chin_region:'턱',eye_sockets:'눈구멍',eye_exteriors:'각막',eye_interiors:'안구 내부',
 left_eye_region:'왼쪽 눈가',right_eye_region:'오른쪽 눈가',lower_face_region:'하안면',left:'왼쪽',right:'오른쪽',left_hand:'왼손',right_hand:'오른손',left_forearm:'왼쪽 아래팔',right_forearm:'오른쪽 아래팔',skin_exterior:'피부 외면',feet_bases:'발바닥'};
const word={hips:'골반',spine:'척추',neck:'목',head:'머리',eye:'눈',arm:'위팔',leg:'허벅지',elbow:'팔꿈치',shoulder:'어깨',hand:'손목',thumb:'엄지',index:'검지',middle:'중지',ring:'약지',pinky:'새끼',knee:'무릎',foot:'발목',toe:'발가락',base:'기저부',left:'왼쪽',right:'오른쪽',brow:'눈썹',temple:'관자놀이',orbital:'눈가',zygomatic:'광대',cheek:'볼',parotid:'귀밑',infraorbital:'눈 밑',lip:'입술',upper:'위',lower:'아래',region:'영역',body:'체형',face:'얼굴',teeth:'치아',skel:'골격',pupils:'동공',tongue:'혀'};
Object.assign(word,{forearm:'아래팔',shin:'종아리',twist:'비틀림',corr:'보정',deltoid:'삼각근',cap:'덮개',axilla:'겨드랑이',lat:'광배근',pec:'대흉근',front:'앞쪽',scapula:'견갑골',slide:'활주',olecranon:'팔꿈치머리',crease:'접힘',patella:'슬개골',popliteal:'오금',hip:'엉덩관절',inguinal:'서혜부',glute:'둔근'});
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
const axisOf=rig=>rig?.a13&&rig.a13.mode!=='linked'?rig.a13.axis:null;
function axisPanel(joint,change,setAngle){
 const row=document.createElement('div');
 row.style.margin='0 0 9px';
 row.innerHTML='<div class="rigRow"><small></small><select id="rigA13Mode"></select><select id="rigA13Axis" style="flex:0 0 59px"></select></div>'+
  '<div style="margin-top:6px"><label class="rigRow"><small style="flex:1"></small><input id="rigA13Angle" type="number" min="-180" max="180" step="0.1" style="width:72px;padding:4px;border-radius:4px;color:var(--fg);background:var(--paper);border:1px solid var(--line)">°</label></div>';
 joint.parentElement.before(row);
 const [mode,axis]=row.querySelectorAll('select'),value=row.querySelector('input'),hint=row.querySelector('label small');
 for(const name of ['linked','isolated','muscle'])mode.add(new Option(name,name));
 for(const name of ['X','Y','Z'])axis.add(new Option(name,axis.length));
 mode.onchange=axis.onchange=()=>change({mode:mode.value,axis:+axis.value});
 value.onchange=()=>setAngle(value.valueAsNumber);
 const labels={
  ko:['해부학적 연동','독립 관절','독립 관절 + 근육','관절 조작 방식','로컬 축','선택한 축만 회전'],
  en:['Anatomical coupling','Single joint','Joint + muscle','Joint control','Local axis','Rotate one axis'],
  ja:['従来の操作','単一関節','単一関節＋筋肉','関節の操作','ローカル軸','選択軸のみ回転'],
  'zh-CN':['原有控制','独立关节','独立关节 + 肌肉','关节控制','局部轴','仅旋转选定轴']
 };
 return {
  sync(rig){
   row.hidden=!rig?.a13;
   if(row.hidden)return;
   const words=labels[window.GNM_LANG.current?.()]??labels.ko;
   for(let i=0;i<3;i++)mode.options[i].text=words[i];
   mode.previousElementSibling.textContent=words[3];
   mode.setAttribute('aria-label',words[3]);axis.setAttribute('aria-label',words[4]);
   mode.value=rig.a13.mode;axis.value=String(rig.a13.axis);
   axis.disabled=value.parentElement.parentElement.hidden=axisOf(rig)===null;
   hint.textContent=words[5]+' · '+axis.selectedOptions[0].text;
  },
  update(rig){
   const k=axisOf(rig);
   if(k!==null)value.value=String(+rig.angles[+joint.value][k].toFixed(3));
  }
 };
}
// Keep the anchor in the same CSS-pixel coordinate system as the WebGL
// canvas. The viewport projects it again after orbit, pan, zoom and pose.
function pointEditor(change){
 const parent=$('canvas'),pin=document.createElement('span'),panel=document.createElement('section');
 pin.className='rigPointPin';pin.setAttribute('aria-hidden','true');
 panel.className='rigPointEditor';
 panel.innerHTML=`<div><strong></strong><button type="button" aria-label="닫기">×</button></div>
  ${['X','Y','Z'].map(axis=>`<label>${axis}<button type="button" aria-label="${axis} −0.1°">−</button>
   <input type="number" step="0.1" min="-180" max="180" aria-label="${axis} (°)">
   <button type="button" aria-label="${axis} +0.1°">+</button></label>`).join('')}
  <small></small>`;
 parent.append(pin,panel);
 const inputs=[...panel.querySelectorAll('input')];
 let index=null,editing=false;
 function hide(){index=null;editing=false;panel.hidden=pin.hidden=true}
 hide();
 panel.querySelector('button').onclick=hide;
 panel.onkeydown=e=>{if(e.key==='Escape'){e.stopPropagation();hide()}};
 inputs.forEach((input,axis)=>{
  const step=d=>{
   if(index===null)return;
   const value=input.valueAsNumber;
   change(index,axis,Number.isFinite(value)?Math.min(180,Math.max(-180,Math.round((value+d)*10)/10)):null);
  };
  input.onchange=()=>step(0);
  input.previousElementSibling.onclick=()=>step(-.1);
  input.nextElementSibling.onclick=()=>step(.1);
 });
 function sync(rig){
  if(index===null||!editing)return;
  panel.setAttribute('aria-label',t('관절 정밀 조절'));
  panel.querySelector('button').setAttribute('aria-label',t('닫기'));
  panel.querySelector('small').textContent=t('선택 관절만 · 0.1°');
  panel.querySelector('strong').textContent=label(rig.joints[index]);
  const lock=axisOf(rig);
  inputs.forEach((input,axis)=>{
   input.value=rig.angles[index][axis].toFixed(1);
   input.disabled=input.previousElementSibling.disabled=input.nextElementSibling.disabled=lock!==null&&axis!==lock;
  });
 }
 return {hide,sync,active:()=>index,
  open(rig,i,precise){index=i;editing=precise;sync(rig)},
  anchor({x,y,z}){
   const width=parent.clientWidth,height=parent.clientHeight;
   pin.hidden=x<0||x>width||y<0||y>height||Math.abs(z)>1;
   panel.hidden=pin.hidden||!editing;
   if(pin.hidden)return;
   pin.style.transform=`translate(${x}px,${y}px)`;
   if(!editing)return;
   const w=panel.offsetWidth,h=panel.offsetHeight;
   const left=Math.max(4,Math.min(width-w-4,x+w+18<=width?x+14:x-w-14));
   const pad=height>h+120?56:4,top=Math.max(pad,Math.min(height-h-pad,y-h/2));
   panel.style.transform=`translate(${left}px,${top}px)`;
  }
 };
}
export function rigDesk({req,viewport,safe,onChange,onFailure,allowRig=()=>true,rigTools=()=>({}),setRigDirect,
 stableLoading=()=>false,bodyRig=()=>false,progress=()=>{},refresh=()=>{}}){
 let rig=null,seq=0,loading=false,ready=false,edited=false;
 let previewTail=null,loadingChannels=false,showingProgress=false,retryPose=null;
 const part=$('rigPart'),joint=$('rigBone'),channel=$('rigKey'),group=$('rigGroup'),amount=$('rigValue'),find=$('rigSearch'),isolate=$('rigSolo'),toggle=$('rigToggle');
 const preset=$('rigPreset'),strength=$('rigStrength'),presetError=$('rigPresetError');
 const presetIds=[...preset.options].map(o=>o.value).filter(id=>id!=='neutral'&&id!=='custom');
 let expressions=null,pendingSaved=null;
 const motion=$('rigMotion'),play=$('rigPlay'),info=$('rigMotionInfo');
 // Preview and export share the local rig service's single build slot.
 // Skip superseded selections before they reach that slot.
 async function preview(path,stamp,jointsOnly){
  const previous=previewTail;
  const pending=(async()=>{
   if(previous)await previous.catch(()=>{});
   if(stamp!==seq||!allowRig())return;
   const headers=jointsOnly?{'X-Tensora-Preview':'joints'}:{};
   return (await req(path+'preview',{method:'POST',headers,body:''})).arrayBuffer();
  })();
  previewTail=pending;
  try{return await pending}
  finally{if(previewTail===pending)previewTail=null}
 }
 function channelControls(enabled){
  for(const input of [group,find,channel])input.disabled=!enabled;
  amount.disabled=$('rigZero').disabled=!enabled||!channel.value;
 }
 function loadChannels(path){
  const stamp=seq;
  if(!rig?.jointsOnly||loadingChannels)return;
  requestAnimationFrame(async()=>{
   if(stamp!==seq||!rig?.jointsOnly||loadingChannels||$('rigPane').hidden)return;
   loadingChannels=true;refresh();
   presetError.hidden=false;
   presetError.querySelector('small').textContent=t('관절을 조작할 수 있습니다. 표정과 형태를 준비하고 있습니다…');
   $('rigRetry').hidden=true;
   try{
    const bytes=await preview(path,stamp,false);
    if(stamp!==seq||!bytes)return;
    rig.installMorphs(bytes);
    channelControls(true);loadPresets();
   }catch{
    if(stamp!==seq)return;
    presetError.querySelector('small').textContent=t('표정과 형태를 불러오지 못했습니다. 관절 변경은 유지됩니다.');
   }finally{
    if(stamp===seq){loadingChannels=false;$('rigRetry').hidden=false;refresh()}
   }
  });
 }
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
   groups.get(key).append(new Option(eye+' + '+mouth+' · '+row.level+'%'+(row.risk?' ⚠':''),row.id));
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
 let editor=null,axes=null;
 function syncAxes(){
  if(!axes&&rig.a13)axes=axisPanel(joint,settings=>{
   rig.tools.cancel();
   rig.setA13(settings);
   syncAxes();bone();deform();
  },value=>{
   const axis=axisOf(rig);
   if(axis!==null&&Number.isFinite(value)){
    rig.tools.angle(+joint.value,axis,value);
    deform();
   }
   bone();
  });
  axes?.sync(rig);
  const lock=axisOf(rig);
  xyz.forEach((el,i)=>{
   el.disabled=lock!==null&&lock!==i;
   el.step=lock===null?'1':'0.1';
   el.parentElement.style.opacity=el.disabled?'.48':'';
  });
 }
 function precision(index,axis,value){
  if(!rig||index!==+joint.value||editor.active()!==index)return;
  if(value!==null&&rig.angles[index][axis]!==value){
   if(axisOf(rig)===null)rig.angles[index][axis]=value;
   else rig.tools.angle(index,axis,value);
   deform();
  }
  bone();
 }
 function directHint(){
  const hint=$('rigDirectHint');
  hint.hidden=$('rigDirectRow').hidden||!$('rigDirect').checked;
  hint.textContent=t(!$('rigBones').checked||isolate.checked?'선택만 보기를 끄고 골격 표시를 켜세요.':'끌면 화면 평면에서 움직입니다. 연동 모드에서 끌던 중 Shift를 누르고 시작점 주위를 돌리면 비틀립니다. Alt는 시점 회전입니다.');
 }
 $('rigDirect').onchange=e=>{
  if(!rig||rig.joints.length!==64)return;
  const enabled=e.target.checked;
  if(enabled){
   isolate.checked=false;select();
   $('rigBones').checked=true;rig.bones(true);
  }
  setRigDirect(enabled);
 };
 function boneLabel(i){
  const {name,driver,area}=rig.boneMap[i];
  const title=label(name.replace('_elbow_twist','_forearm_twist').replace('_knee_twist','_shin_twist'));
  return '#'+(i+1)+' '+title+(area!==i&&area>=0?' ['+t('표시 영역')+' #'+(area+1)+']':'')+(i===driver?'':' → '+label(rig.joints[driver]));
 }
 function boneOptions(){
  const old=part.value;
  part.querySelectorAll('optgroup[data-bones]').forEach(g=>g.remove());
  if(rig.boneMap&&rigTools().rigExtendedPicking){
   const g=document.createElement('optgroup');g.dataset.bones='1';g.label=t('전체 관절 선택');
   rig.boneMap.forEach(({name},i)=>{
    const o=new Option(boneLabel(i),'bone:'+i);o.title=o.text;g.append(o);
   });
   part.append(g);part.value=old;
  }else if(old.startsWith('bone:')){part.value='';select()}
 }
 function refreshTools(){
  if(!rig)return;
  const flags=rigTools();
  if(joint.options.length)boneOptions();
  const prior=$('rigDirect').checked;
  $('rigDirectRow').hidden=rig.joints.length!==64;
  $('rigDirect').checked=!$('rigDirectRow').hidden&&flags.rigDirectManipulation===true;
  if(!prior&&$('rigDirect').checked&&!$('rigPane').hidden&&!isolate.checked){
   $('rigBones').checked=true;rig.bones(true);
  }
  directHint();
  rig.configureTools(flags,{
   hide:()=>editor?.hide(),active:()=>editor?.active(),anchor:p=>editor?.anchor(p),
   begin:stop,preview:bone,commit(){edited=true;onChange()}
  });
  stats();
 }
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
 let currentPath='';
 $('rigRetry').onclick=()=>rig?.jointsOnly?loadChannels(currentPath):loadPresets();
 function options(){
  panel(true);
  $('rigPane').scrollTop=0;
 }
 function panel(v){
  $('rigPane').classList.toggle('rigOptionsOnly',v&&!rig);
  $('rigPane').hidden=!v;document.querySelector('aside').classList.toggle('editing',v);
  toggle.setAttribute('aria-pressed',v);$('meshTab').setAttribute('aria-pressed',!v);
 }
 function close(){
  if(showingProgress)progress('');
  showingProgress=loadingChannels=false;retryPose=null;currentPath='';$('rigRetry').hidden=false;
  stop();edited=false;pendingSaved=null;motion.value='';library=null;buildGroups();
  seq++;loading=false;ready=false;$('rigTabLabel').textContent=t('부위 · 리깅');toggle.disabled=true;
  expressions=null;presetError.hidden=true;showPreset();
  if(rig){viewport().closeRig();rig=null}
  panel(false);
 }
 function select(){
  isolate.disabled=!part.value;if(!part.value)isolate.checked=false;
  rig.select(part.value,isolate.checked);directHint();
 }
 function bone(){
  xyz.forEach((el,i)=>{
   const value=rig.angles[+joint.value][i];
   el.value=value;$(el.id+'Out').textContent=Math.round(value*10)/10+'°';
  });
  joint.title=label(rig.joints[+joint.value]);
  axes?.update(rig);
  editor?.sync(rig);
 }
 function shape(){
  amount.disabled=rig.jointsOnly||!channel.value;
  const name=rig.names[+channel.value],skeletal=name?.startsWith('skel_'),toe=name?.includes('_Toe_');
  amount.min=toe?0:skeletal?-.35:-3;amount.max=toe?1:(skeletal ? .35 : 3);
  amount.value=channel.value?rig.weights[+channel.value]:0;
  $('rigWeight').textContent=(+amount.value).toFixed(2);
  $('rigZero').disabled=amount.disabled;
 }
 function filter(){
  const old=channel.value,q=find.value.toLowerCase().trim();channel.replaceChildren();
  rig.names.forEach((s,i)=>{
   const c=category(i,s,rig.exprCount);
   if(group.value&&+group.value!==c)return;
   const title=c===6?toeLabel(s):label(s);
   if(q&&!((s+' '+title+' '+label(s)+' '+t(sections[c])).toLowerCase().includes(q)))return;
   option(channel,i,title);
  });
  if(old&&[...channel.options].some(o=>o.value===old))channel.value=old;
  if(!channel.length)option(channel,'','검색 결과 없음');
  shape();
 }
 function pick(key,b,precise){
  editor?.hide();
  part.value=key;joint.value=String(b);bone();select();
  if(key.startsWith('bone:')&&+key.slice(5)!==b)precise=false;
  if(precise!==undefined){
   editor??=pointEditor(precision);
   editor.open(rig,key.startsWith('bone:')?+key.slice(5):b,precise);
   rig.tools.refresh();
  }
  const region=key==='left_eye'?1:key==='right_eye'?2:['mouth','upper_lip','lower_lip','chin_region','nose_region'].includes(key)?3:['tongue','pupils'].includes(key)?4:0;
  if(region||group.value){group.value=region?String(region):'';find.value='';filter()}
 }
 function stats(){
  $('rigStats').textContent=t('{0}개 관절',rig.joints.length)+(rig.jointCount>rig.joints.length?' + '+t('보조 {0}',rig.jointCount-rig.joints.length):'');
  if(rig.adaptive&&rigTools().rigExtendedPicking){
   $('rigStats').textContent=t('제어 {0} · 자동 보조 {1}',rig.joints.length,rig.jointCount-rig.joints.length);
  }
  $('rigStats2').textContent=t('표정 {0}  ·  형태 {1}',rig.exprCount,rig.names.length-rig.exprCount);
 }
 window.addEventListener('gnm:language',()=>{
  // The app translates the original option labels in its own language listener.
  queueMicrotask(()=>{buildGroups();updateMotion()});
  $('rigTabLabel').textContent=t(loading?'준비 중…':'부위 · 리깅');
  if(!rig)return;
  boneOptions();
  for(const o of part.options)if(!o.value.startsWith('bone:'))o.text=o.value?t(labels[o.value]||label(o.value)):t('전체 메시');
  for(const o of joint.options)o.text=label(rig.joints[+o.value]);
  for(const o of group.options)o.text=t(sections[+o.value]);
  if(rig.names.some(name=>name.includes('_Toe_')))filter();
  if(channel.options[0]?.value==='')channel.options[0].text=t('검색 결과 없음');
  stats();directHint();axes?.sync(rig);editor?.sync(rig);
 });
 function init(){
  stop();edited=false;motion.value='';
  preset.value='neutral';strength.value=100;showPreset();
  part.replaceChildren();option(part,'','전체 메시');
  for(const k of rig.parts)option(part,k,labels[k]||label(k));
  boneOptions();
  joint.replaceChildren();rig.joints.forEach((s,i)=>option(joint,i,label(s)));
  group.replaceChildren();sections.forEach((s,i)=>{if(i!==6||rig.names.some(n=>n.includes('_Toe_')))option(group,i||'',s)});
  find.value='';$('rigBones').checked=false;isolate.checked=false;
  stats();
  syncAxes();select();bone();filter();$('rigPane').scrollTop=0;
 }
 $('meshTab').onclick=()=>{
  stop();
  if(loading){close();ready=true;toggle.disabled=false;onChange();return}
  panel(false);if(rig){rig.select();rig.bones(false)}};
 part.onchange=()=>{
  const k=part.value;
  if(k.startsWith('bone:'))return pick(k,rig.boneMap[+k.slice(5)].driver,false);
  const b=({mouth:'head',torso:'hips',right_palm:'right_hand',left_palm:'left_hand',right_forearm:'right_elbow',left_forearm:'left_elbow',eyes:'left_eye'})[k]||k;
  const i=rig.joints.indexOf(b);pick(k,i>=0?i:Math.max(0,rig.joints.indexOf('head')));
 };
 isolate.onchange=select;
 $('rigFocus').onclick=()=>part.value?rig.focus():viewport().home();
 $('rigBones').onchange=e=>{rig.bones(e.target.checked);directHint()};
 joint.onchange=()=>{
  editor?.hide();
  if(rig.boneMap&&rigTools().rigExtendedPicking)return pick('bone:'+joint.value,+joint.value,false);
  bone();
 };
 xyz.forEach((el,i)=>el.oninput=()=>{rig.tools.angle(+joint.value,i,+el.value);bone();deform()});
 $('rigRest').onclick=()=>{
  const axis=axisOf(rig);
  if(axis===null)rig.angles[+joint.value].fill(0);
  else rig.tools.angle(+joint.value,axis,0);
  bone();deform();
 };
 group.onchange=filter;find.oninput=filter;channel.onchange=shape;
 amount.oninput=()=>{
  if(!channel.value||rig.jointsOnly)return;
  rig.weights[+channel.value]=+amount.value;
  if(+channel.value<rig.exprCount){preset.value='custom';showPreset()}
  shape();deform();
 };
 $('rigZero').onclick=()=>{amount.value=0;amount.oninput()};
 $('rigReset').onclick=()=>{rig.setA13?.({mode:'linked',axis:2});rig.angles.forEach(v=>v.fill(0));rig.weights.fill(0);init();rig.bones(false);deform();edited=false;viewport().home()};
 function applySaved(saved){
  if(!rig||!saved||!Array.isArray(saved.angles)||!Array.isArray(saved.weights))return;
  if(saved.angles.length!==rig.angles.length||saved.weights.length!==rig.weights.length)return;
  rig.setA13?.(saved.a13??{mode:'linked',axis:2});
  syncAxes();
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
 return {close,options,refreshTools,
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
  get loadingChannels(){return loadingChannels},
  get posed(){return !!rig&&(axisOf(rig)!==null||!!motion.value||rig.weights.some(Boolean)||rig.angles.some(axis=>axis.some(Boolean)))},
  get dirty(){return edited&&this.posed},
  markSaved(){edited=false},
  snapshot(){
   if(!rig)return null;
   stop();
   if(!this.posed)return {clear:true};
   return {
    ...(axisOf(rig)!==null?{a13:{mode:rig.a13.mode,axis:rig.a13.axis}}:{}),
    angles:rig.angles.map(row=>[+row[0],+row[1],+row[2]]),
    weights:Array.from(rig.weights,v=>+v),
    preset:preset.value||'neutral',
    strength:+strength.value||100,
    motion:motion.value||''
   };
  },
  enable(ok){ready=ok;toggle.disabled=!ready||loading},
  get motion(){return rig?motion.value:''},
  state(includeObj=false){
   if(!rig)return '';
   stop();
   return JSON.stringify({...rig.state(),motion:motion.value||undefined,includeObj:includeObj||undefined});
  },
  open:safe(async(path,{showPanel=true,saved=null,forPlayback=false,stable=stableLoading()}={})=>{
   if(loading||!ready)return;
   if(!allowRig()){
    if(showPanel&&!forPlayback)options();
    return;
   }
   if(rig){
    if(saved)applySaved(saved);
    if(showPanel){panel(true);select();rig.bones($('rigBones').checked);loadChannels(path)}
    return;
   }
   if(showPanel&&!forPlayback&&$('rigPane').querySelector('.rigOptions:not([hidden])'))options();
   const stamp=++seq;loading=true;toggle.disabled=true;$('rigTabLabel').textContent=t('준비 중…');onChange();
   currentPath=path;
   saved??=retryPose;
   const quick=stable&&bodyRig()&&!saved?.motion&&!saved?.weights?.some(Boolean);
   if(stable){showingProgress=true;progress(quick?'모델을 표시했습니다. 관절을 준비하고 있습니다…':'모델을 표시했습니다. 리깅을 준비하고 있습니다…')}
   try{
    const buf=await preview(path,stamp,quick);
    if(stamp!==seq||!ready||!allowRig())return;
    const view=viewport();if(showPanel)view.toggleSpin(false);
    rig=view.openRig(buf,(k,i,precise)=>{if(!$('rigPane').hidden)pick(k,i,precise)});
    refreshTools();
    if(!forPlayback)panel(showPanel);
    init();
    if($('rigDirect').checked){
     $('rigBones').checked=true;rig.bones(showPanel);directHint();
    }
    if(saved)applySaved(saved);
    retryPose=null;
    channelControls(!rig.jointsOnly);
    if(!rig.jointsOnly)loadPresets();
    else if(showPanel)loadChannels(path);
   }catch(e){
    if(stamp!==seq)return;
    if(stable){
     if(rig){viewport().closeRig();rig=null}
     retryPose=saved;panel(false);
    }else if(!forPlayback)onFailure();
    throw e;
   }finally{
    if(stamp===seq&&showingProgress){showingProgress=false;progress('')}
    if(stamp===seq){toggle.disabled=!ready;$('rigTabLabel').textContent=t('부위 · 리깅');loading=false;onChange()}
   }
  })};
}
