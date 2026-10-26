"""Shared original static vehicle geometry, authored facing +Z then exported -Z."""
import math
import numpy as np
from world_common import Asset,vec,TAU
from vehicle_legacy import side_prism,disc_x,cycle_wheel,sloped_cabin,panel_windows,beacons,medical_cross

IVORY='EEE8D8';FRAME='9CABB1';DARK='607783';GLASS='BEDCE3';WOOD='CCB392';TIRE='63717A'
PAINT=['B3CBD2','C3CEA9','D8BCC8']

class Vehicle(Asset):
    def __init__(self,v):
        super().__init__(v);self.v=v;self.body=PAINT[v];self.design=[]
    def feature(self,s):
        if s not in self.design:self.design.append(s)
    def ref(self,name,p,kind,**kw):self.anchor(name,p,kind=kind,**kw)

def rod(m,a,b,r=.02,color=FRAME):m.cyl(a,b,r,color,1,8)
def beam(m,a,b,w=.035,color=FRAME):m.beam(a,b,w,color=color)

def wheel(m,x,z,r=.23,y=None):
    yy=r if y is None else y
    disc_x(m,x,yy,z,r,.13,TIRE,14)
    side=1 if x>=0 else -1
    disc_x(m,x+side*.073,yy,z,r*.60,.018,IVORY,12,2)
    disc_x(m,x+side*.087,yy,z,r*.23,.018,FRAME,10,1)
    for j in range(3+m.v):
        a=j*TAU/(3+m.v);rod(m,(x+side*.091,yy,z),(x+side*.091,yy+r*.45*math.cos(a),z+r*.45*math.sin(a)),.009,DARK)
    m.ref(f'wheel-{len(m.anchors)}',(x,yy,z),'static-wheel-reference',axis=[1,0,0])

def running(m,w,l,r=.23,axles=None,offset=(0,0,0)):
    x,y,z=offset;axles=axles or [-l*.32,l*.32]
    for zz in axles:
        rod(m,(x-w*.52,y+r,z+zz),(x+w*.52,y+r,z+zz),.035,DARK)
        for s in(-1,1):wheel(m,x+s*w*.5,z+zz,r,y+r)
    m.box((x,y+r*1.20,z),(w*.74,.12,l*.86),DARK)
    m.feature(f'{len(axles)}축 바퀴')

def lamp(m,p,w=.17,h=.09,red=False):m.box(p,(w,h,.025),'D49F99' if red else 'FFF0C3',2)

def road_trim(m,w,l,y=.52,offset=(0,0,0)):
    x,oy,z=offset
    for s in(-1,1):
        m.box((x,oy+y-.15,z+s*(l/2+.025)),(w*.9,.08,.07),FRAME,1)
        for xx in(-w*.32,w*.32):lamp(m,(x+xx,oy+y,z+s*(l/2+.055)),red=s<0)

def rack(m,p,w,d,h=.12):
    x,y,z=p
    for s in(-1,1):
        rod(m,(x+s*w/2,y,z-d/2),(x+s*w/2,y,z+d/2),.017)
        for zz in(-d/2,d/2):rod(m,(x+s*w/2,y-h,z+zz),(x+s*w/2,y,z+zz),.012)
    for j in range(3+m.v):rod(m,(x-w/2,y,z-d/2+d*j/(2+m.v)),(x+w/2,y,z-d/2+d*j/(2+m.v)),.012)
    m.feature(f'{3+m.v}줄 적재대')

def crate(m,p,w=.45,h=.30,d=.45,closed=False):
    x,y,z=p;m.box((x,y+.025,z),(w,.05,d),WOOD)
    for s in(-1,1):
        m.box((x+s*(w/2-.016),y+h/2,z),(.032,h,d),m.body)
        m.box((x,y+h/2,z+s*(d/2-.016)),(w,h,.032),m.body)
    if closed:m.box((x,y+h+.015,z),(w+.02,.035,d+.02),IVORY)
    else:
        for j in range(1+m.v):m.box((x-w*.3+j*w*.3,y+h*.5,z+d/2+.004),(.03,h*.8,.012),IVORY)

