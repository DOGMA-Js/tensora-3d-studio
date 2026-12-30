// A palm catches a fixed set of fibres once. It bends each one over a broad
// span upstream of the contact and carries the free length with the hand.
// All coordinates and stored gestures are head-local millimetres.
import {solveStep} from './surface.js'
const K=65,L=3*K,{min,max,hypot,sqrt,abs}=Math
const clamp=(x,a=0,b=1)=>min(b,max(a,x))
const ease=t=>(t=clamp(t),t*t*(3-2*t))

export function gripPalm(h,src,stroke,start=0,end=h.count){
 const [x,y,z,,,,R,mask]=stroke,rr=R*R
 const grip=[]
 for(let m=start;m<end;m++){
  if(!(mask>>h.group[m]&1))continue
  const b=m*L,pin=h.pin[m],len=h.len[m]
  let near=rr,contact=-1
  for(let j=pin+1;j<K;j++){
   const i=b+3*j,px=src[i]-x,py=src[i+1]-y,pz=src[i+2]-z
   const r=px*px+py*py+pz*pz
   if(r<near){near=r;contact=j}
  }
  if(contact<0)continue
  // Let the roots roll into the direction of the stroke without moving
  // their anchors. The falloff follows arclength, even on curled lengths.
  const middle=min(K-1,contact+max(1,Math.round(R*.41/len)))
  const anchor=max(pin,contact-Math.ceil((R*1.48+24)/len))
  const gain=ease((1-sqrt(near/rr))*1.72)*ease((middle-pin)*len/29)
  if(gain>.0001)grip.push({b,anchor,middle,len,gain})
 }
 return grip
}

// The input buffer stays intact throughout a drag. During replay it can be
// overwritten in place, since each link remembers the previous rest point.
export function bendPalm(grip,src,dst,dx,dy,dz){
 if(!grip.length||dx*dx+dy*dy+dz*dz<1e-10)return 0
 const travel=hypot(dx,dy,dz)
 for(const {b,anchor,middle,len,gain} of grip){
  const span=middle-anchor,amp=gain*min(1,span*len*1.68/travel)
  let i=b+anchor*3,x=src[i],y=src[i+1],z=src[i+2],last=0
  for(let j=anchor+1;j<K;j++){
   i+=3
   const tx=src[i]-x,ty=src[i+1]-y,tz=src[i+2]-z
   x=src[i];y=src[i+1];z=src[i+2]
   // Rotate along an eased arc instead of stretching. When a hand moves
   // against gravity, limit axial compression to avoid flipping a link.
   const u=(j-anchor)/span,f=amp*ease(u),d=f-last
   const correction=max(0,-.74-d*(dx*tx+dy*ty+dz*tz)/(len*len))
   dst[i]=dst[i-3]+tx*(1+correction)+dx*d
   dst[i+1]=dst[i-2]+ty*(1+correction)+dy*d
   dst[i+2]=dst[i-1]+tz*(1+correction)+dz*d
   solveStep(dst,i,len)
   last=f
  }
 }
 return grip.length
}

export function sweepPalm(h,stroke,start=0,end=h.count){
 const p=h.points, grip=gripPalm(h,p,stroke,start,end)
 return bendPalm(grip,p,p,stroke[3],stroke[4],stroke[5])
}

// Convert a drag to a world-space sweep. Across the face the palm rolls
// around the temple toward the ear. Below the chin it follows the pointer.
export function palmDelta(view,hit,dx,dy,strength){
 const v=view.move(dx,dy),len=v.length()
 if(!len)return [0,0,0]
 const lateral=view.basis[0],towards=view.basis[2]
 const center=hit.clone().set(0,clamp(hit.y,218,385),25)
 const r=hit.clone().sub(center)
 const x=r.dot(lateral),z=r.dot(towards),radius=hypot(x,z)
 const wrap=ease((hit.y-159)/77)*ease((z+9)/55)*ease((174-radius)/45)*ease((69-abs(view.pitch))/24)
 const angle=clamp(dx*view.unit/max(92,radius),-1.9,1.9)
 const sn=Math.sin(angle),cs=Math.cos(angle)
 const lift=18*(1-Math.exp(-len/65))
 v.addScaledVector(lateral,wrap*(x*(cs-1)+z*sn-dx*view.unit))
 v.addScaledVector(towards,wrap*(z*(cs-1)-x*sn)+lift)
 v.y+=.47*lift
 return v.multiplyScalar(min(1.28*strength/100,172/v.length())).toArray()
}

// Playback has a separate buffer. Sample the moving hair every frame,
// then let an underdamped response carry the displaced locks after release.
// No frame or velocity is written to the groom, project or motion solver.
export class PalmMotion{
 constructor(h,grip,settings){
  this.grip=grip;this.points=new Float32Array(h.points.length)
  this.delta=[0,0,0];this.velocity=[0,0,0];this.held=true;this.last=0
  let reach=0
  for(const t of grip)reach+=t.len*(K-1-t.anchor)
  const span=clamp(reach/max(1,grip.length),80,440)
  this.omega=clamp(sqrt(9810*(settings.gravity??100)*.01/span+34),6,15)
 }
 move(vec,time){
  const dt=clamp((time-this.last)/1000,.012,.1)
  for(let i=0;i<3;i++){
   const speed=(vec[i]-this.delta[i])/dt
   this.velocity[i]=this.last?clamp(.5*this.velocity[i]+.5*speed,-500,500):0
   this.delta[i]=vec[i]
  }
  this.last=time
 }
 release(time){
  if(!this.held)return
  this.held=false
  const drag=.52*clamp(1-(time-this.last)/125)
  for(let i=0;i<3;i++)this.velocity[i]*=drag
 }
 step(src,dt){
  const q=this.delta,v=this.velocity
  if(!this.held){
   const n=max(1,Math.ceil(dt*120)),h=dt/n,w=this.omega
   let peak=0
   for(let i=0;i<3;i++){
    for(let k=0;k<n;k++){v[i]-=(w*w*q[i]+.93*w*v[i])*h;q[i]+=v[i]*h}
    peak=max(peak,abs(q[i]),abs(v[i])/w)
   }
   if(peak<.035)return false
  }
  const p=this.points
  p.set(src)
  bendPalm(this.grip,src,p,...q)
  return true
 }
}
