// Local patch editing: the browser sends face IDs and a masked photo, never a path.
import {regionViewport} from './viewport/index.js';
const labels={axilla:'양쪽 겨드랑이',axillaL:'왼쪽 겨드랑이',axillaR:'오른쪽 겨드랑이',earL:'왼쪽 귀',earR:'오른쪽 귀',scalpL:'왼쪽 귀 주변 두피',scalpR:'오른쪽 귀 주변 두피'};
const views=['정면','좌 45°','좌측','좌 135°','후면','우 135°','우측','우 45°'];
const getLabel=(name,face)=>((face||name.startsWith('head'))?'두상 ':'전신 ')+views[name==='front.png'?0:Number(name.at(-5))];
const markup=`
<header><div><small>사진 맞춤</small><h2>부분 텍스처 복원</h2></div>
<div class="rpRow"><button id="rpUndo">실행 취소</button><button id="rpRedo">다시 실행</button><button id="rpClose">닫기</button></div></header>
<div class="rpGrid"><section class="rpWork">
<div class="rpRow" id="rpViews"><button data-view="0">정면</button><button data-view="45">좌 사선</button><button data-view="90">좌측</button><button data-view="135">뒤 사선</button><button data-view="180">후면</button><button data-view="-90">우측</button><button id="rpFit">선택 확대</button><button id="rpHome">전체</button></div>
<div id="rpStage"><canvas id="rpStroke"></canvas><div id="rpRing"></div></div>
<div class="rpRow" id="rpModes"><button data-mode="select">선택 표시</button><button data-mode="original">원본</button><button data-mode="after">수정본</button><button data-mode="mark">변경 · 미투영</button></div>
<p id="rpLegend">휠로 확대하고 우클릭으로 회전하세요. Shift 드래그로 화면을 이동합니다.</p>
</section><section class="rpControls">
<h3>1　모델에서 영역 선택</h3>
<div class="rpRow"><select id="rpZone" aria-label="선택 부위"><option value="">직접 선택</option></select><button id="rpEmpty">지우기</button></div>
<div class="rpRow" id="rpTools"><button data-tool="turn">회전</button><button data-tool="add">더하기</button><button data-tool="remove">빼기</button><button data-tool="lasso">올가미</button></div>
<label>브러시 크기<input id="rpRadius" type="range" min="4" max="90" value="24"><output>24</output></label>
<p id="rpCount"></p>
<h3>2　채울 방법과 사진</h3>
<select id="rpMethod" aria-label="복원 방식"><option value="blend">사진과 주변색으로 보정</option><option value="smooth">주변색으로 매끈하게</option><option value="photo">사진만 투영</option></select>
<div id="rpSourceArea">
<div class="rpRow"><select id="rpSource" aria-label="사진 방향"></select><button id="rpPick">접사 추가</button><input type="file" id="rpFile" accept="image/png,image/jpeg,image/webp" hidden></div>
<div id="rpPhotoArea"><div id="rpPhoto"><canvas id="rpImg"></canvas><canvas id="rpOverlay"></canvas></div>
<div class="rpRow" id="rpPhotoTools"><button data-photo="use">사용</button><button data-photo="avoid">제외</button><button data-photo="pairs">대응점</button><button id="rpResetPhoto">초기화</button></div>
<p id="rpMatchTip">칠하지 않으면 사진 전체를 사용합니다. ‘사용’은 필요한 부분만, ‘제외’는 머리카락과 그림자 등을 지웁니다.</p>
<label>사진 겹치기<input id="rpOpacity" type="range" min="0" max="80" value="0"><output>0</output></label></div>
<label>색 맞춤<input id="rpTone" type="range" min="0" max="100" value="75"><output>75</output></label></div>
<h3>3　적용 범위 확인</h3>
<label>강도<input id="rpPower" type="range" min="0" max="100" value="96"><output>96</output></label>
<label>경계 부드럽게<input id="rpFade" type="range" min="0" max="100" value="52"><output>52</output></label>
<label class="rpCheck"><input type="checkbox" id="rpProtect" checked>피부만 보정 · 의상 보호</label>
<p>원본은 유지합니다. 새 접사는 이 창에서만 사용하며 사본에는 적용된 색상만 남습니다.</p>
</section></div>
<footer><div id="rpStatus" role="status" aria-live="polite">모델을 준비하고 있습니다.</div>
<div class="rpRow"><button id="rpApply">영역 적용</button><button id="rpSave">사본 저장</button></div></footer>`;

