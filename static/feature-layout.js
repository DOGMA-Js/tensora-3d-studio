// Server policy sets availability. Per-user switches never grant developer access.
const by=id=>document.getElementById(id);
const gateKey='tensora.feature.switches.v1';
export function loadLayout(){
 const meta=document.querySelector('meta[name="studio-features"]');
 const config=meta?JSON.parse(meta.content):{features:[]};
 const rows=config.features;
 const items=new Map(rows.map(r=>[r.id,r]));
 const experimental=id=>['lab','dev'].includes(items.get(id)?.state);
 const blocked=id=>items.get(id)?.state==='off';
 const gates=rows.filter(r=>r.native&&experimental(r.id));
 let saved={};
 try{saved=JSON.parse(localStorage.getItem(gateKey))||{}}catch{}
 const enabled=id=>!blocked(id)&&(!items.get(id)?.native||!experimental(id)||!!(saved[id]??items.get(id).on));
 const initial=(id,stored)=>!blocked(id)&&(stored??items.get(id)?.on??false)===true;
 const mark=(el,hide)=>el?.toggleAttribute('data-feature-hidden',hide);
 const parking=document.createElement('div'),general=document.createElement('div'),history=document.createElement('div');
 parking.hidden=true;
 const native={
  atlas:['openAtlasV5','atlasV5Panel','atlasPrefit','atlasOrderHint'],region:['openRepair'],
  limbs:['openLimbs','lab-limbs'],humanDelight:['openDelight','lab-humanDelight'],
  guide:['lab-guide'],light:['lightCompare'],earTrace:['lab-earTrace'],
  autoEars:['lab-autoEars'],axillaGuard:['lab-axillaGuard']
 };
 function control(id){
  const el=by(id);
  if(id==='lab-limbs')return el?.closest('.labOptions');
  if(['atlasPrefit','lab-guide','lab-humanDelight'].includes(id))return el?.closest('label');
  return el?.closest('.genTool')||el;
 }
 let notify=()=>{};
 function refresh(){
  for(const [key,ids] of Object.entries(native))for(const id of ids)mark(control(id),!enabled(key));
  mark(by('atelierRail'),blocked('hairAtelier'));
  mark(by('rigDirectRow'),blocked('rigDirectManipulation'));
  mark(by('chooseExportFolder')?.closest('label'),blocked('exportFolder'));
  document.body.toggleAttribute('data-no-export-folder',blocked('exportFolder'));
  for(const id of ['rigAdaptive','paneAdaptiveRig'])mark(by(id)?.closest('.labRow'),blocked('adaptiveRig'));
  for(const row of gates)by('feature-'+row.id).checked=enabled(row.id);
 }
 function saveGates(){
  try{localStorage.setItem(gateKey,JSON.stringify(saved))}catch{
   const el=by('labError');el.hidden=false;el.textContent='현재 창에만 적용됩니다.';
  }
 }
 function resetGates(){if(gates.length){for(const row of gates)saved[row.id]=false;saveGates()}}
 function park(){
  if(!parking.isConnected)return;
  parking.append(by('labPrefs'),general,history);
 }
 function settings(){
  by('labSlot').replaceWith(by('labPrefs'));
  by('generalPrefs').append(general);
  by('labPrefs').hidden=true;
  refresh();
 }
 function inHistory(){by('historyList').prepend(history)}
 function mount(markup,bind,icons,onChange){
  notify=onChange;
  document.body.append(parking);
  parking.innerHTML=markup;
  parking.append(general,history);
  const lab=by('labPrefs'),slots={general,history};
  const slot=place=>{
   if(!slots[place]){
    const host={generation:'generationTools',rig:'rigPane',sculpt:'sculptExtras',export:'downloads'}[place];
    const box=document.createElement('div');
    box.className='feature-slot';
    if(host==='downloads')by(host).prepend(box);
    else by(host).append(box);
    slots[place]=box;
   }
   return slots[place];
  };
  const group=row=>by('labGroup-'+row.group).querySelector('.labContents');
  for(const row of rows){
   const {id,state,place}=row;
   if(row.native){
    if(experimental(id)){
     const line=document.createElement('div');
     line.className='labRow';
     const label=document.createElement('label'),box=document.createElement('input');
     box.id='feature-'+id;box.type='checkbox';box.setAttribute('role','switch');
     label.htmlFor=box.id;label.textContent=row.name;
     line.append(label,box);
     if(row.version){const tag=document.createElement('span');tag.textContent=row.version;label.after(tag)}
     box.onchange=()=>{saved[id]=box.checked;saveGates();refresh();notify()};
     group(row).append(line);
     if(state==='dev')line.dataset.developerOnly='';
    }
    continue;
   }
   const input=by('lab-'+id);
   const block=input.closest('.labExperiment')||input.closest('.labRow');
   const parts=[block];
   if(id==='photoFit')parts.push(by('launchPhotoFit'));
   if(id==='adaptiveRig')parts.push(block.nextElementSibling);
   if(experimental(id)){
    if(state==='dev')block.dataset.developerOnly='';
    group(row).append(...parts);
    continue;
   }
   // Keep bindings and stored choices in one place even when an item is hidden.
   parking.append(...parts);
   if(state==='off')continue;
   if(id==='adaptiveRig'){
    const box=by('paneAdaptiveRig').closest('.rigOptions');
    if(place==='general')mark(box,true);
    else slot('rig').append(box);
    continue;
   }
   if(id==='exportFolder'&&place==='export')continue;

   if(id==='bustTopo'&&place==='export')slot('export').append(by('topoExport'));
   const main=input.closest('.labOptions')||input.closest('.labRow');
   const host=slot(place==='hair'?'general':place);
   host.append(main);
   if(id==='photoFit')host.append(by('launchPhotoFit'));
   if(id==='hairV10')main.querySelector('label').textContent='헤어 물리 생성';
   if(id==='bustTopo'){
    main.querySelector('span').textContent='전신+얼굴 완료 작업에서 별도 GLB 저장';
    by('topoLimit').textContent=by('topoLimit').textContent.split(' · ').at(-1);
   }
  }
  // Keep command panels and input-specific sections together in their native panes.
  const generation=by('generationTools');
  for(const row of rows){
   const id=row.id;
   if(['earTrace','autoEars','axillaGuard'].includes(id))generation.insertBefore(control('lab-'+id),slots.generation||null);
   if(['limbs','region','humanDelight'].includes(id)){
    const button=by(native[id][0]);button.parentElement.append(button);
   }
  }
  for(const section of lab.querySelectorAll('.labGroup')){
   if(!section.querySelector('input[role=switch],#labChestNotice'))section.remove();
   else if(rows.some(r=>r.group===section.id.slice(9)&&!r.native&&!experimental(r.id)))
    section.querySelector('.labHeading small').hidden=true;
  }
  general.className=history.className='feature-slot';
  icons(parking);
  const refreshText=[parking,...Object.values(slots).filter(x=>!parking.contains(x))].map(el=>bind(el));
  window.addEventListener('gnm:language',()=>refreshText.forEach(render=>render()));
  refresh();
 }
 return {mount,settings,park,inHistory,enabled,initial,blocked,experimental,refresh,resetGates,
  gateActive:()=>gates.some(r=>enabled(r.id)),editor:config.editor,revision:config.revision,items};
}
