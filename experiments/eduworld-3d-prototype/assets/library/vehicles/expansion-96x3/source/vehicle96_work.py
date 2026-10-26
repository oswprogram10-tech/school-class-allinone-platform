"""Medical, fire, municipal, construction, agricultural and logistics vehicles."""
from vehicle96_parts import *
from vehicle96_road import cars,buses,van_body

def cross_panels(m,w,y,z,size=.25):
    for s in(-1,1):medical_cross(m,s*(w/2+.035),y,z,size,'x',color='79ACA9')

def medical(m,k):
    v=m.v;m.body=['C9DCD5','DDD5B7','D6CBD9'][v];w=1.12;l=3.0+v*.14
    if k in(0,3):
        roof=van_body(m,l,w,1.14 if k==0 else .99);beacons(m,roof+.08,.42,w*.7)
        cross_panels(m,w,1.10,-.44)
        if k==3:panel_windows(m,w,[-.7,-.2],1.24,.35,.38)
        for j in range(v+1):m.box((w/2+.02,.71,-.9+j*.18),(.025,.11,.09),FRAME)
    elif k in(1,2):
        p,d=truck(m,w,l,r=.30 if k==2 else .26)
        cargo_body(m,p,w,1.35 if k==1 else .92,d);roof=p[1]+(1.35 if k==1 else .92)
        beacons(m,roof+.07,-.28,w*.7);cross_panels(m,w,p[1]+.66,-.42)
        if k==2:
            rack(m,(0,roof+.11,-.48),w*.73,.85)
            for j in range(1+v):crate(m,((j-v/2)*.23,roof+.13,-.48),.22,.22,.48,True)
            rod(m,(-w*.35,.48,l/2+.12),(w*.35,.48,l/2+.12),.045)
    elif k==4:
        buses(m,3);w=1.22;cross_panels(m,w,1.0,-.65)
        m.box((w/2+.24,.30,.43),(.46,.12,.55),FRAME)
        m.box((w/2+.12,.45,.43),(.24,.12,.55),IVORY)
    else:
        w=1.25;l=2.65;running(m,w,l,.26,[-.45]);cargo_body(m,(0,.53,0),w,1.42,l)
        rod(m,(0,.33,l/2),(0,.33,l/2+.65),.065);rod(m,(0,.33,l/2+.25),(0,.02,l/2+.25),.025)
        m.box((0,.02,l/2+.25),(.23,.04,.22),FRAME);cross_panels(m,w,1.18,-.25)
        for j in range(v+1):m.box((w/2+.02,1.55,-.9+j*.5),(.024,.23,.31),GLASS,2)
    m.feature(['구급 밴·경광등','운전석 분리 의료실','험로 구조차·지붕 장비','환자 이송용 측창','진료 버스·승하차 계단','지지 다리·의료 트레일러'][k]);m.feature(f'의료실·장비 배치 {v+1}')

