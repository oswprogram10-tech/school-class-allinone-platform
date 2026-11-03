"""Vehicle types 001--036: pedal cycles, motorcycles, cars, buses, vans and trucks."""
from vehicle96_parts import *

def cycles(m,k):
    v=m.v;r=.19 if k==2 else .27;rear=-.88 if k==1 else -.48 if k==2 else -.65;front=.48 if k==2 else .65
    if k==5:
        for s in(-1,1):cycle_wheel(m,front,r,s*.37)
        rod(m,(-.37,r,front),(.37,r,front),.025)
    else:cycle_wheel(m,front,r)
    cycle_wheel(m,rear,r)
    seat=(0,.67 if k==2 else .84+v*.025,-.24);crank=(0,r+.02,-.12);head=(0,.70 if k==2 else .88,.36)
    for a,b in[(crank,seat),(seat,(0,r,rear)),(crank,(0,r,rear)),(crank,head),(seat,head)]:rod(m,a,b,.024,m.body)
    for s in(-1,1):rod(m,(s*.04,head[1],.36),(s*.04,r,front),.018)
    rod(m,seat,vec(seat)+[0,.13,0],.019);m.box(vec(seat)+[0,.15,0],(.20,.045,.26),DARK)
    rod(m,head,(0,head[1]+.15,.40),.022)
    if k==3:
        for s in(-1,1):m.line([(0,head[1]+.15,.4),(s*.23,head[1]+.15,.4),(s*.23,head[1]+.05,.57),(s*.20,head[1]-.02,.49)],.016,DARK,1,7)
    else:rod(m,(-.22,head[1]+.15,.40),(.22,head[1]+.15,.40),.019,DARK)
    disc_x(m,0,crank[1],crank[2],.075,.055,FRAME,12,1)
    for s in(-1,1):rod(m,(0,crank[1],crank[2]),(s*.13,crank[1],crank[2]),.015);m.box((s*.15,crank[1],crank[2]),(.08,.028,.12),DARK)
    rod(m,crank,(-.19,.015,-.30),.014)
    if k==0:crate(m,(0,.75,.63),.32,.22+v*.04,.28,closed=v==2);rod(m,head,(0,.76,.63),.02)
    elif k==1:
        rack(m,(0,.60,-.78),.40,.56)
        for j in range(1+v):crate(m,((j-v/2)*.13,.63,-.77),.36/(v+1),.24,.50,closed=v==1)
        for s in(-1,1):rod(m,(s*.16,.60,-.90),(0,r,rear),.016)
    elif k==2:
        for s in(-1,1):rod(m,(0,r,rear),(s*.24,.09,rear),.018);disc_x(m,s*.24,.09,rear,.09,.05,TIRE,12)
        m.box((0,head[1]+.15,.45),(.13,.10,.025),IVORY)
        if v==1:
            crate(m,(0,.52,.48),.23,.17,.22);rod(m,head,(0,.55,.48),.014)
        elif v==2:
            rack(m,(0,.46,rear),.23,.31,.05)
            for s in(-1,1):rod(m,(s*.09,.45,rear),(0,r,rear),.012)
    elif k==3:
        m.ell((0,.48,-.17),(.05,.14,.05),IVORY,2,rings=3,sides=8)
        if v:rod(m,(0,head[1]-.02,.35),(0,r+.11,.58),.032,m.body)
    elif k==4:
        for s in(-1,1):rod(m,(s*.05,.68,.42),(s*.05,r,.65),.031);rod(m,(s*.05,.68,.42),(s*.05,.46,.54),.019,IVORY)
        rod(m,(0,.54,-.11),(0,.72,.12),.04,IVORY)
        if v:rack(m,(0,.66,rear),.22,.35)
    else:
        crate(m,(0,.47,.58),.67,.32+v*.035,.60,closed=v==1)
        rod(m,(0,r,-.10),(0,r,.65),.025);rod(m,(0,.48,.35),(-.37,r,.65),.02);rod(m,(0,.48,.35),(.37,r,.65),.02)
    if k==3 and v==2:rod(m,(-.06,.42,-.08),(-.06,.68,.20),.018,IVORY)
    m.ref('rider-seat',vec(seat)+[0,.178,0],'seat',forward=[0,0,1]);m.feature(['앞 바구니','긴 후방 적재부','어린이 보조바퀴','드롭 핸들','서스펜션 포크','앞 화물함 삼륜'][k]);m.feature(f'프레임·운반부 구성 {v+1}')

