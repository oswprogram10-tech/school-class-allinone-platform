"""Phase 2: twenty-three distinct authored landmark silhouettes, no new packages."""
from pathlib import Path
import json,math,hashlib,copy,argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import build_pilot as b
from mesh_core import export_glb,hex_to_lin_rgba
H=b.House;P=b.P;OUT=b.OUT;GAME=b.GAME;PROJECT=b.PROJECT
RUN=PROJECT/'.mece/runs/EW-LANDMARK-PHASE2-20261027'
PLAN=OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26/implementation-plan.json'
P.update({k:hex_to_lin_rgba(v)for k,v in {'pearl':'#CFAAB2','bluealt':'#BDD7D5','glassdeep':'#84AFB6','palegold':'#CDBA8D','marble':'#F5EBD8'}.items()})

def lathe(h,profile,c='white',n=24,x=0,z=0):
    rings=[[(x+r*math.cos(a),y,z+r*math.sin(a))for a in np.linspace(0,-math.tau,n,endpoint=False)]for y,r in profile]
    b.loft(h,rings,c)
    return rings

def sphere(h,x,y,z,r,c='white',squash=1):
    before={k:len(v)for k,v in h.mesh.tris.items()};h.mesh.add_sphere(2,x,y,z,r,10,20,P[c])
    if squash!=1:
        start=before.get(2,0);new=h.mesh.tris[2][start:];h.mesh.tris[2]=h.mesh.tris[2][:start]
        for a,bb,cc,normal,col in new:
            points=[(p[0],y+(p[1]-y)*squash,p[2])for p in (a,bb,cc)];h.mesh.add_tri(2,*points,col)

def base(h,w,d):h.box(0,0,0,w,.16,d,'base')
def ribbon(h,x,y,z,w,height,c='blueglass',angle=0):
    old=h.transform;h.transform=(x,0,z,angle);h.box(0,y,.025,w,height,.035,c,2);h.transform=old

def windows(h,w,d,y,height,spacing=.55,c='blueglass'):
    for side in range(4):
        ww,dd=(w,d)if side%2==0 else(d,w);old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        for x in np.arange(-ww/2+.30,ww/2-.15,spacing):h.box(float(x),y+.16,dd/2+.025,.17,max(.1,height-.3),.038,c,2)
        h.transform=old

def tier(h,w,d,y,height,c='cream',glazing=True):
    h.box(0,y,0,w,height,d,c)
    h.box(0,y+height-.09,0,w+.08,.09,d+.08,'white')
    if glazing:windows(h,w,d,y,height)

def bands_on_triangle(h,pts,c='silver',spacing=.9):
    normal=np.cross(np.subtract(pts[1],pts[0]),np.subtract(pts[2],pts[0]));normal=normal/np.linalg.norm(normal)
    centre=np.mean(pts,axis=0)
    if np.dot(normal,(centre[0],0,centre[2]))<0:normal=-normal
    for y in np.arange(min(p[1]for p in pts)+.3,max(p[1]for p in pts),spacing):
        cross=[]
        for a,bb in zip(pts,pts[1:]+pts[:1]):
            if (a[1]-y)*(bb[1]-y)<0:
                t=(y-a[1])/(bb[1]-a[1]);cross.append(tuple(np.asarray(a)+(np.asarray(bb)-a)*t))
        if len(cross)==2:h.beam(tuple(np.asarray(cross[0])+normal*.035),tuple(np.asarray(cross[1])+normal*.035),.025,c,4)

def taipei():
    h=H();base(h,6.8,6.8);tier(h,5.8,5.8,.16,4.1,'blueglass')
    for i in range(8):
        y=4.26+i*2.85;lo=4.4-i*.065;hi=5.1-i*.065
        b.loft(h,[b.rect_ring(lo,lo,y),b.rect_ring(hi,hi,y+2.65)],'turquoise')
        h.box(0,y+2.64,0,hi+.12,.17,hi+.12,'silver',2)
        for j in range(1,5):b.band_ring(h,b.rect_ring(lo+(hi-lo)*j/5,lo+(hi-lo)*j/5,y+2.65*j/5),.014,'blueframe')
        for sx in (-1,1):
            for sz in (-1,1):h.box(sx*hi*.48,y+2.35,sz*hi*.48,.24,.48,.24,'ochre')
    tier(h,2.3,2.3,27.1,1.8,'turquoise');lathe(h,[(28.9,1.0),(30,.5),(31,.25),(33,.025)],'silver',12)
    return h,{'flaredGroups':8,'cornerOrnaments':True},[]

