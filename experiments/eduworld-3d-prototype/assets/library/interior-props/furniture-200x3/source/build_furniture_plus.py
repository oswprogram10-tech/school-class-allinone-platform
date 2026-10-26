"""Add six original designs to each of the eight established interior types."""
import argparse,json,math,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from world_common import Asset,vec,TAU
from collection_io import write_asset,publish,scale_review,merge_and_zip

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'/'interior-props'/'furniture-expansion-48'
TITLE='실내 가구 8유형 × 추가 6개 · 48 GLB'
WOOD='D0B48F';PALE='E8E2D3';FRAME='A3B4B8';DARK='879B9F'
ACCENTS=['B5CAD1','C0CDA8','D7BAC1','D6C39F','BDBCD4','A9C8BC']
TYPES=[('desk','책상·작업 책상',['서랍형 학생 책상','2인용 공유 책상','ㄱ자 교사용 책상','기울어진 제도 책상','원형 모둠 책상','넓은 접근형 책상']),
('chair','의자·스툴',['목재 학생 의자','썰매 프레임 의자','쿠션 팔걸이 의자','다섯발 회전 의자','교차 다리 접이 의자','원형 세발 스툴']),
('bookshelf','책장·전시 선반',['낮은 어린이 책장','높은 도서관 책장','계단형 전시 선반','아홉 칸 큐브 선반','양면 이동식 선반','ㄱ자 모서리 책장']),
('cabinet','수납장·사물함',['낮은 양문 수납장','세 칸 키높은 사물함','네 단 서랍장','여섯 칸 개방·문 혼합장','중앙 전시형 수납장','미닫이 전면 수납장']),
('teachingboard','칠판·게시판',['벽걸이 녹색 칠판','벽걸이 화이트보드','이동식 회전판 형태','코르크 게시판','세 폭 접이식 칠판','이젤형 학습 게시판']),
('workbench','실험·공작 작업대',['개방 싱크 실험대','목공 바이스 작업대','공유 과학 실험 섬','넓은 미술 작업대','상부 선반 전자 작업대','이동식 도구 작업대']),
('counter','카운터·진열대',['ㄱ자 안내 카운터','단차 계산 카운터','낮은 도서관 응대대','계단 진열 카운터','둥근 곡선 안내대','상부 진열 선반 카운터']),
('carefurniture','돌봄·휴식 가구',['머리판 단인 침대','낮은 데이베드','쿠션 2인 소파','옆 난간 돌봄 침상','경사 등받이 휴식 의자','ㄱ자 모듈 휴식 벤치'])]

def catalog():
    old=json.loads((ROOT/'outputs/interior-props/manifest.json').read_text(encoding='utf-8'))
    rules={r['slug']:r['rule'] for r in old['assets']}
    return [dict(number=i+1,slug=slug,koreanName=name,scientificName='original furniture design',group=name,form=slug,
        placement='floor-or-wall-anchor',kind='furniture',variantCount=6,designNames=names,existingRule=rules[slug]) for i,(slug,name,names) in enumerate(TYPES)]

def board_rotated(m,p,w,h,d,color,angle=0,axis='x'):
    t=Asset(0);t.box((0,0,0),(w,h,d),color);a=math.radians(angle)
    rot=np.array([[1,0,0],[0,math.cos(a),-math.sin(a)],[0,math.sin(a),math.cos(a)]]) if axis=='x' else np.array([[math.cos(a),0,math.sin(a)],[0,1,0],[-math.sin(a),0,math.cos(a)]])
    for mat,tris in t.tris.items():
        for tri in tris:m.add_tri(mat,*(vec(p)+rot@vec(q) for q in tri[:3]),tri[4])

def feet(m,w,d,h,color=FRAME,p=(0,0,0),thick=.05):
    for x in(-w/2+.07,w/2-.07):
        for z in(-d/2+.07,d/2-.07):m.box((p[0]+x,p[1]+h/2,p[2]+z),(thick,h,thick),color)

