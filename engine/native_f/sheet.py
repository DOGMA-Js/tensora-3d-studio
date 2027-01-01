"""A-12 F. Material-space sheet transport and pose-space front fold (mm)."""
import numpy as np
from scipy import sparse

def ease(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)

def unit(a):
    return a/np.maximum(1e-9,np.linalg.norm(a,axis=1,keepdims=True))

def facevectors(p,f):
    a,b,c=p[f].transpose(1,0,2)
    return np.cross(b-a,c-a)

def sum_vertices(f,values,n):
    return np.array([np.bincount(f.ravel(),np.repeat(v,3),minlength=n) for v in values.T]).T

def operator(p,f):
    edges=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    i,j=edges.T
    weights=1/np.maximum(np.linalg.norm(p[i]-p[j],axis=1),2)
    W=sparse.csr_matrix((weights,(i,j)),shape=(len(p),len(p)))
    W+=W.T
    return (sparse.diags(1/np.maximum(W.sum(1).A1,1e-10))@W).tocsr()

def blur(W,x,n,rate=.45):
    for _ in range(n):
        x=x+rate*(W@x-x)
    return x

class Sheet:
    # Kit 12's guide parameters have already been registered by exact native ID.
    # The caller rebuilds the geometric operator from the fitted A11 surface.
    def basis(self,pose,plane,degrees):
        q=pose[self.ids]
        out=np.zeros((len(q),7,3))
        if degrees<=25:return out
        f=self.f
        W=self.W
        x=self.rx;z=self.depth
        flex=plane=='flexion'
        a=ease(degrees/120)
        flow=ease((degrees-32)/87)*(1. if flex else .72)
        late=ease((degrees-115)/60)
        # Broad medial gather. Keep a soft ramp to the outside of the arm.
        reach=self.drag*flow
        dx=-(17+4*late)*self.sign*reach
        dy=(3+2*late)*reach
        # Shift forward through the lateral bank to support the fold.
        dz=(1.5+2*late)*reach+flow*(7-3.5*late)*self.sheet*ease((x-127)/52)
        slide=np.column_stack((dx,dy,dz))
        out[:,1]=slide
        # Fill the trough and relax its banks in the moving frame.
        r=q+slide
        normal=unit(blur(W,unit(sum_vertices(f,facevectors(r,f),len(q))),8))
        tmp=r.copy()
        for _ in range(17):
            d=W@tmp-tmp
            concavity=(d*normal).sum(1)
            tmp+=d*(self.seam*(.13+.32*ease((concavity+.06)/.24)))[:,None]
        out[:,0]=(tmp-r)*flow
        # Rounded tapered volume. Sustained lift, never a late release.
        amp=(14+3.0*late+(3.1*np.exp(-((degrees-153)/12.)**2) if flex else 0.))*(1-.59*ease((self.t-.36)/.47))*a*ease((degrees-25)/68)
        amp*=1 if flex else .78
        direction=unit(.34*normal+[0,.04,.77])
        vec=direction[:,None,:]*(amp[:,None]*self.bands)[:,:,None]
        out[:,2:]=blur(W,vec.reshape(len(q),15),2).reshape(-1,5,3)*self.lock[:,None,None]
        out=fair(q,f,self.lock,out,self.seam*ease((z-24)/30),flow)
        if degrees>45:
            from .barrier import bend
            ref=q+out[:,0]+out[:,1]+out[:,4]
            tmp=ref/1000.
            bend(tmp,self.hinges,unit(blur(W,unit(sum_vertices(f,facevectors(ref,f),len(q))),3)),3.0,10,0.014)
            out[:,0]+=ease((degrees-45)/40)*(tmp*1000-ref)*self.lock[:,None]
        return guard(q,f,out,self.lock)

def guard(p,f,field,lock):
    v=facevectors(p,f)
    scale=np.linalg.norm(v,axis=1)
    n=unit(v)
    for it in range(6):
        clean=True
        for carry,idx,gain in ((1.,4,1.),(1.25,2,1.95),(1.25,4,1.95),(1.25,6,1.95),(1.25,2,0.),(0.,2,0.),(0.,2,1.95),(0.,4,1.95),(0.,6,1.95)):
            v=p+field[:,0]+carry*field[:,1]+gain*field[:,idx]
            diff=(.45 if gain==1 else .25)*scale-(facevectors(v,f)*n).sum(1)
            sel=diff>.0001
            if not sel.any(): continue
            clean=False
            j=f[sel]
            a,b,c=v[j].transpose(1,0,2)
            g=np.cross(np.stack([b-c,c-a,a-b],axis=1),n[sel,None])
            grad=g*lock[j,None]
            step=grad*(diff[sel]/np.maximum(1e-10,(grad*g).sum((1,2))))[:,None,None]
            corr=np.zeros_like(p)
            np.add.at(corr,j.ravel(),step.reshape(-1,3))
            field[:,0]+=corr/np.maximum(1,np.bincount(j.ravel(),minlength=len(p)))[:,None]
        if clean:break
    return field

def fair(p,f,mask,out,seam,flow):
    # Regularize displacements in mm against a squared curvature penalty.
    N=len(p)
    area=np.linalg.norm(facevectors(p,f),axis=1)
    mass=np.maximum(1,sum_vertices(f,area[:,None]/6,N).ravel())
    i,j,k=np.vstack([np.roll(f,l,axis=1) for l in range(3)]).T
    cot=((p[i]-p[k])*(p[j]-p[k])).sum(1)/np.maximum(np.tile(area,3),1e-6)
    L=sparse.csr_matrix((.5*cot,(i,j)),shape=(N,N))
    L+=L.T
    L=sparse.diags(L.sum(1).A1)-L
    K=L.T@sparse.diags(1/mass)@L
    A=sparse.diags(mass/(mask**3+1e-7))
    solve=sparse.linalg.splu((A+13**4*K).tocsc()).solve
    res=solve((out.reshape(N,-1)*mass[:,None])).reshape(out.shape)
    # Separate the mesh boundary from interior curvature residuals.
    v=p+res[:,0]+res[:,1]+res[:,4]
    active=(mask>.01).astype(float)
    B=sparse.diags(mass/(seam**2+1e-7))
    R=16**4*L.T@sparse.diags(active/mass)@L
    corr=sparse.linalg.spsolve((B+R).tocsc(),-R@v)
    dirs=unit(sum_vertices(f,facevectors(v,f),N))
    res[:,0]+=flow*.6*(dirs*corr).sum(1,keepdims=True)*dirs
    res[mask==0]=0.
    return res
