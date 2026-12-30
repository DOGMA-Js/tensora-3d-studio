"""Map Shape Atlas Example C (reindexed) to TENSORA's GNM v4.0 triangle order.
Usage: python recover_map.py path/to/kit path/to/gnm_body.npz [output-directory]

a2n[i] is the GNM vertex index for vertex i in Shape Atlas. The torso,
limbs and face are recovered from explicit rim IDs and an oriented triangle
walk. For disconnected internal parts with symmetric connectivity, choose
the orientation minimizing the centered geometric discrepancy.
"""
from pathlib import Path
import sys,json
from collections import deque
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

def boundary_ids(assets):
    b=(assets/'payload1634690.bin').read_bytes()
    rn,pn,nt,rt,pt,st,nr,_=map(int,np.frombuffer(b,'<u4',8))
    offset=64+4*(rn*3+15*pn)+6*(nt+st)+23*2
    return np.frombuffer(b,'<u2',nr,offset=offset)

def topology(f,n):
    edge={}
    for i,j,k in f.tolist():
        edge[i,j]=k;edge[j,k]=i;edge[k,i]=j
    assert len(edge)==3*len(f)
    graph=coo_matrix((np.ones(len(f)*3),(f.ravel(),f[:,[1,2,0]].ravel())),shape=(n,n))
    m,c=connected_components(graph,directed=False)
    comps=sorted((np.where(c==i)[0] for i in range(m)),key=len)
    return edge,comps,np.bincount(f.ravel(),minlength=n)

def recover(A,F,N,G,rim):
    n=len(A);assert len(N)==n
    a,ca,ad=topology(F,n)
    b,cb,bd=topology(G,n)
    assert list(map(len,ca))==list(map(len,cb))
    def walk(mapping,start):
        q=deque(start)
        seen=set()
        while q:
            i,j=q.popleft()
            if (i,j) in seen:continue
            seen.add((i,j))
            k=a.get((i,j));x=b.get((mapping[i],mapping[j]))
            if k is None and x is None: continue
            if k is None or x is None or ad[k]!=bd[x]: return
            if k in mapping and x!=mapping[k]:return
            mapping[k]=x
            q.extend([(k,j),(i,k)])
        if len(set(mapping.values()))==len(mapping):return mapping
    ids={i:int(j) for i,j in enumerate(rim)}
    base=walk(ids,[(i,j) for i,j in a if i in ids and j in ids])
    assert base and set(base)==set(ca[-1]) and set(base.values())==set(cb[-1])
    a2n=np.full(n,-1,dtype='<i4')
    for i,j in base.items():a2n[i]=j
    stats=[]
    def paired(comps,xyz):
        return sorted(comps[:-1],key=lambda I:(len(I),xyz[I,1 if len(I)==1440 else 0].mean()))
    for I,J in zip(paired(ca,A),paired(cb,N)):
        assert len(I)==len(J)
        # Match isolated head components by side (eyes) or height (teeth).
        fa=F[np.isin(F[:,0],I)];fb=G[np.isin(G[:,0],J)]
        assert len(fa)==len(fb)
        fb=np.vstack([fb,fb[:,[1,2,0]],fb[:,[2,0,1]]])
        options={}
        for tri in fb.tolist(): options.setdefault(tuple(bd[tri]),[]).append(tri)
        i,j,k=min(fa.tolist(),key=lambda t:len(options[tuple(ad[t])]))
        score=[]
        for u,v,w in options[tuple(ad[[i,j,k]])]:
            p=walk({i:u,j:v},[(i,j),(j,i)])
            if p is None or set(p)!=set(I):continue
            jx=np.array([p[t] for t in I])
            u=A[I]-A[I].mean(0);v=N[jx]-N[J].mean(0)
            error=np.sqrt(np.mean(np.sum((u-v)**2,axis=1)))
            score.append((float(error),jx))
        score.sort(key=lambda x:x[0]);assert score
        a2n[I]=score[0][1]
        stats.append(dict(size=len(I),candidates=len(score),best_mm=round(score[0][0]*1000,5),second_mm=round(score[1][0]*1000,5) if len(score)>1 else None))
    assert np.array_equal(np.sort(a2n),np.arange(n))
    # All oriented triangles must match, allowing cyclic rotation only.
    assert all(b[i,j]==k for i,j,k in a2n[F].tolist())
    assert len(G)==len(F)
    report={'vertices':n,'oriented_faces':len(G),'encoded_rim':len(rim),'anchored_component':len(base),'disconnected':stats}
    return a2n,report

if __name__=='__main__':
    kit=Path(sys.argv[1]); model=Path(sys.argv[2]);dest=Path(sys.argv[3] if len(sys.argv)>3 else '.')
    sys.path.insert(0,str(kit/'python'))
    from shape_atlas import ShapeAtlas,FILES
    s=ShapeAtlas(kit/'assets')
    with np.load(model,allow_pickle=False) as g:
        N=g['template_vertex_positions'].astype(float);G=g['triangles'].astype(np.int32)
    a2n,report=recover(s.base_m,s.faces,N,G,boundary_ids(kit/'assets'))
    support=np.zeros(len(a2n),bool)
    for name,f in FILES.items():
        data=(kit/'assets'/f).read_bytes()
        count=int(np.frombuffer(data,'<u4',1)[0]);idx=np.frombuffer(data,'<u4',count,4)
        support[idx]=True
    assert np.all(a2n[support]<report['anchored_component'])
    for points in [s.base_m,N[a2n]]:
        xyz=points[support]
        print('Chest min/max metres:',xyz.min(0),xyz.max(0))
        assert np.all((xyz[:,1]>0.9)&(xyz[:,1]<1.55)&(xyz[:,2]>-0.10)&(np.abs(xyz[:,0])<.25))
    report['atlas_support_union']=int(support.sum())
    print(report)
    dest.mkdir(parents=True,exist_ok=True)
    np.save(dest/'a2n.npy',a2n)
    np.save(dest/'n2a.npy',np.argsort(a2n).astype('<i4'))
    (dest/'map_report.json').write_text(json.dumps(report,indent=2))
