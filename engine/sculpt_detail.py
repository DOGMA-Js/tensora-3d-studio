"""Anatomical handles and local brushes for native, unposed GNM meshes.

All coordinates below are millimetres. The public pick and stroke vectors, like
the packed GLB, are in metres. A positive model X is the subject's left side.
"""
import numpy as np
from .rig import Pack, correspondence, require
from .runtime import BODY, HEAD
from . import glute

# A handle consists of a key, two display names, a signed limit, a deformation
# field, an optional XYZ offset from the landmark and an optional XYZ falloff.
# The number before the handles is how many are visible in basic mode.
REGIONS = [
 ('skull','두상','Skull','head',3,[
    ('headWidth','머리 폭','Head width',8,'skullWidth'),
    ('crownHeight','정수리 높이','Crown height',10,'crown'),
    ('backDepth','뒤통수 깊이','Back depth',10,'occiput'),
    ('crownWidth','정수리 폭','Crown width',7,'width',(0,26,0),(75,32,85)),
    ('skullLength','머리 앞뒤 길이','Skull length',8,'depth',(0,0,0),(85,56,120)),
    ('occiputHeight','뒤통수 높이','Occiput height',7,'up',(0,-25,-75),(64,40,38)),
    ('templeWidth','관자놀이 폭','Temple width',5,'width',(62,-35,30),(22,29,29))]),
 ('forehead','이마','Forehead','head',2,[
    ('foreheadProjection','이마 돌출','Forehead projection',5,'forward'),
    ('foreheadWidth','이마 폭','Forehead width',6,'width'),
    ('foreheadSlope','이마 기울기','Forehead slope',4,'tilt'),
    ('foreheadHeight','이마 높이','Forehead height',5,'up',(0,20,0)),
    ('glabellaDepth','미간 돌출','Glabella depth',3,'forward',(0,-18,8),(12,13,20))]),
 ('brows','눈썹','Brows','face',2,[
    ('browHeight','눈썹 높이','Brow height',3,'up'),
    ('browProjection','눈썹뼈 돌출','Brow ridge',3,'forward'),
    ('browInner','눈썹 앞머리','Inner brow',3,'up',(-17,1,6),(9,10,15)),
    ('browOuter','눈썹 꼬리','Brow tail',3,'up',(16,-2,-5),(10,10,17)),
    ('browArch','눈썹 아치','Brow arch',3,'up',(4,4,0),(8,8,16))]),
 ('eyes','눈','Eyes','face',3,[
    ('eyeSpacing','눈 사이 간격','Eye spacing',4,'eyeX'),
    ('eyeHeight','눈 위치','Eye height',3,'eyeY'),
    ('eyeDepth','눈 깊이','Eye depth',3,'eyeZ'),
    ('eyeWidth','눈 가로 폭','Eye width',2,'spanX'),
    ('eyeOpening','눈 뜨임','Eye opening',1.4,'spanY'),
    ('eyeSlant','눈꼬리 각도','Eye slant',2,'slant'),
    ('lowerLid','아랫눈꺼풀 높이','Lower lid',1.5,'up',(0,-5,1),(14,4,8)),
    ('underEye','눈 밑 볼륨','Under-eye volume',2,'forward',(0,-13,1),(17,7,12))]),
 ('nose','코','Nose','face',3,[
    ('noseProjection','코끝 돌출','Tip projection',5,'forward'),
    ('noseWidth','코 폭','Nose width',4,'width',(0,-4,-6),(20,15,21)),
    ('noseLength','코 길이','Nose length',4,'down'),
    ('noseBridge','콧대 높이','Bridge height',4,'forward',(0,19,-9),(10,15,18)),
    ('bridgeWidth','콧대 폭','Bridge width',3,'width',(0,16,-10),(10,14,16)),
    ('noseRoot','코뿌리 깊이','Nasal root',3,'forward',(0,31,-16),(9,10,15)),
    ('nostrilWidth','콧방울 폭','Alar width',3,'width',(14,-9,-14),(8,8,12)),
    ('nostrilHeight','콧방울 높이','Alar height',2.5,'up',(14,-9,-14),(8,8,12)),
    ('noseTipHeight','코끝 높이','Tip height',3,'up',(0,0,0),(10,8,10)),
    ('noseTipWidth','코끝 폭','Tip width',2,'width',(0,0,0),(9,8,9)),
    ('septumHeight','비주 높이','Columella height',2,'up',(0,-12,-8),(5,7,10))]),
 ('cheeks','볼·광대','Cheeks','face',2,[
    ('cheekWidth','광대 폭','Cheekbone width',4,'width'),
    ('cheekVolume','볼 볼륨','Cheek fullness',6,'out',(-10,-30,7),(25,29,24)),
    ('cheekHeight','광대 높이','Cheekbone height',4,'up'),
    ('cheekProjection','앞광대 돌출','Cheek projection',5,'forward',(-12,0,10)),
    ('hollowCheek','볼 패임','Cheek hollow',4,'in',(1,-35,-12),(18,22,20)),
    ('nasolabial','팔자 부위 볼륨','Nasolabial volume',3,'forward',(-29,-29,21),(9,21,14))]),
 ('ears','귀','Ears','face',3,[
    ('earSpread','귀 벌어짐','Ear spread',5,'width'),
    ('earHeight','귀 위치','Ear height',6,'up'),
    ('earLength','귀 길이','Ear length',7,'spanY'),
    ('earDepth','귀 앞뒤 위치','Ear depth',5,'forward'),
    ('earTilt','귀 기울기','Ear tilt',5,'tilt'),
    ('earTip','귀 끝 높이','Ear tip height',9,'up',(3,24,-6),(16,13,20)),
    ('earLobe','귓불 길이','Earlobe length',4,'down',(-3,-24,4),(13,10,15))]),
 ('lips','입·입술','Mouth','face',3,[
    ('lipWidth','입 너비','Mouth width',4,'width'),
    ('lipProjection','입술 돌출','Lip projection',3,'forward'),
    ('lipFullness','입술 두께','Lip fullness',2,'spanY'),
    ('mouthHeight','입 위치','Mouth height',4,'up',(0,0,0),(31,19,23)),
    ('upperLip','윗입술 두께','Upper lip',2,'up',(0,5,4),(18,4,10)),
    ('lowerLip','아랫입술 두께','Lower lip',2,'down',(0,-5,4),(18,4,10)),
    ('lipCorners','입꼬리 높이','Mouth corners',3,'up',(24,0,-6),(10,9,14)),
    ('cupidsBow','입술산 높이','Cupid’s bow',2,'up',(6,7,4),(5,5,8)),
    ('philtrum','인중 깊이','Philtrum depth',2,'back',(0,13,3),(5,7,11))]),
 ('jaw','턱선','Jaw','face',2,[
    ('jawWidth','턱 폭','Jaw width',5,'width'),
    ('jawAngle','턱각 볼륨','Jaw angle',5,'out',(6,7,-18),(21,21,24)),
    ('jawHeight','턱선 높이','Jawline height',5,'up'),
    ('jawDepth','턱선 앞뒤 위치','Jaw depth',4,'forward'),
    ('jowlVolume','아래 볼 볼륨','Jowl fullness',4,'out',(-10,2,23),(17,18,18))]),
 ('chin','턱끝','Chin','face',2,[
    ('chinLength','턱 길이','Chin length',6,'down'),
    ('chinProjection','턱끝 돌출','Chin projection',5,'forward'),
    ('chinWidth','턱끝 폭','Chin width',4,'width',(0,0,0),(22,18,23)),
    ('chinCleft','턱끝 홈','Chin cleft',2,'back',(0,2,9),(5,8,9)),
    ('underChin','턱 밑 볼륨','Under chin',4,'down',(0,-5,-29),(28,18,24))]),
 ('neck','목','Neck','body',2,[
    ('neckWidth','목 폭','Neck width',8,'width'),
    ('neckDepth','목 두께','Neck depth',7,'depth'),
    ('neckFront','목 앞쪽 돌출','Throat',5,'forward',(0,3,48),(27,36,27)),
    ('napeVolume','뒷목 볼륨','Nape',6,'back',(0,8,-45),(36,41,32))]),
 ('shoulders','어깨','Shoulders','body',2,[
    ('shoulderWidth','어깨 폭','Shoulder width',12,'width'),
    ('shoulderHeight','어깨 높이','Shoulder height',12,'up'),
    ('shoulderDepth','어깨 앞뒤 위치','Shoulder depth',10,'forward'),
    ('deltoidSize','어깨근 볼륨','Deltoid size',8,'out',(30,-23,0),(55,65,65)),
    ('trapHeight','승모근 높이','Trapezius height',9,'up',(-72,19,-14),(50,43,60)),
    ('collarDepth','쇄골 돌출','Clavicle definition',5,'forward',(-67,-6,67),(62,24,38))]),
 ('chest','가슴','Chest','body',2,[
    ('chestDepth','가슴 깊이','Chest depth',10,'forward'),
    ('chestWidth','가슴 폭','Chest width',10,'width'),
    ('chestHeight','가슴 높이','Chest height',10,'up'),
    ('pectoralSize','가슴근 볼륨','Pectoral volume',10,'out',(0,10,14),(62,64,55)),
    ('sternumDepth','흉골 돌출','Sternum depth',7,'forward',(-77,15,5),(30,87,49)),
    ('ribWidth','갈비뼈 폭','Rib width',9,'width',(49,-76,-44),(69,72,92))]),
 ('back','등','Back','body',2,[
    ('backWidth','등 폭','Back width',10,'width'),
    ('backVolume','등 두께','Back thickness',10,'back'),
    ('scapulaDepth','견갑골 돌출','Shoulder blade',8,'back',(1,57,0),(56,61,50)),
    ('lumbarArch','허리 아치','Lumbar arch',9,'forward',(-28,-167,12),(84,86,60)),
    ('spineGroove','등 중앙 홈','Spinal groove',5,'forward',(-78,0,0),(22,135,40))]),
 ('abdomen','복부','Abdomen','body',2,[
    ('bellyDepth','배 볼륨','Belly volume',12,'forward'),
    ('abdomenWidth','복부 폭','Abdomen width',10,'width'),
    ('upperAbs','윗배 볼륨','Upper abdomen',9,'forward',(0,60,0),(85,53,61)),
    ('lowerAbs','아랫배 볼륨','Lower abdomen',9,'forward',(0,-60,0),(94,60,71)),
    ('navelDepth','배꼽 깊이','Navel depth',4,'back',(0,0,4),(16,15,26))]),
 ('waist','허리','Waist','body',2,[
    ('waistWidth','허리 폭','Waist width',12,'width'),
    ('waistDepth','허리 두께','Waist depth',10,'depth'),
    ('flankVolume','옆구리 볼륨','Flank volume',10,'out',(0,-28,-14),(43,57,86)),
    ('waistHeight','허리선 높이','Waistline height',10,'up')]),
 ('hips','골반','Hips','body',4,[
    ('hipWidth','골반 폭','Hip width',10,'width'),
    ('hipDepth','골반 두께','Hip depth',12,'depth'),
    ('gluteCleft','엉덩이 골 깊이','Gluteal cleft depth',glute.MAX_MM,'cleft'),
    ('gluteSmooth','엉덩이 다듬기','Smooth glutes',100,'fair'),
    ('gluteDepth','엉덩이 돌출','Glute projection',14,'back',(-59,0,-92),(89,90,68)),
    ('gluteHeight','엉덩이 높이','Glute height',10,'up',(-59,0,-92),(89,92,73)),
    ('hipCrest','골반 위쪽 폭','Hip crest width',9,'width',(-20,61,0),(54,50,82))]),
 ('arms','팔','Arms','body',2,[
    ('upperArmRadius','위팔 굵기','Upper arm size',5,'out'),
    ('forearmRadius','아래팔 굵기','Forearm size',6,'out'),
    ('bicepsVolume','이두근 볼륨','Biceps',6,'forward',(0,0,29),(69,66,42)),
    ('tricepsVolume','삼두근 볼륨','Triceps',6,'back',(0,0,-29),(69,67,43)),
    ('elbowSize','팔꿈치 굵기','Elbow size',5,'out'),
    ('wristSize','손목 굵기','Wrist size',4,'out')]),
 ('hands','손','Hands','body',2,[
    ('palmWidth','손바닥 폭','Palm width',5,'palm'),
    ('handLength','손 길이','Hand length',8,'hand'),
    ('handThickness','손 두께','Hand thickness',3,'out'),
    ('fingerLength','손가락 길이','Finger length',5,'fingers'),
    ('thumbSize','엄지 굵기','Thumb size',2,'out')]),
 ('thighs','허벅지','Thighs','body',2,[
    ('thighRadius','허벅지 굵기','Thigh size',7,'out'),
    ('thighWidth','허벅지 폭','Thigh width',8,'spanX'),
    ('quadVolume','앞 허벅지 볼륨','Quadriceps',9,'forward',(0,0,54),(67,121,61)),
    ('hamstringVolume','뒤 허벅지 볼륨','Hamstrings',8,'back',(0,0,-54),(68,112,63)),
    ('kneeSize','무릎 굵기','Knee size',6,'out'),
    ('kneeDepth','무릎 돌출','Kneecap',5,'forward',(0,0,39),(42,50,42))]),
 ('calves','종아리','Calves','body',2,[
    ('calfRadius','종아리 굵기','Calf size',5,'out'),
    ('calfWidth','종아리 폭','Calf width',6,'spanX'),
    ('calfDepth','종아리 뒤 볼륨','Calf projection',7,'back',(0,14,-39),(48,81,47)),
    ('shinDepth','정강이 돌출','Shin',5,'forward',(0,-2,35),(31,102,45)),
    ('ankleSize','발목 굵기','Ankle size',5,'out')]),
 ('feet','발','Feet','body',2,[
    ('footWidth','발 폭','Foot width',6,'spanX'),
    ('footLength','발 길이','Foot length',9,'toes'),
    ('instepHeight','발등 높이','Instep height',6,'up',(0,26,-8),(42,43,60)),
    ('heelDepth','뒤꿈치 돌출','Heel depth',6,'back'),
    ('toeWidth','발가락 폭','Toe width',5,'spanX')])
]