def one_world():
    h=H();base(h,6.4,6.4);tier(h,6,6,.16,2.2,'silver',False)
    bottom=[(3,2.36,3),(-3,2.36,3),(-3,2.36,-3),(3,2.36,-3)]
    top=[(0,27,3.6),(-3.6,27,0),(0,27,-3.6),(3.6,27,0)]
    for i in range(4):
        j=(i+1)%4
        for pts,c in [([bottom[i],bottom[j],top[i]],'blueglass'),([top[i],top[j],bottom[j]],'bluealt')]:
            centre=np.mean(pts,axis=0);b.face(h,pts,c,(centre[0],0,centre[2]),2);bands_on_triangle(h,pts)
    b.face(h,top,'silver',(0,1,0),2)
    for i in range(4):h.beam(bottom[i],top[i],.025,'silver',5);h.beam(bottom[(i+1)%4],top[i],.025,'silver',5)
    lathe(h,[(27,.20),(29,.14),(33.4,.025)],'silver',8)
    return h,{'triangularFacadePanels':8,'squareToDiamond':True},[]

def empire():
    h=H();base(h,8.8,6.6)
    for w,d,y,height in [(8.2,6,.16,2.1),(6.5,5.3,2.26,3.1),(5.0,4.4,5.36,14),(4.1,3.4,19.36,3.1),(3.1,2.6,22.46,2.8),(2.0,1.9,25.26,2.3)]:tier(h,w,d,y,height)
    for x in (-1.4,-.7,0,.7,1.4):h.box(x,5.4,2.24,.08,13.9,.08,'white')
    lathe(h,[(27.56,.70),(28.6,.56),(29.3,.25),(34,.025)],'silver',12)
    return h,{'setbackGroups':6,'verticalMasonryRibs':True,'antenna':True},[]

def chrysler():
    h=H();base(h,6.8,6.8);tier(h,6.2,6.2,.16,3.5);tier(h,4.6,4.6,3.66,15.9)
    for i in range(5):
        y=19.3+i*1.35;r=1.95-i*.31;rise=r*1.1
        poly=[(-r,y),(r,y)]+[(r*math.cos(a),y+rise*math.sin(a))for a in np.linspace(0,math.pi,13)[1:]]
        b.poly_extrude(h,poly,-r*.8,r*.8,'silver')
        for sign in (-1,1):
            for a in np.linspace(.35,math.pi-.35,5):
                cx=r*.72*math.cos(a);cy=y+rise*.70*math.sin(a)
                b.face(h,[(cx-.11,cy,sign*(r*.8+.015)),(cx+.11,cy,sign*(r*.8+.015)),(cx,cy+.24,sign*(r*.8+.015))],'blueframe',(0,0,sign),2)
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        for sign in (-1,1):b.poly_extrude(h,[(sign*2.1,17.7),(sign*2.9,18.1),(sign*2.1,18.5)],2.05,2.4,'silver')
        h.transform=old
    lathe(h,[(26.8,.28),(28.1,.12),(31.8,.018)],'silver',10)
    return h,{'archedCrownGroups':5,'triangularCrownWindows':True,'cornerOrnaments':True},[]

def shard():
    h=H();base(h,6.4,5.4)
    rings=[b.super_ring(2.8*(1-y/36),2.15*(1-y/36),y,n=8,p=6)for y in np.linspace(.16,24,16)]
    b.loft(h,rings)
    for y in np.arange(.6,24,.9):b.band_ring(h,b.super_ring(2.8*(1-y/36)+.015,2.15*(1-y/36)+.015,y,n=8,p=6),.013,'silver')
    ring=rings[-1]
    for i in range(8):
        a=ring[i];bb=ring[(i+1)%8];mid=(np.asarray(a)+bb)/2;apex=(mid[0]*.30,32-(i%4)*.8,mid[2]*.30)
        normal=np.array([mid[0],0,mid[2]]);normal=normal/np.linalg.norm(normal)*.03;pts=[a,bb,apex]
        b.face(h,pts,'blueglass',(mid[0],0,mid[2]),2);b.face(h,[tuple(np.asarray(p)-normal)for p in reversed(pts)],'bluealt',(-mid[0],0,-mid[2]),2)
        h.beam(a,apex,.018,'silver',4)
    return h,{'separateUpperShards':8,'openUnevenCrown':True},[]