def motorcycles(m,k):
    v=m.v;r=.13 if k==0 else .22;rear=-.58-v*.035;front=.58;w=.40
    if k!=5:cycle_wheel(m,rear,r,0,.10)
    if k==5:
        for s in(-1,1):wheel(m,s*.36,rear,.20)
        rod(m,(-.36,.20,rear),(.36,.20,rear),.025)
    else:cycle_wheel(m,front,r,0,.10)
    if k==5:cycle_wheel(m,front,r,0,.10)
    m.box((0,.27,0),(.28,.08,1.05),m.body)
    top=.93+v*.035
    for s in(-1,1):rod(m,(s*.04,.70,.39),(s*.04,r,front),.025)
    beam(m,(0,.28,.35),(0,top-.05,.36),.05,m.body);rod(m,(-.23,top,.36),(.23,top,.36),.021,DARK)
    if k:
        side_prism(m,[(.28,-.62),(.62,-.56),(.65,-.18),(.33,.17)],w,m.body)
        m.box((0,.70,-.28),(.42,.08,.50),DARK);m.box((0,.57,.29),(.36,.40,.12),m.body)
        m.ref('rider-seat',(0,.745,-.25),'seat',forward=[0,0,1])
    else:m.box((0,.321,-.12),(.25,.022,.72),DARK)
    lamp(m,(0,.72 if k else top-.1,.37),.16,.10)
    if k==2:crate(m,(0,.70,-.68),.46,.33+v*.035,.42,True);rod(m,(0,.50,-.60),(0,.72,-.78),.03)
    elif k==3:
        m.ell((0,.65,.07),(.22,.12,.30),m.body,rings=4,sides=10)
        for s in(-1,1):rod(m,(s*.14,.35,-.55),(s*.14,.55,.10),.026)
    elif k==4:
        m.box((0,.94,.38),(.39,.42,.035),GLASS,2)
        for s in(-1,1):m.box((s*.29,.57,-.43),(.22,.32,.46),m.body);rod(m,(s*.18,.54,-.44),(s*.29,.54,-.44),.025)
    elif k==5:
        crate(m,(0,.43,-.66),.72,.36,.67,closed=v==2)
        rod(m,(0,.28,-.36),(0,.43,-.70),.04)
    if k in(0,1,3):
        for j in range(v+1):m.box((0,.36+j*.05,.28),(.30,.026,.055),IVORY)
    beam(m,(0,.27,-.18),(-.20,.015,-.27),.02)
    m.feature(['발판·수직 조향대','안장형 전동 차체','후방 배달 상자','스텝스루 모터 프레임','윈드실드·사이드 케이스','후방 화물 삼륜'][k]);m.feature(f'차체 보강·수납 설계 {v+1}')