LIMITS = {row[0]:row[3] for *_,rows in REGIONS for row in rows}
BODY_ONLY = {row[0] for _,_,_,area,_,rows in REGIONS if area=='body' for row in rows}
TOOLS = ('grab','draw','smooth','inflate','pinch','crease','flatten')

def validate(payload,mode):
    require(mode in ('face','body') and type(payload) is dict)
    wrapped='values' in payload or 'strokes' in payload
    if wrapped: require(set(payload)=={'values','strokes'})
    values=payload['values'] if wrapped else payload
    strokes=payload['strokes'] if wrapped else []
    require(type(values) is dict and type(strokes) is list and len(strokes)<=128)
    require((values or strokes) and len(values)<=2*len(LIMITS))
    for key,value in values.items():
        require(type(key) is str)
        name,_,side=key.partition(':')
        require((name==key or (side in ('pos','neg') and name not in values))
                and name in LIMITS and (mode=='body' or name not in BODY_ONLY))
        if name in ('gluteCleft','gluteSmooth'):require(not side)
        if name=='gluteSmooth':require(type(value) in (float,int) and value>0)
        require(type(value) in (int,float) and 0<abs(value)<=LIMITS[name])
    def vector(a):
        return type(a) is list and len(a)==3 and all(type(x) in (float,int) and abs(x)<=8 for x in a)
    for stroke in strokes:
        require(type(stroke) is dict and set(stroke)=={'tool','center','normal','delta','radius','strength','mirror','invert'})
        require(stroke['tool'] in TOOLS and type(stroke['mirror']) is bool and type(stroke['invert']) is bool)
        require(all(vector(stroke[k]) for k in ('center','normal','delta')))
        require(.8<=sum(x*x for x in stroke['normal'])<=1.2)
        require(type(stroke['radius']) in (float,int) and 2<=stroke['radius']<=180)
        require(type(stroke['strength']) in (float,int) and .01<=stroke['strength']<=1)
    return values,strokes

