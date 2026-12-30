// Bundles run from an uninterrupted scalp through shared S-turns into
// tapered locks. Units in mm, +Z forward. The two lengths have different
// face panels, mid-wave periods and terminal turns.
import {profile} from './profiles.js'
const {abs,max,min,PI,atan2,sin,cos,round}=Math
const ease=t=>(t=min(1,max(0,t)),t*t*(3-2*t)),mix=(a,b,t)=>a+(b-a)*t
const atlas={}
for(const i of [14,16]){
 const long=i===16,heights=[]
 for(let k=0;k<=500;k++)heights.push(profile(i,k/(long?459:292)))
 atlas[i]=heights
}
export function waveGroom(i,add,cubic,x,y,z,s,phase,cl,frizz){
 const long=i===16,atlasRow=atlas[i]
 const emergence=ease((y-298)/101),upper=ease((y-340)/60),front=ease((z-36)/58)
 const part=s.part*ease((z+20)/53)*.52+.54*sin(z*.12)+.87*sin(phase)
 const side=x>part?1:-1,dx=abs(x-part)
 const alpha=atan2(dx*1.13,z-16),inner=1-ease((alpha-.14)/.70)
 const fore=front*(1-ease((dx-10)/58)),back=ease((alpha-1.87)/1.12)
 const spread=.54*(1-ease(alpha/1.90))
 const strand=1.13*sin(phase)+.49*cos(phase*3)
 const theta=alpha+spread+.024*strand
 // Clustering is continuous across the nape. The centre guide is shared.
 const index=(PI-theta)*side*4.73
 const g=round(index),off=index-g
 const core=1-4*off*off
 const layer=ease((y-243)/155)
 const lobe=cos(2.61*g+.17),lock=sin(3.82*g+.8),sub=sin(12.57*off+1.2*g)
 const texture=.86*sub+.28*strand+.37*sin(cl)
 const fly=frizz*(.55+.42*cos(phase*3.1))
 const lift=s.volume-11
 const A=theta-.012*side*sin(6.283*off)
 const width=82+16*layer+lift*.63+core*3+sin(3.82*index+.8)*2+texture
 const depth=94+16*layer+lift*.6+cos(2.61*index+.17)*3+core*3+texture
 const Y=min(y-19,332+inner*6)
 const X=side*(sin(A)*width-inner*((long?10:15)+3*cos(2.61*index+.17)))+strand*.83
 const Z=20+cos(A)*depth+inner*(13+3*sin(3.82*index+.8))+strand
 const crown=upper**1.5*(22+3*core+2.5*lobe+texture+lift*.85)+fore*(21+5*core+3*lock)*(1-.83*upper)
 const crest=y+crown-12*(1-emergence)
 const lean=side*(1+1*inner)*upper
 const forward=fore*(16+4*cos(2.61*index+.17))+sin(phase)*2
 const run=X-x,along=Z-z,tilt=1-emergence
 const sweep=upper*inner*(long?6:4)
 // The high front panel rolls outwards instead of running straight down.
 cubic(x-lean+.06*run,y+.96*crown-5*tilt,z+.08*along+forward*.41,
      x+.21*run-lean,crest+5-5*tilt,z+.19*along+forward,
      x+.39*run-side*sweep,crest-7,z+.43*along+forward,12)
 cubic(x+.77*run-side*sweep*.5,crest-23,z+.77*along+forward,
      X+.018*run,Y+.40*(crest-Y),Z+.04*along+forward*.31,X,Y,Z,15)
 const length=long?56:36
 const wave=s.wave/(long?30:22)
 const u=min(1,max(0,(theta-.50)/(PI-.50)))
 const flow=.56*sin(13*u+1.03*side)+.57*cos(27*u-.53*side)+.37*sin(9*layer+1.6*u)
 const edge=sin(2*PI*u+side)
 // A continuous root coordinate keeps adjacent locks close in profile.
 // Stagger the outer hem slightly, compensating for the extra distance
 // travelled by front locks as they curve around the shoulders.
 const end=long
    ? -23+3*flow+3.7*sin(41*u)+.65*sub+.74*strand+1.3*edge+4*(1-core)+fly+21*(1-ease(u/.36))+3*sin(5*layer)
    : 142+lobe*4+lock*3+1.1*sub+strand*1.11+(1-core)*3+inner*4+2*(1-layer)+fly
 const steps=max(18,Math.ceil((Y-end)/5.2))
 const innerLock=ease((abs(g)-8)/4)

 const outerLayer=ease((y-292)/85)
 const hairline=(1-ease((theta-.67)/.91))
 const lining=1-outerLayer
 for(let j=1;j<=steps;j++){
  const t=j/steps,h=mix(Y,end,t),fade=ease((Y-h)/74)
  const descent=ease((312-h)/(long?200:145))
  const finish=ease((h-end)/(long?94:62))
  const gather=1-finish
  const m=.04+.04*descent+(.81-.26*lining)*gather
  const faceTurn=ease((342-h)/119)
  const arc=PI-(g+off*(1-m))/4.73*side
  const fall=ease((279-h)/(long?117:115))
  const angular=arc+faceTurn*((.60-.52*fall)*(1-ease((arc-.52)/1.26))+.015*sin(2*arc-3.6))
  const ax=sin(angular),az=cos(angular)
  const [sil,deep]=atlasRow[min(500,max(0,round(437-h)))]
  const radius=(long?151:121)*sil
  const shrink=gather*(long?15:10)
  const scale=mix(1,.12+.13*lining,gather)
  const slab=(layer-.5)*23*scale+(4*core+2*sub)*scale+3*lobe+texture*scale
  const extra=long?ease((272-h)/126):.28*ease((248-h)/94)
  const drop=long?ease((140-h)/142):ease((255-h)/92)
  const r=99+(radius-94)*.29+extra*(long?16:3)+slab
  const b=106+(deep*110-106)*.22+extra*9+slab-8*drop
  const freq=long?.039:.055
  const turn=(305-h)*freq+.38*lock-.11*core*scale+.095*sub*scale+.64*(layer-.5)*scale+.5*sin(arc*5)+(.32+.31*lobe)*gather
    +1.07*cos(arc*.98)+.45*side*sin(arc)
  const cusp=sin(turn)*.81+.19*sin(.6+turn*1.39)
  const shoulder=ease((290-h)/77)
  const twist=turn+.6+1.09*lobe
  const depthWave=(long?12:9)*wave*cos(twist)*fade
  const sway=(long?26:16)*wave*cusp
  const outer=innerLock*(long?6:5)*shoulder
  // Separate turns in the outer locks and the lower, shaded layer.
  let px=side*(ax*r+outer+(side*(1-ease((ax-.28)/.52))+ease((ax-.28)/.52))*(sway+.12*depthWave)*(.52+.48*ax)+
    (5*lock+3.5*sub*scale)*drop+hairline*ease((323-h)/55)*9-3*gather*ax)
  let pz=18+az*b+depthWave+(8*lobe+2.1*texture*scale)*drop

  pz+=hairline*(12+3*lock)*ease((318-h)/67)-7*extra+hairline*19*sin(PI*faceTurn)
  // Front panel rolls out at cheek level and falls inside the lateral
  // silhouette. The opposite face of the curtain stays behind the neck.
  const panel=hairline*fall
  px=mix(px,side*((long?84:78)+((arc-.86)*68)+sway*.87+slab*.72),panel)
  pz=mix(pz,(long?97:78)+depthWave*.73+7*lock+slab*.55,panel)
  const strip=1-ease((PI-arc)/.91)
  px=mix(px,(PI-arc)*side*(long?111:97)+sway*.62,strip)
  pz-=strip*6
  const mid=ease((arc-1.15)/.66)*(1-ease((arc-1.81)/.48))
  // A shallow under-layer bridges the shoulder in side view.
  pz=mix(pz,(1.64-arc)*108-7+7*cos(turn),mid*(.39+.51*lining)*fall)
  px+=side*mid*(long?7:3)*fall
  // Stay outside the open shoulders. Use a continuous superelliptic
  // section so adjacent locks don't flip to opposite sides at the rim.
  const bridge=ease((209-h)/102)*ease((h+169)/199)
  const nz=abs(pz+6)/91,nx=abs(px)/133
  const r0=(nz**3+nx**3)**(1/3)
  const boost=bridge*max(0,1.04/max(.42,r0)-1)
  px*=1+boost;pz=(pz+6)*(1+boost)-6
  const flick=(long?26:16)*(1-cos(PI*gather))*.5
  const D=sin(g*3.8+.6)
  px+=side*(flick*(D*.45+(long?.05:.38))*ax-shrink*ax*.14)+fly*sin(phase+turn)*scale
  pz+=flick*(.21*lobe-.43*az)+fly*cos(phase+turn)*scale
  // Mermaid: transition from the face framing layers to a continuous
  // family of curves over the shoulders. Their small angular displacement
  // suggests locks while their shared S bends maintain side coverage.
  if(long){
   const blend=ease((281-h)/140)
   const finish=ease((84-h)/92)
   const flare=ease((204-h)/102)
   const rear=ease((u-.58)/.42)
   const soft=1-.83*finish
   const lockU=u+.0104*sin(6.283*index)*(.26+.74*finish)
   const ripple=((layer-.5)*20+6.47*flow+3*core+texture)*soft
   // Phase follows the hair line, higher in front, curling into a common S below.
   const at=(292-h)*.043+1.46*cos(4.8*u+side*.38)+.62*flow+.055*strand+.07*sub+.46*side+.25*edge
   const fromSide=(297-h)*.043+.15*side+.33*flow+.78*sin(4.5*u+.38*side)-.89
   const lateral=wave*(sin(at)*20.7+3*sin(1.44*at+1.2))
   const along=wave*(22*sin(fromSide)+2*sin(fromSide*1.87-.4))
   const radius=108+16*flare+15*(sil-.73)+ripple-6*finish
   const ak=PI*.5*(.40+1.60*lockU)
   let vx=side*(sin(ak)*radius+lateral*(1-rear*.68))
   const zDist=1-2*lockU
   let vz=-5-7*flare+(89-18*finish)*(.82*zDist+.18*sin(zDist*PI*.5))+along+ripple*zDist*.68
   const front=ease((.33-u)/.27)
   vx=mix(vx,side*(73+177*lockU+lateral+ripple*.75),front)
   const rearX=side*(1-lockU)*262+20*wave*sin((277-h)*.042+1.01+3.4*(1-lockU)*side+.42*flow)
   vx=mix(vx,rearX,rear)
   // Keep the clearances over the shoulders. Only roll the profile
   // inward after the constrained section has passed the shoulder.
   const nZ=abs(vz+6)/89,nX=abs(vx)/132
   const radius0=(nZ**3+nX**3)**(1/3)
   const push=bridge*(1-finish)*max(0,1.012/max(.42,radius0)-1)
   vx*=1+push;vz=(vz+6)*(1+push)-6
   vx+=side*(2*flare*sin(ak)-7*finish*front)+fly*sin(phase+turn)*soft
   const flick=ease((37-h)/62)
   vx+=side*flick*wave*(13*sin(11*u+1.3*flow+side)-4)*ease((1-u)/.16)
   vz+=27*wave*flick+finish*(-12+2*flow)+fly*cos(phase+turn)*soft
   px=mix(px,vx,blend*(.66+.26*finish))
   pz=mix(pz,vz,ease((339-h)/194))
  }
  add(mix(X,px,fade),h,mix(Z,pz,fade))
 }
 return length
}
