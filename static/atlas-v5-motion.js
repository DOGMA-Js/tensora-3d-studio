// Shape Atlas Kit SoftBlock, adapted for the native Studio SCP1 preview.
// Local coordinates are centimetres, seconds, and unit particle masses.
// Two 1/240 s XPBD substeps per 1/120 s tick. Each block has its own state.
class SoftBlock {
  constructor() {
    this.delta = new Float32Array(300);
    this.p = new Float64Array(300);
    this.r = new Float64Array(300);
    this.v = new Float64Array(300);
    this.inv = new Float64Array(300).fill(1,75); // Pin the rear 5 × 5 grid.
    const t = [], e = [], seen = new Set();
    const tet = (a,b,c,d) => {
      if (Math.max(a,b,c,d)<25) return;
      t.push(3*a,3*b,3*c,3*d);
      for (let i of [a,b,c,d]) for (let j of [a,b,c,d]) {
        if (j <= i || j<25 || seen.has(i*100+j)) continue;
        e.push(3*i,3*j);
        seen.add(i*100+j);
      }
    };
    // Alternating splits make the face diagonals agree between adjacent cells.
    for(let z=0;z<3;z++) for(let y=0;y<4;y++) for(let x=0;x<4;x++) {
      let a=x+5*y+25*z, b=a+1;
      if ((x+y+z)%2) [a,b]=[b,a];
      let c=a+5,d=b+5,f=a+25,g=b+25,h=a+30,j=b+30;
      tet(a,b,c,f); tet(d,c,b,j); tet(g,f,j,b); tet(h,j,f,c); tet(b,c,f,j);
    }
    this.e = Uint16Array.from(e);
    this.t = Uint16Array.from(t);
    this.lengths = new Float64Array(e.length/2);
    this.volumes = new Float64Array(t.length/4);
    this.size = 0;
  }
  reset() {
    this.delta.fill(0);
    this.v.fill(0);
    this.p.set(this.r);
  }
  rest(size) {
    const r=this.r,p=this.p, e=this.e,t=this.t;
    const ax=3*Math.cbrt(size), ay=3*Math.cbrt(size), az=2*Math.cbrt(size);
    const scale=this.size ? Math.min(1,size/this.size) : 1;
    this.size=size;
    this.scale4=Math.pow(ax*ay*az,4/3);
    for(let i=0;i<100;i++) {
      r[3*i] = (i%5-2)*ax;
      r[3*i+1] = (Math.floor(i/5)%5-2)*ay;
      r[3*i+2] = Math.floor(i/25)*az;
    }
    for (let i=0;i<300;i++) {
      this.v[i]*=scale;
      this.delta[i]*=scale;
      p[i]=r[i]+this.delta[i];
    }
    for(let i=0;i<e.length;i+=2) {
      let a=e[i],b=e[i+1];
      this.lengths[i/2]=Math.hypot(r[b]-r[a],r[b+1]-r[a+1],r[b+2]-r[a+2]);
    }
    for(let i=0;i<t.length;i+=4) {
      const a=t[i], b=t[i+1], c=t[i+2], d=t[i+3];
      const bx=r[b]-r[a], by=r[b+1]-r[a+1], bz=r[b+2]-r[a+2],
            cx=r[c]-r[a], cy=r[c+1]-r[a+1], cz=r[c+2]-r[a+2],
            dx=r[d]-r[a], dy=r[d+1]-r[a+1], dz=r[d+2]-r[a+2];
      this.volumes[i/4]=bx*(cy*dz-dy*cz)+by*(cz*dx-dz*cx)+bz*(cx*dy-dx*cy);
    }
  }
  step(size,stiff,damp,grav,accX=0,accY=0,accZ=0,grab=null) {
    if(size!==this.size) this.rest(size);
    const p=this.p,v=this.v,r=this.r,w=this.inv,delta=this.delta;
    const dt=1/240, stiffness=Math.pow(5,stiff-.48)/Math.pow(size,.66);
    const decay=Math.exp(-(1+32*damp*damp)*dt);
    const edgeComp=1/(dt*dt*8500*stiffness);
    const volComp=this.scale4/(dt*dt*6800*Math.sqrt(stiffness));
    const support=360*stiffness;
    accY-=981*grav;
    let gx=0,gy=0,gz=0;
    if(grab) {
      const s=Math.min(1,3.5*Math.min(1,size)/Math.max(.01,Math.hypot(grab.x,grab.y,1.45*grab.z)));
      gx=s*grab.x;gy=s*grab.y;gz=s*grab.z;
    }
    for(let pass=0;pass<2;pass++) {
      for(let i=75;i<300;i+=3) {
        const x=delta[i], y=delta[i+1], z=delta[i+2];
        const q=(x*x+y*y+z*z*1.8)/Math.pow(size,.6666667);
        const k=support+Math.min(12000,13*q*q+60*Math.max(0,q-4)**2);
        let fx=accX-k*x, fy=accY-k*y, fz=accZ-k*z;
        let drag=Math.min(240,3*Math.max(0,q-4)**2);
        if(grab) {
          const u=(i/3%5)*.25-grab.u, a=(Math.floor(i/15)%5)*.25-grab.v,
                b=Math.floor(i/75)/3-grab.w;
          const g=Math.exp(-6*(u*u+a*a)-4*b*b);
          const pull=10000*g;
          fx+=pull*(gx-x);fy+=pull*(gy-y);fz+=pull*(gz-z);
          drag+=120*g;
        }
        const im=dt/(1+drag*dt);
        p[i]+=im*(v[i]*decay+dt*fx);
        p[i+1]+=im*(v[i+1]*decay+dt*fy);
        p[i+2]+=im*(v[i+2]*decay+dt*fz);
      }
      // With one projection per substep each XPBD multiplier starts at zero.
      const e=this.e;
      for(let h=0;h<e.length;h+=2) {
        let i=pass?e.length-2-h:h;
        let a=e[i], b=e[i+1], x=p[b]-p[a], y=p[b+1]-p[a+1], z=p[b+2]-p[a+2];
        let len=Math.sqrt(x*x+y*y+z*z)+1e-12;
        let s=(1-this.lengths[i/2]/len)/(w[a]+w[b]+edgeComp);
        const sa=w[a]*s;
        p[a]+=sa*x; p[a+1]+=sa*y; p[a+2]+=sa*z;
        p[b]-=s*x; p[b+1]-=s*y; p[b+2]-=s*z;
      }
      const t=this.t;
      for(let h=0;h<t.length;h+=4) {
        const i=pass?t.length-4-h:h;
        const a=t[i], b=t[i+1], c=t[i+2], d=t[i+3];
        const bx=p[b]-p[a], by=p[b+1]-p[a+1], bz=p[b+2]-p[a+2],
              cx=p[c]-p[a], cy=p[c+1]-p[a+1], cz=p[c+2]-p[a+2],
              dx=p[d]-p[a], dy=p[d+1]-p[a+1], dz=p[d+2]-p[a+2];
        // Signed six-volume and its four gradients.
        const ux=cy*dz-cz*dy,uy=cz*dx-cx*dz,uz=cx*dy-cy*dx,
              vx=dy*bz-dz*by,vy=dz*bx-dx*bz,vz=dx*by-dy*bx,
              wx=by*cz-bz*cy,wy=bz*cx-bx*cz,wz=bx*cy-by*cx,
              tx=-ux-vx-wx,ty=-uy-vy-wy,tz=-uz-vz-wz;
        const D=w[a]*(tx*tx+ty*ty+tz*tz)+w[b]*(ux*ux+uy*uy+uz*uz)+
          w[c]*(vx*vx+vy*vy+vz*vz)+w[d]*(wx*wx+wy*wy+wz*wz);
        const V0=this.volumes[i/4], V=bx*ux+by*uy+bz*uz;
        const ratio=Math.max(0,Math.min(1,(V/V0-.32)/.49));
        const l=(V0-V)/(D+volComp*ratio*ratio+1e-10);
        const la=l*w[a],lb=l*w[b],lc=l*w[c],ld=l*w[d];
        p[a]+=la*tx;p[a+1]+=la*ty;p[a+2]+=la*tz;
        p[b]+=lb*ux;p[b+1]+=lb*uy;p[b+2]+=lb*uz;
        p[c]+=lc*vx;p[c+1]+=lc*vy;p[c+2]+=lc*vz;
        p[d]+=ld*wx;p[d+1]+=ld*wy;p[d+2]+=ld*wz;
      }
      for(let i=75;i<300;i++) {
        const d=p[i]-r[i];
        v[i]=(d-delta[i])/dt;
        delta[i]=d;
      }
    }
  }
}

