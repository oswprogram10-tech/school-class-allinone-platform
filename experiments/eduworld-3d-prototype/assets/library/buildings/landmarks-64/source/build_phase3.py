"""Phase 3: original, bounded-core landmark geometry using the existing exporter."""
import math,json,copy,hashlib,argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import build_phase2 as p
b=p.b;H=p.H;P=p.P;OUT=p.OUT;GAME=p.GAME;PROJECT=p.PROJECT
RUN=PROJECT/'.mece/runs/EW-LANDMARK-PHASE3-20261027'

def result(h,**features):return h,features,[]
def shifted_ring(ring,x=0,z=0):return[(xx+x,y,zz+z)for xx,y,zz in ring]
def dome(h,x,y,z,r,rise,c='cream',hole=.03):
    rings=[[(x+r*math.cos(a)*math.cos(t),y+rise*math.sin(a),z+r*math.cos(a)*math.sin(t))for t in np.linspace(0,-math.tau,24,endpoint=False)]for a in np.linspace(0,math.acos(hole/r),10)]
    b.loft(h,rings,c,caps=False)
    if hole<.05:b.face(h,rings[-1],c,(0,1,0))
    return rings

def shanghai():
    h=H();p.base(h,7.6,7.6);rings=[]
    for i in range(37):
        t=i/36;angle=2.1*t;ring=[]
        for a in np.linspace(0,-math.tau,30,endpoint=False):
            r=(3.35*(1-.43*t))*(1+.105*math.cos(3*a));x=r*math.cos(a);z=r*math.sin(a)
            ring.append((x*math.cos(angle)+z*math.sin(angle),.16+t*34,-x*math.sin(angle)+z*math.cos(angle)))
        rings.append(ring)
    b.loft(h,rings,'blueglass')
    for ring in rings[::2]:b.band_ring(h,ring,.024,'silver')
    for j in range(0,30,5):
        for a,bb in zip(rings,rings[1:]):h.beam(a[j],bb[j],.043,'silver',5)
    dome(h,0,34.16,0,1.75,.6,'bluealt')
    return result(h,twistingRoundedTriangularShaft=True,rotationDegrees=120,taperedCrown=True)

def petronas():
    h=H();p.base(h,13.8,7.4)
    for cx in(-3.5,3.5):
        for k in range(8):
            y=.16+k*3.0;r=2.28*(1-.055*k);ring=[]
            for a in np.linspace(0,-math.tau,16,endpoint=False):
                rad=r*(1+.15*math.cos(8*a));ring.append((cx+rad*math.cos(a),y,rad*math.sin(a)))
            b.loft(h,[ring,[(x,y+2.97,z)for x,_,z in ring]],'blueglass')
            for dy in(.6,2.1):b.band_ring(h,[(x,y+dy,z)for x,_,z in ring],.036,'silver')
        p.lathe(h,[(24.16,1.4),(25.5,1.2),(26.3,.9),(27.5,.55),(28.7,.18),(30.2,.025)],'silver',16,cx)
    h.box(0,13.1,0,4.1,.7,1.25,'blueglass',2)
    for z in(-.68,.68):
        h.beam((-2.1,13.1,z),(2.1,13.1,z),.09,'silver');h.beam((-2,13.8,z),(2,13.8,z),.09,'silver')
        for x in np.linspace(-1.8,1.8,7):h.beam((float(x),13.1,z),(float(x)+.5,13.8,z),.035,'silver',4)
        for sign in(-1,1):h.beam((sign*3.5,8.3,z),(sign*1.8,13.2,z),.10,'silver')
    return result(h,towers=2,eightLobedStarPlan=True,skybridge=1,scope='two towers and connecting bridge only')

def jinmao():
    h=H();p.base(h,7.5,7.5);y=.16
    for i in range(12):
        w=6.3-i*.39;hh=3.1-i*.115
        p.tier(h,w,w,y,hh,'blueglass',False)
        for dy in np.arange(.25,hh,.45):b.band_ring(h,b.rect_ring(w+.035,w+.035,y+float(dy)),.028,'silver')
        for x in(-w/2,w/2):
            for z in(-w/2,w/2):h.box(x,y,z,.12,hh,.12,'silver')
        y+=hh
    p.lathe(h,[(y,1.0),(y+1.8,.7),(y+3.5,.04)],'silver',8)
    return result(h,steppedPagodaGroups=12,metalCrown=True)