def gherkin():
    h=H();base(h,6.8,6.8)
    def r(y):return .12+2.95*math.sin(math.pi*(.12+.88*y/22))**.72
    ys=np.linspace(.16,22,24);lathe(h,[(float(y),r(float(y)))for y in ys],'blueglass',24)
    for direction in (-1,1):
        for k in range(6):
            pts=[((r(float(y))+.025)*math.cos(k*math.tau/6+direction*float(y)*.13),float(y),(r(float(y))+.025)*math.sin(k*math.tau/6+direction*float(y)*.13))for y in ys]
            for a,bb in zip(pts,pts[1:]):h.beam(a,bb,.032,'blueframe',4)
    for y in np.arange(1,21,2.2):b.band_ring(h,b.super_ring(r(y)+.03,r(y)+.03,y,n=24,p=2),.018,'silver')
    return h,{'barrelProfile':True,'diagonalFamilies':2},[]

def leadenhall():
    h=H();base(h,6.6,6.2)
    def ring(y):return [(-2.8,y,-2.5),(-2.8,y,2.7-(y-2.4)*.21),(2.8,y,2.7-(y-2.4)*.21),(2.8,y,-2.5)]
    b.loft(h,[ring(y)for y in np.linspace(2.4,25,20)])
    for y in np.arange(3,25,1):b.band_ring(h,ring(y),.017,'silver')
    for y in np.arange(2.4,24,4.4):
        y2=min(25,y+4.4)
        for side in range(4):h.beam(ring(y)[side],ring(y2)[(side+1)%4],.055,'silver',5)
        z0=2.7-(y-2.4)*.21+.08;z1=2.7-(y2-2.4)*.21+.08
        h.beam((-2.76,y,z0),(2.76,y2,z1),.065,'white',6);h.beam((2.76,y,z0),(-2.76,y2,z1),.065,'white',6)
    for x in (-2.6,2.6):h.box(x,.16,-2.3,.22,2.3,.22,'silver')
    h.box(0,.16,2.6,1.6,2.0,.3,'blueglass',2)
    return h,{'wedgeFacade':True,'externalMegaFrame':True},[]

def bank_china():
    h=H();base(h,6.1,6.1);h.box(0,.16,0,5.4,17.8,5.4,'blueglass',2)
    heights=[29,25,20.8,24]
    for i,top in enumerate(heights):
        a=i*math.pi/2;old=h.transform;h.transform=(0,0,0,a)
        poly=[(-2.7,2.7),(2.7,2.7),(0,0)]
        rings=[[(x,y,z)for x,z in poly]for y in (17.9,top)]
        b.loft(h,rings,'blueglass');h.transform=old
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        for y in np.arange(1.0,heights[side]-1,4.2):
            yy=min(heights[side]-.1,y+4.1)
            h.beam((-2.65,y,2.80),(2.65,yy,2.80),.065,'white',5);h.beam((2.65,y,2.80),(-2.65,yy,2.80),.065,'white',5)
        for y in np.arange(1,heights[side],.8):h.box(0,float(y),2.755,5.4,.025,.035,'silver',2)
        h.transform=old
    h.cylinder(-2.0,29,1.9,.075,3.3,'silver',8,top=.025);h.cylinder(-1.2,29,1.9,.075,2.8,'silver',8,top=.025)
    return h,{'triangularUpperPrisms':4,'diagonalFacade':True,'masts':2},[]

def mahanakhon():
    h=H();base(h,6.7,6.7);grid=5;cell=1.1
    perimeter=[(x,0)for x in range(5)]+[(4,z)for z in range(1,5)]+[(x,4)for x in range(3,-1,-1)]+[(0,z)for z in range(3,0,-1)]
    for level in range(23):
        holes=set()
        if 4<=level<=20:
            index=(level-4)%16;holes={perimeter[(index+j)%16]for j in range(3)}
            for x,z in list(holes):
                if x in (0,4):holes.add((1 if x==0 else 3,z))
                elif z in(0,4):holes.add((x,1 if z==0 else 3))
        for x in range(grid):
            for z in range(grid):
                if(x,z)in holes:continue
                xx=(x-2)*cell;zz=(z-2)*cell;y=.16+level*1.2
                h.box(xx,y,zz,cell,1.18,cell,'blueglass',2)
                if x in(0,4)or z in(0,4):h.box(xx,y+1.14,zz,cell+.015,.04,cell+.015,'silver',2)
    return h,{'voxelGrid':5,'pixelRecessLevels':17,'realRemovedCells':True},[]

def zun():
    h=H();base(h,6.6,6.6)
    def r(y):return 2.20+(.8*(1-y/15)**2 if y<15 else .60*((y-15)/17)**2)
    ys=np.linspace(.16,32,21);rings=[b.super_ring(r(float(y)),r(float(y)),float(y),n=24,p=4)for y in ys];b.loft(h,rings)
    for i in range(0,24,2):
        for a,bb in zip(rings,rings[1:]):h.beam(a[i],bb[i],.022,'silver',4)
    for y in np.arange(1,32,3):b.band_ring(h,b.super_ring(r(y)+.015,r(y)+.015,y,n=24,p=4),.018,'silver')
    return h,{'roundedSquarePlan':True,'narrowWaist':True,'flaredCrown':True},[]

