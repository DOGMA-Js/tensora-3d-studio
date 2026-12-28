"""Ear-tip registration in an oriented profile. All distances are in model mm."""
import cv2
import numpy as np
from PIL import Image


def profile_tip(path, cam, root, predicted_y, sign):
    """Intersect supported helix edges, including when the tip lies inside the skull."""
    if cam is None or path is None:
        return None
    with Image.open(path,formats=['PNG']) as image:
        image.thumbnail((1280,1280),Image.Resampling.LANCZOS)
        grey=np.asarray(image.convert('L'))
    if grey.shape!=cam.mask.shape:
        return None
    # Both ears point to increasing x in this local frame.
    scale=min(640./grey.shape[1],2.)
    mirror=sign<0
    def sx(u):
        return (grey.shape[1]-1-u if mirror else u)*scale
    def to_world(u,t):
        y=cam.height-(t/scale-cam.top)/cam.scale
        px=grey.shape[1]-1-u/scale if mirror else u/scale
        return np.array([y,(cam.centre_at(y)-px)/cam.s/cam.scale])
    if mirror:grey=grey[:,::-1]
    img=cv2.resize(grey,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    img=cv2.GaussianBlur(img,(3,3),.8)
    mm=cam.scale*scale
    base_x,base_y=cam.px(*root)
    base_x,base_y=sx(base_x),base_y*scale
    expected=(cam.top+cam.scale*(cam.height-predicted_y))*scale
    segments=cv2.createLineSegmentDetector().detect(img)[0]
    if segments is None:return None
    upper=[];lower=[]
    for x,y,u,t in segments.reshape(-1,4).astype(float):
        if u<x:x,y,u,t=u,t,x,y
        if u-x<2.5*mm or not base_x+5*mm<u<base_x+148*mm:continue
        if x<base_x-25*mm or not expected-23*mm<t<expected+25*mm:continue
        length=np.hypot(u-x,y-t)
        if length<8*mm:continue
        slope=(y-t)/(u-x)
        seg=(u,t,slope,length,x,y)
        if .09<slope<1.35 and length>15*mm:upper.append(seg)
        if .45<slope<5:lower.append(seg)
    candidates=[]
    for u,t,m,a,x,y in upper:
        for r,s,n,b,h,j in lower:
            angle=np.arctan(n)-np.arctan(m)
            if not .24<angle<1.32:continue
            # Reject extrapolations to the far side of the cranium. The two
            # observed edges must meet at their ends, not merely if extended.
            tip_x=(s+n*r-t-m*u)/(n-m)
            tip_y=t-m*(tip_x-u)
            gap_a=np.hypot(tip_x-u,tip_y-t)/mm
            gap_b=np.hypot(tip_x-r,tip_y-s)/mm
            if gap_a>8 or gap_b>11:continue
            if not (base_x+10*mm<tip_x<base_x+145*mm and tip_y<base_y-6*mm):continue
            dy=abs(tip_y-expected)/mm
            if dy>22 or x>base_x+80*mm:continue
            score=min(a/mm,50)+.68*min(b/mm,38)-1.4*gap_a-gap_b-.95*dy
            if score<13:continue
            # Use where the two measured edges end for rounded tips.
            end=np.array([u,t])*.42+np.array([r,s])*.22+np.array([tip_x,tip_y])*.36
            candidates.append((score,to_world(*end),to_world(x,y),to_world(h,j),end))
    if not candidates:return None
    candidates.sort(key=lambda row:row[0],reverse=True)
    score,tip,outer,inner,end=candidates[0]
    if any(q[0]>.88*score and np.linalg.norm(q[1]-tip)>12 for q in candidates[1:]):
        return None
    # An exposed point has a short local peak on the silhouette. Use it only
    # close to the observed convergence, never the global back of the head.
    mask=cam.mask[:,::-1] if mirror else cam.mask
    y,x=np.nonzero(mask)
    near=(abs(y*scale-end[1])<9*mm)&(abs(x*scale-end[0])<12*mm)
    if near.any():
        out=x[near].max()
        strip=y[near][x[near]>=out-1]
        if (out*scale-end[0]<11*mm and np.ptp(strip)<5*cam.scale and
                abs(np.median(strip)*scale-end[1])<6*mm):
            tip=to_world(out*scale,np.median(strip)*scale)
    # A recessed tip is an internal corner, not part of the silhouette.
    # Snap only to a strong corner within a few mm of the edge intersection.
    if not near.any() or x[near].max()*scale-end[0]>=11*mm:
        radius=max(5,round(7.5*mm))
        left=max(0,round(end[0])-radius)
        top=max(0,round(end[1])-radius)
        patch=img[top:top+2*radius+1,left:left+2*radius+1]
        if min(patch.shape)>=7:
            corners=cv2.goodFeaturesToTrack(patch,1,.1,3,blockSize=5)
            if corners is not None:
                peak=corners.reshape(2)+[left,top]
                if np.linalg.norm(peak-end)<7*mm:
                    tip=to_world(*peak)
    # Locate the lobe below the fitted opening using a downward luminance
    # transition. Ignore flat patches and keep the native anchor if ambiguous.
    dx=round(9*mm)
    lx=int(round(base_x))
    lo=max(0,int(base_y+14*mm))
    hi=min(len(img),int(base_y+46*mm))
    patch=img[lo:hi,max(0,lx-dx):lx+dx+1]
    lobe=root[1]-27.
    if min(patch.shape)>5:
        contrast=np.median(np.abs(cv2.Sobel(patch,cv2.CV_32F,0,1)),axis=1)
        if contrast.max()>4:
            lobe=to_world(base_x,lo+int(contrast.argmax()))[0]
    return tip,outer,inner,lobe


def influence(vertices,mask,rim,peak,score,low,trace):
    """Shape the shaft within the observed wedge. Pin root and lower lobe."""
    tip,upper,lower,lobe=trace
    ids=np.flatnonzero(mask)
    y,z=vertices[ids,1:].T
    base=np.clip((score[ids]-low)/(score[peak]-low),0.,1.)
    # Use the measured slopes to control taper, independent of ear length.
    near=np.maximum(1.,np.array([upper[1],lower[1]])-tip[1])
    a,b=np.clip((tip[0]-np.array([upper[0],lower[0]]))/near,0.,6.)
    taper=np.clip(1.8-.48*(np.arctan(b)-np.arctan(a)),1.15,1.8)
    fade=np.clip((y-lobe)/max(12.,vertices[peak,1]-lobe),0.,1.)
    weight=base**taper * np.minimum(1.,fade*1.9)
    # Limit how far each helix vertex may travel before crossing either
    # traced edge. The primary handle always reaches the measured tip.
    dy,dz=tip-vertices[peak,1:]
    for slope,sense in [(a,1.),(b,-1.)]:
        rate=sense*(dy+slope*dz)
        if rate>1.e-6:
            slack=3.-sense*(y-tip[0]+slope*(z-tip[1]))
            weight=np.minimum(weight,np.maximum(0.,slack/rate))
    field=np.zeros(len(vertices))
    field[ids]=weight
    field[rim]=0.
    field[peak]=1.
    return field
