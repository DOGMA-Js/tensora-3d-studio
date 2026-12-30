// World-space strokes in head-local millimetres. Tools replay from the same
// roots at every resolution. Nothing in this module reads camera/UI state.
import {solveStep} from './surface.js'

const K=65,L=3*K,last=K-1
const {abs,min,max,sqrt,floor,ceil}=Math
const clamp=x=>min(1,max(0,x))
const ramp=t=>(t=clamp(t),t*t*(3-2*t))
const sq=x=>x*x
const src=new Float64Array(L)

// Cut a polyline at a fractional sample and keep the proximal length.
// The editor expects 64 equal inextensible links for every guide. Re-sample
// only its retained prefix, constraining each link and keeping the original
// root. Re-index the tie by physical arclength, not by sample number.
function trim(h,m,at,nx,ny,nz){
 const p=h.points,b=m*L,old=h.len[m],pin=h.pin[m]
 // Never compound ceil() rounding across many small cuts. Otherwise the
 // protected prefix would grow by nearly one link on each new placement.
 let locked=0
 if(pin){
  const arcs=h.cutTieArc??(h.cutTieArc=new Float64Array(h.count))
  locked=arcs[m]||(arcs[m]=pin*old)
 }
 for(let i=0;i<L;i++)src[i]=p[b+i]
 const point=floor(at)*3,t=at-floor(at)
 const X=src[point]+t*(src[point+3]-src[point])
 const Y=src[point+1]+t*(src[point+4]-src[point+1])
 const Z=src[point+2]+t*(src[point+5]-src[point+2])
 let len=old*at/last
 for(let pass=0;pass<4;pass++){
  const scale=len/old
  for(let k=1;k<=last;k++){
   const u=k*scale,j=floor(u),d=u-j,q=3*j,i=b+3*k
   p[i]=src[q]+(src[q+3]-src[q])*d
   p[i+1]=src[q+1]+(src[q+4]-src[q+1])*d
   p[i+2]=src[q+2]+(src[q+5]-src[q+2])*d
   solveStep(p,i,len)
  }
  if(pass===3)break
  // Re-spacing bends with equal links can overshoot a cut by a fraction
  // of a millimetre. Correct along the distal tangent from the ORIGINAL
  // prefix, never by progressively resampling a newly clipped strand.
  const i=b+L-3
  const a=(p[i]-p[i-3])/len,d=(p[i+1]-p[i-2])/len,c=(p[i+2]-p[i-1])/len
  const incidence=nx*a+ny*d+nz*c
  const error=abs(incidence)>.32?
   ((p[i]-X)*nx+(p[i+1]-Y)*ny+(p[i+2]-Z)*nz)/incidence:
   (p[i]-X)*a+(p[i+1]-Y)*d+(p[i+2]-Z)*c
  if(error<.015||len*last-error<locked+1)break
  len-=error/last
 }
 h.len[m]=len
 if(pin)h.pin[m]=min(last,ceil(locked/len-1e-8))
}

// The radius selects a local aperture, not a length to remove. A lateral
// sweep cuts across a plane through the blade, tilted along the stroke.
// On a vertical pass use the nearest point of the shaft instead.
function clip(h,stroke,start,end){
 const [x,y,z,dx,dy,dz,R,mask]=stroke
 const p=h.points,rr=R*R,side2=dx*dx+dz*dz
 const horizontal=dy*dy<=.003*side2
 const planeCut=horizontal||side2>dy*dy*.62
 const inv=horizontal?0:1/sqrt(side2*(side2+dy*dy)||1)
 const nx=-dx*dy*inv,ny=horizontal?1:side2*inv,nz=-dz*dy*inv
 let touched=0
 for(let m=start;m<end;m++){
  if(!(mask>>h.group[m]&1))continue
  const b=m*L,pin=h.pin[m],len=h.len[m]
  const search=R+len,range=search*search
  let best=rr,at=0
  for(let k=pin;k<last;k++){
   const i=b+3*k,rx=x-p[i],ry=y-p[i+1],rz=z-p[i+2]
   if(rx*rx+ry*ry+rz*rz>range)continue
   const a=p[i+3]-p[i],d=p[i+4]-p[i+1],c=p[i+5]-p[i+2]
   if(planeCut){
    const dv=nx*a+ny*d+nz*c
    if(abs(dv)<1e-9)continue
    const f=(nx*rx+ny*ry+nz*rz)/dv
    if(f<0||f>1||sq(rx-f*a)+sq(ry-f*d)+sq(rz-f*c)>rr)continue
    at=k+f
    break
   }
   const w=clamp((rx*a+ry*d+rz*c)/max(1e-14,a*a+d*d+c*c))
   const r=sq(rx-w*a)+sq(ry-w*d)+sq(rz-w*c)
   if(r<best){best=r;at=k+w}
  }
  // A blade outside the end, touching the tie, or already over a cut
  // cannot shave the length repeatedly by numerical roundoff.
  if((at-pin)*len<1.6||(last-at)*len<.08)continue
  if(planeCut)trim(h,m,at,nx,ny,nz)
  else trim(h,m,at,0,0,0)
  touched++
 }
 return touched
}

