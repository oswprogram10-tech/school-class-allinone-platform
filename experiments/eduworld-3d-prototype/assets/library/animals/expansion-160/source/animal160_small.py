"""Insects and other small observation animals; limb counts stay explicit."""
from animal160_parts import *

def arthropod(n):
    m=Animal(n);col={145:'D1C18C',146:'CFBE8D',147:'CBB3C5',148:'C3B9A9',149:'CEAAA1',150:'ACA999',151:'A7C0BD',152:'AFC19B',153:'B8AAA0',154:'B9C39F',155:'B7AA98',156:'B0AB9E',157:'B9AF9E',158:'B8B39C',159:'CBB1AA',160:'B1B4A7'}[n]
    if n in(159,160):
        count=26 if n==159 else 17;pts=[vec((.045*math.sin(j*.24),.055,-.42+j*.033)) for j in range(count)]
        for j,p in enumerate(pts):
            m.ell(p,(.041,.035,.026),col,rings=4,sides=8)
            if n==160 and 0<j<count-2:
                for s in(-1,1):
                    for k in range(1 if j>=count-5 else 2):
                        z=(k-.5)*.013;tube(m,[p+[s*.027,-.01,z],p+[s*.065,-.025,z],p+[s*.069,-.045,z+.006]],[.0045,.004,.003],CREAM,sides=6)
        if n==159:
            for j in(16,17,18):m.ell(pts[j],(.047,.04,.027),'C2A19C',rings=4,sides=8)
            m.feature('다리 없는 고리 분절·도톰한 환대');m.anatomy.update({'bodyPlan':'earthworm','legCount':0})
        else:
            for s in(-1,1):tube(m,[pts[-1]+[s*.02,0,.01],pts[-1]+[s*.06,.02,.06]],[.005,.003],CREAM,sides=6)
            m.feature('대부분 몸통 마디당 두 쌍의 짧은 다리·둥근 분절·더듬이');m.anatomy.update({'bodyPlan':'millipede','trunkSegmentsRepresented':17,'legPairPattern':'simplified: first 3 leg-bearing rings one pair; remaining middle rings two pairs; terminal rings legless'})
        scale_model(m,.18 if n==159 else .13);return m
    if n in(157,158):
        spider=n==157;bc=vec((0,.18,-.10));m.ell(bc,(.16,.13,.20 if spider else .28),col);hc=vec((0,.18,.17));m.head(hc,(.13,.10,.15),col)
        for s in(-1,1):
            for j in range(4):
                z=.22-j*.10;root=vec((s*.08,.18,z));mid=root+[s*.22,.08,.09-j*.06];end=root+[s*.35,-.16,.17-j*.11];tube(m,[root,mid,end],[.016,.012,.007],col)
                m.ref('walking-leg.'+str(s)+'.'+str(j),end,'limb-tip')
            if not spider:
                p=hc+[s*.11,0,.08];q=p+[s*.15,.01,.22];tube(m,[p,p+[s*.13,0,.08],q],[.035,.03,.028],col)
                for k in(-1,1):horn(m,[q,q+[k*.07,0,.08],q+[k*.04,0,.14]],.022,col)
            else:
                rod(m,hc+[s*.05,0,.12],hc+[s*.09,-.02,.23],.015,col)
        if spider:
            for j in range(4):
                for s in(-1,1):m.eye(hc+[s*(.025+j*.018),.05,.115-j*.013],(.009,.009,.009),(s*.35,.20,.92),name='eye.'+str(s)+'.'+str(j))
            m.feature('머리가슴·큰 배·여덟 보행 다리·더듬이 없음');m.anatomy.update({'bodyPlan':'spider','walkingLegCount':8,'antennaCount':0,'eyeCountRepresented':8})
        else:
            pts=[(0,.19,-.30),(0,.27,-.48),(0,.47,-.54),(0,.65,-.43),(0,.63,-.27)]
            for j,(a,b) in enumerate(zip(pts,pts[1:])):rod(m,a,b,.055-j*.009,col,r1=.045-j*.009)
            horn(m,[pts[-1],(0,.56,-.21)],.028,DARK)
            m.feature('여덟 보행 다리·집게 한 쌍·등으로 굽은 분절 꼬리');m.anatomy.update({'bodyPlan':'scorpion','walkingLegCount':8,'pedipalpPairCount':1,'antennaCount':0})
        scale_model(m,.18 if spider else .15);return m
    # Adult insects: exactly six walking limbs on thorax, two antennae.
    thor=vec((0,.20,.02));abd=vec((0,.19,-.23));head=vec((0,.22,.25))
    if n in(151,152,154,155):abd=vec((0,.20,-.31))
    ar=vec((.16,.13,.23))
    if n==146:ar=vec((.20,.17,.24))
    if n in(151,152):ar=vec((.07,.07,.38))
    if n in(153,154,155):ar=vec((.11,.10,.23))
    if n==149:ar=vec((.19,.17,.22))
    m.ell(abd,ar,col,rings=6,sides=12);m.ell(thor,(.12,.12,.14),col);m.head(head,(.12,.10,.12),col)
    for s in(-1,1):
        m.eye(head+[s*.09,.025,.045],(.045,.05,.035),(s*.85,.10,.50),compound=True)
        antenna=head+[s*.055,.06,.07];tube(m,[antenna,antenna+[s*.065,.11,.08],antenna+[s*.10,.11,.16]],[.008,.006,.004],col)
        for j in range(3):
            root=thor+[s*.08,-.02,.09-j*.09];mid=root+[s*.16,.01,.10-j*.08];end=root+[s*.24,-.17,.15-j*.12]
            if n in(154,155) and j==2:
                mid=root+[s*.20,.15,-.15];end=root+[s*.28,-.17,-.35];ell_between(m,root,mid,.045,.035,col)
            if n==152 and j==0:
                mid=root+[s*.12,.23,.12];end=root+[s*.05,.14,.24]
                for k in range(4):horn(m,[mid+(end-mid)*(.2+k*.15),mid+(end-mid)*(.2+k*.15)+[s*-.035,-.02,0]],.006,CREAM)
            tube(m,[root,mid,end],[.014,.010,.006],col);m.ref('leg.'+str(s)+'.'+str(j),end,'limb-tip')
    if n in(145,146):
        stripes(m,abd,ar,4,DARK,radius=.015)
        for s in(-1,1):
            for j in range(2):ell_between(m,thor+[s*.07,.10,-j*.07],thor+[s*(.39-j*.05),.16,.06-j*.22],.095,.013,'D6DDD2',rings=4,sides=10)
        m.feature('세 몸 구역·여섯 다리·두 쌍의 밝은 불투명 날개·배의 줄')
    elif n in(147,148):
        for s in(-1,1):
            # Lobed fore/hindwing outlines replace the rectangular kite silhouettes.
            fore=[(.07,.09),(.20,.33),(.38,.46),(.52,.43),(.61,.31),(.62,.16),(.54,.02),(.38,-.14),(.10,-.07)]
            hind=[(.08,-.03),(.30,-.12),(.43,-.24),(.43,-.38),(.33,-.46),(.20,-.44),(.11,-.30)]
            if n==148:fore=[(x*.94,z*.77) for x,z in fore]
            sheet(m,[(s*x,.30+.024*x,z) for x,z in fore],.009,col)
            sheet(m,[(s*x,.30-.016*x,z) for x,z in hind],.009,'D8C4C5' if n==147 else 'D0C4AF')
            for x,z in fore[2:6]:rod(m,(s*.10,.314,.04),(s*x,.32,z),.0035,CREAM,sides=6)
            for j in range(3):m.ell((s*(.23+j*.10),.32,.20-j*.08),(.042,.009,.05),CREAM,rings=3,sides=8)
        m.feature('넓은 앞·뒷날개 네 장·가는 더듬이' if n==147 else '넓게 편 네 날개·굵은 몸·털 같은 짧은 더듬이')
    elif n in(149,150,156):
        if n!=149:
            for s in(-1,1):m.ell(abd+[s*.075,.025,0],(ar[0]*.61,ar[1]*1.03,ar[2]),col)
        rod(m,abd+[0,ar[1],ar[2]*.7],abd+[0,ar[1],-ar[2]*.7],.006,CREAM)
        if n==149:spots(m,abd,ar,4,DARK);m.feature('둥근 딱지날개·좌우 검은 반점·여섯 다리')
        if n==150:
            for s in(-1,1):
                pts=[head+[s*.07,.02,.08],head+[s*.18,.06,.28],head+[s*.14,.06,.46],head+[s*.06,.05,.50]];tube(m,pts,[.035,.028,.017,.006],col)
                horn(m,[pts[1],pts[1]+[-s*.09,0,.07]],.018,col)
            m.feature('큰 턱 한 쌍·길쭉한 딱지날개·여섯 다리')
        if n==156:
            horn(m,[head+[0,.07,.06],head+[0,.28,.20],head+[0,.36,.29]],.045,col);horn(m,[thor+[0,.10,.08],thor+[0,.22,.19]],.035,col);m.feature('수컷 대표형 머리뿔·가슴뿔·둥근 딱지날개')
    elif n==151:
        for s in(-1,1):
            for j in range(2):
                start=thor+[s*.05,.11,.10-j*.13];end=thor+[s*.59,.12,.18-j*.37];flipper(m,start,end,.18,'D0D8C8');rod(m,start,end,.005,CREAM)
        stripes(m,abd,ar,7,'BBCBB6',radius=.006);m.feature('네 가는 날개·큰 겹눈·길고 가는 분절 배')
    elif n==152:
        ell_between(m,thor,head,.055,.055,col);m.feature('길게 선 앞가슴·접힌 낫 앞다리·네 보행 다리·긴 배')
    elif n==153:
        m.ell((0,.19,-.095),(.035,.045,.052),col);m.feature('뚜렷한 잘록허리·둥근 배·꺾인 더듬이·여섯 다리')
    elif n in(154,155):
        for s in(-1,1):flipper(m,thor+[s*.07,.09,0],abd+[s*.07,.05,-.13],.13,col)
        if n==155:
            for s in(-1,1):horn(m,[abd+[s*.055,0,-.15],abd+[s*.10,.01,-.32]],.007,col)
        m.feature('크게 접힌 뒷다리·길쭉한 몸·두 접힌 날개' if n==154 else '긴 더듬이·큰 뒷다리·꼬리털 한 쌍')
    m.anatomy.update({'bodyPlan':'adult-insect','legCount':6,'antennaCount':2,'visibleBodyRegions':3,'wingCountRepresented':4 if n in(145,146,147,148,151) else (2 if n in(154,155) else 0)})
    # Small natural relative scales remain small; gallery automatically frames each animal.
    size={145:.027,146:.034,147:.085,148:.065,149:.011,150:.065,151:.080,152:.075,153:.010,154:.055,155:.035,156:.075}[n]
    scale_model(m,size/(1.3 if n in(147,148,151) else .90));return m