// Original fitted positions already include gravitational settling. The solver
// models deviations from that pose, so 1 g gives zero extra force at rest.
const clamp = (x, lo=0, hi=1) => Math.max(lo, Math.min(hi, x));
function kernel(t, count) {
  const x=clamp(t)*(count-1), i=Math.floor(x), u=x-i;
  return [(1-u)**3, 3*u**3-6*u*u+4, -3*u**3+3*u*u+3*u+1, u**3]
    .map((w,k)=>[clamp(i+k-1,0,count-1),w/6]);
}

// At travel t, the projected area of a triangle relative to its edited
// rest pose is 1 + linear*t + quadratic*t*t. Stop before the first point
// where any face would fall below 12%, including an interior minimum.
function areaGuard(points,triangles) {
  const coeff=new Float64Array(3*triangles.length);
  for(let j=0;j<triangles.length;j+=3){
    const a=triangles[j], b=triangles[j+1], c=triangles[j+2], k=j*3;
    const x=points[b]-points[a], y=points[b+1]-points[a+1], z=points[b+2]-points[a+2];
    const u=points[c]-points[a], v=points[c+1]-points[a+1], w=points[c+2]-points[a+2];
    let nx=y*w-z*v, ny=z*u-x*w, nz=x*v-y*u;
    const sq=nx*nx+ny*ny+nz*nz;
    if(sq<1e-28)continue;
    nx/=sq;ny/=sq;nz/=sq;
    coeff.set([v*nz-w*ny,w*nx-u*nz,u*ny-v*nx,ny*z-nz*y,nz*x-nx*z,nx*y-ny*x,nx,ny,nz],k);
  }
  return delta=>{
    let t=1;
    for(let j=0;j<triangles.length;j+=3){
      const a=triangles[j], b=triangles[j+1], c=triangles[j+2], k=j*3;
      const x=delta[b]-delta[a], y=delta[b+1]-delta[a+1], z=delta[b+2]-delta[a+2];
      const u=delta[c]-delta[a], v=delta[c+1]-delta[a+1], w=delta[c+2]-delta[a+2];
      const linear=coeff[k]*x+coeff[k+1]*y+coeff[k+2]*z+coeff[k+3]*u+coeff[k+4]*v+coeff[k+5]*w;
      const quadratic=coeff[k+6]*(y*w-z*v)+coeff[k+7]*(z*u-x*w)+coeff[k+8]*(x*v-y*u);
      const end=quadratic>0?clamp(-linear/(2*quadratic),0,t):t;
      if(.88+end*(linear+end*quadratic)<0){
        t=1.76/(Math.sqrt(linear*linear-3.52*quadratic)-linear);
      }
    }
    if(t<1)for(let i=0;i<delta.length;i++)delta[i]*=t;
  };
}