def table(m,w,d,h,p=(0,0,0),color=WOOD,legs=True):
    m.box((p[0],p[1]+h-.035,p[2]),(w,.07,d),color)
    if legs:feet(m,w,d,h-.07,p=p)
    m.anchor(f'work-{len(m.anchors)}',(p[0],p[1]+h,p[2]),kind='work-surface',normal=[0,1,0])

def wheel(m,p,r=.045):
    p=vec(p);m.cyl(p-vec((r*.4,0,0)),p+vec((r*.4,0,0)),r,DARK,1,10)
    m.cyl(p,p+vec((0,r*2.2,0)),r*.25,FRAME,1,5)

def desk(m,v,c):
    h=.74
    if v==0:
        table(m,.95,.62,h,color=PALE);m.box((.29,.49,0),(.28,.36,.48),WOOD)
        for y in(.40,.56):m.box((.29,y,.25),(.25,.14,.025),c);m.box((.29,y,.275),(.09,.02,.025),FRAME,1)
    elif v==1:
        table(m,1.7,.72,h,color=PALE);m.box((0,.48,-.27),(1.45,.25,.035),c)
        for x in(-.42,.42):m.anchor(f'student-{x}',(x,0,.8),kind='approach')
    elif v==2:
        table(m,1.55,.65,h,p=(-.28,0,0),color=PALE);table(m,.6,1.25,h,p=(.8,0,-.30),color=PALE)
        m.box((-.65,.35,0),(.35,.62,.48),c)
    elif v==3:
        feet(m,1.1,.65,.66);board_rotated(m,(0,.72,0),1.2,.065,.72,WOOD,angle=-11)
        m.box((0,.80,.35),(1.15,.055,.035),c)
        for x in(-.48,.48):
            m.beam((x,.64,-.27),(x,.79,.27),.035,color=FRAME)
            m.beam((x,.65,.25),(x,.78,.25),.035,color=FRAME)
        for x in(-.46,.46):m.beam((x,.4,-.2),(x,.75,-.25),.035,color=FRAME)
        m.anchor('work-tilted',(0,.76,0),kind='tilted-work-surface')
    elif v==4:
        m.cyl((0,h-.065,0),(0,h,0),.67,PALE,0,24)
        m.cyl((0,.08,0),(0,h-.065,0),.085,FRAME,1,10)
        for a in np.linspace(0,TAU,4,endpoint=False):m.beam((0,.06,0),(.52*math.cos(a),.04,.52*math.sin(a)),.06,color=FRAME)
        m.anchor('work-round',(0,h,0),kind='work-surface')
    else:
        table(m,1.25,.72,.75,color=PALE);m.box((0,.63,-.29),(1.08,.10,.035),c)
        m.regions.append({'name':'knee-clearance','kind':'empty-space','min':[-.45,.10,-.1],'max':[.45,.64,.3]})
    m.anchor('approach',(0,0,.8),kind='work-approach')

def chair(m,v,c):
    h=.41;w=.46;d=.45
    if v==5:
        m.cyl((0,h-.055,0),(0,h,0),.26,c,0,16)
        for j in range(3):
            a=j*TAU/3;m.beam((.16*math.cos(a),h-.05,.16*math.sin(a)),(.23*math.cos(a),.025,.23*math.sin(a)),.045,color=WOOD)
        m.ring3((0,.16,0),.17,.013,FRAME,segments=18)
    else:
        m.box((0,h-.035,0),(w,.07,d),c)
        if v in(0,2):feet(m,w,d,h-.07,color=WOOD if v==0 else FRAME,thick=.04)
        elif v==1:
            for sign in(-1,1):m.line([(sign*.19,h-.04,-.15),(sign*.19,h-.10,.18),(sign*.19,.025,.2),(sign*.19,.025,-.2)],.024,FRAME,1,sides=7)
        elif v==3:
            m.cyl((0,.10,0),(0,h-.06,0),.035,FRAME,1,8)
            for j in range(5):
                a=j*TAU/5;q=(.25*math.cos(a),.055,.25*math.sin(a));m.beam((0,.12,0),q,.035,color=FRAME);wheel(m,q,.036)
        else:
            for sign in(-1,1):
                m.beam((sign*.17,.02,-.22),(sign*.17,h,.17),.035,color=FRAME)
                m.beam((sign*.17,.02,.22),(sign*.17,h,-.17),.035,color=FRAME)
        for sign in(-1,1):m.box((sign*.18,.59,-.19),(.035,.43,.035),WOOD if v==0 else FRAME)
        if v==4:
            for y in(.64,.73,.81):m.box((0,y,-.19),(.44,.05,.035),c)
        else:
            m.box((0,.72,-.19),(.46,.26,.055),WOOD if v==0 else c)
        if v==2:
            for sign in(-1,1):
                m.box((sign*.27,.58,0),(.07,.065,.40),PALE)
                for z in(-.15,.15):m.beam((sign*.18,h-.04,z),(sign*.27,.55,z),.03,color=FRAME)
    m.anchor('sit',(0,h+.015,.015),kind='seat',forward=[0,0,1])
    m.anchor('approach',(0,0,.65),kind='approach')

