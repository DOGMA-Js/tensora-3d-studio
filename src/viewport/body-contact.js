// GNM v4 motion-space retargeting. All distances are metres. Work is bounded
// by two chains and a short local time window, regardless of clip duration.
import {Vector3 as V,Quaternion as Q,MathUtils} from 'three';

const STRIDE=259,UP=new V(0,1,0);
const diff=(a,b)=>a.clone().sub(b);
const smooth=(x,lo,hi)=>MathUtils.smoothstep(x,lo,hi);
const inv=q=>q.clone().invert();
const align=(a,b)=>new Q().setFromUnitVectors(a.clone().normalize(),b.clone().normalize());
const length=(bind,i)=>bind[i].distanceTo(bind[i+1])+bind[i+1].distanceTo(bind[i+2]);

// A wrist-to-middle vector cannot resolve palm roll. Use the index-to-little
// span as a second axis and transfer each digit in its parent's corrected basis.
export function fitHands(bind,ref,correction,parents){
 for(const w of [11,35]){
  const axis=diff(ref[w+9],ref[w]).normalize();
  const span=diff(bind[w+5],bind[w+17]).applyQuaternion(correction[w]).projectOnPlane(axis);
  const target=diff(ref[w+5],ref[w+17]).projectOnPlane(axis);
  if(span.lengthSq()>1e-9&&target.lengthSq()>1e-9)correction[w].premultiply(align(span,target));
  for(let i=w+1;i<=w+20;i++){
   const q=correction[i].copy(correction[parents[i]]);
   if((i-w)%4===0)continue;
   const a=diff(bind[i+1],bind[i]).applyQuaternion(q),b=diff(ref[i+1],ref[i]);
   if(a.lengthSq()>1e-9&&b.lengthSq()>1e-9)q.premultiply(align(a,b));
  }
 }
}

// Keep extreme points of each half of the sole. Taking the support function
// along several normals includes heel strike, outside edges and toe roll.
// Build once per fitted body, never per clip or per animation frame.
function sole(bind,ankle,packs,dom,skin){
 const parts=[[],[]];
 for(const p of packs.values())for(let j=0;j<p.ids.length;j++){
  const k=dom[p.ids[j]]-ankle;
  if(k===0||k===1){
   const point={p,j,v:new V().fromArray(p.base,j*3).sub(bind[ankle+k])};
   parts[k].push(point);skin.push(point);
  }
 }
 return parts.map(vertices=>{
  const probes=new Set();
  for(const tilt of [0,.1,.32,.7,1.1,1.57])for(let n=0;n<8;n++){
   const axis=new V(Math.sin(tilt)*Math.cos(n*Math.PI/4),Math.cos(tilt),Math.sin(tilt)*Math.sin(n*Math.PI/4));
   let low=Infinity,hit;
   for(const pt of vertices){
    const y=pt.v.dot(axis);
    if(y<low){low=y;hit=pt}
   }
   if(hit)probes.add(hit);
  }
  return [...probes];
 });
}
function chain(bind,i,local,offset){
 const root=local[0],hip=diff(bind[i],bind[0]).applyQuaternion(root).add(bind[0]).add(offset);
 const thigh=root.clone().multiply(local[i]),shin=thigh.clone().multiply(local[i+1]);
 const foot=shin.clone().multiply(local[i+2]),toe=foot.clone().multiply(local[i+3]);
 const knee=diff(bind[i+1],bind[i]).applyQuaternion(thigh).add(hip);
 const ankle=diff(bind[i+2],bind[i+1]).applyQuaternion(shin).add(knee);
 return {hip,knee,ankle,thigh,shin,foot,toe};
}
function bottom(leg,c){
 const a=UP.clone().applyQuaternion(inv(c.foot)),b=UP.clone().applyQuaternion(inv(c.toe));
 const ball=leg.ball.dot(a);
 let low=Infinity;
 for(const {v} of leg.probes[0])low=Math.min(low,v.dot(a));
 for(const {v} of leg.probes[1])low=Math.min(low,ball+v.dot(b));
 return low;
}
// Approximate the flat GNM v4 reference soles with anatomical support
// landmarks in millimetres relative to the ankle and toe pivots. These are
// used only to distinguish flight from toe-off, never as fitted targets.
const rear=[[9,-78,-19],[2,-77,-39],[4,-70,-50],[-17,-74,-33],[17,-76,-23],
 [-61,-75,106],[0,-76,141],[16,-73,142],[-62,-72,131]];
