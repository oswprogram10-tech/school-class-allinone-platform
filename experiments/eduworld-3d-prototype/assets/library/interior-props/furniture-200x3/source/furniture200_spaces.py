"""Catalogue 101--200: creative rooms, shops, homes, care and modular interiors."""
import math
import numpy as np
from furniture200_parts import *
from furniture200_rooms import recline

def riser(m,tiers=3,w=2.0,depth=.38,step=.18,seat=False):
    for j in range(tiers):
        hh=(j+1)*step;zz=-j*depth
        m.box((0,hh/2,zz),(w,hh,depth),WOOD)
        slab(m,(0,hh+.014,zz),w,depth,.028,m.accent)
        ref(m,(0,hh+.032,zz),'seat' if seat else 'stand-surface')
    m.feature(f'{tiers}단 높이 구성')

def creative(m,l):
    v=m.v
    if l==0:case(m,1.1,1.25,.55,cols=5+v,levels=2)
    elif l==1:case(m,1.25,.85,.85,cols=1,levels=7+v,doors=True,drawers=True)
    elif l==2:case(m,1.0,1.45,.6,cols=1,levels=9+v*2,back=False)
    elif l==3:
        slab(m,(0,.045,0),.65,.65,.09,METAL,'round');rail(m,(0,.08,0),(0,.74,0),.065)
        m.cyl((0,.74,0),(0,.82,0),.38,LIGHT,0,18+v*4)
        for j in range(3+v):
            a=j*TAU/(3+v);rail(m,(0,.35,0),(.28*math.cos(a),.10,.28*math.sin(a)),.018)
        ref(m,(0,.824,0));m.feature(f'{3+v}갈래 지지')
    elif l==4:
        table(m,1.6+v*.08,.9,.76,color=WOOD);slab(m,(0,.19,0),1.35,.70,.045,LIGHT)
    elif l==5:case(m,1.4,1.2,.38,cols=4+v,levels=4,doors=v==2,drawers=v==2)
    elif l==6:case(m,1.5,1.8,.6,cols=3+v,levels=2,doors=v!=1)
    elif l==7:case(m,1.2,1.35,.42,cols=2+v,levels=6+v,doors=True,drawers=True)
    elif l==8:
        table(m,.85+v*.08,.38,.48,color=WOOD)
        for a in m.anchors.values():
            if a['kind']=='work-surface':a['kind']='seat'
        slab(m,(0,.485,0),.82+v*.08,.36,.045,m.accent,mat=2)
        # Move the seating marker onto the upholstered top.
        for a in m.anchors.values():
            if a['kind']=='seat':a['position'][1]=.512
    else:riser(m,2+v,w=2.2,depth=.44)

def administration(m,l):
    v=m.v
    if l==0:counter(m,1.8+v*.13,.65,.98)
    elif l==1:counter(m,curved=True,h=.98)
    elif l==2:
        counter(m,1.2,.65,1.02,p=(-.48,0,0));table(m,.82,.65,.76,p=(.55,0,0))
    elif l==3:
        table(m,1.35,.72,.74)
        m.box((0,.99,0),(1.35,.42,.045),m.accent)
        # The work point must be on one side of the privacy partition.
        for a in m.anchors.values():
            if a['kind']=='work-surface':a['position'][2]=.20
        for j in range(v+1):m.box((-.4+j*.20,1.18,0),(.08,.05,.055),LIGHT)
    elif l==4:
        table(m,1.6+v*.1,.5,.94)
        for j in range(2+v):m.box((- .55+j*.35,1.02,-.21),(.025,.18,.04),WOOD)
    elif l==5:case(m,1.35,1.5,.35,cols=4+v,levels=6)
    elif l==6:
        case(m,1.3,1.2,.24,cols=4+v,levels=4,doors=True,drawers=True)
        ref(m,(0,.6,-.14),'wall-mount')
    elif l==7:rolling_case(m,.52,.65,.50,doors=True,cols=1,levels=3+v)
    elif l==8:case(m,1.45,.95,.85,cols=1,levels=5+v*2,doors=True,drawers=True)
    else:
        for j in range(3+v):chair(m,.43,.45,.42,p=((j-(2+v)/2)*.48,0,0),base='four')
        rail(m,(-(2+v)*.24,.27,0),((2+v)*.24,.27,0),.035)

