import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import spsolve


def bend(p, data, normals, target=3.0, count=6, regular=0.06):
    ids, w = data
    valid = w > 0.001
    sub, indices = np.unique(ids[:, valid], return_inverse=True)
    i, j, k, l = indices.reshape(4, -1)
    wt = w[valid]
    mask = np.zeros(len(sub))
    for t in (i, j, k, l):
        np.maximum.at(mask, t, wt)
    q = p[sub] * 1e3

    def dot(a, b):
        return np.einsum("ij,ij->i", a, b)

    for _ in range(count):
        A = q[i]
        axis = q[j] - A
        u = q[k] - A
        v = q[l] - A
        n = np.cross(axis, u)
        m = np.cross(v, axis)
        la = np.linalg.norm(n, axis=1)
        lb = np.linalg.norm(m, axis=1)
        angle = np.arccos(np.clip(dot(n, m) / (la * lb), -1, 1)) * np.sign(dot(n, v))
        sel = angle > np.radians(-180.0)
        if not sel.any():
            break
        tt, xx, uu, vv, nn, mm, aa, bb = [
            d[sel] for d in [wt, axis, u, v, n, m, la, lb]
        ]
        ll = dot(xx, xx)
        dk = nn * (np.sqrt(ll) / aa**2)[:, None]
        dl = mm * (np.sqrt(ll) / bb**2)[:, None]
        dj = (dk * dot(uu, xx)[:, None] + dl * dot(vv, xx)[:, None]) / ll[:, None]
        di = dk + dl - dj
        vidx = np.stack([d[sel] for d in (i, j, k, l)], axis=1)
        unique, compact = np.unique(vidx, return_inverse=True)
        jac = np.stack([di, dj, -dk, -dl], axis=1) * mask[vidx, None]
        # Move along smoothed normals. Tangential drift would eat the
        # compressed triangles whose curvature is being corrected.
        dirs = normals[sub[unique]]
        col = compact.reshape(-1,4)
        jac=(jac*dirs[col]).sum(-1)
        L=csr_matrix((jac.ravel(),col.ravel(),np.arange(0,jac.size+1,4)),shape=(len(tt),len(unique)))
        b=np.clip(angle[sel]-np.radians(target),0,np.radians(12))*tt
        beta=np.where(angle[sel]>np.radians(target),1+np.clip((angle[sel]-np.radians(target))*23,0,5)**2,.05)
        LT=L.T.multiply(beta).tocsr()
        Eidx=col[:,:2]
        Edat=np.array([1.,-1.])*mask[vidx[:,:2]]
        E=csr_matrix((Edat.ravel(),Eidx.ravel(),np.arange(0,Edat.size+1,2)),shape=(len(tt),len(unique)))
        K=LT@L+(.048**2)*(E.T@E)
        K.setdiag(K.diagonal()+regular**2)
        dq=spsolve(K.tocsc(), LT@b)
        q[unique]+=dirs*(dq*mask[unique]*.8)[:,None]
    p[sub]=q/1000
