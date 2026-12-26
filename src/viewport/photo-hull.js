import * as T from 'three';

// Coordinates are in the original model frame. The guide lives under the
// same rotation and scale as the mesh and never enters the exported GLB.
export function photoHullOverlay(canvas,camera,schedule,cancel) {
  let root, config, drag, dots=[], planes=[], lines;
  const vec=p=>new T.Vector3(...p).multiplyScalar(.001);
  const target=(h,t)=>vec(h.point).lerp(vec(h.target),t/100);
  const colors={cage:0x53d6d1,trace:0xffc778};
  function clear(){
    if(drag && canvas.hasPointerCapture(drag.id))canvas.releasePointerCapture(drag.id);
    drag=null;
    if(root){
      root.removeFromParent();
      root.traverse(o=>{o.geometry?.dispose();o.material?.dispose()});
    }
    dots=[];planes=[];lines=null;config=null;root=null;
  }
  function segments(paths,color,opacity,order){
    const arr=[];
    for(const path of paths){
      for(let i=0;i<path.length;i++)arr.push(...path[i],...path[(i+1)%path.length]);
    }
    const geo=new T.BufferGeometry();
    geo.setAttribute('position',new T.Float32BufferAttribute(arr,3));
    const material=new T.LineBasicMaterial({color,depthWrite:false,depthTest:false,transparent:true,opacity,toneMapped:false});
    const obj=new T.LineSegments(geo,material);
    obj.renderOrder=order;obj.scale.setScalar(.001);root.add(obj);
    return obj;
  }
  function mark(point,color,radius,hollow){
    const geo=new T.BufferGeometry().setFromPoints([new T.Vector3()]);
    const mat=new T.ShaderMaterial({uniforms:{
      tint:{value:new T.Color(color)},diameter:{value:radius},hollow:{value:hollow?1:0}
    },transparent:true,depthTest:false,depthWrite:false,
    vertexShader:'uniform float diameter;void main(){gl_PointSize=diameter; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`uniform vec3 tint;uniform float hollow;
      void main(){float d=length(gl_PointCoord-vec2(.5))*2.;
        if(d>1. || (hollow>.5 && d<.55))discard;
        gl_FragColor=vec4(mix(tint,vec3(.025),smoothstep(.72,.91,d)),1.-smoothstep(.94,1.,d));
        #include <colorspace_fragment>
      }`});
    const obj=new T.Points(geo,mat);
    obj.frustumCulled=false;obj.renderOrder=hollow?82:83;obj.position.copy(point);root.add(obj);return obj;
  }
  function set(model,next){
    if(!next||!model){clear();schedule();return}
    if(next.data!==config?.data||next.group!==config?.group){
      clear();
      root=new T.Group();root.position.copy(model.frame.center).multiplyScalar(-1);model.root.add(root);
      lines=segments(next.data.loops[next.group]||[],colors.cage,.22,80);
      for(const [angle,path] of Object.entries(next.data.traces[next.group]||{})){
        planes.push({angle:Number(angle)*Math.PI/4,line:segments([path],colors.trace,.96,81)});
      }
      for(const h of next.data.handles.filter(x=>x.group===next.group)){
        const link=segments([[h.point,h.target]],colors.trace,.65,81);
        dots.push({h,link,end:mark(vec(h.target),colors.trace,18,true),knob:mark(vec(h.point),colors.cage,16,false)});
      }
    }
    config=next;root.visible=next.visible;
    lines.material.opacity=.055+next.opacity*.0034;
    for(const {knob,h,end,link} of dots){
      knob.position.copy(target(h,next.values[h.key]||0));
      const active=h.key===next.selected;
      knob.material.uniforms.tint.value.set(active?0xffffff:colors.cage);
      end.material.opacity=1;link.material.opacity=active?.90:.38;
    }
    schedule();
  }
  function orient(yaw,pitch){
    if(!config||!root.visible)return;
    for(const plane of planes){
      const view=Math.cos(yaw+plane.angle)*Math.cos(pitch);
      plane.line.visible=view>.94;
      plane.line.material.opacity=Math.max(0,(view-.94)/.06)*config.opacity/100;
    }
    for(const dot of dots){
      const key=dot.h.key,front=Math.cos(yaw),side=Math.sin(yaw);
      const occluded=(key==='guideBack'&&front>.62)||(key==='guideNose'&&front<-.62)||
        (key==='guideEarL'&&side>.75)||(key==='guideEarR'&&side<-.75);
      dot.knob.visible=dot.end.visible=dot.link.visible=!occluded;
      const ratio=canvas.width/Math.max(canvas.clientWidth,1);
      dot.knob.material.uniforms.diameter.value=(config.selected===dot.h.key?16:12)*ratio;
      dot.end.material.uniforms.diameter.value=17*ratio;
    }
  }
  function screen(point){
    const p=root.localToWorld(point).project(camera),r=canvas.getBoundingClientRect();
    return new T.Vector2(r.left+(1+p.x)*r.width/2,r.top+(1-p.y)*r.height/2);
  }
  function hit(e){
    if(!config||!root.visible||config.locked)return null;
    const mouse=new T.Vector2(e.clientX,e.clientY);
    let best=null,d=e.pointerType==='touch'?24:16;
    for(const {h,knob,end} of dots){
      if(!knob.visible)continue;
      const distance=Math.min(screen(knob.position.clone()).distanceTo(mouse),screen(end.position.clone()).distanceTo(mouse));
      if(distance<d){d=distance;best=h}
    }
    return best;
  }
  function down(e){
    if(drag)return true;
    if(e.button!==0||e.shiftKey||e.ctrlKey)return false;
    const h=hit(e);if(!h)return false;
    const axis=screen(vec(h.target)).sub(screen(vec(h.point)));
    const len=axis.length();
    if(len<5)axis.set(0,-1);else axis.normalize();
    drag={id:e.pointerId,h,axis,len:Math.max(52,len),x:e.clientX,y:e.clientY,value:config.values[h.key]||0,moved:false,gesture:{}};
    cancel();canvas.setPointerCapture(e.pointerId);canvas.style.cursor='grabbing';e.preventDefault();
    return true;
  }
  function move(e){
    if(!drag){
      if(!e.buttons&&config)canvas.style.cursor=hit(e)?'pointer':'grab';
      return false;
    }
    if(drag.id!==e.pointerId)return true;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(!drag.moved&&Math.hypot(dx,dy)<3)return true;
    drag.moved=true;
    config.onEdit(drag.h.key,Math.round(Math.max(0,Math.min(100,drag.value+100*(dx*drag.axis.x+dy*drag.axis.y)/drag.len))),drag.gesture);
    return true;
  }
  function up(e){
    if(!drag||e.pointerId!==drag.id)return false;
    const state=drag;drag=null;canvas.style.cursor='grab';
    if(!config||config.locked)return true;
    if(!state.moved&&e.type==='pointerup')config.onEdit(state.h.key,state.value===100?0:100);
    return true;
  }
  return {set,orient,down,move,up,clear};
}
