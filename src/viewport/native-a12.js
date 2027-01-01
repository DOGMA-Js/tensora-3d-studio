import * as T from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';

// Inspection is explicitly separate from the active character, GLB and history.
export function openNativeA12(req,job,t,{refit=false,reference=true,contour=100}={}){
 if(!/^[0-9a-f]{32}$/.test(job)||(!refit&&!reference))return;
 const targets=refit?[[job,'현재 체형 자동 재적합']]:[];
 if(reference)targets.push(['reference','기준 A 자세']);
 if(!refit)targets.push([job,'현재 모델 일치 검사']);
 if(document.getElementById('nativeA12'))return;
 const dlg=document.createElement('dialog');
 dlg.id='nativeA12';
 const row=(title,name,items)=>'<label>'+t(title)+'<select name="'+name+'">'+
  items.map(([v,l])=>'<option value="'+v+'">'+t(l)+'</option>').join('')+'</select></label>';
 const slider=(title,name,max,value)=>'<label>'+t(title)+'<input type="range" name="'+name+'" min="0" max="'+max+'" value="'+value+'"><output></output></label>';
 dlg.innerHTML=`<header class="between"><strong>${t(refit?'현재 체형 비교':'기준 체형 비교')}</strong><button id="a12Close">${t('닫기')}</button></header>
 <div class="a12Body"><div id="a12Canvas"></div><form>
 ${row('체형','target',targets)}
 ${row('계산 방식','sampling',[['keys','5° 키 보간'],['direct','각도 직접 계산']])}
 ${row('표면','surface',[['12','윤곽 보정'],['11','기본 표면']])}
 ${row('팔 방향','plane',[['flexion','앞으로 들기'],['abduction','옆으로 들기']])}
 ${row('전완','twist',[['pronation','회내'],['neutral','중립'],['supination','회외']])}
 ${slider('거상각','angle',180,113)}
 ${slider('경로 위치','position',100,50)}
 ${slider('윤곽 강도','strength',130,100)}
 ${slider('안쪽 당김','carry',125,100)}
 ${slider('대흉근 윤곽','contour',150,refit?contour:100)}
 <label><input type="checkbox" name="wire"> ${t('와이어')}</label>
 <button type="reset">${t('초기화')}</button>
 <p>${t(refit?'체형 보정은 체형 맞춤 리그의 포즈·모션·GLB에 적용됩니다. 이 창의 조절값은 비교용입니다.':'원본 전신 계산 · 비교 전용입니다. 현재 작업과 내보내기는 유지됩니다.')}</p>
 </form></div><footer role="status"></footer>`;
 document.body.append(dlg);
 const host=dlg.querySelector('#a12Canvas'),form=dlg.querySelector('form'),fields=form.elements;
 const status=dlg.querySelector('footer'),abort=new AbortController();
 let renderer,controls,geo,mat,observer,closed=false,timer,frames=null,loading=false,revision=0;
 function dispose(){
  if(closed)return;
  closed=true;clearTimeout(timer);abort.abort();observer?.disconnect();controls?.dispose();
  geo?.dispose();mat?.dispose();renderer?.dispose();renderer?.forceContextLoss();dlg.remove();
 }
 dlg.onclose=dispose;
 dlg.querySelector('#a12Close').onclick=()=>dlg.close();
 dlg.showModal();
 try{
  renderer=new T.WebGLRenderer({antialias:true,alpha:false});
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  host.append(renderer.domElement);
  const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.01,8);
  scene.background=new T.Color(0x24272c);
  camera.position.set(-.34,1.33,2);
  controls=new OrbitControls(camera,renderer.domElement);
  controls.target.set(0,1.34,0);controls.minZoom=.22;controls.maxZoom=8;controls.update();controls.saveState();
  geo=new T.BufferGeometry();
  mat=new T.MeshStandardMaterial({color:0xbacabf,roughness:.85,side:T.DoubleSide});
  const mesh=new T.Mesh(geo,mat);mesh.visible=false;scene.add(mesh);
  const key=new T.DirectionalLight(0xfff7ef,2.2);key.position.set(-1,1.7,1.2);
  scene.add(key,new T.HemisphereLight(0xf5faff,0x86909b,1.4));
  function draw(){
   if(!closed)renderer.render(scene,camera);
  }
  controls.addEventListener('change',draw);
  observer=new ResizeObserver(()=>{
   const w=host.clientWidth,h=host.clientHeight;
   if(!w||!h||closed)return;
   renderer.setSize(w,h);const dy=.35*Math.max(1,h/w);
   camera.top=dy;camera.bottom=-dy;camera.right=dy*w/h;camera.left=-camera.right;
   camera.updateProjectionMatrix();draw();
  });observer.observe(host);
  function show(){
   if(!frames||closed)return;
   const index=fields.surface.value==='11'?0:1;
   geo.attributes.position.array.set(frames[index]);geo.attributes.position.needsUpdate=true;
   geo.computeVertexNormals();geo.computeBoundingSphere();mesh.visible=true;
   mat.wireframe=fields.wire.checked;draw();
   status.textContent=fields.target.selectedOptions[0].text+' · '+'A'+fields.surface.value+'-F'+
    ' · '+fields.angle.value+'° · 37,105 / 74,000';
  }
  async function request(){
   if(loading||closed)return;
   const ticket=revision;
   const data={sampled:fields.sampling.value==='keys'};
   for(const k of ['plane','twist','target'])data[k]=fields[k].value;
   for(const k of ['angle','position','strength','carry','contour'])data[k]=fields[k].valueAsNumber;
   loading=true;
   try{
    const response=await req('rig/native-a12',{method:'POST',headers:{'Content-Type':'application/json','X-Tensora-Rig':'2.7.4','X-Tensora-A12':'F',...(refit&&data.target===job?{'X-Tensora-Refit':'1'}:{})},
     signal:abort.signal,body:JSON.stringify(data)});
    const bytes=await response.arrayBuffer();
    if(closed||revision!==ticket)return;
    const n=37105*3,faces=74000*3;
    if(bytes.byteLength!==faces*2+n*8)throw Error('A12-F · invalid response');
    if(!geo.index){
     geo.setIndex(new T.BufferAttribute(new Uint16Array(bytes,0,faces).slice(),1));
     geo.setAttribute('position',new T.BufferAttribute(new Float32Array(n),3));
    }
    frames=[new Float32Array(bytes,faces*2,n),new Float32Array(bytes,faces*2+4*n,n)];show();
   }catch(e){
    if(!closed&&revision===ticket){frames=null;mesh.visible=false;draw();status.textContent=e.message}
   }finally{
    loading=false;
    if(!closed&&revision!==ticket){clearTimeout(timer);timer=setTimeout(request,0)}
   }
  }
  function update(){
   for(const input of form.querySelectorAll('[type=range]'))input.nextElementSibling.value=input.value+(input.name==='angle'?'°':'%');
   revision++;frames=null;mesh.visible=false;draw();
   status.textContent=t(refit&&fields.target.value===job?'현재 체형에 맞추는 중… 처음에는 시간이 걸립니다.':'전신 리그 계산 중…');
   clearTimeout(timer);timer=setTimeout(request,85);
  }
  form.oninput=e=>{
   if(['surface','wire'].includes(e.target.name))return show();
   if(e.target.name==='target'){mesh.visible=false;draw()}
   update();
  };
  form.onsubmit=e=>e.preventDefault();
  form.onreset=()=>queueMicrotask(()=>{if(!closed){controls.reset();update()}});
  update();
 }catch(e){dispose();throw e}
}