// Fit both grids to this person's final edit. Store the cubic interpolation
// weights once per binding, including any GLB duplicates along UV seams.
function bindSurface(data, positions, normals) {
  const ids=data.motionIds ?? data.ids, weights=data.motion;
  const n=ids?.length;
  if(!n || weights?.length!==n || !positions || normals?.length!==positions.length) return null;
  const rest=new Float64Array(3*n), initial=new Float32Array(3*n);
  const centers=[[0,0,0,0],[0,0,0,0]], lookup=new Map();
  for(let i=0;i<n;i++){
    const id=ids[i], k=3*i, w=weights[i];
    if(!Number.isInteger(id) || id<0 || 3*id+2>=positions.length || !(w>=0 && w<=1))return null;
    for(let a=0;a<3;a++){
      rest[k+a]=positions[3*id+a];
      initial[k+a]=normals[3*id+a];
      if(!Number.isFinite(rest[k+a]+initial[k+a]))return null;
    }
    const native=data.motionNative?.[i] ?? id;
    if(!lookup.has(native)){
      lookup.set(native,k);
      const c=centers[+(rest[k]>0)];
      c[0]+=w*w*Math.abs(rest[k]); c[1]+=w*w*rest[k+1]; c[2]+=w*w; c[3]+=w*w*rest[k+2];
    }
  }
  if(!centers.some(c=>c[2]>0))return null;
  const size=clamp(Number(data.settings?.size)||1,.55,2);
  const scale=Math.cbrt(size);
  const nodes=[], blend=[], offsets=new Uint32Array(n+1);
  for(let i=0;i<n;i++){
    const x=rest[3*i], c=centers[+(x>0)], w=weights[i];
    if(w>0 && c[2]>0){
      const u=.5+(Math.abs(x)-c[0]/c[2])/(.15*scale);
      const v=.5+(rest[3*i+1]-c[1]/c[2])/(.16*scale);
      const grid=new Map(), xs=kernel(u,5), ys=kernel(v,5);
      for(const [z,wz] of kernel(.28+.70*w,4))if(z>0)
        for(const [y,wy] of ys)for(const [a,wx] of xs){
          const j=3*(a+5*y+25*z);
          grid.set(j,(grid.get(j)||0)+wx*wy*wz);
        }
      for(const [j,b] of grid)if(b>.00005){nodes.push(j);blend.push(b)}
    }
    offsets[i+1]=nodes.length;
  }
  const indices=new Uint16Array(nodes), factors=new Float32Array(blend);
  const faces=[], tri=data.motionTriangles ?? [];
  for(let j=0;j+2<tri.length;j+=3){
    const a=lookup.get(tri[j]), b=lookup.get(tri[j+1]), c=lookup.get(tri[j+2]);
    if(a!==undefined && b!==undefined && c!==undefined)faces.push(a,b,c);
  }
  const triangles=new Uint32Array(faces), guard=areaGuard(rest,triangles);
  const weld=Uint32Array.from(ids,(id,i)=>lookup.get(data.motionNative?.[i] ?? id));
  const delta=new Float32Array(3*n), normal=initial.slice(), points=rest.slice();
  const sums=new Float64Array(3*n), dirty=new Uint8Array(n);
  const frame={...data,ids,delta,normals:normal};
  function render(blocks) {
    if(!blocks){
      delta.fill(0);
      normal.set(initial);
      return frame;
    }
    for(let i=0;i<n;i++){
      const k=3*i, x=rest[k], side=+(x>0), sign=side?1:-1;
      const d=blocks[side].delta;
      let dx=0,dy=0,dz=0;
      for(let j=offsets[i];j<offsets[i+1];j++){
        const h=indices[j], t=factors[j];
        dx+=t*d[h]; dy+=t*d[h+1]; dz+=t*d[h+2];
      }
      // Convert cm to metres, anchor the midline, and limit extreme grabs.
      const w=.01*weights[i]*Math.min(1,scale);
      delta[k]=sign*1.55*w*Math.tanh(Math.abs(x)/.039)*Math.tanh((.954*dx+.298*dz)*.51);
      delta[k+1]=2.35*w*Math.tanh(dy*.367);
      delta[k+2]=1.45*w*Math.tanh((.954*dz-.298*dx)*.47);
    }
    guard(delta);
    for(let i=0;i<points.length;i++)points[i]=rest[i]+delta[i];
    sums.fill(0); dirty.fill(0);
    for(let j=0;j<triangles.length;j+=3){
      const a=triangles[j], b=triangles[j+1], c=triangles[j+2];
      if(delta[a] || delta[a+1] || delta[a+2] ||
         delta[b] || delta[b+1] || delta[b+2] ||
         delta[c] || delta[c+1] || delta[c+2])dirty[a/3]=dirty[b/3]=dirty[c/3]=1;
      const x=points[b]-points[a], y=points[b+1]-points[a+1], z=points[b+2]-points[a+2];
      const u=points[c]-points[a], v=points[c+1]-points[a+1], w=points[c+2]-points[a+2];
      const nx=y*w-z*v, ny=z*u-x*w, nz=x*v-y*u;
      for(let h=j;h<j+3;h++){
        const t=triangles[h];
        sums[t]+=nx; sums[t+1]+=ny; sums[t+2]+=nz;
      }
    }
    normal.set(initial);
    for(let i=0;i<n;i++){
      const k=3*i, h=weld[i];
      // Recompute the complete fan of each moved vertex and its direct
      // neighbours. Keep the partially sampled outer ring unchanged.
      if(!dirty[h/3])continue;
      const length=Math.hypot(sums[h],sums[h+1],sums[h+2]);
      if(length>1e-14)for(let a=0;a<3;a++)normal[k+a]=sums[h+a]/length;
    }
    return frame;
  }
  const anchors=centers.map(([x,y,total,z],side)=>total?
    [(side?x:-x)/total,y/total,z/total]:[0,0,0]);
  return {size,render,anchors};
}

