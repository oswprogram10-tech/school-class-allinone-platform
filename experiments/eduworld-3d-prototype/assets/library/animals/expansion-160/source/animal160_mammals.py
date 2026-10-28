"""64 mammal silhouettes with body plan, appendages and markings."""
from animal160_parts import *

# Body length, shoulder height, width, coat, ear shape, tail style.
PROFILES=[
(1.15,.82,.56,CREAM,'round','short'),(1.15,.86,.40,'C7B79E','point','up'),(1.85,1.35,.72,CREAM,'round','tuft'),
(1.3,.70,.66,PINK,'point','curl'),(1.75,1.42,.57,'B7A08A','point','mane'),(1.4,1.17,.48,GREY,'long','tuft'),
(1.15,1.03,.50,CREAM,'long','short'),(1.4,1.13,.48,'C4AE95','long','short'),(.82,.64,.31,'C4AD8A','flop','up'),
(.56,.40,.24,'BCB9B3','point','cat'),(.42,.31,.26,CREAM,'long','ball'),(.18,.12,.13,'C6AA88','round','short'),
(.27,.16,.17,'C5AC91','round','none'),(.29,.23,.19,'AFB4B7','round','bush'),(.48,.20,.15,CREAM,'round','long'),
(.15,.085,.075,GREY,'round','thin'),(.23,.18,.12,'BCA286','round','bush'),(.31,.26,.16,GREY,'point','squirrel'),
(.26,.17,.18,'ACAD9B','round','short'),(.21,.12,.13,'A7A19D','none','short'),(.72,.46,.33,'B9AC96','round','bush'),
(.77,.43,.35,GREY,'round','short'),(.72,.35,.26,'AC9984','round','otter'),(.77,.45,.39,'B19A81','round','paddle'),
(1.5,1.20,.49,'C3AB8C','point','short'),(1.02,.91,.37,'C0AC91','point','short'),(1.05,.89,.39,'B9A78C','point','none'),
(1.65,1.24,.56,'BEB5A6','point','short'),(2.2,1.79,.71,'A59482','long','short'),(1.4,.92,.61,'A79888','point','tuft'),
(2.25,1.52,.87,'AE9A82','round','tuft'),(1.06,.85,.36,'B5AEA2','point','short'),(.74,.48,.26,'C7A17A','point','fox'),
(1.22,.87,.40,'A6AFB0','point','bush'),(1.67,1.10,.84,'AA927C','round','short'),(1.98,1.24,.81,CREAM,'round','short'),
(1.66,.90,.50,'CDB184','round','long'),(1.66,.94,.59,'C9B58E','round','long'),(1.18,.69,.39,'C9B899','round','long'),
(1.23,.78,.35,'CEBC96','round','long'),(3.05,2.57,1.30,'B4BAB4','round','thin'),(1.82,2.13,.73,'D1BC8C','point','tuft'),
(1.72,1.39,.59,CREAM,'point','mane'),(2.56,1.49,1.09,'B2B7AE','point','short'),(2.3,1.07,1.22,'B5AAA8','round','short'),
(2.18,1.72,.77,'CDB995','round','tuft'),(2.2,1.68,.88,'BEAB91','round','tuft'),(1.94,1.3,.91,'A99D90','round','tuft')]

HOOF=set(range(1,9))|set(range(25,33))|{42,43,46,47,48}