def _layout(v,g,mode,ref):
    """Use each fitted mesh's anatomical regions and its own joint regressor."""
    def mean(name):
        return v[g[name]].mean(0)
    def pair(name):
        p=v[g[name]].copy()
        p[:,0]=np.abs(p[:,0])
        return p.mean(0)
    def bilateral(name):
        l=mean('left_'+name); r=mean('right_'+name)
        return (l+r*[-1,1,1])/2
    tip=v[g['nose_region']]
    tip=tip[tip[:,2].argmax()].copy();tip[0]=0
    ears=pair('ears');eyes=bilateral('eye')
    brow=bilateral('brow_region');brow[1]=max(brow[1],eyes[1]+11)
    head=g['head'] if mode=='body' else np.ones(len(v),bool)
    crown=v[head,1].max()
    chin=mean('chin_region');chin[0]=0
    mouth=(mean('upper_lip')+mean('lower_lip'))/2;mouth[0]=0
    front=mean('forehead_region');front[0]=0
    cheek=bilateral('zygomatic_region')
    regions={
        'skull':([0,crown-56,ears[2]],(80,58,89)),
        'forehead':(front+[0,7,7],(54,27,30)),
        'brows':(brow,(20,10,21)),
        'eyes':(eyes+[0,0,7],(17,9,16)),
        'nose':(tip,(15,16,21)),
        'cheeks':(cheek+[-4,-3,3],(21,20,29)),
        'ears':(ears,(17,33,25)),
        'lips':(mouth,(24,13,19)),
        'jaw':(chin+[50,17,-37],(22,25,41)),
        'chin':(chin,(34,20,32)),
    }
    if mode=='face':return regions,{}
    joints=ref['joint_regressor']@v.astype('f4',copy=False)
    j=dict(zip(ref['joint_names'].tolist(),joints))
    def side(name):
        return (j['left_'+name]+j['right_'+name]*[-1,1,1])/2
    p=j['hips'];neck=j['neck'];spine=j['spine_3'];middle=j['spine_2']
    arm=side('arm');elbow=side('elbow');wrist=side('hand')
    thigh=side('leg');knee=side('knee');foot=side('foot');toe=side('toe_base')
    palm=side('hand_middle_1');finger=side('hand_middle_4')
    h=np.clip(np.ptp(v[:,1])/1700,.65,1.45)
    def at(origin,x,y,z):
        return origin+np.array([x,y,z])*h
    def front(point,search=42):
        # Place small volume controls on the fitted surface, not a fixed
        # distance in front of the spine. Torso depth varies between subjects.
        nearby=(np.abs(np.abs(v[:,0])-point[0])<search)&(np.abs(v[:,1]-point[1])<search)
        if np.any(nearby):point[2]=np.percentile(v[nearby,2],90)
        return point
    regions.update({
        'neck':((neck+mean('chin_region')*[1,1,0])/2,(49,52,65)),
        'shoulders':(arm,(75,66,90)),
        'chest':(front(at(spine,78,41,91)),(91,85,76)),
        'back':(at(spine,78,20,-70),(88,111,69)),
        'abdomen':(front(at(middle,0,-69,101)),(96,81,75)),
        'waist':(at(middle,123,-57,0),(57,79,104)),
        'hips':(at(p,149,-22,0),(72,84,106)),
        'arms':((arm+elbow)/2,(71,73,67)),
        'hands':((wrist+palm*2)/3,(64,63,53)),
        'thighs':((thigh+knee)/2,(81,134,102)),
        'calves':(.56*knee+.44*foot,(59,100,71)),
        'feet':(.32*foot+.68*toe,(51,57,98)),
    })
    extra={
        'gluteCleft':(v[glute.ROWS[glute.PEAK,0]],(14,76,40)),
        'forearmRadius':((elbow+wrist)/2,(71,72,53)),
        'elbowSize':(elbow,(52,51,53)),
        'wristSize':(wrist,(42,38,42)),
        'thumbSize':(side('hand_thumb_3'),(24,29,25)),
        'fingerLength':((palm+finger)/2,(48,51,46)),
        'kneeSize':(knee,(62,58,65)),
        'kneeDepth':(knee,(52,50,49)),
        'ankleSize':(foot,(48,44,51)),
        'heelDepth':(at(foot,0,-20,-44),(48,44,47)),
        'toeWidth':(at(toe,0,2,43),(54,39,55)),
        'footLength':(at(toe,0,4,31),(55,42,73)),
        'handAxis':(finger-wrist)/max(1,np.linalg.norm(finger-wrist)),
        'wrist':wrist,
    }
    return regions,extra


