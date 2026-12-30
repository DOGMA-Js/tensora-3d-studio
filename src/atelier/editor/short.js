// Graduated cuts. The small nape feathers, temple sideburn, overlapping
// parietal layers and swept forelock each have their own guide family.
import {profile} from './profiles.js'
const {atan2,abs,min,max,sin,cos,round,PI}=Math
const mix=(a,b,f)=>a+(b-a)*f,e=t=>(t=min(1,max(0,t)),t*t*(3-2*t))
export function tailored(i,add,cubic,x,y,z,s,phase,cl,frizz){
 const pix=i===12,tip=16
 if(pix&&parted(cubic,x,y,z,s,phase,cl,frizz))return tip
 const grain=sin(phase)*1.22+.6*cos(phase*3)+.45*sin(cl)+frizz*.51
 const split=s.part*e((z+9)/63)+1.6*sin(.13*z)+1.33*grain
 const dx=x-split,d=abs(dx),side=dx>=0?1:-1
 const u=atan2(d*1.13,z-15)
 const lift=s.volume-12
 const wave=s.wave/(pix?15:9)
 const base=(PI-u)*side*5.4
 const g=round(base),off=base-g,flute=cos(6.28*off)
 const lock=sin(2.67*g+.4),step=cos(5.06*g+.3)
 const ridge=grain+1.9*flute+2.1*lock
 const rim=e((y-242)/92),depth=e((y-300)/89)
 const under=y<308+2*grain||y<332&&z<45&&cos(phase*2.7)>.42
 if(under){
  const ear=e((z-19)/22),taper=1-e((z-1)/25)
  const nape=e((15-z)/44),stripe=sin(x*.28+z*.17)
  const reach=(pix?19:15)+rim*(pix?45:36)+stripe*3+grain*2
  const h=min(y-7,max((pix?224:234)+stripe*3+grain,y-reach))
  const thick=e((h-218)/88)
  const tx=x*(1-(.20-.172*thick)*taper)+side*(2.7*thick+stripe+grain)
  const tz=z+(-6-10*rim)*(1-ear)*(1-nape)+nape*(3+11*(1-thick))+grain
  const X=mix(tx,side*(71+grain*.74+stripe*1.24),ear)
  const Y=mix(h,min(y-6,max(pix?252:265,y-54+grain*3)+stripe*4),ear)
  const Z=mix(tz,43+grain*1.7+stripe*3,ear)
  const b=3.4+rim*2.6+grain*.62+lift*.14
  cubic(x+side*b*sin(u),y-(y-Y)*.28,z-6+b*cos(u),
   X+side*b*sin(u),Y+(y-Y)*.37,Z-3+b*cos(u),X,Y,Z,22)
  return tip
 }
 const top=e((y-331)/70)
 const front=e((z-12)/64)*(1-e((d-36)/35))
 
 // Overlapping diagonal veil from the crown into the temple.
 // The shorter interior holds the swept exterior away from the ear.
 const wide=e((u-.48)/1.10)
 const blend=sin(phase*4.63+.28*cl)
 // A short, independently feathered occipital layer lies across
 // longer nape strands. Its two sides meet in a soft, staggered V.
 if(y>346&&z<24&&blend<-.24&&u>1.2){
  const sector=round((abs(x)+.23*z+grain)/12)
  const a=sin(3.62*sector+.36),bb=cos(5.23*sector)
  const radial=e((abs(x)-6)/67),rise=e((y-339)/69)
  const A=side*(8+27*radial+7*bb+grain)
  const H=287+22*rise+14*a+9*bb+3*grain+(pix?1:12)
  const B=-76+11*radial+6*a+grain*1.4
  const head=y+rise*(25+13*rise+lift+7*bb)+4*a+grain
  const M=side*(39+38*radial+8*bb+grain*1.5)
  const N=-78+43*radial-7*a+grain*1.3
  const middle=347+18*rise+10*bb+grain
  cubic(x+side*13,head+6,z+9,M-side*4,head-12,N+24,M,middle,N,21)
  cubic(M+side*3,middle-33,N-22,A+side*22,H+17,B-22-4*wave,A,H,B,17)
  return tip
 }
 const foil=y>325&&z> -28+16*blend&&z<92&&u<2.4+.29*blend&&
   (blend<.35||z>28||u<1.36)&&
   (u>.84+grain*.09||z<38||cos(3.35*phase+cl)>.43)
 if(foil){
  const tier=e((y-320)/82)
  const fan=e((z+30)/126),back=e((24-z)/62)
  const x1=abs(x),bow=e((x1-4)/60)
  const k=round((z+.44*x1+.19*y)*.081+.16*grain)
  const a=cos(2.5*k),b=sin(3.7*k),detail=1.05*grain+3.8*a
  const peak=y+lift*.8+detail+tier*(14+15*tier+(pix?8:5))+6*b+6*back
  const M=side*(77+9*wide+detail+5*tier-9*fan-13*back)
  const N=8+71*fan-18*wide+9*b+detail-38*back+4*blend
  const h=327+31*tier+(pix?3:10)+21*fan+9*b+detail-13*back
  const A=side*(48+25*fan+9*a+detail+8*wide-16*back)
  const B=-67+64*fan+12*b+detail-12*back
  const H=291+21*tier+10*fan+12*a+detail+(pix?6:16)+13*b-13*back
  cubic(x+side*(6-6*tier),peak+6,z+14,side*(54+17*wide-18*fan),peak+1-19*bow,N+26,M,h,N,22)
  cubic(M+side*(14+3*wave),h-31,N-24,A+side*(18+6*a),H-5,B+15,A,H,B,18)
  return tip
 }
 const fringe=z>32&&u<(pix?1.06:1.25)+grain*.062
 if(fringe){
  const near=1-e((d-4)/(pix?47:56))
  const t=e((z-43)/62)
  const k=round((dx+grain)*.093+(z-72)*.044)
  const a=sin(k*2.24+.7),b=cos(k*3.9+.3)
  const f=sin((dx+.47*z)*.58+1.2)
  const detail=1.55*f+2.2*b+grain
  const peak=y+(pix?20:25)+lift*.84+9*top+6.7*a+detail+near*5
  const cup=102+15*near+3*a+4*b+detail+lift*.42
  if(pix){
   const w=e((d+16+4*a)/50)
   const X=side*(17+61*w+7*a+10*(1-t)+detail)
   const Z=cup-84*w-11*(1-t)
   const Y=317+14*b+4*detail*.46+20*(1-t)+9*w
   const mid=mix(x,X,.52)
   cubic(x-side*(3+near*3),peak+2,z+7,mid-side*4,peak-2,mix(z,cup-23*w,.79),mid,peak-21,cup-31*w-9*(1-t),16)
   cubic(mid+side*(17+4*a)*wave,peak-41,cup-23*w+8,X-side*(14+6*b)*wave,Y+16,Z+21,X,Y,Z,22)
  }else{
   // A large asymmetric part rolls over the forehead before turning back.
   const loose=side===1&&z>81&&sin(phase*3)>-.42?e((z-81)/18)*(1-e((d-16)/21)):0
   const Z=mix(19+15*a+13*t,116+3*b,loose)+detail
   const X=side*mix(80+4*b,46+9*a,loose)+detail
   const Y=mix(361+8*a-9*(1-near),319+6*b,loose)+1.6*detail
   const mid=side*(25+34*(1-near)+5*a)+split*.38
   cubic(x-side*(3+4*near),peak+6,z+10,mid-side*22,peak+4,cup-45*(1-near)-10*(1-t),mid,peak-15,cup-42*(1-near)-14*(1-t),18)
   cubic(mid+side*33,peak-23,cup-21*(1-near),X+side*(14+3*wave),Y-34+74*loose,Z+43,X,Y,Z,21)
  }
  return tip
 }
 const back=e((u-1.61)/1.40)
 const tier=e((y-306)/98)
 const origin=atan2(abs(x)+.1,z-17)
 const a=origin+.049*lock+.026*grain
 const az=min(PI+.21,a+(.31+.38*tier+.21*step)*(1-.67*back))
 const topH=y+top*top*(28+lift+ridge+(pix?7:5))+front*9+ridge
 const Y=min(y-24,268+9*step+1.4*ridge+15*top-27*back-(pix?4:0))
 const [rx,rz]=profile(i,((pix?431:440)-Y)/(pix?209:210))
 const X=side*sin(az)*(rx*74+2*lock+grain)
 const Z=16+cos(az)*(rz*93+ridge)-6
 const b=max(.2,sin(a)),h=mix(topH,Y,.47)+2*tier
 const [w,v]=profile(i,((pix?431:440)-h)/(pix?209:210))
 const r=side*(w*92+ridge+lift*.46+4*top)
 const midA=mix(a,az,.31)-.15*top*back+.056*blend
 const M=r*sin(midA),N=17+cos(midA)*(v*101+ridge+3+lift*.35)
 const x0=x+side*(6+9*top)*b,z0=z+cos(a)*(6+8*top)+7*top
 cubic(x0,topH+5,z0,M+side*5*b,topH-20,N+27*(1-back)+16*back,M,h,N,18)
 cubic(M+side*3*b,h-13,N-9,X+side*(7+5*wave)*sin(az),Y+16,Z-13*back+6,X,Y,Z,16)
 return tip
}
// Pixie. One parting, two swept forelocks and a staggered stack of
// backward-running layers. Model axes are +Y up, +Z toward the forehead.
function parted(cubic,x,y,z,s,phase,cl,frizz){
 const a=abs(x),v=s.volume-12,wave=s.wave/15
 const grain=sin(phase)+.49*cos(phase*3)+.35*sin(cl)+frizz*.43
 const seam=s.part*e((z+18)/64)+1.06*sin(z*.102)+grain*.72
 const d=abs(x-seam),side=x>=seam?1:-1
 const u=e((y-310)/94)
 const rand=sin(phase*4.18+cl*.46)
 const root=side*x
 const pat=sin(2.43*side+.105*z+.17*d)
 // Leave a pointed curtain on each side. The inner strands turn back
 // in at the ends, away from the bridge of the nose. Widen gradually
 // in the next locks, then blend the temples into the side sweep.
 if(z>62+7*rand&&d<37+4*rand+.13*(z-82)){
  const m=e((d+4+.7*grain)/43),depth=e((105-z)/42)
  const strand=(d+.08*(z-80)+.68*grain)/8.3
  const lock=round(strand),r=strand-lock
  const bend=sin(3.56*lock+.9*side),lift=cos(4.95*lock+.7*side)
  const grain2=grain*.68+cos(r*6.28)*1.37+lift*1.9
  const inside=1-e((d-2)/17)
  const crest=402+depth*18+v*.64-20*m+3*bend+4*lift+grain2+4*side+3*inside
  const lip=119+5*depth+v*.46-14*m+3*lift+grain2
  const tipLock=lock*.81+strand*.19
  const outer=e((d-8+12*depth)/32)
  const X=seam*side*.55+27+35*m+9*depth+4*bend+grain2
  const H=372-16*m+8*depth+3*lift+grain2
  const Z=lip+9-9*m
  const tip=side*seam*.43+12+9.15*tipLock+21*outer+3*bend+grain*.62+9*depth+8*abs(r)
  const Y=319+6*lift+4*bend+10*depth+2*side+grain-4*outer+23*abs(r)-10*inside+3*rand
  const B=113-53*outer+4*bend+grain2
  const T=mix(root,X,.61)-depth
  const lead=10+4*m
  cubic(x+side*(1-3*depth),crest-5,z+5,
    side*(T-lead),crest+10,lip-25,side*T,crest-3,lip-12,15)
  cubic(side*(T+10),crest-15,lip+1,
    side*(X-4),H+16,Z+1,side*X,H,Z,12)
  cubic(side*(X+5),H-20,Z-1,
    side*(tip+5+5*wave-22*outer),Y+8,B+11+11*outer,side*tip,Y,B,15)
  return true
 }
 // Temporal hair flows backwards in shallow S arcs, not down from
 // a single horizontal rim. Stagger the distance travelled by layer.
 // Temple filaments tuck behind the forelock into the swept panel.
 if(z>52&&y>317&&d>25+3*grain&&d<71&&rand<.89){
  const fan=e((d-27)/40),rise=e((y-328)/62)
  const lock=sin(d*.28+.15*z+side*.6)
  const detail=3.4*lock+grain
  const H=342+rise*15+detail
  const Z=86+22*(1-fan)+detail
  const X=69+11*fan+detail
  const A=81+6*rise+1.0*detail
  const B=27+20*fan+6*lock+2*grain
  const Y=305+rise*17+6*lock+2*detail
  cubic(x+side*4,y+12+rise*12+v*.47,z+9,side*(X-13),H+24,Z+15,side*X,H,Z,17)
  cubic(side*(X+13),H-24,Z-14,side*(A+6),Y-7,B+28,side*A,Y,B,18)
  cubic(side*(A-2),Y+4,B-10,side*(A-6),Y+17+wave*5,B-30,side*(A-12),Y+11+wave*5,B-57,14)
  return true
 }
 if(y>366&&z> -10&&z<69&&d<58&&rand<-.33){
  const f=e((z+10)/79),height=e((y-368)/39)
  const arch=sin(z*.221+.138*root+side)
  const trace=grain+4*arch+.18*(root-22)
  const crest=y+height*(24+v*.74+5*side)+8+trace*.6
  const M=side*(64+13*(1-f)+trace)
  const H=379+height*10+4*side+4*arch-15*(1-f)
  const N=25+61*f+trace
  const T=side*(89+trace*.74+3*wave),U=329+11*arch+trace+16*f,V=-8+41*f+trace
  cubic(x+side*6,crest+6,z+8,M-side*19,crest+2,N+12,M,H,N,19)
  cubic(M+side*19,H-28,N-13,T-side*4,U+6,V+21,T,U,V,16)
  cubic(T+side*3,U-6,V-20,T-side*11,U+4,V-39,T-side*26,U+7+9*arch,V-57,14)
  return true
 }
 const band=y>315+4*rand&&z> -17+11*rand&&
    (z>28||a>26+5*rand||rand>.18)
 if(band){
  const U=e((y-301)/102)
  const f=(z+.28*root+.16*y+grain*1.15)/11.6
  const k=round(f),j=f-k
  const lift=sin(2.51*k+.32*side),bend=cos(4.71*k+.58*side)
  const detail=1.47*cos(6.28*j)+.9*grain+3.6*bend+2*pat
  const near=e((z-26)/60),back=1-e((z+20)/52)
  const start=1-e((a-5)/59)
  const peak=y+U*(7+u*9+15*start+v*.86+5*lift)+detail+3*rand
  const A=76+12*U-10*near+3*bend+detail-19*back
  const H=314+58*U+12*near+9*lift+1.12*detail
  const Z=11+75*near-36*back+detail+6*bend
  const T=82+14*U-15*back+detail+3*lift
  const h=306+37*U+8*near+11*lift+detail
  const N=-34+59*near-26*back+11*bend
  const X=45+18*near+4*bend+2*U-22*back+detail
  const B=-68+37*near-11*back+8*bend+grain
  const Y=290+34*U+15*near+12*lift+6*bend+detail+6*wave
  // Forward at the roots, then through the ridge above the ear.
  cubic(x+side*(7-4*start),peak+3,z+6+8*U,
   side*(A-19),H+25+11*start,Z+25,side*A,H,Z,18)
  cubic(side*(A+12),H-18-9*start,Z-20,
   side*(T+2),h+1,N+17,side*T,h,N,13)
  cubic(side*(T-2),h-1,N-17,
   side*(X+9+3*wave),Y-1,B+12,side*X,Y,B,12)
  return true
 }
 return false
}
