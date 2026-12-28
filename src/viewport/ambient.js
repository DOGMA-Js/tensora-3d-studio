import * as T from 'three';

// Object-space ambient visibility. Rasterize a fibonacci sphere ONCE per static
// mesh, keeping the first lighting moment as well as total occlusion. Because
// this is view-independent, the ears and nostrils stay shaded while orbiting.
// All distances below are in units of normalized model height.
export function bakeAmbient(items, body = false, smoothEars = false) {
  const count = items.reduce((n, {mesh}) => n + mesh.geometry.attributes.position.count, 0);
  const nIdx = items.reduce((n, {mesh}) => n + (mesh.geometry.index?.count ?? mesh.geometry.attributes.position.count), 0);
  if (!count || count > 450000 || nIdx > 2700000) throw new Error('Mesh outside viewer limits');
  const data = new Float32Array(count * 6), indices = new Uint32Array(nIdx);
  const v = new T.Vector3(), normal = new T.Matrix3();
  let start = 0, t = 0;
  for (const item of items) {
    const {geometry: g, matrixWorld} = item.mesh;
    if (!g.attributes.normal) g.computeVertexNormals();
    const pos = g.attributes.position, nor = g.attributes.normal;
    item.start = start;
    normal.getNormalMatrix(matrixWorld);
    for (let j = 0; j < pos.count; ++j) {
      v.fromBufferAttribute(pos,j).applyMatrix4(matrixWorld).toArray(data,(start+j)*6);
      v.fromBufferAttribute(nor,j).applyNormalMatrix(normal).toArray(data,(start+j)*6+3);
    }
    if (g.index) {
      for (let j=0;j<g.index.count;++j) indices[t++] = start + g.index.getX(j);
    } else for (let j=0;j<pos.count;++j) indices[t++] = start + j;
    start += pos.count;
  }
  const size = body ? 448 : 384, samples = count > 90000 ? 24 : body ? 40 : 56;
  const depth = new Float32Array(size * size);
  const x = new Float32Array(count), y = new Float32Array(count), z = new Float32Array(count);
  const moment = new Float32Array(count*4), weight = new Float32Array(count);
  const scale = size / (body ? 1.38 : 1.27);
  for (let k = 0;k < samples;++k) {
    const az = k * 2.39996322973, dy = (k+.5)*2/samples-1, r = Math.sqrt(1-dy*dy);
    const sx = Math.cos(az), sz = Math.sin(az), dx = -sz*r, dz = sx*r;
    for (let i=0,j=0;i<count;++i,j+=6) {
      const a = data[j], b = data[j+1], c = data[j+2];
      x[i] = (a*sx+c*sz)*scale + size/2;
      y[i] = ((a*sz-c*sx)*dy + b*r)*scale + size/2;
      z[i] = (a*dx + b*dy + c*dz)*scale;
    }
    depth.fill(-size);
    for (let j=0;j<nIdx;j+=3) {
      const a=indices[j], b=indices[j+1], c=indices[j+2], ax=x[a], ay=y[a], az=z[a];
      const bx=x[b]-ax, by=y[b]-ay, cx=x[c]-ax, cy=y[c]-ay;
      const det=bx*cy-by*cx;
      if (Math.abs(det)<1e-6) continue;
      const l=Math.max(0,Math.ceil(Math.min(ax,x[b],x[c]))), u=Math.min(size-1,Math.floor(Math.max(ax,x[b],x[c])));
      const lo=Math.max(0,Math.ceil(Math.min(ay,y[b],y[c]))), hi=Math.min(size-1,Math.floor(Math.max(ay,y[b],y[c])));
      if (l>u || lo>hi) continue;
      const du=cy/det, dv=-by/det, zb=z[b]-az, zc=z[c]-az;
      for (let row=lo;row<=hi;++row) {
        let p=(l-ax)*du-(row-ay)*cx/det, q=(l-ax)*dv+(row-ay)*bx/det;
        for (let col=l,o=row*size+l;col<=u;++col,++o,p+=du,q+=dv) {
          if(p<0 || q<0 || p+q>1) continue;
          const d=az+zb*p+zc*q;
          if (d>depth[o]) depth[o]=d;
        }
      }
    }
    for (let i=0,m=0,n=3;i<count;++i,m+=4,n+=6) {
      const w = dx*data[n]+dy*data[n+1]+dz*data[n+2];
      if (w<=0) continue;
      weight[i]+=w;
      const diff = depth[Math.round(y[i])*size+Math.round(x[i])] - z[i];
      // Slope bias keeps a grazing ray from occluding its own triangle.
      if (!(diff*w>.72)) continue;
      const f = w/(1+diff*(body ? .012 : .005));
      moment[m]+=f; moment[m+1]+=f*dx; moment[m+2]+=f*dy; moment[m+3]+=f*dz;
    }
  }
  for (let i=0;i<count;++i) {
    for(let j=0;j<4;++j) moment[i*4+j] /= Math.max(1, weight[i]);
  }
  // Area-independent one-ring filtering removes sampling noise, without
  // smearing over disconnected eyelids, eyeballs, lips or mouth surfaces.
  const avg = new Float32Array(moment.length);
  weight.fill(0);
  for (let i=0;i<nIdx;i+=3) {
    for (let k=0;k<3;++k) {
      const a=indices[i+k], b=indices[i+(k+1)%3], c=indices[i+(k+2)%3];
      weight[a]+=2;
      for(let j=0;j<4;++j) avg[4*a+j]+=moment[4*b+j]+moment[4*c+j];
    }
  }
  for(let i=0;i<count;++i) {
    if (!weight[i]) continue;
    for(let j=4*i;j<4*i+4;++j) moment[j]=.34*moment[j]+.66*avg[j]/weight[i];
  }
  if(smoothEars)joinEarLight(items,body,moment);
  for(const {mesh,start} of items) {
    const geo=mesh.geometry, n=geo.attributes.position.count;
    geo.setAttribute('ambientField', new T.BufferAttribute(moment.slice(4*start,4*(start+n)),4));
  }
  return moment;
}

// The high-resolution ear tiles duplicate vertices at their UV boundary.
// Join the illumination samples across that cut, without changing the mesh,
// the photographs, or unrelated creases such as lips and eyelids.
export function joinEarLight(items,body,moment) {
  const item=items[0];
  if(!item)return;
  const g=item.mesh.geometry, {position,normal,uv}=g.attributes;
  const height=item.original?.map?.image?.height;
  const row=body?2304:2048;
  if(!uv||!normal||!g.index||!height||height<row+1024)return;
  const byPosition=new Map(),keys=[];
  const key=i=>[position.getX(i),position.getY(i),position.getZ(i)].join(',');
  const indexes=g.index.array;
  for(const i of new Set(indexes)){
    if(uv.getY(i)*height<row)continue;
    byPosition.set(key(i),i);
  }
  if(!byPosition.size)return;
  for(const i of new Set(indexes)){
    if(uv.getY(i)*height>=row)continue;
    const j=byPosition.get(key(i));
    if(j===undefined)continue;
    if(normal.getX(i)*normal.getX(j)+normal.getY(i)*normal.getY(j)+normal.getZ(i)*normal.getZ(j)<.99)continue;
    keys.push([i,j]);
  }
  for(const [i,j] of keys){
    const a=4*(item.start+i),b=4*(item.start+j);
    for(let k=0;k<4;k++)moment[a+k]=moment[b+k]=(moment[a+k]+moment[b+k])*.5;
  }
}
