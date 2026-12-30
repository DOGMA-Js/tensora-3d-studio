import {glyph} from './sculpt-icons.js';

// Old V5 grabs stay byte-compatible. Extended lines are one gesture with
// quantized positions (0.1 mm), unit normals (1/1000) and signed pressure.
const cap=32, maxSamples=12;
const paint=['draw','smooth','inflate','pinch','crease','flatten'];
const names={pan:'화면 이동',grab:'잡아당기기',draw:'쌓기',smooth:'다듬기',inflate:'부풀리기',pinch:'모으기',crease:'주름',flatten:'평탄화'};
const t=(...args)=>window.GNM_LANG.t?.(...args)??args[0];
function validLine(s){
 if(!Array.isArray(s)||s.length<8||s.length>10+6*(maxSamples-1)||!s.every(Number.isInteger)||
    s[6]<25||s[6]>110||![0,1].includes(s[7]))return false;
 const center=i=>s.slice(i,i+3).every(x=>Math.abs(x)<=30000);
 if(s.length===8)return center(0)&&s.slice(3,6).every(x=>Math.abs(x)<=240);
 if(s.length<10||(s.length-10)%6||s[8]<1||s[8]>paint.length||Math.abs(s[9])<1||Math.abs(s[9])>100)return false;
 for(let i=0;i<s.length;i+=i===0?10:6){
  const n=s.slice(i+3,i+6),square=n.reduce((sum,x)=>sum+x*x,0);
  if(!center(i)||n.some(x=>Math.abs(x)>1000)||square<995000||square>1005000)return false;
 }
 return true;
}
export function validateStrokes(lines){
 return Array.isArray(lines)&&lines.length<=cap&&lines.every(line=>{
  if(Array.isArray(line))return validLine(line);
  const path=line?.body;
  if(!Array.isArray(path)||Object.keys(line).length!==1||path.length<10||path.length>28)return false;
  if(path.length!==11)return validLine(path);
  const normal=path.slice(8),sq=normal.reduce((a,x)=>a+x*x,0);
  return normal.every(x=>Number.isInteger(x)&&Math.abs(x)<=1000)&&sq>=995000&&sq<=1005000&&validLine(path.slice(0,8));
 });
}
export function strokeFromHit(center,delta,radius,mirror){
 const factor=Math.min(1,.024/Math.max(1e-8,Math.hypot(...delta)));
 const vector=delta.map(v=>Math.round(v*factor*1e4));
 const line=[...center.map(v=>Math.round(v*1e4)),...vector,radius,Number(mirror)];
 return vector.some(Boolean)&&validLine(line)?line:null;
}
export function brushGesture(hit,radius,mirror,strength,body=false){
 const line=encodeGesture(hit,radius,mirror,strength,body?4:maxSamples);
 if(!line||!body)return line;
 if(hit.tool==='grab'){
  const size=Math.hypot(...hit.normal);
  line.push(...hit.normal.map(v=>Math.round(1000*v/size)));
 }
 const stroke={body:line};
 return validateStrokes([stroke])?stroke:null;
}
function encodeGesture(hit,radius,mirror,strength,limit){
 const pressure=(hit.invert?-1:1)*strength;
 if(hit.tool==='grab')return strokeFromHit(hit.center,hit.delta.map(x=>x*pressure/100),radius,mirror);
 const tool=paint.indexOf(hit.tool)+1;
 if(!tool)return null;
 const path=hit.samples?.length?hit.samples:[hit],count=Math.min(path.length,limit);
 const line=[];
 for(let i=0;i<count;i++){
  const {center,normal}=path[Math.round(i*(path.length-1)/Math.max(1,count-1))];
  if(!normal||!center)return null;
  const length=Math.hypot(...normal);
  line.push(...center.map(n=>Math.round(n*10000)),...normal.map(n=>Math.round(n*1000/length)));
  if(i===0)line.push(radius,Number(mirror),tool,pressure);
 }
 return validLine(line)?line:null;
}

