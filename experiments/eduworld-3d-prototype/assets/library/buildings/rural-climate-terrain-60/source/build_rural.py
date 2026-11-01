"""60 original rural/environment-responsive houses; reuse the established mesh pipeline.

Run: python -X utf8 source/build_rural.py
Raw game coordinates, opaque linear vertex colours, bottom centre, Y up, Z front.
"""
from pathlib import Path
import csv
import hashlib
import html
import json
import math
import sys
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT.parents[3]
sys.path.insert(0, str(ROOT.parent / 'regional-housing-62' / 'source'))
from build_housing import House, P, MATERIALS, render, font, dome
from mesh_core import export_glb

# Each entry is a structural design, not a palette variation.
GROUPS = [
 ('farm', '농촌 생활', [
  ('long-farm', '긴 처마 농가', '긴 주거동·작업 처마·장작 보관'),
  ('l-farm', 'ㄱ자 작업마당 농가', '연결된 직각 날개·열린 작업마당'),
  ('u-farm', 'ㄷ자 안마당 농가', '연결된 세 날개·보호된 안마당'),
  ('barn-home', '헛간 전환 주택', '높은 꺾임지붕·다락 채광·큰 미닫이문'),
  ('orchard', '과수원 베란다 주택', '측면 긴 베란다·과실 선반·낮은 지붕'),
  ('dairy', '축사 연결 농가', '높은 거주동·낮은 연결 작업동·환기탑'),
  ('vineyard', '포도밭 테라스 주택', '돌기단·그늘 퍼걸러·긴 테라스'),
  ('greenhouse', '온실 연결 농가', '주거동 옆 투명색 온실·반복 프레임'),
  ('granary', '저장 다락 농가', '돌출 저장 다락·외부 적재 처마'),
  ('modern-farm', '현대 채광 농가', '엇갈린 두 박공·큰 창·태양광 캐노피')]),
 ('cold', '한랭·적설', [
  ('vestibule', '이중 현관 한랭 주택', '작은 외피·돌출 방풍실·굴뚝'),
  ('snow-gable', '급경사 적설 주택', '급한 지붕·지붕창·덮인 현관'),
  ('a-frame', '설원 A프레임 주택', '지면 가까이 내려오는 삼각 지붕·전면 채광'),
  ('gambrel', '다락형 꺾임지붕 주택', '두 단계 경사·넓은 다락·측면 창'),
  ('split-foyer', '높인 현관 산촌 주택', '높인 기단·현관 계단·긴 장작 처마'),
  ('windbreak', '바람막이 ㄱ자 주택', '낮은 바람막이 날개·안쪽 출입'),
  ('sunroom', '일사 확보 온실 현관집', '돌출 유리색 현관·낮은 겨울 햇빛 창'),
  ('turf-loft', '잔디 외피 다락집', '두꺼운 식생 외피·작은 돌출 박공'),
  ('alpine-stone', '석조 산악 주택', '두꺼운 돌기단·넓은 목재 발코니'),
  ('compact-hip', '한랭지 모임지붕 주택', '작은 개구부·모임지붕·방풍 출입실')]),
 ('dry', '고온·건조', [
  ('adobe', '두꺼운 흙벽 주택', '깊은 창턱·낮은 평지붕·흙벽 버트레스'),
  ('court', '그늘 중정 주택', '세 면의 연결 거주동·중정 회랑'),
  ('windtower', '쌍 바람탑 주택', '높이가 다른 두 환기탑·평지붕'),
  ('vault', '연속 볼트 주택', '세 개의 반원통 지붕·좁은 채광창'),
  ('dome', '돔 거주 주택', '둥근 돔 지붕·직사각 현관동'),
  ('pergola', '차양 격자 주택', '전면 깊은 퍼걸러·두꺼운 기둥'),
  ('slit', '깊은 벽체 창 주택', '좁고 깊은 세로창·높은 벽체'),
  ('oasis', '오아시스 회랑 주택', 'ㄱ자 거주동·그늘 회랑·물 저장조'),
  ('terraced', '계단 옥상 주택', '물러선 상층·옥상 그늘막'),
  ('berm-dry', '흙둑 단열 주택', '측면 흙둑·노출 정면·환기 굴뚝')]),
 ('tropical', '열대·다우', [
  ('breezeway', '바람길 연결 주택', '두 연결 거주동·가운데 덮인 통풍 통로'),
  ('wrap-veranda', '둘레 베란다 주택', '사방 처마·둘레 마루·가벼운 기둥'),
  ('butterfly', '빗물 집수 나비지붕 주택', '가운데 낮은 두 지붕·빗물통'),
  ('clerestory', '높은 환기창 주택', '단차 지붕·띠 환기창·그늘 포치'),
  ('louver', '루버 외피 주택', '외부 수평 루버·엇갈린 차양판'),
  ('raised-hip', '고상 통풍 주택', '짧은 기둥·높은 마루·큰 모임지붕'),
  ('rain-catch', '우기 집수 주택', '긴 비막이 처마·빗물받이·저수통'),
  ('cross-wing', '십자 통풍 주택', '직교하는 연결 거주동·네 방향 창'),
  ('deep-eave', '깊은 박공 처마 주택', '길게 뻗은 지붕·열린 현관·통풍 격자'),
  ('double-roof', '이중 통기지붕 주택', '띄운 상부 지붕·사이 환기층')]),
 ('water', '수변·홍수', [
  ('flood-piles', '홍수 대응 말뚝 주택', '긴 기둥·개방 하부·외부 계단'),
  ('coast-brace', '해안 가새 주택', '교차 가새·높인 생활층·짧은 처마'),
  ('river-veranda', '강변 높은 베란다집', '넓은 높은 마루·측면 계단'),
  ('lake-jetty', '호숫가 접안 주택', '연결 데크·접안 말뚝·낮은 몸체'),
  ('pontoon', '폰툰 수상 주택', '두 부력체·둘레 데크·접근 경사판'),
  ('houseboat', '정박형 주거선', '평저 선체·선수 데크·좁고 긴 거주실'),
  ('amphibious', '가이드 기둥 수륙 주택', '부력 기초·상승 유도 기둥·분리형 경사판'),
  ('estuary', '하구 교각 주택', '반복 교각·가벼운 상부·긴 출입 데크'),
  ('storm', '해안 소형 방풍 주택', '낮은 모임지붕·덧문·높인 콘크리트 기둥'),
  ('wet-season', '계절 침수 대응 주택', '긴 기둥·큰 지붕·높은 저장 다락')]),
 ('terrain', '경사·특수 지형', [
  ('split-level', '경사지 단차 주택', '높이가 다른 두 연결 생활동·단차 기초'),
  ('slope-step', '계단식 경사지 주택', '세 단계 테라스·뒤로 물러선 지붕'),
  ('slope-piers', '경사지 긴기둥 주택', '뒤쪽 짧고 앞쪽 긴 기둥·상부 마루'),
  ('cantilever', '절벽 돌출 주택', '후면 지지동·돌출 거주동·사선 지지'),
  ('ridge', '능선형 좁은 주택', '좁고 긴 몸체·분절 지붕·바람막이 벽'),
  ('rock-shelter', '암반 그늘 주택', '자립 암반 캐노피·안쪽 주거 정면'),
  ('earth-berm', '흙덮개 주택', '자체 흙둑 외피·잔디 지붕·정면 출입'),
  ('sunken', '선큰마당 주택', '낮은 거주동·둘레 흙벽·개방 채광마당'),
  ('tree-platform', '수목 플랫폼 주택', '자체 지지 줄기·높은 마루·계단'),
  ('suspended', '현수 플랫폼 주택', '독립 지지 프레임·현수 케이블·높은 생활층')])]

