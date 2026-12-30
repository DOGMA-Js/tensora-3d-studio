// Local mm, +Y up,+Z forward. All hairstyles are regenerated from the same
// ordered V9 follicles. A style supplies a path, never a change in rest length.
import {clearLumi} from './lumi-clearance.js'
import {lumiPreset,lumiTail,lumiFringe} from './lumi.js'
import {fringeDefaults,readFringe,perimeter,rearEdge,layWisp} from './hairline.js'
import {straight,straightLength,straightShoulder} from './straight.js'
import {shortCut,cutLength,bobEnd,sweepFringe} from './cuts.js'
import {styleStroke} from './groomTools.js'
import {sculpt,designIndex} from './sculpt.js'
import {sweepPalm} from './palm.js'
import {solveStep} from './surface.js'
import {physicalDefaults,flexCube,settle,pressure} from './mechanics.js'
import {resolveContacts} from './contacts.js'
const {sin,cos,atan2,sqrt,acos,abs,max,min,PI,exp}=Math, TAU=PI*2
const sq=x=>x*x, clamp=x=>max(0,min(1,x)), ease=x=>(x=clamp(x),x*x*(3-2*x))
function random(i){i=Math.imul(i^(i>>>16),0x45d9f3b);i=Math.imul(i^(i>>>16),0x45d9f3b);return ((i^(i>>>16))>>>0)/4294967296}
export const K=65, L=K*3
export const presets=[
 ['high','하이 포니', 33, 0, 11, 13], ['low','로우 포니', -31, 0, 11, 9],
 ['half','반묶음',19,0,14,22], ['twin','트윈 테일',-15,0,11,21], ['braid','세 갈래 땋기',-25,2,9,15],
 ['bun','올림머리',39,0,14,9], ['down','소프트 웨이브',0,0,9,12],['source','원본 결',0,0,0,0],
 ['straight','긴 생머리',0,0,10,0],['bob','레이어드 보브',0,0,10,8],
 ['dandy','애즈펌',0,0,13,11],['sweep','사이드 파트',0,0,11,5],
 ['pixie','페더 픽시',0,0,12,15],['french','프렌치 보브',0,0,10,3],
 ['lob','레이어드 로브',0,0,13,22],['quiff','슬릭 퀴프',0,0,12,9],
 ['mermaid','머메이드 웨이브',0,0,14,30],['lumi','루미 포니테일',33,0,9,3]
]
export function preset(index=0){
 const [style,label,height,shift,volume,wave]=presets[index]
 const recipe=[
  {length:46,frameLength:15,framing:4,loose:16,bangs:12,bangCut:12,curtain:100,crown:13,crest:11,spread:87},
  {length:45,framing:7,frameLength:18,bangs:23,bangCut:12,part:-6,curtain:91,crest:14,crown:16,loose:18,spread:78},
  {length:48,frameLength:19,bangs:31,bangCut:13,curtain:88,framing:10,loose:18},
  {length:42,frameLength:14,bangs:33,bangCut:9,framing:6,loose:16,spread:73},
  {length:47,frameLength:15,bangs:22,bangCut:11,curtain:76,framing:7,loose:18,pitch:92},
  {length:39,frameLength:14,bangs:19,bangCut:10,part:7,framing:6,curtain:85,loose:15},
  {length:42,frameLength:18,framing:9,loose:14,bangs:37,bangCut:14,curtain:91,wave:19},
  {length:30,framing:0,bangs:0,focus:0},
  {length:54,frameLength:0,crown:14,crest:14,loose:10,bangs:0,framing:0,part:2,focus:60},
  {length:29,frameLength:0,crown:13,crest:15,loose:12,bangs:0,framing:0,part:-9},
  {length:16,frameLength:0,crown:16,crest:18,loose:13,bangs:0,framing:0,part:-4},
  {length:16,frameLength:0,crown:13,crest:22,loose:8,bangs:0,framing:0,part:-16},
  {length:16,framing:0,frameLength:0,part:-5,loose:12,bangs:0,crown:16,crest:20,focus:59},
  {length:26,framing:0,frameLength:0,part:1,loose:9,bangs:0,crown:13,crest:11,focus:65},
  {length:36,framing:0,frameLength:0,part:4,loose:15,bangs:0,crown:16,crest:17,focus:63},
  {length:16,framing:0,frameLength:0,part:-18,loose:8,bangs:0,crown:16,crest:21,focus:53},
  {length:56,framing:0,frameLength:0,part:17,loose:13,bangs:0,crown:19,crest:24,focus:60}
 ,lumiPreset][index]
 return {...physicalDefaults,volFront:0,volMiddle:0,volBack:0,style,height,shift,volume,wave,framing:style==='source'?0:13,loose:style==='source'?0:28,length:38,frameLength:17,pitch:106,spread:100,mask:1023,veil:84,...fringeDefaults,strokes:[],...recipe}
}
export function volumeLook(){
 return {...preset(6),bangCut:16,bangs:42,part:3,framing:6,frameLength:20,volume:13,crown:20,crest:21,curtain:97,loose:16,wave:29,length:42}
}
export function knots(s) {
 const list=[]
 if(!['high','low','half','twin','braid','bun','lumi'].includes(s.style))return list
 const twin=s.style==='twin'
 for(const side of twin?[-1,1]:[1]){
  const lat=s.height*PI/180,lon=(twin?side*40:0)*PI/180+s.shift*PI/180
  const x=sin(lon)*cos(lat),y=sin(lat),z=-cos(lon)*cos(lat)
  const rad=s.style==='lumi'?17.8:s.style==='half'||twin?12:16.4
  const m=32+s.volume*.37
  list.push([x*(79+m),305+y*(106+m),25+z*(96+m),x,y,z,rad])
 }
 return list
}
// Scratch guide path resampled by cumulative arclength below.
const gx=new Float64Array(260),gy=gx.slice(),gz=gx.slice(),sa=gx.slice()
let n=0
function add(x,y,z){
 if(n){let k=n-1;sa[n]=sa[k]+sqrt(sq(x-gx[k])+sq(y-gy[k])+sq(z-gz[k]))}
 gx[n]=x;gy[n]=y;gz[n++]=z
}
// Bundle guides, in the original scalp's +Y up, +Z front frame.
// Each side of the part has its own family of guides. The weight moves
// from linear interpolation to tighter local locks as the tip is approached.
function cubic(bx,by,bz,cx,cy,cz,dx,dy,dz,steps=12){
 const a=n-1,ax=gx[a],ay=gy[a],az=gz[a]
 for(let j=1;j<=steps;j++){
  const u=j/steps,v=1-u,a=v*v*v,b=3*v*v*u,c=3*v*u*u,d=u*u*u
  add(a*ax+b*bx+c*cx+d*dx,a*ay+b*by+c*cy+d*dy,a*az+b*bz+c*cz+d*dz)
 }
}
function parting(x,z,s,phase){
 return x-s.part*(.6+.4*ease((z+10)/95))+1.35*sin(.115*z)+.67*sin(.41*z)+1.65*sin(phase)
}
// Bend the first stretch of pulled-back hair into a soft arch, inwards at
// the base, then forwards and up, without moving either end of the guide.
function arch(a,b,c,s,phase,cl){
 const top=ease((b-343)/55),front=ease((c-53)/48)*ease((b-313)/50)
 const dist=abs(a-s.part),split=1-ease((dist-5)/37)
 const total=sa[n-1],limit=min(127,total*.79)
 if(!(top||front)||limit<12)return
 const lift=(s.crown*top*(1-front*.58)+s.crest*front*(.55+.45*split))*(.9+.095*cos(cl)+.04*sin(phase))
 const side=parting(a,c,s,phase)>0?1:-1,x0=gx[0],y0=gy[0],z0=gz[0]
 for(let j=1;j<n;j++){
  const t=min(1,sa[j]/limit),f=sin(PI*t),u=(1-t)**2
  if(t<1){
   const e=f*(1.15-.75*t),w=split*(.72*front+.28*top)*u
   gx[j]+=(x0-gx[j])*w-side*min(3.7,lift*.225)*f*split*(1-t)+a*.003*lift*e
   gy[j]+=lift*e
   gz[j]+=front*lift*.48*e+(z0-gz[j])*w*.37
  }
  sa[j]=sa[j-1]+sqrt(sq(gx[j]-gx[j-1])+sq(gy[j]-gy[j-1])+sq(gz[j]-gz[j-1]))
 }
}
// 30/50/20 along the head's longitudinal axis, from brow (+118)
// to occiput (-78). Overlap neighbouring fields at both boundaries.
// Inflate the envelope before sampling by arclength. Both roots and
// the elastic remain stationary. No hair material is created.
function inflate(s,tied=false){
 const A=s.volFront||0,B=s.volMiddle||0,C=s.volBack||0
 if(!(A||B||C))return
 const total=sa[n-1]
 for(let i=1;i<n;i++){
  const x=gx[i],y=gy[i],z=gz[i],arc=sa[i]
  const f=ease((z-39)/40),r=ease((-z-19)/40),m=1-f-r
  const envelope=ease(arc/31)*ease((y-247)/76)*(tied?ease((total-arc)/57):1)
  const u=A*f*envelope,v=B*m*envelope,w=C*r*envelope
  const lateral=x/sqrt(x*x+30*30),elev=ease((y-304)/86)
  gx[i]+=lateral*(u*.65+v*(.95-.61*elev)+w*.48)
  gy[i]+=u*(.18+.48*elev)+v*(.34+.66*elev)+w*(.16+.42*elev)
  gz[i]+=u*(.94-.17*elev)+v*(z-9)*.0045-w*(.96-.15*elev)
  sa[i]=sa[i-1]+sqrt(sq(gx[i]-gx[i-1])+sq(gy[i]-gy[i-1])+sq(gz[i]-gz[i-1]))
 }
}
// Gathered centre and loose sides share two tiers of guides. A part mask
// is categorical, so left and right guides never blend through the part.
function curtain(x,y,z,s,id,phase,cl,depth,fringeOnly){
 const part=parting(x,z,s,phase),side=part>=0?1:-1,u=abs(part)
 const fore=fringeOnly?1:ease((z-42)/61),upper=ease((y-325)/69),flat=1-ease((u-7)/72)
 const wrap=ease((21-z)/72)
 // Guide key is continuous within a tier. Smaller groups inside it add
 // independent waves and a short spread towards the tips.
 const p=fringeOnly?u/11+depth/36:(z+72)/16+u*.016
 const k=Math.floor(p),t=p-k,tier=k+side*300
 const weight=t*.27+.73*ease((t-.21)/.58)
 const interp=i=>random(tier*413+i)*(1-weight)+random((tier+1)*413+i)*weight
 const large=interp(167)*2-1,fine=sin(cl*1.75+phase*.13)
 const strand=sin(phase)*1.8+cos(phase*3)*.64
 const jitter=1.3*strand+fine*2.1+large*4.5
 const edge=ease((u-3)/46),mid=ease((y-300)/84)
 const wave=s.wave*.61
 if(fringeOnly){
  const level=ease(depth/24),sweep=s.curtain*.01
  const fwd=s.crest*(.75+.23*level)*(.96+.12*large)
  const wing=9+15*edge+sweep*((s.style==='high'?46:36)-15*edge)+5*large
  const tx=x+side*min(wing*(1-.32*edge),max(5,74-u))+side*(jitter*.74+1.2)
  const tz=134-18*edge+level*6+1.1*jitter
  const crest=y+fwd*.84+2.1*large
  // Up, forwards and diagonally out. Roots of the lower tier sit
  // closer to the face. Roots behind them carry the outer arc.
  cubic(x-side*3,crest+3,z+fwd*.7+3,x+side*wing*.41,crest+fwd*.2,tz+3,tx,337+level*8,tz,20)
  const fall=side*(66+14*edge+large*8+strand*1.3),v=1-sweep
  const fx=fall*sweep+(tx+side*(3+edge*3))*v
  cubic(tx+(tx-x-side*wing*.41)*.42,315+level*2,tz-2,fx+side*7,295,tz-3,fx,275,tz-19-10*edge,12)
  cubic(fx+side*(large*4-1),251,tz-24,fx+side*(large*9-7),216,93,fx+side*14,185,102,12)
  for(let j=1;j<42;j++)add(fx+side*(14+j*.8),185-6*j,102+j*.4)
  return
 }
 const front=ease((z-23)/79)
 const layer=ease((y-241)/160)
 const crestH=upper*s.crown*(.76+.32*flat)*(1-.74*wrap)+fore*s.crest*(.39+.35*flat)
 const loft=crestH*(.93+.125*large+.032*fine)+s.volume*mid*.36
 const back=ease((30-z)/74)
 const outside=side*(78+s.volume*.58+layer*14+flat*5+large*5+jitter*.6)
 const cross=ease((14-z)/47)*(1-ease((u-16)/46))
 const backX=x*1.20+7*sin(z*.046+.34)+4*sin(cl)+2.5*strand
 const tx=(outside*(1-wrap)+wrap*(x*1.14+side*(9+large*3))+side*2*mid)*(1-cross)+backX*cross
 const cheek=side*(78+6*edge+5*large+fine*1.5+strand)
 const endX=tx*(1-front)+cheek*front
 const endZ=z+6*front+2*mid-42*wrap+(3+4*fore)*large+strand*.84
 const curve=flat*fore
 
 const anchorY=min(y-12,319+11*fore+8*large)
 const anchorX=tx*(1-curve)+(side*(67+7*edge+large*6+fine*2)+s.part*.32)*curve
 const anchorZ=endZ+fore*(10+6*flat+levelBias(y))+jitter*.55
 function levelBias(h){return 3*ease((h-340)/44)}
 // The inner 25 mm have a predominantly upright tangent. Separated
 // guide handles round the arch over the forehead and the crown.
 const startX=x+side*(7-10*flat)*mid*(1-cross)+cross*(4*sin(z*.07)+1.8*strand)
 const liftX=anchorX-side*(8-8*edge+large*5)
 const liftZ=anchorZ+5*fore
 if(y>327){
  const apexY=y+loft*.80+4*mid
  const apexX=x+(liftX-x)*(.48+.05*large)
  const apexZ=z+(liftZ-z)*.67+3*fore
  cubic(startX,y+loft*.7+2,z+fore*loft*.33,x+(apexX-x)*.58,apexY+2,apexZ,apexX,apexY,apexZ,11)
  cubic(apexX+(apexX-x)*.55,apexY-4,liftZ,anchorX-side*4,anchorY+27,anchorZ+5,anchorX,anchorY,anchorZ,14)
 }else{
  cubic(x+side*4,y-7,z+fore*3,anchorX,y-10,anchorZ,anchorX,anchorY,anchorZ,8)
 }
 // Sweep below the cheek and across the shoulder. Broader, correlated
 // offsets form distinct soft locks instead of a single parallel sheet.
 const base=large*.62+interp(312)*1.4+side*.28,frequency=.030+.005*interp(461)
 
 const endDepth=endZ-16*front-9*wrap
 for(let j=1;j<=105;j++){
  const f=j*5.8,yy=anchorY-f,w=ease(f/78),angle=f*frequency+base
  const outside=wave*(.66+.39*interp(59))*sin(angle)+2.3*sin(angle*1.8+cl)
  const sway=wave*(.71+.23*large)*cos(angle+.5)
  const flutter=4.5*sin(phase+f*.022)+4*large
  const tx=endX+side*(outside+front*(7+12*sin(angle*1.21))+5*large+3*fine+flutter+ease((275-yy)/129)*(front*10+large*9))
  let tz=endDepth+sway+ease((211-yy)/77)*(front*8-back*15)+3*fine
  // Let the side lengths divide in front of and behind the shoulders
  // before the shoulder line. Keep the rim of a cropped bust clear.
  const drape=ease((291-yy)/142)
  const route=z+large*6>14
  if(route)tz+=(max(73+11*front+sway*.7,tz)-tz)*drape
  else tz+=(min(-102+sway*.65,tz)-tz)*drape
  add(anchorX*(1-w)+tx*w+side*sin(PI*min(1,f/77))*(4+4*large),
      yy,anchorZ*(1-w)+tz*w+sin(PI*min(1,f/70))*(2+2*fine))
 }
}
function released(d,o,r,x,y,z,s,face,phase,cl,frizz){
 const side=x>0?1:-1
 if(face){
  // Leave the temple in an arc. Once clear of the cheek the free tip
  // falls vertically, with a lateral S bend instead of aiming at a point.
  const xx=gx[0],yy=gy[0],zz=gz[0]
  const wave=6+s.wave*.245,lean=sin(cl)*3+sin(phase)*1.7
  for(let j=1;j<110;j++){
   const f=j*6,h=yy-f,w=1-exp(-f/31)
   const px=side*(72+lean+wave*sin(f*.042+cl*.28-.95)+1.4*sin(f*.085+phase))
   const pz=88+cos(cl)*7+cos(phase)*3+wave*cos(f*.037+cl*.25)+ease((195-h)/100)*40
   add(xx+(px-xx)*w+side*3*sin(PI*min(1,f/45)),h+6*sin(PI*min(1,f/54)),zz+(pz-zz)*w)
  }
  return
 }
 let a=x,b=y,c=z
 for(let j=0;j<13;j++){
  const f=r*39+j*3,t=(j+1)/13
  a+=d.flow[f]*.3;b+=d.flow[f+1]*.3;c+=d.flow[f+2]*.3
  let xx=a,yy=b,zz=c
  if(s.style!=='source'){
   const mul=ease((y-b+7)/112),v=s.volume*sin(PI*t)*.45
   xx+=side*v;yy+=v*(y-300)*.005
   // Keep the original anatomical exit, then let the fall follow the cheeks
   // and nape in depth rather than flattening onto front and back planes.
   const front=zz>30,th=atan2(abs(x),z-26)
   let tx=(front?79+sin(th)*10:abs(x)*1.14+6*sin(th))*side
   let tz=front?119-19*sin(th): -98+23*sq(sin(th))
   const k=mul*.74
   xx=xx*(1-k)+tx*k;zz=zz*(1-k)+tz*k
   xx+=mul*(5*sin(cl)+2*sin(phase))
   zz+=mul*(7*cos(cl)+1.2*cos(phase))
  }
  if(o){xx+=o[0]*ease(t*1.9);yy+=o[1]*ease(t*1.9);zz+=o[2]*ease(t*1.9)}
  add(xx,yy,zz)
 }
 
 for(let j=1;j<46;j++)add(gx[13],gy[13]-j*9,gz[13])
 for(let j=1;j<n;j++){
  let a=sa[j],fade=ease((a-46)/150),phase2=cl*.58+a*.033
  gx[j]+=fade*(s.wave*.53*sin(phase2)+frizz*sin(phase+a*.045))
  gz[j]+=fade*(s.wave*.38*cos(phase2)+frizz*cos(phase+a*.05))
  if(s.style!=='source'){
   const drape=ease((275-gy[j])/125)
   const limit=-118+8*cos(phase2)
   const target=c>28?max(gz[j],83+sin(phase2)*8):min(limit,gz[j])
   gz[j]+=(target-gz[j])*drape
  }
  sa[j]=sa[j-1]+sqrt(sq(gx[j]-gx[j-1])+sq(gy[j]-gy[j-1])+sq(gz[j]-gz[j-1]))
 }
}
function gather(tie,x,y,z,s,id,phase,cl,frizz,flex){
 const [X,Y,Z,U,V,W,R]=tie
 const lon=atan2(U,-W),S=sin(lon),C=cos(lon),H=sqrt(1-V*V)
 // Blend on the normalized skull ellipsoid. A soft lateral flow around
 // the ears disambiguates the two routes for near-antipodal follicles.
 let ax=x/79,ay=(y-305)/106,az=(z-25)/96
 const mag=sqrt(ax*ax+ay*ay+az*az)
 ax/=mag;ay/=mag;az/=mag
 const dot=max(-1,min(1,ax*U+ay*V+az*W)),angle=acos(dot)
 const u=ax*C+az*S,v=ay*H-ax*S*V+az*C*V
 const side=(az>.45?parting(x,z,s,phase):u)>=0?1:-1,phi=atan2(v,u)
 const rr=(R-1.25)*sqrt(.63*clamp(angle/2.35)+.37*random(id+240))
 const plane=phi+.21*sin(phase)+.10*sin(cl)
 const px=rr*cos(plane),py=rr*sin(plane)
 const flow=ease((az+.18)/.91),divert=flow*(.08+.70*ease((.40-V)*1.6))
 const groove=sin(phi*21+angle*2)+.39*sin(phi*44-angle*4)+.25*cos(phi*67)
 const lift=s.volume*(.67+.10*random(id+50)+.15*cos(cl)+.14*groove)*flex+frizz*.75
 const temple=ease((abs(x)-44)/21)*ease((z-21)/27)*ease((372-y)/35)
 const steps=max(9,Math.ceil(26*angle))
 for(let j=1;j<=steps;j++){
  const t=j/steps, k=sin(PI*t), f=ease(t)
  // Spherical interpolation with a stable limiting path at the antipode.
  const A=sin((1-t)*angle),B=sin(t*angle)
  const bias=side*k*divert*(1+max(0,-dot)*.56)*(.87+.16*ease((t+.14)*5)+.05*sin(cl))
  const feather=flow*sin(PI*min(t*4,1))*.043*(.7*sin(cl)+.8*sin(phase))
  let mx=A*ax+B*U+bias*C+feather, my=A*ay+B*V+k*flow*.13, mz=A*az+B*W+bias*S+feather*.24
  let inv=1/(sqrt(mx*mx+my*my+mz*mz)||1)
  const leave=ease(t*angle*3.5), loft=1+(mag-1)*(1-leave)
  const h=loft*96+lift*k+1.7*sin(2*PI*t+cl)*k+frizz*k*sin(6*t+phase)+2*leave
  const lateral=px*f,up=py*f
  const departure=18*ease((t-.68)/.32)
  const edging=temple*sin(PI*min(1,t*angle*1.69))*ease((1-t)*3.1)*(.62+.38*random(id+61))
  add(mx*inv*(h-17)+lateral*C-up*V*S+departure*U+edging*side*4.6,
      305+my*inv*(h+10)+up*H+departure*V-edging*11,
      25+mz*inv*h+lateral*S+up*V*C+departure*W+edging*9)
 }
 arch(x,y,z,s,phase,cl)
 let bx=X+px*C-py*V*S,by=Y+py*H,bz=Z+px*S+py*V*C
 add(bx-6*U,by-6*V,bz-6*W);add(bx,by,bz)
 inflate(s,true)
 const band=sa[n-1]
 // A fixed tangent through the elastic keeps every pinned sample invariant
 // when only the volume of the free tail changes (58 cm / 64 + 3 mm).
 if(s.style==='lumi'){
  lumiTail(add,tie,px,py,s,id,phase,cl,random)
  return band
 }
 const exit=12.5
 add(bx+exit*U,by+exit*V,bz+exit*W)
 // The bundle leaves its tie tangentially, then turns under gravity.
 const braid=s.style==='braid', bun=s.style==='bun',twins=s.style==='twin'
 const group=phi< -PI/3 ? 0:phi<PI/3 ? 1:2
 const inner=11.6*sqrt(random(id+120)),beta=phi*3+phase*.42
 const sx=inner*cos(beta),sy=inner*sin(beta)
 const flare=(twins?.83:1)*s.spread*.01*flex*(.67+s.air*.005)
 // Distinct bundles follow a shared trajectory with unequal curvature and flyaways.
 const theta=atan2(py,px), sector=Math.round(theta*3.1)
 const lockID=(sector+32)*132+Math.floor(rr/5.1)
 const lock=(.948*random(lockID)+.052*random(id+102))*TAU
 const driftX=random(lockID+6172)*2-1,driftY=random(lockID+3443)*2-1
 const sweep=sin(lock*1.35+2.7),hinge=.16*driftY+.14*driftX
 const cx=(Math.floor(rr/5.1)+.5)*5.1*cos(sector/3.1)
 const cy=(Math.floor(rr/5.1)+.5)*5.1*sin(sector/3.1)
 const drift=sin(lock)+.17*sin(phase)
 const noise=random(id+193),rn=random(id+212)*TAU
 const curlRate=.018+.013*random(id+304),wisp=s.loose*.01*(.34+1.9*noise**4+4*noise**22)
 const wander=(braid?1.48:2.3)*(1+.008*s.air)*(.72+cos(beta)*.18+noise*.44)
 const echo=sin(lock*2+cl)
 const puff=(.52+.53*noise)*s.air*.01
 const shift=.25*echo+.045*sin(phase)+.2*(inner/11.6-.5)
 
 const pony=!braid&&!bun
 const init=atan2(V,H),bend=(pony?1.545:1.48)+init,arc=braid?31:(twins?32:35)*(.8+.2*flex)*(1+.41*hinge)
 for(let j=1;j<=(braid||bun?148:77);j++){
  let t=exit+j*(braid||bun?4:8)
  const e=ease((t-exit)/54),g=ease(t/160),ramp=ease((t-exit)/28)
  let right,up,back
  if(bun){
   const hoop=22+py*.93, turn=t/(26+px*.21)+plane*ramp+.55*sin(cl)*ramp
   right=px*.55+hoop*cos(turn)*ramp
   up=py*.55+hoop*sin(turn)*ramp
   back=exit+9*(1-exp(-t/21))+8*ramp*sin(turn*2+phase*.29)+t*.055+px*.82*ramp
   add(X+C*right+S*(H*back-V*up),Y+V*back+H*up,Z+S*right-C*(H*back-V*up))
   continue
  }
  const l=pony?t-exit:t
  const turn=min(l/arc,bend),run=arc*(sin(init)-sin(init-turn))+(pony?exit*H:.0)+(pony?.026:.088)*max(0,l-arc*bend)
  const fall=arc*(cos(init-turn)-cos(init))+(pony?exit*V:.0)-max(0,l-arc*bend)*.999
  const tilt=init-turn,iw=sin(tilt),ih=cos(tilt)
  const amp=1+e*(.87*flare)+g*.27
  const cohesion=.51*e
  let a=(px+cohesion*(cx-px))*amp,b=(py+cohesion*(cy-py))*amp
  if(braid){
   const theta=(t-28)*TAU/s.pitch+group*TAU/3+.10*sin(.051*t)+shift*.36
   const scallop=.81+.13*cos(theta*2)+.078*echo
   a=px*(1-e)+e*((15.3+.03*s.air)*sin(theta)+sx*scallop)
   b=py*(1-e)+e*(8.7*sin(theta*2)+sy*(.97+.1*sin(theta*2)))
  }
  const curl=t*(.034+.006*driftX+.001*echo)
  right=a+e*(s.wave*(braid?.069:.58)*(sin(curl+lock)+.25*sin(curl*2+lock))+frizz*sin(t*.06+phase)+drift*2.0)+g*9*sin(.019*t)
  let across=b+e*(s.wave*(braid?.049:.49)*cos(curl+lock)+frizz*cos(t*.039+phase)+drift*2)
  // Imperfectly aligned sublocks, irregular outer loops, and tapering flyaways.
  const diffuse=e*min(1,t/90),mid=sin(t*curlRate+rn),fly=wisp*ramp
  right+=diffuse*(wander*sin(curlRate*t*.86+phase)+fly*7.8*mid+px*puff*(braid?.16:.51))+fly*1.28*sin(t*.084+phase)
  across+=diffuse*(wander*cos(t*curlRate+phase)+fly*7.2*cos(t*curlRate*.9+rn)+py*puff*(braid?.15:.51))+fly*1.3*sin(t*.073+rn)
  if(!braid){
   const swing=ease((t-12)/135)*(.3+.7*flare)
   right+=swing*(driftX*19+sweep*11*sin(.021*t+lock))
   across+=swing*(driftY*15+9*cos(.02*t+lock))
  }else{
   const loop=sin(.052*t+rn)*e*(1.2+1.7*noise**4)
   right+=loop*sx/11
   across+=loop*sy/11
  }
  if(pony){
   // Local parallel frame, two smooth scales of grooming, taper below the arc.
   const along=max(0,l-arc*bend)
   const w=ease(l/83)
   const lower=ease(along/228)
   const taper=1-.24*lower
   const locks=sin(.019*along+lock)*.44+sin(.012*along+.21)*.56
   const turnIn=s.wave*.61*sin(.021*along-1.24)+4*sin(along*.019+cl*.07)
   const strand=sin(.026*l+phase)*1.35+cos(.042*l+phase)*.63
   const whisper=1+noise**12*4
   const air=s.air*.01
   const wing=min(1.4,(.15+flare*.91))
   right=(a+w*(wing*(driftX*10.8+6*locks+air*px*.55)+strand*(.65+air)*whisper+frizz*2.8*mid+s.wave*.29*sin(.025*along+lock)))*taper
   right+=lower*(6.7*sin(along*.018)+4.2*driftX)
   across=(b+w*(wing*(driftY*6.3+air*py*.51)+turnIn+4*locks+cos(t*.035+phase)*whisper+frizz*2.2*mid))*taper
   // Extra roundness only after the elastic. Keep the outer contour unbroken.
   up=fall+across*ih+w*2.9*drift
   back=run-across*iw+w*(15+12*ease((-init+.23)/.75))+lower*13
  }else{
   up=fall+across*ih+g*drift*1.6
   back=run-across*iw+e*14+g*4
  }
  add(X+C*right+S*back,Y+up,Z+S*right-C*back)
 }
 return band
}
// The cropped bust has a thin lower rim. Redirect loose lengths around
// the shoulders before contact, instead of forcing each tip through the rim.
function shoulder(h,m,s,phase,cl){
 const p=h.points,b=m*L,end=b+L,step=h.len[m]
 let start=b+3
 while(start<end&&p[start+1]>252)start+=3
 if(start+12>=end)return
 const x=p[start],y=p[start+1],z=p[start+2]
 const dir=z>18?1:-1,side=x<0?-1:1,layer=.5+.5*cos(cl*.82)
 const target=dir>0?86+layer*22:-115-layer*16
 const amp=s.wave*(.34+.35*layer),omega=.025+.011*layer
 const drift=sin(phase)*3+sin(cl*3.43)*4
 const outward=(dir>0?side*.12:.04*Math.tanh(x/54))+drift*.017
 let a=(x-p[start-3])/step,c=(z-p[start-1])/step
 for(let i=start+3;i<end;i+=3){
  const l=(i-start)/3*step,H=p[i-2]
  const u=omega*l+cl*.57+.09*cos(phase)
  const bend=amp*omega*cos(u)*ease(l/85)
  const sx=outward+side*bend+.079*sin(phase+l*.044)
  // Accelerate the outward turn when a strand is close to the neck.
  const rest=max(22,H-119)
  const free=ease((158-H)/68)
  const sz=(1-free)*(target-p[i-1])/rest+free*(.6*bend+.093*sin(phase+.051*l))
  const dd=1/sqrt(1+sx*sx+sz*sz)
  a+=.55*(sx*dd-a);c+=.55*(sz*dd-c)
  p[i]=p[i-3]+a*step;p[i+1]=p[i-2]-dd*step;p[i+2]=p[i-1]+c*step
  solveStep(p,i,step)
 }
}

