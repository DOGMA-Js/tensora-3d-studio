"""Native GNM Body v4 posterior midline. Units are mm, +Z faces forward."""
import numpy as np

# Rows run from the sacrum to the lower fold. Column pairs stay on their
# original sides. These are native vertices, never UV-split GLB offsets.
ROWS = np.array([
    [3368, 3369,13024,3532,13147],
    [3370, 3371,13025,3535,13150],
    [3372, 3373,13026,3538,13153],
    [3374, 3375,13027,3540,13155],
    [3376, 3377,13028,3543,13158],
    [3378, 3379,13029,3546,13161],
    [3380, 3381,13030,3549,13164],
    [3382, 3383,13031,3552,13167],
    [19312,3934,13546,3935,13547],
    [19313,4000,13605,4001,13606],
])
FALLOFF = np.array([.012,.064,.21,.46,.74,.935,1.,.91,.51,.065])
PEAK = 6
MAX_MM = 40

def depth(v):
    c,a,b = ROWS[PEAK,:3]
    return float(v[c,2]-.5*(v[a,2]+v[b,2]))

def capacity(v):
    # Lateral anchors on the unchanged third ring stay stable on re-edit.
    span=float(v[3550,0]-v[13165,0])
    return round(float(np.clip(.365*span,18.,MAX_MM)),1)

# Native rows continue under the pelvis and turn upwards at the anterior end.
# Only the centre and its two adjacent rails participate, never the inner thighs.
UNDER = np.array([
    [19312,3934,13546], [19313,4000,13605], [19314,3998,13603],
    [19315,3996,13601], [19316,3994,13599], [19317,3992,13597],
    [19318,3990,13595], [19319,3988,13593], [19329,19328,19308],
    [19326,19327,19307], [19322,19325,19306],
])
# The sagittal direction turns from forward to up, then back.
TURN = np.array([
    [.36,.028], [.535,.122], [.46,.063], [.343,.027], [.328,.0],
    [.425,-.071], [.346,-.147], [.22,-.186], [.115,-.122],
    [.046,-.066], [.006,-.008],
])

def offset(v, amount):
    delta=np.zeros_like(v,dtype=float)
    c,a,b,l,r=ROWS.T
    amount=float(amount)
    d=amount*FALLOFF
    delta[c,2]=1.115*d
    for sign,inner,outer in ((1,a,l),(-1,b,r)):
        space=sign*(v[inner,0]-v[c,0])
        pinch=np.minimum(.233*d,np.maximum(0.,space*.59))
        delta[inner,0]=-sign*pinch
        delta[outer,0]=-sign*.163*d
        delta[inner,2]=.115*d
        delta[outer,2]=-.059*d
    # Round the transition from the two lips into the lower gluteal mass.
    x,y,z=(v-(v[3550]+v[13165])*.5).T
    scale=np.clip((v[3550,0]-v[13165,0])/99.,.7,1.4)
    u=np.abs(x)/scale
    shape=np.clip(1.-((u-60)/52)**2-((y/scale+11)/85)**2,0.,1.)**2
    shape*=np.clip((65-z/scale)/40,0.,1.)
    shape[np.r_[c,a,b]]=0.
    delta[:,2]-=.165*amount*shape
    mid,positive,negative=UNDER.T
    path=amount*TURN
    # Very close thighs can compress the centre row to less than a
    # millimetre. Share more motion between neighbours in this case.
    width=np.minimum(v[3996,0]-v[19315,0],v[19315,0]-v[13601,0])
    narrow=np.clip((1.25-width)/1.65,0.,1.)
    path=path*(1.-narrow*np.array([0.,.02,.34,.68,.86,.48,.22,0.,0.,0.,0.]))[:,None]
    tight=np.clip((3.9-width)/3.3,0.,1.)
    path*=1.-tight*np.array([0.,.04,.13,.22,.26,.24,.12,.01,0.,0.,0.])[:,None]
    delta[mid,1:]+=path
    share=.12+narrow*np.array([0.,0.,.05,.22,.36,.10,0.,0.,0.,0.,0.])
    delta[positive,1:]+=share[:,None]*path
    delta[negative,1:]+=share[:,None]*path
    # Roll the turn onto three successive rings. The same anterior shift
    # on the centre and first ring preserves the measured peak depth.
    roll=d*np.array([0.,.12,.57,.91,1.,1.,1.,.82,.18,0.])
    delta[c,2]+=.226*roll
    for sign,inner,outer,third in (
        (1,a,l,[3537,3541,3544,3547,3550,3553]),
        (-1,b,r,[13152,13156,13159,13162,13165,13168]),
    ):
        delta[inner,0]+=sign*.036*roll
        delta[inner,2]+=.226*roll
        delta[outer,0]-=sign*.14*roll
        delta[outer,2]+=.223*roll
        delta[third,2]+=.091*roll[2:8]
    return delta

