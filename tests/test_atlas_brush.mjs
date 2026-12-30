import assert from 'node:assert/strict';
import test from 'node:test';
import {atlasHistory} from '../static/atlas-v5.js';
import {brushGesture,installBrush,strokeFromHit,validateStrokes} from '../static/atlas-v5-brush.js';

test('grab payload uses tenths of a millimetre, a bounded travel and a strict mirror flag',()=>{
 const c=[.058,1.25,.126],stroke=strokeFromHit(c,[.001,-.007,.002],50,true);
 assert.deepEqual(stroke,[580,12500,1260,10,-70,20,50,1]);
 assert.equal(strokeFromHit(c,[0,0,0],50,true),null);
 assert.equal(strokeFromHit(c,[1,0,0],50,false)[3],240);
 assert.ok(validateStrokes([stroke]));
 assert.ok(!validateStrokes(Array(33).fill(stroke)));
 assert.ok(!validateStrokes([[...stroke.slice(0,7),true]]));
 assert.ok(!validateStrokes([[NaN,...stroke.slice(1)]]));
});

test('brush previews roll back on cancellation and completed strokes restore without aliasing',t=>{
 const old=globalThis.window;
 globalThis.window={GNM_LANG:{current:()=> 'ko'}};
 t.after(()=>{if(old)globalThis.window=old;else delete globalThis.window});
 const nodes={};
 const find=s=>nodes[s]??={id:s.slice(1),setAttribute(){},value:s==='#av-pressure'?'100':'65',checked:true};
 const root={querySelector:find};
 let cb,count=0;
 const brush=installBrush({querySelector:()=>root},{sculptInteraction(o){cb=o}},()=>count++);
 brush.enable(true);find('#av-grab').onclick();
 const hit={tool:'grab',center:[.058,1.25,.126],delta:[.006,-.004,.001]};
 cb.onStroke({...hit,phase:'move'});
 assert.equal(brush.strokes.length,1);
 cb.onStroke({...hit,phase:'cancel'});
 assert.equal(brush.strokes.length,0);
 cb.onStroke({...hit,phase:'end'});
 const saved=brush.strokes.slice();
 assert.equal(count,3);
 brush.restore([]);assert.equal(brush.strokes.length,0);
 brush.restore(saved);assert.deepEqual(brush.strokes,saved);
 saved[0][0]=0;assert.equal(brush.strokes[0][0],580);
 brush.dispose();assert.equal(cb,null);
});

test('each brush path is one bounded, reversible gesture',()=>{
 const point={center:[.058,1.25,.126],normal:[0,0,1]};
 for(const [i,tool] of ['draw','smooth','inflate','pinch','crease','flatten'].entries()){
  const samples=Array.from({length:40},(_,k)=>({...point,center:[.058+k/1000,1.25,.126]}));
  const line=brushGesture({tool,samples,invert:true},65,true,45);
  assert.equal(line.length,76);
  assert.deepEqual(line.slice(6,10),[65,1,i+1,-45]);
  assert.equal(line.at(-6),970);
  assert.ok(validateStrokes([line]));
  assert.ok(!validateStrokes([line.slice(0,-1)]));
  assert.equal(brushGesture({...point,tool,normal:[0,0,0]},65,true,45),null);
 }
});

test('V5 groups slider motion, keeps 128 steps, and discards redo on a new edit',()=>{
 const h=atlasHistory();
 h.seed({value:0});
 for(let i=1;i<=3;i++)h.record({value:i},'size');
 h.end();h.record({value:4},'size');
 assert.deepEqual(h.counts,[2,0]);
 assert.equal(h.step('undo').value,3);
 assert.equal(h.step('undo').value,0);
 assert.equal(h.step('redo').value,3);
 h.record({value:9});
 assert.equal(h.step('redo'),null);
 for(let i=0;i<150;i++)h.record({value:i});
 assert.deepEqual(h.counts,[128,0]);
 for(let i=0;i<128;i++)assert.equal(h.step('undo').value,148-i);
 assert.equal(h.step('undo'),null);
 assert.deepEqual(h.counts,[0,128]);
});

test('full-body gestures preserve surface normals without changing legacy chest grabs',()=>{
 const hit={tool:'grab',center:[.1,.7,.09],delta:[.01,0,0],normal:[0,0,1]};
 const plain=brushGesture(hit,65,true,100);
 const body=brushGesture(hit,65,true,100,true);
 assert.deepEqual(body,{body:[...plain,0,0,1000]});
 assert.ok(validateStrokes([plain,body]));
 assert.ok(!validateStrokes([{body:plain}]));
 assert.ok(!validateStrokes([{body:[...plain,0,0,0]}]));
 const path=brushGesture({...hit,tool:'draw',samples:Array(9).fill(hit)},65,false,50,true);
 assert.equal(path.body.length,28);
 assert.ok(validateStrokes([path]));
});
