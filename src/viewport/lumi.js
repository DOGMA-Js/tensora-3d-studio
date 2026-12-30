// Runner24 wearables. T-pose coordinates are metres, Y up and +Z forward.
// No body or face from the original Lumi model is present in the packed asset.
import * as T from 'three';
import {sample} from './lumi-stride.js';
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const smooth=(a,b,v)=>{const x=clamp((v-a)/(b-a),0,1);return x*x*(3-2*x)};
const mix=(a,b,t)=>a+(b-a)*t;
let source;
async function unpack({parts,packed}){
 const bytes=Uint8Array.from(atob(packed),c=>c.charCodeAt(0));
 const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
 const data=await new Response(stream).arrayBuffer();
 const cloth=await new T.TextureLoader().loadAsync('/static/lumi/twill.png');
 cloth.wrapS=cloth.wrapT=T.RepeatWrapping;cloth.anisotropy=4;
 return {cloth,parts:parts.map(p=>{
  const {offset,points:n,indices:t}=p;
  const q=new Uint16Array(data.slice(offset,offset+n*6)),x=new Float32Array(q.length);
  for(let i=0;i<x.length;i++)x[i]=(p.min[i%3]+p.span[i%3]*q[i]/65535)*.00001;
  const normals=new Int8Array(data,offset+n*6,n*3);
  const Type=n<65536?Uint16Array:Uint32Array;
  const index=new Type(data.slice(offset+n*9,offset+n*9+t*Type.BYTES_PER_ELEMENT));
  return {...p,x,normals,index};
 })};
}
function bounds(v,filter){
 let xmin=Infinity,ymin=xmin,zmin=xmin,xmax=-xmin,ymax=xmax,zmax=xmax;
 for(let i=0;i<v.length;i+=3){
  const x=v[i],y=v[i+1],z=v[i+2];
  if(!filter(x,y,z))continue;
  xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);
  ymin=Math.min(ymin,y);ymax=Math.max(ymax,y);
  zmin=Math.min(zmin,z);zmax=Math.max(zmax,z);
 }
 return {cx:(xmin+xmax)/2,cy:(ymin+ymax)/2,cz:(zmin+zmax)/2,
  dx:xmax-xmin,dy:ymax-ymin,dz:zmax-zmin,xmax,ymax,zmax,xmin,ymin,zmin};
}
const region=(x,y,k)=>y>1.28&&Math.abs(x)>.125?smooth(.125,.24,Math.abs(x))*smooth(1.285,1.395,y):0;
const bones=Array.from({length:108},(_,i)=>i);
const slot=Object.fromEntries(bones.map((n,i)=>[n,i]));
// Per-body cross sections keep the torso, ankle and sleeve scales independent.
export function tailor(rest,template){
 const box=bounds(rest,()=>true),h=box.dy,scale=h/1.795,ground=box.ymin;
 if(h<.5||h>3||!Number.isFinite(h))throw Error('Body scale');
 const band=(a,b)=>bounds(rest,(x,y)=>Math.abs(x)>a*h&&Math.abs(x)<b*h);
 const arm=band(.21,.27),armY=arm.cy,armZ=arm.cz;
 if(!Number.isFinite(armY))throw Error('T-pose required');
 const half=(box.xmax-box.xmin)/2;
 const neck=bounds(rest,(x,y)=>Math.abs(x)<.058*h&&y-ground>.861*h&&y-ground<.87*h);
 const collarX=clamp((neck.dx+.008)/.10,1.08*scale,1.56*scale);
 const collarZ=clamp((neck.dz+.002)/.092,1.04*scale,1.36*scale);
 const leg=[-1,1].map(sign=>{
  const ankle=bounds(rest,(x,y)=>x*sign>0&&y>ground+h*.048&&y<ground+h*.065);
  const foot=bounds(rest,(x,y)=>x*sign>0&&y<ground+h*.062);
  return {ankle,foot,fx:clamp((foot.dx+.018)/.119,.85*scale,1.32*scale),
   fz:clamp((foot.dz+.021)/.283,.88*scale,1.23*scale)};
 });
 // Measured source stations on K12, from the boot cuff to the neck seal.
 const levels=[.124,.19,.25,.32,.4,.46,.53,.59,.67,.75,.81,.87,.915,.96,1.02,1.09,1.16,1.215,1.275,1.325,1.378,1.44,1.50,1.543];
 const axis=y=>ground+y*scale+(armY-ground-1.438*scale)*smooth(.55,1.44,y);
 const vertical=levels.map(v=>axis(v));
 const samples=levels.map((y,i)=>{
  const ty=vertical[i];
  const split=y<.86;
  const limit=y>1.51?.062:y>1.355?.108:.18;
  const q=bounds(rest,(x,u)=>Math.abs(u-ty)<.013*h&&Math.abs(x)<h*limit&&(!split||x>0));
  const r=bounds(template,(x,u)=>Math.abs(u-y)<.022&&Math.abs(x)<1.8*limit&&(!split||x>0));
  const xScale=clamp((q.dx+.007)/r.dx,scale*.77,scale*1.4);
  const zScale=clamp((q.dz+.008)/r.dz,scale*.78,scale*1.45);
  const o=[xScale,split?q.cx-r.cx*xScale:0,zScale,q.cz-r.cz*zScale];
  if(!o.every(Number.isFinite))return [scale,0,scale,.052*scale];
  return o;
 });
 const profiles=levels.map((_,i)=>samples[i].map((v,k)=>
   v*.56+.22*(samples[Math.max(0,i-1)][k]+samples[Math.min(i+1,levels.length-1)][k])));
 const armRadius=clamp((arm.dy+.009)/.083,scale*.82,scale*1.38);
 const garment=(x,y,z,part,i,v,joints,weights)=>{
  const a=Math.abs(x),s=x>=0?1:-1,j=i/3*4,upper=s>0?33:9,thigh=s>0?60:56;
  const assign=(a,b=a,c=a,d=a,u=1,w=0,r=0)=>{
   joints[j]=slot[a];joints[j+1]=slot[b];joints[j+2]=slot[c];joints[j+3]=slot[d];
   weights[j]=u;weights[j+1]=w;weights[j+2]=r;weights[j+3]=Math.max(0,1-u-w-r);
  };
  if(part>=30){
   const {ankle,foot,fx,fz}=leg[s===1?1:0];
   const zx=ankle.cz-.014*scale;
   v[i]=ankle.cx+(x-.124*s)*fx;
   v[i+1]=ground+(y+.026)*scale;
   v[i+2]=zx+(z+.044)*fz;
   assign(thigh+2);return;
  }
  let k=0;
  while(k<levels.length-2&&levels[k+1]<y)k++;
  const t=clamp((y-levels[k])/(levels[k+1]-levels[k]),0,1);
  const A=profiles[k],B=profiles[k+1],p=part>=20?1:region(x,y,part);
  const xShift=mix(A[1],B[1],t)*smooth(.004,.036,a)*(1-smooth(.83,.885,y));
  let xx=s*Math.max(0,a*mix(A[0],B[0],t)+xShift),zz=z*mix(A[2],B[2],t)+mix(A[3],B[3],t);
  let yy=axis(y);
  if(y>1.45&&a<.15){
   const blend=smooth(1.45,1.536,y)*(1-smooth(.084,.15,a));
   const seal=ground+.867*h;
   // Match the collar to the narrow neck below the jaw, never the chin.
   xx=mix(xx,x*collarX,blend);
   zz=mix(zz,(z+.046)*collarZ+neck.cz-.012*scale,blend);
   yy-=Math.max(0,axis(1.55)-seal)*clamp((y-1.45)/.10,0,1)*(1-smooth(.08,.15,a));
  }
  if(y<.25){
   const {ankle}=leg[s===1?1:0],q=1-smooth(.12,.25,y);
   xx=mix(xx,ankle.cx+(x-.122*s)*scale,q);
   zz=mix(zz,ankle.cz+(z+.052)*scale,q);
  }
  if(p>0){
   // Let the original arm guards overlap the short sleeves at their bindings.
   const armX=a-(part>=20?.031*(1-smooth(.268,.37,a)):0);
   const blend=smooth(.20,.38,a);
   const reach=mix(.23*scale+(armX-.23)*scale,armX*half/.852,blend);
   const radius=mix(armRadius,scale,smooth(.49,.68,a));
   xx=mix(xx,s*reach,p);yy=mix(yy,armY+(y-1.438)*radius,p);
   zz=mix(zz,armZ+(z+.056)*radius,p);
  }
  v[i]=xx;v[i+1]=yy;v[i+2]=zz;
  if(part>=20||p>0){
   const shoulder=smooth(.126,.232,a)*smooth(1.285,1.385,y);
   const elbow=smooth(.362,.50,a),wrist=smooth(.63,.714,a);
   const collar=(1-shoulder)*smooth(.075,.164,a);
   if(a<.32)assign(3,upper-1,upper,upper,1-shoulder-collar,collar,shoulder);
   else assign(upper,upper+1,upper+2,upper+2,1-elbow,elbow-wrist,wrist);
  }else if(y>1.415){
   const neck=smooth(1.433,1.559,y);assign(3,4,4,4,1-neck,neck);
  }else if(y<.72){
   const k=smooth(.448,.607,y),shoe=1-smooth(.092,.184,y);
   assign(thigh,thigh+1,thigh+2,thigh+2,k,1-k-shoe,shoe);
  }else if(y<1.07){
   // Continuous diagonal inguinal/gluteal base transition with midline perineum lock.
   const lat=smooth(.018,.19,a),front=smooth(-.08,.04,z);
   const yCrease=mix(mix(.875,.935,lat),mix(.885,.955,lat),front);
   const hw=mix(.112,.090,front),u=smooth(yCrease-hw,yCrease+hw,y);
   const midLock=(1-smooth(.004,.030,a))*smooth(.855,.882,y);
   const wThigh=(1-u)*(1-midLock),wPelvis=1-wThigh,s2=smooth(.954,1.148,y);
   assign(0,thigh,2,2,wPelvis*(1-s2),wThigh,wPelvis*s2);
  }else{
   const low=1-smooth(.954,1.148,y),high=smooth(1.11,1.335,y);
   assign(0,2,3,3,low,Math.max(0,1-low-high),high);
  }
 };
 const hipBand=bounds(rest,(x,u)=>Math.abs(u-axis(.92))<.03*h&&Math.abs(x)<.25*h);
 const hipOuterX=Number.isFinite(hipBand.dx)?Math.max(.14*scale,hipBand.dx*.5):.19*scale;
 return {garment,h,ground,armY,scale,crotchY:axis(.885),hipOuterX};
}

