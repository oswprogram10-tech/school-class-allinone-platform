"""Reptiles, amphibians, fish and aquatic invertebrate body plans."""
from animal160_parts import *

def reptile(n):
    m=Animal(n);col=GREEN
    if n in(97,98,99):
        size={97:1.05,98:.31,99:.43}[n];m.placement_mode='underwater' if n==97 else 'ground'
        m.ell((0,.30,0),(.35,.22 if n!=99 else .32,.44),'ADBA9D',rings=6,sides=12)
        m.ell((0,.20,0),(.33,.10,.42),'D4C9A1');hc=vec((0,.30,.51));hr=(.13,.12,.19);m.head(hc,hr,col);eyes(m,hc,hr)
        for s in(-1,1):
            for f in(-1,1):
                if n==97:flipper(m,(s*.27,.25,f*.25),(s*(.65 if f>0 else .47),.15,f*.43),.24,col)
                else:leg(m,'leg.'+str(s)+'.'+str(f),(s*.25,.23,f*.23),(s*.38,.12,f*.31),(s*.39,0,f*.32),.065,col,toes=3)
        for z in(-.25,0,.25):m.ring3((0,.30,z),.15,.010,'CAD0AD',axis='z',segments=10)
        horn(m,[(0,.25,-.4),(0,.20,-.63)],.06,col)
        m.anatomy.update({'limbCount':4,'shellCount':1,'bodyPlan':'turtle-flippers' if n==97 else 'turtle-legs'})
        m.feature('편평한 유선형 등갑·노형 지느러미' if n==97 else ('낮은 등갑·짧은 발·긴 목' if n==98 else '높게 솟은 등갑·두꺼운 육상 다리'))
        scale_model(m,size/.95);return m
    if n==104:
        # Upright hood above an attached ground coil.
        pts=[(.25*math.cos(a),.065,.25*math.sin(a)) for a in np.linspace(0,TAU*1.6,30)]
        tube(m,pts,[.065-i*.0005 for i in range(len(pts))],'B8AD91')
        tube(m,[pts[-1],(0,.32,.07),(0,.72,.07),(0,.86,.18)],[.05,.05,.045,.04],'B8AD91')
        m.ell((0,.60,.065),(.16,.22,.045),'C7B99A');hc=(0,.86,.18);hr=(.073,.05,.09);m.head(hc,hr,col);eyes(m,hc,hr)
        m.anatomy.update({'legCount':0,'bodyPlan':'cobra-hood-coil'});m.feature('연결된 똬리·세운 목·넓어진 후드·다리 없음');return m
    L={100:2.2,101:.72,102:.32,103:.16}[n];H={100:.31,101:.19,102:.16,103:.05}[n];W={100:.43,101:.20,102:.13,103:.075}[n]
    bc=vec((0,H*.83,0));br=vec((W*.50,H*.47,L*.32));m.ell(bc,br,col)
    hc=vec((0,H*.98,L*.38));hr=vec((W*.38,H*.43,L*(.20 if n==100 else .11)));m.head(hc,hr,col)
    if n!=102:eyes(m,hc,hr)
    for s in(-1,1):
        for f in(-1,1):
            root=(s*W*.32,H*.9,f*L*.21);knee=(s*W*.88,H*.45,f*L*.22);foot=(s*W*.91,0,f*L*.27)
            leg(m,'leg.'+str(s)+'.'+str(f),root,knee,foot,W*.11,col,toes=4 if n==103 else 3)
            if n==103:
                for k in range(4):m.ell(vec(foot)+[(k-1.5)*W*.045,.006,W*.23],(W*.035,.005,W*.05),'BBC9AC',rings=3,sides=6)
    root=bc+[0,0,-br[2]*.85]
    if n==102:
        pts=[root,root+[0,-H*.10,-L*.25]]+[root+vec((0,H*.16+H*.7*math.sin(a),-L*.25+H*.7*(1-math.cos(a)))) for a in np.linspace(-math.pi/2,TAU*.65,23)]
        tube(m,pts,[W*.13*(1-i/(len(pts)+2)) for i in range(len(pts))],col)
        m.ell(hc+[0,H*.40,-hr[2]*.25],(W*.32,H*.34,L*.08),col)
        for s in(-1,1):
            bulb=hc+[s*W*.29,H*.10,.015];m.ell(bulb,(W*.17,W*.17,W*.17),'B4C59F')
            m.eye(bulb+[s*W*.13,0,W*.08],(W*.033,W*.036,W*.025),(s*.9,.1,.42))
        m.feature('꼬인 꼬리·돌출 눈·투구형 머리·움켜쥐는 발')
    else:tube(m,[root,root+[0,-H*.15,-L*.28],root+[L*.11,-H*.42,-L*.65]],[W*.30,W*.17,W*.02],col)
    if n in(100,101):
        for k in range(10):
            z=-L*.25+k*L*.06;y=bc[1]+br[1]*.90
            horn(m,[(0,y,z),(0,y+H*(.37 if n==101 else .18),z-L*.018)],W*.05,'BDCAA9')
        m.feature('긴 납작 주둥이·등의 갑판·굵은 꼬리' if n==100 else '등줄 가시·턱밑 주름·길고 가는 꼬리')
        if n==101:sheet(m,[hc+[0,-hr[1]*.6,hr[2]*.4],hc+[0,-H*.85,-hr[2]*.3],hc+[0,-H*.32,-hr[2]*.8]],W*.06,'C6CC9E')
    if n==103:m.feature('낮고 작은 몸·벌어진 발가락과 발바닥 패드')
    m.anatomy.update({'legCount':4,'bodyPlan':'sprawling-reptile'});return m

