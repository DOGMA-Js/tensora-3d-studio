import * as T from 'three';

const vertex = `
  attribute float rigHighlight;
  attribute vec3 atlasZone;
  #ifdef PROFILE_LIGHT
    attribute float _gnm_side_y;
    varying float restoreFront;
  #endif
  varying float selectedPart;
  varying vec3 wallWeight;
  attribute vec4 ambientField;
  attribute vec3 pigment;
  varying vec4 field;
  varying vec3 n;
  varying vec3 tint;
  varying vec3 surfacePoint;
  varying vec2 texcoord;
  uniform mat3 worldToView;
  void main(){
    n = normalMatrix * normal;
    #ifdef PROFILE_LIGHT
      // Use the head rotation, independent of zoom, viewport size and scale.
      float sideView = smoothstep(.12,.96,abs(worldToView[0].z));
      restoreFront = (1.-sideView)*_gnm_side_y;
    #endif
    field = vec4(ambientField.x, worldToView * ambientField.yzw);
    selectedPart=rigHighlight;
    wallWeight=atlasZone;
    tint = pigment;
    surfacePoint = (modelMatrix * vec4(position,1.)).xyz;
    texcoord = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.);
  }
`;
const fragment = `
  varying vec3 n;
  varying vec3 tint;
  varying vec3 surfacePoint;
  uniform vec4 lightTip;
  uniform vec3 lightTail;
  varying vec2 texcoord;
  varying vec4 field;
  #ifdef PROFILE_LIGHT
    varying float restoreFront;
  #endif
  varying float selectedPart;
  varying vec3 wallWeight;
  uniform sampler2D photo;
  uniform float photographic;
  uniform float shadowRelief;
  uniform float eye;
  uniform vec3 stone;
  // Integrated illumination across a broad studio panel, softened at the terminator.
  float panel(float x, float softness){
    return (x + sqrt(x*x + softness)) * .5;
  }
  void main(){
    vec3 N = normalize(n);
    if(!gl_FrontFacing) N = -N;
    vec3 L = normalize(vec3(-.66,.63,.69));
    vec3 B = normalize(vec3(.76,.04,.64));
    vec3 R = normalize(vec3(.70,.55,-.63));
    vec3 H = normalize(L + vec3(0,0,1));
    float occlusion = clamp(field.x,0.,1.);
    float shadow = clamp(occlusion + 1.45*dot(field.yzw,L),0.,1.);
    float sky = N.y*.5+.5;
    float rim = pow(1.-clamp(N.z,0.,1.),3.);
    float key = panel(dot(N,L), .053);
    vec3 light = mix(vec3(.092,.075,.065),vec3(.181,.194,.212),sky);
    light += vec3(.126,.148,.19) * panel(dot(N,B),.13);
    light += vec3(.051,.041,.034) * max(-N.y,0.);
    light += vec3(.99,.945,.88) * key * (1. - .76*shadow);
    light += vec3(.83,.90,1.) * panel(dot(N,R),.027) * (.46 + .42*rim);
    light += vec3(.98,.95,.92) * (.068*rim);
    light *= pow(max(.15,1.-.90*occlusion),1.55);
    vec3 pigmentColor = tint;
    #ifdef WITH_TEXTURE
      vec4 px = texture2D(photo,texcoord);
      #ifdef PROFILE_LIGHT
        if (abs(restoreFront) > .000001) {
          vec4 encoded = sRGBTransferOETF(px);
          encoded.rgb = clamp(encoded.rgb-vec3(restoreFront),0.,1.);
          px = sRGBTransferEOTF(encoded);
        }
      #endif
      pigmentColor *= px.rgb;
    #endif
    vec3 materialColor = mix(stone, vec3(1.),photographic) * pigmentColor;
    float ndh = max(0.,dot(N,H));
    float sheen = (.067*pow(ndh,13.)+.026*pow(ndh,42.))*(1.-shadow);
    vec3 c = materialColor * light * mix(1.,1.25,photographic);
    // The portrait already carries illumination. 53% matches the soft
    // studio reference. Only the texture material receives this control.
    if (shadowRelief > 0.) {
      c = materialColor * mix(light*1.25, vec3(1.), shadowRelief);
    }
    c += vec3(1.,.99,.96)*sheen*mix(1.,.28,photographic);
    c += eye*vec3(.51,.55,.59)*pow(ndh,420.);
    // Only roll off the highlights; lifting the shadows would flatten the sculpt.
    vec3 excess = max(c-vec3(.77),vec3(0.));
    c = min(c,vec3(.77)) + excess/(1.+excess*4.34);
    // Fade the remaining specular and highlight rolloff at the texture-only end.
    c = mix(c, materialColor, smoothstep(.53,1.,shadowRelief));
    // Editor-only influence colors, interpolated on the actual sculpted surface.
    float influence = max(wallWeight.r, max(wallWeight.g, wallWeight.b));
    if(influence > 0.){
      vec3 zone = (wallWeight.r * vec3(.008,.54,.43)
                 + wallWeight.g * vec3(.06,.27,.95)
                 + wallWeight.b * vec3(1.,.37,.045)) / max(.0001,dot(wallWeight,vec3(1.)));
      float fill = smoothstep(.008,.14,influence);
      float edge = 1.-smoothstep(.0,.035,abs(influence-.1));
      c = mix(c,zone*(.54+.54*light),fill*(.38+.36*sqrt(influence))+.36*edge);
    }
    // The footprint lives on the rendered skin, including the wireframe's
    // underlying surface. Nearby silhouettes only light up at the hit depth.
    if(lightTip.w > 0.){
      vec3 d = (surfacePoint-lightTip.xyz)*lightTip.w;
      vec3 trail = (lightTail-lightTip.xyz)*lightTip.w;
      float length2 = dot(trail,trail);
      float t = clamp(dot(d,trail)/max(length2,.0001),0.,1.);
      vec3 q = d-trail*t;
      float halo = exp(-3.7*dot(q,q))*(1.-.82*t*smoothstep(.001,.44,length2));
      float core = exp(-18.*dot(d,d));
      vec3 blue = vec3(.018,.32,1.)*(.55+.65*light);
      c = mix(c,blue,.63*halo) + vec3(.035,.21,.36)*core;
    }
    gl_FragColor = vec4(mix(c,c*vec3(1.,.52,.30)+vec3(.105,.026,.008),.69*selectedPart),1.);
    #include <colorspace_fragment>
  }
`;
const corneaVertex = `
  varying vec3 n;
  void main(){
    n=normalMatrix*normal;
    gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
  }
`;
const corneaFragment = `
  uniform float shadowRelief;
  varying vec3 n;
  void main(){
    vec3 N=normalize(n);
    vec3 d=reflect(vec3(0.,0.,-1.),N);
    float panel = pow(max(dot(d,normalize(vec3(-.69,.82,.83))),0.),109.);
    float strip = pow(max(dot(d,normalize(vec3(.93,.41,.37))),0.),248.);
    float edge = pow(1.-max(N.z,0.),4.);
    gl_FragColor = vec4(.92,.96,1., .024 + .13*edge + .75*panel + .29*strip);
    gl_FragColor.a *= 1.-smoothstep(.53,1.,shadowRelief);
    #include <colorspace_fragment>
  }
`;
const hairVertex = `
  attribute vec3 pigment;
  varying vec3 n;
  varying vec3 vViewPos;
  varying vec3 tint;
  varying vec2 texcoord;
  void main(){
    n = normalMatrix * normal;
    vec4 mv = modelViewMatrix * vec4(position, 1.);
    vViewPos = mv.xyz;
    tint = pigment;
    texcoord = uv;
    gl_Position = projectionMatrix * mv;
  }
`;
const hairFragment = `
  varying vec3 n;
  varying vec3 vViewPos;
  varying vec3 tint;
  varying vec2 texcoord;
  uniform sampler2D photo;
  uniform float photographic;
  uniform float shadowRelief;
  uniform vec3 stone;
  float strandSpec(vec3 T, vec3 V, vec3 L, float exponent){
    vec3 H = normalize(L + V);
    float dotTH = dot(T, H);
    float sinTH = sqrt(max(0., 1. - dotTH * dotTH));
    float atten = smoothstep(-1., 0., dotTH);
    return atten * pow(sinTH, exponent);
  }
  void main(){
    vec3 N = normalize(n);
    if (!gl_FrontFacing) N = -N;
    vec3 V = vec3(0., 0., 1.);
    vec3 dp1 = dFdx(vViewPos);
    vec3 dp2 = dFdy(vViewPos);
    vec2 duv1 = dFdx(texcoord);
    vec2 duv2 = dFdy(texcoord);
    float det = duv1.x * duv2.y - duv1.y * duv2.x;
    vec3 fb = abs(N.x) < .85 ? vec3(1., 0., 0.) : vec3(0., 0., 1.);
    vec3 rawT = abs(det) > 1e-8 ? (duv1.x * dp2 - duv2.x * dp1) / det : cross(N, fb);
    vec3 tProj = rawT - N * dot(rawT, N);
    vec3 T = length(tProj) > 1e-5 ? normalize(tProj) : normalize(cross(N, fb));

    vec3 L = normalize(vec3(-.66, .63, .69));
    vec3 B = normalize(vec3(.76, .04, .64));
    vec3 R = normalize(vec3(.70, .55, -.63));

    float rootDepth = mix(.82, 1., smoothstep(0., .15, texcoord.y));
    float sky = N.y * .5 + .5;
    float wrapKey = clamp((dot(N, L) + .48) / 1.48, 0., 1.);
    float wrapFill = clamp((dot(N, B) + .45) / 1.45, 0., 1.);
    float wrapRim = clamp((dot(N, R) + .35) / 1.35, 0., 1.);
    float rim = pow(1. - clamp(N.z, 0., 1.), 2.7);

    vec3 diffuseLight = mix(vec3(.11, .09, .08), vec3(.21, .22, .24), sky);
    diffuseLight += vec3(.98, .94, .88) * wrapKey * .92;
    diffuseLight += vec3(.16, .18, .22) * wrapFill * .65;
    diffuseLight += vec3(.78, .85, .96) * wrapRim * (.28 + .42 * rim);
    diffuseLight *= rootDepth * mix(.76, 1., photographic);

    vec3 baseCol = mix(stone, vec3(1.), photographic) * tint;
    // Per-strand micro-shift breaks uniform plastic sheen into natural silky fiber highlights
    float shiftNoise = sin(texcoord.x * 22. + dot(tint, vec3(91., 53., 29.))) * .09;
    // Dual-lobe Kajiya-Kay anisotropic sheen: neutral cuticle primary + melanin-tinted secondary
    vec3 T1 = normalize(T + N * (-.07 + shiftNoise));
    vec3 T2 = normalize(T + N * (.14 + shiftNoise * 1.30));
    float spec1 = strandSpec(T1, V, L, 88.) * .88 + strandSpec(T1, V, R, 64.) * .42;
    float spec2 = strandSpec(T2, V, L, 26.) * .78 + strandSpec(T2, V, B, 22.) * .26;
    vec3 primTint = mix(vec3(.92, .90, .88), vec3(1., .97, .93), photographic);
    vec3 secTint = mix(baseCol * .35, baseCol * 2.10 + vec3(.012, .009, .006), photographic);
    vec3 spec = (primTint * spec1 * mix(.05, .21, photographic) + secTint * spec2 * mix(.08, .34, photographic))
      * rootDepth * (1. - .55 * smoothstep(.53, 1., shadowRelief));

    // Soft backlit translucency along silhouette strands (proportional to base pigment so black stays deep glossy black)
    vec3 scatter = (baseCol * 1.40 + vec3(.006, .004, .003)) * rim * .22 * photographic;

    vec3 c = baseCol * diffuseLight * mix(1., 1.18, photographic);
    if (shadowRelief > 0.) {
      c = baseCol * mix(diffuseLight * 1.18, vec3(1.), shadowRelief);
    }
    c += spec + scatter;
    vec3 excess = max(c - vec3(.79), vec3(0.));
    c = min(c, vec3(.79)) + excess / (1. + excess * 4.1);
    gl_FragColor = vec4(c, 1.);
    #include <colorspace_fragment>
  }
`;

