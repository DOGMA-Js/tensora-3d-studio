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
const sections=['전체','왼쪽 눈가','오른쪽 눈가','하안면','혀·동공','형태'];
function category(i,s,total){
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
 let rig=null,seq=0,loading=false,ready=false;
 const part=$('rigPart'),joint=$('rigBone'),channel=$('rigKey'),group=$('rigGroup'),amount=$('rigValue'),find=$('rigSearch'),isolate=$('rigSolo'),toggle=$('rigToggle');
 const preset=$('rigPreset'),strength=$('rigStrength'),presetError=$('rigPresetError');
 const presetIds=[...preset.options].map(o=>o.value).filter(id=>id!=='neutral'&&id!=='custom');
 let expressions=null;
 const xyz=['X','Y','Z'].map(k=>$('rig'+k));
 function showPreset(){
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
  }catch{
   if(stamp!==seq)return;
   expressions=null;
  }
  presetError.hidden=!!expressions;
  showPreset();
 }
 function deform(){rig.deform();onChange()}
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
 preset.onchange=applyPreset;
 strength.oninput=applyPreset;
 $('rigRetry').onclick=loadPresets;
 function panel(v){
  $('rigPane').hidden=!v;document.querySelector('aside').classList.toggle('editing',v);
  toggle.setAttribute('aria-pressed',v);$('meshTab').setAttribute('aria-pressed',!v);
 }
 function close(){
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
  const skeletal=rig.names[+channel.value]?.startsWith('skel_');amount.min=skeletal?-.35:-3;amount.max=skeletal ? .35 : 3;
  amount.value=channel.value?rig.weights[+channel.value]:0;
  $('rigWeight').textContent=(+amount.value).toFixed(2);
  $('rigZero').disabled=!channel.value;
 }
 function filter(){
  const old=channel.value,q=find.value.toLowerCase().trim();channel.replaceChildren();
  rig.names.forEach((s,i)=>{
   const c=category(i,s,rig.exprCount);
   if(group.value&&+group.value!==c)return;
   if(q&&!((s+' '+label(s)+' '+t(sections[c])).toLowerCase().includes(q)))return;
   option(channel,i,s);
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
  $('rigTabLabel').textContent=t(loading?'준비 중…':'부위 · 리깅');
  if(!rig)return;
  for(const o of part.options)o.text=o.value?t(labels[o.value]||label(o.value)):t('전체 메시');
  for(const o of joint.options)o.text=label(rig.joints[+o.value]);
  for(const o of group.options)o.text=t(sections[+o.value]);
  if(channel.options[0]?.value==='')channel.options[0].text=t('검색 결과 없음');
  stats();
 });
 function init(){
  preset.value='neutral';strength.value=100;showPreset();
  part.replaceChildren();option(part,'','전체 메시');
  for(const k of rig.parts)option(part,k,labels[k]||label(k));
  joint.replaceChildren();rig.joints.forEach((s,i)=>option(joint,i,label(s)));
  group.replaceChildren();sections.forEach((s,i)=>option(group,i||'',s));
  find.value='';$('rigBones').checked=false;isolate.checked=false;
  stats();
  select();bone();filter();$('rigPane').scrollTop=0;
 }
 $('meshTab').onclick=()=>{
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
 $('rigReset').onclick=()=>{rig.angles.forEach(v=>v.fill(0));rig.weights.fill(0);init();rig.bones(false);deform();viewport().home()};
 return {close,
  get attached(){return !!rig},
  get loading(){return loading},
  get posed(){return !!rig&&(rig.weights.some(Boolean)||rig.angles.some(axis=>axis.some(Boolean)))},
  enable(ok){ready=ok;toggle.disabled=!ok||loading},state:()=>rig?JSON.stringify(rig.state()):'',
  open:safe(async path=>{
   if(loading||!ready)return;
   if(rig){panel(true);select();rig.bones($('rigBones').checked);return}
   const stamp=++seq;loading=true;toggle.disabled=true;$('rigTabLabel').textContent=t('준비 중…');onChange();
   try{
    const buf=await (await req(path+'preview',{method:'POST',body:''})).arrayBuffer();
    if(stamp!==seq||!ready)return;
    const view=viewport();view.toggleSpin(false);
    rig=view.openRig(buf,(k,i)=>{if(!$('rigPane').hidden)pick(k,i)});
    panel(true);init();loadPresets();
   }catch(e){
    if(stamp!==seq)return;
    onFailure();throw e;
   }finally{
    if(stamp===seq){toggle.disabled=!ready;$('rigTabLabel').textContent=t('부위 · 리깅');loading=false;onChange()}
   }
  })};
}