const vertexShader=`
 attribute vec4 lumiBones,lumiWeights;
 attribute vec3 threadPosition;
 #ifdef LUMI_GLOVE
 attribute vec3 curl,gripNormal;
 uniform vec2 grip;
 #endif
 uniform vec4 real[108],dual[108];
 uniform float rail;
 varying vec3 viewN,viewP,thread;
 vec3 spin(vec4 q,vec3 p){return p+2.*cross(q.xyz,cross(q.xyz,p)+q.w*p);}
 void main(){
  vec4 r=vec4(0.),d=r,first=real[int(lumiBones.x)];
  for(int i=0;i<4;i++){
   int b=int(lumiBones[i]);float w=lumiWeights[i]*(dot(first,real[b])<0.?-1.:1.);
   r+=real[b]*w;d+=dual[b]*w;
  }
  float inv=1./max(.00001,length(r));r*=inv;d*=inv;
  vec3 move=2.*(r.w*d.xyz-d.w*r.xyz+cross(r.xyz,d.xyz));
  vec3 pt=position,n=normal;
  #ifdef LUMI_GLOVE
   float bend=position.x>0.?grip.x:grip.y;
   pt+=bend*curl;n=normalize(mix(n,gripNormal,bend));
  #endif
  vec3 q=spin(r,pt+rail*n)+move;
  thread=threadPosition;
  vec4 p=modelViewMatrix*vec4(q,1.);
  viewN=normalMatrix*spin(r,n);viewP=p.xyz;
  gl_Position=projectionMatrix*p;
 }`;
