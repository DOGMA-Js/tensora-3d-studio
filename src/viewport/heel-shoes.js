// Removable, articulated shoes in GNM body space. No body material, vertex,
// controller or saved pose is changed. The viewer has no scene lights.
import * as T from 'three';

const V=T.Vector3,Q=T.Quaternion;
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const smooth=(v,a,b)=>T.MathUtils.smoothstep(v,a,b);
const mix=(a,b,t)=>a+(b-a)*t;
const cherry=0x5a1025,edge=0x360c1b,lining=0x280e15,sole=0x21151a,tip=0x181117,gold=0xd6a45f;
const slices=80,columns=24;
function material(){
 return new T.ShaderMaterial({
  side:T.DoubleSide,
  vertexShader:`
   attribute vec3 leather; varying vec3 color; varying vec3 N; varying vec3 eye;
   void main(){
    vec4 p=modelViewMatrix*vec4(position,1.);
    N=normalMatrix*normal; eye=-p.xyz; color=leather;
    gl_Position=projectionMatrix*p;
   }`,
  fragmentShader:`
   varying vec3 color; varying vec3 N; varying vec3 eye;
   void main(){
    vec3 v=normalize(eye), n=normalize(N);
    if(dot(n,v)<0.) n=-n;
    vec3 key=normalize(vec3(-.48,.72,.62));
    vec3 h=normalize(key+v);
    float f=pow(1.-max(0.,dot(n,v)),4.);
    float gloss=smoothstep(.012,.06,color.r);
    vec3 reflected=reflect(-v,n);
    float softbox=pow(max(0.,dot(reflected,normalize(vec3(.86,.38,.28)))),24.);
    float spec=pow(max(0.,dot(n,h)),48.);
    vec3 light=vec3(.34+.15*n.y)+vec3(.94,.83,.78)*max(0.,dot(n,key));
    vec3 result=color*light+(.20+.80*gloss)*(
     vec3(.18,.14,.115)*spec+vec3(.085,.080,.09)*softbox+vec3(.048,.044,.043)*f);
    gl_FragColor=vec4(result,1.);
    #include <colorspace_fragment>
   }`
 });
}