def cayan():
    h=H();p.base(h,7.4,7.4);rings=[b.rect_ring(4.5,5.7,.16+i*.78,i/32*math.pi/2)for i in range(33)];b.loft(h,rings,'bluealt')
    for ring in rings:b.band_ring(h,ring,.027,'white')
    for j in range(4):
        for a,bb in zip(rings,rings[1:]):h.beam(a[j],bb[j],.055,'white',5)
    return result(h,rectangularTwistingShaft=True,quarterTurn=True)

def marina():
    h=H();p.base(h,14.4,7.2)
    for x in(-4.6,0,4.6):
        rings=[b.rect_ring(2.8,3.8,.16+t*14,x=x,z=-.9*math.sin(t*math.pi/2))for t in np.linspace(0,1,20)];b.loft(h,rings,'blueglass')
        for r in rings:b.band_ring(h,r,.035,'cream')
        for z in(-1.9,1.9):h.beam((x-1.38,.16,z),(x-1.38,14.16,z-.9),.10,'cream')
    b.loft(h,[[(7.2*math.cos(a),y,-.5+2.1*math.sin(a))for a in np.linspace(0,-math.tau,40,endpoint=False)]for y in(14.16,14.7)],'cream')
    b.loft(h,[[(6.8*math.cos(a),y,-.5+1.75*math.sin(a))for a in np.linspace(0,-math.tau,40,endpoint=False)]for y in(14.7,14.78)],'green')
    h.box(0,14.79,.35,7.5,.025,.7,'bluealt',2)
    return result(h,towers=3,boatLikeSkyDeck=True,scope='three connected towers and skydeck only',poolIsStaticColour=True)

def bow():
    h=H();p.base(h,10,7.4)
    # A convex bowed lens rather than a rectangular slab.
    plan=[(4.6*math.sin(a),2.8*math.cos(a)-.65)for a in np.linspace(-math.pi/2,math.pi/2,19)]+[(4.6*math.sin(a),.85*math.cos(a)-.65)for a in np.linspace(math.pi/2,-math.pi/2,19)]
    b.loft(h,[[(x,y,z)for x,z in plan]for y in(.16,23.2)],'blueglass')
    for side in(0,1):
        rz=2.8 if side==0 else .85
        for iy in range(7):
            for j in range(6):
                a0=-math.pi/2+j*math.pi/6;a1=a0+math.pi/6
                v=lambda a,y:(4.64*math.sin(a),y,(rz+.04)*math.cos(a)-.65)
                h.beam(v(a0,.3+iy*3.2),v(a1,.3+(iy+1)*3.2),.064,'silver',5)
                h.beam(v(a1,.3+iy*3.2),v(a0,.3+(iy+1)*3.2),.064,'silver',5)
    return result(h,bowedLensPlan=True,largeTriangularDiagrid=True)

def skytree():
    h=H();p.base(h,7.6,7.6)
    rings=[]
    for i in range(21):
        t=i/20;rr=3.3*(1-t)+.75*t
        rings.append([(rr*(1+.20*(1-t)*math.cos(3*a))*math.cos(a),.16+24*t,rr*(1+.20*(1-t)*math.cos(3*a))*math.sin(a))for a in np.linspace(0,-math.tau,12,endpoint=False)])
    for i,(a,bb)in enumerate(zip(rings,rings[1:])):
        for j in range(12):h.beam(a[j],bb[j],.065,'white',5);h.beam(a[j],bb[(j+1)%12],.027,'white',4)
        b.band_ring(h,a,.045,'white')
    p.lathe(h,[(23.5,1.4),(24.2,2.1),(25.2,2.1),(25.8,1.2),(27.5,.75),(28,1.25),(28.9,1.25),(29.2,.65)],'white',24)
    for y,r in((24.35,2.12),(28.15,1.27)):h.cylinder(0,y,0,r,.55,'blueglass',24)
    p.lathe(h,[(29.2,.45),(34,.25),(36,.025)],'white',12)
    return result(h,triangularBaseToRoundShaft=True,observationHeads=2,openLattice=True)