const fragmentShader=`
 uniform vec3 tint,glow;
 uniform float metallic,rough,clothMode,ivory;
 uniform sampler2D weave;
 varying vec3 viewN,viewP,thread;
 void main(){
  vec3 n=normalize(viewN);if(!gl_FrontFacing)n=-n;
  vec3 color=tint;
  if(clothMode>.5){
   vec3 p=thread/.041;
   vec3 w=abs(normalize(cross(dFdx(thread),dFdy(thread))));w*=w;w*=w;
   w/=max(.0001,w.x+w.y+w.z);
   mat2 bias=mat2(.976,.218,-.218,.976);
   vec2 f=texture2D(weave,bias*p.xy).rg*w.z+texture2D(weave,bias*p.zy).rg*w.x+texture2D(weave,bias*p.xz).rg*w.y;
   float amount=1.-smoothstep(.0014,.0047,max(length(dFdx(thread)),length(dFdy(thread))));
   color*=mix(1.16,1.,ivory)*(1.+mix(.74,.29,ivory)*clamp(1.9*f.g-.92,-.64,.68)*amount);
   n=normalize(n+vec3(-dFdx(f.r),-dFdy(f.r),0.)*.25*amount);
  }
  vec3 key=normalize(vec3(-.55,.84,.7)),fill=normalize(vec3(.67,.39,.5));
  float a=max(0.,dot(key,n)),b=max(0.,dot(fill,n));
  float rim=pow(1.-clamp(n.z,0.,1.),3.);
  float spec=pow(max(0.,dot(n,normalize(key+vec3(0,0,1)))),mix(95.,12.,rough));
  spec+=.7*pow(max(0.,dot(n,normalize(fill+vec3(0,0,1)))),mix(120.,18.,rough));
  vec3 c=color*(.36+.57*a+.26*b+.08*n.y);
  c+=mix(vec3(.12),color*.94,metallic)*spec+glow+rim*mix(vec3(.082),color*.52,metallic);
  gl_FragColor=vec4(c,1.);
  #include <colorspace_fragment>
 }`;