def catalog(source,mode):
    """Report only fitted pick points and public controls, never source images."""
    require(mode in ('body','face'))
    with np.load(BODY if mode=='body' else HEAD,allow_pickle=False) as ref:
        g=dict(zip(ref['vertex_group_names'].tolist(),ref['vertex_groups']>.5))
        v,_=correspondence(Pack(source),mode,ref,g)
        points=v.astype(float)*1000
        layout,extra=_layout(points,g,mode,ref)
    from scipy.spatial import cKDTree
    visible=points[g['skin_exterior']|g['eyes']]
    tree=cKDTree(visible)
    groups=[];anchors=[]
    def pick(group,key,point,radius):
        # Snap to the fitted skin, including each side of an asymmetric mesh.
        near=visible[tree.query(point)[1]]
        anchors.append(dict(group=group,key=key,center=(near/1000).tolist(),radius=radius))
    for ident,label,en,area,basic,rows in REGIONS:
        if ident not in layout:continue
        controls=[dict(key=r[0],label=r[1],en=r[2],limit=r[3],basic=i<basic) for i,r in enumerate(rows)]
        if ident=='hips':
            control=next(c for c in controls if c['key']=='gluteCleft')
            control.update(centered=True,baseMm=glute.neutral(points),limit=glute.capacity(points))
            polish=next(c for c in controls if c['key']=='gluteSmooth')
            polish.update(centered=True,baseMm=0,unit='%')
        groups.append(dict(id=ident,label=label,en=en,area=area,controls=controls))
        origin,radii=layout[ident]
        # Only distinct locations, not every parameter sharing the same pivot.
        locations=[(rows[0][0],origin)]
        for key,_,_,_,_,*detail in rows[1:]:
            center=extra.get(key,(origin,radii))[0]
            pos=np.asarray(center)+(np.asarray(detail[0]) if detail else 0)
            if min(np.linalg.norm(pos-c) for _,c in locations)>min(radii)*.48:
                locations.append((key,pos))
        if ident=='skull':
            locations=[('crownHeight',(0,points[:,1].max(),origin[2])),
                       ('headWidth',np.asarray(origin)+[73,-22,0]),
                       ('backDepth',np.asarray(origin)+[0,-35,-107])]
        elif ident=='eyes':
            locations=[('eyeSpacing',origin),('eyeSlant',origin+[14,0,-1])]
        elif ident=='nose':
            locations=[('noseProjection',origin),('noseWidth',origin+[14,-8,-10]),
                       ('noseBridge',origin+[0,18,-8])]
        radius=int(np.clip(np.mean(radii)*.65,11,35 if area!='body' else 65))
        if ident=='skull':radius=47
        for key,p in locations:
            if key=='gluteCleft':
                pick(ident,key,p,44)
                continue
            pick(ident,key,p,radius)
            if abs(p[0])>2:pick(ident,key,np.asarray(p)*[-1,1,1],radius)
    return {'groups':groups,'anchors':anchors}


