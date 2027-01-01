import {lockedAxis,singleAxisDrag} from './a13-axis.js';
import {Euler,Quaternion,Vector3,MathUtils} from 'three';

const {clamp,degToRad,radToDeg}=MathUtils;
const threshold=4;
const leftArm=[32,33,34,35],rightArm=[8,9,10,11],head=[4,5];
const chainFor=i=>leftArm.includes(i)?leftArm:rightArm.includes(i)?rightArm:head.includes(i)?head:null;
// Keep signed zero on direct inputs. Only Euler conversion introduces
// incidental negative zero on axes untouched by a pointer gesture.
const round=n=>Math.round(clamp(n,-180,180)*1000)/1000;
const pointerDegrees=radians=>round(radToDeg(radians))+0;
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
// Extended picking includes derived pivots. Resolve their driver before editing.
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
   const index=b.index>=64?b.index:[4,8,32,56,60].includes(b.index)?b.index:a.index;
   edge={index,d,dot:false};
  }
 }
 if(edge&&(!near.length||edge.d+3<near[0].d))return edge;
 return near.length?{index:near[0].index,dot:true,stack:[near[0].index]}:edge;
}

function dragPlan(hit,points,parents,angles,view,linked,dots,x,y){
 const pick=hit.index,chain=linked&&chainFor(pick);
 const arm=chain&&chain!==head;
 // Dragging a joint moves its pivot via the incoming segment. A segment
 // rotates about its own proximal joint, never about the opposite limb.
 const incoming=!hit.helper&&hit.dot&&([10,11,34,35,57,58,59,61,62,63].includes(pick)||
    (pick>=12&&pick<=31)||(pick>=36&&pick<=55));
 const driver=incoming?parents[pick]:pick;
 const pivot=driver;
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
 // Freeze the viewing plane and the posed limb at pointer down.
 const origin=points[pivot],face=head.includes(pick);
 const child=parents.indexOf(driver),tip=points[child];
 const normal=new Vector3(0,0,1);
 const atPivot=Math.hypot(x-origin.x,y-origin.y)<12;
 const handle=atPivot&&tip?tip:{x,y};
 let sx=handle.x-origin.x,sy=origin.y-handle.y;
 const limb=new Vector3();
 if(child>=0&&child<angles.length){
  limb.fromBufferAttribute(dots.attributes.position,child)
   .sub(new Vector3().fromBufferAttribute(dots.attributes.position,driver)).normalize().applyQuaternion(view);
 }
 // A foreshortened T-pose has no usable projected lever. Choose one
 // swing plane from the initial motion instead of spinning the arm in place.
 const endOn=Math.abs(limb.z)>.98;
 if(atPivot&&Math.hypot(sx,sy)<12){sx=0;sy=-80}
 let swing=0,twist=0,lastX=0,lastY=0,axis=null,rolling=false,offset=0;
 const rollIndex=pick===8?9:pick===32?33:driver;
 const upstream=[5,11,35].includes(rollIndex);
 const rollChild=upstream?rollIndex:parents.indexOf(rollIndex);
 const rollAxis=(!upstream||parents[rollIndex]>=0)&&rollChild>=0&&rollChild<angles.length?
  new Vector3().fromBufferAttribute(dots.attributes.position,rollChild)
   .sub(new Vector3().fromBufferAttribute(dots.attributes.position,upstream?parents[rollIndex]:rollIndex)).normalize()
   .applyQuaternion(world[rollIndex].clone().invert()):null;
 // When grabbing a hanging upper arm at the shoulder, straight up
 // has zero angular leverage. Freeze an outward tangent for that grab.
 const outward=new Vector3(driver===9?-1:1,0,0).applyQuaternion(view).x;
 const hanging=atPivot&&(driver===9||driver===33)&&sy<0&&Math.abs(sx)<-sy*.35&&Math.abs(outward)>.7;
 let lift=false;
 let priorArc=0,rolled=false;
 const rollTarget=targets.find(t=>t.i===rollIndex);
 return (dx,dy,shift)=>{
  const roll=shift&&rollAxis&&rollAxis.lengthSq()>.9;
  if(!axis){
   lift=hanging&&Math.abs(dy)>Math.abs(dx);
   if(face)axis=Math.abs(dx)>Math.abs(dy)?new Vector3(0,1,0):new Vector3(1,0,0);
   else if(endOn)axis=limb.clone().cross(new Vector3(dx,-dy,0)).normalize();
   else axis=normal;
  }
  let arc=face?(axis.y?dx:dy)*.009:endOn?
    axis.clone().cross(limb).dot(new Vector3(dx,-dy,0))*.012:
    Math.atan2(-sx*dy-sy*dx,sx*(sx+dx)+sy*(sy-dy));
  if(lift)arc=-Math.sign(outward)*dy/Math.max(45,-sy);
  else if(!face&&!endOn){
   if(Math.hypot(sx+dx,sy-dy)<6)arc=priorArc;
   else arc+=2*Math.PI*Math.round((priorArc-arc)/(2*Math.PI));
   priorArc=arc;
  }
  if(roll){
   rolled=true;
   // Shift after grabbing: rotate around the grab point, not the camera.
   if(Math.hypot(lastX,lastY)>6&&Math.hypot(dx,dy)>6)
    twist+=Math.atan2(lastY*dx-lastX*dy,lastX*dx+lastY*dy);
  }else{
   if(rolling)offset=swing-arc;
   swing=clamp(arc+offset,face?-1.25:-Math.PI,face?1.25:Math.PI);
  }
  lastX=dx;lastY=dy;rolling=roll;
  for(const {i,frame,local,gain} of targets){
   const n=axis.clone().applyQuaternion(frame.clone().invert());
   const q=new Quaternion().setFromAxisAngle(n,swing*gain).multiply(local);
   if(i===rollIndex&&twist)q.multiply(new Quaternion().setFromAxisAngle(rollAxis,twist));
   angles[i]=new Euler().setFromQuaternion(q).toArray().slice(0,3).map(pointerDegrees);
  }
  if(!rollTarget&&rollAxis&&rolled){
   const q=start[rollIndex].clone().multiply(new Quaternion().setFromAxisAngle(rollAxis,twist));
   angles[rollIndex]=new Euler().setFromQuaternion(q).toArray().slice(0,3).map(pointerDegrees);
  }
 };
}