def retail(m,l):
    v=m.v
    if l==0:
        counter(m,1.6+v*.1,.65,.97)
        slab(m,(.48,1.04,-.05),.45,.35,.09,WOOD);ref(m,(.48,1.09,-.05),'display-surface')
    elif l==1:counter(m,1.5,.65,1.05,glass=True)
    elif l==2:
        for j in range(3+v):
            hh=.28+j*.20;zz=-j*.30;m.box((0,hh/2,zz),(1.4,hh,.33),WOOD);slab(m,(0,hh+.02,zz),1.43,.35,.04,LIGHT);ref(m,(0,hh+.044,zz),'display-surface')
    elif l==3:
        slab(m,(0,.04,0),.68,.68,.08,METAL,'round');rail(m,(0,.08,0),(0,1.5,0),.035)
        for j in range(2+v):
            hh=.48+j*.32;slab(m,(0,hh,0),.9,.9,.045,LIGHT,'round');ref(m,(.22,hh+.026,0),'display-surface')
    elif l==4:
        case(m,1.4,1.55,.7,cols=1,levels=4+v,back=False,slots=False)
        m.box((0,.77,0),(1.4,1.54,.03),WOOD)
        for y in np.linspace(.0225,1.5275,4+v)[:-1]:
            for sign in(-1,1):ref(m,(0,y+.0265,sign*.2),'shelf-surface')
    elif l in(5,6):
        w=1.25;h=1.55
        for sign in(-1,1):m.box((sign*w/2,h/2,0),(.055,h,.055),METAL)
        if l==5:
            m.box((0,h/2,-.035),(w,h,.025),WOOD)
            for j in range(8+v*2):m.box((0,.08+j*(h-.16)/(7+v*2),0),(w,.085,.045),m.accent)
        else:
            # Open rectangular perforations, built as a grid rather than dark dots.
            for j in range(8+v):m.box((-w/2+j*w/(7+v),h/2,0),(.028,h,.025),WOOD)
            for j in range(11+v):m.box((0,j*h/(10+v),0),(w,.028,.025),WOOD)
        for j in range(3+v):hook(m,(-.45+j*.25,.9,.02))
        for sign in(-1,1):m.box((sign*.48,.035,0),(.08,.07,.65),METAL)
        ref(m,(0,.75,-.07),'wall-mount')
    elif l==7:
        for sign in(-1,1):
            rail(m,(sign*.6,.08,0),(sign*.6,1.5,0),.022);rail(m,(sign*.6,.045,-.27),(sign*.6,.045,.27),.028)
        rail(m,(-.6,1.5,0),(.6,1.5,0),.025)
        for j in range(3+v):
            x=-.4+j*.8/(2+v);m.line([(x-.12,1.34,0),(x,1.44,0),(x+.12,1.34,0),(x-.12,1.34,0)],.008,WOOD,0,sides=5)
    elif l==8:
        slab(m,(0,.72,0),1.35,.62,.055,LIGHT)
        for sign in(-1,1):
            m.beam((sign*.52,.02,-.22),(sign*.52,.69,.22),.045,color=WOOD);m.beam((sign*.52,.02,.22),(sign*.52,.69,-.22),.045,color=WOOD)
        ref(m,(0,.752,0),'display-surface')
        for j in range(v+1):
            yy=.25+j*.12;zz=-.22+.44*(yy-.02)/.67
            rail(m,(-.52,yy,zz),(.52,yy,zz),.012)
    else:
        table(m,1.8,.78,.80);case(m,.45,.6,.55,p=(-.58,0,-.04),cols=1,levels=3+v,doors=True,drawers=True)
        for sign in(-1,1):rail(m,(sign*.62,.80,-.25),(sign*.62,1.25,-.25),.015)
        rail(m,(-.62,1.25,-.25),(.62,1.25,-.25),.02)