def amphibian(n):
    m=Animal(n);size={105:.065,106:.09,107:.17,108:.12,109:.055,110:.20,111:.14,112:.23}[n]
    # Work at a stable unit size, then shrink once; retained triangles checked on export.
    frog=n<=109;col={105:'A7C69C',106:'ADB98E',107:'A9B197',108:'B7AD96',109:'C4B99F',110:'B3B4A3',111:'B9B69A',112:'DBC4C1'}[n]
    bc=vec((0,.26,0));br=vec((.25 if frog else .16,.19,.29 if frog else .37));m.ell(bc,br,col,rings=6,sides=12)
    hc=vec((0,.32,.29));hr=vec((.23 if frog else .17,.16,.19));m.head(hc,hr,col)
    for s in(-1,1):
        if frog:
            eye=hc+[s*.15,.12,.08];m.ell(eye,(.073,.073,.06),col);m.eye(eye+[0,.025,.043],(.035,.035,.025),(s*.22,.36,.91))
        for f in(-1,1):
            root=vec((s*br[0]*.70,.27,f*.18));knee=vec((s*(.43 if frog and f<0 else .27),.15,f*.22));foot=vec((s*(.31 if f>0 else .44),0,f*.32))
            if frog and f<0:ell_between(m,root,knee,.12,.11,col)
            leg(m,('front' if f>0 else 'hind')+'.'+str(s),root,knee,foot,.045 if frog else .032,col,toes=4 if f>0 else 5)
            if n==105:
                for k in range(4 if f>0 else 5):m.ell(foot+[(k-(3 if f>0 else 4)/2)*.018,.015,.08],(.013,.01,.016),'C6D6AF',rings=3,sides=6)
    if not frog:
        eyes(m,hc,hr)
        tube(m,[(0,.25,-.30),(0,.20,-.58),(.12,.18,-.91)],[.13,.08,.008],col)
        if n==111:sheet(m,[(0,.31,-.28),(0,.34,-.82),(0,.18,-.91),(0,.19,-.35)],.014,'D0BC9B')
        if n==112:
            for s in(-1,1):
                for j in range(3):
                    a=hc+[s*.12,.04-j*.055,-.05];b=a+[s*.16,.12-j*.06,-.03];rod(m,a,b,.018,PINK)
                    for k in range(3):rod(m,a+(b-a)*(.35+k*.22),a+(b-a)*(.35+k*.22)+[s*.045,.025,.025],.008,PINK)
        m.feature({110:'길쭉한 몸·네 짧은 다리·길게 가는 꼬리',111:'길고 납작한 꼬리·낮은 몸·등 무늬',112:'외부 깃털형 아가미 세 쌍·납작한 꼬리·네 다리'}[n])
    else:
        if n in(108,109):spots(m,bc,br,14,'CBBEA5');m.feature('둥근 몸·짧은 다리·울퉁불퉁한 피부' if n==108 else '작은 삼각 머리·둥근 몸·짧은 팔다리')
        elif n==106:spots(m,bc,br,10,'8F9F83');m.feature('등 반점·강한 접힌 뒷다리·넓은 입')
        elif n==107:m.feature('넓고 큰 머리·두꺼운 뒷다리·낮은 몸')
        else:m.feature('작은 몸·긴 접힌 뒷다리·발끝 흡착 패드')
    m.anatomy.update({'legCount':4,'frontDigitsPerFoot':4,'hindDigitsPerFoot':5,'externalGillPairs':3 if n==112 else 0,'bodyPlan':'frog' if frog else 'salamander'})
    scale_model(m,size/(.75 if frog else 1.2));return m

