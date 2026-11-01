"""Furniture construction parts in EduWorld raw game units."""
import math
import numpy as np
from world_common import Asset,vec,TAU
from build_furniture_plus import board_rotated

WOOD='D0B48F';LIGHT='ECE5D5';METAL='A2B5B9';DARK='82989B';GLASS='C1DCE0'
COLORS=['B7CBD1','C1CBA8','D6BCC7']

class Furniture(Asset):
    def __init__(self,v):
        super().__init__(v);self.v=v;self.accent=COLORS[v];self.designFeatures=[]
    def feature(self,text):
        if text not in self.designFeatures:self.designFeatures.append(text)

def ref(m,p,kind='work-surface',name=None,**kw):
    m.anchor(name or f'{kind}-{len(m.anchors):02d}',p,kind=kind,**kw)

def slab(m,p,w,d,t=.055,color=LIGHT,shape='rect',mat=0):
    x,y,z=p
    if shape in('round','oval'):
        poly=[(x+w/2*math.cos(a),z+d/2*math.sin(a)) for a in np.linspace(0,TAU,24,endpoint=False)]
    elif shape=='l':poly=[(x-w/2,z-d/2),(x+w/2,z-d/2),(x+w/2,z+d/2),(x+w*.1,z+d/2),(x+w*.1,z-d*.05),(x-w/2,z-d*.05)]
    elif shape=='u':poly=[(x-w/2,z-d/2),(x+w/2,z-d/2),(x+w/2,z+d/2),(x+w*.25,z+d/2),(x+w*.25,z-d*.10),(x-w*.25,z-d*.10),(x-w*.25,z+d/2),(x-w/2,z+d/2)]
    else:
        r=min(.025,w*.08,d*.08)
        poly=[(x-w/2+r,z-d/2),(x+w/2-r,z-d/2),(x+w/2,z-d/2+r),(x+w/2,z+d/2-r),(x+w/2-r,z+d/2),(x-w/2+r,z+d/2),(x-w/2,z+d/2-r),(x-w/2,z-d/2+r)]
    m.prism_y(poly,y-t/2,y+t/2,color,mat)

def rail(m,a,b,r=.014,color=METAL,mat=1):m.cyl(a,b,r,color,mat,6)

def caster(m,p,r=.045):
    p=vec(p);m.cyl(p-vec((r*.40,0,0)),p+vec((r*.40,0,0)),r,DARK,1,10)
    rail(m,p,p+vec((0,r*2.2,0)),r*.23)

def legs(m,p,w,d,h,style=None,color=METAL):
    x,y,z=p;v=m.v if style is None else style
    if v==0:
        for xx in(-w/2+.07,w/2-.07):
            for zz in(-d/2+.07,d/2-.07):m.box((x+xx,y+h/2,z+zz),(.045,h,.045),color)
        m.feature('네 다리')
    elif v==1:
        for xx in(-w/2+.08,w/2-.08):
            for zz in(-d/2+.08,d/2-.08):m.box((x+xx,y+h/2,z+zz),(.045,h,.045),color)
            m.box((x+xx,y+.13,z),(.045,.035,max(.08,d-.1)),color)
        m.box((x,y+h*.68,z-d*.33),(max(.15,w-.16),.055,.04),color)
        m.feature('측면·뒤 보강대')
    else:
        for xx in(-w/2+.09,w/2-.09):m.box((x+xx,y+h/2,z),(.055,h,max(.12,d-.08)),color)
        m.box((x,y+h*.68,z-d*.38),(max(.14,w-.16),.065,.04),color)
        m.feature('측판 지지대')

def table(m,w=1.3,d=.7,h=.74,p=(0,0,0),shape='rect',base='legs',color=LIGHT):
    x,y,z=p;slab(m,(x,y+h-.03,z),w,d,.06,color,shape)
    if base=='pedestal':
        rail(m,(x,y+.06,z),(x,y+h-.06,z),.055)
        slab(m,(x,y+.035,z),w*.46,d*.46,.07,METAL,'oval')
        if m.v:
            for j in range(3+m.v):
                a=j*TAU/(3+m.v);rail(m,(x,y+.08,z),(x+w*.35*math.cos(a),y+.035,z+d*.35*math.sin(a)),.022)
    else:legs(m,p,w,d,h-.06)
    point=(x,y+h+.004,z-d*.31 if shape in('u','l') else z)
    ref(m,point);m.feature({'rect':'직선 상판','round':'원형 상판','oval':'타원 상판','l':'ㄱ자 상판','u':'ㄷ자 상판'}[shape])
    return point