const front=[[19,-14,23],[14,-11,54],[16,-7,61],[23,-10,52],[30,-11,12],
 [-42,-10,12],[-40,-8,25],[-32,-11,4],[-11,-7,54]];
function extent(landmarks,normal,mirror){
 let low=Infinity;
 for(const [x,y,z] of landmarks)low=Math.min(low,mirror*x*normal.x+y*normal.y+z*normal.z);
 return low*.001;
}
function sourceFloor(ref,i,c){
 const a=UP.clone().applyQuaternion(inv(c.foot)),b=UP.clone().applyQuaternion(inv(c.toe));
 const ball=diff(ref[i+3],ref[i+2]).dot(a),mirror=i===56?1:-1;
 return c.ankle.y+Math.min(extent(rear,a,mirror),ball+extent(front,b,mirror));
}

// Analytic two-bone solve. Keep the mocap knee pole and foot orientation,
// even when a different femur/tibia ratio moves the knee between them.
function reach(c,target,local,i){
 const d=diff(target,c.hip),a=diff(c.knee,c.hip),b=diff(c.ankle,c.knee);
 const u=a.length(),v=b.length(),r=MathUtils.clamp(d.length(),Math.abs(u-v)+1e-6,u+v-1e-7);
 if(r<1e-5||u<1e-5||v<1e-5)return;
 d.normalize();
 const pole=a.clone().projectOnPlane(diff(c.ankle,c.hip).normalize()).projectOnPlane(d);
 if(pole.lengthSq()<1e-9)pole.set(0,0,1).applyQuaternion(local[0]).projectOnPlane(d);
 const x=(u*u-v*v+r*r)/(2*r);
 const upper=pole.normalize().multiplyScalar(Math.sqrt(Math.max(0,u*u-x*x))).addScaledVector(d,x);
 const lower=d.multiplyScalar(r).sub(upper);
 const q1=align(a,upper);
 const nOld=a.clone().cross(b),nNew=upper.clone().cross(lower);
 if(nOld.lengthSq()>1e-9&&nNew.lengthSq()>1e-9){
  const n1=nOld.applyQuaternion(q1).projectOnPlane(upper),n2=nNew.projectOnPlane(upper);
  if(n1.lengthSq()>1e-9&&n2.lengthSq()>1e-9)q1.premultiply(align(n1,n2));
 }
 const thigh=q1.clone().multiply(c.thigh);
 const shin=align(b.clone().applyQuaternion(q1),lower).multiply(q1).multiply(c.shin);
 local[i].copy(inv(local[0])).multiply(thigh).normalize();
 local[i+1].copy(inv(thigh)).multiply(shin).normalize();
 local[i+2].copy(inv(shin)).multiply(c.foot).normalize();
 local[i+3].copy(inv(c.foot)).multiply(c.toe).normalize();
}

