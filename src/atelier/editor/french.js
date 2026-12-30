// French bob. Lay the fringe and the chin-length sides on one continuous
// fan around a soft part. All distances are millimetres in Example C space.
import {profile} from './profiles.js'
const {min,max,sin,cos,abs,atan2}=Math
const ease=u=>(u=max(0,min(1,u)),u*u*(3-2*u))
// Use the measured width and depth of the turnaround just above ear level.
const [w,b,f]=profile(13,.52)
export function french(add,cubic,x,y,z,s,phase,cl,frizz){
 const cut=26,body=s.volume-10
 const rnd=sin(phase)+.39*cos(phase*3), fine=frizz*sin(phase*2)
 const upper=ease((y-320)/82),top=ease((y-358)/49)
 const seam=s.part*ease((z+24)/46)+1.5*rnd+sin(z*.17)
 const a=atan2(1.16*(x-seam),z-26),sd=a<0?-1:1,u=abs(a)
 const low=1-ease((y-253)/93)
 const lock=sin(11*a+.019*y)+.48*cos(19*a-.025*y)
 const texture=.93*rnd+1.4*lock+.65*sin(cl)+fine
 const depth=1-ease((z-35)/69)
 // Blend angular and lateral coordinates so the fringe follows the brow
 // instead of collecting at the centre. Stagger the seam into the temple.
 const fringe=u<.74+.16*rnd+.055*lock&&abs(x)<50+3*rnd
 if(fringe){
  const t=.65*(x-seam)/38+.35*a/.74
  const wing=ease((abs(t)-.46)/.62)
  const X=t*61+.34*seam+1.4*lock+.73*rnd+.85*sin(31*t+1.4*sin(11*t))
  const Y=321-7*wing+1.6*lock+1.1*rnd+.7*sin(.33*x)
  const Z=116+8*depth-19*wing+texture
  const rise=2+depth*8+(s.crest-11)*.6+texture
  cubic(x+sd*2,y+rise,z+10+5*depth,
        .36*x+.64*X,y+rise*.65-17*depth,Z+5,
        X+.8*texture,351+7*depth,Z+6,21)
  cubic(X+2*texture,335,Z+5,X+1,327,Z+3,X,Y,Z,12)
  return cut
 }
 // Distribute the curtain continuously around the head. Offset upper
 // layers from underlayers to cover the helix on both sides.
 const ray=max(.60,u)
 const sweep=sin((ray-.6)*1.24)
 const theta=ray+sweep*(.077*sin(.047*y+sd*.9)-.04*top)+.043*rnd+.007*lock
 const ax=sin(theta),az=cos(theta)
 const front=1-ease((theta-.72)/.76),back=ease((theta-1.62)/1.3)
 const r=85+14*upper-9*low+body*.69+texture
 const X=sd*ax*r*w,Z=21+az*(az>0?110*f+9*upper:79+33*upper*b)+texture
 const H=min(322,y-12)
 const lift=upper*(10+body*.32+(s.crown-13)*.55+texture)
 const dx=X-x,dz=Z-z,reach=top*.11+.21
 const billow=upper*(3.9*lock+2.5*sd-8*front)
 const rise=y+lift-3-6*upper*(1-top)-9*upper*front
 cubic(x+dx*.11,y+lift*.92-3*low,z+dz*.12+billow*.14,
       x+dx*reach,rise+2*top,z+dz*reach+billow*.9,
       x+.76*dx,rise-(rise-H)*.43,z+.76*dz+billow*.52,14)
 cubic(x+.92*dx,rise-(rise-H)*.65,z+.92*dz+billow*.28,
       X,H+(rise-H)*.22,Z,
       X,H,Z,12)
 // Raise the face-framing ends slightly ahead of the gravity solve.
 // The two cubics form a single C bend. Ease it out for short nape roots.
 const Y=min(H-4,205+2*back+7*front*front+4*upper+.85*rnd+.84*lock+fine)
 const span=H-Y,turn=ease(span/87)
 const wave=s.wave*.32*sin(6*a+1.5)
 const swell=turn*(6+wave+texture*.5+5*front)
 const edge=turn*(31+11*front-8*low+texture)
 const tx=X-sd*ax*edge,tz=Z+turn*(32*back-12*front+wave+5*turn)
 const mx=X+sd*ax*swell,mz=Z+turn*(5*back-36*front+texture-4*turn)
 const level=H-span*.54
 cubic(X,H-span*.24,Z-turn*17*front,mx,level+.17*span,mz,mx,level,mz,12)
 cubic(mx,level-.25*span,mz,tx+sd*ax*turn*19,Y-1,tz-turn*(30*front+18*back+7),
       tx,Y,tz,15)
 return cut
}
