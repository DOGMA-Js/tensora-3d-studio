// A13 independent muscle layer, in Studio's metre / identity-bind convention.
// Inputs are FK controls, never the already deformed mesh or the twist helpers.
// The landmarks below are anthropometric proxies. They drive visual morphs,
// not an EMG estimate, measured muscle tension or an inverse dynamics model.
import {Vector3} from 'three';

const channels = ['PecClav','PecSternal','PecTension','DeltoidFront',
                   'DeltoidMiddle','TrapUpper','Levator','PosteriorFold'];
const sides = [{arm:9, sign:-1, label:'R'}, {arm:33, sign:1, label:'L'}];
const ramp = x => x <= 0 ? 0 : x >= 1 ? 1 : x*x*(3-2*x);
const bell = (x,y) => Math.exp(-x*x-y*y);
const diff = (a,b) => a.clone().sub(b);

// Fit each side to the actual shoulder width, neck height and humeral length.
// The arm axis is taken from the mesh's rest pose (e.g. A or T), not assumed.
function frame(b, {arm,sign}){
 const up = diff(b[4],b[3]).normalize();
 const rightToLeft = diff(b[33],b[9]).projectOnPlane(up).normalize();
 const front = rightToLeft.clone().cross(up);
 const out = rightToLeft.multiplyScalar(sign);
 const gh = b[arm], neck = b[4], shaft = diff(b[arm+1],gh);
 const length = shaft.length(), width = diff(gh,neck).dot(out);
 const height = neck.distanceTo(b[3]);
 if(Math.min(width, length, height, front.length()) < 1e-6)
  throw Error('어깨 기준점과 위팔 길이를 확인하세요.');
 const scale = 0.5*length/0.26 + 0.5*height/0.196;
 const armFront = front.clone().projectOnPlane(shaft).normalize();
 if(armFront.lengthSq()<1e-8) armFront.copy(up).projectOnPlane(shaft).normalize();
 const cap = shaft.clone().normalize().cross(armFront).multiplyScalar(-sign);
 return {arm,up,out,front,gh,neck,shaft,length,width,height,scale,armFront,cap};
}

function sideWeights(world,pos,b,side){
 const {arm,up,out,front,shaft,length,width,height,scale,armFront,cap} = frame(b,side);
 const clav = arm-1;
 // Turn a rest-space landmark into a pair [bind, posed], anchoring it to
 // exactly one control. Adjacent arm rotations cannot move the nape or AC.
 function point(j,p){
  return [p,diff(p,b[j]).applyQuaternion(world[j]).add(pos[j])];
 }
 function anchor(j,x,y,z){
  return point(j,b[arm].clone().addScaledVector(out,x*width)
   .addScaledVector(up,y*height).addScaledVector(front,z*scale));
 }
 function onArm(t,z,r){
  return point(arm,b[arm].clone().addScaledVector(shaft,t)
   .addScaledVector(armFront,z*scale).addScaledVector(cap,r*scale));
 }
 function strain(...path){
  let rest=0, now=0;
  for(let i=1;i<path.length;i++){
   rest+=path[i][0].distanceTo(path[i-1][0]);
   now+=path[i][1].distanceTo(path[i-1][1]);
  }
  return (now-rest)/Math.max(rest,1e-6);
 }
 const pecEnd = onArm(0.29,0.026,-0.018);
 const pecClav = strain(anchor(clav,-0.62,0.06,0.060),pecEnd);
 const pecStern = strain(anchor(3,-0.91,-0.49,0.092),pecEnd);
 const deltoidEnd = onArm(0.48,0,0.027);
 // Acromial waypoints shorten the straight-line shortcut through the joint.
 const anterior = strain(anchor(clav,-0.21,0.09,0.044),
                         anchor(clav,0.05,0.08,0.048),deltoidEnd);
 const middle = strain(anchor(clav,-0.09,0.23,-0.008),
                      anchor(clav,0.13,0.19,-0.004),deltoidEnd);
 const nape = point(4,b[4].clone().addScaledVector(up,0.60*height)
  .addScaledVector(out,0.10*width).addScaledVector(front,-0.038*scale));
 const trap = strain(nape,anchor(clav,-0.15,0.18,0.004));
 const levator = strain(nape,anchor(clav,-0.60,0.02,-0.062));
 const posterior = strain(anchor(3,-0.46,-0.92,-0.045),onArm(0.26,-0.034,-0.014));
 // Signed excursion with respect to the clavicle, independent of torso
 // rotation. A rigid shrug must not act as an active GH abduction.
 const swing = diff(pos[arm+1],pos[arm]).applyQuaternion(world[clav].clone().invert())
  .sub(shaft).divideScalar(length);
 const forward = ramp(swing.dot(front)/0.90);
 const elevation = ramp(swing.dot(up)/1.26);
 const lateral = ramp(swing.dot(out)/0.32);
 const fullness = x => ramp((Math.sqrt(1/Math.max(0.60,1+x))-1)/0.15);
 // Stretch can carry skin up after shortening has ended. Keep this channel
 // separate so a long muscle does not automatically gain belly thickness.
 return [
  fullness(pecClav), fullness(pecStern),
  Math.max(ramp((0.35*pecClav+0.65*pecStern)/0.35),0.74*elevation),
  0.65*fullness(anterior)+0.35*forward,
  0.55*fullness(middle)+0.45*Math.max(lateral,elevation*(1-0.65*forward)),
  fullness(trap),fullness(levator),ramp(posterior/0.42)
 ].map(w=>w<1e-8?0:w);
}