function finish(p,white){
 let rgb=p.rgb,metal=p.metal,rough=p.rough,glow=p.glow,rail=0;
 const gold=[13,14,23,33].includes(p.id);
 if(white){
  if([12,15,17,19,20,21,22,25,26,30,31,32,35].includes(p.id)){
   const power=[12,20,30].includes(p.id)?.8:[15,21,22,31].includes(p.id)?.31:.58;
   rgb=[power,power*.928,power*.814];
  }
  if(gold){
   rgb=p.id===14?[.74,.365,.044]:[.47,.201,.014];metal=.76;rough=.335;
   glow=glow.map(x=>x*(p.id===14?.10:.08));rail=.00050;
  }
 }
 return {rgb,metal,rough,glow,rail};
}
function uniformColors(part,look,style){
 const u=part.mesh.material.uniforms;
 const data=finish(part,look==='ivory'),paint=style==='texture';
 u.tint.value.fromArray(paint?data.rgb:[.56,.53,.48]);
 u.glow.value.fromArray(paint?data.glow:[0,0,0]);
 u.rough.value=paint?data.rough:.9;
 u.metallic.value=paint?data.metal:0;
 u.ivory.value=+(look==='ivory');u.rail.value=data.rail;
 u.clothMode.value=+(paint&&[12,20,30].includes(part.id));
 part.mesh.material.wireframe=style==='wire';
}
function makePart(p,fit,uniform){
 const geo=new T.BufferGeometry(),n=p.points;
 const xyz=new Float32Array(3*n),joints=new Uint8Array(4*n),weights=new Float32Array(4*n);
 for(let i=0;i<xyz.length;i+=3)fit.garment(p.x[i],p.x[i+1],p.x[i+2],p.id,i,xyz,joints,weights);
 geo.setAttribute('position',new T.BufferAttribute(xyz,3));
 geo.setAttribute('threadPosition',new T.BufferAttribute(p.x,3));
 geo.setAttribute('normal',new T.BufferAttribute(p.normals,3,true));
 geo.setAttribute('lumiBones',new T.BufferAttribute(joints,4));
 geo.setAttribute('lumiWeights',new T.BufferAttribute(weights,4));
 geo.setIndex(new T.BufferAttribute(p.index,1));
 const glove=p.id>=20&&p.id<30;
 if(glove){
  const curl=new Float32Array(xyz.length),gn=new Float32Array(xyz.length),delta=new Float32Array(6);
  for(let i=0;i<xyz.length;i+=3){
   const a=p.x[i],s=a<0?-1:1;
   const nx=p.normals[i]/127,ny=p.normals[i+1]/127,nz=p.normals[i+2]/127;
   if(Math.abs(a)>.707){
    sample(delta,0,s,a-s*.037,p.x[i+1]-.058,p.x[i+2],nx,ny,nz,.84);
    for(let j=0;j<3;j++){curl[i+j]=delta[j]*fit.scale;gn[i+j]=delta[j+3]}
   }else{gn[i]=nx;gn[i+1]=ny;gn[i+2]=nz}
  }
  geo.setAttribute('curl',new T.BufferAttribute(curl,3));geo.setAttribute('gripNormal',new T.BufferAttribute(gn,3));
 }
 const mat=new T.ShaderMaterial({defines:glove?{LUMI_GLOVE:1}:{},side:T.DoubleSide,vertexShader,fragmentShader,uniforms:{
  ...uniform,rail:{value:0},tint:{value:new T.Vector3()},glow:{value:new T.Vector3()},
  metallic:{value:0},rough:{value:0},clothMode:{value:0},ivory:{value:0}
 }});
 const mesh=new T.Mesh(geo,mat);mesh.frustumCulled=false;mesh.name=p.name;
 return {...p,mesh,baseJoints:joints.slice(),baseWeights:weights.slice(),crotchY:fit.crotchY,hipOuterX:fit.hipOuterX};
}
function cutSurface(src,fit,rest,suit,shoes){
 const out=new src.constructor(src.length);
 let n=0;
 const {h,ground,armY}=fit;
 for(let f=0;f<src.length;f+=3){
  const a=src[f]*3,b=src[f+1]*3,c=src[f+2]*3;
  const y=(rest[a+1]+rest[b+1]+rest[c+1])/3-ground;
  const x=Math.abs((rest[a]+rest[b]+rest[c])/3);
  const neck=y>.854*h&&x<.057*h;
  const head=y>.872*h&&x<.12*h;
  if((suit&&!neck&&!head&&y>(shoes?0:.073*h))||(shoes&&y<.054*h))continue;
  out[n++]=src[f];out[n++]=src[f+1];out[n++]=src[f+2];
 }
 return new T.BufferAttribute(out.subarray(0,n),1);
}
export function registerWardrobe(model,buffer){
 if(!model.body)return;
 const original=new Map();
 const surfaces=model.items.filter(x=>!x.hair).map(({mesh,positionId})=>({index:mesh.geometry.index.array,positionId}));
 for(const {mesh,positionId,hair} of model.items){
  if(hair)continue;
  if(!original.has(positionId))original.set(positionId,mesh.geometry.attributes.position.array.slice());
 }
 const body=[...original.values()].sort((a,b)=>b.length-a.length)[0];
 const group=new T.Group();group.name='Lumi / Runner 24';
 model.root.children[0].add(group);
 let rigMeta=null;
 let parts,fit,dead=false,serial=0,last='',style='texture',worn={suit:'off',shoes:'off'};
 const grip=new T.Vector2(),cuts=new Map(),temp=[],real=bones.map(()=>new T.Quaternion()),dual=bones.map(()=>new T.Quaternion(0,0,0,0));
 const identity=new T.Matrix4(),rotMatrix=new T.Matrix4();
 function update(){
  const pose=model.lumiPose;
  grip.fromArray(pose?.stride?.grip||[0,0]);
  for(let j=0;j<bones.length;j++){
   const b=bones[j],m=pose?.mats[b]||identity.elements;
   const q=real[j].setFromRotationMatrix(rotMatrix.fromArray(m)).normalize();
   dual[j].set(m[12]*.5,m[13]*.5,m[14]*.5,0).multiply(q);
  }
 }
 function indices(key){
  if(!cuts.has(key)){
   const masks=surfaces.map(item=>cutSurface(item.index,fit,original.get(item.positionId),!!(key&1),!!(key&2)));
   cuts.set(key,masks);
  }
  return cuts.get(key);
 }
 async function set(next,loadAsset){
  const ticket=++serial;
  if(!parts&&(next.suit!=='off'||next.shoes!=='off')){
   source??=unpack(await loadAsset()).catch(e=>{source=null;throw e});
   const packet=await source;
   if(dead||ticket!==serial)return false;
   fit=tailor(body,packet.parts[0].x);
   const u={grip:{value:grip},real:{value:real},dual:{value:dual},weave:{value:packet.cloth}};
   parts=packet.parts.map(p=>makePart(p,fit,u));
   for(const p of parts)group.add(p.mesh);
   if(rigMeta)bindRig(rigMeta,true);
  }
  if(dead||ticket!==serial)return false;
  worn={...next};last='';return true;
 }
 function begin(mode,editing){
  if(!parts)return;
  const a=worn.suit,b=model.lumiPose?.heels?'off':worn.shoes;
  const key=Number(a!=='off')+2*Number(b!=='off');
  group.visible=!!key&&!editing&&!model.atelierSolo;
  if(!group.visible)return;
  update();
  if(last!==a+b+mode){
   for(const p of parts){
    const look=p.id<30?a:b;
    p.mesh.visible=look!=='off';
    if(p.mesh.visible)uniformColors(p,look,mode);
   }
   last=a+b+mode;
  }
  // Swap only for this draw. Rig picking, sculpting and exports retain the original indices.
  const idx=indices(key);
  let part=0;
  model.items.forEach(({mesh,hair},i)=>{temp[i]=mesh.geometry.index;if(!hair)mesh.geometry.setIndex(idx[part++])});
 }
 function end(){
  if(!temp.length)return;
  model.items.forEach(({mesh},i)=>mesh.geometry.setIndex(temp[i]));temp.length=0;
 }
 function dispose(){
  dead=true;serial++;end();group.removeFromParent();
  for(const p of parts||[]){p.mesh.geometry.dispose();p.mesh.material.dispose()}
  cuts.clear();original.clear();
 }
 function save(){
  const key=Number(worn.suit!=='off')+2*Number(worn.shoes!=='off');
  if(!parts||!key)throw Error('Choose an outfit first');
  return writeDressed(buffer,parts,indices(key),worn);
 }
 function sole(mats){
  if(!parts||worn.shoes==='off')return null;
  let y=Infinity;
  for(const part of parts){
   if(part.id<30)continue;
   const v=part.mesh.geometry.attributes.position.array;
   for(let i=0;i<v.length;i+=3){
    const m=mats[v[i]>0?62:58];
    y=Math.min(y,m[1]*v[i]+m[5]*v[i+1]+m[9]*v[i+2]+m[13]);
   }
  }
  return y;
 }
 function bindRig(m,force=false){
  if(!force&&rigMeta===m)return;
  rigMeta=m;
  if(parts)for(const part of parts)bindOutfitPart(part,m);
 }
 function garmentData(m){
  if(!parts||worn.suit==='off'&&worn.shoes==='off')return null;
  const key=Number(worn.suit!=='off')+2*Number(worn.shoes!=='off');
  const layers=[];
  for(const part of parts){
   const look=part.id<30?worn.suit:worn.shoes;
   if(look==='off')continue;
   const g=part.mesh.geometry,skin=wardrobeWeights(part,m);
   layers.push({name:part.name,id:part.id,look,material:finish(part,look==='ivory'),
    xyz:g.attributes.position.array,normals:part.normals,indices:part.index,
    curl:g.attributes.curl?.array,...skin});
  }
  // Only faces that were covered by a runner and would be exposed in a pump.
  const feet=worn.shoes==='off'?null:indices(key&1).map(({array},i)=>{
   const rest=original.get(surfaces[i].positionId);
   const list=[];
   for(let f=0;f<array.length;f+=3){
    const y=(rest[3*array[f]+1]+rest[3*array[f+1]+1]+rest[3*array[f+2]+1])/3;
    if(y-fit.ground<(worn.suit==='off'?.054:.073)*fit.h)list.push(array[f],array[f+1],array[f+2]);
   }
   return new Uint32Array(list);
  });
  return {layers,worn:{...worn},masks:indices(key).map(a=>a.array),sole,feet};
 }
 model.wardrobe={set,begin,end,dispose,save,sole,bindRig,garmentData,get selected(){return worn}};
}

