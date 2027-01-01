// Standard glTF shape targets. Share the accessors between material sections
// but keep a separate set of deltas for each UV/position pack.
export function bakeA13(doc,packs,a13,push){
 if(!a13?.values)return;
 function target({indices,values},count){
  const min=[0,0,0],max=[0,0,0];
  for(let i=0;i<values.length;i++){
   const j=i%3;
   min[j]=Math.min(min[j],values[i]);max[j]=Math.max(max[j],values[i]);
  }
  const idx=indices.length?indices:new Uint32Array(1);
  const delta=indices.length?values:new Float32Array(3);
  const row={componentType:5126,type:'VEC3',count,min,max,
   sparse:{count:idx.length,indices:{componentType:5125,bufferView:push(idx)},
    values:{bufferView:push(delta)}}};
  return {POSITION:doc.accessors.push(row)-1};
 }
 const refs=new Map();
 for(const mesh of doc.meshes){
  mesh.extras.targetNames.push(...a13.names);
  mesh.weights.push(...a13.values);
  for(const prim of mesh.primitives){
   const key=prim.attributes.POSITION,p=packs.get(key);
   if(!refs.has(key))refs.set(key,p.a13Targets.map(t=>target(t,p.ids.length)));
   prim.targets.push(...refs.get(key));
  }
 }
 doc.asset.extras.a13='muscle';
}