def cart(m,w=.85,d=.5,h=.85,trays=3):
    for sign in(-1,1):
        for zz in(-d/2+.05,d/2-.05):rail(m,(sign*(w/2-.05),.12,zz),(sign*(w/2-.05),h,zz),.018)
    for y in np.linspace(.18,h-.05,trays):
        slab(m,(0,y,0),w,d,.035,LIGHT);ref(m,(0,y+.021,0),'shelf-surface')
        for sign in(-1,1):m.box((0,y+.04,sign*(d/2-.015)),(w,.045,.025),m.accent)
    for sign in(-1,1):
        for zz in(-d/2+.06,d/2-.06):caster(m,(sign*(w/2-.06),.045,zz))
    rail(m,(-w/2,h,0),(-w/2-.14,h,0),.018);m.feature(f'{trays}단 이동 트레이')

def hospitality(m,l):
    v=m.v
    if l in(0,3,5):
        h=1.08 if l==0 else .87;counter(m,1.8+v*.12,.66,h)
        if l==3:
            for sign in(-1,1):rail(m,(sign*.72,h,-.2),(sign*.72,h+.45,-.2),.014)
            m.box((0,h+.45,0),(1.55,.015,.45),GLASS,3)
        if l==5:case(m,1.4,.55,.25,p=(0,h,-.18),cols=3+v,levels=2,slots=False)
    elif l==1:
        table(m,.65,1.2,.74)
        for sign in(-1,1):
            slab(m,(sign*.78,.32,0),.62,1.3,.35,WOOD);m.box((sign*1.02,.68,0),(.14,.72,1.3),m.accent,2)
            for j in range(2+v):
                zz=-.65+1.3*(j+.5)/(2+v);slab(m,(sign*.76,.46,zz),.58,1.3/(2+v)-.02,.13,m.accent,mat=2)
                ref(m,(sign*.76,.53,zz),'seat',forward=[-sign,0,0])
    elif l==2:table(m,.80,.70,1.06,shape='round' if v==1 else 'rect',base='pedestal')
    elif l==4:
        case(m,1.15,1.15,.55,cols=1+v,levels=4);slab(m,(0,1.18,0),1.25,.65,.06,LIGHT)
        ref(m,(0,1.214,0),'display-surface')
    elif l==6:cart(m,trays=2+v)
    elif l==7:
        counter(m,1.45,.68,.6)
        for sign in(-1,1):m.box((sign*.70,.98,0),(.035,.72,.65),METAL)
        for yy in(.78,1.03):slab(m,(0,yy,0),1.4,.6,.025,LIGHT);ref(m,(0,yy+.017,0),'display-surface')
        m.box((0,.98,.32),(1.4,.68,.01),GLASS,3);m.box((0,1.34,0),(1.4,.015,.65),GLASS,3)
    elif l==8:case(m,1.1,1.55,.38,cols=2+v,levels=4)
    else:
        rolling_case(m,1.25,.94,.60,doors=True,cols=2+v,levels=3)
        slab(m,(0,.97,0),1.35,.68,.06,WOOD);ref(m,(0,1.004,0),'display-surface')

def sink_cabinet(m,w=1.2,d=.65,h=.82):
    for sign in(-1,1):m.box((sign*(w/2-.025),(h-.06)/2,0),(.05,h-.06,d),WOOD)
    m.box((0,(h-.06)/2,-d/2+.02),(w,h-.06,.04),WOOD)
    slab(m,(0,.04,0),w,d,.06,LIGHT)
    for j in range(2+m.v):
        xx=-w/2+w*(j+.5)/(2+m.v);m.box((xx,.34,d/2+.015),(w/(2+m.v)-.022,.59,.03),m.accent);handle(m,(xx,.34,d/2+.04),.12)
    sink_top(m,w,d,h)

