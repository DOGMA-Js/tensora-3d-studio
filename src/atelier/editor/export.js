import {coverage} from './coverage.js'
import {K} from './groom.js'
import {zipSync} from 'three/addons/libs/fflate.module.js'
function npy(a,shape){
 const type=a instanceof Float32Array?'<f4':a instanceof Uint32Array?'<u4':a instanceof Int32Array?'<i4':'|u1'
 const h="{'descr': '"+type+"', 'fortran_order': False, 'shape': ("+shape.join(', ')+",), }"
 const n=Math.ceil((11+h.length)/64)*64
 const b=new Uint8Array(n+a.byteLength)
 b.set([147,78,85,77,80,89,1,0,(n-10)&255,(n-10)>>8])
 b.set(new TextEncoder().encode(h.padEnd(n-11,' ')+'\n'),10)
 b.set(new Uint8Array(a.buffer,a.byteOffset,a.byteLength),n)
 return b
}
export function archive(h,d,tint,transform){
 const n=h.count,out={}
 function field(name,array,...shape){out[name+'.npy']=npy(array,shape)}
 field('points',h.points,n,K,3)
 field('radius',h.radius,n)
 field('hairline_fine',h.fine,n)
 field('hairline_rear',h.rear,n)
 field('hairline_zone',h.zone,n)
 field('hairline_weight',h.rim,n)
 field('root_id',h.id,n)
 field('group',h.group,n)
 const ties=h.pin.some(Boolean)?h.tie:[]
 field('tie',new Float32Array(ties.flat()),ties.length,7)
 const anchors=new Float32Array(n*3),bary=anchors.slice(),faces=new Uint32Array(n)
 for(let m=0;m<n;m++){
  const i=d.order[m];faces[m]=d.faces[i]
  for(let j=0;j<3;j++){anchors[3*m+j]=d.roots[3*i+j];bary[3*m+j]=d.bary[3*i+j]}
 }
 const zone=coverage(d.roots,d.order,n,h.style)
 field('root_veil',Float32Array.from(zone,(k,i)=>k/15*(h.veil??84)/84*(h.fine[i]?0:1-.9*h.rim[i])),n)
 field('root_face',faces,n);field('root_anchor',anchors,n,3);field('root_barycentric',bary,n,3)
 if(tint)field('tint',new Uint8Array(tint.slice(1).match(/../g).map(s=>parseInt(s,16))),3)
 if(transform)field('transform',new Float32Array(transform),16)
 return zipSync(out,{level:0,mtime:new Date(2026,11,29)})
}