def shelf_frame(m,p,w,h,d,levels=4,back=True):
    x,y,z=p
    for xx in(-w/2,w/2):m.box((x+xx,y+h/2,z),(.055,h,d),WOOD)
    for yy in np.linspace(.04,h-.035,levels):
        m.box((x,y+yy,z),(w,.055,d),PALE)
        if yy<h-.1:m.anchor(f'slot-{len(m.anchors)}',(x,y+yy+.03,z),kind='shelf-surface')
    if back:m.box((x,y+h/2,z-d/2), (w,h,.025),WOOD)

def bookshelf(m,v,c):
    if v==0:
        shelf_frame(m,(0,0,0),1.35,1.05,.34,3);m.box((0,.525,0),(.04,1.0,.34),c)
        m.anchors={k:a for k,a in m.anchors.items() if not k.startswith('slot-')}
        for x in(-.34,.34):
            for y in(.07,.56):m.anchor(f'slot-{len(m.anchors)}',(x,y,0),kind='shelf-surface')
    elif v==1:
        shelf_frame(m,(0,0,0),1.2,1.88,.36,6);m.box((0,1.87,0),(1.32,.06,.41),c)
    elif v==2:
        for j,h in enumerate((.7,1.1,1.5)):shelf_frame(m,((j-1)*.49,0,0),.46,h,.38,3)
    elif v==3:
        shelf_frame(m,(0,0,0),1.4,1.4,.38,4)
        for x in(-.23,.23):m.box((x,.70,0),(.045,1.35,.38),c)
    elif v==4:
        shelf_frame(m,(0,.12,0),1.2,1.1,.62,4,back=False);m.box((0,.67,0),(1.2,1.1,.035),WOOD)
        old_slots=[a['position'] for a in m.anchors.values() if a['kind']=='shelf-surface'];m.anchors={}
        for p in old_slots:
            for sign in(-1,1):m.anchor(f'slot-{len(m.anchors)}',(p[0],p[1],sign*.18),kind='shelf-surface',normal=[0,0,sign])
        for x in(-.5,.5):
            for z in(-.23,.23):wheel(m,(x,.045,z))
    else:
        shelf_frame(m,(-.45,0,0),.85,1.5,.34,5);shelf_frame(m,(.14,0,-.43),.34,1.5,.85,5)
    m.anchor('approach',(0,0,.65),kind='shelf-approach')

def case_body(m,w,h,d,c):
    shelf_frame(m,(0,.08,0),w,h-.08,d,3)
    for x in(-w*.37,w*.37):
        for z in(-d*.32,d*.32):m.box((x,.04,z),(.07,.08,.07),FRAME)

def door(m,x,y,z,w,h,c,handle=True):
    m.box((x,y,z),(w,h,.035),c)
    if handle:m.box((x+w*.31,y,z+.037),(.022,.11,.035),FRAME,1)
    m.anchor(f'hinge-{len(m.anchors)}',(x-w/2,y,z),kind='static-door-reference',axis=[0,1,0])

