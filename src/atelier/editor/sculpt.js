// Example C roots only. Turnaround-guided rest curves in model millimetres.
// Resampling, constraints and interactive edits stay in the common groom.
import {waveGroom} from './waves.js'
import {french} from './french.js'
import {tailored} from './short.js'
export const designIndex=s=>({pixie:12,french:13,lob:14,quiff:15,mermaid:16})[s]||0
export function sculpt(i,add,cubic,x,y,z,s,phase,cl,frizz){
 if(i===13)return french(add,cubic,x,y,z,s,phase,cl,frizz)
 if(i===14||i===16)return waveGroom(i,add,cubic,x,y,z,s,phase,cl,frizz)
 return tailored(i,add,cubic,x,y,z,s,phase,cl,frizz)
}
