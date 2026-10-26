"""Held and worn occupational cues; all props join a hand, garment or strap."""
from character132_parts import *

def tray(m,p,kind='plain'):
    p=vec(p);m.box(p-[0,.035,0],(.50,.035,.33),FRAME)
    for s in(-1,1):m.box(p+[s*.235,-.012,0],(.028,.035,.33),IVORY)
    if kind in('bread','food','fruit','fish','sample','seed'):
        for j in range(3+m.v):
            x=-.17+j*.34/(2+m.v);q=p+[x,.035,0]
            if kind=='bread':m.ell(q,(.065,.055,.115),WOOD,rings=4,sides=8)
            elif kind=='fruit':m.ell(q,(.055,.055,.055),SHIRTS[j%len(SHIRTS)],rings=4,sides=8)
            elif kind=='fish':
                m.ell(q,(.04,.03,.12),FRAME,rings=4,sides=8)
                m.box(q+[0,0,-.12],(.08,.018,.04),FRAME)
            elif kind=='seed':
                m.box(q,(.065,.055,.09),WOOD)
                rod(m,q+[0,.03,0],q+[0,.14,0],.006,'83AA8B',0)
                for s in(-1,1):m.ell(q+[s*.025,.11,0],(.035,.014,.025),'9BBC96',rings=3,sides=6)
            elif kind=='sample':
                cylinder_y(m,q+[0,.055,0],.025,.14,GLASS)
                cylinder_y(m,q+[0,.13,0],.029,.025,m.paint)
            else:m.ell(q,(.065,.035,.095),IVORY,rings=4,sides=8)

def basket(m,hand,kind='basket'):
    h=vec(hand);c=h-[0,.29,0];w=.33;d=.25;hh=.22
    m.box(c-[0,.09,0],(w,.04,d),WOOD)
    for s in(-1,1):m.box(c+[s*.15,0,0],(.03,hh,d),WOOD);m.box(c+[0,0,s*.11],(w,hh,.025),WOOD)
    m.line([c+[-.15,.11,0],h+[-.06,.02,0],h+[.06,.02,0],c+[.15,.11,0]],.014,FRAME,1,7)
    for j in range(3+m.v):
        xx=-.12+j*.24/(2+m.v)
        if kind=='fruit':m.ell(c+[xx,.09,0],(.055,.055,.055),SHIRTS[(j+2)%6],rings=3,sides=8)
        elif kind=='yarn':m.ell(c+[xx,.07,0],(.05,.05,.055),SHIRTS[j%6],rings=4,sides=8)
        elif kind=='feed':m.ell(c+[xx,.05,0],(.04,.025,.04),IVORY,rings=3,sides=7)
    return c

def vessel(m,p,r=.075,h=.17,color=IVORY,handle=True):
    x,y,z=p;n=12;wall=.013
    m.cyl((x,y-h/2,z),(x,y-h/2+.025,z),r,color,0,n)
    for j in range(n):
        a=j*TAU/n;b=(j+1)*TAU/n
        def q(t,rr,yy):return(x+rr*math.cos(t),yy,z+rr*math.sin(t))
        m.face([q(a,r,y-h/2),q(b,r,y-h/2),q(b,r,y+h/2),q(a,r,y+h/2)],color,0,(x,y,z))
        m.face([q(a,r-wall,y-h/2+.025),q(a,r-wall,y+h/2),q(b,r-wall,y+h/2),q(b,r-wall,y-h/2+.025)],color)
        m.face([q(a,r,y+h/2),q(b,r,y+h/2),q(b,r-wall,y+h/2),q(a,r-wall,y+h/2)],color,0,(x,y-h,z))
    if handle:m.line([(x-r*.8,y+h*.32,z),(x-r*1.55,y+h*.32,z),(x-r*1.55,y-h*.30,z),(x-r*.8,y-h*.30,z)],.011,FRAME,1,7)

def flower(m,h):
    for j in range(3+m.v):
        q=vec(h)+[(j-1)*.055,.25+(j%2)*.035,0]
        rod(m,h,q,.007,'86AA87',0)
        for k in range(5):m.ell(q+[.035*math.cos(k*TAU/5),.025*math.sin(k*TAU/5),0],(.035,.030,.018),SHIRTS[(j+2)%6],rings=3,sides=6)
        m.ell(q,(.025,.025,.022),IVORY,rings=3,sides=6)