export function describe(mesh) {
  const original = mesh.material;
  const label = (mesh.name + ' ' + (original.name || '')).toLowerCase();
  const hair = /tensora_hair_v10/.test(label);
  return {mesh,original,label,cornea:!hair && /cornea|eye_exterior|clear.?lens/.test(label),
    hair,
    eye:!hair && /iris|eye|sclera|pupil/.test(label),oral:!hair && /tongue|mouth|gums/.test(label)};
}
export function prepare(item,rotation,anisotropy,body) {
  const {mesh,original,label,eye,oral,cornea} = item;
  if(cornea){
    item.clay=item.texture=new T.ShaderMaterial({transparent:true,depthWrite:false,
      uniforms:{shadowRelief:{value:0}},
      vertexShader:corneaVertex,fragmentShader:corneaFragment});
    return;
  }
  // Shared by both finishes, scoped to this model and never baked into it.
  item.lightTip=new T.Vector4(0,0,0,0);
  item.lightTail=new T.Vector3();
  const geom=mesh.geometry, num=geom.attributes.position.count, cols=geom.attributes.color;
  geom.setAttribute('rigHighlight',new T.BufferAttribute(new Float32Array(num),1));
  geom.setAttribute('atlasZone',new T.BufferAttribute(new Uint8Array(num*3),3,true));
  const clay=new Float32Array(num*3), source=new Float32Array(num*3);
  const separateEyes = /^(eyes|irises|pupils|scleras)$/i.test(original.name);
  const legacy = !item.hair && cols && /gnm.?head/.test(label);
  const base=original.color||new T.Color();
  for(let i=0;i<num;++i){
    const r=cols?cols.getX(i):1, g=cols?cols.getY(i):1, b=cols?cols.getZ(i):1;
    const j=i*3;
    source[j]=r*base.r;source[j+1]=g*base.g;source[j+2]=b*base.b;
    // The fitted GNM vertex palette uses photo RGB values.
    if (cols && (eye || oral)) {
      for(let c=j;c<j+3;c++){
        const x=source[c];
        source[c]=x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
      }
    }
    let tone=oral?.31:1;
    if (label.includes('pupil')) tone=.033;
    else if (label.includes('iris') && (separateEyes || !original.map)) tone=.20;
    else if (label.includes('inner eye')) tone=.27;
    else if ((legacy || eye) && cols) {
      // GNM's vertex palette can be exported either as UNORM8 values or linear floats.
      if (r<.19) tone=.038;
      else if(r<.56 && g<.39) tone=.20;
      else if(r>.91) tone=1.085;
    }
    clay[j]=clay[j+1]=clay[j+2]=tone;
  }
  const map=original.map;
  if(map) map.anisotropy=anisotropy;
  if(item.hair){
    const makeHair=(texture)=>new T.ShaderMaterial({
      uniforms:{
        photographic:{value:texture?1:0},
        shadowRelief:{value:0},
        stone:{value:new T.Color(0xf7ede0)}
      },
      side:T.DoubleSide,
      vertexShader:hairVertex,
      fragmentShader:hairFragment
    });
    item.clay=makeHair(false);item.texture=makeHair(true);
    item.clayColor=clay;
    item.sourceColor=source;
    geom.setAttribute('pigment',new T.BufferAttribute(item.clayColor.slice(),3));
    item.isPhoto=false;
    return;
  }
  const textureEyes = eye && map && !separateEyes && !label.includes('inner eye');
  const make=(texture)=>{
    const usePhoto = texture || textureEyes;
    const defines = usePhoto && map ? {WITH_TEXTURE:1} : {};
    const sideY = geom.getAttribute('_gnm_side_y');
    if(body && texture && map && !eye && !oral && sideY?.itemSize===1 && sideY.count===num) {
      defines.PROFILE_LIGHT=1;
    }
    return new T.ShaderMaterial({
      uniforms:{
        worldToView:{value:rotation}, photographic:{value:usePhoto?1:0},
        shadowRelief:{value:0},
        lightTip:{value:item.lightTip},lightTail:{value:item.lightTail},
        photo:{value:usePhoto && map?map:null},eye:{value:eye?.45:0},
        stone:{value:new T.Color(0xf7ede0)}
      },
      defines,
      side:T.DoubleSide,vertexShader:vertex,fragmentShader:fragment,
      polygonOffset:true,polygonOffsetFactor:1,polygonOffsetUnits:1
    });
  };
  item.clay=make(false);item.texture=make(true);
  item.clayColor=textureEyes?source:clay;
  item.sourceColor=source;
  geom.setAttribute('pigment',new T.BufferAttribute(item.clayColor.slice(),3));
  item.isPhoto=false;
}
export function setRelief(items, mode, value, body) {
  const photoEyes = body && mode==='texture' && items.some(i=>i.eye && !i.cornea && i.original.map);
  for (const item of items) {
    item.texture.uniforms.shadowRelief.value = item.cornea && !photoEyes ? 0 : value;
  }
}

