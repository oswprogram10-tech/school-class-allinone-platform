"""Six original fictional mascot families, two connected static designs each."""
from character132_parts import *

def face(m,p,spread=.065):
    x,y,z=p
    for s in(-1,1):
        m.ell((x+s*spread,y,z),(.022,.029,.013),IVORY,2,rings=3,sides=7)
        m.ell((x+s*spread,y,z+.011),(.011,.018,.006),DARK,2,rings=3,sides=6)
        m.anchor('eye.'+('left' if s<0 else 'right'),(x+s*spread,y,z+.018),kind='face-reference',normal=[0,0,1])
    m.line([(x-.03,y-.065,z-.004),(x,y-.075,z+.004),(x+.03,y-.065,z-.004)],.004,DARK,2,5)

def feet(m,w=.13,spacing=.11,y=.05):
    for s in(-1,1):
        m.ell((s*spacing,y,.055),(w*.55,y,.115),DARK,rings=5,sides=12)
        rod(m,(s*spacing,y*1.6,0),(s*spacing,.36,0),.037,FRAME)
    m.anchor('feet',(0,0,.055),kind='ground-contact')

def arms(m,shoulders,hands):
    for i,(a,b) in enumerate(zip(shoulders,hands)):
        a,b=vec(a),vec(b);elbow=(a+b)/2+vec(((-1 if i==0 else 1)*.025,-.045,0))
        limb(m,a,elbow,.067,FRAME);limb(m,elbow,b,.054,FRAME)
        m.ell(b,(.042,.055,.035),IVORY,rings=5,sides=10)
        m.anchor('grip.'+('left' if i==0 else 'right'),list(b),kind='hand-grip-reference')