def ramp(x,lo,hi):
    r=np.clip((x-lo)/(hi-lo),0.,1.)
    return r*r*(3.-2.*r)


def displace(v,g,mode,ref,payload,normal,average):
    """Construct a displacement from the source. Mirroring never rewrites the source."""
    values,strokes=validate(payload,mode)
    result=np.zeros_like(v)
    if values:
        regions,extra=_layout(v,g,mode,ref)
        x,y,z=v.T;ax=np.abs(x)
        direction=np.tanh(x/6)
        head=g['head'] if mode=='body' else np.ones(len(v),bool)
        skin=g['skin_exterior']
        eyes=g['eyes']
        for ident,_,_,area,_,rows in REGIONS:
            if ident not in regions:continue
            for key,_,_,_,op,*detail in rows:
                # The narrow centre fold is applied after general joint smoothing.
                if op in ('cleft','fair'):continue
                left=values.get(key+':pos',0);right=values.get(key+':neg',0)
                amount=values.get(key)
                if amount is None:
                    if not (left or right):continue
                    # When both halves agree the centre is continuous; a single
                    # side fades to zero at the sagittal plane.
                    if left==right:amount=left
                    else:
                        common=np.sign(left)*min(abs(left),abs(right)) if left*right>0 else 0
                        amount=common+(left-common)*ramp(x,0,6)+(right-common)*ramp(-x,0,6)
                center,sigma=extra.get(key,regions[ident])
                if detail:center=np.asarray(center)+detail[0]
                if len(detail)>1:sigma=detail[1]
                dx=(ax-center[0])/sigma[0];dy=(y-center[1])/sigma[1];dz=(z-center[2])/sigma[2]
                d2=dx*dx+dy*dy+dz*dz
                w=np.exp(-.5*d2)*ramp(d2,12.,6.)
                if area=='body':
                    w*=skin
                    if ident!='neck':w*=~head
                    if ident in ('waist','chest','back','abdomen','hips'):
                        w*=ramp(ax,.182*np.ptp(y),.116*np.ptp(y))
                else:
                    w*=head
                    if ident=='skull':w*=ramp(y,regions['brows'][0][1]-13,regions['brows'][0][1]+23)
                    if ident=='forehead':w*=ramp(y,regions['eyes'][0][1]+4,regions['eyes'][0][1]+29)
                    if op.startswith('eye'):
                        # Move the globe as a unit and carry the surrounding socket.
                        w=np.where(eyes|g['eye_sockets'],1.,np.maximum(w,ramp(d2,5.,.45)))
                    else:
                        w*=~eyes
                        if ident=='ears':w*=ramp(ax,49,71)
                if op=='skullWidth':
                    w=ramp(ax,16,76)*ramp(y,regions['chin'][0][1],regions['ears'][0][1]+10)
                    w*=ramp(z,z[eyes].min(),min(z[eyes].min()-1,regions['ears'][0][2]+18))*head*skin
                    op='width'
                elif op=='crown':
                    w=ramp(y,max(regions['brows'][0][1],y[eyes].max()),y[head].max())*head*skin
                    op='up'
                elif op=='occiput':
                    ez=regions['ears'][0][2]
                    w=ramp(y,regions['chin'][0][1],regions['ears'][0][1]+10)*ramp(z,ez,ez-80)*head*skin
                    op='back'
                w*=amount
                if op in ('out','in'):
                    amount_out=w if op=='out' else -w
                    if area=='face':
                        # The outward field of a cheek must not follow every
                        # change of normal around the lips or the nostrils.
                        result[:,0]+=.64*direction*amount_out
                        result[:,2]+=.77*amount_out
                    else:result+=amount_out[:,None]*normal
                elif op in ('width','eyeX'):result[:,0]+=w*direction
                elif op in ('up','eyeY','down'):result[:,1]+=(-w if op=='down' else w)
                elif op in ('forward','eyeZ','back','toes'):result[:,2]+=(-w if op=='back' else w)
                elif op=='depth':result[:,2]+=w*np.tanh(2*dz)
                elif op=='spanX':result[:,0]+=w*direction*np.tanh(2*dx)
                elif op=='spanY':result[:,1]+=w*np.tanh(2*dy)
                elif op=='slant':result[:,1]+=w*np.tanh(2*dx)
                elif op=='tilt':result[:,2]+=w*np.tanh(2*dy)
                elif op in ('hand','fingers','palm'):
                    axis=extra['handAxis']
                    d=(ax-extra['wrist'][0])*axis[0]+(y-extra['wrist'][1])*axis[1]+(z-extra['wrist'][2])*axis[2]
                    if op=='palm':
                        # Hand width follows the fingers' lateral separation.
                        width=np.array([0.,0.,1.])-axis*axis[2]
                        width/=max(np.linalg.norm(width),1e-6)
                        w*=np.tanh(2*dz)
                        axis=width
                    else:w*=ramp(d,45 if op=='fingers' else 0,120)
                    result[:,0]+=direction*w*axis[0]
                    result[:,1:]+=w[:,None]*axis[1:]
                else:raise ValueError('Unknown handle')
    if strokes:
        _brush(v,result,normal,g['skin_exterior']&~g['eyes'],average,strokes)
    return result


