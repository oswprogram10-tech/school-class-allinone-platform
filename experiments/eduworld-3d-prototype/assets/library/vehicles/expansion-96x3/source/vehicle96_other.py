"""Rail, water, air and accessibility transport: types 067--090."""
from vehicle96_parts import *

def rail_vehicles(m,k):
    v=m.v;w=1.35;l=(5.2 if k not in(2,3,4) else 4.3)+v*.22
    if k!=5:
        for zz in(-l*.32,l*.32):
            for a in(-.22,.22):
                for s in(-1,1):wheel(m,s*w*.43,zz+a,.22)
            m.box((0,.34,zz),(w*.85,.22,.77),FRAME)
    else:
        # Underbody guide-wheel opening; no solid block across the rail beam.
        for zz in(-l*.3,l*.3):
            for s in(-1,1):
                m.box((s*.42,.28,zz),(.18,.48,.65),FRAME)
                wheel(m,s*.42,zz,.14,.25)
        m.ref('guideway-contact',(0,.16,0),'guideway-reference')
    m.box((0,.49,0),(w,.15,l),FRAME)
    if k==2:
        m.box((0,.99,-.3),(.80,.90,l*.80),m.body)
        cab(m,1.22,l*.27,.92,.55,1.25)
        for j in range(4+v):
            for s in(-1,1):m.box((s*.416,1.05,-l*.34+j*l*.53/(3+v)),(.03,.55,.12),DARK)
        deck_rail(m,(0,.57,0),w*.95,l*.90,.30)
    elif k==3:
        if v==0:crate(m,(0,.60,0),w,1.15,l*.96)
        elif v==1:
            # Hopper has a narrowing lower vessel and a flat supported upper box.
            side_prism(m,[(.57,-l*.40),(1.17,-l*.48),(1.84,-l*.48),(1.84,l*.48),(1.17,l*.48),(.57,l*.40)],w,m.body)
            m.box((0,1.86,0),(w+.02,.05,l*.97),IVORY)
        else:
            m.cyl((0,1.17,-l*.43),(0,1.17,l*.43),.63,m.body,0,18)
            for zz in(-l*.30,l*.30):m.box((0,.71,zz),(.92,.30,.15),FRAME)
            ladder(m,(.65,.48,-l*.34),(.65,1.73,-l*.34),.25,7)
    else:
        h=1.82 if k!=4 else 1.65
        if k==1:
            side_prism(m,[(.56,-l/2),(h,-l/2),(h,l*.27),(.95,l*.48),(.56,l/2)],w,m.body)
            m.ell((0,.95,l*.38),(w*.48,.40,l*.16),m.body,rings=5,sides=14)
            panel_windows(m,w,np.linspace(-l*.37,l*.20,6+v),1.36,.36,.34)
            m.box((0,1.47,l*.28),(w*.76,.27,.025),GLASS,2)
        else:
            m.box((0,(h+.56)/2,0),(w,h-.56,l),m.body)
            panel_windows(m,w,np.linspace(-l*.38,l*.38,6+v),1.27,.45,.35)
            m.box((0,1.29,l/2+.015),(w*.84,.50,.025),GLASS,2)
        m.box((0,h+.035,-.10),(w+.02,.07,l*.86),IVORY)
        for j in range(2+v):
            zz=-l*.20+j*l*.4/(1+v)
            for s in(-1,1):m.box((s*(w/2+.018),.95,zz),(.025,.77,.36),DARK)
        if k in(0,4):
            a=(0,h+.07,-.65);b=(0,h+.60,-.40);c=(0,h+.07,-.15)
            for s in(-1,1):rod(m,vec(a)+[s*.18,0,0],vec(b)+[s*.18,0,0],.017);rod(m,vec(b)+[s*.18,0,0],vec(c)+[s*.18,0,0],.017)
            rod(m,(-.30,h+.60,-.40),(.30,h+.60,-.40),.025)
        else:
            for j in range(v+1):m.box((0,h+.12,-.9+j*.55),(.77,.17,.38),FRAME)
    for s in(-1,1):rod(m,(0,.49,s*l/2),(0,.49,s*(l/2+.21)),.05,DARK)
    m.ref('rail-center',(0,.05,0),'rail-reference');m.feature(['전동차·팬터그래프','유선형 선두부','기관실·옆 통로','화물 전용 차체','낮은 차체·가선 집전부','하부 가이드웨이 개구부'][k]);m.feature(f'차량 모듈·문 구성 {v+1}')

