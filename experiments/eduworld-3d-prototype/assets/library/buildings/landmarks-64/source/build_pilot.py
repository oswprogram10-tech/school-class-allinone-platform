"""Eight authored landmark exteriors using existing project primitives/exporter."""
from pathlib import Path
import sys,json,math,hashlib,base64,copy,struct
import numpy as np
from PIL import Image,ImageDraw

OUT=Path(__file__).resolve().parents[1]
GAME=OUT.parents[3]
PROJECT=GAME.parents[1]
RUN=PROJECT/'.mece/runs/EW-LANDMARK-PILOT-20261027'
sys.path.insert(0,str(OUT.parent/'regional-housing-62/source'))
from build_housing import House,P,MATERIALS,render,font
from mesh_core import export_glb,hex_to_lin_rgba

IDS=['SKY-01','SKY-04','SKY-13','SKY-15','TWR-01','CUL-03','HER-09','HER-10']
P.update({k:hex_to_lin_rgba(v)for k,v in {'silver':'#D0DDD9','blueglass':'#A5CBD0','blueframe':'#779DA5','iron':'#B69C81','vermillion':'#B77360','jade':'#8CAD99','tilelight':'#81969B'}.items()})

def snapshot():
    RUN.mkdir(parents=True,exist_ok=True)
    if (RUN/'baseline.json').exists():return
    hashes={p.relative_to(GAME).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (GAME/'assets').rglob('*.glb') if OUT not in p.parents}
    catalog=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'))
    (RUN/'catalog-before.json').write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf-8')
    (RUN/'baseline.json').write_text(json.dumps({'glbHashes':hashes,'catalogCount':catalog['assetCount']},indent=2),encoding='utf-8')
    refs=json.loads((OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26/references.json').read_text(encoding='utf-8'))['references']
    entries=[dict(zip(catalog['fields'],r))for r in catalog['assets']]
    audit=[]
    for r in refs:
        if r['id']not in IDS:continue
        terms=[r['name'].replace(' ',''),r['englishName'].replace(' ','').lower()]
        exact=[x['path']for x in entries if any(t in (x['name']+' '+x['englishName']).replace(' ','').lower() for t in terms)]
        audit.append({'candidateId':r['id'],'name':r['name'],'nameMatches':exact,'decision':'new independently authored silhouette' if not exact else 'review existing match before creation'})
    assert all(not x['nameMatches'] for x in audit),'An existing named landmark needs review'
    nearby=[{k:r[k]for k in ('name','path')}for r in entries if r['libraryGroup']=='건물' and any(t in r['name']for t in ('고층','한옥','성문','누각','전망탑'))]
    (RUN/'existing-assets-audit.json').write_text(json.dumps({'method':'catalogue names/metadata; relevant generic forms listed; not an all-view visual audit of every library mesh','candidates':audit,'nearbyGenericAssets':nearby},ensure_ascii=False,indent=2),encoding='utf-8')

def face(h,pts,c='white',normal=None,mat=0):
    # Orient each triangle independently; ridge quads can start with two equal
    # points and must not leave the surviving triangle facing into the roof.
    for i in range(1,len(pts)-1):
        tri=[pts[0],pts[i],pts[i+1]]
        if np.linalg.norm(np.cross(np.subtract(tri[1],tri[0]),np.subtract(tri[2],tri[0])))>1e-9:h.face(tri,c,mat,normal)

def loft(h,rings,c='blueglass',caps=True):
    # Rings run clockwise viewed from above; no pole rings or collapsed faces.
    for a,b in zip(rings,rings[1:]):
        for i in range(len(a)):
            j=(i+1)%len(a);mid=np.mean([a[i],a[j],b[i],b[j]],axis=0)
            centre=np.mean(a+b,axis=0)
            normal=(mid[0]-centre[0],0,mid[2]-centre[2]);face(h,[a[i],a[j],b[j],b[i]],c,normal,2)
    if caps:
        face(h,list(reversed(rings[0])),c,(0,-1,0),2)
        face(h,rings[-1],c,(0,1,0),2)

def rect_ring(w,d,y,a=0,x=0,z=0):
    pts=[(-w/2,-d/2),(-w/2,d/2),(w/2,d/2),(w/2,-d/2)]
    return [(x+xx*math.cos(a)+zz*math.sin(a),y,z-xx*math.sin(a)+zz*math.cos(a))for xx,zz in pts]

def super_ring(rx,rz,y,n=24,p=3):
    return [(rx*math.copysign(abs(math.cos(a))**(2/p),math.cos(a)),y,rz*math.copysign(abs(math.sin(a))**(2/p),math.sin(a)))for a in np.linspace(0,-math.tau,n,endpoint=False)]

def poly_extrude(h,poly,z0,z1,c='stone'):
    # Convex x/y section, closed front/back plus each boundary surface.
    face(h,[(x,y,z1)for x,y in poly],c,(0,0,1))
    face(h,[(x,y,z0)for x,y in reversed(poly)],c,(0,0,-1))
    centre=np.mean(poly,axis=0)
    for i,(x,y)in enumerate(poly):
        xx,yy=poly[(i+1)%len(poly)]
        face(h,[(x,y,z0),(x,y,z1),(xx,yy,z1),(xx,yy,z0)],c,((x+xx)/2-centre[0],(y+yy)/2-centre[1],0))

def band_ring(h,points,r=.018,c='silver'):
    for a,b in zip(points,points[1:]+points[:1]):h.beam(a,b,r,c,4)

def door(h,z,y=0):
    h.door(0,y,z,1.05,1.72,style='blueframe');h.entrance=(0,0,z+.16)

def burj():
    h=House();h.box(0,0,0,7.3,.16,7.1,'base')
    # Three independently receding rounded wings around a hexagonal core.
    for wing in range(3):
        a=wing*math.tau/3
        for k in range(12-wing):
            yy=.16+k*2.45;length=3.35-k*.18;width=1.22-k*.055
            old=h.transform;h.transform=(0,0,0,a)
            h.box(0,yy,length*.44,width,2.45,length,'blueglass',2)
            h.cylinder(0,yy,length*.94,width/2,2.45,'blueglass',12)
            h.box(0,yy+2.40,length*.44,width+.035,.045,length+.025,'silver',2)
            for floor in (1,2,3):h.box(0,yy+floor*.60,length*.48,width+.025,.018,length+.04,'silver',2)
            for xx in (-width*.33,0,width*.33):h.box(xx,yy,length+.01,.022,2.45,.026,'silver',2)
            h.transform=old
    for k in range(14):
        r=max(.17,1.14-k*.071);h.cylinder(0,.16+k*2.2,0,r,2.22,'blueglass',12,top=r*.97)
        h.cylinder(0,.16+k*2.2+2.15,0,r+.03,.045,'silver',12)
    for i in range(5):h.cylinder(0,30.9+i*1.2,0,.36-i*.055,1.24,'silver',12)
    h.cylinder(0,36.9,0,.075,3.1,'silver',8,top=.015)
    door(h,3.64)
    return h,{'wings':3,'setbackTiers':[12,11,10],'spire':True},[]

def lotte():
    h=House();h.box(0,0,0,5.0,.14,4.8,'base')
    def radius(y):return 2.08*(1-.71*(y/33)**1.32)
    ys=np.linspace(.14,28.2,20)
    rings=[super_ring(radius(float(y)),radius(float(y))*.91,float(y))for y in ys];loft(h,rings)
    for y in np.arange(.6,28,.90):band_ring(h,super_ring(radius(y)+.012,(radius(y)+.012)*.91,y),.014,'silver')
    # Split crown: two curved ears; the central slit remains genuinely empty.
    for sign in (-1,1):
        rings=[]
        for y in np.linspace(28.2,33,9):
            rx=radius(float(y));gap=.08+.11*(y-28.2)/4.8
            contour=[(sign*max(gap,rx*abs(math.cos(a))**.67),float(y),rx*.91*math.sin(a))for a in np.linspace(-math.pi/2,math.pi/2,13)]
            rings.append(contour)
        loft(h,rings)
        for idx in (0,12):
            for a,b in zip(rings,rings[1:]):h.beam(a[idx],b[idx],.024,'silver',5)
    for k in range(0,24,3):
        points=[super_ring(radius(float(y))+.012,(radius(float(y))+.012)*.91,float(y))[k]for y in ys]
        for a,b in zip(points,points[1:]):h.beam(a,b,.018,'silver',4)
    door(h,2.10)
    return h,{'crownEars':2,'taper':True},[{'name':'crown-slit','origin':[0,31,4],'direction':[0,0,-1],'maxDistance':8}]

def swfc():
    h=House();h.box(0,0,0,5.3,.16,3.8,'base')
    def w(y):return 4.6-1.4*(y/30)**.65
    def d(y):return 2.8-1.45*y/30
    loft(h,[rect_ring(w(float(y)),d(float(y)),float(y))for y in np.linspace(.16,24.7,20)])
    # Four separate frame parts enclose a top opening; no full hidden face.
    for sign in (-1,1):
        pts=[]
        for y in (24.7,28.8):
            outer=w(y)/2;inner=.68+.25*(y-24.7)/4.1
            x0,x1=sorted([sign*inner,sign*outer]);pts.append([(x0,y,-d(y)/2),(x0,y,d(y)/2),(x1,y,d(y)/2),(x1,y,-d(y)/2)])
        loft(h,pts)
    loft(h,[rect_ring(w(y),d(y),y)for y in (28.8,30)])
    for y in np.arange(.6,24.7,.43):band_ring(h,rect_ring(w(y)+.025,d(y)+.025,y),.013,'silver')
    for sign in (-1,1):
        pts=[(sign*w(y)/2,y,d(y)/2+.02)for y in np.linspace(.2,30,18)]
        for a,b in zip(pts,pts[1:]):h.beam(a,b,.035,'silver',5)
    h.box(0,28.77,d(28.8)/2+.035,w(28.8),.10,.08,'silver',2)
    door(h,1.43)
    return h,{'topOpening':True,'openingBottom':24.7,'openingTop':28.8},[{'name':'sky-portal','origin':[0,26.5,5],'direction':[0,0,-1],'maxDistance':10}]

def torso():
    h=House();h.box(0,0,0,5.6,.14,5.6,'base')
    shape=[(-1.65,-1.65),(-1.65,1.3),(1.1,1.6),(1.85,.7),(1.7,-1.6)]
    def ring(y,a):return [(x*math.cos(a)+z*math.sin(a),y,-x*math.sin(a)+z*math.cos(a))for x,z in shape]
    for u in range(9):
        yy=.14+u*2.65;a=u*math.pi/18
        loft(h,[ring(yy,a),ring(yy+2.54,a+math.pi/18)],'white')
        for floor in range(5):
            y=yy+.24+floor*.48;angle=a+(y-yy)/2.65*math.pi/18
            band_ring(h,ring(y,angle),.047,'blueglass')
        band_ring(h,ring(yy+2.57,a+math.pi/18),.055,'silver')
        # External structural spine stays offset from the turning floor plate.
        p=(2.23*math.cos(a),yy,-2.23*math.sin(a));q=(2.23*math.cos(a+math.pi/18),yy+2.65,-2.23*math.sin(a+math.pi/18))
        h.beam(p,q,.065,'silver',6)
        target=ring(yy+2.3,a+math.pi/18)[-1];h.beam(p,target,.045,'silver',5)
    door(h,1.72)
    return h,{'boxUnits':9,'totalTwistDegrees':90,'externalSpine':True},[]

def eiffel():
    h=House();levels=[(0,4.35),(4.8,2.65),(9,1.42),(14,.77),(20,.29),(22.1,.16)]
    for sx in (-1,1):
        for sz in (-1,1):
            h.box(sx*4.35,0,sz*4.35,.95,.22,.95,'base')
            for (y,r),(yy,rr)in zip(levels,levels[1:]):
                # Two rails per leg, four faces' diagonal bracing below.
                for off in (-.15,.15):h.beam((sx*r+off,y,sz*r),(sx*rr+off,yy,sz*rr),.085,'iron',6)
    for (y,r),(yy,rr)in zip(levels,levels[1:]):
        seg=max(2,round((yy-y)/.7))
        for i in range(seg):
            ya=y+(yy-y)*i/seg;yb=y+(yy-y)*(i+1)/seg;ra=r+(rr-r)*i/seg;rb=r+(rr-r)*(i+1)/seg
            # Perimeter trusses stay beside four splayed legs, not across the void.
            for side in range(4):
                a=side*math.pi/2;old=h.transform;h.transform=(0,0,0,a)
                if y>=4.8:
                    h.beam((-ra,ya,ra),(rb,yb,rb),.034,'iron',5);h.beam((ra,ya,ra),(-rb,yb,rb),.034,'iron',5)
                else:
                    for sign in (-1,1):
                        h.beam((sign*(ra-.4),ya,ra),(sign*(rb+.30),yb,rb),.045,'iron',5)
                        h.beam((sign*(ra+.30),ya,ra),(sign*(rb-.4),yb,rb),.045,'iron',5)
                h.transform=old
    for y,r in ((4.8,2.83),(9,1.66),(20,.55)):
        h.box(0,y,0,2*r,.21,2*r,'iron',1)
        for sign in (-1,1):
            h.box(sign*r,y+.2,0,.055,.25,2*r,'iron',1);h.box(0,y+.2,sign*r,2*r,.25,.055,'iron',1)
    # Shallow decorative arches joining first-stage legs, leaving the base clear.
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        pts=[(-3.8+7.6*t,1.45+2.85*math.sin(math.pi*t),4.1-.5*math.sin(math.pi*t))for t in np.linspace(0,1,17)]
        for a,b in zip(pts,pts[1:]):h.beam(a,b,.085,'iron',6)
        h.transform=old
    h.cylinder(0,22,0,.14,1.6,'iron',8,top=.03)
    return h,{'splayedLegs':4,'observationDecks':3},[{'name':'under-tower','origin':[0,1,8],'direction':[0,0,-1],'maxDistance':16}]

def louvre():
    h=House();w=12;ht=7.3;h.box(0,0,0,12.3,.12,12.3,'base')
    apex=(0,ht,0)
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        if side!=0:face(h,[(-6,.12,6),(6,.12,6),apex],'blueglass',(0,0,1),2)
        else:
            # Open rectangular ground doorway in the lower sloping face.
            y=2.35;half=6*(1-y/ht);z=half
            face(h,[(-6,.12,6),(-1.12,.12,6),(-1.12,y,z),(-half,y,z)],'blueglass',(0,0,1),2)
            face(h,[(1.12,.12,6),(6,.12,6),(half,y,z),(1.12,y,z)],'blueglass',(0,0,1),2)
            face(h,[(-half,y,z),(half,y,z),apex],'blueglass',(0,0,1),2)
        # Two diagonal families follow the triangular surface; lines stop above door.
        for i in range(1,10):
            t=i/10
            a=(-6+12*t,.12,6);b=(6*t,ht*(1-t),6*t)
            c=(6-12*t,.12,6);d=(-6*t,ht*(1-t),6*t)
            for p,q in ((a,b),(c,d)):
                # Clip grid segments against the doorway rather than drawing
                # bright diagonals across the new glass vestibule.
                cuts=[0.,1.]
                if side==0:
                    for axis,value in [(0,-1.15),(0,1.15),(1,2.37)]:
                        if abs(q[axis]-p[axis])>1e-9:
                            t=(value-p[axis])/(q[axis]-p[axis])
                            if 0<t<1:cuts.append(t)
                cuts=sorted(cuts)
                for ta,tb in zip(cuts,cuts[1:]):
                    mid=np.asarray(p)+(np.asarray(q)-p)*(ta+tb)/2
                    if side==0 and abs(mid[0])<1.15 and mid[1]<2.37:continue
                    pa=np.asarray(p)+(np.asarray(q)-p)*ta;pb=np.asarray(p)+(np.asarray(q)-p)*tb
                    h.beam((pa[0],pa[1]+.025,pa[2]+.025),(pb[0],pb[1]+.025,pb[2]+.025),.025,'silver',5)
        h.beam((-6,.14,6),apex,.045,'silver',6);h.beam((6,.14,6),apex,.045,'silver',6)
        h.transform=old
    # A glazed vestibule bridges the sloping pyramid opening to a vertical,
    # clearly framed double door. Kept as an educational stylized adaptation.
    h.box(0,.12,5.28,2.28,.08,2.65,'white')
    for sign in (-1,1):
        h.box(sign*1.14,.20,5.28,.08,2.12,2.65,'blueglass',2)
        for z in (4.0,5.25,6.57):h.box(sign*1.16,.20,z,.075,2.18,.075,'silver',2)
    h.box(0,2.36,5.3,2.58,.13,2.96,'silver',2)
    for sign in (-1,1):
        h.box(sign*.52,.20,6.66,.97,1.96,.065,'blueframe',2)
        h.box(sign*.52,2.12,6.70,.98,.06,.09,'white')
        h.box(sign*.07,.25,6.72,.055,1.88,.055,'white')
        h.box(sign*.20,.88,6.79,.032,.42,.045,'ochre',1)
        h.box(sign*1.13,.15,6.73,.16,2.22,.18,'white')
    h.box(0,2.12,6.73,2.42,.22,.18,'white')
    h.box(0,0,6.95,3.25,.075,1.45,'base')
    h.box(0,.075,6.70,2.65,.075,.90,'white')
    h.box(0,.15,6.52,2.3,.05,.50,'base')
    h.entrance=(0,0,7.81)
    return h,{'mainPyramids':1,'opaqueStylizedGlass':True,'groundDoorway':True,'glazedVestibule':True,'doorLeaves':2},[]

def korean_roof(h,w,d,y,rise):
    # Curved hipped roof with a short ridge; all four edges visibly turn upward.
    ridge=w*.26
    def profile(t):return y+rise*(1-t)**1.05+.18*t**8
    # Four panels with ridge endpoints avoid a triangulated flat-box silhouette.
    a=(-ridge,y+rise,0);b=(ridge,y+rise,0)
    for side in (-1,1):
        for ix in range(24):
            x0=-w/2+w*ix/24;x1=-w/2+w*(ix+1)/24
            rx0=x0*2*ridge/w;rx1=x1*2*ridge/w
            for iz in range(6):
                t0=iz/6;t1=(iz+1)/6
                pts=[]
                for x,rx,t in ((x0,rx0,t0),(x1,rx1,t0),(x1,rx1,t1),(x0,rx0,t1)):
                    xx=rx+(x-rx)*t;zz=side*d/2*t;pts.append((xx,profile(t),zz))
                face(h,pts,'roof',(0,1,0),1)
            path=[(rx0+(x0-rx0)*t,profile(t)+.025,side*d/2*t)for t in np.linspace(0,1,7)]
            for p,q in zip(path,path[1:]):h.beam(p,q,.021,'tilelight',4)
    # Closed end hip triangles, curved courses to the ridge ends.
    for sign in (-1,1):
        for iz in range(12):
            z0=-d/2+d*iz/12;z1=-d/2+d*(iz+1)/12
            for j in range(6):
                t0=j/6;t1=(j+1)/6
                pts=[(sign*(ridge+(w/2-ridge)*t),profile(t),z*t)for z,t in ((z0,t0),(z1,t0),(z1,t1),(z0,t1))]
                face(h,pts,'roof',(0,1,0),1)
        for z in (-d/2,d/2):
            pts=[(sign*(ridge+(w/2-ridge)*t),profile(t)+.04,z*t)for t in np.linspace(0,1,7)]
            for p,q in zip(pts,pts[1:]):h.beam(p,q,.055,'tilelight',6)
    h.beam(a,b,.085,'tilelight',8)
    for z in (-d/2,d/2):h.box(0,y+.03,z,w,.14,.10,'tilelight',1)

def dancheong(h,x,y,z,axis='x',length=1.0):
    h.box(x,y,z,length if axis=='x' else .16,.16,.16 if axis=='x' else length,'vermillion',1)
    h.box(x,y+.16,z,length if axis=='x' else .20,.075,.20 if axis=='x' else length,'jade',1)

def pavilion():
    h=House();h.box(0,0,0,13.2,.16,9.2,'base')
    xs=np.linspace(-5.6,5.6,8);zs=np.linspace(-3.6,3.6,6)
    for i,x in enumerate(xs):
        for j,z in enumerate(zs):
            h.box(float(x),.16,float(z),.44,.18,.44,'white')
            if i in (0,7)or j in(0,5):h.box(float(x),.34,float(z),.27,2.8,.27,'white')
            else:h.cylinder(float(x),.34,float(z),.15,2.8,'white',10)
    h.box(0,3.14,0,12.0,.30,8.0,'lightwood',1)
    for x in xs:
        for z in (-3.6,3.6):h.cylinder(float(x),3.44,z,.10,2.0,'vermillion',10)
    for z in zs[1:-1]:
        for x in (-5.6,5.6):h.cylinder(x,3.44,float(z),.10,2.0,'vermillion',10)
    for z in (-3.6,3.6):
        dancheong(h,0,5.15,z,length=11.6)
        if z>0:
            for sign in (-1,1):
                h.box(sign*3.42,3.55,z,4.76,.1,.1,'vermillion',1)
                h.box(sign*3.42,4.17,z,4.76,.065,.09,'vermillion',1)
        else:
            h.box(0,3.55,z,11.6,.1,.1,'vermillion',1);h.box(0,4.17,z,11.6,.065,.09,'vermillion',1)
        for x in np.linspace(-5.5,5.5,23):
            if z>0 and abs(x)<1.08:continue
            h.box(float(x),3.55,z,.045,.62,.05,'jade',1)
    for x in (-5.6,5.6):dancheong(h,x,5.15,0,'z',7.4)
    # Upper central enclosed ceremonial screen, lower storey stays open.
    h.box(0,3.45,-.5,6.6,1.75,.10,'lightwood',1)
    for x in np.linspace(-3.2,3.2,17):h.box(float(x),3.55,-.42,.035,1.48,.035,'paper',1)
    before_roof={key:len(value)for key,value in h.mesh.tris.items()}
    korean_roof(h,14.4,10.1,5.45,2.5)
    roof=[]
    for key in list(h.mesh.tris):
        start=before_roof.get(key,0);roof.extend(h.mesh.tris[key][start:]);h.mesh.tris[key]=h.mesh.tris[key][:start]
    h.mesh.tris[3]=roof
    bottom=11.2;top=3.2;count=20;rise=3.44/count;run=(bottom-top)/count
    for i in range(count):h.box(0,0,bottom-(i+.5)*run,2.4,(i+1)*rise,run+.012,'white')
    # Continuous side stringers and handrails follow the stair slope.
    for sign in (-1,1):
        for i in range(0,count,2):
            y=(i+1)*rise;z=bottom-(i+.5)*run
            h.box(sign*1.25,y,z,.09,.88,.09,'base')
        h.beam((sign*1.25,.94,bottom),(sign*1.25,4.32,top),.055,'lightwood',6)
    h.box(0,3.31,3.55,2.4,.13,.92,'lightwood',1)
    # Authored walk data stays separate from the decorative roof and columns.
    obstacles=[{'x':float(x),'z':z,'radius':.12,'minY':3.44,'maxY':5.44}for x in xs for z in (-3.6,3.6)]
    obstacles +=[{'x':x,'z':float(z),'radius':.12,'minY':3.44,'maxY':5.44}for z in zs[1:-1]for x in (-5.6,5.6)]
    obstacles +=[{'x':float(x),'z':float(z),'radius':.23,'minY':.16,'maxY':3.14}for x in xs for z in zs]
    obstacles.append({'x':0,'z':-.5,'width':6.6,'depth':.12,'minY':3.44,'maxY':5.2})
    h.walk_surface={'version':1,'name':'경회루 계단·마루','roofNode':'pavilion-roof',
        'deck':{'minX':-5.95,'maxX':5.95,'minZ':-3.95,'maxZ':3.95,'height':3.44},
        'stairs':{'minX':-1.15,'maxX':1.15,'minZ':top,'maxZ':bottom,'height':3.44,'steps':count},
        'approach':{'minX':-1.15,'maxX':1.15,'minZ':bottom,'maxZ':bottom+10},'obstacles':obstacles}
    return h,{'stoneColumns':48,'columnGrid':[8,6],'openLowerStorey':True,'staircases':1,'stairSteps':count,'walkableDeckHeight':3.44},[{'name':'between-stone-columns','origin':[10,1.4,0],'direction':[-1,0,0],'maxDistance':20}]

def gate():
    h=House();radius=1.22;spring=2.0;top=4.15
    for sign in (-1,1):h.box(sign*(6+radius)/2,0,0,6-radius,top,5.9,'base')
    for i in range(20):
        a=math.pi-math.pi*i/20;b=math.pi-math.pi*(i+1)/20
        x0,y0=radius*math.cos(a),spring+radius*math.sin(a)
        x1,y1=radius*math.cos(b),spring+radius*math.sin(b)
        poly_extrude(h,[(x0,y0),(x1,y1),(x1,top),(x0,top)],-2.95,2.95,'base')
    # Voussoirs outline the open tunnel, including inner vault faces.
    for z in (-3.0,3.0):
        h.arch(0,spring,z,2*radius,radius,'white',.22,.1)
        for sign in (-1,1):h.box(sign*(radius+.11),0,z,.22,spring,.15,'white')
    for y in (.65,1.3,1.95,2.6,3.25,3.9):
        for sign in (-1,1):h.box(sign*3.68,y,3.01,4.57,.025,.025,'stone',1)
    for x in np.arange(-5.8,6,.6):h.box(float(x),4.15,2.76,.32,.44,.3,'white')
    # Two timber storeys, bracket rows and separate sweeping roofs.
    for yy,w,d,hh in ((4.32,9.1,4.2,1.55),(6.68,7.5,3.35,1.35)):
        h.box(0,yy,0,w,.14,d,'lightwood',1)
        for x in np.linspace(-w/2+.24,w/2-.24,7):
            for z in (-d/2+.18,d/2-.18):
                h.cylinder(float(x),yy+.14,z,.095,hh,'vermillion',10)
                h.box(float(x),yy+hh-.17,z,.34,.14,.36,'jade',1)
        h.box(0,yy+.15,-d/2+.2,w-.35,hh-.15,.08,'vermillion',1)
        for x in np.linspace(-w/2+.3,w/2-.3,18):h.box(float(x),yy+.28,d/2-.16,.026,hh-.28,.04,'jade',1)
        dancheong(h,0,yy+hh,d/2-.16,length=w)
        korean_roof(h,w+1.5,d+1.5,yy+hh+.12,.95)
    return h,{'roofStoreys':2,'throughArch':True},[{'name':'gate-tunnel','origin':[0,1,8],'direction':[0,0,-1],'maxDistance':16}]

BUILDERS=dict(zip(IDS,[burj,lotte,swfc,torso,eiffel,louvre,pavilion,gate]))
FEATURES={
'SKY-01':['세 갈래 날개','순차 후퇴층','긴 첨탑'],
'SKY-04':['곡선 테이퍼','세로 창 리듬','갈라진 정상부'],
'SKY-13':['위로 좁아지는 판형','정상 관통 구멍','모서리 프레임'],
'SKY-15':['9개 층군','90도 회전','외부 지지 구조'],
'TWR-01':['벌어진 네 다리','개방 격자','세 전망층'],
'CUL-03':['단일 사각뿔','대각 유리 격자','유리 전실·양개문 입구'],
'HER-09':['48개 돌기둥','계단 1개·마루 출입','넓고 들린 지붕'],
'HER-10':['관통 홍예문','석조 기단','목조 2층 겹지붕']}

def build_one(ref):
    cid=ref['id'];h,features,probes=BUILDERS[cid]();interior='none'if cid in ('TWR-01','HER-09','HER-10')else 'culture'if cid=='CUL-03'else 'office'
    if interior=='none':h.entrance=(0,0,0)
    # Finalize also removes accidental degenerate faces from collapsed roof seams.
    pts=np.array([p for ts in h.mesh.tris.values()for t in ts for p in t[:3]]);lo=pts.min(0);hi=pts.max(0)
    if interior!='none':h.entrance=(h.entrance[0],0,float(hi[2])+.12)
    off=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])
    walk=copy.deepcopy(getattr(h,'walk_surface',None))
    if walk:
        for key in ('deck','stairs','approach'):
            for bound in ('minX','maxX'):walk[key][bound]-=float(off[0])
            for bound in ('minZ','maxZ'):walk[key][bound]-=float(off[2])
        for obstacle in walk['obstacles']:obstacle['x']-=float(off[0]);obstacle['z']-=float(off[2])
    for probe in probes:probe['origin']=(np.asarray(probe['origin'])-off).tolist()
    h.finalize();stem='ew3d-landmark-'+cid.lower()+'-v1';folder=OUT/cid;folder.mkdir(parents=True,exist_ok=True);file=folder/(stem+'.glb')
    entrance={'x':round(h.entrance[0],5),'y':0,'z':round(h.entrance[2],5),'side':'+Z','source':'authored ground portal'}
    recommendation='non-blocking decorative open structure; no elevated walking or indoor portal'if interior=='none'else 'blocking box footprint; authored ground entrance; shared single-floor educational interior'
    source=ref['referenceUrl']
    if cid=='SKY-01':source='https://www.burjkhalifa.ae/the-tower/architecture-design/'
    meta={'assetId':stem,'koreanName':ref['name'],'englishName':ref['englishName'],'category':'building',
        'colorTreatment':'opaque pastel PBR and linear vertex colours; raised pale trim',
        'housing':{'createdDate':'2026-10-27','sourceCandidateId':cid,'group':'랜드마크 · '+ref['group'],
            'entrance':entrance,'interiorType':interior,'collisionRecommendation':recommendation,
            'source':'original authored stylized landmark exterior; no external mesh or image texture',
            'sourceReferences':[source],'referenceDate':'2026-10-27','sourceScope':ref['modelScope'],
            'designFeatures':FEATURES[cid],'landmarkStructure':features,'walkSurface':walk,
            'designStatus':'stylized silhouette interpretation; not a measured replica',
            'functionStatus':'authored stair and deck walking; no separate indoor room'if walk else 'static exterior; common ground portal only where enabled',
            'reviewStatus':'pilot awaiting user visual review','generatorRevision':'landmark-pilot-r1'}}
    materials=copy.deepcopy(MATERIALS)
    if walk:materials.append({'name':'Pavilion removable roof','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.9}})
    extras,nbytes=export_glb(h.mesh,str(file),meta,materials)
    if walk:
        raw=file.read_bytes();size=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+size]);binary=raw[20+size:]
        primitives=doc['meshes'][0]['primitives'];body=[p for p in primitives if p['material']!=3];roof=[p for p in primitives if p['material']==3]
        doc['meshes']=[{'primitives':body},{'primitives':roof}]
        doc['nodes']=[{'name':stem,'children':[1,2]},{'name':'pavilion-body','mesh':0},{'name':'pavilion-roof','mesh':1}]
        payload=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode('utf-8');payload+=b' '*((-len(payload))%4)
        result=struct.pack('<III',0x46546C67,2,20+len(payload)+len(binary))+struct.pack('<II',len(payload),0x4E4F534A)+payload+binary
        file.write_bytes(result);nbytes=len(result)
    geometry=np.array([p for mat in sorted(h.mesh.tris)for t in h.mesh.tris[mat]for p in t[:3]],dtype='<f4').tobytes()
    row={'candidateId':cid,'assetId':stem,'koreanName':ref['name'],'englishName':ref['englishName'],'group':ref['group'],
        'glb':cid+'/'+stem+'.glb','preview':cid+'/'+stem+'-preview.png','sidePreview':cid+'/'+stem+'-side.png','rearPreview':cid+'/'+stem+'-rear.png',
        'dimensionsGameUnits':extras['nominalDimensionsGameUnits'],'triangles':extras['triangleCount'],'bytes':nbytes,
        'geometrySHA256':hashlib.sha256(geometry).hexdigest(),'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),
        'entrance':entrance,'interiorType':interior,'collisionRecommendation':recommendation,'recommendedDisplayScale':1,
        'designFeatures':FEATURES[cid],'landmarkStructure':features,'walkSurface':walk,'openingProbes':probes,'sourceReferences':[source],
        'sourceScope':ref['modelScope'],'metersPerGameUnit':None,'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z',
        'unitSystem':'EduWorld game units; raw numbers preserved','license':'internal project asset; not assigned for public redistribution',
        'reviewStatus':'pilot awaiting user visual review'}
    file.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    for key,yaw,pitch in [('preview',-.55,.36 if cid.startswith(('SKY','TWR')) else .55),('sidePreview',-math.pi/2,.10),('rearPreview',2.5,.62)]:render(h,OUT/row[key],720,yaw=yaw,pitch=pitch)
    (folder/'DESIGN.md').write_text('# '+ref['name']+' · 시범 외형\n\n'+ref['modelScope']+'\n\n필수 특징: '+' / '.join(FEATURES[cid])+'\n\n참고: '+source+'\n\n밝은 저폴리곤 외관 해석. 실측 복원·실제 내부를 구현한 것이 아닙니다. '+('경회루 계단과 마루 보행을 지원합니다. 지붕/다른 층 이동은 없습니다.'if walk else '출입: '+interior)+'\n',encoding='utf-8')
    print(cid+' '+str(row['triangles'])+' triangles',flush=True)
    return row,h

