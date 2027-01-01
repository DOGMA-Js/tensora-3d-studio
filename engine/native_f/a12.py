"""Load the additive A-12 layer after A-11 F on the matching native GNM v4 reference."""
from pathlib import Path
import hashlib
import numpy as np

def digest(a,dt):
    return hashlib.sha256(np.ascontiguousarray(a,dtype=dt).tobytes()).hexdigest()

def export(m,output):
    with np.load(Path(__file__).with_name('link.npz'),allow_pickle=False) as link:
        native=link['ids'][m.ids['twelve']]
        assert native.min()>=0 and native.max()<37105 and len(native)==len(np.unique(native))
        np.savez_compressed(output,ids=native.astype('<i4'),delta=m.fields['twelve'],
                            motions=m.h['motions'],unit=m.h['twelve']['unit'],
                            rest_hash=link['rest_hash'],face_hash=link['face_hash'])

def add(p,ids,data,unit,motion_index,angle,position,strength,carry,contour):
    if not 0<=angle<=180 or not 0<=position<=100 or not 0<=strength<=130 or not 0<=carry<=125 or not 0<=contour<=150:
        raise ValueError('A-12 angle or slider outside viewer range')
    t=position/25
    j=min(3,int(t))
    g=[1,carry*.01,0,0,0,0,0]
    g[2+j]=(1-(t-j))*strength*.01*contour*.01
    g[3+j]=(t-j)*strength*.01*contour*.01
    frame=min(35,int(angle/5))
    f=angle/5-frame
    k=frame+37*motion_index
    for i,v in enumerate(g):
        if v:
            step=unit*v
            p[ids]+=data[k,i]*((1-f)*step)+data[k+1,i]*(f*step)
    return p

class MedialSheet:
    """Body-local metres. Supply a fresh A-11 pose with matching settings per call."""
    def __init__(self,rest,faces,path=None):
        with np.load(path or Path(__file__).with_name('a12_f.npz'),allow_pickle=False) as z:
            if np.shape(rest)!=(37105,3) or np.shape(faces)!=(74000,3):
                raise ValueError('Expected native GNM Body v4 topology')
            if digest(rest,'<f4')!=str(z['rest_hash']) or digest(faces,'<i4')!=str(z['face_hash']):
                raise ValueError('Reference mesh or vertex order differs. Refit the field.')
            self.ids=z['ids']
            self.delta=z['delta']
            self.unit=float(z['unit'])
            self.motions=z['motions'].tolist()
    def apply(self,posed_a11,motion,degrees,position=50,strength=100,carry=100,contour=100):
        q=np.array(posed_a11,dtype='f4',copy=True)
        if q.shape!=(37105,3) or not np.isfinite(q).all():
            raise ValueError('Supply the finite native A-11 pose in metres')
        return add(q,self.ids,self.delta,self.unit,self.motions.index(motion),degrees,
                   position,strength,carry,contour)
