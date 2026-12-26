import * as T from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { bakeAmbient } from './ambient.js';
import { describe, prepare, display } from './finish.js';

export const angles=Object.freeze({front:0,three:.505,left:-Math.PI/2,right:Math.PI/2,back:Math.PI,
  left45:-Math.PI/4,left90:-Math.PI/2,left135:-Math.PI*.75,
  right45:Math.PI/4,right90:Math.PI/2,right135:Math.PI*.75});
export const framing=(shape,aspect)=>Math.min(shape.body?.84:.76,.895*aspect/shape.extent);
export function release(model){
  if(!model) return;
  model.sculptBase=null;
  const resources = new Set(), images = new Set();
  for(const item of model.items) {
    resources.add(item.mesh.geometry);
    for(const m of [item.original,item.clay,item.texture,item.wire?.material]) {
      if(!m) continue;
      resources.add(m);
      for(const value of Object.values(m)) if(value?.isTexture) {
        resources.add(value); images.add(value.image);
      }
    }
  }
  for(const r of resources) r.dispose();
  for(const img of images) img?.close?.();
}
export async function decode(buffer,mode,anisotropy=1,reference=null) {
  const manager = new T.LoadingManager();
  manager.setURLModifier(url=>{
    if(!url.startsWith('blob:')) throw Error('External resources disabled');
    return url;
  });
  // GNM jobs only produce GLB 2.0 with a single embedded BIN payload.
  if (!(buffer instanceof ArrayBuffer) || buffer.byteLength<28) throw Error('Invalid model');
  const d=new DataView(buffer);
  if (d.getUint32(0,true)!==0x46546c67 || d.getUint32(4,true)!==2 ||
      d.getUint32(8,true)!==buffer.byteLength || d.getUint32(16,true)!==0x4e4f534a) throw Error('Invalid GLB');
  const json=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,d.getUint32(12,true))));
  if ([...(json.images||[]),...(json.buffers||[])].some(r=>'uri' in r)) throw Error('Packed GLB required');
  const {scene,parser}=await new GLTFLoader(manager).parseAsync(buffer,'');
  const items=[];
  scene.traverse(o=>{
    if(!o.isMesh) return;
    // Scene traversal order need not match GLB primitive order. Several
    // materials can also share one position accessor and its displacement.
    const ref=parser.associations.get(o);
    const primitive=json.meshes[ref?.meshes]?.primitives[ref?.primitives];
    items.push({...describe(o),positionId:primitive?.attributes.POSITION});
  });
  const body=mode==='body', root=new T.Group(), rotation=new T.Matrix3();
  const model={root,items,rotation,body};
  try {
    const box=new T.Box3().setFromObject(scene,true), size=box.getSize(new T.Vector3());
    if (!items.length || !Number.isFinite(size.y) || size.y<=0) throw Error('Model has no surface');
    // A/B comparisons must share the original registration as well as the camera.
    // Re-centering each nose or jaw correction would introduce spurious movement.
    model.frame = reference?.body===body ? reference : {
      body, center:box.getCenter(new T.Vector3()), height:size.y,
      extent:Math.max(size.x,size.z) / size.y
    };
    model.extent=model.frame.extent;
    root.add(scene);
    scene.position.sub(model.frame.center);
    root.scale.setScalar(1/model.frame.height);
    root.updateMatrixWorld(true);
    bakeAmbient(items.filter(i=>!i.cornea),body);
    for(const item of items) {
      prepare(item,rotation,anisotropy);
      display(item,'clay');
    }
    return model;
  } catch(err) {
    release(model);
    throw err;
  }
}

// Capture the displayed rest shape once, never once per pointer event. The
// same POSITION accessor may be shared by several body materials.
export function snapshotSculpt(model){
  if(!model)return null;
  const groups=new Map();
  let bytes=8;
  for(const {mesh,positionId} of model.items){
    if(groups.has(positionId))continue;
    const {position,normal}=mesh.geometry.attributes;
    if(!Number.isInteger(positionId)||!position?.isBufferAttribute||!normal?.isBufferAttribute||
       position.count!==normal.count||position.itemSize!==3||normal.itemSize!==3)return null;
    bytes+=8+position.count*24;
    groups.set(positionId,{position,normal});
  }
  const result=new ArrayBuffer(bytes),view=new DataView(result);
  view.setUint32(0,0x53435031);
  view.setFloat32(4,1,true);
  let offset=8;
  for(const [id,{position,normal}] of groups){
    view.setUint32(offset,id,true);
    view.setUint32(offset+4,position.count,true);
    offset+=8;
    for(const field of [position,normal]){
      new Float32Array(result,offset,3*field.count).set(field.array);
      offset+=field.count*12;
    }
  }
  return result;
}

// The server sends absolute positions and normals in native GLB accessor order.
// Stage all writes first so a rejected response leaves the last good view intact.
export function applySculpt(model,buffer){
  let writes=model.sculptBase, scale=1;
  if(buffer!==null){
    const check=ok=>{if(!ok) throw Error('Invalid sculpt preview')};
    check(buffer instanceof ArrayBuffer && buffer.byteLength>=8);
    const view=new DataView(buffer);
    check(view.getUint32(0)===0x53435031); // SCP1
    scale=view.getFloat32(4,true);
    check(scale>0 && scale<=1);
    const groups=new Map();
    for(const {mesh,positionId} of model.items){
      if(!groups.has(positionId))groups.set(positionId,new Set());
      groups.get(positionId).add(mesh.geometry);
    }
    writes=new Map();
    for(let offset=8;offset<view.byteLength;){
      check(offset+8<=view.byteLength);
      const id=view.getUint32(offset,true),count=view.getUint32(offset+4,true);
      offset+=8;
      check(groups.has(id) && count>0 && offset+24*count<=view.byteLength);
      const values=new Float32Array(buffer,offset,6*count);
      for(let i=0;i<values.length;i++)check(Number.isFinite(values[i]));
      const xyz=values.subarray(0,3*count),normals=values.subarray(3*count);
      for(const g of groups.get(id)){
        const {position,normal}=g.attributes;
        for(const attr of [position,normal]){
          check(attr?.isBufferAttribute && attr.array instanceof Float32Array &&
                attr.itemSize===3 && attr.count===count);
        }
        writes.set(position,xyz);
        writes.set(normal,normals);
      }
      groups.delete(id);
      offset+=24*count;
    }
    check(groups.size===0 && writes.size>0);
    if(!model.sculptBase){
      model.sculptBase=new Map();
      for(const attr of writes.keys())model.sculptBase.set(attr,attr.array.slice());
    }
  }else if(!writes)return scale;
  for(const [attr,data] of writes){
    attr.array.set(data);
    attr.needsUpdate=true;
  }
  for(const {mesh} of model.items)mesh.geometry.boundingBox=mesh.geometry.boundingSphere=null;
  if(buffer===null)model.sculptBase=null;
  return scale;
}