export async function openRepair(record,req,done){
 if(document.getElementById('regionDialog'))return;
 const el=document.createElement('dialog');el.id='regionDialog';el.setAttribute('aria-label','부분 텍스처 보정');el.innerHTML=markup;
 document.body.append(el);el.showModal();
 const $=id=>el.querySelector('#rp'+id);
 const message=t=>{$('Status').textContent=t};
 const url='region/'+record.id+'/';
 let observer,viewer,catalog,ready=false,working=false,closed=false,steps=[],future=[],preview=null,tool='turn',mode='select',ptool='use',selection=new Set();
 let coords=[],coords2=[],axis=null,photoReady=false,masked=false,custom=null,version=0;
 const stroke=$('Stroke'),host=$('Stage'),img=$('Img'),overlay=$('Overlay'),mask=document.createElement('canvas');
 const lock=b=>{
  working=b;
  el.querySelectorAll('button,input,select').forEach(n=>n.disabled=b);
  $('Undo').disabled=b||!steps.length;$('Redo').disabled=b||!future.length;
  $('Save').disabled=b||!preview?.changed;$('Apply').disabled=b||!selection.size;
  el.querySelectorAll('[data-mode="after"],[data-mode="mark"]').forEach(t=>t.disabled=b||!preview);
 };
 const fail=e=>{if(!closed)message(e.message||'선택 범위를 확인하세요.')};
 const radio=(attr,k)=>el.querySelectorAll('[data-'+attr+']').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset[attr]===k)));
 function show(k){
  mode=k;radio('mode',k);viewer?.show(k);
  $('Legend').textContent=k==='mark'?'민트색은 변경 영역, 주황색은 사진이 닿지 않아 주변색으로 채우거나 원래 색을 유지한 영역입니다.':'휠로 확대 · 우클릭 회전 · Shift 드래그 이동 · 올가미에서 Alt를 누르면 빼기';
 }
 function close(){
  if(working||closed)return;
  if(steps.length&&!confirm('저장하지 않은 영역 보정을 취소할까요?'))return;
  closed=true;version++;observer?.disconnect();viewer?.dispose();el.close();el.remove();
 }
 $('Close').onclick=close;el.oncancel=e=>{e.preventDefault();close()};
 lock(true);
 function resetPhoto(){
  masked=false;coords=[];coords2=[];axis=null;viewer?.landmarks([]);
  $('Opacity').value=0;$('Opacity').nextElementSibling.textContent='0';$('Ghost')?.remove();
  ptool='use';radio('photo',ptool);paintOverlay();
 }
 function paintOverlay(){
  const c=overlay.getContext('2d');c.clearRect(0,0,overlay.width,overlay.height);
  if(masked){
   c.drawImage(mask,0,0);c.globalCompositeOperation='source-in';c.fillStyle='rgba(4,205,163,.35)';c.fillRect(0,0,overlay.width,overlay.height);c.globalCompositeOperation='source-over';
  }
  const radius=overlay.width/Math.max(1,overlay.clientWidth)*10;
  coords2.forEach(([x,y],i)=>{
   c.beginPath();c.fillStyle='#135b53';c.arc(x*overlay.width,y*overlay.height,radius,0,Math.PI*2);c.fill();
   c.fillStyle='white';c.textAlign='center';c.textBaseline='middle';c.font='bold '+radius*1.25+'px sans-serif';c.fillText(String(i+1),x*overlay.width,y*overlay.height)
  });
 }
 function photoMode(k){
  ptool=k;radio('photo',k);
  $('MatchTip').textContent=k==='pairs'?'모델에서 한 점을 찍고 사진에서 같은 점을 찍으세요. 같은 시점에서 넓은 삼각형이 되도록 세 번 반복하세요.':'민트색 부분을 사용합니다. 지우기 전까지 선택이 유지됩니다. 대응점을 찍으면 해당 시점에 맞춰 투영합니다.';
 }
 async function loadPhoto(){
  const stamp=++version,key=$('Source').value;
  photoReady=false;resetPhoto();
  $('SourceArea').hidden=$('Method').value==='smooth';
  $('PhotoArea').hidden=key==='best';
  if(key==='best'||$('SourceArea').hidden)return;
  const blob=key==='custom'?custom:await (await req('file/'+record.id+'/'+key)).blob();
  const bmp=await createImageBitmap(blob);
  if(closed||stamp!==version){bmp.close();return}
  const scale=Math.min(1,1536/Math.max(bmp.width,bmp.height));
  for(const node of [img,overlay,mask]){
   node.width=Math.round(bmp.width*scale);node.height=Math.round(bmp.height*scale);
  }
  const c=img.getContext('2d');c.fillStyle='white';c.fillRect(0,0,img.width,img.height);c.drawImage(bmp,0,0,img.width,img.height);bmp.close();
  photoReady=true;
  if(key==='custom'){photoMode('pairs');message('접사에서 쓸 부분을 지정하고 대응점 세 쌍을 찍어 주세요.')}
  else photoMode('use');
 }
 const name=key=>key==='best'?'자동 · 여러 방향':key==='custom'?'내 접사':getLabel(key,catalog.mode==='face');
 function chooseSource(){
  const zone=$('Zone').value,left=zone.endsWith('L'),isHead=zone.startsWith('ear')||zone.startsWith('scalp')||catalog.mode==='face';
  const slot=isHead?(left?2:6):(left?1:7);
  const suggest=isHead&&record.combined?'head'+slot+'.png':'view'+slot+'.png';
  const items=catalog.sources.slice();
  if(record.combined)items.unshift('best');
  if(custom)items.push('custom');
  const best=zone==='axilla'?'best':zone?suggest:record.combined?'best':'front.png';
  $('Source').replaceChildren(...items.map(id=>new Option(name(id)+(id===best?' · 추천':''),id)));
  if(items.includes(best))$('Source').value=best;
  loadPhoto().catch(fail)
 }
 function picked(fit=false){
  viewer.select(selection,fit);show('select');
  $('Count').textContent=selection.size.toLocaleString()+'개 면 선택 · 반대편 자동 선택 없음';
  lock(false)
 }
 function selectTool(k){tool=k;radio('tool',k);$('Ring').hidden=true;if(ptool==='pairs')photoMode('use')}
 function preset(){
  const zone=$('Zone').value;
  selection=new Set(catalog.regions[zone]||[]);
  if(zone){
   const deg=zone==='axilla'?0:(zone.endsWith('L')?1:-1)*(zone.startsWith('ear')?90:zone.startsWith('scalp')?123:40);
   viewer.view(deg);
   $('Method').value=zone.startsWith('ear')?'photo':zone.startsWith('scalp')?'smooth':'blend';
   $('Protect').checked=zone.startsWith('axilla');
  }
  picked(!!zone);chooseSource();selectTool('turn')
 }
 const pos=(e,c)=>{let b=c.getBoundingClientRect();return [(e.clientX-b.left)/b.width,(e.clientY-b.top)/b.height]};
 function segment(c,a,b,diam,color){
  c.lineWidth=diam;c.strokeStyle=color;c.lineCap='round';c.beginPath();c.moveTo(...a);c.lineTo(b[0]+.05,b[1]);c.stroke();
 }
 function photoStroke(e,init=false){
  const p=pos(e,overlay);
  if(init&&ptool==='pairs'){
   if(coords.length<=coords2.length){message('먼저 모델에 점을 찍어 주세요.');return}
   coords2.push(p);paintOverlay();if(coords2.length===3&&+$('Opacity').value)$('Opacity').oninput();message(coords2.length===3?'세 점이 맞춰졌습니다. 영역 적용으로 확인하세요.':'다음 점을 모델에서 찍어 주세요.');return
  }
  if(ptool==='pairs'||(!init&&!overlay.hasPointerCapture(e.pointerId)))return;
  const c=mask.getContext('2d');
  if(!masked){c.clearRect(0,0,mask.width,mask.height);if(ptool==='avoid'){c.fillStyle='white';c.fillRect(0,0,mask.width,mask.height)}masked=true}
  if(init)overlay.setPointerCapture(e.pointerId);
  const xy=[p[0]*mask.width,p[1]*mask.height];
  c.globalCompositeOperation=ptool==='use'?'source-over':'destination-out';
  segment(c,init?xy:photoStroke.last,xy,2*+$('Radius').value*mask.width/overlay.clientWidth,'white');
  c.globalCompositeOperation='source-over';photoStroke.last=xy;paintOverlay();
 }
 overlay.onpointerdown=e=>{if(!working&&photoReady)photoStroke(e,true)};
 overlay.onpointermove=e=>{if(!working&&photoReady)photoStroke(e,false)};
 let drag=null;
 function brush(e,init=false){
  const uv=pos(e,stroke),point=[uv[0]*stroke.width,uv[1]*stroke.height],ctx=stroke.getContext('2d');
  if(init){
   if(ptool==='pairs'&&e.button===0&&!e.shiftKey){
    if(coords.length===3||coords.length!==coords2.length){message('사진에서 같은 점을 찍거나 대응점을 초기화하세요.');return}
    const p=viewer.point(...uv);if(!p)return;
    const aim=viewer.direction();
    if(axis&&axis.some((q,i)=>Math.abs(q-aim[i])>.008)){message('시점이 바뀌었습니다. 대응점을 다시 지정하세요.');return}
    axis=aim;coords.push(p);viewer.landmarks(coords);message('사진에서 같은 위치를 찍어 주세요.');return
   }
   const kind=e.shiftKey?'pan':e.button!==0?'turn':tool;
   stroke.setPointerCapture(e.pointerId);drag={kind,start:point,points:[point],subtract:e.altKey||kind==='remove'};ctx.clearRect(0,0,stroke.width,stroke.height)
  }
  if(!drag)return;
  const prev=drag.points.at(-1),dx=point[0]-prev[0],dy=point[1]-prev[1];
  if(drag.kind==='turn')viewer.turn(dx,dy);
  else if(drag.kind==='pan')viewer.pan(dx,dy);
  else segment(ctx,prev,point,drag.kind==='lasso'?2:+$('Radius').value*2,drag.subtract?'#e99c58':'#23caa4');
  drag.points.push(point);
 }
 stroke.onpointerdown=e=>{if(ready&&!working&&!drag)brush(e,true)};
 stroke.onpointermove=e=>{
  const r=$('Ring'),radius=+$('Radius').value;
  r.hidden=tool==='turn'||ptool==='pairs';r.style.width=r.style.height=2*radius+'px';
  r.style.left=e.offsetX+'px';r.style.top=e.offsetY+'px';
  if(drag)brush(e)
 };
 stroke.onpointerleave=()=>$('Ring').hidden=true;
 stroke.onpointercancel=()=>{drag=null;stroke.getContext('2d').clearRect(0,0,stroke.width,stroke.height)};
 stroke.onpointerup=e=>{
  if(!drag)return;const d=drag;drag=null;
  if($('Ghost')&&d.kind==='pan')$('Opacity').oninput();
  if($('Ghost')&&d.kind==='turn')$('Ghost').remove();
  if(d.kind==='pan'||d.kind==='turn')return;
  const c=stroke.getContext('2d');
  if(d.kind==='lasso'){c.beginPath();for(const xy of d.points)c.lineTo(...xy);c.closePath();c.fill()}
  for(const id of viewer.pickPixels(stroke)){if(d.subtract)selection.delete(id);else selection.add(id)}
  c.clearRect(0,0,stroke.width,stroke.height);picked();
 };
 stroke.oncontextmenu=e=>e.preventDefault();
 stroke.onwheel=e=>{e.preventDefault();viewer?.zoom(Math.exp(e.deltaY*.0012));if($('Ghost'))$('Opacity').oninput()};
 function operation(){
  const method=$('Method').value,source=$('Source').value;
  const op={faces:[...selection],mode:method,zone:$('Zone').value.startsWith('axilla')?'axilla':'manual',strength:+$('Power').value,match:+$('Tone').value,feather:+$('Fade').value,protect:$('Protect').checked};
  if(method!=='smooth'){
   op.source=source;
   if(source!=='best'){
    if(!photoReady)throw Error('사진을 불러오는 중입니다.');
    if(masked)op.mask=mask.toDataURL('image/png').split(',')[1];
    if(coords.length||source==='custom'){
     if(coords.length!==3||coords2.length!==3)throw Error('모델과 사진에서 대응점 세 쌍을 지정하세요.');
     op.pairs=coords.map((p,i)=>[...p,...coords2[i]]);op.direction=axis;
    }
    if(source==='custom')op.custom=img.toDataURL('image/png').split(',')[1];
   }
  }
  return op;
 }
 async function post(action,data){
  const headers={'Content-Type':'application/json'};if(catalog)headers['X-Studio-Source']=catalog.stamp;
  const body=JSON.stringify(data);
  if(body.length>18*1024*1024)throw Error('선택 자료가 큽니다. 먼저 사본을 저장하세요.');
  return req(url+action,{method:'POST',headers,body})
 }
 async function refresh(next){
  if(!next.length){steps=[];preview=null;show('original');message('이전 색상으로 되돌렸습니다.');return}
  message('선택한 표면에만 색상을 입히고 있습니다…');
  const buf=await (await post('preview',{steps:next})).arrayBuffer();
  const view=new DataView(buf),end=8+view.getUint32(0,true),offset=end+view.getUint32(4,true);
  const meta=JSON.parse(new TextDecoder().decode(new Uint8Array(buf,8,end-8)));
  await viewer.present(new Blob([buf.slice(end,offset)],{type:'image/png'}),new Blob([buf.slice(offset)],{type:'image/png'}));
  steps=next;preview=meta;show(meta.changed?'after':'mark');
  const last=meta.steps.at(-1);
  message('적용 '+steps.length+'회 · 변경 '+meta.changed.toLocaleString()+'픽셀 · 최근 사진 투영 '+last.projected.toLocaleString()+' · 주변색 '+last.estimated.toLocaleString()+' · 미투영 '+last.missing.toLocaleString())
 }
 const task=fn=>async()=>{if(working||!ready)return;lock(true);try{await fn()}catch(e){fail(e)}finally{if(!closed)lock(false)}};
 $('Apply').onclick=task(async()=>{await refresh([...steps,operation()]);future=[]});
 $('Undo').onclick=task(async()=>{const removed=steps.at(-1);await refresh(steps.slice(0,-1));future.push(removed)});
 $('Redo').onclick=task(async()=>{await refresh([...steps,future.at(-1)]);future.pop()});
 $('Save').onclick=task(async()=>{
  const result=await(await post('save',{steps,preview:preview.preview})).json();
  steps=[];lock(false);close();
  try{await done(result)}catch(error){alert('사본은 저장됐습니다. 작업 기록에서 다시 열어 주세요.')}
 });
 $('Zone').onchange=preset;
 $('Source').onchange=$('Method').onchange=()=>loadPhoto().catch(fail);
 $('Pick').onclick=()=>$('File').click();
 $('File').onchange=async()=>{
  const f=$('File').files[0];$('File').value='';if(!f)return;
  try{
   if(!['image/png','image/jpeg','image/webp'].includes(f.type)||f.size>16777216)throw Error('16MB 이하의 PNG, JPG, WebP를 선택하세요.');
   const test=await createImageBitmap(f);const ok=test.width*test.height<=26000000&&Math.min(test.width,test.height)>=96;test.close();
   if(!ok)throw Error('접사 크기를 확인하세요.');
   custom=f;
   if(!$('Source').querySelector('[value="custom"]'))$('Source').add(new Option('내 접사','custom'));
   $('Source').value='custom';await loadPhoto()
  }catch(e){fail(e)}
 };
 $('ResetPhoto').onclick=()=>{resetPhoto();if($('Source').value==='custom')photoMode('pairs')};
 $('Empty').onclick=()=>{selection.clear();$('Zone').value='';picked()};
 $('Fit').onclick=()=>picked(true);$('Home').onclick=()=>viewer.home();
 for(const b of el.querySelectorAll('[data-tool]'))b.onclick=()=>selectTool(b.dataset.tool);
 for(const b of el.querySelectorAll('[data-mode]'))b.onclick=()=>show(b.dataset.mode);
 for(const b of el.querySelectorAll('[data-view]'))b.onclick=()=>viewer.view(+b.dataset.view);
 for(const b of el.querySelectorAll('[data-photo]'))b.onclick=()=>photoMode(b.dataset.photo);
 for(const r of el.querySelectorAll('input[type=range]'))r.oninput=()=>{r.nextElementSibling.textContent=r.value};
 $('Opacity').oninput=()=>{
  const opacity=+$('Opacity').value;$('Opacity').nextElementSibling.textContent=opacity;
  if(!photoReady)return;
  let ghost=$('Ghost');if(!ghost){ghost=document.createElement('canvas');ghost.id='rpGhost';host.append(ghost)}
  ghost.width=host.clientWidth;ghost.height=host.clientHeight;
  const ctx=ghost.getContext('2d');
  if(coords2.length===3){
   const [p,q,r]=coords.map(pt=>viewer.mapPoint(pt));
   const [a,b,c]=coords2.map(([x,y])=>[x*img.width,y*img.height]);
   const u=b[0]-a[0],v=b[1]-a[1],s=c[0]-a[0],t=c[1]-a[1],det=u*t-v*s;
   if(Math.abs(det)<1){message('세 점을 삼각형으로 배치하세요.');return}
   const row=i=>[((q[i]-p[i])*t-(r[i]-p[i])*v)/det,((r[i]-p[i])*u-(q[i]-p[i])*s)/det];
   const [xx,xy]=row(0),[yx,yy]=row(1);
   ctx.setTransform(xx,yx,xy,yy,p[0]-xx*a[0]-xy*a[1],p[1]-yx*a[0]-yy*a[1]);
  }else{
   const scale=Math.min(ghost.width/img.width,ghost.height/img.height);
   ctx.setTransform(scale,0,0,scale,(ghost.width-img.width*scale)/2,(ghost.height-img.height*scale)/2);
  }
  ctx.drawImage(img,0,0);ghost.style.opacity=opacity/100;
 };
 try{
  const ctl=await(await post('catalog',{})).json();catalog=ctl;
  viewer=await regionViewport(host,await(await req('file/'+record.id+'/model.glb')).arrayBuffer(),ctl.count);
  observer=new ResizeObserver(()=>{if(closed)return;stroke.width=host.clientWidth;stroke.height=host.clientHeight});
  observer.observe(host);
  for(const [k,list] of Object.entries(ctl.regions))if(list.length)$('Zone').add(new Option(labels[k],k));
  ready=true;lock(false);selectTool('turn');picked();chooseSource();
  message('부위를 선택하거나 모델에 직접 칠하세요. 적용한 뒤 사본을 저장하세요.');
 }catch(e){lock(false);close();throw e}
}
