import * as T from 'three';
// Decode only active morph deltas. Allocating all 735 targets on the GPU would exceed
// the WebGL texture array limit on many devices.
export function attachRig(model,data,camera,canvas,schedule,onPick,frame){
 const size=new DataView(data).getUint32(12,true);
 const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,size)));
 const m=doc.extras.gnm, n=m.nativeCount, count=m.controlCount;
 const block=(i,C=Float32Array)=>{const v=doc.bufferViews[i];return new C(data,28+size+(v.byteOffset||0),v.byteLength/C.BYTES_PER_ELEMENT)};
 const attr=(i,C)=>block(doc.accessors[i].bufferView,C);
 const joints=doc.skins[0].joints.map(i=>doc.nodes[i]), names=doc.meshes[0].extras.targetNames;
 const angles=Array.from({length:count},()=>[0,0,0]),weights=Array(names.length).fill(0);
 const ctrl=block(m.controlWeights),groups=block(m.groups),dom=new Uint8Array(n);
 for(let k=1;k<count;k++)for(let i=0;i<n;i++)if(ctrl[k*n+i]>ctrl[dom[i]*n+i])dom[i]=k;
 const ranges=model.body?{torso:[0,3],neck:[4,4],right_arm:[8,10],right_palm:[11,31],left_arm:[32,34],left_palm:[35,55],right_leg:[56,57],right_foot:[58,59],left_leg:[60,61],left_foot:[62,63]}:{neck:[0,0],head:[1,3]};
 const has=(key,i)=>{
  const r=ranges[key];if(r)return dom[i]>=r[0]&&dom[i]<=r[1];
  if(key==='mouth')return ['upper_lip','lower_lip','teeth','tongue','mouth_sock','gums'].some(k=>has(k,i));
  return groups[m.groupNames.indexOf(key)*n+i]>.001;
 };
 const parts=[...new Set(['head','neck','eyes','left_eye','right_eye','nose_region','ears','mouth','upper_lip','lower_lip','teeth','tongue',...Object.keys(ranges),...m.groupNames])];
 const prims=doc.meshes.flatMap(x=>x.primitives),packs=new Map(),items=[];
 if(prims.length!==model.items.length)throw Error('모델이 변경되었습니다.');
 model.items.forEach(({mesh},i)=>{
  const g=mesh.geometry,p=prims[i],a=p.attributes,key=a.POSITION;
  if(!packs.has(key)){
   const mapBv=m.maps[key];
   const vcount=g.attributes.position.count;
   const ids=mapBv!=null?block(mapBv,Uint16Array):null;
   const slots=[0,1].filter(k=>a['JOINTS_'+k]!=null).map(k=>[attr(a['JOINTS_'+k],Uint8Array),attr(a['WEIGHTS_'+k])]);
   packs.set(key,{ids,slots,base:g.attributes.position.array.slice(),norm:g.attributes.normal.array.slice(),targets:p.targets,
    color:new T.BufferAttribute(new Float32Array(vcount),1),geoms:new Set()});
  }
  const pack=packs.get(key);
  if(pack.ids&&pack.ids.length!==g.attributes.position.count)throw Error('정점 순서가 일치하지 않습니다.');
  pack.geoms.add(g);items.push({mesh,g,pack,index:g.index});
 });
 for(const {g,pack} of items)g.setAttribute('rigHighlight',pack.color);
 const scene=model.root.children[0],lines=new T.BufferGeometry(),dots=new T.BufferGeometry();
 const sticks=new T.LineSegments(lines,new T.LineBasicMaterial({color:0x0586b5,depthTest:false,transparent:true,depthWrite:false}));
 const pivots=new T.Points(dots,new T.PointsMaterial({size:5,color:0x054362,depthTest:false,transparent:true,depthWrite:false}));
 for(const [i,o] of [sticks,pivots].entries()){o.visible=false;o.frustumCulled=false;o.renderOrder=10+i;scene.add(o)}
 let displayBones=false;const bones=(v)=>{displayBones=v;sticks.visible=pivots.visible=v&&!solo;schedule()};
 const baseBind=m.centers.map(v=>new T.Vector3(...v)),axes=m.axes.map(v=>new T.Vector3(...v).normalize());
 const cerv=m.cervical||null;
 const cervDqs=cerv?.dqsMask!=null?block(cerv.dqsMask):null;
 const cervCorrectives=cerv?(cerv.correctives||[]).map(c=>({name:c.name,ids:block(c.indices,Uint16Array),vals:block(c.values)})):[];
 const oralMeta=m.oral||null;
 const oralTargets=new Map();
 if(oralMeta?.targets){
  for(const o of oralMeta.targets)oralTargets.set(o.name,{ids:block(o.indices,Uint16Array),vals:block(o.values)});
 }
 const oralState={viseme:'sil',strength:0,jawOpen:0,customWeights:{}};
 function clampCervical(p,y,r){
  const lim=cerv?.limitsDeg||{pitch:[-60,55],yaw:[-75,75],roll:[-40,40]};
  let cp=Math.max(lim.pitch[0],Math.min(lim.pitch[1],p));
  let cy=Math.max(lim.yaw[0],Math.min(lim.yaw[1],y));
  let cr=Math.max(lim.roll[0],Math.min(lim.roll[1],r));
  const np=cp/(cp>=0?lim.pitch[1]:Math.abs(lim.pitch[0])),ny=cy/lim.yaw[1],nr=cr/lim.roll[1];
  const rad=Math.hypot(np,ny,nr);
  if(rad>1.18){const sc=1.18/rad;cp*=sc;cy*=sc;cr*=sc}
  return [cp,cy,cr];
 }
 function evalCervicalRbf(p,y,r){
  if(!cervCorrectives.length)return null;
  if(Math.abs(p)<1e-4&&Math.abs(y)<1e-4&&Math.abs(r)<1e-4)return null;
  const qp=p/55,qy=y/75,qr=r/40,mag=Math.hypot(qp,qy,qr);
  const w=new Float32Array(12);
  w[0]=Math.max(0,Math.min(1.18,y/65));w[1]=Math.max(0,Math.min(1.18,-y/65));
  w[2]=Math.max(0,Math.min(1.15,p/50));w[3]=Math.max(0,Math.min(1.15,-p/55));
  w[4]=Math.max(0,Math.min(1.12,r/38));w[5]=Math.max(0,Math.min(1.12,-r/38));
  for(let i=0;i<6;i++)w[i]=w[i]*(0.25+0.75*Math.min(1,w[i]));
  const combos=[
   [6,38,50,0,Math.max(0,p/38)*Math.max(0,y/50)],[7,38,-50,0,Math.max(0,p/38)*Math.max(0,-y/50)],
   [8,-40,50,0,Math.max(0,-p/40)*Math.max(0,y/50)],[9,-40,-50,0,Math.max(0,-p/40)*Math.max(0,-y/50)],
   [10,0,48,28,Math.max(0,y/48)*Math.max(0,r/28)],[11,0,-48,-28,Math.max(0,-y/48)*Math.max(0,-r/28)],
  ];
  for(const [idx,pc,yc,rc,prod] of combos){
   if(prod<=1e-6)continue;
   const d2=(qp-pc/55)**2+(qy-yc/75)**2+(qr-rc/40)**2;
   w[idx]=Math.min(1.15,Math.min(1.15,prod)*(0.45+0.55*Math.exp(-0.55*d2)));
  }
  const env=Math.min(1,mag/0.05);
  for(let i=0;i<12;i++)w[i]*=env;
  return w;
 }
 let rotation,translation,selected='',solo=false,lastHeadAngles=[0,0,0];
 function solve(){
  const local=angles.map((v,idx)=>{
   let a=v;
   if(cerv&&idx===cerv.headJoint){a=clampCervical(v[0],v[1],v[2]);lastHeadAngles=a}
   return new T.Quaternion().setFromEuler(new T.Euler(...a.map(T.MathUtils.degToRad)));
  });
  const bind=baseBind.map(v=>v.clone()),direction=block(m.fittedJointIdentity);
  const idEnd=Math.min(...['pupilTargetStart','eyelidTargetStart','cervicalTargetStart','oralTargetStart'].map(k=>m[k]).filter(x=>x!=null),weights.length);
  for(let j=m.expressionCount;j<idEnd;j++)if(weights[j]){
   for(let i=0;i<count;i++){
    const k=((j-m.expressionCount)*count+i)*3;
    bind[i].addScaledVector(new T.Vector3().fromArray(direction,k),weights[j]);
   }
  }
  const world=[],pos=[],points=[],edges=[];
  for(let i=0;i<count;i++){
   const p=m.parents[i];
   world[i]=local[i].clone();pos[i]=p<0?bind[i].clone():bind[i].clone().sub(bind[p]);
   if(p>=0){world[i].premultiply(world[p]);pos[i].applyQuaternion(world[p]).add(pos[p]);edges.push(...pos[p].toArray(),...pos[i].toArray())}
   points.push(...pos[i].toArray());
  }
  for(const [g,raw] of [[lines,edges],[dots,points]]){
   if(!g.attributes.position)g.setAttribute('position',new T.Float32BufferAttribute(raw,3));
   else {g.attributes.position.array.set(raw);g.attributes.position.needsUpdate=true}
  }
  const dq=m.control.map((c,d)=>{
   const q=world[c].clone(),k=m.driver[d];
   if(k>=0){
    const hi=cerv?.helperIndices?cerv.helperIndices.indexOf(d):-1;
    if(hi>=0){
     // Anatomical cervical helper: distribute BOTH axial twist AND swing along C7->C4->C1!
     const tw=cerv.twistFractions[hi],sw=cerv.swingFractions[hi];
     const [hp,hy,hr]=lastHeadAngles;
     const qh=new T.Quaternion().setFromEuler(new T.Euler(T.MathUtils.degToRad(hp*sw),T.MathUtils.degToRad(hy*tw),T.MathUtils.degToRad(hr*sw)));
     return q.multiply(qh).normalize();
    }
    const a=axes[c],b=local[k],dot=b.x*a.x+b.y*a.y+b.z*a.z;
    const rad=2*Math.atan2(dot,b.w),t=Math.atan2(Math.sin(rad),Math.cos(rad));
    q.multiply(new T.Quaternion().setFromAxisAngle(a,t*(m.fraction[d]-(k===c?1:0))));
   }
   return q.normalize();
  });
  // Compute articulated bind & world positions for every deformation joint (including cervical helper pivots!)
  const defBind=m.control.map((c,d)=>{
   const hi=cerv?.helperIndices?cerv.helperIndices.indexOf(d):-1;
   if(hi>=0){
    const s=[0.24,0.56,0.84][hi];
    return bind[cerv.neckJoint].clone().lerp(bind[cerv.headJoint],s);
   }
   return bind[c].clone();
  });
  const defPos=m.control.map((c,d)=>{
   const hi=cerv?.helperIndices?cerv.helperIndices.indexOf(d):-1;
   if(hi>=0){
    const prevD=hi===0?cerv.neckJoint:cerv.helperIndices[hi-1];
    const seg=defBind[d].clone().sub(defBind[prevD]);
    return (hi===0?pos[cerv.neckJoint]:null);
   }
   return pos[c].clone();
  });
  if(cerv?.helperIndices){
   const chain=[cerv.neckJoint,...cerv.helperIndices,cerv.headJoint];
   let curP=pos[cerv.neckJoint].clone();
   for(let s=1;s<chain.length;s++){
    const prev=chain[s-1],cur=chain[s];
    const seg=defBind[cur].clone().sub(defBind[prev]).applyQuaternion(dq[prev]);
    curP=curP.clone().add(seg);
    defPos[cur]=curP;
   }
   // Propagate articulated head position to child eye joints!
   const headShift=defPos[cerv.headJoint].clone().sub(pos[cerv.headJoint]);
   for(let d=0;d<count;d++)if(m.parents[d]===cerv.headJoint)defPos[d]=pos[d].clone().add(headShift);
  }
  rotation=dq.map((q,i)=>{const p=m.parents[i];return (p<0?q:dq[p].clone().invert().multiply(q)).toArray()});
  translation=m.control.map((c,i)=>{const p=m.parents[i];return (p<0?defPos[i]:defPos[i].clone().sub(defPos[p]).applyQuaternion(dq[p].clone().invert())).toArray()});
  const mats=dq.map((q,i)=>{
   const off=defPos[i].clone().sub(defBind[i].clone().applyQuaternion(q));
   return new T.Matrix4().makeRotationFromQuaternion(q).setPosition(off).elements;
  });
  // Dual quaternion [qr(w,x,y,z), qd(w,x,y,z)] per joint for volume-preserving cervical DQS!
  const dqs=dq.map((q,i)=>{
   const off=defPos[i].clone().sub(defBind[i].clone().applyQuaternion(q));
   const rw=q.w,rx=q.x,ry=q.y,rz=q.z,tx=off.x,ty=off.y,tz=off.z;
   return [rw,rx,ry,rz,
    0.5*(-tx*rx-ty*ry-tz*rz),
    0.5*( tx*rw+ty*rz-tz*ry),
    0.5*(-tx*rz+ty*rw+tz*rx),
    0.5*( tx*ry-ty*rx+tz*rw)];
  });
  return {mats,dqs};
 }
 function deform(){
  const {mats,dqs}=solve();
  const rbfW=cerv?evalCervicalRbf(...lastHeadAngles):null;
  // Active oral targets (viseme + TMJ jaw + custom speech sequence weights!)
  const activeOral=[];
  if(oralState.viseme&&oralState.viseme!=='sil'&&oralState.strength>1e-4){
   const t=oralTargets.get('viseme_'+oralState.viseme);if(t)activeOral.push([t,oralState.strength]);
  }
  if(oralState.jawOpen>1e-4){
   const t=oralTargets.get('oralJawOpen');if(t)activeOral.push([t,oralState.jawOpen]);
  }
  for(const [k,v] of Object.entries(oralState.customWeights)){
   if(Math.abs(v)>1e-4){const t=oralTargets.get(k);if(t)activeOral.push([t,v])}
  }
  // Build native-indexed sparse additive buffer for cervical RBF + oral targets (fast O(active))
  let nativeAdd=null;
  if((rbfW&&cervCorrectives.length)||activeOral.length){
   nativeAdd=new Float32Array(n*3);
   if(rbfW){
    for(let k=0;k<cervCorrectives.length;k++){
     const w=rbfW[k];if(!w||Math.abs(w)<1e-5)continue;
     const {ids,vals}=cervCorrectives[k];
     for(let j=0;j<ids.length;j++){const o=ids[j]*3;nativeAdd[o]+=w*vals[j*3];nativeAdd[o+1]+=w*vals[j*3+1];nativeAdd[o+2]+=w*vals[j*3+2]}
    }
   }
   for(const [t,w] of activeOral){
    const {ids,vals}=t;
    for(let j=0;j<ids.length;j++){const o=ids[j]*3;nativeAdd[o]+=w*vals[j*3];nativeAdd[o+1]+=w*vals[j*3+1];nativeAdd[o+2]+=w*vals[j*3+2]}
   }
  }
  for(const p of packs.values()){
   const base=p.base.slice(),normal=p.norm,xyz=new Float32Array(base.length),out=new Float32Array(normal.length);
   weights.forEach((v,i)=>{
    if(!v)return;
    const a=doc.accessors[p.targets[i].POSITION],s=a.sparse;
    if(s){
     const ids=block(s.indices.bufferView,Uint16Array),values=block(s.values.bufferView);
     for(let k=0;k<ids.length;k++)for(let j=0;j<3;j++)base[ids[k]*3+j]+=v*values[k*3+j];
    }else{const values=block(a.bufferView);for(let j=0;j<base.length;j++)base[j]+=v*values[j]}
   });
   if(nativeAdd&&p.ids){
    for(let vi=0;vi<p.ids.length;vi++){
     const ni=p.ids[vi]*3,bi=vi*3;
     base[bi]+=nativeAdd[ni];base[bi+1]+=nativeAdd[ni+1];base[bi+2]+=nativeAdd[ni+2];
    }
   }
   for(const [ji,wt] of p.slots)for(let j=0;j<ji.length;j++){
    const v=wt[j];if(!v)continue;
    const b=mats[ji[j]],i=(j>>2)*3;
    for(let k=0;k<3;k++){
     xyz[i+k]+=v*(base[i]*b[k]+base[i+1]*b[k+4]+base[i+2]*b[k+8]+b[k+12]);
     out[i+k]+=v*(normal[i]*b[k]+normal[i+1]*b[k+4]+normal[i+2]*b[k+8]);
    }
   }
   // Hybrid Dual-Quaternion Skinning in mobile cervical collar (eliminates candy-wrapper collapse!)
   if(cervDqs&&p.ids&&p.slots.length){
    const nVert=p.ids.length;
    for(let vi=0;vi<nVert;vi++){
     const alpha=cervDqs[p.ids[vi]];if(alpha<=1e-4)continue;
     let rw=0,rx=0,ry=0,rz=0,dw=0,dx=0,dy=0,dz=0,refW=0,refX=0,refY=0,refZ=0,hasRef=false;
     for(const [ji,wt] of p.slots){
      const o=vi*4;
      for(let s=0;s<4;s++){
       const wv=wt[o+s];if(wv<=1e-6)continue;
       const q=dqs[ji[o+s]];
       if(!hasRef){refW=q[0];refX=q[1];refY=q[2];refZ=q[3];hasRef=true}
       const sgn=(refW*q[0]+refX*q[1]+refY*q[2]+refZ*q[3])<0?-wv:wv;
       rw+=sgn*q[0];rx+=sgn*q[1];ry+=sgn*q[2];rz+=sgn*q[3];
       dw+=sgn*q[4];dx+=sgn*q[5];dy+=sgn*q[6];dz+=sgn*q[7];
      }
     }
     const len=Math.hypot(rw,rx,ry,rz);if(len<1e-8)continue;
     const inv=1/len;rw*=inv;rx*=inv;ry*=inv;rz*=inv;dw*=inv;dx*=inv;dy*=inv;dz*=inv;
     const dot=rw*dw+rx*dx+ry*dy+rz*dz;dw-=dot*rw;dx-=dot*rx;dy-=dot*ry;dz-=dot*rz;
     const tx=2*(-dw*rx+dx*rw-dy*rz+dz*ry),ty=2*(-dw*ry+dx*rz+dy*rw-dz*rx),tz=2*(-dw*rz-dx*ry+dy*rx+dz*rw);
     const bi=vi*3,px=base[bi],py=base[bi+1],pz=base[bi+2];
     const t1x=2*(ry*pz-rz*py),t1y=2*(rz*px-rx*pz),t1z=2*(rx*py-ry*px);
     const dpx=px+rw*t1x+(ry*t1z-rz*t1y)+tx;
     const dpy=py+rw*t1y+(rz*t1x-rx*t1z)+ty;
     const dpz=pz+rw*t1z+(rx*t1y-ry*t1x)+tz;
     xyz[bi]=(1-alpha)*xyz[bi]+alpha*dpx;
     xyz[bi+1]=(1-alpha)*xyz[bi+1]+alpha*dpy;
     xyz[bi+2]=(1-alpha)*xyz[bi+2]+alpha*dpz;
    }
   }
   for(const g of p.geoms){
    const a=g.attributes;
    a.position.array.set(xyz);a.normal.array.set(out);a.position.needsUpdate=a.normal.needsUpdate=true;
    g.boundingSphere=g.boundingBox=null;
   }
  }
  schedule();
 }
 function select(key='',only=false){
  selected=key;solo=only&&!!key;bones(displayBones);
  for(const p of packs.values()){
   if(!p.ids){p.color.array.fill(0);p.color.needsUpdate=true;continue}
   for(let j=0;j<p.ids.length;j++)p.color.array[j]=key&&has(key,p.ids[j])?1:0;
   p.color.needsUpdate=true;
  }
  for(const {g,index,pack} of items){
   if(!solo){g.setIndex(index);g.setDrawRange(0,Infinity);continue}
   const a=index.array,c=pack.color.array,out=[];
   for(let j=0;j<a.length;j+=3)if(c[a[j]]+c[a[j+1]]+c[a[j+2]]>=2)out.push(a[j],a[j+1],a[j+2]);
   if(!g.userData.rigIndex)g.userData.rigIndex=new T.BufferAttribute(new a.constructor(a.length),1);
   const scratch=g.userData.rigIndex;scratch.array.set(out);scratch.needsUpdate=true;
   g.setIndex(scratch);g.setDrawRange(0,out.length);
  }
  if(solo)for(const p of packs.values()){p.color.array.fill(0);p.color.needsUpdate=true}
  schedule();
 }
 function focus(){
  const box=new T.Box3(),point=new T.Vector3();
  for(const p of packs.values()){
   if(!p.ids)continue;
   const a=p.geoms.values().next().value.attributes.position;
   for(let i=0;i<p.ids.length;i++)if(!selected||has(selected,p.ids[i]))box.expandByPoint(point.fromBufferAttribute(a,i));
  }
  if(!box.isEmpty())frame(box.getBoundingSphere(new T.Sphere()));
 }
 const abort=new AbortController(),listen=(ev,fn)=>canvas.addEventListener(ev,fn,{signal:abort.signal});
 let start;
 listen('pointerdown',e=>{start=e.isPrimary&&e.button===0&&!e.shiftKey&&!e.ctrlKey?[e.clientX,e.clientY]:null});
 listen('pointercancel',()=>start=null);
 listen('pointermove',e=>{if(start&&Math.hypot(e.clientX-start[0],e.clientY-start[1])>4)start=null});
 listen('pointerup',e=>{
  if(!start||!e.isPrimary)return;start=null;
  const r=canvas.getBoundingClientRect(),cast=new T.Raycaster();
  cast.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);
  const hit=cast.intersectObjects(items.filter(t=>t.pack.ids).map(t=>t.mesh).filter(x=>x.visible),false)[0];
  if(!hit)return;
  const idx=items.find(t=>t.mesh===hit.object).pack.ids[hit.face.a],joint=dom[idx];
  const key=['left_eye','right_eye','upper_lip','lower_lip','tongue','teeth','ears','nose_region','chin_region','mouth','head'].find(k=>has(k,idx))||
   Object.keys(ranges).find(k=>has(k,idx))||'skin';
  onPick(key,joint);
 });
 solve();
 return {parts,names,joints:joints.slice(0,count).map(x=>x.name),jointCount:joints.length,exprCount:m.expressionCount,
  pupilStart:m.pupilTargetStart??-1,pupilNames:m.pupilTargetNames??[],
  eyelidStart:m.eyelidTargetStart??-1,eyelidNames:m.eyelidTargetNames??[],
  cervical:cerv,oral:oralMeta,oralState,
  setOral(patch){Object.assign(oralState,patch);deform()},
  angles,weights,select,focus,bones,deform,
  state:()=>({rotation,translation,weights}),dispose(){
   abort.abort();select();
   for(const p of packs.values())for(const g of p.geoms){
    g.attributes.position.array.set(p.base);g.attributes.normal.array.set(p.norm);g.attributes.position.needsUpdate=g.attributes.normal.needsUpdate=true;
    g.boundingSphere=g.boundingBox=null;
   }
   for(const o of [sticks,pivots]){scene.remove(o);o.geometry.dispose();o.material.dispose()}
  }};
}