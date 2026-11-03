"""Catalogue 001--100: seating, desks, storage, teaching, library and workshops."""
import math
import numpy as np
from furniture200_parts import *

def recline(m,w=.78,length=1.65,angle=None):
    angle=math.radians(angle or (34+m.v*9));seat=.45
    legs(m,(0,0,.23),w,1.,.31,style=m.v)
    slab(m,(0,.34,.23),w,1.1,.10,WOOD);slab(m,(0,seat-.04,.23),w-.03,1.1,.12,m.accent,mat=2)
    ll=.75;join=vec((0,.45,-.28));mid=join+vec((0,ll/2*math.sin(angle),-ll/2*math.cos(angle)))
    board_rotated(m,mid,w,.13,ll,m.accent,angle=math.degrees(angle))
    for sign in(-1,1):m.beam(join+vec((sign*w*.38,-.055,0)),join+vec((sign*w*.38,ll*math.sin(angle)-.055,-ll*math.cos(angle))),.045,color=WOOD)
    ref(m,(0,.475,.2),'recline');m.feature(f'{round(math.degrees(angle))}도 등받이')

def seats(m,l):
    v=m.v
    if l==7:
        chair(m,w=.42,d=.40,seat=.73+v*.025,back=v!=1,base=['four','sled','panel'][v])
        m.ring3((0,.30,0),.20,.012,METAL,segments=16+v*2)
    elif l==8:
        chair(m,w=.42,d=.40,seat=.48,back=False,base=['swivel','four','sled'][v])
        for j in range(2+v):m.box(((j-v/2)*.06,.46,.20),(.025,.025,.015),METAL)
    else:
        base='rock' if l==9 else 'swivel' if l==4 else 'fold' if l==5 else 'sled' if l==2 else ['four','sled','panel'][v]
        chair(m,w=.46+v*.025,d=.46,seat=.42,back=True,arms=l in(3,4,9),base=base,upholstered=l==3)
        if l==1:
            for sign in(-1,1):m.box((sign*.22,.49,-.12),(.045,.18,.18),m.accent)
        if l==6:
            for sign in(-1,1):rail(m,(sign*.18,.18,-.18),(sign*.18,.18,.18),.01)
        if l==0:
            for j in range(v+1):m.box(((j-v/2)*.10,.56,-.185),(.035,.23,.035),WOOD)

def lounge(m,l):
    v=m.v
    if l==0:sofa(m,.80+v*.035,.80,seats=1)
    elif l in(1,2):sofa(m,1.55 if l==1 else 2.15,.80,seats=(2 if l==1 else 3)+v)
    elif l==3:
        sofa(m,1.65,.78,seats=2+v);sofa(m,.72,1.15,p=(1.1,0,.35),seats=1,back=False,arms=False)
        m.box((1.43,.66,.35),(.14,.55,1.15),m.accent)
    elif l==4:
        for j in range(2+v):sofa(m,.72,.77,p=((j-(1+v)/2)*.75,0,0),seats=1,arms=False)
    elif l in(5,6):
        recline(m,w=.8,length=1.65)
        if l==5:
            for sign in(-1,1):m.box((sign*.44,.64,.1),(.10,.22,.65),LIGHT)
            slab(m,(0,.36,.9),.65,.5,.12,m.accent)
            rail(m,(0,.30,.55),(0,.30,.85),.03)
    elif l==7:
        legs(m,(0,0,0),.70,.55,.22,style=v);slab(m,(0,.30,0),.72,.57,.20,m.accent,mat=2)
        for j in range(1+v):m.box(((j-v/2)*.16,.402,0),(.018,.006,.42),LIGHT)
        ref(m,(0,.405,0),'seat')
    elif l==8:
        n=12+v*2;rings=[]
        for radius,yy in((.29,0),(.46,.22),(.38,.43),(.22,.35)):
            rings.append([vec((radius*math.cos(a),yy+(.16*max(0,-math.sin(a)) if yy==.43 else 0),radius*math.sin(a))) for a in np.linspace(0,TAU,n,endpoint=False)])
        m.face(rings[0],m.accent,2,center=(0,.2,0))
        for k in range(3):
            for j in range(n):m.face([rings[k][j],rings[k][(j+1)%n],rings[k+1][(j+1)%n],rings[k+1][j]],m.accent,2,center=(0,0,0) if k==2 else (0,.2,0))
        m.face(rings[-1],m.accent,2,center=(0,.1,0));ref(m,(0,.355,.05),'seat')
        m.feature(f'{n}면 오목한 쿠션')
    else:
        table(m,w=1.4+v*.18,d=.45,h=.43,color=WOOD)
        # Relabel the physical horizontal top for seating.
        for a in m.anchors.values():
            if a['kind']=='work-surface':a['kind']='seat'