def leonard():
    h=H();base(h,7.4,7.4);h.box(0,.16,0,2.2,25.0,2.2,'blueglass',2)
    offsets=[(-.7,.3),(.5,-.4),(-.2,.7),(.8,.2),(-.9,-.5),(.4,.8),(.9,-.4),(-.5,-.8),(0,.4),(-.9,.3),(.7,-.7),(-.3,.8),(.8,.1),(-.4,-.5)]
    for i,(x,z)in enumerate(offsets):
        y=.16+i*1.8;w=4.1+(i%3)*.5;d=3.8+((i+1)%3)*.4
        h.box(x,y,z,w,1.7,d,'blueglass',2);h.box(x,y+1.66,z,w+.30,.14,d+.30,'white')
        for sx in (-1,1):h.box(x+sx*w*.46,y,z,.06,1.7,d,'silver',2)
    return h,{'offsetGroups':14,'cantileveredSlabs':True},[]

def cctv():
    h=H();base(h,10.3,7.8)
    for sign,height in [(-1,23),(1,20.5)]:
        rings=[]
        for y in np.linspace(.16,height,13):
            t=y/height;rings.append(b.rect_ring(2.6,2.8,float(y),x=sign*(3.3-1.35*t),z=sign*(1.5-.7*t)))
        b.loft(h,rings)
        for i in range(4):
            for j in range(0,len(rings)-2,2):h.beam(rings[j][i],rings[j+2][(i+1)%4],.045,'silver',5)
        for ring in rings:b.band_ring(h,ring,.018,'silver')
    h.box(0,18.8,0,6.5,3.2,4.4,'blueglass',2);h.box(0,.16,-2.85,7.6,1.8,1.1,'blueglass',2)
    for x in np.arange(-3.1,3.2,.8):h.beam((float(x),18.8,2.24),(min(3.2,float(x)+1.6),22,2.24),.04,'silver',5)
    return h,{'leaningTowers':2,'overhangingLink':True,'centralVoid':True},[{'name':'loop-void','origin':[0,10,8],'direction':[0,0,-1],'maxDistance':16}]

def n_seoul():
    h=H();base(h,5.8,5.8);h.cylinder(0,.16,0,.72,13.4,'white',16,top=.58)
    lathe(h,[(13.0,.8),(13.6,2.1),(14.8,2.4),(16.4,2.2),(16.8,1.0)],'white',24)
    lathe(h,[(14.0,2.25),(14.15,2.40),(15.3,2.35)],'blueglass',24)
    h.cylinder(0,16.6,0,.26,4.9,'silver',12,top=.14)
    for i in range(5):h.cylinder(0,21.2+i*.55,0,.16-.02*i,.55,'white'if i%2 else'red',8)
    h.box(0,.16,0,2.6,2.0,2.2,'white')
    return h,{'mainObservationHead':1,'antennaSections':5},[]

def cn_tower():
    h=H();base(h,6.2,6.2)
    lathe(h,[(.16,1.3),(15.8,.72),(20.8,.36),(27.0,.18)],'white',12)
    lathe(h,[(17.4,.7),(18.0,2.25),(18.4,2.5),(19.3,2.4),(19.6,.8)],'white',24)
    lathe(h,[(18.2,2.42),(18.5,2.52),(19.05,2.45)],'blueglass',24)
    lathe(h,[(22.4,.3),(22.6,.85),(23.1,.85),(23.3,.3)],'silver',16)
    for i in range(6):h.cylinder(0,26.0+i*.65,0,.16-i*.018,.66,'white'if i%2 else'red',8)
    h.box(0,.16,0,2.7,1.8,2.7,'white')
    return h,{'observationHeads':2,'taperedShaft':True},[]

def pearl():
    h=H();base(h,8.9,8.9)
    for i in range(3):
        a=i*math.tau/3;x,z=1.1*math.cos(a),1.1*math.sin(a)
        h.beam((3.5*math.cos(a),.16,3.5*math.sin(a)),(x,7,z),.30,'white',10);h.cylinder(x,6,z,.28,18,'white',12)
    for y,r in [(8.0,3.45),(18.6,2.5),(25.4,.9)]:
        sphere(h,0,y,0,r,'pearl')
        lathe(h,[(y-.48,r*.98),(y+.48,r*.98)],'blueglass',24)
    h.cylinder(0,24.8,0,.17,3.9,'silver',10,top=.035);h.box(0,.16,0,2.5,1.9,2.5,'white')
    return h,{'mainSpheres':2,'upperSmallSphere':1,'supportColumns':3},[]