export function rigInteractions({canvas,camera,scene,dots,parents,angles,adaptive,drivers,a13,nativeShoulder=false,visible,meshPick,select,deform,schedule}){
 let flags={},ui={},press=null,cycle=null,dragFrame=0,blockHome=false;
 const body=angles.length===64;
 function project(){
  const r=canvas.getBoundingClientRect();
  scene.updateWorldMatrix(true,false);camera.updateMatrixWorld();
  const point=new Vector3();
  return (adaptive&&flags.rigExtendedPicking&&drivers?drivers:angles).map((_,index)=>{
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
 // Native shoulder coupling owns the arm chain. Never pre-rotate the
 // clavicle, elbow and hand through the optional legacy input spread.
 const shareInput=i=>flags.rigLinkedMotion&&!(nativeShoulder&&(leftArm.includes(i)||rightArm.includes(i)));
 function angle(i,axis,value){
  const lock=lockedAxis(a13);
  if(!Number.isFinite(value)||(lock!==null&&lock!==axis))return;
  setJointAngle(angles,i,axis,value,lock===null&&shareInput(i));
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
  hit.source=hit.index;
  if(hit.source>=angles.length){
   hit.index=drivers[hit.source];hit.helper=true;
   if(!Number.isInteger(hit.index)||!angles[hit.index]){press=null;return}
  }
  Object.assign(press,{hit,points,localX:x,localY:y});
  press.view=camera.getWorldQuaternion(new Quaternion()).invert().multiply(scene.getWorldQuaternion(new Quaternion()));
  const axis=lockedAxis(a13);
  if(axis!==null&&flags.rigDirectManipulation){
   const sample=singleAxisDrag({camera,scene,rect:r,points:points.slice(0,angles.length),parents,angles,index:hit.index,axis,x,y});
   press.single=(dx,dy)=>angle(hit.index,axis,sample(dx,dy));
  }
 }
 function flush(){
  dragFrame=0;
  if(!press?.drag)return;
  if(press.single)press.single(press.dx,press.dy);
  deform();ui.preview?.();
 }
 function move(e){
  if(!press||press.id!==e.pointerId)return false;
  const dx=e.clientX-press.x,dy=e.clientY-press.y;
  if(!press.drag&&Math.hypot(dx,dy)<=threshold)return !!press.hit;
  const {hit,points}=press;
  if(!hit||!flags.rigDirectManipulation){press=null;return false}
  if(!press.drag){
   cycle=null;ui.hide?.();select(hit.source,false);
   ui.begin?.();
   press.base=angles.map(row=>row.slice());
   const view=press.view;
   press.drag=press.single??dragPlan(hit,points,parents,angles,view,shareInput(hit.index),dots,press.localX,press.localY);
  }
  press.dx=dx;press.dy=dy;
  if(!press.single)press.drag(dx,dy,e.shiftKey);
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
   cycle={x,y,index:hit.source};
   select(hit.source,!!(hit.dot&&flags.rigPointEditor));refresh();
  }else{
   cycle=null;ui.hide?.();meshPick(e);
  }
 }
 return {down,move,release,cancel,configure,refresh,
  hide(){cancel();cycle=null;ui.hide?.()},
  get blockHome(){return blockHome},
  get dragging(){return !!press?.hit&&!!flags.rigDirectManipulation},
  angle
 };
}
