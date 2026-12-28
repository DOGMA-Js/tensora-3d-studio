"""Bounded edits on native GNM vertex IDs. Preserve the original UV and index buffers."""
import io
import struct
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from .rig import Pack, correspondence, require
from .runtime import BODY, HEAD
from . import sculpt_detail, photo_hull, glute

FACE = {'noseProjection':5, 'noseWidth':4, 'lipProjection':3, 'lipWidth':4,
        'lipFullness':2, 'chinLength':6, 'chinProjection':5, 'jawWidth':5,
        'cheekWidth':4, 'browHeight':3, 'earSpread':5}
TORSO = {'shoulderWidth':12,'waistWidth':12,'hipWidth':10,'chestDepth':10,
         'upperArmRadius':5,'thighRadius':7,'calfRadius':5}
FINISH = {'smoothFace':100,'smoothBody':100,'shadowLift':25,'brightness':15}
GUIDED = dict.fromkeys(photo_hull.KEYS,100)
LIMITS = {**FACE, **TORSO, **FINISH, **GUIDED}
HEAD_SHAPE = {'headWidth':8, 'crownHeight':10, 'backDepth':10, 'foreheadProjection':5}
MANUAL = sculpt_detail.LIMITS

def split_guided(payload):
    require(type(payload) is dict)
    wrapped='values' in payload or 'strokes' in payload
    if wrapped:
        require(set(payload) in ({'values','strokes'},{'values','strokes','traceEars'})
                and type(payload['strokes']) is list)
        if 'traceEars' in payload:
            require(payload['traceEars'] is True and type(payload['values']) is dict
                    and bool({'guideEarL','guideEarR'} & payload['values'].keys()))
    values=payload['values'] if wrapped else payload
    require(type(values) is dict)
    controls={k:v for k,v in values.items() if k not in GUIDED}
    guided={k:v for k,v in values.items() if k in GUIDED}
    if wrapped:controls=dict(values=controls,strokes=payload['strokes']) if controls or payload['strokes'] else {}
    return controls,guided


def validate_manual(values,mode):
    """Local, geometry-only controls. Keep the AI edit protocol independent."""
    plain,guided=split_guided(values)
    if plain or not guided:sculpt_detail.validate(plain,mode)
    for k,v in guided.items():
        require(type(v) in (float,int) and 0<v<=100 and (mode=='body' or k not in photo_hull.BODY_KEYS))

def validate_edits(values, mode):
    require(type(values) is dict and 0<len(values)<=10, 'Choose 1–10 adjustments.')
    for key,value in values.items():
        require(key in LIMITS and (mode=='body' or key not in TORSO and key not in photo_hull.BODY_KEYS and key!='smoothBody'),
                'Unsupported control for this mesh.')
        minimum=0 if key in ('smoothFace','smoothBody','shadowLift') or key in GUIDED else -LIMITS[key]
        require(type(value) in (float,int) and minimum<=value<=LIMITS[key],
                'Adjustment outside the supported range.')
    require(any(values.values()),'Choose a non-zero adjustment.')

def blend(x,lo,hi):
    w=np.clip((x-lo)/(hi-lo),0.,1.)
    return w*w*(3-2*w)

def normals(v,tri):
    a,b,c=v[tri].transpose(1,0,2)
    return np.cross(b-a,c-a)

def vertex_normals(v,tri,areas):
    normal=np.zeros_like(v)
    for i in range(3):np.add.at(normal,tri[:,i],areas)
    normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-10)
    return normal

