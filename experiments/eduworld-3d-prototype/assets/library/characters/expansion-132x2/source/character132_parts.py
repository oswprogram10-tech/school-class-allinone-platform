"""Friendly original low-poly people with connected body, garment and prop parts."""
import math
import numpy as np
from world_common import Asset,vec,TAU

IVORY='EEE7D8';FRAME='9CAFB5';DARK='586C7A';WOOD='CCAE87';GLASS='B9D9DF'
SKINS=['E7BC99','C99573','A9785D','EBCDB0','BA8C71','D8AC8C']
HAIRS=['61534C','8B6A50','4E4B48','A58B70','716C64']
SHIRTS=['B5CBD3','C1CCA9','D6BAC8','C1BDDA','D7C398','B1CCC3']

class Person(Asset):
    def __init__(self,number,v):
        super().__init__(v);self.number=number;self.v=v;self.skin=SKINS[(number+v*3)%len(SKINS)]
        self.paint=SHIRTS[(number//6+v*2)%len(SHIRTS)];self.hair=HAIRS[(number+v*2)%len(HAIRS)];self.design=[];self.joints={}
    def feature(self,text):
        if text not in self.design:self.design.append(text)

def rod(m,a,b,r=.014,color=FRAME,mat=1):m.cyl(a,b,r,color,mat,7)
def beam(m,a,b,w=.04,color=FRAME,mat=0):m.beam(a,b,w,color=color,mat=mat)

def limb(m,a,b,w,color,mat=0):
    """Tapered garment/limb with a rounded connected joint, rather than a bar."""
    a,b=vec(a),vec(b)
    m.cyl(a,b,w*.54,color,mat,10,r1=w*.40)
    m.ell(a,(w*.53,w*.54,w*.51),color,mat,rings=4,sides=10)
    m.ell(b,(w*.41,w*.43,w*.40),color,mat,rings=4,sides=10)

def head(m,style=0):
    m.cyl((0,1.29,0),(0,1.41,0),.061,m.skin,0,9)
    m.ell((0,1.52,0),(.179,.193,.157),m.skin,rings=6,sides=12)
    for s in(-1,1):m.ell((s*.173,1.515,-.005),(.035,.052,.033),m.skin,rings=4,sides=8)
    # A dome plus posterior hair leaves eye and mouth surfaces uncovered.
    n=12;rings=[]
    for phi in np.linspace(.18,math.pi/2,5):
        rings.append([vec((.184*math.cos(phi)*math.cos(a),1.535+.198*math.sin(phi),.164*math.cos(phi)*math.sin(a)-.018)) for a in np.linspace(0,TAU,n,endpoint=False)])
    for i in range(4):
        for j in range(n):m.face([rings[i][j],rings[i][(j+1)%n],rings[i+1][(j+1)%n],rings[i+1][j]],m.hair,0,(0,1.50,-.01))
    if style==1:
        m.ell((0,1.54,-.166),(.12,.14,.065),m.hair,rings=4,sides=10)
        m.ell((.02,1.49,-.235),(.072,.14,.068),m.hair,rings=4,sides=8)
    elif style==2:
        for s in(-1,1):m.ell((s*.159,1.51,-.055),(.045,.143,.095),m.hair,rings=4,sides=8)
        m.ell((0,1.51,-.141),(.135,.13,.045),m.hair,rings=4,sides=8)
    elif style==3:
        for j in range(7):
            a=j*math.pi/6;m.ell((.12*math.cos(a),1.66,.09*math.sin(a)-.04),(.07,.073,.07),m.hair,rings=3,sides=7)
    for s in(-1,1):
        m.ell((s*.054,1.542,.155),(.022,.027,.012),IVORY,2,rings=3,sides=7)
        m.ell((s*.054,1.541,.166),(.011,.016,.006),DARK,2,rings=3,sides=6)
        m.anchor('eye.'+('left' if s<0 else 'right'),(s*.054,1.541,.173),kind='face-reference',normal=[0,0,1])
    m.ell((0,1.482,.160),(.020,.033,.025),m.skin,rings=4,sides=8)
    m.line([(-.030,1.435,.143),(0,1.427,.148),(.030,1.435,.143)],.004,DARK,2,sides=6)
    for s in(-1,1):m.line([(s*.032,1.584,.151),(s*.055,1.590,.148),(s*.077,1.584,.139)],.005,m.hair,2,sides=5)
    m.anchor('head',(0,1.52,0),kind='head-reference');m.feature(['짧은 머리','뒤로 묶은 머리','턱선 길이 머리','둥근 곱슬 머리'][style])

def pose_points(m,pose):
    v=m.v
    if pose=='both':hands=[(-.17,1.035,.31),(.17,1.035,.31)]
    elif pose=='tray':hands=[(-.245,1.02,.31),(.245,1.02,.31)]
    elif pose=='camera' and v:hands=[(-.16,1.50,.25),(.16,1.50,.25)]
    elif pose=='camera':hands=[(-.16,1.08,.32),(.16,1.08,.32)]
    elif pose=='flute' and v:hands=[(-.12,1.46,.19),(.30,1.46,.19)]
    elif pose=='flute':hands=[(-.17,1.02,.31),(.25,1.02,.31)]
    elif pose=='violin':hands=[(-.06,1.23,.29),(.35,1.08,.23)]
    elif pose=='dance':hands=[(-.47,1.45 if v else 1.15,.09),(.41,1.77 if v else 1.35,.05)]
    elif pose=='work':hands=[(-.17,1.05,.33),(.24,1.12,.35)] if v else [(-.25,.95,.13),(.30,.93,.12)]
    else:hands=[(-.43,1.22,.12),(.30,.93,.12)] if v else [(-.27,.93,.065),(.30,.93,.12)]
    if v and pose in('both','tray'):hands=[(h[0],h[1]+.065,h[2]+.025) for h in hands]
    for i,(s,hand) in enumerate(zip((-1,1),hands)):
        shoulder=vec((s*.225,1.265,0));h=vec(hand)
        elbow=(shoulder+h)/2+vec((s*.075,-.055,.025))
        if pose in('both','tray','camera','flute','violin','work'):elbow=(shoulder+h)/2+vec((s*.055,-.095,.015))
        m.joints['shoulder.'+str(i)]=shoulder;m.joints['elbow.'+str(i)]=elbow
    return [vec(h) for h in hands]

def body(m,wear='shirt',pose='single',head_style=0):
    v=m.v;short=wear in('sport','swim');colour=IVORY if wear in('coat','chef','medical') else m.paint
    if wear=='swim':colour=m.paint
    legs=[]
    for i,s in enumerate((-1,1)):
        z=.055*(1 if s>0 else -1) if v else 0
        ankle=vec((s*(.115+v*.018),.11,z));knee=vec((s*.115,.47,z*.45));hip=vec((s*.105,.84,0))
        shoe=DARK if wear!='swim' else IVORY
        m.ell(ankle+vec((0,-.050,.032)),(.069,.060,.119),shoe,rings=5,sides=12)
        limb(m,hip,knee,.135,colour if short else DARK)
        limb(m,knee,ankle,.105,m.skin if short else DARK)
        if short:limb(m,hip,(hip+knee)/2,.15,m.paint)
        legs.append((float(ankle[0]),0.,float(ankle[2]+.035)))
    m.ell((0,.845,0),(.180,.115,.113),DARK if not short else m.paint,rings=5,sides=12)
    # Slightly tapered connected torso; thick clothes remain separate large colour fields.
    sections=[]
    for yy,ww,dd in ((.88,.167,.103),(.98,.176,.109),(1.15,.194,.119),(1.25,.211,.117),(1.295,.194,.108),(1.325,.085,.075)):
        cc=.035
        sections.append([vec((x,yy,z)) for x,z in ((-ww+cc,-dd),(ww-cc,-dd),(ww,-dd+cc),(ww,dd-cc),(ww-cc,dd),(-ww+cc,dd),(-ww,dd-cc),(-ww,-dd+cc))])
    m.face(sections[0],colour,0,(0,1.1,0));m.face(sections[-1],colour,0,(0,1.1,0))
    for aa,bb in zip(sections,sections[1:]):
        for i in range(8):m.face([aa[i],aa[(i+1)%8],bb[(i+1)%8],bb[i]],colour,0,(0,1.1,0))
    hands=pose_points(m,pose)
    for i,h in enumerate(hands):
        shoulder=m.joints['shoulder.'+str(i)];elbow=m.joints['elbow.'+str(i)]
        limb(m,shoulder,elbow,.128,colour)
        limb(m,elbow,h,.092,colour if wear in('coat','coverall','fire','suit','medical','rain') else m.skin)
        m.ell(h,(.040,.055,.030),m.skin,rings=5,sides=10)
        # Four short curled finger pads and an opposed thumb remain attached to the palm.
        for j in range(4):m.ell(h+vec((-.024+j*.016,-.026,.020)),(.009,.025,.014),m.skin,rings=3,sides=6)
        m.ell(h+vec(((-1 if i==0 else 1)*.038,.003,.009)),(.017,.028,.018),m.skin,rings=3,sides=7)
        m.anchor('grip.'+('left' if i==0 else 'right'),h.tolist(),kind='hand-grip-reference')
    head(m,head_style)
    if wear in('coat','chef','medical'):
        for s in(-1,1):
            m.box((s*.105,.90,.02),(.19,.34,.25),colour)
            m.box((s*.105,1.18,.126),(.035,.19,.025),FRAME)
        for j in range(3):m.ell((.015,1.14-j*.08,.142),(.009,.009,.006),DARK,2,rings=3,sides=6)
    if wear in('apron','craft','chef'):
        apron=WOOD if wear=='craft' else m.paint if wear=='chef' else IVORY
        m.box((0,.96,.130),(.32,.48,.028),apron)
        for s in(-1,1):rod(m,(s*.105,1.17,.145),(s*.11,1.33,.04),.011,apron,0)
        m.box((0,.99,.149),(.23,.12,.015),m.paint if wear!='chef' else IVORY)
    if wear in('vest','fire','rain','coverall'):
        for s in(-1,1):m.box((s*.115,1.105,.132),(.13,.35,.028),m.paint if wear!='fire' else 'D8BB8A')
        for yy in(1.18,1.03):m.box((0,yy,.151),(.36,.022,.012),IVORY)
        if wear=='coverall':m.box((0,.87,.135),(.36,.055,.035),WOOD)
        if wear=='fire':
            for s in(-1,1):m.box((s*.13,.33,.066),(.12,.03,.12),IVORY)
    if wear=='suit':
        for s in(-1,1):m.box((s*.055,1.23,.133),(.07,.14,.022),IVORY)
        m.box((0,1.14,.146),(.035,.20,.018),FRAME)
    if wear=='sport':
        for s in(-1,1):m.box((s*.16,1.11,.127),(.035,.25,.012),IVORY)
        m.box((0,1.14,.135),(.12,.11,.014),IVORY)
    if wear not in('swim',):m.box((-.115,1.19,.155),(.085,.063,.016),IVORY,2)
    m.anchor('feet',(float(np.mean([p[0] for p in legs])),0.,float(np.mean([p[2] for p in legs]))),kind='ground-contact')
    for name,p in zip(('foot.left','foot.right'),legs):m.anchor(name,p,kind='ground-contact')
    m.anchor('interaction',(0,1.02,.58),kind='interaction-reference',forward=[0,0,1])
    m.feature(wear+' 역할 의상');m.feature(pose+' 정적 자세');return hands

def headgear(m,kind):
    if kind=='none':return
    if kind in('helmet','fire','cap','straw','beret','pilot','railcap'):
        color='D9C69A' if kind in('straw','fire') else m.paint if kind!='helmet' else 'D9C9A8'
        m.ell((0,1.67,-.015),(.205,.115,.185),color,rings=4,sides=12)
        if kind=='straw':m.cyl((0,1.632,-.01),(0,1.656,-.01),.29,color,0,16)
        elif kind in('helmet','fire'):m.cyl((0,1.627,-.01),(0,1.654,-.01),.225,color,0,12)
        else:m.box((0,1.629,.16),(.29,.025,.19),color)
        if kind in('pilot','railcap'):m.box((0,1.686,.158),(.12,.045,.012),IVORY)
    elif kind=='chef':
        m.cyl((0,1.65,0),(0,1.82,0),.17,IVORY,0,12)
        for j in range(5):m.ell((.10*math.cos(j*TAU/5),1.84,.10*math.sin(j*TAU/5)),(.10,.10,.10),IVORY,rings=4,sides=8)
    elif kind=='hairnet':m.ell((0,1.67,-.015),(.195,.11,.178),IVORY,rings=4,sides=12)
    elif kind in('swim','diver'):
        m.ell((0,1.67,-.035),(.185,.09,.16),m.paint,rings=4,sides=12)
        for s in(-1,1):m.ell((s*.057,1.542,.18),(.038,.028,.018),GLASS,2,rings=3,sides=8)
        rod(m,(-.10,1.54,.166),(.10,1.54,.166),.010,DARK)
    elif kind=='welder':
        # Raised static welding face shield leaves the face visible.
        m.box((0,1.80,.11),(.34,.26,.055),DARK)
        m.box((0,1.80,.145),(.21,.09,.016),GLASS,2)
        for s in(-1,1):rod(m,(s*.17,1.59,0),(s*.17,1.77,.10),.016)
    elif kind=='headphones':
        for s in(-1,1):m.ell((s*.19,1.53,0),(.047,.075,.046),DARK,1,rings=4,sides=8)
        m.line([(-.19,1.54,0),(-.17,1.72,0),(0,1.77,0),(.17,1.72,0),(.19,1.54,0)],.018,DARK,1,8)
    m.feature(kind+' 머리 장비')

def backpack(m,kind='pack'):
    m.box((0,1.10,-.19),(.30,.34,.16),m.paint if kind=='pack' else IVORY)
    m.box((0,1.045,-.282),(.23,.15,.028),IVORY)
    for s in(-1,1):m.line([(s*.13,.95,.132),(s*.14,1.30,.132),(s*.14,1.35,0),(s*.13,1.27,-.20)],.013,FRAME,1,7)
    m.feature('등에 붙은 '+kind)

def board(m,p,w=.30,h=.27,color=IVORY,kind='notes'):
    p=vec(p);m.box(p,(w,h,.035),color);m.box(p+[0,h*.45,.025],(w*.36,.025,.025),FRAME)
    for j in range(2+m.v):m.box(p+[-w*.02,h*.22-j*h*.17,.023],(w*.68,.008,.012),FRAME)
    if kind=='map':
        m.line([p+[-w*.32,-h*.28,.033],p+[-w*.13,h*.20,.033],p+[w*.13,-h*.10,.033],p+[w*.30,h*.26,.033]],.008,m.paint,2,5)
    elif kind=='schedule':
        for j in range(3):m.box(p+[-w*.27+j*w*.27,0,.033],(w*.18,h*.20,.012),SHIRTS[j])

def book(m,p,w=.27,h=.25):
    p=vec(p);m.box(p,(w,h,.065),m.paint)
    m.box(p+[0,0,.037],(w*.85,h*.84,.012),IVORY)
    for j in range(2+m.v):m.box(p+[0,h*.22-j*h*.17,.047],(w*.60,.009,.010),FRAME)

def bag(m,hand,kind='bag'):
    h=vec(hand);top=h-[0,.14,0]
    m.box(top-[0,.14,0],(.28,.28,.16),m.paint if kind!='mail' else WOOD)
    m.line([top+[-.10,0,0],h+[-.05,0,0],h+[.05,0,0],top+[.10,0,0]],.012,FRAME,1,7)
    m.box(top-[0,.16,-.087],(.21,.11,.018),IVORY)

def cylinder_y(m,p,r=.06,h=.18,color=IVORY):
    p=vec(p);m.cyl(p-[0,h/2,0],p+[0,h/2,0],r,color,0,10)

def simple_tool(m,hand,kind):
    h=vec(hand);long=kind in('rake','broom','shovel','pole','net','trekking','picker')
    low=.70 if long else .11;high=.25 if long else .22
    rod(m,h-[0,low,0],h+[0,high,0],.016,WOOD,0)
    q=h+[0,high,0]
    if kind in('wrench','pruner','pliers','tongs','scissors'):
        for s in(-1,1):beam(m,q-[0,.03,0],q+[s*.045,.065,0],.018,FRAME)
        if kind=='scissors':
            for s in(-1,1):m.ring3(h+[s*.027,-.075,0],.027,.007,FRAME,axis='z',segments=10)
    elif kind in('hammer','hoe'):m.box(q,(.18,.055,.075),FRAME)
    elif kind=='brush':m.box(q,(.085,.12,.035),m.paint);m.box(q+[0,.08,0],(.085,.045,.035),WOOD)
    elif kind=='roller':rod(m,q,q+[.10,.08,0],.012);m.cyl(q+[.035,.09,0],q+[.22,.09,0],.040,IVORY,0,10)
    elif kind in('rake','broom','shovel','picker'):
        q=h-[0,low,0]
        if kind=='broom':m.box(q+[0,.03,0],(.20,.13,.045),WOOD)
        elif kind=='shovel':m.box(q,(.15,.16,.035),FRAME)
        else:
            rod(m,q+[-.10,0,0],q+[.10,0,0],.012)
            for s in(-1,0,1):rod(m,q+[s*.085,0,0],q+[s*.085,-.08,.035],.010)
    elif kind=='net':m.ring3(q+[0,.10,0],.11,.012,FRAME,axis='z',segments=14)
    elif kind=='square':m.box(q+[.06,0,0],(.15,.022,.022),FRAME);m.box(q+[.125,.08,0],(.022,.18,.022),FRAME)
    elif kind=='torch':cylinder_y(m,q,.041,.14,DARK);m.cyl(q+[0,.07,0],q+[0,.09,0],.05,IVORY,2,12)
    elif kind=='magnifier':m.ring3(q+[0,.06,0],.07,.012,FRAME,axis='z',segments=14)
    elif kind=='microphone':m.ell(q,(.052,.068,.052),DARK,1,rings=4,sides=8)
    elif kind=='flag':m.box(q+[.13,0,0],(.25,.15,.02),m.paint)
    elif kind=='baton':cylinder_y(m,q,.025,.25,'D7C491')
    elif kind=='knife':m.box(q+[0,.05,0],(.045,.15,.018),FRAME)
    elif kind=='bat':rod(m,h-[0,.10,0],h+[0,.45,0],.032,WOOD,0)
    elif kind=='whisk':
        for s in(-1,1):m.line([q,q+[s*.045,.08,0],q+[0,.17,0]],.006,FRAME,1,6)
    m.feature(kind+' 손 도구')