// Measure the two weighted tissue centers after the chest joint has moved.
// Matrices are column-major, distances are metres, XPBD works in cm/s².
// Filtering velocities before differentiation limits foot-contact jitter.
function inertia(anchor){
  const prev=[0,0,0],speed=[0,0,0],acc=[0,0,0],force=[0,0,0];
  let samples=0;
  return (m,dt,gravity,restart)=>{
    if(restart)samples=0;
    const blend=1-Math.exp(-dt*32);
    for(let i=0;i<3;i++){
      const x=m[i]*anchor[0]+m[i+4]*anchor[1]+m[i+8]*anchor[2]+m[i+12];
      const v=samples?(x-prev[i])/dt:0;
      const smooth=samples>1?speed[i]+blend*(v-speed[i]):v;
      acc[i]=samples>1?acc[i]+blend*((smooth-speed[i])/dt-acc[i]):0;
      speed[i]=smooth;prev[i]=x;
    }
    samples++;
    for(let i=0;i<3;i++){
      const j=4*i;
      const a=m[j]*acc[0]+m[j+1]*acc[1]+m[j+2]*acc[2];
      // The static rest pose already includes upright gravity.
      force[i]=clamp(-100*a-981*gravity*(m[j+1]-(i===1?1:0)),-1800,1800);
    }
    return force;
  };
}