// Keep a lowered arm alongside the *fitted* hip. A narrow shoulder can put
// fingers well inside the thigh even when all palm and finger axes match.
// Measure once. Work in chest coordinates so a pivot or a turn cannot swap sides.
function armClearance(bind,ref,packs,dom){
 const front=new V(0,0,1);
 const arms=[9,33].map(i=>{
  const side=i===9?-1:1;
  const reach=length(bind,i),span=bind[i].y-bind[0].y;
  let hip=0;
  for(const p of packs.values())for(let j=0;j<p.ids.length;j++){
   const joint=dom[p.ids[j]],k=j*3,y=p.base[k+1]-bind[0].y;
   if((joint===0||joint===56||joint===60)&&y>-.36*span&&y<.12*span)
    hip=Math.max(hip,side*(p.base[k]-bind[0].x));
  }
  // Template skin extends 198 mm from the median plane at the upper thigh.
  const baseline=(.198-Math.abs(ref[i].x-ref[0].x))/length(ref,i);
  const extra=hip-Math.abs(bind[i].x-bind[0].x)-baseline*reach;
  const upper=diff(bind[i+1],bind[i]),lower=diff(bind[i+2],bind[i+1]);
  return {i,side,reach,extra:MathUtils.clamp(extra,0,.075),upper,lower};
 });
 const wrist=new V(),axis=new V(),rotation=new Q();
 return (local,amount=1,arm='')=>{
  for(const {i,side,reach,extra,upper,lower} of arms){
   if(extra<.001)continue;
   const clavicle=local[i-1];
   wrist.copy(lower).applyQuaternion(local[i+1]).add(upper).applyQuaternion(local[i]).applyQuaternion(clavicle);
   const down=-wrist.y/reach;
   const gain=smooth(down,.25,.66)*(1-smooth(side*wrist.x/reach,.23,.53));
   if(!gain)continue;
   // Keep the authoring contact at the waist. Applying full swing clearance
   // here pushes the palm about two centimetres away on narrow shoulders.
   const onHip=arm==='hips'||arm===(side<0?'hipR':'hipL');
   const angle=(onHip ? .26 : amount)*Math.atan2(extra,Math.max(.64*reach,-wrist.y));
   axis.copy(front).applyQuaternion(inv(clavicle));
   local[i].premultiply(rotation.setFromAxisAngle(axis,side*gain*angle)).normalize();
  }
 };
}

// The capture actor's forearms can pass inside a wider thigh during a stride.
// Sample the fitted skin on a sparse grid. Project the two facing surfaces
// into pelvis space, including leg motion, without reading GPU geometry.
export function createArmGuard(packs,dom){
 const trunk=[],arms=[[],[]],seen=new Set();
 for(const p of packs.values())for(let j=0;j<p.ids.length;j++){
  const joint=dom[p.ids[j]],side=joint>=34&&joint<56?1:joint>=10&&joint<32?0:-1;
  if(side<0&&joint!==56&&joint!==60&&joint>3)continue;
  const k=j*3,x=p.base[k],y=p.base[k+1],z=p.base[k+2];
  const cell=side<0?.026:.016;
  const key=[side,Math.round(x/cell),Math.round(y/cell),Math.round(z/cell)].join(',');
  if(seen.has(key))continue;
  seen.add(key);
  const influences=[];
  for(const [ids,w] of p.slots)for(let t=j*4;t<j*4+4;t++)if(w[t])influences.push([ids[t],w[t]]);
  (side<0?trunk:arms[side]).push({x,y,z,influences,point:new V()});
 }
 const basis=new Q(),axis=new V(),rotation=new Q(),shoulder=new V(),wrist=new V();
 function project(set,mats,origin){
  for(const {x,y,z,influences,point} of set){
   point.set(0,0,0);
   for(const [id,w] of influences){
    const m=mats[id];
    point.x+=w*(m[0]*x+m[4]*y+m[8]*z+m[12]);
    point.y+=w*(m[1]*x+m[5]*y+m[9]*z+m[13]);
    point.z+=w*(m[2]*x+m[6]*y+m[10]*z+m[14]);
   }
   point.sub(origin).applyQuaternion(basis);
  }
 }
 return (mats,{pos,world,rotations,compactRun})=>{
  let changed=false,ready=false;
  basis.copy(world[0]).invert();
  for(let s=0;s<2;s++){
   const i=s?33:9,sign=s?1:-1;
   shoulder.copy(pos[i]).sub(pos[0]).applyQuaternion(basis);
   wrist.copy(pos[i+2]).sub(pos[0]).applyQuaternion(basis);
   // Preserve raised arms, crossed-arm gestures and reaching across the body.
   // A runner's hand rises in front of the chest even while the elbow
   // is beside the ribs. Keep checking the forearm in that part of a swing.
   const gain=compactRun?1:smooth(shoulder.y-wrist.y,.15,.34)*smooth(sign*wrist.x,.035,.105);
   if(!gain)continue;
   if(!ready){project(trunk,mats,pos[0]);ready=true}
   project(arms[s],mats,pos[0]);
   let angle=0;
   for(const {point:a} of arms[s]){
    const lever=shoulder.y-a.y;
    if(lever<(compactRun ? .09 : .15)||sign*a.x<.025)continue;
    let space=0;
    for(const {point:b} of trunk){
     const dx=sign*(b.x-a.x)+.012;
     if(dx<=space)continue;
     const dy=b.y-a.y,dz=b.z-a.z;
     space=Math.max(space,dx-24*(dy*dy+dz*dz));
    }
    const armWeight=compactRun?smooth(lever,.09,.17):smooth(lever,.15,.23);
    angle=Math.max(angle,space/lever*armWeight*smooth(sign*a.x,.025,.075));
   }
   angle=Math.min(compactRun ? .22 : .16,angle)*gain;
   if(angle<=.0001)continue;
   axis.set(0,0,1).applyQuaternion(world[0]).applyQuaternion(inv(world[i-1]));
   rotations[i].premultiply(rotation.setFromAxisAngle(axis,sign*angle)).normalize();
   changed=true;
  }
  return changed;
 };
}