def tokyo():
    h=H();p.base(h,9.4,9.4);levels=[(.16,4.0),(4.1,2.8),(8.4,1.55),(12.4,.85),(17.0,.42)]
    for i,((y,r),(yy,rr))in enumerate(zip(levels,levels[1:])):
        c='vermillion'if i%2==0 else'white'
        for sx in(-1,1):
            for sz in(-1,1):h.beam((sx*r,y,sz*r),(sx*rr,yy,sz*rr),.16-i*.025,c,6)
        for axis in range(2):
            for sign in(-1,1):
                pts=[(-r,y,sign*r),(r,y,sign*r),(-rr,yy,sign*rr),(rr,yy,sign*rr)]if axis==0 else[(sign*r,y,-r),(sign*r,y,r),(sign*rr,yy,-rr),(sign*rr,yy,rr)]
                h.beam(pts[0],pts[3],.07,c,5);h.beam(pts[1],pts[2],.07,c,5)
        b.band_ring(h,b.rect_ring(r*2,r*2,y),.09,c)
    for y,w,hh in((8.0,4.4,1.0),(16.4,1.8,.65)):
        h.box(0,y,0,w,hh,w,'white');h.box(0,y+.2,0,w+.02,.45,w+.02,'blueglass',2)
    for i in range(9):h.cylinder(0,17+i*.65,0,max(.035,.25-i*.025),.65,'vermillion'if i%2 else'white',8)
    return result(h,splayedLatticeLegs=4,observationHeads=2,alternatingRedWhite=True)

def shell_patch(h,x,z,w,length,rise,y=1.0,c='white',angle=0):
    old=h.transform;h.transform=(x,0,z,angle)
    # Arch cross-sections taper into a tall, pointed sail. Two skins and closed rims.
    def point(t,a,under=0):return(w*(.10+.90*math.sin(math.pi*t/2))*math.cos(a),y+rise*math.sin(math.pi*t/2)*math.sin(a)-under,length*(t-.5))
    for it in range(12):
        for ia in range(12):
            t0=it/12;t1=(it+1)/12;a0=ia*math.pi/12;a1=(ia+1)*math.pi/12
            for under in(0,.08):b.face(h,[point(t0,a0,under),point(t1,a0,under),point(t1,a1,under),point(t0,a1,under)],c,(0,-1 if under else 1,0),2)
    for a in(0,math.pi):
        for t in np.linspace(0,1,12,endpoint=False):b.face(h,[point(t,a),point(t+1/12,a),point(t+1/12,a,.08),point(t,a,.08)],c,(math.cos(a),0,0),2)
    for t in(0,1):
        for a in np.linspace(0,math.pi,12,endpoint=False):b.face(h,[point(t,a),point(t,a+math.pi/12),point(t,a+math.pi/12,.08),point(t,a,.08)],c,(0,0,1 if t else-1),2)
    for a in np.linspace(0,math.pi,7):
        for t in np.linspace(0,1,12,endpoint=False):h.beam(point(t,a),point(t+1/12,a),.024,'cream',4)
    h.transform=old

def sydney():
    h=H();p.base(h,18,12);h.box(0,.16,0,16.6,.8,10.4,'sand')
    for x,shift in((-3.2,0),(3.2,-.7)):
        for j,(length,rise)in enumerate(((5.5,6),(4.5,4.7),(3.6,3.1))):shell_patch(h,x,-2.6+j*3+shift,2.7,length,rise,1,'white',math.pi)
    for x in(-7.5,7.5):h.box(x,.96,0,.4,.8,7,'glassdeep',2)
    return result(h,shellGroups=2,orientedShells=6,scope='performance shells and podium only',displayScale=.78)

def lotus():
    h=H();p.base(h,14.4,14.4);h.cylinder(0,.16,0,5.8,.3,'cream',36)
    for ring in range(3):
        for j in range(9):
            a=j*math.tau/9+ring*.05;old=h.transform;h.transform=(0,0,0,a)
            # Closed faceted petal with a central ridge and narrowing tip.
            rows=[]
            for t in np.linspace(0,1,9):
                radius=(5.9-ring*1.05)*(1-t)+(.15+ring*.25)*t;y=.46+(5.2+ring*.75)*t
                width=(1.55-ring*.15)*math.sin(math.pi*t)**.65+.025
                rows.append([(-width,y,radius),(0,y+.24*math.sin(math.pi*t),radius-.35*math.sin(math.pi*t)),(width,y,radius)])
            for aa,bb in zip(rows,rows[1:]):
                for i in range(2):b.face(h,[aa[i],aa[i+1],bb[i+1],bb[i]],'white',(0,0,1),2)
            h.transform=old
    return result(h,petals=27,ninefoldPetalRings=3,scope='main sanctuary and base only')

