// Reduced-order animation around the shaped rest pose. Head-local +Y up, mm.
// Two damped bending modes per guide. Nearby fibres share the same angular
// response. No integrator writes to the user's rest positions or to the pins.
import {clearance,solveStep} from './surface.js'
import {flexCube} from './mechanics.js'
const K=65,L=K*3, {max,min,sqrt,sin,cos,abs,tanh}=Math
const clamp=(x,a,b)=>max(a,min(b,x))

function guide(length,azimuth,kind,seed,s){
 const braid=kind===4,bun=kind===5,tied=kind>=3
 const variation=sin(seed*31.873+2.65)
 // Gravity pendulum frequency plus the first cantilever mode of an elastic
 // cylinder. The equilibrium shape (including sag) is already in h.points.
 const span=braid?229:bun?95:clamp(length,68,500)
 const stiff=flexCube(s.diameter||79,s.elasticity||40)
 const beam=3.516*sqrt(9810*stiff)/(span*span)
 const omega=clamp(sqrt(9810*(s.gravity??100)*.01/span + beam*beam + 12),4,23)*
  (1+variation*(tied?.031:.075))
 const gain=(bun?.035:braid?.55:tied?.93:kind===2?1.31:kind===1?1.08:.91)*
  clamp(1.02-.14*(Math.cbrt(stiff)/50-1),.65,1.32)
 return {supported:kind===0,omega,gain,phase:seed*1.513,azX:sin(azimuth),azZ:cos(azimuth),
   stiffness:clamp(8.5/omega,.43,1.26),damp:braid?.32:bun?.48:.27,
   // Three angular degrees of freedom, two modes and their velocities.
   q:new Float64Array(6),v:new Float64Array(6),theta:new Float64Array(6)}
}
function advance(g,dt,yaw,pitch,wind,strength,kick,time,held){
 const {q,v,theta,omega,azX:x,azZ:z,gain,phase}=g
 const steps=Math.ceil(dt*120),h=dt/steps
 // Angular lag in the head frame. Positive camera yaw moves front tips right
 // relative to the model, rear tips left. Gusts vary in direction and phase.
 const wx=wind*(.073*cos(2.51*time+phase)+.088*sin(time*3.1))
 const wz=wind*(.176+.15*sin(time*2.7)+.072*sin(time*5.17+phase))
 const wy=wind*.093*sin(time*3.87+phase*.23)
 const dx=yaw*x*.66-pitch*.77,dy=yaw*.64,dz=yaw*z*.75
 let peak=0
 for(let i=0;i<6;i++){
  const mode=i>=3,j=i%3,w=omega*(mode?1.61:1),drag=2*g.damp*w
  const target=(j===0?wx:j===1?wy:wz)*g.stiffness*(mode?.92:1)
  const delta=j===0?dx:j===1?dy:dz
  const impulse=(j===0?.165+x*.12:j===1?.24:.5*(z<0?-1:1))
  let a=q[i]+(held?0:delta*(mode?.44:.85))
  let vel=v[i]+kick*impulse*w*g.stiffness*(mode?.55:1)
  for(let t=0;t<steps&&!held;t++){
   vel+=h*((target-a)*w*w-drag*vel)
   a+=h*vel
  }
  q[i]=clamp(a,-1.82,1.82);v[i]=held?0:clamp(vel,-42,42)
  const amp=theta[i]=gain*strength*1.55*tanh(q[i]/1.55)
  peak=max(peak,abs(amp),abs(v[i])*strength/w)
 }
 // Loose hair rests on a convex support. Suppress the inward component
 // of the angular response, leaving tangential slide and outward lift free.
 if(g.supported)for(let j=0;j<6;j+=3){
  const inward=min(0,theta[j+2]*x-theta[j]*z)
  theta[j]+=inward*z
  theta[j+2]-=inward*x
 }
 // Store a mode and a difference so reconstruction is a linear blend.
 for(let j=0;j<3;j++)theta[j+3]-=theta[j]
 return peak
}

