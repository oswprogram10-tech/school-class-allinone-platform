"""Original urban housing: the approved 40-type / 134-structure discussion plan.

Uses the project's own House/GLB/raster utilities. No new dependencies or downloads.
Run from any directory: python -X utf8 source/build_urban.py [--types 1,2] [--no-previews]
"""
from pathlib import Path
import argparse, base64, csv, hashlib, html, json, math, sys
import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
GAME=ROOT.parents[3]
PROJECT=GAME.parents[1]
CELL='EW-URBAN-HOUSING-134-20261027'
RUN=PROJECT/'.mece'/'runs'/CELL
sys.path.insert(0,str(ROOT.parent/'regional-housing-62'/'source'))
from build_housing import House, P, MATERIALS, render, font
from mesh_core import export_glb

# Original discussion order and counts, recovered verbatim in scope/count terms.
# (slug, Korean type, original maximum, production group, structural variant labels)
TYPES=[
 ('detached','일반 단독주택',4,1,['정방형 박공','ㄱ자 연결 날개','다락과 지붕창','2층 분절 몸체']),
 ('bungalow','단층 방갈로',3,1,['낮고 긴 몸체','교차 생활 날개','넓은 전면 포치']),
 ('narrow','도시 협소주택',3,1,['좁고 깊은 형','층별 어긋남','옆 채광마당']),
 ('courtyard-home','중정형 단독주택',3,1,['ㄷ자 마당','폐쇄형 중정','열린 앞마당']),
 ('multigeneration','다세대 가족 단독주택',3,1,['두 현관 연결 날개','상하 분리 생활부','공용 중심 홀']),
 ('villa','대형 단독·빌라',3,1,['긴 단층 빌라','중앙 홀형','분절된 2층 날개']),
 ('adu','부속 주거동 ADU',3,1,['뒤뜰 별채','골목집','차고 위 주거']),
 ('semi','반분리 주택',3,2,['좌우 대칭','엇갈린 두 세대','중앙 연결형']),
 ('duplex','상하 2세대 주택',3,2,['측면 외부 계단','독립 앞 현관','공용 계단실']),
 ('houseplex','저층 소규모 다세대',4,2,['3세대형','4세대형','모퉁이형','작은 공용 홀']),
 ('row-townhouse','연립·타운하우스',5,2,['일자 3세대','끝집 강조 4세대','모퉁이 연결','계단식 높이','전면 후퇴']),
 ('mews','미우스·골목 주택',3,2,['좁은 골목 전면','차고 결합','작은 안뜰']),
 ('walkup','계단식 저층 아파트',4,3,['중앙 계단실','외부 계단실','쌍 계단실','경사지 단차 외관']),
 ('gallery','외부 갤러리형 아파트',3,3,['일자 개방복도','꺾인 개방복도','중정 회랑']),
 ('corridor','내부 복도형 아파트',3,3,['중앙 현관 홀','끝 계단실','층별 공용 홀']),
 ('slab','판상형 아파트',5,3,['긴 일자형','짧은 고층동','분절 입면','발코니 강조','층별 후퇴']),
 ('wing-apartment','꺾인 동·날개형 아파트',4,3,['ㄱ자 연결동','V자 연결동','Y자 연결동','다중 날개형']),
 ('court-block','중정·도시 블록형 아파트',5,3,['ㄷ자 블록','ㅁ자 중정','열린 모퉁이','가로변 폐쇄블록','내부 회랑']),
 ('terraced-apartment','계단식 테라스 아파트',4,3,['한 방향 후퇴','양쪽 후퇴','경사 대응 외관','옥상 정원층']),
 ('tower','타워형 아파트',5,3,['사각 타워','십자 타워','Y형 타워','다각 타워','높이 분절 타워']),
 ('podium','단일 타워·포디움 주거',3,3,['넓은 저층부','공용 정원층','편심 타워']),
 ('linked-towers','연결된 복수 타워 주거',3,3,['공통 포디움','공유 저층 연결부','스카이브리지']),
 ('shophouse','소형 상가주택',4,4,['좁은 점포형','모퉁이 점포형','긴 상가 전면','주거 별도 현관']),
 ('shop-top','중층 상업시설 위 주거',3,4,['연속 상가','공용 중앙현관','주거층 후퇴']),
 ('mixed-highrise','고층 주상복합',3,4,['상업 포디움','주거 타워','입체 공용층']),
 ('live-work','작업실·공방 결합 주거',3,4,['상부 거주 작업실','측면 공방','작은 공개 작업공간']),
 ('loft','창고 전환 로프트 주거',3,4,['큰 공장창','톱니지붕 활용','보존벽과 새 주거층']),
 ('student-corridor','복도식 학생 기숙사',3,5,['식당 일체형','중앙 현관형','긴 학생실 날개']),
 ('student-cluster','아파트형 학생 기숙사',3,5,['작은 생활단위','공동 허브','계단실 중심형']),
 ('worker-dorm','근로자 기숙사',3,5,['생활관 날개','공동 식당부','휴게 중정형']),
 ('staff-home','직원·가족 사택',3,5,['가족 세대형','소형 직원 세대형','공용 주거시설형']),
 ('coliving','코리빙 주거',3,5,['작은 개인실','큰 공용층','복층 라운지']),
 ('cohousing','코하우징 독립동',3,5,['공용 식당 중심','중정 중심','공동 작업공간 중심']),
 ('senior-independent','고령자 독립생활 주거',3,5,['낮은 연결동','평탄한 공용출입','정원과 큰 공용홀']),
 ('senior-care','돌봄 결합 고령자 주거',3,5,['돌봄 공용부','안전한 중정','짧은 생활동선']),
 ('supported-home','접근성·지원생활 주거',3,5,['넓은 순환동선','독립 세대부','공용 지원공간']),
 ('residence','장기체류형 레지던스',3,5,['독립 주방 세대','공용 생활시설','도심형 현관']),
 ('tiny','소형 주택',3,6,['작은 단층','다락형','접힌 몸체와 외부공간']),
 ('exposed-module','외형에 모듈이 드러나는 주거',3,6,['수평 반복','엇갈린 적층','모듈 날개와 공용부']),
 ('mobile-home','이동식 제조 주택',3,6,['단일 운반체','확장 생활부','현관 연결형'])]
GROUPS={1:'독립·소규모 주거',2:'연결·다세대 주거',3:'저층~고층 공동주택',4:'상업·작업·전환 주거',5:'생활 목적별 독립 주거',6:'소형·모듈·이동식 주거'}
assert len(TYPES)==40 and sum(t[2] for t in TYPES)==134
SOURCES=[
 {'title':'UK National Model Design Code','url':'https://www.gov.uk/government/publications/national-model-design-code/national-model-design-code-part-2-guidance-notes-html-accessible-version'},
 {'title':'NSW Housing Pattern Book','url':'https://www.planning.nsw.gov.au/government-architect-nsw/housing-design/nsw-housing-pattern-book/pattern-designs'},
 {'title':'NSW Apartment Design Guide','url':'https://planning.nsw.gov.au/the-planning-system/housing/apartment-design-guide'},
 {'title':'LSE residence layouts','url':'https://www.lse.ac.uk/student-life/accommodation/apply/types-of-contracts-halls-and-rooms'},
 {'title':'LGA older people housing','url':'https://www.local.gov.uk/publications/housing-ageing-population'}]