def needle():
    h=H()
    for i in range(3):
        a=i*math.tau/3
        pts=[(3*math.cos(a),0,3*math.sin(a)),(.75*math.cos(a+.3),9,.75*math.sin(a+.3)),(1.45*math.cos(a+.5),15.0,1.45*math.sin(a+.5))]
        h.box(pts[0][0],0,pts[0][2],.8,.16,.8,'base')
        for p,q in zip(pts,pts[1:]):h.beam(p,q,.14,'white',8)
    lathe(h,[(14.5,1.4),(14.8,3.4),(15.3,3.7),(16.0,2.6),(16.7,1.8),(17.2,.2)],'white',32)
    lathe(h,[(15.0,3.52),(15.5,3.4),(15.9,2.8)],'blueglass',32)
    h.cylinder(0,17.1,0,.08,2.0,'silver',8,top=.015)
    return h,{'splayedLegs':3,'saucerHead':True},[]

def water_cube():
    h=H();base(h,14.4,12.4);h.box(0,.16,0,14,4.6,12,'blueglass',2)
    # Jittered polygon cushions, a stylized panel pattern without bitmap texture.
    for side in range(4):
        width=14 if side%2==0 else 12;depth=12 if side%2==0 else 14;old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        for row in range(3):
            for col in range(7):
                x=-width/2+(col+.5)*width/7;y=.24+(row+.5)*1.45;rx=width/7*.47;ry=.65
                pts=[(x+rx*math.cos(a)*(1+.06*math.sin(col+row)),y+ry*math.sin(a),depth/2+.035)for a in np.linspace(0,math.tau,7,endpoint=False)]
                centre=(x,y,depth/2+.12)
                for p,q in zip(pts,pts[1:]+pts[:1]):b.face(h,[p,q,centre],'bluealt'if(col+row)%3 else'turquoise',(0,0,1),2);h.beam(p,q,.025,'silver',4)
        h.transform=old
    for x in np.linspace(-6,6,7):
        for z in np.linspace(-5,5,6):h.box(float(x),4.77,float(z),1.8,.035,1.4,'bluealt',2)
    return h,{'polygonCushionFacades':4,'opaqueFoamPattern':True},[]

def elb():
    h=H();base(h,13.8,9.0);h.box(0,.16,0,13,3.5,8.2,'brick');windows(h,13,8.2,.3,3.1,.66,'door')
    controls=[12.0,9.0,10.5,8.8,11.7]
    def roof(x,z):
        t=(x+6.5)/13*4;i=min(3,int(t));q=t-i;q=(1-math.cos(q*math.pi))/2
        return controls[i]*(1-q)+controls[i+1]*q+.25*math.sin(z*math.pi/8)
    xs=np.linspace(-6.5,6.5,33)
    for x0,x1 in zip(xs,xs[1:]):
        for z in (-4.1,4.1):b.face(h,[(float(x0),3.9,z),(float(x1),3.9,z),(float(x1),roof(x1,z),z),(float(x0),roof(x0,z),z)],'blueglass',(0,0,1 if z>0 else-1),2)
        for z0,z1 in zip(np.linspace(-4.1,4.1,9),np.linspace(-4.1,4.1,9)[1:]):b.face(h,[(float(x0),roof(x0,z0),float(z0)),(float(x1),roof(x1,z0),float(z0)),(float(x1),roof(x1,z1),float(z1)),(float(x0),roof(x0,z1),float(z1))],'silver',(0,1,0),2)
    for x in (-6.5,6.5):b.face(h,[(x,3.9,-4.1),(x,3.9,4.1),(x,roof(x,4.1),4.1),(x,roof(x,-4.1),-4.1)],'blueglass',(1 if x>0 else-1,0,0),2)
    for x in np.linspace(-6.2,6.2,18):
        for y in (4.8,6.0,7.2,8.2):
            for z in (-4.15,4.15):h.mesh.add_prism_z(2,float(x),y,z-.015,z+.015,.16,8,P['blueframe'])
    h.box(0,3.67,0,13.1,.23,8.3,'white')
    return h,{'brickWarehouseBase':True,'waveRoofPeaks':3,'glazedUpperVolume':True},[]

