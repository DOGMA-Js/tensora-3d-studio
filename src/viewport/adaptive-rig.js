// Reproduce TENSORA Rig V2.7.4's local solver in the Studio rest-axis frame.
// Only the 64 animator controls are stored in pose snapshots and motion clips.
import {Quaternion,Vector3,Euler} from 'three';
const rad=Math.PI/180,z=new Vector3(0,0,1);
function twist(q){
 if(Math.hypot(q.z,q.w)<1e-10)return Math.PI;
 return q.w<0?2*Math.atan2(-q.z,-q.w):2*Math.atan2(q.z,q.w);
}
function log(q){
 const v=new Vector3(q.x,q.y,q.z),n=v.length();
 return n<1e-12?v.setScalar(0):v.multiplyScalar((q.w<0?-1:1)*2*Math.atan2(n,Math.abs(q.w))/n);
}
function exp(v){
 const t=v.length();
 return t<1e-12?new Quaternion():new Quaternion().setFromAxisAngle(v.clone().divideScalar(t),t);
}
function channel(list,angles){
 const sum=new Vector3();
 for(const [i,ref,power,cap,sign,v] of list){
  const a=angles[i]/rad;
  if((sign==='pos'&&a<=0)||(sign==='neg'&&a>=0))continue;
  const f=Math.min(Math.abs(a)/Math.max(Math.abs(ref),1e-6),cap)**power;
  sum.addScaledVector(new Vector3(...v),sign==='both'&&a/ref<0?-f:f);
 }
 return sum;
}
function evaluate(rule,q){
 const [x,y,t]=rule.mult,neg=rule.negative;
 let out,angles;
 if(!neg&&Math.abs(x-y)<1e-9&&Math.abs(t-y)<1e-9){
  const v=log(q);angles=v.toArray();out=exp(v.multiplyScalar(y));
 }else{
  const a=twist(q),v=log(q.clone().multiply(new Quaternion().setFromAxisAngle(z,-a)));
  angles=[v.x,v.y,a];
  const gain=angles.map((n,i)=>neg&&n<0?neg[i]:rule.mult[i]);
  out=exp(new Vector3(v.x*gain[0],v.y*gain[1],0));
  out.multiply(new Quaternion().setFromAxisAngle(z,a*gain[2]));
 }
 if(rule.coupled.length){
  const v=channel(rule.coupled,angles).multiplyScalar(rad);
  out.multiply(new Quaternion().setFromEuler(new Euler(v.x,v.y,v.z,'ZYX')));
 }
 return [out,channel(rule.slide,angles)];
}
export function adaptiveSolver(meta){
 const a=meta.adaptive;
 if(a.version!=='V2.7.4'||meta.controlCount!==64||a.bind.length!==108||a.helpers.length!==20)
  throw Error('TENSORA Rig 데이터가 일치하지 않습니다.');
 const axes=a.frames.map(x=>new Quaternion(...x)),inv=axes.map(q=>q.clone().invert());
 const rest=a.bind.map(x=>new Vector3(...x));
 return (local,world,pos,bind,points,edges,independent=false)=>{
  const drivers=local.map((q,i)=>inv[i].clone().multiply(q).multiply(axes[i]).normalize());
  const dq=world.map(q=>q.clone());
  for(let i=0;i<108;i++){
   const parent=meta.parents[i];
   if(i>=64){
    const offset=rest[i].clone().sub(rest[parent]);
    bind[i]=offset.clone().add(bind[parent]);
    dq[i]=world[parent].clone();
    if(i>=88){
     const rule=a.helpers[i-88];
     // Only the thorax-parented scapula slide may lift the shoulder
     // independently of its clavicle. Preserve local cap, axilla and pec
     // support on both sides of the switch to avoid pinning the upper arm.
     const hold=independent&&parent===3&&(rule.driver===9||rule.driver===33);
     const [swing,slide]=hold?[new Quaternion(),new Vector3()]:evaluate(rule,drivers[rule.driver]);
     offset.add(slide.applyQuaternion(axes[i]));
     dq[i].multiply(axes[i]).multiply(swing).multiply(inv[i]);
    }
    pos[i]=offset.applyQuaternion(world[parent]).add(pos[parent]);
    points.push(...pos[i].toArray());edges.push(...pos[parent].toArray(),...pos[i].toArray());
   }
   const d=meta.driver[i];
   if(d>=0){
    const f=meta.fraction[i]-(d===(i<64?i:parent)?1:0);
    const axis=z.clone().applyQuaternion(axes[i]);
    dq[i].multiply(new Quaternion().setFromAxisAngle(axis,twist(drivers[d])*f));
   }
   dq[i].normalize();
  }
  return dq;
 };
}
