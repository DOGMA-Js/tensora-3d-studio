"""Photo-only target estimator in normalized Studio camera coordinates."""
import json
import numpy as np
import cv2
from scipy.optimize import least_squares
from scipy.ndimage import median_filter
if __package__:
 from .body_projection import PerspectiveCamera
else:
 from body_projection import PerspectiveCamera

def read_views(folder):
 records=json.loads((folder/'body-views.json').read_text('utf-8'))['bodyCamera']['views']
 cams={};photos={};views=[];sides=[]
 for i in (0,1,7,2,6):
  c=records[str(i)]['after']
  cam=PerspectiveCamera(np.array(c['R']),np.array(c['anchor']),c['scale'],c['inv_dist'],np.array(c['offset']))
  cams[i]=cam
  im=cv2.imdecode(np.fromfile(folder/('front.png' if not i else f'view{i}.png'),np.uint8),cv2.IMREAD_UNCHANGED)
  if im is None or im.ndim!=3:raise ValueError('unreadable view')
  fg=np.max(abs(im[:,:,:3].astype(np.int16)-np.median(im[0,::4,:3],axis=0)),axis=2)>14
  if im.shape[2]==4:fg &= im[:,:,3]>100
  n,labels,stats,_=cv2.connectedComponentsWithStats(fg.astype('uint8'),connectivity=4)
  if n<2:raise ValueError('empty mask')
  j=1+stats[1:,4].argmax();fg=labels==j
  top,ht=stats[j,[1,3]];step=ht/1000
  if top<1 or top+ht>=len(im) or ht<215:raise ValueError('cropped reference')
  rows=fg[np.floor(top+step*np.arange(450)).astype(int)]
  l=rows.argmax(axis=1);r=im.shape[1]-rows[:,::-1].argmax(axis=1)
  cx=np.median((l+r)[355:435]*.5)
  photos[i]=dict(cx=cx,top=top,step=step)
  for sign in ([-1,1] if not i else [-1 if i in (1,2) else 1]):
   raw=(cx-l if sign<0 else r-cx)/step
   if i in (2,6):sides.append(raw)
   smooth=median_filter(raw,5)
   valid=(smooth>20)&(smooth<165)&(abs(np.roll(smooth,3)-np.roll(smooth,-3))<12)
   band=np.arange(222,286);band=band[valid[band]]
   if len(band)<23:raise ValueError('no contour')
   high=max(smooth[band]);y=band[smooth[band]>high-1.6];peak=y[len(y)//2]
   views.append(dict(slot=i,sign=sign,high=high,peak=peak,smooth=smooth,valid=valid))
 front,other=views[:2];r=(front['high']+other['high'])/4
 if not 21<r<75:raise ValueError('no frontal extent')
 peak=np.mean([a['peak'] for a in views if a['slot'] in (2,6)])
 low=np.mean([j+2 for s in sides for j in [max(range(int(peak+.40*r),int(peak+1.18*r)),key=lambda j:s[j-2]-s[j+2])]])
 z0=[]
 for i,s in zip((2,6),sides):
  p=photos[i];cam=cams[i]
  ref=cam.project(np.array([[0.,peak,0.]]))[0,0]
  z0.append((p['cx']+np.sign(cam.R[0,2])*p['step']*s[int(peak)]-ref)/(cam.scale*cam.R[0,2]))
 z0=float(np.mean(z0))
 obs=[]
 for a in views:
  i=a['slot'];cam=cams[i];p=photos[i];sign=a['sign']
  ys=np.arange(184 if i in (2,6) else 196, min(320,int(low-5)),4)
  ys=ys[a['valid'][ys] & (ys<=a['peak']+51) & (a['smooth'][ys]<a['high']+2.5)]
  if i not in (2,6):ys=ys[ys>=a['peak']-39]
  if len(ys)<7:raise ValueError('not enough visible samples')
  obs.append((cam,p,sign,ys*p['step']+p['top'],a['smooth'][ys],i))
 return obs,peak,low,r,z0

def sections(q,t):
 # t=-1 superior pole, 0 anterior peak, 1 lower pole. +Y down and +Z anterior.
 rx,peak,low,top,front,depth,bend,sweep,gap,dx,dz,dy,roundness,flank,torsion,curve,lower=q
 a=np.maximum(0,-t);u=np.maximum(t,0)
 y=peak-(peak-top)*a+(low-peak)*u
 # Shared taper reaching a single narrow pole toward the anterior axillary fold.
 # Upper front is parabolic; the rear maintains a shallow wall behind the cup.
 r=np.sqrt(np.maximum(0,1-u*u))
 # Round the change of curvature across the peak by blending normalized slopes.
 f=front-(front-sweep)*(a*a*(a*a+.128**2)**(.5*bend-1)/(1+.128**2)**(.5*bend-1))-depth*(1-r)*(1+.07*u)
 # Narrow the rear upper contact toward the rib cage, without moving the photographed front.

 rear=front-2*depth+(sweep-front+2*depth)*a**1.92+depth*(1-r)*(1-.07*u)-.12*depth*16*a*a*(1-a)**2
 z=(f+rear)/2;rz=(f-rear)/2
 rx0=rx*r*(1-(lower-1)*.62*u*u)*(1-a**roundness)**.90
 shift=flank*a*a*(.72+.28*a)
 side=np.array([[-1],[1]])
 return side*(rx+gap+shift)+dx,y+side*dy,z+side*dz,rx0+side*0,rz+side*0

def frontal_anchors(obs):
 """Only frontal observations determine lateral center, spacing and outer extent.
 The visible half-width gives an estimate, not a directly observed anatomical landmark.
 """
 ends=[]
 for cam,p,sign,yy,uu,i in obs:
  if i!=0:continue
  extent=np.percentile(uu,91)
  ends.append((sign,extent*p['step']/cam.scale/max(.92,abs(cam.R[0,0]))))
 half=dict(ends);left,right=half[-1],half[1]
 radius=(left+right)/4
 return radius,np.clip((right-left)*.25,-.08*radius,.08*radius)

def estimate(folder):
 return estimate_observations(*read_views(folder))

def estimate_observations(obs,peak,low,r,z0):
 # Paired side profiles jointly measure the forward envelope. A lateral photo
 # sees the nearer silhouette, not necessarily the ipsilateral breast.
 r,dx=frontal_anchors(obs)
 t=-np.cos(np.arange(113)*np.pi/112)
 q0=np.array([r*.986,peak,low,170,z0,.88*r,1.87,z0-1.94*r,.014*r,dx,0.,0.,2.10,.275*r,0.,0.,1.])
 free=[1,2,3,4,5,6,7]
 sigma=np.array([4.,2.3,6.,7.,3.8,.21,5.])
 def expand(v):
  q=q0.copy();q[free]=v
  return q
 def residual(v):
  q=expand(v);x,y,z,rx,rz=sections(q,t)
  penalties=[]
  for cam,p,sign,yy,uu,i in obs:
   if i not in (2,6):continue
   R=cam.R;d=np.hypot(R[0,0]*rx,R[0,2]*rz)+1.e-10
   vx=x+sign*R[0,0]*rx**2/d;vz=z+sign*R[0,2]*rz**2/d
   xy=cam.project(np.stack((vx,y,vz),axis=2).reshape(-1,3)).reshape(2,-1,2)
   pred=np.maximum.reduce([np.interp(yy,c[:,1],sign*(c[:,0]-p['cx'])/p['step']) for c in xy])
   err=pred-uu
   penalties.extend([err,np.diff(err)*.87])
  penalties.extend([(v-q0[free])/sigma*3,[(q[4]-2*q[5]-q[7])*.25]])
  return np.hstack(penalties)
 lo=[peak-10,low-2,158,z0-14,.67*r,1.35,5]
 hi=[peak+8,low+7,185,z0+14,1.07*r,2.55,47]
 return expand(least_squares(residual,np.clip(q0[free],lo,hi),bounds=(lo,hi),loss='soft_l1',f_scale=3,max_nfev=75).x)
