"""Load recalculated A2/A3 endpoints for the original GNM v4 APose only."""
import hashlib
from dataclasses import replace
from pathlib import Path
import numpy as np

def require(test, reason):
    if not test:
        raise ValueError(reason)

def digest(a, dtype):
    return hashlib.sha256(np.ascontiguousarray(a, dtype=dtype).tobytes()).hexdigest()

def attach_reference(g, rest, track_a):
    """Call between Track A and build_shoulder_a4(). Returns a new rig."""
    from .contracts import AxillaProfile, AxillaSurface
    require(all(getattr(track_a,k) is None for k in
            ('axilla_a2','axilla_a2_four','axilla_a3','shoulder_a4','shoulder_a5','shoulder_a6')),
            'Expected clean Track A. Do not stack profiles.')
    path = Path(__file__).with_name('a23_reference.npz')
    require(hashlib.sha256(path.read_bytes()).hexdigest()=='1477e5ae24bbfeea4b34f5d3b77466b5eeb5af88a710c583efdc31ff30065b40','Profile file changed')
    with np.load(path, allow_pickle=False) as z:
        require(rest.shape==(37105,3) and g.triangles.shape==(74000,3),'Wrong topology')
        require(digest(rest,'<f4')==str(z['rest_hash']) and
                digest(g.triangles,'<i4')==str(z['face_hash']),'APose or topology mismatch. Refit separately.')
        require(np.array_equal(track_a.joint_names,z['names']) and
                np.array_equal(track_a.joint_parents,z['parents']),'Joint order differs')
        require(track_a.weights.shape==(108,37105) and np.isfinite(track_a.weights).all(),'Track A weights')
        require(np.allclose(track_a.joint_positions,z['joints'],rtol=0,atol=1e-7),'Track A bind mismatch')
        def get(name, cls):
            fields={key.split('__')[1]:z[key] for key in z.files if key.startswith(name+'__')}
            for k in ('strength','outward'):
                if k in fields: fields[k]=float(fields[k])
            return cls(**fields)
        a2=get('axilla_a2',AxillaProfile)
        four=get('axilla_a2_four',AxillaProfile)
        a3=get('axilla_a3',AxillaSurface)
    return replace(track_a,axilla_a2=a2,axilla_a2_four=four,axilla_a3=a3,
         metadata={**track_a.metadata,'axilla_a2_vertices':len(a2.vertices),
         'axilla_a2_vertices_four':len(four.vertices),'axilla_a2_runtime':True,
         'axilla_a3_runtime':True,'axilla_a3_vertices':len(a3.vertices)})