def cars(m,k):
    v=m.v;l=[2.25,2.65,2.8,2.75,2.9,2.55][k]+v*.11;w=1.04+v*.025;r=.25 if k!=3 else .29
    running(m,w,l,r);y=.58 if k!=3 else .68
    side_prism(m,[(.35,-l/2),(.63,-l/2),(.74,-l*.40),(.74,l*.38),(.59,l/2),(.35,l/2)],w,m.body)
    if k==3:m.box((0,.62,0),(w,.20,l*.90),m.body)
    if k!=5:
        z0=-l*(.36 if k in(0,2,4) else .23);z1=l*.26;hh=1.31 if k in(3,4) else 1.17
        sloped_cabin(m,w*.91,z0,z1,y+.12,hh+v*.025,m.body,3 if k in(2,4) else 2,.12 if k in(2,4) else .23,.24)
    else:
        # Open cabin: seat cushions and a supported windshield, no solid roof.
        m.box((0,.72,-.08),(w*.80,.09,.95),IVORY)
        for s in(-1,1):
            m.box((s*.25,.81,-.13),(.37,.15,.40),DARK);m.box((s*.25,.99,-.31),(.37,.38,.10),DARK)
            rod(m,(s*w*.43,.75,.35),(s*w*.40,1.14,.20),.025)
        m.face([(-w*.40,1.14,.20),(w*.40,1.14,.20),(w*.43,.78,.34),(-w*.43,.78,.34)],GLASS,2,(0,.9,0))
        for j in range(v+1):rod(m,(-w*.40,1.10,-.42-j*.06),(w*.40,1.10,-.42-j*.06),.019)
    if k==2:rack(m,(0,1.28+v*.025,-.24),w*.67,1.05)
    elif k==3:
        disc_x(m,0,.70,-l/2-.05,.23,.12,TIRE,14)
        rack(m,(0,1.44+v*.025,-.25),w*.65,.75)
    elif k==4:
        for s in(-1,1):m.box((s*(w/2+.013),.69,-.38),(.022,.025,.25),IVORY)
    if k not in(2,3,5):
        for j in range(v+1):m.box((0,.67,l*.38-j*.045),(w*.74,.022,.02),IVORY)
    road_trim(m,w,l,y);m.ref('driver-seat',(-w*.23,.80,.12),'driver-reference',forward=[0,0,1])
    m.feature(['짧은 해치백 후미','독립 트렁크 세단','긴 지붕·적재대','높은 휠아치·루프랙','긴 다인승 객실','개방 객실·낮은 차체'][k]);m.feature(f'차체 길이·프레임 설계 {v+1}')

def buses(m,k):
    v=m.v;w=1.22;l=[4.1,4.5,4.8,3.0,6.2,4.6][k]+v*.20;h=2.35 if k==5 else 1.80;floor=.50
    running(m,w,l,.28,[-l*.34,l*.34] if k!=4 else [-l*.36,0,l*.36])
    if k==4:
        # Two separate cabins and a visible narrow accordion connection.
        for zz,ll in[(-l*.27,l*.44),(l*.27,l*.44)]:
            m.box((0,floor+(h-floor)/2,zz),(w,h-floor,ll),m.body)
            panel_windows(m,w,np.linspace(zz-ll*.36,zz+ll*.36,3+v),1.28,.46,.35)
        for j in range(7+v):m.box((0,1.07,-.25+j*.50/(6+v)),(w*.87,1.08,.035),FRAME)
        m.feature('분리 객실·주름 연결부')
    else:
        usable=l-.62 if k==0 else l
        z=-.31 if k==0 else 0
        m.box((0,(floor+h)/2,z),(w,h-floor,usable),m.body)
        for yy in([1.07,1.86] if k==5 else [1.17 if k!=2 else 1.33]):
            panel_windows(m,w,np.linspace(z-usable*.37,z+usable*.34,4+v),yy,.48,.39)
        if k==0:m.box((0,.75,l/2-.31),(w*.91,.40,.62),m.body)
    m.box((0,h+.035,-.20),(w+.035,.07,l*.80),IVORY)
    m.box((0,1.34 if k!=5 else 1.38,l/2-.62+.013 if k==0 else l/2+.013),(w*.85,.58,.018),GLASS,2)
    # Passenger doors stay recognisable as separate tall front/centre panels.
    for j in range(2 if k in(1,4) else 1):
        z=l*.28-j*l*.40;m.box((w/2+.016,.96,z),(.025,.89,.42),DARK);m.box((w/2+.032,1.13,z),(.012,.40,.31),GLASS,2)
    if k==2:
        for j in range(3+v):m.box((w/2+.018,.67,-l*.30+j*.60),(.022,.27,.51),IVORY)
    for j in range(1+v):m.box((0,h+.13,-.60+j*.45),(w*.56,.16,.32),FRAME)
    road_trim(m,w,l,.65);m.ref('passenger-door',(w*.55,.10,l*.28),'entry-reference');m.feature(['돌출 보닛·학교 버스','낮은 승강문·시내 버스','높은 객실·짐칸','짧은 마을 버스','굴절 연결 객실','두 층 객실 창문'][k]);m.feature(f'창문·지붕 모듈 {v+1}')