def kitchen(m,l):
    v=m.v
    if l==0:sink_cabinet(m,1.2+v*.1,.65,.82)
    elif l==1:
        case(m,1.5,.76,.6,cols=2+v,levels=3,doors=True);slab(m,(0,.79,0),1.58,.66,.06,LIGHT);ref(m,(0,.824,0))
    elif l==2:
        case(m,1.25,.78,.32,cols=2+v,levels=3,doors=True);ref(m,(0,.4,-.18),'wall-mount')
    elif l==3:case(m,1.1,1.9,.58,cols=2+v,levels=5+v,doors=True)
    elif l==4:
        case(m,1.6,.78,.8,cols=2+v,levels=3,doors=True);slab(m,(0,.82,0),1.8,.98,.08,LIGHT);ref(m,(0,.864,0))
    elif l==5:cart(m,w=.95,d=.6,h=.85,trays=2+v)
    elif l==6:
        slab(m,(0,.77,0),1.1,.6,.06,LIGHT)
        for sign in(-1,1):m.beam((sign*.38,.25,-.26),(sign*.38,.73,.18),.035,color=METAL)
        ref(m,(0,.804,0));ref(m,(0,.45,-.29),'wall-mount')
        for j in range(v+1):m.box((-.3+j*.15,.5,-.26),(.045,.12,.04),WOOD)
    elif l==7:case(m,1.3,1.7,.4,cols=2+v,levels=5,doors=True,glass=True)
    elif l==8:case(m,1.1,1.5,.45,cols=1+v,levels=4+v,back=False)
    else:
        w=1.1;d=.6
        for sign in(-1,1):
            rail(m,(-w/2,.2,sign*d/2),(w/2,.2,sign*d/2),.018)
            rail(m,(sign*w/2,.2,-d/2),(sign*w/2,.2,d/2),.018)
            for zz in(-d/2,d/2):rail(m,(sign*w/2,.2,zz),(sign*w/2,.85,zz),.009)
        for j in range(4+v):hook(m,(-.42+j*.84/(3+v),.2,0))
        ref(m,(0,.85,0),'ceiling-mount')

def bedrooms(m,l):
    v=m.v
    if l in(0,1,4):bed(m,w=1.45 if l==1 else .85,length=1.95,top=.56,base='cabinet' if l==4 else 'legs')
    elif l in(2,3):
        w=.9;length=1.95;upper=1.48+v*.08
        for xx in(-w/2,w/2):
            for zz in(-length/2,length/2):m.box((xx,1.,zz),(.065,2.,.065),WOOD)
        bed(m,w,length,.56,head=False) if l==2 else table(m,.76,.58,.72,p=(0,0,.45))
        # Elevated mattress is supported by the full height posts and side beams.
        slab(m,(0,upper-.14,0),w,length,.10,WOOD);slab(m,(0,upper-.04,0),w-.04,length-.04,.14,LIGHT,mat=2)
        for sign in(-1,1):
            rail(m,(sign*w*.48,upper+.28,-length*.42),(sign*w*.48,upper+.28,length*.42),.018)
            for j in range(6+v):rail(m,(sign*w*.48,upper-.1,-length*.42+j*length*.84/(5+v)),(sign*w*.48,upper+.28,-length*.42+j*length*.84/(5+v)),.012)
        ref(m,(0,upper+.035,0),'lie-down');ladder(m,(w/2+.1,0,length*.35),upper,.4)
    elif l==5:
        case(m,1.15,2.15,.30,p=(0,0,-.91),cols=1,levels=2,slots=False)
        bed(m,.90,1.9,.5,head=False)
        for sign in(-1,1):m.beam((sign*.48,.5,-.9),(sign*.48,.72,-.60),.035,color=METAL)
        for j in range(v+1):m.box((-.25+j*.2,1.8,-.72),(.08,.04,.04),m.accent)
    elif l==6:
        bed(m,.82,1.85,.51,head=False)
        m.box((-.38,.68,0),(.10,.52,1.85),m.accent)
        for sign in(-1,1):m.box((0,.6,sign*.88),(.82,.35,.08),WOOD)
    elif l==7:case(m,.48,.55,.42,cols=1,levels=2+v,doors=True,drawers=True)
    elif l==8:
        table(m,1.1,.55,.73)
        for sign in(-1,1):case(m,.25,.35,.4,p=(sign*.39,.30,0),cols=1,levels=2+v,doors=True,drawers=True,slots=False)
        panel(m,(0,1.10,-.20),.62,.65,'CDDFDC',wall=False)
        for sign in(-1,1):m.box((sign*.28,.89,-.22),(.035,.35,.035),WOOD)
    else:sofa(m,w=1.15+v*.1,d=.4,h=.43,back=False,arms=False,seats=2+v)

