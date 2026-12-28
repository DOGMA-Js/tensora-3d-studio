import assert from 'node:assert/strict';
import test from 'node:test';
import * as T from 'three';
import {describe, prepare, display, setRelief} from '../src/viewport/finish.js';

function makeHair(meshName, matName) {
  const geom = new T.PlaneGeometry();
  const n = geom.attributes.position.count;
  const col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    col[i * 3] = 0.08; col[i * 3 + 1] = 0.04; col[i * 3 + 2] = 0.02;
  }
  geom.setAttribute('color', new T.BufferAttribute(col, 3));
  const mat = new T.MeshStandardMaterial({name: matName, color: 0xffffff});
  const mesh = new T.Mesh(geom, mat);
  mesh.name = meshName;
  const item = describe(mesh);
  prepare(item, new T.Matrix3(), 1, false);
  return item;
}

test('Hair V10 primitives use Kajiya-Kay GPU shader and keep clean clay tone on GNM Head meshes', () => {
  for (const tier of ['standard', 'high', 'ultra']) {
    const item = makeHair('GNM_Head_4', `TENSORA_Hair_V10_${tier}`);
    assert.equal(item.hair, true);
    assert.equal(item.eye, false);
    assert.equal(item.cornea, false);
    assert.equal(item.oral, false);
    // Clay tone must NOT be darkened by the legacy GNM Head eye-pupil classifier
    for (let i = 0; i < item.clayColor.length; i++) {
      assert.equal(item.clayColor[i], 1);
    }
    assert.equal(item.texture.uniforms.photographic.value, 1);
    assert.equal(item.clay.uniforms.photographic.value, 0);
    assert.match(item.texture.fragmentShader, /strandSpec\(/);
    assert.match(item.texture.fragmentShader, /gl_FragColor = vec4\(c, 1\.\)/);

    for (const mode of ['texture', 'clay', 'wire']) {
      display(item, mode);
      setRelief([item], mode, 0.53, false);
      assert.equal(item.mesh.visible, true);
      assert.equal(item.texture.uniforms.shadowRelief.value, 0.53);
    }
  }
});
