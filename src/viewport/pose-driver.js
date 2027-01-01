import {a12Driver} from './refit-driver.js';
import {createA13} from './a13-runtime.js';
import {sprintAt} from './lumi-stride.js';
import {adaptiveSolver} from './adaptive-rig.js';
import * as T from 'three';
import {createPocketFit} from './pocket-fit.js';
import {createBodyContact,createArmGuard,fitHands} from './body-contact.js';

// Input is always expressed in 64 local control rotations. The returned node
// tracks include the full deformation hierarchy, including parent compensation.
function fitRollFrames(bind,ref,corrections,frames){
 const pole=new T.Vector3(0,0,1);
 for(const i of [9,10,33,34,56,57,60,61]){
  const axis=ref[i+1].clone().sub(ref[i]).normalize();
  const q=corrections[i],basis=new T.Quaternion().fromArray(frames[i]);
  const segment=bind[i+1].clone().sub(bind[i]).normalize();
  const front=pole.clone().projectOnPlane(segment);
  const target=pole.clone().projectOnPlane(axis);
  if(front.lengthSq()<1e-6||target.lengthSq()<1e-6)continue;
  const local=front.normalize().applyQuaternion(basis.clone().invert());
  local.z=0;
  const aligned=local.applyQuaternion(basis).applyQuaternion(q).projectOnPlane(axis).normalize();
  target.normalize();
  const roll=Math.atan2(axis.dot(aligned.clone().cross(target)),aligned.dot(target));
  q.premultiply(new T.Quaternion().setFromAxisAngle(axis,roll)).normalize();
 }
}
export function createPoseDriver({m,block,angles,weights,packs,dom,model,lines,dots}){
 const count=m.controlCount;
 const baseBind=m.centers.map(v=>new T.Vector3(...v)),axes=m.axes.map(v=>new T.Vector3(...v).normalize());
 const drive=m.adaptive?.a12?a12Driver(m.adaptive.a12,baseBind):null;
 let a12;
 const adaptive=m.adaptive?adaptiveSolver(m):null;
 const a13=createA13({m,baseBind,packs,dom,angles});
 let rotation,translation,pivots,lastFK;
 function solve(pose){
  const local=pose?.rotations?.slice()??angles.map(v=>new T.Quaternion().setFromEuler(new T.Euler(...v.map(T.MathUtils.degToRad))));
  const bind=baseBind.map(v=>v.clone()),direction=block(m.fittedJointIdentity);
  // Corrective targets can follow the identity table without joint deltas.
  const identityEnd=Math.min(weights.length,m.expressionCount+direction.length/(3*count));
  for(let j=m.expressionCount;j<identityEnd;j++)if(weights[j]){
   for(let i=0;i<count;i++){
    const k=((j-m.expressionCount)*count+i)*3;
    bind[i].addScaledVector(new T.Vector3().fromArray(direction,k),weights[j]);
   }
  }
  if(a13?.independent){
   // Do not carry linked corrective weights across a mode change.
   a12=drive?new Float32Array(m.adaptive.a12.count):undefined;
  }else if(drive?.applyPose){
   const raw=!pose&&a13?local.map(q=>q.clone()):null;
   a12=drive.applyPose(local,!!pose);
   if(raw)a13.capture(raw,local);
  }
  const world=[],pos=[],points=[],edges=[];
  for(let i=0;i<count;i++){
   const p=m.parents[i];
   world[i]=local[i].clone();pos[i]=p<0?bind[i].clone():bind[i].clone().sub(bind[p]);
   if(p<0&&pose)pos[i].add(pose.offset);
   if(p>=0){world[i].premultiply(world[p]);pos[i].applyQuaternion(world[p]).add(pos[p]);edges.push(...pos[p].toArray(),...pos[i].toArray())}
   points.push(...pos[i].toArray());
  }
  if(pose?.guard||pose?.heelCm){pose.pos=pos;pose.world=world}
  if(drive&&!drive.applyPose&&!a13?.independent)a12=drive(pos,world);
  if(a13)lastFK={world,pos,bind};
  const adaptiveDQ=adaptive?.(local,world,pos,bind,points,edges,a13?.independent);
  if(lines)for(const [g,raw] of [[lines,edges],[dots,points]]){
   if(!g.attributes.position)g.setAttribute('position',new T.Float32BufferAttribute(raw,3));
   else {g.attributes.position.array.set(raw);g.attributes.position.needsUpdate=true}
  }
  const dq=adaptiveDQ??m.control.map((c,d)=>{
   const q=world[c].clone(),k=m.driver[d];
   if(k>=0){
    const a=axes[c],b=local[k],dot=b.x*a.x+b.y*a.y+b.z*a.z;
    const rad=2*Math.atan2(dot,b.w),t=Math.atan2(Math.sin(rad),Math.cos(rad));
    q.multiply(new T.Quaternion().setFromAxisAngle(a,t*(m.fraction[d]-(k===c?1:0))));
   }
   return q.normalize();
  });
  pivots=bind;
  rotation=dq.map((q,i)=>{const p=m.parents[i];return (p<0?q:dq[p].clone().invert().multiply(q)).toArray()});
  translation=m.control.map((c,i)=>{const p=m.parents[i];return (p<0?pos[c]:pos[c].clone().sub(pos[m.control[p]]).applyQuaternion(dq[p].clone().invert())).toArray()});
  return dq.map((q,i)=>{
   const c=m.control[i],off=pos[c].clone().sub(bind[c].clone().applyQuaternion(q));
   return new T.Matrix4().makeRotationFromQuaternion(q).setPosition(off).elements;
  });
 }

 function evaluate(pose){
  let mats=solve(pose);
  if(pose?.guard?.(mats,pose))mats=solve(pose);
  // Evaluate the muscle paths only after the last guard pass. A contact
  // correction below is a rigid translation and cannot affect their lengths.
  if(a13)a13.evaluate(lastFK.world,lastFK.pos,lastFK.bind);
  const shoeY=pose&&!pose.heelCm?model.wardrobe?.sole(mats):null;
  const correction=pose?.contact?.residual(mats,shoeY,pose.stride)??0;
  if(correction){
   pose.offset.y+=correction;
   for(const mat of mats)mat[13]+=correction;
   translation[0][1]+=correction;
   if(lines)for(const g of [lines,dots]){
    const pos=g.attributes.position;
    for(let k=1;k<pos.array.length;k+=3)pos.array[k]+=correction;
    pos.needsUpdate=true;
   }
  }

  return {rotation,translation,mats,pivots,pose,a12,muscle:a13?.values};
 }
 function player(reference,drive,deform=evaluate){
  if(count!==64||reference.length!==count)throw Error('전신 리그가 필요합니다.');
  const ref=reference.map(p=>new T.Vector3(...p));
  const corrections=angles.map(()=>new T.Quaternion());
  const segments=[[0,1],[1,2],[2,3],[3,4],[4,5],[8,9],[9,10],[10,11],[11,20],
   [32,33],[33,34],[34,35],[35,44],[56,57],[57,58],[58,59],[60,61],[61,62],[62,63]];
  for(const [i,j] of segments){
   const actual=baseBind[j].clone().sub(baseBind[i]),ideal=ref[j].clone().sub(ref[i]);
   if(actual.lengthSq()>1e-9&&ideal.lengthSq()>1e-9)
    corrections[i].setFromUnitVectors(actual.normalize(),ideal.normalize());
  }
  for(const [lo,hi,parent] of [[59,59,58],[63,63,62],[5,7,4]]){
   for(let i=lo;i<=hi;i++)corrections[i].copy(corrections[parent]);
  }
  // Resolve roll as well as swing. Each segment is calibrated to the actual
  // TENSORA bind frame. The elbow pole faces forward and the knee plane follows
  // the fitted hip width, independently for the left and right chains.
  if(adaptive)fitRollFrames(baseBind,ref,corrections,m.adaptive.frames);
  fitHands(baseBind,ref,corrections,m.parents);
  const parentInverse=corrections.map((_,i)=>m.parents[i]<0?new T.Quaternion():corrections[m.parents[i]].clone().invert());
  const contact=createBodyContact(baseBind,ref,packs,dom,!!adaptive);
  const rotations=angles.map(()=>new T.Quaternion()),offset=new T.Vector3(),end=new T.Quaternion();
  const pose={rotations,offset,contact,drive};
  let guard,pocket;
  return {
   sample(data,a,b,mix,timeRatio,travel,options){
    const stride=3+count*4,first=a*stride,last=b*stride;
    for(let i=0;i<count;i++){
     const j=3+i*4;
     const q=rotations[i].fromArray(data,first+j).slerp(end.fromArray(data,last+j),mix);
     q.premultiply(parentInverse[i]).multiply(corrections[i]).normalize();
    }
    pose.stride=options?.id==='rw365'?sprintAt(4*timeRatio):null;
    contact.apply(pose,data,a,b,mix,timeRatio,travel,options);
    if(options?.arm==='pockets'||options?.arm==='pocketR'){
     pocket??=createPocketFit(baseBind,packs,dom,m.parents);
     pocket(pose,options.arm);
    }
    const guardArms=options?.kind==='run';
    pose.guard=guardArms?(guard??=createArmGuard(packs,dom)):null;
    model.motionOrigin=offset;
    return deform(pose);
   },
   restore(){contact.clear();model.motionOrigin=null;deform()}
  };
 }

 return {baseBind,adaptive,a13,evaluate,player,state:()=>({rotation,translation,weights:a12?[...weights,...a12]:weights,
  ...(a13?.active?{a13Surface:a13.encode()}:{})})};
}
