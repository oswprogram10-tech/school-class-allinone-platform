"""Original low-poly animal primitives, anatomical references and placement anchors."""
import math
import numpy as np
from world_common import Asset,vec,norm,TAU
from build_educational_props import hex_to_lin_rgba
import animal_face_style as face_style

CREAM='E8E2D3';DARK='56636B';BROWN='B69A7A';GREY='A1ADB0';GREEN='99B593';PINK='D6B1AB';GOLD='CDB784';BLUE='9EBAC7'

class Animal(Asset):
    def __init__(self,n):
        super().__init__(0);self.number=n;self.design=[];self.anatomy={'faceStyleRevision':face_style.REV,'facePlanNumber':n,'humanFaceAdded':False,'faceEyeCountRepresented':0};self.placement_mode='ground';self.size_notes=[];self.face_eye_names=set()
    def feature(self,s):
        if s not in self.design:self.design.append(s)
    def ell(self,p,r,color,mat=0,rings=5,sides=10):
        # Slightly richer contours without abandoning the faceted game style.
        soft_body=self.number in(136,139,140,144,159,160)
        super().ell(p,r,color,mat,min(rings+(2 if soft_body else 1),9),min(sides+(4 if soft_body else 2),18))
    def ref(self,name,p,kind,**kw):self.anchor(name,vec(p).tolist(),kind=kind,**kw)
    def head(self,p,r,color,mat=0,rings=5,sides=10):
        self.ell(p,r,color,mat,rings=min(rings+1,8),sides=min(sides+2,16))
    def eye(self,p,r,normal=None,name=None,color=DARK,compound=False):
        p=vec(p)
        if normal is None:normal=norm(((-1 if p[0]<0 else 1)*.80,.10,.60))
        face_style.eye(self,p,r,normal,name or ('eye.left' if p[0]<0 else 'eye.right'),color,compound)

def rod(m,a,b,r=.025,color=BROWN,r1=None,sides=8):m.cyl(a,b,r,color,0,sides,r1=r1)

def tube(m,points,radii,color=BROWN,sides=8):
    if isinstance(radii,(int,float)):radii=[radii]*len(points)
    # One connected swept surface: old individually capped rods made angular,
    # disconnected-looking tails, necks and tentacles at every change of direction.
    pts=list(map(vec,points));samples=[];rs=[]
    for i in range(len(pts)-1):
        a,b=pts[i:i+2];ta=(b-(pts[i-1] if i else a))*.5;tb=((pts[i+2] if i+2<len(pts) else b)-a)*.5
        for t in np.linspace(0,1,4,endpoint=False):
            samples.append((2*t**3-3*t*t+1)*a+(t**3-2*t*t+t)*ta+(-2*t**3+3*t*t)*b+(t**3-t*t)*tb)
            rs.append(float(radii[i]*(1-t)+radii[i+1]*t))
    samples.append(pts[-1]);rs.append(float(radii[-1]));rings=[];previous=None
    for i,(p,r) in enumerate(zip(samples,rs)):
        tangent=norm(samples[min(i+1,len(samples)-1)]-samples[max(0,i-1)])
        if previous is None:u=norm(np.cross(tangent,(0,1,0) if abs(tangent[1])<.9 else (1,0,0)))
        else:u=norm(previous-tangent*float(previous@tangent))
        previous=u;v=np.cross(tangent,u)
        rings.append([p+max(r,1e-6)*(u*math.cos(j*TAU/sides)+v*math.sin(j*TAU/sides)) for j in range(sides)])
    for i,(a,b) in enumerate(zip(rings,rings[1:])):
        for j in range(sides):m.face([a[j],a[(j+1)%sides],b[(j+1)%sides],b[j]],color,0,(samples[i]+samples[i+1])/2)
    m.face(rings[0],color,0,samples[0]+(samples[1]-samples[0]));m.face(rings[-1],color,0,samples[-1]+(samples[-2]-samples[-1]))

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
    c,r=vec(c),vec(r);er=min(r[0],r[1])*.085
    for s in(-1,1):
        unit=norm((s*.8,.14,.60)) if not front else norm((s*.40,.08,.913))
        pos=c+r*unit
        m.eye(pos,(er*1.3,er,er*.75),unit,'eye.'+('left' if s<0 else 'right'),color)
    m.anatomy['eyeCountRepresented']=2