def box(h,x,y,z,w,ht,d,col='cream',mat=0):h.box(x,y,z,w,ht,d,col,mat)

def block(h,x=0,z=0,w=4,d=3,floors=1,y=.16,wall='cream',roof='flat',rise=.7,entry=False,windows=True,bands=True):
    """A connected structural mass, floor spacing held consistent in game units."""
    ht=floors*1.65
    box(h,x,max(0,y-.16),z,w+.08,.16,d+.08,'base')
    box(h,x,y,z,w,ht,d,wall)
    if windows:
      nx=max(1,int(w/1.2));nz=max(1,int(d/1.4))
      for floor in range(floors):
       yy=y+.43+floor*1.65
       for sign in (-1,1):
        for xx in np.linspace(x-w/2+w/(nx+1),x+w/2-w/(nx+1),nx):
         if entry and floor==0 and sign==1 and abs(xx-x)<.62:continue
         h.window(float(xx),yy,z+sign*(d/2+.025),min(.66,w/(nx+1)*.7),.77,0 if sign==1 else math.pi)
        for zz in np.linspace(z-d/2+d/(nz+1),z+d/2-d/(nz+1),nz):h.window(x+sign*(w/2+.025),yy,float(zz),.6,.77,sign*math.pi/2)
    if bands and floors>1:
      for f in range(1,floors):
       box(h,x,y+f*1.65-.035,z,w+.09,.075,d+.09,'white')
    old=h.transform;h.transform=(*h.point((x,0,z)),old[3]);h.roof(w+.3,d+.3,y+ht,rise,roof,'roof');h.transform=old
    if entry:portal(h,x,z+d/2+.06,y=y)
    h.structural_boxes.append({'center':list(h.point((x,y+ht/2,z))),'size':[w,ht,d],'rotation':h.transform[3],'floors':floors})
    return y+ht

def portal(h,x,z,y=.16,w=.82,canopy=True,arch=False):
    h.door(x,y,z,w,1.3,arch=arch)
    # Ground landing portal: high facade stair/deck is not claimed walkable.
    box(h,x,0,z+.22,w+.52,.08,.5,'base')
    if canopy:
      box(h,x,y+1.48,z+.3,w+.6,.1,.72,'blue',1)
      for xx in (x-w/2-.12,x+w/2+.12):box(h,xx,0,z+.53,.065,y+1.48,.065,'white')
    h.entrance=(x,0,z+.58)

def roof(h,x,z,w,d,y,kind='gable',rise=.9,angle=0):
    old=h.transform;h.transform=(x,0,z,angle);h.roof(w,d,y,rise,kind,'roof');h.transform=old

def balcony(h,x,z,w,y,depth=.48):
    box(h,x,y,z,w,.11,depth,'base');box(h,x,y+.58,z+depth/2,w,.055,.055,'white')
    for xx in np.linspace(x-w/2,x+w/2,max(3,int(w*2))):box(h,float(xx),y+.08,z+depth/2,.035,.5,.035,'blue',1)
    for sign in (-1,1):box(h,x+sign*w/2,y+.08,z,.045,.55,depth,'white')

def stairs(h,x,z,height,width=.8):
    # Visual access stairs only, no walkSurface behaviour.
    n=max(2,int(math.ceil(height/.2)));run=.19
    for i in range(n):box(h,x,i*height/n,z+(n-i-.5)*run,width,height/n+.02,run+.025,'base')
    for sign in (-1,1):h.beam((x+sign*width/2,.6,z+n*run),(x+sign*width/2,height+.6,z),.025,'blue')

def loggia(h,x,z,w,floors=2,y=.16):
    for f in range(floors):
      yy=y+f*1.65;balcony(h,x,z,w,yy,.58)
      for xx in (x-w/2,x+w/2):box(h,xx,yy,z+.2,.08,1.65,.08,'white')

def staircore(h,x,z,floors=3,w=.9,d=1.1):
    top=block(h,x,z,w,d,floors,wall='blue',windows=False)
    for f in range(floors):h.window(x,.5+f*1.65,z+d/2+.03,.35,.9,style='glass')
    box(h,x,top+.1,z,w+.1,.18,d+.1,'white')

def court(h,w=6.6,d=5.8,floors=2,closed=False,frontwing=False):
    band=1.55;ht=floors*1.65
    box(h,0,0,0,w,.06,d,'sand')
    block(h,0,-d/2+band/2,w,band,floors,entry=False)
    for sign in (-1,1):block(h,sign*(w/2-band/2),band/2,band,d-band,floors)
    if closed:
      gap=1.2;ww=(w-gap)/2
      for sign in (-1,1):block(h,sign*(gap/2+ww/2),d/2-band/2,ww,band,floors,windows=True)
      box(h,0,1.8,d/2-band/2,gap,ht-1.64,band,'cream')
      h.arch(0,1.2,d/2+.06,gap,.5,'white',.08,.18)
    elif frontwing:
      block(h,-w*.2,d/2-.6,w*.6,1.2,floors)
    # Portal at open gate or the foot of outer doorway; common courtyard room.
    h.entrance=(0,0,d/2+.55)
    for sign in (-1,1):
      h.plant(sign*.6,-.4,.28)
    box(h,0,.07,0,1.08,.025,d-.2,'white')

def retail(h,x,z,w,d,style=0):
    top=block(h,x,z,w,d,1,wall='stone',entry=False,windows=False,roof='none')
    count=max(1,int(w/1.5))
    for i in range(count):
      xx=x-w/2+(i+.5)*w/count
      h.window(xx,.28,z+d/2+.03,w/count*.64,.98)
      box(h,xx,1.4,z+d/2+.13,w/count-.12,.2,.15,'blue',1)
      if style%2:box(h,xx,1.3,z+d/2+.4,w/count-.1,.09,.75,'tile',1)
    return top

def roofgarden(h,x,z,w,d,y):
    box(h,x,y,z,w,.06,d,'grass',1)
    for sign in (-1,1):
      box(h,x+sign*(w/2-.12),y+.07,z,.22,.3,d-.2,'white')
      for zz in np.linspace(z-d*.35,z+d*.35,3):h.plant(x+sign*(w/2-.12),float(zz),.18)