def future():
    h=H();p.base(h,15.4,4.5);rx,ry,tube,cy=6.3,4.1,1.15,5.5
    def pt(u,v,extra=0):return((rx+(tube+extra)*math.cos(v))*math.cos(u),cy+(ry+(tube+extra)*math.cos(v))*math.sin(u),(tube+extra)*math.sin(v))
    for i in range(64):
        u=i*math.tau/64;uu=(i+1)*math.tau/64
        for j in range(16):
            v=j*math.tau/16;vv=(j+1)*math.tau/16;normal=(math.cos(u)*math.cos(v),math.sin(u)*math.cos(v),math.sin(v));b.face(h,[pt(u,v),pt(uu,v),pt(uu,vv),pt(u,vv)],'silver',normal,2)
    # Abstract broken angular strokes, deliberately not invented Arabic writing.
    for i in range(48):
        u=i*math.tau/48
        for v in(.6,1.3,2.1,4.1,4.8,5.6):
            if(i+int(v*10))%3:
                h.beam(pt(u,v,.025),pt(u+.055,v+.18,.025),.034,'glassdeep',4)
    return h,{'ellipticalTorus':True,'actualCentralVoid':True,'patterns':'abstract nonliteral strokes','displayScale':.9},[{'name':'central-hole','origin':[0,cy,8],'direction':[0,0,-1],'maxDistance':16}]

def birdnest():
    h=H();p.base(h,18,14);p.annulus(h,8.3,6.3,2.4,.16,2.7,48,'glassdeep')
    for y,w in((.4,2.4),(1.0,2.0),(1.6,1.6),(2.2,1.2)):p.annulus(h,6.2,4.7,w,y,.15,48,'red')
    def point(a,y):
        factor=1-.10*max(0,y-2.9);return(8.45*math.cos(a)*factor,y,6.45*math.sin(a)*factor)
    for i in range(64):
        a=i*math.tau/64;aa=a+.45+.16*math.sin(i*2.1)
        chain=[point(a+(aa-a)*t,.25+3.5*math.sin(t*math.pi/2))for t in np.linspace(0,1,9)]
        for aa,bb in zip(chain,chain[1:]):h.beam(aa,bb,.095,'silver',5)
    for y in(1.0,2.7,3.7):b.band_ring(h,[(8.4*math.cos(a)*(1-.035*y),y,6.4*math.sin(a)*(1-.035*y))for a in np.linspace(0,math.tau,64,endpoint=False)],.08,'silver')
    return h,{'ellipticalStadium':True,'irregularSteelWeave':True,'openCentralArena':True,'displayScale':.78},[{'name':'arena','origin':[0,8,0],'direction':[0,-1,0],'maxDistance':7}]

def oodi():
    h=H();p.base(h,14.4,7.8);h.box(0,.16,0,13.8,1.8,7.0,'glassdeep',2)
    for x in np.linspace(-7,7,29):
        yy=2.2+.9*math.sin((x+7)*math.pi/14);h.box(float(x),.16,3.55,.20,float(yy),.28,'lightwood')
    h.box(0,3.1,0,13.8,2.1,6.9,'bluealt',2)
    for x0,x1 in zip(np.linspace(-7.2,7.2,33),np.linspace(-7.2,7.2,33)[1:]):
        y0=5.4+.35*math.cos(x0*math.pi/7.2);y1=5.4+.35*math.cos(x1*math.pi/7.2)
        b.face(h,[(x0,y0,-3.9),(x1,y1,-3.9),(x1,y1,3.9),(x0,y0,3.9)],'white',(0,1,0),2)
    for x in np.linspace(-6.5,6.5,20):h.box(float(x),3.1,3.47,.045,2,.05,'white')
    return result(h,longLowLibrary=True,curvedTimberEave=True,wavingWhiteRoof=True)

def parthenon():
    h=H();p.base(h,11.6,21)
    for y,w,d in((.16,11.2,20.6),(.36,10.8,20.2),(.56,10.4,19.8)):h.box(0,y,0,w,.20,d,'cream')
    positions=[(float(x),z)for x in np.linspace(-4.7,4.7,8)for z in(-9.3,9.3)]+[(x,float(z))for x in(-4.7,4.7)for z in np.linspace(-9.3,9.3,17)[1:-1]]
    for k,(x,z)in enumerate(positions):
        ht=4.3 if k%13 else 2.9
        h.cylinder(x,.76,z,.26,ht,'cream',12,top=.22);h.box(x,.76+ht,z,.65,.24,.65,'cream')
    for x in(-4.7,4.7):h.box(x,5.3,0,.68,.45,18.8,'cream')
    for z in(-9.3,9.3):
        h.box(0,5.3,z,10,.45,.7,'cream')
        if z<0:b.poly_extrude(h,[(-4.8,5.75),(1.8,5.75),(-1.1,6.8)],z-.3,z+.3,'cream')
    for x,z,w,d,ht in[(-2.8,-2,.35,8,2.6),(2.8,1,.35,10,3),(0,-5,5,.4,2.5)]:h.box(x,.76,z,w,ht,d,'stone')
    return result(h,ruinInterpretation=True,outerColumnPositions=46,completeRoofIncluded=False,displayScale=.65)

