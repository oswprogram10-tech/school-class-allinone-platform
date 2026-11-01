"""32 bird silhouettes, legs, wings, beaks and plumage cues."""
from animal160_parts import *

# Relative body length, leg height, neck extension, body colour, beak length.
PROFILES=[(.40,.15,.04,'D0B896',.07),(.47,.12,.04,CREAM,.12),(.67,.26,.30,CREAM,.14),(.70,.25,.09,'B3A394',.10),
(.65,.30,.26,'92B3AB',.08),(.32,.10,.05,'B0BBC0',.045),(.14,.045,.01,'C4B599',.035),(.41,.13,.05,'7F959D',.065),
(.26,.08,.03,'B5B7AE',.05),(.15,.05,.01,'C9C5A4',.032),(.12,.04,.01,'B0C69B',.026),(.24,.08,.025,'ACB6B3',.09),
(.29,.075,.02,'ACB8B7',.055),(.22,.075,.025,'A1AFB3',.045),(.24,.08,.03,'D2C68A',.05),(.43,.15,.04,'7D9097',.09),
(.60,.65,.48,'ADBCC1',.26),(.51,.57,.43,CREAM,.22),(.66,.68,.45,CREAM,.29),(.70,.73,.56,CREAM,.24),
(.43,.11,.08,'B5B7A0',.11),(.91,.30,.55,CREAM,.16),(.44,.17,.05,CREAM,.10),(.22,.15,.03,'BFB6A0',.18),
(1.05,.85,.63,'9FA8A8',.17),(.55,.09,.12,'7E949E',.12),(.75,.22,.08,'A8A99D',.16),(.38,.13,.05,'A2B2B6',.075),
(.40,.11,.01,'B9B3A0',.065),(.33,.10,.03,'A6BE9B',.095),(.47,.17,.09,'A5B3A5',.29),(.58,.65,.60,'D9B4B7',.16)]