def civic_lounge(h,x,z,w,d,floors=1):
    top=block(h,x,z,w,d,floors,wall='white',roof='flat',windows=False)
    for xx in np.linspace(x-w*.35,x+w*.35,max(2,int(w))):h.window(float(xx),.38,z+d/2+.04,.68,1.02)
    box(h,x,top+.05,z,w+.25,.16,d+.25,'blue',1)
    return top

def polygon_tower(h,floors=11,r=2.7):
    """Eight real facade planes instead of intersecting rectangular tower skins."""
    n=8;start=math.pi/8;rn=r*math.cos(math.pi/n);facew=2*r*math.sin(math.pi/n)
    h.mesh.add_prism_y(0,0,0,r+.12,r+.12,0,.16,n,P['base'],rot_offset=start,cap_bottom=True)
    h.mesh.add_prism_y(0,0,0,r,r,.16,.16+floors*1.65,n,P['cream'],rot_offset=start,cap_bottom=True)
    for f in range(floors):
      for i in range(n):
       alpha=start+(i+.5)*math.pi*2/n;side=math.pi/2-alpha
       for delta in (-facew*.22,facew*.22):
        xx=(rn+.035)*math.cos(alpha)+delta*math.cos(side);zz=(rn+.035)*math.sin(alpha)-delta*math.sin(side)
        h.window(xx,.59+f*1.65,zz,.58,.78,side)
      if f:h.mesh.add_prism_y(0,0,0,r+.045,r+.045,.16+f*1.65,.22+f*1.65,n,P['white'],rot_offset=start)
    h.mesh.add_prism_y(1,0,0,r+.11,r+.11,.16+floors*1.65,.3+floors*1.65,n,P['roof'],rot_offset=start)
    h.structural_boxes.append({'center':[0,.16+floors*.825,0],'size':[2*r,floors*1.65,2*r],'rotation':0,'floors':floors,'shape':'octagonal'})
    portal(h,0,rn+.06)