SOURCES = [
 {'title':'YourHome – Design for climate', 'url':'https://www.yourhome.gov.au/passive-design/design-climate'},
 {'title':'YourHome – Passive cooling', 'url':'https://www.yourhome.gov.au/passive-design/passive-cooling'},
 {'title':'FEMA – Coastal construction manual', 'url':'https://www.fema.gov/sites/default/files/2020-08/fema55_volii_combined_rev.pdf'}]

def roof_at(h,x,z,w,d,y,rise=1,kind='gable',color='roof',angle=0):
    old=h.transform; h.transform=(x,0,z,angle)
    h.roof(w,d,y,rise,kind,color); h.transform=old

def rail(h,x,z,w,y,opening=.95):
    for sign in (-1,1):
        a=sign*(opening/2+(w-opening)/4)
        h.box(x+a,y+.65,z,(w-opening)/2,.055,.065,'white')
        for p in np.linspace(opening/2,w/2,max(2,int(w*2))):
            h.box(x+sign*float(p),y,z,.045,.65,.045,'lightwood',1)

def stair(h,x,z,y,width=1):
    n=max(2,math.ceil(y/.18)); run=.19
    for i in range(n):h.box(x,i*y/n,z+(n-i-.5)*run,width,y/n+.015,run+.025,'base')
    for sign in (-1,1):
        h.beam((x+sign*width/2,.65,z+n*run),(x+sign*width/2,y+.65,z),.035,'wood')
    return z+n*run

def pergola(h,x,z,w,d,y=2.1):
    for xx in (x-w/2,x+w/2):
        for zz in (z-d/2,z+d/2):h.box(xx,0,zz,.1,y,.1,'wood',1)
    for xx in np.linspace(x-w/2,x+w/2,8):h.box(float(xx),y,z,.075,.1,d+.18,'lightwood',1)

def tank(h,x,z,y=0):
    h.cylinder(x,y,z,.4,.85,'turquoise',16)
    h.cylinder(x,y+.85,z,.43,.08,'white',16)

def gambrel(h,w,d,y):
    # Two pitches, all front/back gable faces wound explicitly outward.
    profile=[(-w/2,y),(-w*.34,y+.9),(0,y+1.45),(w*.34,y+.9),(w/2,y)]
    for (x,a),(xx,b) in zip(profile,profile[1:]):
        h.face([(x,a,-d/2),(xx,b,-d/2),(xx,b,d/2),(x,a,d/2)],'roof',1,(0,1,0))
    for sign in (-1,1):
        pts=[(x,yy,sign*d/2) for x,yy in profile]
        h.face(pts,'cream',0,(0,0,sign))

def mass(h,x=0,z=0,w=3.8,d=3,hgt=2,y=.18,wall='cream',roof='gable',rise=1):
    h.module(x,z,w,d,hgt,y=y,wall=wall,roof=roof,roofcolor='roof',rise=rise)
    h.entrance=(x,y,z+d/2+.14)