def fire(m,k):
    v=m.v;m.body=['D6A4A0','D5BAA0','D3AFC0'][v];w=1.24;l=(4.0 if k in(1,3,4) else 3.3)+v*.16
    p,d=truck(m,w,l,r=.29,axles=[-l*.33,-l*.18,l*.32] if k in(1,3) else None)
    cargo_body(m,p,w,1.0 if k!=4 else .75,d);top=p[1]+(1.0 if k!=4 else .75)
    beacons(m,1.70+v*.025,l*.32,w*.65)
    if k==0:
        for s in(-1,1):
            m.box((s*(w/2+.025),1.03,-.45),(.03,.62,.70),FRAME)
            m.ring3((s*(w/2+.06),1.10,-.45),.24,.035,IVORY,axis='x',segments=18)
            for j in range(3+v):disc_x(m,s*(w/2+.08),.91,-.70+j*.13,.04,.025,DARK,10)
    elif k==1:
        m.cyl((0,top,-.30),(0,top+.17,-.30),.33,FRAME,1,14)
        for j in range(2+v):ladder(m,(0,top+.18+j*.08,-l*.40),(0,top+.33+j*.08,l*.40),.45-j*.055,9+v)
        m.feature(f'{2+v}중 신축 사다리')
    elif k==2:
        m.cyl((0,top-.25,-l*.17-d*.40),(0,top-.25,-l*.17+d*.40),.45,IVORY,0,16)
        for j in range(2+v):m.cyl((0,top+.15,-.8+j*.43),(0,top+.25,-.8+j*.43),.10,FRAME,1,12)
    elif k==3:
        points=[(0,top,-.65),(0,top+.85,-.20),(0,top+1.15,.90+v*.16)]
        boom(m,points,.15);bucket(m,vec(points[-1])+[0,-.12,.16],.52,.32,.42)
    elif k==4:
        rod(m,(0,top,-.15),(0,top+.40,-.15),.06)
        rod(m,(0,top+.40,-.15),(0,top+.50,.56+v*.08),.055)
        for s in(-1,1):m.box((s*w*.51,.60,-l*.12),(.09,.10,d*.80),FRAME)
    else:
        rack(m,(0,top+.10,-.45),w*.72,.96)
        for j in range(1+v):m.box((-.30+j*.25,top+.19,-.40),(.20,.17,.55),IVORY)
        m.ring3((w/2+.04,.95,-.35),.20,.025,IVORY,axis='x')
    m.feature(['측면 펌프·호스릴','3축 신축 사다리','큰 물탱크·점검구','관절 붐·작업 바구니','지붕 방수포·넓은 차체','산불 장비·낮은 적재실'][k]);m.feature(f'소방 장비 설계 {v+1}')

def municipal(m,k):
    v=m.v
    if k==0:
        cars(m,1);beacons(m,1.29+v*.025,0,.64)
        for s in(-1,1):m.box((s*(.525+v*.0125),.62,0),(.018,.15,.95),IVORY)
    elif k==1:
        top=van_body(m,3.0+v*.15,1.10,1.18);beacons(m,top+.08,.35,.7)
        panel_windows(m,1.10,[-.75,-.20],1.35,.33,.38)
    else:
        w=1.17;l=3.4+v*.17;p,d=truck(m,w,l,r=.27)
        if k==2:
            cargo_body(m,p,w,.92,d)
            for s in(-1,1):
                q=(s*.61,.095,l*.24);rod(m,(s*.4,.45,l*.24),q,.035)
                m.cyl(vec(q)-[0,.035,0],vec(q)+[0,.035,0],.27,FRAME,1,16)
                for j in range(12+v*2):
                    a=j*TAU/(12+v*2);rod(m,vec(q)+[.20*math.cos(a),0,.20*math.sin(a)],vec(q)+[.28*math.cos(a),-.07,.28*math.sin(a)],.012,DARK)
        elif k==3:
            cargo_body(m,p,w,1.22,d)
            crate(m,(0,.65,-l*.49),w*.76,.50,.45)
            for s in(-1,1):boom(m,[(s*.47,.85,-l*.30),(s*.47,1.12,-l*.42),(s*.47,.80,-l*.57)],.06,FRAME)
        elif k==4:
            flatbed(m,p,w,d)
            for j in range(2+v):m.box((-.28+j*.22,p[1]+.17,-.55),(.18,.24,.60),IVORY)
            for s in(-1,1):rod(m,(s*.44,p[1],-l*.42),(s*.44,1.82,-l*.42),.025)
            m.box((0,1.65,-l*.42),(.98,.46,.055),DARK)
            for j in range(5):m.box((-.34+j*.15,1.65,-l*.42-.035),(.08,.08,.025),'E6CE98',2)
            for s in(-1,1):beam(m,(.33,1.65,-l*.42-.035),(.11,1.65+s*.16,-l*.42-.035),.055,'E6CE98')
        else:
            flatbed(m,p,w,d,False)
            boom(m,[(0,p[1],-.20),(0,1.42,-.50),(0,1.23,-l*.52)],.14)
            m.line([(0,1.23,-l*.52),(0,.81,-l*.52),(0,.73,-l*.57),(0,.79,-l*.61)],.023,FRAME,1,8)
            for s in(-1,1):rod(m,(s*.43,p[1],-.55),(s*.43,1.23,-.50),.035)
    m.feature(['경광등 순찰 승용차','다인승 경찰 수송차','하부 브러시·집진함','뒤 투입구·압축 적재실','장비 적재함·화살표판','견인 붐·실제 후크'][k]);m.feature(f'서비스 장비 구성 {v+1}')