def taj():
    h=H();base(h,14.4,14.4)
    clipped=[(-3.5,-2.8),(-2.8,-3.5),(2.8,-3.5),(3.5,-2.8),(3.5,2.8),(2.8,3.5),(-2.8,3.5),(-3.5,2.8)]
    b.loft(h,[[(x,y,z)for x,z in clipped]for y in (.16,4.5)],'marble')
    lathe(h,[(4.5,2.05),(5.1,2.15),(6.1,2.60),(7.1,2.4),(8.2,1.4),(9.0,.18)],'marble',24)
    lathe(h,[(9,.1),(9.5,.12),(10.2,.015)],'ochre',8)
    for x in(-2.6,2.6):
        for z in(-2.6,2.6):
            h.cylinder(x,4.5,z,.65,.65,'marble',12);lathe(h,[(5.15,.8),(5.6,.7),(6.2,.04)],'marble',16,x,z)
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        h.box(0,.3,3.53,1.8,2.3,.04,'door',1);h.arch(0,2.6,3.58,1.8,1.2,'white',.16,.10)
        for x in(-2.3,2.3):h.box(x,.5,3.54,.65,1.4,.035,'base');h.arch(x,1.9,3.57,.65,.45,'white',.08,.05)
        h.transform=old
    for x in(-6.1,6.1):
        for z in(-6.1,6.1):
            lathe(h,[(.16,.45),(6.9,.30),(7.1,.52),(7.3,.30),(8.0,.30),(8.5,.06)],'marble',12,x,z)
            for y in(2.6,5.0,6.9):h.cylinder(x,y,z,.48,.10,'white',12)
    return h,{'centralMausoleum':1,'cornerMinarets':4,'surroundingGardenIncluded':False},[]

def annulus(h,rx,rz,width,y,height,n=40,c='base',missing=None):
    for i in range(n):
        a,beta=math.tau*i/n,math.tau*(i+1)/n
        if missing and missing[0]<(a+beta)/2<missing[1]:continue
        p=lambda r,s,t:(r*math.cos(t),s,rz/rx*r*math.sin(t))
        outer0=p(rx,y,a);outer1=p(rx,y,beta);inner0=p(rx-width,y,a);inner1=p(rx-width,y,beta)
        for pts,normal in [([outer0,outer1,tuple(np.asarray(outer1)+(0,height,0)),tuple(np.asarray(outer0)+(0,height,0))],(math.cos((a+beta)/2),0,math.sin((a+beta)/2))),([inner1,inner0,tuple(np.asarray(inner0)+(0,height,0)),tuple(np.asarray(inner1)+(0,height,0))],(-math.cos((a+beta)/2),0,-math.sin((a+beta)/2))),([tuple(np.asarray(pnt)+(0,height,0))for pnt in[inner0,outer0,outer1,inner1]],(0,1,0))]:b.face(h,pts,c,normal)

def colosseum():
    h=H();base(h,21.0,16.0)
    for level in range(3):
        y=.16+level*1.95
        for i in range(32):
            a=i*math.tau/32
            if level==2 and 3<=i<=12:continue
            old=h.transform;h.transform=(9.35*math.cos(a),0,6.85*math.sin(a),math.pi/2-a)
            h.arch(0,y+1.05,0,1.28,.62,'cream',.15,.90)
            for sign in(-1,1):h.box(sign*.72,y,0,.18,1.14,.9,'cream')
            h.box(0,y+1.68,0,1.63,.24,.94,'base');h.transform=old
        annulus(h,9.8,7.3,1.05,y+1.87,.11,40,missing=(2.5*math.tau/32,12.5*math.tau/32)if level==2 else None)
    annulus(h,9.8,7.3,1.05,.16,.12,40)
    return h,{'ellipticalArena':True,'archLevels':3,'missingUpperSector':True},[{'name':'open-arena','origin':[0,10,0],'direction':[0,-1,0],'maxDistance':8}]

def pantheon():
    h=H();base(h,10.6,13.6)
    h.mesh.add_prism_y(0,0,-1.5,4.7,4.7,.16,4.0,32,P['cream'],cap_top=False,cap_bottom=True)
    rings=[]
    for a in np.linspace(0,math.acos(.55/4.8),12):rings.append([(4.8*math.cos(a)*math.cos(t),4.0+2.6*math.sin(a),-1.5+4.8*math.cos(a)*math.sin(t))for t in np.linspace(0,-math.tau,32,endpoint=False)])
    b.loft(h,rings,'base',caps=False);b.band_ring(h,rings[-1],.08,'white')
    columns=[(float(x),6.1)for x in np.linspace(-4.2,4.2,8)]+[(x,z)for z in(4.5,3.2)for x in(-3.6,-1.2,1.2,3.6)]
    for x,z in columns:
        h.cylinder(x,.16,z,.19,3.7,'white',12);h.box(x,3.86,z,.52,.24,.52,'white')
    h.box(0,4.1,4.7,10,.28,3.8,'cream');b.poly_extrude(h,[(-5,4.38),(5,4.38),(0,6.0)],2.8,6.6,'cream')
    for side in(-1,1):h.beam((side*5,4.42,6.67),(0,6.05,6.67),.07,'white',6)
    return h,{'porticoColumns':16,'rotundaAndDome':True,'openOculus':True},[{'name':'oculus','origin':[0,9,-1.5],'direction':[0,-1,0],'maxDistance':6}]