export function installBrush(panel,viewer,refresh){
 const root=panel.querySelector('#av-brush');
 if(!root||typeof viewer?.sculptInteraction!=='function')return null;
 const buttons=Object.entries(names).map(([key,label])=>
  `<button type="button" id="av-${key}" data-av-brush="${key}" aria-pressed="false">${glyph(key)}<span>${label}</span></button>`).join('');
 root.innerHTML=`<div class="av-bar av-brush-label"><strong>자유 조형 브러시</strong>
  <label><input type="checkbox" id="av-mirror" checked> 좌우 대칭</label></div>
  <div class="av-palette" role="group" aria-label="자유 조형 브러시">${buttons}</div>
  <div id="av-grab-tools">
   <div class="av-range"><label for="av-radius">브러시 반경</label><output for="av-radius"></output>
    <input id="av-radius" type="range" min="25" max="110" step="5" value="65"></div>
   <div class="av-range"><label for="av-pressure">브러시 강도</label><output for="av-pressure"></output>
    <input id="av-pressure" type="range" min="1" max="100" step="1" value="45"></div>
   <div class="av-brush-help"><span id="av-count"></span><p class="sub"></p></div>
  </div>`;
 const translate=window.GNM_LANG.bind?.(root);
 const $=s=>root.querySelector(s),radius=$('#av-radius'),pressure=$('#av-pressure'),mirror=$('#av-mirror');
 let body=false,tool='pan',available=false,bound=null,disposed=false,lines=[],pending=null;
 function show(){
  for(const id of Object.keys(names))$('#av-'+id).setAttribute('aria-pressed',String(tool===id));
  const values=[[radius,radius.value+' mm'],[pressure,pressure.value+'%']];
  for(const [input,text] of values){
   $('output[for="'+input.id+'"]').textContent=text;
   input.setAttribute('aria-valuetext',text);
  }
  $('#av-count').textContent=lines.length+' / '+cap;
  $('p').textContent=t(lines.length>=cap?'브러시 한도입니다. 실행 취소로 조절하세요.':
   tool==='pan'?(body?'브러시를 선택하고 모델을 드래그하세요.':'브러시를 선택하고 흉부를 드래그하세요.'):'Shift 다듬기 · Ctrl 반전 · Alt 회전');
 }
 function stroke(hit){
  if(disposed)return;
  if(hit.phase==='cancel'){
   if(pending){pending=null;refresh('cancel')}
   return;
  }
  if(!bound||lines.length>=cap)return;
  const next=brushGesture(hit,Number(radius.value),mirror.checked,Number(pressure.value),body);
  if(!pending&&!next)return;
  if(hit.phase==='move'){
   pending=next;
   refresh('move');
  }else{
   pending=null;
   if(next)lines.push(next);
   show();refresh(next?'end':'cancel');
  }
 }
 function connect(force=false){
  const next=available&&!disposed?tool:null;
  if(next===bound&&!force)return;
  bound=next;
  viewer.sculptInteraction(next?{tool,radius:Number(radius.value),onStroke:stroke}:null);
 }
 function choose(id){tool=id;connect();show()}
 for(const id of Object.keys(names))$('#av-'+id).onclick=()=>choose(id);
 radius.oninput=()=>{connect(true);show()};
 pressure.oninput=show;
 show();
 return {
  get strokes(){return pending?[...lines,pending]:lines.slice()},
  get busy(){return !!pending},
  enable(on){available=on;connect()},
  translate(){
   translate?.();
   show();
  },
  scope(full){body=full;choose('grab')},
  select:choose,
  get tool(){return tool},
  adjust(pressureMode,direction){
   const slider=pressureMode?pressure:radius;
   slider.value=Number(slider.value)+5*direction;slider.oninput();
  },
  restore(entries){lines=validateStrokes(entries)?entries.map(s=>Array.isArray(s)?s.slice():{body:s.body.slice()}):[];pending=null;show()},
  dispose(){disposed=true;pending=null;connect()}
 };
}