def hagia():
    h=H();p.base(h,14.4,13.8);h.box(0,.16,0,8.2,4.0,8.0,'brick');h.box(0,4.16,0,6.5,.9,6.5,'cream');dome(h,0,5.06,0,3.45,2.4,'base')
    for z in(-4.0,4.0):dome(h,0,3.1,z,2.8,1.9,'base');h.box(0,.16,z,5.8,3.0,3.0,'cream')
    for x in(-4.5,4.5):
        for z in(-2.7,0,2.7):h.box(x,.16,z,1.2,3.3,1.15,'brick')
    for x in(-5.9,5.9):
        for z in(-5.7,5.7):
            p.lathe(h,[(.16,.48),(1.5,.42),(8.6,.22),(8.8,.44),(9.0,.23),(10.3,.23),(11.4,.02)],'cream',12,x,z)
    for x in np.linspace(-2.6,2.6,7):h.box(float(x),4.35,3.29,.22,.42,.04,'door',1)
    return result(h,mainDome=True,halfDomes=2,minarets=4,buttresses=True,scope='connected main sanctuary only')

def basil():
    h=H();p.base(h,13.4,13.4);h.box(0,.16,0,10.4,1.3,10.4,'brick')
    colours=['green','blue','vermillion','ochre','turquoise','red','jade','pearl']
    positions=[(0,0,8.8,1.25)]+[(4.0*math.cos(a),4.0*math.sin(a),5.5+(j%2)*1.2,.88)for j,a in enumerate(np.linspace(0,math.tau,8,endpoint=False))]
    for i,(x,z,y,r)in enumerate(positions):
        h.cylinder(x,1.46,z,r*.95,y-1.46,'brick',8);h.cylinder(x,y-.45,z,r*1.05,.35,'white',16)
        prof=[(y,r*.66),(y+.35,r),(y+.9,r*1.18),(y+1.55,r*.85),(y+2.15,.08)]
        p.lathe(h,prof,colours[(i-1)%8],20,x,z)
        for j in range(0,20,2):
            angle=j*math.tau/20
            for(a,ra),(bb,rb)in zip(prof,prof[1:]):h.beam((x+(ra+.025)*math.cos(angle),a,z+(ra+.025)*math.sin(angle)),(x+(rb+.025)*math.cos(angle+.25),bb,z+(rb+.025)*math.sin(angle+.25)),.035,'cream',4)
        h.cylinder(x,y+2.15,z,.035,.45,'ochre',6);h.beam((x-.17,y+2.42,z),(x+.17,y+2.42,z),.028,'ochre',5)
    return result(h,connectedOnionDomeChurch=True,majorDomes=9,largeSpiralPatterns=True)

def neuschwanstein():
    h=H();p.base(h,14.4,13.8)
    for x,z,w,d,hh in[(-4.5,0,3.5,10.8,6.0),(3.8,-2.8,4.7,6.0,8.1),(0,-5,7.6,2.8,6.4)]:
        old=h.transform;h.transform=(x,0,z,0);h.box(0,.16,0,w,hh,d,'cream');h.roof(w+.2,d+.2,.16+hh,1.7,'gable')
        for xx in np.arange(-w/2+.45,w/2,.85):
            for yy in np.arange(1.0,hh-.5,1.4):
                for zz in(-d/2-.025,d/2+.025):h.box(float(xx),float(yy),zz,.25,.65,.035,'glassdeep',2)
        h.transform=old
    for x,z,r,hh in[(-5.9,4.8,.8,9.8),(-5.9,-4.7,.8,9.2),(5.7,-5.2,1.0,11.8),(4.7,.2,.7,9.4),(1,-5.2,.65,10.0)]:
        h.cylinder(x,.16,z,r,hh,'cream',12);p.lathe(h,[(hh+.16,r*1.2),(hh+2.7,.025)],'roof',12,x,z)
        for y in(3.2,5.4,7.6):h.box(x,y,z+r+.02,.25,.65,.03,'door',1)
    h.arch(0,1.5,5.0,1.5,.7,'stone',.25,.4)
    return result(h,connectedCastleWings=True,majorTurrets=5,steepRoofs=True,scope='main connected castle; no mountain estate')

