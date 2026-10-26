"""Original low-poly animal primitives, anatomical references and placement anchors."""
import math
import numpy as np
from world_common import Asset,vec,norm,TAU
from build_educational_props import hex_to_lin_rgba

CREAM='E8E2D3';DARK='56636B';BROWN='B69A7A';GREY='A1ADB0';GREEN='99B593';PINK='D6B1AB';GOLD='CDB784';BLUE='9EBAC7'

class Animal(Asset):
    def __init__(self,n):
        super().__init__(0);self.number=n;self.design=[];self.anatomy={};self.placement_mode='ground';self.size_notes=[]
    def feature(self,s):
        if s not in self.design:self.design.append(s)
    def ref(self,name,p,kind,**kw):self.anchor(name,vec(p).tolist(),kind=kind,**kw)

def rod(m,a,b,r=.025,color=BROWN,r1=None,sides=8):m.cyl(a,b,r,color,0,sides,r1=r1)

def tube(m,points,radii,color=BROWN,sides=8):
    if isinstance(radii,(int,float)):radii=[radii]*len(points)
    for i,(a,b) in enumerate(zip(points,points[1:])):rod(m,a,b,radii[i],color,radii[i+1],sides)

def ell_between(m,a,b,rx,rz,color=BROWN,rings=5,sides=10):
    a,b=vec(a),vec(b);d=b-a;length=float(np.linalg.norm(d));assert length>1e-7
    y=d/length;u=norm(np.cross(y,(0,0,1) if abs(y[2])<.9 else (1,0,0)));w=np.cross(u,y)
    part=Asset();part.ell((0,0,0),(rx,length/2,rz),color,rings=rings,sides=sides)
    for mat,ts in part.tris.items():
        for t in ts:m.add_tri(mat,*((a+b)/2+u*p[0]+y*p[1]+w*p[2] for p in map(vec,t[:3])),t[4])

def sheet(m,points,thickness=.015,color=CREAM):
    p0=vec(points[0]);u=norm(vec(points[1])-p0);n=norm(np.cross(vec(points[1])-p0,vec(points[2])-p0));v=np.cross(u,n)
    xy=[(float(np.dot(vec(p)-p0,u)),float(np.dot(vec(p)-p0,v))) for p in points]
    part=Asset();part.prism_y(xy,-thickness/2,thickness/2,color)
    for mat,ts in part.tris.items():
        for t in ts:m.add_tri(mat,*(p0+u*p[0]+n*p[1]+v*p[2] for p in map(vec,t[:3])),t[4])

def eyes(m,c,r,color=DARK,front=False):
    c,r=vec(c),vec(r);er=min(r[0],r[1])*.11
    for s in(-1,1):
        unit=norm((s*.8,.14,.60)) if not front else norm((s*.40,.08,.913))
        pos=c+r*unit
        m.ell(pos,(er*1.2,er*1.3,er),CREAM,2,rings=3,sides=7)
        pupil=pos+unit*er*.72;m.ell(pupil,(er*.65,er*.85,er*.65),color,2,rings=3,sides=6)
        m.ref('eye.'+('left' if s<0 else 'right'),pupil,'eye-reference',normal=unit.tolist())
    m.anatomy['eyeCountRepresented']=2

def ear(m,p,size=(.09,.17,.055),color=BROWN,kind='point'):
    p=vec(p);w,h,d=size
    if kind=='round':m.ell(p,(w,h,d),color,rings=4,sides=9)
    elif kind=='flop':ell_between(m,p+[0,h*.4,0],p+[0,-h,.025],w,d,color,4,9)
    else:
        q=[p+[-w,-h*.4,0],p+[w,-h*.4,0],p+[0,h,d*.15]];sheet(m,q,d,color)
        sheet(m,[p+[-w*.52,-h*.25,d*.53],p+[w*.52,-h*.25,d*.53],p+[0,h*.62,d*.55]],d*.12,PINK)

def leg(m,name,root,knee,foot,width=.065,color=BROWN,hoof=False,toes=0):
    root,knee,foot=map(vec,(root,knee,foot));fh=max(width*.65,.018)
    end=foot+[0,fh,0];tube(m,[root,knee,end],[width,width*.75,width*.62],color)
    if hoof:
        m.box(foot+[0,fh*.52,.015],(width*1.6,fh*1.04,width*2.0),DARK)
        m.box(foot+[0,fh*.55,width*.84],(width*.10,fh*.85,width*.22),color)
    else:m.ell(foot+[0,fh*.57,width*.30],(width*.98,fh*.57,width*1.55),color,rings=3,sides=8)
    if toes:
        for j in range(toes):
            x=(j-(toes-1)/2)*width*.42
            rod(m,foot+[x,fh*.28,width*.50],foot+[x,fh*.25,width*1.95],max(.003,width*.12),color,sides=6)
    m.ref(name+'.root',root,'limb-root');m.ref(name+'.tip',end,'limb-tip');m.ref(name+'.contact',foot,'ground-contact')