def wearable(m,kind):
    if kind in('none',''):return
    if kind in('pack','fieldpack','schoolbag','oxygen'):
        if kind!='oxygen':backpack(m,kind)
        else:
            m.box((0,1.10,-.13),(.25,.40,.09),FRAME)
            for s in(-1,1):m.cyl((s*.09,.88,-.205),(s*.09,1.30,-.205),.065,FRAME,1,10)
            m.line([(.10,1.29,-.20),(.18,1.36,.03),(.18,1.53,.10),(.09,1.50,.18)],.012,DARK,1,7)
    elif kind in('toolbelt','utility','radio','keys','badge','pouch','mailbag','camerastrap'):
        if kind=='camerastrap':m.line([(-.12,1.32,.12),(-.20,1.09,.19),(0,1.03,.26),(.20,1.09,.19),(.12,1.32,.12)],.010,DARK,1,7)
        elif kind=='mailbag':
            m.box((-.23,.91,.02),(.20,.26,.16),WOOD)
            m.line([(-.23,1.04,.03),(.13,1.32,.13),(.14,1.34,-.02),(-.23,1.04,-.04)],.014,FRAME,1,7)
        else:
            m.box((.185,.92,.115),(.13,.17,.07),FRAME if kind=='radio' else WOOD)
            if kind=='radio':rod(m,(.19,1.00,.14),(.19,1.15,.14),.009,DARK)
            elif kind=='keys':
                m.ring3((.19,.87,.17),.035,.006,FRAME,axis='z',segments=10)
                for j in range(3):m.box((.16+j*.025,.83,.17),(.012,.055,.012),FRAME)
            elif kind=='toolbelt':
                for j in range(3+m.v):m.box((-.14+j*.075,.88,.14),(.05,.12,.035),WOOD)
            elif kind=='badge':m.box((-.10,1.11,.155),(.105,.11,.015),IVORY,2)
    elif kind in('glasses','goggles'):
        for s in(-1,1):
            m.ring3((s*.057,1.545,.18),.035 if kind=='goggles' else .030,.006,FRAME,axis='z',segments=10)
            rod(m,(s*.09,1.545,.175),(s*.17,1.55,.015),.006,FRAME)
        rod(m,(-.025,1.545,.18),(.025,1.545,.18),.005)
    elif kind=='stethoscope':
        m.line([(-.055,1.36,.04),(-.12,1.22,.15),(-.075,1.12,.16),(0,1.09,.16),(.075,1.12,.16),(.12,1.22,.15),(.055,1.36,.04)],.009,FRAME,1,7)
        m.cyl((0,1.075,.15),(0,1.075,.18),.035,DARK,1,10)
    elif kind in('lifevest','vestpockets'):
        for s in(-1,1):
            m.box((s*.115,1.13,.15),(.14,.30,.07),m.paint)
            for yy in(1.20,1.04):m.box((s*.115,yy,.19),(.12,.028,.018),IVORY)
        if kind=='lifevest':m.box((0,1.29,-.135),(.34,.10,.065),m.paint)
    elif kind=='ropeback':
        backpack(m,'fieldpack')
        for j in range(3):m.ring3((0,1.13,-.29-j*.009),.13,.010,WOOD,axis='z',segments=16)
    elif kind in('bowtie','scarf'):
        if kind=='bowtie':
            for s in(-1,1):m.box((s*.045,1.295,.13),(.08,.05,.024),FRAME)
        else:
            for s in(-1,1):m.box((s*.065,1.25,.14),(.065,.22,.025),m.paint)
    elif kind=='mask':
        m.box((0,1.465,.175),(.16,.085,.035),IVORY)
        for s in(-1,1):rod(m,(s*.075,1.47,.17),(s*.17,1.50,.01),.004,IVORY,0)
    m.feature(kind+' 착용 소품')