def open_hull(m,w,l,h):
    sections=[(-l/2,w*.32),(-l*.34,w*.47),(l*.20,w*.5),(l*.42,w*.28),(l*.5,.035)]
    outer=[];inner=[]
    for z,r in sections:
        outer.append([(-r,h,z),(-r*.72,.15,z),(0,0,z),(r*.72,.15,z),(r,h,z)])
        rr=max(.012,r-.045);inner.append([(-rr,h,z),(-rr*.65,.28,z),(0,.18,z),(rr*.65,.28,z),(rr,h,z)])
    for i in range(len(outer)-1):
        for j in range(4):
            m.face([outer[i][j],outer[i+1][j],outer[i+1][j+1],outer[i][j+1]],m.body,0,(0,h*.5,0))
            qs=[inner[i][j],inner[i][j+1],inner[i+1][j+1],inner[i+1][j]];mx=float(np.mean(qs,axis=0)[0])
            m.face(qs,IVORY,0,(mx*4,-h,0))
        for j in(0,4):m.face([outer[i][j],outer[i+1][j],inner[i+1][j],inner[i][j]],IVORY,0,(0,-h,0))
    for i in(0,len(outer)-1):
        for j in range(4):m.face([outer[i][j],inner[i][j],inner[i][j+1],outer[i][j+1]],m.body,0,(0,h*.4,0))
    m.ref('waterline',(0,.24,0),'water-surface');m.feature('내부를 비운 이중 선체')
    return h