def handle(m,p,width=.12,vertical=False):
    x,y,z=p
    for sign in(-1,1):
        q=(x,y+sign*width/2,z) if vertical else (x+sign*width/2,y,z)
        rail(m,q,(q[0],q[1],q[2]+.023),.008)
    a=(x,y-width/2,z+.023) if vertical else (x-width/2,y,z+.023)
    b=(x,y+width/2,z+.023) if vertical else (x+width/2,y,z+.023);rail(m,a,b,.009)

def case(m,w=1.2,h=1.3,d=.38,p=(0,0,0),cols=None,levels=None,doors=False,glass=False,drawers=False,back=True,slots=True):
    x,y,z=p;cols=cols or 1+m.v;levels=levels or 3+m.v;t=.045
    for xx in(-w/2+t/2,w/2-t/2):m.box((x+xx,y+h/2,z),(t,h,d),WOOD)
    if back:m.box((x,y+h/2,z-d/2+t/2),(w,h,t),WOOD)
    for c in range(1,cols):m.box((x-w/2+w*c/cols,y+h/2,z),(t,h,d),WOOD)
    for level,yy in enumerate(np.linspace(t/2,h-t/2,levels)):
        slab(m,(x,y+yy,z),w,d,t,LIGHT)
        if slots and level<levels-1:
            for c in range(cols):ref(m,(x-w/2+w*(c+.5)/cols,y+yy+t/2+.004,z),'shelf-surface')
    if doors:
        rows=(levels-1) if drawers else 1
        for c in range(cols):
            for j in range(rows):
                xx=x-w/2+w*(c+.5)/cols;yy=y+h*(j+.5)/rows;ww=w/cols-.025;hh=h/rows-.025;zz=z+d/2+.012
                if glass:
                    for edge in(-1,1):m.box((xx+edge*(ww/2-.018),yy,zz),(.035,hh,.035),METAL)
                    for edge in(-1,1):m.box((xx,yy+edge*(hh/2-.018),zz),(ww,.035,.035),METAL)
                    m.box((xx,yy,zz),(ww-.055,hh-.055,.009),GLASS,3)
                else:m.box((xx,yy,zz),(ww,hh,.035),m.accent)
                handle(m,(xx if drawers else xx+ww*.28,yy,zz+.024),min(.15,ww*.45),vertical=not drawers)
                ref(m,(xx-ww/2,yy,zz),'static-hinge-reference',axis=[0,1,0])
    m.feature(f'{cols}열·{levels-1}단 수납')

def rolling_case(m,w,h,d,doors=False,cols=None,levels=None):
    case(m,w,h-.13,d,p=(0,.13,0),doors=doors,cols=cols,levels=levels)
    for x in(-w/2+.08,w/2-.08):
        for z in(-d/2+.08,d/2-.08):caster(m,(x,.045,z))
    m.feature('캐스터 네 바퀴')

def panel(m,p,w,h,color=LIGHT,mobile=False,wall=True):
    x,y,z=p
    m.box((x,y,z),(w+.08,h+.08,.055),WOOD)
    m.box((x,y,z+.032),(w,h,.018),color)
    slab(m,(x,y-h/2-.025,z+.065),w,.14,.035,WOOD)
    for j in range(m.v+1):m.box((x-w*.35+j*.07,y-h/2+.015,z+.06),(.045,.018,.012),m.accent)
    ref(m,(x,y,z+.043),'blank-display',normal=[0,0,1])
    if wall:ref(m,(x,y,z-.03),'wall-mount',normal=[0,0,-1])
    if mobile:
        for xx in(-w/2-.08,w/2+.08):
            m.box((x+xx,(y+h/2)/2,z),(.04,y+h/2,.04),METAL)
            m.box((x+xx,.10,z),(.06,.045,.65),METAL)
            for zz in(-.25,.25):caster(m,(x+xx,.04,z+zz),.04)