def adjustable_couch(m,rails=False):
    v=m.v;w=.86;length=1.95;top=.55;angle=math.radians(15+v*15)
    legs(m,(0,0,0),w,length,.34,style=0)
    slab(m,(0,.38,0),w,length,.10,METAL)
    slab(m,(0,.50,.35),w-.04,1.15,.13,LIGHT,mat=2)
    ll=.85;join=vec((0,.5,-.225));mid=join+vec((0,ll/2*math.sin(angle),-ll/2*math.cos(angle)))
    board_rotated(m,mid,w-.04,.13,ll,LIGHT,angle=math.degrees(angle))
    for sign in(-1,1):m.beam((sign*.32,.36,-.55),mid+vec((sign*.32,-.065,0)),.03,color=METAL)
    ref(m,(0,.57,.35),'lie-down')
    if rails:
        for sign in(-1,1):
            for j in range(4+v):rail(m,(sign*.41,.40,-.6+j*.35),(sign*.41,.82,-.6+j*.35),.012)
            rail(m,(sign*.41,.82,-.65),(sign*.41,.82,.65+v*.1),.018)

def care(m,l):
    v=m.v
    if l==0:bed(m,.78,1.9,.60,head=False)
    elif l==1:adjustable_couch(m)
    elif l==2:adjustable_couch(m,rails=True)
    elif l==3:riser(m,2+v,w=.65,depth=.28,step=.14)
    elif l==4:
        slab(m,(0,.91,0),.95,.55,.06,LIGHT)
        m.box((-.40,.46,0),(.065,.87,.065),METAL)
        for zz in(-.25,.25):rail(m,(-.43,.07,zz),(.40,.07,zz),.022)
        for xx in(-.40,.36):
            for zz in(-.25,.25):caster(m,(xx,.04,zz),.035)
        ref(m,(0,.944,0));m.box((-.40,.66,.045),(.10,.08,.025),m.accent)
        for j in range(v):m.box((-.40,.33+j*.15,.055),(.11,.06,.035),METAL)
    elif l==5:
        table(m,1.65,.6,.52,color=m.accent)
        for a in m.anchors.values():
            if a['kind']=='work-surface':a['kind']='lie-down'
        xx=.825-[.07,.08,.09][v];zz=[.23,.22,.20][v]
        for sign in(-1,1):rail(m,(-xx,.18,sign*zz),(xx,.18,sign*zz),.012)
    elif l==6:
        chair(m,.7,.72,.44,arms=True,base='rock',upholstered=True)
        table(m,.55,.4,.28,p=(0,0,.75),color=m.accent)
        for a in m.anchors.values():
            if a['kind']=='work-surface':a['kind']='footrest'
    elif l==7:
        sofa(m,1.75,1.2,h=.46,seats=2+v);ref(m,(-1.75/2+1.75*1.5/(2+v),.484,.10),'lie-down')
    elif l==8:case(m,1.0,1.55,.35,cols=3+v,levels=5,doors=True,glass=v!=2)
    else:cart(m,w=.75,d=.48,h=.9,trays=3+v)

