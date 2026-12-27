import assert from 'node:assert/strict';
import test from 'node:test';
import * as T from 'three';
import {describe, prepare, display, setRelief} from '../src/viewport/finish.js';

function make(name, map=null) {
  const mesh=new T.Mesh(new T.PlaneGeometry(),new T.MeshBasicMaterial({map}));
  mesh.name=name;
  const item=describe(mesh);
  prepare(item,new T.Matrix3(),1,true);
  return item;
}

test('photo eyes keep their own catchlights at full shadow relief',()=>{
  const photo=new T.Texture();
  const eye=make('Eyes',photo), coat=make('Corneal surface'), skin=make('GNM Head',new T.Texture());
  const items=[skin,eye,coat];
  for(const [mode,level,expected] of [
    ['texture',1,1],['texture',.53,.53],['wire',1,0],['clay',1,0],['texture',1,1],['texture',0,0]
  ]){
    items.forEach(i=>display(i,mode));
    setRelief(items,mode,level,true);
    assert.equal(coat.mesh.visible,mode!=='wire');
    assert.equal(coat.mesh.material.uniforms.shadowRelief.value,expected);
    assert.equal(eye.texture.uniforms.photo.value,photo);
    assert.equal(eye.texture.uniforms.shadowRelief.value,level);
    assert.equal(skin.texture.uniforms.shadowRelief.value,level);
  }
  assert.match(coat.texture.fragmentShader,/gl_FragColor\.a \*= 1\.-smoothstep\(\.53,1\.,shadowRelief\)/);
});

test('a skin map or a clear lens alone does not imply photographic eyes',()=>{
  const coat=make('eye_exterior',new T.Texture());
  setRelief([make('GNM Head',new T.Texture()),make('Eyes'),coat],'texture',1,true);
  assert.equal(coat.texture.uniforms.shadowRelief.value,0);
});

test('head-only mode keeps its existing cornea finish',()=>{
  const coat=make('Corneal surface');
  setRelief([make('Eyes',new T.Texture()),coat],'texture',1,false);
  assert.equal(coat.texture.uniforms.shadowRelief.value,0);
});