def fish(n):
    m=Animal(n);m.placement_mode='underwater'
    # Generic frame has centre at y=.5 and faces +Z. Each profile varies section and fins.
    params={113:(.28,.17,.25,'B6BCA5'),114:(.58,.18,.32,'BEB696'),115:(.18,.19,.22,'D7BB91'),116:(.65,.20,.19,'A8B6AE'),117:(.17,.075,.09,'B8B39D'),118:(.48,.15,.23,'B5C2BA'),119:(1.2,.15,.18,'A4B5B7'),120:(.13,.10,.16,'C0CACC'),121:(.11,.20,.25,'D9BC96'),122:(.18,.10,.38,'D2C596'),123:(.24,.27,.28,'C2C8A6'),124:(.23,.11,.35,'B9C2A7'),125:(3.4,.55,.12,'A0B6BE'),126:(3.7,.23,.24,'A8BAC1'),127:(1.8,.22,.30,'A3B8C3'),128:(.16,.12,.20,'C5BD9F')}
    length,rx,ry,col=params[n];bc=vec((0,.50,0));rz=.68
    if n==128:
        m.ell((0,.57,0),(.11,.25,.14),col);hc=vec((0,.92,.12));hr=(.11,.12,.11);m.head(hc,hr,col);eyes(m,hc,hr)
        tube(m,[hc+[0,-.025,.07],hc+[0,-.045,.30]],[.045,.025],col)
        pts=[(0,.39,-.06),(0,.22,-.12)]+[(0,.15+.10*math.sin(a),-.08+.10*math.cos(a)) for a in np.linspace(math.pi,TAU*1.6,22)];tube(m,pts,[.055*(1-i/(len(pts)+2)) for i in range(len(pts))],col)
        flipper(m,(0,.60,-.12),(0,.55,-.29),.16,'D3CBAA')
        for j in range(5):m.ring3((0,.42+j*.06,0),.10+j*.006,.006,'DBD0AD',axis='y',segments=10)
        m.feature('곧게 선 몸·말 모양 머리·가는 주둥이·말린 꼬리');m.anatomy['bodyPlan']='seahorse';m.ref('swim-centre',(0,.54,0),'swim-centre');scale_model(m,length/1.03);return m
    if n==125:
        m.ell(bc,(.40,.10,.60),col)
        for s in(-1,1):
            sheet(m,[(s*.15,.50,.40),(s*1.35,.51,-.02),(s*.47,.48,-.48),(s*.20,.49,-.4)],.035,col)
            tube(m,[(s*.18,.51,.48),(s*.24,.52,.68),(s*.15,.53,.75)],[.06,.045,.018],col)
            m.eye((s*.20,.57,.45),(.022,.022,.012),(s*.25,.90,.35))
        tube(m,[(0,.50,-.50),(0,.47,-1.12),(0,.45,-1.60)],[.05,.025,.008],col)
        m.feature('넓은 마름모 가슴지느러미·머리 지느러미 두 개·가는 꼬리');m.anatomy.update({'bodyPlan':'ray','pectoralFinCount':2,'tailFinPlane':'no-caudal-fin'});scale_model(m,length/2.7);m.ref('swim-centre',(0,.5*length/2.7,0),'swim-centre');return m
    if n==123:rz=.36;rx=.33;ry=.34
    m.ell(bc,(rx,ry,rz),col,rings=7,sides=14)
    hc=vec((0,.50,rz*.68));hr=vec((rx*.72,ry*.70,.25 if n!=126 else .29));m.head(hc,hr,col);eyes(m,hc,hr)
    tailbase=vec((0,.50,-rz-.09));tube(m,[(0,.50,-rz*.77),tailbase],[min(rx,ry)*.60,min(rx,ry)*.27],col)
    tailH=ry*(1.8 if n==115 else .65 if n==123 else 1.25);tailD=.32 if n==115 else .24
    upper,lower=(1.32,.72) if n==126 else (1.,1.)
    sheet(m,[tailbase,tailbase+[0,tailH*.5,-tailD*.36],tailbase+[0,tailH*upper,-tailD],tailbase+[0,0,-tailD*.64],tailbase+[0,-tailH*lower,-tailD],tailbase+[0,-tailH*.5,-tailD*.36]],max(.010,rx*.12),col)
    if n==115:
        for s in(-1,1):
            sheet(m,[tailbase+[s*.01,0,0],tailbase+[s*.11,tailH*.55,-.30],tailbase+[s*.13,-tailH*.55,-.32]],.012,'DEC99E')
    dorsal=.25 if n in(126,127) else (.04 if n in(116,117,123) else .11)
    sheet(m,[(0,.50+ry*.78,rz*.35),(0,.50+ry+dorsal,-rz*.18),(0,.50+ry*.75,-rz*.65)],max(.01,rx*.11),col)
    for s in(-1,1):flipper(m,(s*rx*.82,.45,.18),(s*(rx+.22),.32,-.12),.20,col)
    if n in(113,114,115):
        for s in(-1,1):flipper(m,(s*rx*.35,.50-ry*.7,-.18),(s*(rx+.07),.50-ry*1.3,-.35),.15,col)
    if n in(114,116):
        for s in(-1,1):
            for j in range(2 if n==114 else 3):tube(m,[hc+[s*rx*.5,-ry*.4,.18],hc+[s*(rx+.15),-ry*(.6+j*.25),.28+j*.05]],[.012,.004],CREAM)
    if n in(118,123):spots(m,bc,(rx,ry,rz),15,'8F9F99')
    if n==119:
        for j in range(11):m.ell((0,.5+ry,-.50+j*.10),(.035,.025,.04),CREAM,rings=3,sides=6)
        tube(m,[(0,.44,.62),(0,.42,.99)],[.07,.009],col)
    if n==121:stripes(m,bc,(rx,ry,rz),3,CREAM,radius=.019)
    if n==122:stripes(m,bc,(rx,ry,rz),5,'A9B4A5',radius=.010)
    if n==124:horn(m,[(0,.50+ry*.8,.20),(0,.50+ry+.23,.23)],.023,col)
    if n in(126,127):
        m.ell((0,.50-ry*.6,.12),(rx*.70,ry*.23,.56),CREAM)
        if n==126:
            for s in(-1,1):
                for j in range(5):rod(m,(s*rx*.87,.57,.39-j*.04),(s*rx*.88,.44,.39-j*.04),.006,'839C9E')
        if n==127:
            for j in range(5):horn(m,[(0,.57,-.41-j*.06),(0,.63,-.43-j*.06)],.013,GOLD)
    m.feature({113:'높은 등·작은 입·부채 꼬리',114:'큰 민물 몸·입가 수염·등지느러미',115:'짧고 둥근 몸·넓은 장식 꼬리',116:'납작한 넓은 머리·세 쌍 수염·긴 몸',117:'가늘고 긴 몸·낮은 등지느러미',118:'방추형 몸·잔 점무늬·가슴지느러미',119:'등 갑판·긴 주둥이·상어형 꼬리',120:'작고 가는 몸·은빛 옆면',121:'둥근 주황 몸·세 흰 띠',122:'옆으로 납작하고 높은 몸·긴 등선',123:'둥근 몸·잔 반점·작은 지느러미',124:'옆으로 납작한 몸·한 개 등 가시',126:'유선형 몸·삼각 등지느러미·다섯 아가미 틈',127:'굵은 방추 몸·잔 부지느러미·큰 꼬리'}[n])
    m.anatomy.update({'bodyPlan':'fish','pectoralFinCount':2,'tailFinPlane':'vertical-YZ'});m.ref('swim-centre',bc,'swim-centre');scale_model(m,length/1.82);return m