def nursery(m,l):
    v=m.v
    if l==0:
        chair(m,.38,.38,.64,arms=True,base='four')
        slab(m,(0,.78,.26),.52,.32,.045,LIGHT);ref(m,(0,.806,.26),'display-surface')
        for sign in(-1,1):m.beam((sign*.15,.61,0),(sign*.24,.02,.2),.045,color=WOOD)
        slab(m,(0,.31,.17),.31,.20,.035,m.accent)
    elif l in(1,2):
        w=.70;length=1.2;bed(m,w,length,.40,head=False)
        for sign in(-1,1):
            for j in range(8+v):rail(m,(sign*w/2,.33,-length*.45+j*length*.90/(7+v)),(sign*w/2,.85,-length*.45+j*length*.90/(7+v)),.011,WOOD,0)
            rail(m,(sign*w/2,.85,-length/2),(sign*w/2,.85,length/2),.02,WOOD,0)
        for sign in(-1,1):m.box((0,.58,sign*length/2),(w,.55,.04),WOOD)
        if l==2:
            for sign in(-1,1):m.line([(sign*.28,.025+.08*t*t,t*.75) for t in np.linspace(-1,1,13)],.025,WOOD,0,sides=7)
    elif l==3:
        case(m,.85,.80,.58,cols=2+v,levels=3,doors=True)
        slab(m,(0,.84,0),.91,.65,.08,LIGHT)
        for sign in(-1,1):m.box((sign*.43,.90,0),(.045,.14,.65),WOOD)
        m.box((0,.9,-.3),(.88,.14,.04),WOOD);ref(m,(0,.885,0),'care-surface')
    elif l==4:table(m,1.0+v*.1,.65,.45,shape='oval' if v==1 else 'rect')
    elif l==5:
        case(m,1.1,.32,.45,cols=2+v,levels=2,doors=True)
        slab(m,(0,.35,0),1.14,.48,.06,m.accent);ref(m,(0,.384,0),'seat')
    elif l in(6,7):
        case(m,1.1,.9,.38,cols=3+v,levels=3+v,doors=l==6 and v==2)
        if l==6:
            # Shallow labelled toy bins occupy only the front of each cubby.
            for j in range(3+v):
                xx=-.55+1.1*(j+.5)/(3+v)
                m.box((xx,.14,.14),(1.1/(3+v)-.065,.14,.08),m.accent)
                handle(m,(xx,.15,.19),.07)
            # Bin contents are not advertised as free shelf surfaces.
            m.anchors={n:a for n,a in m.anchors.items() if a['kind']!='shelf-surface' or a['position'][1]>.22}
            m.feature('손잡이 달린 장난감 분류함')
        else:
            for j in range(3+v):
                xx=-.55+1.1*(j+.5)/(3+v)
                m.box((xx,.08,.19),(1.1/(3+v)-.065,.055,.025),m.accent)
            m.feature('낮은 교구 트레이 앞턱')
    elif l==8:
        sink_cabinet(m,.95,.5,.55)
        # Toy burner discs are placed over a solid side of the top, outside the basin.
        for j in range(2+v):m.cyl((-.37,.552,-.12+j*.09),(-.37,.563,-.12+j*.09),.045,DARK,1,12)
        panel(m,(0,.80,-.22),.85,.35,m.accent,wall=False)
    else:
        counter(m,1.0,.50,.58)
        for sign in(-1,1):m.box((sign*.45,.94,-.15),(.04,.65,.04),WOOD)
        slab(m,(0,1.27,-.08),1.05,.55,.055,m.accent)

def domestic(m,l):
    v=m.v
    if l==0:
        case(m,1.15,.38,.42,cols=3+v,levels=2)
        slab(m,(0,.42,0),1.18,.46,.08,m.accent);ref(m,(0,.464,0),'seat')
    elif l==1:
        slab(m,(0,.035,0),.65,.65,.07,WOOD,'round');rail(m,(0,.07,0),(0,1.65,0),.035,WOOD,0)
        for j in range(5+v):
            a=j*TAU/(5+v);p=(0,1.20+(j%2)*.23,0);q=(.3*math.cos(a),p[1]+.10,.3*math.sin(a));rail(m,p,q,.018,WOOD,0)
    elif l==2:
        case(m,.45,.65,.40,cols=2+v,levels=2,back=False)
        m.feature('열린 우산 수납 칸')
    elif l==3:
        case(m,.64,1.75,.27,cols=1,levels=4+v,doors=True)
        m.box((0,.90,.16),(.55,1.55,.012),'CADBD8',1)
        for j in range(v+1):m.box((.29,.45+j*.25,.19),(.025,.07,.025),METAL)
    elif l==4:
        sink_cabinet(m,1.1,.58,.82);panel(m,(0,1.2,-.24),.72,.58,'C7DAD8',wall=False)
        for sign in(-1,1):m.box((sign*.32,1.,-.25),(.035,.38,.035),METAL)
    elif l==5:
        case(m,.80,.74,.25,cols=2+v,levels=3,doors=True,glass=False);ref(m,(0,.37,-.145),'wall-mount')
    elif l==6:case(m,1.25,.95,.50,cols=3+v,levels=2,doors=v==2,drawers=v==2)
    elif l==7:
        slab(m,(0,.78,0),1.15,.38,.045,LIGHT,'oval')
        for sign in(-1,1):
            m.beam((-.45,.02,sign*.11),(.35,.75,sign*.11),.028,color=METAL);m.beam((.45,.02,sign*.11),(-.35,.75,sign*.11),.028,color=METAL)
        ref(m,(0,.806,0));
        for j in range(v+1):rail(m,(.48,.775,-.10+j*.10),(.74,.775,-.10+j*.10),.012)
        rail(m,(.74,.775,-.12),(.74,.775,.12),.012)
    elif l==8:
        for sign in(-1,1):
            m.beam((-.48,.02,sign*.25),(.42,1.05,sign*.25),.025,color=METAL);m.beam((.48,.02,sign*.25),(-.42,1.05,sign*.25),.025,color=METAL)
        for j in range(6+v*2):rail(m,(-.45,1.05,-.25+j*.5/(5+v*2)),(.45,1.05,-.25+j*.5/(5+v*2)),.009)
    else:
        slab(m,(0,.42,0),1.05,.40,.06,m.accent)
        for sign in(-1,1):m.beam((sign*.36,.12,-.17),(sign*.36,.38,.17),.035,color=METAL)
        m.box((0,.29,-.19),(1.05,.40,.04),WOOD)
        for j in range(v+1):m.box((-.3+j*.2,.30,-.15),(.035,.16,.035),METAL)
        ref(m,(0,.454,0),'seat');ref(m,(0,.30,-.22),'wall-mount')

