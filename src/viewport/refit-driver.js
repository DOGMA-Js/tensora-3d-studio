import {Vector3,Quaternion,MathUtils} from 'three';

// Read the user's uncompensated humerus in chest space. Never feed a
// previous deformation back into the stored pose or the next motion frame.
export function a12Driver(config,base){
 const {angles,planes,count,controls}=config;
 if(config.profile!=='A12-F'||planes?.join()!=='abduction,flexion'||
    !Array.isArray(angles)||angles.length<2||angles[0]!==25||angles.at(-1)!==180||
    !angles.every((v,i)=>Number.isFinite(v)&&(!i||v>angles[i-1]))||count!==4*(angles.length-1))
  throw Error('Invalid A12-F profile');
 const n=angles.length-1,arms=[9,33];
 const rest=arms.map(i=>base[i+1].clone().sub(base[i]).normalize());
 if(controls&&(controls.length!==2||!controls.every(side=>side.length===2*n&&
   side.every(key=>key.length===4&&key.every(q=>q.length===4&&q.every(Number.isFinite))))))
  throw Error('Invalid native shoulder controls');
 const bank=controls?.map(side=>side.map(row=>row.map(q=>new Quaternion(...q).normalize())));
 const identity=new Quaternion();
 function sample(weights,side,dir,local,animated){
  const degrees=Math.acos(MathUtils.clamp(-dir.y,-1,1))*180/Math.PI;
  if(degrees<=angles[0])return;
  const outward=dir.x*(side?1:-1),front=Math.max(dir.z,0),smooth=MathUtils.smoothstep;
  const gain=smooth(dir.distanceTo(rest[side]),.01,.42)*
    (1-smooth(-dir.z,.08,.6))*(1-smooth(-outward,.1,.62));
  if(!gain)return;
  const radial=Math.hypot(front,Math.max(0,outward));
  // The forward path at low elevation crosses the chest on fuller
  // bodies. Enter it through the scapular plane, then release into
  // the native forward sweep. A straight overhead lift has no azimuth.
  const heading=(front/Math.max(radial,1e-9))**2;
  const flex=bank?heading*smooth(radial,.008,.08)*MathUtils.lerp(.44,1,smooth(degrees,55,90)):
    MathUtils.lerp(.5,heading,smooth(radial,.01,.08));
  let hi=1;
  while(hi<n&&degrees>angles[hi])hi++;
  const t=(degrees-angles[hi-1])/(angles[hi]-angles[hi-1]);
  for(let plane=0;plane<2;plane++){
   const at=(side*2+plane)*n+hi-1,k=gain*(plane?flex:1-flex);
   weights[at]=k*t;
   if(hi>1)weights[at-1]=k*(1-t);
  }
  if(!local||!bank)return;
  const j=arms[side],keys=bank[side];
  function joint(k){
   const at=hi-1;
   const a=(hi===1?identity:keys[at-1][k]).clone().slerp(keys[at][k],t);
   const b=(hi===1?identity:keys[n+at-1][k]).clone().slerp(keys[n+at][k],t);
   return a.slerp(b,flex);
  }
  // Restore the source scapular rhythm and anatomical external rotation.
  // Retain explicit axial roll about the requested upper arm direction.
  const total=local[j-1].clone().multiply(local[j]);
  const twist=new Quaternion().setFromUnitVectors(rest[side],dir).invert().multiply(total).normalize();
  const shoulder=joint(0),upper=joint(1);
  // Animation clips already carry the elbow pole and wrist orientation.
  // Transport those keys through the new clavicle, without doubling roll.
  if(animated){
   const axis=rest[side].clone().applyQuaternion(upper).applyQuaternion(shoulder);
   const aligned=new Quaternion().setFromUnitVectors(dir,axis).multiply(total);
   upper.copy(shoulder).invert().multiply(aligned);
  }else upper.multiply(twist);
  const blend=gain*(hi===1?t:1);
  local[j-1]=local[j-1].clone().slerp(shoulder,blend);
  local[j]=local[j].clone().slerp(upper,blend);
  // Keep the inside of the upper arm clear while crossing the torso.
  if(!animated&&degrees<85){
   const clearance=(12+9*(1-smooth(degrees,30,45)))*smooth(degrees,25,31)*(1-smooth(degrees,45,85))*heading*gain;
   const lift=new Quaternion().setFromAxisAngle(new Vector3(0,0,1),(side?1:-1)*clearance*Math.PI/180);
   local[j].premultiply(local[j-1].clone().invert().multiply(lift).multiply(local[j-1]));
  }
  if(!animated)for(let i=1;i<=2;i++){
   const correction=identity.clone().slerp(joint(i+1),blend);
   local[j+i]=correction.multiply(local[j+i]);
  }
 }
 function drive(positions,world){
  const inv=world[3].clone().invert(),weights=new Float32Array(count);
  for(const [side,j] of arms.entries()){
   const dir=new Vector3().subVectors(positions[j+1],positions[j]).applyQuaternion(inv).normalize();
   sample(weights,side,dir);
  }
  return weights;
 }
 if(bank)drive.applyPose=(local,animated)=>{
  const weights=new Float32Array(count);
  for(const [side,j] of arms.entries()){
   const dir=rest[side].clone().applyQuaternion(local[j]).applyQuaternion(local[j-1]).normalize();
   sample(weights,side,dir,local,animated);
  }
  return weights;
 };
 return drive;
}