def golden():
    h=H();p.base(h,42,4.5);h.box(0,4.7,0,42,.28,2.5,'base')
    for x in(-10,10):
        for z in(-1.65,1.65):h.box(x,.16,z,.55,11.4,.55,'vermillion')
        for y in(3.7,7.1,10.7):h.box(x,y,0,.58,.34,3.3,'vermillion')
    def cy(x):return 5.5+5.7*(x/10)**2 if abs(x)<=10 else 11.2-(abs(x)-10)*.58
    for z in(-1.4,1.4):
        for x in np.linspace(-20,20,81)[:-1]:h.beam((float(x),cy(x),z),(float(x+.5),cy(x+.5),z),.075,'vermillion',6)
        for x in np.linspace(-19.5,19.5,53):
            if cy(x)>5:h.beam((float(x),4.98,z),(float(x),cy(x),z),.026,'vermillion',4)
        for x in np.arange(-20,20,1):h.beam((float(x),4.5,z),(float(x+1),4.72,z),.035,'vermillion',4)
    return result(h,suspensionTowers=2,mainCables=2,verticalHangers=True,staticExhibit=True,displayScale=.6)

def towerbridge():
    h=H();p.base(h,27,5.8);h.box(0,3.0,0,27,.28,3,'base')
    for x in(-6.7,6.7):
        for z in(-1.6,1.6):h.box(x,.16,z,3.2,8.8,1.0,'cream')
        h.box(x,6.8,0,3.2,1.0,3.9,'cream')
        for xx in(x-1.25,x+1.25):
            for z in(-1.7,1.7):
                h.cylinder(xx,6.6,z,.37,2.8,'stone',8);p.lathe(h,[(9.4,.52),(10.6,.025)],'roof',8,xx,z)
        for z in(-2.13,2.13):
            for yy in(4.2,5.6,7.2):h.box(x,yy,z,.55,.85,.035,'door',1)
    for z in(-1.25,1.25):
        h.beam((-6.7,7.2,z),(6.7,7.2,z),.15,'blue',6);h.beam((-6.7,8,z),(6.7,8,z),.10,'blue',6)
        for x in np.linspace(-6.5,6.5,18):h.beam((float(x),7.2,z),(float(x)+.5,8,z),.035,'blue',4)
        for sign in(-1,1):
            chain=[(sign*(6.7+t*6.6),7.8-4.5*t+.55*math.sin(math.pi*t),z)for t in np.linspace(0,1,16)]
            for a,bb in zip(chain,chain[1:]):h.beam(a,bb,.08,'blue',5)
    h.box(0,3.28,0,.06,.035,3.0,'blue')
    return result(h,stoneTowers=2,upperWalkways=True,bascules='closed static',displayScale=.8)

def millau():
    h=H();p.base(h,48,4.0)
    def deckz(x):return .0007*x*x
    for x in np.linspace(-24,24,49)[:-1]:h.box(float(x+.5),9,deckz(x+.5),1.02,.32,2.0,'silver')
    for x in np.linspace(-18,18,7):
        z=deckz(x)
        for sign in(-1,1):h.beam((float(x),.16,z),(float(x)+sign*.4,8.98,z),.19,'white',6)
        h.beam((float(x),9.32,z),(float(x),14,z),.15,'white',6)
        for dx in(-2.7,-1.8,-.9,.9,1.8,2.7):h.beam((float(x),13.7,z),(float(x+dx),9.32,deckz(x+dx)),.026,'silver',4)
    return result(h,piers=7,cableStayed=True,staticWholeSpan=True,displayScale=.55)

def jewel():
    h=H();p.base(h,14.4,14.4);rings=[]
    for a in np.linspace(0,math.acos(1.05/6.8),14):rings.append([(6.8*math.cos(a)*math.cos(t),.16+4.9*math.sin(a),6.8*math.cos(a)*math.sin(t))for t in np.linspace(0,-math.tau,48,endpoint=False)])
    b.loft(h,rings,'bluealt',caps=False)
    for ring in rings:b.band_ring(h,ring,.028,'silver')
    for j in range(0,48,2):
        for a,bb in zip(rings,rings[1:]):h.beam(a[j],bb[j],.035,'silver',4)
    b.band_ring(h,rings[-1],.08,'white')
    return h,{'glazedDome':True,'openCentralOculus':True,'interior':'generic transport, no waterfall simulation'},[{'name':'dome-oculus','origin':[0,9,0],'direction':[0,-1,0],'maxDistance':8}]

