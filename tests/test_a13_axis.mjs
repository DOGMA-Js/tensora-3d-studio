import test from 'node:test';
import assert from 'node:assert/strict';
import {BufferGeometry,Euler,Float32BufferAttribute,MathUtils,Object3D,OrthographicCamera,PerspectiveCamera,Vector3} from 'three';
import {lockedAxis,singleAxisDrag} from '../src/viewport/a13-axis.js';
import {rigInteractions} from '../src/viewport/rig-tools.js';

const rect={left:0,top:0,width:800,height:800};
const project=(camera,p)=>{
 const {x,y,z}=p.clone().project(camera);
 return {x:(1+x)*400,y:(1-y)*400,z};
};
function cameraAt(x,y,z,ortho){
 const cam=ortho?new OrthographicCamera(-2,2,2,-2,.01,50):new PerspectiveCamera(50,1,.01,50);
 cam.position.set(x,y,z);cam.lookAt(0,0,0);cam.updateMatrixWorld();
 return cam;
}
const xyz=row=>new Euler(...row.map(MathUtils.degToRad));

test('locked XYZ edit recovers the same local angle for different camera, torso and parent transforms',()=>{
 for(const ortho of [true,false])for(const axis of [0,1,2])for(const z of [-1,1]){
  const angles=[[14,-18,11],[-21,19,-22],[11,20,-7],[0,0,0]];
  const scene=new Object3D();scene.rotation.set(.1,.12,-.2);scene.updateMatrixWorld();
  const camera=cameraAt(z*3,3,z*4,ortho),p=new Vector3(.1,-.07,.3);
  const lever=row=>new Vector3(.6,-.4,.31).applyEuler(xyz(row)).applyEuler(xyz(angles[1]))
   .applyEuler(xyz(angles[0])).applyQuaternion(scene.quaternion).add(p);
  const center=project(camera,p),u=project(camera,lever(angles[2]));
  const row=angles[2].slice();row[axis]+=17;
  const v=project(camera,lever(row));
  const drag=singleAxisDrag({camera,scene,rect,points:[null,null,center,u],parents:[-1,0,1,2],
   angles,index:2,axis,x:center.x,y:center.y});
  assert.ok(Math.abs(drag(v.x-u.x,v.y-u.y)-row[axis])<1e-6,`XYZ ${axis} camera ${z} ortho ${ortho}`);
  assert.ok(Math.abs(drag(0,0)-angles[2][axis])<1e-6);
 }
});

test('pivot, parallel ray and edge-on plane use a stable tangent even with no child',()=>{
 const camera=cameraAt(0,0,4,true),scene=new Object3D();
 const center=project(camera,new Vector3());
 const drag=singleAxisDrag({camera,scene,rect,points:[center],parents:[-1],
  angles:[[25,0,0]],index:0,axis:0,x:400,y:400});
 assert.equal(drag(0,0),25);
 assert.ok(Number.isFinite(drag(0,36))&&drag(0,36)>25);
 assert.equal(drag(0,36),drag(0,36));
 assert.equal(drag(0,0),25);
});

test('a direct drag and a slider edit affect only the selected dot/channel even with linked motion enabled',t=>{
 const frame=globalThis.requestAnimationFrame,clear=globalThis.cancelAnimationFrame;
 globalThis.requestAnimationFrame=()=>1;globalThis.cancelAnimationFrame=()=>{};
 t.after(()=>{globalThis.requestAnimationFrame=frame;globalThis.cancelAnimationFrame=clear});
 for(const mode of ['isolated','muscle'])for(const index of [9,10,33,34]){
  const a13={mode,axis:2},angles=Array.from({length:64},()=>[0,0,0]);
  const parents=Array(64).fill(-1);parents[index]=index-1;parents[index+1]=index;
  const dots=new BufferGeometry();
  dots.setAttribute('position',new Float32BufferAttribute(angles.flatMap((_,i)=>
   [i===index?0:i===index+1?.5:2,0,0]),3));
  const tools=rigInteractions({canvas:{getBoundingClientRect:()=>rect},camera:cameraAt(0,0,4,true),
   scene:new Object3D(),dots,parents,angles,adaptive:true,a13,visible:()=>true,
   select:i=>assert.equal(i,index),deform(){},schedule(){}});
  tools.configure({rigDirectManipulation:true,rigLinkedMotion:true},{});
  const e={isPrimary:true,pointerId:1,button:0,clientX:400,clientY:400};
  tools.down(e,false);
  tools.release({...e,type:'pointerup',clientX:300,clientY:300});
  const expected=angles.map(()=>[0,0,0]);
  expected[index][2]=90;
  assert.deepEqual(angles,expected);
  tools.angle(index,1,45);assert.deepEqual(angles,expected);
  tools.angle(index,2,-24.8);expected[index][2]=-24.8;
  assert.deepEqual(angles,expected);
  a13.mode='linked';assert.equal(lockedAxis(a13),null);
  tools.angle(index,2,10);
  assert.notEqual(angles[index-1][2],0);
 }
});