def sculpt(vertices,tri,g,mode,values,*,manual_ref=None):
    # Positions are in metres. Use the subject's own lip, brow and ear anchors
    # rather than using a fixed height in the studio camera.
    v=vertices.astype('f8')*1000
    edge=np.concatenate([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]])
    adj=coo_matrix((np.ones(len(edge)),(edge[:,0],edge[:,1])),shape=(len(v),len(v))).tocsr()
    adj=adj+adj.T
    count=np.asarray(adj.sum(axis=1)).clip(1)
    def avg(data):return (adj@data)/count
    areas=normals(v,tri)
    if manual_ref is not None:
        normal=vertex_normals(v,tri,areas)
        delta=sculpt_detail.displace(v,g,mode,manual_ref,values,normal,avg)
    else:
        delta=_review_delta(v,tri,g,mode,values,areas,avg)
    # Bound the displacement gradient per edge to avoid a crease at a mask seam.
    for _ in range(2):delta=.8*delta+.2*avg(delta)
    if manual_ref is not None:
        # Neighbour smoothing must not bleed past a deliberately fixed half.
        handles=values.get('values',values)
        if handles and not values.get('strokes'):
            if all(k.endswith(':pos') for k in handles):delta[v[:,0]<=0]=0
            if all(k.endswith(':neg') for k in handles):delta[v[:,0]>=0]=0
    delta[np.linalg.norm(delta,axis=1)<.002]=0
    before=np.einsum('ij,ij->i',areas,areas)
    # Backtrack the edit if a triangle in a thin region would turn inside out.
    step=1.
    if np.any(delta):
        for _ in range(9):
            out=((v+step*delta)/1000).astype('<f4')
            after=normals(out.astype(float)*1000,tri)
            dot=np.einsum('ij,ij->i',areas,after)
            if np.all(dot[before>1e-9]>.15*before[before>1e-9]):break
            step*=.5
        else:raise ValueError('Unsafe triangle displacement.')
    else:out=vertices.copy()
    if manual_ref is not None and mode=='body' and handles.get('gluteCleft'):
        out,applied=glute.adjust(out,tri,handles['gluteCleft'])
        step=min(step,applied)
    if manual_ref is not None and mode=='body' and handles.get('gluteSmooth'):
        out=glute.smooth(out,tri,handles['gluteSmooth']/100.)
    require(np.isfinite(out).all())
    movement=np.linalg.norm((out-vertices)*1000,axis=1)
    return out,dict(moved=int(np.sum(movement>.0001)),maxShiftMm=round(float(movement.max()),4),scale=step)

def _review_delta(v,tri,g,mode,values,areas,avg):
    x,y,z=v.T
    ax=np.abs(x)
    sx=np.tanh(x/12)
    skin=g['skin_exterior']
    head=g['head'] if mode=='body' else np.ones(len(v),bool)
    nose=v[g['nose_region']]
    lips=v[g['upper_lip']|g['lower_lip']]
    lip=lips.mean(0);chin=v[g['chin_region']].mean(0)
    brows=v[g['left_brow_region'] | g['right_brow_region']].mean(0)
    ears=v[g['ears']].mean(0)
    tip=nose[np.argmax(nose[:,2])]
    delta=np.zeros_like(v)
    def bump(d,r):return np.exp(-.5*(d/r)**2)
    def around(center,w,h,d):
        return bump(x-center[0],w)*bump(y-center[1],h)*bump(z-center[2],d)
    def get(key):return values.get(key,0)
    if any(key in values for key in HEAD_SHAPE):
        # Use the fitted skull rather than the bounding box of the entire head
        # mesh, which also contains a neck and a broad shoulder seam.
        brow_line=max(brows[1],y[g['eyes']].max())
        height=max(y[head].max()-brow_line,1.)
        crown=(y-brow_line)/height
        above_neck=blend(y,chin[1],ears[1]+10)
        # Width follows the side walls and tapers before the eye sockets.
        socket=z[g['eyes']].min()
        lateral=blend(ax,16,76)*blend(z,socket,min(socket-1,ears[2]+18))
        delta[:,0]+=get('headWidth')*sx*above_neck*lateral
        delta[:,1]+=get('crownHeight')*blend(crown,0,1)
        delta[:,2]-=get('backDepth')*above_neck*blend(z,ears[2],ears[2]-80)
        forehead=v[g['forehead_region']].mean(0)
        delta[:,2]+=get('foreheadProjection')*blend(crown,0,.28)*around(forehead,55,33,34)
    # Continuous displacement fields also move adjacent lip and mouth vertices.
    noseMask=around(tip,15,17,22)
    delta[:,2]+=get('noseProjection')*noseMask
    delta[:,0]+=get('noseWidth')*np.tanh(x/13)*around(tip,20,15,21)
    mouth=around(lip,22,12,18)
    delta[:,2]+=get('lipProjection')*mouth
    delta[:,0]+=get('lipWidth')*np.tanh((x-lip[0])/17)*around(lip,30,12,21)
    delta[:,1]+=get('lipFullness')*np.tanh((y-lip[1])/5)*mouth
    lower=around(chin,40,19,35)
    delta[:,1]-=get('chinLength')*lower
    delta[:,2]+=get('chinProjection')*lower
    delta[:,0]+=get('jawWidth')*sx*bump(ax-48,21)*bump(y-chin[1]-17,24)*bump(z-chin[2]+38,42)
    delta[:,0]+=get('cheekWidth')*sx*bump(ax-53,20)*bump(y-lip[1]-32,22)*bump(z-lip[2]+35,32)
    delta[:,1]+=get('browHeight')*bump(ax-32,21)*bump(y-brows[1],10)*bump(z-brows[2],24)
    delta[:,0]+=get('earSpread')*sx*bump(y-ears[1],32)*bump(z-ears[2],23)*blend(ax,53,85)
    delta[~head]=0
    if mode=='body':
        # Relative bands follow a T-pose at the reconstructed stature.
        height=np.ptp(y);t=(y-y.min())/height;u=ax/height
        body=skin&~head
        trunk=body*blend(u,.195,.11)
        delta[:,0]+=sx*trunk*(get('shoulderWidth')*bump(t-.814,.043)*blend(u,.025,.084)
                              +get('waistWidth')*bump(t-.607,.042)
                              +get('hipWidth')*bump(t-.507,.047))
        delta[:,2]+=get('chestDepth')*trunk*bump(t-.719,.045)*blend(z/height,.004,.069)
    if mode=='body' and any(get(k) for k in ('upperArmRadius','thighRadius','calfRadius')):
        normal=vertex_normals(v,tri,areas)
        radial=(get('upperArmRadius')*bump(u-.208,.048)*bump(t-.81,.05)
                +blend(u,.013,.04)*blend(u,.17,.112)*(
                    get('thighRadius')*bump(t-.389,.061)+get('calfRadius')*bump(t-.178,.051)))
        delta+=normal*(radial*body)[:,None]
    if get('smoothFace') or get('smoothBody'):
        # A light two-pass Taubin filter keeps the silhouette and fine features.
        protect=g['ears']|g['upper_lip']|g['lower_lip']|g['nose_region']|g['eyes']
        weight=np.where(head,get('smoothFace'),get('smoothBody'))/100
        weight*=skin&~protect
        for _ in range(2):
            c=v+.44*(avg(v)-v)
            c-=.45*(avg(c)-c)
            delta+=np.clip(c-v,-.28,.28)*weight[:,None]
    return delta