def make(t,v):
    """Every branch changes connected volumes/circulation, not just palette."""
    h=House();h.interior='home';h.floor_groups=[]
    if t=='detached':
      if v==0:block(h,w=4,d=3.4,roof='gable',rise=1,entry=True)
      elif v==1:
       block(h,-.8,-.3,3.3,3.6,roof='gable');block(h,1.5,.65,2.2,2.4,roof='hip');portal(h,.5,1.94)
      elif v==2:
       top=block(h,w=4.3,d=3.5,roof='gable',rise=1.5,entry=True);block(h,0,.9,1.3,1.3,1,y=top+.05,wall='white',roof='gable',rise=.45);h.plant(-1.8,2,.3)
      else:
       block(h,-.55,0,3.3,3.4,2,roof='hip',rise=.8);block(h,1.7,.45,1.9,2.5,1,roof='gable');portal(h,1.7,1.76)
    elif t=='bungalow':
      if v==0:block(h,w=5.8,d=2.7,roof='hip',rise=.65,entry=True)
      elif v==1:
       block(h,0,0,5.4,2.7,roof='gable');block(h,.7,.8,2.6,3.4,roof='gable',rise=.8);portal(h,.7,2.56)
      else:
       block(h,w=4.6,d=3,roof='hip',rise=.65);h.porch(0,2.05,4.8,1.1,h=1.7);portal(h,0,1.57,canopy=False)
    elif t=='narrow':
      if v==0:block(h,w=2.5,d=5.1,floors=3,roof='gable',rise=.7,entry=True)
      elif v==1:
       block(h,w=2.8,d=4.4,floors=1,entry=True);block(h,-.3,-.3,2.6,3.7,2,y=1.81);balcony(h,-.1,2.1,2.25,1.85,.7)
      else:
       block(h,-.35,-.75,2.9,3.8,3);block(h,.7,1.55,1.25,1.7,1);box(h,-1.05,.02,1.9,1.4,.07,1.6,'sand');portal(h,.7,2.46)
    elif t=='courtyard-home':
      h.interior='courtyard';court(h,w=6+v*.3,d=5.5+v*.35,floors=1,closed=v==1,frontwing=v==2)
      if v==0:roof(h,0,-2,6.3,1.8,1.81,'hip',.55)
    elif t=='multigeneration':
      if v==0:
       block(h,-1.6,0,3.1,3.3,2,roof='gable');block(h,1.35,.4,2.8,3.5,1,roof='hip');portal(h,-1.6,1.71);h.door(1.35,.16,2.21,.8,1.3)
      elif v==1:
       block(h,w=4.4,d=3.7,floors=2,roof='hip',entry=True);stairs(h,2.75,1.35,1.81,.85);h.window(2.24,2.3,1.1,.6,.8,math.pi/2);balcony(h,0,2.1,3.9,1.85)
      else:
       block(h,-1.8,-.4,2.6,3.9,2,roof='gable');block(h,1.7,-.4,2.6,3.9,1,roof='gable');civic_lounge(h,0,.5,1.5,3.2);portal(h,0,2.16)
    elif t=='villa':
      if v==0:
       block(h,w=7.1,d=3.7,roof='hip',rise=.8,entry=True);loggia(h,0,2.05,5.7,1)
      elif v==1:
       block(h,w=3.1,d=4.6,floors=2,roof='hip',rise=1);block(h,-2.2,0,2.4,3.3,1,roof='hip');block(h,2.2,0,2.4,3.3,1,roof='hip');portal(h,0,2.36,arch=True)
      else:
       block(h,-1.5,-.3,3.7,4.2,2);block(h,2,.6,3.4,3.8,2);civic_lounge(h,.1,.3,1.2,2.5);portal(h,.1,1.61)
    elif t=='adu':
      if v==0:block(h,w=2.6,d=2.5,roof='gable',rise=.7,entry=True)
      elif v==1:block(h,w=2.35,d=4.4,floors=2,roof='flat',entry=True);balcony(h,0,2.44,1.9,1.8,.45)
      else:
       block(h,w=3.8,d=3.1,wall='stone',windows=False,roof='none');box(h,-.55,.15,1.59,2.2,1.26,.07,'blue',1);block(h,-.2,-.2,3.4,2.9,1,y=1.81,roof='gable',rise=.6);stairs(h,2.4,1,1.81);portal(h,1.35,1.62)
    elif t=='semi':
      for sign in (-1,1):
       zz=(sign*.45 if v==1 else 0);ff=1 if v==2 and sign==1 else 2
       block(h,sign*1.55,zz,3.06,3.4,ff,roof='gable' if v!=2 else 'hip',rise=.8);h.door(sign*1.55,.16,zz+1.76,.7,1.3)
      if v==2:civic_lounge(h,0,.65,1,2.7)
      portal(h,-1.55,1.76+(-.45 if v==1 else 0))
    elif t=='duplex':
      block(h,w=4.5,d=3.8,floors=2,roof='hip' if v==2 else 'gable',entry=True)
      if v==0:stairs(h,2.9,1.3,1.81);balcony(h,1.7,2.15,1.1,1.81)
      elif v==1:
       h.door(-1.45,.16,1.96,.68,1.3);h.door(1.45,.16,1.96,.68,1.3);box(h,1.4,0,2.2,1.1,1.55,.5,'white');stairs(h,1.4,2.5,1.81)
      else:staircore(h,-2.55,0,2,1.1,2.3);portal(h,-2.55,1.22)
    elif t=='houseplex':
      floors=2;w=5.1;d=4.4
      block(h,w=w,d=d,floors=2,roof='hip',rise=.7,entry=v<2)
      if v==0:box(h,1.6,3.46,-.7,1.9,.25,2,'roof',1);balcony(h,-1.2,2.45,2,1.81)
      elif v==1:
       for xx in (-1.4,1.4):balcony(h,xx,2.45,1.9,1.81)
      elif v==2:staircore(h,2.55,1.45,2,1.1,1.7);portal(h,2.55,2.36)
      else:civic_lounge(h,0,2.35,2.3,1.3);portal(h,0,3.06)
    elif t=='row-townhouse':
      count=3 if v in (0,2) else 4;unit=1.85
      for i in range(count):
       xx=(i-(count-1)/2)*unit;zz=(i%2*.45 if v==4 else 0);f=2+(i%2 if v==3 else 0)
       if v==2 and i==count-1:zz=-1.1
       block(h,xx,zz,unit+.03,3.25 if v!=2 else 4.3,f,roof='gable' if v!=4 else 'flat',rise=.65,entry=False)
       h.door(xx,.16,zz+(3.25 if v!=2 else 4.3)/2+.06,.62,1.26)
       if v==1 and i in (0,count-1):block(h,xx,.55,1.45,2.3,3,roof='hip',rise=.6)
      portal(h,-unit*(count-1)/2,(4.3 if v==2 else 3.25)/2+.06,w=.64)
    elif t=='mews':
      if v==0:block(h,w=4.7,d=2.5,floors=2,roof='gable',entry=True)
      elif v==1:
       block(h,w=5,d=3.3,floors=2,roof='hip',entry=True);box(h,-1.45,.12,1.7,1.6,1.25,.08,'door',1);box(h,-1.45,.2,1.76,1.45,1,.04,'lightwood',1)
      else:court(h,w=5.9,d=4.5,floors=2,closed=False);h.interior='courtyard'
    elif t=='walkup':
      ff=3 if v<2 else 4
      block(h,w=5.6,d=3.5,floors=ff,roof='flat',entry=v!=1)
      if v==0:staircore(h,0,1.75,ff,1.05,1.1);portal(h,0,2.36)
      elif v==1:
       for f in range(1,ff):stairs(h,3.5,1.2,1.65*f+.16,.85)
       portal(h,2.1,1.81)
      elif v==2:
       for xx in (-2.5,2.5):staircore(h,xx,1.9,ff,.85,1.2)
       portal(h,-2.5,2.56)
      else:
       block(h,1.4,-.9,3,2.8,2,y=3.46);box(h,-1.9,0,0,1.3,.7,3.5,'stone');portal(h,0,1.81)
    elif t=='gallery':
      if v==0:
       block(h,w=6.4,d=3.1,floors=4);loggia(h,0,1.95,6.6,4);staircore(h,-3.6,1,4,1.1,2.3);portal(h,-3.6,2.21)
      elif v==1:
       block(h,-1,-.5,5,3,3);block(h,2,.7,2,5.4,3);loggia(h,-1,1.42,4.7,3);portal(h,-2.3,1.08)
      else:
       court(h,w=7.7,d=6.2,floors=3);h.interior='courtyard'
       for sign in (-1,1):
        old=h.transform;h.transform=(sign*2.4,0,.3,sign*math.pi/2);loggia(h,0,0,3.9,3);h.transform=old
    elif t=='corridor':
      block(h,w=6.2,d=4.4,floors=5,entry=False)
      if v==0:civic_lounge(h,0,2.45,2.6,1.5,1);staircore(h,0,1.9,5,1,1);portal(h,0,3.26)
      elif v==1:staircore(h,3.3,.7,5,1.2,3);portal(h,3.3,2.26)
      else:
       block(h,0,0,2.6,4.8,5,wall='white',windows=False)
       for f in range(5):h.window(0,.45+1.65*f,2.46,1.4,1.04)
       portal(h,0,2.46)
    elif t=='slab':
      ff=[7,10,8,9,6][v];w=[8,5,7.5,6.4,8][v];d=3.8
      block(h,w=w,d=d,floors=ff,entry=True)
      if v==2:
       for xx in (-w*.33,0,w*.33):box(h,xx,.17,d/2+.1,.22,ff*1.65,.21,'blue',1)
      elif v==3:
       for f in range(1,ff):
        for xx in (-w*.28,w*.28):balcony(h,xx,d/2+.3,w*.36,.16+1.65*f)
      elif v==4:
       block(h,0,-.4,w-.8,2.8,2,y=.16+ff*1.65);block(h,0,-.6,w-2.2,2.2,2,y=.16+(ff+2)*1.65)
      else:staircore(h,-w/2+.55,1.95,ff,.95,1)
    elif t=='wing-apartment':
      if v==0:
       block(h,0,-1.5,7,2.6,6);block(h,-2.2,1,2.6,5,6);portal(h,0,-.14)
      elif v==1:
       for sign in (-1,1):
        old=h.transform;h.transform=(sign*1.6,0,0,sign*.43);block(h,w=2.7,d=6.2,floors=7);h.transform=old
       portal(h,0,1.45)
      elif v==2:
       for i in range(3):
        a=2*math.pi*i/3;old=h.transform;h.transform=(math.sin(a)*1.3,0,math.cos(a)*1.3,a);block(h,w=2.5,d=5.5,floors=8);h.transform=old
       portal(h,0,4.12)
      else:
       block(h,w=2.8,d=7.4,floors=9);block(h,w=8.4,d=2.7,floors=9);staircore(h,0,3.9,9,1.25,1.25);portal(h,0,4.6)
    elif t=='court-block':
      ff=[4,4,5,6,5][v];court(h,w=8.2+v*.2,d=7.2+v*.25,floors=ff,closed=v in(1,3),frontwing=v==2);h.interior='courtyard'
      if v==3:
       retail(h,-2.5,3,3.2,1.6,1);retail(h,2.5,3,3.2,1.6,1)
      if v==4:
       for f in range(1,ff):balcony(h,0,-1.85,4.8,.16+f*1.65,.5)
    elif t=='terraced-apartment':
      if v==0:
       for k in range(4):block(h,0,-k*.48,7.4-k*.65,5-k*.65,1,y=.16+k*1.65,entry=k==0)
      elif v==1:
       for k in range(5):block(h,0,0,7.7-k*1.05,4.3,1,y=.16+k*1.65,entry=k==0)
      elif v==2:
       for k in range(4):block(h,-2.25+k*1.5,-k*.5,2.6,4.3,2+k,y=.16,entry=k==0)
      else:
       for k in range(3):
        top=block(h,0,-k*.48,7.2-k*1.3,4.6-k*.7,2,y=.16+k*3.3,entry=k==0);roofgarden(h,0,1.85-k*.4,6.8-k*1.3,.65,top+.15)
    elif t=='tower':
      ff=[12,14,13,11,15][v]
      if v==0:block(h,w=4.9,d=4.9,floors=ff,entry=True)
      elif v==1:
       block(h,w=6.4,d=3.2,floors=ff,roof='none');block(h,w=3.2,d=6.4,floors=ff,roof='none');box(h,0,.16+ff*1.65,0,6.5,.13,3.3,'roof',1);box(h,0,.16+ff*1.65,0,3.3,.13,6.5,'roof',1);portal(h,0,3.26)
      elif v==2:
       for i in range(3):
        a=i*math.pi*2/3;old=h.transform;h.transform=(math.sin(a)*1.05,0,math.cos(a)*1.05,a);block(h,w=2.9,d=4.7,floors=ff,roof='none');box(h,0,.16+ff*1.65,0,3,.13,4.8,'roof',1);h.transform=old
       portal(h,0,3.46)
      elif v==3:
       polygon_tower(h,ff)
      else:
       block(h,w=5.5,d=5,floors=9,entry=True);block(h,-.55,-.45,4.4,4.1,4,y=15.01);block(h,-.9,-.65,3.6,3.5,2,y=21.61)
      box(h,0,ff*1.65+.55,0,1.2,.7,1.3,'white')
    elif t=='podium':
      block(h,w=8.1,d=6.3,floors=2,entry=True)
      if v==0:block(h,w=4.8,d=4.4,floors=10,y=3.46)
      elif v==1:roofgarden(h,0,0,7.7,5.8,3.6);block(h,0,-.9,4.4,3.7,11,y=3.76)
      else:block(h,-1.5,-.9,4.8,4.4,12,y=3.46);civic_lounge(h,2.5,1.4,2.5,2.5)
    elif t=='linked-towers':
      block(h,w=10.4,d=5.6,floors=2 if v==0 else 1,entry=True)
      base=3.46 if v==0 else 1.81
      for sign in (-1,1):block(h,sign*3.2,-.2,3.8,4.3,10+(v if sign==1 else 0),y=base)
      if v==1:block(h,0,0,3.4,2.5,3,y=1.81)
      elif v==2:
       block(h,0,0,4.2,2,1,y=11.71,wall='blue');loggia(h,0,1.2,4.2,1,y=11.71)
    elif t in ('shophouse','shop-top','mixed-highrise'):
      if t=='shophouse':
       w=[3,5.8,7,5][v];d=[4.2,4,3.6,4.5][v];top=retail(h,0,0,w,d,v);block(h,-.3 if v==3 else 0,-.2,w-(1.2 if v==3 else 0),d-.3,2 if v!=2 else 1,y=top)
       if v==1:staircore(h,w/2-.35,1.5,3,1.05,1.35)
       portal(h,w*.34,d/2+.07,w=.7)
      elif t=='shop-top':
       w=7.3;d=4.5;top=retail(h,0,0,w,d,v);block(h,0,-.35 if v==2 else 0,w-(1.1 if v==2 else 0),d-.6,5 if v!=1 else 4,y=top)
       if v==1:civic_lounge(h,0,2.5,2.3,1.4)
       portal(h,0,3.25 if v==1 else 2.31)
      else:
       top=retail(h,0,0,8.5,6.2,v);block(h,w=8.5,d=6.2,floors=1,y=top,wall='white');base=3.46
       block(h,-1 if v==2 else 0,-.5,4.5,4.2,12 if v!=1 else 15,y=base)
       if v==2:civic_lounge(h,2.5,0,2.5,4.5,2);roofgarden(h,2.5,0,2.2,4,6.9)
       portal(h,2,3.16)
    elif t=='live-work':
      if v==0:
       retail(h,0,0,4.7,4.2);block(h,0,-.25,4.2,3.5,1,y=1.81,roof='gable');portal(h,1.6,2.16)
      elif v==1:
       block(h,-1.2,0,3.3,3.6,2,roof='gable');civic_lounge(h,1.5,.3,2.4,4.2);portal(h,-1.2,1.86)
      else:
       block(h,0,-.8,4.8,3.4,2);civic_lounge(h,0,1.45,3.3,1.6);roofgarden(h,0,1.45,3,1.3,1.96);portal(h,0,2.31)
    elif t=='loft':
      if v==0:
       block(h,w=6,d=4.3,floors=3,wall='brick',windows=False,roof='gable',rise=.8)
       for f in range(3):
        for xx in (-2,0,2):h.window(xx,.4+f*1.65,2.2,1.25,1.05)
       portal(h,0,2.21)
      elif v==1:
       top=block(h,w=6.5,d=5.1,floors=2,wall='brick',roof='none',entry=True)
       for i in range(3):roof(h,-2.2+i*2.2,0,2.3,5.4,top,'gable',.9)
      else:
       block(h,w=6.3,d=4.4,floors=2,wall='brick',roof='flat',entry=True);block(h,-.65,-.4,4.9,3.6,2,y=3.46,wall='white');balcony(h,0,2.3,5.5,3.48,.7)
    elif t in ('student-corridor','student-cluster','worker-dorm','staff-home','coliving','cohousing','senior-independent','senior-care','supported-home','residence'):
      purpose(h,t,v)
    elif t=='tiny':
      if v==0:block(h,w=2.4,d=2.6,roof='hip',rise=.65,entry=True)
      elif v==1:
       top=block(h,w=2.5,d=3.5,roof='gable',rise=1.3,entry=True);h.window(0,top+.2,1.78,.8,.6);box(h,0,0,2,2.6,.1,.55,'lightwood',1)
      else:
       block(h,-.5,-.4,2.6,2.5,1,roof='flat');block(h,.9,.65,1.6,2.3,1,roof='gable',rise=.6);h.porch(-.6,1.55,1.4,.9,h=1.5,roof=False);portal(h,.9,1.86)
    elif t=='exposed-module':
      if v==0:
       for x in (-2.3,0,2.3):block(h,x,0,2.32,3.8,2,wall='white');box(h,x,0,1.99,2.35,.12,.13,'blue',1)
       portal(h,0,1.96)
      elif v==1:
       for k in range(3):
        for x in (-1.2,1.2):block(h,x+(.45 if k%2 else 0),-.2*k,2.43,3.8,1,y=.16+1.65*k,wall='white')
       portal(h,-1.2,1.96)
      else:
       for sign in (-1,1):block(h,sign*2,-.2,2.7,4.2,3,wall='white')
       civic_lounge(h,0,0,1.4,4,2);portal(h,0,2.06)
    elif t=='mobile-home':
      w=[5.6,6.1,5.8][v];d=[2.5,2.6,2.5][v]
      block(h,w=w,d=d,floors=1,y=.46,roof='hip',rise=.38,wall='white')
      for xx in (-w*.27,w*.27):
       for zz in (-d*.4,d*.4):h.beam((xx,.22,zz-.09),(xx,.22,zz+.09),.22,'dark',12)
      box(h,0,.32,0,w,.14,d,'blue',1)
      if v==1:block(h,.35,.95,3.8,1.25,1,y=.46,roof='flat')
      elif v==2:h.porch(-.5,d/2+.62,2.7,1.3,y=.46,h=1.5)
      portal(h,-.6,d/2+.07,y=.46,canopy=v!=2)
    else:raise ValueError(t)
    h.finalize()
    return h