def invertebrate(n):
    m=Animal(n);m.placement_mode='underwater';col='BFC4B1'
    if n in(129,130,131):
        crab=n==129;shrimp=n==131
        m.ell((0,.19,0),(.25 if crab else .12,.14,.17 if crab else .32),'C7B69C')
        pairs=5
        for s in(-1,1):
            for j in range(pairs):
                z=.13-j*.065;start=vec((s*(.19 if crab else .09),.18,z));end=vec((s*(.43 if crab else .28),.025,z-.10))
                tube(m,[start,start+[s*.12,.04,-.03],end],[.022,.017,.011],GOLD)
                if j==0 and not shrimp:
                    p=end+[s*.07,.08,.15];rod(m,end,p,.035,GOLD)
                    for side in(-1,1):horn(m,[p,p+[s*.08,0,side*.06],p+[s*.14,0,side*.025]],.033,'CDB694')
            e=vec((s*.12,.33,.15 if crab else .27));rod(m,(s*.11,.23,e[2]),e,.017,col);m.eye(e,(.024,.025,.026),(s*.35,.15,.92))
            if not crab:
                for j in range(2):tube(m,[(s*.06,.23,.29),(s*(.12+j*.04),.35,.48),(s*(.18+j*.04),.33,.65)],[.008,.006,.004],col)
        if not crab:
            for j in range(5):m.ell((0,.18-j*.015,-.24-j*.065),(.105-j*.009,.10-j*.01,.075),GOLD)
            for s in(-1,0,1):flipper(m,(0,.10,-.48),(s*.11,.06,-.64),.14,GOLD)
        m.anatomy.update({'bodyPlan':'decapod','legPairsRepresented':5,'clawPairsRepresented':0 if shrimp else 1,'antennaPairsRepresented':0 if crab else 2})
        m.feature('넓은 등갑·네 보행 다리 쌍과 집게 한 쌍' if crab else ('분절된 꼬리·긴 더듬이·가느다란 다리' if shrimp else '긴 등갑·큰 집게·분절 꼬리와 부채 꼬리'))
        scale_model(m,{129:.16,130:.34,131:.14}[n]/(.95 if crab else 1.3));return m
    if n==132:
        for j in range(6):
            a=j*TAU/6;b=(j+1)*TAU/6;sheet(m,[(.12*math.cos(a),0,.12*math.sin(a)),(.12*math.cos(b),0,.12*math.sin(b)),(.05*math.cos(b),.16,.05*math.sin(b)),(.05*math.cos(a),.16,.05*math.sin(a))],.012,CREAM)
        for s in(-1,1):
            m.ell((s*.025,.146,0),(.0205,.0065,.039),'B8B5A8',rings=4,sides=10)
            tube(m,[(s*.052,.013,-.08),(s*.035,.083,-.063),(s*.023,.145,-.032)],[.005,.004,.003],CREAM,sides=6)
        m.placement_mode='substrate';m.feature('바닥에 붙는 원뿔 석회판·중앙 덮개');m.anatomy['bodyPlan']='single-barnacle';scale_model(m,.18);return m
    if n in(133,134):
        squid=n==134;m.placement_mode='underwater';m.ell((0,.49,0),(.15,.32 if squid else .22,.16),'C9B4B1')
        if squid:
            for s in(-1,1):flipper(m,(s*.08,.68,0),(s*.30,.59,-.02),.19,PINK)
        for j in range(8):
            a=j*TAU/8;u=vec((math.cos(a),0,math.sin(a)));p=vec((0,.29,0))+u*.08
            pts=[p,p+u*.16+[0,-.12,0],p+u*(.33 if not squid else .21)+[0,-.22,0],p+u*(.39 if not squid else .25)+[0,-.18,0]]
            tube(m,pts,[.040,.032,.019,.009],PINK)
            for k in range(3):m.ell(pts[1]+(pts[2]-pts[1])*(k/3)+[0,-.015,0],(.012,.010,.012),CREAM,rings=3,sides=6)
        if squid:
            for s in(-1,1):tube(m,[(s*.035,.27,.03),(s*.08,.03,.12),(s*.11,-.16,.23),(s*.13,-.21,.30)],[.018,.014,.013,.025],PINK)
        for s in(-1,1):m.eye((s*.106,.40,.085),(.03,.035,.03),(s*.80,-.20,.55))
        m.anatomy.update({'bodyPlan':'squid' if squid else 'octopus','armCount':8,'longTentacleCount':2 if squid else 0});m.feature('긴 외투막·여덟 팔과 긴 촉수 두 개' if squid else '둥근 외투막·여덟 팔·팔 안쪽 흡반');scale_model(m,.70 if squid else .65);return m
    if n==135:
        m.placement_mode='ground';m.ell((0,.04,0),(.07,.04,.20),'BDC4AB');m.ell((0,.14,-.035),(.12,.13,.12),'CEBE9F')
        pts=[(.11,.14+.09*(1-t/TAU/1.7)*math.sin(t),-.035+.09*(1-t/TAU/1.7)*math.cos(t)) for t in np.linspace(0,TAU*1.7,36)];tube(m,pts,.007,'A99C88')
        for s in(-1,1):
            p=(s*.045,.13,.17);rod(m,(s*.035,.065,.12),p,.007,col);m.eye(p,(.009,.009,.009),(s*.2,.20,.96))
        for s in(-1,1):tube(m,[(s*.04,.053,.17),(s*.068,.056,.23)],[.005,.002],col,sides=6)
        m.anatomy['bodyPlan']='snail';m.feature('나선형 껍데기·복족·눈자루 한 쌍');scale_model(m,.28);return m
    if n==136:
        for s in(-1,1):
            m.ell((s*.027,.09,0),(.040,.08,.17),CREAM,rings=7,sides=14)
            for j in range(7):
                a=-1.1+j*.36
                pts=[(s*(.027+.040*math.cos(a)*math.sin(t)),.09+.08*math.sin(a)*math.sin(t),.17*math.cos(t)) for t in np.linspace(.25,2.85,12)]
                tube(m,pts,.0025,'C9BDA4',sides=6)
        m.feature('경첩으로 닫힌 두 패각·방사 늑선');m.anatomy.update({'bodyPlan':'bivalve','shellValveCount':2});scale_model(m,.42);return m
    if n==137:
        # Hollow bell with a visible rim and recessed underside.
        for j in range(20):
            a,b=j*TAU/20,(j+1)*TAU/20
            def q(t,phi,inner=False):
                rr=.28-(.014 if inner else 0);return (rr*math.cos(phi)*math.cos(t),.50+(.18-(.016 if inner else 0))*math.sin(phi),rr*math.cos(phi)*math.sin(t))
            for k in range(8):
                p0,p1=k*math.pi/16,(k+1)*math.pi/16
                for inner in(False,True):m.face([q(a,p0,inner),q(b,p0,inner),q(b,p1,inner),q(a,p1,inner)],'C9D3CD',0,(0,.49 if not inner else .9,0))
            m.face([q(a,0),q(a,0,True),q(b,0,True),q(b,0)],CREAM,0,(0,.8,0))
        for j in range(12):
            a=j*TAU/12;x,z=.20*math.cos(a),.20*math.sin(a);tube(m,[(x,.48,z),(x*1.1,.28,z*1.05),(x*.8,.05,z*.9)],[.009,.007,.004],PINK)
        for j in range(4):
            a=j*TAU/4;tube(m,[(.08*math.cos(a),.49,.08*math.sin(a)),(.10*math.cos(a),.29,.10*math.sin(a)),(.06*math.cos(a),.15,.06*math.sin(a))],[.027,.035,.016],CREAM)
        m.feature('불투명 밝은 우산·열두 가는 촉수·네 구완');m.anatomy['bodyPlan']='jellyfish';scale_model(m,.8);return m
    if n==138:
        # Thick five-rayed star, continuous central disc.
        poly=[]
        for j in range(10):a=TAU*j/10;rr=.30 if j%2==0 else .12;poly.append((rr*math.cos(a),rr*math.sin(a)))
        m.prism_y(face_style.soft_outline(poly),.015,.065,'D5BA9F')
        for j in range(5):
            a=j*TAU/5
            for k in range(4):m.ell((math.cos(a)*(.06+k*.05),.07,math.sin(a)*(.06+k*.05)),(.012,.012,.012),CREAM,rings=3,sides=6)
        m.feature('중앙 원반과 연결된 다섯 팔·등쪽 돌기');m.anatomy.update({'bodyPlan':'sea-star','armCount':5});scale_model(m,.45);return m
    if n==139:
        m.ell((0,.12,0),(.16,.12,.16),'A9B6AF')
        for j in range(60):
            az=j*2.39996;yy=.1+.85*(j/60);u=vec((math.sqrt(1-yy*yy)*math.cos(az),yy,math.sqrt(1-yy*yy)*math.sin(az)));p=vec((0,.12,0))+u*vec((.16,.12,.16));horn(m,[p,p+u*.10],.009,CREAM)
        m.feature('낮은 반구 껍질·방사형 가시');m.anatomy['bodyPlan']='sea-urchin';scale_model(m,.55);return m
    if n==140:
        m.ell((0,.09,0),(.10,.09,.33),'ACB8A8')
        for j in range(25):
            a=.2+(j//5)*.65;z=-.23+(j%5)*.11;p=vec((.09*math.cos(a),.09+.08*math.sin(a),z));m.ell(p,(.012,.022,.015),'C1C7B0',rings=3,sides=6)
        m.feature('길고 두꺼운 원통 몸·등쪽 돌기·머리 눈 없음');m.anatomy['bodyPlan']='sea-cucumber';scale_model(m,.45);return m
    if n==141:
        rod(m,(0,0,0),(0,.19,0),.12,PINK,r1=.10,sides=16)
        for j in range(18):
            a=j*TAU/18;p=vec((.08*math.cos(a),.19,.08*math.sin(a)));tube(m,[p,p+[.05*math.cos(a),.10,.05*math.sin(a)],p+[.09*math.cos(a),.07,.09*math.sin(a)]],[.017,.013,.006],CREAM)
        m.feature('부착 기둥·입 주위를 둘러싼 촉수 고리');m.anatomy['bodyPlan']='sea-anemone';scale_model(m,.55)
    elif n==142:
        rod(m,(0,0,0),(0,.33,0),.055,PINK,r1=.035)
        for j in range(7):
            a=j*2.4;p=vec((0,.12+j*.025,0));b=p+[.20*math.cos(a),.16,.20*math.sin(a)];tube(m,[p,b,b+[.02,.10,.02]],[.032,.022,.013],PINK)
            m.ell(b+[.02,.10,.02],(.013,.013,.013),PINK,rings=4,sides=10)
            for s in(-1,1):horn(m,[p+(b-p)*.55,p+(b-p)*.55+[s*.06,.11,-.02]],.018,CREAM)
        m.feature('단일 분지형 산호 군체·붙은 바닥·짧은 폴립 돌기');m.anatomy['bodyPlan']='single-branching-coral-colony';scale_model(m,.85)
    elif n==143:
        # Organic taper, lean and uneven osculum instead of straight panel pipes.
        for x,z,h,rr in[(-.09,-.03,.25,.065),(.07,.03,.33,.08),(0,-.10,.19,.055)]:
            def q(a,k,inside=False):
                fac=[.86,1.04,1.0,.91][k];rad=rr*fac-(.010 if inside else 0)
                return(x+rad*math.cos(a)+h*.085*k/3,h*k/3+(h*.025*math.sin(a*3) if k==3 else 0),z+rad*math.sin(a))
            for j in range(20):
                a=j*TAU/20;b=(j+1)*TAU/20
                for k in range(3):
                    m.face([q(a,k),q(b,k),q(b,k+1),q(a,k+1)],'C9C2A3',0,(x,h*(k+.5)/3,z))
                    m.face([q(a,k,True),q(b,k,True),q(b,k+1,True),q(a,k+1,True)],'B6AF94')
                m.face([q(a,3),q(b,3),q(b,3,True),q(a,3,True)],CREAM,0,(x,-h,z))
        m.feature('열린 출수구가 있는 연결된 관상 해면');m.anatomy['bodyPlan']='tube-sponge';scale_model(m,.65)
    elif n==144:
        pts=[vec((math.sin(j*.27)*.05,.05,-.31+j*.031)) for j in range(21)]
        for j,p in enumerate(pts):
            m.ell(p,(.035,.025,.023),'C7AFA8',rings=3,sides=8)
            for s in(-1,1):
                for k in range(2):rod(m,p+[s*.027,0,0],p+[s*.065,.006,(k-.5)*.02],.0035,CREAM,sides=6)
        m.feature('연결된 분절 몸·좌우 강모 다발·다리와 구별');m.anatomy['bodyPlan']='bristle-worm';scale_model(m,.25)
    m.placement_mode='substrate';return m