// Calibrate heel and toe pads independently of the leg-length scale. An
// elongated shin need not imply a longer foot or a thicker heel pad.
function soleCalibration(leg,ref){
 const bone=diff(ref[leg.i+3],ref[leg.i+2]);
 const fit=align(leg.ball,bone),forward=bone.clone().setY(0).normalize();
 const heel=leg.probes[0].map(p=>p.v.clone().applyQuaternion(fit))
  .filter(p=>p.dot(forward)<.004).sort((a,b)=>a.y-b.y)[0];
 const toe=leg.probes[1].map(p=>p.v.clone().add(leg.ball).applyQuaternion(fit))
  .sort((a,b)=>a.y-b.y)[0];
 const span=toe&&heel?diff(toe,heel).dot(forward):0;
 const bias=span>.08?MathUtils.clamp(Math.atan2(toe.y-heel.y,span),-.07,.07):0;
 return {forward,bias,ratio:leg.ball.length()/bone.length()};
}
function rollWalkFoot(leg,c,source,weight,scale){
 const {forward,bias,ratio}=leg.calibration;
 const f=forward.clone().applyQuaternion(source.foot);
 const angle=-Math.asin(MathUtils.clamp(f.y,-1,1));
 f.setY(0).normalize();
 const pivot=new Q().setFromAxisAngle(UP.clone().cross(f),bias*weight);
 c.foot.premultiply(pivot);c.toe.premultiply(pivot);
 // In template metres. The heel is behind the ankle. Late stance pivots
 // about the ball and finally the toe tip as the lifted heel accelerates.
 const delta=(z,h,a)=>z*(1-Math.cos(a))+h*Math.sin(a);
 const toe=-Math.asin(MathUtils.clamp(forward.clone().applyQuaternion(source.toe).y,-1,1));
 const shift=angle<0?delta(-.023,.077,angle):delta(.134,.064,angle)+delta(.044,.012,toe);
 return f.multiplyScalar(shift*(ratio-scale));
}
// The shoe and IK share the same contact geometry. The supported rear pad
// and ball determine the neutral pitch for the actual forefoot length.
function pumpSpec(ref,i,cm,ratio){
 const height=cm*.01;
 const undoYaw=new Q().setFromAxisAngle(UP,MathUtils.degToRad(i===56?-7.25:7.25));
 const rear=new V(0,-.078,-.021).multiplyScalar(ratio);
 const met=diff(ref[i+3],ref[i+2]).applyQuaternion(inv(undoYaw)).multiplyScalar(ratio);
 const rise=met.y-rear.y,length=met.z-rear.z;
 const angle=Math.atan2(rise,length)+Math.asin(MathUtils.clamp((height-.015)/Math.hypot(length,rise),-.95,.95));
 const pitch=new Q().setFromAxisAngle(new V(1,0,0),angle);
 const back=rear.applyQuaternion(pitch).addScaledVector(UP,-height-.006);
 const joint=met.applyQuaternion(pitch);
 const toeBase=new V(0,-.021,0),tip=new V(0,0,.047);
 return {undoYaw,angle,back,joint,toeBase,tip};
}
function pumpFrame(spec,c,original){
 const {undoYaw,back,joint,toeBase,tip}=spec;
 const rotation=original?.rotation.clone()??c.foot.clone().multiply(undoYaw)
  .multiply(new Q().setFromAxisAngle(new V(1,0,0),-spec.angle));
 const toeRotation=original?.toeRotation.clone()??c.toe.clone().multiply(undoYaw);
 const heel=back.clone().applyQuaternion(rotation);
 const ball=joint.clone().applyQuaternion(rotation).add(toeBase.clone().applyQuaternion(toeRotation));
 const toe=ball.clone().add(tip.clone().applyQuaternion(toeRotation));
 const roll=new V(0,0,1).applyQuaternion(rotation);
 const flat=new Q().setFromAxisAngle(UP,Math.atan2(roll.x,roll.z));
 const pivot=roll.y>0?back.clone().applyQuaternion(flat).sub(heel)
  :joint.clone().add(toeBase).add(tip).applyQuaternion(flat).sub(toe);
 return {ankle:c.ankle,heel:heel.add(c.ankle),ball:ball.add(c.ankle),toe:toe.add(c.ankle),
  rotation,toeRotation,pivot};
}
const shoeFloor=o=>Math.min(o.heel.y,o.ball.y,o.toe.y);