def cabinet(m,v,c):
    w=[1.2,1.05,1.0,1.2,1.45,1.4][v];h=[.92,1.78,.95,1.42,1.1,1.2][v];d=.45
    case_body(m,w,h,d,c)
    if v==2:
        for j in range(4):
            y=.13+(j+.5)*.19;door(m,0,y,d/2+.025,w-.06,.17,c,False);m.box((0,y,d/2+.065),(.23,.025,.03),FRAME,1)
    elif v==3:
        for sign in(-1,1):m.box((sign*w/6,h/2,0),(.035,h-.1,d),WOOD)
        for col in range(3):
            for row in range(2):
                if (col+row)%2==0:door(m,-w/2+(col+.5)*w/3,.1+(row+.5)*(h-.1)/2,d/2+.02,w/3-.025,(h-.1)/2-.035,c)
    elif v==4:
        for sign in(-1,1):door(m,sign*w*.35,h/2+.04,d/2+.02,w*.28,h-.12,c)
        m.anchor('open-display',(0,.625,.04),kind='shelf-surface')
    elif v==5:
        for j in range(2):
            door(m,(j-.5)*w/2,h/2+.04,d/2+.025+j*.045,w/2-.03,h-.12,c,False)
            m.box(((j-.5)*w/2+(-1 if j else 1)*w*.15,h/2+.04,d/2+.07+j*.045),(.018,.15,.02),FRAME,1)
    else:
        n=3 if v==1 else 2
        for j in range(n):
            x=-w/2+(j+.5)*w/n;door(m,x,h/2+.04,d/2+.025,w/n-.025,h-.12,c)
            if v==1:
                for k in range(3):m.box((x,h-.21-k*.045,d/2+.047),(w/n*.45,.012,.01),FRAME,1)

def board_panel(m,p,w,h,c):
    m.box(p,(w+.09,h+.09,.065),WOOD);m.box((p[0],p[1],p[2]+.042),(w,h,.026),c)
    m.box((p[0],p[1]-h/2-.03,p[2]+.08),(w,.04,.12),PALE)
    m.anchor(f'display-{len(m.anchors)}',(p[0],p[1],p[2]+.06),kind='blank-display',normal=[0,0,1])

def teachingboard(m,v,c):
    green='A8BFA7'
    if v in(0,1,3):
        w=1.85 if v==0 else 1.65;h=1.;board_panel(m,(0,h/2+.05,0),w,h,green if v==0 else PALE if v==1 else 'D0BB96')
        m.anchor('wall-mount',(0,h/2+.05,-.033),kind='wall-mount',normal=[0,0,-1])
        if v==0:
            for x in(-.24,0,.24):m.cyl((x-.035,.05,.09),(x+.035,.05,.09),.01,PALE,1,6)
            m.box((.6,.06,.09),(.16,.04,.07),FRAME,1)
        if v==1:
            for x,y,cc in((-.55,.8,c),(.55,.3,'D9B7BA')):m.ell((x,y,.075),(.035,.035,.015),cc,1,rings=3,sides=7)
        if v==3:
            for x,y in((-.35,.7),(.3,.45)):
                m.box((x,y,.07),(.35,.32,.008),PALE);m.ell((x,y+.12,.08),(.015,.015,.012),c,1,rings=3,sides=5)
    elif v==2:
        board_panel(m,(0,1.18,0),1.4,.85,PALE)
        for x in(-.75,.75):
            m.box((x,.74,0),(.045,1.38,.045),FRAME)
            m.box((x,.09,0),(.08,.055,.65),FRAME)
            for z in(-.26,.26):wheel(m,(x,.04,z),.04)
    elif v==4:
        board_panel(m,(0,.55,0),1.2,.9,green)
        for sign in(-1,1):board_rotated(m,(sign*.89,.55,.12),.55,1.0,.06,green,angle=-sign*25,axis='y')
        m.anchor('wall-mount',(0,.55,-.033),kind='wall-mount')
    else:
        board_panel(m,(0,1.12,0),1.1,.75,PALE)
        for x in(-.48,.48):m.beam((x*.7,1.6,0),(x,.02,.26),.045,color=WOOD)
        m.beam((0,1.5,-.035),(0,.02,-.48),.045,color=WOOD)
        m.box((0,.7,.08),(1.1,.05,.14),WOOD)

