// Sampled directly from Lumi Studio 30 / Stride 26, Y in metres.
// The S12 support height repeats on each half-stride. Grip is phase-opposed.
const height=[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0047, 0.038, 0.0943, 0.1626, 0.2039, 0.1974, 0.1852, 0.1665, 0.1426, 0.1146, 0.079, 0.0416, 0.0144];
const grip=[0.4942, 0.7234, 0.9056, 0.9951, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.9552, 0.8232, 0.626, 0.4041, 0.1996, 0.0566, 0.0009, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0123, 0.1024, 0.2729];
function at(values,t){
 const i=Math.floor(t),a=values[i%values.length],b=values[(i+1)%values.length];
 return a+(b-a)*(t-i);
}
export function sprintAt(phase){
 const f=phase*48;
 return {height:at(height,f),grip:[at(grip,f),at(grip,f+24)]};
}
// Original Lumi hands21 curvature, in Runner 12 coordinates.
function ease(x,lo,hi){
 const u=Math.max(0,Math.min(1,(x-lo)/(hi-lo)))
 return u*u*(3-2*u)
}
const mix=(a,b,t)=>a+(b-a)*t

// Preserve arc length along each phalanx. The three knuckles have distinct
// centres and finite bend radii, leaving straight sections between them.
export function sample(dst,k,side,x,y,z,nx,ny,nz,grip){
 const a=Math.abs(x),hand=-z
 const web=ease(a,.687,.720)
 const thumb=ease(z,-.036+.013*web,-.001-.011*web)*(1-ease(a,.744,.756))
 const base=ease(a,.674,.732)*thumb
 // Blend across the shared web. The little finger separates earlier.
 const width=.0095
 const spread=Math.max(0,a-.719)
 const mid=ease(hand,.043-width,.043+width)
 const ring=ease(hand-.064*spread,.0602-width,.0602+width)
 const tiny=.009-.0087*ease(a,.719,.752)
 const little=ease(hand-.165*spread,.074-tiny,.074+tiny)
 const origin=.718+.001*mid-.004*ring-.0036*little
 const y0=1.382+.0025*mid-.0006*ring-.00085*little
 const bend=grip*(1-thumb)
 let X=origin,Y=y0,angle=0,c=1,s=0,at=origin
 if(a>origin){
   for(let j=0;j<3;j++){
     const start=j===0?origin:j===1 ? .745+.005*mid-.006*ring-.011*little:.777+.004*mid-.010*ring-.015*little
     const end=j===0 ? .743+.001*mid-.004*ring-.009*little:j===1 ? .771+.004*mid-.008*ring-.015*little:.795+.005*mid-.010*ring-.018*little
     const gap=Math.max(0,Math.min(a,start)-at)
     X+=c*gap;Y-=s*gap
     if(a<=start)break
     const d=Math.min(a,end)-start
     // A relaxed running grip. The index leaves room for the opposed thumb.
     const flex=j===0 ? 1.232+.072*mid+.012*ring+.019*little :
                j===1 ? 1.438+.070*mid-.009*ring : .850+.032*mid-.027*ring
     const curve=bend*flex/(end-start)
     const turn=angle+curve*d,co=Math.cos(turn),si=Math.sin(turn)
     if(curve>1e-6){X+=(si-s)/curve;Y+=(co-c)/curve}
     else {X+=c*d;Y-=s*d}
     angle=turn;c=co;s=si;at=end
     if(a<=end)break
     if(j===2){X+=c*(a-end);Y-=s*(a-end)}
   }
   X+=s*(y-y0);Y+=c*(y-y0)
 }else {X=a;Y=y}
 let Z=z,dx=side*nx*c+ny*s,dy=ny*c-side*nx*s,dz=nz
 if(base>0){
   // Opposition crosses the side of the index without hinging the whole
   // palm. Releasing the thumb also rotates it away from the index.
   const ip=ease(a,.705,.740)
   const flex=base*mix(-.122,.137+.236*ip,grip)
   const turn=base*mix(-.183,.071+.195*ip,grip)
   const cf=Math.cos(flex),sf=Math.sin(flex),ct=Math.cos(turn),st=Math.sin(turn)
   const px=X-.681,py=Y-1.373,pz=Z+.013,along=cf*px+sf*py
   X=.681+ct*along+st*pz;Y=1.373+cf*py-sf*px;Z=-.013+ct*pz-st*along
   const v=cf*dx+sf*dy
   dy=cf*dy-sf*dx;dx=ct*v+st*dz;dz=ct*dz-st*v
 }
 dst[k]=side*X-x;dst[k+1]=Y-y;dst[k+2]=Z-z
 dst[k+3]=side*dx;dst[k+4]=dy;dst[k+5]=dz
}