def twa():
    h=H();p.base(h,14.4,10.6);h.box(0,.16,0,10.5,2.2,7.2,'blueglass',2)
    centre=np.array([0,4.0,0]);tips=[np.array([-7,2.9,0]),np.array([0,4.8,5]),np.array([7,2.9,0]),np.array([0,4.8,-5])]
    def pt(a,bb,u,v,under=0):
        w=1-u-v;r=centre*w+a*u+bb*v;r[1]+=2.4*(u*v)-under;return tuple(r)
    n=12
    for k in range(4):
        a,bb=tips[k],tips[(k+1)%4]
        for i in range(n):
            for j in range(n-i):
                u=i/n;v=j/n
                for under in(0,.10):
                    normal=(0,-1 if under else 1,0)
                    b.face(h,[pt(a,bb,u,v,under),pt(a,bb,u+1/n,v,under),pt(a,bb,u,v+1/n,under)],'white',normal,2)
                    if i+j<n-1:b.face(h,[pt(a,bb,u+1/n,v,under),pt(a,bb,u+1/n,v+1/n,under),pt(a,bb,u,v+1/n,under)],'white',normal,2)
        for t in np.linspace(0,1,n,endpoint=False):b.face(h,[pt(a,bb,t,1-t),pt(a,bb,t+1/n,1-t-1/n),pt(a,bb,t+1/n,1-t-1/n,.10),pt(a,bb,t,1-t,.10)],'white',(a[0]+bb[0],0,a[2]+bb[2]),2)
    for x in(-4.5,4.5):h.beam((x,.16,0),(x*.8,3.8,0),.23,'white')
    return result(h,originalFlightCentreOnly=True,butterflyConcreteShell=True,hotelAnnexIncluded=False)

def liege():
    h=H();p.base(h,14.4,12.8);h.box(0,.16,0,13.6,.3,12.0,'cream')
    rings=[]
    for z in np.linspace(-5.8,5.8,19):
        ring=[(6.7*math.cos(a),.46+5.2*math.sin(a)*(1+.06*math.cos(z/2)),float(z))for a in np.linspace(0,math.pi,25)];rings.append(ring)
        for aa,bb in zip(ring,ring[1:]):h.beam(aa,bb,.075,'white',5)
    for j in range(25):
        for a,bb in zip(rings,rings[1:]):h.beam(a[j],bb[j],.024,'silver',4)
    for a,bb in zip(rings,rings[1:]):
        for j in range(24):b.face(h,[a[j],a[j+1],bb[j+1],bb[j]],'bluealt',(0,1,0),2)
    return result(h,archedStationRoof=True,repeatedStructuralRibs=19,scope='station roof and entry; no railway network')

BUILDERS=dict(zip(['SKY-02','SKY-08','SKY-14','SKY-16','SKY-22','SKY-24','TWR-03','TWR-04','CUL-01','CUL-05','CUL-06','CUL-07','CUL-10','HER-04','HER-05','HER-06','HER-07','INF-01','INF-02','INF-03','INF-04','INF-05','INF-06'],[shanghai,petronas,jinmao,cayan,marina,bow,skytree,tokyo,sydney,lotus,future,birdnest,oodi,parthenon,hagia,basil,neuschwanstein,golden,towerbridge,millau,jewel,twa,liege]))
OPEN={'TWR-04','HER-04','INF-01','INF-02','INF-03'}