export function display(item, mode) {
  const {mesh,cornea}=item;
  mesh.material=mode==='texture'?item.texture:item.clay;
  mesh.visible=!(cornea && mode==='wire');
  if(cornea) return;
  if(item.isPhoto!==(mode==='texture')) {
    item.isPhoto=mode==='texture';
    const buffer=mesh.geometry.attributes.pigment;
    buffer.array.set(item.isPhoto?item.sourceColor:item.clayColor);
    buffer.needsUpdate=true;
  }
  if(mode==='wire' && !item.wire){
    const ink=new T.MeshBasicMaterial({color:0x263438,wireframe:true,transparent:true,
      opacity:.67,depthWrite:false,side:T.FrontSide});
    item.wire=new T.Mesh(mesh.geometry,ink);
    mesh.add(item.wire);
  }
  if(item.wire) item.wire.visible=mode==='wire';
}

// Independent of rig selection, vertex positions, pigment and texture data.
export function paintAtlasZones(model,guide){
  const seen=new Set();
  for(const {mesh,positionId} of model.items){
    const attr=mesh.geometry.getAttribute('atlasZone');
    if(!attr||seen.has(attr))continue;
    seen.add(attr);
    const out=attr.array;
    out.fill(0);
    if(guide&&guide.positionId===positionId){
      const {ids,narrow,broad,spread,channel}=guide;
      for(let i=0;i<ids.length;i++){
        for(let k=0;k<3;k++){
          if(channel!==-1&&channel!==k)continue;
          const j=i*3+k;
          out[ids[i]*3+k]=Math.round(narrow[j]*(1-spread)+broad[j]*spread);
        }
      }
    }
    attr.needsUpdate=true;
  }
}
