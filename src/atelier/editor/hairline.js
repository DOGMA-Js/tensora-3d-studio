// GNM V9 in mm, +Z toward the face. Piecewise-linear trace of the existing
// atlas boundary, mirrored on X. Only used as a distance field, never as a
// substitute for root positions. Evaluate on canonical anchors after redistribution.
const {abs,sin,cos,sqrt,min,max}=Math
function smooth(t){t=min(1,max(0,t));return t*t*(3-2*t)}
function hash(k){
 k=Math.imul(k^(k>>>16),0x7feb352d)
 k=Math.imul(k^(k>>>15),0x846ca68b)
 return ((k^(k>>>16))>>>0)/4294967296
}
// Density changes how many existing roots become short hairs. Length
// scales the local irregular cut profile without changing that selection.
export const fringeDefaults={
 edge:78,burn:78,ear:44,nape:54,
 edgeLength:100,burnLength:100,earLength:70,napeLength:60,napeBand:1
}
export const fringeKeys=Object.keys(fringeDefaults)
// A 4.2 project used two linked densities and no cut scaling.
// Fields missing in older versions must not inherit the new style.
export function readFringe(src){
 const edge=src.edge??0,nape=src.nape??0
 return {edge,burn:src.burn??edge,ear:src.ear??nape,nape,
  edgeLength:src.edgeLength??100,burnLength:src.burnLength??100,
  earLength:src.earLength??100,napeLength:src.napeLength??100,napeBand:src.napeBand??0}
}
const rim=[
 [0,361.7,112],[16,362.2,111],[30,362,107],[41,361,100],[51,357,91],
 [59,352.5,82],[62,349,79],[65,336,77],[66.6,325,72],[71,312,55],
 [72,304,50],[72,293,49],[71,275,48.5],[71,269.5,43],[72,273,39],
 [75,294,35.5],[76,301,31],[77,304,23],[77,304,16]
]
function trace(rim){
 const segments=[]
 for(let i=1,u=0;i<rim.length;i++){
  const [x,y,z]=rim[i-1],p=rim[i],a=p[0]-x,b=p[1]-y,c=p[2]-z,L=Math.hypot(a,b,c)
  segments.push([x,y,z,a/L,b/L,c/L,L,u]);u+=L
 }
 return segments
}
function nearest(segments,X,y,z){
 let best=900,u=0
 for(let j=0;j<segments.length;j++){
  const p=segments[j],a=X-p[0],b=y-p[1],c=z-p[2]
  const k=min(p[6],max(0,a*p[3]+b*p[4]+c*p[5]))
  const d=(a-k*p[3])**2+(b-k*p[4])**2+(c-k*p[5])**2
  if(d<best){best=d;u=p[7]+k}
 }
 return {best,u}
}
const segments=trace(rim)
export function perimeter(x,y,z,id,h,part){
 if(!(h.edge||h.burn)||y<218||z< -18||y>390||abs(x)<43&&y<337)return null
 const X=abs(x),side=x<0?-1:1
 const {best,u}=nearest(segments,X,y,z)
 // Change the width and separation of pulled-back hair immediately
 // above and behind the ear too. Do not seed wisps on the ear itself.
 const nape=smooth((X-48)/16)*smooth((26-z)/22)*smooth((z+17)/21)*smooth((337-y)/37)
 if(best>=900&&!nape)return null
 // Classify on the canonical atlas, before varying density or length.
 const zone=u<71?1:2
 const amount=zone===1?h.edge:h.burn
 if(!amount)return null
 const dist=sqrt(best),s=amount/100
 // Long irregular scallops plus smaller, asynchronous tufts. Keep left and
 // right independent, and the result stable when changing preview density.
 const t=side*u
 const wave=sin(.223*t+.46*sin(.37*t))*.54+sin(.54*t+1.1)*.27+sin(.083*t)*.48
 const temple=smooth((u-59)/47),burn=smooth((322-y)/44)
 const arc=1-smooth((u-173)/29)
 const depth=12.6+2.8*temple+3.4*wave
 const weight=(1-smooth((dist-.8)/depth))*arc
 const veil=max(nape,.98*(1-smooth((dist-3.5)/(depth+5+temple*6))))
 if(veil<=0&&weight<=0)return null
 const strength=min(1,s*1.22)*veil
 const seed=id^0x2374bda
 const a=hash(seed+37),b=hash(seed+691),c=hash(seed+909),q=hash(seed+1223)
 const short=hash(seed+1847)<weight*s*(.69+.24*temple+.16*wave)
 // Vellus-like short hairs coexist with occasional longer, gently curved
 // ones. The diameter depends partly on length, never on the preview LOD.
 const L=5.2+2.7*temple+burn*2.6+(10+13*temple+7*burn)*a*a+5.9*q+wave*2.4
 const diameter=short?(.235+.28*b+.105*a+.045*temple):
      1-strength*(.10+.33*b)
 const turn=(x-part+sin(t*.3)*5.5+12*(q-.5)+6)<0?-1:1
 return {zone,short,L:L*((zone===1?h.edgeLength:h.burnLength)/100),diameter,strength,temple,burn,turn,wave,a,b,c,q}
}

