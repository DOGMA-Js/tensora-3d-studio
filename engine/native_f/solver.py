"""A12-F original reference driver. Metres, native IDs, before world placement."""
from pathlib import Path
from functools import lru_cache
import hashlib
import math
import numpy as np
from .reference import reference, coefficients, DEFAULT
from .gnm_loader import load_gnm_v4
from .shoulder_a4 import evaluate_shoulder_pose
from .a9 import FemaleTest
from .a10 import FoldLine
from .a11 import AnteriorFold
from .a12 import MedialSheet

PLANES = ('abduction', 'flexion')
TWISTS = ('neutral', 'pronation', 'supination')


def digest(values, dtype):
    return hashlib.sha256(np.ascontiguousarray(values, dtype=dtype).tobytes()).hexdigest()


class OriginalRig:
    def __init__(self, body):
        from gnm.shape import gnm_numpy
        self.g = load_gnm_v4(str(body))
        self.faces = self.g.triangles
        self.rest = gnm_numpy.GNM.from_custom_file(str(body))().astype(np.float64)
        # Each runtime independently checks the APose and triangle-order hashes.
        args = self.rest, self.faces
        self.a9 = FemaleTest(*args)
        self.a10 = FoldLine(*args)
        self.a11 = AnteriorFold(*args)
        self.a12 = MedialSheet(*args)
        self.rest_hash = digest(self.rest, '<f4')
        self.face_hash = digest(self.faces, '<i4')
        with np.load(Path(__file__).with_name('a78.npz'), allow_pickle=False) as z:
            self.fields = [(z[k+'_ids'], z[k], float(z[k+'_unit'])) for k in ('seven','eight')]
        for ids, field, unit in self.fields:
            if (field.shape != (74,8,len(ids),3) or ids.min()<0 or ids.max()>=37105
                    or len(np.unique(ids))!=len(ids) or not math.isfinite(unit) or unit<=0):
                raise ValueError('Invalid A7/A8 bank')
        self.rig, self.rules = reference(self.g, self.rest)
        if self.rig.num_joints != 108:
            raise ValueError('Expected the 108-joint reference')

    def require_match(self, vertices, faces):
        if (vertices.shape != (37105,3) or faces.shape != (74000,3)
                or digest(vertices,'<f4') != self.rest_hash or digest(faces,'<i4') != self.face_hash):
            raise ValueError('A12-F requires a separate refit for this body')

    def forward(self, plane, angle, twist):
        if plane not in PLANES or twist not in TWISTS or not 0 <= angle <= 180:
            raise ValueError('Invalid reference pose')
        return evaluate_shoulder_pose(self.rest,self.rig,self.rules,angle,plane,twist,8)[0]

    def anterior(self, base, plane, angle, params, position, strength):
        # The A7 Decoder and Viewer8 apply their original quantized responses
        # to a fresh A6 pose. No viewer positions enter this production path.
        idx = min(35,int(angle/5))
        t = angle/5-idx
        j = PLANES.index(plane)*37+idx
        q = np.array(base, dtype='f4', copy=True)
        for stage,(ids,field,unit) in enumerate(self.fields):
            if stage == 1 and plane == 'abduction':
                continue
            for k,gain in enumerate(coefficients(params)):
                s = unit*gain
                if s:
                    q[ids] += field[j,k]*((1-t)*s)+field[j+1,k]*(t*s)
        q = self.a9.apply(q,plane,angle,params)
        relaxed = self.a10.apply(q,plane,angle,position=position,strength=0)
        prev = self.a11.apply(relaxed,plane,angle,position,strength,params[4])
        return prev

    def _layers(self, base, plane, angle, params, position, strength, carry):
        prev = self.anterior(base,plane,angle,params,position,strength)
        final = self.a12.apply(prev,plane,angle,position,strength,carry,params[4])
        return prev, final

    def pose(self, plane, angle, twist='neutral', params=DEFAULT, position=50, strength=100, carry=100, *, sampled=False):
        # Match the authoring clock independently of the unquantized direct
        # forward solve. Both paths use native A6, never viewer positions.
        if sampled and angle % 5:
            lower = 5 * math.floor(angle / 5)
            t = (angle - lower) / 5
            base = (1-t)*self.forward(plane,lower,twist) + t*self.forward(plane,lower+5,twist)
        else:
            base = self.forward(plane,angle,twist)
        return self._layers(base,plane,angle,params,position,strength,carry)


@lru_cache(maxsize=1)
def reference_rig(body):
    return OriginalRig(body)