export function create(d,s,count){
 const zones=readFringe(s)
 return {count,style:s.style,lumiBack:d.lumiBack,...zones,zone:new Uint8Array(count),rear:new Uint8Array(count),rearRim:new Uint8Array(count),fine:new Uint8Array(count),rim:new Float32Array(count),veil:s.veil??84,diameter:s.diameter,points:new Float32Array(count*L),pin:new Uint8Array(count),tie:knots(s),id:new Uint32Array(count),group:new Int32Array(count),radius:new Float32Array(count),len:new Float64Array(count),hit:new Uint8Array(count)}
}
export function generate(d,s,h,start=0,end=h.count){
 const {points:p,tie,pin,len}=h
 const design=designIndex(s.style)
 for(let m=start;m<end;m++){
  const r=d.order[m],id=d.id[r],i=r*3,section=d.group[r],base=m*L
  const x=d.roots[i]+d.normal[i]*1.4/127, y=d.roots[i+1]+d.normal[i+1]*1.4/127,z=d.roots[i+2]+d.normal[i+2]*1.4/127
  const original=d.original,dx=original?d.roots[i]-original[i]:0,dy=original?d.roots[i+1]-original[i+1]:0,dz=original?d.roots[i+2]-original[i+2]:0
  const a=x-dx,b=y-dy,c=z-dz
  const phase=random(id+10)*TAU,cl=random(17001+Math.floor(a/15)+Math.floor(b/16)*31+Math.floor(c/16)*453)*TAU
  const frizz=s.loose*(random(id+1)<.018?.23:.036)*(.4+random(id+8))
  const thick=s.diameter*(.99+.17*(d.radius[r]-64)/22+.095*(random(id+35)-.5))
  const flex=min(1.4,max(.62,Math.cbrt(flexCube(thick,s.elasticity))/50))
  const depth=max(0,b-(362-9*ease((abs(a)-35)/20)))
  const front=section<3 && abs(a)<58 && c>72 && depth<25
  const falloff=(1-ease(depth/25))*(1-ease((abs(a)-48)/11))
  const split=abs(a-s.part),tuft=sin(a*.31+sin(a*.12)*1.3)
  const density=s.bangs*.023*falloff*(.83+.47*tuft)*(.25+.75*ease(split/15))
  const ponyFringe=(s.style==='high'||s.style==='low'||s.style==='lumi')&&s.curtain>=76
  const bang=front && random(id+708)<density*(ponyFringe?.075+2.1*ease((abs(a)-14)/32):1)
  const face=!bang && section<3 && abs(a)>48 && (c>66||b<335) && random(id+6)<s.framing/100
  // Preserve real short strands at the transition from ear to forehead.
  // These roots already exist. Cut a small, spatially feathered subset.
  const border=abs(a)>46&&c>28&&b<375
  const atMargin=border?ease((abs(a)-48)/16)*ease((c-31)/22)*ease((365-b)/31):0
  const frontEdge=perimeter(a,b,c,id,h,s.part)
  const rear=!frontEdge?.short && rearEdge(a,b,c,id,h)
  const edge=rear||frontEdge
  const fine=!!edge?.short && !bang && !face
  h.fine[m]=fine?1:0;h.rear[m]=fine&&rear?rear.rear:0
  h.zone[m]=fine?edge.zone:0
  h.rearRim[m]=rear?(h.napeBand&&rear.zone===4?2:1):0
  h.rim[m]=max(frontEdge?.strength||0,edge?.strength||0)
  const baby=!fine&&tie.length&&!bang&&!face&&s.loose>0&&random(id+963)<atMargin*(.12+.30*ease(s.loose/38))
  h.hit[m]=bang?2:face||baby||fine?1:0
  // Interleave existing roots in a narrow transition strip on both sides
  // of the secondary part. A hard split leaves the skin visible in profile.
  const splitNoise=sin(phase*4.58)*7.4+5.2*sin(cl*1.4)+3.1*sin(c*.146+b*.17)
  const rightTwin=a+splitNoise*(1.12+.60*ease((55-c)/77))>0
  const take=tie.length && !fine && !baby && !bang && !face && (s.mask>>section&1) && (s.style!=='half'||b+splitNoise*1.63>314+max(0,42-c)*.15)
  let band=-1
  const cut=s.bangCut*10+depth*1.53+ease((split-15)/40)*71+tuft*6+sin(phase)*6.7+random(id+361)**2*19
  const short=s.style==='dandy'||s.style==='sweep'
  const bob=s.style==='bob'
  let rest=fine?edge.L:baby?15+22*random(id+231)+12*ease((b-300)/36):!bang&&!face&&s.style==='straight'?straightLength(a,b,c,s,id,phase):
   !bang&&!face&&(short||bob)?cutLength(a,b,c,s,phase,cl):bang?min(s.length*10,cut):(face && s.frameLength!==0?min(s.length,s.frameLength):s.length)*10
  n=0;add(x,y,z)
  if(take)band=gather(tie.length>1&&rightTwin?tie[1]:tie[0],x,y,z,s,id,phase,cl,frizz,flex)
  if(take&&s.style==='lumi')rest=sa[n-1]
  if(!take||band+12>rest){
   n=1;band=-1
   if(fine)layWisp(add,x,y,z,edge)
   else if(baby){
    const side=x<0?-1:1
    const w=sin(phase)*3.6,forward=2+6*random(id+29)
    cubic(x+side*3,y-5,z+forward,x+side*(6+.47*w),y-14,z+forward+w,
          x+side*(4+.47*w),y-29,z+forward-5+w,12)
    cubic(x+side*3,y-40,z-4+w,x+side*4,y-55,z-8,x+side*3,y-65,z-11+w,14)
   }
   else if(s.style==='lumi'&&(bang||face)){
    lumiFringe(add,x,y,z,s,id,phase,bang,random)
    rest=sa[n-1]
   }
   else if(bang&&ponyFringe)sweepFringe(cubic,x,y,z,s,phase,cl,depth)
   else if(bang)curtain(x,y,z,s,id,phase,cl,depth,true)
   else if(!face&&(s.style==='straight'||bob))straight(add,cubic,x,y,z,s,id,phase,cl,depth)
   else if(!face&&design){
    const target=sculpt(design,add,cubic,x,y,z,s,phase,cl,frizz)
    rest=max(9,sa[n-1]*s.length/target)
   }
   else if(!face&&short)shortCut(add,cubic,x,y,z,s,phase,cl)
   else if(!face && s.style!=='source' && (c>-8&&b>278 || c>44&&b>262 || b>350&&c>-51))curtain(x,y,z,s,id,phase,cl,depth,false)
   else released(d,original?[dx,dy,dz]:null,r,a,b,c,s,face,phase,cl,frizz)
  }
  if(band<0&&!fine&&!baby)inflate(s)
  h.id[m]=id;h.group[m]=section;h.radius[m]=thick*.0005*(baby?.84:1)*(edge?(fine||!edge.short?edge.diameter:1-.37*edge.strength):1)
  p[base]=x;p[base+1]=y;p[base+2]=z
  const step=len[m]=rest/(K-1)
  pin[m]=band<0?0:min(K-1,Math.ceil((band+3)/step))
  let j=1
  for(let k=1;k<K;k++){
   const target=k*step,index=base+3*k
   while(j<n-1&&sa[j]<target)j++
   const f=(target-sa[j-1])/max(.0001,sa[j]-sa[j-1])
   p[index]=gx[j-1]+f*(gx[j]-gx[j-1])
   p[index+1]=gy[j-1]+f*(gy[j]-gy[j-1])
   p[index+2]=gz[j-1]+f*(gz[j]-gz[j-1])
   solveStep(p,index,step)
  }
  if(bob&&!h.hit[m]){
   bobEnd(h,m,s,phase,cl)
   for(let q=base+3;q<base+L;q+=3)solveStep(p,q,step)
  }
  settle(h,m,s,h.hit[m])
  if(s.style==='straight'&&!h.hit[m])straightShoulder(h,m,s,phase,cl)
  if(!pin[m]&&!h.hit[m]&&!design&&!short&&!bob&&s.style!=='straight'&&s.style!=='source')shoulder(h,m,s,phase,cl)
 }
 if(end===h.count)complete(h,s)
 return h
}
// Collective passes are run only when the last batch of roots is present.
// Keep strokes and the final contact projection replayable at any density.
export function complete(h,s){
 if(h.count>1536)pressure(h,s)
 for(const stroke of s.strokes)brush(h,stroke)
 if(h.count>1536){
  if(h.count<=16384)h.preContact=h.points.slice()
  h.contacts=resolveContacts(h,s)
 }
 clearLumi(h)
 return h
}
// Recompute only the new strokes on the pre-contact cache. Never let
// repeated pressure/repulsion passes creep into the rest shape during edits.
export function finishStroke(h,s,offset){
 if(!h.preContact)return
 h.points.set(h.preContact)
 for(let j=offset;j<s.strokes.length;j++)brush(h,s.strokes[j])
 h.preContact.set(h.points)
 h.contacts=resolveContacts(h,s)
 clearLumi(h)
}
// Brush in a bounded world-space neighbourhood. A recorded 3D stroke is
// density-independent. The proximal length constraints are never relaxed.
export function brush(h,stroke,start=0,end=h.count){
 if(stroke[8]===2)return sweepPalm(h,stroke,start,end)
 if(stroke[8]===3||stroke[8]===1)return styleStroke(h,stroke,start,end)
 const {points:p,len,pin,group}=h
 const [x,y,z,dx,dy,dz,R,mask,mode]=stroke
 const r2=R*R, mag=sqrt(dx*dx+dy*dy+dz*dz), scale=min(1,11/(mag+.0001))
 let changed=0
 for(let m=start;m<end;m++){
  if(!(mask>>group[m]&1))continue
  const b=m*L,limit=b+L
  let first=0
  for(let k=pin[m]+1;k<K;k++){
   const i=b+k*3
   const dist=sq(p[i]-x)+sq(p[i+1]-y)+sq(p[i+2]-z)
   if(dist>=r2)continue
   if(!first)first=i
   const t=sq(1-dist/r2)*ease((k-pin[m])/4)
   if(mode===0){
    const f=t*scale
    p[i]+=dx*f;p[i+1]+=dy*f;p[i+2]+=dz*f
   }
  }
  if(!first)continue
  changed++
  for(let i=first;i<limit;i+=3)solveStep(p,i,len[m])
 }
 return changed
}
export function measure(h,reference){
 let root=0,segment=0,length=0,tied=0,motion=0
 const p=h.points
 for(let m=0;m<h.count;m++){
  const base=m*L
  let total=0
  if(h.pin[m])tied++
  if(reference)for(let k=0;k<3;k++){
   root=max(root,abs(p[base+k]-reference[base+k]))
   motion=max(motion,abs(p[base+L-3+k]-reference[base+L-3+k]))
  }
  for(let i=base+3;i<base+L;i+=3){
   const d=sqrt(sq(p[i]-p[i-3])+sq(p[i+1]-p[i-2])+sq(p[i+2]-p[i-1]))
   segment=max(segment,abs(d-h.len[m]))
   total+=d
  }
  length=max(length,abs(total-h.len[m]*(K-1)))
 }
 return {count:h.count,tied,root,segment,length,motion}
}
