"""Last ten planned landmarks. Existing geometry/export pipeline, no dependencies."""
import json,math,argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import build_phase3 as shared
p=shared.p;b=shared.b;H=shared.H;OUT=shared.OUT;GAME=shared.GAME;PROJECT=shared.PROJECT
RUN=PROJECT/'.mece/runs/EW-LANDMARK-PHASE4-20261028'

def result(h,**f):return h,f,[]

def aqua():
    h=H();p.base(h,8,7);h.box(0,.16,0,4.2,26.2,3.4,'blueglass',2)
    for i in range(35):
        y=.22+i*.75;phase=(i%6)*.52;points=[]
        for a in np.linspace(0,-math.tau,40,endpoint=False):
            wave=.20*math.sin(3*a+phase)+.13*math.sin(5*a-phase*.7)
            x=(2.9+wave)*math.copysign(abs(math.cos(a))**.5,math.cos(a));z=(2.35+wave*.8)*math.copysign(abs(math.sin(a))**.5,math.sin(a));points.append((x,y,z))
        b.loft(h,[points,[(x,y+.09,z)for x,_,z in points]],'white')
    h.box(0,26.4,0,4.1,.18,3.3,'blueframe',2)
    return result(h,representativeBalconyPatterns=6,wavyFloorPlates=35,glazedRecessedCore=True)

def alhamra():
    h=H();p.base(h,8.2,8.2);angles=np.linspace(.58,math.tau-.58,40)
    def point(a,t,inside=False):
        rot=.62*t;r=(3.3 if not inside else 2.35)*(1-.12*t)
        return(r*math.cos(a+rot),.16+t*(29.5+3.8*math.cos(a-.5)),r*math.sin(a+rot))
    for i in range(len(angles)-1):
        a,aa=angles[i:i+2]
        for j in range(18):
            t=j/18;tt=(j+1)/18
            for inside,c in((False,'blueglass'),(True,'cream')):
                normal=np.asarray(point((a+aa)/2,(t+tt)/2,inside));normal[1]=0
                if inside:normal=-normal
                b.face(h,[point(a,t,inside),point(aa,t,inside),point(aa,tt,inside),point(a,tt,inside)],c,normal,2)
        for t,ny in((0,-1),(1,1)):b.face(h,[point(a,t),point(aa,t),point(aa,t,True),point(a,t,True)],'cream',(0,ny,0),2)
    for a in(angles[0],angles[-1]):
        for j in range(18):
            t=j/18;tt=(j+1)/18;b.face(h,[point(a,t),point(a,tt),point(a,tt,True),point(a,t,True)],'cream',(-math.sin(a),0,math.cos(a)),2)
        chain=[point(a,t)for t in np.linspace(0,1,19)]
        for x,y in zip(chain,chain[1:]):h.beam(x,y,.07,'cream',5)
    for t in np.linspace(.03,.97,20):
        chain=[point(a,float(t))for a in angles]
        for x,y in zip(chain,chain[1:]):h.beam(x,y,.017,'silver',4)
    return result(h,asymmetricSculptedShaft=True,deepStoneCut=True,slopedCrown=True,scope='tower only; shopping centre excluded')

def canton():
    h=H();p.base(h,9,8)
    def point(a,t,sign=1):
        bot=np.array([4.0*math.cos(a),.16,3.3*math.sin(a)]);at=a+sign*2.0;top=np.array([3.5*math.cos(at),28.2,2.9*math.sin(at)]);v=bot*(1-t)+top*t;return tuple(v)
    for sign in(-1,1):
        for a in np.linspace(0,math.tau,20,endpoint=False):
            chain=[point(a,t,sign)for t in np.linspace(0,1,21)]
            for x,y in zip(chain,chain[1:]):h.beam(x,y,.048 if sign==1 else.031,'white',4)
    for t in np.linspace(0,1,11):b.band_ring(h,[point(a,float(t))for a in np.linspace(0,math.tau,20,endpoint=False)],.045,'silver')
    h.cylinder(0,.16,0,.64,28,'blueglass',12)
    p.lathe(h,[(26.7,1.5),(27.4,2.3),(28.7,2.2),(29.3,1.7),(30.2,.75)],'bluealt',20)
    p.lathe(h,[(30.2,.34),(35.8,.19),(38,.025)],'white',10)
    return result(h,twistedCrossingLattice=True,pinchedWaist=True,antenna=True)