def create(cid):
    ref=next(r for r in json.loads(p.PLAN.read_text(encoding='utf-8'))['assets']if r['id']==cid)
    phase=ref['phase'];h,structure,probes=BUILDERS[cid]();display=structure.pop('displayScale',1)
    interior='none'if cid in OPEN else'transport'if cid.startswith('INF')else'culture'if cid.startswith(('CUL','HER'))else'office'
    pts=np.asarray([pp for ts in h.mesh.tris.values()for t in ts for pp in t[:3]]);hi=pts.max(0)
    if interior!='none':
        if cid=='TWR-03':h.box(0,.16,hi[2]*.52,1.7,1.95,max(.5,float(hi[2])),'white')
        b.door(h,float(hi[2])+.025)
    pts=np.asarray([pp for ts in h.mesh.tris.values()for t in ts for pp in t[:3]]);lo=pts.min(0);hi=pts.max(0);off=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])
    if interior!='none':h.entrance=(0,0,float(hi[2])+.12)
    for probe in probes:probe['origin']=(np.asarray(probe['origin'])-off).tolist()
    h.finalize();stem='ew3d-landmark-'+cid.lower()+'-v1';folder=OUT/cid;folder.mkdir(parents=True,exist_ok=True);file=folder/(stem+'.glb')
    entrance={'x':round(h.entrance[0],5),'y':0,'z':round(h.entrance[2],5),'side':'+Z','source':'authored ground approach'}
    recommendation='non-blocking decorative open structure; no indoor portal'if interior=='none'else'blocking box footprint; authored ground portal; shared single-floor interior'
    features=[ref['recipe'],ref['gameProposal'],ref['modelScope']]
    meta={'assetId':stem,'koreanName':ref['name'],'englishName':ref['englishName'],'category':'building','colorTreatment':'opaque pastel PBR with raised pale framing',
      'housing':{'createdDate':'2026-10-28'if phase==4 else'2026-10-27','sourceCandidateId':cid,'phase':phase,'group':'랜드마크 · '+ref['group'],'entrance':entrance,'interiorType':interior,'recommendedDisplayScale':display,'collisionRecommendation':recommendation,'source':'original authored geometry; no copied mesh or texture','sourceReferences':[ref['referenceUrl']],'sourceScope':ref['modelScope'],'landmarkStructure':structure,'designStatus':'stylized silhouette; not measured reconstruction','functionStatus':'static exterior; common ground interior where enabled; no upper-deck navigation','reviewStatus':f'phase {phase} ready for visual review','generatorRevision':f'landmark-phase{phase}-r1'}}
    extras,nbytes=p.export_glb(h.mesh,str(file),meta,copy.deepcopy(b.MATERIALS));geometry=np.asarray([pp for mat in sorted(h.mesh.tris)for t in h.mesh.tris[mat]for pp in t[:3]],dtype='<f4').tobytes()
    row={'candidateId':cid,'assetId':stem,'phase':phase,'koreanName':ref['name'],'englishName':ref['englishName'],'group':ref['group'],'glb':cid+'/'+stem+'.glb','preview':cid+'/'+stem+'-preview.png','sidePreview':cid+'/'+stem+'-side.png','rearPreview':cid+'/'+stem+'-rear.png','dimensionsGameUnits':extras['nominalDimensionsGameUnits'],'triangles':extras['triangleCount'],'bytes':nbytes,'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),'geometrySHA256':hashlib.sha256(geometry).hexdigest(),'entrance':entrance,'interiorType':interior,'collisionRecommendation':recommendation,'recommendedDisplayScale':display,'designFeatures':features,'landmarkStructure':structure,'openingProbes':probes,'sourceReferences':[ref['referenceUrl']],'sourceScope':ref['modelScope'],'metersPerGameUnit':None,'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z','unitSystem':'EduWorld game units; raw numbers preserved','license':'internal project asset; not assigned for public redistribution','reviewStatus':f'phase {phase} ready for user review'}
    assert row['triangles']<=20000,(cid,row['triangles'])
    file.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    for key,yaw,pitch in [('preview',-.6,.34 if cid.startswith(('SKY','TWR'))else.55),('sidePreview',-math.pi/2,.1),('rearPreview',2.5,.65)]:b.render(h,OUT/row[key],640,yaw=yaw,pitch=pitch)
    (folder/'DESIGN.md').write_text('# '+ref['name']+'\n\n범위: '+ref['modelScope']+'\n\n형태: '+ref['recipe']+'\n\n검토: '+ref['acceptanceFocus']+'\n\n참고: '+ref['referenceUrl']+'\n\n원본 게임용 독자 조형. 실측·실제 내부 복원이 아닙니다. 표시 배율 '+str(display)+'. '+('정적 외관 전시형. 도로/계단/교량 통행 기능 없음.'if interior=='none'else'지상에서 공통 '+interior+' 단층 실내로 전환. 상층 이동은 포함하지 않습니다.')+'\n',encoding='utf-8')
    print(cid+' '+str(row['triangles'])+' triangles',flush=True);return row

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--only',nargs='*');parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
    assert (RUN/'baseline.json').is_file();ids=[r['id']for r in json.loads(p.PLAN.read_text(encoding='utf-8'))['assets']if r['phase']==3];assert set(ids)==set(BUILDERS)and len(ids)==23
    with ProcessPoolExecutor(max_workers=args.workers)as pool:list(pool.map(create,args.only or ids))
    rows=[json.loads((OUT/cid/('ew3d-landmark-'+cid.lower()+'-v1.asset.json')).read_text(encoding='utf-8'))for cid in ids]
    (OUT/'phase3-manifest.json').write_text(json.dumps({'count':23,'phase':3,'assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
