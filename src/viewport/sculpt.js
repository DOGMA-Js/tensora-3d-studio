import * as T from 'three';

// Resolve the actual surface in GLB-local metres. An orthographic screen pixel
// maps to a constant local vector, even when the camera is panned or zoomed.
// Freeze this frame at pointer-down so live preview geometry cannot move it.
export function surfaceFrame(model,camera,rect,x,y){
  if(!model||!rect.width||!rect.height)return null;
  model.root.updateMatrixWorld(true);
  camera.updateMatrixWorld(true);
  const ray=new T.Raycaster();
  ray.setFromCamera(new T.Vector2((x-rect.left)*2/rect.width-1,1-(y-rect.top)*2/rect.height),camera);
  const meshes=model.items.filter(i=>i.mesh.visible&&!i.cornea).map(i=>i.mesh);
  const intersection=ray.intersectObjects(meshes,false)[0];
  if(!intersection)return null;
  const {object,point,face}=intersection;
  const inverse=object.matrixWorld.clone().invert();
  const center=point.clone().applyMatrix4(inverse).toArray();
  const normal=(intersection.normal?.lengthSq()>0?intersection.normal:face.normal).normalize().toArray();
  const worldToLocal=new T.Matrix3().setFromMatrix4(inverse);
  const pixelX=new T.Vector3().setFromMatrixColumn(camera.matrixWorld,0)
    .multiplyScalar((camera.right-camera.left)/(rect.width*camera.zoom)).applyMatrix3(worldToLocal);
  const pixelY=new T.Vector3().setFromMatrixColumn(camera.matrixWorld,1)
    .multiplyScalar((camera.bottom-camera.top)/(rect.height*camera.zoom)).applyMatrix3(worldToLocal);
  return {hit:{center,normal},point,delta:(dx,dy)=>pixelX.clone().multiplyScalar(dx).addScaledVector(pixelY,dy).toArray()};
}

function shortcut(e){
  if(e.altKey)return;
  const key=e.key.toLowerCase();
  if(e.ctrlKey||e.metaKey){
    if(key==='z')return e.shiftKey?'redo':'undo';
    if(key==='y')return 'redo';
    return;
  }
  if(e.code==='BracketLeft'||key==='[')return e.shiftKey?'strengthDown':'radiusDown';
  if(e.code==='BracketRight'||key===']')return e.shiftKey?'strengthUp':'radiusUp';
}