def construction(m,k):
    v=m.v
    if k in(0,1,2,3):
        if k in(0,3):chassis_tracks(m,1.18,1.90+v*.10)
        else:running(m,1.18,2.3,.33,[-.74,.74])
        if k in(0,1):
            m.cyl((0,.44,0),(0,.58,0),.50,FRAME,1,16)
            cab(m,.66,-.32,.75,.48,1.0);m.box((.39,.84,-.48),(.50,.60,.80),m.body)
            points=[(.29,.74,.20),(.29,1.95+v*.12,.65),(.29,1.18,1.40+v*.12)]
            boom(m,points,.17);bucket(m,vec(points[-1])+[0,-.31,.12],.70,.42,.50)
        elif k==2:
            cab(m,.78,-.40,.85,.55,1.05)
            for s in(-1,1):boom(m,[(s*.43,.61,.15),(s*.43,.94,.85),(s*.43,.45,1.40+v*.10)],.11)
            bucket(m,(0,.15,1.47+v*.10),1.36,.53,.58)
        else:
            cab(m,.75,-.28,.80,.48,1.05)
            for s in(-1,1):rod(m,(s*.45,.40,-.20),(s*.65,.25,1.15),.04)
            m.box((0,.34,1.15),(1.57,.62,.12),m.body)
            for j in range(3+v):m.box((-.55+j*1.10/(2+v),.10,1.23),(.12,.12,.06),IVORY)
    else:
        l=3.7+v*.18;p,d=truck(m,1.20,l,r=.29,axles=[-l*.34,-l*.17,l*.33])
        if k==4:
            a=vec((0,.97,-l*.35));b=vec((0,1.63,.13));mid=(a+b)/2
            m.cyl(a,mid,.30,m.body,0,18,r1=.61);m.cyl(mid,b,.61,m.body,0,18,r1=.24)
            for zz in(-.90,-.15):m.box((0,.75,zz),(.78,.34,.13),FRAME)
            m.box((0,.78,-l*.48),(.55,.07,.55),IVORY)
            ladder(m,(.48,.45,-l*.31),(.48,1.70,-l*.24),.23,7+v)
        else:
            flatbed(m,p,1.15,d,False)
            boom(m,[(0,.75,-.55),(0,1.15,-.35),(0,2.30+v*.22,1.28+v*.16)],.20)
            end=(0,2.30+v*.22,1.28+v*.16);rod(m,end,(0,1.57,end[2]),.018,DARK)
            m.ring3((0,1.50,end[2]),.07,.015,DARK,axis='x',segments=12)
            for s in(-1,1):
                rod(m,(s*.4,.47,-.65),(s*.96,.47,-.65),.045)
                rod(m,(s*.96,.47,-.65),(s*.96,.045,-.65),.03);m.box((s*.96,.025,-.65),(.24,.05,.24),FRAME)
    m.feature(['궤도·관절 굴착 붐','바퀴형 굴착 상부','들어 올린 전면 버킷','궤도·넓은 블레이드','경사진 이중 원추 드럼','크레인·아웃리거·매단 후크'][k]);m.feature(f'붐 길이·보강부 설계 {v+1}')

