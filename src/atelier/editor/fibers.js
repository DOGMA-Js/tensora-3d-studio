// Each family samples one editable guide. The extra ribbons belong to the
// renderer only. Capture, editing, dynamics and exports keep the authored data.
// Rows 0 | 1,2 | 3,4,5 | 6,7,8,9 encode 1,2,3,4 fibres without another texture.
export function familySize(seed,rim,gauge){
 if(rim<0)return seed<.72?1:2
 const edge=Math.min(1,rim*1.15+(gauge< -2?.35:0))
 return seed<.09+.48*edge?1:seed<.46+.41*edge?2:seed<.87+.13*edge?3:4
}
export function fiberIndex(data,count){
 const sizes=new Uint8Array(count)
 let total=0
 for(let g=0;g<count;g++){
  const k=g*66*4,code=data[k+11]
  // The fractional component is a hash of the original follicle ID.
  const seed=code-Math.floor(code)
  sizes[g]=familySize(seed,data[k+3],data[k+7])
  total+=sizes[g]
 }
 const indices=new Uint32Array(total*65*6)
 let t=0
 for(let g=0;g<count;g++){
  const n=sizes[g],first=g*10+n*(n-1)/2
  for(let l=0;l<n;l++){
   let q=(first+l)*132
   for(let j=0;j<65;j++,q+=2){
    indices[t++]=q;indices[t++]=q+1;indices[t++]=q+2
    indices[t++]=q+1;indices[t++]=q+3;indices[t++]=q+2
   }
  }
 }
 return indices
}

// Both cameras are orthographic. Read actual pixels on each draw (DPR,
// resizing, studio supersampling and offscreen captures can all differ).
export function enableFibers(mesh){
 const mat=mesh.material
 mat.defines.HAIR_FIBERS=1
 // A fractional edge must not occlude a full strand behind it.
 mat.alphaToCoverage=true
 const pixels=mat.uniforms.fiberPixels={value:1}
 const msaa=mat.uniforms.fiberMSAA={value:-1}
 mesh.onBeforeRender=renderer=>{
  pixels.value=renderer.domElement.height
  if(msaa.value<0)msaa.value=renderer.getContext().getContextAttributes()?.antialias?1:0
 }
}