// Callback owns a transient delta relative to the static SCP1 preview and
// absolute, welded normals. Neither server edits nor download data are mutated.
export function createAtlasMotion(onFrame) {
  const blocks=[new SoftBlock(),new SoftBlock()], grabs=[null,null];
  const opts={enabled:false,gravity:1,stiffness:.5,damping:.45};
  let surface=null, paused=false, ticket=null, previous=null, carry=0;
  let kick=0, rendered=false, awake=false, trackers=null;
  const active=[false,false], quiet=[0,0], prior=new Float32Array(300);
  function stop(){
    if(ticket!==null)cancelAnimationFrame(ticket);
    ticket=null; previous=null; carry=0;
  }
  function schedule(){
    if(ticket===null && surface && !paused && opts.enabled && awake)
      ticket=requestAnimationFrame(frame);
  }
  function wake(side=-1){
    for(let i=0;i<2;i++)if(side===-1 || i===side){active[i]=true;quiet[i]=0}
    awake=true; schedule();
  }
  function clear(restore){
    stop();trackers=null;
    grabs.fill(null); active.fill(false); quiet.fill(0); kick=0; awake=false;
    for(const b of blocks)b.reset();
    if(restore && surface && rendered)onFrame(surface.render(null));
    rendered=false;
  }
  function tick(forces){
    for(let side=0;side<2;side++){
      if(!active[side])continue;
      // Compare whole ticks. Opposing constraint orders can leave a small
      // substep velocity even when the displayed pose is fully settled.
      let change=0;
      const b=blocks[side];
      prior.set(b.delta);
      const a=forces?.[side];
      b.step(surface.size,opts.stiffness,opts.damping,opts.gravity-1,
             a?(side?1:-1)*a[0]:0,a?a[1]:kick?1570:0,a?a[2]:kick?260:0,grabs[side]);
      if(forces)continue;
      for(let k=75;k<300;k++)change=Math.max(change,Math.abs(b.delta[k]-prior[k]));
      quiet[side]=(change<.00022 && !kick && !grabs[side])?quiet[side]+1:0;
      if(quiet[side]>=30){
        active[side]=false;
        if(opts.gravity===1)b.reset();
      }
    }
    if(kick)kick--;
    awake=active[0] || active[1];
  }
  function frame(now){
    ticket=null;
    if(!surface || paused || !opts.enabled)return;
    // Discard suspended-tab time. At most six ticks per visible frame.
    carry+=previous===null?1:clamp((now-previous)*.12,0,6);
    previous=now;
    if(carry>=1){
      while(carry>=1 && awake){tick();carry--}
      if(!awake && opts.gravity===1){
        clear(false);
        onFrame(surface.render(null));
        return;
      }
      rendered=true;
      onFrame(surface.render(blocks));
      if(!awake)stop();
    }
    schedule();
  }
  const index=side=>side==='L'?0:side==='R'?1:-1;
  return {
    bind(data,staticPositions,staticNormals){
      clear(false);
      surface=bindSurface(data,staticPositions,staticNormals);
      if(surface && opts.enabled && opts.gravity!==1)wake();
      return !!surface;
    },
    settings(values){
      const wasEnabled=opts.enabled, oldGravity=opts.gravity;
      for(const name of ['gravity','stiffness','damping']){
        const v=values[name];
        if(Number.isFinite(v))opts[name]=clamp(v,0,name==='gravity'?2:1);
      }
      if(typeof values.enabled==='boolean')opts.enabled=values.enabled;
      if(!opts.enabled){if(wasEnabled)clear(true);return}
      if(surface && (opts.gravity!==1 || oldGravity!==1))wake();
    },
    // Clip playback owns the clock. Advance once per pose, never from a
    // second RAF or on paused frames, then skin this sparse local patch.
    drive(matrix,seconds,restart=false){
      if(!surface||!opts.enabled||!paused||!matrix||!(seconds>0))return null;
      trackers??=surface.anchors.map(inertia);
      const forces=trackers.map(track=>track(matrix,seconds,opts.gravity,restart));
      // Preserve the exact rest pose before the first impulse. Running XPBD
      // on an unloaded grid would introduce roundoff into positions/normals.
      if(!awake&&opts.gravity===1&&forces.every(a=>a.every(v=>Math.abs(v)<1e-8)))
        return surface.render(null);
      active.fill(true);
      carry+=Math.min(8,seconds*120);
      while(carry>=1){tick(forces);carry--}
      return surface.render(blocks);
    },
    drag(side,x,y){
      const i=index(side);
      if(!surface || !opts.enabled || paused || i<0 || !Number.isFinite(x+y))return;
      grabs[i]={x:(i?1:-1)*3.5*clamp(x,-1,1),y:3.5*clamp(y,-1,1),z:0,u:.5,v:.5,w:.93};
      wake(i);
    },
    release(side){
      const i=index(side);
      if(i>=0 && grabs[i]){grabs[i]=null;wake(i)}
    },
    jiggle(){
      if(!surface || !opts.enabled || paused)return;
      kick=5; wake();
    },
    pause(value){
      if(paused===!!value)return;
      paused=!!value;
      if(paused)stop();else schedule();
    },
    reset(){clear(true)},
    dispose(){clear(false);surface=null}
  };
}
