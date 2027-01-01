// In-memory bridge between two independent THREE renderers. Studio never
// imports a shader from a user's GLB or .atelier.json: the source below is
// the running kit's own View material. Rebuild before capturing a live groom.
function studioShader(source) {
  // The salon renders directly in millimetres. In Studio the same positions,
  // pixel-facing tips and strand width must all undergo the fitted similarity,
  // then the head pose, then the scale and rotation of the normalized model.
  const main = 'void main(){';
  const clip = 'gl_Position=projectionMatrix*vec4(v,1.);';
  if (!source.includes(main) || !source.includes(clip) || !source.includes('mat3(viewMatrix)')) {
    throw Error('헤어 아틀리에의 가닥 셰이더를 확인해 주세요.');
  }
  return source.replace(/\bviewMatrix\b/g, 'atelierView').replace(main, main + '\n' +
    ' float atelierUnit=max(length(modelViewMatrix[0].xyz),1.e-10);\n' +
    ' mat4 atelierView=modelViewMatrix;\n' +
    ' atelierView[0].xyz/=atelierUnit; atelierView[1].xyz/=atelierUnit;\n' +
    ' atelierView[2].xyz/=atelierUnit; atelierView[3].xyz/=atelierUnit;\n'
  ).replace(clip, 'gl_Position=projectionMatrix*vec4(v*atelierUnit,1.);');
}

export function captureHair(view, bind) {
  const indices = view?.baseIndices??view?.mesh?.geometry.index?.array, image = view?.tex?.image;
  if (!bind?.transform || !indices?.length || !image?.data || !view.mat) {
    throw Error('편집할 헤어를 불러온 뒤 다시 적용해 주세요.');
  }
  const u = view.mat.uniforms;
  // Copies survive any subsequent brush, style or preview-density change.
  return {
    version: 1, body: !!bind.body,
    inverse: bind.transform.clone().invert().toArray(),
    count: view.n, width: image.width, height: image.height,
    data: image.data.slice(), indices: indices.slice(),
    color: u.base.value.toArray(), widthMM: u.widthMM.value,
    boost: u.boost.value, layers: u.layers.value, shaped: u.shaped.value,
    vertex: studioShader(view.mat.vertexShader),
    fragment: view.mat.fragmentShader,
    bands: view.bands.children.map(ring => {
      ring.updateMatrix();
      const p = ring.geometry.parameters;
      return {
        matrix: ring.matrix.toArray(), color: ring.material.color.toArray(),
        radius: p.radius, tube: p.tube, radial: p.radialSegments, tubular: p.tubularSegments
      };
    })
  };
}
