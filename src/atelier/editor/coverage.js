// Smooth weights on the GNM scalp. Draw additional daughter ribbons only in
// the affected zones. The input anchor array and follicle count stay intact.
function smooth(t){return t<0?0:t>1?1:t*t*(3-2*t)}
export function coverage(p,order,n,style){
 const cropped=style==='dandy'||style==='sweep'||style==='bob'||['pixie','french','quiff'].includes(style)
 const out=new Uint8Array(n)
 for(let i=0;i<n;i++){
  const b=3*order[i],x=Math.abs(p[b]),y=p[b+1],z=p[b+2]
  const temple=smooth((x-38)/21)*smooth((z-7)/25)*smooth((379-y)/29)
  const edge=smooth((z-73)/24)*smooth((388-y)/19)
  const helix=smooth((x-55)/14)*smooth((z+13)/20)*smooth((340-y)/22)*smooth((y-245)/24)
  const crown=smooth((y-346)/31)*smooth((23-z)/29)*smooth((51-x)/25)
  const back=cropped?smooth((46-z)/49)*smooth((365-y)/32):0
  const division=style==='half'?smooth((30-Math.abs(y-314-Math.max(0,42-z)*.15))/19):
      style==='twin'?smooth((29-x)/15)*smooth((54-z)/45):0
  out[i]=Math.round(15*Math.max(temple,.84*edge,helix,crown,division,.82*back))
 }
 return out
}