def supported(v,tri):
    # Only the native Body v4 surface has this posterior edge chain.
    if v.shape!=(37105,3) or tri.shape!=(74000,3):return False
    c,a,b,l,r=ROWS.T
    if not np.all((v[a,0]>v[c,0]) & (v[b,0]<v[c,0])):return False
    c=np.r_[c,UNDER[2:,0]]
    near=tri[np.isin(tri,c).any(axis=1)]
    return all(np.any((near==i).any(1)&(near==j).any(1)) for i,j in zip(c[:-1],c[1:]))

def neutral(v):
    return round(float(np.clip(depth(v),0.,capacity(v))),1)

def default_depth(v):
    return round(.86*capacity(v),1)

def adjust(v,tri,amount=None):
    """Apply the fitted default or a manual delta. Input and output are metres."""
    source=v.astype(float)*1000.
    if not supported(source,tri):
        if amount is None:return v,1.
        raise ValueError('Unsupported body topology.')
    current=depth(source)
    if amount is None:
        goal=default_depth(source)
        if current>=goal-.001:return v,1.
    else:
        goal=float(np.clip(neutral(source)+amount,0.,capacity(source)))
    move=offset(source,goal-current)
    touched=np.any(move!=0,axis=1)
    region=tri[touched[tri].any(1)]
    def area(pos):
        a,b,c=pos[region].transpose(1,0,2)
        return np.cross(b-a,c-a)
    old=area(source)
    sq=(old*old).sum(1)
    # Check a continuous path. Returning from a deep fold to a shallow one
    # contracts stretched triangles, so check intermediate normals as well.
    for step in (1.,.85,.7,.55,.4,.25):
        prev=old
        for t in np.linspace(.125,1.,8)*step:
            out=source+move*t
            new=area(out)
            if (not np.all((prev*new).sum(1)>.18*(prev*prev).sum(1))
                or not np.all((old*new).sum(1)>0)
                or not np.all((new*new).sum(1)>.025*sq)):break
            prev=new
        else:
            result=v.copy()
            result[touched]=out[touched]/1000.
            return result,step
    if amount is None:return v,0.
    raise ValueError('Unsafe posterior surface displacement.')

def automatic(v,tri):
    return adjust(v,tri)[0]


def smooth(vertices,tri,amount=1.):
    """A bounded smooth brush on the posterior pads, in native vertex order."""
    if not 0.<amount<=1.:return vertices
    v=vertices.astype(float)*1000.
    if not supported(v,tri):return vertices
    pivot=(v[3550]+v[13165])*.5
    scale=np.clip((v[3550,0]-v[13165,0])/100.,.72,1.32)
    x,y,z=((v-pivot)/scale).T
    x=abs(x)
    def fade(t,start,end):
        a=np.clip((t-start)/(end-start),0.,1.)
        return a*a*(3-2*a)
    weight=(fade(x,6,36)*fade(x,162,114)*fade(y,-101,-49)*fade(y,151,75)*
            fade(z,89,36))
    weight[ROWS[:,0]]=0.
    weight[UNDER.ravel()]=0.
    weight[ROWS[PEAK]]=0.
    use=weight>.0001
    local=tri[use[tri].any(1)]
    if not len(local):return vertices
    ids,faces=np.unique(local,return_inverse=True)
    faces=faces.reshape(-1,3)
    orig=v[ids]; verts=orig.copy()
    a=faces.ravel();b=faces[:,[1,2,0]].ravel()
    edges=np.unique(np.vstack([np.stack((a,b),1),np.stack((b,a),1)]),axis=0)
    a,b=edges.T
    # Short edges are common near the fold. Use length weights and
    # alternate relaxation with a smaller reverse pass to retain volume.
    lengths=np.linalg.norm(orig[a]-orig[b],axis=1)
    w=1./np.maximum(lengths,1.)
    w/=np.bincount(a,weights=w,minlength=len(ids))[a]
    def lap(pos):
        return np.column_stack([np.bincount(a,weights=w*t[b],minlength=len(ids)) for t in pos.T])-pos
    def areas(pos):
        a,b,c=pos[faces].transpose(1,0,2)
        return np.cross(b-a,c-a)
    normal=areas(orig)
    total=np.zeros_like(orig)
    for i in range(3):np.add.at(total,faces[:,i],normal)
    total/=np.maximum(np.linalg.norm(total,axis=1,keepdims=True),1e-8)
    for _ in range(6):
        for rate in (.58,-.47):
            delta=lap(verts)
            along=np.sum(delta*total,axis=1,keepdims=True)*total
            verts+=rate*weight[ids,None]*(.38*delta+.62*along)
    delta=verts-orig
    delta[~use[ids]]=0.
    # Keep the fitted hip-width anchors independent of repeat edits.
    delta[np.isin(ids,[3550,13165]),0]=0.
    delta*=np.minimum(1.,3.2*scale/np.maximum(1e-7,np.linalg.norm(delta,axis=1)))[:,None]
    for fraction in (1.,.5,.25):
        updated=orig+delta*amount*fraction
        if np.all((normal*areas(updated)).sum(1)>.45*(normal*normal).sum(1)):
            result=vertices.copy()
            edited=np.any(delta!=0.,axis=1)
            result[ids[edited]]=updated[edited]*.001
            return result
    return vertices