def elevated(h,w=3.5,d=2.8,y=1.5,brace=False,wall='cream',hip=False):
    for x in (-w*.42,w*.42):
        for z in (-d*.4,d*.4):h.box(x,0,z,.18,y,.18,'wood',1)
    if brace:
        for z in (-d*.4,d*.4):
            for sign in (-1,1):h.beam((-w*.42,.08,z),(w*.42,y-.08,z),.045,'wood') if sign==1 else h.beam((w*.42,.08,z),(-w*.42,y-.08,z),.045,'wood')
    # module() uses a thin floor immediately below y, leaving the undercroft open.
    mass(h,w=w,d=d,hgt=1.8,y=y,wall=wall,roof='hip' if hip else 'gable',rise=.85)
    h.box(0,y-.12,d/2+.45,w+.35,.12,.9,'lightwood',1)
    rail(h,0,d/2+.9,w+.35,y)
    end=stair(h,0,d/2+.92,y)
    h.entrance=(0,0,end+.08) # Ground-level portal at foot of access stair.
    return y

def make(group,v):
    h=House(); w=3.6+(v%3)*.25; d=2.8+(v%2)*.3
    if group=='farm':
        if v==0:
            mass(h,w=5.7,d=2.7);h.porch(0,1.85,5.8,1,.18,1.8)
            for yy in (.2,.42,.64):
                for xx in (-2.35,-2.05,-1.75):h.beam((xx,yy,1.5),(xx,yy,2),.09,'lightwood')
        elif v in (1,2):
            mass(h,z=-.7,w=5.7,d=2.4)
            h.module(-2,.9,1.7,3.2,1.8,roofcolor='tile',doors=False)
            if v==2:h.module(2,.9,1.7,3.2,1.8,roofcolor='tile',doors=False)
            h.entrance=(0,.18,.64)
        elif v==3:
            mass(h,w=4.4,d=3.7,hgt=2.4,roof='none');gambrel(h,4.8,4.1,2.58)
            h.door(0,.18,1.93,1.25,1.75);h.window(0,2.85,2.07,.7,.65)
        elif v==4:
            mass(h,w=4,d=3);h.porch(2.35,0,.9,3.2,.18,1.85,False)
            for zz in (-.9,0,.9):h.box(2.3,.4,zz,.65,.12,.55,'lightwood',1)
        elif v==5:
            mass(h,x=-.8,w=3.3,hgt=2.7);h.module(1.6,.2,2.3,3.2,1.55,roofcolor='tile',doors=False)
            roof_at(h,1.6,.2,.6,.6,2.8,.4);h.box(1.6,2.35,.2,.4,.5,.4,'white')
        elif v==6:
            mass(h,w=4.5,d=3.2,y=.45,wall='stone');pergola(h,0,2.45,4.4,1.5)
            h.box(0,0,2.4,4.8,.16,1.7,'base');h.entrance=(0,0,3.3)
        elif v==7:
            mass(h,x=-.7,w=3.3,d=3.4)
            h.box(1.7,.18,0,1.65,1.45,3.3,'glass',2);roof_at(h,1.7,0,1.8,3.5,1.63,.6,color='glass')
            for zz in np.linspace(-1.65,1.65,7):h.box(2.55,.18,float(zz),.055,1.55,.055,'white')
            for yy in (.2,.9,1.6):h.box(2.56,yy,0,.055,.055,3.3,'white')
        elif v==8:
            mass(h,w=4.3,d=3.2,hgt=2.8,roof='none');gambrel(h,4.7,3.6,2.98)
            h.box(0,2,1.7,3.5,.7,.45,'lightwood',1);h.porch(0,2,4.4,.8,.18,1.65)
        else:
            mass(h,x=-1,w=2.8,d=3.6,hgt=2.5);h.module(1.2,.5,2.6,3.3,1.9,roofcolor='tile',doors=False)
            h.porch(-1,2.3,2.7,1,.18,1.7);h.box(-1,2.35,2.3,2.5,.06,.8,'blue',2)
    elif group=='cold':
        if v==2:
            mass(h,w=3.7,d=3.8,hgt=1.25,roof='none');roof_at(h,0,0,4.1,4.2,.25,3.7,angle=math.pi/2)
            # Explicit front triangle and window outside its plane.
            h.face([(-1.85,.25,2.11),(1.85,.25,2.11),(0,3.95,2.11)],'cream',0,(0,0,1))
            h.window(0,2,2.14,.65,.85);h.door(0,.18,2.14,.8,1.5);h.entrance=(0,.18,2.3)
        elif v==3:
            mass(h,w=4,d=3.4,hgt=2.2,roof='none');gambrel(h,4.4,3.8,2.38)
        elif v==5:
            mass(h,z=-.5,w=3.9,d=2.8,hgt=2.25,rise=1.3);h.module(-2,1,1.3,3,1.7,roofcolor='roof',doors=False)
        elif v==6:
            mass(h,w=3.8,d=3.3,hgt=2.4,rise=1.45)
            h.module(0,2.15,2,1.1,1.5,wall='glass',roof='hip',roofcolor='roof',windows=False)
            h.entrance=(0,.18,2.85)
        elif v==7:
            mass(h,w=3.4,d=3.6,hgt=1.9,roof='none',wall='wood')
            roof_at(h,0,0,3.9,4,2.08,1.5,color='grass')
            for sign in (-1,1):h.box(sign*1.7,0,-.2,.35,2,3.5,'grass',1)
            h.module(.4,1.3,1.2,1.6,.8,y=2.3,roofcolor='roof')
        elif v==8:
            mass(h,w=4.6,d=3.6,hgt=3,y=.3,wall='stone',rise=1.45)
            h.box(0,1.8,2.15,4.7,.15,.9,'lightwood',1);rail(h,0,2.6,4.7,1.95)
        else:
            height=2.8 if v==1 else 2.2; yy=.75 if v==4 else .18
            mass(h,w=w,d=d,hgt=height,y=yy,wall='cream',roof='hip' if v==9 else 'gable',rise=1.65 if v==1 else 1.1)
            if v in (0,9):
                h.module(0,d/2+.45,1.25,1.1,1.65,wall='wood',roofcolor='roof');h.entrance=(0,.18,d/2+1.14)
            if v==1:h.module(.7,.1,1.2,1.4,.85,y=3,roofcolor='roof')
            if v==4:
                end=stair(h,0,d/2+.1,yy);h.entrance=(0,0,end+.1);h.porch(-1.3,d/2+.4,1.2,.8,yy,1.6)
        h.box(-.95,2.5,-.6,.35,1.1,.42,'brick');h.box(-.95,3.6,-.6,.45,.1,.52,'white')
    elif group=='dry':
        if v in (1,7):
            h.courtyard(5.8 if v==1 else 6.5,4.8,2,'persian',openfront=True)
            h.entrance=(0,.15,2.5)
            if v==7:tank(h,2.2,1)
        elif v==3:
            mass(h,w=4.8,d=3.5,hgt=1.8,wall='sand',roof='none')
            for cx in (-1.6,0,1.6):
                for i in range(16):
                    a,b=i*math.pi/16,(i+1)*math.pi/16
                    h.face([(cx+.85*math.cos(a),1.98+.85*math.sin(a),-1.85),(cx+.85*math.cos(b),1.98+.85*math.sin(b),-1.85),(cx+.85*math.cos(b),1.98+.85*math.sin(b),1.85),(cx+.85*math.cos(a),1.98+.85*math.sin(a),1.85)],'sand',1,(math.cos((a+b)/2),math.sin((a+b)/2),0))
                for sign in (-1,1):h.face([(cx-.85,1.98,sign*1.85),(cx+.85,1.98,sign*1.85)]+[(cx+.85*math.cos(i*math.pi/16),1.98+.85*math.sin(i*math.pi/16),sign*1.85) for i in range(17)],'sand',0,(0,0,sign))
        elif v==4:
            h.cylinder(0,0,0,1.8,1.8,'sand',24);dome(h,0,1.8,0,1.95,1.3,'sand')
            h.module(0,1.7,1.55,1.35,1.6,wall='white',roof='flat',roofcolor='sand');h.entrance=(0,.18,2.5)
        else:
            h.slit_windows=v==6
            mass(h,w=4.1 if v!=8 else 4.8,d=3.2,hgt=2.8 if v==6 else 2,wall='earth' if v==0 else 'sand',roof='flat')
            if v==0:
                for x in (-1.9,1.9):h.box(x,0,1.8,.36,1.5,.45,'earth')
            if v==2:h.windtower(-1.5,-.8,4.2);h.windtower(1.45,-.8,3.5)
            if v==5:pergola(h,0,2.5,4.1,1.6)
            if v==8:
                h.module(-.7,-.5,2.8,2.1,1.65,y=2.35,wall='sand',roof='flat',roofcolor='sand',doors=False);pergola(h,1,1.2,1.7,.7,y=2.65)
            if v==9:
                for x in (-2.15,2.15):h.box(x,0,-.25,.65,1.4,3.3,'earth')
                h.box(-1,2.15,-.6,.3,.9,.35,'sand')
    elif group=='tropical':
        if v==0:
            mass(h,x=-1.45,w=2.2,d=3.2,hgt=1.95)
            h.module(1.45,0,2.2,3.2,1.95,roofcolor='roof',doors=False)
            h.box(0,.08,0,.7,.1,3.1,'lightwood',1);roof_at(h,0,0,.9,3.5,2.25,.3)
            h.entrance=(0,0,1.72)
        elif v==5:elevated(h,w=3.8,d=3,y=.85,hip=True,wall='lightwood')
        else:
            mass(h,w=w,d=d,hgt=2.05,roof='none' if v in (2,3,9) else 'hip',rise=1.05,wall='white')
            if v==1:
                h.box(0,.08,0,w+1.1,.12,d+1.1,'lightwood',1);roof_at(h,0,0,w+1.7,d+1.7,2.35,1,'hip')
                for x in (-w/2-.4,w/2+.4):
                    for z in (-d/2-.4,d/2+.4):h.box(x,.2,z,.08,2.15,.08,'wood',1)
                h.entrance=(0,0,d/2+.68)
            if v==2:
                for sign in (-1,1):
                    h.face([(0,2.25,-d/2-.4),(sign*(w/2+.4),2.9,-d/2-.4),(sign*(w/2+.4),2.9,d/2+.4),(0,2.25,d/2+.4)],'roof',1,(0,1,0))
                tank(h,w/2+.7,-.9)
            if v==3:
                roof_at(h,-w/4,0,w/2+.2,d+.7,2.3,.4)
                h.box(w/4,2.23,0,w/2,.65,d,'cream');roof_at(h,w/4,0,w/2+.4,d+.7,2.88,.35)
                h.window(.5,2.45,d/2+.04,1.1,.3)
            if v==4:
                for yy in np.arange(.55,1.8,.2):
                    for x in (-w*.28,w*.28):h.box(x,float(yy),d/2+.19,.9,.07,.2,'lightwood',1)
            if v==6:
                h.porch(0,d/2+.65,w+1,1.3,.18,1.8);tank(h,-w/2-.7,d/2-.2)
                h.box(-w/2-.55,.1,d/2+.6,.06,2.2,.06,'white')
            if v==7:h.module(0,.7,2.1,5,1.9,roofcolor='tile',doors=False);h.door(0,.18,3.25);h.entrance=(0,.18,3.4)
            if v==8:
                roof_at(h,0,.5,w+.9,d+2.1,2.35,1.25)
                h.porch(0,d/2+.85,w,1.5,.18,1.9,False);h.entrance=(0,0,d/2+1.65)
            if v==9:
                roof_at(h,0,0,w+.4,d+.4,2.23,.85)
                for x in (-w*.4,w*.4):h.box(x,3.08,0,.08,.35,.08,'wood',1)
                roof_at(h,0,0,w+1,d+1,3.43,.75)
    elif group=='water':
        if v in (0,1,2,7,8,9):
            elevated(h,w=4.5 if v==2 else w,d=d,y=[1.7,2.15,1.5,0,0,0,0,2.4,1.4,2.1][v],brace=v in (1,7),wall='white' if v==8 else 'cream',hip=v==8)
            if v==9:h.module(0,-.3,2.5,1.7,.8,y=4.15,wall='lightwood',roofcolor='roof',doors=False)
            if v==8:
                for x in (-w*.28,w*.28):h.box(x,2,d/2+.16,.65,.8,.09,'blue',1)
        elif v==3:
            elevated(h,w=4,d=3,y=.65)
            h.box(2.4,.53,1.5,1.1,.12,4.8,'lightwood',1)
            for zz in (-.7,1.5,3.6):h.box(2.95,0,zz,.13,1,.13,'wood',1)
        elif v==5:
            # A chamfered flat-bottom hull, distinct from the rectangular pontoon model.
            ring=[(-1.55,-2.4),(1.55,-2.4),(1.55,1.8),(.85,2.6),(-.85,2.6),(-1.55,1.8)]
            h.face([(x,.05,z) for x,z in reversed(ring)],'blue',1,(0,-1,0))
            h.face([(x,.55,z) for x,z in ring],'lightwood',1,(0,1,0))
            for a,b in zip(ring,ring[1:]+ring[:1]):h.face([(a[0],.05,a[1]),(b[0],.05,b[1]),(b[0],.55,b[1]),(a[0],.55,a[1])],'blue',1,(a[0]+b[0],0,a[1]+b[1]))
            mass(h,w=2.6,d=3.2,y=.6,hgt=1.65,roof='hip',rise=.65);rail(h,0,2.4,1.75,.6);h.entrance=(0,0,2.72)
        else:
            for xx in (-1.4,1.4):h.box(xx,0,0,.65,.5,4.2,'blue',1)
            h.box(0,.5,0,4.1,.15,4.3,'lightwood',1)
            mass(h,w=3.2,d=2.9,hgt=1.8,y=.65,roof='hip',rise=.8)
            rail(h,0,2.12,4,.65);end=stair(h,0,2.15,.65);h.entrance=(0,0,end+.05)
            if v==6:
                for xx in (-2,2):
                    for zz in (-1.7,1.7):h.box(xx,0,zz,.13,3.6,.13,'wood',1)
    else:
        if v in (0,1):
            levels=2 if v==0 else 3
            for i in range(levels):
                x=(i-(levels-1)/2)*1.65; yy=.2+i*.55
                h.box(x,0,-i*.15,1.8,yy,3.3,'stone')
                h.module(x,-i*.15,1.7,3.1,1.9,y=yy,roofcolor='roof',doors=False)
            h.door(-(levels-1)*.825,.2,1.62);h.entrance=(-(levels-1)*.825,.2,1.8)
        elif v==2:
            elevated(h,w=4.2,d=3.3,y=2.1,brace=True)
            # Additional short uphill plinth at rear; geometry remains portable.
            h.box(0,0,-1.45,4.4,1.4,.65,'stone')
        elif v==3:
            mass(h,x=-.9,w=2.3,d=3.1,hgt=3,wall='stone')
            h.module(1.35,.6,2.7,3,1.8,y=1.25,wall='white',roof='flat',roofcolor='roof',doors=False)
            for zz in (-.6,1.5):h.beam((0,.3,zz),(2.5,1.2,zz),.1,'wood')
        elif v==4:
            mass(h,w=2.5,d=5.8,hgt=2.1)
            h.module(0,-1.4,2.7,2.6,.45,y=2.3,roofcolor='roof',windows=False,doors=False)
            h.box(-1.4,0,0,.18,1.2,4.8,'stone')
        elif v==5:
            mass(h,w=3.6,d=2.6,hgt=1.8,roof='none',wall='earth')
            for x in (-2,2):
                h.box(x,0,-.2,.5,2.4,3.4,'stone')
            outline=[(-2.55,-1.8),(-1.1,-2.25),(1.9,-1.85),(2.6,-.5),(2.25,1.75),(.6,2),(-2.1,1.6)]
            for a,b in zip(outline,outline[1:]+outline[:1]):
                h.face([(a[0],2.35,a[1]),(b[0],2.35,b[1]),(.1,3.15,-.4)],'stone',0,(0,1,0))
                h.face([(a[0],2.13,a[1]),(b[0],2.13,b[1]),(b[0],2.35,b[1]),(a[0],2.35,a[1])],'base',0,(a[0]+b[0],0,a[1]+b[1]))
            h.face([(x,2.13,z) for x,z in outline],'stone',0,(0,-1,0))
        elif v==6:
            mass(h,w=3.7,d=3.6,hgt=1.8,roof='none',wall='wood')
            roof_at(h,0,0,4.2,3.9,2,.65,color='grass')
            for sign in (-1,1):
                h.box(sign*2,0,0,.65,1.1,3.6,'earth');h.box(sign*1.9,1.1,-.15,.55,.8,3.3,'grass',1)
            h.box(0,0,-1.85,4.3,1.8,.7,'earth')
        elif v==7:
            h.courtyard(5.7,4.8,1.7,'persian',openfront=True);h.entrance=(0,.15,2.55)
            for xx in (-2.9,2.9):h.box(xx,0,-.3,.5,1.25,4.3,'earth')
            h.box(0,0,-2.5,6.1,1.4,.5,'earth')
        elif v==8:
            elevated(h,w=3.4,d=2.9,y=2.4,brace=False,wall='lightwood')
            h.cylinder(-.8,0,-.65,.32,6.25,'wood',10,top=.19)
            h.beam((-.8,4.7,-.65),(-2.1,5.9,-.9),.13,'wood')
            for x,y,z,r in ((-.8,6.6,-.65,1.35),(-2,6.2,-.9,.95),(.15,6.25,-1.1,.85)):
                h.cylinder(x,y-.4,z,r,.95,'green',10,top=r*.28)
        else:
            elevated(h,w=3.2,d=3,y=2,brace=False)
            for x in (-2.4,2.4):h.box(x,0,0,.18,5.1,.18,'wood',1)
            h.box(0,5.1,0,5,.18,.2,'wood',1)
            for x in (-1.65,1.65):
                for z in (-1.3,1.3):h.beam((math.copysign(2.4,x),5.1,0),(x,1.9,z),.035,'dark')
    h.finalize()
    return h

