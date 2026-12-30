// Short layered haircuts. Trim distance is frozen in the neutral frame,
// never measured from a brush-modified pose. Positive Z faces the mirror.
const {abs,sin,cos,atan2,sqrt,max,min}=Math
const ease=t=>(t=max(0,min(1,t)),t*t*(3-2*t))
export function cutLength(x,y,z,s,phase,cl){
 const a=abs(x),b=sin(phase*3)+.64*cos(phase)
 if(s.style==='bob'){
  // Graduated nape, a stronger perimeter in front of the ear.
  const level=195+22*ease((35-z)/90)-12*ease((z-38)/66)
  const path=y-level+48*ease((y-318)/76)+7*ease((z-69)/39)
  return min(s.length*10,max(24,path+(s.length-29)*7.1+4.2*b+sin(cl)*2.7))
 }
 const swept=s.style==='sweep',cap=ease((y-304)/85),front=ease((z-36)/60)
 const atEar=ease((a-52)/14)*ease((z+25)/50)*(1-ease((z-52)/34))*(1-ease((y-289)/50))
 const nape=ease((y-225)/130)
 const len=19+39*nape+cap*(swept?65:45)+front*(swept?54:27)-17*atEar
 return min(s.length*10,max(9,(len+4*b+3*sin(cl))*min(2.65,s.length/16)))
}
export function shortCut(add,cubic,x,y,z,s,phase,cl){
 const swept=s.style==='sweep',X=x-s.part,sd=X+sin(phase)*1.5>0?1:-1
 const front=ease((z-36)/48)*ease((y-326)/36),top=ease((y-312)/82),tuft=sin(cl)*.8+cos(phase)*.26
 const high=ease((y-342)/46),wide=ease((abs(X)-1)/61)
 const u=atan2(x-s.part*ease((z+12)/53),z-18),layer=sin(u*17+.017*y)*.8+tuft*.6
 const vol=s.volume*.48+top*s.crown*.46+2.4*layer+sin(phase)*.65
 const Q=front*(1-.56*wide)
 const wedge=swept?.80:.39
 const outward=(swept?.36:.26)*high
 const posterior=ease((abs(u)-.6)/1.76)
 const flow=front*(1-.42*wide)
 const theta=u+sd*(wedge*flow+outward*(1-posterior)+(.53+(swept?.33:.05))*(1-posterior)*(1-flow))+layer*.055
 const nx=sin(theta),nz=cos(theta)
 
 const height=top*(s.crown*.66+4)+Q*s.crest*(swept?.95:.57)+tuft*1.8
 const side=ease((abs(x)-54)/14)*ease((z+24)/49)*(1-ease((z-59)/28))
 const above=ease((y-297)/54)
 const S=82+vol-3*(1-top)
 let X1=nx*(S-5-5*posterior),Z1=21+nz*(96+vol-16*posterior)
 if(y<325&&z<79){
   // Short nape layers hug the occiput instead of ending in a rigid shelf.
   const L=1-ease((y-225)/104),ear=ease((z-14)/33),Z=z-21
   const bias=sin(phase)*1.8+layer*1.42
   const dx=-x*(.04+.14*L)+sd*(4.4+bias)
   const dz=-(.22+.23*ear)*(z+29)*.58*(1-ease((z-29)/18))+L*9+1.7*tuft+ear*3
   const drop=43+7*L+layer
   cubic(x+sd*3,y-8,z+dz*.43,x+dx*.7+sd*4,y-29,z+dz*.88-3,x+dx,y-drop,z+dz,16)
   for(let i=1;i<=98;i++)add(x+dx-sd*i*.62,y-drop-6*i,z+dz+i*.26)
   return
 }
 let Y1=min(y-20,299+front*(swept?36:18)+tuft*2)
 const extra=(1-.66*top)*side
 X1+=sd*extra*2
 Z1-=extra*(7+11*above)
 const a=sin(u*9)*.6+.4*tuft
 if(!swept){
  // Soft middle part. The inner and outer tiers turn at different heights.
  const tx=sd*(30+24*wide+10*a)+s.part*.4
  X1+=(tx-X1)*Q
  Z1+=(131-25*wide+2.2*layer-Z1)*Q
  Y1+=Q*(4*a+7)
 }
 const rise=y+height+high*(4+2.1*sin(u*5)+1.3*layer)
 const lead=(swept?17:13)*Q
 const dx=X1-x, dz=Z1-z
 const fall=1-ease((y-306)/66)
 const liftZ=z+lead+.3*dz
 cubic(x+(sd*3*high+dx*.11),y+height*.67-5*fall,z+lead*.77+dz*.08,
     x+dx*.28,rise+1-11*fall,liftZ,
     x+dx*.48+sd*layer*1.4,rise-3-16*fall,z+lead*.9+dz*.51,12)
 const back=swept?Q*19:Q*10
 cubic(x+dx*.87+sd*(swept?6:3)*Q,rise-12-17*fall,z+dz*.74+lead*.88,
     X1+sd*(swept?6:13)*Q,Y1+15,Z1+back,
     X1,Y1,Z1,16)
 for(let i=1;i<=91;i++){
  const t=i*5,w=ease(t/46)
  add(X1+sd*w*(Q*(swept?4:-8)-4+2.4*layer+sin(t*.05+cl)*s.wave*.24),Y1-t,Z1-w*(14+back-27*posterior)+w*sin(t*.048+cl)*s.wave*.32)
 }
}
export function bobEnd(h,m,s,phase,cl){
 const b=m*195,limit=b+195,p=h.points,len=h.len[m],y0=p[b+1]
 const side=p[b]<0?-1:1
 const phi=atan2(p[b],p[b+2]-20)
 const curl=sin(phi*13)+.45*sin(cl)+sin(phase)*.24
 const layer=ease((y0-285)/115)
 for(let i=b+3;i<limit;i+=3){
  const q=ease((310-p[i+1])/83),depth=ease((250-p[i+1])/70)
  if(!q)continue
  const arc=sin(q*2.94)*(5+layer*4+curl*s.wave*.22)-q*(5+curl*2)-depth*5
  p[i]+=arc*sin(phi)+side*q*1.5*curl
  p[i+2]+=arc*cos(phi)-q*(4+curl*2)
 }
 // Local projection is done by the caller, to retain the haircut's length.
}

// Fine front ribbons of a ponytail sweep around the temples instead of
// cutting vertically across the eyes. The fall starts outside the cheek.
export function sweepFringe(cubic,x,y,z,s,phase,cl,depth){
 const sign=x>s.part?1:-1,wide=ease((abs(x)-3)/51),lock=sin(cl*.82)+.44*sin(phase)
 const t=s.curtain*.01
 const height=s.crest*(.82+.16*lock)
 const X=sign*(60+wide*8+lock*3.3),Y=336+depth*.28+lock*4,Z=114-wide*19+lock*5
 const guide=sign*(10+13*(1-wide))
 cubic(x+sign*2,y+height,z+height*.57+4,x+guide,y+height*.57,z+14+6*wide,
    X*.70+x*.3,y-3,Z+9,10)
 cubic(X*.9+x*.1,y-8,Z+7,X,Y+9,Z+4,X,Y,Z,11)
 const x2=sign*(64+lock*3.4+wide*7.2),z2=Z-6-tight(t)+4*sin(phase)
 function tight(a){return (a-.8)*28}
 cubic(X+sign*(4+lock),Y-16,Z-6,x2-sign*3,288,z2-5,x2,270,z2,14)
 cubic(x2+sign*3,239,z2+4,x2+sign*9,197,z2-16,x2+sign*4,155,z2-8,18)
}
