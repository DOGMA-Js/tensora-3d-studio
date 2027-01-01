// Only live, locally captured packets enter this page-local store. The GPU
// overlay belongs to the active viewport. Inactive jobs own CPU arrays only.
const maxIdleBytes=192*1024*1024;

function identity({item,selected}){
 if(item?.status!=='done'||!item.id||!['model','base'].includes(selected))return null;
 return JSON.stringify([item.id,item.mode,selected]);
}

export function createAppliedHair({optics=()=>false,enabled,keepAppliedHair,notify}){
 const saved=new Map();
 let active=null,project=null,idleBytes=0;
 const keeping=()=>enabled()&&keepAppliedHair();
 function drop(key){
  const entry=saved.get(key);
  if(!entry)return;
  idleBytes-=entry.bytes;
  saved.delete(key);
  return entry;
 }
 function detach(){
  if(active)active.viewer.setAtelier(null);
  active=null;
 }
 function sync(){
  if(active&&enabled()&&(keeping()||!active.restored)&&active.optics!==optics()){
   const value=optics();
   try{active.viewer.setAtelier(active.packet,value);active.optics=value}
   catch{
    try{active.viewer.setAtelier(active.packet,active.optics)}catch{active=null}
    notify('헤어를 복원하지 못했습니다. 헤어 편집에서 다시 적용해 주세요.');
   }
  }
  if(keeping())return;
  saved.clear();idleBytes=0;
  // Returning to the old behavior keeps a manual application in this open
  // result, but removes a preview supplied by the experiment itself.
  if(!enabled()||active?.restored)detach();
 }
 function release(){
  if(active&&keeping()){
   const {id,key,packet,appliedProject}=active;
   const bytes=packet.data.byteLength+packet.indices.byteLength;
   drop(key);
   saved.set(key,{id,packet,appliedProject,bytes});
   idleBytes+=bytes;
   while(idleBytes>maxIdleBytes)drop(saved.keys().next().value);
  }
  detach();project=null;
 }
 function restore(state){
  if(!keeping()||active||!state.viewer)return;
  const key=identity(state),entry=drop(key);
  if(!entry)return;
  attach(state,key,entry,true);
 }
 // Carry a live application across this save only. A normal history load
 // must not inherit from a parent, even if a stored editOf happens to match.
 function forEdit(state,copy){
  const key=identity(state);
  if(!enabled()||!active||active.key!==key||state.selected!=='model'||
     copy?.editOf!==state.item.id||copy.mode!==state.item.mode||copy.id===copy.editOf)return;
  const target=identity({item:copy,selected:'model'});
  if(!target)return;
  const {packet,appliedProject:source}=active;
  // Only a direct in-session edit can retarget the editor's model key.
  // Leave the original project and the importer's model guard untouched.
  if(source?.model!==state.item.id+'-model.glb')return;
  const appliedProject={...source,model:copy.id+'-model.glb'};
  return next=>{
   if(!enabled()||active||!next.viewer||identity(next)!==target)return;
   attach(next,target,{id:copy.id,packet,appliedProject},false);
  };
 }
 function attach(state,key,entry,restored){
  const {id,packet,appliedProject}=entry;
  project=appliedProject;
  try{
   state.viewer.setAtelier(packet,optics());
   active={optics:optics(),key,id,viewer:state.viewer,packet,appliedProject,restored};
  }catch{
   // An unavailable overlay must never turn a successful model load into a
   // failed one. Keep the draft so the user can fit it again in the editor.
   notify('헤어를 복원하지 못했습니다. 헤어 편집에서 다시 적용해 주세요.');
  }
 }
 function close(state,action,packet,next){
  const key=identity(state);
  if(action==='apply'){
   if(!key||!state.viewer||!packet)throw Error('현재 모델이 없습니다.');
   try{state.viewer.setAtelier(packet,optics())}
   catch(error){
    // setAtelier releases the old GPU resources before attaching a replacement.
    if(active){
     try{active.viewer.setAtelier(active.packet,active.optics)}
     catch{active=null}
    }
    throw error;
   }
   drop(key);
   active={optics:optics(),key,id:state.item.id,viewer:state.viewer,packet,appliedProject:next,restored:false};
  }else if(action==='remove'){
   drop(key);detach();
  }
  if(next)project=next;
 }
 function forget(ids){
  for(const [key,entry] of saved)if(ids.has(entry.id))drop(key);
  if(active&&ids.has(active.id)){detach();project=null}
 }
 return {sync,release,restore,forEdit,close,forget,get applied(){return !!active},get project(){return project}};
}