def agriculture(m,k):
    v=m.v;w=1.05;l=2.4+v*.13
    if k==0:
        for s in(-1,1):wheel(m,s*.52,-.63,.42);wheel(m,s*.43,.72,.26)
        m.box((0,.52,0),(.64,.23,1.9),m.body);m.box((0,.77,.50),(.65,.45,.90),m.body)
        cab(m,.66,-.45,.75,.69,.85)
        rod(m,(.25,.93,.60),(.25,1.49,.60),.03,DARK)
        for j in range(2+v):beam(m,(-.35+j*.25,.30,-.85),(-.35+j*.25,.15,-1.15-v*.06),.045)
    elif k==1:
        chassis_tracks(m,1.30,1.82)
        m.box((0,.99,-.19),(1.18,1.05,1.60),m.body);cab(m,.80,.43,.85,.70,1.05)
        bucket(m,(0,.12,1.25),2.16,.38,.64)
        rod(m,(-1.02,.41,1.40),(1.02,.41,1.40),.07,DARK)
        for j in range(10+v*2):m.box((-.98+j*1.96/(9+v*2),.12,1.63),(.045,.05,.18),FRAME)
        boom(m,[(.48,1.38,-.40),(.85,1.66,-.40),(1.35+v*.10,1.66,-.40)],.12,FRAME)
    elif k==2:
        running(m,1.1,l,.35);m.box((0,.60,0),(1.02,.12,1.82),m.body)
        m.box((0,.81,.25),(.45,.28,.70),m.body);m.box((0,1.03,-.05),(.43,.11,.42),DARK)
        rod(m,(0,.74,.50),(0,1.16,.55),.03);rod(m,(-.20,1.16,.55),(.20,1.16,.55),.025,DARK)
        for j in range(3+v):
            xx=-.60+j*1.2/(2+v);beam(m,(xx,.58,-.40),(xx,.85,-.95),.03)
            m.box((xx,.88,-.82),(1.2/(3+v)-.025,.06,.70),IVORY)
            rod(m,(xx,.52,-.75),(xx,.16,-1.1),.02)
    elif k==3:
        p,d=truck(m,1.05,l,r=.29);m.cyl((0,.93,-.65),(0,.93,.15),.46,m.body,0,16)
        m.cyl((0,.94,-1.0),(0,.94,-.87),.48,FRAME,1,18)
        propeller(m,(0,.94,-1.08),.36,'z',5+v)
        for zz in(-.62,-.15):m.box((0,.54,zz),(.72,.22,.10),FRAME)
    elif k==4:
        running(m,1.04,l,.26);flatbed(m,(0,.52,-.45),1.02,1.25)
        m.box((0,.66,.52),(.66,.23,.60),m.body);m.box((0,.88,.20),(.60,.12,.46),DARK)
        rod(m,(0,.70,.80),(0,1.06,.77),.025);rod(m,(-.23,1.06,.77),(.23,1.06,.77),.02)
        if v:
            rack(m,(0,1.32,.29),.80,.86,.30)
            for s in(-1,1):
                for zz in(-.14,.72):rod(m,(s*.40,.56,zz),(s*.40,1.32,zz),.018)
    else:
        running(m,1.22,2.6+v*.16,.32,[-.52]);crate(m,(0,.63,0),1.22,.90+v*.07,2.6+v*.16)
        rod(m,(0,.45,1.26),(0,.34,1.95),.07)
        rod(m,(0,.34,1.62),(0,.02,1.62),.025);m.box((0,.02,1.62),(.20,.04,.20),FRAME)
    m.feature(['큰 뒤바퀴 트랙터','넓은 수확 헤더·배출관','가는 바퀴·후방 모판','약액 탱크·뒤 송풍기','열린 좌석·낮은 적재함','견인봉·높은 곡물함'][k]);m.feature(f'농작업 부속 구성 {v+1}')