def purpose(h,t,v):
    """Independent programme-driven buildings: not accessory swaps on one base."""
    if t=='student-corridor':
      if v==0:
       block(h,w=7.5,d=3.4,floors=4);civic_lounge(h,0,2,4.5,2.8);portal(h,0,3.46)
      elif v==1:
       block(h,-2,0,3.7,4.3,4);block(h,2,0,3.7,4.3,4);staircore(h,0,.5,4,1.3,3.4);portal(h,0,2.26)
      else:
       block(h,w=9.2,d=3.4,floors=5);staircore(h,-4.5,.8,5,1.1,3);civic_lounge(h,2.6,2,2.8,2);portal(h,2.6,3.06)
    elif t=='student-cluster':
      if v==0:
       block(h,-1.6,-.6,3.6,4.2,4);block(h,1.6,.6,3.6,4.2,4);civic_lounge(h,0,1.8,2.3,2.7,2);portal(h,0,3.21)
      elif v==1:
       block(h,0,-.8,6.7,3.3,5);civic_lounge(h,0,1.5,3,2.2,3);loggia(h,0,2.85,3.3,3);portal(h,0,2.66)
      else:
       block(h,-1.9,0,3.2,4.2,4);block(h,1.9,0,3.2,4.2,3);staircore(h,0,.2,4,1.1,4.2);portal(h,0,2.36)
    elif t=='worker-dorm':
      if v==0:
       block(h,w=8.1,d=3.6,floors=3);block(h,2.4,1.2,3.5,3.6,2);portal(h,-2,1.86)
      elif v==1:
       block(h,-.8,-.65,6.8,3.2,4);civic_lounge(h,1.3,1.75,4.5,2.8);portal(h,1.3,3.21)
      else:
       court(h,w=7.4,d=6.2,floors=3);h.interior='courtyard';civic_lounge(h,0,-2.2,3,1.8,2)
    elif t=='staff-home':
      if v==0:
       block(h,w=6.6,d=4.3,floors=3,roof='hip');loggia(h,0,2.4,6.2,3);portal(h,-2,2.21)
      elif v==1:
       block(h,w=4.8,d=4.2,floors=5);staircore(h,2.6,.8,5,1.1,2.8);portal(h,2.6,2.26)
      else:
       block(h,-1.8,-.3,3.2,4.4,3);block(h,1.8,-.3,3.2,4.4,3);civic_lounge(h,0,1.5,1.4,2.8,2);portal(h,0,2.96)
    elif t=='coliving':
      if v==0:
       block(h,w=5,d=4.6,floors=7);civic_lounge(h,0,2.5,3.5,1.8,2);portal(h,0,3.46)
      elif v==1:
       block(h,w=6.5,d=4.6,floors=3);civic_lounge(h,0,0,6.8,4.9,1);block(h,0,0,5.6,4,3,y=5.11);roofgarden(h,2.8,0,.6,4.5,5.2);portal(h,0,2.51)
      else:
       block(h,-1.6,-.4,3.2,4.1,6);block(h,1.6,-.4,3.2,4.1,6);civic_lounge(h,0,1.8,2.1,2.7,2);block(h,0,1.7,2.1,2.6,2,y=6.76,wall='blue');portal(h,0,3.21)
    elif t=='cohousing':
      h.interior='courtyard'
      if v==0:
       block(h,w=7,d=3.7,floors=2,roof='gable');civic_lounge(h,0,2.5,4.3,2.1);portal(h,0,3.61)
      elif v==1:court(h,w=7.5,d=6,floors=2,closed=True)
      else:
       block(h,-1.5,-.4,4.4,4.4,2);civic_lounge(h,2,.45,2.8,5.3);roofgarden(h,2,.45,2.5,5,1.96);portal(h,2,3.16)
    elif t=='senior-independent':
      if v==0:
       block(h,w=8.6,d=3.8,floors=2,roof='hip',rise=.55);civic_lounge(h,0,2,2.5,2);portal(h,0,3.06)
      elif v==1:
       block(h,-2,0,4,4.3,2);block(h,2,0,4,4.3,2);civic_lounge(h,0,1.25,2,3,1);portal(h,0,2.81)
      else:
       court(h,w=7.8,d=6.3,floors=2);h.interior='courtyard';civic_lounge(h,0,-2.4,3.5,1.6,2)
      # Level apron and broad entry are part of the dedicated design.
      x,_,z=h.entrance;box(h,x,0,z+.1,1.8,.04,1,'base')
    elif t=='senior-care':
      if v==0:
       block(h,-2,-.3,3.8,4.5,2);block(h,2,-.3,3.8,4.5,2);civic_lounge(h,0,1.8,2.4,2.4,2);portal(h,0,3.06)
      elif v==1:court(h,w=8,d=6.8,floors=2,closed=True);h.interior='courtyard'
      else:
       block(h,w=6.8,d=5.2,floors=3);civic_lounge(h,0,2.7,4,1.8);staircore(h,2.9,0,3,1.2,2);portal(h,0,3.66)
    elif t=='supported-home':
      if v==0:
       court(h,w=7,d=5.7,floors=1,closed=False);h.interior='courtyard';box(h,0,.06,0,1.9,.04,5.7,'white')
      elif v==1:
       block(h,-1.8,-.3,3.4,4.2,2);block(h,1.8,-.3,3.4,4.2,2);civic_lounge(h,0,1.2,2.1,2.7,1);portal(h,0,2.61)
      else:
       block(h,w=6,d=4.5,floors=2);civic_lounge(h,-1.7,2.5,2.8,2.3);staircore(h,2.6,1.2,2,1.3,2.5);portal(h,-1.7,3.71)
      x,_,z=h.entrance;box(h,x,0,z+.2,2,.035,1.2,'base')
    elif t=='residence':
      if v==0:
       block(h,w=5.8,d=4.6,floors=6);loggia(h,0,2.6,5.7,6);portal(h,0,2.36)
      elif v==1:
       block(h,-1,0,4.9,4.4,7);civic_lounge(h,2.15,.8,2.3,4.3,2);portal(h,2.15,3.01)
      else:
       block(h,w=4.8,d=4.6,floors=9);civic_lounge(h,0,2.5,3.3,1.8,2);block(h,0,0,2.9,3.2,1,y=15.01);portal(h,0,3.46)