def modular(m,l):
    v=m.v
    if l in(0,1):
        if l==0:
            panel(m,(0,1.,0),1.2,1.65,m.accent,wall=False,mobile=True)
        else:
            for j in range(3+v):
                x=(j-(2+v)/2)*.50;zz=.08*(j%2)
                m.box((x,.85,zz),(.50,1.7,.045),WOOD)
                m.box((x,.85,zz+.03),(.42,1.50,.018),m.accent)
                for sign in(-1,1):m.box((x+sign*.18,.06,zz),(.045,.12,.045),WOOD)
    elif l==2:case(m,1.4,1.55,.42,cols=3+v,levels=4,back=False)
    elif l==3:
        table(m,1.1,.65,.73)
        for sign in(-1,1):m.box((sign*.57,1.05,0),(.075,2.1,.85),m.accent)
        m.box((0,1.05,-.39),(1.14,2.1,.075),m.accent);slab(m,(0,2.08,0),1.22,.85,.07,LIGHT)
        for j in range(v+1):m.box((-.35+j*.2,1.60,-.34),(.12,.12,.015),LIGHT)
    elif l==4:
        case(m,.70,1.0,.52,cols=1,levels=3+v,slots=False)
        board_rotated(m,(0,1.05,0),.80,.06,.6,LIGHT,angle=12+v*4)
        ref(m,(0,1.10,0),'tilted-display')
    elif l==5:
        if v==0:
            case(m,.65,.8,.65,cols=1,levels=2,slots=False);slab(m,(0,.84,0),.75,.75,.08,LIGHT);ref(m,(0,.884,0),'display-surface')
        else:
            m.cyl((0,0,0),(0,.80+v*.12,0),.32+v*.04,WOOD,0,12+v*4)
            m.cyl((0,.80+v*.12,0),(0,.88+v*.12,0),.40+v*.02,LIGHT,0,20)
            ref(m,(0,.884+v*.12,0),'display-surface')
    elif l==6:riser(m,3+v,w=2.4,depth=.48,step=.22,seat=True)
    elif l==7:
        case(m,1.2,1.55,.45,cols=4+v,levels=5,doors=True)
        for j in range(5+v):m.box((-.48+j*.96/(4+v),1.30,.255),(.025,.09,.012),DARK)
    elif l==8:
        cart(m,w=.65,d=.48,h=.95,trays=2+v)
        slab(m,(0,1.02,0),.67,.5,.05,LIGHT);ref(m,(0,1.049,0),'display-surface')
        for sign in(-1,1):rail(m,(sign*.24,.93,0),(sign*.24,1.0,0),.012)
    else:
        rail(m,(0,.08,0),(0,1.48,0),.035)
        for sign in(-1,1):
            rail(m,(0,.08,0),(sign*.48,.06,0),.027)
            for zz in(-.25,.25):rail(m,(sign*.48,.06,0),(sign*.48,.06,zz),.023);caster(m,(sign*.48,.04,zz),.035)
        m.box((0,1.25,0),(.68,.42,.035),METAL)
        for j in range(v+1):rail(m,(-.2+j*.18,1.15,-.04),(-.2+j*.18,1.35,-.04),.012)
        ref(m,(0,1.25,.025),'screen-mount',normal=[0,0,1])

HANDLERS=[creative,administration,retail,hospitality,kitchen,bedrooms,care,nursery,domestic,modular]
