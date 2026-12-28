// Photo matching and the sculpt sliders share one pending revision.
const translations={
  "ko": {
    "tab": "사진 맞춤",
    "head": "두상",
    "body": "전신",
    "loading": "사진 외곽 계산 중…",
    "error": "외곽을 찾을 수 없습니다. 정면 사진과 배경을 확인하세요.",
    "partial": "정면 윤곽만 표시합니다. 깊이를 맞추려면 측면 사진이 필요합니다.",
    "outline": "사진 외곽",
    "handle": "클레이 조절점",
    "show": "가이드 표시",
    "fit": "사진에 맞추기",
    "reset": "맞춤 초기화",
    "opacity": "가이드·조절점",
    "help": "사진에 맞추기를 누르면 선택한 부위가 사진 윤곽에 맞춰집니다. 점을 당기거나 슬라이더로 정도를 조절하세요.",
    "saved": "저장하면 바꾼 부분에 사진을 다시 입힙니다. 원본과 맞춘 모델은 작업 기록에서 각각 열 수 있습니다.",
    "views": "개 시점",
    "strength": "강도",
    "close": "이 부위에 더 맞출 수 있는 조절점이 없습니다.",
    "guideEarL": "왼쪽 귀",
    "guideEarR": "오른쪽 귀",
    "guideNose": "코끝",
    "guideBack": "뒤통수",
    "guideCrown": "정수리",
    "guideWaist": "허리 폭",
    "guideHip": "골반 폭",
    "guideChest": "가슴 깊이",
    "guideArms": "팔 길이",
    "guideThigh": "허벅지",
    "ai": "AI 편집에서도 같은 맞춤 비율을 사용할 수 있습니다.",
    "depth": "사진 근거가 적은 깊이는 추정치입니다.",
    "undo": "되돌리기",
    "redo": "다시 실행",
    "angle": "보기 방향",
    "front": "정면",
    "left": "좌측",
    "right": "우측",
    "back": "후면"
  },
  "en": {
    "tab": "Photo fit",
    "head": "Head",
    "body": "Body",
    "loading": "Tracing photos…",
    "error": "No outline found. Check the front photo and background.",
    "partial": "Front outline only. Add a side photo to infer depth.",
    "outline": "Photo outline",
    "handle": "Clay handle",
    "show": "Show guide",
    "fit": "Fit to photos",
    "reset": "Reset fit",
    "opacity": "Guide and handles",
    "help": "Click a point to match it. Drag along its line or adjust the percentage below.",
    "saved": "Save to reapply the photos to edited areas. Both the original and fitted models stay in History.",
    "views": " views",
    "strength": "Strength",
    "close": "No measurable difference for this area.",
    "guideEarL": "Left ear",
    "guideEarR": "Right ear",
    "guideNose": "Nose tip",
    "guideBack": "Back of head",
    "guideCrown": "Crown",
    "guideWaist": "Waist",
    "guideHip": "Hips",
    "guideChest": "Chest depth",
    "guideArms": "Arm span",
    "guideThigh": "Thigh",
    "ai": "AI edits can use the same photo-fit percentages.",
    "depth": "Depth behind a silhouette is estimated.",
    "undo": "Undo",
    "redo": "Redo",
    "angle": "View direction",
    "front": "Front",
    "left": "Left",
    "right": "Right",
    "back": "Back"
  },
  "ja": {
    "tab": "写真合わせ",
    "head": "頭部",
    "body": "全身",
    "loading": "輪郭を計算中…",
    "error": "輪郭が見つかりません。正面写真と背景を確認してください。",
    "partial": "正面のみ。奥行きには側面写真が必要です。",
    "outline": "写真の輪郭",
    "handle": "操作点",
    "show": "ガイド表示",
    "fit": "写真に合わせる",
    "reset": "調整をリセット",
    "opacity": "ガイドと操作点",
    "help": "点を押して輪郭へ合わせます。線に沿ってドラッグするか、下の比率を調整してください。",
    "saved": "保存時に変更部位へ写真を再投影します。",
    "views": "方向",
    "strength": "強さ",
    "close": "この部位に測定可能な差がありません。",
    "guideEarL": "左耳",
    "guideEarR": "右耳",
    "guideNose": "鼻先",
    "guideBack": "後頭部",
    "guideCrown": "頭頂",
    "guideWaist": "ウエスト幅",
    "guideHip": "骨盤幅",
    "guideChest": "胸の奥行き",
    "guideArms": "腕の長さ",
    "guideThigh": "太もも",
    "ai": "AI編集でも同じ調整比率を使えます。",
    "depth": "見えない部分の奥行きは推定です。",
    "undo": "元に戻す",
    "redo": "やり直す",
    "angle": "視点",
    "front": "正面",
    "left": "左",
    "right": "右",
    "back": "背面"
  },
  "zh-CN": {
    "tab": "照片拟合",
    "head": "头部",
    "body": "全身",
    "loading": "正在计算轮廓…",
    "error": "找不到轮廓。请检查正面照片和背景。",
    "partial": "仅有正面轮廓。需要侧面照片来估计深度。",
    "outline": "照片轮廓",
    "handle": "控制点",
    "show": "显示辅助线",
    "fit": "匹配照片",
    "reset": "重置拟合",
    "opacity": "辅助线与控制点",
    "help": "点击控制点拟合到轮廓。沿线拖动或在下方调整百分比。",
    "saved": "保存副本时会将照片重新投射到修改区域。",
    "views": "个视角",
    "strength": "强度",
    "close": "此区域无可测量的差异。",
    "guideEarL": "左耳",
    "guideEarR": "右耳",
    "guideNose": "鼻尖",
    "guideBack": "后脑",
    "guideCrown": "头顶",
    "guideWaist": "腰宽",
    "guideHip": "骨盆宽度",
    "guideChest": "胸部深度",
    "guideArms": "臂展",
    "guideThigh": "大腿",
    "ai": "AI 编辑可使用相同的照片拟合比例。",
    "depth": "被遮挡处的深度为估计值。",
    "undo": "撤销",
    "redo": "重做",
    "angle": "视角",
    "front": "正面",
    "left": "左侧",
    "right": "右侧",
    "back": "背面"
  }
};
const el=(tag,cls,parent,txt='')=>{
 const n=document.createElement(tag);n.className=cls;n.textContent=txt;
 if(tag==='button')n.type='button';parent.append(n);return n;
};
export function mountHull({req,viewport,traceEars=false,current,get,set,frame,lock,enter,restore,history,step}){
 const tab=document.getElementById('hullTab'),pane=document.getElementById('hullPanel');
 const ranges=document.getElementById('sculptMain');
 const i18n=key=>(translations[window.GNM_LANG?.current()]||translations.en)[key];
 let data=null,active=false,token=0,part='head',opacity=74,visible=true,selected='',showOriginal=false;
 const controls=()=>data?.handles.filter(h=>h.group===part||(traceEars&&part==='body'&&h.key.startsWith('guideEar')))||[];
 function sync(){
  if(!active)return;
  pane.inert=lock();tab.disabled=lock();
  if(!data)return;
  const values=get();
  for(const row of pane.querySelectorAll('.hullControl')){
   const key=row.dataset.key,value=values[key]||0;
   row.querySelector('input').value=value;
   row.querySelector('output').value=value+'%';
   row.classList.toggle('selected',key===selected);
  }
  const counts=history();
  for(const name of ['undo','redo']){
   const button=pane.querySelector('[data-history="'+name+'"]');
   if(!button)continue;
   button.disabled=lock()||!counts[name];
   button.textContent=i18n(name)+' ('+counts[name]+')';
  }
  const reset=pane.querySelector('.hullReset');if(reset)reset.disabled=!controls().some(h=>values[h.key]);
  viewport().photoHull({data,group:part,selected,values,visible:visible&&!showOriginal,locked:lock(),opacity,onEdit:edit});
 }
 function edit(key,value,gesture=null){
  if(!active||lock())return;
  selected=key;showOriginal=false;set({[key]:value},key,gesture);sync();
 }
 function camera(id){document.querySelector('.directions [data-view="'+id+'"]')?.click()}
 function render(){
  tab.textContent=i18n('tab');
  if(!active||!data)return;
  pane.replaceChildren();
  const top=el('div','hullTop',pane);
  for(const id of ['head','body']){
   if(!data.views[id])continue;
   const button=el('button','',top,i18n(id));button.setAttribute('aria-pressed',part===id);
   button.onclick=()=>{part=id;selected='';frame(id);render()};
  }
  el('small','',top,data.views[part].length+i18n('views'));
  const box=el('section','hullLegend',pane);
  const line=el('div','hullLine',box);
  el('span','traceLegend',line,i18n('outline'));el('span','clayLegend',line,i18n('handle'));
  const toggle=el('input','hullToggle',line);toggle.type='checkbox';toggle.checked=visible;
  toggle.title=i18n('show');toggle.setAttribute('aria-label',i18n('show'));toggle.onchange=()=>{visible=toggle.checked;sync()};
  const slide=el('input','hullOpacity',box);slide.type='range';slide.min=0;slide.max=100;slide.value=opacity;
  slide.setAttribute('aria-label',i18n('opacity'));slide.oninput=()=>{opacity=+slide.value;sync()};
  const directions=el('div','hullAngles',box);directions.setAttribute('aria-label',i18n('angle'));
  for(const id of ['front','left','right','back']){
   el('button','',directions,i18n(id)).onclick=()=>camera(id);
  }
  const partial=data.partial.includes(part);
  if(traceEars){
   const count=data.handles.filter(h=>h.key.startsWith('guideEar')).length;
   el('p','hullNote',pane,window.GNM_LANG.t('귀 윤곽 추적 · 자동 조절 가능 {0}/2',count));
  }
  const historyRow=el('div','hullHistory',pane);
  for(const name of ['undo','redo']){
   const btn=el('button',name==='undo'?'hullUndo':'hullRedo',historyRow,i18n(name));
   btn.dataset.history=name;
   btn.title=i18n(name)+(name==='undo'?' · Ctrl+Z':' · Ctrl+Y');
   btn.onclick=()=>{if(!lock())step(name)};
  }
  if(partial||controls().length)el('p','hullNote',pane,i18n(partial?'partial':'help'));
  if(!controls().length){if(!partial)el('p','hullNote',pane,i18n('close'));sync();return}
  const actions=el('div','hullActions',pane);
  const pending=current()?.pendingEars||[];
  const waiting=controls().filter(h=>pending.includes(h.key.slice(-1))&&h.key.startsWith('guideEar'));
  const fit=el('button','primary hullAuto',actions,waiting.length?window.GNM_LANG.t('귀만 사진에 맞추기'):i18n('fit'));
  if(pending.length)el('p','hullNote',pane,window.GNM_LANG.t('귀 모양을 사진에 맞추고 조형 사본을 저장하세요. 맞춤이 끝난 귀에만 사진이 적용됩니다.'));
  fit.onclick=()=>{
   showOriginal=false;
   const targets=waiting.length?waiting:controls();
   set(Object.fromEntries(targets.map(h=>[h.key,h.evidence>=2?100:65])));
   sync();
  };

  for(const h of controls()){
   const row=el('div','hullControl',pane);row.dataset.key=h.key;
   const name=i18n(h.key);
   const btn=el('button','hullName',row,name);
   btn.title=name;btn.onclick=()=>{selected=h.key;camera(['guideNose','guideBack','guideChest'].includes(h.key)?'left':'front');sync()};
   const mm=Math.hypot(...h.target.map((x,i)=>x-h.point[i]));
   el('small','',row,mm.toFixed(1)+' mm');
   el('output','',row,'0%');
   const range=el('input','',row);range.type='range';range.min=0;range.max=100;range.step=1;
   range.setAttribute('aria-label',name+' · '+i18n('strength'));let gesture=null;
   range.onpointerdown=()=>{gesture={}};
   range.onpointerup=range.onpointercancel=range.onlostpointercapture=range.onblur=()=>{gesture=null};
   range.oninput=()=>edit(h.key,+range.value,gesture);
  }
  el('button','hullReset',pane,i18n('reset')).onclick=()=>{
   showOriginal=false;set(Object.fromEntries(controls().map(h=>[h.key,0])));sync();
  };
  el('p','hullNote',pane,[i18n('saved'),i18n('depth'),i18n('ai')].join(' '));
  sync();
 }
 function hide(){
  if(!active)return;
  active=false;token++;tab.setAttribute('aria-pressed','false');pane.hidden=true;ranges.hidden=false;
  viewport().photoHull(null);restore();
 }
 tab.textContent=i18n('tab');
 tab.onclick=async()=>{
  if(!current()||lock()||active)return;
  active=true;showOriginal=false;const stamp=++token;
  enter();tab.setAttribute('aria-pressed','true');ranges.hidden=true;pane.hidden=false;pane.scrollTop=0;
  if(!data){
   pane.replaceChildren();el('p','hullNote',pane,i18n('loading'));
   try{
    const response=await req('sculpt/'+current().id+'/guide',{method:'POST',body:JSON.stringify(traceEars?{traceEars:true}:{}),headers:{'Content-Type':'application/json'}});
    const payload=await response.json();
    if(!active||stamp!==token)return;
    data=payload;
   }catch{
    if(active&&stamp===token){pane.replaceChildren();el('p','hullNote',pane,i18n('error'))}
    return;
   }
  }
  if(!data.views[part])part=data.views.head?'head':'body';
  frame(part);render();
 };

 return {hide,render,showing:()=>active,refresh(original){showOriginal=original;sync()},
  dispose(){hide();data=null;selected='';part='head';visible=true;pane.replaceChildren()}};
}
