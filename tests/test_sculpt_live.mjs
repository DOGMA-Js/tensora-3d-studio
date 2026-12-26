import {test} from 'node:test';
import assert from 'node:assert/strict';
import {sliderFrames} from '../static/sculpt-live.js';

function packet(groups){
 const buffer=new ArrayBuffer(8+32*groups.length),v=new DataView(buffer);
 v.setUint32(0,0x53435031);v.setFloat32(4,1,true);
 groups.forEach(([id,x],i)=>{
  const p=8+32*i;
  v.setUint32(p,id,true);v.setUint32(p+4,1,true);
  new Float32Array(buffer,p+8,6).set([x,2,3,0,0,1]);
 });
 return buffer;
}
function clock(t){
 const frames=new Map();let next=1;
 t.mock.method(globalThis,'requestAnimationFrame',fn=>{frames.set(next,fn);return next++});
 t.mock.method(globalThis,'cancelAnimationFrame',id=>frames.delete(id));
 return ()=>{const todo=[...frames.values()];frames.clear();for(const fn of todo)fn()};
}
globalThis.requestAnimationFrame=()=>{};
globalThis.cancelAnimationFrame=()=>{};
test('held slider paints once per frame, without changing either exact mesh',t=>{
 const tick=clock(t),seen=[];
 const a=packet([[0,2],[7,10]]),b=packet([[7,30],[0,6]]);
 const exactA=a.slice(0),exactB=b.slice(0);
 const track=sliderFrames(a,0,buf=>seen.push([16,48].map(i=>new DataView(buf).getFloat32(i,true))));
 track.sample(10,b);tick();assert.equal(seen.length,0);
 track.move(2);track.move(5);tick();assert.deepEqual(seen,[[4,20]]);
 track.move(-5);tick();assert.deepEqual(seen.at(-1),[0,0]);
 track.move(0);tick();assert.deepEqual(seen.at(-1),[2,10]);
 assert.deepEqual(a,exactA);assert.deepEqual(b,exactB);
});
test('reset invalidates pending frames and mixed accessors cannot paint',t=>{
 const tick=clock(t),seen=[];
 const track=sliderFrames(packet([[2,5]]),1,x=>seen.push(x));
 track.move(2);track.sample(2,packet([[3,8]]));tick();
 assert.equal(seen.length,0);assert.equal(track.ready,false);
 track.sample(2,packet([[2,NaN]]));tick();assert.equal(seen.length,0);
 track.sample(3,packet([[2,9]]));assert.equal(track.ready,true);
 track.cancel();tick();assert.equal(seen.length,0);
});
test('a cold drag requests larger samples as it moves past its first small change',t=>{
 const tick=clock(t),seen=[];
 const track=sliderFrames(packet([[0,0]]),0,buf=>seen.push(new DataView(buf).getFloat32(16,true)));
 track.move(1);track.sample(1,packet([[0,1]]));tick();
 track.move(5);assert.equal(track.ready,false);tick();
 track.sample(6,packet([[0,6]]));tick();assert.equal(seen.at(-1),5);
 assert.equal(track.ready,true);
});