// Static T-pose deliverable. Keep the original embedded textures and UVs.
// Garment colours use the same PBR palette. Viewer-only weave is not baked.
function writeDressed(buffer,parts,masks,worn){
 const n=new DataView(buffer).getUint32(12,true);
 const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,n)));
 const bytes=[new Uint8Array(buffer,28+n)];let length=bytes[0].byteLength;
 function add(arr,type,componentType,target,box){
  const pad=(4-length%4)%4;bytes.push(new Uint8Array(pad));length+=pad;
  const bufferView=doc.bufferViews.push({buffer:0,byteOffset:length,byteLength:arr.byteLength,target})-1;
  bytes.push(arr);length+=arr.byteLength;
  const accessor={bufferView,componentType,type,count:arr.length/(type==='SCALAR'?1:3)};
  if(box){accessor.min=box.min.toArray();accessor.max=box.max.toArray()}
  return doc.accessors.push(accessor)-1;
 }
 let k=0;
 for(const m of doc.meshes){
  const kept=[];
  for(const prim of m.primitives){
   const a=masks[k++].array;
   if(a.length){prim.indices=add(a,'SCALAR',a instanceof Uint32Array?5125:5123,34963);kept.push(prim)}
  }
  if(!kept.length)throw Error('Unsupported body layout');
  m.primitives=kept;
 }
 const garments=[];
 for(const part of parts){
  const look=part.id<30?worn.suit:worn.shoes;
  if(look==='off')continue;
  const {rgb,metal,rough,glow,rail}=finish(part,look==='ivory');
  const material=doc.materials.push({name:part.name,doubleSided:true,
    pbrMetallicRoughness:{baseColorFactor:[...rgb,1],metallicFactor:metal,roughnessFactor:rough},
    emissiveFactor:glow.map(x=>Math.min(x,1))})-1;
  const normal=Float32Array.from(part.normals,n=>n/127);
  for(let i=0;i<normal.length;i+=3){
   const f=Math.hypot(normal[i],normal[i+1],normal[i+2]);
   if(f>0){for(let j=i;j<i+3;j++)normal[j]/=f}else normal[i+1]=1;
  }
  const xyz=part.mesh.geometry.attributes.position.array.slice();
  if(rail)for(let i=0;i<xyz.length;i++)xyz[i]+=normal[i]*rail;
  garments.push({material,attributes:{
   POSITION:add(xyz,'VEC3',5126,34962,new T.Box3().setFromArray(xyz)),
   NORMAL:add(normal,'VEC3',5126,34962)},
   indices:add(part.index,'SCALAR',part.index instanceof Uint32Array?5125:5123,34963)});
 }
 const mesh=doc.meshes.push({name:'Lumi · Runner 24',primitives:garments})-1;
 doc.scenes[doc.scene??0].nodes.push(doc.nodes.push({name:'Lumi · Outfit',mesh})-1);
 const padding=(4-length%4)%4;bytes.push(new Uint8Array(padding));length+=padding;
 doc.buffers[0].byteLength=length;doc.extras={lumiOutfit:worn};
 const json=new TextEncoder().encode(JSON.stringify(doc)),pad=new Uint8Array((4-json.length%4)%4).fill(32);
 const header=new Uint32Array([0x46546c67,2,28+json.length+pad.length+length,json.length+pad.length,0x4e4f534a]);
 return new Blob([header,json,pad,new Uint32Array([length,0x004e4942]),...bytes],{type:'model/gltf-binary'});
}

