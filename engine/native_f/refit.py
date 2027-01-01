"""Pose-space A12-F fit for edited and photo bodies on unmodified GNM v4 IDs."""
from functools import lru_cache
from pathlib import Path
import numpy as np
from scipy import sparse
from .solver import OriginalRig, DEFAULT, digest
from .reference import build, build_shoulder_a4, build_shoulder_a5, build_shoulder_a6
from .axilla_a2 import calibrate_axilla
from .axilla_a3 import extend_axilla
from .a11 import gains
from .sheet import Sheet, operator
from .contacts import Contacts


def _base(rig, plane, degrees, twist, sampled):
    if sampled and degrees % 5:
        lo = 5 * int(degrees // 5)
        t = (degrees-lo)/5
        return ((1-t)*rig.forward(plane,lo,twist) + t*rig.forward(plane,lo+5,twist))
    return rig.forward(plane,degrees,twist)


def _graph(f, count):
    edges = np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
    graph = sparse.csr_matrix((np.ones(len(edges)),edges.T),shape=(count,count))
    graph = graph + graph.T
    graph.data[:] = 1.
    return graph


class MaterialMap:
    """Two-ring gradients on the same native triangles in both posed bodies."""
    def __init__(self, graph, ids):
        self.ids = ids
        neighbourhood = (graph[ids]+.23*(graph[ids]@graph)).tocoo()
        keep = ids[neighbourhood.row] != neighbourhood.col
        self.row = neighbourhood.row[keep]
        self.col = neighbourhood.col[keep]
        self.weight = neighbourhood.data[keep]
        self.center = ids[self.row]

    def transfer(self, original, fitted, delta):
        x = original[self.col]-original[self.center]
        y = fitted[self.col]-fitted[self.center]
        def covariance(a,b):
            return np.stack([np.bincount(self.row,self.weight*a[:,i]*b[:,j],minlength=len(self.ids))
                             for i in range(3) for j in range(3)],axis=1).reshape(-1,3,3)
        # Preserve surface orientation. Clamp stretch only, not the input pose.
        u,_,vh = np.linalg.svd(covariance(x,y))
        u[:,:,2] *= np.linalg.det(u@vh)[:,None]
        rot = u@vh
        xx = covariance(x,x)
        reg = np.trace(xx,axis1=1,axis2=2)[:,None,None]*.12*np.eye(3)
        grad = np.linalg.solve(xx+reg,covariance(x,y)+reg@rot)
        u,s,vh = np.linalg.svd(grad)
        u[:,:,2] *= np.linalg.det(u@vh)[:,None]
        grad = (u*s.clip(.78,1.24)[:,None,:])@vh
        return np.einsum('ij,ijk->ik',delta[self.ids],grad)


class Safety:
    """Preserve existing contacts, limiting only the local incremental field."""
    def __init__(self, graph, faces, ids):
        self.check = Contacts(faces,ids,len(graph.indptr)-1)
        self.f = faces[self.check.active_f]
        self.graph = graph
        self.avg = sparse.diags(1./np.maximum(1,graph.sum(axis=1).A1))@graph

    def limit(self, base, proposal):
        base = base.astype('f4',copy=False)
        delta = proposal.astype('f4')-base
        if not np.isfinite(delta).all():
            raise ValueError('Nonfinite shoulder field')
        if not np.any(delta):
            return base.copy()
        n = self.check.normals(base.astype(float))
        area2 = (n*n).sum(1)
        if area2.min()<=0:
            raise ValueError('Degenerate shoulder surface')
        contacts = set(self.check.check(base.astype(float)*1000))
        pin = np.zeros(len(base),bool)
        # Pin existing overlaps before proposing any movement. Otherwise
        # adjacent triangles can exchange which edge intersects on each pass.
        for pair in contacts:
            pin[list(self.check.vertices(pair))] = True
        def propose(scale):
            factor = (~pin).astype(float)
            if pin.any():
                for _ in range(15):
                    factor = .38*factor+.62*(self.avg@factor)
                    factor[pin] = 0.
            return base+delta*(scale*factor[:,None]).astype('f4')
        result = propose(1.)
        for step in range(16):
            normals = self.check.normals(result.astype(float))
            bad = (n*normals).sum(1)<.18*area2
            added = set(self.check.check(result.astype(float)*1000))-contacts
            if not bad.any() and not added:
                return result
            pin[self.f[bad].ravel()] = True
            for pair in added:
                pin[list(self.check.vertices(pair))] = True
            # Widen the fixed region before attenuating this layer; the
            # acceptance test always uses the same oriented area and hits.
            pin |= (self.graph@pin.astype(float))>0
            result = propose(.67**max(0,step-1))
        raise ValueError('Unresolved shoulder contact')


class FittedRig:
    forward = OriginalRig.forward

    def __init__(self, reference, vertices):
        self.template = reference
        self.g,self.faces = reference.g,reference.faces
        self.rest = vertices.astype(np.float64)
        _,track,self.rules = build(self.g,self.rest,'TPose')
        a2 = calibrate_axilla(self.g,self.rest,track,self.rules)
        a3 = extend_axilla(self.g,self.rest,a2,self.rules)
        a4 = build_shoulder_a4(self.g,self.rest,a3)
        self.rig = build_shoulder_a6(self.g,self.rest,build_shoulder_a5(self.g,self.rest,a4))
        if self.rig.num_joints!=108 or not np.isfinite(self.rig.joint_positions).all():
            raise ValueError('Invalid fitted skeleton')
        graph = _graph(self.faces,len(vertices))
        ids = np.unique(np.concatenate([x[0] for x in reference.fields]+[
            reference.a9.ids,reference.a10.ids,reference.a11.ids]))
        self.transfer = MaterialMap(graph,ids)
        self.safe11 = Safety(graph,self.faces,ids)
        self.safe12 = Safety(graph,self.faces,reference.a12.ids)
        # Original material masks are indexed by native ID, not spatial
        # searches. Rebuild metric-dependent operators on this body.
        self.sheet = Sheet()
        with np.load(Path(__file__).with_name('refit_mask.npz'),allow_pickle=False) as bank:
            for k in ('ids','f','sign','rx','seam','drag','lock','sheet','bands','t','active'):
                setattr(self.sheet,k,bank[k])
            self.sheet.hinges = bank['hinge'],bank['hinge_weight']
            self.caps = bank['caps']
        if (not np.array_equal(self.sheet.ids[self.sheet.active],reference.a12.ids)
                or np.intersect1d(reference.a12.ids,self.caps).size):
            raise ValueError('Mismatched A12-F material IDs')
        def spans(r):
            j = r.rig.joint_positions
            return np.array([np.linalg.norm(j[9]-j[33]),np.linalg.norm(j[4]-j[0])])
        ratios = spans(self)/spans(reference)
        if not np.isfinite(ratios).all() or ratios.min()<.45 or ratios.max()>1.9:
            raise ValueError('Shoulder scale out of range')
        self.scale = np.sqrt(ratios.prod())
        self.center = self.rig.joint_positions[3]
        self.pivot = reference.rig.joint_positions[3]
        self.last = None

    def fit11(self,plane,angle,twist,params,position,strength,sampled):
        base = _base(self,plane,angle,twist,sampled)
        src = _base(self.template,plane,angle,twist,sampled)
        # Evaluate the exact original A7..A11 response on its authorized
        # reference. Transport vectors, never reference positions or weights.
        prior = self.template.anterior(src,plane,angle,params,position,strength)
        result = base.copy()
        result[self.transfer.ids] += self.transfer.transfer(src,base,prior-src)
        return self.safe11.limit(base,result)

    def pose(self,plane,angle,twist='neutral',params=DEFAULT,position=50,strength=100,carry=100,*,sampled=False):
        if not 0<=carry<=125:
            raise ValueError('Invalid carry')
        key=(plane,angle,twist,tuple(params),position,strength,sampled)
        if not self.last or key!=self.last[0]:
            prev=self.fit11(plane,angle,twist,params,position,strength,sampled)
            sheet=self.sheet
            pose=((prev.astype(float)-self.center)/self.scale+self.pivot)*1000.
            sheet.W=operator(pose[sheet.ids],sheet.f)
            sheet.depth=pose[sheet.ids,2]
            field=sheet.basis(pose,plane,angle)
            self.last=(key,prev,field)
        _,prev,field=self.last
        weights=gains(position,strength,params[4])
        weights[1]=carry*.01
        delta=np.einsum('ikj,k->ij',field,weights)*(.001*self.scale)
        result=prev.copy()
        result[self.sheet.ids[self.sheet.active]]+=delta[self.sheet.active]
        return prev.copy(),self.safe12.limit(prev,result)


@lru_cache(maxsize=2)
def _fit(reference, raw):
    return FittedRig(reference,np.frombuffer(raw,dtype='<f4').reshape(37105,3))


def for_body(reference,vertices,faces):
    if (vertices.shape!=(37105,3) or faces.shape!=(74000,3) or
            digest(faces,'<i4')!=reference.face_hash or not np.isfinite(vertices).all()):
        raise ValueError('Unregistered GNM Body v4 surface')
    if digest(vertices,'<f4')==reference.rest_hash:
        return reference
    return _fit(reference,np.ascontiguousarray(vertices,dtype='<f4').tobytes())