def frozen_plan():
    return {'title':'도시 주거 원안 40유형 / 134종','date':'2026-10-27','authority':'Original urban_housing_discussion detailed plan and explicit production request relayed by parent',
      'types':[{'typeNumber':i,'slug':s,'typeName':n,'variantCount':c,'groupNumber':g,'group':GROUPS[g],'variants':vs} for i,(s,n,c,g,vs) in enumerate(TYPES,1)],
      'totalTypes':40,'totalModels':134,'groupCounts':{GROUPS[g]:sum(t[2] for t in TYPES if t[3]==g) for g in GROUPS},
      'constraints':['independent complete connected building; no detached-building sets without separate user approval','programme-specific independent geometry','no count padding by colour-only copies','raw EduWorld units; bottom centre; Y up; Z front','shared single-storey interior only; no multi-floor reconstruction','facade stairs/decks/balconies are visual only, no walkSurface','preserve all other collections and catalogue ids']}

def metadata(h,stem,name,type_number,slug,v,feature):
    entry={k:round(float(a),5) for k,a in zip(('x','y','z'),h.entrance)};entry['side']='+Z'
    return {'assetId':stem,'koreanName':name,'englishName':f'urban {slug} structure {v+1}','category':'building',
      'colorTreatment':'opaque linear vertex colours; glazing and pale trim offset in front of walls; no alpha or bitmap textures',
      'housing':{'collection':'urban-housing-134','typeNumber':type_number,'typeSlug':slug,'variant':v+1,'designFeatures':feature,
        'entrance':entry,'interiorType':h.interior,'unitSystem':'EduWorld game units','metersPerGameUnit':None,
        'programmeModel':'independent original complete building geometry','set':False,
        'interiorEntry':'existing shared single-floor home/courtyard template via ground portal; not a reconstruction of facade floors',
        'placement':{'mode':'ground','runtime':'ground-supported','simulation':False},
        'unsupported':['facade stairs/decks/balconies height-aware walking','interior floor travel','water anchoring','adaptive steep-slope foundations'],
        'createdDate':'2026-10-27','futureInteriorAnchors':{'entry':entry,'exteriorOnly':True,'needsInteriorDesign':True}}}