def prop(m,kind,hands,pose='single'):
    L,R=map(vec,hands);p=(L+R)/2 if pose in('both','tray','camera','flute') else R
    if kind=='none':return
    if kind in('board','plans','inventory','notes','script','score','tickets','flightfolder','chart','map','schedule','book','laptop','controller','lightcontroller'):
        if kind in('book','script','score','flightfolder'):book(m,p+[0,.035,.02],.31,.27)
        elif kind=='laptop':
            m.box(p-[0,.04,.0],(.36,.025,.24),FRAME)
            m.box(p+[0,.09,-.10],(.36,.25,.025),DARK)
            m.box(p+[0,.09,-.082],(.31,.20,.012),GLASS,2)
        else:
            board(m,p+[0,.035,.025],.34,.27,IVORY,'map' if kind in('map','chart','plans') else 'schedule' if kind=='schedule' else 'notes')
            if kind in('controller','lightcontroller'):
                for j in range(3+m.v):cylinder_y(m,p+[-.12+j*.24/(2+m.v),-.02,.065],.016,.015,m.paint)
        if kind in('plans','flightfolder','chart'):m.feature('넓은 정보 도판')
    elif kind in('tray','breadtray','fruittray','fishtray','seedtray','testrack','servingtray'):
        tray(m,p,'bread' if kind=='breadtray' else 'fruit' if kind=='fruittray' else 'fish' if kind=='fishtray' else 'seed' if kind=='seedtray' else 'sample' if kind=='testrack' else 'food')
    elif kind in('bag','carebag','firstaid','cablebag','toolcase','archive','samples','groceries','suitcase','cabinbag'):
        if kind in('suitcase','cabinbag'):
            c=R-[0,.31,0];m.box(c,(.28,.36,.19),m.paint)
            for s in(-1,1):rod(m,c+[s*.07,.16,0],R+[s*.07,0,0],.010)
            rod(m,R+[-.07,0,0],R+[.07,0,0],.012,DARK)
            for s in(-1,1):m.ell(c+[s*.10,-.19,0],(.035,.035,.04),DARK,1,rings=3,sides=7)
        elif kind=='archive':
            m.box(p-[0,.02,0],(.34,.25,.23),WOOD)
            m.box(p+[0,.115,0],(.36,.035,.25),IVORY)
        else:
            bag(m,R)
            if kind in('firstaid','carebag'):
                q=R-[0,.30,-.09];m.box(q,(.05,.14,.018),'89B5AE');m.box(q,(.14,.05,.020),'89B5AE')
            elif kind=='groceries':
                for j in range(2+m.v):m.ell(R+[-.08+j*.08,-.17,.01],(.038,.07,.04),SHIRTS[j],rings=3,sides=7)
            elif kind=='samples':
                for j in range(2+m.v):cylinder_y(m,R+[-.08+j*.07,-.16,0],.022,.13,GLASS)
    elif kind in('fruitbasket','feedbucket','feedbasket','yarn'):
        if kind=='feedbucket':
            c=R-[0,.28,0];vessel(m,c,.12,.23,FRAME,False)
            m.line([c+[-.11,.10,0],R,c+[.11,.10,0]],.012,FRAME,1,7)
        else:basket(m,R,'fruit' if kind=='fruitbasket' else 'yarn' if kind=='yarn' else 'feed')
    elif kind=='flowers':flower(m,R)
    elif kind=='helmetcarry':
        m.ell(R+[0,-.105,0],(.15,.11,.14),m.paint,rings=4,sides=10)
        m.line([R+[-.12,-.12,0],R,R+[.12,-.12,0]],.012,FRAME,1,7)
    elif kind=='pitcher':vessel(m,R+[.10,-.025,0],.075,.19,FRAME)
    elif kind in('waterbottle','vial'):
        cylinder_y(m,R,.047,.20,GLASS);cylinder_y(m,R+[0,.12,0],.030,.04,m.paint)
    elif kind=='pan':
        rod(m,R-[.08,0,0],R+[.15,0,0],.017,DARK)
        vessel(m,R+[.24,0,0],.115,.055,FRAME,False)
    elif kind=='palette':
        m.ell(L+[0,0,.03],(.14,.025,.10),WOOD,rings=3,sides=10)
        for j in range(4):m.ell(L+[-.08+j*.055,.025,.04],(.018,.009,.018),SHIRTS[j],2,rings=3,sides=6)
        simple_tool(m,R,'brush')
    elif kind=='babycarrier':
        m.box((0,1.08,.23),(.26,.30,.17),m.paint)
        m.ell((0,1.30,.25),(.09,.105,.083),m.skin,rings=5,sides=10)
        for s in(-1,1):m.line([(s*.10,1.18,.27),(s*.14,1.30,.13),(s*.16,1.34,-.02)],.020,IVORY,0,7)
        for s in(-1,1):m.ell((s*.029,1.306,.331),(.010,.012,.005),DARK,2,rings=3,sides=6)
    elif kind=='leash':
        m.ring3(R+[0,.02,0],.048,.008,FRAME,axis='z',segments=12)
        end=R+[.08,-.66,.30];m.line([R,R+[.10,-.23,.10],end],.008,FRAME,1,7)
        m.ring3(end,.023,.006,FRAME,axis='z',segments=10)
        m.anchor('leash-clip',end.tolist(),kind='accessory-attachment')
    elif kind=='radio':
        m.box(R+[0,.035,0],(.09,.18,.065),FRAME)
        rod(m,R+[.025,.12,0],R+[.025,.28,0],.007,DARK)
        m.box(R+[0,.07,.038],(.065,.045,.012),GLASS,2)
    elif kind=='dentalmirror':
        rod(m,R-[0,.07,0],R+[0,.20,0],.009,FRAME)
        q=R+[0,.22,0];m.cyl(q-[0,0,.009],q+[0,0,.009],.045,FRAME,1,12)
        m.cyl(q+[0,0,.010],q+[0,0,.014],.036,GLASS,2,12)
    elif kind=='hook':m.line([R-[0,.12,0],R+[0,.20,0],R+[.05,.25,0],R+[.09,.20,0]],.017,FRAME,1,7)
    elif kind=='weldtorch':
        rod(m,R-[0,.08,0],R+[0,.15,0],.025,DARK)
        rod(m,R+[0,.15,0],R+[.12,.17,0],.015,FRAME)
        m.line([R-[0,.08,0],R+[.08,-.22,-.07],(.20,.91,.14)],.009,DARK,1,7)
    elif kind=='boommic':
        q=R+[.13,.35,.12];rod(m,R-[.06,.15,.04],q,.014,FRAME)
        m.ell(q,(.10,.035,.035),DARK,1,rings=4,sides=8)
    elif kind=='surveypole':
        rod(m,R-[0,.71,0],R+[0,.59,0],.020,FRAME)
        for j in range(5):cylinder_y(m,R+[0,-.60+j*.24,0],.023,.10,IVORY if j%2 else m.paint)
    elif kind in('sign','stop'):
        rod(m,R-[0,.10,0],R+[0,.25,0],.014,WOOD,0)
        c=R+[0,.27,0];m.cyl(c-[0,0,.015],c+[0,0,.015],.14,m.paint,0,8)
        m.box(c+[0,0,.019],(.17,.035,.012),IVORY)
    elif kind=='rope':
        for j in range(3+m.v):m.ring3(R+[0,-.10,-.012+j*.01],.14,.012,WOOD,axis='z',segments=16)
    elif kind in('rescuering','firehose'):
        c=R+[0,-.13,0]
        m.ring3(c,.18,.035,m.paint if kind=='rescuering' else IVORY,axis='z',segments=18)
        if kind=='firehose':rod(m,c+[.18,0,0],c+[.24,-.08,0],.025,FRAME)
    elif kind in('detector','scanner','weather','testkit','caliper'):
        m.box(R+[0,.035,0],(.11,.15,.07),FRAME)
        m.box(R+[0,.055,.042],(.075,.065,.014),GLASS,2)
        if kind=='weather':
            q=R+[0,.27,0];rod(m,R+[0,.10,0],q,.010)
            for j in range(3):
                a=j*TAU/3;e=q+[.08*math.cos(a),0,.08*math.sin(a)];rod(m,q,e,.006);m.ell(e,(.027,.025,.027),IVORY,rings=3,sides=6)
        elif kind=='caliper':
            rod(m,R+[0,.12,0],R+[.15,.12,0],.011)
            for x in(0,.15):rod(m,R+[x,.12,0],R+[x,.22,0],.011)
        elif kind=='scanner':m.box(R+[0,.13,.03],(.13,.07,.14),DARK)
        elif kind=='testkit':
            for j in range(2+m.v):cylinder_y(m,R+[.08+j*.04,-.02,0],.017,.12,GLASS)
    elif kind in('comb','cloth','towel','band','scarf'):
        if kind=='comb':
            m.box(R+[0,.13,0],(.13,.025,.025),FRAME)
            for j in range(7):m.box(R+[-.054+j*.018,.17,0],(.008,.08,.018),FRAME)
        elif kind in('cloth','towel'):m.box(R+[0,-.10,0],(.21,.27,.045),IVORY if kind=='towel' else m.paint)
        elif kind=='band':m.line([L,R,R+[0,-.18,.02],L+[0,-.18,.02],L],.015,m.paint,0,7)
        else:m.line([R,R+[.15,-.14,.04],R+[.05,-.30,.09],R+[.18,-.43,.04]],.026,m.paint,0,8)
    elif kind in('clay','woodcraft','parcel','animalcarrier'):
        if kind=='clay':m.ell(p,(.14,.17,.12),WOOD,rings=5,sides=10)
        else:
            m.box(p,(.32,.24,.23),WOOD if kind!='animalcarrier' else m.paint)
            if kind=='parcel':m.box(p+[0,0,.122],(.05,.24,.014),IVORY)
            elif kind=='woodcraft':m.ell(p+[0,.18,0],(.065,.11,.065),WOOD,rings=4,sides=8)
            else:
                for j in range(4):m.box(p+[-.11+j*.075,0,.124],(.025,.14,.012),FRAME)
    elif kind=='camera' or kind=='videocamera':
        m.box(p,(.30,.19,.14 if kind=='camera' else .23),DARK)
        m.cyl(p+[.055,0,.07],p+[.055,0,.23],.073,FRAME,1,12)
        m.cyl(p+[.055,0,.23],p+[.055,0,.245],.053,GLASS,2,12)
        if kind=='videocamera':rod(m,p+[-.11,.13,-.06],p+[.11,.13,-.06],.014);m.box(p+[0,.15,-.02],(.16,.04,.16),FRAME)
        elif m.v:m.box(p+[-.07,.04,-.10],(.07,.05,.10),DARK)
    elif kind=='violin':
        c=L+[0,-.07,.025];m.ell(c,(.09,.14,.04),WOOD,rings=5,sides=10)
        rod(m,c+[0,.09,0],c+[0,.34,0],.022,DARK)
        for x in(-.016,0,.016):rod(m,c+[x,-.10,.045],c+[x,.29,.045],.003,FRAME)
        rod(m,R-[.05,.07,0],L+[0,.12,.085],.008,WOOD,0)
    elif kind=='flute':
        q=(L+R)/2;rod(m,(-.26,q[1],q[2]),(.48,q[1],q[2]),.018,FRAME)
        for j in range(6):m.ell((-.11+j*.075,q[1]+.017,q[2]+.005),(.012,.009,.012),IVORY,2,rings=3,sides=6)
    elif kind=='drum':
        c=vec((0,1.00,.34));m.cyl(c-[0,0,.04],c+[0,0,.15],.17,m.paint,0,14)
        m.cyl(c+[0,0,.15],c+[0,0,.17],.16,IVORY,0,14)
        for h in(L,R):rod(m,h,h+[.025,-.09,.15],.008,WOOD,0)
        for s in(-1,1):rod(m,(s*.13,1.30,.12),(s*.13,1.10,.35),.012,FRAME)
    elif kind in('football','basketball','glove'):
        if kind=='glove':
            m.ell(L+[0,.015,0],(.10,.13,.067),WOOD,rings=4,sides=9)
            simple_tool(m,R,'bat')
        else:
            c=R+[0,-.07,.02];m.ell(c,(.13,.13,.13),IVORY if kind=='football' else WOOD,rings=5,sides=12)
            for ax in('x','y','z'):m.ring3(c,.128,.005,DARK,axis=ax,segments=16)
    elif kind=='jeweler':simple_tool(m,R,'pliers');simple_tool(m,L,'magnifier')
    elif kind=='knitting':
        basket(m,L,'yarn');rod(m,R-[.07,.07,0],R+[.12,.13,0],.006,FRAME)
    elif kind=='whistle':
        m.line([(-.07,1.33,.12),(0,1.14,.16),(.07,1.33,.12)],.005,FRAME,1,5)
        m.box((0,1.135,.18),(.055,.035,.035),FRAME)
        simple_tool(m,R,'baton')
    elif kind=='pencil':rod(m,R-[0,.05,0],R+[0,.19,0],.008,WOOD,0)
    else:simple_tool(m,R,kind)
    m.feature(kind+' 역할 소품')
