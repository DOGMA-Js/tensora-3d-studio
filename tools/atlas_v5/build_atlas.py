"""Usage: python build_atlas.py <shape-kit> <models/v4_0/gnm_body.npz> <output.npz>.
Place recover_map.py beside this script. No project input or example photos are read.
"""
import hashlib
from pathlib import Path
import sys

import numpy as np

from recover_map import recover, boundary_ids


def encode(p):
    q = np.rint(p*100000)
    assert abs(q).max() < 32768
    return q.astype('<i2')


def main(kit, body, out):
    sys.path.insert(0,str(kit/'python'))
    from shape_atlas import ShapeAtlas, FILES
    atlas=ShapeAtlas(kit/'assets')
    assert tuple(FILES)==('Bell','Upper','Shallow','Conical','Wide','Outward','Slender',
                          'Low','Asym','Round','Teardrop')
    with np.load(body,allow_pickle=False) as model:
        template=model['template_vertex_positions'].astype(float)
        faces=model['triangles'].astype('<i4')
        assert hashlib.sha256(faces.tobytes()).hexdigest() == 'c858a19e18ab59247776a77d04437666640def8471dd0b4388d9349c796b9aad'
        a2n,_=recover(atlas.base_m,atlas.faces,template,faces,boundary_ids(kit/'assets'))
        n2a=np.argsort(a2n)
        native=atlas.base_m[n2a]
        x,y,z=native.T
        ids=np.flatnonzero((abs(x)<.19)&(y>1.14)&(y<1.438)&(z>.023))
        torso=np.flatnonzero((abs(x)<.21)&(y>1.00)&(y<1.508)&(z>-.14))
        joints=model['joint_names'][model['skinning_weights'].argmax(0)[ids]]
        allowed=np.isin(joints,['spine_2','spine_3'])

    def target(key,s=1,**kw):
        return atlas.delta(key,s,**kw)[n2a[ids]]
    main=np.stack([target(k) for k in FILES])
    rise=np.stack([target(k,2) for k in FILES])-main
    shrink=np.stack([target(k,.55) for k in FILES])-main
    custom=target('Round',spacing=-.42,upper=.82,lift=.38)
    slider_profiles=('Upper','Teardrop','Conical','Wide','Round')
    sliders=np.stack([np.mean([target(k,**{key:t})-target(k) for k in slider_profiles],axis=0)
                      for key in ('spacing','upper','lift') for t in (1,-1)])
    np.savez_compressed(out,allowed=allowed,ids=ids.astype('<u2'),torso=torso.astype('<u2'),
             reference=encode(native[ids]-[0.,1.27,.08]),profiles=encode(main),
             grow=encode(rise),shrink=encode(shrink),custom=encode(custom),sliders=encode(sliders))
    print(len(ids),len(torso),hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':
    main(*(Path(x) for x in sys.argv[1:]))
