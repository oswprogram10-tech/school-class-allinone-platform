"""Small species-aware cute-face adjustments, using existing opaque primitives."""
import math
import numpy as np
from world_common import Asset,vec,norm

REV='2026-10-27-cute-faces-r4'
NO_HUMAN_FACE={132,136,137,138,139,140,141,142,143,144,158,159,160}

def eye_factor(n):
    if n in(20,52,53,54,60,61):return 1.10
    if n in(1,3,9,10,11,12,13,14,17,18,23,24,50,62,64,93):return 1.28
    if n<=64:return 1.19
    if n in(81,82,83,84,86,88,89,95,96):return 1.12
    if n<=104:return 1.20
    if n<=109:return 1.12
    if n<=128:return 1.17
    if n in(133,134,135):return 1.20
    if 145<=n<=156:return 1.10
    return 1.06

def surface_point(m,p,normal,max_distance):
    p=vec(p);normal=norm(normal)
    # Move through any face patch/cheek surface that would cover the iris.
    tris=np.asarray([t[:3] for ts in m.tris.values() for t in ts])
    if len(tris):
        a=tris[:,0];e1=tris[:,1]-a;e2=tris[:,2]-a;h=np.cross(np.broadcast_to(normal,e2.shape),e2);det=np.einsum('ij,ij->i',e1,h)
        valid=abs(det)>1e-12;inv=np.divide(1.,det,out=np.zeros_like(det),where=valid);s=p-a
        u=inv*np.einsum('ij,ij->i',s,h);q=np.cross(s,e1);v=inv*(q@normal);distance=inv*np.einsum('ij,ij->i',e2,q)
        hits=distance[valid&(u>=0)&(v>=0)&(u+v<=1)&(distance>1e-8)&(distance<max_distance)]
        if len(hits):p=p+normal*(float(hits.max())+max_distance*.00375)
    return p

def eye(m,p,r,normal,name,color='56636B',compound=False):
    """Orient the eye and its small glint to its actual face surface."""
    n=m.number;p,r=vec(p),vec(r);normal=norm(normal);p=surface_point(m,p,normal,max(r)*4)
    up=norm(vec((0,1,0))-normal*normal[1])
    if np.linalg.norm(up)<.5:up=norm(np.cross(normal,(1,0,0)))
    right=norm(np.cross(up,normal));factor=eye_factor(n);w,h,d=r*vec((factor,factor,factor*.78))
    if n in(33,34,37,39,40,91,92):w*=1.07;h*=.94
    def ell(c,rr,col):
        part=Asset();part.ell((0,0,0),rr,col,2,rings=5,sides=12)
        for ts in part.tris.values():
            for t in ts:m.add_tri(2,*(c+right*q[0]+up*q[1]+normal*q[2] for q in map(vec,t[:3])),t[4])
    dark_face=n in(21,22,34,37,48,58,72,78,80,85,90)
    base=p+normal*d*.22
    if dark_face and not compound:ell(base,(w*1.10,h*1.10,d*.75),'D9CCB3')
    centre=base+normal*d*.18
    iris='74957F' if n==10 else '46535B'
    ell(centre,(w,h,d),iris)
    if n==10:ell(centre+normal*d*.55,(w*.24,h*.74,d*.58),'35424A')
    # A single small reflection, never a large white human sclera.
    shine=centre+normal*d*.94+up*h*.30-right*w*.24
    ell(shine,(w*.18,h*.19,d*.22),'F6ECDC')
    m.ref(name,shine+normal*d*.25,'eye-reference',normal=normal.tolist())
    m.face_eye_names.add(name)
    m.anatomy.update({'faceEyeCountRepresented':len(m.face_eye_names),'faceEyeScaleFactor':factor,
        'eyeStyle':'faceted compound eye with small reflection' if compound else 'small rounded eye; species position retained'})

def soft_outline(poly,f=.035):
    """Round polygon corners slightly, preserving its original bounding envelope."""
    p=np.asarray(poly,dtype=float);out=[]
    for i,b in enumerate(p):
        a,c=p[i-1],p[(i+1)%len(p)]
        out.extend([b*(1-f)+a*f,b*(1-f*.35)+(a+c)*f*.175,b*(1-f)+c*f])
    q=np.asarray(out);lo,hi=p.min(0),p.max(0);ql,qh=q.min(0),q.max(0)
    return (lo+(q-ql)*(hi-lo)/(qh-ql)).tolist()

def muzzle_factors(n):
    if n in(9,10,11,12,13,14,17,18,23,24,35,36,38,45,50,62,64):return vec((1.025,1.05,1.0))
    return vec((1.,1.,1.))