def chair(m,w=.48,d=.46,seat=.42,p=(0,0,0),back=True,arms=False,base=None,upholstered=False):
    x,y,z=p;v=m.v;base=base or ['four','sled','panel'][v];color=m.accent
    slab(m,(x,y+seat-.032,z),w,d,.064,color)
    if base in('four','panel'):legs(m,p,w,d,seat-.064,style=0 if base=='four' else 2,color=WOOD if not upholstered else METAL)
    elif base=='sled':
        for sign in(-1,1):m.line([(x+sign*w*.36,y+seat-.06,z-d*.3),(x+sign*w*.36,y+.025,z-d*.4),(x+sign*w*.36,y+.025,z+d*.4),(x+sign*w*.36,y+seat-.06,z+d*.3)],.021,METAL,1,sides=7)
    elif base=='swivel':
        rail(m,(x,y+.1,z),(x,y+seat-.06,z),.033)
        for j in range(5):
            a=j*TAU/5;q=(x+math.cos(a)*w*.55,y+.045,z+math.sin(a)*w*.55);rail(m,(x,y+.12,z),q,.022);caster(m,q,.035)
    elif base=='fold':
        for sign in(-1,1):
            m.beam((x+sign*w*.35,y+.02,z-d*.5),(x+sign*w*.35,y+seat-.06,z+d*.30),.035,color=METAL)
            m.beam((x+sign*w*.35,y+.02,z+d*.5),(x+sign*w*.35,y+seat-.06,z-d*.30),.035,color=METAL)
    elif base=='rock':
        for sign in(-1,1):
            pts=[(x+sign*w*.37,y+.015+.10*(t*t),z+d*.75*t) for t in np.linspace(-1,1,13)];m.line(pts,.026,WOOD,0,sides=7)
            for zz in(-d*.3,d*.3):m.beam((x+sign*w*.37,y+.04,z+zz),(x+sign*w*.37,y+seat-.06,z+zz),.04,color=WOOD)
    if back:
        bh=.34 if not upholstered else .48
        for sign in(-1,1):m.box((x+sign*w*.38,y+seat+bh*.4,z-d*.39),(.035,bh*.9,.045),WOOD if not upholstered else METAL)
        if v==0 or upholstered:m.box((x,y+seat+bh*.65,z-d*.39),(w*.96,bh*.65,.075 if upholstered else .045),color)
        elif v==1:
            for yy in(.42,.75):m.box((x,y+seat+bh*yy,z-d*.39),(w*.96,bh*.2,.04),color)
        else:
            for xx in(-.30,0,.30):m.box((x+xx*w,y+seat+bh*.63,z-d*.39),(w*.12,bh*.65,.04),color)
    if arms:
        for sign in(-1,1):
            xx=x+sign*(w/2+.025);m.box((xx,y+seat+.20,z),(.07,.055,d*.95),LIGHT)
            for zz in(-d*.25,d*.25):m.beam((x+sign*w*.38,y+seat-.045,z+zz),(xx,y+seat+.175,z+zz),.025,color=METAL)
    ref(m,(x,y+seat+.005,z),'seat',forward=[0,0,1]);m.feature(f'{base} 좌석 프레임')

def sofa(m,w=1.7,d=.78,h=.44,p=(0,0,0),back=True,arms=True,seats=2):
    x,y,z=p;legs(m,p,w,d,.20,style=m.v,color=WOOD)
    slab(m,(x,y+.28,z),w,d,.20,WOOD)
    for j in range(seats):slab(m,(x-w/2+w*(j+.5)/seats,y+h-.04,z+.015),w/seats-.025,d-.06,.12,m.accent,mat=2)
    if back:m.box((x,y+h+.22,z-d/2+.07),(w,.52,.15),m.accent,2)
    if arms:
        for sign in(-1,1):m.box((x+sign*(w/2-.05),y+h+.06,z),(.13,.34,d),LIGHT)
    for j in range(seats):ref(m,(x-w/2+w*(j+.5)/seats,y+h+.024,z+.02),'seat',forward=[0,0,1])
    m.feature(f'{seats}개 분할 쿠션')