export function createBodyContact(bind,ref,packs,dom,adaptive=false){
 const separateArms=armClearance(bind,ref,packs,dom);
 const skin=[];
 const legs=[56,60].map(i=>({i,ball:diff(bind[i+3],bind[i+2]),probes:sole(bind,i+2,packs,dom,skin)}));
 const scale=MathUtils.clamp((length(bind,56)+length(bind,60))/(length(ref,56)+length(ref,60)),.5,2);
 const ground=skin.reduce((y,{p,j})=>Math.min(y,p.base[3*j+1]),Infinity);
 const active=legs.every(l=>l.probes.every(p=>p.length));
 if(active)for(const leg of legs)leg.calibration=soleCalibration(leg,ref);
 const local=Array.from({length:64},()=>new Q()),raw=new V(),next=new Q();
 const joints=[0,56,57,58,59,60,61,62,63];
 let desired=0,contact=0,heelCm=0;

 function source(data,a,b,mix){
  raw.fromArray(data,a*STRIDE).lerp(new V().fromArray(data,b*STRIDE),mix);
  for(const i of joints){
   const j=3+4*i;
   local[i].fromArray(data,a*STRIDE+j).slerp(next.fromArray(data,b*STRIDE+j),mix).normalize();
  }
  return legs.map(({i})=>{
   const c=chain(ref,i,local,raw);
   return {floor:sourceFloor(ref,i,c),ankle:c.ankle,foot:c.foot,toe:c.toe};
  });
 }
 function apply(pose,data,a,b,mix,timeRatio,travel,options={}){
  const walk=options.kind==='walk';
  const height=walk&&[3,5,7,9].includes(options.heelCm)?options.heelCm:0;
  if(height!==heelCm){
   heelCm=height;
   if(height)for(const leg of legs){
    leg.original=pumpSpec(ref,leg.i,height,1);
    leg.shoe=pumpSpec(ref,leg.i,height,leg.calibration?.ratio||1);
   }
  }
  pose.heelCm=height;pose.soles=null;
  const {offset,rotations}=pose;
  pose.compactRun=options.kind==='run';
  if(!pose.compactRun)separateArms(rotations,1,options.arm);
  const last=data.length/STRIDE-1,t=a+(b-a)*mix;
  const src=source(data,a,b,mix);
  if(height)src.forEach((q,s)=>{
   q.sole=pumpFrame(legs[s].original,q);
   q.floor=shoeFloor(q.sole);
  });
  offset.copy(raw).multiplyScalar(scale);
  const drift=new V();
  if(!travel){
   // The walk-to-pose clips stop early. Subtracting a constant speed
   // would push the resting model backwards for the entire pose.
   const mid=Math.round(last*.5)*STRIDE;
   const stops=walk&&Math.hypot(
    data[mid]-(data[0]+data[last*STRIDE])*.5,
    data[mid+2]-(data[2]+data[last*STRIDE+2])*.5)>.16;
   if(stops){
    const path=new V(),p=new V();
    let total=0;
    for(let j=-10;j<=10;j++){
     const f=MathUtils.clamp(t+j,0,last),k=Math.floor(f),u=f-k,w=11-Math.abs(j);
     path.addScaledVector(p.fromArray(data,k*STRIDE),(1-u)*w);
     path.addScaledVector(p.fromArray(data,Math.min(last,k+1)*STRIDE),u*w);
     total+=w;
    }
    drift.copy(path).divideScalar(total);
    // Limit the residual at abrupt stops and fast clip boundaries.
    drift.sub(raw).setY(0).clampLength(0,.065).add(raw);
   }else drift.fromArray(data,last*STRIDE).sub(new V().fromArray(data,0)).multiplyScalar(timeRatio);
   drift.setY(0).multiplyScalar(scale);offset.sub(drift);
  }
  contact=0;
  if(!active)return;
  if(pose.stride){
   if(adaptive){
    // Scale the sprint contact lane proportionally to each body's pelvis width
    // so wider-hipped bodies do not suffer inward hip bowing or knee valgus.
    const refHipSpan=Math.max(Math.abs(ref[60].x-ref[56].x)*scale,1e-5);
    const hipWidthRatio=Math.abs(bind[60].x-bind[56].x)/refHipSpan;
    const widthRelax=1/Math.max(1,hipWidthRatio*hipWidthRatio);
    const blend=.42*widthRelax*(1-.5*smooth(pose.stride.height,.02,.14));
    const maxPull=.014*scale;
    for(const [j,leg] of legs.entries()){
     const i=leg.i,side=i===60?1:-1,current=chain(bind,i,rotations,offset);
     const srcHip=diff(ref[i],ref[0]).applyQuaternion(local[0]).add(ref[0]).add(raw);
     const ratio=length(bind,i)/length(ref,i);
     const target=diff(src[j].ankle,srcHip).multiplyScalar(ratio).add(current.hip);
     const hipShift=(bind[i].x-bind[0].x)-(ref[i].x-ref[0].x)*scale;
     const laneShift=hipShift*side>0?.85*hipShift:.5*hipShift;
     const lane=(src[j].ankle.x-raw.x)*scale+offset.x+bind[0].x+laneShift;
     target.x+=MathUtils.clamp((lane-target.x)*blend,-maxPull,maxPull);
     reach(current,target,rotations,i);
    }
   }
   return;
  }
  const low=Math.min(src[0].floor,src[1].floor);
  const forced=!pose.compactRun;
  contact=forced?1:1-smooth(low,.020,.070);
  const air=y=>Math.max(0,y)*smooth(y,.002,.008)*scale;
  desired=ground+(forced?0:air(low));
  if(!contact)return;
  const edits=legs.map((leg,s)=>{
   const {i}=leg,c=chain(bind,i,rotations,offset),q=src[s];
   const weight=1-smooth(q.floor,.009,.042);
   const shoe=height?pumpFrame(leg.shoe,c,q.sole):null;
   const roll=shoe?shoe.pivot.addScaledVector(q.sole.pivot,-scale)
                  :walk?rollWalkFoot(leg,c,q,weight,scale):null;
   if(shoe){
    const side=new V(1,0,0).applyQuaternion(shoe.rotation);
    c.foot.premultiply(new Q().setFromAxisAngle(side,leg.shoe.angle-leg.original.angle));
   }
   const diffY=shoe?ground+Math.max(0,q.floor)*scale-shoeFloor(shoe)
                   :ground+air(q.floor)-c.ankle.y-bottom(leg,c);
   const target=c.ankle.clone();
   if(weight>0){
    const lock=q.ankle.clone();
    const goal=lock.sub(ref[0]).multiplyScalar(scale).add(bind[0]).sub(drift);
    if(roll)goal.add(roll);
    goal.y=c.ankle.y;
    target.lerp(goal,weight*contact);
   }
   const tilt=1-Math.abs(UP.clone().applyQuaternion(c.foot).y);
   const support=weight*(1-.91*smooth(tilt,.003,.055));
   return {c,target,i,diffY,weight,support};
  });
  // Lower the pelvis only as far as needed for both supporting legs to
  // reach the ground. Airborne limbs travel freely with the pelvis.
  const sum=edits[0].support+edits[1].support;
  let lift=edits.reduce((total,e)=>total+e.diffY*e.support,0)/Math.max(sum,.01);
  for(const {c,target,diffY,weight} of edits){
   const femur=c.hip.distanceTo(c.knee),shin=c.knee.distanceTo(c.ankle);
   const max=femur+shin;
   const span=Math.max(0,max*max-(target.x-c.hip.x)**2-(target.z-c.hip.z)**2);
   if(walk){
    if(weight<1e-4)continue;
    // Retain slight knee flexion when the supporting foot reaches forward.
    // Solve the same fractional contact used by the ankle target below.
    const room=2*femur*shin*(1-Math.cos(.111));
    const limit=diffY+(c.ankle.y-c.hip.y+Math.sqrt(Math.max(0,span-room)))/weight;
    lift=.5*(lift+limit-Math.hypot(lift-limit,.002));
   }else lift=Math.min(lift,c.ankle.y+diffY-c.hip.y+Math.sqrt(span)+.12*(1-weight));
  }
  lift=MathUtils.clamp(lift,-.10,.10)*contact;
  offset.y+=lift;
  for(const {c,target,i,diffY,weight} of edits){
   if(!weight&&!height)continue;
   target.y+=weight*contact*(diffY-lift);
   reach(c,target,rotations,i);
  }
  if(height){
   const soles=legs.map((leg,s)=>pumpFrame(leg.shoe,chain(bind,leg.i,rotations,offset),src[s].sole));
   const dy=ground-Math.min(...soles.map(shoeFloor));
   offset.y+=dy;
   for(const foot of soles)for(const key of ['heel','toe','ball','ankle'])foot[key].y+=dy;
   pose.soles=soles;
  }
 }
 // Resolve the final millimetres against weighted skin, including twist
 // helpers. Evaluate only Y of the two feet, never a second full-body pass.
 function residual(mats,shoeY,stride){
  if((!contact&&!stride)||heelCm)return 0;
  if(stride&&shoeY!=null)return ground+stride.height*scale-shoeY;
  let min=Infinity;
  for(const {p,j} of skin){
   const k=j*3,x=p.base[k],y=p.base[k+1],z=p.base[k+2];
   let value=0;
   for(const [ids,weights] of p.slots)for(let i=j*4;i<j*4+4;i++){
    if(!weights[i])continue;
    const m=mats[ids[i]];
    value+=weights[i]*(m[1]*x+m[5]*y+m[9]*z+m[13]);
   }
   min=Math.min(min,value);
  }
  if(stride)return ground+stride.height*scale-min;
  return MathUtils.clamp(desired-(shoeY??min),-.075,.075)*contact;
 }
 return {apply,residual,clear(){contact=0}};
}
