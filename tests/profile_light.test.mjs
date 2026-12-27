import assert from 'node:assert/strict';
import test from 'node:test';
import * as T from 'three';
import {describe, prepare, display} from '../src/viewport/finish.js';

function material(name, size=1, count=4, textured=true){
  const geom=new T.PlaneGeometry();
  if(size) geom.setAttribute('_gnm_side_y',new T.BufferAttribute(new Float32Array(count*size),size));
  const mat=new T.MeshBasicMaterial({map:textured?new T.Texture():null});
  const mesh=new T.Mesh(geom,mat);
  mesh.name=name;
  const item=describe(mesh);
  prepare(item,new T.Matrix3(),1,true);
  return item;
}

test('only the textured skin material reads a scalar profile exposure per vertex',()=>{
  for(const name of ['GNM Head','Body']){
    const item=material(name);
    display(item,'texture');
    assert.equal(item.mesh.material.defines.PROFILE_LIGHT,1);
    display(item,'clay');
    assert.equal(item.mesh.material.defines.PROFILE_LIGHT,undefined);
    display(item,'wire');
    assert.equal(item.mesh.material.defines.PROFILE_LIGHT,undefined);
  }
});

test('legacy geometry, malformed fields and non-skin materials retain their shading',()=>{
  for(const item of [material('GNM Head',0),material('Body',3),material('Body',1,3),
      material('Body',1,4,false),material('Eyes'),material('Mouth'),material('Clear cornea')]){
    display(item,'texture');
    assert.equal(item.mesh.material.defines.PROFILE_LIGHT,undefined);
  }
});