def curved_lobe(h,x,z,rx,rz,height,angle=0,c='silver'):
    rings=[]
    for t in np.linspace(0,1,12):
        r=1-.58*t*t;ring=[]
        for a in np.linspace(0,-math.tau,24,endpoint=False):
            xx=rx*r*math.cos(a)+.35*height*t*t;zz=rz*r*math.sin(a)
            ring.append((x+xx*math.cos(angle)+zz*math.sin(angle),.16+height*t+.42*t*math.sin(a),z-xx*math.sin(angle)+zz*math.cos(angle)))
        rings.append(ring)
    b.loft(h,rings,c)
    for k in(3,6,9):b.band_ring(h,rings[k],.018,'cream')

def guggenheim():
    h=H();p.base(h,14.4,12.6);h.box(-3,.16,-2.4,5.5,3.1,5.8,'sand')
    h.cylinder(0,.16,0,1.65,5.6,'blueglass',8)
    for row in[(-3.6,1.5,1.8,2.8,4.7,.5),(-1,3.2,2.1,1.8,5.2,-.5),(2.4,2.2,1.7,2.3,6.3,1.5),(3,-2,1.9,2.4,5.1,2.1),(-.7,-3,2.2,1.8,6.0,-1.2),(-3.2,-1.4,1.4,2.0,4.1,-.6)]:curved_lobe(h,*row)
    return result(h,connectedCurvingMasses=6,glazedAtrium=True,titaniumRibbonInterpretation=True,scope='museum core; outdoor sculptures excluded')

def aliyev():
    h=H();p.base(h,14.4,11.2)
    def point(x,z,under=0):
        y=.21+6.5*math.exp(-((x+1.4)/3.2)**2)*(.55+.45*math.exp(-((z+.2)/3.5)**2))+2.6*math.exp(-((x-4.3)/2.1)**2-((z-1)/4)**2)
        return(float(x),y-under,float(z))
    xs=np.linspace(-7.1,7.1,45);zs=np.linspace(-5.4,5.4,25)
    for x,xx in zip(xs,xs[1:]):
        for z,zz in zip(zs,zs[1:]):
            for under in(0,.10):b.face(h,[point(x,z,under),point(xx,z,under),point(xx,zz,under),point(x,zz,under)],'white',(0,-1 if under else 1,0),2)
    for z in(zs[0],zs[-1]):
        for x,xx in zip(xs,xs[1:]):b.face(h,[(float(x),.16,float(z)),(float(xx),.16,float(z)),point(xx,z,.10),point(x,z,.10)],'blueglass',(0,0,1 if z>0 else-1),2)
    for x in(xs[0],xs[-1]):
        for z,zz in zip(zs,zs[1:]):b.face(h,[point(x,z),point(x,zz),point(x,zz,.10),point(x,z,.10)],'white',(1 if x>0 else-1,0,0),2)
    for z in np.linspace(-5.3,5.3,9):
        for x,xx in zip(xs,xs[1:]):
            a=np.asarray(point(x,z));bb=np.asarray(point(xx,z));a[1]+=.015;bb[1]+=.015;h.beam(tuple(a),tuple(bb),.012,'cream',4)
    return result(h,continuousGroundToRoofRidge=True,foldedWhiteSurface=True,scope='centre core; broad plaza excluded')