def tone(pack,values):
    lift=values.get('shadowLift',0)/100
    gain=1+values.get('brightness',0)/100
    if lift==0 and gain==1:return False
    # Modify the first (skin or body) atlas only. Preserve alpha and all UVs.
    desc=pack.doc['images'][0]
    require(desc.get('mimeType')=='image/png')
    view=pack.doc['bufferViews'][desc['bufferView']]
    start=view.get('byteOffset',0);end=start+view['byteLength']
    with Image.open(io.BytesIO(pack.data[start:end]),formats=['PNG']) as im:
        require(im.mode in ('RGB','RGBA') and im.width*im.height<=32*1024*1024)
        lut=[round(255*min(1.,max(0.,gain*(x+lift*4*x*(1-x)**2)))) for x in (i/255 for i in range(256))]
        updated=im.point(lut*3+(list(range(256)) if im.mode=='RGBA' else []))
        buf=io.BytesIO();updated.save(buf,format='PNG',compress_level=3)
    png=buf.getvalue()
    # Keep downstream accessor alignment, even when the old PNG ended mid-word.
    diff=len(png)-view['byteLength']
    pad=(-diff)%4
    pack.data[start:end]=png+bytes(pad)
    view['byteLength']=len(png)
    for block in pack.doc['bufferViews']:
        if block.get('byteOffset',0)>=end:block['byteOffset']+=diff+pad
    return True

def _geometry(pack,ref,mode,values,source,*,manual=False):
    groups=dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
    tri=ref['triangles']
    v,maps=correspondence(pack,mode,ref,groups)
    plain,guided=split_guided(values)
    if plain:
        changed,info=sculpt(v,tri,groups,mode,plain,manual_ref=ref if manual else None)
    else:
        changed,info=v,dict(scale=1.,moved=0,maxShiftMm=0.)
    if guided:
        guide=photo_hull.get(source,mode,trace_ears=values.get('traceEars',False))
        changed,step=guide.deform(changed,guided)
        dist=np.linalg.norm((changed-v)*1000,axis=1)
        info.update(moved=int((dist>.0001).sum()),maxShiftMm=round(float(dist.max()),4),
                    scale=min(step,info['scale']))
    n=vertex_normals(changed,tri,normals(changed,tri)) if info['moved'] else None
    return groups,tri,maps,changed,n,info

