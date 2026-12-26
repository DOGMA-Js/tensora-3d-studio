"""Photo coverage before diffusion, and final foreground-over-underlay blend."""
import cv2
import numpy as np


def _ramp(x,lo,hi):
    u=np.clip((x-lo)/(hi-lo),0.,1.)
    return u*u*(3.-2.*u)


def photo_over(background,photo,opacity):
    """Straight alpha. A fully observed pixel must be byte-identical to the photo."""
    a=opacity[...,None]
    return photo*a+background*(1.-a)


class PhotoLayer:
    def __init__(self,raw,margins,size,points,steps):
        self.raw=raw
        self.margins=margins
        self.steps=steps
        x,y,_=points.T
        self.fine=np.maximum(_ramp(abs(x),365.,397.),_ramp(y,913.,959.))
        self.opacity=np.zeros((size,size),np.uint8)

    def vertex_support(self,cameras):
        # Camera weights include a small silhouette floor for colour diffusion.
        # Its extrapolated pixels cannot pin the skin or block the underlay.
        support=self.raw.copy()
        for j,(xy,_,_) in enumerate(cameras):
            x,y=np.rint(xy).astype(int).T
            h,w=self.margins[j].shape
            margin=self.margins[j][y.clip(0,h-1),x.clip(0,w-1)]
            margin=np.where((x>=0)&(x<w)&(y>=0)&(y<h),margin,0.)
            support[:,j]*=_ramp(margin,.6,3.)
        return support

    def visibility(self,slot,faces,bary,remap):
        # Normalized camera weights sum to one even where all cameras missed.
        # Use the original, depth-tested incidence and the actual sample point
        # inside the eroded foreground. Padded colours have no coverage.
        support=np.einsum('ij,ij->i',bary,self.raw[:,slot][faces])
        margin=cv2.remap(self.margins[slot],remap,None,cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT).ravel()[:len(faces)]
        # A full-body camera often sees several fingers or toes as just
        # one edge. Only trust small features if the source resolves them.
        fine=np.einsum('ij,ij->i',bary,self.fine[faces])
        # A foreshortened but unobstructed view deep inside the silhouette
        # still owns the photo. Demand stronger evidence at its outer rim.
        threshold=.18-.12*_ramp(margin,3.5,7.)
        broad=_ramp(support,.012,threshold)*_ramp(margin,.6,4.)
        resolved=_ramp(support,.12,.65)*_ramp(margin*self.steps[slot],6.,14.)
        return broad+fine*(resolved-broad)

    def store(self,yy,xx,mass):
        # A tiny diffused secondary view should not puncture an opaque front.
        self.opacity[yy,xx]=np.rint(255.*_ramp(mass,.025,.93)).astype(np.uint8)

    def composite(self,base,photo):
        # Finish all preset passes (including hands and feet) first. Pin clear
        # photo pixels exactly, and blend only within the transition band.
        for top in range(0,len(base),96):
            a=self.opacity[top:top+96]
            bg=base[top:top+96]
            fg=photo[top:top+96]
            clear=a==255
            bg[clear]=fg[clear]
            edge=(a>0)&~clear
            if edge.any():
                bg[edge]=np.rint(photo_over(bg[edge],fg[edge],a[edge].astype('f')/255.)).astype('uint8')