def cab(m,w=1.05,z=.7,length=1.0,bottom=.48,height=1.05):
    m.box((0,bottom+.13,z),(w,.30,length),m.body)
    sloped_cabin(m,w*.91,z-length*.48,z+length*.48,bottom+.27,bottom+height,m.body,1+m.v%2,.08,.19)
    m.ref(f'cab-{len(m.anchors)}',(0,bottom+.44,z),'driver-reference',forward=[0,0,1])
    for s in(-1,1):m.box((s*w*.46,bottom+.31,z),(.035,.025,.16),IVORY)

def truck(m,w=1.1,l=3.4,bodylen=None,r=.27,axles=None):
    running(m,w,l,r,axles);cablen=l*.30;zc=l/2-cablen/2
    cab(m,w,zc,cablen,bottom=r*1.65,height=.93+m.v*.025)
    road_trim(m,w,l,y=r*2.05)
    for j in range(m.v+1):m.box((0,r*1.65+.28,zc-cablen/2-.035-j*.035),(w*.78,.045,.025),IVORY)
    m.feature('분리 운전석');return (0,r*1.65,-l*.17),bodylen or l*.62

def cargo_body(m,p,w,h,d,doors=True):
    x,y,z=p;m.box((x,y+h/2,z),(w,h,d),m.body)
    m.box((x,y+.035,z),(w+.04,.07,d+.04),IVORY)
    m.box((x,y+h-.025,z),(w+.025,.05,d+.025),IVORY)
    for j in range(2+m.v):
        zz=z-d/2+d*(j+.5)/(2+m.v)
        for s in(-1,1):m.box((x+s*(w/2+.008),y+h*.45,zz),(.022,h*.77,.025),IVORY)
    if doors:
        m.box((x,y+h/2,z-d/2-.012),(.018,h*.90,.016),FRAME)
        for s in(-1,1):rod(m,(x+s*w*.22,y+.14,z-d/2-.026),(x+s*w*.22,y+h-.12,z-d/2-.026),.012)
    m.feature(f'{2+m.v}단 패널 보강')

def flatbed(m,p,w,d,rails=True):
    x,y,z=p;m.box((x,y,z),(w,.13,d),WOOD)
    if rails:
        for s in(-1,1):m.box((x+s*(w/2-.02),y+.19,z),(.04,.32,d),m.body)
        m.box((x,y+.19,z-d/2),(w,.32,.04),m.body)

def van_body(m,l=2.9,w=1.05,h=1.15):
    running(m,w,l,.245);m.box((0,.53,0),(w,.32,l),m.body)
    cab(m,w,z=l*.30,length=l*.35,bottom=.50,height=h-.05)
    cargo_body(m,(0,.56,-l*.18),w,h,l*.61)
    road_trim(m,w,l,.57);m.feature('운전석·높은 화물 객실')
    return .56+h

def ladder(m,a,b,w=.35,n=8):
    a,b=vec(a),vec(b)
    for s in(-1,1):rod(m,a+vec((s*w/2,0,0)),b+vec((s*w/2,0,0)),.018)
    for j in range(n+1):
        q=a+(b-a)*j/n;rod(m,q+vec((-w/2,0,0)),q+vec((w/2,0,0)),.012)

def boom(m,points,width=.14,color=None):
    color=color or m.body
    for a,b in zip(points,points[1:]):
        beam(m,a,b,width,color)
        rod(m,vec(a)+[width*.7,-.04,0],vec(b)+[width*.7,-.04,0],width*.14,FRAME)
    for q in points[1:-1]:m.cyl(vec(q)+[-width*.65,0,0],vec(q)+[width*.65,0,0],width*.65,FRAME,1,10)

