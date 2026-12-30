// Loaded only after the local development worktree and Studio session checks.
const stages={stable:'정식',lab:'실험실',dev:'개발 중',off:'비활성'};
const targets={general:'일반 설정',generation:'메시 생성',sculpt:'조형',rig:'부위 · 리깅',history:'작업 기록',export:'내보내기',viewer:'모델 화면',hair:'헤어'};
const rank={stable:3,lab:2,dev:1,off:0};
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const copy=rows=>rows.map(row=>({...row}));
const title=row=>stages[row.state]+(row.state==='off'?'':' · '+targets[row.place]+' · '+(row.on?'켜짐':'꺼짐'));
function node(tag,text,cls){
 const el=document.createElement(tag);
 if(cls)el.className=cls;
 if(text!=null)el.textContent=text;
 return el;
}
function button(text,label,handler){
 const el=node('button',text);
 el.type='button';el.title=label;el.setAttribute('aria-label',label);el.onclick=handler;
 return el;
}
function select(label,entries,value,handler){
 const el=node('select');el.setAttribute('aria-label',label);
 for(const [key,name] of entries)el.add(new Option(name,key));
 el.value=value;el.onchange=()=>handler(el.value);
 return el;
}
export function issues(rows,catalog){
 const map=new Map(rows.map(row=>[row.id,row]));
 const errors=[];
 for(const row of rows){
  const meta=catalog[row.id],parent=map.get(meta.needs);
  if(!parent||row.state==='off')continue;
  if(rank[row.state]>rank[parent.state])
   errors.push(meta.name+'을 사용하려면 '+catalog[parent.id].name+' 상태를 먼저 변경하세요.');
  else if(row.id==='keepAppliedHair'&&row.on&&!parent.on)
   errors.push('적용한 헤어 유지를 기본으로 켜려면 헤어 아틀리에도 기본으로 켜세요.');
 }
 return errors;
}
export async function mountManager(root,req,activeRevision){
 const get=async()=>await (await req('feature-manager')).json();
 let data=await get();
 if(!root.isConnected)return;
 let rows=copy(data.features),filter='all',preview=false,drag='',saving=false;
 const $=selector=>root.querySelector(selector);
 root.innerHTML=`
  <div class="fm-title"><div><h3>기능 관리</h3><p>저장한 구성은 다음에 스튜디오를 열 때 적용됩니다.</p></div><span>로컬 dev</span></div>
  <div class="fm-bar"><div class="fm-filters"></div><input type="search" aria-label="기능 검색" placeholder="기능 검색"></div>
  <div class="fm-caption"><span>기능 · 순서</span><span>상태</span><span>정식 배치</span><span>기본값</span></div>
  <div class="fm-list"></div>
  <div class="fm-bottom">
   <p class="fm-error" role="alert" hidden></p><p class="fm-message" role="status"></p>
   <div class="fm-actions">
    <button type="button" data-do="undo">직전 구성 복원</button>
    <button type="button" data-do="release">출시용 설정 저장</button>
    <button type="button" data-do="refresh" title="최신 구성 다시 읽기">다시 읽기</button>
    <button type="button" data-do="preview">변경 미리보기</button>
    <button type="button" data-do="save" class="primary">구성 저장</button>
   </div>
  </div>`;
 const list=$('.fm-list'),search=$('input[type=search]'),message=$('.fm-message'),warning=$('.fm-error');
 const action=name=>$('[data-do="'+name+'"]');
 const changed=()=>!equal(rows,data.features);
 const filters={all:'전체',...stages};
 function state(messageText=''){
  const errors=issues(rows,data.catalog);
  warning.hidden=!errors.length;warning.textContent=errors.join(' ');
  action('save').disabled=saving||!changed()||!!errors.length;
  action('release').disabled=saving||changed();
  action('undo').disabled=saving||!data.previous;
  action('preview').disabled=saving||(!preview&&!changed());
  action('preview').textContent=preview?'편집으로':'변경 미리보기';
  action('refresh').disabled=saving;
  root.dataset.dirty=String(changed());
  root.dataset.busy=String(saving);
  message.textContent=messageText||(changed()?'저장하지 않은 변경 사항이 있습니다.':data.revision!==activeRevision?'구성을 저장했습니다. 현재 창은 기존 설정을 유지합니다.':'기본값은 사용자가 따로 설정하지 않은 항목에 적용됩니다.');
 }
 function move(id,to,focus){
  const from=rows.findIndex(r=>r.id===id);
  if(saving||from<0||to<0||to>=rows.length||from===to)return;
  rows.splice(to,0,rows.splice(from,1)[0]);drag='';render();
  if(focus)list.querySelector('[data-id="'+id+'"] .fm-grip')?.focus();
 }
 function render(){
  list.replaceChildren();$('.fm-filters').replaceChildren();
  root.classList.toggle('fm-preview',preview);
  $('.fm-caption').hidden=preview;
  $('.fm-bar').hidden=preview;
  for(const [id,label] of Object.entries(filters)){
   const count=rows.filter(r=>id==='all'||r.state===id).length;
   const b=button(label+' '+count,label,()=>{filter=id;render()});
   b.setAttribute('aria-pressed',String(filter===id));$('.fm-filters').append(b);
  }
  const visible=rows.filter(r=>(filter==='all'||r.state===filter)&&
   (data.catalog[r.id].name+' '+r.id+' '+targets[r.place]).toLowerCase().includes(search.value.trim().toLowerCase()));
  for(const row of preview?rows:visible){
   const {id}=row,meta=data.catalog[id],idx=rows.indexOf(row);
   const old=data.features.find(r=>r.id===id),prior=data.features.indexOf(old);
   const line=node('div',null,'fm-row');line.dataset.id=id;line.dataset.state=row.state;
   if(!equal(row,old)||idx!==prior)line.classList.add('is-changed');
   if(preview){
    if(equal(row,old)&&idx===prior)continue;
    line.append(node('strong',meta.name),node('span',(prior+1)+'. '+title(old)),node('b','→'),node('span',(idx+1)+'. '+title(row)));
    list.append(line);continue;
   }
   const name=node('div',null,'fm-name');
   const pos=visible.indexOf(row);
   const arrows=node('div',null,'fm-arrows');
   const step=n=>move(id,rows.indexOf(visible[pos+n]),true);
   const up=button('⌃',meta.name+' 위로',()=>step(-1)),down=button('⌄',meta.name+' 아래로',()=>step(1));
   up.disabled=pos===0;down.disabled=pos===visible.length-1;
   arrows.append(up,down);
   const grip=button('⠿',meta.name+' 순서 이동',()=>{});
   grip.className='fm-grip';grip.draggable=true;grip.title='끌어서 이동하거나 위아래 방향키를 누르세요.';
   grip.onkeydown=e=>{if(['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();step(e.key==='ArrowUp'?-1:1)}};
   grip.ondragstart=e=>{drag=id;e.dataTransfer.setData('text/plain',id);e.dataTransfer.effectAllowed='move'};
   grip.ondragend=()=>{drag='';for(const el of list.children)el.classList.remove('fm-over')};
   line.ondragover=e=>{if(drag){e.preventDefault();line.classList.add('fm-over')}};
   line.ondragleave=()=>line.classList.remove('fm-over');
   line.ondrop=e=>{e.preventDefault();e.stopPropagation();line.classList.remove('fm-over');if(drag)move(drag,idx)};
   const info=node('div');info.append(node('strong',meta.name));
   if(meta.needs)info.append(node('small',data.catalog[meta.needs].name+' 필요'));
   name.append(grip,info,arrows);
   const status=select(meta.name+' 상태',Object.entries(stages),row.state,next=>{
    row.state=next;
    if(next==='off'||next==='lab'||next==='dev')row.on=false;
    else if(meta.action)row.on=true;
    render();
   });
   const target=select(meta.name+' 정식 배치',meta.places.map(x=>[x,targets[x]]),row.place,next=>{row.place=next;render()});
   target.disabled=meta.places.length===1||row.state==='off';
   const on=node('input');on.type='checkbox';on.setAttribute('role','switch');on.checked=row.on;
   on.disabled=row.state==='off'||(meta.action&&row.state==='stable');
   on.setAttribute('aria-label',meta.name+' 기본값');on.onchange=()=>{row.on=on.checked;render()};
   line.append(name,status,target,on);list.append(line);
  }
  if(!list.children.length)list.append(node('p',preview?'변경 사항이 없습니다.':'일치하는 기능이 없습니다.','fm-empty'));
  state();
 }
 search.oninput=render;
 action('preview').onclick=()=>{preview=!preview;render()};
 action('undo').onclick=()=>{
  if(!data.previous||!confirm('직전 구성을 편집 화면에 불러올까요? 저장해야 적용됩니다.'))return;
  rows=copy(data.previous);preview=true;render();
 };
 async function run(task){
  if(saving)return;
  saving=true;state('처리 중…');root.inert=true;
  let result;
  try{result=await task()}
  catch(e){result=e.message}
  finally{saving=false;root.inert=false;state(result)}
 }
 action('refresh').onclick=()=>{
  if(changed()&&!confirm('저장하지 않은 변경을 버리고 다시 읽을까요?'))return;
  run(async()=>{data=await get();rows=copy(data.features);preview=false;render();return '최신 구성을 불러왔습니다.'});
 };
 const post=async action=>await (await req('feature-manager',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({revision:data.revision,action,features:rows})})).json();
 action('save').onclick=()=>run(async()=>{
  data=await post('save');rows=copy(data.features);preview=false;render();
  return '로컬에 저장했습니다. 다음에 열면 적용됩니다.';
 });
 action('release').onclick=()=>run(async()=>{
  const result=await post('release');
  const link=node('a');link.download='feature-registry.json';
  const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)+'\n'],{type:'application/json'}));
  link.href=url;link.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
  return '출시용 JSON 다운로드를 요청했습니다. 개발 중 기능은 비활성으로 저장됩니다.';
 });
 render();
}
