"""Original, reproducible EduWorld regional housing collection: 17 families, 62 GLBs.

Run with Python 3.12, Pillow and NumPy. No downloaded meshes or bitmap textures.
Coordinates are raw EduWorld game units, +Y up, +Z front, bottom-centre origin.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import html
import json
import math
from pathlib import Path
import struct
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from mesh_core import MeshBuilder, export_glb, hex_to_lin_rgba

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT.parents[3]
MATERIALS = [
    {"name":"Pale masonry and plaster", "pbrMetallicRoughness":{"baseColorFactor":[1,1,1,1],"metallicFactor":0,"roughnessFactor":0.88}},
    {"name":"Roof timber and vegetation", "pbrMetallicRoughness":{"baseColorFactor":[1,1,1,1],"metallicFactor":0,"roughnessFactor":0.9}},
    {"name":"Opaque glazing and decorative ceramic", "pbrMetallicRoughness":{"baseColorFactor":[1,1,1,1],"metallicFactor":0,"roughnessFactor":0.45}}
]
P = {k:hex_to_lin_rgba(v) for k,v in {
    'cream':'#EFE4CC','white':'#F9F0DB','stone':'#ACA493','base':'#C8BFAC',
    'wood':'#986747','timber':'#77513A','lightwood':'#CEAA71','roof':'#62757C',
    'tile':'#B96F54','thatch':'#CFB276','glass':'#9FCFC5','door':'#688C83',
    'red':'#A25545','blue':'#6A929E','green':'#91A376','grass':'#84985D',
    'sand':'#DBC7A3','earth':'#C89977','brick':'#BD927C','turquoise':'#79C1BC',
    'ochre':'#D4B16B','dark':'#6C6559','paper':'#F3E8CB','flower':'#D48B7C'
}.items()}

FAMILIES = [
 ('hanok','한옥','한국',[
  ('giwa','기와 마당집','곡선 기와지붕·낮은 기단·툇마루'),('choga','초가 농촌집','두꺼운 초가지붕·흙벽·굴뚝'),
  ('neowa','너와 산촌집','나무판 지붕·목재 벽체·돌기단'),('urban','도시형 한옥','좁은 대지·ㄷ자 배치·작은 마당'),
  ('lwing','ㄱ자 기와집','직각 날개채·열린 마당'),('goteak','여러 채가 연결된 고택','대청·좌우 날개·솟을대문')]),
 ('minka','일본 농가 민가','일본',[
  ('steep','급경사 초가 민가','지붕이 크게 내려오는 산촌형'),('long','긴 초가 농가','넓은 몸체·완만한 합각지붕'),('timber','목재 복합 민가','층수와 날개채가 다른 목조 주택')]),
 ('machiya','교토 마치야','일본',[
  ('merchant','좁은 상가형 마치야','격자 상점·깊은 몸체'),('corner','모퉁이 마치야','두 방향 입면·돌출 처마'),('garden','작은 중정 마치야','앞뒤 건물 사이 열린 안뜰')]),
 ('siheyuan','중국 사합원','중국',[
  ('compact','소형 사합원','작은 중정·좌우 날개'),('quadrangle','사각 중정 사합원','네 면의 건물·남쪽 대문'),('double','두 마당 사합원','중앙 연결채·연속된 두 안뜰'),('urban','도시형 좁은 사합원','좁고 깊은 마당·축소 배치')]),
 ('tulou','푸젠 토루','중국 푸젠',[
  ('round','원형 토루','두꺼운 원형 벽·개방 중정·내부 회랑'),('square','사각 토루','사각 둘레동·층별 회랑'),('rectangular','장방형 토루','길쭉한 중정·두 출입 날개')]),
 ('persian','페르시아·이란 사막 주택','이란',[
  ('windcatcher','바람탑 중정집','높은 환기탑·물마당'),('sunken','깊은 중정집','높은 외벽·내향형 회랑'),('vaulted','돔과 볼트 주택','연속 둥근 지붕·아치 현관'),('compact','작은 도시 중정집','좁은 벽돌 몸체·작은 안뜰')]),
 ('riad','북아프리카 리아드','북아프리카',[
  ('small','소형 리아드','밝은 회벽·작은 분수 중정'),('tall','다층 리아드','세 층의 내부 회랑·높은 난간'),('garden','정원 리아드','긴 물길·나무와 화단·큰 중정')]),
 ('patio','이베리아 파티오 주택','스페인',[
  ('white','흰벽 파티오집','붉은 기와·낮은 흰벽·마당'),('shared','공동 파티오 주택','여러 현관·공유 마당'),('gallery','회랑형 코랄라','긴 중정·개방 목재 회랑'),('narrow','도심 좁은 파티오집','좁은 전면·깊은 안뜰')]),
 ('terrace','조지안·빅토리아 연립주택','영국',[
  ('georgian','조지안 연립주택','대칭 창·벽돌벽·단정한 처마'),('grand','장식형 연립주택','석재 띠·중앙 포치·높은 층수'),('bay','베이윈도 연립주택','전면 돌출창·작은 박공'),('corner','모퉁이 연립주택','꺾인 몸체·두 방향 출입면'),('shop','점포 결합 연립주택','1층 상점·주거층·캐노피')]),
 ('canal','네덜란드 운하 주택','네덜란드',[
  ('step','계단 박공 운하집','단계적으로 좁아지는 박공'),('bell','종형 박공 운하집','곡선처럼 좁아지는 상단'),('neck','목형 박공 운하집','좁은 중앙 상단·어깨 장식'),('double','넓은 쌍박공 운하집','두 박공·큰 전면·두 현관')]),
 ('nordic','북유럽 목조주택','북유럽',[
  ('cottage','목조 전원주택','붉은 판자벽·흰 창틀·작은 현관'),('snow','설원 목조주택','급경사 지붕·지붕창·덮인 현관'),('lake','호숫가 목조주택','긴 베란다·난간·큰 창'),('coast','해안 목조주택','밝은 판자벽·ㄱ자 날개·돌기단')]),
 ('izba','러시아 이즈바','러시아',[
  ('compact','작은 이즈바','가로 통나무벽·돌출 모서리'),('carved','장식 창틀 이즈바','목재 차양·장식 창틀·포치'),('family','가족형 이즈바','두 층·날개채·큰 현관')]),
 ('bahay','필리핀 바하이 쿠보','필리핀',[
  ('basic','기본 바하이 쿠보','대나무 고상구조·초가지붕'),('veranda','베란다 바하이 쿠보','기둥 위 넓은 마루·난간'),('flood','높은 기둥 바하이 쿠보','긴 기둥·가새·긴 계단')]),
 ('bale','이푸가오 바레','필리핀 이푸가오',[
  ('basic','기본 바레','네 기둥·급한 초가지붕·사다리'),('raised','높은 바레','긴 기둥·방서판·넓은 하부 공간'),('storage','생활·저장 결합 바레','긴 몸체·지붕 아래 저장공간')]),
 ('turf','아이슬란드 터프 하우스','아이슬란드',[
  ('single','작은 터프 하우스','두꺼운 흙벽·잔디지붕·목재 정면'),('farm','터프 농가','서로 이어진 세 박공·돌벽'),('connected','연결형 터프 주택','높낮이 다른 박공·연결 복도')]),
 ('trullo','이탈리아 트룰로','이탈리아 풀리아',[
  ('single','한 지붕 트룰로','원뿔 석재지붕·흰 원통벽'),('linked','두 지붕 트룰로','연결된 두 원뿔·낮은 부속채'),('cluster','여러 지붕 트룰로','높이가 다른 원뿔·연결된 거주동')]),
 ('pueblo','푸에블로 어도비 주택','북미 남서부',[
  ('single','단층 어도비 주택','두꺼운 흙벽·평지붕·목재 보'),('stepped','계단식 어도비 주택','층층이 물러나는 몸체·옥상 사다리'),('court','중정 어도비 주택','ㄷ자 흙벽 몸체·안뜰'),('connected','연결 어도비 주택','높이 다른 연결동·여러 출입구')])
]

class House:
    def __init__(self):
        self.mesh = MeshBuilder()
        self.transform = (0,0,0,0)
        self.entrance = (0,0,0)
        self.structural_boxes = []
        self.timber_color = 'timber'
        self.slit_windows = False

    def point(self,p):
        x,y,z=p; cx,cy,cz,a=self.transform
        return (cx+x*math.cos(a)+z*math.sin(a),cy+y,cz-x*math.sin(a)+z*math.cos(a))

    def face(self,points,color,mat=0,normal=None):
        pts=[self.point(p) for p in points]
        if normal is not None:
            n=np.cross(np.subtract(points[1],points[0]),np.subtract(points[2],points[0]))
            if np.dot(n,normal)<0: pts.reverse()
        col=P.get(color,color)
        for i in range(1,len(pts)-1):self.mesh.add_tri(mat,pts[0],pts[i],pts[i+1],col)

    def box(self,x,y,z,w,h,d,color='cream',mat=0):
        if min(w,h,d)<=0:return
        pts=[(x-w/2,y,z-d/2),(x+w/2,y,z-d/2),(x+w/2,y+h,z-d/2),(x-w/2,y+h,z-d/2),
             (x-w/2,y,z+d/2),(x+w/2,y,z+d/2),(x+w/2,y+h,z+d/2),(x-w/2,y+h,z+d/2)]
        for inds in ((4,5,6,7),(1,0,3,2),(5,1,2,6),(0,4,7,3),(7,6,2,3),(0,1,5,4)):
            self.face([pts[i] for i in inds],color,mat)

    def beam(self,p0,p1,r=.05,color='wood',sides=6):
        self.mesh.add_cylinder_between(1,self.point(p0),self.point(p1),r,sides,P[color])

    def cylinder(self,x,y,z,r,h,color='stone',sides=16,top=None):
        old=self.transform
        cx,cy,cz=self.point((x,y,z)); self.mesh.add_prism_y(0 if color in ('stone','white','earth') else 1,cx,cz,r,r if top is None else top,cy,cy+h,sides,P[color],cap_bottom=True)

    def window(self,x,y,z,w=.6,h=.75,side=0,style='glass',shutters=False):
        old=self.transform
        anchor=self.point((x,y,z)); self.transform=(*anchor,old[3]+side)
        if self.slit_windows:
            self.box(0,0,0,.31,.49,.055,'earth')
            self.box(0,.05,.04,.2,.38,.025,'dark',1)
            self.transform=old
            return
        self.box(0,0,0,w+.13,h+.13,.075,'white')
        self.box(0,.065,.047,w,h,.036,style,2)
        if style=='paper':
            for xx in np.linspace(-w/2,w/2,5):self.box(float(xx),.065,.073,.022,h,.024,'lightwood',1)
            for yy in np.linspace(.065,h+.065,5):self.box(0,float(yy),.073,w,.022,.024,'lightwood',1)
        else:
            self.box(0,.065,.073,.035,h,.024,'white')
            self.box(0,h*.5,.073,w,.035,.024,'white')
        self.box(0,-.04,.06,w+.22,.07,.19,'white')
        if shutters:
            for sx in (-1,1):
                self.box(sx*(w/2+.15),.02,.04,.19,h+.06,.08,'door',1)
                for yy in np.arange(.12,h,.17):self.box(sx*(w/2+.15),float(yy),.09,.2,.025,.03,'lightwood',1)
        self.transform=old

    def door(self,x,y,z,w=.72,h=1.35,style='door',arch=False):
        self.box(x,y,z,w+.16,h+.12,.08,'white')
        self.box(x,y,z+.065,w,h,.06,style,1)
        for n in range(3):self.box(x-w*.3+n*w*.3,y+.1,z+.104,.018,h-.2,.012,'lightwood',1)
        self.cylinder(x+w*.29,y+h*.5,z+.16,.027,.035,'ochre',8)
        if arch:self.arch(x,y+h,z+.12,w+.16,.2,'white',thickness=.05)

    def arch(self,x,y,z,w,rise,color='white',thickness=.08,depth=.12):
        # An open, polygonal arch band; no solid panel across its opening.
        radius=w/2
        for i in range(10):
            a,b=math.pi*i/10,math.pi*(i+1)/10
            def p(t,outer,zz):return (x+(radius+outer)*math.cos(t),y+(rise+outer)*math.sin(t),z+zz)
            self.face([p(a,0,depth/2),p(b,0,depth/2),p(b,thickness,depth/2),p(a,thickness,depth/2)],color,0,(0,0,1))
            self.face([p(b,0,-depth/2),p(a,0,-depth/2),p(a,thickness,-depth/2),p(b,thickness,-depth/2)],color,0,(0,0,-1))
            self.face([p(a,thickness,-depth/2),p(a,thickness,depth/2),p(b,thickness,depth/2),p(b,thickness,-depth/2)],color,0,(0,1,0))
            self.face([p(a,0,depth/2),p(a,0,-depth/2),p(b,0,-depth/2),p(b,0,depth/2)],color)

    def roof(self,w,d,y,rise,kind='gable',color='roof',capcolor=None):
        if kind=='none':return
        if kind=='flat':
            self.box(0,y,0,w,.13,d,color,1)
            for x in (-w/2,w/2):self.box(x,y,0,.1,.28,d,'cream')
            for z in (-d/2,d/2):self.box(0,y,z,w,.28,.1,'cream')
            return
        if kind=='hip':
            pts=[(-w/2,y,d/2),(w/2,y,d/2),(w/2,y,-d/2),(-w/2,y,-d/2)]
            a=(-w*.25,y+rise,0); b=(w*.25,y+rise,0)
            for pp in ([pts[0],pts[1],b,a],[pts[1],pts[2],b],[pts[2],pts[3],a,b],[pts[3],pts[0],a]):self.face(pp,color,1,(0,1,0))
            for z in (-d/2,d/2):self.box(0,y-.06,z,w,.12,.1,color,1)
            for x in (-w/2,w/2):self.box(x,y-.06,0,.1,.12,d,color,1)
            return
        curved=kind=='korean'
        nx,nz=(8,8) if curved else (1,6)
        def yy(x,z):
            q=abs(2*z/d)
            return y+rise*(1-q)**(.8 if curved else 1)+(.18*q**7+.12*(abs(2*x/w)**7) if curved else 0)
        for ix in range(nx):
            x0=-w/2+w*ix/nx; x1=-w/2+w*(ix+1)/nx
            for iz in range(nz):
                z0=-d/2+d*iz/nz;z1=-d/2+d*(iz+1)/nz
                tone=np.array(P[color]);tone[:3]*=1-(iz%2)*.035
                self.face([(x0,yy(x0,z0),z0),(x1,yy(x1,z0),z0),(x1,yy(x1,z1),z1),(x0,yy(x0,z1),z1)],tuple(tone),1,(0,1,0))
        # Closed gable ends and a thick eave lip keep front/back lighting consistent.
        for x in (-w/2,w/2):
            for iz in range(nz):
                z0=-d/2+d*iz/nz;z1=-d/2+d*(iz+1)/nz
                self.face([(x,y-.1,z0),(x,y-.1,z1),(x,yy(x,z1),z1),(x,yy(x,z0),z0)],capcolor or color,1,(-1 if x<0 else 1,0,0))
        for z in (-d/2,d/2):self.box(0,yy(0,z)-.11,z,w,.12,.09,color,1)
        self.beam((-w/2,yy(-w/2,0)+.025,0),(w/2,yy(w/2,0)+.025,0),.05,'roof' if color=='roof' else color)
        if curved:
            # Individual raised tile courses stay outside the pale wall plane.
            for x in np.arange(-w/2+.1,w/2,.22):
                for sign in (-1,1):
                    path=[(float(x),yy(float(x),float(z))+.025,float(z)) for z in np.linspace(0,sign*d/2,5)]
                    for a,b in zip(path,path[1:]):self.beam(a,b,.018,color,4)
        elif color in ('thatch','lightwood'):
            for z in np.linspace(-d/2,d/2,9):self.box(0,yy(0,float(z))+.015,float(z),w,.025,.025,'lightwood' if color=='thatch' else 'wood',1)

    def module(self,x,z,w,d,h=2.1,y=.18,angle=0,wall='cream',roof='gable',roofcolor='tile',rise=.9,wood=False,doors=True,windows=True):
        old=self.transform;self.transform=(x,0,z,angle)
        self.box(0,max(0,y-.16),0,w+.15,.16,d+.15,'base')
        self.box(0,y,0,w,h,d,wall)
        if wood:
            for xx in np.arange(-w/2,w/2+.001,.21):self.box(float(xx),y,-d/2-.015,.025,h,.03,'lightwood',1)
            for xx in (-w/2,w/2):self.box(xx,y,d/2+.014,.07,h,.07,self.timber_color,1)
            for yy in (y,y+h*.5,y+h):self.box(0,yy,d/2+.025,w,.06,.06,self.timber_color,1)
        if windows:
            floors=max(1,round(h/1.65))
            for floor in range(floors):
                wy=y+.55+floor*(h/floors)
                for xx in (-w*.28,w*.28):
                    if w>2:self.window(xx,wy,d/2+.03,min(.64,w*.19),min(.78,h/floors*.5),style='paper' if wood else 'glass')
                for zz in (-d*.27,d*.27):
                    self.window(w/2+.03,wy,zz,min(.6,d*.2),min(.7,h/floors*.5),math.pi/2,style='paper' if wood else 'glass')
                    self.window(-w/2-.03,wy,zz,min(.6,d*.2),min(.7,h/floors*.5),-math.pi/2,style='paper' if wood else 'glass')
            for xx in (-w*.25,w*.25):self.window(xx,y+.65,-d/2-.03,min(.6,w*.19),.65,math.pi,style='paper' if wood else 'glass')
        if doors:self.door(0,y,d/2+.06,min(.72,w*.3),min(1.4,h*.75),style='wood' if wood else 'door')
        self.roof(w+.4,d+.4,y+h,rise,roof,roofcolor)
        if doors and y<.4:
            for i in range(2):self.box(0,.06*i,d/2+.18+i*.12,.9,.08,.28,'base')
        self.structural_boxes.append({'center':[x,y+h/2,z],'size':[w,h,d],'rotation':angle})
        self.transform=old

    def porch(self,x,z,w,d,y=.18,h=1.8,roof=True):
        self.box(x,max(0,y-.13),z,w,.13,d,'lightwood',1)
        for px in (x-w/2+.1,x+w/2-.1):
            self.box(px,y,z+d/2-.08,.09,h,.09,'wood',1)
        if roof:
            old=self.transform;self.transform=(x,0,z,0);self.roof(w+.2,d+.16,y+h,.35,'gable','roof');self.transform=old

    def courtyard(self,w=6,d=5,h=2.1,style='tile',story=1,openfront=False):
        wall='white' if style in ('riad','patio') else ('sand' if style in ('persian','tulou') else ('base' if style=='chinese' else ('earth' if style=='pueblo' else 'cream')))
        roofkind='flat' if style in ('riad','persian','pueblo') else ('korean' if style in ('asian','chinese') else 'gable')
        rc='roof' if style in ('asian','chinese','tulou') else ('sand' if style in ('persian','pueblo') else ('white' if style=='riad' else 'tile'))
        asian_style=style in ('asian','chinese')
        inward=style in ('riad','persian','chinese')
        band=1.18 if w<5 else 1.4
        self.box(0,0,0,w,.07,d,'sand')
        self.module(0,-d/2+band/2,w,band,h,y=.15,wall=wall,roof=roofkind,roofcolor=rc,rise=.65,wood=asian_style,windows=not inward)
        for sign in (-1,1):
            self.module(sign*(w/2-band/2),band/2,band,d-band,h,y=.15,wall=wall,roof=roofkind,roofcolor=rc,rise=.5,wood=asian_style,doors=False,windows=not inward)
        if not openfront:
            for sign in (-1,1):
                width=(w-1.08)/2
                self.module(sign*(width/2+.54),d/2-band/2,width,band,h,y=.15,wall=wall,roof=roofkind,roofcolor=rc,rise=.5,wood=asian_style,doors=False,windows=not inward)
            if asian_style:
                for x in (-.56,.56):self.box(x,.15,d/2-.12,.1,1.8,.12,self.timber_color,1)
                self.box(0,1.91,d/2-.12,1.2,.12,.16,self.timber_color,1)
                old=self.transform;self.transform=(0,0,d/2-band/2,0);self.roof(1.45,band+.3,h+.18,.5,'korean',rc);self.transform=old
            else:self.arch(0,1.4,d/2,1.08,.5,'white',.12,.24)
            self.box(0,2.02,d/2-band/2,1.1,max(.12,h-1.87),band,wall)
        self.entrance=(0,.15,d/2+.14)
        if inward:
            for level in range(story):
                yy=.7+level*h/story
                for xx in np.linspace(-w/2+band+.4,w/2-band-.4,2):
                    self.window(float(xx),yy,-d/2+band+.03,.5,.68,style='paper' if style=='chinese' else 'glass')
                for sign in (-1,1):
                    for zz in np.linspace(-d/2+band+.5,d/2-band-.5,2):
                        self.window(sign*(w/2-band-.025),yy,float(zz),.48,.68,-sign*math.pi/2,style='paper' if style=='chinese' else 'glass')
            if style!='chinese':
                # Sparse high vents on the exterior preserve the inward-facing layout.
                for sign in (-1,1):
                    old=self.slit_windows;self.slit_windows=True
                    self.window(sign*(w/2+.03),h-.7,0,side=sign*math.pi/2)
                    self.slit_windows=old
        if style in ('riad','persian','patio'):
            for sign in (-1,1):
                for zz in np.linspace(-d/2+band+.45,d/2-band-.3,max(2,int(d-2*band))):
                    xx=sign*(w/2-band-.14)
                    self.box(xx,.15,float(zz),.12,h-.35,.12,'ochre' if style=='persian' else 'white')
                    old=self.transform;self.transform=(xx,0,float(zz),math.pi/2 if sign>0 else -math.pi/2)
                    self.arch(0,h-.52,0,.9,.3,'white',.07,.12);self.transform=old
        if story>1:
            for level in range(1,story):
                yy=.15+level*(h/story)
                for sign in (-1,1):
                    xx=sign*(w/2-band-.12)
                    self.box(xx,yy,0,.4,.11,d-2*band,'lightwood',1)
                    self.box(xx-sign*.15,yy+.58,0,.05,.045,d-2*band,'door',1)
                    for zz in np.arange(-d/2+band,d/2-band,.32):self.box(xx-sign*.15,yy,float(zz),.04,.6,.04,'wood',1)

    def plant(self,x,z,size=.32):
        self.cylinder(x,.07,z,.14,.23,'tile',10,top=.18)
        self.cylinder(x,.3,z,size,.4,'green',8,top=size*.4)

    def pool(self,w=1.1,d=1.5):
        self.box(0,.075,0,w+.2,.09,d+.2,'white')
        self.box(0,.17,0,w,.015,d,'turquoise',2)

    def stairs(self,x,z,height,width=.75):
        n=max(3,math.ceil(height/.2));run=.18
        for i in range(n):self.box(x,i*height/n,z+(n-i)*run,width,height/n+.025,run+.03,'lightwood',1)
        for sign in (-1,1):
            self.beam((x+sign*width/2,.75,z+n*run),(x+sign*width/2,height+.55,z),.035,'wood')

    def windtower(self,x,z,height=4.4):
        self.box(x,.1,z,.8,height,.8,'sand')
        self.box(x,height-.75,z,.95,.1,.95,'white')
        for sx in (-.21,0,.21):self.box(x+sx,height-.65,z+.415,.07,.52,.04,'dark',1)
        self.box(x,height+.1,z,1,.12,1,'sand')

    def finalize(self):
        pts=np.array([p for ts in self.mesh.tris.values() for t in ts for p in t[:3]],dtype=float)
        lo,hi=pts.min(axis=0),pts.max(axis=0);off=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])
        for key,tris in self.mesh.tris.items():
            self.mesh.tris[key]=[(tuple(np.subtract(a,off)),tuple(np.subtract(b,off)),tuple(np.subtract(c,off)),n,col) for a,b,c,n,col in tris if np.linalg.norm(np.cross(np.subtract(b,a),np.subtract(c,a)))>1e-9]
        self.entrance=tuple(np.subtract(self.entrance,off))
        for b in self.structural_boxes:b['center']=[round(v,4) for v in np.subtract(b['center'],off)]
        return hi-lo

def asian(h:House,family:str,v:int):
    if family=='hanok':
        if v in (0,1,2):
            h.module(0,-.3,3.8 if v!=2 else 3.2,2.35,1.8,roof='korean' if v==0 else 'gable',roofcolor=['roof','thatch','lightwood'][v],wall='cream' if v!=2 else 'lightwood',rise=.95 if v!=2 else 1.1,wood=True)
            h.porch(0,1.1,3.8,.7,.2,1.55,False)
            h.box(-2,.15,-.6,.38,2.1,.38,'stone');h.box(-2,2.25,-.6,.48,.12,.48,'roof',1)
        elif v in (3,4):
            if v==3:h.courtyard(4.9,5,1.8,'asian',openfront=True)
            else:
                h.box(0,0,0,5.7,.07,5,'sand')
                h.module(0,-1.55,5.3,1.7,1.8,wood=True,roof='korean',roofcolor='roof',rise=.7)
                h.module(1.8,.45,1.7,3.8,1.8,wood=True,roof='korean',roofcolor='roof',rise=.7,doors=False)
            h.porch(0,-.6,2.4,.65,.2,1.5,False)
        else:
            h.courtyard(7,6,2.1,'asian')
            for x in (-.6,.6):h.box(x,.15,2.9,.12,2.55,.12,'wood',1)
            old=h.transform;h.transform=(0,0,2.8,0);h.roof(1.55,1.25,2.72,.7,'korean','roof');h.transform=old
        for x in (-1.3,1.3):h.plant(x,1.8,.25)
    elif family=='minka':
        if v==0:
            h.module(0,0,4.1,3.3,1.9,roof='gable',roofcolor='thatch',rise=2.8,wood=True)
            h.porch(0,1.9,3.2,.65,.18,1.7,False)
        elif v==1:h.module(0,0,5.4,2.6,2.05,roof='hip',roofcolor='thatch',rise=1.8,wood=True);h.porch(0,1.65,4.5,.8,.18,1.7,False)
        else:
            h.module(-.7,-.1,3.5,3,3.4,roofcolor='roof',rise=1.3,wood=True)
            h.module(1.8,.6,1.8,2.7,1.9,roofcolor='roof',rise=.8,wood=True)
    elif family=='machiya':
        h.module(0,-.25,2.8,4,3.5,wall='cream',roofcolor='roof',rise=.7,wood=True)
        if v==1:h.module(1.6,.7,1.5,2.2,3,wall='cream',roofcolor='roof',rise=.7,wood=True)
        if v==2:
            # Front and rear blocks leave a real open-air tsuboniwa between them.
            h=House();h.module(0,1.2,2.9,1.65,3.5,wood=True,roofcolor='roof',rise=.7)
            h.module(0,-1.7,2.9,1.4,2.2,wood=True,roofcolor='roof',rise=.65)
            h.box(0,0,-.4,2.6,.06,1,'sand');h.plant(.6,-.4)
            h.module(1.22,-.37,.4,1.6,1.8,wood=True,roofcolor='roof',rise=.2,doors=False,windows=False)
        for xx in np.arange(-1.2,1.3,.14):h.box(float(xx),.35,2.05,.045,1.15,.07,'wood',1)
        h.box(0,1.65,2.12,3,.12,.6,'roof',1)
    elif family=='siheyuan':
        h.timber_color='red'
        w,d=[(5,5),(6.8,6.3),(6.8,8.1),(4.2,6)][v]
        h.courtyard(w,d,1.95,'chinese')
        if v==2:h.module(0,.3,w-2.8,1.25,1.8,wood=True,roof='korean',roofcolor='roof',rise=.75)
        for x in (-w*.19,w*.19):h.plant(x,.3)
        h.box(0,.15,d/2+.13,1.5,.12,.5,'stone')
    return h

def tulou(h:House,v:int):
    if v>0:
        w,d=(7,7) if v==1 else (8.6,6.3)
        h.slit_windows=True
        h.courtyard(w,d,4.4,'tulou',story=3)
        for side in (-1,1):
            for y in (1.55,2.95):h.box(side*(w/2-1.45),y,0,.36,.12,d-2.7,'lightwood',1)
        return h
    n=40;ro,ri=3.5,2.15;floor=.12;levels=3;height=4.4
    for i in range(n):
        a=2*math.pi*i/n; b=2*math.pi*(i+1)/n
        def p(r,y,t):return (r*math.sin(t),y,r*math.cos(t))
        gate=i in (0,n-1)
        y0=1.55 if gate else floor
        h.face([p(ro,y0,a),p(ro,y0,b),p(ro,height,b),p(ro,height,a)],'sand',0,(math.sin((a+b)/2),0,math.cos((a+b)/2)))
        h.face([p(ri,y0,b),p(ri,y0,a),p(ri,height,a),p(ri,height,b)],'wood',1,(-math.sin((a+b)/2),0,-math.cos((a+b)/2)))
        for yy in (.15,1.6,3.05):
            h.face([p(ri-.32,yy,a),p(ri-.32,yy,b),p(ro,yy,b),p(ro,yy,a)],'lightwood',1,(0,1,0))
        for r,y,rr,yy in ((ro+.2,height,2.9,height+.7),(2.9,height+.7,ri-.28,height)):
            h.face([p(r,y,a),p(r,y,b),p(rr,yy,b),p(rr,yy,a)],'roof',1,(0,1,0))
        for yy in (1.6,3.05):
            h.beam(p(ri-.28,yy+.55,a),p(ri-.28,yy+.55,b),.03,'lightwood',4)
            h.beam(p(ri-.28,yy,a),p(ri-.28,yy+.55,a),.025,'lightwood',4)
        if i%2==0:
            mid=(a+b)/2
            for yy in (2.1,3.5):
                old=h.transform;h.transform=(*p(ro+.025,0,mid),mid)
                h.box(0,yy,0,.27,.47,.04,'earth')
                h.box(0,yy+.05,.03,.17,.36,.025,'dark',1);h.transform=old
    # Doorway jambs bridge outer and inner rings without filling the arch opening.
    for ang in (2*math.pi/n,-2*math.pi/n):
        h.face([p(ro,.12,ang),p(ri,.12,ang),p(ri,1.55,ang),p(ro,1.55,ang)],'earth')
    h.cylinder(0,0,0,ri-.05,.07,'sand',40)
    h.box(0,1.55,3,.85,.14,1.1,'wood',1)
    h.arch(0,1.4,3.51,.85,.3,'white',.1)
    h.entrance=(0,.12,3.7)
    return h

def courtyard_west(h:House,family:str,v:int):
    if family=='persian':
        w,d=[(6.2,5.8),(6.8,6),(6.6,5.5),(4.6,5.7)][v]
        h.courtyard(w,d,2.8 if v!=1 else 3.6,'persian',story=1 if v!=1 else 2)
        if v==0:h.windtower(2.45,-1.8,5)
        if v==1:
            h.windtower(-2.7,-1.9,4.8);h.pool(.9,2.2)
        if v==2:
            for x in (-2.5,0,2.5):dome(h,x,3.0,-1.9,.68,.8,'sand')
        if v!=1:h.pool(.75,1.65)
    elif family=='riad':
        w,d=[(5.1,5.1),(5.8,5.8),(7,7.3)][v]
        h.courtyard(w,d,[3.6,5.1,3.5][v],'riad',story=3 if v==1 else 2)
        h.pool(.65 if v!=2 else .9,1 if v!=2 else 2.5)
        for x in (-.85,.85):
            for z in (-.85,.85):h.plant(x,z,.25 if v!=2 else .4)
    elif family=='patio':
        w,d=[(5.8,5),(6.3,6),(7.5,5.4),(4.1,6.5)][v]
        h.courtyard(w,d,2 if v==0 else 3.8,'patio',story=1 if v==0 else 2,openfront=v==2)
        for x in (-w*.2,w*.2):
            for z in (-d*.12,d*.15):h.plant(x,z,.21)
        if v==2:
            for x in (-2.15,2.15):
                h.box(x,1.95,0,.5,.1,2.4,'lightwood',1)
                for zz in np.arange(-1.1,1.3,.35):h.box(x,2,float(zz),.04,.65,.04,'wood',1)
            h.entrance=(0,.1,d/2)
        if v==1:h.pool(.55,.55)
    return h

def dome(h,x,y,z,r,rise,col):
    n,l=20,6
    for j in range(l):
        a,b=(math.pi/2*j/l,math.pi/2*(j+1)/l)
        for i in range(n):
            u,v=2*math.pi*i/n,2*math.pi*(i+1)/n
            def p(t,s):return(x+r*math.cos(t)*math.cos(s),y+rise*math.sin(t),z+r*math.cos(t)*math.sin(s))
            pp=[p(a,u),p(a,v),p(b,v),p(b,u)]
            h.face(pp,col,0,(math.cos((u+v)/2),.6,math.sin((u+v)/2)))

def facade_house(h:House,family:str,v:int):
    if family=='terrace':
        w=3.1 if v in (0,2,4) else 4.0;d=3.5;hh=4.3 if v!=1 else 5.5
        h.module(0,0,w,d,hh,wall='brick' if v!=1 else 'cream',roof='gable' if v==2 else 'flat',roofcolor='roof',rise=1.05)
        for yy in np.arange(.2,hh,.95):h.box(0,float(yy),d/2+.075,w+.08,.08,.12,'white')
        if v==1:
            h.porch(0,d/2+.35,1.5,.7,.2,1.55)
            for x in (-1.9,1.9):h.box(x,.2,d/2+.08,.13,hh,.17,'white')
        if v==2:
            h.box(.7,.2,d/2+.3,1.15,2.65,.65,'cream')
            h.window(.7,.7,d/2+.66,.75,.9);h.window(.7,2.1,d/2+.66,.75,.7)
            old=h.transform;h.transform=(.7,0,d/2+.3,0);h.roof(1.3,.9,2.9,.7,'gable','roof');h.transform=old
        if v==3:h.module(1.65,-.8,1.8,2,3.6,wall='brick',roof='flat',roofcolor='roof')
        if v==4:
            h.box(0,.3,d/2+.14,w-.3,1.4,.18,'glass',2)
            h.box(0,1.8,d/2+.38,w+.1,.12,.65,'green',1)
            for x in (-w/2+.2,w/2-.2):h.box(x,.2,d/2+.25,.1,1.55,.12,'white')
        h.box(-.7,hh,-.7,.35,.8,.4,'brick');h.box(-.7,hh+.8,-.7,.47,.1,.5,'white')
    elif family=='canal':
        w=2.7 if v!=3 else 4.8;d=3.9;hh=4.4
        h.module(0,0,w,d,hh,wall='brick' if v%2==0 else 'ochre',roof='flat',roofcolor='roof')
        centers=[0] if v!=3 else [-1.17,1.17]
        for cx in centers:
            ww=w if v!=3 else 2.25
            old=h.transform;h.transform=(cx,0,0,math.pi/2)
            h.roof(d+.15,ww-.1,hh+.15,1.2,'gable','roof');h.transform=old
            widths=([ww,.8*ww,.58*ww,.35*ww] if v in (0,3) else ([ww,.86*ww,.6*ww,.42*ww,.27*ww] if v==1 else [ww,.55*ww,.42*ww]))
            for j,bw in enumerate(widths):
                y=hh+j*(1.8/len(widths))
                h.box(cx,y,d/2+.09,bw,1.8/len(widths)+.01,.19,'brick' if v%2==0 else 'ochre')
                h.box(cx,y,d/2+.2,bw+.06,.055,.12,'white')
            h.beam((cx,hh+1.8,d/2+.1),(cx,hh+1.8,d/2+.6),.06,'wood')
            h.window(cx,hh+.25,d/2+.205,.4,.53)
        for yy in (1.45,2.95,4.35):h.box(0,yy,d/2+.11,w,.07,.09,'white')
    elif family=='nordic':
        h.module(0,-.15,3.6,3.2,2.15 if v!=1 else 3.1,wall=['red','cream','lightwood','ochre'][v],roofcolor='roof',rise=1 if v!=1 else 1.9,wood=False)
        for x in np.arange(-1.75,1.8,.17):h.box(float(x),.18,1.47,.025,2.05 if v!=1 else 3,.025,'lightwood',1)
        if v in (0,1):h.porch(0,1.9,1.5,.85,.2,1.6)
        if v==1:
            h.module(.6,-.1,1.1,1.4,.9,y=3.1,roofcolor='roof',rise=.5)
        if v==2:
            h.porch(0,2,4.3,1.15,.2,1.8,False)
            for x in np.arange(-2.1,2.2,.35):h.box(float(x),.3,2.55,.04,.65,.04,'white')
            h.box(0,.94,2.55,4.3,.05,.05,'white')
        if v==3:h.module(1.7,.75,1.8,3,1.95,wall='ochre',roofcolor='tile',rise=1.1)
    elif family=='izba':
        w,d,hh=[(3.3,3,2.0),(4.0,3.2,2.25),(4.5,3.6,3.8)][v]
        h.module(0,0,w,d,hh,wall='wood',roofcolor='roof',rise=1.4,wood=False)
        for yy in np.arange(.29,hh+.18,.19):
            for zz in (-d/2,d/2):h.beam((-w/2-.11,float(yy),zz),(w/2+.11,float(yy),zz),.105,'lightwood' if round(yy*10)%3 else 'wood',8)
            for xx in (-w/2,w/2):h.beam((xx,float(yy),-d/2-.13),(xx,float(yy),d/2+.13),.105,'wood',8)
        # Windows sit outside the logs, avoiding dark timber covering pale glazing.
        for x in (-w*.28,w*.28):h.window(x,.75,d/2+.13,.65,.75,shutters=v>0)
        h.door(0,.2,d/2+.14,.7,1.35)
        if v>0:h.porch(0,d/2+.5,1.6,1.0,.2,1.8)
        if v==1:
            for x in np.arange(-w/2,w/2,.16):h.box(float(x),hh+.03,d/2+.22,.08,.16,.07,'white')
        if v==2:h.module(2,.5,1.6,2.5,2.0,wall='wood',roofcolor='roof',rise=1)
    return h

def elevated(h:House,family:str,v:int):
    w,d=(3.2+(v==1)*.5,2.6) if family=='bahay' else (2.5+(v==2)*.65,2.25)
    yy=([.85,1,1.7] if family=='bahay' else [1.15,1.75,1.3])[v]
    for x in (-w*.4,w*.4):
        for z in (-d*.4,d*.4):
            h.box(x,0,z,.13,yy+.1,.13,'wood',1)
            if family=='bale':h.cylinder(x,yy-.25,z,.27,.08,'wood',12)
    h.box(0,yy-.08,0,w+.16,.1,d+.16,'lightwood',1)
    h.module(0,0,w,d,1.35 if family=='bahay' else 1.05,y=yy,wall='lightwood',roof='hip' if family=='bahay' else 'gable',roofcolor='thatch',rise=1.4 if family=='bahay' else 2.1,wood=True,windows=False)
    for xx in (-w*.28,w*.28):
        h.box(xx,yy+.38,d/2+.04,.42,.4,.06,'wood',1)
        for k in range(4):h.box(xx-.15+k*.1,yy+.4,d/2+.08,.025,.35,.03,'lightwood',1)
    # Underfloor cross-bracing and a freestanding access stair are part of the mesh.
    for z in (-d*.4,d*.4):
        h.beam((-w*.4,.1,z),(w*.4,yy-.15,z),.035,'wood')
        h.beam((w*.4,.1,z),(-w*.4,yy-.15,z),.035,'wood')
    if family=='bahay':
        if v==1:
            h.porch(0,d/2+.5,w+.2,1,yy,1.25,False)
            for x in np.arange(-w/2,w/2+.01,.3):h.box(float(x),yy,d/2+1,.035,.6,.035,'wood',1)
            h.box(0,yy+.6,d/2+1,w,.04,.04,'wood',1)
        h.stairs(0,d/2+(.9 if v==1 else .05),yy)
    else:
        # Removable access ladder, with roof mass dominating the one-room chamber.
        for sx in (-.25,.25):h.beam((sx,0,d/2+.8),(sx,yy,d/2+.05),.04,'wood')
        for y in np.arange(.18,yy,.2):h.beam((-.25,float(y),d/2+.8-.75*y/yy),(.25,float(y),d/2+.8-.75*y/yy),.035,'lightwood')
        if v==2:
            h.box(-.5,yy+1.1,-.2,.75,.5,.8,'wood',1)
            h.box(.5,yy+1.15,-.2,.6,.4,.7,'thatch',1)
    h.entrance=(0,yy,d/2+.15)
    return h

def turf(h:House,v:int):
    count=v+1
    for i in range(count):
        x=(i-(count-1)/2)*1.85; hh=1.65+(.24*(i%2))
        h.module(x,0,1.75,3.3,hh,wall='wood',roof='none',wood=False,windows=False,doors=False)
        old=h.transform;h.transform=(x,0,0,math.pi/2);h.roof(3.7,1.95,hh+.18,1.1,'gable','grass',capcolor='wood');h.transform=old
        h.face([(x-.87,hh+.16,1.68),(x+.87,hh+.16,1.68),(x,hh+1.25,1.68)],'wood',1,(0,0,1))
        h.beam((x-.87,hh+.16,1.89),(x,hh+1.25,1.89),.045,'lightwood')
        h.beam((x,hh+1.25,1.89),(x+.87,hh+.16,1.89),.045,'lightwood')
        # Build genuinely thick turf sides, leaving the timber end facade exposed.
        for sign in (-1,1):h.box(x+sign*.88,.12,-.1,.3,hh+.25,3.3,'grass',1)
        h.door(x-.3,.16,1.69,.55,1.1)
        h.window(x+.44,.72,1.71,.34,.46)
    if v>0:h.box(0,.15,-1.35,count*1.85-.3,1.3,.8,'stone')
    return h

def trullo(h:House,v:int):
    centers=[(0,0,1.45)] if v==0 else ([(-.85,0,1.2),(.95,-.25,1)] if v==1 else [(-1.4,0,1.1),(0,-.7,1.4),(1.45,.2,1.15)])
    for x,z,r in centers:
        h.cylinder(x,0,z,r,1.75,'white',24)
        for j in range(10):
            y=1.75+j*.16; rr=r*1.12*(1-j/11)
            old=h.transform;h.transform=(0,0,0,0)
            cx,cy,cz=h.point((x,y,z))
            h.mesh.add_prism_y(1,cx,cz,rr,rr*.88,cy,cy+.17,24,P['stone'],cap_bottom=False)
            h.transform=old
        h.cylinder(x,3.36,z,.08,.3,'white',10,top=.03)
        h.door(x,.06,z+r+.015,.6,1.15,arch=True)
        h.window(x+r+.02,.65,z,.42,.52,math.pi/2)
    if v>0:h.box(0,0,0,2.7,1.5,.8,'white')
    return h

def pueblo(h:House,v:int):
    h.slit_windows=True
    if v==2:
        h.courtyard(6,5,2,'pueblo',openfront=True)
        h.entrance=(0,.15,2.7)
        return h
    h.module(-.4,0,3.4,3,1.9,wall='earth',roof='flat',roofcolor='sand')
    if v==1:h.module(-.7,-.6,2.4,1.9,1.65,y=2.2,wall='earth',roof='flat',roofcolor='sand')
    if v==3:
        h.module(2,.5,2.2,2.3,2.9,wall='earth',roof='flat',roofcolor='sand')
        h.module(-2,-.8,1.8,2,2.5,wall='earth',roof='flat',roofcolor='sand')
    for x in np.arange(-1.9,1.2,.4):h.beam((float(x),1.88,1.35),(float(x),1.88,1.8),.055,'wood')
    if v in (1,3):
        for sx in (-.22,.22):h.beam((1.2+sx,.1,1.8),(1.2+sx,2.6,1.2),.045,'wood')
        for y in np.arange(.3,2.6,.25):h.beam((.98,float(y),1.8-y*.23),(1.42,float(y),1.8-y*.23),.035,'lightwood')
    return h

def make(family,v):
    h=House()
    if family in ('hanok','minka','machiya','siheyuan'):h=asian(h,family,v)
    elif family=='tulou':h=tulou(h,v)
    elif family in ('persian','riad','patio'):h=courtyard_west(h,family,v)
    elif family in ('terrace','canal','nordic','izba'):h=facade_house(h,family,v)
    elif family in ('bahay','bale'):h=elevated(h,family,v)
    elif family=='turf':h=turf(h,v)
    elif family=='trullo':h=trullo(h,v)
    elif family=='pueblo':h=pueblo(h,v)
    if h.entrance==(0,0,0):
        pts=[p for ts in h.mesh.tris.values() for t in ts for p in t[:3]]
        h.entrance=(0,.15,max(p[2] for p in pts)+.1)
    h.finalize()
    return h

def render(h,path,size=600,yaw=-.6,pitch=.57,fixed_scale=None):
    """NumPy barycentric depth rasterizer: actual geometry, opaque depth ordering."""
    tris=[t for ts in h.mesh.tris.values() for t in ts]
    verts=np.array([t[:3] for t in tris]);cols=np.array([t[4][:3] for t in tris]);ns=np.array([t[3] for t in tris])
    cy,sy=math.cos(yaw),math.sin(yaw);cp,sp=math.cos(pitch),math.sin(pitch)
    rot=np.array([[cy,0,sy],[sy*sp,cp,-cy*sp],[-sy*cp,sp,cy*cp]])
    xyz=verts@rot.T;lo=xyz.reshape(-1,3).min(0);hi=xyz.reshape(-1,3).max(0)
    scale=fixed_scale or min(size*.82/(hi[0]-lo[0]),size*.78/(hi[1]-lo[1]))
    xyz[:,:,0]=(xyz[:,:,0]-(lo[0]+hi[0])/2)*scale+size/2
    xyz[:,:,1]=size*.51-(xyz[:,:,1]-(lo[1]+hi[1])/2)*scale
    background=np.array([240,237,228],dtype=np.uint8)
    canvas=np.broadcast_to(background,(size,size,3)).copy();zbuf=np.full((size,size),-np.inf)
    key=np.array([.38,.83,.4]);key/=np.linalg.norm(key)
    lighting=.67+.33*np.maximum(0,ns@key)
    linear=np.clip(cols*lighting[:,None],0,1)
    srgb=np.where(linear<=.0031308,linear*12.92,1.055*np.power(linear,1/2.4)-.055)
    colors=np.rint(np.clip(srgb,0,1)*255).astype(np.uint8)
    for vv,color,n in zip(xyz,colors,ns):
        a,b,c=vv;area=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if area>=-1e-7:continue
        x0=max(0,int(np.floor(vv[:,0].min())));x1=min(size-1,int(np.ceil(vv[:,0].max())))
        y0=max(0,int(np.floor(vv[:,1].min())));y1=min(size-1,int(np.ceil(vv[:,1].max())))
        if x1<x0 or y1<y0:continue
        yy,xx=np.mgrid[y0:y1+1,x0:x1+1];xx=xx+.5;yy=yy+.5
        wa=((b[0]-xx)*(c[1]-yy)-(b[1]-yy)*(c[0]-xx))/area
        wb=((c[0]-xx)*(a[1]-yy)-(c[1]-yy)*(a[0]-xx))/area
        wc=1-wa-wb;zz=wa*a[2]+wb*b[2]+wc*c[2]
        sub=zbuf[y0:y1+1,x0:x1+1];mask=(wa>=-1e-5)&(wb>=-1e-5)&(wc>=-1e-5)&(zz>sub)
        sub[mask]=zz[mask];canvas[y0:y1+1,x0:x1+1][mask]=color
    Image.fromarray(canvas).save(path)

def font(size=20):
    p=Path('C:/Windows/Fonts/malgun.ttf')
    return ImageFont.truetype(str(p),size) if p.exists() else ImageFont.load_default()

def render_views(h,row):
    court=row['family'] in ('siheyuan','tulou','persian','riad','patio') or (row['family']=='hanok' and row['variant']>=4) or (row['family']=='pueblo' and row['variant']==3)
    render(h,ROOT/row['preview'],pitch=.82 if court else .57)
    render(h,ROOT/row['rearPreview'],yaw=2.5,pitch=1.03 if court else .65)

SOURCES=[
 {'title':'국가유산진흥원: 한옥','url':'https://www.kh.or.kr/visit/kor/bbsctt/list.do?key=2407110003'},
 {'title':'UNESCO: 튀니스 중정 주택','url':'https://whc.unesco.org/en/urban-heritage-atlas/tunis/'},
 {'title':'UNESCO: 코르도바 파티오 주택','url':'https://whc.unesco.org/en/activities/1319'},
 {'title':'UNESCO: 야즈드 사막 건축','url':'https://whc.unesco.org/document/155835'},
 {'title':'필리핀 국립박물관: 이푸가오 주택','url':'https://www.nationalmuseum.gov.ph/our-collections/ethnology/architecture-and-furniture/'},
 {'title':'Historic England: 연립주택 형태','url':'https://historicengland.org.uk/research/methods/characterisation/historic-landscape-characterisation/london-thesaurus/'},
 {'title':'UNESCO: 터프 하우스 전통','url':'https://whc.unesco.org/fr/listesindicatives/5589/'}
]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--only',default='');parser.add_argument('--no-previews',action='store_true');parser.add_argument('--refresh-previews',action='store_true');args=parser.parse_args()
    if args.refresh_previews:
        rows=json.loads((ROOT/'manifest.json').read_text(encoding='utf-8'))['assets']
        for row in rows:
            if args.only and row['family'] not in args.only.split(','):continue
            render_views(make(row['family'],row['variant']-1),row)
            print(f'Preview {row["number"]:02d}: {row["name"]}',flush=True)
        contact_sheets(rows)
        return
    rows=[];number=0
    for group,(family,label,region,variants) in enumerate(FAMILIES,1):
        folder=ROOT/f'{group:02d}-{family}';folder.mkdir(exist_ok=True)
        for variant,(slug,name,feature) in enumerate(variants,1):
            number+=1
            if args.only and family not in args.only.split(','):continue
            h=make(family,variant-1);stem=f'ew3d-bld-res-{family}-{variant:03d}-v1';glb=folder/(stem+'.glb')
            meta={'assetId':stem,'koreanName':name,'englishName':f'{family} / {slug}','category':'building','colorTreatment':'linear vertex colours; pale trim and opaque glass stay in front of darker walls',
                  'housing':{'styleFamily':family,'region':region,'variant':slug,'designFeatures':feature,
                  'entrance':{'x':round(h.entrance[0],4),'y':round(h.entrance[1],4),'z':round(h.entrance[2],4)},
                  'designStatus':'original stylized interpretation, not a measured reconstruction',
                  'interiorEntry':'deferred; external display model'}}
            extras,nbytes=export_glb(h.mesh,str(glb),meta,MATERIALS)
            dims=extras['nominalDimensionsGameUnits'];bounds=extras['boundingBoxGameUnits']
            # Geometry fingerprint excludes colours; palette-only duplicates cannot pass uniqueness.
            geometry=np.array([p for mat in sorted(h.mesh.tris) for t in h.mesh.tris[mat] for p in t[:3]],dtype='<f4').tobytes()
            row={'number':number,'family':family,'group':label,'region':region,'variant':variant,'slug':slug,'name':name,'features':feature,
                 'assetId':f'glb:regional-{family}-{variant:03d}', 'glb':glb.relative_to(ROOT).as_posix(),
                 'preview':(folder/(stem+'-preview.png')).relative_to(ROOT).as_posix(),'rearPreview':(folder/(stem+'-rear.png')).relative_to(ROOT).as_posix(),
                 'dimensions':dims,'bounds':bounds,'triangles':extras['triangleCount'],'bytes':nbytes,
                 'geometrySHA256':hashlib.sha256(geometry).hexdigest(),'fileSHA256':hashlib.sha256(glb.read_bytes()).hexdigest(),
                 'entrance':{'x':round(h.entrance[0],4),'y':round(h.entrance[1],4),'z':round(h.entrance[2],4)},
                 'unitSystem':'EduWorld game units','metersPerGameUnit':None,'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z',
                 'placement':('raised-ground' if family in ('bahay','bale') else 'ground'),
                 'requiresPlacementSupport':family in ('bahay','bale','turf') or family in ('siheyuan','tulou','persian','riad','patio'),
                 'interiorEntry':'deferred; exterior display asset, not a navigable furnished interior',
                 'designStatus':'stylized regional interpretation; not a measured reconstruction',
                 'structuralBoxes':h.structural_boxes,
                 'registrySpec':{'id':f'glb:regional-{family}-{variant:03d}','name':name,'version':1,'category':'building','legacyType':'building','dimensions':dims,
                  'anchor':{'x':0,'y':0,'z':0},'rotationAxis':'y','collision':{'type':'box',**dims},'entrance':{'x':round(h.entrance[0],4),'z':round(h.entrance[2],4)},
                  'materials':{'source':'linear-vertex-colors-pbr','textures':[]},'package':{'path':glb.relative_to(GAME).as_posix(),'format':'glb','unitSystem':'EduWorld game units','metersPerGameUnit':None},
                  'license':{'author':'EduWorld Project','license':'Internal project use','notes':'Original procedural mesh; no external mesh or image texture.'},
                  'preview':{'color':'#DBC7A3','icon':'building'},'glb':{'url':glb.relative_to(GAME).as_posix(),'unitSystem':'EduWorld game units','metersPerGameUnit':None}}}
            (folder/(stem+'.asset.json')).write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
            if not args.no_previews:
                render_views(h,row)
            rows.append(row)
            print(f'{number:02d}/62 {family}/{slug}: {row["triangles"]} triangles',flush=True)
    if args.only:return
    assert len(rows)==62
    manifest={'title':'지역 건축 양식 주택 17군·62종','version':'1.0.0','createdDate':'2026-10-26','count':62,'families':17,
              'reviewStatus':'ready for user review','registryStatus':'specifications prepared; not added to game selector',
              'interiorStatus':'entry feature deferred','sources':SOURCES,'assets':rows}
    (ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'registration-specs.json').write_text(json.dumps([r['registrySpec'] for r in rows],ensure_ascii=False,indent=2),encoding='utf-8')
    with (ROOT/'catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['번호','양식군','지역','변형','이름','형태 차이','가로','깊이','높이','삼각형','GLB','미리보기','배치'])
        for r in rows:writer.writerow([r['number'],r['group'],r['region'],r['variant'],r['name'],r['features'],r['dimensions']['width'],r['dimensions']['depth'],r['dimensions']['height'],r['triangles'],r['glb'],r['preview'],r['placement']])
    if not args.no_previews:contact_sheets(rows)
    gallery(rows)
    print('COMPLETE: 62 GLBs, specifications, CSV, manifest and gallery',flush=True)

def contact_sheets(rows):
    for start in range(0,len(rows),12):
        subset=rows[start:start+12];sheet=Image.new('RGB',(1600,math.ceil(len(subset)/4)*355),(246,243,235));draw=ImageDraw.Draw(sheet)
        for i,r in enumerate(subset):
            im=Image.open(ROOT/r['preview']).resize((390,300));x=i%4*400;y=i//4*355
            sheet.paste(im,(x,y));draw.text((x+12,y+300),f'{r["number"]:02d} {r["name"]}',font=font(18),fill='#384E58')
            draw.text((x+12,y+326),f'{r["dimensions"]["width"]:.1f} × {r["dimensions"]["depth"]:.1f} × {r["dimensions"]["height"]:.1f}',font=font(15),fill='#667A7D')
        sheet.save(ROOT/f'overview-{start+1:02d}-{start+len(subset):02d}.jpg',quality=92)
    # Common orthographic scale; the reference is a labelled dimensions box, not a copy of the cottage.
    picks=[next(r for r in rows if r['family']==family) for family,_,_,_ in FAMILIES]
    sheet=Image.new('RGB',(1800,math.ceil((len(picks)+1)/6)*340),(240,237,228));draw=ImageDraw.Draw(sheet)
    for i,r in enumerate(picks):
        h=make(r['family'],r['variant']-1);p=ROOT/'source'/'.scale.png';render(h,p,300,fixed_scale=24)
        x=i%6*300;y=i//6*340;sheet.paste(Image.open(p),(x,y));draw.text((x+8,y+303),r['name'],font=font(14),fill='#344B54')
    reference=House();reference.box(0,0,0,4.9,4.4,4.7,'base')
    p=ROOT/'source'/'.scale.png';render(reference,p,300,fixed_scale=24)
    x=17%6*300;y=17//6*340;sheet.paste(Image.open(p),(x,y));draw.text((x+8,y+301),'기준 상자: 기존 정원 단독주택 치수',font=font(13),fill='#344B54')
    draw.text((x+8,y+321),'4.9 × 4.7 × 4.4 게임 단위',font=font(12),fill='#667A7D')
    (ROOT/'source'/'.scale.png').unlink(missing_ok=True)
    sheet.save(ROOT/'scale-review.jpg',quality=94)

def gallery(rows):
    cards=[]
    for r in rows:
        d=r['dimensions'];spec=r['glb'].replace('.glb','.asset.json')
        cards.append(f'<article data-group="{r["family"]}" data-search="{html.escape(r["name"]+r["features"]+r["region"])}"><a href="{r["preview"]}"><img loading="lazy" src="{r["preview"]}" alt="{r["name"]}"></a><section><small>{r["number"]:02d} · {r["group"]} · {r["region"]}</small><h2>{r["name"]}</h2><p>{r["features"]}</p><small>{d["width"]:.2f} × {d["depth"]:.2f} × {d["height"]:.2f} 단위 · {r["triangles"]:,} 삼각형</small><p><a href="{r["glb"]}" download>GLB 받기</a> · <a href="{r["rearPreview"]}">뒤·위 보기</a> · <a href="{spec}">사양</a></p></section></article>')
    options=''.join(f'<option value="{f}">{label} · {len(v)}종</option>' for f,label,region,v in FAMILIES)
    text='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>지역 건축 양식 주택 · 62종</title><style>*{box-sizing:border-box}body{margin:0;background:#f1eee5;color:#344b54;font-family:Malgun Gothic,system-ui}header{padding:32px 5vw;background:#fffaf1;border-bottom:1px solid #d6dccc}h1{font-size:28px;margin:0 0 12px}p{line-height:1.7}header p{max-width:950px}input,select{font:inherit;padding:11px;border:1px solid #bccac3;border-radius:8px;margin:4px;background:white}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(285px,1fr));gap:20px;padding:28px 5vw}article{background:white;border-radius:12px;overflow:hidden}article img{width:100%;display:block}article section{padding:0 18px 12px}h2{font-size:18px}small{color:#667d7b}a{color:#287d83}article[hidden]{display:none}.note{font-size:14px}</style><header><h1>지역 건축 양식 주택</h1><p>17개 양식군 · 62개 독립 GLB · 밝은 저폴리곤 · EduWorld 게임 단위</p><p class="note">지역 주거의 특징을 단순화한 외관 모델입니다. 실측 복원이나 완성된 실내 모델은 아닙니다. 개별 미리보기는 화면에 맞춰 확대됩니다. 실제 크기는 치수와 동일 축척 비교에서 확인하세요. 실내 진입은 보류 상태이며, 게임 선택 목록 등록용 사양은 함께 준비했습니다.</p><p><a href="catalog.csv">전체 표 CSV</a> · <a href="scale-review.jpg">동일 축척 비교</a> · <a href="README.md">제작·배치 안내</a> · <a href="manifest.json">전체 사양</a></p><input id="q" placeholder="이름·지역·구조 검색" aria-label="검색"><select id="g" aria-label="양식군"><option value="all">모든 양식군</option>OPTIONS</select> <span id="count">62개</span></header><main>CARDS</main><script>function filter(){const q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#g').value;let n=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!((g==='all'||a.dataset.group===g)&&a.dataset.search.toLowerCase().includes(q));if(!a.hidden)n++});document.querySelector('#count').textContent=n+'개'}document.querySelector('#q').addEventListener('input',filter);document.querySelector('#g').addEventListener('change',filter);</script></html>'''
    (ROOT/'gallery.html').write_text(text.replace('OPTIONS',options).replace('CARDS',''.join(cards)),encoding='utf-8')

if __name__=='__main__':main()
