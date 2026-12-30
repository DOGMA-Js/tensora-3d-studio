import * as T from 'three';

// The workspace's orthographic edit pass for the saved rest mesh. The selection pass
// renders front-facing triangle IDs with a depth buffer, never mirrored UVs.
export async function regionViewport(host,buffer,count){
 const view=new DataView(buffer),size=view.getUint32(12,true);
 const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,size)));
 const part=doc.meshes[0].primitives[0];
 function block(i){
  const b=doc.bufferViews[i];return new Uint8Array(buffer,28+size+(b.byteOffset||0),b.byteLength);
 }
 function get(i){
  const a=doc.accessors[i],b=block(a.bufferView);
  const C={5126:Float32Array,5125:Uint32Array,5123:Uint16Array,5121:Uint8Array}[a.componentType];
  return new C(b.buffer,b.byteOffset+(a.byteOffset||0),a.count*({SCALAR:1,VEC3:3,VEC2:2}[a.type]));
 }
 const index=get(part.indices),verts=get(part.attributes.POSITION);
 if(index.length!==count*3)throw Error('모델이 바뀌었습니다. 다시 열어 주세요.');
 const geo=new T.BufferGeometry();
 geo.setIndex(new T.BufferAttribute(index,1));
 geo.setAttribute('position',new T.BufferAttribute(verts,3));
 geo.setAttribute('normal',new T.BufferAttribute(get(part.attributes.NORMAL),3));
 geo.setAttribute('uv',new T.BufferAttribute(get(part.attributes.TEXCOORD_0),2));
 geo.computeBoundingBox();
 const center=geo.boundingBox.getCenter(new T.Vector3()),bounds=geo.boundingBox.getSize(new T.Vector3()),height=bounds.y;
 async function texture(blob){
  const bm=await createImageBitmap(blob,{imageOrientation:'none',premultiplyAlpha:'none',colorSpaceConversion:'none'});
  const tex=new T.Texture(bm);tex.colorSpace=T.SRGBColorSpace;tex.flipY=false;tex.needsUpdate=true;return tex;
 }
 const original=await texture(new Blob([block(doc.images[0].bufferView)],{type:'image/png'}));
 const renderer=new T.WebGLRenderer({alpha:true,antialias:true});
 const canvas=renderer.domElement;canvas.className='rpCanvas';host.prepend(canvas);
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.001,height*8);
 const mat=new T.MeshStandardMaterial({map:original,roughness:.87,metalness:0});
 const obj=new T.Mesh(geo,mat);scene.add(obj);
 const fill=new T.HemisphereLight(0xfff7f0,0xabb5cc,1.42),lamp=new T.DirectionalLight(0xfff7ef,1.64);
 scene.add(fill,lamp);
 const selectedGeometry=new T.BufferGeometry();
 selectedGeometry.setAttribute('position',geo.attributes.position);
 const tint=new T.MeshBasicMaterial({color:0x24e6c1,transparent:true,opacity:.48,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1,depthWrite:false});
 const selection=new T.Mesh(selectedGeometry,tint);scene.add(selection);
 const idScene=new T.Scene(),deindexed=geo.toNonIndexed(),colors=new Uint8Array(index.length*3);
 for(let i=0;i<index.length;i++){
  const id=1+Math.floor(i/3);
  colors.set([id&255,(id>>8)&255,id>>16],3*i);
 }
 deindexed.setAttribute('color',new T.BufferAttribute(colors,3,true));
 const idMat=new T.MeshBasicMaterial({vertexColors:true,toneMapped:false});
 idScene.add(new T.Mesh(deindexed,idMat));
 // Occlude the editable surface where another material is in front.
 const others=[],extraMaps=[];
 for(const p of doc.meshes[0].primitives.slice(1)){
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.BufferAttribute(get(p.attributes.POSITION),3));g.setIndex(new T.BufferAttribute(get(p.indices),1));
  const material=doc.materials[p.material??0];
  const tex=material?.pbrMetallicRoughness?.baseColorTexture;
  if(tex&&p.attributes.TEXCOORD_0!=null&&material.alphaMode!=='BLEND'){
   g.setAttribute('uv',new T.BufferAttribute(get(p.attributes.TEXCOORD_0),2));
   if(p.attributes.NORMAL!=null)g.setAttribute('normal',new T.BufferAttribute(get(p.attributes.NORMAL),3));else g.computeVertexNormals();
   let surface=mat;
   const image=doc.textures[tex.index].source;
   if(image!==0){
    const map=await texture(new Blob([block(doc.images[image].bufferView)],{type:'image/png'}));
    surface=new T.MeshStandardMaterial({map,roughness:.88});
    extraMaps.push(surface);
   }
   scene.add(new T.Mesh(g,surface));
  }
  const black=new T.MeshBasicMaterial({color:0});const other=new T.Mesh(g,black);
  idScene.add(other);others.push(other)
 }
 const target=new T.WebGLRenderTarget(1,1,{depthBuffer:true});
 const coverageGeo=new T.MeshBasicMaterial({transparent:true,opacity:.82,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2,depthWrite:false});
 const coverage=new T.Mesh(geo,coverageGeo);coverage.visible=false;scene.add(coverage);
 const marks=[];const ray=new T.Raycaster();
 let w=1,h=1,yaw=.48,pitch=.02,scale=1.18,focus=center.clone(),preview=null,map=null,closed=false;
 let mode='select',right=0,bottom=0;
 // Offset the orthographic projection instead of moving the orbit target.
 // The visible pass, ID buffer and correspondence rays use one full-size camera.
 const units=()=>scale*Math.max(height/Math.max(1,h-bottom),Math.max(bounds.x,bounds.z)/Math.max(1,w-right));
 function dir(){return new T.Vector3(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch))}
 function draw(){
  if(closed)return;
  camera.position.copy(focus).addScaledVector(dir(),height*2.2);camera.lookAt(focus);
  const step=units()*.5;
  Object.assign(camera,{left:-(w-right)*step,right:(w+right)*step,top:(h-bottom)*step,bottom:-(h+bottom)*step});
  camera.updateProjectionMatrix();camera.updateMatrixWorld();
  lamp.position.copy(camera.position).add(new T.Vector3(-height,height*1.2,0));
  mat.map=mode==='original'||mode==='select'?original:(preview||original);
  selection.visible=mode==='select'&&selection.geometry.index!==null;
  coverage.visible=mode==='mark'&&!!map;
  for(const el of marks){
   const p=el.xyz.clone().project(camera);
   el.node.style.left=((p.x+1)*50)+'%';el.node.style.top=((1-p.y)*50)+'%';
  }
  renderer.render(scene,camera);
 }
 function resize(){
  const rect=host.getBoundingClientRect();if(!rect.width||!rect.height||closed)return;
  w=Math.max(1,Math.round(rect.width));h=Math.max(1,Math.round(rect.height));renderer.setSize(w,h,false);target.setSize(w,h);draw();
 }
 const ro=new ResizeObserver(resize);ro.observe(host);
 function select(set,fit=false){
  const ids=[];
  for(const i of set)ids.push(index[i*3],index[i*3+1],index[i*3+2]);
  const old=selection.geometry;
  const g=new T.BufferGeometry();g.setAttribute('position',geo.attributes.position);g.setIndex(ids);
  selection.geometry=g;if(old!==selectedGeometry)old.dispose();
  if(fit&&ids.length){
   const box=new T.Box3(),point=new T.Vector3();
   for(const i of ids)box.expandByPoint(point.fromBufferAttribute(geo.attributes.position,i));
   focus=box.getCenter(focus);const size=box.getSize(point);
   const fw=Math.max(1,w-right),fh=Math.max(1,h-bottom);
   scale=T.MathUtils.clamp(1.65*Math.max(size.y/fh,size.x/fw,size.z/fw)/(units()/scale),.047,1.25);
  }
  mode='select';draw()
 }
 function pickPixels(stroke){
  const pixels=new Uint8Array(w*h*4);
  renderer.setRenderTarget(target);renderer.render(idScene,camera);
  renderer.readRenderTargetPixels(target,0,0,w,h,pixels);renderer.setRenderTarget(null);
  const ctx=stroke.getContext('2d'),scaled=document.createElement('canvas');
  scaled.width=w;scaled.height=h;const c=scaled.getContext('2d');c.drawImage(stroke,0,0,w,h);
  const mask=c.getImageData(0,0,w,h).data,found=new Set();
  for(let i=0;i<w*h;i++){
   if(mask[i*4+3]<90)continue;
   const j=((h-1-Math.floor(i/w))*w+(i%w))*4;
   const id=(pixels[j]|(pixels[j+1]<<8)|(pixels[j+2]<<16))-1;
   if(id>=0&&id<count)found.add(id);
  }
  return found;
 }
 function free(tex){if(tex){tex.image?.close?.();tex.dispose()}}
 function landmarks(points){
  for(const m of marks)m.node.remove();marks.length=0;
  points.forEach((p,i)=>{const e=document.createElement('b');e.textContent=String(i+1);e.className='rpMark';host.append(e);marks.push({node:e,xyz:new T.Vector3(...p)})});draw();
 }
 resize();
 return {
  select,pickPixels,landmarks,
  frame(reservedRight,reservedBottom){right=reservedRight;bottom=reservedBottom;draw()},
  point(x,y){ray.setFromCamera({x:2*x-1,y:1-2*y},camera);return ray.intersectObject(obj,false)[0]?.point.toArray()},
  direction(){return dir().toArray()},
  mapPoint(point){const p=new T.Vector3(...point).project(camera);return [(p.x+1)*w*.5,(1-p.y)*h*.5]},
  view(deg){yaw=deg*Math.PI/180;pitch=0;draw()},
  turn(dx,dy){yaw-=dx*.009;pitch=T.MathUtils.clamp(pitch+dy*.008,-1.35,1.35);draw()},
  pan(dx,dy){focus.add(new T.Vector3(-dx,dy,0).multiplyScalar(units()).applyQuaternion(camera.quaternion));draw()},
  zoom(v){scale=T.MathUtils.clamp(scale*v,.025,2.2);draw()},
  home(){scale=1.18;focus.copy(center);yaw=0;pitch=0;draw()},
  show(v){mode=v;draw()},
  async present(png,status){
   const tex=await texture(png);
   const bm=await createImageBitmap(status);
   const c=document.createElement('canvas');c.width=bm.width;c.height=bm.height;
   const ctx=c.getContext('2d');ctx.drawImage(bm,0,0);bm.close();
   const rgb=ctx.getImageData(0,0,c.width,c.height),d=rgb.data;
   for(let i=0;i<d.length;i+=4){
    const a=d[i];if(!a){d[i+3]=0;continue}
    d[i]=a>220?36:255;d[i+1]=a>220?229:155;d[i+2]=a>220?184:53;d[i+3]=215;
   }
   ctx.putImageData(rgb,0,0);
   const flag=new T.CanvasTexture(c);flag.colorSpace=T.SRGBColorSpace;flag.flipY=false;
   if(closed){free(tex);free(flag);return}
   free(preview);free(map);preview=tex;map=flag;coverageGeo.map=flag;coverageGeo.needsUpdate=true;mode='after';draw();
  },
  dispose(){
   closed=true;ro.disconnect();free(original);free(preview);free(map);landmarks([]);
   for(const surface of extraMaps){free(surface.map);surface.dispose()}
   for(const o of others){o.geometry.dispose();o.material.dispose()}
   for(const resource of [geo,deindexed,mat,idMat,selectedGeometry,selection.geometry,tint,coverageGeo,target])resource.dispose();
   renderer.dispose();renderer.forceContextLoss();canvas.remove();
  }
 };
}