def workbench(m,v,c):
    h=.8;w=2.;d=.8
    if v==0:
        # Four top strips surround a genuine open sink; no tabletop crosses it.
        feet(m,w,d,h-.07)
        m.box((-.6,h-.035,0),(.8,.07,d),PALE);m.box((.65,h-.035,0),(.7,.07,d),PALE)
        for z in(-.29,.29):m.box((.05,h-.035,z),(.5,.07,.22),PALE)
        m.box((.05,h-.20,0),(.5,.035,.36),FRAME)
        for x in(-.20,.30):m.box((x,h-.13,0),(.025,.13,.36),FRAME)
        for z in(-.18,.18):m.box((.05,h-.13,z),(.5,.13,.025),FRAME)
        m.line([(.05,h,-.28),(.05,h+.25,-.28),(.05,h+.25,-.03),(.05,h+.2,-.03)],.018,FRAME,1,sides=7)
        m.anchor('sink',(.05,h-.17,0),kind='sink-basin')
        m.anchor('work',( -.6,h,0),kind='work-surface')
    else:
        if v==2:w=2.35;d=1.05
        if v==5:table(m,w,d,h-.10,p=(0,.10,0),color=PALE)
        else:table(m,w,d,.75 if v==3 else h,color=WOOD if v==1 else PALE)
        if v==1:
            for z in(.42,.49):m.box((.55,h-.01,z),(.32,.09,.045),FRAME)
            m.cyl((.55,h-.01,.40),(.55,h-.01,.58),.015,FRAME,1,6);m.ring3((.55,h-.01,.6),.075,.009,FRAME,axis='z',segments=16)
        if v in(2,5):m.box((0,.22,0),(w-.22,.055,d-.16),c)
        if v==3:
            m.box((0,.78,-.38),(w,.045,.035),WOOD)
            for x in(-.75,.75):m.box((x,.4,0),(.3,.5,.55),c)
        if v==4:
            for x in(-.85,.85):m.box((x,1.02,-.30),(.04,.5,.04),FRAME)
            m.box((0,1.25,-.21),(1.8,.055,.42),c)
        if v==5:
            for x in(-w/2+.07,w/2-.07):
                for z in(-d/2+.07,d/2-.07):wheel(m,(x,.05,z),.05)
    m.anchor('stand',(0,0,.9),kind='work-approach')

def counter(m,v,c):
    if v==4:
        n=14;rin=.63;rout=1.;a0=-1.15;a1=1.15;hh=.95
        for j in range(n):
            a=a0+(a1-a0)*j/n;b=a0+(a1-a0)*(j+1)/n
            p1=(rout*math.sin(a),rout*math.cos(a));p2=(rout*math.sin(b),rout*math.cos(b));q1=(rin*math.sin(a),rin*math.cos(a));q2=(rin*math.sin(b),rin*math.cos(b))
            m.prism_y([p1,p2,q2,q1],0,hh,c);m.prism_y([p1,p2,q2,q1],hh,hh+.06,PALE)
        top=hh+.06
    else:
        w=2.0 if v in(0,2) else 1.7;top=.78 if v==2 else .98 if v in(0,1) else 1.05
        m.box((0,top/2-.025,0),(w,top-.05,.58),c);m.box((0,top-.025,0),(w+.08,.07,.72),PALE)
        m.box((0,.06,.30),(w-.08,.09,.035),WOOD)
        if v==0:
            m.box((w/2+.22,top/2-.025,-.25),(.48,top-.05,1.05),c);m.box((w/2+.22,top-.025,-.25),(.56,.07,1.12),PALE)
        if v==1:m.box((.50,top+.10,0),(.55,.20,.65),WOOD);m.anchor('raised-checkout',(.5,top+.2,0),kind='display-surface')
        if v==2:
            m.box((0,.3,.303),(1.5,.40,.025),PALE)
        if v in(3,5):
            # Actual front display shelf housing covers only the back half.
            for y in(.22,.5):
                m.box((0,y,.42),(1.4,.045,.30),WOOD)
                for x in(-.73,.73):m.box((x,.45,.42),(.045,.7,.30),c)
        if v==5:
            for x in(-.7,.7):m.box((x,1.28,-.22),(.045,.60,.045),WOOD)
            m.box((0,1.58,-.1),(1.55,.055,.48),PALE)
    m.anchor('display',(0,top+.015,.82 if v==4 else .10),kind='display-surface');m.anchor('customer',(0,0,1.15),kind='customer-approach');m.anchor('worker',(0,0,-.65),kind='worker-approach')