def bird(n):
    j=n-65;L,legH,neck,col,beak=PROFILES[j];m=Animal(n)
    upright=n in(89,90,93);cy=legH+L*(.48 if upright else .38);br=vec((L*.25,L*(.43 if upright else .27),L*(.30 if upright else .47)));bc=vec((0,cy,0))
    m.ell(bc,br,col,rings=8,sides=16)
    hc=vec((0,cy+br[1]*.65+neck,L*.34));hr=vec((L*.17,L*.18,L*.18))
    if n==93:hr=vec((L*.27,L*.25,L*.22));hc[2]=L*.20
    if n==90:hc[2]=L*.22
    if neck:
        if n in(81,82,86,96):
            tube(m,[bc+[0,br[1]*.20,br[2]*.55],hc+[0,-neck*.78,-L*.06],hc+[0,-neck*.34,-L*.15],hc],[L*.12,L*.085,L*.066,L*.09],col,sides=10)
        else:tube(m,[bc+[0,br[1]*.25,br[2]*.45],hc+[0,-neck*.45,-L*.08],hc],[L*.12,L*(.065 if n in(83,84,89) else .10),L*.10],col,sides=10)
    m.head(hc,hr,'779C84' if n==85 else col,rings=7,sides=14)
    if n in(71,72,74,76,80,93):
        if n in(71,74):
            paint_regions(m,hc,hr,[[(vec((0,-1,0)),-.30)]],'86705C' if n==71 else DARK)
            for s in(-1,1):m.ell(hc+[s*hr[0]*.80,-hr[1]*.09,hr[2]*.36],hr*vec((.17,.38,.40)),CREAM,rings=4,sides=8)
        if n==72:
            paint_regions(m,bc,br,[[(vec((0,1,0)),-.06)]],CREAM)
    if n!=93:eyes(m,hc,hr)
    # Beak is a solid tapered triangular wedge, not an unrelated floating cone.
    b0=hc+[0,-hr[1]*.12,hr[2]*.70];bw=L*(.12 if n in(66,67,85,86,95) else .07);bh=L*(.035 if n in(66,67,85,86) else .065)
    if n==95:bh=L*.15;bw=L*.14
    if n==95:
        sections=[]
        for zz,ww,hh,dy in [(0,bw*.85,bh*.72,0),(beak*.30,bw,bh,beak*.02),(beak*.75,bw*.66,bh*.82,-beak*.01),(beak,bw*.12,bh*.20,-beak*.08)]:
            sections.append([b0+vec((x,dy+y,zz)) for x,y in [(-ww,-hh*.5),(ww,-hh*.5),(ww,hh*.5),(-ww,hh*.5)]])
        for aa,bb in zip(sections,sections[1:]):
            for k in range(4):m.face([aa[k],aa[(k+1)%4],bb[(k+1)%4],bb[k]],'D6BB85',0,b0+[0,0,beak*.4])
        m.face(sections[-1],'B99C72',0,b0)
    elif n==96:
        tube(m,[b0,b0+[0,-beak*.15,beak*.60],b0+[0,-beak*.65,beak*.85]],[bw,bw*.75,bw*.25],PINK);m.ell(b0+[0,-beak*.55,beak*.81],(bw*.45,beak*.10,bw*.5),DARK)
    elif n in(91,92,94):
        tube(m,[b0,b0+[0,.01,beak*.65],b0+[0,-beak*.36,beak*.79]],[bw,bw*.65,bw*.13],GOLD)
    else:sheet(m,[b0+[-bw,0,0],b0+[bw,0,0],b0+[0,0,beak]],bh,GOLD if n!=95 else 'D6BB85')
    # Resting folded wings and layered tail: exact span varies by bird profile.
    for s in(-1,1):
        wing=bc+vec((s*br[0]*.87,.02,-L*.07));wr=vec((L*.07,L*.19,L*.34))
        if n==90:
            ell_between(m,bc+[s*br[0]*.90,L*.16,0],bc+[s*L*.42,-L*.31,-L*.12],L*.055,L*.11,'8D9FA5',rings=6,sides=10)
        else:
            m.ell(wing,wr,CREAM if n in(66,67,82,83,84,86,87) else ('8D9FA5' if n in(70,72,76,80) else col),rings=4,sides=9)
            for k in range(3):rod(m,wing+[s*wr[0]*.45,-L*.06,-L*.02+k*L*.04],wing+[s*wr[0]*.75,-L*.13,-L*.24+k*L*.04],L*.008,CREAM)
        foot=vec((s*L*.17,0,L*.05));hip=bc+[s*L*.13,-br[1]*.58,0];ankle=foot+[0,max(.018,L*.04),0]
        tube(m,[hip,(s*L*.17,legH*.53,-L*.07),ankle],[L*.042,L*.025,L*.02],PINK if n==96 else GOLD)
        toes_bird(m,foot,L*.17,n in(66,67,85,86,87,90),2 if n in(76,77,89,94) else 3,GOLD,rear=0 if n==89 else (2 if n in(76,77,94) else 1))
        m.ref('foot.'+str(s),foot,'ground-contact')
    tailL=L*(1.03 if n in(72,94) else .40);root=bc+[0,-br[1]*.10,-br[2]*.72]
    for s in(-1,0,1):flipper(m,root+[s*L*.055,0,0],root+[s*L*.10,-L*.09,-tailL],L*.14,col)
    if n==65:
        for j in range(4):m.ell(hc+[0,hr[1]*.92+j*L*.026,-L*.06+j*L*.025],(L*.035,L*.07,L*.045),'D3A29A',rings=3,sides=7)
        m.ell(b0+[0,-L*.09,-L*.01],(L*.04,L*.07,L*.035),'D3A29A');m.feature('닭 볏·턱살·짧은 부리·접은 날개')
    if n in(68,69):
        # Spread display tail, raised behind the body, one adult male representative.
        base=bc+[0,.04,-br[2]*.84];rad=L*(1.30 if n==69 else .75)
        for k in range(13):
            a=math.pi*.10+math.pi*.8*k/12;end=base+vec((rad*math.cos(a),rad*math.sin(a),-L*.08))
            flipper(m,base,end,L*.17,'A2BCAD' if n==69 else 'AFA590')
            if n==69:
                m.ell(end,(L*.045,L*.07,L*.015),'CDBE8D');m.ell(end+[0,0,L*.015],(L*.022,L*.04,L*.009),'789C9F')
        m.anatomy['sexRepresentation']='adult-male-display';m.feature('눈 무늬 부채 꼬리' if n==69 else '부채 꼬리·노출된 목과 턱살')
        if n==68:m.ell(hc+[0,-hr[1]*.75,.02],(L*.065,L*.14,L*.07),PINK)
    if n==71:
        for s in(-1,1):m.ell(hc+[s*hr[0]*.65,hr[1]*.10,hr[2]*.65],(L*.04,L*.025,L*.02),DARK)
        m.feature('짧고 굵은 씨앗 부리·뺨 반점·작은 몸')
    if n in(72,76,80):m.feature({72:'긴 꼬리·밝은 배·대비되는 접은 날개',76:'긴 끌형 부리·꼬리 지지 깃·머리의 붉은 표식',80:'큰 검은 부리·넓은 몸·짧은 부채 꼬리'}[n])
    if n==76:m.ell(hc+[0,hr[1]*.85,-hr[2]*.25],hr*vec((.55,.22,.6)),PINK)
    if n in(73,74,75,77,78,79):
        if n==75:
            for s in(-1,1):m.ring3(hc+[s*hr[0]*.84,hr[1]*.14,hr[2]*.60],L*.027,L*.006,CREAM,axis='x',segments=12)
        if n==74:m.ell(hc+[0,-hr[1]*.6,hr[2]*.5],hr*vec((.65,.46,.56)),DARK)
        if n==73:ear(m,hc+[0,hr[1]*.9,-.02],(L*.05,L*.09,L*.02),col)
        if n==77:stripes(m,bc,br,6,'CBD0C3',radius=L*.009)
        if n==78:spots(m,bc,br,8,CREAM)
        m.feature({73:'짧은 볏·길쭉한 몸·뺨의 갈색 패치',74:'검은 머리와 턱·밝은 배·짧은 부리',75:'올리브색 몸·흰 눈테',77:'가로 무늬 몸·긴 꼬리·가느다란 부리',78:'짧은 꼬리·밝은 점무늬·곧은 부리',79:'노란 몸·어두운 날개·긴 부리'}[n])
    if n==73:
        for s in(-1,1):m.ell(hc+[s*hr[0]*.78,-hr[1]*.20,hr[2]*.35],hr*vec((.2,.3,.4)),'C3A58B')
    if n in(81,82,83,84,88,96):m.feature('긴 정강이·종별 길이의 목·물가 관찰 부리')
    if n in(83,84):m.ell(hc+[0,hr[1]*.94,0],hr*vec((.55,.15,.50)),PINK)
    if n==85:m.feature('수컷 대표형 녹색 머리·넓은 부리·물갈퀴')
    if n==86:m.feature('굽은 긴 목·큰 흰 몸·물갈퀴')
    if n==87:m.feature('흰 몸·회색 날개·곧은 부리·물갈퀴')
    if n==89:m.feature('두 발가락·긴 맨다리·긴 목·큰 달리기 몸통')
    if n==90:
        m.ell(bc+[0,0,br[2]*.75],br*vec((.78,.83,.33)),CREAM);m.feature('곧게 선 몸·밝은 배·짧은 다리·지느러미형 날개')
    if n in(91,92):m.feature('굽은 갈고리 부리·튼튼한 발톱·접힌 맹금 날개')
    if n==93:
        for s in(-1,1):m.ell(hc+[s*hr[0]*.38,0,hr[2]*.65],hr*vec((.48,.76,.20)),CREAM)
        eyes(m,hc,hr,front=True);m.feature('정면 눈·둥근 얼굴판·짧은 갈고리 부리')
    if n==94:m.feature('굵게 굽은 부리·긴 꼬리·발로 딛은 열대 조류')
    if n==95:m.feature('큰 부리·짧은 목·넓은 발·큰부리새 대표형')
    if n==96:m.feature('아래로 꺾인 부리·분홍 깃·긴 목과 다리')
    if not m.design:m.feature('종별 목·부리·접은 날개·발 비율')
    m.anatomy.update({'legCount':2,'wingCount':2,'frontToesPerFoot':2 if n in(76,77,89,94) else 3,'rearToesPerFoot':0 if n==89 else (2 if n in(76,77,94) else 1),'rearToeRepresented':n!=89,'bodyPlan':'bird'})
    m.ref('body-centre',bc,'body-reference');m.ref('head',hc,'head-reference');return m