// A compact tangent field around the brush, sampled by trilinear splatting.
// Store distance-weighted direction and total length; short wisps with many
// vertices must not overpower longer strands. An incoherent cell (crossing
// braids, opposed locks) contributes very little to alignment.
const W=8,plane=W*W
const field=new Float64Array(W*plane*4)
const kernel=new Float64Array(8),offs=[0,4,W*4,(W+1)*4,plane*4,(plane+1)*4,(plane+W)*4,(plane+W+1)*4]
function cell(x,y,z){
 const i=floor(x),j=floor(y),k=floor(z)
 x-=i;y-=j;z-=k
 const a=(1-x)*(1-y),b=x*(1-y),c=(1-x)*y,d=x*y
 kernel[0]=a*(1-z);kernel[1]=b*(1-z);kernel[2]=c*(1-z);kernel[3]=d*(1-z)
 kernel[4]=a*z;kernel[5]=b*z;kernel[6]=c*z;kernel[7]=d*z
 return 4*(i+j*W+k*plane)
}

function polish(h,stroke,start,end){
 const [x,y,z,sx,sy,sz,R,mask]=stroke
 // Older projects encoded the pointer displacement in these three slots.
 const power=sy===0&&sz===0&&sx>=0&&sx<=1?sx:.68
 if(!power)return 0
 const p=h.points,rr=R*R,inv=3/R
 const first=new Uint8Array(end-start),stop=new Uint8Array(end-start)
 field.fill(0)
 for(let m=start;m<end;m++){
  if(!(mask>>h.group[m]&1))continue
  const b=m*L,step=h.len[m]
  for(let k=h.pin[m]+1;k<K;k++){
   const i=b+3*k,a=p[i]-p[i-3],d=p[i+1]-p[i-2],c=p[i+2]-p[i-1]
   const u=p[i]-.5*a-x,v=p[i+1]-.5*d-y,w=p[i+2]-.5*c-z
   if(u*u+v*v+w*w>=rr)continue
   if(!first[m-start])first[m-start]=k
   stop[m-start]=k
   const base=cell(3.5+inv*u,3.5+inv*v,3.5+inv*w)
   for(let t=0;t<8;t++){
    const q=base+offs[t],weight=kernel[t]
    field[q]+=weight*a;field[q+1]+=weight*d
    field[q+2]+=weight*c;field[q+3]+=weight*step
   }
  }
 }
 let touched=0
 for(let m=start;m<end;m++){
  const from=first[m-start],to=stop[m-start]
  if(!from)continue
  const b=m*L,pin=h.pin[m],len=h.len[m]
  const span=min(13,max(2,Math.round(.73*R/len)))
  for(let j=0;j<L;j++)src[j]=p[b+j]
  let edited=false
  for(let k=from;k<K;k++){
   const j=k*3,i=b+j
   let a=src[j]-src[j-3],d=src[j+1]-src[j-2],c=src[j+2]-src[j-1]
   if(k<=to){
    const u=src[j]-.5*a-x,v=src[j+1]-.5*d-y,w=src[j+2]-.5*c-z
    const gain=power*ramp(1-(u*u+v*v+w*w)/rr)*ramp((k-pin)/3)
    if(gain>.001){
     const low=3*max(pin,k-1-span),high=3*min(last,k+span)
     let tx=src[high]-src[low],ty=src[high+1]-src[low+1],tz=src[high+2]-src[low+2]
     const chord=sqrt(tx*tx+ty*ty+tz*tz)
     if(chord>len*.35){
      tx/=chord;ty/=chord;tz/=chord
      const base=cell(3.5+inv*u,3.5+inv*v,3.5+inv*w)
      let X=0,Y=0,Z=0,mass=0
      for(let t=0;t<8;t++){
       const q=base+offs[t],weight=kernel[t]
       X+=weight*field[q];Y+=weight*field[q+1]
       Z+=weight*field[q+2];mass+=weight*field[q+3]
      }
      const norm=sqrt(X*X+Y*Y+Z*Z)
      if(norm>1e-6){
       const align=.58*ramp((norm/mass-.38)/.52)*ramp((tx*X+ty*Y+tz*Z)/norm)
       tx+=align*(X/norm-tx);ty+=align*(Y/norm-ty);tz+=align*(Z/norm-tz)
      }
      const da=gain*(tx*len-a),dd=gain*(ty*len-d),dc=gain*(tz*len-c)
      if(da*da+dd*dd+dc*dc>1e-9){
       a+=da;d+=dd;c+=dc;edited=true
      }
     }
    }
   }
   if(!edited)continue
   // Carry the remaining original tangents with the reoriented portion.
   // Clamping positions independently would restore the old kinks.
   p[i]=p[i-3]+a;p[i+1]=p[i-2]+d;p[i+2]=p[i-1]+c
   solveStep(p,i,len)
  }
  if(edited)touched++
 }
 return touched
}

export function styleStroke(h,stroke,start=0,end=h.count){
 if(stroke[8]===3)return clip(h,stroke,start,end)
 if(stroke[8]===1)return polish(h,stroke,start,end)
 return 0
}
