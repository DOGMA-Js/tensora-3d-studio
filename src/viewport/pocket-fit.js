import {Vector3 as V,Quaternion as Q,Matrix4,MathUtils} from 'three';

const vec=(a,b)=>a.clone().sub(b);
const inv=q=>q.clone().invert();
const direction=(a,b)=>new Q().setFromUnitVectors(a.clone().normalize(),b.clone().normalize());
function palmBasis(forward,radial){
 const x=forward.clone().normalize();
 const y=radial.clone().projectOnPlane(x).normalize();
 const z=x.clone().cross(y);
 return new Q().setFromRotationMatrix(new Matrix4().makeBasis(x,y,z));
}

// The pocket opening follows the front of the side seam, not the centre of
// the abdomen. Work in the moving pelvis frame to keep the grip through turns.
export function createPocketFit(bind,packs,dom,parents){
 const arms=[9,33].map(i=>{
  const side=i===9?-1:1,w=i+2;
  const torso=bind[i].y-bind[0].y;
  const scale=MathUtils.clamp((bind[i].distanceTo(bind[i+1])+bind[i+1].distanceTo(bind[w]))/.516,.75,1.35);
  let outer=0,waist=0;
  for(const p of packs.values())for(let j=0;j<p.ids.length;j++){
   const id=dom[p.ids[j]],k=j*3;
   if(id>2&&id!==56&&id!==60)continue;
   const x=side*(p.base[k]-bind[0].x),y=p.base[k+1]-bind[0].y,z=p.base[k+2]-bind[0].z;
   if(y>.21*torso&&y<.31*torso&&z>.03*scale&&z<.06*scale)waist=Math.max(waist,x);
   if(y>.008*torso&&y<.14*torso&&z>.045*scale&&z<.082*scale)outer=Math.max(outer,x);
  }
  const palm=inv(palmBasis(vec(bind[w+9],bind[w]),vec(bind[w+5],bind[w+17])));
  return {i,w,side,waist,outer:outer||.17*scale,scale,torso,palm};
 });
 const p=Array.from({length:64},()=>new V()), q=p.map(()=>new Q());
 const world=(i,local)=>{
  const parent=parents[i];
  p[i].copy(bind[i]).sub(bind[parent]).applyQuaternion(q[parent]).add(p[parent]);
  q[i].multiplyQuaternions(q[parent],local[i]);
 };
 return ({rotations:local},mode)=>{
  if(mode!=='pockets'&&mode!=='pocketR')return;
  q[0].identity();p[0].set(0,0,0);
  for(let i=1;i<=3;i++)world(i,local);
  for(const {i,w,side,waist,outer,scale,torso,palm} of arms){
   if(side>0&&mode==='pocketR')continue;
   for(let j=i-1;j<=w;j++)world(j,local);
   const thigh=side<0?56:60;
   const raised=MathUtils.smoothstep(new V(0,-1,0).applyQuaternion(local[thigh]).z,-.21,.47);
   const swing=vec(bind[thigh+1],bind[thigh]).normalize().applyQuaternion(local[thigh]);
   const follow=MathUtils.smoothstep(swing.z,.36,.62);
   const fit=MathUtils.smoothstep((waist/scale),.138,.162);
   const wrist=new V(side*(outer+(.0205+.018*fit)*scale),.257*torso,(.040+.004*raised)*scale);
   const a=vec(p[i+1],p[i]),b=vec(p[w],p[i+1]),d=vec(wrist,p[i]);
   const u=a.length(),v=b.length(),r=MathUtils.clamp(d.length(),Math.abs(u-v)+.0001,u+v-.0001);
   d.normalize();
   const x=(u*u-v*v+r*r)/(2*r);
   const pole=new V(side*.52,-.04,-1).projectOnPlane(d).normalize();
   const upper=pole.multiplyScalar(Math.sqrt(Math.max(0,u*u-x*x))).addScaledVector(d,x);
   const lower=d.multiplyScalar(r).sub(upper);
   const shoulder=direction(a,upper).multiply(q[i]);
   const elbow=direction(b,lower).multiply(q[i+1]);
   const forward=new V(-side*(.15+.135*fit),-.95,.307+.035*follow).normalize();
   const inward=new V(-side*.79,.11,-.61).normalize();
   const radial=inward.multiplyScalar(side).cross(forward).normalize();
   const hand=palmBasis(forward,radial).multiply(palm);
   local[i].copy(inv(q[i-1])).multiply(shoulder).normalize();
   local[i+1].copy(inv(shoulder)).multiply(elbow).normalize();
   local[w].copy(inv(elbow)).multiply(hand).normalize();
   // Measure opposition in the palm, not in world axes. Distribute
   // the bend over CMC, MCP and IP. Keep clearance at the index base
   // as well as at the fingertip when the wrist rolls into the pocket.
   const palmNormal=forward.clone().cross(radial).multiplyScalar(side);
   const thumbAxes=[[46,28,-4],[26,7.5,-2],[29,2,.7]];
   let parent=hand;
   for(let j=0;j<3;j++){
    const k=w+1+j, [along,across,depth]=thumbAxes[j];
    const axis=forward.clone().multiplyScalar(along).addScaledVector(radial,across).addScaledVector(palmNormal,depth);
    const target=direction(vec(bind[k+1],bind[k]).applyQuaternion(parent),axis).multiply(parent);
    local[k].copy(inv(parent)).multiply(target).normalize();
    parent=target;
   }
   local[w+4].identity();
   // The thumb remains on the lip. Guide the other four fingertips
   // down the same diagonal rather than fanning them over the thigh.
   for(let digit=0;digit<4;digit++){
    let prev=hand;
    for(let j=0;j<3;j++){
     const k=w+5+4*digit+j;
     const tangent=forward.clone().addScaledVector(radial,[-.128,-.073,-.018,.002][digit]);
     tangent.x+=side*(.045+.235*raised-.061*j+.016*digit+.056*follow);
     tangent.z+=-.032+.06*raised-.028*j+.058*follow;
     const target=direction(vec(bind[k+1],bind[k]).applyQuaternion(hand),tangent).multiply(hand);
     local[k].copy(inv(prev)).multiply(target).normalize();
     prev=target;
    }
    local[w+8+4*digit].identity();
   }
  }
 };
}
