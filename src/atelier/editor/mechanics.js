// Quasi-static, inextensible groom. Coordinates and arclengths in mm.
// For a round fibre B/(lambda g)=E d²/(16 rho g). See HAIR-SOURCES.ko.md.
import {solveStep} from './surface.js'
const K=65,L=K*3
const {min,max,sqrt,floor}=Math
export const physicalDefaults={gravity:100,diameter:79,elasticity:40,contact:70,air:64,bangs:25,bangCut:9,part:0,crown:19,crest:18,curtain:56,focus:70,sway:70,wind:0}
export function flexCube(diameterUM,E10=40){
 const d=diameterUM*1e-6,E=E10*1e8
 return (E*d*d/(16*1300*9.81))*1e9
}
const rhs=new Float64Array(L),upper=new Float64Array(K),dir=new Float64Array(L)
// Solve a tridiagonal approximation for perturbations to the guide tangent.
// Minimize squared curvature change, a weak styling spring, and linearized
// gravitational potential of all distal mass. The spring encodes how tightly
// the style is held; its support length is an artistic control, not a datum.
export function settle(h,m,s,kind){
 const g=s.gravity*.01
 if(!g)return
 const p=h.points,first=h.pin[m]+1,b=m*L,step=h.len[m]
 if(first>=K-1)return
 const grav=g*step**3/flexCube(h.radius[m]*2000,s.elasticity)
 const held=h.pin[m]>0
 const support=kind===2?59:kind===1?38:held?(s.style==='braid'?6.2:s.style==='bun'?2.6:17.5):(s.style==='lob'||s.style==='mermaid'?10:25)
 const spring=(step/support)**2
 // Delta(tangent) fixed to zero at the clamp, free at the tip.
 for(let j=first;j<K;j++){
  const q=3*j,i=b+q
  const x=dir[q]=(p[i]-p[i-3])/step,y=dir[q+1]=(p[i+1]-p[i-2])/step,z=dir[q+2]=(p[i+2]-p[i-1])/step
  const w=(K-j-.5)*grav
  const lifted=!held&&s.style!=='source'&&p[b+1]>321
  const near=lifted?Math.max(0,1-((j-first)*step)/(kind===2?55:133)):0
  const a=1/((j===K-1?1:2)+spring*(1+near*near*21)+w-(j>first?upper[j-1]:0))
  upper[j]=a
  rhs[q]=a*(w*x*y+(j>first?rhs[q-3]:0))
  rhs[q+1]=a*(w*(y*y-1)+(j>first?rhs[q-2]:0))
  rhs[q+2]=a*(w*y*z+(j>first?rhs[q-1]:0))
 }
 for(let j=K-2;j>=first;j--){
  const a=upper[j],q=j*3
  rhs[q]+=a*rhs[q+3];rhs[q+1]+=a*rhs[q+4];rhs[q+2]+=a*rhs[q+5]
 }
 for(let j=first;j<K;j++){
  const q=3*j,i=b+q
  p[i]=p[i-3]+step*(dir[q]+rhs[q])
  p[i+1]=p[i-2]+step*(dir[q+1]+rhs[q+1])
  p[i+2]=p[i-1]+step*(dir[q+2]+rhs[q+2])
  solveStep(p,i,step)
 }
}
// Coarse pressure is separate from fine contact. Deposit fibre volumes in
// an Eulerian field with linear weights, then relax down the packing gradient.
// An 8mm voxel is large relative to fibre diameter and small relative to a tail.
const H=8,NX=80,NY=112,Z=NX*NY,NZ=92
let mass,dx,dy,dz
function sample(a,k,u,v,w){
 const t=k+Z
 return (1-w)*((1-v)*(a[k]+u*(a[k+1]-a[k]))+v*(a[k+NX]+u*(a[k+NX+1]-a[k+NX])))+
 w*((1-v)*(a[t]+u*(a[t+1]-a[t]))+v*(a[t+NX]+u*(a[t+NX+1]-a[t+NX])))
}
export function pressure(h,s){
 if(!s.air)return
 if(!mass){mass=new Float32Array(Z*NZ);dx=mass.slice();dy=mass.slice();dz=mass.slice()}
 mass.fill(0)
 const {count,points:p,len,pin,radius}=h
 const scale=Math.PI*128577/count/H**3
 for(let m=0;m<count;m++){
  const weight=scale*radius[m]**2*len[m]
  const b=m*L
  for(let i=b+3;i<b+L;i+=3){
   let x=p[i]/H+40,y=p[i+1]/H+51,z=p[i+2]/H+61
   let X=floor(x),Y=floor(y),A=floor(z)
   if(X<1||Y<1||A<1||X>NX-3||Y>NY-3||A>NZ-3)continue
   x-=X;y-=Y;z-=A
   let k=X+NX*Y+Z*A
   const a=weight*(1-z),c=weight*z
   mass[k]+=a*(1-x)*(1-y);mass[k+1]+=a*x*(1-y);mass[k+NX]+=a*(1-x)*y;mass[k+NX+1]+=a*x*y
   k+=Z
   mass[k]+=c*(1-x)*(1-y);mass[k+1]+=c*x*(1-y);mass[k+NX]+=c*(1-x)*y;mass[k+NX+1]+=c*x*y
  }
 }
 for(let i=Z;i<mass.length-Z;i++){
  dx[i]=mass[i-1]-mass[i+1];dy[i]=mass[i-NX]-mass[i+NX];dz[i]=mass[i-Z]-mass[i+Z]
 }
 const plait=s.style==='braid',amount=s.air*.01*(s.style==='lob'||s.style==='mermaid'?.38:s.style==='pixie'||s.style==='quiff'?.56:1)
 for(let m=0;m<count;m++){
  const b=m*L,begin=pin[m],step=len[m],flex=Math.cbrt(flexCube(radius[m]*2000,s.elasticity))/50
  const maxMove=(begin?(plait?3.8:s.style==='bun'?4.1:8):5)*amount*min(1.35,flex)
  for(let j=begin+1;j<K;j++){
   let i=b+j*3,x=p[i]/H+40,y=p[i+1]/H+51,z=p[i+2]/H+61
   const X=floor(x),Y=floor(y),A=floor(z)
   if(X<1||Y<1||A<1||X>NX-3||Y>NY-3||A>NZ-3)continue
   const k=X+NX*Y+Z*A
   x-=X;y-=Y;z-=A
   const q=sample(dx,k,x,y,z),r=sample(dy,k,x,y,z),t=sample(dz,k,x,y,z)
   const f=maxMove*min(1,(j-begin)*step/48)/sqrt(.013+q*q+r*r+t*t)
   p[i]+=f*q;p[i+1]+=f*r;p[i+2]+=f*t
  }
  // Smooth the pressure displacement via length projection toward its target.
  for(let i=b+3*(begin+1);i<b+L;i+=3)solveStep(p,i,step)
 }
}