def desks(m,l):
    v=m.v;w=1.1+v*.08;d=.65;h=.74
    if l==3:table(m,1.8,1.25,h,shape='l')
    elif l==4:table(m,2.1,1.3,h,shape='u')
    elif l==5:
        slab(m,(0,h-.03,0),1.25,.7,.06,LIGHT)
        for sign in(-1,1):
            m.box((sign*.47,.31,0),(.08,.62,.08),METAL);m.box((sign*.47,.56,0),(.055,.30,.055),DARK)
            m.box((sign*.47,.035,0),(.09,.07,.62),METAL)
        for j in range(v+1):m.box((.42-j*.06,h-.085,.25),(.04,.025,.025),m.accent)
        ref(m,(0,h+.004,0))
    elif l==6:
        slab(m,(0,h-.025,0),1.0+v*.1,.6,.05,LIGHT)
        for sign in(-1,1):
            m.beam((sign*.33,.20,-.25),(sign*.33,h-.06,.18),.045,color=METAL)
            m.box((sign*.33,.44,-.28),(.06,.62,.035),WOOD)
        for j in range(v):rail(m,(-.33,.40+j*.16,-.28),(.33,.40+j*.16,-.28),.014)
        ref(m,(0,h+.004,0));ref(m,(0,.45,-.30),'wall-mount')
    elif l==9:
        # Tilted top and supports share calculated lower/upper edge heights.
        angle=9+v*5;yy=.74;table(m,1.2,.65,.66,color=WOOD)
        # The lower table is the chassis, not an advertised work surface.
        m.anchors={}
        board_rotated(m,(0,yy,0),1.3,.065,.75,LIGHT,angle=angle)
        for sign in(-1,1):
            m.beam((sign*.45,.64,.26),(sign*.45,yy+.27*math.sin(math.radians(angle)),-.26),.04,color=METAL)
        ref(m,(0,yy+.045,0),'tilted-work-surface')
    else:
        if l in(1,2):w=1.5+v*.09;d=.75
        table(m,w,d,h)
        if l in(0,1,2):
            for sign in([-1,1] if l==2 else [1]):
                # Small drawers occupy the side without crossing the central knee space.
                case(m,.28,.44,.45,p=(sign*(w/2-.21),.18,-.03),cols=1,levels=2+v,doors=True,drawers=True,slots=False)
        if l==7:
            case(m,w,.42,.25,p=(0,h,-.23),cols=2+v,levels=2,slots=False)
            for j in range(7+v*3):m.box((0,h+.09+j*.026,-.08),(w-.08,.022,.025),WOOD)
        if l==8:
            slab(m,(0,h-.13,.19),w*.70,.28,.03,m.accent);ref(m,(0,h-.11,.2),'keyboard-surface')
            for sign in(-1,1):m.beam((sign*w*.29,h-.03,.15),(sign*w*.29,h-.13,.15),.018,color=METAL)
        if l==1:m.box((0,.46,-.28),(w-.15,.32,.035),m.accent)
    ref(m,(0,0,.85),'approach')

def tables(m,l):
    v=m.v
    if l==0:table(m,1.4+v*.18,.8,.74)
    elif l==1:table(m,1.1+v*.1,1.1+v*.1,.74,shape='round' if v!=1 else 'oval',base='pedestal')
    elif l==2:table(m,2.1+v*.2,1.,.74,shape='oval' if v==1 else 'rect')
    elif l==3:
        table(m,1.25,.6,.74)
        for sign in(-1,1):rail(m,(sign*.48,.55,-.2),(sign*.48,.55,.2),.024)
        for j in range(v+1):m.box(((j-v/2)*.12,.67,.27),(.045,.06,.025),m.accent)
    elif l in(4,5,6,7):
        sizes=[(1.2,.7,.32),(1.1,.6,.42),(.48,.45,.52),(1.25,.33,.78)];w,d,h=sizes[l-4]
        table(m,w+v*.06,d,h,shape='oval' if v==1 and l!=7 else 'rect')
        if v:slab(m,(0,h*.35,0),w*.85,d*.80,.035,WOOD)
    elif l==8:
        for j in range(2+v):
            w=.75-j*.12;table(m,w,.5-j*.05,.54-j*.07,p=(j*.23,0,j*.10),color=LIGHT)
            list(m.anchors.values())[-1]['position'][0]=j*.23+w/2-.04
    else:
        w=1.7+v*.12;slab(m,(0,.72,0),w,.7,.06,LIGHT)
        for sign in(-1,1):
            x=sign*w*.32
            m.beam((x-.18,.02,0),(x+.12,.69,0),.045,color=METAL);m.beam((x+.18,.02,0),(x-.12,.69,0),.045,color=METAL)
            rail(m,(x,.1,-.26),(x,.1,.26),.025)
        for j in range(v):rail(m,(-w*.32,.18+j*.18,-.10), (w*.32,.18+j*.18,-.10),.016)
        ref(m,(0,.754,0));m.feature('교차 접이 지지대')

