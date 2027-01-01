import * as T from 'three';
import {enableFibers,fiberIndex} from '../atelier/editor/fibers.js';

// Receive a local captureHair result only. Never deserialize a GLB or a saved
// hairstyle as this packet. Those inputs are parsed in the editor first.
export function attachHair(model, packet, optics=false) {
  const group = new T.Group();
  const source = model?.root?.children[0];
  if (!source || packet?.version !== 1 || !!model.body !== packet.body ||
      !(packet.data instanceof Float32Array) || !(packet.indices instanceof Uint32Array) ||
      packet.width !== 1024 || !Number.isInteger(packet.count) || packet.count < 1 ||
      packet.count > 16384 || packet.height !== Math.ceil(packet.count * 66 / packet.width) ||
      packet.data.length !== 4 * packet.width * packet.height ||
      !packet.indices.length || packet.indices.length % 3 ||
      !Array.isArray(packet.inverse) || packet.inverse.length !== 16 ||
      !packet.inverse.every(Number.isFinite) || !Array.isArray(packet.bands)) {
    throw Error('현재 GNM 모델에 맞는 헤어 편집 결과가 필요합니다.');
  }
  const bind = new T.Matrix4().fromArray(packet.inverse);
  if (!(bind.determinant() > 0)) throw Error('두피에 맞춘 헤어 좌표를 확인해 주세요.');

  const original = model.items.filter(item => item.hair).map(({mesh}) => [mesh,mesh.visible]);
  const resources = [];
  function own(resource) { resources.push(resource); return resource; }
  let released = false;
  function dispose() {
    if (released) return;
    released = true;
    group.removeFromParent();
    for (const [mesh,visible] of original) mesh.visible = visible;
    for (const resource of resources) resource.dispose();
    resources.length = 0;
    group.clear();
  }
  function update() {
    if (released) return;
    // Model display changes can re-enable the old embedded V10 shell.
    for (const [mesh] of original) mesh.visible = false;
    group.visible = !model.atelierSolo || model.atelierSolo === 'head';
    const pose = model.atelierHead;
    if (pose) group.matrix.fromArray(pose).multiply(bind);
    else group.matrix.copy(bind);
    group.matrixWorldNeedsUpdate = true;
  }

  try {
    const texture = own(new T.DataTexture(packet.data,packet.width,packet.height,T.RGBAFormat,T.FloatType));
    texture.needsUpdate = true;
    const material = own(new T.ShaderMaterial({
      uniforms:{
        base:{value:new T.Color().fromArray(packet.color)}, highlight:{value:0},
        widthMM:{value:packet.widthMM}, boost:{value:packet.boost},
        shaped:{value:packet.shaped}, layers:{value:packet.layers}, data:{value:texture}
      },
      side:T.DoubleSide, blending:T.CustomBlending,
      blendSrc:T.SrcAlphaFactor, blendDst:T.OneMinusSrcAlphaFactor,
      blendSrcAlpha:T.OneFactor, blendDstAlpha:T.OneMinusSrcAlphaFactor,
      vertexShader:packet.vertex, fragmentShader:packet.fragment
    }));
    const geometry = own(new T.BufferGeometry());
    geometry.setIndex(new T.BufferAttribute(optics?fiberIndex(packet.data,packet.count):packet.indices,1));
    const hair = new T.Mesh(geometry,material);
    if(optics)enableFibers(hair);
    hair.name='Atelier strands';
    hair.renderOrder=4;
    hair.frustumCulled=false;
    // Shader-generated ribbons have no position attribute for CPU raycasting.
    hair.raycast=()=>{};
    group.name='TENSORA Hair Atelier';
    group.matrixAutoUpdate=false;
    group.add(hair);

    for (const band of packet.bands) {
      const geometry = own(new T.TorusGeometry(band.radius,band.tube,band.radial,band.tubular));
      // Studio materials use view-space keys, so there are no scene lights
      // for MeshStandardMaterial. Supply a small, directional satin response.
      const material = own(new T.ShaderMaterial({
        uniforms:{base:{value:new T.Color().fromArray(band.color)}},
        vertexShader:'varying vec3 N;void main(){N=normalMatrix*normal;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
        fragmentShader:'varying vec3 N;uniform vec3 base;void main(){vec3 n=normalize(N);'+
          'vec3 key=normalize(vec3(-.52,.68,.79));float d=max(dot(key,n),0.);'+
          'float s=max(dot(n,normalize(key+vec3(0.,0.,1.))),0.);'+
          'gl_FragColor=vec4(base*(.49+.87*d)+.047*pow(s,32.),1.);\n#include <colorspace_fragment>\n}'
      }));
      const ring = new T.Mesh(geometry,material);
      ring.name='Atelier band';
      ring.matrixAutoUpdate=false;
      ring.matrix.fromArray(band.matrix);
      ring.raycast=()=>{};
      group.add(ring);
    }
    // Bind to the same recentered GLB parent as the GNM skin. A similarity
    // fit in salon mm is inverted once. Viewport transforms remain untouched.
    source.add(group);
    update();
    return {update,dispose,packet};
  } catch (error) {
    dispose();
    throw error;
  }
}
