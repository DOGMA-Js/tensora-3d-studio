import {Vector3} from 'three'
// Two-millimetre posterior depth samples in the same scalp frame as the groom.
const W=161,H=370
export function lumiBack(mesh,transform){
 const M=transform.clone().multiply(mesh.matrixWorld),g=mesh.geometry,p=g.attributes.position,I=g.index
 const z=new Float32Array(W*H).fill(Infinity),v=new Vector3(),pos=new Float32Array(p.count*3)
 for(let i=0;i<p.count;i++){
  if(mesh.morphTargetInfluences?.some(x=>x!==0))mesh.getVertexPosition(i,v)
  else v.fromBufferAttribute(p,i)
  v.applyMatrix4(M);pos[3*i]=v.x*.5+80;pos[3*i+1]=-v.y*.5;pos[3*i+2]=v.z
 }
 for(let i=0;i<(I?I.count:p.count);i+=3){
  const a=3*(I?I.getX(i):i),b=3*(I?I.getX(i+1):i+1),c=3*(I?I.getX(i+2):i+2)
  const x=pos[a],y=pos[a+1],u=pos[b]-x,v=pos[b+1]-y,r=pos[c]-x,s=pos[c+1]-y,D=u*s-v*r
  if(Math.abs(D)<1e-6)continue
  const x1=Math.max(0,Math.ceil(x+Math.min(0,u,r))),x2=Math.min(W-1,Math.floor(x+Math.max(0,u,r)))
  const y1=Math.max(0,Math.ceil(y+Math.min(0,v,s))),y2=Math.min(H-1,Math.floor(y+Math.max(0,v,s)))
  for(let Y=y1;Y<=y2;Y++)for(let X=x1;X<=x2;X++){
   const j=((X-x)*s-(Y-y)*r)/D,k=((Y-y)*u-(X-x)*v)/D
   if(j<0||k<0||j+k>1)continue
   z[Y*W+X]=Math.min(z[Y*W+X],(1-j-k)*pos[a+2]+j*pos[b+2]+k*pos[c+2])
  }
 }
 return z
}
// Correct only tied lengths below the shoulders. Preserve all pinned points
// and integrate forward with the original segment length on each pass.
export function clearLumi(h){
 if(h.style!=='lumi'||!h.lumiBack)return
 const p=h.points,z=h.lumiBack
 for(let i=0;i<h.count;i++){
  if(!h.pin[i])continue
  const first=195*i+3*h.pin[i],end=195*(i+1)
  for(let pass=0;pass<3;pass++){
   let bump=0
   for(let j=first+3;j<end;j+=3){
    if(p[j+1]>-145)continue
    const x=Math.round(p[j]*.5)+80,y=Math.round(-p[j+1]*.5)
    if(x<=0||x>=W-1||y<=0||y>=H-1)continue
    const q=y*W+x
    bump=Math.max(bump,p[j+2]-Math.min(z[q],z[q-W],z[q+W],z[q-1],z[q+1]))
   }
   if(bump<.005)break
   for(let j=first+3;j<end;j+=3){
    const u=Math.min(1,Math.max(0,(-p[j+1]-20)/240))
    if(!u)continue
    const dx=p[j]-p[j-3],dy=p[j+1]-p[j-2],dz=p[j+2]-p[j-1]-(bump+4)*u*u*(3-2*u)
    const k=h.len[i]/(Math.hypot(dx,dy,dz)||1)
    p[j]=p[j-3]+dx*k;p[j+1]=p[j-2]+dy*k;p[j+2]=p[j-1]+dz*k
   }
  }
 }
}