def shelving(m,l):
    v=m.v;w=1.2;h=1.45+v*.12;d=.36
    if l==0:case(m,w,h,d,cols=1+v)
    elif l==1:
        case(m,w,h,.65,cols=1,back=False,slots=False)
        m.box((0,h/2,0),(w,h,.03),WOOD)
        for yy in np.linspace(.0225,h-.0225,3+v)[:-1]:
            for sign in(-1,1):ref(m,(0,yy+.0265,sign*.19),'shelf-surface')
    elif l==2:
        case(m,.85,h,d,p=(-.4,0,0),cols=1);case(m,d,h,.85,p=(.18,0,-.38),cols=1)
    elif l==3:case(m,1.35,1.35,.38,cols=3,levels=4+v)
    elif l==4:
        for j in range(3+v):case(m,.42,.65+j*.22,.38,p=((j-(2+v)/2)*.44,0,0),cols=1,levels=3)
    elif l==5:
        for sign in(-1,1):m.beam((sign*.48,0,.18),(sign*.48,h,-.12),.055,color=WOOD)
        for j in range(3+v):
            yy=.15+j*(h-.25)/(2+v);depth=.54-j*.06;slab(m,(0,yy,.02),.95,depth,.045,LIGHT);ref(m,(0,yy+.027,0),'shelf-surface')
    elif l in(6,7):
        for j in range(2+v):
            yy=j*.36;slab(m,(0,yy+.025,0),1.05,.30,.05,LIGHT);ref(m,(0,yy+.054,0),'shelf-surface')
            if l==6:
                for sign in(-1,1):m.beam((sign*.36,yy-.14,-.12),(sign*.36,yy,.10),.025,color=METAL)
        if l==7:
            for sign in(-1,1):rail(m,(sign*.43,.03,0),(sign*.43,.36*(2+v)+.1,0),.012)
            ref(m,(0,.36*(2+v)+.1,0),'ceiling-mount')
        else:ref(m,(0,.20,-.16),'wall-mount')
    elif l==8:rolling_case(m,1.2,h,.4,levels=4+v)
    else:
        for row in range(2+v):case(m,.66,1.6,.43,p=((row-(1+v)/2)*.72,.08,0),cols=1,levels=5)
        for z in(-.18,.18):m.box((0,.035,z),(1.45+v*.72,.07,.06),METAL)
        for j in range(2+v):m.ring3(((j-(1+v)/2)*.72,.9,.26),.065,.012,METAL,axis='z',segments=16)

def cabinets(m,l):
    v=m.v;w=1.2+v*.05;h=1.1;d=.42
    if l==2:case(m,1.0,1.0,.45,cols=1,levels=4+v,doors=True,drawers=True)
    elif l==3:case(m,1.05,1.7,.4,cols=1+v,levels=4+v,doors=True,glass=True)
    elif l==4:case(m,1.6,.85,.45,cols=2+v,levels=3,doors=True)
    elif l==5:case(m,w,1.85,.5,cols=1+v,levels=4+v,doors=True)
    elif l==7:
        case(m,.72,1.25,.4,p=(-.35,0,0),cols=1,doors=True);case(m,.4,1.25,.70,p=(.18,0,-.28),cols=1,doors=True)
    elif l==8:
        case(m,.95,.55,.5,cols=1,levels=2,slots=False)
        slab(m,(0,.57,0),1.,.55,.07,WOOD)
        for sign in(-1,1):handle(m,(sign*.52,.28,.02),.14,True)
        for j in range(1+v):m.box(((j-v/2)*.18,.30,.28),(.045,.10,.015),METAL)
    elif l==9:
        case(m,1.4,.48,.35,p=(0,.13,0),cols=3+v,levels=2,doors=True,drawers=True)
        for sign in(-1,1):m.box((sign*.55,.065,0),(.12,.13,.32),WOOD)
        slab(m,(0,.64,0),1.48,.39,.06,WOOD)
    else:
        case(m,w,h,d,cols=2 if l==0 else 2+v,levels=3+v,doors=True)
        if l in(1,6):
            for j in range((8 if l==6 else 2)+v):m.box((0 if l==6 else (j-.5)*.25,.12+j*.08,d/2+.04),(w-.08 if l==6 else .018,.025 if l==6 else .17,.012),WOOD if l==6 else METAL)

