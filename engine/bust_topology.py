"""Local torso replacement. The native solve is immutable; arrays here are private to export."""
from pathlib import Path
import hashlib
import numpy as np
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
if __package__:
 from . import bust_target as target
 from .runtime import BODY
 from .upper_contours import regions, PARTS
else:
 import bust_target as target
 from runtime import BODY
 from upper_contours import regions, PARTS

def asset(anchor=False):
 with np.load(Path(__file__).with_name('bust_anchor.npz' if anchor else 'bust_topology.npz'),allow_pickle=False) as data:
  m=dict(data)
 if int(m['version'])!=(2 if anchor else 3):raise ValueError('Incorrect chest map version')
 if hashlib.sha256(BODY.read_bytes()).hexdigest()!=str(m['source']):raise ValueError('GNM version mismatch')
 return m

def inherit(m,a):
 a=np.asarray(a)
 p=np.empty((len(m['atlas']),)+a.shape[1:],dtype=a.dtype)
 p[m['outside']]=a[m['outside']]
 p[m['ids']]=np.einsum('ij,ij...->i...',m['uvw'],a[m['original_ids']])
 return p

def weights(m,w):
 p=inherit(m,w.T.astype(float))
 if np.min(p)<-1e-7 or not np.isfinite(p).all():raise ValueError('invalid weights')
 p=np.maximum(p,0)
 if p.sum(1).min()<=0:raise ValueError('unweighted vertex')
 return p/p.sum(1,keepdims=True)

def smooth(a):
 x=np.clip(a,0,1)
 return x*x*x*(10+x*(-15+6*x))

def orient(p,f):
 a,b,c=p[f].transpose(1,0,2)
 return np.cross(b-a,c-a)

def project(m,base,q):
 ids=m['ids'];xy=(m['atlas'][ids]-[.25,.339])*1000
 sign=np.where(xy[:,0]<0,-1.,1.)
 X=(abs(xy[:,0])-38)/33.8
 Y=-xy[:,1]/np.where(xy[:,1]>0,36,38)
 rad=np.hypot(X,Y);c=X/np.maximum(rad,1.e-8);s=Y/np.maximum(rad,1.e-8)
 margin=cKDTree(m['atlas'][m['boundary']]*1000).query(xy+[250,339])[0]
 # Map to the visible ellipsoid cap, with an upper extension toward the clavicle.
 mid=abs(xy[:,0]);p=base[ids].copy()
 h=smooth((mid+1)/25)*smooth((1.47-rad)/.95)*smooth(margin/22)
 center=base[m['centers'][(sign>0).astype(int)]]
 # Low-frequency redistribution of the apex relative to the chest wall.
 p[:,1]+=(q[1]-center[:,1]+sign*q[11])*h*.26
 p[:,0]+=(sign*(q[0]+q[8])+q[9]-center[:,0])*h*.36
 t=np.clip((p[:,1]-q[1]-sign*q[11])/np.where(p[:,1]<q[1]+sign*q[11],q[1]-q[3],q[2]-q[1]),-.998,.998)
 x,y,z,rx,rz=target.sections(q,t)
 j=(sign>0).astype(int),np.arange(len(ids))
 # Signed normalized radius in each horizontal slice. Fade to rib support
 # through a rounded continuation at the lower turn instead of following the rear.
 u=(p[:,0]-x[j])/np.maximum(rx[j],.42*q[0])
 g=1-u*u
 cap=np.sqrt(.5*(g+np.hypot(g,.23))+.012)
 front=z[j]+rz[j]*cap
 support=smooth((1.47-abs(u))/.82)*smooth((p[:,1]-q[3]-5)/(.68*(q[1]-q[3])))*smooth((q[2]+12-p[:,1])/21)
 valley=smooth((xy[:,1]+48)/24)*smooth((54-xy[:,1])/30)*smooth((23-mid)/21)
 inner=base[ids,2]-valley*np.maximum(0,base[ids,2]-(q[4]-.90*q[5]))
 p[:,2]=inner+(front-inner)*support
 p[:,2]-=valley*smooth((18-mid)/18)*np.maximum(0,p[:,2]-(q[4]-.90*q[5]))
 # Lift outer ring around the peak and roll the lower arc inward.
 lateral=smooth((X-.30)/.58)*np.exp(-((p[:,1]-q[1])/(.84*q[0]))**2)
 p[:,0]+=sign*lateral*np.maximum(0,q[0]*2+q[8]-abs(p[:,0]))*.31
 p[:,2]+=lateral*(q[4]-.64*q[5]-p[:,2])*.22
 imf=np.exp(-((p[:,1]-q[2]-3)/6)**2)*np.exp(-(X/.92)**4)
 p[:,2]-=imf*q[5]*.185
 p[:,1]+=np.exp(-((p[:,1]-q[2]+7)/9)**2)*np.exp(-(X/.86)**4)*2
 # C2 envelope fixes the border and its limiting slope.
 # Use the C2 envelope over a wider superior/lateral strip.
 transition=smooth((X+.15)/.85)*smooth((.76-Y)/.63)
 volume=np.clip(q[0]/max(1.,np.abs(center[:,0]).mean())-1.,0,.4)
 width=24.+6.*np.tanh(-s*3)+transition*(3.+7.*volume)
 mix=smooth(margin/width)
 goal=base.copy();goal[ids]+=mix[:,None]*(p-base[ids])
 return goal,rad,margin