def previews(h,r):
    render(h,ROOT/r['preview'],640,yaw=-.62,pitch=.68 if h.interior=='courtyard' else .52)
    render(h,ROOT/r['frontPreview'],640,yaw=0,pitch=0)
    render(h,ROOT/r['sidePreview'],640,yaw=math.pi/2,pitch=0)

def common_scale(h,path,size=600,scale=16):
    render(h,path,size,fixed_scale=scale,yaw=-.6,pitch=.57)
    vertices=np.array([p for ts in h.mesh.tris.values() for t in ts for p in t[:3]])
    cy,sy=math.cos(-.6),math.sin(-.6);cp,sp=math.cos(.57),math.sin(.57)
    rot=np.array([[cy,0,sy],[sy*sp,cp,-cy*sp],[-sy*cp,sp,cy*cp]])
    pts=vertices@rot.T;mid=(pts.min(0)+pts.max(0))/2
    gx=size/2-mid[0]*scale;gy=size*.51+mid[1]*scale
    out=Image.new('RGB',(size,size),'#f0ede4');im=Image.open(path)
    out.paste(im,(round(size/2-gx),round(size*.9-gy)));out.save(path)

def sheets(rows):
    for start in range(0,len(rows),12):
      sample=rows[start:start+12];sheet=Image.new('RGB',(1800,math.ceil(len(sample)/4)*410),'#f0ede4');draw=ImageDraw.Draw(sheet)
      for i,r in enumerate(sample):
       x=i%4*450;y=i//4*410;sheet.paste(Image.open(ROOT/r['preview']).resize((440,345)),(x+5,y))
       draw.text((x+12,y+346),f'{r["number"]:03} {r["typeName"]}',font=font(17),fill='#344b54');draw.text((x+12,y+373),r['variantName'],font=font(16),fill='#5b7473')
      sheet.save(ROOT/f'overview-{start+1:03}-{start+len(sample):03}.jpg',quality=92)
    # One sample per type, all shown at 16 px per game unit and a common ground baseline.
    picks=[next(r for r in rows if r['typeNumber']==i) for i in range(1,41)]
    ref=House();ref.box(0,0,0,4.9,4.4,4.7,'base');ref.finalize()
    for start in range(0,40,6):
      sample=picks[start:start+6];sheet=Image.new('RGB',(1800,1320),'#f0ede4');draw=ImageDraw.Draw(sheet)
      for i,r in enumerate(sample):
       h=make(r['family'],0);tmp=ROOT/'source'/'.scale.png';common_scale(h,tmp)
       x=i%3*600;y=i//3*660;sheet.paste(Image.open(tmp),(x,y));draw.text((x+14,y+603),r['typeName'],font=font(19),fill='#344b54');draw.text((x+14,y+632),'16px / 게임 단위 · 동일 지면 기준',font=font(15),fill='#5b7473')
      sheet.save(ROOT/f'scale-{start+1:02}-{start+len(sample):02}.jpg',quality=94)
    tmp=ROOT/'source'/'.scale.png';common_scale(ref,tmp);im=Image.open(tmp).copy();draw=ImageDraw.Draw(im);draw.text((10,5),'기존 정원 단독주택 치수 상자',font=font(22),fill='#344b54');draw.text((10,40),'4.9 × 4.7 × 4.4 단위 · 같은 축척',font=font(18),fill='#5b7473');im.save(ROOT/'scale-reference.png');tmp.unlink(missing_ok=True)