def quadruped(n,leg_posture=None,asset_number=None):
    L,H,W,col,ek,tk=PROFILES[n-1];m=Animal(asset_number or n)
    m.leg_posture=leg_posture or leg_posture_for(n)
    low=n in(4,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,30,33,34,35,36,37,38,39,40,44,45)
    c=vec((0,H*(.59 if low else .73),0));r=vec((W/2,H*(.32 if low else .25),L*.43))
    crouched=n in(12,13,15,16,19,20)
    if crouched:c[1]=H*.49;r[1]=H*.43
    m.ell(c,r,col,rings=8,sides=16)
    legw=min(W*.16,H*.10);footz=L*.29
    if n in(41,44,45):legw=W*.14
    for s in(-1,1):
        for front in(False,True):
            z=footz*(1 if front else -1);x=s*W*.33
            root=(s*W*.25,H*(.43 if crouched else .54 if low else .75),z*.82)
            # Neutral standing feet lie under the shoulders/hips, rather than
            # ahead of an exaggerated S-shaped chain. Folded hind feet project
            # forward from the heel, with their upper leg buried in the haunch.
            foot_z=root[2]
            if m.leg_posture=='folded-hind-rest' and not front:foot_z+=root[1]*.55
            elif m.leg_posture=='digitigrade-standing' and not front:foot_z-=H*.015
            elif m.leg_posture in('compact-rest','low-standing'):foot_z+=H*.010 if front else -H*.010
            leg(m,('front' if front else 'hind')+('.left' if s<0 else '.right'),root,(x,H*(.23 if low else .34),z),(x,0,foot_z),legw,col,n in HOOF)
            if n in(11,14,17,18) and not front:m.ell((x,H*.40,z),(W*.27,H*.32,L*.22),col)
    m.anatomy.update({'legCount':4,'bodyPlan':'quadruped','tailStyle':tk})
    # Long necked ungulates and heavy-headed species have different connected profiles.
    neck= .56 if n in(7,8) else (.95 if n==42 else (.48 if n in(46,47) else .12))
    headr=vec((W*.30,H*.185,L*.16));hc=vec((0,H*(1.04+neck),L*.43+headr[2]*.36))
    if low:hc[1]-=H*.17
    if n in(12,13,16,19,20):hc[1]=H*.78;headr=vec((W*.40,H*.32,L*.21))
    if crouched:hc[1]=H*.64;headr=vec((W*.34,H*.28,L*.18))
    if n in(35,36,44,45):hc[1]=H*.80;headr=vec((W*.34,H*.25,L*.22));hc[2]=L*.45
    if n==41:hc=vec((0,H*.90,L*.43));headr=vec((W*.40,H*.25,L*.21))
    if n in(5,6,43):headr=vec((W*.23,H*.145,L*.115))
    ell_between(m,c+[0,H*.04,L*.30],hc,W*(.22 if neck else .29),W*.26,col)
    m.head(hc,headr,CREAM if n==22 else col,rings=6,sides=12)
    if n==22:
        regions=[[(vec((s,0,0)),.96),(vec((-s,0,0)),-.47),(vec((0,0,-1)),.1)] for s in(-1,1)]
        paint_regions(m,hc,headr,regions,DARK)
    if n==37:
        regions=[]
        for s in(-1,1):
            for yy in(-.40,.12):regions.append([(vec((s,0,0)),.95),(vec((-s,0,0)),-.45),(vec((0,1,0)),yy+.065),(vec((0,-1,0)),-yy+.065),(vec((0,0,-1)),-.20)])
        paint_regions(m,hc,headr,regions,DARK)
    if n==39:spots(m,hc,headr,12,DARK)
    sn=hc+[0,-headr[1]*.38,headr[2]*.80];snr=vec((headr[0]*.79,headr[1]*.48,headr[2]*.54))
    if n in(5,6,43):
        sn=hc+vec((0,-H*.235,L*.235));snr=vec((W*.22,H*.075,L*.075))
        ell_between(m,hc+[0,H*.025,0],sn,W*.205,W*.17,col,rings=7,sides=12)
    snr=snr*face_style.muzzle_factors(m.number)
    m.ell(sn,snr,PINK if n in(4,45) else CREAM if n in(22,37) else col,rings=6,sides=12)
    if n not in HOOF and n!=41:m.ell(sn+[0,snr[1]*.25,snr[2]*.84],snr*vec((.26,.24,.14)),DARK,rings=4,sides=8)
    # A readable lower jaw and nostril pair make horse/cattle heads distinct
    # from a generic round toy muzzle; shallow mouth lines sit on the surface.
    for s in(-1,1):
        if n in HOOF or n in(4,44,45):
            m.ell(sn+[s*snr[0]*.53,snr[1]*.23,snr[2]*.77],snr*vec((.10,.13,.065)),DARK,rings=3,sides=7)
        rod(m,sn+[s*snr[0]*.67,-snr[1]*.27,snr[2]*.58],sn+[s*snr[0]*.48,-snr[1]*.34,snr[2]*.82],min(W,H)*.007,DARK,sides=6)
    for s in(-1,1):
        if ek!='none':ear(m,hc+[s*headr[0]*.85,headr[1]*.77,-headr[2]*.05],(headr[0]*.40,headr[1]*(1.45 if ek=='long' else .49),headr[0]*.22),col,'point' if ek=='long' else ek)
    root=c+[0,H*.05,-r[2]*.96]
    if tk=='ball':m.ell(root,(W*.20,W*.20,W*.20),CREAM)
    elif tk=='paddle':flipper(m,root,root+[0,-H*.55,-L*.44],W*.48,'A4988A')
    elif tk=='squirrel':tube(m,[root,root+[0,H*.48,-L*.46],root+[0,H*1.2,-L*.25],root+[0,H*1.27,L*.02]],[W*.23,W*.36,W*.32,W*.12],col)
    elif tk=='curl':
        pts=[root+vec((.05*math.sin(t),.05*(1-math.cos(t)),-L*.08*t)) for t in np.linspace(0,TAU,14)];tube(m,pts,W*.05,col)
    elif tk!='none':
        length={'short':.17,'up':.43,'tuft':.52,'mane':.60,'cat':.79,'bush':.73,'thin':.93,'fox':.82,'long':.90,'otter':.74}.get(tk,.55)*L
        thick=W*({'bush':.21,'fox':.25,'otter':.20,'mane':.15}.get(tk,.07))
        pts=[root,root+[0,-H*.12,-length*.45],root+[L*.10,H*(.22 if tk in('up','cat') else -.32),-length]]
        if tk in('mane','tuft') and n in HOOF:
            pts=[root,root+[0,-H*.27,-L*.14],root+[L*.07,-H*.72,-L*.21]]
        tube(m,pts,[thick,thick*(1.05 if tk=='fox' else .85),thick*.15],col)
        if tk in('tuft','mane','fox'):
            ell_between(m,vec(pts[-1])+(vec(pts[-2])-pts[-1])*.23,vec(pts[-1])+(vec(pts[-1])-pts[-2])*.07,thick*(.8 if tk=='fox' else .68),thick*(.8 if tk=='fox' else .68),CREAM if tk=='fox' else DARK,4,8)
    if n==1:
        for j in range(6):
            z=L*(-.33+j*.13)
            for a in(-.7,0,.7):m.ell((math.sin(a)*W*.40,H*.78+math.cos(a)*H*.20,z),(W*.24,H*.18,L*.13),CREAM,rings=4,sides=8)
        m.feature('겹친 양털 덩어리·짧은 꼬리')
    if n in(2,32):
        for s in(-1,1):horn(m,[hc+[s*headr[0]*.56,headr[1]*.8,-.03],hc+[s*headr[0]*.65,headr[1]*2,-.12],hc+[s*headr[0]*.62,headr[1]*2.2,-.22]],W*.065)
        horn(m,[sn+[0,-snr[1],0],sn+[0,-snr[1]-H*.16,-.01]],W*.09,col)
        m.feature('뒤로 굽은 뿔·턱수염')
    if n in(3,31,48):
        for s in(-1,1):horn(m,[hc+[s*headr[0]*.7,headr[1]*.5,0],hc+[s*headr[0]*1.6,headr[1]*.6,0],hc+[s*headr[0]*1.8,headr[1]*1.2,.04]],W*.07)
        if n==3:spots(m,c,r,8,'A99E91')
        if n in(31,48):m.ell((0,H*.94,-L*.16),(W*.51,H*.29,L*.29),col)
        if n==48:
            for s in(-1,1):m.ell((s*W*.42,H*.52,-.06),(W*.10,H*.40,L*.40),col)
        m.feature('넓은 이마·좌우 뿔·종별 등선과 긴 털')
    if n in(5,6,43):
        tube(m,[hc+[0,headr[1]*.6,-headr[2]*.4],hc+[0,headr[1]*.2,-headr[2]*1.1],c+[0,H*.26,L*.20]],[W*.09,W*.10,W*.08],DARK)
        m.feature('긴 주둥이·목 갈기·말형 발굽')
    if n in(7,8):m.feature('길게 올라간 목·길쭉한 귀·두툼한 몸털' if n==7 else '곧은 목·큰 체격·바나나형 귀')
    if n in(17,18):stripes(m,c,r,3,CREAM if n==17 else '8E9A9E',axis='x',radius=W*.025);m.feature('등줄과 위로 말린 부피 큰 꼬리')
    if n in(19,):
        for j in range(42):
            z=-.7+1.4*(j%7)/6;a=.25+(j//7)*.50;u=vec((math.cos(a)*math.sqrt(1-z*z),math.sin(a)*math.sqrt(1-z*z),z));p=c+r*u
            horn(m,[p,p+u*W*.23],W*.035,CREAM)
        m.feature('등과 옆면의 짧은 방사형 가시')
    if n in(20,):
        for s in(-1,1):m.ell((s*W*.65,H*.18,L*.25),(W*.36,H*.10,L*.17),PINK);m.feature('낮은 원통 몸·넓은 굴파기 앞발·작은 눈')
    if n==21:
        for s in(-1,1):m.ell(hc+[s*headr[0]*.62,headr[1]*.15,headr[2]*.58],headr*vec((.38,.23,.42)),DARK)
        m.feature('눈 주변 마스크·낮고 튼튼한 몸')
    if n in(25,26,28,29):
        for s in(-1,1):
            b=hc+[s*headr[0]*.50,headr[1]*.8,-.04];a=b+[s*W*.20,H*.39,-H*.06];tip=a+[s*W*.18,H*.21,H*.03]
            horn(m,[b,a,tip],W*.065)
            for j in range(3):horn(m,[b+(a-b)*(.4+j*.23),b+(a-b)*(.4+j*.23)+[s*W*.20,H*.17,H*.13]],W*.035)
            if n in(28,29):
                q=a+[s*W*.08,H*.02,H*.04];sheet(m,[q,q+[s*W*.44,.10,.04],q+[s*W*.40,H*.28,-.03],q+[s*W*.06,H*.30,-.06]],W*.05,CREAM)
        m.anatomy['antlerBearingRepresentative']=True;m.feature('분지된 뿔·가느다란 발굽 다리')
    if n==27:
        m.feature('뿔 없는 머리·짧은 꼬리·수컷 대표형의 작은 송곳니')
        for s in(-1,1):horn(m,[sn+[s*snr[0]*.65,0,.03],sn+[s*snr[0]*.75,-H*.11,.06]],W*.024)
    if n==30:
        for s in(-1,1):horn(m,[sn+[s*snr[0]*.9,-snr[1]*.2,0],sn+[s*snr[0]*1.2,snr[1]*.6,snr[2]*.4]],W*.05)
        tube(m,[c+[0,r[1],-L*.3],c+[0,r[1]*1.35,0],c+[0,r[1],L*.25]],W*.08,DARK);m.feature('어깨 강모·굵은 주둥이·송곳니')
    if n in(37,43):stripes(m,c,r,8,DARK,radius=W*.028);m.feature('몸통을 두르는 줄무늬·종별 체형')
    if n in(39,40):spots(m,c,r,15,DARK,n==39);m.feature('로제트 반점' if n==39 else '작은 점무늬·긴 다리·가느다란 허리')
    if n==38:
        for j in range(14):
            a=j*TAU/14;m.ell(hc+[headr[0]*.94*math.cos(a),headr[1]*.92*math.sin(a),-headr[2]*.25],(headr[0]*.48,headr[1]*.48,headr[2]*.62),'B7A07A',rings=4,sides=8)
        m.anatomy['sexRepresentation']='adult-male';m.feature('성체 수컷 갈기·굵은 앞몸·끝 털 꼬리')
    if n==41:
        for s in(-1,1):
            m.ell(hc+[s*headr[0]*.95,-headr[1]*.03,-headr[2]*.24],(W*.38,H*.26,W*.08),col)
            horn(m,[sn+[s*W*.19,-H*.04,0],sn+[s*W*.21,-H*.20,H*.28],sn+[s*W*.19,-H*.13,H*.46]],W*.055)
        tube(m,[sn+[0,0,snr[2]*.45],sn+[0,-H*.42,H*.30],sn+[0,-H*.62,H*.35],sn+[0,-H*.58,H*.51]],[W*.14,W*.105,W*.075,W*.045],col)
        m.feature('큰 부채 귀·연결된 긴 코·한 쌍 상아·기둥 다리')
    if n==42:
        spots(m,c,r,12,'B6A080');stripes(m,(0,H*1.42,L*.37),(W*.23,H*.50,W*.24),5,'B6A080',radius=W*.025)
        for s in(-1,1):horn(m,[hc+[s*W*.16,headr[1]*.8,-.04],hc+[s*W*.16,headr[1]+H*.12,-.04]],W*.035,col)
        m.feature('높이 솟은 목·짧은 골각·다각형 얼룩')
    if n==44:
        horn(m,[sn+[0,snr[1]*.5,snr[2]*.6],sn+[0,snr[1]+H*.25,snr[2]*.9]],W*.09,CREAM);m.feature('두꺼운 피부 몸통·코뿔·낮게 내민 머리')
    if n==45:m.feature('통통한 몸·짧은 다리·넓은 주둥이·위쪽 눈과 귀')
    if n in(46,47):
        for z in([-.05] if n==46 else [-L*.22,L*.18]):m.ell((0,H*.99,z),(W*.43,H*.35,L*(.28 if n==46 else .18)),col)
        m.anatomy['humpCount']=1 if n==46 else 2;m.feature('하나의 등혹' if n==46 else '분리된 두 등혹')
    if n==40:
        for s in(-1,1):
            pp=[]
            for unit in((s*.68,.10,.73),(s*.60,-.30,.74),(s*.52,-.60,.61)):
                point=hc+headr*norm(unit);point=face_style.surface_point(m,point,(s*.15,0,.99),headr[2]*.95)
                pp.append(point+vec((0,0,headr[2]*.008)))
            tube(m,pp,headr[0]*.035,DARK,sides=6)
        m.feature('얼굴의 검은 눈물선')
    if n==48:m.ell(hc+[0,headr[1]*.72,0],headr*vec((.78,.32,.58)),'9E9385',rings=5,sides=10)
    eyes(m,hc,headr)
    m.ref('body-centre',c,'body-reference');m.ref('head',hc,'head-reference')
    if not m.design:m.feature({'flop':'접힌 귀·연결된 네 다리','long':'긴 귀·종별 머리 비율'}.get(ek,'종별 몸 비율·귀·주둥이·꼬리'))
    return m

def special(n):
    if n==52:
        m=quadruped_proxy(n,.75,.29,.29,GREY)
        c=vec((0,.23,0));r=vec((.19,.17,.34));m.ell(c,r,'B9B3A5');stripes(m,c,r,7,'D5CDBB',radius=.012)
        m.feature('등의 단단한 띠 갑옷·가늘어지는 꼬리');return m
    if n==53:
        m=quadruped_proxy(n,1.05,.54,.34,'B7B3A8');tube(m,[(0,.55,.46),(0,.47,.76),(0,.43,1.02)],[.14,.08,.025],GREY)
        m.ell((0,.27,-.75),(.23,.24,.46),'B8A897');m.feature('길고 가는 원추 주둥이·큰 털 꼬리');return m
    if n==54:
        m=quadruped_proxy(n,.70,.34,.36,'B5AAA0')
        for j in range(56):
            z=-.26+(j%8)*.075;a=.22+(j//8)*.45;p=vec((.17*math.cos(a),.31+.13*math.sin(a),z));u=vec((math.cos(a),math.sin(a),-.3))
            horn(m,[p,p+u*.24],.015,CREAM if j%2 else '8B9394')
        m.feature('뒤로 뻗은 긴 가시·짧은 다리');return m
    m=Animal(n)
    if n==55:
        m.placement_mode='flight';m.ell((0,.25,0),(.08,.18,.11),BROWN);hc=(0,.42,.08);m.head(hc,(.08,.08,.07),BROWN);eyes(m,hc,(.08,.08,.07),front=True)
        for s in(-1,1):
            ear(m,vec(hc)+[s*.07,.07,0],(.035,.08,.02),BROWN)
            shoulder=vec((s*.04,.34,0));elbow=vec((s*.22,.35,-.04));wrist=vec((s*.35,.36,.09))
            fingers=[vec((s*.52,.31,.15)),vec((s*.50,.20,-.05)),vec((s*.36,.10,-.18)),vec((s*.20,.08,-.18))]
            for end in fingers:rod(m,wrist,end,.009,CREAM)
            sheet(m,[shoulder,wrist,fingers[0],fingers[1],fingers[2],fingers[3],vec((s*.05,.12,-.10))],.008,'B8AAA1')
            tube(m,[shoulder,elbow,wrist],[.016,.012,.009],BROWN);rod(m,(s*.03,.13,-.04),(s*.07,.07,-.15),.014,BROWN)
        m.anatomy.update({'wingCount':2,'hindLegCount':2,'bodyPlan':'bat-membrane-wings'});m.feature('손가락 지지 막날개·큰 귀·두 뒷다리');m.ref('flight-centre',(0,.26,0),'flight-centre');return m
    # Upright, seated or hanging body plans, independent of quadruped template.
    configs={49:('C3AE93',(.25,.45,.26),.68,(.13,.18,.16),1.17),50:('B8BEBD',(.25,.30,.22),.36,(.20,.20,.18),.79),51:('B5AEA1',(.20,.28,.30),.63,(.14,.14,.14),.52),56:('BAAA95',(.19,.28,.16),.43,(.15,.16,.14),.86)}
    col,br,by,hr,hy=configs[n];m.ell((0,by,0),br,col);hc=vec((0,hy,.15));m.head(hc,hr,col);eyes(m,hc,hr,front=True)
    for s in(-1,1):
        ear(m,hc+[s*hr[0]*.92,hr[1]*.47,0],(hr[0]*.50,hr[1]*(1.5 if n==49 else .60),hr[0]*.25),col,'point' if n==49 else 'round')
        if n==51:
            tube(m,[(s*.16,.73,-.10),(s*.30,.94,.03),(s*.20,1.14,.15)],[.06,.045,.035],col)
            tube(m,[(s*.13,.47,-.19),(s*.24,.74,-.35),(s*.16,1.13,-.40)],[.07,.05,.035],col)
            for z in(.15,-.40):
                for j in range(3):horn(m,[(s*.16+j*.025,1.13,z),(s*.16+j*.025,1.18,z+.04),(s*.16+j*.025,1.12,z+.08)],.009,CREAM)
                m.ref('grip.'+str(s)+'.'+str(z),(s*.18,1.17,z),'hanging-grip')
            m.placement_mode='hanging'
        else:
            armstart=(s*br[0]*.7,by+br[1]*.6,.04);armend=(s*.17,by-br[1]*.15,.28)
            tube(m,[armstart,(s*.23,by,.18),armend],[.055,.045,.035],col);m.ell(armend,(.045,.045,.06),col)
            leg(m,'hind.'+str(s),(s*br[0]*.7,by-br[1]*.4,0),(s*.26,.18,.08),(s*.19,0,.22),.10 if n==49 else .07,col)
    if n==49:
        tube(m,[(0,.42,-.15),(0,.15,-.55),(0,.06,-.96)],[.14,.08,.018],col);m.feature('큰 뒷다리·긴 지지 꼬리·작은 앞팔·긴 귀')
    elif n==50:
        m.ell(hc+[0,-.025,.165],(.07,.095,.05),DARK);m.feature('둥근 털 귀·큰 코·앉은 자세')
    elif n==51:m.feature('매달린 네 팔다리·갈고리 발톱·짧은 목')
    else:
        tube(m,[(0,.26,-.11),(0,.15,-.48),(.28,.34,-.54),(.29,.56,-.44)],[.035,.03,.026,.014],col);m.feature('긴 꼬리 원숭이 대표형·앉은 자세·손발')
    m.anatomy.update({'forelimbCount':2,'hindLegCount':2,'bodyPlan':'hanging' if n==51 else 'seated-biped'})
    return m

def quadruped_proxy(n,L,H,W,col):
    # Explicit helper independent of the numbered 48-profile table.
    PROFILES.append((L,H,W,col,'round','thin'))
    try:m=quadruped(len(PROFILES),leg_posture=leg_posture_for(n),asset_number=n)
    finally:PROFILES.pop()
    m.number=n;m.design=[];return m

def marine(n):
    m=Animal(n)
    if n in(62,63):
        sea_lion=n==63;L=1.7 if sea_lion else 1.3;c=vec((0,.34,0));r=vec((.29,.31,L*.43));m.ell(c,r,GREY if sea_lion else 'BBC4BF')
        hc=vec((0,.83 if sea_lion else .53,L*.40));hr=vec((.19,.22,.22))
        ell_between(m,c+[0,.12,L*.22],hc,.19,.21,GREY);m.head(hc,hr,GREY);eyes(m,hc,hr)
        for s in(-1,1):
            flipper(m,(s*.20,.28,L*.20),(s*.53,.035,L*.17),.22,GREY)
            flipper(m,(s*.07,.20,-L*.35),(s*.22,.02,-L*.62),.20,GREY)
            if sea_lion:ear(m,hc+[s*.18,.05,-.08],(.035,.065,.025),GREY)
        m.feature('귀바퀴·세운 가슴·긴 앞지느러미' if sea_lion else '귀바퀴 없는 둥근 머리·짧은 앞지느러미·뒤쪽 뒷지느러미');m.anatomy.update({'foreFlipperCount':2,'hindFlipperCount':2});return m
    if n==64:
        m.placement_mode='water-surface';m.ell((0,.32,0),(.23,.21,.45),'B5A794');hc=vec((0,.36,.48));hr=(.18,.17,.17);m.head(hc,hr,CREAM);eyes(m,hc,hr,front=True)
        for s in(-1,1):
            tube(m,[(s*.17,.36,.15),(s*.19,.48,.08),(s*.08,.52,.09)],[.07,.05,.04],BROWN)
            flipper(m,(s*.10,.27,-.32),(s*.22,.30,-.61),.16,BROWN)
            ear(m,hc+[s*.15,.07,-.04],(.04,.05,.03),BROWN,'round')
        tube(m,[(0,.29,-.40),(0,.24,-.70)],[.065,.012],BROWN);m.ref('water-surface',(0,.32,0),'waterline');m.feature('배를 위로 향한 부유 자세·가슴에 모은 앞발·넓은 뒷발');return m
    length={57:2.5,58:6,59:4,60:12,61:22}[n];col={57:'A7BDC4',58:'667780',59:CREAM,60:'99ACB4',61:'A6BCC8'}[n]
    # Design in a two-unit frame, then apply actual relative length once.
    m.placement_mode='underwater';c=vec((0,.50,0));r=vec({57:(.24,.24,.75),58:(.29,.30,.80),59:(.25,.28,.74),60:(.28,.29,.87),61:(.25,.23,.95)}[n]);m.ell(c,r,col,rings=8,sides=16)
    m.ell((0,.48,.57),(.26 if n in(60,61) else .23,.19 if n==61 else .23,.47 if n==61 else .38),col)
    if n==57:m.ell((0,.43,.94),(.10,.065,.23),col)
    elif n==59:m.ell((0,.60,.70),(.22,.22,.25),col)
    else:m.ell((0,.43,.81),(.21,.16,.25),col)
    for s in(-1,1):
        eyeside=(s*.185,.54,.75);m.eye(eyeside,(.018,.018,.018),(s*.95,.10,.30))
        flipper(m,(s*.18,.43,.30),(s*(.70 if n==60 else .48),.19,-.02),.17,col)
    tube(m,[(0,.49,-.59),(0,.47,-.97),(0,.48,-1.13)],[.16,.09,.05],col)
    for s in(-1,1):sheet(m,[(0,.48,-1.08),(s*.26,.48,-1.17),(s*.49,.48,-1.36),(s*.29,.48,-1.32),(s*.045,.48,-1.23)],.018,col)
    if n!=59:
        if n in(60,61):sheet(m,[(0,.67,-.45),(0,.81 if n==60 else .76,-.54),(0,.65,-.68)],.027,col)
        else:sheet(m,[(0,.69,-.12),(0,1.17 if n==58 else .89,-.21),(0,.69,-.45)],.035,col)
    for x in([-.022,.022] if n in(60,61) else [0]):m.ell((x,.704,.50),(.014,.005,.024),DARK,2,rings=3,sides=8)
    if n==58:
        m.ell((0,.31,.25),(.19,.08,.64),CREAM)
        for s in(-1,1):m.ell((s*.219,.59,.66),(.015,.061,.105),CREAM)
    if n in(60,61):
        for x in(-.10,-.05,0,.05,.10):rod(m,(x,.30,.70),(x,.25,.03),.005,CREAM)
    m.anatomy.update({'pectoralFinCount':2,'tailFlukePlane':'horizontal-XZ','dorsalFinCount':0 if n==59 else 1,'blowholeCountRepresented':2 if n in(60,61) else 1})
    m.ref('swim-centre',c,'swim-centre');m.ref('blowhole',(0,.72,.55),'anatomical-reference');m.feature('수평 꼬리지느러미·한 쌍 가슴지느러미·종별 머리와 등지느러미')
    scale_model(m,length/2.62);return m

def mammal(n):return quadruped(n) if n<=48 else (special(n) if n<=56 else marine(n))
