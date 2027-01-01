// One local Studio XYZ Euler channel, in degrees. A13 never edits an
// incoming segment, distributes to a chain, or rewrites the two other axes.
import {Euler,Quaternion,Vector3,MathUtils} from 'three';

const {degToRad,radToDeg}=MathUtils;
export function lockedAxis(a13){
 return a13&&(a13.mode==='isolated'||a13.mode==='muscle')&&
  Number.isInteger(a13.axis)&&a13.axis>=0&&a13.axis<3?a13.axis:null;
}

// XYZ means Rx * Ry * Rz. Only the rotations to the LEFT of the chosen
// factor orient its instantaneous axis. This also works at Euler lock.
function channelAxis(index,axis,angles,parents,scene){
 const q=scene.getWorldQuaternion(new Quaternion());
 const chain=[];
 for(let i=parents[index];i>=0;i=parents[i])chain.push(i);
 for(const i of chain.reverse()){
  q.multiply(new Quaternion().setFromEuler(new Euler(...angles[i].map(degToRad))));
 }
 const [x,y]=angles[index];
 q.multiply(new Quaternion().setFromEuler(new Euler(axis?degToRad(x):0,axis===2?degToRad(y):0,0)));
 return new Vector3().setComponent(axis,1).applyQuaternion(q).normalize();
}

export function singleAxisDrag({camera,scene,rect,points,parents,angles,index,axis,x,y}){
 const normal=channelAxis(index,axis,angles,parents,scene);
 const start=angles[index][axis],center=points[index];
 // Freeze the projection for the gesture, including orthographic cameras.
 const projection=camera.projectionMatrix.clone().multiply(camera.matrixWorldInverse);
 const inverse=projection.clone().invert();
 const unproject=(u,v,z)=>new Vector3(2*u/rect.width-1,1-2*v/rect.height,z).applyMatrix4(inverse);
 const pivot=unproject(center.x,center.y,center.z);
 const ray=(u,v)=>{
  const p=unproject(u,v,-1);
  const dir=unproject(u,v,1).sub(p).normalize();
  const dot=dir.dot(normal);
  if(Math.abs(dot)<.08)return null;
  p.sub(pivot);
  return p.addScaledVector(dir,-p.dot(normal)/dot);
 };
 // Each point on the bone travels on its OWN circle. Locate the circle's
 // center on the rotation axis, allowing the bone to be oblique to it.
 const atPivot=Math.hypot(x-center.x,y-center.y)<12;
 let hx=x,hy=y,depth=center.z,best=Infinity;
 for(let i=0;i<points.length;i++)if(parents[i]===index){
  const child=points[i],dx=child.x-center.x,dy=child.y-center.y;
  const length2=dx*dx+dy*dy;
  if(length2<144)continue;
  const t=atPivot?1:MathUtils.clamp(((x-center.x)*dx+(y-center.y)*dy)/length2,0,1);
  const u=center.x+dx*t,v=center.y+dy*t;
  const score=atPivot?-length2:Math.hypot(x-u,y-v);
  if(score>=best)continue;
  hx=u;hy=v;depth=center.z+t*(child.z-center.z);best=score;
 }
 if(atPivot&&best===Infinity)hx=center.x+64;
 const radial=unproject(hx,hy,depth).sub(pivot);
 pivot.addScaledVector(normal,normal.dot(radial));
 const projected=pivot.clone().applyMatrix4(projection);
 const cx=(1+projected.x)*rect.width/2,cy=(1-projected.y)*rect.height/2;
 const u=ray(hx,hy);
 if(!u||Math.hypot(hx-cx,hy-cy)<12||Math.abs(normal.dot(unproject(hx,hy,1).sub(unproject(hx,hy,-1)).normalize()))<.18){
  // A nearly edge-on arc is poorly conditioned for ray/plane inversion.
  // Project the actual lever and fit one scalar angle to the cursor using
  // its screen tangent. Keep the last branch through a foreshortened turn.
  const radial0=radial.projectOnPlane(normal);
  const screen=angle=>{
   const p=radial0.clone().applyAxisAngle(normal,angle).add(pivot).applyMatrix4(projection);
   return [(1+p.x)*rect.width/2,(1-p.y)*rect.height/2];
  };
  const [x1,y1]=screen(.01);
  if(Math.hypot(x1-hx,y1-hy)>.15){
   let angle=0;
   return (dx,dy)=>{
    if(dx===0&&dy===0)angle=0;
    for(let i=0;i<8;i++){
     const [px,py]=screen(angle),[nx,ny]=screen(angle+.001);
     const tx=(nx-px)*1000,ty=(ny-py)*1000;
     if(tx*tx+ty*ty<16)break;
     const step=((hx+dx-px)*tx+(hy+dy-py)*ty)/(tx*tx+ty*ty);
     angle+=MathUtils.clamp(step,-.35,.35);
     if(Math.abs(step)<1e-9)break;
    }
    return start+radToDeg(angle);
   };
  }
  // No visible tangent (e.g. a view directly along the bone). Use a
  // virtual handle instead. It edits the very same channel.
  const tangent=normal.clone().cross(unproject(cx,cy,-1).sub(pivot).normalize());
  if(tangent.lengthSq()<1e-4)tangent.copy(unproject(cx+64,cy,projected.z).sub(pivot));
  const end=tangent.multiplyScalar(.01).add(pivot).applyMatrix4(projection);
  const tx=(1+end.x)*rect.width/2-cx,ty=(1-end.y)*rect.height/2-cy;
  const scale=radToDeg(1)/Math.max(64,Math.hypot(hx-cx,hy-cy))/Math.max(1e-10,Math.hypot(tx,ty));
  return (dx,dy)=>start+(dx*tx+dy*ty)*scale;
 }
 let previous=0,turns=0;
 return (dx,dy)=>{
  const v=ray(hx+dx,hy+dy);
  if(!v||Math.hypot(hx+dx-cx,hy+dy-cy)<4)return null;
  const raw=Math.atan2(normal.dot(u.clone().cross(v)),u.dot(v));
  // Unwrap atan2 without summing per-frame angle increments.
  if(raw-previous>Math.PI)turns--;
  if(raw-previous<-Math.PI)turns++;
  previous=raw;
  return start+radToDeg(raw+turns*2*Math.PI);
 };
}
