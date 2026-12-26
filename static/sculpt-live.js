// One slider at a time. Use the source and an engine sample in native GLB
// order, never the pixels on screen. The output is display-only: the server
// still validates the complete sculpt and supplies the only savable frame.
function fields(buffer){
 if(!(buffer instanceof ArrayBuffer)||buffer.byteLength<16)return null;
 const view=new DataView(buffer);
 if(view.getUint32(0)!==0x53435031)return null;
 const blocks=new Map();
 for(let offset=8;offset<buffer.byteLength;){
  if(offset+8>buffer.byteLength)return null;
  const id=view.getUint32(offset,true),count=view.getUint32(offset+4,true);
  offset+=8;
  if(!count||blocks.has(id)||offset+24*count>buffer.byteLength)return null;
  blocks.set(id,new Float32Array(buffer,offset,6*count));
  offset+=count*24;
 }
 return blocks;
}

export function sliderFrames(base,start,show){
 const source=fields(base);
 if(!source)return null;
 const frame=base.slice(0),out=fields(frame);
 let sections=null,span=0,value=start,raf=0,applied=start;
 function paint(){
  raf=0;
  if(!sections||value===applied)return;
  // Limit extrapolation. In particular, never amplify a tiny first movement
  // into a large change when the next exact engine frame is still in flight.
  const mix=Math.max(-2,Math.min(2,(value-start)/span));
  for(const [a,b,dst] of sections){
   for(let i=0;i<a.length;i++)dst[i]=a[i]+(b[i]-a[i])*mix;
  }
  show(frame);
  applied=value;
 }
 function queue(){
  if(sections&&!raf&&value!==applied)raf=requestAnimationFrame(paint);
 }
 return {
  move(next){value=next;queue()},
  sample(at,buffer){
   if(at===start||!Number.isFinite(at)||Math.abs(at-start)<Math.abs(span))return;
   const target=fields(buffer);
   if(!target||target.size!==source.size)return;
   const matched=[];
   for(const [id,a] of source){
    const b=target.get(id);
    if(b?.length!==a.length)return;
    for(let i=0;i<b.length;i++)if(!Number.isFinite(b[i]))return;
    matched.push([a,b,out.get(id)]);
   }
   sections=matched;span=at-start;
   if(value!==start||applied!==start){applied=NaN;queue()}
  },
  // Request a larger sample before the display reaches its extrapolation
  // limit. A continuous drag must not plateau at twice its first small step.
  get ready(){return !!sections&&Math.abs(value-start)<=1.55*Math.abs(span)},
  get value(){return value},
  cancel(){if(raf)cancelAnimationFrame(raf);raf=0;sections=null}
 };
}
