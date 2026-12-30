// Static, length-preserving strand contacts, in millimetres. The broad phase
// indexes where each free edge crosses a plane perpendicular to its largest
// tangent component. A crossed plane and two lateral voxel indices form the
// hash. Staggered cells and a bounded chain keep dense ponytails tractable.
// This is a local groom relaxer, not continuous collision detection.
import {solveStep} from './surface.js'

const K=65,L=3*K
const {abs,min,max,floor,sqrt,imul}=Math
const unit=t=>min(1,max(0,t))

function hash(u,v,w,axis) {
  const h=imul(u,73856093)^imul(v,19349663)^imul(w,83492791)^imul(axis,67867967)
  return h^(h>>>16)
}


function push(p,first,pin,m,i,t,dx,dy,dz){
 const r=m*L,mark=pin[m]
 const k=((i-r)/3)|0
 first[m]=min(first[m],max(k-2,mark+1))
 if(k>mark+2){
  const w=.19*(1-t)
  p[i-6]+=dx*w;p[i-5]+=dy*w;p[i-4]+=dz*w
 }
 if(k>mark+1){
  const w=.56-.24*t
  p[i-3]+=dx*w;p[i-2]+=dy*w;p[i-1]+=dz*w
 }
 const w=.32+.24*t
 p[i]+=dx*w;p[i+1]+=dy*w;p[i+2]+=dz*w
 if(k<K-1){
  const w=.19*t
  p[i+3]+=dx*w;p[i+4]+=dy*w;p[i+5]+=dz*w
 }
}

function separate(h,s,audit,offset=0) {
 const {points:p,pin,count:n,len,radius}=h
 const pressure=unit((s.contact??65)/100)
 let tested=0,contacts=0,penetration=0,changed=0,overlap=0
 if((!audit&&!pressure)||n<2)return {tested,contacts,penetration,changed,overlap}
 // One displayed strand represents several fibres in reduced-density mode.
 // Maintain approximately the same cross-sectional packing fraction.
 const cover=min(6,sqrt(128577/n))
 const diameter=(1+pressure*.33)*cover
 const invCell=1/(.086*diameter*2.05)
 const slots=1<<min(22,max(11,Math.ceil(Math.log2(n*32))))
 const head=new Int32Array(slots),next=new Int32Array(n*K)
 const first=new Uint8Array(n)
 first.fill(K)
 const plane=.21+offset,gridA=.06+offset,gridB=.73-offset
 const invStep=1/6.5
 for(let m=0;m<n;m++){
  const root=m*L,start=root+3*pin[m],limit=root+L
  const ra=radius[m]
  for(let i=start+3;i<limit;i+=3){
   let x=p[i-3],y=p[i-2],z=p[i-1],a=p[i]-x,b=p[i+1]-y,c=p[i+2]-z
   const ax=abs(a),ay=abs(b),az=abs(c)
   const dir=ay>=ax&&ay>=az?1:ax>=az?0:2
   const base=dir===1?y:dir===0?x:z,delta=dir===1?b:dir===0?a:c
   const q=base*invStep+plane
   const layer=floor(q)
   const to=floor(q+delta*invStep)
   if(layer===to)continue
   const planeID=max(layer,to)
   const t=unit((planeID-q)/(delta*invStep))
   const u=dir===0?y+b*t:x+a*t, v=dir===2?y+b*t:z+c*t
   const slot=hash(floor(u*invCell+planeID*.618+gridA),floor(v*invCell+planeID*.333+gridB),planeID,dir)&(slots-1)
   const knot=(i/3)|0
   let other=head[slot],budget=6
   next[knot]=other;head[slot]=knot
   while(other&&budget--){
    const j=3*other,neighbor=(other/K)|0
    other=next[other]
    if(neighbor===m)continue
    if(abs(x-p[j-3])>20||abs(y-p[j-2])>20||abs(z-p[j-1])>20)continue
    const d=p[j]-p[j-3],e=p[j+1]-p[j-2],f=p[j+2]-p[j-1]
    const rx=x-p[j-3],ry=y-p[j-2],rz=z-p[j-1]
    // Closest pair on two finite line segments (clamped two-variable solve).
    const A=a*a+b*b+c*c,B=a*d+b*e+c*f,C=d*d+e*e+f*f
    if(A<1e-10||C<1e-10)continue
    const D=a*rx+b*ry+c*rz,E=d*rx+e*ry+f*rz
    const det=A*C-B*B
    let ta=det>1e-8*A*C?unit((B*E-C*D)/det):t,tb=(B*ta+E)/C
    if(tb<0){tb=0;ta=unit(-D/A)}
    else if(tb>1){tb=1;ta=unit((B-D)/A)}
    let dx=rx+ta*a-tb*d,dy=ry+ta*b-tb*e,dz=rz+ta*c-tb*f
    const gap=(ra+radius[neighbor])*diameter,dist2=dx*dx+dy*dy+dz*dz
    tested++
    if(dist2>=gap*gap)continue
    const dist=sqrt(dist2)
    contacts++;penetration+=gap-dist
    if(audit){if(dist<(ra+radius[neighbor])*cover)overlap++;continue}
    // Exact coincidence: use the common normal. For parallel segments use
    // a stable perpendicular direction instead of a zero separation vector.
    let norm=dist
    if(dist<1e-6){
     dx=b*f-c*e;dy=c*d-a*f;dz=a*e-b*d
     norm=sqrt(dx*dx+dy*dy+dz*dz)
     if(norm<1e-6){
      if(abs(a)<abs(b)){dx=0;dy=c;dz=-b}
      else {dx=-c;dy=0;dz=a}
      norm=sqrt(dx*dx+dy*dy+dz*dz)
     }
    }
    if(norm<1e-8)continue
    const weight=(gap-dist)*(.38+.56*pressure)/norm
    dx*=weight;dy*=weight;dz*=weight
    // Smooth local shape functions spread a contact over just a few
    // adjoining vertices. No mass is assigned to roots or tied vertices.
    push(p,first,pin,m,i,ta,dx,dy,dz)
    push(p,first,pin,neighbor,j,tb,-dx,-dy,-dz)
    x=p[i-3];y=p[i-2];z=p[i-1];a=p[i]-x;b=p[i+1]-y;c=p[i+2]-z
   }
  }
 }
 if(!audit)for(let m=0;m<n;m++){
  if(first[m]===K)continue
  changed++
  for(let i=m*L+3*first[m],end=(m+1)*L;i<end;i+=3)solveStep(p,i,len[m])
 }
 return audit?{tested,contacts,penetration,changed,cover,overlap}:{tested,contacts,penetration,changed,cover}
}

// Resolve after all generated chunks and after brush replay. Deterministic
// ordering matters because the constraint solve updates both strands in place.
export function resolveContacts(h,s){
 const one=separate(h,s,false)
 if(!one.contacts)return one
 // A staggered second pass catches pairs in neighbouring hash cells.
 const two=separate(h,s,false,.58)
 return {tested:one.tested+two.tested,contacts:one.contacts+two.contacts,
  penetration:one.penetration+two.penetration,cover:one.cover,changed:two.changed}
}
// Audit a fixed sampling grid; counts edge pairs, not unique strand pairs.
// Pass a non-zero offset (e.g. .43) for a held-out grid. "overlap" counts
// pairs closer than their combined representative radii before the padding.
export function contactAudit(h,s,offset=0){return separate(h,s,true,offset)}
