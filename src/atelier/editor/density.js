// Dot V9 reference scalp in millimetres. Always pass the raw atlas as base.
// every interpolated position, including its barycentrics, is a convex
// combination of two real follicles on the same GNM triangle.
const {floor,min,max,abs,sqrt,round,imul}=Math
function ease(v){v=min(1,max(0,v));return v*v*(3-2*v)}
function random(v){
 v=imul(v^(v>>>16),0x7feb352d);v=imul(v^(v>>>15),0x846ca68b)
 return ((v^(v>>>16))>>>0)/4294967296
}
// Optional binding contains the alternative GLB anchors in the fixed
// similarity transform of the original atlas. Do not fit the head a second time.
export function redistribute(base,amount=70,binding=null){
 const strength=min(1,max(0,amount/100))
 if(binding&&binding.length!==base.roots.length)throw Error('모근 바인딩 크기가 맞지 않습니다.')
 if(!strength)return binding?{...base,original:base.roots,roots:binding}:base
 const adjusted=binding?binding.slice():null
 const {roots:r,id,faces,group}=base,n=id.length
 const out={...base}
 for(const name of ['roots','bary','faces','normal','group','flow','radius'])out[name]=base[name].slice()
 const finish=()=>binding?{...out,original:out.roots,roots:adjusted}:out
 const starts=new Int32Array(65537),cdf=new Float64Array(n),donors=new Uint32Array(n)
 let mass=0,available=0
 for(let i=0;i<n;i++){
  starts[faces[i]+1]++
  const x=abs(r[i*3]),y=r[i*3+1],z=r[i*3+2]
  const crown=ease((y-382)/18)
  const part=(1-ease((x-13)/16))*ease((z+14)/38)*ease((y-347)/15)
  const fringe=(1-ease((x-43)/21))*ease((z-65)/25)*ease((y-340)/17)
  const w=.53*crown+1.42*part+.96*fringe
  cdf[i]=mass+=w
  // Protect the target zone and thin the temples less. Take roots
  // from covered mid-back and lower side layers, tapering at the nape.
  if(w>0)continue
  const supply=(1-ease((y-346)/36))*(1-ease((z-5)/65)*.82)*(.60+.4*ease((y-230)/42))
  if(random(id[i]^0x16d3a8f1)<.445*strength*supply)donors[available++]=i
 }
 if(!mass||!available)return finish()
 for(let i=1;i<starts.length;i++)starts[i]+=starts[i-1]
 const heads=starts.slice(),indices=new Uint32Array(n)
 for(let i=0;i<n;i++)indices[heads[faces[i]]++]=i

 // A sparse grid covers both pre-existing and inserted roots across
 // triangle boundaries. Check all cells intersecting the clearance ball.
 const buckets=new Uint32Array(1<<19),next=new Uint32Array(n)
 const p=out.roots
 const hash=(x,y,z)=>(imul(x,73856093)^imul(y,19349663)^imul(z,83492791))&524287
 function insert(i){
  const k=i*3,cell=hash(floor(p[k]),floor(p[k+1]),floor(p[k+2]))
  next[i]=buckets[cell];buckets[cell]=i+1
 }
 // Donors are strictly outside the target area. Excluding them also
 // prevents inserting a root ID a second time into the linked lists.
 const moved=new Uint8Array(n)
 for(let i=0;i<available;i++)moved[donors[i]]=1
 for(let i=0;i<n;i++)if(!moved[i])insert(i)
 function clear(x,y,z,rad){
  for(let a=floor(x-rad);a<=x+rad;a++)
   for(let b=floor(y-rad);b<=y+rad;b++)
    for(let c=floor(z-rad);c<=z+rad;c++)
     for(let t=buckets[hash(a,b,c)];t;t=next[t-1]){
      const j=(t-1)*3,dx=x-p[j],dy=y-p[j+1],dz=z-p[j+2]
      if(dx*dx+dy*dy+dz*dz<rad*rad)return false
     }
  return true
 }
 for(let k=0;k<available;k++){
  const donor=donors[k],seed=id[donor]^0x589965cd
  let accepted=false
  for(let pick=0;pick<7&&!accepted;pick++){
   const t=random(seed+pick*431)*mass
   let u=0,h=n
   while(u<h){const m=(u+h)>>>1;if(t<cdf[m])h=m;else u=m+1}
   const f=faces[u],start=starts[f],size=starts[f+1]-start
   if(size<2)continue
   const pos=u*3,x=r[pos],y=r[pos+1],z=r[pos+2]
   const ix=floor(size*random(seed+pick*17+47))
   for(let j=0;j<min(7,size);j++){
    const v=indices[start+(ix+j)%size]
    if(v===u)continue
    const q=v*3,dx=r[q]-x,dy=r[q+1]-y,dz=r[q+2]-z
    const d=sqrt(dx*dx+dy*dy+dz*dz)
    const a=min(.50,(.304+.078*random(seed+pick*55+j+593))/d)
    const X=x+dx*a,Y=y+dy*a,Z=z+dz*a
    if(!clear(X,Y,Z,pick===0?.325:pick<3?.292:.266))continue
    out.faces[donor]=f;out.group[donor]=group[u]
    for(let l=0;l<3;l++){
     const s=pos+l,e=q+l,b=3*donor+l
     p[b]=r[s]+(r[e]-r[s])*a
     if(adjusted)adjusted[b]=binding[s]+(binding[e]-binding[s])*a
     out.bary[b]=base.bary[s]+(base.bary[e]-base.bary[s])*a
     out.normal[b]=round(base.normal[s]+(base.normal[e]-base.normal[s])*a)
    }
    // Follow the local guide. Opposite sides of a part must not have
    // their directions averaged together. Preserve individual fibre gauge.
    out.flow.set(base.flow.subarray(39*u,39*u+39),39*donor)
    insert(donor);accepted=true;break
   }
  }
  if(!accepted)insert(donor)
 }
 return finish()
}