def regularize(m,base,goal):
 from scipy.optimize import minimize
 ids=m['ids'];f=m['patch'];n=len(base)
 edge=np.unique(np.sort(f[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
 a,b=edge.T
 w=1/np.maximum(.65,np.linalg.norm((m['atlas'][a]-m['atlas'][b])*1000,axis=1))**1.35
 A=coo_matrix((w,(a,b)),shape=(n,n)).tocsr();A=A+A.T
 S=diags(1./np.maximum(1e-9,A.sum(1).A1))@A
 # Linear precision in the UV plane across the irregular quad-to-triangle collar.
 U=m['atlas']*1000
 fa,fb,fc=f.T
 a,b,c=U[f].transpose(1,0,2)
 area2=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
 weights=[];edges=[]
 for _ in range(3):
  weights.append(((b-a)*(c-a)).sum(1)/area2*.5)
  edges.append(np.stack([fb,fc]))
  a,b,c=b,c,a;fa,fb,fc=fb,fc,fa
 K=coo_matrix((np.hstack(weights),tuple(np.hstack(edges))),shape=(n,n)).tocsr()
 K=K+K.T
 mass=np.bincount(f.ravel(),np.repeat(area2/6,3),minlength=n)
 L=diags(1/np.sqrt(np.maximum(mass[ids],1e-6)))@(diags(K.sum(1).A1)-K)[ids]
 keep=np.isin(ids,np.r_[m['midline'],m['imf'].ravel()])
 # Fade protection only at the lateral end of the IMF, where the crease
 # becomes the dome. Retain the medial strip and the entire lower hook.
 lateral=np.abs(U[ids,0]-250)
 release=smooth((lateral-47.)/20.)
 lock=keep.astype(float)*(1-release)
 strength=1-.86*lock
 h=L.T@diags(strength)@L
 pin=(.001+.017*lock)*mass[ids]
 p=goal.copy();fixed=m['boundary']
 p[ids]=spsolve((h[ids][:,ids]+diags(pin)).tocsc(),pin[:,None]*goal[ids]-h[ids][:,fixed]@base[fixed])
 for _ in range(4):
  norm=np.zeros_like(p)
  np.add.at(norm,f.ravel(),np.repeat(orient(p,f),3,axis=0))
  normal=norm[ids]/np.maximum(np.linalg.norm(norm[ids],axis=1)[:,None],1e-12)
  move=(S[ids]@p-p[ids]);move-=np.sum(move*normal,axis=1)[:,None]*normal
  p[ids]+=move*(.35*(1-lock))[:,None]
 # Dampen lateral ridges by redistributing the sidewall in the fixed UV chart.
 u=np.abs(m['atlas'][ids,0]-.25)
 v=m['atlas'][ids,1]
 blend=smooth((u-.042)/.021)*smooth((v-.298)/.024)*smooth((.4-v)/.03)
 left=K[ids];den=K.sum(1).A1[ids]
 for _ in range(4):
  move=(left@p)/den[:,None]-p[ids]
  p[ids]+=move*(.32*blend*(1-lock))[:,None]
 # Local signed Jacobian barrier against reference triangle collapse.
 orig=orient(base,f);area=np.linalg.norm(orig,axis=1)
 normal=orig/np.maximum(area[:,None],1e-10)
 def dots(p):return (orient(p,f)*normal).sum(1)/area
 for factor in (4.,60.,1000.):
  bad=dots(p)<.16
  if not bad.any():break
  sel=np.isin(f,np.unique(f[bad])).any(1)
  sub=f[sel];norm=normal[sel];size=area[sel]
  active=np.setdiff1d(np.unique(sub),fixed)
  initial=p[active].copy();v=p.copy()
  def fun(d):
   v[active]=initial+d.reshape(-1,3)
   a,b,c=v[sub].transpose(1,0,2)
   e1=b-a;e2=c-a
   dist=np.minimum((np.cross(e1,e2)*norm).sum(1)-.20*size,0)
   weight=dist/np.maximum(.025,size)
   delta=v[active]-initial
   cost=(delta*delta).sum()+factor*(dist@weight)
   g1=np.cross(e2,norm)*weight[:,None];g2=np.cross(norm,e1)*weight[:,None]
   grad=np.zeros_like(v);np.add.at(grad,sub.ravel(),np.stack([-g1-g2,g1,g2],axis=1).reshape(-1,3))
   return cost,(2*(delta+factor*grad[active])).ravel()
  opt=minimize(fun,np.zeros(initial.size),jac=True,method='L-BFGS-B',options={'maxiter':90,'ftol':1e-11})
  p[active]=initial+opt.x.reshape(-1,3)
 return p

def solve(m,base,q):
 goal,r,margin=project(m,base,q)
 return regularize(m,base,goal)

def refine_profiles(m,base,p,obs,params):
 """00 sets span, 02/06 set depth, 01/07 have only shoulder curvature DOFs."""
 from scipy.spatial.distance import cdist
 ids=m['ids'];uv=m['atlas'][ids]*1000
 bdist=cKDTree(m['atlas'][m['boundary']]*1000).query(uv)[0]
 xy=np.array([[u,v] for u in np.arange(165,340,15) for v in np.arange(302,389,16)])
 D=np.exp(-.5*(cdist(uv,xy)/14.)**2)*smooth(bdist[:,None]/17)
 D*=.03+.97*smooth(abs(uv[:,0,None]-250)/25)
 p=p.copy()
 for axis,slots in [(0,(0,)),(2,(2,6))]:
  for _ in range(3):
   rows=[];errs=[]
   for cam,photo,sign,yy,uu,i in obs:
    if i not in slots:continue
    image=cam.project(p[ids])
    u=(image[:,0]-photo['cx'])*sign/photo['step']
    for y,goal in zip(yy,uu):
     dy=(y-image[:,1])/photo['step']
     if np.min(abs(dy))>4:continue
     score=u-.15*dy*dy
     j=np.argmax(score)
     if D[j].max()<.1:continue
     er=goal-score[j]
     if abs(er)>23:continue
     d=sign*cam.R[0,axis]+.30*dy[j]*cam.R[1,axis]
     rows.append(D[j]*d);errs.append(er)
   if not rows:break
   A=np.asarray(rows);b=np.asarray(errs)
   w=np.linalg.solve(A.T@A+np.eye(A.shape[1])*2.85,A.T@b)
   p[ids,axis]+=(D@w)*.75
 fitted=fair_cuff(m,relax_area(m,base,regularize(m,base,crown(m,p,params))))
 anchored=lock_apices(m,fitted,params)
 return oblique_bend(m,anchored,obs,params)

def lock_apices(m,p,q):
 """Use the frontal midpoint and the side envelope to stabilize both apices."""
 ids=m['ids'];res=p.copy()
 cx=np.median(p[m['midline'],0])
 x,y,z=p[ids].T;side=np.where(x<cx,-1.,1.)
 dx=(x-cx-q[9]-side*(q[0]+q[8]))/q[0]
 dy=(y-q[1])/np.maximum(1.,np.where(y<q[1],q[1]-q[3],q[2]-q[1]))
 radial=np.hypot(dx,dy)
 # Compact quadratic neighbourhood tangent at the front of each ellipsoid.
 # Move the location of the existing maximum with a compactly supported
 # horizontal warp. The displacement is along Z only, preserving front width.
 edge=cKDTree(m['atlas'][m['boundary']]*1000).query(m['atlas'][ids]*1000)[0]
 for sign in [-1,1]:
  zone=(side==sign)&(radial<.60)
  if not zone.any():raise ValueError('apex outside patch')
  a=np.column_stack([np.ones(len(x)),dx,dy,dx*dx,dx*dy,dy*dy])
  weights=np.exp(-.5*(radial[zone]/.26)**2)
  coef=np.linalg.lstsq(a[zone]*weights[:,None],z[zone]*weights,rcond=None)[0]
  falloff=np.exp(-.5*(radial/.62)**2)*smooth((1.16-radial)/.45)
  falloff*=smooth((abs(x-cx)-2)/(.55*q[0]))*smooth(edge/19.)
  delta=np.clip(q[4]-coef[0],-3.,3.)-np.clip(coef[1],-8.,8.)*dx-np.clip(coef[2],-7.,7.)*dy
  res[ids[side==sign],2]+=(falloff*delta)[side==sign]
 return res

def oblique_bend(m,p,obs,q):
 """Only the flanks may move along depth. Never translate or shear the caps."""
 ids=m['ids'];cx=np.median(p[m['midline'],0])
 x,y,z=p[ids].T;side=np.where(x<cx,-1.,1.)
 dx=((x-cx-q[9])*side-q[0]-q[8])/q[0]
 dy=(y-q[1])/np.maximum(1.,np.where(y<q[1],q[1]-q[3],q[2]-q[1]))
 uv=m['atlas'][ids]*1000
 edge=cKDTree(m['atlas'][m['boundary']]*1000).query(uv)[0]
 support=smooth((dx-.08)/.58)*smooth((1.40-dx)/.65)*smooth((1.22-abs(dy))/.62)*smooth(edge/16.)
 # Force the displacement and its first two derivatives to vanish near every
 # anchor and keep every flank point strictly below the measured anterior pole.
 Zmax=np.array([z[side==s].max() for s in (-1,1)])[(side>0).astype(int)]
 budget=.22*q[5]*np.tanh(.72*np.maximum(0,Zmax-z)/(.22*q[5]))
 basis=np.column_stack([support*(side==s)*np.exp(-.5*((dy-c)/.38)**2) for s in [-1,1] for c in [-.5,0.,.5]])
 if not basis.any():return p
 coeff=np.zeros(basis.shape[1]);trial=p.copy()
 for _ in range(4):
  rows=[];vals=[];a=np.tanh(coeff)
  for cam,photo,sign,yy,uu,i in obs:
   if i not in (1,7):continue
   image=cam.project(trial[ids])
   u=(image[:,0]-photo['cx'])*sign/photo['step']
   for h,goal in zip(yy,uu):
    off=(h-image[:,1])/photo['step'];score=u-.15*off**2;j=np.argmax(score)
    if abs(off[j])>9 or abs(goal-score[j])>22:continue
    d=(sign*cam.R[0,2]+.30*off[j]*cam.R[1,2])
    rows.append(d*budget[j]*.50*(1-a*a)*basis[j]);vals.append(goal-score[j])
  if not rows:break
  A=np.array(rows);b=np.array(vals)
  coeff+=np.linalg.solve(A.T@A+np.eye(A.shape[1])*2.,A.T@b-2.*coeff)*.75
  trial[ids,2]=z+budget*(basis@np.tanh(coeff))*.50
 # Fair only the oblique depth correction on the fixed V2 chart.
 # Keep frontal X/Y and the apex neighborhood immutable. The final bound
 # forbids any flank from becoming more anterior than the measured pole.
 f=m['patch'];a,b=np.unique(np.sort(f[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0).T
 dist=np.linalg.norm(p[a]-p[b],axis=1)
 W=coo_matrix((1./np.maximum(.4,dist),(a,b)),shape=(len(p),len(p))).tocsr()
 W=W+W.T
 L=diags(W.sum(1).A1)-W
 free=ids[(dx>.10)&(edge>2.)&(abs(dy)<1.13)]
 if not len(free):return p
 offset=spsolve((diags(np.ones(len(free)))+3.*L[free][:,free]).tocsc(),trial[free,2]-p[free,2])
 result=np.zeros(len(p));result[free]=offset
 trial[ids,2]=z+np.minimum(result[ids],.55*np.maximum(0,Zmax-z))*smooth((dx-.10)/.26)*smooth(edge/11.)
 for s in [-1,1]:
  group=ids[side==s]
  if np.argmax(p[group,2])!=np.argmax(trial[group,2]):
   raise ValueError('oblique profile moved a locked apex')
 return trial

def _triangle_overlap(x,y):
 e=np.roll(x,1,axis=1)-x;g=np.roll(y,1,axis=1)-y
 nx=np.cross(e[:,0],e[:,1]);ny=np.cross(g[:,0],g[:,1])
 axes=np.concatenate([nx[:,None],ny[:,None],np.cross(e[:,:,None,:],g[:,None,:,:]).reshape(len(x),9,3),
                      np.cross(nx[:,None],e),np.cross(ny[:,None],g)],axis=1)
 u=x@axes.transpose(0,2,1);v=y@axes.transpose(0,2,1)
 separated=(u.max(1)<v.min(1))|(v.max(1)<u.min(1))
 return ~separated.any(1)


def guard_intersections(p,m,*,reference=None):
 """Reject new non-neighbour collisions. With no reference, reject every hit."""
 f=m['tri'];start=len(f)-len(m['patch'])
 mesh=p[f];lo=mesh.min(1);hi=mesh.max(1)
 a,b=p[m['patch']].reshape(-1,3).min(0),p[m['patch']].reshape(-1,3).max(0)
 scope=np.flatnonzero(((hi>=a)&(lo<=b)).all(1))
 center=(lo+hi)*.5
 radius=np.linalg.norm(hi-lo,axis=1)*.5
 tree=cKDTree(center[scope])
 for first in range(start,len(f),512):
  group=np.arange(first,min(len(f),first+512))
  candidates=tree.query_ball_point(center[group],radius[group]+radius[scope].max())
  left=np.repeat(group,[len(row) for row in candidates])
  right=scope[np.concatenate(candidates)]
  ok=(right<left)&((hi[left]>=lo[right])&(hi[right]>=lo[left])).all(1)
  x,y=left[ok],right[ok]
  ok=~(f[x,:,None]==f[y,None,:]).any((1,2))
  if not ok.any():continue
  x,y=x[ok],y[ok]
  hits=_triangle_overlap(mesh[x],mesh[y])
  if reference is not None and hits.any():
   hits[hits]=~_triangle_overlap(reference[f[x[hits]]],reference[f[y[hits]]])
  if hits.any():raise ValueError('patch collision')


def restore(m,v,rest):
 # Deformations are relative to the native template, never a preset photo.
 delta=inherit(m,v.astype(float)-rest)
 world=m['template'].astype(float)+delta
 world[m['outside']]=v[m['outside']]
 return (world-[0.,v[:,1].max(),0.])*[1,-1,1]*1000/np.ptp(v[:,1])

def relax_area(m,base,p):
 """Redistribute texel density along the fitted tangent planes. Freeze feature lines."""
 from scipy.optimize import minimize
 ids=m['ids'];f=m['patch']
 areas=np.maximum(np.linalg.norm(orient(base,f),axis=1),1.e-9)
 def ratio(v):return np.linalg.norm(orient(v,f),axis=1)/areas
 candidates=(ratio(p)>1.40)|(ratio(p)<.78)
 if not np.any(candidates):return p
 active=np.intersect1d(ids,np.unique(f[np.isin(f,np.unique(f[candidates])).any(1)]))
 hook=m['imf'][:, :21].ravel()
 active=np.setdiff1d(active,np.r_[m['midline'],hook])
 if not len(active):return p
 norm=np.zeros_like(p)
 np.add.at(norm,f.ravel(),np.repeat(orient(p,f),3,axis=0))
 nn=norm[active]/np.maximum(np.linalg.norm(norm[active],axis=1,keepdims=True),1.e-12)
 def tangent(d):return d-np.sum(d*nn,axis=1,keepdims=True)*nn
 sel=np.isin(f,active).any(axis=1)
 sub=f[sel];ref=areas[sel];v=p.copy()
 def fun(offset):
  move=tangent(offset.reshape(-1,3));v[active]=p[active]+move
  a,b,c=v[sub].transpose(1,0,2)
  e1=b-a;e2=c-a;raw=np.cross(e1,e2)
  area=np.maximum(np.linalg.norm(raw,axis=1),1e-10)
  diff=area/ref-np.clip(area/ref,.89,1.21)
  g=raw*(diff/area)[:,None]
  g1=np.cross(e2,g);g2=np.cross(g,e1)
  grad=np.zeros_like(p);np.add.at(grad,sub.ravel(),np.stack([-g1-g2,g1,g2],axis=1).reshape(-1,3))
  return np.sum(ref*diff**2)+.12*np.sum(move**2),(2*tangent(grad[active]+.12*move)).ravel()
 opt=minimize(fun,np.zeros(3*len(active)),jac=True,method='L-BFGS-B',options={'maxiter':45})
 disp=tangent(opt.x.reshape(-1,3))
 v[active]=p[active]+disp*np.minimum(1.,1.8/np.maximum(np.linalg.norm(disp,axis=1,keepdims=True),1.e-9))
 s0=orient(base,sub);s1=orient(v,sub)
 lower_limit=np.minimum(.58*ref,.98*np.linalg.norm(orient(p,sub),axis=1))
 for _ in range(6):
  if (np.all((s0*s1).sum(1)>=.08*ref**2) and
      np.all(np.linalg.norm(s1,axis=1)>=lower_limit)):return v
  v[active]=.70*v[active]+.30*p[active]
  s1=orient(v,sub)
 return p

def fair_cuff(m,p):
 """Blend a cap into its fixed surround, including the far side of the shared edge.

 At each edge, unfold the adjacent triangles. The sum of the two inward
 slopes vanishes for a flat pair. Length-weighted least squares distributes
 turning over the cuff, with all native vertices pinned exactly.
 """
 f=m['tri'];ids=m['ids'];uv=m['atlas'][ids]*1000
 x=(np.abs(uv[:,0]-250)-38)/33.8
 y=(uv[:,1]-339)/np.where(uv[:,1]>339,36.,38.)
 radius=np.hypot(x,y)
 # Quintic envelope. No influence on the IMF hook or the sternum.
 upper=smooth((y-.10)/.50)*smooth((x+.92)/.56)
 lateral=smooth((x-.15)/.57)*smooth((y+.63)/.58)
 mix=smooth((radius-.60)/.30)*np.maximum(upper,lateral)
 mix[np.isin(ids,np.r_[m['midline'],m['imf'][:,:21].ravel()])]=0
 mask=np.zeros(len(p));mask[ids]=mix
 active=ids[mix>.0001]
 # Both faces touching the weld are included; only new vertices are unknown.
 shell=f[np.isin(f,np.unique(m['patch'])).any(1)]
 rows=np.vstack([np.roll(shell,-i,axis=1) for i in range(3)])
 ii,jj=np.sort(rows[:,:2],axis=1).T
 order=np.lexsort((ii,jj))
 h=np.flatnonzero((np.diff(ii[order])==0)&(np.diff(jj[order])==0))
 edges=np.c_[ii[order[h]],jj[order[h]],rows[order[h],2],rows[order[h+1],2]]
 edges=edges[mask[edges].max(1)>0]
 strength=mask[edges].max(1)
 anchor=p.copy()
 for _ in range(2):
  a,b,c,d=p[edges].transpose(1,0,2)
  ab=b-a;length=np.linalg.norm(ab,axis=1)
  def slopes(q):
   t=np.sum((q-a)*ab,axis=1)/np.maximum(length**2,1.e-10)
   ht=np.maximum(.08,np.linalg.norm(q-a-t[:,None]*ab,axis=1))
   return np.column_stack([(t-1)/ht,-t/ht,1/ht]),ht
  sc,hc=slopes(c);sd,hd=slopes(d)
  co=np.column_stack([sc[:,:2]+sd[:,:2],sc[:,2],sd[:,2]])
  B=coo_matrix((co.ravel(),(np.arange(len(edges)).repeat(4),edges.ravel())),shape=(len(edges),len(p))).tocsr()
  weight=strength*length/np.maximum(.1,hc+hd)
  weight*=1.+2.5*np.isin(edges[:,:2],m['boundary']).all(1)
  A=B[:,active]
  pen=.008/np.maximum(.002,mask[active])
  mat=A.T@diags(weight)@A+diags(pen)
  rhs=-A.T@(weight[:,None]*(B@p))+pen[:,None]*(anchor[active]-p[active])
  delta=spsolve(mat.tocsc(),rhs)
  p=p.copy();p[active]+=delta
 return p


def crown(m,p,q):
 """Fit a continuously rolled crest above the photographed peak.
 The shoulder of a wider cap must start turning before it reaches the arm fold.
 """
 ids=m['ids'];u=m['atlas'][ids]*1000
 x=np.abs(p[ids,0]);y=p[ids,1];z=p[ids,2]
 peak=q[1];rise=peak-q[3]
 span=peak-.85*rise
 # Infer height of the supporting wall on the original rim (no arm movement).
 border=p[m['boundary']]
 z0=np.max(border[:,2]-1.13*(border[:,1]-span)-.055*np.maximum(0,abs(border[:,0])-q[0])**2)
 near=z[(abs(y-peak)<4)&(abs(x-q[0])<.45*q[0])]
 if not len(near):raise ValueError('peak is outside the available patch')
 tip=np.percentile(near,98)
 z0=np.clip(z0,tip-1.16*(peak-span),tip-.60*(peak-span))
 t=np.clip((y-span)/(peak-span),0.,1.)
 desired=tip-(tip-z0)*(1-t)**2*(1.+.48*t+.27*t*t)
 centre=q[0]*(1.+.10*(1.-t))
 desired-=.58*q[5]*((x-centre)/q[0])**2
 edge=cKDTree(m['atlas'][m['boundary']]*1000).query(u)[0]
 inside=smooth((np.abs(u[:,0]-250)-6.)/19.)*smooth(edge/10.)
 fade=smooth((y-span+7)/19.)*smooth((peak+5-y)/27.)
 amount=smooth((q[0]/q[5]-1.18)/.32)
 p=p.copy()
 diff=desired-z
 dx=((x-centre)/q[0])
 p[ids,2]+=np.exp(-.48*dx*dx)*(np.logaddexp(0.,diff+5.)-np.logaddexp(0.,diff-9.)-5.)*inside*fade*amount
 return p