def wardrobes(m,l):
    v=m.v;w=1.05+v*.12;h=1.8;d=.52
    if l==1:case(m,1.25,1.65,.42,cols=3+v,levels=3,doors=True)
    elif l==7:
        case(m,1.1,1.25,.35,cols=2,levels=4+v,doors=True)
        for j in range(v+1):m.box((-.3+j*.16,1.1,.208),(.08,.015,.01),METAL)
    elif l==9:
        case(m,1.3,1.7,.5,p=(0,0,-.12),cols=3,levels=2,doors=True)
        table(m,1.5,.42,.42,p=(0,0,.30),color=WOOD)
        for a in m.anchors.values():
            if a['kind']=='work-surface':a['kind']='seat'
    elif l==4:
        # Exposed lower drawers and separate upper doors; no full-height door hides them.
        case(m,w,.42,d,cols=2+v,levels=3+v,doors=True,drawers=True,slots=False)
        case(m,w,h-.42,d,p=(0,.42,0),cols=1+v,levels=2,doors=True,slots=False)
        rail(m,(-w*.42,1.48,0),(w*.42,1.48,0),.015)
        m.feature('아래 서랍·위 여닫이 분리')
    else:
        case(m,w,h,d,cols=1+v,levels=2 if l in(2,3,5,6) else 3+v,doors=l!=5,slots=l not in(2,3,4,5,6))
        if l in(2,3,4,5,6):
            rail(m,(-w*.42,1.48,0),(w*.42,1.48,0),.015)
            for j in range(3+v):
                x=-w*.25+j*w*.5/(2+v);m.line([(x-.10,1.35,0),(x,1.43,0),(x+.10,1.35,0),(x-.10,1.35,0)],.007,METAL,1,sides=5)
        if l==4:case(m,w-.10,.40,d-.08,p=(0,.04,.02),cols=2,levels=2+v,doors=True,drawers=True,slots=False)
        if l==3:
            for sign in(-1,1):m.box((sign*w*.22,.95,d/2+.055),(.02,.25,.025),METAL)
        if l==0:
            for j in range(3):m.box((0,1.32+j*.06,d/2+.04),(w*.45,.018,.012),DARK)
            m.box((0,1.58,d/2+.04),(.18,.07,.015),LIGHT);m.feature('이름표·통풍 슬롯')
        if l==6:
            for j in range(3+v):hook(m,(-w*.3+j*w*.6/(2+v),1.3,.10))
            m.feature('코트 걸이 후크')

def education(m,l):
    v=m.v
    if l in(0,1,2,3,4,5):
        c='A7BDA5' if l in(0,1,2) else 'CBB891' if l==4 else LIGHT
        if l==1:panel(m,(0,1.12,0),1.45,.85,c,mobile=True,wall=False)
        elif l==2:
            panel(m,(0,.60,0),1.2,1.,c)
            for sign in(-1,1):board_rotated(m,(sign*.90,.6,.11),.56,1.05,.06,c,angle=-sign*(20+v*8),axis='y')
        elif l==3:
            panel(m,(0,1.1,0),1.1,.8,c,wall=False)
            for sign in(-1,1):m.beam((sign*.35,1.6,0),(sign*.5,.02,.22),.04,color=WOOD)
            m.beam((0,1.4,-.03),(0,.02,-.45),.04,color=WOOD)
        else:
            panel(m,(0,.57,0),1.75,1.0,c)
            if l==4:
                for j in range(4+v):m.ell((-.60+j*.26,.85,.067),(.018,.018,.013),m.accent,1,rings=3,sides=7)
            if l==5:
                for j in range(3+v):m.ell((-.5+j*.25,.75,.067),(.027,.027,.015),m.accent,1,rings=3,sides=7)
    elif l==6:
        case(m,1.1,1.35,.20,cols=2+v,levels=4,back=True,slots=False)
        for y in(.22,.63,1.04):m.box((0,y,.14),(1.05,.24,.035),m.accent)
    elif l==7:rolling_case(m,1.05,.95,.55,cols=2+v,levels=3)
    elif l==8:
        case(m,.65,1.,.48,cols=1,levels=3,slots=False)
        board_rotated(m,(0,1.04,0),.75,.055,.55,WOOD,angle=10+v*5)
        ref(m,(0,1.08,0),'tilted-display')
    else:
        table(m,1.1,.68,.72)
        for sign in(-1,1):m.box((sign*.53,.91,0),(.035,.42,.65),m.accent)
        m.box((0,.91,-.31),(1.1,.42,.035),m.accent)

