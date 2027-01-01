import * as T from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {K,L} from './groom.js'
import {retarget} from './rebind.js'
import {enableFibers,fiberIndex} from './fibers.js'
import {coverage} from './coverage.js'
// Estimate light transmittance through the posed layers once per groom.
// Pack the result into unused high bits in the existing WebGL data texture.
// No extra draw, texture lookup or CPU voxelization during live streaming.
function occlusion(h){
 // Lumi extends below the original -222 mm grid. Include the tips at 80 cm.
 const originY=h.style==='lumi'?140:37, rows=originY+87
 const p=h.points, D=86, Q=D*rows, grid=new Float32Array(Q*D)
 const inv=1/6, lim=1/6**3, n=h.count*K
 function weight(x,y,z,v){
  const X=Math.floor(x),Y=Math.floor(y),Z=Math.floor(z)
  if(X<0||X>=D-1||Y<0||Y>=rows-1||Z<0||Z>=D-1)return 0
  x-=X;y-=Y;z-=Z
  let k=X+D*Y+Q*Z
  if(v){
   const a=v*(1-z),b=v*z
   grid[k]+=a*(1-x)*(1-y);grid[k+1]+=a*x*(1-y);grid[k+D]+=a*(1-x)*y;grid[k+D+1]+=a*x*y
   k+=Q
   grid[k]+=b*(1-x)*(1-y);grid[k+1]+=b*x*(1-y);grid[k+D]+=b*(1-x)*y;grid[k+D+1]+=b*x*y
   return 0
  }
  const t=k+Q
  return (1-z)*((1-y)*(grid[k]*(1-x)+grid[k+1]*x)+y*(grid[k+D]*(1-x)+grid[k+D+1]*x))+
   z*((1-y)*(grid[t]*(1-x)+grid[t+1]*x)+y*(grid[t+D]*(1-x)+grid[t+D+1]*x))
 }
 const shade=new Uint8Array(n)
 for(let j=0,k=0;j<n;j++,k+=3){
  weight(p[k]*inv+43,p[k+1]*inv+originY,p[k+2]*inv+43,h.len[(j/K)|0]*3072/h.count*lim)
 }
 for(let j=0,k=0;j<n;j++,k+=3){
  let x=p[k],y=p[k+1],z=p[k+2]-17
  const a=Math.max(0,y-302),q=1.08/Math.sqrt(x*x+z*z+a*a+1)
  const u=x*q,v=.32+a*q,w=z*q
  x=x*inv+43;y=y*inv+originY;z=(z+17)*inv+43
  const d=weight(x+u,y+v,z+w,0)+.77*weight(x+2.55*u,y+2.55*v,z+2.55*w,0)+.44*weight(x,y+2.8,z,0)
  shade[j]=Math.round(63*d/(d+.21))
 }
 return shade
}
const vertexShader=`

#ifdef HAIR_FIBERS
 varying vec4 fiberFilter;
 varying vec2 lockTone;
#endif
uniform sampler2D data;
uniform float widthMM;
uniform float boost;
uniform float layers;
varying vec3 tangentV;
varying vec3 ns;
varying vec4 info;
varying float opacity;
varying float loft;
uniform float shaped;
varying float occl;
varying float streak;
vec4 pt(int i){return texelFetch(data,ivec2(i%1024,i/1024),0);}
#ifdef HAIR_FIBERS
uniform float fiberPixels;
float spinSeed(float x){return fract(52.982*fract(.06711*x+.00584));}
// Walk the original bent curve by fractional sample number. Children end
// at different lengths; no child starts off the scalp or changes a pin.
vec3 fiberPoint(int root,int row,float reach,vec3 fan,vec3 wave,float phase){
 float u=max(0.,float(row-1)/64.);
 float s=row<2?float(row):1.+64.*u*reach;
 int k=min(64,int(s));
 vec3 p=mix(pt(root+k).xyz,pt(root+k+1).xyz,s-float(k));
 float bloom=smoothstep(0.,.048,u)*(.82+.18*u);
 return p+bloom*(fan*(1.+.17*sin(phase+13.*u))+wave*sin(phase+6.5*u));
}
#endif

void main(){
 // Each preview strip begins at the actual barycentric surface anchor.
 // Side filaments taper back into the same simulated shaft near its root.
 int ribbon=gl_VertexID/2;

#ifdef HAIR_FIBERS
 int follicle=ribbon/660,slot=(ribbon/66)%10;
 int size=slot<1?1:slot<3?2:slot<6?3:4;
 int member=slot-size*(size-1)/2;
 int layer=0;
#else
 int follicle=ribbon/594, layer=(ribbon/66)%9;
#endif
 int j=ribbon%66, i=follicle*66+j;
 float side=(gl_VertexID%2==0)?-1.:1.;
 vec4 p=pt(i);
 float f=max(0.,float(j-1)/64.);
 vec3 tangent=pt(i+(j==65?0:1)).xyz-pt(i-(j==0?0:1)).xyz;

#ifdef HAIR_FIBERS
 int root=follicle*66;
 vec3 anchor=pt(root).xyz;
 float groupSeed=fract(pt(root+2).w);
 float individual=spinSeed(537.13*groupSeed+float(member)*9.73);
 float phi=6.283185*(groupSeed+float(member)/float(size)+.12*(individual-.5));
 vec3 normal=normalize((anchor-vec3(0.,305.,25.))/vec3(6000.,10600.,8800.));
 vec3 axis=abs(normal.y)<.92?vec3(0,1,0):vec3(1,0,0);
 vec3 right=normalize(cross(normal,axis)),up=cross(normal,right);
 float fine=pt(root).w<0.? .48:1.;
 float spread=fine*clamp(widthMM*2.18,.47,1.57)*(.73+.48*individual);
 vec3 fan=(cos(phi)*right+sin(phi)*up)*spread*(member==0?0.:1.);
 vec3 wave=(cos(phi)*up-sin(phi)*right)*spread*(member==0?0.:.28);
 float reach=member==0?1.:.902+.091*individual;
 p.xyz=fiberPoint(root,j,reach,fan,wave,phi);
 tangent=fiberPoint(root,min(65,j+1),reach,fan,wave,phi)-fiberPoint(root,max(0,j-1),reach,fan,wave,phi);
 // Continuous fields in rest scalp coordinates, independent of the camera
 // and of tip motion. Break up the sheen of neighbouring locks.
 vec3 q=anchor*.32;
 float a=dot(q,vec3(.77,.41,.52))+1.2*sin(.65*q.y+.38*q.z);
 float b=dot(q,vec3(-.38,.64,.53))+.65*sin(.8*q.x);
 lockTone=vec2(.53*sin(a)+.29*cos(1.61*b)+.18*sin(b-1.3*a),
               .59*cos(.71*a+.62*b)+.41*sin(1.12*b));
#endif
 tangentV=normalize(mat3(viewMatrix)*tangent);
 // The two texels preceding the rest of each strand carry per-root
 // data. Streamed poses change xyz only. Negative rim marks a fine wisp.
 float line=pt(follicle*66).w;
 float gauge=pt(follicle*66+1).w;
 bool rear=gauge<0.;
 bool lowerEdge=gauge< -2.;
 gauge=abs(gauge)-(lowerEdge?2.:0.);
 float softness=abs(line);
 bool wisp=line<0.;
 p.w=j<2?pt(follicle*66+2).w:p.w;
 occl=floor(p.w/128.)/63.;
 p.w=mod(p.w,128.);
 float rnd=fract(p.w);
#ifdef HAIR_FIBERS
 rnd=fract(.72*individual+.28*groupSeed);
#endif
 float kind=mod(floor(p.w*.5),4.);
 float region=floor(p.w*.125)/15.;
 float thick=boost*region;
 float face=step(.5,kind);
 ns=mat3(viewMatrix)*normalize((p.xyz-vec3(0.,305.,25.))/vec3(72.,112.,94.));
 vec3 v=(viewMatrix*vec4(p.xyz,1.)).xyz;
 vec2 edge=vec2(-tangentV.y,tangentV.x);
 edge/=max(length(edge),.001);
 // Ambient occlusion from the approximate scalp and neighbouring layers.
 vec3 skull=(p.xyz-vec3(0.,305.,25.))/vec3(79.,106.,96.);
 float depth=length(skull);
 loft=mix(smoothstep(.96,1.28,depth),.56,smoothstep(13.,116.,305.-p.y));
 streak=0.;
 if(shaped>.0){
  vec3 origin=pt(follicle*66).xyz;
  float k=origin.x*.23+origin.z*.14+1.5*sin(origin.y*.20);
  streak=.57*sin(k)+.28*sin(1.83*k)+.15*cos(.61*origin.z);
  ns=mat3(viewMatrix)*normalize((p.xyz-vec3(0.,min(305.,p.y),17.))/vec3(84.,112.,96.));
 }
 float scale=1.+thick*.56*(1.-smoothstep(.046,.31,f));
 opacity=1.;
 float rimWidth=clamp(.68/widthMM,.96,1.85);
 if(layer>0){
  // Stable hair-space offsets. Neighbouring fibres share the parent bend,
  // fan on the scalp tangent and taper back to the guide. No skin overlay.
  bool bridge=layer>=5;
  float outer=step(2.5,float(bridge?layer-4:layer));
  float fineLayer=layers*(layer<=2&&!wisp?1.:0.);
  float taper=1.-smoothstep(.056+fineLayer*.10,.245+outer*.05+.40*fineLayer,f);
  float dir=float(layer%2)*2.-1.;
  vec3 a=pt(follicle*66).xyz;
  vec3 N=normalize((a-vec3(0.,305.,25.))/vec3(6000.,10600.,8800.));
  vec3 t=pt(follicle*66+3).xyz-a;
  vec3 wing=cross(N,t);
  if(dot(wing,wing)<1e-6)wing=cross(N,vec3(.81,.51,.32));
  wing=normalize(wing);
  float m=sin(60.*rnd+dir*3.82+outer*1.73);
  vec3 across=wing+.31*m*cross(N,wing);
  float k=(.46+.54*smoothstep(0.,.056,f))*(1.+.18*m+.16*sin(20.*f+8.*rnd));
  float spacing=mix(.33+1.52*widthMM,.83+2.25*widthMM,outer)*k;
  if(softness>0.&&!wisp){
   // Break the parallel rake marks on the temples. Vary the spread
   // with level of detail, keeping each offset in the scalp tangent.
   float sweep=softness*(.29+.71*smoothstep(.0,.036,f));
   spacing+=sweep*(1.12+3.98*widthMM)*mix(.58,1.35,outer)*(.89+.21*m);
   across=wing+.21*m*cross(N,wing);
   float reach=(.65+.35*cos(16.*rnd))*sweep;
   vec3 flank=vec3(0.,-1.,.32);
   flank-=N*dot(N,flank);
   v+=mat3(viewMatrix)*(flank*reach*(2.8+outer*2.9)*sin(16.*min(.196,f)))*taper;
  }
  // Four sparse-LOD strands fill the spaces between families. These
  // have narrower bases and roll back into the shaft near the surface.
  if(bridge){
   float t0=fract(19.*rnd+.174*float(layer));
   spacing*=(.50+.48*t0);
   spacing+=1.05*outer;
   across=wing+.19*sin(m*6.)*cross(N,wing);
   vec3 drop=vec3(0.,-1.,.38);
   drop-=dot(drop,N)*N;
   v+=mat3(viewMatrix)*(drop*softness*(3.+4.2*t0)*sin(min(3.14159,f*14.4))*taper);
  }
  // A soft secondary filament follows the same short guide down the
  // neck. Keep it close to the parent and taper it out before the tip.
  if(rear&&wisp&&layer<=2){
   taper=1.-smoothstep(.29,.72,f);
   spacing=(.11+.69*smoothstep(.0,.48,f))*(.86+.23*m+.27*dir);
   across=wing+.14*m*cross(N,wing);
  }
  if(rear&&!wisp){
   vec3 down=vec3(0.,-1.,.18);
   down-=N*dot(down,N);
   v+=mat3(viewMatrix)*(down*softness*(.56+.44*m)*sin(3.14159*min(1.,f*8.2))*taper*4.9);
  }
  if(fineLayer>.0){
   float far=smoothstep(.08,.36,f);
   spacing=mix(spacing,1.28+.55*m,far);
   across=mix(across,normalize(wing+.25*m*t),far);
  }
  vec3 lift=N*mix(.0,.26,smoothstep(.0,.03,f));
  v+=mat3(viewMatrix)*(dir*spacing*across+lift)*taper;
  scale=taper*mix(mix(.43,.84,thick),.66*thick,outer);
  if(widthMM<.247)scale*=min(1.,thick*5.);
  if(fineLayer>.0)scale=max(scale,.47*taper);
  rnd=fract(rnd+dir*.17+(bridge?.39:0.));
 }
 if(softness>0.){
  float proximal=1.-smoothstep(.008,.115+.06*rnd,f);
  float fineLOD=smoothstep(.32,.77,widthMM);
  proximal=mix(proximal,1.-smoothstep(.015,.16+.12*rnd,f),fineLOD);
  if(face<.5)scale*=1.-.36*fineLOD*proximal*softness;
  if(!wisp&&face>.5)scale*=mix(1.,.89-.52*fineLOD,softness);
  if(wisp){
   // Taper to individual fine tips. Adjacent flyaways start together and
   // fan apart, leaving no blunt bristle at the hairline.
   scale=clamp(gauge,.14,.87)*(1.04+.41*rnd)*(1.-.94*pow(f,1.46))*min(1.12,rimWidth*.89);
   opacity=(.68+.27*rnd)*(1.-.41*smoothstep(.45,1.,f));
   if(rear){
    opacity*=.75+.21*smoothstep(.03,.52,f);
    scale*=1.-.31*fineLOD;
   }
   if(layer>0){
    if(rear&&layer<=2){
     scale*=.77*(1.-smoothstep(.17,.72,f))*min(1.,boost);
     opacity*=.52;
    }else scale*=.39*(1.-smoothstep(.03,.208,f))*min(1.,boost*5.);
   }
  }else{
   float emerge=smoothstep(0.,.015+.046*rnd,f);
   float baseSoft=softness*proximal;
   opacity=1.-baseSoft*(.63-.36*emerge+.09*rnd);
   opacity*=1.-softness*face*(.09+.21*fineLOD);
   if(rear)opacity*=1.-baseSoft*(.33+.13*fineLOD);
   // When fewer nape wisps are released, blend the remaining tied shafts
   // into the edge over slightly different distances. Anchors stay put.
   if(lowerEdge&&!wisp){
    float soft=softness*(1.-smoothstep(0.,.022+.037*fract(rnd*13.78),f));
    opacity*=1.-.59*soft;
    scale*=1.-.35*soft;
   }
   if(layer>0)opacity*=1.-.29*baseSoft;
   scale*=mix(1.,(.34+.49*emerge)*clamp(gauge,.33,1.1),baseSoft);
   if(layer>0)scale*=mix(1.,.65+.29*emerge,baseSoft);
  }
 }
 if(layer>=5){
  scale*=softness*clamp(boost,0.,1.)*(wisp?0.:.76);
  opacity*=.72;
 }
#ifdef HAIR_FIBERS
 float halfWidth=scale*widthMM*(.73+rnd*.48)*mix(1.,.68,face)*
  (j==0?.16:.58+.42*smoothstep(.0,.025,f))*(1.+.35*(1.-face)*(1.-smoothstep(.03,.28,f)))*(1.-.96*pow(f,4.0));
 // Expand geometry only for sampling. Integrate the actual strip in pixels.
 float unitMM=length(modelViewMatrix[0].xyz);
 float px=.5*fiberPixels*projectionMatrix[1][1]*unitMM;
 // Keep a continuous central shaft when a clump projects below one pixel.
 float balance=member==0?1.:size==2?.72:size==3?.62:.54;
 if(!wisp)balance*=1.+.22*(1.-smoothstep(.15,.95,f));
 float radius=max(0.,halfWidth*balance*(.86+.28*individual));
 float widthPx=radius*px;
 // Avoid a uniform see-through band at the ends of long locks as the
 // sample frequency falls. Keep fine fringe and scalp attachment unmodified.
 if(member==0&&!wisp&&face<.5&&layers<.5){
  float taper=1.-smoothstep(.81+.11*groupSeed,1.,f);
  float floorPx=.49*taper*smoothstep(.015,.16,f);
  widthPx=max(widthPx,min(floorPx,2.3*widthPx));
 }
 float support=widthPx+.71;
 fiberFilter=vec4(side*support,widthPx,abs(edge));
 v.xy+=edge*side*(support/max(.0001,px));
#else
 v.xy+=scale*side*edge*widthMM*(.73+rnd*.48)*mix(1.,.68,face)*
  (j==0?.16:.58+.42*smoothstep(.0,.025,f))*(1.+.35*(1.-face)*(1.-smoothstep(.03,.28,f)))*(1.-.96*pow(f,4.0));
#endif
 info=vec4(side,f,rnd,mod(floor(p.w),2.));
 gl_Position=projectionMatrix*vec4(v,1.);
}
`
const fragmentShader=`

#ifdef HAIR_FIBERS
 varying vec4 fiberFilter;
 varying vec2 lockTone;
#endif

#ifdef HAIR_FIBERS
// CDF of a pixel square projected onto the ribbon normal. The projection
// is triangular for a diagonal, uniform when aligned to an axis.
uniform float fiberMSAA;
float pixelArea(float x,vec2 n){
 float a=max(max(n.x,n.y),.70710678),b=min(n.x,n.y);
 float r=abs(x),tail=max(.5*(a+b)-r,0.);
 float outside=r<.5*(a-b)? .5-r/a : tail*tail/(2.*a*max(b,.00001));
 return x<0.?outside:1.-outside;
}
#endif
uniform vec3 base;
uniform float highlight;
varying vec3 tangentV;
varying vec3 ns;
varying vec4 info;
varying float opacity;
varying float loft;
uniform float shaped;
varying float occl;
varying float streak;
float spec(vec3 T,vec3 light,float offset,float strength){
 float d=dot(T,normalize(light+vec3(0,0,1)))+offset;
 return exp(-strength*d*d);
}
void main(){
 vec3 T=normalize(tangentV);
 vec3 key=normalize(vec3(-.58,.69,.54));
 vec3 rim=normalize(vec3(.64,.54,-.56));
 float random=info.z;
 float side=clamp(info.x,-1.,1.);
 float alpha=opacity;
#ifdef HAIR_FIBERS
 vec2 n=fiberFilter.zw/max(length(fiberFilter.zw),.0001);
 float x=fiberFilter.x,r=fiberFilter.y;
 float coverage=clamp(pixelArea(x+r,n)-pixelArea(x-r,n),0.,1.);
 // On a multisample target alpha modulates both sample coverage and
 // blending. Compensate for the two stages; skip weak edges without MSAA.
 alpha=sqrt(clamp(alpha*coverage*1.29,0.,1.));
 if(fiberMSAA<.5&&coverage<.22)discard;
 if(alpha<.035)discard;
 side=clamp(x/max(r,.55),-1.,1.);
#endif
 float grain=.78+random*.45-.165*side*side;
 float filament=sin(8.5*side+random*20.+.8*sin(info.y*21.+random*9.));
 grain*=1.+filament*.095;
 float shift=(random-.5)*.065;
#ifdef HAIR_FIBERS
 shift+=.055*lockTone.y;
#endif
 float diffuse=sqrt(max(.0,1.-pow(abs(dot(T,key)),2.)));
 float shadow=.38+.62*smoothstep(-.36,.82,dot(ns,key));
 shadow=mix(shadow,.69,smoothstep(.30,.82,info.y))*(.43+.70*loft);
 float dark=.53+.47*smoothstep(.0,.32,info.y);
 float shine=spec(T,key,.04+shift,110.)*.135+spec(T,key,-.15+shift,29.)*.044;
 float light=spec(T,rim,-.04+shift,42.)*smoothstep(-.45,.7,dot(ns,rim));
 vec3 c=base*(.33+diffuse*1.15)*shadow*dark;
 c*=mix(vec3(.92,.89,.84),vec3(1.05,1.09,1.16),random);
 c+=shine*mix(vec3(.34,.31,.29),sqrt(base)*1.4,.55)*shadow*dark;
 c+=light*vec3(.082,.074,.063)*shadow*dark;
 // A subtle band of secondary reflection on dark waves.
 float gloss=spec(T,key,.23+shift,24.)*.029+spec(T,vec3(-.33,.15,.9),.02+shift,63.)*.025;
 c+=1.28*gloss*(1.-smoothstep(.04,.38,base.r))*shadow*vec3(.91,.74,.69)*dark;
 if(shaped>.0){
  // Broad warm key on the body of each lock, fine cool reflection along
  // the tangent. Local occlusion suppresses specular in the valleys.
  float ao=1.-occl;
  float lobe=smoothstep(-.66,.94,dot(ns,key));
  float shineLine=spec(T,normalize(vec3(-.25,.27,.82)),shift+.025,74.);
  float glow=spec(T,normalize(vec3(.73,.6,.55)),shift-.092,36.);
  float gloss2=spec(T,normalize(vec3(-.79,.21,.5)),shift-.03,120.);
  float lift=.42+.65*ao+.18*loft;
  vec3 tint=base*(.82+.34*diffuse+.31*lobe);
  vec3 soft=pow(max(base,vec3(.001)),vec3(.44));
  vec3 topCoat=(.06+soft*.45)*(.49*shineLine+.19*glow+.32*gloss2+.14*light);
  topCoat+=vec3(.116,.109,.103)*(.37*shineLine+.17*glow);
  c=mix(c,tint*lift+topCoat*(.12+ao*ao)*(.47+.63*lobe),.73);
  c*=vec3(1.+.265*streak,1.+.235*streak,1.+.20*streak);
  c*=dark*(.21+.70*ao)*(.82+.21*lobe+.11*loft);
 }
#ifdef HAIR_FIBERS
 float band=smoothstep(.01,.19,info.y)*(1.-.56*smoothstep(.76,1.,info.y));
 float valley=1.+(.09+.095*band)*lockTone.x;
 float glint=spec(T,key,.065+shift,92.)*band*(.5+.5*lockTone.y);
 c=c*valley+(.019+.064*sqrt(max(base,vec3(0.))))*glint*shadow*(1.-.7*occl);
#endif
 c*=grain;
 // Gently compress the brightest, lightly occluded silver fibres.
 if(shaped>1.5){
  float peak=max(max(c.r,c.g),c.b);
  if(peak>.54)c*= (.54+.42*(1.-exp(-2.38*(peak-.54))))/peak;
 }
 if(highlight>.5&&info.w>.5)c=mix(c,vec3(.22,.54,.44),.63);
 gl_FragColor=vec4(c,alpha);
 #include <colorspace_fragment>
}`
// Remove heavy unused morph data from the in-memory preview manifest only.
function lightBuffer(bytes){
 const dv=new DataView(bytes)
 if(dv.byteLength<20||dv.getUint32(0,true)!==0x46546c67)throw Error('GLB 형식을 확인해 주세요.')
 const len=dv.getUint32(12,true)
 const json=JSON.parse(new TextDecoder().decode(new Uint8Array(bytes,20,len)))
 if((json.images||[]).concat(json.buffers||[]).some(e=>e.uri&&!e.uri.startsWith('data:')))throw Error('텍스처가 포함된 단일 GLB만 지원합니다.')
 let trim=false
 for(const mesh of json.meshes||[]){
  for(const p of mesh.primitives)if(p.targets){delete p.targets;trim=true}
  delete mesh.weights
  if(mesh.extras)delete mesh.extras.targetNames
 }
 if(!trim)return bytes
 for(const node of json.nodes||[])delete node.weights
 delete json.animations
 let encoded=new TextEncoder().encode(JSON.stringify(json))
 if(encoded.length>len)throw Error('GLB 메타데이터 오류')
 let block=new Uint8Array(bytes,20,len);block.fill(32);block.set(encoded)
 return bytes
}
function clean(o){if(!o)return;o.removeFromParent();o.traverse(c=>{c.geometry?.dispose();for(let m of [c.material].flat())if(m){m.map?.dispose();m.dispose()}})}
export class View {
 constructor(host,optics=false){
  this.optics=optics
  const r=this.r=new T.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:true,powerPreference:'high-performance'})
  host.prepend(r.domElement);this.host=host
  this.cam=new T.OrthographicCamera(-1,1,1,-1,.1,4000)
  this.scene=new T.Scene()
  this.center=new T.Vector3(0,242,-28);this.yaw=62;this.pitch=5;this.frame=486
  this.scene.add(new T.HemisphereLight(0xfff7f1,0xd1c2bb,1.64))
  const light=(c,i)=>{let l=new T.DirectionalLight(c,i);this.scene.add(l);return l}
  this.key=light(0xfff0df,1.9);this.rim=light(0xfff0e8,1.43)
  this.mat=new T.ShaderMaterial({uniforms:{base:{value:new T.Color(0x422821)},highlight:{value:0},widthMM:{value:.43},boost:{value:1},shaped:{value:0},layers:{value:0},data:{value:null}},side:T.DoubleSide,
   // Straight RGB, opaque accumulated skin. Keep the depth buffer for curls.
   blending:T.CustomBlending,blendSrc:T.SrcAlphaFactor,blendDst:T.OneMinusSrcAlphaFactor,
   blendSrcAlpha:T.OneFactor,blendDstAlpha:T.OneMinusSrcAlphaFactor,vertexShader,fragmentShader})
  this.bands=new T.Group;this.scene.add(this.bands)
  this.bandGeo=new T.TorusGeometry(1,.174,16,72)
  this.bandMat=new T.MeshStandardMaterial({color:0x291b19,roughness:.56})
  this.basis=[new T.Vector3,new T.Vector3,new T.Vector3]
  this.resize()
 }
 dispose(){
  clean(this.model);this.mesh?.geometry.dispose();this.tex?.dispose()
  this.mat.dispose();this.bandMat.dispose();this.bandGeo.dispose()
  this.scene.clear();this.r.dispose();this.r.forceContextLoss();this.r.domElement.remove()
 }
 async load(bytes,d,custom){
  const gltf=await new GLTFLoader().parseAsync(lightBuffer(bytes),'')
  // The Studio source may already carry a generated V10 shell. Keep
  // it in the original GLB but hide it behind the active editor's hair.
  gltf.scene.traverse(mesh=>{
   if(mesh.isMesh&&/tensora_hair_v10/i.test(mesh.name+' '+(mesh.material?.name||'')))mesh.visible=false
  })
  let bind;try{bind=custom?retarget(gltf.scene,d):{transform:new T.Matrix4().makeScale(1000,1000,1000),roots:d.roots,body:false,rmsMM:0}}catch(error){clean(gltf.scene);throw error}
  this.anchors=bind.roots;this.order=d.order
  clean(this.model)
  const model=this.model=new T.Group()
  model.add(gltf.scene);model.applyMatrix4(bind.transform);this.scene.add(model)
  model.traverse(m=>{if(m.isMesh){m.frustumCulled=false}})
  model.updateMatrixWorld(true)
  this.draw()
  return bind
 }
 resize(){
  this.W=this.host.clientWidth;this.H=this.host.clientHeight
  this.r.setPixelRatio(Math.min(2,window.devicePixelRatio))
  this.r.setSize(this.W,this.H,false);this.draw()
 }
 draw(){
  const {cam,yaw,pitch,center,frame,W,H}=this
  const y=yaw*Math.PI/180,p=pitch*Math.PI/180
  const h=frame/2*Math.max(1,H/W*.88),w=h*W/H
  Object.assign(cam,{left:-w,right:w,top:h,bottom:-h})
  this.unit=2*h/H
  cam.position.set(Math.sin(y)*Math.cos(p),Math.sin(p),Math.cos(y)*Math.cos(p)).multiplyScalar(1450).add(center)
  cam.lookAt(center);cam.updateProjectionMatrix();cam.updateMatrixWorld()
  this.basis.forEach((b,i)=>b.setFromMatrixColumn(cam.matrixWorld,i))
  this.key.position.set(-.52,.68,.79).applyQuaternion(cam.quaternion)
  this.rim.position.set(.72,.62,-.64).applyQuaternion(cam.quaternion)
  this.r.render(this.scene,cam);this.onDraw?.()
 }
 update(h,mask,tint,highlight=false){
  const {mat}=this
  const filled=['pixie','quiff','french'].includes(h.style)
  mat.uniforms.layers.value=filled?1:0
  const shaped=filled||h.style==='lob'||h.style==='mermaid'||h.style==='lumi'
  mat.uniforms.shaped.value=h.style==='lumi'?2:shaped?1:0
  const shade=shaped&&h.count>1536?occlusion(h):null
  // Density and the rear band can change which guides need extra strips.
  // A length-only adjustment reuses the same index buffer.
  const fringe=[h.edge,h.burn,h.ear,h.nape,h.napeBand].join('/')
  if(this.n!==h.count||this.indexedRoots!==this.anchors||this.indexedStyle!==h.style||this.drawFringe!==fringe){
   this.drawFringe=fringe;this.indexedStyle=h.style;this.indexedRoots=this.anchors
   this.mesh?.removeFromParent();this.mesh?.geometry.dispose()
   this.tex?.dispose()
   this.n=h.count
   const size=h.count*(K+1), rows=Math.ceil(size/1024)
   this.rgba=new Float32Array(rows*1024*4)
   this.tex=new T.DataTexture(this.rgba,1024,rows,T.RGBAFormat,T.FloatType)
   mat.uniforms.data.value=this.tex
   const geo=new T.BufferGeometry()
   // Geometry is read by vertex ID, no CPU ribbon distortion.
   // Even at 16K use extra strips at the temple, outer hairline and rear crown.
   this.dense=coverage(this.anchors,this.order,h.count,h.style)
   let total=0
   const steps=(g,l)=>!l?K:filled&&l<=2&&!h.fine[g]&&h.count>1536?43:h.rear[g]&&l<=2&&h.count>1536?48:l>=5?(h.count===3072&&h.rim[g]>.03&&!h.fine[g]&&!h.hit[g]?18:0):this.dense[g]&&h.count>1536?(l>2?20:18):
      l<=2&&h.count>1536&&h.count<=8192?18:0
   for(let g=0;g<h.count;g++)for(let l=0;l<9;l++)total+=steps(g,l)
   const index=new Uint32Array(total*6)
   for(let g=0,gap=0;g<h.count;g++)for(let l=0;l<9;l++){
    const end=steps(g,l)
    for(let s=0;s<end;s++){
     const q=((g*9+l)*(K+1)+s)*2
     index[gap++]=q;index[gap++]=q+1;index[gap++]=q+2
     index[gap++]=q+1;index[gap++]=q+3;index[gap++]=q+2
    }
   }
   this.baseIndices=index
   if(!this.optics)geo.setIndex(new T.BufferAttribute(index,1))
   this.mesh=new T.Mesh(geo,mat)
   if(this.optics)enableFibers(this.mesh)
   this.mesh.renderOrder=4
   this.mesh.frustumCulled=false;this.mesh.visible=!this.hidden
   this.scene.add(this.mesh)
  }
  mat.uniforms.boost.value=this.boost??(h.veil??84)/84
  mat.uniforms.base.value.set(tint)
  mat.uniforms.highlight.value=highlight?1:0
  mat.uniforms.widthMM.value=(filled?.37:.34)*Math.pow(8192/h.count,.74)*Math.pow((h.diameter||79)/79,.46)
  const {rgba:a}=this,p=h.points
  for(let m=0,i=0,t=0;m<h.count;m++){
   const meta=this.dense[m]*8+h.hit[m]*2+((mask>>h.group[m])&1)+(Math.imul(h.id[m],2654435761)>>>0)/4294967296
   const idx=3*this.order[m]
   a[i++]=this.anchors[idx];a[i++]=this.anchors[idx+1];a[i++]=this.anchors[idx+2];a[i++]=h.fine[m]?-h.rim[m]:h.rim[m]
   const gauge=(h.rearRim[m]?-1:1)*(h.radius[m]*2000/(h.diameter||79)+(h.rearRim[m]===2?2:0))
   for(let j=0;j<K;j++){a[i++]=p[t++];a[i++]=p[t++];a[i++]=p[t++];a[i++]=j===0?gauge:(shade?Math.min(meta,Math.floor(meta)+.9995)+128*shade[m*K+j]:meta)}
  }
  if(this.optics&&!this.mesh.geometry.index){
   this.mesh.geometry.setIndex(new T.BufferAttribute(fiberIndex(a,h.count),1))
  }
  this.tex.needsUpdate=true
  this.bandMat.color.set(h.style==='lumi'?0x1d1614:0x291b19)
  this.bandMat.roughness=h.style==='lumi'?.32:.56
  this.bands.clear()
  if(h.pin.some(Boolean))for(let b of h.tie){
   const ring=new T.Mesh(this.bandGeo,this.bandMat)
   ring.position.fromArray(b);ring.scale.set(b[6],b[6],b[6]*(h.style==='lumi'?2.85:1.38))
   ring.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),new T.Vector3().fromArray(b,3))
   this.bands.add(ring)
  }
  this.draw()
 }
 // Reuse the index buffer, selection mask, band meshes and hair material on every frame.
 stream(p){
  const a=this.rgba
  for(let m=0,i=0,t=0;m<this.n;m++){
   i+=4
   for(let end=t+L;t<end;i+=4){a[i]=p[t++];a[i+1]=p[t++];a[i+2]=p[t++]}
  }
  this.tex.needsUpdate=true
  this.draw()
 }
 showScalp(hide){
  this.hidden=hide
  if(this.mesh)this.mesh.visible=!hide
  this.bands.visible=!hide
  this.draw()
 }
 project(point){
  const p=new T.Vector3().fromArray(point).project(this.cam)
  return [(p.x+1)*this.W/2,(1-p.y)*this.H/2]
 }
 move(dx,dy){return this.basis[0].clone().multiplyScalar(dx*this.unit).addScaledVector(this.basis[1],-dy*this.unit)}
 // Pick a front-facing, editable point, rejecting strands hidden by the head.
 pick(h,x,y,mask,R){
  const p=h.points, basis=this.basis,normal=basis[2],c=this.move(x-this.W/2,y-this.H/2).add(this.center)
  const ray=new T.Raycaster(c.clone().addScaledVector(normal,1450),normal.clone().negate())
  const limit=1450-(ray.intersectObject(this.model,true)[0]?.distance??9999)-2
  let best=-1e8,depth=null,r2=Math.min(R*.72,17)**2
  for(let m=0;m<h.count;m++){
   if(!(mask>>h.group[m]&1))continue
   for(let i=m*L+3*(h.pin[m]+1),e=(m+1)*L;i<e;i+=6){
    const a=p[i]-c.x,b=p[i+1]-c.y,d=p[i+2]-c.z
    const z=a*normal.x+b*normal.y+d*normal.z
    if(z<limit)continue
    const r=a*a+b*b+d*d-z*z
    if(r>r2)continue
    if(z-r*.22>best){depth=z;best=z-r*.22}
   }
  }
  return depth===null?null:c.addScaledVector(normal,depth-R*.27)
 }
}