def ddp():
    h=H();p.base(h,14.4,13.2)
    # Overlapping low bodies meet at the glazed entry recess, all connected.
    for x,z,rx,rz,hh in[(-3,0,3.8,4.6,4.5),(2.6,-1.3,4.1,4.8,5.6),(.2,3.6,4.0,2.4,2.8)]:
        rings=[]
        for t in np.linspace(0,1,14):
            r=max(.04,math.sin(.22+(math.pi/2-.22)*t));rr=math.sqrt(max(.002,1-(t*.96)**2))
            rings.append([(x+rx*rr*math.cos(a)+.45*math.sin(t*math.pi),.16+t*hh,z+rz*rr*math.sin(a))for a in np.linspace(0,-math.tau,32,endpoint=False)])
        b.loft(h,rings,'silver')
        def raised(pp):
            xx,yy,zz=pp;v=np.array([xx-x,.7,zz-z]);v=v/np.linalg.norm(v)*.035;return tuple(np.asarray(pp)+v)
        for k in(3,6,9,12):b.band_ring(h,[raised(pp)for pp in rings[k]],.016,'blueframe')
        for j in range(0,32,4):
            for a,bb in zip(rings,rings[1:]):h.beam(raised(a[j]),raised(bb[j]),.014,'blueframe',4)
    h.box(0,.16,5.7,3.0,1.9,.45,'glassdeep',2)
    return result(h,connectedStreamlinedBodies=3,silverPanelSeams=True,recessedEntry=True,scope='connected exhibition core; park excluded')

def disc(h,centre,radius,tilt,angle,thickness=.22,c='sand'):
    n=np.array([math.sin(tilt)*math.cos(angle),math.cos(tilt),math.sin(tilt)*math.sin(angle)]);u=np.cross(n,[0,0,1]);u=u/np.linalg.norm(u);v=np.cross(n,u);centre=np.asarray(centre)
    rings=[[tuple(centre+n*sign*thickness/2+radius*(u*math.cos(a)+v*math.sin(a)))for a in np.linspace(0,math.tau,32,endpoint=False)]for sign in(-1,1)]
    for i in range(32):
        j=(i+1)%32;b.face(h,[rings[0][i],rings[0][j],rings[1][j],rings[1][i]],'cream',u*math.cos((i+.5)*math.tau/32)+v*math.sin((i+.5)*math.tau/32),2)
    for ring,nn in zip(rings,(-n,n)):
        for i in range(32):b.face(h,[tuple(centre+nn*thickness/2),ring[i],ring[(i+1)%32]],c,nn,2)

def qatar():
    h=H();p.base(h,14.4,12.6)
    for x,z in[(-3.3,0),(0,1.2),(3.4,-1.0)]:h.box(x,.16,z,4.2,2.2,5.0,'sand')
    placements=[(-4,0,2.2,2.8,.2,0),(-3.1,-1.8,2.8,3.0,.95,.7),(-4,1.7,2.9,3.1,1.0,2.8),(-1.5,1.1,2.6,3.2,.5,1.6),(-.8,-2,3.6,3.4,1.2,.9),(1.4,-1,3.0,3.2,.8,2.4),(3.6,-1,2.9,3.0,.3,.8),(4.2,1.6,3.0,2.9,1.2,-.5),(1.3,2.4,2.5,3.1,1.1,1.4),(-1.6,3.0,1.9,2.8,.4,2.1),(2.8,-3,2.6,3.0,.7,-.5),(0,-2.8,4.1,2.9,.2,.9)]
    for i,(x,z,y,r,t,a)in enumerate(placements):disc(h,(x,y,z),r,t,a,c='sand'if i%3 else'palegold')
    return result(h,intersectingThickDiscs=12,desertRoseInterpretation=True,scope='connected exhibition core; old palace excluded',displayScale=.86)