def vans(m,k):
    v=m.v;l=2.85+v*.14;w=1.06;roof=van_body(m,l,w,1.10+(k in(1,4))*.18+v*.04)
    if k==1:m.box((0,roof+.10,.28),(.65,.20,.47),IVORY);m.box((0,roof+.10,.525),(.52,.12,.025),FRAME)
    elif k==2:
        rack(m,(0,roof+.12,-.15),.72,1.45);ladder(m,(-.12,roof+.15,-.90),(-.12,roof+.15,.64),.36,7+v*2)
    elif k==3:
        m.box((w/2+.012,1.14,-.35),(.025,.43,1.12),DARK)
        m.box((w/2+.25,roof-.10,-.35),(.50,.055,1.30),IVORY)
        m.box((w/2+.14,.85,-.35),(.29,.055,1.12),WOOD)
        for zz in(-.95,.25):rod(m,(w/2,.90,zz),(w/2+.47,roof-.10,zz),.014)
    elif k==4:
        panel_windows(m,w,[-.76,-.18],1.29,.34,.43)
        rack(m,(0,roof+.10,-.20),.72,1.18)
        for j in range(v+1):m.box((w/2+.02,.71,-.85+j*.13),(.025,.19,.06),FRAME)
    elif k==5:
        rod(m,(0,roof,-.48),(0,roof+.42,-.48),.035)
        m.ell((0,roof+.44,-.48),(.39,.07,.29),IVORY,rings=4,sides=14)
        for j in range(v+1):rod(m,(-.30+j*.20,roof,.15),(-.30+j*.20,roof+.36,.15),.014)
    else:
        for s in(-1,1):m.box((s*(w/2+.015),1.10,-.36),(.018,.24,.60),IVORY)
        for j in range(v+1):m.box((0,roof+.025,-.80+j*.25),(.44,.05,.15),FRAME)
    m.feature(['밀폐 택배 적재칸','하이루프·냉각 장치','지붕 작업 사다리','판매창·지지 차양','주거 창문·짐받이','위성 접시·안테나'][k]);m.feature(f'화물칸·부속 설계 {v+1}')

def freight(m,k):
    v=m.v;l=(5.5 if k==4 else 3.8 if k in(3,5) else 3.2)+v*.17;w=1.15
    if k==4:
        # Tractor and semitrailer have distinct frames and a connected fifth wheel.
        running(m,w,2.0,.27,[-.65,.65],offset=(0,0,l*.30))
        cab(m,w,l*.39,.98,.46,1.05);road_trim(m,w,l,.61)
        m.box((0,.48,-.56),(w*.90,.12,l*.63))
        for zz in(-l*.34,-l*.22):
            for s in(-1,1):wheel(m,s*w*.48,zz,.26)
        cargo_body(m,(0,.61,-l*.17),w*1.02,1.20,l*.66)
        rod(m,(0,.48,l*.16),(0,.60,l*.16),.12)
    else:
        p,d=truck(m,w,l,r=.27,axles=[-l*.34,-l*.18,l*.33] if k in(3,5) and v else None)
        if k==0:flatbed(m,p,w,d);rack(m,(0,p[1]+.39,-l*.17),w*.94,d*.90)
        elif k==1:cargo_body(m,p,w,1.20+v*.04,d)
        elif k==2:
            crate(m,(0,p[1],-l*.17),w,.65+v*.06,d)
            for j in range(3+v):
                zz=-l*.17-d*.38+j*d*.76/(2+v)
                for s in(-1,1):m.box((s*(w/2+.014),p[1]+.32,zz),(.025,.58,.055),IVORY)
        elif k==3:
            cargo_body(m,p,w,1.30,d);m.box((0,p[1]+1.15,-l*.17+d/2+.10),(.65,.32,.22),IVORY)
        else:
            yy=p[1]+.58;m.cyl((0,yy,-l*.17-d*.48),(0,yy,-l*.17+d*.48),.55,m.body,0,18)
            for j in range(2+v):
                zz=-l*.17-d*.32+j*d*.64/(1+v);m.box((0,p[1]+.10,zz),(.75,.22,.10),FRAME)
                m.cyl((0,yy+.52,zz),(0,yy+.61,zz),.13,IVORY,1,12)
    m.feature(['측판 평판 적재함','큰 박스 화물칸','비어 있는 리브 적재함','분리 냉각 장치','견인차·세미트레일러','수평 원통 탱크'][k]);m.feature(f'적재부·축 구성 {v+1}')

HANDLERS=[cycles,motorcycles,cars,buses,vans,freight]
