import {Euler,Quaternion,Vector3,MathUtils} from 'three';

const {clamp,degToRad,radToDeg}=MathUtils;
const threshold=4;
const leftArm=[32,33,34,35],rightArm=[8,9,10,11],head=[4,5];
const chainFor=i=>leftArm.includes(i)?leftArm:rightArm.includes(i)?rightArm:head.includes(i)?head:null;
const round=n=>Math.round(clamp(n,-180,180)*1000)/1000;
const quaternion=row=>new Quaternion().setFromEuler(new Euler(...row.map(degToRad)));

// The side-panel sliders can use linked motion even with pointer editing off.
// Precision inputs at a dot deliberately edit only its own local rotation.
export function setJointAngle(angles,index,axis,value,linked){
 const chain=linked&&angles.length===64&&chainFor(index);
 const delta=value-angles[index][axis];
 if(chain){
  const gain=chain===head?[.32,.55]:[.16,.42,.30,.14];
  chain.forEach((i,k)=>{
   if(i!==index)angles[i][axis]=round(angles[i][axis]+gain[k]*delta);
  });
 }
 angles[index][axis]=round(value);
}

// Distances are in CSS pixels, independent of WebGL resolution and zoom.
// The caller supplies only control pivots. Correctives have no editable index.
export function controlHit(points,parents,x,y,radius,lines){
 const near=[];
 for(const p of points){
  if(Math.abs(p.z)>1)continue;
  const d=Math.hypot(p.x-x,p.y-y);
  if(d<=radius)near.push({index:p.index,d,z:p.z});
 }
 near.sort((a,b)=>a.d-b.d||a.z-b.z||a.index-b.index);
 // Preserve fine finger targeting. Only visually coincident dots cycle.
 if(near.length&&near[0].d<=Math.min(radius,5)){
  return {index:near[0].index,dot:true,stack:near.filter(p=>p.d-near[0].d<.75).map(p=>p.index)};
 }
 let edge=null;
 if(lines)for(const b of points){
  const a=points[parents[b.index]];
  if(!a||Math.abs(a.z)>1||Math.abs(b.z)>1)continue;
  const dx=b.x-a.x,dy=b.y-a.y,len=dx*dx+dy*dy;
  if(len<1)continue;
  const u=((x-a.x)*dx+(y-a.y)*dy)/len;
  if(u<=0||u>=1)continue;
  const d=Math.hypot(x-a.x-u*dx,y-a.y-u*dy);
  if(d<=radius*.65&&(!edge||d<edge.d)){
   // A collarbone, hip or neck connector belongs to its limb. Driving
   // the shared torso at that edge would rotate the opposite side too.
   const index=[4,8,32,56,60].includes(b.index)?b.index:a.index;
   edge={index,d,dot:false};
  }
 }
 if(edge&&(!near.length||edge.d+3<near[0].d))return edge;
 return near.length?{index:near[0].index,dot:true,stack:[near[0].index]}:edge;
}

function dragPlan(hit,points,parents,angles,view,linked){
 const pick=hit.index,chain=linked&&chainFor(pick);
 const arm=chain&&chain!==head;
 // Dragging a joint moves its pivot via the incoming segment. A segment
 // rotates about its own proximal joint, never about the opposite limb.
 const incoming=hit.dot&&([10,11,34,35,57,58,59,61,62,63].includes(pick)||
    (pick>=12&&pick<=31)||(pick>=36&&pick<=55));
 const driver=incoming?parents[pick]:pick;
 const pivot=arm?chain[0]:driver;
 const weights=arm?[.16,.72,.26,.12]:chain===head?[.3,.7]:[1];
 const world=[];
 const start=angles.map((row,i)=>{
  const q=quaternion(row);
  world[i]=parents[i]<0?q.clone():world[parents[i]].clone().multiply(q);
  return q;
 });
 const targets=(chain||[driver]).map((i,k)=>{
  const frame=view.clone();
  if(parents[i]>=0)frame.multiply(world[parents[i]]);
  return {i,frame,local:start[i],gain:weights[k]};
 });
 const origin=points[pivot];
 const face=head.includes(pick);
 const next=points[parents.indexOf(pick)];
 const lever=next&&Math.hypot(next.x-origin.x,next.y-origin.y)>12?next:null;
 return (dx,dy,x,y)=>{
  // Map the pointer arc around the joint to the view plane, then convert
  // into each parent's rest frame. Always start from pointer-down angles.
  // A grab at the pivot has no screen-space lever. Use its first child
  // as a virtual handle, so lifting a straight arm rotates it in plane.
  const handle=lever&&Math.hypot(x-origin.x,y-origin.y)<12?lever:{x,y};
  const sx=handle.x-origin.x,sy=origin.y-handle.y,len=Math.hypot(sx,sy);
  let turn;
  if(face||len<12){
   const speed=face?.009:.012;
   turn=new Vector3(dy*speed,dx*speed,0);
  }else{
   const cross=-sx*dy-sy*dx,dot=sx*(sx+dx)+sy*(sy-dy);
   const arc=Math.atan2(cross,dot);
   const radial=clamp((sx*dx-sy*dy)/(len*len),-1,1);
   turn=new Vector3(-sy/len*radial*.45,sx/len*radial*.45,arc);
  }
  const angle=Math.min(turn.length(),face?1.25:1.8);
  turn.normalize();
  for(const {i,frame,local,gain} of targets){
   const axis=turn.clone().applyQuaternion(frame.clone().invert());
   const q=new Quaternion().setFromAxisAngle(axis,angle*gain).multiply(local);
   const e=new Euler().setFromQuaternion(q);
   angles[i]=[e.x,e.y,e.z].map(v=>round(radToDeg(v)));
  }
 };
}