def _brush(v,result,normal,skin,average,strokes):
    """Compact falloff around a dab or swept line on the outward-facing skin.

    A drag is one operation. When reflected footprints overlap at the centre
    their weights are normalised, so pressure never doubles on the seam.
    """
    active=np.flatnonzero(skin)
    sign=np.array([-1.,1.,1.])
    for stroke in strokes:
        p=np.asarray(stroke['center'],float)*1000
        n=np.asarray(stroke['normal'],float)
        n/=np.linalg.norm(n)
        shift=np.asarray(stroke['delta'],float)*1000
        r=stroke['radius'];tool=stroke['tool']
        strength=stroke['strength']*(-1. if stroke['invert'] else 1.)
        steps=(np.ones(3),sign) if stroke['mirror'] else (np.ones(3),)
        current=v+result
        laplace=average(current)-current if tool=='smooth' else None
        move=np.zeros_like(v)
        coverage=np.zeros(len(v))
        length=np.linalg.norm(shift)
        if tool=='grab':shift*=min(1.,.75*r/max(length,1e-6))
        elif length>r*5:shift*=5*r/length
        for mirror in steps:
            center=p*mirror;axis=n*mirror;travel=shift*mirror
            path=np.zeros(3) if tool=='grab' else travel
            # Reject most vertices before distance/normal computation.
            q=current[active]
            inside=np.logical_and(q>=np.minimum(center,center+path)-r,
                                  q<=np.maximum(center,center+path)+r).all(1)
            ids=active[inside]
            if not len(ids):continue
            d=current[ids]-center
            if tool!='grab' and length>1e-6:
                along=np.clip(np.einsum('ij,j->i',d,path)/np.dot(path,path),0.,1.)
                d-=along[:,None]*path
            distance=np.einsum('ij,ij->i',d,d)/(r*r)
            facing=np.einsum('ij,j->i',normal[ids],axis)
            weight=np.maximum(0.,1.-distance)**2*ramp(facing,-.2,.25)
            # A large brush should not dent the far side of a thin limb.
            depth=np.einsum('ij,j->i',d,axis)
            weight*=ramp(np.abs(depth)/r,.82,.4)
            plane=depth[:,None]*axis
            tangent=d-plane
            if tool=='grab':delta=travel
            elif tool=='draw':delta=axis*(.16*r)
            elif tool=='inflate':delta=normal[ids]*(.15*r)
            elif tool=='smooth':delta=np.clip(laplace[ids],-.14*r,.14*r)*.92
            elif tool=='pinch':delta=-tangent*.42
            elif tool=='crease':delta=-tangent*.35-axis*(.12*r)
            elif tool=='flatten':delta=-plane*.90
            else:raise ValueError('Unknown brush')
            move[ids]+=weight[:,None]*delta
            coverage[ids]+=weight
        result+=strength*move/np.maximum(coverage[:,None],1.)
        # Limit the cumulative local pull as well as each individual dab.
        length2=np.einsum('ij,ij->i',result,result)
        over=length2>110**2
        if over.any():result[over]*=(110/np.sqrt(length2[over]))[:,None]