def abbey():
    h=H();p.base(h,14.4,13.8)
    for x,z,w,d,y,hh in[(0,0,13,12,.16,2.0),(-2,0,9.4,10.5,2.16,2.4),(1.5,-1.4,8.4,8.6,4.56,2.5)]:h.box(x,y,z,w,hh,d,'stone')
    # Church and supporting monastery wings, no island or village.
    old=h.transform;h.transform=(-1.8,0,-1.3,0);h.box(0,7.06,0,3.5,3.4,8.3,'cream');h.roof(3.8,8.5,10.46,2.0,'gable');h.transform=old
    for x in(-4,1):
        for z in(-4,-2,0,2):
            h.box(x,5.5,z,.42,4.6,.6,'cream');h.beam((x,9.3,z),(-1.8,11,z),.12,'cream',5)
    h.box(-1.8,9.2,-2.8,2.1,3.5,2.0,'cream')
    p.lathe(h,[(12.7,.88),(13.3,.72),(18.5,.035)],'roof',8,-1.8,-2.8);h.cylinder(-1.8,18.5,-2.8,.035,.65,'ochre',6);h.beam((-2.04,18.93,-2.8),(-1.56,18.93,-2.8),.025,'ochre',5)
    for side in(-1,1):
        for x in np.linspace(-5.8,5.8,9):h.arch(float(x),2.4,side*6.04,.65,.65,'cream',.10,.10)
    for x in np.linspace(-5.7,5.7,10):
        for yy in(2.6,4.0,5.4):
            h.box(float(x),yy,6.025,.36,.75,.035,'door',1);h.arch(float(x),yy+.75,6.05,.36,.27,'cream',.07,.06)
    for x in(-6.1,-3,0,3,6.1):h.box(x,2.16,6.18,.25,4.9,.40,'cream')
    # Upper cloister ring has an actual roof opening above the shared base.
    for x,z,w,d in[(3.9,-4,4.3,.55),(3.9,.1,4.3,.55),(1.75,-1.95,.55,4.1),(6.05,-1.95,.55,4.1)]:h.box(x,7.06,z,w,1.35,d,'cream');h.box(x,8.41,z,w+.15,.18,d+.15,'roof',1)
    return result(h,terracedMonastery=True,churchAndSpire=True,buttresses=True,scope='connected abbey core; no island village')

def bell_tower(h,x,z,base,height,r=.42,c='cream'):
    profile=[(base,r*1.20),(base+height*.45,r),(base+height*.74,r*.84),(base+height*.88,r*.60),(base+height*.97,r*.32),(base+height,.035)]
    p.lathe(h,profile,c,12,x,z)
    for yy in np.arange(base+.6,base+height*.82,.65):
        for a in(0,math.pi/2,math.pi,3*math.pi/2):
            xx=x+(r+.025)*math.cos(a);zz=z+(r+.025)*math.sin(a);old=h.transform;h.transform=(xx,0,zz,math.pi/2-a);h.box(0,float(yy),0,.13,.28,.025,'door',1);h.transform=old

def sagrada():
    h=H();p.base(h,12.8,14.4);h.box(0,.16,0,8.7,3.5,11.6,'cream');h.box(0,3.66,0,3.7,2.0,10.8,'sand')
    towers=[(float(x),5.4,8.4+(1.1 if abs(x)<2 else 0))for x in(-3.2,-1.1,1.1,3.2)]
    towers +=[(x,float(z),8.0+(1.2 if abs(z)<2 else 0))for x in(-4.1,4.1)for z in(-3.8,-1.3,1.3,3.8)]
    for i,(x,z,hh)in enumerate(towers):bell_tower(h,x,z,1.0,hh,.40);h.cylinder(x,1.0+hh,z,.10,.23,['jade','vermillion','ochre'][i%3],8)
    for x in(-1.7,1.7):
        for z in(-1.4,1.4):bell_tower(h,x,z,5.66,7.0,.57)
    bell_tower(h,0,-3.5,5.66,9.2,.65)
    cy=15.12
    for a in np.linspace(0,math.tau,6,endpoint=False):h.beam((0,cy,-3.5),(.38*math.cos(a),cy+.38*math.sin(a),-3.5),.036,'ochre',4)
    bell_tower(h,0,0,5.66,13.3,.9);h.beam((0,18.9,0),(0,20.0,0),.10,'white',6);h.beam((-.48,19.55,0),(.48,19.55,0),.10,'white',6);h.beam((0,19.55,-.48),(0,19.55,.48),.10,'white',6)
    for x in np.linspace(-3.5,3.5,7):
        h.beam((float(x),.3,5.9),(float(x)*.85,3.6,5.9),.11,'sand',5);h.beam((float(x)*.85,3.1,5.9),(float(x)+.3,4.5,5.9),.07,'sand',5)
    return result(h,architecturalTowerPlan=18,apostleTowers=12,centralTowers=6,organicFacadeBranches=True,referenceState='2026-02 official architectural scheme; not a snapshot of all physically completed towers')