def clip_polygon(poly,normal,offset,inside=True):
    if not poly:return []
    result=[];prev=poly[-1];dp=float(prev@normal-offset)*(1 if inside else -1)
    for cur in poly:
        dc=float(cur@normal-offset)*(1 if inside else -1)
        if (dc<=0)!=(dp<=0):result.append(prev+(cur-prev)*(dp/(dp-dc)))
        if dc<=0:result.append(cur)
        prev,dp=cur,dc
    clean=[]
    for p in result:
        if not clean or np.linalg.norm(p-clean[-1])>1e-9:clean.append(p)
    if len(clean)>1 and np.linalg.norm(clean[0]-clean[-1])<1e-9:clean.pop()
    return clean if len(clean)>=3 else []

def paint_regions(m,c,r,regions,color):
    """Clip existing flat body faces into exact colour regions, with no overlay."""
    c,r=vec(c),vec(r);original=m.tris;m.tris={};paint=hex_to_lin_rgba(color)
    for mat,ts in original.items():
        for t in ts:
            p=np.asarray(t[:3]);q=(p-c)/r
            if max(abs(np.linalg.norm(q,axis=1)-1))>.025:
                m.add_tri(mat,*p,t[4]);continue
            remaining=[list(q)];painted=[]
            for planes in regions:
                next_remaining=[]
                for poly in remaining:
                    if any(all(float(x@a-b)>1e-10 for x in poly) for a,b in planes):next_remaining.append(poly);continue
                    current=poly
                    for normal,offset in planes:
                        outer=clip_polygon(current,normal,offset,False)
                        if outer:next_remaining.append(outer)
                        current=clip_polygon(current,normal,offset)
                        if not current:break
                    if current:painted.append(current)
                remaining=next_remaining
            for polys,col in[(remaining,t[4]),(painted,paint)]:
                for poly in polys:
                    for k in range(1,len(poly)-1):m.add_tri(mat,*(c+r*x for x in(poly[0],poly[k],poly[k+1])),col)

def stripes(m,c,r,n=6,color=DARK,axis='z',radius=.012):
    normal=vec((1,0,0) if axis=='x' else (0,0,1));halfwidth=.038 if n>=5 else .065
    regions=[[(normal,float(z+halfwidth)),(-normal,float(-z+halfwidth))]+([(vec((0,-1,0)),-.35)] if axis=='x' else []) for z in np.linspace(-.70,.70,n)]
    paint_regions(m,c,r,regions,color)

def spots(m,c,r,n=10,color=DARK,rosettes=False):
    regions=[]
    for j in range(n):
        zz=-.65+1.3*(j%5)/4;a=.25+(j//5)*1.05
        if n==4:a=.80
        for s in(-1,1):
            u=vec((s*math.cos(a)*math.sqrt(1-zz*zz),math.sin(a)*math.sqrt(1-zz*zz),zz));v=norm(np.cross(u,(0,1,0)));w=np.cross(u,v);rr=.13 if rosettes or n==4 else (.23 if n<=8 else .105)
            outer=[u+rr*(v*math.cos(k*TAU/8)+w*math.sin(k*TAU/8)) for k in range(8)]
            def cone(poly):
                mid=np.mean(poly,axis=0);planes=[]
                for a,b in zip(poly,poly[1:]+poly[:1]):
                    normal=norm(np.cross(a,b))
                    if normal@mid>0:normal=-normal
                    planes.append((normal,0.))
                planes.append((-u,0.));return planes
            if rosettes:
                inner=[u+(p-u)*.53 for p in outer]
                for k in range(8):regions.append(cone([outer[k],outer[(k+1)%8],inner[(k+1)%8],inner[k]]))
            else:regions.append(cone(outer))
    paint_regions(m,c,r,regions,color)

def horn(m,points,r=.035,color=CREAM):tube(m,points,[r*(1-i/(len(points)-.25)) for i in range(len(points))],color)

def toes_bird(m,foot,size=.10,webbed=False,count=3,color=GOLD,rear=True):
    p=vec(foot);h=max(.009,size*.10);ends=[p+[(j-(count-1)/2)*size*.68,h,size*(1.1 if j in(0,count-1) else 1.40)] for j in range(count)]
    for e in ends:rod(m,p+[0,.015,0],e,max(.004,size*.09),color,sides=6)
    if webbed and count>=3:sheet(m,[p+[0,.015,-size*.15],ends[0],ends[-1]],max(.004,size*.05),color)
    if rear:
        for j in range(int(rear)):
            rod(m,p+[0,h,0],p+[(j-(int(rear)-1)/2)*size*.5,h,-size*.55],max(.004,size*.07),color,sides=6)

def flipper(m,root,end,width,color=BLUE):
    a,b=vec(root),vec(end);d=b-a;u=norm(np.cross(d,(0,1,0) if abs(norm(d)[1])<.9 else (1,0,0)))*width
    sheet(m,[a-u*.25,a+u*.25,b+u*.50,b+d*.17,b-u*.50],max(.006,width*.09),color)

def scale_model(m,factor):
    original=m.tris;m.tris={}
    for mat,ts in original.items():
        for t in ts:m.add_tri(mat,*(vec(p)*factor for p in t[:3]),t[4])
    for a in m.anchors.values():a['position']=(vec(a['position'])*factor).tolist()