def library(m,l):
    v=m.v
    if l in(0,1):
        h=1.05+v*.12;case(m,1.05,h,.35,cols=1,levels=3+v,slots=False)
        for j in range(2+v):
            yy=.18+j*.30;board_rotated(m,(0,yy,0),1.0,.035,.30,LIGHT,angle=17 if l==0 else 32)
            m.box((0,yy-.025,.16),(1.0,.08,.025),WOOD)
    elif l==2:
        for sign in(-1,1):m.box((sign*.42,.58,0),(.045,1.16,.045),WOOD)
        for j in range(3+v):rail(m,(-.42,.55+j*.15,0),(.42,.55+j*.15,0),.018)
        slab(m,(0,.035,0),1.,.5,.07,METAL)
    elif l==3:rolling_case(m,1.05,1.0,.58,cols=1,levels=3+v)
    elif l==4:
        case(m,.80,1.05,.55,cols=1,levels=2,slots=False)
        m.box((0,.83,.30),(.62,.13,.035),DARK)
        slab(m,(0,1.08,0),.87,.62,.06,LIGHT)
        for j in range(v+1):m.box((-.2+j*.13,.83,.325),(.08,.03,.01),m.accent)
    elif l in(5,6,9):
        table(m,1.1,.65,.74)
        if l==6:
            for sign in(-1,1):m.box((sign*.53,.98,0),(.04,.55,.65),m.accent)
            m.box((0,.98,-.31),(1.1,.55,.035),m.accent)
        elif l==9:
            board_rotated(m,(0,.87,-.12),.65,.04,.35,WOOD,angle=25+v*5)
            for x in(-.25,.25):m.beam((x,.74,-.2),(x,.91,-.2),.025,color=METAL)
        else:
            slab(m,(0,.85,-.14),.6,.30,.04,m.accent)
            for x in(-.22,.22):rail(m,(x,.74,-.14),(x,.83,-.14),.015)
    elif l==7:case(m,1.05,1.3,.35,cols=3+v,levels=7,doors=False)
    else:case(m,1.2,1.3,.4,cols=4+v,levels=5,doors=True,drawers=True)

def workshop(m,l):
    v=m.v
    if l==1:
        legs(m,(0,0,0),1.8,.75,.71);sink_top(m,1.8,.75,.78)
    elif l in(8,9):
        case(m,1.15,1.0 if l==8 else 1.7,.5,cols=2+v,levels=5+v,doors=True,drawers=l==8,glass=l==9)
    else:
        w=2.1 if l==2 else 1.8;d=1.05 if l==2 else .75;h=.79
        if l==7:
            table(m,w,d,h-.12,p=(0,.12,0));
            for x in(-w/2+.07,w/2-.07):
                for z in(-d/2+.07,d/2-.07):caster(m,(x,.045,z))
        else:table(m,w,d,h)
        if l in(2,6,7):slab(m,(0,.24,0),w*.82,d*.75,.045,WOOD)
        if l==3:
            for zz in(d/2+.02,d/2+.10):m.box((.55,.79,zz),(.30,.09,.045),METAL)
            rail(m,(.55,.79,d/2),(.55,.79,d/2+.20),.014)
            m.ring3((.55,.79,d/2+.21),.07,.009,METAL,axis='z',segments=16+v*4)
        if l in(4,5):
            for sign in(-1,1):m.box((sign*w*.42,1.0,-.29),(.04,.43,.04),METAL)
            if l==4:slab(m,(0,1.22,-.16),w*.90,.40,.045,m.accent)
            else:
                panel(m,(0,1.14,-.28),w*.88,.45,WOOD,wall=False)
                for j in range(4+v):hook(m,(-w*.3+j*w*.6/(3+v),1.2,-.20))

HANDLERS=[seats,lounge,desks,tables,shelving,cabinets,wardrobes,education,library,workshop]
