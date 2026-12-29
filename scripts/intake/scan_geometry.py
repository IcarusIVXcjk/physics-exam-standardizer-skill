"""Find partial page borders and estimate print baselines from the photo alone."""
import cv2 as cv
import numpy as np


def fit_line(x, y, eps, nmin):
    if len(x)<nmin:
        return None
    # Deterministic consensus, independently for each side.
    i,j=np.triu_indices(len(x),1)
    use=np.abs(x[i]-x[j])>.20
    if not use.any():
        return None
    i,j=i[use],j[use]
    a=(y[j]-y[i])/(x[j]-x[i])
    b=y[i]-a*x[i]
    score=np.abs(y[:,None]-x[:,None]*a-b)
    keep=score[:,np.argmin(np.minimum(score,eps).sum(axis=0))]<eps
    if keep.sum()<nmin or np.ptp(x[keep])<.36:
        return None
    a,b=np.polyfit(x[keep],y[keep],1)
    return [float(b),float(a),int(keep.sum())]


def edge(planes, reference, vertical, end):
    """Samples are taken inward from each edge. Missing sides stay on the frame."""
    g=planes.transpose(1,0,2) if vertical else planes
    if end:
        g=g[::-1]
    length,w=g.shape[:2]
    points=[]
    span=int(length*.27)
    for frac in np.linspace(.12,.88,65):
        c=int(frac*w)
        t=max(3,w//120)
        p=g[:span,c-t:c+t].mean(axis=1,dtype=np.float32)
        # Compare local colour and luminance on either side of the candidate edge.
        d=max(5,round(length*.006))
        A=p[:-2*d]
        B=p[2*d:]
        chroma=np.linalg.norm(A[:,1:]-B[:,1:],axis=1)
        lum=np.abs(A[:,0]-B[:,0])
        dist_a=np.linalg.norm(A[:,1:]-reference[1:],axis=1)
        dist_b=np.linalg.norm(B[:,1:]-reference[1:],axis=1)
        score=chroma*1.6+np.minimum(lum*.14,14)
        ok=(dist_b<6.5)&(B[:,0]>reference[0]*.48)&(((dist_a>5)&(dist_a-dist_b>2.1)&(chroma>3.5))|((B[:,0]-A[:,0]>52)&(A[:,0]<.73*reference[0])))
        # Paper should continue towards the centre, and the region outside should be distinct.
        outer=(np.linalg.norm(p[:,1:]-reference[1:],axis=1)>5)|(p[:,0]<reference[0]*.53)
        fractions=np.cumsum(outer)/(np.arange(span)+1)
        ok &= fractions[:len(ok)]>.66
        if not ok.any():
            continue
        k=np.argmax(score*ok)+d
        points.append((frac-.5,k))
    if len(points)<27:
        return None
    line=fit_line(*np.array(points).T,max(7,length*.009),27)
    if line is None or abs(line[1])>.22*w:
        return None
    b,a,count=line
    if end:
        b=length-1-b
        a=-a
    return [round(b,2),round(a,2),count]


def boundaries(rgb):
    g=cv.GaussianBlur(cv.cvtColor(rgb,cv.COLOR_RGB2YCrCb),(7,7),1.8)
    h,w=g.shape[:2]
    reference=np.median(g[h//4:3*h//4:6,w//4:3*w//4:6].reshape(-1,3),axis=0)
    return {key:edge(g,reference,k>=2,k%2) for k,key in enumerate(('top','bottom','left','right'))}


def baselines(ink):
    """Estimate text slant per horizontal band by maximizing projection sharpness."""
    h,w=ink.shape
    m=(ink>83).astype(np.uint8)
    count,labels,stats,_=cv.connectedComponentsWithStats(m)
    k=w/1080
    x,y,c,r,a=stats.T
    plausible=(a>6*k*k)&(a<420*k*k)&(c<34*k)&(r<34*k)&(r>4*k)&(x>w*.06)&(x<.94*w)
    yy,xx=np.where(plausible[labels])
    bands=[]
    for mid in np.linspace(.225,.785,7):
        keep=(abs(yy/h-mid)<.088)
        if keep.sum()<w*4 or np.ptp(xx[keep])<w*.45:
            continue
        u=(xx[keep]-w*.5).astype(np.float32)
        v=(yy[keep]-mid*h+.25*h).astype(np.float32)
        def score(s):
            y1=np.rint(v-s*u).astype('int32')
            proj=np.bincount(y1).astype(float)
            return np.sum((proj[1:]+proj[:-1])**2)
        grid=np.arange(-.13,.131,.004)
        values=np.array([score(s) for s in grid])
        best=grid[np.argmax(values)]
        fine=np.arange(best-.0035,best+.0036,.0005)
        slope=fine[np.argmax([score(s) for s in fine])]
        heights=r[plausible & (abs((y+r*.5)/h-mid)<.088)]
        if len(heights):
            bands.append([float(mid),round(float(slope),5),round(float(values.max()/np.median(values)),3),round(float(np.percentile(heights,82)),2)])
    return bands


def mask_page(rgb,edges):
    h,w=rgb.shape[:2]
    y,x=np.ogrid[:h,:w]
    mask=np.ones((h,w),bool)
    for key,line in edges.items():
        if line is None:
            continue
        val,t=(y,x/w) if key in ('top','bottom') else (x,y/h)
        edge_at=line[0]+line[1]*(t-.5)
        mask &= (val>=edge_at+3) if key in ('top','left') else (val<=edge_at-3)
    return mask


def verticals(gray,mask):
    """Robust regression of near-vertical strokes against their horizontal position."""
    h,w=gray.shape
    lines=cv.createLineSegmentDetector().detect(gray)[0]
    if lines is None:
        return 0.,0.,0
    x,y,r,b=lines.reshape(-1,4).T
    length=abs(b-y)
    ratio=(r-x)/(b-y+.00001)
    keep=(length>max(13,.0155*w))&(abs(ratio)<.16)&mask[y.astype(int),x.astype(int)]
    z=ratio[keep]
    if len(z)<16:
        return 0.,0.,0
    mid=(x[keep]+r[keep])*.5-w*.5
    step=(y[keep]+b[keep])*.5-h*.5
    # At the midline, projected slope varies linearly with x.
    mid=mid-step*z
    if np.ptp(mid)<w*.43:
        return float(np.clip(np.median(z),-.05,.05)),0.,len(z)
    use=np.ones(len(z),bool)
    for i in range(4):
        e,t=np.polyfit(mid[use],z[use],1)
        delta=abs(z-(e*mid+t))
        use=delta<max(.024,np.percentile(delta,70))
    e=np.clip(e*h,-.18,.18)/h
    t=np.median(z-e*mid)
    return float(np.clip(t,-.09,.09)),float(e),len(z)


def project(H,pts):
    return cv.perspectiveTransform(np.array(pts,dtype=np.float64).reshape(-1,1,2),H).reshape(-1,2)


def mapping(gray,ink,mask,target):
    h,w=ink.shape
    bands=baselines(ink*mask)
    angles=[r for r in bands if r[2]>1.16]
    if len(angles)>=3 and angles[-1][0]-angles[0][0]>.24:
        z=np.array(angles)
        v=z[:,0]-.5
        pivots=[(z[j,1]-z[i,1])/(v[j]-v[i]) for i in range(len(v))
                for j in range(i+1,len(v)) if v[j]-v[i]>.16]
        change=np.clip(np.median(pivots),-.095,.095)
        tilt=np.median(z[:,1]-change*v)
        if np.median(abs(z[:,1]-tilt-change*v))>.01:
            tilt=change=0.
    else:
        tilt=change=0.
    t,e,num=verticals(gray,mask)
    if len(angles)<3:
        t=e=0.
    elif not num:
        t=-tilt
    e*=.86
    d=change/h-tilt*e
    H=np.array([[1,-t,0],[-tilt,1,0],[d,e,1.]])@np.array([[1,0,-w/2],[0,1,-h/2],[0,0,1.]])
    boundary=cv.findContours(mask.astype(np.uint8),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
    if not boundary or np.mean(mask)<.32:
        raise ValueError("未能可靠确定纸面范围")
    poly=project(H,np.concatenate(boundary))
    x,y=poly.min(axis=0)
    width,height=np.ptp(poly,axis=0)
    scale=target/(height+1) if target else 1.
    if scale>4.5:
        scale=4.5
    H=np.array([[scale,0,-x*scale],[0,scale,-y*scale],[0,0,1.]])@H
    size=(int(np.ceil((width+1)*scale)),int(round((height+1)*scale)))
    return H,size,dict(bands=bands,vertical_segments=num,baseline_deg=round(float(np.degrees(np.arctan(tilt))),3),
                       vertical_deg=round(float(np.degrees(np.arctan(t))),3),matrix=H.tolist())
