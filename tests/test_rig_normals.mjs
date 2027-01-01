import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {test} from 'node:test';

const root=new URL('../',import.meta.url);
const source=readFileSync(new URL('src/viewport/rig.js',root),'utf8').replace(/\r\n/g,'\n');
const bundle=readFileSync(new URL('static/viewport/index.js',root),'utf8');
const helper=s=>s.slice(s.indexOf('function updateRigNormals('),s.indexOf('\n}\n',s.indexOf('function updateRigNormals('))+3);
// Production builds rename the function and shorten its conditional call.
// Find the actual guarded helper, then compare its output with the source.
const run=vm.runInNewContext(helper(source)+';updateRigNormals');
function compiledHelper(){
 const guard=bundle.match(/\.some\(Boolean\)\|\|[\w$]+\?\.active\)&&([\w$]+)\([\w$]+,[\w$]+\)/);
 assert.ok(guard,'missing morph-weight guard in production viewer');
 const start=bundle.indexOf('function '+guard[1]+'(');
 assert.ok(start>=0);
 let depth=0;
 for(let i=bundle.indexOf('{',start);i<bundle.length;i++){
  if(bundle[i]==='{')depth++;
  if(bundle[i]==='}'&&--depth===0)return vm.runInNewContext('('+bundle.slice(start,i+1)+')');
 }
 assert.fail('could not read deployed normal helper');
}
test('shipped bundle matches the native normal helper in editable source',()=>{
 assert.match(source,/if\(weights\.some\(Boolean\)\|\|a13\?\.active\)updateRigNormals\(items,n\)/);
 const deployed=compiledHelper();
 for(const d of [0,0.001,0.3,1,-1,4]){
  const fixture=()=>[item([0,1,2],[0,0,0,1,0,0,0,d,0],[0,1,2]),
   item([1,0,3],[1,0,0,0,0,0,0,0,d*d+0.1*d],[0,1,2])];
  const expected=fixture(),actual=fixture();
  run(expected,4);deployed(actual,4);
  assert.deepEqual(actual,expected);
 }
});
function item(ids,xyz,tri){
 return {pack:{ids,xyz},index:{array:tri},g:{attributes:{normal:{array:new Float32Array(ids.flatMap(()=>[0,0,1]))}}}};
}
const normals=x=>x.g.attributes.normal.array;
test('bent surface normals weld shared native IDs across independent UV charts',()=>{
 const a=item([0,1,2],[0,0,0,1,0,0,0,1,0],[0,1,2]);
 const b=item([1,0,3],[1,0,0,0,0,0,0,0,1],[0,1,2]);
 run([a,b],4);
 const r=Math.SQRT1_2;
 assert.ok(Math.abs(normals(a)[1]-r)<1e-6);
 assert.ok(Math.abs(normals(a)[2]-r)<1e-6);
 assert.deepEqual([...normals(a).slice(0,3)],[...normals(b).slice(3,6)]);
 assert.deepEqual([...normals(a).slice(3,6)],[...normals(b).slice(0,3)]);
 assert.deepEqual([...normals(a).slice(6,9)],[0,0,1]);
 assert.deepEqual([...normals(b).slice(6,9)],[0,1,0]);
 assert.equal(a.g.attributes.normal.needsUpdate,true);
});
test('degenerate triangles retain finite fallback normals',()=>{
 const a=item([0,1,2],[0,0,0,0,0,0,0,0,0],[0,1,2]);
 run([a],3);
 assert.deepEqual([...normals(a)],[0,0,1,0,0,1,0,0,1]);
});