def bed(m,w=.85,length=1.95,top=.56,p=(0,0,0),head=True,rail_sides=False,base='legs'):
    x,y,z=p
    if base=='legs':legs(m,p,w,length,max(.12,top-.22),style=m.v,color=WOOD)
    else:case(m,w,top-.16,length,p=p,cols=2+m.v,levels=2,doors=True,drawers=True,slots=False)
    slab(m,(x,y+top-.15,z),w,length,.10,WOOD)
    slab(m,(x,y+top-.055,z),w-.04,length-.04,.13,LIGHT,mat=2)
    slab(m,(x,y+top+.047,z-length*.35),w*.7,.35,.075,m.accent,mat=2)
    if head:m.box((x,y+top+.12,z-length/2+.025),(w,.55,.05),WOOD)
    if rail_sides:
        for sign in(-1,1):
            for k in range(7):rail(m,(x+sign*w*.47,y+top-.12,z-length*.38+k*length*.76/6),(x+sign*w*.47,y+top+.28,z-length*.38+k*length*.76/6),.012)
            rail(m,(x+sign*w*.47,y+top+.28,z-length*.4),(x+sign*w*.47,y+top+.28,z+length*.4),.018)
    ref(m,(x,y+top+.015,z),'lie-down',forward=[0,0,1]);m.feature(base+' 침상 하부')

def counter(m,w=1.7,d=.65,h=.98,p=(0,0,0),curved=False,glass=False):
    x,y,z=p
    if curved:
        rin=.60;rout=1.0
        for j in range(16):
            a=-1.25+2.5*j/16;b=-1.25+2.5*(j+1)/16
            poly=[(x+rout*math.sin(a),z+rout*math.cos(a)),(x+rout*math.sin(b),z+rout*math.cos(b)),(x+rin*math.sin(b),z+rin*math.cos(b)),(x+rin*math.sin(a),z+rin*math.cos(a))]
            m.prism_y(poly,y,y+h-.05,m.accent);m.prism_y(poly,y+h-.05,y+h,LIGHT)
        ref(m,(x,y+h+.004,z+.8),'display-surface')
        for j in range(m.v+1):m.box((x+(j-m.v/2)*.12,y+.25,z+1.005),(.065,.22,.018),WOOD)
    else:
        case(m,w,h-.05,d,p=p,cols=1+m.v,levels=3,doors=not glass,glass=False,slots=False)
        if glass:
            for sign in(-1,1):m.box((x+sign*(w/2-.035),y+h*.60,z),(.018,h*.70,d),GLASS,3)
            m.box((x,y+h*.60,z+d/2),(w,h*.70,.012),GLASS,3)
        slab(m,(x,y+h-.025,z),w+.06,d+.06,.05,LIGHT)
        ref(m,(x,y+h+.004,z),'display-surface')
    m.feature('곡선 카운터' if curved else f'{1+m.v}분할 전면')

def hook(m,p,side=1):
    x,y,z=p;m.line([(x,y,z),(x+side*.12,y+.06,z),(x+side*.14,y+.12,z)],.013,METAL,1,sides=6)

def sink_top(m,w=1.5,d=.65,h=.78,p=(0,0,0)):
    x,y,z=p;bw=.46;bd=.34
    # Actual opening formed by four top strips, with a connected recessed basin.
    for sign in(-1,1):m.box((x+sign*(w+bw)/4,y+h-.03,z),((w-bw)/2,.06,d),LIGHT)
    for sign in(-1,1):m.box((x,y+h-.03,z+sign*(d+bd)/4),(bw,.06,(d-bd)/2),LIGHT)
    m.box((x,y+h-.18,z),(bw,.025,bd),METAL,1)
    for sign in(-1,1):
        m.box((x+sign*(bw/2-.012),y+h-.11,z),(.025,.16,bd),METAL,1)
        m.box((x,y+h-.11,z+sign*(bd/2-.012)),(bw,.16,.025),METAL,1)
    m.line([(x,y+h,z-d*.35),(x,y+h+.23,z-d*.35),(x,y+h+.23,z),(x,y+h+.18,z)],.015,METAL,1,sides=7)
    for j in range(m.v+1):m.box((x+.11+j*.04,y+h+.02,z-d*.35),(.025,.04,.04),m.accent)
    ref(m,(x-w*.33,y+h+.004,z),'work-surface');m.feature('뚫린 싱크 개구부')

def ladder(m,p,h=.95,w=.4):
    x,y,z=p
    for sign in(-1,1):m.beam((x+sign*w/2,y,z+.2),(x+sign*w/2,y+h,z),.035,color=METAL)
    for k in range(1,6+m.v):
        t=k/(6+m.v);rail(m,(x-w/2,y+h*t,z+.2*(1-t)),(x+w/2,y+h*t,z+.2*(1-t)),.018)