let shell
export class Motion{
 constructor(h,s){
  // Fast conservative broad phase over the fixed V9 reference field.
  if(!shell){
   shell=new Uint8Array(72*94*69)
   for(let z=0;z<69;z++)for(let y=0;y<94;y++)for(let x=0;x<72;x++){
    if(clearance(4*x-142,4*y+52,4*z-108)<6.4)shell[x+72*(y+94*z)]=1
   }
  }
  this.h=h
  this.points=h.points.slice()
  this.time=0;this.kick=0;this.awake=false;this.held=false
  this.guides=[]
  const refs=new Map()
  const {points:r,pin,len,count}=h
  this.start=new Uint8Array(count)
  this.which=new Uint16Array(count)
  this.profile=new Float32Array(count*K)
  this.mix=new Float32Array(count*K)
  this.tangent=new Float32Array(r.length)
  for(let m=0;m<count;m++){
   const base=m*L,root=base+3*pin[m],step=len[m]
   const kind=pin[m]?(s.style==='braid'?4:s.style==='bun'?5:3):h.hit[m]
   const loose=kind===0,short=kind===1||kind===2
   // Lock the congested crown stretch, but leave the short fringe and the
   // free part of the pony responsive as close as possible to their supports.
   let start=pin[m]+1
   if(loose){
    start+=Math.min(26,Math.round(83/step))
    // Treat the portion resting against the head as supported. Free hair
    // can still pivot from shoulders on long styles, ear level on short ones.
    const limit=min(38,Math.round(215/step))
    for(let j=limit;j>=start;j-=2){
     const i=base+j*3
     if(clearance(r[i],r[i+1],r[i+2])<3){start=j+1;break}
    }
   }
   // Fully secured bun coils do not deform. Free wisps remain dynamic.
   if(kind===5)start=K
   if(short)start+=Math.min(6,Math.round(6/step))
   this.start[m]=start
   const free=max(1,(K-start)*step)
   const where=loose?base+3*min(60,start+7):root
   const azimuth=Math.atan2(r[where],r[where+2]-25)
   const clump=kind===4?0:Math.round(azimuth*6)
   const bin=kind>=4?0:Math.round(free/(short?22:60))
   const key=kind*10000+bin*100+clump
   if(!refs.has(key)){
    refs.set(key,this.guides.length)
    this.guides.push(guide(free,azimuth,kind,key,s))
   }
   this.which[m]=refs.get(key)
   for(let j=start;j<K;j++){
    const i=base+3*j,k=m*K+j,a=(j-start+1)*step
    let u=min(1,a/(kind===4?41:short?21:57))
    this.profile[k]=u*u*(3-2*u)
    // The distal flex mode fades in gradually. Braids use a shared span so
    // neighbouring plaits remain together even when their tips are uneven.
    u=min(1,a/(kind===4?275:free))
    this.mix[k]=u*u*(.94-.34*u)
    this.tangent[i]=r[i]-r[i-3]
    this.tangent[i+1]=r[i+1]-r[i-2]
    this.tangent[i+2]=r[i+2]-r[i-1]
   }
  }
 }
 shake(){this.held=false;this.kick=1}
 lift(){
  // Displace each lock outward, curling the tip a little more than the base.
  // The lever arm and motion are in head space, not relative to the camera.
  this.held=true;this.awake=true;this.kick=0
  for(const g of this.guides){
   g.v.fill(0)
   for(let i=0;i<=3;i+=3){
    const a=(i?1.77:1.45)*min(1.23,1/g.gain)
    g.q[i]=-a*g.azZ;g.q[i+1]=.09*sin(g.phase);g.q[i+2]=a*g.azX
   }
  }
 }
 drop(){if(!this.held)this.lift();this.held=false}
 step(dt,yaw=0,pitch=0,wind=0,strength=1){
  dt=clamp(dt||1/60,1/480,.083)
  yaw=clamp(yaw,-.75,.75);pitch=clamp(pitch,-.75,.75)
  wind=clamp(wind,0,1);strength=clamp(strength,0,1)
  const {points:p,h,guides,which,start,profile,mix,tangent:r}=this
  if(!this.awake&&!this.kick&&!yaw&&!pitch&&!wind)return false
  this.time+=dt
  let peak=0
  for(let i=0;i<guides.length;i++)peak=max(peak,advance(guides[i],dt,yaw,pitch,wind,strength,this.kick,this.time,this.held))
  this.kick=0
  if(!strength||(!wind&&peak<.00014)){
   for(let g of guides){g.v.fill(0);g.q.fill(0)}
   p.set(h.points);this.awake=false;return false
  }
  this.awake=true
  for(let m=0;m<h.count;m++){
   const theta=guides[which[m]].theta
   const ax=theta[0],ay=theta[1],az=theta[2],bx=theta[3],by=theta[4],bz=theta[5]
   const len=h.len[m],end=(m+1)*K
   let k=m*K+start[m],i=k*3
   let x=p[i-3],y=p[i-2],z=p[i-1],sx=0,sy=0,sz=0
   for(;k<end;k++,i+=3){
    // First-order rotation of each rest tangent followed by an exact
    // fixed-length projection. Accumulate from the last pinned sample.
    const u=mix[k],f=profile[k]
    const a=(ax+u*bx)*f,b=(ay+u*by)*f,c=(az+u*bz)*f
    const tx=r[i],ty=r[i+1],tz=r[i+2]
    const dx=tx+b*tz-c*ty+sx,dy=ty+c*tx-a*tz+sy,dz=tz+a*ty-b*tx+sz
    const rr=dx*dx+dy*dy+dz*dz
    if(rr<1e-16){x+=tx;y+=ty;z+=tz;sx=sy=sz=0}
    else{
     const w=len/sqrt(rr)
     x+=dx*w;y+=dy*w;z+=dz*w
    }
    p[i]=x;p[i+1]=y;p[i+2]=z
    // Distance bounds skip samples safely outside the contact band.
    // Carry the projected tangent briefly into the next link. Otherwise a
    // lock approaching a shoulder turns straight back into it at each step.
    if(z>-110&&z<164&&y>50&&y<424&&x>-144&&x<144){
     const cell=(((x+144)*.25)|0)+72*((((y-50)*.25)|0)+94*(((z+110)*.25)|0))
     if(shell[cell]&&clearance(x,y,z)<1.12){
      solveStep(p,i,len)
      sx+=p[i]-x;sy+=p[i+1]-y;sz+=p[i+2]-z
      x=p[i];y=p[i+1];z=p[i+2]
     }
    }
    sx*=.88;sy*=.88;sz*=.88
   }
  }
  return true
 }
}
