import {characterGLB} from './character.js';
import {registerWardrobe} from './lumi.js';
import {attachHair} from './hair-overlay.js';
import * as T from 'three';
import {attachRig} from './rig.js';
import {decode,release,framing,angles,applySculpt,snapshotSculpt} from './model.js';
import {display,setRelief,paintAtlasZones} from './finish.js';
import {sculptGestures} from './sculpt.js';
import {photoHullOverlay} from './photo-hull.js';

const limit = (v,a,b)=>Math.min(b,Math.max(a,v));
const angleDistance = d=>Math.atan2(Math.sin(d),Math.cos(d));
const failLoad = '3D 모델을 열 수 없습니다. 결과 파일을 확인해 주세요.';
const failGPU = 'WebGL 2를 시작할 수 없습니다. 브라우저에서 하드웨어 가속을 확인해 주세요.';

export function createViewport(container,{onChange=()=>{},onError=()=>{},viewMotion=()=>({duration:350})}={}){
  const canvas=document.createElement('canvas');
  canvas.style.width='100%'; canvas.style.height='100%'; canvas.style.display='block';
  canvas.style.touchAction='none'; canvas.style.cursor='grab'; canvas.style.userSelect='none';
  const context=canvas.getContext('webgl2',{antialias:true,alpha:true,premultipliedAlpha:true});
  if(!context) {onError(failGPU);throw new Error(failGPU)}
  const renderer=new T.WebGLRenderer({canvas,context,alpha:true,antialias:true});
  renderer.setClearColor(0x000000,0);
  container.append(canvas);
  const scene = new T.Scene(), camera=new T.OrthographicCamera(-1,1,1,-1,.1,9);
  camera.position.z=4;
  const rot=new T.Matrix4();
  const shadow = new T.Mesh(new T.PlaneGeometry(1,1),new T.ShaderMaterial({
    transparent:true,depthWrite:false,uniforms:{strength:{value:.1}},
    vertexShader:`varying vec2 st;
    void main(){st=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`varying vec2 st; uniform float strength;
    void main(){
      float r = dot(st,st);
      float a = (.74*exp(-4.9*r)+.26*exp(-18.*r))*strength;
      gl_FragColor=vec4(.042,.032,.026,a);
      #include <colorspace_fragment>
    }`
  }));
  shadow.visible=false;scene.add(shadow);
  const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)');
  const points=new Map(), listeners=new AbortController();
  let rig=null,gestures=null;
  let overlay=null;
  function setAtelier(packet,optics=false){
    if(packet&&(!model||disposed||lost))throw Error('먼저 스튜디오 모델을 불러오세요.');
    overlay?.dispose();overlay=null;
    if(packet)overlay=attachHair(model,packet,optics);
    schedule();
  }
  let model=null,mode='clay',spin=false,travel=null,disposed=false,lost=false,generation=0;
  let meshKey=null;
  let yaw=0,pitch=0,magnify=1,moveX=0,moveY=0,width=0,height=0;
  let raf=0,previous=0,inFrame=true;
  const hull=photoHullOverlay(canvas,camera,schedule,cancel);
  function active(){return !disposed && !lost && !document.hidden && inFrame && width>0 && height>0}
  function schedule(){if(!raf && active() && model) raf=requestAnimationFrame(draw)}
  // Reserve the controls' margins when framing, but render to every pixel when zoomed.
  function fitZoom(){
    const h=Math.max(1,height), crop=Math.max(1,h-Math.min(75,h*.19));
    return framing(model,width/crop)*crop/h;
  }
  function notify(){onChange({zoom:Math.round(magnify*100),spin})}
  const motionTravel=new T.Vector3();
  function draw(now) {
    raf=0;
    if(!model || !active()){previous=0;return}
    if(travel){
      const t=reduced?.matches?1:limit((now-travel.start)/travel.duration,0,1);
      const k=travel.effect==='spring'?1-(1-t)**3*Math.cos(4.5*t):
        travel.effect==='zoom'?1-(1-t)**3:travel.effect==='slide'?t<.5?4*t**3:1-(-2*t+2)**3/2:
        travel.effect==='fade'?t:t*t*(3-2*t);
      yaw=travel.yaw+travel.turn*k;
      pitch=travel.pitch+(travel.toPitch-travel.pitch)*k;
      if(t>=1) travel=null;
    }
    if(spin) yaw+=limit((now-(previous||now))*.001,0,.05)*.45;
    previous=now;
    const aspect=width/height;
    camera.left=-aspect/2;camera.right=aspect/2;camera.top=.5;camera.bottom=-.5;
    camera.zoom=fitZoom()*magnify;
    camera.position.x=-moveX; camera.position.y=-moveY;
    camera.updateProjectionMatrix();
    model.root.rotation.set(pitch,yaw,0,'XYZ');
    model.rotation.setFromMatrix4(rot.makeRotationFromEuler(model.root.rotation));
    const body=model.body;
    // Follow long root-motion paths without suppressing the start of a step
    // or cancelling the vertical arc of a jump.
    motionTravel.set(0,0,0);
    if(model.motionOrigin){
      motionTravel.copy(model.motionOrigin).setY(0).multiplyScalar(model.root.scale.x).applyEuler(model.root.rotation);
      const margin=Math.max(.05,aspect*.21/camera.zoom);
      camera.position.x+=motionTravel.x-limit(motionTravel.x,-margin,margin);
      const rise=model.motionOrigin.y*model.root.scale.x;
      camera.position.y+=motionTravel.y+Math.max(0,rise-.12)*Math.cos(pitch);
    }
    camera.position.z=4+motionTravel.z;
    shadow.visible=Math.abs(pitch)<.38;
    shadow.scale.set(body?.49:.82,body?.036:.069,1);
    shadow.position.set(motionTravel.x,(body?-.502:-.513)+motionTravel.y,motionTravel.z-.8);
    shadow.material.uniforms.strength.value=(body?.18:.126)*Math.max(0,1-Math.abs(pitch)/.38);
    hull.orient(yaw,pitch);
    const gliding=gestures?.light(now,reduced?.matches);
    overlay?.update();
    model.wardrobe?.begin(mode,!!model.sculptBase);
    try{renderer.render(scene,camera)}finally{model.wardrobe?.end()}
    rig?.tools.refresh();
    gestures?.showRing();
    if(travel || spin || gliding) schedule();
    else previous=0;
  }
  function size(){
    width=container.clientWidth;height=container.clientHeight;
    if(disposed || !width || !height) return;
    const ratio=Math.min(2,Math.max(1.25,window.devicePixelRatio||1),Math.sqrt(3100000/(width*height)));
    renderer.setSize(Math.round(width*ratio),Math.round(height*ratio),false);
    gestures?.invalidate();
    schedule();
  }
  const resize=new ResizeObserver(size);resize.observe(container);size();
  const visible=new IntersectionObserver(entries=>{
    inFrame=entries[entries.length-1].isIntersecting;if(!inFrame)gestures?.hide();previous=0;schedule();
  });
  visible.observe(container);
  function listen(el,event,fn,options={}){el.addEventListener(event,fn,{...options,signal:listeners.signal})}
  listen(document,'visibilitychange',()=>{previous=0;schedule()});
  listen(canvas,'webglcontextlost',e=>{e.preventDefault();rig?.tools.cancel();lost=true;onError('그래픽 연결이 끊겼습니다. 연결을 복구하고 있습니다.')});
  listen(canvas,'webglcontextrestored',()=>{lost=false;size()});
  function cancel(){
    travel=null;
    if(spin){spin=false;notify()}
  }
  function home(){
    spin=false;travel=null;previous=0;
    yaw=model?.body?.255:angles.three; pitch=model?.body?0:.013;
    magnify=1;moveX=moveY=0;
    notify();schedule();
  }
  function view(name){
    if(!model || !Object.hasOwn(angles,name))return;
    cancel();
    const dest=angles[name],toPitch=name==='three'?.013:0;
    const {duration,effect}=viewMotion();
    if(reduced?.matches||!(duration>0)){yaw=dest;pitch=toPitch}
    else travel={start:performance.now(),yaw,pitch,turn:angleDistance(dest-yaw),toPitch,duration,effect};
    schedule();
  }
  let shadowRelief=0;
  function setShadowRelief(value) {
    if (!Number.isFinite(value)) return;
    shadowRelief=limit(value,0,1);
    if (!model || disposed) return;
    setRelief(model.items,mode,shadowRelief,model.body);
    schedule();
  }
  function setMode(name){
    if(!['clay','texture','wire'].includes(name)) return;
    mode=name;
    if(model){
      for(const item of model.items) display(item,mode);
      setRelief(model.items,mode,shadowRelief,model.body);
    }
    overlay?.update();schedule();
  }
  function toggleSpin(value){
    if(!model) return;
    travel=null;
    spin=value===undefined?!spin:Boolean(value);
    previous=0;notify();schedule();
  }
  function projected(){
    return Math.max(1,height*fitZoom()*magnify);
  }
  function shift(x,y){
    moveX=limit(moveX+x,-1.3,1.3);
    moveY=limit(moveY+y,-1.3,1.3);
  }
  function zoom(factor,atX=0,atY=0){
    if(!model || !Number.isFinite(factor) || factor<=0) return;
    const before=1/projected();
    magnify=limit(magnify*factor,.3,rig?18:6);
    const amount=1/projected()-before;
    shift(amount*atX,-amount*atY);
    notify();schedule();
  }
  function focus(clientX,clientY){
    const rect=canvas.getBoundingClientRect();
    return [clientX-rect.left-rect.width/2,clientY-rect.top-rect.height/2];
  }
  function sculptInteraction(options){
    if(!options){
      const old=gestures;gestures=null;
      old?.dispose();
      return;
    }
    if(!model||disposed||rig||lost)return;
    gestures??=sculptGestures(canvas,camera,()=>active()&&!rig?model:null,schedule);
    gestures.update(options);
  }
  listen(canvas,'contextmenu',e=>{e.preventDefault();gestures?.menu(e)});
  listen(canvas,'pointerdown',e=>{
    if(!model || points.size>=2 || e.button>2) return;
    if(!points.size&&hull.down(e))return;
    e.preventDefault();cancel();
    if(gestures?.down(e,points))return;
    rig?.tools.down(e,points.size>0);
    canvas.setPointerCapture(e.pointerId);
    canvas.style.cursor='grabbing';
    const pan=e.button!==0 || (!e.altKey&&(gestures?.panning||e.shiftKey||e.ctrlKey));
    points.set(e.pointerId,{x:e.clientX,y:e.clientY,pan});
  });
  listen(canvas,'pointermove',e=>{
    if(hull.move(e)||gestures?.move(e))return;
    const p=points.get(e.pointerId);
    if(!p || !model||rig?.tools.move(e))return;
    const dx=e.clientX-p.x,dy=e.clientY-p.y, distance=projected();
    if(points.size===2) {
      const [a,b]=points.values(),q=a===p?b:a;
      const old=Math.hypot(p.x-q.x,p.y-q.y),next=Math.hypot(e.clientX-q.x,e.clientY-q.y);
      if(old>4 && next>4) zoom(next/old,...focus((p.x+q.x)/2,(p.y+q.y)/2));
      shift(dx*.5/projected(),-dy*.5/projected());
    } else if(p.pan || e.shiftKey) shift(dx/distance,-dy/distance);
    else {
      const gain=3.8/Math.max(210,Math.min(width,height));
      yaw+=dx*gain;pitch=limit(pitch+dy*gain,-1.55,1.55);
    }
    p.x=e.clientX;p.y=e.clientY;
    schedule();
  });
  function untrack(e){
    if(hull.up(e)||gestures?.release(e))return;
    rig?.tools.release(e);
    points.delete(e.pointerId);
    if(!points.size){
      if(gestures){
        gestures.cursor();
        if(e.type==='pointerup'&&e.pointerType==='mouse')gestures.move(e);
      }
      else canvas.style.cursor='grab';
    }
  }
  for(const name of ['pointerup','pointercancel','lostpointercapture']) listen(canvas,name,untrack);
  listen(canvas,'wheel',e=>{
    if(!model)return;
    e.preventDefault();
    if(gestures?.dragging||rig?.tools.dragging)return;
    const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?height:1);
    zoom(Math.exp(limit(-delta*(e.ctrlKey?.008:.0014),-.55,.55)),...focus(e.clientX,e.clientY));
  },{passive:false});
  listen(canvas,'dblclick',()=>{if(!gestures&&!rig?.tools.blockHome)home()});
  async function load(buffer,kind,{preserveView=false,isCurrent=()=>true,smoothEars=false,beforeCommit}={}) {
    if(disposed)throw new Error('Disposed');
    const id=++generation;
    const reference=preserveView && model?.body===(kind==='body') ? model?.frame : null;
    // Reopening an unchanged result does not need another texture decode,
    // ambient bake or GPU upload. Compare bytes, not just the history ID.
    const digest=beforeCommit&&!preserveView&&globalThis.crypto?.subtle?
      await crypto.subtle.digest('SHA-256',buffer).catch(()=>null):null;
    const key=digest?[kind,smoothEars,...new Uint8Array(digest)].join('/'):null;
    if(id!==generation||disposed||!isCurrent())return false;
    const reuse=!!key&&key===meshKey&&model&&!model.sculptBase;
    let candidate;
    try {
      if(!reuse)candidate=await decode(buffer,kind,Math.min(8,renderer.capabilities.getMaxAnisotropy()),reference,smoothEars);
    } catch {
      if(id!==generation||!isCurrent())return false;
      if(!beforeCommit)onError(failLoad);
      throw new Error(failLoad);
    }
    // A newer selection invalidates this decode even before its bytes arrive.
    if(id!==generation||disposed||!isCurrent()){release(candidate);return false}
    if(lost){release(candidate);throw new Error(failGPU)}
    // Keep the old, posed mesh alive until the new candidate can be drawn.
    try{beforeCommit?.()}catch(error){release(candidate);throw error}
    sculptInteraction(null);closeRig();
    hull.clear();
    overlay?.dispose();overlay=null;
    if(!reuse){
      if(model){model.wardrobe?.dispose();scene.remove(model.root);release(model)}
      model=candidate;
      registerWardrobe(model,buffer);
      scene.add(model.root);
    }
    meshKey=key;
    points.clear();canvas.style.cursor='grab';
    setShadowRelief(shadowRelief);
    setMode(mode);
    if(reference) notify();
    else home();
    size();
    if(raf){cancelAnimationFrame(raf);raf=0}
    draw(performance.now());
    return true;
  }
  function dispose(){
    if(disposed) return;
    disposed=true;generation++;
    listeners.abort();points.clear();
    if(raf) cancelAnimationFrame(raf);
    resize.disconnect();visible.disconnect();
    overlay?.dispose();overlay=null;
    model?.wardrobe?.dispose();
    hull.clear();sculptInteraction(null);closeRig();release(model);model=null;
    shadow.geometry.dispose();shadow.material.dispose();
    renderer.dispose();canvas.remove();
  }
  // Run only on a temporary isolated review viewport, detached from mouse controls.
  function capture(sheetMode){
    if(!model || disposed || lost || document.hidden)throw Error('검수 이미지를 만들려면 작업실을 화면에 표시해 주세요.');
    const full=model.body,side=full?512:448,cols=full?2:4;
    const ids=full?['front','left','back','right']:['front','left45','left90','left135','back','right135','right90','right45'];
    const labels=full?['Front','L 90','Back','R 90']:['Front','L 45','L 90','L 135','Back','R 135','R 90','R 45'];
    const out=document.createElement('canvas');out.width=cols*side;out.height=side*2;
    const ctx=out.getContext('2d',{alpha:false});
    ctx.fillStyle='#e9ebee';ctx.fillRect(0,0,out.width,out.height);
    home();setMode(sheetMode);if(raf)cancelAnimationFrame(raf);raf=0;
    width=height=side;renderer.setSize(side*1.5,side*1.5,false);inFrame=true;
    pitch=0;magnify=full?1.16:1.305;moveY=.022;
    for(const [i,id] of ids.entries()){
      yaw=angles[id];draw(performance.now());
      const x=(i%cols)*side,y=Math.floor(i/cols)*side;
      ctx.drawImage(canvas,x,y,side,side);
      ctx.fillStyle='#363c43';ctx.font='bold 15px Arial';ctx.fillText(labels[i],x+14,y+side-12);
      ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.strokeRect(x,y,side,side);
    }
    return out.toDataURL('image/jpeg',.93).split(',')[1]
  }
  function closeRig(){rig?.dispose();rig=null}
  function sculptZones(guide){
    if(!model||disposed||rig)return;
    meshKey=null;
    paintAtlasZones(model,guide);
    schedule();
  }
  function sculptSnapshot(){
    if(!model||disposed||lost||rig)throw Error('Sculpt preview unavailable');
    return snapshotSculpt(model);
  }
  function sculpt(buffer){
    meshKey=null;
    if(buffer===null)gestures?.hide();
    if(buffer===null && !model?.sculptBase)return 1;
    if(!model || disposed || lost || rig)throw Error('Sculpt preview unavailable');
    const scale=applySculpt(model,buffer);
    gestures?.invalidate();
    schedule();
    return scale;
  }
  function frameSculpt(head){
    if(!model?.body || disposed || lost || rig)return;
    spin=false;travel=null;previous=0;
    yaw=pitch=moveX=moveY=0;
    magnify=1;
    if(head){
      // Eye materials share the body's position buffer. Only their indexed
      // vertices locate the face in the upright, height-normalized T-pose.
      model.root.rotation.set(0,0,0);
      model.root.updateMatrixWorld(true);
      const eyes=new T.Box3(),point=new T.Vector3();
      for(const {mesh,eye} of model.items){
        if(!eye)continue;
        const {index,attributes:{position}}=mesh.geometry;
        if(!index)continue;
        for(let i=0;i<index.count;i++){
          point.fromBufferAttribute(position,index.getX(i)).applyMatrix4(mesh.matrixWorld);
          eyes.expandByPoint(point);
        }
      }
      const center=eyes.getCenter(point);
      const found=center.y>.37 && center.y<.47 && Math.abs(center.x)<.08;
      moveX=found?-center.x:0;
      moveY=found?-center.y:-.43;
      const headHeight=2*(.5+moveY);
      const fraction=Math.min(.70,.75*width/Math.max(1,height));
      magnify=limit(fraction/(headHeight*fitZoom()),1,6);
    }
    notify();schedule();
  }
  // This temporary player binds to the last accepted sculpt. Unlike the
  // posing desk, it cannot change joint controls, export or commit a pose.
  function playSculpt(data,reference,drive){
    if(!model?.body||disposed||lost||rig)throw Error('전신 리그가 필요합니다.');
    sculptInteraction(null);
    const local=attachRig(model,data,camera,canvas,schedule,()=>{},()=>{});
    let player;
    try{player=local.bodyPlayer(reference,drive)}
    catch(error){local.dispose();throw error}
    rig=local;
    return {
      sample(...args){if(rig===local)player.sample(...args)},
      dispose(){if(rig===local){closeRig();schedule()}}
    };
  }
  function openRig(data,onPick){
    if(model?.sculptBase)throw Error('Finish sculpting before posing');
    sculptInteraction(null);closeRig();
    rig=attachRig(model,data,camera,canvas,schedule,onPick,point=>{
      cancel();model.root.updateMatrixWorld(true);
      const place=model.root.children[0].localToWorld(point.center.clone());
      magnify=limit(.65/(Math.max(.02,point.radius)*model.root.scale.x*2*fitZoom()),1,16);
      moveX=-place.x;moveY=-place.y;notify();schedule();
    });
    return rig;
  }
  async function wearLumi(next,loadAsset){
    const current=model;
    if(!current?.wardrobe||disposed)return false;
    const ok=await current.wardrobe.set(next,loadAsset);
    if(!ok||current!==model||disposed)return false;
    schedule();return true;
  }
  function characterInfo(){
    const wardrobe=model.wardrobe?.selected;
    return {outfit:wardrobe&&(wardrobe.suit!=='off'||wardrobe.shoes!=='off')?'Lumi':'',
      hair:overlay?.packet?'Hair Atelier':model.items.some(x=>x.hair)?'Hair V10':''};
  }
  function characterFile(opts){
    if(!model||disposed||lost||model.sculptBase)throw Error('Model unavailable');
    return characterGLB(model,overlay?.packet,opts);
  }
  return {wearLumi,characterInfo,characterFile,dressedGLB:()=>model.wardrobe.save(),setAtelier,photoHull:data=>hull.set(model,data),load,home,view,setMode,setShadowRelief,toggleSpin,zoom,dispose,capture,openRig,closeRig,sculpt,sculptSnapshot,frameSculpt,sculptInteraction,sculptZones,playSculpt};
}

export {regionViewport} from './region.js';

export {openNativeA12} from './native-a12.js';