// Bend the fringe along the surface. At the temples a small fore-aft
// S-bend leads into a free tip. The caller resamples by arclength and
// applies the length-preserving head projection, gravity and contacts.
export function layWisp(add,x,y,z,r){
 if(r.rear)return layRearWisp(add,x,y,z,r)
 const {L,temple:T,burn,turn,wave,a,b,c,q}=r
 const fore=1-T
 const drift=.69+.35*a+.49*wave+.43*(c-.5)
 const curl=.36+.77*q+.31*wave
 const d=.15+.5*b+.19*wave
 const sign=x<0?-1:1
 const sideX=sign*(.045+.09*q)
 const lead=1.04+.22*q
 for(let j=1;j<=28;j++){
  const v=j/23,u=v*L,arch=sin(v*2.42),hook=sin(v*4.2)
  const lateral=turn*drift*(.66+.52*v)
  const dx=fore*lateral+T*(sideX-.026*v)
  const dy=-fore*(d+.29-.66*v*curl)-T*(.68+.3*v+.18*a)
  const dz=fore*(.36-.34*v-.86*abs(x)/70*drift)+T*(.44-.18*burn+.44*wave-1.08*v*curl)
  const lift=(.55+1.25*b)*arch
  add(x+lead*u*dx+sign*(lift+.6*hook)*T,
      y+lead*u*dy-fore*(1.7+.95*wave)*arch,
      z+lead*u*dz+lift*fore+T*(.86+.82*c)*hook)
 }
}

// Posterior atlas boundary from the nuchal midpoint up around each helix.
// The long straight run is in the actual root atlas. Modulate both the
// width of its transition and the cut lengths along the signed arc.
const posterior=trace([
 [0,222,-39],[10,222,-38.5],[19,222,-35.3],[27,222,-31.3],[34,222,-25.5],
 [39,222,-19.8],[45,222,-11],[50,222,-3.2],[54.2,229.6,.7],[57.1,234.9,4.5],
 [60.2,241.2,7.8],[63,249,8],[66,256,8],[71,263,11],[72,270,7],
 [73,281,3],[74,287,4],[75,294,6],[76,299,10],[76.6,303,15]
])
export function rearEdge(x,y,z,id,h){
 const X=abs(x)
 if(!(h.nape||h.ear)||y>311||z>18||X<38&&y>251)return null
 const {best,u}=nearest(posterior,X,y,z)
 const zone=u>75?3:4
 const amount=zone===3?h.ear:h.nape
 if(!amount)return null
 const lower=zone===4&&h.napeBand
 const dist=sqrt(best),side=x<0?-1:1,t=side*u,ear=smooth((u-60)/30)
 const wave=.55*sin(.135*t+.7)+.35*sin(.32*t+.4*cos(.18*t))+.21*sin(.73*t)
 const width=20.5-4*ear+4.6*wave
 const fade=smooth((311-y)/15)*smooth((18-z)/6)
 const veil=fade*(1-smooth((dist-5)/(width+5)))
 if(!veil)return null
 // Keep the roots feathered when shortening and thinning the underlayer.
 // Narrow mode releases only the low central edge, with no abrupt cutoff
 // at the corners or second row of hairs growing out onto the neck.
 const band=lower?(1-smooth((X-39)/13))*(1-smooth((dist-4)/9))*smooth((236-y)/9):1
 const s=amount*.01,strength=lower?min(1,1.38*sqrt(s)*veil):min(1,1.155*s*veil)
 const seed=id^0x51c8145
 const a=hash(seed+41),b=hash(seed+379),c=hash(seed+571),q=hash(seed+859)
 const chance=fade*(1-smooth((dist-1.9)/width))*(.74+.18*wave+.14*ear)
 const short=hash(seed+1193)<s*chance*band
 // Most near-edge roots comb upward into the main hair. Release a
 // few through this layer, with longer tips coming from farther in.
 const tucked=hash(seed+1297)<.57-.45*smooth(dist/14)-.10*ear-.12*wave
 const L=tucked?18+17*a+6*q:6+q*5.5+(14+8*ear)*a*a+ear*3.4+3.4*wave+.69*dist+10*a**5
 const diameter=short?.21+.25*b+.1*a+(tucked?.15:0):1-strength*(.13+.30*b)
 return {zone,tucked,rear:zone===3?1:2,short,L:L*((zone===3?h.earLength:h.napeLength)/100),diameter,strength,side,ear,t,wave,a,b,c,q}
}

// Lean down the neck with a common sweep per small lock. Behind the ear
// the tangent turns backwards and follows the narrowing side of the head.
function layRearWisp(add,x,y,z,r){
 const {L,side,ear,t,wave,a,b,c,q}=r
 const R=max(1,Math.hypot(x,z-13)),nx=x/R,nz=(z-13)/R
 const sweep=.48*sin(.153*t+.6)+.25*sin(.39*t)+.49*(c-.5)
 const hook=.51*cos(.21*t)+.65*(b-.5)+.32*ear*side
 if(r.tucked){
  const drift=sweep*.5-side*(.17+.63*ear)
  for(let j=1;j<=28;j++){
   const v=j/23,u=v*L
   const along=u*(drift+.75*hook*(v-.53))+(1.5*wave-side)*sin(v*3.8)
   const lift=(1.1+1.2*c)*sin(2.6*v)+u*(.29+.13*ear)
   add(x-nz*along+nx*lift,y+u*(.79+.29*v+.19*b),z+nx*along+nz*lift)
  }
  return
 }
 const corner=smooth((abs(t)-37)/32)
 const lean=sweep*(1-.65*corner)+side*(.44*corner-.045)
 for(let j=1;j<=28;j++){
  const v=j/23,u=v*L
  const along=u*(lean*(1.36-.69*v)+hook*(v-.49)-corner*side*(1.12*v*v-.08*v))+.81*wave*sin(v*4.5)
  const lift=(.6+1.85*q)*sin(2.78*v)+u*(.025+.055*a-ear*.26-.10*corner)
  add(x-nz*along+nx*lift,y-u*(.85+.24*v+.11*b),z+nx*along+nz*lift)
 }
}
