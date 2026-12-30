// Long layered straight cut. All distances in head-local millimetres.
import {solveStep} from './surface.js'
const {sin,cos,atan2,abs,max,min}=Math
const ease=x=>(x=min(1,max(0,x)),x*x*(3-2*x))

// Taper the lower layers because nape roots start much lower than crown
// roots. This dry-cut length is invariant under brush, gravity and lift.
export function straightLength(x,y,z,s,id,phase){
 const layer=365-y
 const side=ease((abs(x)-7)/68)
 const raw=layer+(41-10*ease((z-17)/45))*side-11*ease((294-y)/60)+10*sin(phase*4)+9*cos(phase)
 const trim=max(0,raw)*ease((s.length-18)/27)
 return s.length*10-trim
}

// The central part ends on the upper surface. From the crown back, both
// position and tangent are continuous through the centre of the nape.
export function straight(add,cubic,x,y,z,s,id,phase,cl,depth){
 const cap=ease((y-294)/109),fore=ease((z-40)/68),nape=ease((294-y)/76)
 const seam=s.part*(.64+.36*fore)+1.4*sin(.096*z)+2.2*sin(phase)+.7*sin(.31*z)
 const dx=x-seam*ease((z+30)/48)*cap
 const baseZ=24-10*cap
 const theta=atan2(dx*(1.18-.22*cap*ease((25-z)/35)),z-baseZ)
 // Deflect only near the brow. Softer flyaways around this edge break
 // up the face-framing line without creating a seam in the back.
 const edge=(1-ease(abs(theta)/.95))*fore, side=theta<0?-1:1
 const vortex=(1-ease((dx*dx+(z-baseZ)**2)/1230))*cap
 const a=theta+side*.754*(1-ease(abs(theta)/1.85))+.21*vortex
 const ax=sin(a),az=cos(a)
 const lock=sin(16*a+.024*y)+.4*cos(27*a-.032*y)+.25*sin(cl)
 const fibre=sin(phase)*1.35+.52*cos(3*phase)
 const loft=(1+.21*vortex)*cap*s.crown*(1-fore)+ease((y-322)/63)*s.crest*fore
 const thick=s.volume*.55+cap*11+loft*.49+lock*1.5+fibre
 const veil=edge*(7+4*cos(phase*2)+2.5*lock+6*ease((y-363)/19)+4*sin(.12*z)+2*side)
 const X=ax*(80+thick-16*nape)+.86*fibre-side*veil
 const Z=22+az*(96+thick-14*nape)+1.4*fibre+edge*8
 const Y=min(298+fore*12,y-32)
 const margin=ease((y-306)/85)*(.71+.29*ease((abs(X-x)+abs(Z-z)-8)/42))
 const peak=loft*(.84+lock*.045+.26*(1-ease(abs(dx)/60)))+3*cap
 const vx=X-x,vz=Z-z,vy=Y-y
 const rise=peak*margin
 const f=.24+.046*margin
 const bx=x+vx*f,bz=z+vz*f+fore*(5+.21*peak)
 const by=y+rise+.19*vy*(1-margin)
 const under=cap*(1-ease((abs(dx)-3)/18))*ease((z+23)/33)
 cubic(x+vx*.05-side*under*8-az*vortex*7,y+.78*rise+.07*vy*(1-margin),z+vz*.05+fore*.2*peak+ax*vortex*6,
       x+vx*.13-side*under*3-az*vortex*4,by-.063*vy*(1-margin),bz-vz*.1,bx,by,bz,10)
 cubic(x+vx*.71,by+.32*vy*(1-margin),bz+vz*.41,
       X,Y-.57*vy,Z,X,Y,Z,14)
 // Extend under gravity until the shoulder pass takes over.
 for(let j=1;j<=12;j++){
  const q=ease(j/11)
  add(X+q*(edge*side*(10+3.5*lock)+ax*1.9),Y-(j===12?619:j*8),Z-q*(edge*8+2))
 }
}

// Low, continuous shoulder envelope. The side locks glide around the
// shoulder rim without abruptly sending neighbouring points to opposite
// sides of the body. A clear vertical guide remains essentially vertical.
const L=195
export function straightShoulder(h,m,s,phase,cl){
 const p=h.points,b=m*L,step=h.len[m],end=b+L
 let i=b+3
 while(i<end&&p[i+1]>267)i+=3
 if(i+3>=end)return
 const x=p[i],y=p[i+1],z=p[i+2]
 const cap=ease((p[b+1]-264)/143)
 const u=atan2(x,z)
 const lock=sin(13*u+.027*p[b+1])+.68*cos(7*u)
 const strand=sin(phase)*1.3+.4*cos(3.3*phase)
 const shell=cap*7+1.5*lock+strand
 const A=132+shell,B=102+shell
 const adjZ=z+6+min(1,abs(x)/80)*.82*(z+17)*(1-ease((abs(z+17)-5)/87))
 const nx=x/A,nz=adjZ/B
 const r=max(.1,(abs(nx)**3.1+abs(nz)**3.1)**(1/3.1))
 const stretch=max(1,1/r)
 const forward=ease((z-52)/43)*(1-ease((abs(x)-64)/36))
 const reveal=(x<0?-1:1)*forward*(19+5*lock+2*sin(phase)+5*sin(23*u+.8*cap))
 const targetX=x*stretch+reveal
 const targetZ=adjZ*stretch-6
 const dx=targetX-x,dz=targetZ-z
 const rise=y-124-6*sin(cl*.73)-5*lock
 const wave=s.wave*.53
 const drift=sin(phase*.74+cl)+.42*sin(phase*2.2)
 const fly=s.loose*.01*(.3+2*(.5+.5*sin(phase*2.1+1))**12)
 const f=sin(u)
 for(i+=3;i<end;i+=3){
  const Y=p[i-2]-step,distance=y-Y
  const drape=ease(distance/rise),free=ease((102-Y)/210),on=ease(distance/80)
  const sway=wave*sin(distance*.020+lock)+3.2*sin(distance*.015+lock)+drift*1.9+fly*8*sin(distance*.024+phase)
  const flutter=wave*cos(distance*.020+lock)+2.2*cos(distance*.017+lock)+drift+fly*5*cos(distance*.019+phase)
  p[i]=x+dx*drape*(1-.18*free)+on*(sway+f*(.75+free*(drift*4.5-3)))+reveal*ease(distance/60)*(1-drape)*.33
  p[i+1]=Y
  p[i+2]=z+dz*drape+on*(flutter+free*2*drift)
  solveStep(p,i,step)
 }
}