export function sculptGestures(canvas,camera,getModel,schedule=()=>{}){
  let options=null,drag=null,hover=null;
  let lit=null,lastTime=0,dirty=false;
  const tip=new T.Vector3(),tail=new T.Vector3(),offset=new T.Vector3();
  const transform=new T.Matrix4();
  let zoom=0;
  function darken(){
    if(!lit)return;
    for(const item of lit.items)if(item.lightTip)item.lightTip.w=0;
    lit=null;
  }
  function invalidate(){
    if(hover){dirty=true;schedule()}
  }
  // At most one hover ray per render, regardless of pointer event frequency.
  // Tail-only frames reuse the hit and stop once the glow has caught up.
  function light(now,reduced){
    const model=getModel();
    if(!model||!hover||!options){darken();return false}
    model.root.updateMatrixWorld();
    if(dirty||zoom!==camera.zoom||!transform.equals(model.root.matrixWorld)){
      dirty=false;zoom=camera.zoom;transform.copy(model.root.matrixWorld);
      const rect=canvas.getBoundingClientRect();
      const frame=surfaceFrame(model,camera,rect,hover.x,hover.y);
      if(!frame){darken();return false}
      const radius=Math.max(30,Math.min(67,rect.height*.084))*(camera.top-camera.bottom)/(zoom*rect.height);
      if(lit!==model||frame.point.distanceToSquared(tip)>16*radius*radius)tail.copy(frame.point);
      tip.copy(frame.point);
      offset.subVectors(tail,tip).clampLength(0,1.8*radius);
      tail.copy(tip).add(offset);
      lit=model;
      for(const item of model.items)if(item.lightTip)item.lightTip.set(tip.x,tip.y,tip.z,1/radius);
    }
    if(!lit)return false;
    const dt=Math.min(32,Math.max(1,now-lastTime));
    lastTime=now;
    tail.lerp(tip,reduced?1:1-Math.exp(-dt/55));
    const moving=tail.distanceToSquared(tip)>1e-8;
    if(!moving)tail.copy(tip);
    for(const item of model.items)if(item.lightTail)item.lightTail.copy(tail);
    return moving;
  }
  const listeners=new AbortController(),signal=listeners.signal;
  const ring=document.createElement('div');
  ring.setAttribute('aria-hidden','true');
  ring.className='sculpt-brush-ring';
  Object.assign(ring.style,{position:'absolute',left:'0',top:'0',pointerEvents:'none',
    border:'1.5px solid white',borderRadius:'50%',boxSizing:'border-box',
    boxShadow:'inset 0 0 0 1px #16131080,0 0 0 1px #16131080',
    background:'radial-gradient(circle at center,#fff 0 1px,#201804ad 1.5px 2px,transparent 2.5px)'});
  ring.hidden=true;
  canvas.parentElement.append(ring);
  function hide(){
    hover=null;ring.hidden=true;
    if(lit){darken();schedule()}
  }
  function cursor(){
    canvas.style.cursor=options&&options.tool!=='pan'?'crosshair':'grab';
  }
  function showRing(){
    const model=getModel();
    if(!hover||!model||!options||['select','pan'].includes(drag?.tool??options.tool)){
      ring.hidden=true;
      return;
    }
    const rect=canvas.getBoundingClientRect();
    const diameter=Math.max(4,2*options.radius*.001*model.root.scale.x*camera.zoom*rect.height/(camera.top-camera.bottom));
    const x=hover.x-rect.left-diameter/2,y=hover.y-rect.top-diameter/2;
    ring.style.width=ring.style.height=diameter+'px';
    ring.style.transform='translate3d('+x+'px,'+y+'px,0)';
    ring.style.borderColor=(drag?.invert??hover.invert)?'#f8a27f':'#fff';
    ring.hidden=false;
  }
  function pick(e){
    return surfaceFrame(getModel(),camera,canvas.getBoundingClientRect(),e.clientX,e.clientY);
  }
  function samplePath(d,phase){
    if(d.tool==='grab'||phase==='cancel'||d.samples.length>=24)return;
    const dx=d.dx-d.lastX,dy=d.dy-d.lastY;
    const distance=Math.hypot(dx,dy);
    if(distance<d.spacing)return;
    // Bound the number of raycasts even if the pointer crosses the whole
    // viewport in a single event. Never interpolate a hit through empty space.
    const steps=Math.min(3,24-d.samples.length,Math.floor(distance/d.spacing));
    const rect=canvas.getBoundingClientRect(),model=getModel();
    for(let i=1;i<=steps;i++){
      const frame=surfaceFrame(model,camera,rect,
        d.x+d.lastX+dx*i/steps,d.y+d.lastY+dy*i/steps);
      if(frame)d.samples.push(frame.hit);
    }
    d.lastX=d.dx;d.lastY=d.dy;
  }
  function emit(phase){
    const d=drag;
    if(!d)return;
    const {tool,dx,dy,frame,invert}=d;
    if(phase!=='move')drag=null;
    if(tool==='select')d.callbacks.onDrag?.({dx,dy,phase,hit:frame.hit});
    else{
      const count=d.samples.length;
      samplePath(d,phase);
      // A stationary dab is applied once, not on every high-frequency
      // mouse event. Grab, on the other hand, follows every displacement.
      if(phase==='move'&&tool!=='grab'&&d.started&&count===d.samples.length)return;
      d.started=true;
      d.callbacks.onStroke?.({tool,...frame.hit,delta:frame.delta(dx,dy),phase,invert,samples:d.samples.slice()});
    }
  }
  function abort(){
    if(drag){
      const id=drag.id;
      emit('cancel');
      if(canvas.hasPointerCapture(id))canvas.releasePointerCapture(id);
    }
    hide();
  }
  function down(e,points){
    if(e.button===2){abort();e.preventDefault();return true}
    if(drag){
      if(e.pointerType!=='touch'||drag.id===e.pointerId)return true;
      // Restore the first contact to the existing two-finger navigation path.
      points.set(drag.id,{x:drag.x+drag.dx,y:drag.y+drag.dy,pan:false});
      emit('cancel');
    }
    if(e.button!==0||e.altKey||points.size||options.tool==='pan'){hide();return false}
    const frame=pick(e);
    if(!frame){hide();return false}
    const tool=e.shiftKey?'smooth':options.tool;
    drag={id:e.pointerId,x:e.clientX,y:e.clientY,dx:0,dy:0,tool,frame,
      samples:[frame.hit],lastX:0,lastY:0,
      spacing:Math.max(7,.7*options.radius*.001/Math.hypot(...frame.delta(1,0))),
      invert:e.ctrlKey||e.metaKey,callbacks:options};
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    hover={x:e.clientX,y:e.clientY};
    invalidate();
    showRing();
    if(tool==='select')options.onPick?.(frame.hit);
    return true;
  }
  function move(e){
    if(drag&&e.pointerId!==drag.id)return true;
    if(!drag&&(e.buttons||e.altKey||e.pointerType==='touch')){hide();return false}
    hover={x:e.clientX,y:e.clientY,invert:e.ctrlKey||e.metaKey};
    invalidate();
    showRing();
    if(!drag)return false;
    drag.dx=e.clientX-drag.x;drag.dy=e.clientY-drag.y;
    emit('move');return true;
  }
  function release(e){
    if(!drag||e.pointerId!==drag.id)return false;
    if(e.type==='pointerup'){
      drag.dx=e.clientX-drag.x;drag.dy=e.clientY-drag.y;
      emit('end');
    }else emit('cancel');
    if(e.pointerType==='touch')hide();
    else showRing();
    return true;
  }
  function menu(e){
    abort();
    options.onMenu?.({x:e.clientX,y:e.clientY,hit:pick(e)?.hit??null});
  }
  window.addEventListener('keydown',e=>{
    if(!options||!getModel()||drag||e.defaultPrevented||document.hidden||
       e.target.closest?.('textarea,select,input:not([type=range]),[contenteditable=true]')||
       document.querySelector('dialog[open]'))return;
    const action=shortcut(e);
    if(action&&options.onShortcut){
      e.preventDefault();options.onShortcut(action);
    }
  },{signal});
  canvas.addEventListener('pointerleave',hide,{signal});
  window.addEventListener('blur',abort,{signal});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)abort()},{signal});
  return {
    down,move,release,menu,cursor,showRing,light,invalidate,hide,
    get panning(){return options?.tool==='pan'},
    get dragging(){return !!drag},
    update(next){options=next;cursor();showRing()},
    dispose(){abort();options=null;listeners.abort();ring.remove();cursor()}
  };
}