// Fit actual bone segments (elbow, knee and hip/pelvis) to the character's bind
// skeleton instead of relying on fixed K12 template heights. Both WebGL DQS and
// portable Character GLB export consume these identical skin weights.
export function wardrobeWeights(part,m){
 const joints=part.baseJoints.slice(),weights=part.baseWeights.slice();
 const bind=m.adaptive?.bind||m.centers;
 if(!bind||part.id>=30)return {joints,weights};
 const adaptive=!!m.adaptive?.bind;
 const xyz=part.mesh?.geometry.attributes.position.array??part.xyz;
 const hipY=.5*(bind[56][1]+bind[60][1]);
 const hipZ=.5*(bind[56][2]+bind[60][2]);
 const hips0Y=bind[0][1],spine2Y=bind[2][1],spine3Y=bind[3][1];
 const kneeY=.5*(bind[57][1]+bind[61][1]);
 const legLen=Math.max(hipY-kneeY,.25);
 const hipSpan=Math.max(.5*Math.abs(bind[60][0]-bind[56][0]),.06);
 const crotchY=Number.isFinite(part.crotchY)?part.crotchY:hipY-.20*legLen;
 const hipOuterX=Number.isFinite(part.hipOuterX)?part.hipOuterX:Math.max(hipSpan*1.85,.14);
 const yPelvisBot=kneeY+.36*legLen;
 const ySpine2Start=hips0Y-.02*legLen;
 const ySpine2Full=Math.max(spine2Y,hips0Y+.14*legLen);
 const ySpine3Start=mix(hips0Y,spine2Y,.65);
 const ySpine3Full=Math.max(spine3Y,spine2Y+.06*legLen);
 for(let i=0;i<part.points;i++){
  const j=i*4,x=xyz[i*3],y=xyz[i*3+1],z=xyz[i*3+2],a=Math.abs(x),left=x>0;
  const bone=joints[j],arm=left?33:9,leg=left?60:56;
  const isArm=part.id>=20||bone===arm||(bone===3&&joints[j+1]===arm-1);
  const isNeck=bone===3&&joints[j+1]===4;
  if(isArm){
   if(bone===arm){
    const wrist=arm+2,span=Math.abs(bind[wrist][0]-bind[arm][0]);
    const axis=left?1:-1;
    const dx=(x-bind[arm+1][0])*axis,elbow=smooth(-.11*span,.11*span,dx);
    const hand=smooth(-.073*span,.054*span,(x-bind[wrist][0])*axis);
    weights[j]=1-elbow;weights[j+1]=elbow-hand;weights[j+2]=hand;weights[j+3]=0;
    if(adaptive){
     const amount=.44*(1-smooth(.012,.087,Math.abs(dx)));
     if(amount>0){
      weights[j+2]+=weights[j+3];
      for(let k=0;k<3;k++)weights[j+k]*=1-amount;
      joints[j+3]=(left?96:98)+(z>bind[arm+1][2]?1:0);weights[j+3]=amount;
     }
    }
   }else if(adaptive&&bone===3&&joints[j+1]===arm-1){
    const b=bind[arm],dist=Math.hypot(x-b[0],y-b[1],z-b[2]);
    const amount=.35*(1-smooth(.057,.14,dist));
    if(amount>0){
     weights[j+2]+=weights[j+3];
     for(let k=0;k<3;k++)weights[j+k]*=1-amount;
     joints[j+3]=(left?88:92)+(y<b[1]-.04?1:0);weights[j+3]=amount;
    }
   }
   continue;
  }
  if(isNeck)continue;
  if(y<yPelvisBot){
   const knee=bind[leg+1][1],legLength=bind[leg][1]-bind[leg+2][1];
   const thigh=smooth(knee-.094*legLength,knee+.094*legLength,y);
   const ankle=1-smooth(bind[leg+2][1],bind[leg+2][1]+.12*legLength,y);
   joints[j]=leg;joints[j+1]=leg+1;joints[j+2]=leg+2;joints[j+3]=leg+2;
   weights[j]=thigh;weights[j+1]=Math.max(0,1-thigh-ankle);weights[j+2]=ankle;weights[j+3]=0;
   if(adaptive){
    const amount=.45*(1-smooth(.013,.095,Math.abs(y-knee)));
    if(amount>0){
     for(let k=0;k<3;k++)weights[j+k]*=1-amount;
     joints[j+3]=(left?100:102)+(z<bind[leg+1][2]?1:0);weights[j+3]=amount;
    }
   }
   continue;
  }
  // C1-continuous pelvis/hip/lower-torso field aligned to actual character bind.
  // Midline lock seals the perineum seam to hips(0) with zero left/right thigh split.
  const lat=smooth(.016,Math.max(hipOuterX,.14),a);
  const front=smooth(hipZ-.065,hipZ+.065,z);
  const yPubis=Math.max(crotchY+.035*legLen,hipY-.15*legLen);
  const yGluteIn=Math.max(crotchY+.035*legLen,hipY-.16*legLen);
  const yCrease=mix(mix(yGluteIn,hipY+.010*legLen,lat),mix(yPubis,hipY+.030*legLen,lat),front);
  const hw=mix(.265*legLen,.210*legLen,front);
  const u=smooth(yCrease-hw,yCrease+hw,y);
  const midLock=(1-smooth(.004,.030,a))*smooth(crotchY-.028,crotchY-.004,y);
  const wThigh=(1-u)*(1-midLock),wTorso=1-wThigh;
  const s2=smooth(ySpine2Start,ySpine2Full,y);
  const s3=smooth(ySpine3Start,ySpine3Full,y);
  const wHips=wTorso*(1-s2),wS3=wTorso*s3,wS2=Math.max(0,wTorso-wHips-wS3);
  if(adaptive&&wS3<1e-4&&wThigh>1e-4){
   const belt=4*wTorso*wThigh*(1-midLock)*(1-smooth(ySpine2Start-.03,ySpine2Start+.02,y));
   const hFront=.14*belt*smooth(hipZ-.015,hipZ+.060,z);
   const hBack=.12*belt*(1-smooth(hipZ-.060,hipZ+.015,z));
   const hTot=hFront+hBack,keep=1-hTot;
   if(wS2<1e-4){
    joints[j]=0;joints[j+1]=leg;joints[j+2]=left?104:106;joints[j+3]=left?105:107;
    weights[j]=wHips*keep;weights[j+1]=wThigh*keep;weights[j+2]=hFront;weights[j+3]=hBack;
   }else{
    joints[j]=0;joints[j+1]=leg;joints[j+2]=2;joints[j+3]=(left?104:106)+(hBack>hFront?1:0);
    weights[j]=wHips*keep;weights[j+1]=wThigh*keep;weights[j+2]=wS2*keep;weights[j+3]=hTot;
   }
  }else{
   joints[j]=0;joints[j+1]=leg;joints[j+2]=2;joints[j+3]=3;
   weights[j]=wHips;weights[j+1]=wThigh;weights[j+2]=wS2;weights[j+3]=wS3;
  }
 }
 return {joints,weights};
}
function bindOutfitPart(part,m){
 const skin=wardrobeWeights(part,m),a=part.mesh.geometry.attributes;
 a.lumiBones.array.set(skin.joints);a.lumiWeights.array.set(skin.weights);
 a.lumiBones.needsUpdate=a.lumiWeights.needsUpdate=true;
}