def gallery(rows):
    # Reuse the existing project's offline three.js/GLB viewer and disposal logic.
    import importlib.util
    spec=importlib.util.spec_from_file_location('rural_gallery_tools',ROOT.parent/'rural-climate-terrain-60'/'source'/'build_rural.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.ROOT=ROOT
    mod.GROUPS=[(s,n,vs) for s,n,c,g,vs in TYPES]
    adapted=[{**r,'rearPreview':r['sidePreview']} for r in rows];mod.gallery(adapted)
    file=ROOT/'gallery.html';doc=file.read_text(encoding='utf-8')
    a=doc.index('<header>');b=doc.index('<main>')
    options=''.join(f'<option value="{s}">{n} · {c}종</option>' for s,n,c,g,vs in TYPES)
    header='<header><h1>도시 주거 40유형 · 134종</h1><p>저층 주택가부터 고층 도심지까지 · 독립 완성 건물 · 밝은 불투명 저폴리곤</p><p>각 모델은 구조가 다른 원안 대응 모델입니다. 미리보기는 화면에 맞춘 크기이며 실제 크기는 동일 축척판에서 확인하세요. 게임에서는 공통 단층 주거/중정 실내로 전환합니다. 외관 계단·발코니 보행과 다층 내부 이동은 포함하지 않습니다.</p><p><a href="catalog.csv">전체 표</a> · <a href="original-plan-mapping.csv">원안 대응표</a> · <a href="scale-index.html">동일 축척판</a> · <a href="entry-preview.html">게임 출입 체험</a> · <a href="README.md">사양·지원 범위</a></p><input id="q" placeholder="이름·형태 검색" aria-label="검색"><select id="g" aria-label="유형"><option value="all">모든 유형</option>'+options+'</select> <span id="count">134개</span></header>'
    doc=doc[:a]+header+doc[b:];doc=doc.replace('<title>농촌·기후·지형 주거 60종</title>','<title>도시 주거 40유형 · 134종</title>')
    # Preserve the viewer, improve individual cards to show all three delivered views.
    a=doc.index('<main>');b=doc.index('</main>')+len('</main>');cards=[]
    for r in rows:
      d=r['dimensions'];cards.append(f'<article data-family="{r["family"]}" data-search="{html.escape(r["name"]+r["features"])}"><img loading="lazy" src="{r["preview"]}" alt="{r["name"]}"><section><small>{r["number"]:03} · {r["group"]}</small><h2>{r["name"]}</h2><p>{r["features"]}</p><small>{d["width"]:.2f} × {d["depth"]:.2f} × {d["height"]:.2f} 단위 · {r["triangles"]:,} 삼각형</small><p><button data-view="{r["number"]-1}">3D 보기</button> <a href="{r["glb"]}" download>GLB</a> · <a href="{r["frontPreview"]}">정면</a> · <a href="{r["sidePreview"]}">측면</a> · <a href="{r["preview"]}">사선</a> · <a href="{r["glb"].replace(".glb",".asset.json")}">사양</a></p></section></article>')
    file.write_text(doc[:a]+'<main>'+''.join(cards)+'</main>'+doc[b:],encoding='utf-8')
    scales=sorted(ROOT.glob('scale-*.jpg'));links=''.join(f'<p><a href="{p.name}"><img style="width:100%;max-width:1500px" src="{p.name}" alt="동일 축척판"></a></p>' for p in scales)
    (ROOT/'scale-index.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><title>도시 주거 동일 축척</title><body style="background:#f0ede4;font-family:Malgun Gothic"><h1>모두 같은 축척 · 같은 지면 기준</h1><p>16픽셀 = 1 게임 단위. 실제 미터 환산은 하지 않았습니다.</p><img src="scale-reference.png" width="600">'+links+'</body></html>',encoding='utf-8')

def main():
    p=argparse.ArgumentParser();p.add_argument('--types',default='');p.add_argument('--no-previews',action='store_true');p.add_argument('--gallery-only',action='store_true');args=p.parse_args()
    if args.gallery_only:gallery(json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))['assets']);return
    ROOT.mkdir(parents=True,exist_ok=True);RUN.mkdir(parents=True,exist_ok=True)
    (ROOT/'input-specification.json').write_text(json.dumps(frozen_plan(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    rows=[];selected={int(s) for s in args.types.split(',') if s};number=0
    for ti,(slug,label,count,group,variants) in enumerate(TYPES,1):
      folder=ROOT/f'{ti:02}-{slug}';folder.mkdir(exist_ok=True)
      for v,feature in enumerate(variants):
       number+=1
       if selected and ti not in selected:continue
       h=make(slug,v);stem=f'ew3d-bld-res-urban-{slug}-{v+1:03}-v1';name=f'{label} · {feature}';file=folder/(stem+'.glb')
       meta=metadata(h,stem,name,ti,slug,v,feature);extra,nbytes=export_glb(h.mesh,str(file),meta,MATERIALS)
       geom=np.array([p for mat in sorted(h.mesh.tris) for tr in h.mesh.tris[mat] for p in tr[:3]],dtype='<f4').tobytes()
       relative=file.relative_to(ROOT).as_posix()
       r={'number':number,'typeNumber':ti,'family':slug,'typeName':label,'groupNumber':group,'group':GROUPS[group],'variant':v+1,'variantName':feature,'name':name,'features':feature,
          'assetId':stem,'glb':relative,'dimensions':extra['nominalDimensionsGameUnits'],'entrance':meta['housing']['entrance'],'interiorType':h.interior,
          'placement':meta['housing']['placement'],'triangles':extra['triangleCount'],'bytes':nbytes,'geometrySHA256':hashlib.sha256(geom).hexdigest(),'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),
          'preview':relative.replace('.glb','-oblique.png'),'frontPreview':relative.replace('.glb','-front.png'),'sidePreview':relative.replace('.glb','-side.png')}
       sidecar={**r,'koreanName':label,'variantName':feature,'englishName':meta['englishName'],'dimensionsGameUnits':r['dimensions'],'recommendedDisplayScale':1,
          'unitSystem':'EduWorld game units','metersPerGameUnit':None,'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z','rotationAxis':'+Y',
          'structuralBoxes':h.structural_boxes,'interiorEntry':meta['housing']['interiorEntry'],'unsupported':meta['housing']['unsupported'],'walkSurface':None,
          'license':'internal project asset; not assigned for public redistribution','author':'EduWorld Project','originalPlanType':ti,'independentCompleteBuilding':True,'isPlacementSet':False,
          'collisionRecommendation':'conservative blocking bounding box; internal courtyard is reached via existing shared courtyard portal, not outdoor walking'}
       file.with_suffix('.asset.json').write_text(json.dumps(sidecar,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
       if not args.no_previews:previews(h,r)
       rows.append(r);print(f'{number:03}/134 {name}: {r["triangles"]} tris',flush=True)
    if selected:
      (RUN/'sample-models.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8');return
    assert len(rows)==134 and len({r['geometrySHA256'] for r in rows})==134
    manifest={'title':'도시 주거40유형134종','date':'2026-10-27','typeCount':40,'count':134,'groupCounts':frozen_plan()['groupCounts'],'unitSystem':'EduWorld game units','metersPerGameUnit':None,'sources':SOURCES,'scope':'134 independent original exterior assets with common single-floor interior portal metadata; no detached-building placement sets','assets':rows}
    (ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    fields=['number','typeNumber','typeName','variant','variantName','group','features','assetId','glb','triangles','bytes','geometrySHA256']
    for name in ('catalog.csv','original-plan-mapping.csv'):
      with (ROOT/name).open('w',encoding='utf-8-sig',newline='') as f:
       w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    if not args.no_previews:sheets(rows)
    gallery(rows);print('COMPLETE 40 types / 134 GLB / specifications / 402 views / gallery / scale plates',flush=True)

if __name__=='__main__':main()