function planeFixture(t,index,side=false,linked=false,helper=false,hanging=false){
 const old=[globalThis.requestAnimationFrame,globalThis.cancelAnimationFrame];
 globalThis.requestAnimationFrame=()=>1;globalThis.cancelAnimationFrame=()=>{};
 t.after(()=>{[globalThis.requestAnimationFrame,globalThis.cancelAnimationFrame]=old});
 const angles=Array.from({length:64},()=>[0,0,0]),parents=Array(108).fill(-1);
 const pos=Array.from({length:108},()=>[5,5,0]);
 pos[index]=[0,0,0];pos[index+1]=side||hanging?[0,-.5,0]:[.5,0,0];parents[index+1]=index;
 if(helper){pos[92]=[0,.25,0];parents[92]=8}
 const dots=new BufferGeometry(),selected=[];
 dots.setAttribute('position',new Float32BufferAttribute(pos.flat(),3));
 const tools=rigInteractions({canvas:{getBoundingClientRect:()=>rect},camera:side?cameraAt(4,0,0,true):cameraAt(0,0,4,true),
  scene:new Object3D(),dots,parents,angles,adaptive:true,drivers:pos.map((_,i)=>i<64?i:index),
  visible:()=>true,select:i=>selected.push(i),deform(){},schedule(){}});
 tools.configure({rigDirectManipulation:true,rigLinkedMotion:linked,rigExtendedPicking:helper},{});
 const event={isPrimary:true,pointerId:1,button:0,clientX:400,clientY:helper?350:400};
 tools.down(event,false);
 return {angles,selected,tools,move:(dx,dy,shiftKey=false)=>tools.move({...event,clientX:400+dx,clientY:event.clientY+dy,shiftKey})};
}
test('front swing rejects radial depth, Shift twists without moving the elbow, cancel restores',t=>{
 const {angles,move,tools}=planeFixture(t,9);
 move(50,-30);assert.deepEqual(angles[9],[0,0,11.31]);
 const tip=()=>new Vector3(1,0,0).applyEuler(xyz(angles[9]));
 const before=tip();move(-30,-50,true);assert.ok(tip().distanceTo(before)<.0001);
 assert.ok(Math.abs(angles[9][0])>60);
 tools.cancel();assert.ok(angles.flat().every(v=>!v));
});
test('side swing uses X, linked head holds its first axis and arm stays ipsilateral',t=>{
 const side=planeFixture(t,9,true);side.move(50,-50);
 assert.deepEqual(side.angles[9],[45,0,0]);
 const head=planeFixture(t,5,false,true);head.move(8,1);head.move(20,60);
 for(const i of [4,5]){assert.ok(head.angles[i][1]);assert.equal(head.angles[i][0],0)}
 const arm=planeFixture(t,9,false,true);arm.move(25,-40);
 assert.deepEqual(arm.angles.flatMap((a,i)=>a.some(Boolean)?[i]:[]),[8,9,10,11]);
});
test('derived dot selects its own index, editing only the mapped control',t=>{
 const {selected,angles,move}=planeFixture(t,9,false,false,true);
 move(30,-10);assert.deepEqual(selected,[92]);assert.equal(angles.length,64);
 assert.deepEqual(angles.flatMap((a,i)=>a.some(Boolean)?[i]:[]),[9]);
});

test('linked drag keeps its sign through the opposite arc and holds near the pivot',t=>{
 const {angles,move}=planeFixture(t,9,false,true);
 move(-150,-1);const z=angles[9][2];move(-150,1);
 assert.ok(Math.abs(angles[9][2]-z)<2);
 const held=angles[9][2];move(-100,0);assert.equal(angles[9][2],held);
});

test('lifting a hanging upper arm straight up abducts on the corresponding side',t=>{
 for(const i of [9,33]){
  const {move,angles}=planeFixture(t,i,false,false,false,true);
  move(0,-40);assert.ok(angles[i][2]*(i===9?-1:1)>20);
  move(0,0);assert.deepEqual(angles[i],[0,0,0]);
 }
});
