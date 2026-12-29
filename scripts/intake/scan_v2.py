"""试卷扫描增强 V2。按 EXIF 方向解码后的 RGB 进，灰度及几何记录出。"""
import cv2 as cv
import numpy as np

from intake import scan_geometry as geo


def smooth(a,lo,hi):
    t=np.clip((a-lo)/(hi-lo),0,1)
    return t*t*(3-2*t)


def lighting(g,mask):
    """Remove smooth lighting gradients without fitting the shadow field to halftone photos."""
    h,w=g.shape
    k=max(9,int(round(w*.0105))*2+1)
    reduced=(max(12,w//12),max(12,h//12))
    local=cv.morphologyEx(g,cv.MORPH_CLOSE,np.ones((k,k),np.uint8))
    local=cv.GaussianBlur(local,(0,0),k/6.)
    low=cv.resize(local,reduced,interpolation=cv.INTER_AREA)
    field=cv.morphologyEx(low,cv.MORPH_CLOSE,np.ones((17,17),np.uint8))
    paper=cv.resize(mask.astype(np.uint8),reduced,interpolation=cv.INTER_NEAREST)
    missing=((field.astype(float)-low>23)|(paper==0)).astype(np.uint8)
    low=cv.inpaint(low,missing,4,cv.INPAINT_NS)
    ambient=cv.resize(cv.GaussianBlur(low,(0,0),1.0),(w,h),interpolation=cv.INTER_CUBIC).astype(np.float32)
    base=np.maximum(local.astype(np.float32),ambient-4)
    return np.clip(base,55,255)


def protect(ink):
    """Locate dense continuous tones, extended linework and enclosed diagram interiors."""
    h,w=ink.shape
    u=w/1080.
    def kernel(d):
        n=max(1,round(d*u))
        return np.ones((n,n),np.uint8)
    strong=(ink>83).astype(np.uint8)
    density=cv.boxFilter(strong.astype(np.float32),-1,kernel(21).shape)
    dark=(density>.53).astype(np.uint8)
    dark=cv.morphologyEx(dark,cv.MORPH_CLOSE,kernel(15))
    photos=np.zeros_like(strong)
    cnt,labels,stats,_=cv.connectedComponentsWithStats(dark)
    for i,(x,y,a,b,s) in enumerate(stats[1:],1):
        if min(a,b)>27*u and s>1250*u*u:
            photos[y:y+b,x:x+a]=1
    diagram=np.zeros_like(strong)
    edges=(ink>82).astype(np.uint8)
    _,_,stats,_=cv.connectedComponentsWithStats(edges)
    for x,y,a,b,s in stats[1:]:
        if max(a,b)>43*u and min(a,b)>27*u and s>110*u*u and a*b<w*h*.075:
            diagram[y:y+b,x:x+a]=1
            if min(a,b)>32*u and (ink[y:y+b,x:x+a]>50).mean()>.56:
                photos[y:y+b,x:x+a]=1
    # Long narrow marks such as blank lines may not enclose a region.
    long=np.zeros_like(strong)
    for v in (0,1):
        elem=np.ones((1,max(13,round(19*u))),np.uint8)
        seg=cv.morphologyEx((ink>47).astype(np.uint8),cv.MORPH_OPEN,elem if v else elem.T)
        long=cv.max(long,seg)
    diagram=cv.max(diagram,cv.dilate(long,kernel(6)))
    def soften(data):
        return cv.GaussianBlur(cv.dilate(data,kernel(6)).astype(np.float32),(0,0),max(1.2,u*2.4))
    return soften(diagram),soften(photos)


def thin_rules(ink):
    """Support isolated light strokes with sustained contrast along a straight line."""
    k=max(15,round(ink.shape[1]/58)|1)
    seq=np.zeros_like(ink)
    r=k//2
    local=cv.GaussianBlur(ink,(0,0),2.7)
    peaks=cv.dilate(np.maximum(ink-local,0),np.ones((3,3),np.uint8))
    for angle in np.arange(0,180,10):
        x,y=np.rint(r*np.array([np.cos(np.radians(angle)),np.sin(np.radians(angle))])).astype(int)
        ker=cv.line(np.zeros((k,k),np.uint8),(r-x,r-y),(r+x,r+y),1)
        seq=np.maximum(seq,cv.morphologyEx(peaks,cv.MORPH_OPEN,ker))
    return smooth(seq,29,52)*(1-smooth(cv.dilate(ink,np.ones((3,3),np.uint8)),90,153))


def scan(rgb, height=3000):
    h,w=rgb.shape[:2]
    if min(h,w)<250:
        raise ValueError("照片过小")
    g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    borders=geo.boundaries(rgb)
    mask=geo.mask_page(rgb,borders)
    if mask.mean()<.36:
        borders={key:None for key in borders}
        mask=geo.mask_page(rgb,borders)
    field=lighting(g,mask)
    ink=np.clip((1-g/field)*255,0,255).astype(np.float32)
    ink[~mask]=0
    H,size,metrics=geo.mapping(g,ink,mask,height)
    art,photo=protect(ink)
    # A core stroke supports its antialiased edges. Isolated weak texture is suppressed.
    near=cv.dilate(ink,np.ones((7,7),np.uint8))
    support=smooth(near,79,123)
    blur=cv.GaussianBlur(ink,(0,0),.90)
    sharpen=np.clip(ink-blur,-30,40)
    level=ink+sharpen*(.60-.42*photo)
    mean=cv.GaussianBlur(ink,(0,0),2.3)
    center=np.clip(near*.235+.54*mean+29,87,157)
    center= center*(1-.48*art)+(85+.21*mean)*(.48*art)
    spread=86-15*support+21*art
    cutoff=center-spread*.5
    def warp(data,method=cv.INTER_LINEAR):
        return cv.warpPerspective(data,H,size,flags=method,borderValue=0)
    # Float interpolation once, before antialiased soft threshold. No strokes synthesized.
    vicinity=cv.dilate(ink,np.ones((29,29),np.uint8))
    isolated=(1-smooth(vicinity,103,147))*(1-art)
    core=smooth(near,78-14*art+24*isolated,113-22*art+24*isolated)
    # Protect coherent faint rules, including those with no adjacent printed text.
    rule=thin_rules(ink)
    core=np.maximum(core,rule)
    cutoff-=rule*19
    strength=warp(np.minimum((level-cutoff)/spread,core*1.35-.05),cv.INTER_CUBIC)
    black=smooth(strength,-.04,1.04)
    pict=warp(np.clip((ink-26)/202,0,1),cv.INTER_CUBIC)
    blend=warp(photo)
    black=black*(1-blend)+np.clip(pict,0,1)*blend
    black*=warp(mask.astype(np.uint8),cv.INTER_NEAREST)
    black=cv.GaussianBlur(black,(0,0),.61)
    image=np.clip(255.5-255*black,0,255).astype(np.uint8)
    metrics.update(edges=borders,size=list(size),source_size=[w,h],
                   diagram_area=round(float(np.mean(art>.5)),4),
                   photo_area=round(float(np.mean(photo>.5)),4))
    return image,metrics,mask,art,photo