def ear(m,p,size=(.09,.17,.055),color=BROWN,kind='point'):
    p=vec(p);w,h,d=size
    if kind=='round':m.ell(p,(w,h,d),color,rings=4,sides=9)
    elif kind=='flop':ell_between(m,p+[0,h*.4,0],p+[0,-h,.025],w,d,color,4,9)
    else:
        q=[p+[-w,-h*.4,0],p+[w,-h*.4,0],p+[0,h,d*.15]];sheet(m,q,d,color)
        sheet(m,[p+[-w*.52,-h*.25,d*.53],p+[w*.52,-h*.25,d*.53],p+[0,h*.62,d*.55]],d*.12,PINK)

def leg_posture_for(n):
    """Art-directed resting poses, not a single skeletal zigzag for all mammals."""
    if n in(41,44,45):return 'columnar-standing'
    if n in(1,2,3,4,5,6,7,8,25,26,27,28,29,30,31,32,42,43,46,47,48):return 'ungulate-standing'
    if n in(9,10,33,34,37,38,39,40):return 'digitigrade-standing'
    if n in(11,14,17,18):return 'folded-hind-rest'
    if n in(12,13,16,19,20,52,54):return 'compact-rest'
    if n in(15,53):return 'low-standing'
    return 'plantigrade-standing'

def leg(m,name,root,knee,foot,width=.065,color=BROWN,hoof=False,toes=0):
    root,knee,foot=map(vec,(root,knee,foot));fh=max(width*.65,.018)
    end=foot+[0,fh,0]
    posture=getattr(m,'leg_posture',None)
    mammal=posture is not None
    if mammal:
        high=float(root[1]-foot[1]);hind=name.startswith('hind')
        # Work from the weight-bearing root-to-foot line. Offsets below are
        # silhouette choices in game units, not measured anatomical constants.
        def along(t):return root*(1-t)+end*t
        if posture=='folded-hind-rest' and hind:
            knee=root+vec((0,-high*.30,high*.38))
            hock=root+vec((0,-high*.77,-high*.14))
        else:
            bend={'columnar-standing':(.004,.004),'ungulate-standing':(.025,.020),
                  'digitigrade-standing':(.095,.070),'plantigrade-standing':(.050,.035),
                  'compact-rest':(.060,.040),'low-standing':(.060,.040),
                  'folded-hind-rest':(.020,.010)}[posture]
            knee=along(.36)+vec((0,0,high*(bend[0] if hind else -bend[0]*.30)))
            hock=along(.78)+vec((0,0,-high*(bend[1] if hind else bend[1]*.20)))
        ell_between(m,root,knee,width*(1.42 if hind else 1.12),width*(1.30 if hind else 1.04),color,rings=5,sides=10)
        tube(m,[root,knee,hock,end],[width*1.10,width*.77,width*.46,width*.43],color,sides=10)
        m.ref(name+'.knee',knee,'joint-reference',anatomicalJoint='stifle' if hind else 'elbow')
        m.ref(name+'.hock',hock,'joint-reference',anatomicalJoint='hock' if hind else 'carpus')
        m.anatomy.update({'legPosture':posture,'legPostureRevision':'2026-10-27-species-stance-r3'})
    else:tube(m,[root,knee,end],[width,width*.75,width*.62],color)
    if hoof:
        m.ell(foot+[0,fh*.60,width*.15],(width*.90,fh*.60,width*1.13),DARK,rings=4,sides=10)
        if getattr(m,'number',0) not in(5,6,43):
            rod(m,foot+[0,fh*.22,width*1.24],foot+[0,fh*.83,width*1.13],width*.045,color,sides=6)
    else:
        m.ell(foot+[0,fh*.57,width*.30],(width*.98,fh*.57,width*1.55),color,rings=4,sides=10)
        if mammal and getattr(m,'number',0) in(9,10,21,22,23,33,34,35,36,37,38,39,40):
            for j in range(3):m.ell(foot+[(j-1)*width*.51,fh*.37,width*1.27],(width*.31,fh*.35,width*.43),color,rings=3,sides=6)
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