def giza():
    h=H();base(h,18.4,18.4)
    for i in range(14):
        y=.16+i*.80;yy=y+.80;w=18*(1-i/14);ww=max(.04,18*(1-(i+1)/14))
        b.loft(h,[b.rect_ring(w,w,y),b.rect_ring(ww,ww,yy)],'sand'if i%3 else'palegold',caps=False)
        for side in range(4):
            old=h.transform;h.transform=(0,0,0,side*math.pi/2)
            h.beam((-w/2,y+.01,w/2),(w/2,y+.01,w/2),.017,'base',4);h.transform=old
    return h,{'singlePyramid':True,'stoneCourseBands':14},[]

def castillo():
    h=H();base(h,17.2,17.2)
    for i in range(9):
        w=16-i*1.2;y=.16+i*.78;h.box(0,y,0,w,.77,w,'sand');h.box(0,y+.70,0,w+.08,.07,w+.08,'cream')
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2)
        for i in range(28):h.box(0,0,8-(i+.5)*5.0/28,1.7,(i+1)*7.2/28,5.0/28+.01,'base')
        h.transform=old
    h.box(0,7.2,0,3.6,1.8,3.6,'cream');h.box(0,9.0,0,3.9,.28,3.9,'sand');h.box(0,7.2,1.82,.8,1.4,.04,'door',1)
    return h,{'steppedTerraces':9,'stairFacades':4,'upperTemple':True,'stairsAreExteriorOnly':True},[]

BUILDERS=dict(zip(['SKY-03','SKY-05','SKY-06','SKY-07','SKY-09','SKY-10','SKY-11','SKY-12','SKY-18','SKY-20','SKY-21','SKY-23','TWR-02','TWR-05','TWR-06','TWR-08','CUL-08','CUL-09','HER-01','HER-02','HER-03','HER-11','HER-12'],[taipei,one_world,empire,chrysler,shard,gherkin,leadenhall,bank_china,mahanakhon,zun,leonard,cctv,n_seoul,cn_tower,pearl,needle,water_cube,elb,taj,colosseum,pantheon,giza,castillo]))
OPEN={'TWR-08','HER-02','HER-11','HER-12'}

