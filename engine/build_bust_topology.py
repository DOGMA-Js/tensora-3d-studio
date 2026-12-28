"""One-off build; requires triangle. Does not modify GNM source."""
from pathlib import Path
import hashlib,sys
import numpy as np
import triangle
from scipy.spatial import cKDTree
from runtime import BODY

def edges(f):
 e=np.column_stack((f.ravel(),np.roll(f,-1,axis=1).ravel()))
 a,n=np.unique(np.sort(e,axis=1),axis=0,return_counts=True)
 return a[n==1]
def signed(p):
 a,b,c=p.transpose(1,0,2)
 return (b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
def build(path):
 r=np.load(BODY);t=r['template_vertex_positions'];x,y,z=t.T;N=len(t)
 tri=r['triangles'].astype(int);qs=r['quads'].astype(int);uv=r['quad_uvs'];mirror=r['mirror_indices'].astype(int)
 assert N==37105 and np.array_equal(np.vstack([qs[:,:3],qs[:,[2,3,0]]]),tri)
 joint=r['joint_names'].tolist()
 def pair(key):return r['skinning_weights'][[joint.index(a+'_'+key) for a in ('left','right')]].sum(0)
 arm=pair('arm');sh=pair('shoulder')
 cm=uv.mean(1)*1000;u=abs(cm[:,0]-250);v=cm[:,1]
 width=np.interp(v,[278,300,325,339,353,365,380,390,404],[89,101,102,91,82,77,65,54,43])
 use=(y[qs].max(1)<1.39)&(y[qs].min(1)>1.11)&(u<width)&(v>282)&(v<401)&(z[qs].min(1)>.020)&(arm[qs].max(1)<.02)&(sh[qs].max(1)<.48)
 index={tuple(sorted(q)):i for i,q in enumerate(qs)}
 pairs=np.array([index[tuple(sorted(q))] for q in mirror[qs[use]]])
 use=use & np.isin(np.arange(len(qs)),pairs)
 cut=np.flatnonzero(np.tile(use,2));bound=edges(qs[use]);outer,counts=np.unique(bound,return_counts=True)
 print('boundary',len(outer),np.unique(counts,return_counts=True))
 assert np.all(counts==2)
 old=np.setdiff1d(np.unique(qs[use]),outer)
 S=np.full((N,2),np.nan);S[qs[use]]=uv[use].astype(float)*1000-[250,0]
 assert np.max(abs(S[qs[use]]-(uv[use].astype(float)*1000-[250,0])))<1e-6
 S=(S+S[mirror]*[-1,1])/2
 mid=outer[mirror[outer]==outer];print('mid',mid,S[mid]);assert len(mid)==2
 rb=bound[(S[bound,0]>=0).all(axis=1)]
 bidx=np.unique(rb);rl=len(bidx)
 # Ring quads. Every spoke has an identical mirrored partner. Dense lower arcs encode IMF.
 n=64
 a=np.arange(n)*np.pi*2/n
 center=[38.,339.]
 radii=np.r_[np.linspace(.075,.80,19),np.linspace(.836,1.,7)]
 outline=np.c_[33.8*np.cos(a),np.sin(a)*np.where(np.sin(a)>0,36.,38.)]
 rings=np.array([center+radius*outline for radius in radii])
 seam=np.c_[np.zeros(39),np.linspace(S[mid,1].min(),S[mid,1].max(),41)[1:-1]]
 midlo,midhi=mid[np.argsort(S[mid,1])]
 # Stay within the unchanged original rim. Three complete cuffs below the
 # IMF, with two more open rows over the lateral and superior arc.
 # Measure both sides against complete boundary segments, not nearest vertices.
 from scipy.ndimage import gaussian_filter1d
 ar=S[bound];u0=ar[:,0];ev=ar[:,1]-u0
 def clearance(q):
  delta=q[:,None]-u0
  along=np.clip((delta*ev).sum(2)/(ev*ev).sum(1),0.,1.)
  return np.linalg.norm(delta-along[:,:,None]*ev,axis=2).min(1)
 normal=outline/np.linalg.norm(outline,axis=1)[:,None]
 clearance0=np.minimum(clearance(rings[-1]),rings[-1,:,0])
 width=np.minimum(gaussian_filter1d(clearance0,1.7,mode='wrap'),clearance0)
 cols=np.arange(-5,26)%n
 # Preserve the narrow central cleft and keep at least a strip of transition mesh.
 step=np.minimum(2.25, np.maximum(.52,(width-3.)*.145))
 step=np.minimum(step,clearance0*.185)
 step=np.minimum(step,gaussian_filter1d(step,1.7,mode='wrap')+.05)
 rings=np.vstack([rings,rings[-1]+np.arange(1,4)[:,None,None]*normal*step[:,None]])
 arcs=rings[-1,cols]+np.arange(1,3)[:,None,None]*normal[cols]*step[cols,None]
 Q=np.vstack([rings.reshape(-1,2),arcs.reshape(-1,2),center])
 ri=np.arange(len(rings)*n).reshape(-1,n)
 ai=ri.size+np.arange(arcs.shape[0]*len(cols)).reshape(2,-1)
 base_arc=ri[-1,cols]
 contour=np.r_[base_arc[0],ai[0,0],ai[1],ai[0,-1],base_arc[-1],ri[-1,26:n-5]]
 assert np.min(clearance(Q[contour]))>1.1
 # The inner arcs form two rails. Join their complete medial spans to
 # a shared meridian with quad strips. Only the surrounding collar is
 # triangulated. Keep the V2 cuff and all outer native vertices intact.
 rail=np.r_[ri[-1,44:24:-1],ai[0,-1],ai[1,-1:23:-1]]
 full_rim=np.r_[ri[-1,44:n-5],base_arc[0],ai[0,0],ai[1,:25]]
 assert full_rim[0]==rail[0] and full_rim[-1]==rail[-1]
 # Even out spacing where the two superior cuff rows terminate. Do not
 # carry the little zig-zag of their former triangle end caps into the rails.
 control=Q[rail].copy()
 grade=gaussian_filter1d(control,1.45,axis=0,mode='nearest')
 Q[rail[17:24]]+=np.array([.2,.55,.93,1.,1.,.80,.35])[:,None]*(grade-control)[17:24]
 B=Q[rail];h=len(B)
 assert (np.diff(B[:,1])>0).all()
 # Give the narrower span between the two upper arc tips enough height.
 Y=B[:,1].copy()
 Y[18:23]=np.linspace(Y[18],Y[22],5)
 Y=.38*B[:,1]+.62*Y
 fractions=np.array([0.,.19,.41,.68,1.])
 nodes=B[:,None,:]*np.array([fractions,np.ones_like(fractions)]).T[None,:,:]
 nodes[:,:,1]+=(Y-B[:,1])[:,None]*(1-fractions[None,:])
 start=len(Q)
 Q=np.vstack([Q,nodes[:,:-1].reshape(-1,2)])
 strips=np.column_stack((np.arange(start,len(Q)).reshape(h,-1),rail))
 # The remaining transition strip is a simple polygon. Do not insert
 # Steiner points on either the body rim or the structured quad border.
 p0=S[midlo,1];p1=S[midhi,1]
 lower=np.c_[np.zeros(5),np.linspace(p0,Y[0],7)[1:-1]]
 upper=np.c_[np.zeros(4),np.linspace(Y[-1],p1,6)[1:-1]]
 perimeter=np.r_[strips[0,:-1],full_rim,strips[-1,-2::-1]]
 bridge=np.vstack([S[bidx],lower,Q[perimeter],upper])
 seam_path=np.r_[np.searchsorted(bidx,midlo),np.arange(rl,len(bridge)),np.searchsorted(bidx,midhi)]
 segs=np.vstack([np.searchsorted(bidx,rb),np.c_[seam_path[:-1],seam_path[1:]]])
 res=triangle.triangulate(dict(vertices=bridge,segments=segs),'pYYQq21a10')
 assert np.allclose(res['vertices'][:len(bridge)],bridge)
 interior=np.setdiff1d(np.arange(len(Q)),perimeter)
 P=np.vstack([res['vertices'],Q[interior]])
 ptr=np.empty(len(Q),int);ptr[perimeter]=rl+len(lower)+np.arange(len(perimeter));ptr[interior]=len(res['vertices'])+np.arange(len(interior))
 ids=ptr[ri];extra=ptr[ai];bars=ptr[strips]
 sep=np.r_[np.searchsorted(bidx,midlo),rl+np.arange(len(lower)),bars[:,0],len(bridge)-len(upper)+np.arange(len(upper)),np.searchsorted(bidx,midhi)]
 assert np.all(np.diff(P[sep,1])>0)
 f=res['triangles'].astype(int)
 grid=np.stack([ids[:-1],ids[1:],np.roll(ids[1:],-1,axis=1),np.roll(ids[:-1],-1,axis=1)],axis=-1).reshape(-1,4)
 ext=np.vstack([ptr[base_arc],extra])
 grid=np.vstack([grid,np.stack([ext[:-1,:-1],ext[1:,:-1],ext[1:,1:],ext[:-1,1:]],axis=-1).reshape(-1,4)])
 stripq=np.stack([bars[:-1,:-1],bars[:-1,1:],bars[1:,1:],bars[1:,:-1]],axis=-1).reshape(-1,4)
 grid=np.vstack([grid,stripq])
 f=np.vstack([f,grid[:,:3],grid[:,[2,3,0]],np.c_[np.full(n,ptr[start-1]),ids[0],np.roll(ids[0],-1)]])
 assert (signed(P[f])>0).all()
 # Reuse all released indices so original outside indices never move.
 left=np.flatnonzero((P[:,0]>1.e-6)&(np.arange(len(P))>=rl))
 count=len(P)-rl+len(left)
 new=np.r_[old,np.arange(N,N+count-len(old))]
 pos=np.r_[bidx,new[:len(P)-rl]];neg=pos.copy();neg[:rl]=mirror[bidx];neg[left]=new[len(P)-rl:]
 xy=np.vstack([P[rl:],P[left]*[-1,1]])
 patch=np.vstack([pos[f],neg[f[:,::-1]]])
 assert np.array_equal(edges(patch),bound)
 full=np.vstack([tri[np.tile(~use,2)],patch])
 assert np.array_equal(edges(tri),edges(full))
 # Exact barycentrics in the original UV charts, not nearest-vertex assignment.
 chart=r['triangle_uvs'][cut].astype(float)*1000-[250,0]
 a,b,c=chart.transpose(1,0,2)
 basis=np.linalg.inv(np.stack((b-a,c-a),axis=-1))
 def sample(pts):
  v=np.einsum('nij,knj->kni',basis,pts[:,None]-a)
  weights=np.dstack([1-v.sum(2),v]);k=weights.min(2).argmax(1)
  return np.c_[k,weights[np.arange(len(k)),k]]
 mapped=np.vstack([sample(xy[i:i+64]) for i in range(0,len(xy),64)])
 print('map min',mapped[:,1:].min(),'new',count,'released',len(old),'total',full.max()+1)
 assert mapped[:,1:].min()>-1e-6
 mapped[:,0]=cut[mapped[:,0].astype(int)]
 native=tri[mapped[:,0].astype(int)]
 vw=np.maximum(mapped[:,1:],0);vw/=vw.sum(1,keepdims=True)
 atlas=np.zeros((full.max()+1,2));atlas[qs[use]]=uv[use];atlas[new]=(xy+[250,0])/1000
 areas=signed(atlas[patch]);print('uv',areas.min(),'area delta',areas.sum()-signed(r['triangle_uvs'][cut].astype(float)).sum())
 assert areas.min()>0
 # Reconstruct a neutral symmetric interior once, keeping the asymmetric original rim exact.
 neutral=np.empty((len(atlas),3),dtype='<f4')
 neutral[:N]=t
 rest=np.einsum('ij,ijk->ik',vw,t[native])
 distance,opposite=cKDTree(xy).query(xy*[-1,1])
 assert np.max(distance)<1.e-7 and np.all(opposite[opposite]==np.arange(len(new)))
 neutral[new]=.5*(rest+rest[opposite]*[-1,1,1])
 assert np.array_equal(neutral[outer],t[outer])
 assert np.max(abs(neutral[new]-neutral[new[opposite]]*[-1,1,1]))==0
 # Coarse V3-to-V4 chart transfer. Reuse every coincident sample exactly.
 with np.load(path.with_name('bust_anchor.npz')) as ref:
  assert np.array_equal(outer,ref['boundary']) and np.array_equal(old,ref['old'])
  old_f=ref['patch'];old_atlas=ref['atlas']
  C=old_atlas[old_f]
  a,b,c=C.transpose(1,0,2)
  basis=np.linalg.inv(np.stack((b-a,c-a),axis=-1))
  unique0=np.unique(old_f)
  dist,near=cKDTree(old_atlas[unique0]).query(atlas[new])
  src=np.repeat(unique0[near,None],3,axis=1)
  coeff=np.zeros((len(src),3));coeff[:,0]=1.
  diff=np.flatnonzero(dist>1e-10)
  for chunk in range(0,len(diff),32):
   ii=diff[chunk:chunk+32];arr=sample(atlas[new[ii]])
   src[ii]=old_f[arr[:,0].astype(int)];coeff[ii]=arr[:,1:]
  assert coeff.min()>-1.e-6
  coeff=np.maximum(coeff,0);coeff/=coeff.sum(1)[:,None]
  assert np.max(abs(np.einsum('ij,ijk->ik',coeff,old_atlas[src])-atlas[new]))<1e-8
 np.savez_compressed(path,bridge=np.column_stack([neg[bars[:,1:][:,::-1]],pos[bars]]),transfer=src,blend=coeff,template=neutral,opposite=new[opposite],version=3,source=hashlib.sha256(BODY.read_bytes()).hexdigest(),original=N,
  outside=np.flatnonzero(~np.isin(np.arange(N),old)),boundary=outer,old=old,cut=cut,
  ids=new,origin=mapped[:,0].astype(np.int32),uvw=vw,atlas=atlas,original_ids=native,
  patch=patch,tri=full,rings=np.stack([neg[ids],pos[ids]]),quads=np.vstack([pos[grid],neg[grid[:,::-1]]]),
  arc_ids=np.stack([neg[extra],pos[extra]]),arc_columns=cols,buffer_steps=step,core_rings=26,
  midline=pos[sep],centers=[neg[ptr[start-1]],pos[ptr[start-1]]],radii=radii,imf=np.stack([neg[ids[21,32:]],pos[ids[21,32:]]]))
if __name__=='__main__':build(Path(__file__).with_name('bust_topology.npz'))