// Build pre-skin deltas once per UV pack. Native IDs are only used for the
// same eligibility test on both sides of a UV seam. Indices are pack-local.
function buildSide(f, base, ids, dom, targets){
 const {arm,out,up,front,gh,neck,shaft,width,height,scale,armFront,cap} = f;
 const axis = shaft.clone().normalize();
 const v = new Vector3(), q = new Vector3();
 for(let i=0;i<ids.length;i++){
  const control = dom[ids[i]];
  if(control!==3 && control!==4 && control!==arm-1 && control!==arm)continue;
  v.fromArray(base,3*i).sub(gh);
  q.copy(v).add(gh).sub(neck);
  const x=q.dot(out)/width, h=q.dot(up)/height, z=q.dot(front)/scale;
  if(x<=0.08 || x>=2.1 || h < -1.3 || h>=0.43) continue;
  // Broad chest mound and central neck exclusion, feathered on the *outside*.
  const free = Math.max(ramp((x-0.91)/0.17),ramp((h+0.205)/0.19),ramp((0.050-z)/0.035));
  const fade = free*ramp((x-0.08)/0.23)*ramp((0.43-h)/0.21)*ramp((1.30+h)/0.51);
  if(!fade)continue;
  function put(k,g,l,u,a){
   const m=g*fade*scale*0.001;
   if(m<1e-7)return;
   const t=targets[k];
   t.indices.push(i);
   t.values.push(m*(out.x*l+up.x*u+front.x*a),m*(out.y*l+up.y*u+front.y*a),
                 m*(out.z*l+up.z*u+front.z*a));
  }
  const chest = ramp((z-0.016)/0.045)*ramp((1.25-x)/0.32)*ramp((0.15-h)/0.17);
  const clav = chest*bell((x-0.61)/0.39,(h+0.08+0.29*(x-0.45))/0.23);
  const stern = chest*bell((x-0.79)/0.37,(h+0.55-0.65*(x-0.45))/0.32);
  put(0,clav,0.7,0.8,3.8);
  put(1,stern,1.0,1.7,3.0);
  const fold = ramp((z+0.01)/0.058)*bell((x-0.96)/0.265,(h+0.375)/0.385);
  put(2,0.65*fold+0.35*Math.max(clav,stern),-1.6,3.9,1.5);
  // Rounded cap in a shaft-aligned coordinate system, including angled binds.
  const t=v.dot(axis)/f.length, a=v.dot(armFront)/scale, r=v.dot(cap)/scale;
  const cuff=ramp((0.60-t)/0.24)*ramp((t+0.24)/0.21)*ramp((x-0.78)/0.20);
  const ant=cuff*bell((t-0.14)/0.31,(r-0.015)/0.075)*ramp((a+0.013)/0.06);
  const mid=cuff*bell((t-0.15)/0.30,a/0.078)*ramp((r+0.005)/0.063);
  // Project onto out/up/front so the morph follows the fitted humeral frame.
  put(3,ant,4.8*armFront.dot(out),4.8*armFront.dot(up),4.8*armFront.dot(front));
  put(4,mid,5.3*cap.dot(out),5.3*cap.dot(up),5.3*cap.dot(front));
  const back=ramp((0.024-z)/0.066)*ramp((1.04-x)/0.29);
  const trap=back*bell((x-0.50)/0.40,(h-0.18+0.54*(x-0.43))/0.31);
  const levator=back*bell((x-0.32+0.42*h)/0.22,(h-0.06)/0.41);
  put(5,trap,-1.9,6.8,-3.4);
  put(6,levator,-1.0,4.2,-2.1);
  const rear=ramp((-z-0.01)/0.046)*bell((x-1.01)/0.25,(h+0.54)/0.42);
  put(7,rear,-0.9,2.1,-1.5);
 }
}

export function createMuscleBank(bind){
 const frames=sides.map(side=>frame(bind,side));
 const names=sides.flatMap(s=>channels.map(name=>'A13_'+s.label+'_'+name));
 function build(base,ids,dom){
  if(base.length!==3*ids.length)throw Error('잘못된 A13 메시 대응입니다.');
  return frames.flatMap(f=>{
   const targets=channels.map(()=>({indices:[],values:[]}));
   buildSide(f,base,ids,dom,targets);
   return targets.map(t=>({indices:new Uint32Array(t.indices),values:new Float32Array(t.values)}));
  });
 }
 function evaluate(world,pos,fitted=bind){
  return sides.flatMap(s=>sideWeights(world,pos,fitted,s));
 }
 return {names,build,evaluate};
}