def manual_preview(source,mode,values,*,detail_key=None,hair_preview=None):
    """Return the same UV-split coordinates as the saved copy, without textures."""
    validate_manual(values,mode)
    pack=Pack(source)
    head_shift=None
    with np.load(BODY if mode=='body' else HEAD,allow_pickle=False) as ref:
        groups,_,maps,changed,n,info=_geometry(pack,ref,mode,values,source,manual=True)
        if hair_preview is not None:
            orig,_=correspondence(pack,mode,ref,groups)
            head_mask=groups['head'] if mode=='body' and 'head' in groups else groups['skin']
            head_shift=(changed[head_mask]-orig[head_mask]).mean(axis=0).astype('<f4')
    require(info['moved'],'No visible change.')
    chunks=[struct.pack('<4sf',b'SCP1',info['scale'])]
    if detail_key is not None:
        from .forefoot import surface
        detail=surface(changed,n)
        join_ids, join_xyz, join_normals=detail['join']
        changed[join_ids]=join_xyz
        n[join_ids]=join_normals
    for key,indices in maps.items():
        chunks.append(struct.pack('<II',key,len(indices)))
        chunks.append(changed[indices].astype('<f4',copy=False).tobytes())
        chunks.append(n[indices].astype('<f4',copy=False).tobytes())
    if detail_key is not None:
        chunks.extend([struct.pack('<II',detail_key,len(detail['xyz'])),
                       detail['xyz'].tobytes(),detail['normal'].tobytes()])
    if hair_preview is not None:
        hair_path,hair_key=hair_preview
        hair_pack=Pack(hair_path)
        hair_prim=next(p for p in hair_pack.doc['meshes'][0]['primitives'] if p['attributes'].get('POSITION')==hair_key)
        hair_xyz=hair_pack.read(hair_key).astype('<f4',copy=False)
        hair_nrm=hair_pack.read(hair_prim['attributes']['NORMAL']).astype('<f4',copy=False)
        # Keep hair anchored to rigid head shift during interactive drag; save re-drapes Hair V10 cleanly.
        hair_xyz=np.ascontiguousarray(hair_xyz+head_shift,dtype='<f4')
        chunks.extend([struct.pack('<II',hair_key,len(hair_xyz)),hair_xyz.tobytes(),hair_nrm.tobytes()])
    return b''.join(chunks)

HIP_CONTROLS={'gluteSmooth','gluteCleft','gluteDepth','gluteHeight','hipWidth','hipDepth','hipCrest','guideHip','guideWaist','guideThigh'}

def align_hips(values,mode):
    return mode=='body' and not values.get('surface') and any(
        k.partition(':')[0] in HIP_CONTROLS for k in values.get('values',values))


def write_copy(src,dest,mode,values,*,manual=False,guide_source=None,pending_ears=()):
    if manual:validate_manual(values,mode)
    else:validate_edits(values,mode)
    pack=Pack(src)
    with np.load(BODY if mode=='body' else HEAD,allow_pickle=False) as ref:
        origin=guide_source or src
        groups,tri,maps,changed,n,info=_geometry(pack,ref,mode,values,origin,manual=manual)
        if info['moved']:
            written=set()
            for mesh in pack.doc['meshes']:
                for primitive in mesh['primitives']:
                    attrs=primitive['attributes'];key=attrs['POSITION']
                    for field,data in [('POSITION',changed),('NORMAL',n)]:
                        idx=attrs[field]
                        if idx in written:continue
                        remapped=data[maps[key]]
                        a=pack.doc['accessors'][idx];block=pack.doc['bufferViews'][a['bufferView']]
                        offset=block.get('byteOffset',0)+a.get('byteOffset',0)
                        require(a['componentType']==5126 and a['count']==len(remapped) and a['type']=='VEC3')
                        pack.data[offset:offset+remapped.nbytes]=remapped.astype('<f4',copy=False).tobytes()
                        if field=='POSITION':
                            a.update(min=remapped.min(0).tolist(),max=remapped.max(0).tolist())
                        written.add(idx)
        _,guided=split_guided(values)
        projected=False
        if guided:
            from .photo_reproject import reproject
            guide=photo_hull.get(origin,mode,trace_ears=values.get('traceEars',False))
            if pending_ears:
                if any(k.startswith('guideEar') for k in guided):
                    require(values.get('traceEars') is True,'귀 윤곽을 다시 확인한 뒤 저장해 주세요.')
                completed=[]
                projected=reproject(pack,maps,guide,changed,guided,pending=pending_ears,completed=completed)
                info['projectedEars']=completed
            else:
                projected=reproject(pack,maps,guide,changed,guided)
        if manual and align_hips(values,mode):
            from . import waistband
            projected=waistband.update(pack,maps,origin,changed) or projected
        info['textureChanged']=projected if manual else tone(pack,values) or projected
        if projected and (origin.parent/'region-mask.png').is_file():
            from .region import preserve_selection
            preserve_selection(origin,pack)
        require(info['moved'] or info['textureChanged'],'No visible change.')
        pack.save(dest/'model.glb')
        with (dest/'model.obj').open('x',encoding='ascii',newline='\n') as stream:
            np.savetxt(stream,changed,fmt='v %.8f %.8f %.8f')
            np.savetxt(stream,tri+1,fmt='f %d %d %d')
        # Validate the saved UV-split mesh against the exact GNM topology.
        reread=Pack(dest/'model.glb')
        verified,_=correspondence(reread,mode,ref,groups)
        require(np.array_equal(verified,changed))
    return info