// Rebuild the two cavity lips from the posed foot. The insole and pump
// share a continuous upper surface. Its centre dips inside the foot across
// the opening and becomes a smooth, closed vamp in front of the instep.
function makeShoe(ankle,bind,packs,dom,finish){
 const sources=[];
 for(const pack of packs.values()){
  const points=[];
  for(let j=0;j<pack.ids.length;j++){
   const k=dom[pack.ids[j]];
   if(k===ankle||k===ankle+1)points.push(3*j);
  }
  if(points.length)sources.push({pack,points});
 }
 const tint=[],index=[],count=slices+1;
 function panel(rows,palette,closed=false){
  const base=tint.length/3,n=palette.length;
  for(let i=0;i<rows;i++)for(let j=0;j<n;j++){
   const c=new T.Color(palette[j]);tint.push(c.r,c.g,c.b);
   if(i===0||(!closed&&j===n-1))continue;
   const a=base+(i-1)*n+j,b=base+(i-1)*n+(j+1)%n;
   index.push(a,b,a+n,b,b+n,a+n);
  }
  return {base,n};
 }
 const tread=panel(count,Array(9).fill(sole));
 const welts=[-1,1].map(()=>panel(count,[tip,sole,sole,edge,edge]));
 const steps=15,mid=steps+1;
 const upper=panel(count,Array(2*mid+1).fill(cherry));
 const rims=[-1,1].map(()=>panel(count,[cherry,edge,lining,lining]));
 const stemRows=[[0,tip],[.025,tip],[.055,sole],[.058,gold],[.082,gold],[.085,edge],[.17,edge],
  [.30,edge],[.45,edge],[.58,cherry],[.69,cherry],[.78,cherry],[.86,cherry],[.93,edge],[.98,edge],[1,sole]];
 const stem=panel(stemRows.length,Array(columns).fill(edge),true);
 const cap=panel(2,Array(columns).fill(tip),true);
 for(let i=0;i<stemRows.length;i++){
  const c=new T.Color(stemRows[i][1]);
  for(let j=0;j<columns;j++)c.toArray(tint,(stem.base+i*columns+j)*3);
 }
 const geo=new T.BufferGeometry(),xyz=new Float32Array(tint.length);
 const attr=new T.BufferAttribute(xyz,3).setUsage(T.DynamicDrawUsage);
 geo.setIndex(index);geo.setAttribute('position',attr);
 geo.setAttribute('leather',new T.Float32BufferAttribute(tint,3));
 const rings=sign=>Array.from({length:count},(_,i)=>Array.from({length:steps+1},(_,j)=>
  upper.base+i*upper.n+mid+sign*(mid-j)));
 geo.userData.upperRings={left:rings(-1),right:rings(1)};
 const probes=geo.userData.fitProbe={left:[],right:[]};
 const mesh=new T.Mesh(geo,finish);
 mesh.name=ankle===58?'Motion shoe R':'Motion shoe L';
 mesh.frustumCulled=false;
 const inverse=new Q(),toeInverse=new Q(),v=new V(),u=new V(),heel=new V();
 const cache=new Float32Array(sources.reduce((n,s)=>n+3*s.points.length,0));
 const xAxis=new V(),yAxis=new V(),center=new V(),tmp=new V();
 const series=()=>new Float64Array(count);
 const low=series(),hi=series(),left=series(),right=series(),bottom=series(),height=series(),work=series();
 const mouth=[series(),series()],tangent=[-2,-1,-.55,-.24,0,.24,.55,1,2];
 const hull=new Float64Array(tangent.length*count*2);
 function filter(p,n){
  for(let pass=0;pass<n;pass++){
   for(let j=1;j<slices;j++)work[j]=.25*(p[j-1]+2*p[j]+p[j+1]);
   for(let j=1;j<slices;j++)p[j]=work[j];
  }
 }
 function put(part,i,j,x,y){
  const k=3*(part.base+i*part.n+j);
  xyz[k]=center.x+x*xAxis.x+y*yAxis.x;
  xyz[k+1]=center.y+x*xAxis.y+y*yAxis.y;
  xyz[k+2]=center.z+x*xAxis.z+y*yAxis.z;
 }
 function update(s,h){
  const {ball,rotation,toeRotation}=s;
  inverse.copy(rotation).invert();toeInverse.copy(toeRotation).invert();
  heel.copy(s.heel).sub(ball).applyQuaternion(inverse);
  const seat=heel.y+h;
  let back=Infinity,front=-Infinity,k=0,width=.04;
  const pitch=smooth(h,.03,.09);
  // Project onto the two hinged axes with a continuous transition at the
  // ball. The posterior extent follows the heel pad rather than heel height.
  for(const {pack,points} of sources){
   const coords=pack.xyz||pack.base;
   for(const j of points){
    u.fromArray(coords,j).sub(ball);v.copy(u).applyQuaternion(inverse);
    if(v.z>-.038){
     tmp.copy(u).applyQuaternion(toeInverse);
     const t=smooth((v.z+tmp.z)*.5,-.022,.023);
     v.lerp(tmp,t);
    }
    back=Math.min(back,v.z);front=Math.max(front,v.z);
    width=Math.max(width,Math.abs(v.x));
    v.toArray(cache,k);k+=3;
   }
  }
  if(!k)return;
  back-=.0034;front+=.032;
  const step=(front-back)/slices;
  low.fill(Infinity);hi.fill(-Infinity);left.fill(Infinity);right.fill(-Infinity);
  // A continuous envelope avoids switching between sparse toe/heel vertices
  // as the foot bends. The lower support and leather have separate allowances.
  const reach=Math.ceil(.022/step);
  for(let j=0;j<cache.length;j+=3){
   const x=cache[j],y=cache[j+1],z=cache[j+2],p=(z-back)/step;
   for(let i=Math.max(0,Math.ceil(p-reach));i<=Math.min(slices,Math.floor(p+reach));i++){
    const dz=(i-p)*step,cost=68*dz*dz;
    low[i]=Math.min(low[i],y+cost);
    hi[i]=Math.max(hi[i],y-cost);
    left[i]=Math.min(left[i],x+cost);
    right[i]=Math.max(right[i],x-cost);
   }
  }
  for(let i=0;i<count;i++){
   const z=back+i*step;
   if(!Number.isFinite(hi[i])){hi[i]=.01;low[i]=.01;left[i]=right[i]=0}
   const arch=1-smooth(z,heel.z+.005,-.008);
   bottom[i]=Math.max(0,Math.min(seat*arch,low[i]-.004))+.008*smooth(z,.046,front);
  }
  filter(bottom,5);filter(low,4);filter(hi,6);filter(left,5);filter(right,5);
  const throat=mix(-.007,.012,pitch);
  for(let i=0;i<count;i++){
   const z=back+i*step;
   const rear=1-smooth(z,back+.003,back+.086);
   const ledge=Math.max(bottom[i]+.027,low[i]+.019);
   const side=mix(ledge,seat+.052,rear);
   const f=clamp(z/front,0,1);
   const nose=.050-.014*f-.024*f**5;
   const crown=Math.max(nose,Math.min(.055,hi[i]+.0046));
   height[i]=mix(side,crown,smooth(z,throat-.042,throat+.003));
  }
  filter(height,6);
  // Support lines in each cross-section approximate the skin at the actual
  // topline. A full-width foot bounding box leaves a gap over the arch.
  hull.fill(-Infinity);
  const N=tangent.length;
  for(let j=0;j<cache.length;j+=3){
   const x=cache[j],y=cache[j+1],z=cache[j+2],p=(z-back)/step;
   if(z>throat+.03)continue;
   for(let i=Math.max(0,Math.ceil(p-5));i<=Math.min(slices,Math.floor(p+5));i++){
    const dy=y-height[i],dz=(i-p)*step,penalty=(86+125*smooth(z,-.035,-.010))*dz*dz;
    for(let m=0;m<N;m++){
     const a=2*N*i+m,b=tangent[m]*dy-penalty;
     hull[a]=Math.max(hull[a],b-x);
     hull[a+N]=Math.max(hull[a+N],b+x);
    }
   }
  }
  for(let i=0;i<count;i++)for(let side=0;side<2;side++){
   let r=Infinity;
   for(let m=0;m<N;m++)r=Math.min(r,hull[(i*2+side)*N+m]);
   mouth[side][i]=Number.isFinite(r)?r:0;
  }
  filter(mouth[0],2);filter(mouth[1],2);
  probes.left.length=probes.right.length=0;
  for(let i=0;i<count;i++){
   const z=back+i*step,blend=smooth(z,-.022,.023);
   xAxis.set(1,0,0).applyQuaternion(rotation).lerp(tmp.set(1,0,0).applyQuaternion(toeRotation),blend);
   yAxis.set(0,1,0).applyQuaternion(rotation).lerp(tmp.set(0,1,0).applyQuaternion(toeRotation),blend);
   center.set(0,0,z).applyQuaternion(rotation).lerp(tmp.set(0,0,z).applyQuaternion(toeRotation),blend).add(ball);
   const end=clamp((z-.019)/(front-.019),0,1);
   const atBack=clamp((z-back)/.033,0,1);
   const bulb=Math.sqrt(atBack*(2-atBack));
   const atToe=Math.sqrt(Math.max(0,1-end**1.52));
   const base=bottom[i],edgeY=base+.0048;
   const turn=1-smooth(z,back+.001,back+.019);
   const gap=mouth[1][i]+mouth[0][i];
   const cx0=(left[i]+right[i])*.5;
   const toeX=ankle===58 ? .011 : -.011;
   const cx=mix(cx0,toeX,smooth(z,.029,front));
   const fit=Math.max(right[i]-cx,cx-left[i])+.0034+.0015*smooth(z,-.018,.016);
   const last=(.029+.015*smooth(z,back+.06,-.021))*bulb*atToe;
   const rx=Math.max(.00012,Math.min(.052*bulb,Math.max(fit*(1-smooth(z,front-.020,front)),last)));
   const opening=smooth(gap,.002,.023)*smooth(z,back+.001,back+.011)*(1-smooth(z,throat-.016,throat+.005));
   const roof=Math.max(edgeY+.0006,Math.min(height[i]-.002*turn,.065+seat)-.002*smooth(z,front-.008,front));
   for(let j=0;j<9;j++){
    const t=j*.25-1;put(tread,i,j,cx+rx*.96*t,base+.00055*t*t);
   }
   put(upper,i,mid,cx,roof-.005*opening);
   for(let side=0;side<2;side++){
    const sign=side?1:-1,welt=welts[side],rim=rims[side];
    const lip=sign*clamp(mouth[side][i]-sign*cx+.0021,.00005,rx-.00005);
    const half=sign*rx;
    put(welt,i,0,cx+half*.96,base+.00055);
    put(welt,i,1,cx+half*.99,base+.0011);
    put(welt,i,2,cx+half,base+.0026);
    put(welt,i,3,cx+half*.998,base+.0039);
    put(welt,i,4,cx+half*.975,edgeY);
    const endX=lip*opening;
    const rimWidth=.0022*opening;
    for(let j=0;j<=steps;j++){
     const t=j/steps;
     // Closed sections form a single uninterrupted dome. Open sections
     // narrow to the foot; the rolled lip continues into the lining.
     const angle=t*Math.PI*.5;
     const widthAtT=Math.pow(Math.max(0,Math.cos(angle)),.62-.16*smooth(z,-.014,.010));
     const y=mix(edgeY,roof,Math.sin(angle)**.85);
     const x=mix(endX,half,widthAtT)*(1-.025*(1-smooth(t,0,.14)));
     const col=mid+sign*(mid-j);
     put(upper,i,col,cx+x,y);
    }
    put(rim,i,0,cx+endX,roof);
    put(rim,i,1,cx+endX-sign*rimWidth*.55,roof+.00025*opening);
    put(rim,i,2,cx+endX-sign*rimWidth,roof-.0009*opening);
    put(rim,i,3,cx+endX-sign*rimWidth*2,roof-.004*opening);
    if(opening>.92)(side?probes.right:probes.left).push(rim.base+i*rim.n+2);
   }
  }


  // A gently swept stiletto, with a wider base on the low kitten heel.
  const pad=mix(.009,.0046,smooth(h,.03,.09));
  xAxis.set(1,0,0).applyQuaternion(rotation);
  yAxis.set(0,0,1).applyQuaternion(rotation);
  for(let i=0;i<stemRows.length;i++){
   const t=stemRows[i][0],flare=t**4;
   const rx=pad*(1-.12*Math.sin(Math.PI*t))+(Math.min(.021,width*.48)-pad)*flare;
   const rz=pad*1.06+(.016-pad)*flare;
   center.copy(s.heel).add(tmp.set(0,(h+.002)*t,-.003*Math.sin(Math.PI*t)+.003*t*t).applyQuaternion(rotation));
   for(let j=0;j<columns;j++){
    const a=2*Math.PI*j/columns,x=rx*Math.sin(a),z=rz*Math.cos(a);
    put(stem,i,j,x,z);
    if(i===0){put(cap,0,j,0,0);put(cap,1,j,x,z)}
   }
  }
  // The contact solver supplies point anchors. A tilted pad has finite
  // width, so flatten only its overhanging edge at the floor plane.
  const floor=Math.min(0,s.heel.y,s.ball.y,s.toe.y);
  for(let j=1;j<xyz.length;j+=3)if(xyz[j]<floor)xyz[j]=floor;
  attr.needsUpdate=true;geo.computeVertexNormals();
 }
 return {mesh,update};
}

export function createHeelShoes(scene,bind,packs,dom){
 const finish=material();
 const pumps=[58,62].map(i=>makeShoe(i,bind,packs,dom,finish));
 const group=new T.Group();group.name='Motion shoes';group.visible=false;
 for(const shoe of pumps)group.add(shoe.mesh);
 scene.add(group);
 const hide=()=>{group.visible=false};
 return {
  update(pose){
   if(!(pose?.heelCm>0)||pose.soles?.length!==2){hide();return}
   for(let i=0;i<2;i++)pumps[i].update(pose.soles[i],pose.heelCm*.01);
   group.visible=true;
  },
  hide,
  dispose(){scene.remove(group);for(const {mesh} of pumps)mesh.geometry.dispose();finish.dispose()}
 };
}
