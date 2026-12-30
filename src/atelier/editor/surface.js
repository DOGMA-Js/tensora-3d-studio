/* V9 millimetre-space collision field. One thread-local workspace is unnecessary:
 * sampling and projecting a hair segment use no temporary arrays or objects.
 * Signed distances are clamped outside the near-surface band. */
let grid, sx, sy, sz, stride, x0, y0, z0
export function initSurface(bytes) {
  const header = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  sx = header.getUint16(0, true)
  sy = header.getUint16(2, true)
  sz = header.getUint16(4, true)
  x0 = header.getInt16(6, true)
  y0 = header.getInt16(8, true)
  z0 = header.getInt16(10, true)
  stride = sx * sy
  if (!stride || !sz || stride * sz > 16000000) throw new Error('Invalid V9 field')
  grid = new Int8Array(stride * sz)
  let j = 0
  for (let i = 12; i < bytes.length;) {
    const v = (bytes[i++] << 24) >> 24
    if (v === 127 || v === -127) {
      const count = header.getUint16(i, true)
      i += 2
      grid.fill(v, j, j + count)
      j += count
    } else grid[j++] = v
  }
  if (j !== grid.length) throw new Error('Corrupt V9 field')
  // The open scan has no underside. Nearest-face signs can switch on
  // empty voxels below that edge. These support planes bound every
  // vertex, hence every triangle of the reference model. A positive
  // distance outside any plane is a lower bound on actual clearance.
  for(let z=0;z<sz;z++)for(let y=0;y<sy && y0+2*y<180;y++){
   const Y=y0+2*y,Z=z0+2*z,i=sx*y+stride*z
   for(let x=0;x<sx;x++){
    if(grid[i+x]>=127)continue
    const X=Math.abs(x0+2*x)
    const low=Math.max(65.55-Y,(Z-.75*Y-36)/1.25,(-Z-.10*Y-82.74)/1.006,
      (.68*X-.42*Y+Z-86.15)/1.29,(.55*X-.32*Y-Z-100.15)/1.19,
      (X-.55*Y-54.55)/1.15,(X-.1*Y+.53*Z-113.50)/1.14,
      (X-.66*Z-153.71)/1.2,(X-1.35*Y+.18*Z+18.73)/1.7)
    if(low>0)grid[i+x]=Math.max(grid[i+x],Math.min(127,Math.floor(10*low)))
   }
  }
}
// Narrow band +/-12.7 mm. Outside the volume is clear.
export function clearance(x, y, z) {
  if (!grid) return 12.7
  x = (x - x0) * .5
  y = (y - y0) * .5
  z = (z - z0) * .5
  if (x < 0 || x >= sx - 1 || y < 0 || y >= sy - 1 || z < 0 || z >= sz - 1) return 12.7
  const u = x | 0, v = y | 0, w = z | 0
  const i = u + sx * v + stride * w, k = i + stride
  x -= u
  y -= v
  z -= w
  const rx = 1 - x, ry = 1 - y
  return .1 * (
    (1-z) * (ry * (rx * grid[i] + x * grid[i+1]) +
               y * (rx * grid[i+sx] + x * grid[i+sx+1])) +
        z * (ry * (rx * grid[k] + x * grid[k+1]) +
               y * (rx * grid[k+sx] + x * grid[k+sx+1])))
}
// For unresolved sharp folds (especially the ear helix), search neighbouring
// directions on the same sphere. This is only used on the exceptional path.
const fan = new Float64Array(64 * 3)
for (let i=0; i<64; ++i) {
  const z=(i+.5)/32 - 1, h=Math.sqrt(1-z*z), angle=i*2.399963229728653
  fan[i*3]=h*Math.cos(angle)
  fan[i*3+1]=h*Math.sin(angle)
  fan[i*3+2]=z
}
// Follow-the-leader. Resolve contacts on the sphere of allowed positions,
// never by pushing the endpoint away from its parent and elongating the bond.
export function solveStep(points, i, len) {
  const x = points[i-3], y = points[i-2], z = points[i-1]
  let a = points[i] - x, b = points[i+1] - y, c = points[i+2] - z
  const r = Math.sqrt(a*a + b*b + c*c)
  if (r > 1e-10) {
    const k = len / r
    a *= k
    b *= k
    c *= k
  } else {
    a = 0
    b = -len
    c = 0
  }
  const gap = 1.35
  let end = clearance(x + a, y + b, z + c)
  const ear = Math.abs(x) > 54 && Math.abs(x) < 108 && z > -19 && z < 53 && y > 226 && y < 325
  const rim = ear || (Math.abs(x)>82 && y>59 && y<175)
  if ((rim || end < gap + .55*len) && len > 1e-10) {
    for (let iter = 0; iter < 4; ++iter) {
      let t = 1, d = end
      if (end >= gap - .005) {
        if (end >= gap + .55*len) break
        t = .5
        d = clearance(x + a*t, y + b*t, z + c*t)
        if (d >= gap - .18) break
      }
      const u = x + a*t, v = y + b*t, w = z + c*t
      let nx = clearance(u+1,v,w) - clearance(u-1,v,w)
      let ny = clearance(u,v+1,w) - clearance(u,v-1,w)
      let nz = clearance(u,v,w+1) - clearance(u,v,w-1)
      const g = Math.sqrt(nx*nx + ny*ny + nz*nz)
      if (g < .01) break
      nx /= g
      ny /= g
      nz /= g
      const dot = a*nx + b*ny + c*nz
      const normal = Math.min(len, dot + (gap + .09 - d)/t)
      // Take the closest feasible direction on the normal-plane circle.
      a -= dot*nx
      b -= dot*ny
      c -= dot*nz
      let tt = a*a + b*b + c*c
      if (tt < 1e-14) {
        // Deterministic tangent when the target lies exactly on the normal.
        if (Math.abs(ny) < .95) { a = nx*ny; b = ny*ny - 1; c = ny*nz }
        else { a = 1 - nx*nx; b = -nx*ny; c = -nx*nz }
        tt = a*a + b*b + c*c
      }
      const k = Math.sqrt(Math.max(0, len*len - normal*normal) / tt)
      a = normal*nx + k*a
      b = normal*ny + k*b
      c = normal*nz + k*c
      end = clearance(x + a, y + b, z + c)
    }
    let check = end < .94 || (end < 1 + len*.51 &&
        clearance(x + .5*a, y + .5*b, z + .5*c) < .85)
    // The edges behind ears and at the shoulder can be thinner than one segment. Endpoints
    // alone cannot detect a strand that has gone clean through the rim.
    const divisions = rim ? Math.ceil(len / 1.25) : 0
    if (rim && end < 1 + len) {
      for (let k=1; k<divisions && !check; ++k) {
        const t=k/divisions
        if (clearance(x+t*a,y+t*b,z+t*c) < .84) check=true
      }
    }
    if (check) {
      let best = -Infinity, sel = 0
      for (let h = 0; h < fan.length; h += 3) {
        const dx = fan[h]*len, dy = fan[h+1]*len, dz = fan[h+2]*len
        const e = clearance(x+dx,y+dy,z+dz)
        const m = clearance(x+.5*dx,y+.5*dy,z+.5*dz)
        const q = clearance(x+.25*dx,y+.25*dy,z+.25*dz)
        const f = clearance(x+.75*dx,y+.75*dy,z+.75*dz)
        let safety=Math.min(gap, e, m+.1, q+.2, f+.1)
        if (safety+.125 < best) continue
        for (let k=1; k<divisions; ++k) {
          const t=k/divisions
          safety=Math.min(safety,clearance(x+t*dx,y+t*dy,z+t*dz)+.1)
          if (safety+.125 < best) break
        }
        const score = safety +
           .125*(dx*a + dy*b + dz*c)/(len*len)
        if (score > best) { best = score; sel = h }
      }
      a = fan[sel]*len
      b = fan[sel+1]*len
      c = fan[sel+2]*len
    }
  }
  points[i] = x + a
  points[i+1] = y + b
  points[i+2] = z + c
}