def track(m,x,d=1.9,w=.25,h=.40):
    yz=[(0,-d/2+.16),(0,d/2-.16),(.12,d/2),(h-.12,d/2),(h,d/2-.16),(h,-d/2+.16),(h-.12,-d/2),(.12,-d/2)]
    part=Vehicle(m.v);side_prism(part,yz,w,TIRE);m.merge(part,(x,0,0))
    for j in range(4+m.v):disc_x(m,x+(w/2+.01)*(1 if x>0 else -1),h*.48,-d*.32+j*d*.64/(3+m.v),h*.32,.03,FRAME,12,1)
    for j in range(9+m.v):
        zz=-d*.4+j*d*.8/(8+m.v);m.box((x,.018,zz),(w+.018,.035,.055),DARK)
    m.feature(f'{4+m.v}롤러 궤도')

def chassis_tracks(m,w=1.0,d=1.9):
    for s in(-1,1):track(m,s*w*.42,d)
    m.box((0,.34,0),(w*.77,.18,d*.75),FRAME)

def bucket(m,p,w=.7,h=.4,d=.42):
    x,y,z=p;m.box((x,y+.025,z),(w,.05,d),DARK)
    m.box((x,y+h/2,z-d/2),(w,h,.045),m.body)
    for s in(-1,1):m.box((x+s*(w/2-.02),y+h/2,z),(.04,h,d),m.body)
    for j in range(4+m.v):m.box((x-w*.4+j*w*.8/(3+m.v),y+.01,z+d/2+.06),(.055,.04,.15),IVORY)

def deck_rail(m,p,w,d,h=.35):
    x,y,z=p
    for s in(-1,1):
        for j in range(3+m.v):rod(m,(x+s*w/2,y,z-d/2+j*d/(2+m.v)),(x+s*w/2,y+h,z-d/2+j*d/(2+m.v)),.014)
        rod(m,(x+s*w/2,y+h,z-d/2),(x+s*w/2,y+h,z+d/2),.016)
    for zz in(-d/2,d/2):rod(m,(x-w/2,y+h,z+zz),(x+w/2,y+h,z+zz),.016)

def hull(m,w=1.3,l=3.2,h=.55):
    # Closed hard-chine hull with pointed bow, broad stern and actual top deck.
    sections=[(-l/2,w*.34),(-l*.35,w*.48),(l*.18,w*.5),(l*.40,w*.32),(l*.5,.025)]
    rings=[]
    for z,half in sections:rings.append([(-half,h,z),(-half*.70,.16,z),(0,0,z),(half*.70,.16,z),(half,h,z)])
    center=(0,h*.4,0)
    m.face(rings[0],m.body,0,center);m.face(rings[-1],m.body,0,center)
    for i in range(len(rings)-1):
        for j in range(4):m.face([rings[i][j],rings[i+1][j],rings[i+1][j+1],rings[i][j+1]],m.body,0,center)
        m.face([rings[i][0],rings[i][-1],rings[i+1][-1],rings[i+1][0]],IVORY,0,center)
    m.ref('waterline',(0,.24,0),'water-surface');m.feature('접힌 선체·뾰족한 선수')
    return h

def wing(m,p,span=3.,chord=.65,sweep=.18,color=IVORY):
    x,y,z=p
    poly=[(x-span/2,z-chord*.25-sweep),(x-span*.45,z+chord*.45-sweep),(x,z+chord*.55),(x+span*.45,z+chord*.45-sweep),(x+span/2,z-chord*.25-sweep),(x,z-chord*.50)]
    m.prism_y(poly,y-.025,y+.025,color)

def propeller(m,p,r=.45,axis='z',blades=2):
    x,y,z=p
    for j in range(blades):
        a=j*TAU/blades;q=(x+r*math.cos(a),y+r*math.sin(a),z) if axis=='z' else (x+r*math.cos(a),y,z+r*math.sin(a))
        beam(m,p,q,.055,DARK)
    if axis=='z':m.cyl((x,y,z-.04),(x,y,z+.06),.065,FRAME,1,12)
    else:m.cyl((x,y-.04,z),(x,y+.06,z),.065,FRAME,1,12)