def carefurniture(m,v,c):
    if v in(0,3):
        w=.82;length=1.9;feet(m,w,length,.40,color=WOOD)
        m.box((0,.43,0),(w,.14,length),WOOD);m.box((0,.54,0),(w-.05,.13,length-.04),PALE)
        m.box((0,.64,-.68),(.60,.12,.35),c)
        m.box((0,.70,-.92),(w,.55,.055),WOOD)
        if v==0:m.box((0,.55,.92),(w,.25,.055),WOOD)
        else:
            for z in(-.65,0,.65):m.cyl((.39,.51,z),(.39,.87,z),.015,FRAME,1,6)
            m.cyl((.39,.87,-.75),(.39,.87,.75),.018,FRAME,1,6)
        m.anchor('lie',(0,.61,0),kind='lie-down',forward=[0,0,1]);m.anchor('transfer',(-.65,0,0),kind='approach')
    elif v==4:
        feet(m,.76,1.,.34,color=WOOD,p=(0,0,.25));m.box((0,.32,.25),(.76,.065,1.1),WOOD)
        m.box((0,.42,.25),(.76,.18,1.1),c);board_rotated(m,(0,.66,-.50),.76,.18,.75,c,angle=42)
        for x in(-.30,.30):m.beam((x,.35,-.2),(x,.80,-.73),.045,color=WOOD)
        m.anchor('recline',(0,.54,.15),kind='recline');m.anchor('approach',(-.6,0,0),kind='approach')
    else:
        w=1.75 if v in(1,5) else 1.5
        feet(m,w,.7,.2,color=WOOD);m.box((0,.32,0),(w,.26,.7),WOOD)
        for x in(-w*.25,w*.25):m.box((x,.47,.02),(w*.47,.13,.62),c)
        m.box((0,.72,-.28),(w,.55,.14),c)
        for sign in(-1,1):m.box((sign*(w/2-.05),.58,0),(.13,.38,.72),PALE)
        if v==5:
            m.box((1.12,.32,.30),(.65,.26,1.25),WOOD);m.box((1.12,.47,.30),(.62,.13,1.20),c);m.box((1.40,.72,.30),(.14,.55,1.25),c)
            for z in(-.17,.78):m.box((1.22,.10,z),(.10,.20,.10),WOOD)
        for j,x in enumerate((-.4,.4)):m.anchor(f'sit-{j}',(x,.54,.03),kind='seat',forward=[0,0,1])

BUILDERS=dict(desk=desk,chair=chair,bookshelf=bookshelf,cabinet=cabinet,teachingboard=teachingboard,workbench=workbench,counter=counter,carefurniture=carefurniture)

