// Desktop workbench chrome. Existing Studio controls remain the only action handlers.
const one=(selector)=>document.querySelector(selector);
const all=(selector,root=document)=>Array.from(root.querySelectorAll(selector));
const t=(key)=>window.GNM_LANG?.t(key)??key;
const futureTools={
 'hair':['헤어 디자인','헤어 디자인 도구는 준비 중입니다. 현재는 모델 생성과 리깅 작업을 이용할 수 있습니다.']
};
const toolTargets={generate:'#meshTab','sculpt-face':'#sculptTab','sculpt-body':'#sculptTab',motion:'#bodyMotionTab',rig:'#rigToggle',review:'#reviewOpen',export:'#save'};
function init(){
 const menubar=one('.wb-menubar');
 if(!menubar)return;
 const trigger=one('#wbMenu-main'),panel=one('#wbPanel-main');
 if(!trigger||!panel)return;
 const categories=all('[data-wb-category]',panel),tools=all('button[data-wb-tool]');
 const future=one('#futurePane');let menu=null,submenu=null,preview=null,scheduled=false;
 let pendingHover=null,hoverTimer=null,suppressFocus=false,pointerType='',triggerPointer='',touchMenu=false;
 const canHover=()=>window.matchMedia?.('(hover: hover) and (pointer: fine)')?.matches??true;
 const targetFor=(b)=>{try{return one(b.dataset.wbAction)}catch{return null}};
 function unavailable(el){return !el||el.disabled||el.hidden||el.getAttribute('aria-disabled')==='true'||(['addPhotos','addZip'].includes(el.id)&&['#rigToggle','#sculptTab','#bodyMotionTab'].some(s=>one(s)?.getAttribute('aria-pressed')==='true'))}
 function syncActions(){
  for(const b of all('[data-wb-action]',menubar)){
   const disabled=unavailable(targetFor(b));
   if(b.disabled!==disabled)b.disabled=disabled;
   b.setAttribute('aria-disabled',String(disabled));
  }
 }
 const submenuFor=(category)=>document.getElementById(category.dataset.wbCategory);
 const menuEntries=(sub)=>[...all('[data-wb-back]',sub),...all('[data-wb-action]',sub)].filter(b=>!b.disabled&&!b.hidden);
 const clamp=(v,a,b)=>Math.max(a,Math.min(v,Math.max(a,b)));
 const viewport=()=>({w:window.innerWidth,h:window.innerHeight});
 function placeRoot(){
  const anchor=trigger.getBoundingClientRect(),box=panel.getBoundingClientRect(),{w,h}=viewport();
  panel.style.left=`${clamp(anchor.left,8,w-box.width-8)}px`;
  panel.style.top=`${clamp(anchor.bottom+6,8,h-box.height-8)}px`;
 }
 function placeSubmenu(){
  if(!menu||!submenu)return;
  const {category,sub}=submenu,back=all('[data-wb-back]',sub)[0];
  const hadBackFocus=Boolean(back&&document.activeElement===back);
  // Measure the full panel before deciding which side can fit. The compact
  // fallback hides only the categories, never the selected menu's commands.
  panel.dataset.wbCompact='false';sub.dataset.wbPlacement='right';if(back)back.hidden=true;
  const anchor=category.getBoundingClientRect(),root=panel.getBoundingClientRect(),{w,h}=viewport();
  let box=sub.getBoundingClientRect(),left=root.right-1,top=anchor.top-5;
  if(left+box.width>w-8){
   const alternative=root.left-box.width+1;
   if(alternative>=8){left=alternative;sub.dataset.wbPlacement='left'}
   else{
    sub.dataset.wbPlacement='compact';panel.dataset.wbCompact='true';if(back)back.hidden=false;
    box=sub.getBoundingClientRect();left=root.left;top=root.top;
   }
  }
  sub.style.left=`${clamp(left,8,w-box.width-8)}px`;
  sub.style.top=`${clamp(top,8,h-box.height-8)}px`;
  if(hadBackFocus){if(back&&!back.hidden)back.focus();else focusCategory(category)}
  else if(sub.dataset.wbPlacement==='compact'&&document.activeElement===category)menuEntries(sub)[0]?.focus();
 }
 function clearHover(){if(hoverTimer!==null)clearTimeout(hoverTimer);hoverTimer=null;pendingHover=null}
 function focusCategory(category){suppressFocus=true;category?.focus();suppressFocus=false}
 function closeSubmenu(focus=false){
  clearHover();if(!submenu)return;
  const {category,sub}=submenu;submenu=null;
  sub.hidden=true;category.setAttribute('aria-expanded','false');panel.dataset.wbCompact='false';
  if(focus)focusCategory(category);
 }
 function close(focus=false){
  if(!menu)return;
  closeSubmenu();menu=null;touchMenu=false;panel.hidden=true;trigger.setAttribute('aria-expanded','false');
  if(focus)trigger.focus();
 }
 function openRoot(edge=null){
  if(menu)return;
  syncActions();touchMenu=edge===null&&(!canHover()||triggerPointer==='touch');
  menu={panel};panel.hidden=false;trigger.setAttribute('aria-expanded','true');placeRoot();
  // Opening the logo must never expose a submenu. Keyboard opening places
  // focus on the first/last category without auto-expanding it.
  if(edge!==null)focusCategory(edge==='last'?categories.at(-1):categories[0]);else trigger.focus();
 }
 function openSubmenu(category,edge=null){
  if(!menu)return;
  const sub=submenuFor(category);if(!sub)return;
  clearHover();
  if(submenu?.category!==category){
   const hadLeafFocus=Boolean(submenu?.sub.contains(document.activeElement));
   closeSubmenu();syncActions();submenu={category,sub};sub.hidden=false;category.setAttribute('aria-expanded','true');
   if(hadLeafFocus)focusCategory(category);placeSubmenu();
  }
  if(edge!==null){const list=menuEntries(sub);(edge==='last'?list.at(-1):list.find(b=>b.dataset.wbAction)||list[0])?.focus()}
 }
 panel.hidden=true;trigger.setAttribute('aria-expanded','false');panel.dataset.wbCompact='false';
 trigger.addEventListener('pointerdown',e=>{triggerPointer=e.pointerType||''});
 trigger.addEventListener('pointercancel',()=>{triggerPointer=''});
 trigger.addEventListener('click',e=>{
  if(e.pointerType==='touch')triggerPointer='touch';
  if(menu)close(true);else openRoot();triggerPointer='';
 });
 for(const category of categories){
  const sub=submenuFor(category);if(!sub)continue;
  sub.hidden=true;category.setAttribute('aria-expanded','false');
  category.addEventListener('pointerenter',e=>{
   // Touch browsers can leave a compatibility mouse pointer behind. A logo
   // tap must still reveal only categories, never open a flyout under it.
   if(!menu||touchMenu||!canHover()||e.pointerType==='touch')return;
   clearHover();if(submenu?.category===category)return;
   if(!submenu){openSubmenu(category);return}
   // Delayed switching lets a diagonal pointer pass across another category
   // toward the already open flyout. Entering the flyout cancels the switch.
   pendingHover=category;hoverTimer=setTimeout(()=>{if(menu&&pendingHover===category)openSubmenu(category)},180);
  });
  category.addEventListener('pointerleave',()=>{if(pendingHover===category)clearHover()});
  category.addEventListener('pointerdown',e=>{pointerType=e.pointerType||''});
  category.addEventListener('pointercancel',()=>{pointerType=''});
  category.addEventListener('focus',()=>{if(menu&&!suppressFocus&&!touchMenu&&canHover()&&pointerType!=='touch')openSubmenu(category)});
  category.addEventListener('click',e=>{
   const touch=touchMenu||!canHover()||(e.pointerType||pointerType)==='touch';pointerType='';
   if(touch&&submenu?.category===category){closeSubmenu(true);return}
   openSubmenu(category,e.detail===0?'first':null);
  });
  sub.addEventListener('pointerenter',clearHover);
  for(const back of all('[data-wb-back]',sub))back.addEventListener('click',()=>closeSubmenu(true));
 }
 // Defer proxy clicks until the menu click has bubbled (the original app closes
 // any existing export popover on an unrelated document click).
 function proxy(target,settingsTab){
  if(unavailable(target))return;
  setTimeout(()=>{
   if(unavailable(target))return;
   // On small screens the inspector overlays the scene, including its export menu.
   if(target.id==='save'&&window.matchMedia('(max-width: 920px)').matches)showInspector(false);
   target.click();
   if(settingsTab)one(settingsTab)?.click();
  },0);
 }
 menubar.addEventListener('click',e=>{
  const b=e.target.closest('[data-wb-action]');
  if(!b||!menu||!submenu?.sub.contains(b)||b.disabled)return;
  const target=targetFor(b);close(true);
  if(['past','reset','meshTab','rigToggle','sculptTab','addPhotos','addZip'].includes(target?.id)){if(preview)closePreview();if(target.id!=='past')showInspector(true)}
  proxy(target,b.dataset.wbLab!==undefined?'#labChoice':b.dataset.wbMotion!==undefined?'#motionChoice':null);
 });
 document.addEventListener('click',e=>{if(menu&&!menubar.contains(e.target))close()});
 window.addEventListener('resize',()=>{if(menu){placeRoot();placeSubmenu()}});
 document.addEventListener('keydown',e=>{
  const key=e.key,category=e.target.closest?.('[data-wb-category]'),onTrigger=e.target===trigger;
  if(!menu){
   if(onTrigger&&['ArrowDown','ArrowUp','Enter',' '].includes(key)){e.preventDefault();e.stopPropagation();openRoot(key==='ArrowUp'?'last':'first')}
   return;
  }
  if(key==='Tab'){close(true);return}
  if(!['Escape','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Home','End','Enter',' '].includes(key))return;
  if(!menubar.contains(e.target))return;
  const inSub=Boolean(submenu?.sub.contains(e.target));
  // Commands and Back retain native Enter/Space activation.
  if(inSub&&['Enter',' '].includes(key))return;
  pointerType='';touchMenu=false;e.preventDefault();e.stopPropagation();
  if(key==='Escape'){if(submenu)closeSubmenu(true);else close(true);return}
  if(inSub){
   if(key==='ArrowLeft'){closeSubmenu(true);return}
   if(key==='ArrowRight')return;
   const list=menuEntries(submenu.sub),i=list.indexOf(document.activeElement);
   if(list.length)list[key==='Home'?0:key==='End'?list.length-1:i<0?(key==='ArrowUp'?list.length-1:0):(i+(key==='ArrowUp'?-1:1)+list.length)%list.length].focus();
   return;
  }
  if(onTrigger){
   if(['Enter',' '].includes(key)){close(true);return}
   if(key==='ArrowLeft'){close(true);return}
   closeSubmenu();focusCategory(key==='ArrowUp'||key==='End'?categories.at(-1):categories[0]);return;
  }
  if(!category)return;
  if(key==='ArrowLeft'){if(submenu)closeSubmenu(true);else close(true);return}
  if(['ArrowRight','Enter',' '].includes(key)){openSubmenu(category,'first');return}
  const i=categories.indexOf(category);
  if(i>=0&&categories.length){
   const next=categories[key==='Home'?0:key==='End'?categories.length-1:(i+(key==='ArrowUp'?-1:1)+categories.length)%categories.length];
   // Explicit keyboard navigation also works on a coarse-pointer device,
   // without relying on desktop hover or the touch device's focus events.
   focusCategory(next);if(next)openSubmenu(next);
  }
 },true);
 const toggle=one('#wbInspectorToggle');
 function showInspector(open){
  document.body.classList.toggle('wb-inspector-open',open);
  toggle?.setAttribute('aria-expanded',String(open));
 }
 toggle?.addEventListener('click',()=>showInspector(!document.body.classList.contains('wb-inspector-open')));
 function openPreview(tool){
  if(!futureTools[tool]||!future)return;
  preview=tool;future.hidden=false;update();
  one('#futureReturn')?.focus();
 }
 function closePreview(){
  preview=null;if(future)future.hidden=true;update();
 }
 one('#futureReturn')?.addEventListener('click',()=>{closePreview();proxy(one('#meshTab'));one('[data-wb-tool="generate"]')?.focus()});
 for(const b of tools)b.addEventListener('click',()=>{
  const tool=b.dataset.wbTool;
  if(futureTools[tool]){
   if(one('#bodyMotionTab')?.getAttribute('aria-pressed')==='true')one('#meshTab').click();
   if(one('#sculptTab')?.getAttribute('aria-pressed')==='true'){
    one('#meshTab').click();
    if(one('#sculptTab').getAttribute('aria-pressed')==='true')return;
   }
   showInspector(true);openPreview(tool);return
  }
  if(tool==='sculpt-face'||tool==='sculpt-body'){
   const tab=one('#sculptTab');
   if(unavailable(tab))return;
   closePreview();showInspector(true);
   tab.dataset.requestArea=tool==='sculpt-face'?'face':'body';
   tab.click();delete tab.dataset.requestArea;return;
  }
  if(tool==='compare'){
   const box=one('#compareBox');
   if(box&&!box.hidden){box.scrollIntoView({block:'nearest',inline:'nearest'});(one('#compareBox button.selected')||one('#compareBox button'))?.focus()}
   return;
  }
  if(tool==='generate'||tool==='rig'||tool==='motion'){closePreview();showInspector(true)}
  if(toolTargets[tool])proxy(one(toolTargets[tool]));
 });
 // Original tabs can still be activated through keyboard, menu or application code.
 for(const selector of ['#meshTab','#sculptTab','#rigToggle','#bodyMotionTab'])one(selector)?.addEventListener('click',()=>{if(preview)closePreview();showInspector(true)});
 const put=(selector,value)=>{const el=one(selector);if(el&&el.textContent!==value)el.textContent=value};
 function update(){
  syncActions();
  const rig=one('#rigToggle'),compare=one('#compareBox');
  const sculpt=one('#sculptTab');
  const real=one('#bodyMotionTab')?.getAttribute('aria-pressed')==='true'?'motion':sculpt?.getAttribute('aria-pressed')==='true'
   ?(sculpt.dataset.sculptArea==='body'?'sculpt-body':'sculpt-face')
   :rig?.getAttribute('aria-pressed')==='true'?'rig':'generate';
  const current=preview||real;
  if(document.body.dataset.wbTool!==current)document.body.dataset.wbTool=current;
  for(const b of tools){
   const tool=b.dataset.wbTool,active=current===tool;
   if(b.getAttribute('aria-pressed')!==String(active))b.setAttribute('aria-pressed',String(active));
   const disabled=tool==='compare'?(!compare||compare.hidden):
    tool==='sculpt-body'&&sculpt?.dataset.meshMode!=='body'?true:
    toolTargets[tool]?unavailable(one(toolTargets[tool])):false;
   if(b.disabled!==disabled)b.disabled=disabled;
  }
  if(preview){put('#futureTitle',t(futureTools[preview][0]));put('#futureDescription',t(futureTools[preview][1]))}
  put('#wbConnection',one('#connected')?.textContent||'');
  put('#wbGeometry',one('#titleplate')?.hidden?'':one('#dimensions')?.textContent||'');
  put('#wbMode',preview?t(futureTools[preview][0]):real==='motion'?'전신 모션':real==='rig'?(one('#rigTabLabel')?.textContent||t('부위 · 리깅')):
   t(real==='sculpt-body'?'신체 조형':real==='sculpt-face'?'얼굴 조형':'메시 생성'));
 }
 function schedule(){if(!scheduled){scheduled=true;queueMicrotask(()=>{scheduled=false;update()})}}
 const observer=new MutationObserver(schedule);
 // Observe the original controls only, never our own mirrors or chrome.
 const originals=new Set([one('#meshTab'),one('#rigToggle'),one('#compareBox'),one('#connected'),one('#dimensions'),one('#titleplate'),one('#rigTabLabel'),...Object.values(toolTargets).map(one),...all('[data-wb-action]',menubar).map(targetFor)].filter(Boolean));
 for(const el of originals)observer.observe(el,{attributes:true,attributeFilter:['disabled','hidden','aria-pressed','aria-disabled','data-sculpt-area','data-mesh-mode'],childList:true,characterData:true,subtree:true});
 window.addEventListener('gnm:language',schedule);
 update();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