def create(cid):
    ref=next(r for r in json.loads(PLAN.read_text(encoding='utf-8'))['assets']if r['id']==cid);h,structure,probes=BUILDERS[cid]()
    interior='none'if cid in OPEN else'culture'if cid.startswith(('CUL','HER'))else'office'
    pts=np.asarray([p for ts in h.mesh.tris.values()for t in ts for p in t[:3]]);lo=pts.min(0);hi=pts.max(0);off=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])
    if interior!='none':
        entry_z={'HER-01':3.61,'HER-03':3.25}.get(cid,float(hi[2])+.025)
        if cid.startswith('TWR')or cid=='SKY-23':h.box(0,.16,entry_z*.52,1.7,1.95,max(.5,entry_z),'white')
        b.door(h,entry_z);h.entrance=(0,0,max(float(hi[2])+.24,h.entrance[2]))
    # A ground entry marker can extend the last bounds by a small amount.
    pts=np.asarray([p for ts in h.mesh.tris.values()for t in ts for p in t[:3]]);lo=pts.min(0);hi=pts.max(0);off=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])
    if interior!='none':h.entrance=(0,0,float(hi[2])+.12)
    for probe in probes:probe['origin']=(np.asarray(probe['origin'])-off).tolist()
    h.finalize();stem='ew3d-landmark-'+cid.lower()+'-v1';folder=OUT/cid;folder.mkdir(parents=True,exist_ok=True);file=folder/(stem+'.glb')
    entrance={'x':round(h.entrance[0],5),'y':0,'z':round(h.entrance[2],5),'side':'+Z','source':'authored ground approach'}
    recommendation='non-blocking decorative open structure; no indoor portal'if interior=='none'else'blocking box footprint; authored ground portal; shared single-floor interior'
    features=[ref['recipe'],ref['gameProposal'],ref['modelScope']]
    meta={'assetId':stem,'koreanName':ref['name'],'englishName':ref['englishName'],'category':'building','colorTreatment':'opaque pastel PBR with linear vertex colours and raised framing',
        'housing':{'createdDate':'2026-10-27','sourceCandidateId':cid,'phase':2,'group':'랜드마크 · '+ref['group'],'entrance':entrance,'interiorType':interior,'collisionRecommendation':recommendation,
            'source':'original authored stylized landmark exterior; no third-party mesh or texture','sourceReferences':[ref['referenceUrl']],'sourceScope':ref['modelScope'],'landmarkStructure':structure,
            'designStatus':'stylized landmark silhouette; not measured reconstruction','functionStatus':'static exterior and common ground entry where enabled; upper-deck movement not added','reviewStatus':'phase 2 ready for visual review','generatorRevision':'landmark-phase2-r1'}}
    extras,nbytes=export_glb(h.mesh,str(file),meta,copy.deepcopy(b.MATERIALS));geometry=np.asarray([p for mat in sorted(h.mesh.tris)for t in h.mesh.tris[mat]for p in t[:3]],dtype='<f4').tobytes()
    row={'candidateId':cid,'assetId':stem,'phase':2,'koreanName':ref['name'],'englishName':ref['englishName'],'group':ref['group'],
        'glb':cid+'/'+stem+'.glb','preview':cid+'/'+stem+'-preview.png','sidePreview':cid+'/'+stem+'-side.png','rearPreview':cid+'/'+stem+'-rear.png','dimensionsGameUnits':extras['nominalDimensionsGameUnits'],
        'triangles':extras['triangleCount'],'bytes':nbytes,'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),'geometrySHA256':hashlib.sha256(geometry).hexdigest(),
        'entrance':entrance,'interiorType':interior,'collisionRecommendation':recommendation,'recommendedDisplayScale':1,'designFeatures':features,'landmarkStructure':structure,'openingProbes':probes,'sourceReferences':[ref['referenceUrl']],
        'sourceScope':ref['modelScope'],'metersPerGameUnit':None,'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z','unitSystem':'EduWorld game units; raw numbers preserved','license':'internal project asset; not assigned for public redistribution','reviewStatus':'phase 2 ready for user review'}
    assert row['triangles']<=20000,(cid,row['triangles'])
    file.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    for key,yaw,pitch in [('preview',.6 if cid=='SKY-23'else-.6,.34 if cid.startswith(('SKY','TWR'))else.55),('sidePreview',-math.pi/2,.10),('rearPreview',2.5,.65)]:b.render(h,OUT/row[key],640,yaw=yaw,pitch=pitch)
    (folder/'DESIGN.md').write_text('# '+ref['name']+'\n\n범위: '+ref['modelScope']+'\n\n형태: '+ref['recipe']+'\n\n검토: '+ref['acceptanceFocus']+'\n\n참고: '+ref['referenceUrl']+'\n\n게임용 독자 조형이며 실측·실제 내부 복원은 아닙니다. '+('높은 층/계단 보행 없이 외관 전시형입니다.'if interior=='none'else'지상에서 공통 '+interior+' 실내로 전환합니다.')+'\n',encoding='utf-8')
    print(cid+' '+str(row['triangles'])+' triangles',flush=True);return row

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--only',nargs='*');parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
    assert (RUN/'baseline.json').is_file(),'Snapshot must complete first'
    source=json.loads(PLAN.read_text(encoding='utf-8'));ids=[r['id']for r in source['assets']if r['phase']==2];assert set(ids)==set(BUILDERS)and len(ids)==23
    existing=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'));items=[dict(zip(existing['fields'],r))for r in existing['assets']]
    audit=[]
    for r in source['assets']:
        if r['id']not in ids:continue
        needle=r['name'].replace(' ','').lower();matches=[x['path']for x in items if needle in x['name'].replace(' ','').lower()and not x['path'].startswith('assets/library/buildings/landmarks-64/')]
        assert not matches,(r['id'],matches);audit.append({'id':r['id'],'name':r['name'],'existingNameMatches':matches,'decision':'new authored model; metadata/name audit, not all-view visual inspection of every existing model'})
    (RUN/'existing-assets-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    chosen=args.only or ids
    with ProcessPoolExecutor(max_workers=args.workers)as pool:list(pool.map(create,chosen))
    rows=[json.loads((OUT/cid/('ew3d-landmark-'+cid.lower()+'-v1.asset.json')).read_text(encoding='utf-8'))for cid in ids]
    (OUT/'phase2-manifest.json').write_text(json.dumps({'count':23,'phase':2,'assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