export function rigInteractions({canvas,camera,scene,dots,parents,angles,adaptive,visible,meshPick,select,deform,schedule}){
 let flags={},ui={},press=null,cycle=null,dragFrame=0,blockHome=false;
 const body=angles.length===64;
 function project(){
  const r=canvas.getBoundingClientRect();
  scene.updateWorldMatrix(true,false);camera.updateMatrixWorld();
  const point=new Vector3();
  return angles.map((_,index)=>{
   point.fromBufferAttribute(dots.attributes.position,index).applyMatrix4(scene.matrixWorld).project(camera);
   return {index,x:(1+point.x)*r.width/2,y:(1-point.y)*r.height/2,z:point.z};
  });
 }
 function refresh(){
  if(!visible()||!ui.anchor||ui.active?.()==null)return;
  ui.anchor(project()[ui.active()]);
 }
 function cancel(){
  if(dragFrame)cancelAnimationFrame(dragFrame);
  dragFrame=0;
  if(press?.drag){
   press.base.forEach((row,i)=>angles[i]=row);
   deform();ui.preview?.();
  }
  press=null;
 }
 function configure(next,callbacks){
  cancel();cycle=null;flags=body?next:{};ui=callbacks;
  const extended=adaptive&&flags.rigExtendedPicking;
  ui.hide?.();
  schedule();
  return !!extended;
 }
 function down(e,otherPointer){
  cancel();blockHome=false;
  if(otherPointer||!e.isPrimary||e.button!==0||e.shiftKey||e.ctrlKey||e.metaKey)return;
  const extended=adaptive&&flags.rigExtendedPicking;
  const enabled=visible()&&(flags.rigDirectManipulation||flags.rigPointEditor||extended);
  if(enabled&&e.altKey)return;
  press={id:e.pointerId,x:e.clientX,y:e.clientY};
  if(!enabled||e.pointerType==='touch')return;
  const r=canvas.getBoundingClientRect(),points=project();
  const x=e.clientX-r.left,y=e.clientY-r.top;
  const hit=controlHit(points,parents,x,y,extended?12:6,flags.rigDirectManipulation||extended);
  if(!hit)return;
  blockHome=true;
  if(hit.stack?.length>1&&cycle&&Math.hypot(x-cycle.x,y-cycle.y)<2){
   const n=hit.stack.indexOf(cycle.index);
   hit.index=hit.stack[(n+1)%hit.stack.length];
  }
  Object.assign(press,{hit,points,localX:x,localY:y});
 }
 function flush(){
  dragFrame=0;
  if(!press?.drag)return;
  press.drag(press.dx,press.dy,press.localX,press.localY);
  deform();ui.preview?.();
 }
 function move(e){
  if(!press||press.id!==e.pointerId)return false;
  const dx=e.clientX-press.x,dy=e.clientY-press.y;
  if(!press.drag&&Math.hypot(dx,dy)<=threshold)return !!press.hit;
  const {hit,points}=press;
  if(!hit||!flags.rigDirectManipulation){press=null;return false}
  if(!press.drag){
   cycle=null;ui.hide?.();select(hit.index,false);
   ui.begin?.();
   press.base=angles.map(row=>row.slice());
   const view=camera.getWorldQuaternion(new Quaternion()).invert().multiply(scene.getWorldQuaternion(new Quaternion()));
   press.drag=dragPlan(hit,points,parents,angles,view,flags.rigLinkedMotion);
  }
  press.dx=dx;press.dy=dy;
  if(!dragFrame)dragFrame=requestAnimationFrame(flush);
  return true;
 }
 function release(e){
  if(!press||press.id!==e.pointerId)return;
  if(e.type!=='pointerup'||!e.isPrimary){cancel();return}
  const dx=e.clientX-press.x,dy=e.clientY-press.y;
  if(press.hit&&(press.drag?dx!==press.dx||dy!==press.dy:Math.hypot(dx,dy)>threshold))move(e);
  if(!press)return;
  if(!press.hit&&Math.hypot(dx,dy)>threshold){press=null;return}
  if(press.drag){
   if(dragFrame){cancelAnimationFrame(dragFrame);flush()}
   press=null;ui.commit?.();return;
  }
  const {hit,localX:x,localY:y}=press;press=null;
  if(hit){
   cycle={x,y,index:hit.index};
   select(hit.index,!!(hit.dot&&flags.rigPointEditor));refresh();
  }else{
   cycle=null;ui.hide?.();meshPick(e);
  }
 }
 return {down,move,release,cancel,configure,refresh,
  hide(){cancel();cycle=null;ui.hide?.()},
  get blockHome(){return blockHome},
  get dragging(){return !!press?.hit&&!!flags.rigDirectManipulation},
  angle(i,axis,value){setJointAngle(angles,i,axis,value,flags.rigLinkedMotion)}
 };
}