def publish(rows,models):
    (OUT/'manifest.json').write_text(json.dumps({'title':'랜드마크 시범8개','count':8,'plannedCandidates':64,'status':'first eight for review','assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    overview=Image.new('RGB',(1800,1040),'#f0ede4');d=ImageDraw.Draw(overview);d.text((25,20),'랜드마크 시범 8개 · 밝은 저폴리곤 외관',font=font(29),fill='#344b54')
    for i,r in enumerate(rows):
        x=i%4*450;y=75+i//4*475
        with Image.open(OUT/r['preview'])as im:im.thumbnail((440,390));overview.paste(im,(x+(450-im.width)//2,y))
        d.text((x+14,y+392),r['koreanName'],font=font(21),fill='#344b54')
        d.text((x+14,y+427),r['candidateId']+f" · H {r['dimensionsGameUnits']['height']:.2f} · {r['triangles']:,}면",font=font(16),fill='#627877')
    overview.save(OUT/'overview.jpg',quality=94)
    # One shared world scale, one shared baseline; includes a person and existing shop.
    combined=House();x=0;centres=[]
    for r,h in zip(rows,models):
        w=r['dimensionsGameUnits']['width'];x+=w/2+1;centres.append(x)
        for mat,ts in h.mesh.tris.items():combined.mesh.tris.setdefault(mat,[]).extend([(tuple(np.asarray(a)+(x,0,0)),tuple(np.asarray(b)+(x,0,0)),tuple(np.asarray(c)+(x,0,0)),n,col)for a,b,c,n,col in ts])
        x+=w/2+1
    combined.box(-8,0,0,5,3.5,4,'cream');combined.box(-8,3.5,0,5.4,.18,4.4,'roof',1)
    combined.box(-15,.78,0,.42,.70,.28,'blue');combined.cylinder(-15,1.48,0,.18,.32,'cream',12)
    combined.box(-15.12,0,0,.13,.8,.16,'wood');combined.box(-14.88,0,0,.13,.8,.16,'wood')
    render(combined,OUT/'scale-lineup.png',2000,yaw=0,pitch=0)
    points=np.array([p for ts in combined.mesh.tris.values()for t in ts for p in t[:3]]);lo=points.min(0);hi=points.max(0)
    scale=min(2000*.82/(hi[0]-lo[0]),2000*.78/(hi[1]-lo[1]));baseline=2000*.51+(lo[1]+hi[1])/2*scale
    with Image.open(OUT/'scale-lineup.png')as image:
        mask=np.any(np.asarray(image)!=np.array([240,237,228]),axis=2);ys=np.where(mask)[0];crop_top=max(0,int(ys.min())-60)
        image=image.crop((0,crop_top,2000,min(2000,int(baseline)+115)));draw=ImageDraw.Draw(image)
        draw.text((20,12),'동일 게임 축척 · 같은 바닥선 · 숫자는 게임 단위',font=font(23),fill='#344b54')
        draw.line((60,baseline+10-crop_top,1940,baseline+10-crop_top),fill='#b1bcb3',width=2)
        labels=[(-15,'성인',1.8),(-8,'점포',3.68)]+[(xx,name,r['dimensionsGameUnits']['height'])for xx,name,r in zip(centres,['부르즈','롯데','세계금융','토르소','에펠','루브르','경회루','숭례문'],rows)]
        for xx,name,height in labels:
            px=(xx-(lo[0]+hi[0])/2)*scale+1000
            draw.text((px,baseline+23-crop_top),name,font=font(19),anchor='mt',fill='#344b54')
            draw.text((px,baseline+53-crop_top),f'{height:.2f}',font=font(17),anchor='mt',fill='#617579')
        image.save(OUT/'scale-lineup.png')
    # Reuse existing proven self-contained GLB modal viewer, adjusting relative paths.
    sys.path.insert(0,str(OUT.parent/'commercial-culture-transport-650x2/source'))
    from build_collection import VIEWER,STYLE
    embedded=[{'assetId':r['assetId'],'name':r['koreanName'],'variant':'시범','embedded':base64.b64encode((OUT/r['glb']).read_bytes()).decode()}for r in rows]
    viewer=VIEWER.replace('../../../../../','../../../../').replace('MODELS',json.dumps(embedded,ensure_ascii=False))
    cards=''
    for r in rows:
        dim=r['dimensionsGameUnits'];cards+=f'<article data-name="{r["koreanName"]} {r["candidateId"]}"><img src="{r["preview"]}" alt="{r["koreanName"]}"><section><small>{r["candidateId"]}</small><h2>{r["koreanName"]}</h2><p>{" · ".join(r["designFeatures"])}</p><small>{dim["width"]:.2f} × {dim["depth"]:.2f} × {dim["height"]:.2f} 게임 단위 · {r["triangles"]:,}면</small><p>{"공통 실내 연결"if r["interiorType"]!="none"else "열린 전시형 · 별도 실내 없음"}</p><button data-view="{r["assetId"]}">3D 보기</button><p><a href="{r["sidePreview"]}">측면</a> · <a href="{r["rearPreview"]}">뒤·위</a> · <a href="{r["glb"]}" download>GLB</a> · <a href="{r["sourceReferences"][0]}">참고 자료</a></p></section></article>'
    page=f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>랜드마크 시범8개</title><style>{STYLE}</style><header><h1>랜드마크 · 첫 8개 검토</h1><p>64개 계획 중 서로 다른 구조를 대표하는 8개입니다. 각 건물의 대표 외형 하나씩 제작했습니다.</p><p><a href="scale-lineup.png">동일 축척 비교</a> · <a href="overview.jpg">전체 모아보기</a> · <a href="README.md">크기·기능 안내</a> · <a href="../research/landmarks-skyscrapers-64-2026-10-26/implementation-plan.html">64개 계획</a></p><p>높은 건물도 출입은 지상에서 공통 단층 실내로 전환합니다. 전망대·높은 마루 보행은 별도 기능입니다. 아래 개별 사진은 화면에 맞춘 크기입니다.</p><nav><input id="q" placeholder="이름·후보 ID 검색" aria-label="검색"><span id="count">8개</span></nav></header><main>{cards}</main><dialog id="viewer"><div class="viewerbar"><strong id="title"></strong><button id="close">닫기</button></div><p id="hint"></p><canvas id="canvas"></canvas></dialog>'+viewer+'<script>document.querySelector("#q").oninput=e=>{let count=0;document.querySelectorAll("article").forEach(a=>{a.hidden=!a.dataset.name.toLowerCase().includes(e.target.value.toLowerCase());if(!a.hidden)count++});document.querySelector("#count").textContent=count+"개"};</script></html>'
    page=page.replace('전망대·높은 마루 보행은 별도 기능입니다.','경회루는 계단과 마루 보행을 지원합니다. 다른 건물의 전망대·층간 이동은 별도 기능입니다.')
    (OUT/'gallery.html').write_text(page,encoding='utf-8')

def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--only',nargs='*');parser.add_argument('--publish-only',action='store_true');args=parser.parse_args()
    snapshot();refs=json.loads((OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26/references.json').read_text(encoding='utf-8'))['references']
    byid={r['id']:r for r in refs};rows=[];models=[]
    for cid in IDS:
        if args.publish_only or (args.only and cid not in args.only):
            r=json.loads((OUT/cid/('ew3d-landmark-'+cid.lower()+'-v1.asset.json')).read_text(encoding='utf-8'));h,_,_=BUILDERS[cid]();h.finalize()
        else:r,h=build_one(byid[cid])
        rows.append(r);models.append(h)
    publish(rows,models)

if __name__=='__main__':main()