def create(s,v):
    m=Asset(v%3);BUILDERS[s['slug']](m,v,ACCENTS[v]);m.notes += ['Static furniture; host supplies sitting, storage, interactive displays, wheel movement and door animations.',
        'Open shelves, knee space and sink openings are actual geometric spaces. Surface, seating, shelf and approach anchors are embedded GLB nodes.']
    if s['slug']=='chair':assert abs(m.anchors['sit']['position'][1]-.425)<1e-5
    for a in m.anchors.values():
        if a['kind']=='work-surface':assert .65<=a['position'][1]<=.86
        if a['kind']=='seat':assert .35<=a['position'][1]<=.60
    return write_asset(s,v,m,(5,5,3),OUT,'interior-plus',TITLE,s['designNames'][v])

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3);p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--publish-only',action='store_true');p.add_argument('--zip',action='store_true');p.add_argument('--merge-outputs');a=p.parse_args();types=catalog()
    if not a.publish_only and not a.zip and not a.merge_outputs:
        with ProcessPoolExecutor(max_workers=min(3,a.workers)) as pool:
            futures=[pool.submit(create,s,v) for s in types if not a.numbers or s['number'] in a.numbers for v in range(6)]
            for f in as_completed(futures):f.result()
    if a.publish_only or (not a.numbers and not a.zip and not a.merge_outputs):
        if not a.publish_only:
            from review_furniture_anchors import review
            review()
        text='''# 실내 가구 추가 48개

기존 실내 가구 8유형마다 새로운 구조 6개를 추가합니다. 8유형은 책상, 의자·스툴, 책장, 수납장, 칠판·게시판, 작업대, 카운터, 돌봄·휴식 가구입니다.

- 기존 게임 단위, +Y 위, +Z 앞, 바닥 중심 원점. 책상 상판 약 .74, 의자 좌면 약 .41, 작업대 약 .75–.8 게임 단위.
- 기존 학생·성인 크기와 호환되는 용도별 가구 비율이며 밝은 불투명 정점 색상으로 통일했습니다.
- 색만 바꾼 복제가 아닌 서로 다른 다리·상판·칸 구성·선반·등받이·팔걸이·진열 구조입니다.
- 선반과 무릎 공간을 실제로 비우고 싱크에는 실제 개구부를 만들었습니다. 칠판·화이트보드는 교체 가능한 넓은 빈 표시 면이 있습니다.
- sit, lie, work, shelf, approach, wall-mount 등의 실제 GLB 빈 노드를 제공합니다. 좌면·작업면 높이는 제작 중 별도 범위 검사했습니다.
- furniture-anchor-review.json은 실제 GLB 삼각형에 광선을 쏘아 80개 좌면·작업면·진열·선반 기준점이 고형물에 박히지 않고 가까운 받침 면 위에 놓이는지 검사한 기록입니다.
- 정적 메시이며 실제 앉기·보관·문 개폐·바퀴 회전·내용 표시·게임 배치는 호스트에서 연결합니다. 문 부근 기준점은 움직이는 문 메시나 리그를 뜻하지 않습니다.
- 원본 독자 조형이며 외부 모델·텍스처를 포함하지 않습니다. 기존 모델 파일은 덮어쓰지 않습니다.
- 개별 미리보기는 화면 맞춤 확대이며 동일 축척에는 높이 1.8 게임 단위 막대를 사용합니다.

재생성: source 파일을 work에 배치하고 `python -u work/build_furniture_plus.py --workers 3` 실행. Python 3 / NumPy / Pillow 필요.
'''
        files=['build_furniture_plus.py','review_furniture_anchors.py','collection_io.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py']
        rows=publish(OUT,types,TITLE,text,files);scale_review(OUT,rows,list(range(1,9)))
        page=(OUT/'gallery.html').read_text(encoding='utf-8');page=page.replace('수생식물의 water-surface 노드를 게임의 물 높이에 맞추면 매달린 뿌리가 물속에 들어갑니다. 식생·가구의 실제 상호작용 및 물리·바람은 게임에서 연결합니다.','앉기·보관·문 개폐·바퀴 회전·표시 내용은 게임에서 연결합니다.');(OUT/'gallery.html').write_text(page,encoding='utf-8')
    if a.zip or a.merge_outputs:merge_and_zip(OUT,'interior-props','furniture-expansion-48','eduworld-interior-furniture-48models-v1.zip',a.merge_outputs,a.zip)

if __name__=='__main__':main()