def boats(m,k):
    v=m.v;l=[2.4,3.25,2.8,5.6,3.7,3.1][k]+v*.15;w=[1.0,1.12,1.15,1.85,1.40,1.24][k];h=.54
    if k==3:hull(m,w,l,h)
    else:open_hull(m,w,l,h)
    if k==0:
        for j in range(2+v):m.box((0,.42,-.55+j*1.1/(1+v)),(w*.75,.07,.22),WOOD)
        for s in(-1,1):rod(m,(s*.3,.59,-.08),(s*1.13,.20,.35),.02,WOOD);m.box((s*1.13,.20,.42),(.14,.035,.42),WOOD)
    elif k==1:
        rod(m,(0,.24,-.30),(0,3.1+v*.18,-.30),.028,FRAME)
        side_prism(m,[(.77,-.27),(2.99+v*.18,-.27),(.77,1.04)],.026,IVORY)
        side_prism(m,[(.81,-.34),(2.60+v*.18,-.34),(.81,-1.20)],.025,m.body)
        rod(m,(0,.77,-.30),(0,.77,1.08),.023)
        for s in(-1,1):rod(m,(0,2.85,-.30),(s*w*.41,.55,-.80),.008,FRAME)
        for j in range(v+1):m.box((0,.43,-.60+j*.45),(w*.68,.07,.18),WOOD)
    elif k==2:
        m.box((0,.69,.40),(.65,.40,.44),m.body);m.box((0,.97,.45),(.74,.26,.035),GLASS,2)
        for s in(-1,1):m.box((s*.23,.46,-.28),(.34,.16,.45),IVORY);m.box((s*.23,.68,-.47),(.34,.43,.08),IVORY)
        m.box((0,.42,-l/2-.10),(.28,.56,.25),FRAME);rod(m,(0,.25,-l/2),(0,.25,-l/2-.24),.025)
        for j in range(v+1):rod(m,(-.40,.66,-.75+j*.18),(.40,.66,-.75+j*.18),.018)
    elif k==3:
        for j in range(1+v%2):
            yy=.55+j*.63;m.box((0,yy+.30,-.20),(w*.86,.60,l*.68),m.body)
            panel_windows(m,w*.86,np.linspace(-l*.30,l*.22,6+v),yy+.34,.30,.35)
            m.box((0,yy+.63,-.20),(w*.92,.07,l*.74),IVORY)
        cabinTop=1.18+(v%2)*.63;deck_rail(m,(0,cabinTop+.03,-.20),w*.89,l*.70,.26)
        m.box((0,cabinTop+.34,-.62),(.40,.52,.42),FRAME)
        for j in range(1+v):m.box((w*.40,.71,-1.0+j*.65),(.13,.17,.43),IVORY)
    elif k==4:
        m.box((0,.89,.48),(.85,.70,.85),m.body);panel_windows(m,.85,[.23,.65],1.03,.31,.28)
        m.box((0,1.27,.48),(.99,.065,.98),IVORY)
        rod(m,(0,.53,-.68),(0,1.99,-.68),.035)
        rod(m,(-.60,1.70,-.68),(.60,1.70,-.68),.025)
        for j in range(1+v):m.cyl((-.34,.74,-1.1+j*.27),(.34,.74,-1.1+j*.27),.17,FRAME,1,12)
        for s in(-1,1):rod(m,(0,1.95,-.68),(s*.52,.56,-1.18),.012)
    else:
        for s in(-1,1):m.ell((s*w*.43,.48,-.12),(.15,.19,l*.43),m.body,rings=4,sides=12)
        m.box((0,.73,.25),(.53,.47,.46),IVORY);m.box((0,1.08,.35),(.58,.30,.035),GLASS,2)
        for j in range(1+v):m.box((0,.50,-.55+j*.30),(.58,.15,.23),FRAME)
        rod(m,(0,.32,-l/2),(0,.70,-l/2-.12),.055)
        for s in(-1,1):rod(m,(s*w*.40,.62,-.90),(s*w*.40,.62,.60),.018)
    m.ref('boarding',(w*.53,.24,-.20),'boarding-reference');m.feature(['열린 좌석·양쪽 노','돛대·두 삼각 돛','조종대·선외기','다층 여객실·갑판 난간','작업 갑판·어구 윈치','측면 부력 튜브·구조 좌석'][k]);m.feature(f'좌석·갑판 구성 {v+1}')

def tailfin(m,p,h=.62,d=.65):
    x,y,z=p;part=Vehicle(m.v);side_prism(part,[(0,-d/2),(h,-d*.40),(h*.70,d*.10),(0,d/2)],.045,m.body);m.merge(part,p)

def landing(m,w=.72,zs=(-.60,.60),body_y=.72,r=.12):
    for zz in zs:
        for s in(-1,1):
            rod(m,(s*w*.25,body_y,zz),(s*w/2,r,zz),.025)
            wheel(m,s*w/2,zz,r)

