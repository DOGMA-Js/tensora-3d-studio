import * as T from 'three';

// Atelier expands camera-facing ribbons on the GPU. Transport a triangular
// cross section down each actual groom curve for a camera-independent GLB.
export function exportHair(ctx,packet,items){
 const {add,mesh,material,geometry,doc}=ctx;
 const head=ctx.m.mode==='body'?5:1;
 const primitives=[];
 function attach(p){
  const n=doc.accessors[p.attributes.POSITION].count;
  const joints=new Uint8Array(n*4),weights=new Float32Array(n*4);
  for(let i=0;i<n*4;i+=4){joints[i]=head;weights[i]=1}
  p.attributes.JOINTS_0=add(joints,'VEC4');p.attributes.WEIGHTS_0=add(weights,'VEC4');
  primitives.push(p);
 }
 if(!packet){
  for(const item of items.filter(x=>x.hair)){
   const geo=item.mesh.geometry,a=geo.attributes,c=a.color;
   let rgb;
   if(c){
    rgb=new Float32Array(c.count*3);
    for(let i=0;i<c.count;i++)rgb.set([c.getX(i),c.getY(i),c.getZ(i)],i*3);
   }
   const mat=material('TENSORA Hair V10',item.original.color?.toArray()||[1,1,1],.72);
   attach(geometry(a.position.array,a.normal.array,geo.index.array,mat,rgb));
  }
 }else{
  const {data,count,color,widthMM,boost}=packet;
  const bind=new T.Matrix4().fromArray(packet.inverse);
  const normalMatrix=new T.Matrix3().getNormalMatrix(bind);
  const size=bind.getMaxScaleOnAxis();
  const points=[0,1,2,4,6,9,12,15,18,21,24,27,30,33,36,39,42,45,48,51,54,57,60,62,64,65];
  const sections=points.length,steps=sections-1;
  const v=new Float32Array(count*sections*9),norm=new Float32Array(v.length);
  const f=new Uint32Array(count*steps*18);
  const face=material('Atelier · Hair',color,.54);
  const side=new T.Vector3(),up=new T.Vector3(),point=new T.Vector3(),axis=new T.Vector3(),tmp=new T.Vector3();
  let off=0;
  for(let strand=0;strand<count;strand++){
   const start=strand*66*4;
   const row=data[start+11],random=row-Math.floor(row),density=(Math.floor(row/8)%16)/15;
   const width=size*widthMM*(.86+random*.35)*(1+Math.min(2,boost)*density*.52);
   for(let i=0;i<sections;i++){
    const j=points[i],k=start+j*4;
    point.fromArray(data,k).applyMatrix4(bind);
    axis.fromArray(data,start+Math.min(65,j+1)*4).sub(tmp.fromArray(data,start+Math.max(0,j-1)*4)).applyMatrix3(normalMatrix);
    if(axis.lengthSq()<1e-12)axis.set(0,1,0);else axis.normalize();
    if(!i)side.set(1,0,0);
    side.projectOnPlane(axis);
    if(side.lengthSq()<1e-8)side.set(0,Math.abs(axis.y)<.9?1:0,Math.abs(axis.y)<.9?0:1).projectOnPlane(axis);
    side.normalize();up.crossVectors(axis,side);
    const radius=width*(j===0?.18:1-.966*(j/65)**4);
    const base=(strand*sections+i)*3;
    for(let a=0;a<3;a++){
     const angle=a*Math.PI*2/3;
     tmp.copy(side).multiplyScalar(Math.cos(angle)).addScaledVector(up,Math.sin(angle));
     tmp.toArray(norm,(base+a)*3);
     tmp.multiplyScalar(radius).add(point).toArray(v,(base+a)*3);
     if(!i)continue;
     const x=base+a,y=base+(a+1)%3;
     f[off++]=x-3;f[off++]=y-3;f[off++]=x;
     f[off++]=x;f[off++]=y-3;f[off++]=y;
    }
   }
  }
  attach(geometry(v,norm,f,face));
  for(const band of packet.bands){
   const g=new T.TorusGeometry(band.radius,band.tube,band.radial,band.tubular);
   g.applyMatrix4(bind.clone().multiply(new T.Matrix4().fromArray(band.matrix)));
   attach(geometry(g.attributes.position.array,g.attributes.normal.array,g.index.array,material('Atelier · Band',band.color,.44)));
   g.dispose();
  }
  doc.asset.extras.strands=count;
 }
 if(primitives.length){
  mesh(packet?'Atelier hair':'V10 hair',primitives,{skin:true});
  doc.asset.extras.hair=packet?'Atelier':'V10';
 }
}