def logistics(m,k):
    v=m.v
    if k==0:
        running(m,.90,1.65,.22,[-.50,.43]);m.box((0,.52,-.22),(.86,.62,1.0),m.body)
        m.box((0,.92,-.10),(.43,.14,.44),DARK)
        for s in(-1,1):
            rod(m,(s*.37,.47,-.35),(s*.37,1.61,-.35),.025)
            m.box((s*.25,1.04,.65),(.065,1.65,.07),FRAME)
            m.box((s*.25,.20,1.05),(.10,.075,.90),FRAME)
        m.box((0,1.63,-.10),(.85,.055,.65),m.body)
        for j in range(3+v):rod(m,(-.25,.35+j*.32,.65),(.25,.35+j*.32,.65),.017)
    elif k==1:
        for s in(-1,1):
            m.box((s*.23,.16,.30),(.15,.12,1.35),m.body);wheel(m,s*.23,.80,.09)
        m.box((0,.22,-.35),(.60,.24,.34),m.body)
        wheel(m,0,-.42,.10)
        rod(m,(0,.28,-.36),(0,1.02,-.63),.035)
        m.ring3((0,1.10,-.63),.17,.02,DARK,axis='z',segments=12+v*2)
        for j in range(v+1):m.box((0,.32+j*.07,-.32),(.36,.025,.20),IVORY)
    elif k==2:
        for s in(-1,1):wheel(m,s*.28,-.10,.20)
        for s in(-1,1):rod(m,(s*.23,.20,-.10),(s*.23,1.32,-.20),.025)
        for j in range(3+v):rod(m,(-.23,.32+j*.90/(2+v),-.10-j*.10/(2+v)),(.23,.32+j*.90/(2+v),-.10-j*.10/(2+v)),.02)
        m.box((0,.12,.10),(.58,.06,.40),m.body)
        m.ref('cargo-floor',(0,.154,.10),'cargo-reference')
    elif k==3:
        running(m,1.02,1.95+v*.12,.23);m.box((0,.52,-.10),(1.,.43,1.75),m.body)
        cab(m,.83,.38,.72,.55,.66)
        rod(m,(0,.32,-1.0),(0,.32,-1.23),.045)
        for j in range(v+1):m.box((0,.76,-.67+j*.16),(.66,.035,.08),IVORY)
    elif k==4:
        running(m,1.04,2.0+v*.15,.22);crate(m,(0,.46,0),1.04,.30,2.0+v*.15)
        rod(m,(0,.31,1.0),(0,.23,1.70),.045)
        if v:
            for s in(-1,1):
                for zz in(-.83,.83):rod(m,(s*.47,.48,zz),(s*.47,1.40,zz),.023)
            m.box((0,1.42,0),(1.08,.055,1.95),m.body)
            if v==2:m.box((0,.94,-.94),(1.01,.88,.035),IVORY)
    else:
        w=2.35;d=3.5+v*.16
        for s in(-1,1):
            for zz in(-d*.34,d*.34):
                wheel(m,s*w/2,zz,.34);m.box((s*w/2,1.72,zz),(.18,2.80,.18),m.body)
            m.box((s*w/2,3.14,0),(.24,.22,d),m.body)
        for zz in(-d*.34,d*.34):m.box((0,3.14,zz),(w,.22,.20),m.body)
        m.box((0,2.72,0),(w*.70,.14,d*.67),FRAME)
        for s in(-1,1):rod(m,(s*w*.32,2.80,-d*.3),(s*w*.32,3.14,-d*.3),.02,DARK)
        m.box((0,2.10,d*.22),(w,.10,.85),FRAME)
        cab(m,.68,d*.22,.72,2.10,.85)
        if v:
            for s in(-1,1):
                beam(m,(s*w/2,.72,-d*.34),(s*w/2,3.04,d*.34),.045,FRAME)
                if v==2:beam(m,(s*w/2,3.04,-d*.34),(s*w/2,.72,d*.34),.045,FRAME)
        ladder(m,(-w*.46,.35,-d*.33),(-w*.46,2.98,-d*.33),.29,12+v)
    m.feature(['높은 마스트·평행 포크','낮은 팔레트 포크·조작 핸들','세운 프레임·받침판','낮은 견인 차체·연결봉','화물 트레일러·견인봉','컨테이너 통로를 비운 높은 프레임'][k]);m.feature(f'운반·지지 구조 {v+1}')

WORK_HANDLERS=[medical,fire,municipal,construction,agriculture]