def angkor():
    h=H();p.base(h,14.4,14.4)
    for w,y,hh in((13.8,.16,.55),(11.6,.71,.65),(9.2,1.36,.75)):h.box(0,y,0,w,hh,w,'stone');h.box(0,y+hh-.06,0,w+.10,.08,w+.10,'cream')
    for x,z in[(0,0),(-3,-3),(-3,3),(3,-3),(3,3)]:
        hh=9.2 if x==0 else 6.3;y=2.11;h.box(x,y,z,1.7,1.8,1.7,'sand');rings=[]
        for t,rr in[(0,.95),(.12,.91),(.25,.83),(.27,.92),(.43,.70),(.45,.79),(.60,.57),(.62,.64),(.77,.43),(.90,.28),(1,.035)]:rings.append([(x+rr*(1+.08*math.cos(8*a))*math.cos(a),y+1.8+t*hh,z+rr*(1+.08*math.cos(8*a))*math.sin(a))for a in np.linspace(0,-math.tau,24,endpoint=False)])
        b.loft(h,rings,'sand')
        for j in range(0,24,3):
            for aa,bb in zip(rings,rings[1:]):h.beam(aa[j],bb[j],.025,'cream',4)
    for side in range(4):
        old=h.transform;h.transform=(0,0,0,side*math.pi/2);h.box(0,2.11,3.7,7.5,1.1,.65,'sand');h.box(0,3.21,3.7,7.7,.22,.85,'stone')
        for x in np.linspace(-3.1,3.1,9):h.box(float(x),2.4,4.04,.30,.58,.025,'door',1)
        h.transform=old
    for i in range(10):h.box(0,.16,6.9-(i+.5)*.20,1.5,.195*(i+1),.21,'cream')
    return result(h,centralLotusTowers=5,quincunxPlan=True,terraces=3,connectedInnerGallery=True,scope='central tower group and shared terraces; no outer moat/park',stairsAreVisualOnly=True)

BUILDERS=dict(zip(['SKY-17','SKY-19','TWR-07','CUL-02','CUL-04','CUL-11','CUL-12','HER-08','HER-13','HER-14'],[aqua,alhamra,canton,guggenheim,aliyev,ddp,qatar,abbey,sagrada,angkor]))

def create(cid):
    shared.BUILDERS=BUILDERS;shared.OPEN=set();return shared.create(cid)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--only',nargs='*');ap.add_argument('--workers',type=int,default=4);args=ap.parse_args();assert(RUN/'baseline.json').is_file()
    ids=[x['id']for x in json.loads(p.PLAN.read_text(encoding='utf-8'))['assets']if x['phase']==4];assert set(ids)==set(BUILDERS)
    with ProcessPoolExecutor(max_workers=args.workers)as pool:list(pool.map(create,args.only or ids))
    rows=[json.loads((OUT/c/('ew3d-landmark-'+c.lower()+'-v1.asset.json')).read_text(encoding='utf-8'))for c in ids]
    (OUT/'phase4-manifest.json').write_text(json.dumps({'count':10,'phase':4,'assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
