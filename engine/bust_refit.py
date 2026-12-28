"""Refit the visible envelopes without changing V3's two apices.
All operations use the fixed GNM camera frame (1000 units per stature).
"""
import numpy as np
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d
if __package__:
 from . import bust_topology as bt
else:
 import bust_topology as bt

def transfer(m,previous):
 p=np.empty((len(m['atlas']),3))
 p[m['outside']]=previous[m['outside']]
 p[m['ids']]=np.einsum('ij,ijk->ik',m['blend'],previous[m['transfer']])
 return p

def valley(m,p,q):
 # Smooth the longitudinal trace, keeping a narrow rounded fillet at its bottom.
 # Remove small transverse ridges by using distance to the same local meridian.
 from scipy.interpolate import PchipInterpolator
 grid=m['bridge'];root=grid[:,grid.shape[1]//2]
 ids=m['ids'];u=m['atlas'][ids]*1000
 c=PchipInterpolator(m['atlas'][root,1]*1000,p[root],axis=0)
 v=np.clip(u[:,1],*c.x[[0,-1]])
 center=c(v)
 x=p[ids,0]-center[:,0];y=p[ids,1]
 margin=bt.smooth((v-c.x[0])/14)*bt.smooth((c.x[-1]-v)/15)
 active=margin*bt.smooth((y-q[3])/(.88*(q[1]-q[3])))*bt.smooth((q[2]+2-y)/19)
 width=q[0]*.27
 dist=np.sqrt(x*x+(.032*q[0])**2)
 # Shallow raised lips framing the groove, no crease projected from a shadow.
 shape=np.exp(-.5*(dist/width)**2)-1.68*np.exp(-.5*(dist/(width*.40))**2)
 p=p.copy()
 p[ids,2]+=active*shape*(q[5]*.042)*bt.smooth((24-abs(u[:,0]-250))/9)
 line=p[grid,2];fl=gaussian_filter1d(line,1.12,axis=0,mode="nearest")
 blend=(np.sin(np.linspace(0,np.pi,len(line)))**2)[:,None]*np.array([0,.3,.54,.72,.85,.72,.54,.3,0])
 p[grid,2]=line+(fl-line)*blend
 return p

def envelope(p,edges,observation,axis):
 cam,ph,sign,yy,uu,slot=observation
 uv=cam.project(p)
 z=(p-cam.anchor)@cam.R[2]
 denom=np.clip(1-cam.inv_dist*z,.35,2.5)
 jac=(cam.scale*cam.R[:2,axis]+(uv-cam.offset)*(cam.inv_dist*cam.R[2,axis]))/denom[:,None]
 a,b=edges.T
 lo=np.minimum(uv[a,1],uv[b,1]);hi=np.maximum(uv[a,1],uv[b,1])
 for y,goal in zip(yy,uu):
  mask=(lo<=y)&(hi>y)
  if not mask.any():continue
  ab=edges[mask];start,end=uv[ab].transpose(1,0,2)
  h=end-start;frac=(y-start[:,1])/h[:,1]
  vals=sign*(start[:,0]+h[:,0]*frac-ph['cx'])/ph['step']
  j=np.argmax(vals);er=goal-vals[j]
  if abs(er)>22:continue
  slope=h[j,0]/h[j,1]
  if abs(slope)>3:continue
  u,v=ab[j];t=frac[j]
  grad=sign*(jac[[u,v],0]-slope*jac[[u,v],1])/ph['step']
  yield u,v,(1-t)*grad[0],t*grad[1],er

def adjust(m,source,q,obs):
 p=source.copy()
 ids=m['ids'];uv=m['atlas'][ids]*1000
 margin=cKDTree(m['atlas'][m['boundary']]*1000).query(uv)[0]
 body=p[ids];cx=np.median(p[m['midline'],0])
 side=np.where(body[:,0]<cx,-1.,1.)
 x=np.abs(body[:,0]-cx)
 y=body[:,1]
 tops=[ids[np.argmax(np.where(side==s,body[:,2],-np.inf))] for s in [-1,1]]
 ref=body.copy()
 dist=np.minimum.reduce([np.linalg.norm(body[:,:2]-p[i,:2],axis=1) for i in tops])
 dzmax=p[np.asarray(tops)[(side>0).astype(int)],2]-body[:,2]
 # Compact support locks each extremum as well as the lower fold and the rib boundary.
 active=bt.smooth(margin/19.)*bt.smooth((abs(uv[:,0]-250)-15)/17)*bt.smooth((dist-3)/18)
 active*=bt.smooth((q[2]-y+3)/16.)*bt.smooth((y-q[3]-4)/23.)
 active*=bt.smooth((uv[:,1]-294)/20.)
 outer=bt.smooth((x/q[0]-.76)/.74)
 shoulder=bt.smooth((x/q[0]-.84)/.64)
 mid=bt.smooth((1.78-x/q[0])/.47)
 f=m['patch'];edges=np.unique(np.sort(f[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
 # Local radial fields. Only frontal observations own width; side profiles
 # constrain depth; obliques can only ease the lateral arc, never slide the pole.
 for axis,slots,gate,limit,pen in [(0,(0,),outer,5.5,4.),(2,(2,6),mid,4.,3.),(2,(1,7),shoulder,6.,2.5)]:
  basis=np.column_stack([active*gate*(side==s)*np.exp(-.5*((y-q[1]-off)/21.)**2)*np.exp(-.5*((x/q[0]-lat)/.48)**2)
                         for s in (-1,1) for off in np.arange(-48,56,14) for lat in (1.,1.65)])
  B=np.zeros((len(p),basis.shape[1]));B[ids]=basis
  start=p[ids,axis].copy();w=np.zeros(basis.shape[1])
  for _ in range(5):
   rows=[];targets=[]
   for ob in obs:
    if ob[-1] not in slots:continue
    for i,j,di,dj,err in envelope(p,edges,ob,axis):
     row=di*B[i]+dj*B[j]
     if abs(row).max()<.015:continue
     rows.append(row);targets.append(err)
   if not rows:break
   A=np.stack(rows);t=np.asarray(targets)
   update=np.linalg.solve(A.T@A+pen*np.eye(len(w)),A.T@t-pen*w)
   w+=.70*update
   change=limit*np.tanh((basis@w)/limit)
   if axis==2:
    room=np.maximum(0.,ref[:,2]+.7*dzmax-start)
    change=np.where(change>0,room*np.tanh(change/np.maximum(.001,room)),change)
   p[ids,axis]=start+change
 p=valley(m,distribute(m,source,p,ids,dist,q,ref,side,tops,edges,obs),q)
 p=symmetry(m,p,source,q,ids,side,tops)
 # The original template assigns all fixed, unmodified vertices by index.
 if not np.array_equal(p[tops],source[tops]):raise ValueError('anchor drift')
 for k,s in enumerate([-1,1]):
  if ids[np.argmax(np.where(side==s,p[ids,2],-np.inf))]!=tops[k]:raise ValueError('new pole')
 return p

def distribute(m,source,trial,ids,dist,q,ref,side,tops,edges,obs):
 # Smooth the silhouette residual on a common UV chart. Curvature energy
 # prevents a silhouette marker from being embossed on a single triangle.
 from scipy.sparse import diags,coo_matrix
 from scipy.sparse.linalg import spsolve
 U=m['atlas']*1000;f=m['patch'];n=len(source)
 a,b,c=U[f].transpose(1,0,2);fa,fb,fc=f.T
 area2=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
 weights=[];indices=[]
 for _ in range(3):
  weights.append(((b-a)*(c-a)).sum(1)/area2*.5)
  indices.append(np.stack([fb,fc]));a,b,c=b,c,a;fa,fb,fc=fb,fc,fa
 K=coo_matrix((np.hstack(weights),tuple(np.hstack(indices))),shape=(n,n)).tocsr();K=K+K.T
 mass=np.bincount(f.ravel(),np.repeat(area2/6,3),minlength=n)
 L=diags(1/np.sqrt(np.maximum(mass[ids],1e-6)))@(diags(K.sum(1).A1)-K)[ids]
 stern=np.abs(U[ids,0]-250)
 near=(1-bt.smooth((dist-7.)/13.))+(1-bt.smooth((stern-6)/13))
 imf=np.isin(ids,m['imf'][:,:22].ravel())
 pin=.00057*mass[ids]
 h=L.T@L
 p=source.copy()
 V=trial-source
 keep=(dist<7.)|(stern<9.)|imf
 # No residual at the weld, the central line, the preserved lower roll or the front anchors.
 free=ids[~keep]
 rhs=pin[~keep,None]*V[free]
 matrix=h[free][:,free]+diags(pin[~keep])
 offset=spsolve(matrix.tocsc(),rhs)
 p[free]+=offset
 # Residual-only refinement on the actual silhouette. The X coordinate is
 # immutable here, and the Z derivative vanishes around the frontal poles.
 movable=ids[(dist>10)&(stern>13)&(~imf)&(np.abs(source[ids,1]-q[1])<1.2*q[0])]
 lookup=np.full(n,-1,int);lookup[movable]=np.arange(len(movable))
 hard=.35+.65*bt.smooth(cKDTree(U[m['boundary']]).query(U[movable])[0]/21)
 dmat=1.6*h[movable][:,movable]+diags(.00013*mass[movable]/hard)
 for _ in range(3):
  rows=[];rhs=[]
  for ob in obs:
   if ob[-1] not in (1,7,2,6):continue
   for i,j,di,dj,err in envelope(p,edges,ob,2):
    # Keep the sagittal anchors and exclude the outer rim from point dragging.
    if lookup[i]<0 and lookup[j]<0:continue
    if ob[-1] in (1,7) and abs(p[i,0]-np.median(source[m['midline'],0]))<q[0]*1.16:continue
    rows.append((lookup[i],lookup[j],di,dj))
    rhs.append(np.clip(err,-4.5,4.5))
  if not rows:break
  r=np.array(rows);columns=r[:,:2].astype(int).ravel()
  valid=columns>=0
  A=coo_matrix((r[:,2:].ravel()[valid],(np.repeat(np.arange(len(r)),2)[valid],columns[valid])),shape=(len(r),len(movable))).tocsr()
  stiffness=.070
  dz=spsolve((dmat+stiffness*A.T@A).tocsc(),stiffness*(A.T@rhs))
  corr=np.zeros(n);corr[movable]=2.6*np.tanh(dz/2.6)
  p[ids,2]+=corr[ids]*bt.smooth((dist-10)/21)*bt.smooth((stern-13)/17)
  # Filter the combined update, including the old gradient, before committing.
 keep_ids=np.r_[ids[keep],m["boundary"]]
 pp=source.copy()
 w2=mass[free]*.0014
 pp[free,2]=spsolve((h[free][:,free]+diags(w2)).tocsc(),
                     w2*p[free,2]-h[free][:,keep_ids]@p[keep_ids,2])
 pp[:,2]=bt.fair_cuff(m,pp)[:,2]
 # Reduce the outward step above the fold without translating the protected peak.
 p[:,2]=pp[:,2]
 p[ids]=source[ids]+(p[ids]-source[ids])*bt.smooth((dist[:,None]-6)/13)
 maxz=source[np.asarray(tops)[(side>0).astype(int)],2]
 headroom=np.maximum(0,maxz-ref[:,2])
 p[ids,2]=np.minimum(p[ids,2],ref[:,2]+.64*headroom)
 return p

def symmetry(m,p,source,q,ids,side,tops):
 # Couple the homologous samples, but do not overwrite photographed
 # differences at the poles, the central groove or the native attachment.
 other=m['opposite'];mirror=np.array([-1.,1.,1.])
 uv=m['atlas'][ids]*1000
 e=cKDTree(m['atlas'][m['boundary']]*1000).query(uv)[0]
 unit=bt.smooth(e/18.)*bt.smooth((np.abs(uv[:,0]-250)-7)/19)
 anchors=np.minimum.reduce([np.linalg.norm(source[ids,:2]-source[j,:2],axis=1) for j in tops])
 unit*=bt.smooth((anchors-4)/16)
 pair=np.full(len(p),0.)
 pair[ids]=unit
 unit=np.minimum(pair[ids],pair[other])
 diff=(p[other]*mirror-p[ids])*.5
 # Normalize paired motion around a fixed plane, preserving vertical asymmetry.
 diff[:,1]=0.
 # Find the weakest pairing that meets the original 3D and depth symmetry
 # budgets on all homologous rings. The fit remains free to adjust their mean.
 ring=m['rings'];a,b=source[ring]
 measure=lambda delta: np.array([np.mean(np.linalg.norm(delta,axis=-1)),np.mean(abs(delta[...,2]))])
 budget=measure(a*mirror-b)*.99
 shift=np.zeros_like(p)
 p[ids,0]+=.34*diff[:,0]*unit
 taper=bt.smooth((np.abs(uv[:,0]-250)-47)/25.)
 shift[ids]=diff*unit[:,None]*np.array([0.,0.,1.])
 factor=np.ones(len(p));factor[ids]=1.+1.2*taper
 lo,hi=0.,1.
 for _ in range(14):
  scale=(lo+hi)/2
  a,b=p[ring]+(scale**factor[ring])[:,:, :,None]*shift[ring]
  if np.all(measure(a*mirror-b)<=budget):hi=scale
  else:lo=scale
 p[ids]+=(hi**factor[ids])[:,None]*shift[ids]
 maxz=source[np.asarray(tops)[(side>0).astype(int)],2]
 p[ids,2]=np.minimum(p[ids,2],source[ids,2]+.80*np.maximum(0,maxz-source[ids,2]))
 a,b=p[ring]
 if np.any(measure(a*mirror-b)>budget/.99+1.e-6):raise ValueError("symmetry outside source range")
 return p