def mascot(m,k):
    v=m.v
    if k==0:
        if v==0:
            feet(m);m.box((0,.49,0),(.41,.38,.28),m.paint)
            rod(m,(0,.64,0),(0,.74,0),.045)
            m.box((0,.88,0),(.48,.30,.34),IVORY);face(m,(0,.90,.182))
        else:
            for s in(-1,1):m.cyl((s*.15-.035,.10,0),(s*.15+.035,.10,0),.10,DARK,1,12)
            m.box((0,.20,0),(.39,.12,.28),FRAME)
            m.ell((0,.48,0),(.23,.28,.17),m.paint,rings=6,sides=12)
            m.ell((0,.87,0),(.26,.21,.19),IVORY,rings=6,sides=12);face(m,(0,.90,.191))
            m.anchor('feet',(0,0,0),kind='ground-contact')
        hands=[(-.34,.54,.07),(.38,.79 if v else .55,.06)]
        arms(m,[(-.20,.55,0),(.20,.55,0)],hands)
        rod(m,(0,1.02,0),(0,1.20,0),.012);m.ell((0,1.22,0),(.045,.045,.045),m.paint,rings=4,sides=8)
        for j in range(2+v):m.box((-.09+j*.09,.49,.151),(.045,.045,.018),IVORY)
        m.feature('다리형 로봇' if not v else '바퀴형 둥근 로봇')
    elif k==1:
        feet(m,.16,.12,.06)
        m.ell((0,.43,0),(.235,.29,.205),m.paint,rings=6,sides=12)
        m.ell((0,.83,.015),(.245,.23,.205),IVORY,rings=6,sides=12)
        for s in(-1,1):
            x=s*.105;m.ell((x,1.19 if v==0 else 1.14,.005),(.067,.22 if v==0 else .18,.057),IVORY,rings=5,sides=10)
            m.ell((x,1.20 if v==0 else 1.15,.055),(.033,.15 if v==0 else .12,.009),m.paint,rings=4,sides=8)
        face(m,(0,.86,.216),.073)
        m.ell((0,.815,.226),(.025,.019,.015),m.paint,rings=3,sides=7)
        hands=[(-.17,.55,.235),(.17,.55,.235)]
        arms(m,[(-.19,.60,0),(.19,.60,0)],hands)
        if v:board(m,(0,.59,.25),.27,.22,IVORY,'map')
        else:book(m,(0,.58,.25),.27,.22)
        m.box((0,.47,-.23),(.26,.28,.12),m.paint)
        for s in(-1,1):rod(m,(s*.11,.60,-.23),(s*.14,.66,.02),.014,IVORY,0)
        m.feature('책을 든 긴 귀 안내자' if not v else '지도를 든 짧아진 귀 안내자')
    elif k==2:
        feet(m,.17,.13,.055)
        m.ell((0,.43,0),(.27,.33,.21),m.paint,rings=6,sides=12)
        m.ell((0,.84,.015),(.28,.23,.235),IVORY,rings=6,sides=12);face(m,(0,.87,.25),.079)
        m.cyl((0,1.015,.005),(0,1.055,.005),.315,WOOD,0,14)
        m.ell((0,1.07,-.01),(.22,.10,.18),WOOD,rings=4,sides=10)
        hands=[(-.35,.57,.11),(.38,.72 if v else .56,.11)]
        arms(m,[(-.24,.61,0),(.24,.61,0)],hands)
        if v:
            rod(m,hands[1],(.43,.015,.16),.018,WOOD,0)
            board(m,vec(hands[0])+[0,.07,.02],.22,.20,IVORY,'map')
        else:
            m.box((0,.46,-.23),(.28,.28,.12),FRAME)
            for s in(-1,1):rod(m,(s*.11,.60,-.24),(s*.16,.67,.02),.014,FRAME)
            m.star((0,.47,.222),.09,WOOD,.025)
        m.feature('배낭·별 표식 도우미' if not v else '등산 지팡이·지도 도우미')
    elif k==3:
        feet(m,.13,.10,.05)
        if v==0:
            for s in(-1,1):
                m.box((s*.115,.47,0),(.22,.49,.13),m.paint)
                m.box((s*.115,.47,.074),(.19,.43,.023),IVORY)
            rod(m,(0,.23,0),(0,.72,0),.023,FRAME)
        else:
            m.box((0,.47,0),(.40,.49,.13),m.paint)
            m.box((0,.47,.077),(.32,.40,.023),IVORY)
        m.ell((0,.86,.015),(.15,.15,.135),IVORY,rings=5,sides=10);face(m,(0,.885,.153),.045)
        for s in(-1,1):
            m.box((s*.36,.52,-.015),(.34,.28,.024),IVORY)
            rod(m,(s*.18,.47,-.02),(s*.38,.52,-.02),.016,m.paint,0)
            for j in range(3+v):m.box((s*.36,.43+j*.06,.001),(.27,.009,.010),m.paint)
        hands=[(-.29,.39,.12),(.30,.61 if v else .40,.12)]
        arms(m,[(-.19,.60,.01),(.19,.60,.01)],hands)
        m.feature('열린 책 몸통·페이지 날개' if not v else '닫힌 책 몸통·겹친 페이지 날개')
    elif k==4:
        feet(m,.13,.10,.05)
        if not v:
            m.cyl((0,.16,0),(0,.50,0),.17,WOOD,0,14,r1=.23)
            m.ell((0,.70,0),(.23,.23,.20),m.paint,rings=6,sides=12);face(m,(0,.73,.200),.06)
            shoulders=[(-.20,.57,0),(.20,.57,0)];root=(0,.91,0)
        else:
            m.ell((0,.47,0),(.26,.32,.21),m.paint,rings=6,sides=12);face(m,(0,.55,.204),.065)
            shoulders=[(-.22,.52,0),(.22,.52,0)];root=(0,.76,0)
        hands=[(-.34,.44,.06),(.35,.65 if v else .44,.06)]
        arms(m,shoulders,hands)
        rod(m,root,(0,1.06,0),.018,'8EAC89',0)
        m.leaf((0,1.02,0),(-.24,1.15,.02),.08,'9FBF94')
        m.leaf((0,1.02,0),(.24,1.17,-.01),.08,'84AD89')
        m.feature('화분 몸통 새싹 친구' if not v else '씨앗 몸통 새싹 친구')
    else:
        feet(m,.14,.12,.05)
        m.ell((0,.58,0),(.30,.26,.195),IVORY,rings=6,sides=12)
        for s in(-1,1):m.ell((s*.255,.58,-.015),(.21,.19,.18),IVORY,rings=5,sides=10)
        if v:m.ell((.10,.79,-.015),(.16,.15,.16),IVORY,rings=5,sides=10)
        face(m,(0,.625,.193),.075)
        hands=[(-.54,.48,.02),(.55,.72 if v else .48,.02)]
        arms(m,[(-.38,.56,0),(.38,.56,0)],hands)
        if v:
            q=vec(hands[1]);rod(m,q,q+[0,.24,0],.012,WOOD,0);m.star(q+[0,.27,0],.09,m.paint,.025)
        else:
            for j in range(3):m.ell((-.095+j*.095,.46,.185),(.026,.035,.016),SHIRTS[j],2,rings=3,sides=6)
        m.feature('색 방울 표식 구름' if not v else '별 지팡이 구름')
    m.anchor('interaction',(0,.68,.60),kind='interaction-reference',forward=[0,0,1])
    m.feature('독자 창작 정적 마스코트')
