export const N=128577
export function parse(b){
 let o=0
 const take=(C,n)=>{let a=new C(b.buffer,b.byteOffset+o,N*n);o+=a.byteLength;return a}
 const id=take(Uint32Array,1),roots=take(Float32Array,3),bary=take(Float32Array,3),faces=take(Uint16Array,1),normal=take(Int8Array,3),group=take(Uint8Array,1),radius=take(Uint8Array,1),flow=take(Int8Array,39)
 if(o!==b.length)throw Error("V9 데이터 크기 불일치")
 const order=new Uint32Array(N);for(let i=0;i<N;i++)order[i]=i
 let seed=67;for(let i=N-1;i>0;i--){seed=(Math.imul(1664525,seed)+1013904223)>>>0;const j=seed%(i+1);let tmp=order[i];order[i]=order[j];order[j]=tmp}
 return {id,roots,bary,faces,normal,group,radius,flow,order}
}