def aircraft(m,k):
    v=m.v
    if k in(0,1,4):
        jet=k==1;glider=k==4;l=(6.4 if jet else 3.35 if glider else 3.0)+v*.16;yy=1.03 if jet else .76;rad=.43 if jet else .25
        m.ell((0,yy,0),(rad,rad,l/2),m.body,rings=7,sides=16)
        m.ell((0,yy+rad*.55,l*.18),(rad*.86,rad*.70,l*.15),GLASS,2,rings=5,sides=12)
        span=(7.4 if jet else 6.2 if glider else 3.8)+v*.22
        wing(m,(0,yy,0),span=span,chord=1.05 if jet else .44 if glider else .68,sweep=.80 if jet else .10)
        tailY=yy+.08+(.38 if glider and v==1 else 0)
        wing(m,(0,tailY,-l*.38),span=2.45 if jet else 1.45,chord=.58 if jet else .38,sweep=.18)
        tailfin(m,(0,yy,-l*.40),1.25 if jet else .64,.92 if jet else .57)
        if (jet and v==1) or (glider and v==2):
            for s in(-1,1):m.box((s*(span/2-.035),yy+.15,-.80 if jet else -.10),(.045,.34,.31 if jet else .19),m.body)
            m.feature('들린 주익 끝판')
        if glider and v==1:m.feature('높은 T자 꼬리날개')
        landing(m,1.35 if jet else .74,(-l*.23,l*.27),yy-.03,.18 if jet else .12)
        if jet:
            count=2 if v<2 else 4
            for j in range(count):
                xx=(-1 if j%2==0 else 1)*(1.30+(j//2)*.75)
                rod(m,(xx,yy,-.16),(xx,yy-.20,-.16),.065)
                m.cyl((xx,yy-.20,-.47),(xx,yy-.20,.35),.22,FRAME,1,16)
                m.cyl((xx,yy-.20,.34),(xx,yy-.20,.38),.17,DARK,1,16)
            for j in range(8+v):
                zz=-l*.29+j*l*.50/(7+v)
                for s in(-1,1):m.ell((s*rad*.96,yy+.10,zz),(.025,.06,.055),GLASS,2,rings=3,sides=6)
        elif not glider:propeller(m,(0,yy,l/2+.02),.47+v*.035,'z',2+v)
        else:
            for j in range(v+1):m.box((0,yy+.26,-.12+j*.12),(.055,.025,.04),IVORY)
    elif k==2:
        m.ell((0,.85,0),(.50,.46,1.10),m.body,rings=6,sides=14)
        m.ell((0,.96,.62),(.44,.34,.42),GLASS,2,rings=5,sides=12)
        boom(m,[(0,.90,-.60),(0,1.05,-2.05-v*.10)],.13,m.body)
        tailfin(m,(0,1.02,-2.0-v*.10),.48,.40)
        rod(m,(0,1.2,-.05),(0,1.74,-.05),.045)
        propeller(m,(0,1.74,-.05),1.65+v*.15,'y',2+v)
        endz=-2.03-v*.10
        for j in range(3):
            a=j*TAU/3;rod(m,(.10,1.18,endz),(.10,1.18+.26*math.cos(a),endz+.26*math.sin(a)),.025,DARK)
        for s in(-1,1):
            m.line([(s*.53,.12,-.85),(s*.53,.07,.82),(s*.53,.21,1.02)],.028,FRAME,1,8)
            for zz in(-.45,.50):rod(m,(s*.53,.10,zz),(s*.30,.62,zz),.03)
    elif k==3:
        n=12+v*2;center=vec((0,2.42,0));radii=vec((1.02+v*.06,1.32,1.02+v*.06));rings=[]
        for phi in np.linspace(-math.pi/2,math.pi/2,10):rings.append([center+radii*vec((math.cos(phi)*math.cos(a),math.sin(phi),math.cos(phi)*math.sin(a))) for a in np.linspace(0,TAU,n,endpoint=False)])
        for i in range(9):
            for j in range(n):m.face([rings[i][j],rings[i][(j+1)%n],rings[i+1][(j+1)%n],rings[i+1][j]],m.body if j%3 else IVORY,0,center)
        crate(m,(0,0,0),.70,.55,.66)
        for s in(-1,1):
            for zz in(-.27,.27):rod(m,(s*.29,.52,zz),(s*.33,1.30,zz),.016)
        m.cyl((0,.57,0),(0,.73,0),.11,FRAME,1,12)
        m.ref('basket-floor',(0,.055,0),'passenger-reference')
    else:
        m.box((0,.42,0),(.44,.18,.52),m.body)
        for xx,zz in[(-.64,-.64),(-.64,.64),(.64,-.64),(.64,.64)]:
            beam(m,(0,.42,0),(xx,.42,zz),.055,m.body);rod(m,(xx,.42,zz),(xx,.54,zz),.035)
            propeller(m,(xx,.55,zz),.31,'y',2+v)
            if v:
                m.ring3((xx,.55,zz),.34,.015,FRAME,segments=18)
                rod(m,(xx,.43,zz),(xx+.24,.55,zz),.012)
        for s in(-1,1):
            for zz in(-.24,.24):rod(m,(s*.14,.38,zz),(s*.25,.035,zz),.018)
            rod(m,(s*.25,.035,-.31),(s*.25,.035,.31),.018)
        m.ell((0,.23,.25),(.11,.10,.12),FRAME,1,rings=4,sides=10)
        rod(m,(0,.33,.20),(0,.23,.25),.022)
        if v==2:crate(m,(0,.055,-.05),.27,.16,.26)
    m.ref('flight-origin',(0,1.0,0),'flight-reference');m.feature(['프로펠러·착륙 장치','후퇴익·제트 엔진','주 회전익·꼬리 회전익','색면 기낭·바구니','긴 주익·가는 동체','네 모터 암·회전익'][k]);m.feature(f'익면·운반부 설계 {v+1}')

def accessibility(m,k):
    v=m.v
    if k in(0,1):
        if k==0:
            for s in(-1,1):cycle_wheel(m,-.16,.29,s*.32);wheel(m,s*.24,.30,.09)
        else:
            running(m,.62,.75,.14,[-.26,.25]);m.box((0,.29,-.03),(.48,.25,.55),m.body)
        backHeight=[.50,.60,.36][v]
        m.box((0,.46,0),(.49+v*.025,.10,.51),m.body)
        m.box((0,.46+backHeight/2,-.24),(.49+v*.025,backHeight,.065),m.body)
        for s in(-1,1):
            rod(m,(s*.23,.43,-.24),(s*.23,.95,-.24),.018)
            rod(m,(s*.23,.93,-.24),(s*.23,.95,-.40),.018,DARK)
            rod(m,(s*.22,.43,.18),(s*.22,.65,.18),.017);rod(m,(s*.22,.65,-.15),(s*.22,.65,.22),.023)
            rod(m,(s*.20,.42,.20),(s*.20,.18,.40),.018);m.box((s*.15,.18,.42),(.24,.035,.22),FRAME)
        if k==1:
            rod(m,(.24,.64,.08),(.34,.64,.12),.018);m.box((.34,.68,.12),(.10,.04,.14),FRAME)
        if v==1:
            for s in(-1,1):rod(m,(s*.10,1.0,-.24),(s*.10,1.16,-.24),.014)
            m.box((0,1.15,-.24),(.29,.16,.08),m.body)
        elif v==2:
            for s in(-1,1):
                rod(m,(s*.19,.35,-.22),(s*.19,.06,-.48),.015)
                wheel(m,s*.19,-.48,.06)
            if k==1:
                crate(m,(0,.47,-.45),.33,.20,.25)
                for s in(-1,1):rod(m,(s*.16,.47,-.45),(s*.16,.50,-.24),.016)
        for j in range(v+1):rod(m,(-.23,.58+j*.10,-.24),(.23,.58+j*.10,-.24),.012,IVORY)
        m.ref('seat',(0,.515,0),'seat')
    elif k==2:
        running(m,.69,1.12,.16);m.box((0,.28,0),(.63,.14,.96),m.body)
        m.box((0,.49,-.22),(.48,.25,.40),m.body);m.box((0,.66,-.27),(.48,.09,.42),DARK)
        m.box((0,.85,-.45),(.48,.40,.07),DARK)
        rod(m,(0,.31,.38),(0,.90,.43),.04);rod(m,(-.24,.90,.43),(.24,.90,.43),.023,DARK)
        for j in range(1+v):m.box((-.18+j*.16,.40,.41),(.12,.12,.10),IVORY)
        if v==1:
            crate(m,(0,.64,.50),.33,.20,.25)
            rod(m,(0,.55,.40),(0,.64,.50),.022)
        elif v==2:
            for s in(-1,1):
                for zz in(-.39,.35):rod(m,(s*.28,.32,zz),(s*.28,1.30,zz),.014)
            m.box((0,1.32,0),(.65,.04,.90),m.body)
        m.ref('seat',(0,.712,-.23),'seat')
    elif k==3:
        running(m,.65 if v!=2 else .80,1.0,.12,[-.36,.36])
        if v==1:crate(m,(0,.43,0),.53,.28,.79)
        else:
            m.box((0,.48,0),(.48 if v==0 else .71,.13,.55),m.body)
            m.box((0,.68,-.24),(.48 if v==0 else .71,.43,.065),m.body)
            if v==2:rod(m,(0,.55,-.20),(0,.68,.18),.018,FRAME)
        for s in(-1,1):
            beam(m,(s*.26,.22,-.36),(s*.26,.73,.17),.025)
            beam(m,(s*.26,.22,.36),(s*.26,.78,-.23),.025)
            rod(m,(s*.26,.66,-.23),(s*.26,.99,-.60),.02)
        rod(m,(-.26,.99,-.60),(.26,.99,-.60),.023,DARK)
        # Faceted canopy spans supported side hoops.
        half=.29 if v!=2 else .40
        poly=[(-half,.76),(-half,.94),(0,1.05),(half,.94),(half,.76)]
        for j in range(4):
            x0,y0=poly[j];x1,y1=poly[j+1]
            m.face([(x0,y0,-.25),(x1,y1,-.25),(x1,y1,.10+v*.045),(x0,y0,.10+v*.045)],IVORY,0,(0,.4,0))
        m.ref('child-seat',(0,.55,0),'seat')
    elif k==4:
        running(m,.79,1.37+v*.08,.17);crate(m,(0,.37,0),.79,.36,1.30+v*.08)
        for zz in(-.39,.39):m.box((0,.43,zz),(.65,.10,.30),IVORY)
        rod(m,(0,.32,.67),(0,.88,1.05),.025);rod(m,(-.20,.88,1.05),(.20,.88,1.05),.025,DARK)
        if v:
            for s in(-1,1):
                for zz in(-.55,.55):rod(m,(s*.34,.68,zz),(s*.34,1.20,zz),.017)
            m.box((0,1.22,0),(.86,.055,1.33),m.body)
    else:
        w=.69;d=1.8
        for s in(-1,1):
            for zz in(-.66,.66):wheel(m,s*.29,zz,.09)
            beam(m,(s*.29,.15,-.65),(s*.29,.58,.65),.035)
            beam(m,(s*.29,.15,.65),(s*.29,.58,-.65),.035)
        m.box((0,.61,0),(w,.10,d),FRAME);m.box((0,.70,0),(w-.04,.10,d-.04),IVORY)
        for s in(-1,1):
            for j in range(4+v):rod(m,(s*.32,.63,-.60+j*1.20/(3+v)),(s*.32,.92,-.60+j*1.20/(3+v)),.012)
            rod(m,(s*.32,.92,-.65),(s*.32,.92,.65),.015)
        m.box((0,.79,-.59),(.46,.08,.30),m.body)
        m.ref('patient-surface',(0,.755,0),'lie-down')
    m.feature(['열린 대형 수동 바퀴','배터리·조이스틱','사륜 보조 차체','접힌 프레임·유모차 차양','어린이 탑승함·견인 핸들','접이 다리·환자 난간'][k]);m.feature(f'좌석·보조 구조 {v+1}')

OTHER_HANDLERS=[rail_vehicles,boats,aircraft,accessibility]