def placement(group,v):
    if group=='water':
        return {'mode':'water' if v in (3,4,5,6,7) else 'ground-raised',
                'runtime':'land-display-only' if v in (3,4,5,6,7) else 'ground-supported',
                'needs':['water-level anchoring','shore connection','walkable deck'] if v in (3,4,5,6,7) else ['ground entrance portal'],
                'simulation':False}
    if group=='terrain':
        return {'mode':['slope','slope','slope','cliff','ridge','rock','earth-berm','sunken','tree-supported','suspended'][v],
                'runtime':'ground-supported' if v in (0,4,5,6,8,9) else 'land-display-only',
                'needs':['terrain shaping / height-aware exterior traversal'] if v in (1,2,3,7) else ['ground entrance portal'],
                'simulation':False}
    return {'mode':'ground','runtime':'ground-supported','needs':['ground entrance portal'],'simulation':False}

def main():
    rows=[]
    for gi,(group,label,variants) in enumerate(GROUPS,1):
        folder=ROOT/f'{gi:02d}-{group}';folder.mkdir(parents=True,exist_ok=True)
        for v,(slug,name,features) in enumerate(variants):
            h=make(group,v);stem=f'ew3d-bld-res-rural-{group}-{v+1:03d}-v1';file=folder/(stem+'.glb')
            entry={k:round(float(a),5) for k,a in zip(('x','y','z'),h.entrance)};entry['side']='+Z'
            support=placement(group,v)
            meta={'assetId':stem,'koreanName':name,'englishName':f'rural {group} {slug}','category':'building',
              'colorTreatment':'opaque linear vertex colours; pale glazing/frame surfaces in front of dark walls',
              'housing':{'styleFamily':group,'designFeatures':features,'entrance':entry,'interiorType':'courtyard' if slug in ('court','oasis','u-farm','sunken') else 'home',
                         'placement':support,'interiorEntry':'shared single-floor room through ground entrance portal; exterior stairs/decks are visual geometry',
                         'designStatus':'original stylized educational asset, not a construction or climate-performance specification'}}
            extra,nbytes=export_glb(h.mesh,str(file),meta,MATERIALS)
            geom=np.array([p for mat in sorted(h.mesh.tris) for t in h.mesh.tris[mat] for p in t[:3]],dtype='<f4').tobytes()
            row={'number':len(rows)+1,'family':group,'group':label,'name':name,'slug':slug,'features':features,
                 'assetId':stem,'glb':file.relative_to(ROOT).as_posix(),'dimensions':extra['nominalDimensionsGameUnits'],
                 'entrance':entry,'placement':support,'interiorType':meta['housing']['interiorType'],
                 'triangles':extra['triangleCount'],'bytes':nbytes,'geometrySHA256':hashlib.sha256(geom).hexdigest(),
                 'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),
                 'preview':file.relative_to(ROOT).as_posix().replace('.glb','-preview.png'),
                 'rearPreview':file.relative_to(ROOT).as_posix().replace('.glb','-rear.png')}
            sidecar={**row,'koreanName':name,'englishName':meta['englishName'],'dimensionsGameUnits':row['dimensions'],
                     'unitSystem':'EduWorld game units','metersPerGameUnit':None,'recommendedDisplayScale':1,
                     'interiorEntry':meta['housing']['interiorEntry'],'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z',
                     'license':'internal project asset; not assigned for public redistribution','structuralBoxes':h.structural_boxes}
            file.with_suffix('.asset.json').write_text(json.dumps(sidecar,ensure_ascii=False,indent=2),encoding='utf-8')
            render(h,ROOT/row['preview'],480)
            render(h,ROOT/row['rearPreview'],480,yaw=2.5,pitch=.68)
            rows.append(row)
            print(f'{len(rows):02}/60 {name}: {row["triangles"]} triangles',flush=True)
    assert len(rows)==60 and len({r['geometrySHA256'] for r in rows})==60
    manifest={'title':'농촌·기후·지형 주거 60종','count':60,'groups':6,'createdDate':'2026-10-26',
              'unitSystem':'EduWorld game units','metersPerGameUnit':None,'sources':SOURCES,
              'scope':'60 independent exterior assets; common indoor portals; special water/terrain traversal pending',
              'assets':rows}
    (ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with (ROOT/'catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['번호','유형군','이름','형태 차이','가로','깊이','높이','삼각형','배치 상태','실내','GLB'])
        for r in rows:writer.writerow([r['number'],r['group'],r['name'],r['features'],*[r['dimensions'][k] for k in ('width','depth','height')],r['triangles'],r['placement']['runtime'],r['interiorType'],r['glb']])
    for start in range(0,60,12):
        sheet=Image.new('RGB',(1600,1140),'#f0ede4');draw=ImageDraw.Draw(sheet)
        for i,r in enumerate(rows[start:start+12]):
            x=i%4*400;y=i//4*380
            sheet.paste(Image.open(ROOT/r['preview']).resize((360,320)),(x+20,y))
            draw.text((x+12,y+325),f'{r["number"]:02} {r["name"]}',font=font(17),fill='#344b54')
        sheet.save(ROOT/f'overview-{start+1:02d}-{start+12:02d}.jpg',quality=93)
    sheet=Image.new('RGB',(1800,700),'#f0ede4');draw=ImageDraw.Draw(sheet)
    for i,(g,label,_) in enumerate(GROUPS):
        h=make(g,0);tmp=ROOT/'source'/'scale.png';render(h,tmp,560,fixed_scale=36)
        x=i%3*600;y=i//3*350;sheet.paste(Image.open(tmp).resize((500,310)),(x+40,y))
        draw.text((x+18,y+315),label+' · 동일 축척',font=font(18),fill='#344b54')
    tmp.unlink();sheet.save(ROOT/'scale-review.jpg',quality=94)
    gallery(rows)
    print('COMPLETE: 60 independent GLBs, 120 previews, catalog, manifest, gallery',flush=True)

def gallery(rows):
    cards=[]
    for r in rows:
        dims=r['dimensions'];status='육상 배치·출입 연결' if r['placement']['runtime']=='ground-supported' else '육상 외관 배치 · 특수환경 연결 대기'
        cards.append(f'<article data-family="{r["family"]}" data-search="{html.escape(r["name"]+r["features"])}"><img loading="lazy" src="{r["preview"]}" alt="{r["name"]}"><section><small>{r["number"]:02} · {r["group"]}</small><h2>{r["name"]}</h2><p>{r["features"]}</p><p class="status">{status}</p><small>{dims["width"]:.2f} × {dims["depth"]:.2f} × {dims["height"]:.2f} 게임 단위 · {r["triangles"]:,} 삼각형</small><p><button data-view="{r["number"]-1}">3D 보기</button> <a href="{r["glb"]}" download>GLB</a> · <a href="{r["rearPreview"]}">뒤·위 보기</a> · <a href="{r["glb"].replace(".glb",".asset.json")}">사양</a></p></section></article>')
    doc='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>농촌·기후·지형 주거 60종</title><style>*{box-sizing:border-box}body{margin:0;background:#f0ede4;color:#344b54;font-family:Malgun Gothic,system-ui}header{padding:30px 5vw;background:#fffaf1}h1{font-size:28px}p{line-height:1.65}header p{max-width:1000px}input,select,button{font:inherit;padding:9px;border:1px solid #bac7bf;background:white;border-radius:7px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:20px;padding:25px 5vw}article{background:white;border-radius:12px;overflow:hidden}article img{display:block;width:100%}section{padding:0 18px 16px}h2{font-size:18px}small{color:#667e79}.status{font-size:13px;color:#4e7773}a{color:#287d83}article[hidden]{display:none}dialog{border:0;border-radius:14px;width:min(900px,95vw);background:#f0ede4}dialog canvas{display:block;width:100%;height:65vh;touch-action:none}dialog::backdrop{background:#20343d99}.viewerbar{display:flex;justify-content:space-between;align-items:center}</style><header><h1>농촌·기후·지형 주거</h1><p>6개 유형군 · 독립 건물 60종 · 밝은 저폴리곤 · 색 변경 대신 구조 차이</p><p>게임 단위 수치를 그대로 저장했습니다. 각 모델의 미리보기는 화면에 맞춰 확대됩니다. 실내는 공통 단층 방으로 전환하며, 외부 계단·데크의 높이에 따른 보행과 수상·매립·현수 환경 연결은 추가 구현이 필요합니다. 수상 유형도 현재는 육상에서 외관을 배치할 수 있습니다.</p><p><a href="entry-preview.html">게임에서 60종 출입 체험</a> · <a href="catalog.csv">전체 표</a> · <a href="scale-review.jpg">동일 축척</a> · <a href="README.md">제작·지원 범위</a> · <a href="manifest.json">전체 사양</a></p><input id="q" placeholder="이름·형태 검색" aria-label="검색"><select id="g" aria-label="유형"><option value="all">모든 유형</option>OPTIONS</select> <span id="count">60개</span></header><main>CARDS</main><dialog id="viewer"><div class="viewerbar"><strong id="modelTitle"></strong><button id="close">닫기</button></div><p id="hint">드래그로 회전 · 휠로 확대</p><canvas id="canvas"></canvas></dialog><script src="../../../../vendor/three.min.js"></script><script src="../../../../src/glb-loader.js"></script><script>const rows=ROWS;function filter(){const q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#g').value;let n=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!((g==='all'||a.dataset.family===g)&&a.dataset.search.toLowerCase().includes(q));if(!a.hidden)n++});document.querySelector('#count').textContent=n+'개'}document.querySelector('#q').oninput=filter;document.querySelector('#g').onchange=filter;const dlg=document.querySelector('#viewer'),canvas=document.querySelector('#canvas');let renderer,scene,camera,model,frame=0,yaw=-.6,pitch=.45,radius=10,target=new THREE.Vector3(),token=0;function dispose(){if(model){for(const mesh of model.meshes){mesh.geometry.dispose();mesh.material.dispose()}scene.remove(model.scene);model=null}}function draw(){if(!dlg.open)return;const w=canvas.clientWidth,h=canvas.clientHeight;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();const distance=radius*Math.max(1,1/camera.aspect);camera.position.set(target.x+distance*Math.cos(pitch)*Math.sin(yaw),target.y+distance*Math.sin(pitch),target.z+distance*Math.cos(pitch)*Math.cos(yaw));camera.lookAt(target);renderer.render(scene,camera);frame=requestAnimationFrame(draw)}async function show(i){const t=++token,r=rows[i];dlg.showModal();document.querySelector('#modelTitle').textContent=r.name;document.querySelector('#hint').textContent='불러오는 중…';if(!renderer){renderer=new THREE.WebGLRenderer({canvas,antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.outputEncoding=THREE.sRGBEncoding;scene=new THREE.Scene();scene.background=new THREE.Color(0xf0ede4);scene.add(new THREE.HemisphereLight(0xffffff,0xb7b09b,1));const light=new THREE.DirectionalLight(0xffffff,.65);light.position.set(-5,9,7);scene.add(light);camera=new THREE.PerspectiveCamera(40,1,.05,200)}dispose();try{const parsed=EduGLBLoader.parse(Uint8Array.from(atob(r.embedded),c=>c.charCodeAt(0)).buffer);if(t!==token){for(const m of parsed.meshes){m.geometry.dispose();m.material.dispose()}return}model=parsed;scene.add(model.scene);const b=new THREE.Box3().setFromObject(model.scene);b.getCenter(target);radius=b.getSize(new THREE.Vector3()).length()*1.8;yaw=-.6;pitch=.45;document.querySelector('#hint').textContent='드래그로 회전 · 휠로 확대';cancelAnimationFrame(frame);draw()}catch(e){document.querySelector('#hint').textContent='3D 표시 오류: '+e.message}}document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>show(+b.dataset.view));document.querySelector('#close').onclick=()=>dlg.close();dlg.onclose=()=>{token++;cancelAnimationFrame(frame);dispose()};let pointer=null;canvas.onpointerdown=e=>{pointer=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};canvas.onpointermove=e=>{if(pointer){yaw-=(e.clientX-pointer[0])*.008;pitch=Math.max(.05,Math.min(1.3,pitch+(e.clientY-pointer[1])*.008));pointer=[e.clientX,e.clientY]}};canvas.onpointerup=canvas.onpointercancel=()=>pointer=null;canvas.onwheel=e=>{e.preventDefault();radius=Math.max(2,Math.min(80,radius*Math.exp(e.deltaY*.001))) };</script></html>'''
    # Embedded meshes keep the file:// gallery usable without a local server.
    import base64
    embedded=[{**r,'embedded':base64.b64encode((ROOT/r['glb']).read_bytes()).decode()} for r in rows]
    options=''.join(f'<option value="{g}">{label} · 10종</option>' for g,label,_ in GROUPS)
    (ROOT/'gallery.html').write_text(doc.replace('OPTIONS',options).replace('CARDS',''.join(cards)).replace('ROWS',json.dumps(embedded,ensure_ascii=False)),encoding='utf-8')

if __name__=='__main__':main()
