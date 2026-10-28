"""Original facility geometry using the project's established GLB/raster/House utilities."""
from pathlib import Path
import sys,json,math,hashlib,argparse,collections,importlib.util,base64,html
import numpy as np
from PIL import Image,ImageDraw
OUT=Path(__file__).resolve().parents[1];GAME=OUT.parents[3];PROJECT=GAME.parents[1]
RUN=PROJECT/'.mece/runs/EW-FACILITY-PRODUCTION-20261027'
sys.path.insert(0,str(OUT.parent/'regional-housing-62/source'))
from build_housing import House,P,MATERIALS,render,font
from mesh_core import export_glb
P.update({'metal':P['white'],'water':P['turquoise'],'medical':P['white']})

def b(h,x,y,z,w,ht,d,c='white'):h.box(x,y,z,w,ht,d,c)
def cyl(h,x,y,z,r,ht,c='blue',sides=16,top=None):h.cylinder(x,y,z,r,ht,c,sides,top)
def pipe(h,points,r=.045,c='blue'):
 for a,z in zip(points,points[1:]):
  if np.linalg.norm(np.subtract(z,a))>1e-5:h.beam(a,z,r,c,8)
def frame(h,x,z,w=1.6,d=1.3,height=2.5):
 for sx in [-1,1]:
  for sz in [-1,1]:b(h,x+sx*w/2,0,z+sz*d/2,.09,height,.09,'blue')
 b(h,x,height,z,w+.15,.12,d+.15,'white')
 for sz in [-1,1]:pipe(h,[(x-w/2,.2,z+sz*d/2),(x+w/2,height-.15,z+sz*d/2)],.025,'white')
def ring(h,x,y,z,r=.65,t=.12,axis='z',depth=.32,c='white',n=20):
 for i in range(n):
  a=i*2*math.pi/n;aa=(i+1)*2*math.pi/n
  def p(rad,ang,dd):
   return (x+rad*math.cos(ang),y+rad*math.sin(ang),z+dd) if axis=='z' else (x+rad*math.cos(ang),y+dd,z+rad*math.sin(ang))
  corners=[p(r,a,-depth/2),p(r,aa,-depth/2),p(r,aa,depth/2),p(r,a,depth/2)]
  inner=[p(r-t,a,-depth/2),p(r-t,aa,-depth/2),p(r-t,aa,depth/2),p(r-t,a,depth/2)]
  for inds in [(0,1,2,3),(3,2,1,0)]:pass
  h.face(corners,c);h.face(list(reversed(inner)),c)
  h.face([corners[0],inner[0],inner[1],corners[1]],c)
  h.face([corners[3],corners[2],inner[2],inner[3]],c)

def tank(h,x,z,r=.6,height=2.1,kind='tank'):
 cyl(h,x,.12,z,r,height,'white');cyl(h,x,0,z,r+.08,.12,'base')
 if kind=='silo':
  cyl(h,x,height+.12,z,r,.42,'blue',16,.04)
  for sx in [-1,1]:b(h,x+sx*r,.1,z,.08,.75,.08,'blue')
 elif kind=='reactor':
  cyl(h,x,height+.12,z,.1,.28,'blue');pipe(h,[(x,height+.22,z),(x+.4,height+.22,z),(x+.4,.3,z+.3)])
 else:cyl(h,x,height+.12,z,r*.92,.07,'blue')
 for yy in np.arange(.45,height,.65):ring(h,x,float(yy),z,r+.018,.025,'y',.04,'blue',16)
def rack(h,x,z,w=1.6,height=1.8,kind='crate'):
 for sx in [-1,1]:b(h,x+sx*w/2,0,z,.07,height,.6,'blue')
 for y in [.15,.75,1.35]:
  b(h,x,y,z,w,.07,.6,'white')
  for xx in [-w*.28,0,w*.28]:
   if kind=='coil':h.mesh.add_prism_x(1,x+xx-.17,x+xx+.17,y+.25,z,.2,12,P['ochre'],cap_left=True,cap_right=True)
   elif kind=='panel':
    for off in [-.14,0,.14]:b(h,x+xx,y+.08,z+off,.33,.36,.035,'glass')
   else:b(h,x+xx,y+.08,z,.35,.34,.42,'lightwood')
def conveyor(h,x,z,length=2.4,kind='belt'):
 for xx in [-length*.4,length*.4]:b(h,x+xx,0,z,.09,.65,.64,'blue')
 b(h,x,.65,z,length,.12,.62,'blue')
 for xx in np.linspace(-length*.43,length*.43,7):
  b(h,x+float(xx),.78,z,.1,.03,.6,'white')
 if kind=='roller':
  for xx in [-.6,0,.6]:cyl(h,x+xx,.82,z,.22,.3,'ochre',12)
def table(h,x,z,w=1.5,height=.72,kind='lab'):
 b(h,x,height,z,w,.09,.68,'white')
 for dx in [-w*.4,w*.4]:b(h,x+dx,0,z,.07,height,.54,'blue')
 if kind=='lab':
  for dx in [-w*.3,0,w*.3]:cyl(h,x+dx,height+.1,z,.09,.24,'glass',10)
  b(h,x,height+.1,z-.25,.7,.6,.06,'blue')
 elif kind=='console':
  b(h,x,height+.1,z-.18,.75,.45,.08,'blue');b(h,x,height+.15,z-.12,.6,.3,.025,'glass')
 elif kind=='work':
  b(h,x-.35,height+.1,z,.3,.4,.3,'blue');cyl(h,x+.3,height+.1,z,.2,.16,'ochre')
def bed(h,x,z,kind='bed'):
 b(h,x,.36,z,.75,.18,1.45,'blue');b(h,x,.56,z,.68,.11,1.32,'white');b(h,x,.67,z-.43,.56,.11,.32,'cream')
 for sx in [-1,1]:
  for sz in [-1,1]:b(h,x+sx*.3,.09,z+sz*.6,.05,.3,.05,'blue')
 if kind=='scan':
  b(h,x,.26,z-.7,.4,.2,.6,'blue');ring(h,x,1.1,z-.65,.8,.22,'z',.42,'white')
 elif kind=='critical':
  b(h,x+.7,0,z-.2,.06,1.6,.06,'blue');b(h,x+.7,1.15,z-.2,.38,.28,.12,'blue');b(h,x+.7,1.19,z-.12,.28,.17,.02,'glass')
def chair(h,x,z,kind='chair'):
 b(h,x,.45,z,.6,.12,.6,'blue');b(h,x,.56,z-.26,.6,.7,.1,'white')
 for xx in [-.24,.24]:b(h,x+xx,.12,z,.045,.35,.5,'blue')
 if kind=='treatment':b(h,x,.5,z+.45,.56,.12,.65,'white');b(h,x-.4,.4,z,.2,.45,.25,'blue')
def pool(h,x,z,w=2,d=1.6,kind='rect'):
 b(h,x,0,z,w+.18,.14,d+.18,'base');b(h,x,.14,z,w,.04,d,'water')
 for xx in [-w/2,w/2]:b(h,x+xx,.14,z,.12,.35,d,'white')
 for zz in [-d/2,d/2]:b(h,x,.14,z+zz,w,.35,.12,'white')
 if kind=='bridge':b(h,x,.55,z,w+.1,.08,.17,'blue')
def antenna(h,x,z,kind='mast'):
 if kind=='array':
  for xx in [-1,-.5,0,.5,1]:
   b(h,x+xx,.25,z,.05,1.7,.05,'blue');b(h,x+xx,1.7,z,.35,.045,.045,'white')
  b(h,x,0,z,2.4,.25,.5,'base')
 elif kind=='dish':
  b(h,x,0,z,.3,1.5,.3,'blue')
  h.mesh.add_prism_z(0,x,2,z-.1,z+.22,.95,24,P['white'],cap_back=True,cap_front=False)
  pipe(h,[(x-.8,2,z+.1),(x,2,z+.8),(x+.8,2,z+.1)],.035)
 elif kind=='panel':
  b(h,x,0,z,.15,2.5,.15,'blue');b(h,x,1.3,z,.95,1.2,.18,'white')
 else:
  b(h,x,0,z,.12,2.8,.12,'blue');pipe(h,[(x-.9,0,z),(x,2.5,z),(x+.9,0,z)],.025);b(h,x,2.1,z,.7,.05,.05,'white')
def stair(h,x,z,width=.8,height=2):
 n=10
 for i in range(n):b(h,x,i*height/n,z-i*.13,width,height/n+.02,.16,'white')
 for xx in [-width/2,width/2]:pipe(h,[(x+xx,.6,z+.1),(x+xx,height+.6,z-n*.13)],.03)
def portal(h,x,z,width=.85):
 h.door(x,0,z,width,1.5);b(h,x,1.7,z+.15,width+.5,.1,.5,'blue');b(h,x,0,z+.2,width+.65,.045,.55,'base');h.entrance=(x,0,z+.55)

def building_shell(h,r):
 text=r['name']+' '+r['visualProposal'];kind=r['fieldSlug']
 w,d,ht={'industry':(7.8,5.4,3.1),'marine':(6.4,4.4,2.8),'healthcare':(5.6,4.2,2.5),'science':(6,4.6,2.9),'transport':(7.2,4.6,3)}[kind]
 if any(t in text for t in ['긴','장대','직선','압출','인발','블레이드']):w+=2.4;d-=.5
 if any(t in text for t in ['높은','타워','인양','대형','가속','차폐']):ht+=1.1
 if any(t in text for t in ['좁은','작은','소형']):w-=1;d-=.6
 if any(t in text for t in ['전용실','시료','시험소','검사실','연구실']):ht-=.35
 # Fixed, programme-specific massing specifications; each size follows process footprint,
 # not a random/hash-derived numeric variation.
 profiles={
 11:(11.8,5.5,2.4,'saw'),12:(7.4,6.2,2.7,'clerestory'),13:(12,3.6,2.3,'barrel'),14:(4.2,6.1,3.5,'gable'),15:(4.4,4,2.1,'tower'),16:(5.6,3.8,2.4,'gable'),17:(8.4,4.4,2.6,'saw'),18:(6.2,5,3,'barrel'),19:(6.5,5.8,3.1,'clerestory'),20:(5.6,5.6,2.7,'flat'),
 21:(5,5,2.1,'tower'),22:(4.8,3.5,1.7,'shed'),23:(6,4,2,'barrel'),24:(11.5,3.5,2.1,'barrel'),25:(8.8,4.4,2.2,'saw'),26:(12,5,2.8,'clerestory'),27:(7.6,5,3.2,'barrel'),28:(4,4,2,'tower'),29:(12,3.8,2.1,'shed'),30:(7.5,5.5,2.7,'shed'),
 41:(8.2,6.2,2.2,'flat'),42:(7,5,2.5,'clerestory'),43:(11,5.4,2.2,'flat'),44:(8.3,4.6,2.4,'saw'),45:(6.6,4.8,2.3,'clerestory'),46:(5.4,4.2,3.2,'gable'),47:(4.6,5,4.4,'tower'),48:(10,5.5,2.4,'flat'),49:(8.6,4.2,2.6,'shed'),50:(10.4,4.8,2.4,'saw'),
 51:(9,5.8,3.8,'clerestory'),52:(10,4.7,3,'barrel'),53:(13,4,2.8,'shed'),54:(8.3,5.2,3.2,'gable'),55:(9.6,6.2,3.7,'clerestory'),56:(13.5,5.3,3.4,'barrel'),57:(12,8,4.5,'barrel'),58:(7,4.5,2.5,'gable'),59:(7.6,5,2.7,'saw'),60:(14,3.8,2.7,'barrel'),
 61:(5.6,4.6,3.2,'tower'),62:(5,5,2.7,'tower'),63:(9.4,5.5,2.6,'gable'),64:(10.3,4.5,2.4,'clerestory'),65:(9,5,2.8,'flat'),66:(6.2,4.4,2.7,'gable'),67:(5.4,5,3,'tower'),68:(7.2,5,2.7,'saw'),69:(11.2,4.5,2.4,'barrel'),70:(10,4.3,2.6,'clerestory'),
 71:(10.5,5.6,2.3,'shed'),72:(10.2,4.5,2.7,'saw'),73:(8.2,3.7,2.1,'gable'),74:(7.8,5.2,3.1,'tower'),75:(12,4,2.4,'barrel'),76:(10.8,4.6,2.7,'clerestory'),77:(10,6,2.2,'saw'),78:(12.2,5.2,2.4,'saw'),79:(9.3,5,2.7,'gable'),80:(8.6,5.8,2.3,'clerestory')}
 number=int(r['id'].split('-')[1]);style='flat'
 if number in profiles:w,d,ht,style=profiles[number]
 elif kind=='science':
  if any(t in text for t in ['관측정','측정소','관측소','감시소']):w,d,ht,style=3.8,3.2,1.7,'shed'
  elif any(t in text for t in ['진공','챔버','고압','극저온','캐비테이션']):w,d,ht,style=7.4,5,2.2,'barrel'
  elif any(t in text for t in ['수조','수로','함양','파랑','빙해']):w,d,ht,style=10,4.8,1.9,'shed'
  elif any(t in text for t in ['시험','반력','풍동','낙하']):w,d,ht,style=7,5.5,3,'clerestory'
  elif any(t in text for t in ['청정','공정','나노','무균']):w,d,ht,style=7.2,5,2.3,'flat'
  else:style='gable' if any(t in text for t in ['생물','식물','곤충','재배','동물']) else 'clerestory'
 elif kind=='healthcare':
  style='hip' if any(t in text for t in ['돌봄','요양','쉼터','생활','주거']) else 'flat'
  if any(t in text for t in ['생활훈련','발달','상담','간호']):w,d,ht=4.8,5.8,2.2
 elif kind=='marine':style='saw' if any(t in text for t in ['가공','부화','배양','양식']) else 'shed'
 elif kind=='transport':style='barrel' if any(t in text for t in ['차량','항공','화물']) else 'clerestory'
 # One connected hall with a translucent-look opaque front display recess.
 b(h,0,0,0,w,.12,d,'base');b(h,0,.12,-d/2+.09,w,ht,.18,'cream')
 for side in [-1,1]:b(h,side*(w/2-.09),.12,0,.18,ht,d,'cream')
 # Roof occupies the rear half. Large function-specific apparatus dominates the
 # front service apron instead of disappearing behind a repeated warehouse skin.
 roofd=d*.48;rz=-d*.26
 if style in ('flat','shed','tower'):b(h,0,ht+.12,rz,w+.18,.16,roofd,'blue')
 elif style in ('gable','hip'):
  old=h.transform;h.transform=(0,0,rz,0);h.roof(w+.18,roofd,ht+.12,.65 if style=='gable' else .45,style,'blue');h.transform=old
 elif style=='saw':
  count=max(2,round(w/2.8));ww=w/count
  for i in range(count):
   xx=-w/2+(i+.5)*ww;h.face([(xx-ww/2,ht+.1,rz+roofd/2),(xx+ww/2,ht+.85,rz+roofd/2),(xx+ww/2,ht+.85,rz-roofd/2),(xx-ww/2,ht+.1,rz-roofd/2)],'blue',1,(0,1,0));b(h,xx+ww/2,ht+.1,rz,.06,.75,roofd,'glass')
 elif style=='barrel':
  for i in range(12):
   a=i*math.pi/12;aa=(i+1)*math.pi/12
   h.face([(math.cos(a)*w/2,ht+.75*math.sin(a),rz+roofd/2),(math.cos(aa)*w/2,ht+.75*math.sin(aa),rz+roofd/2),(math.cos(aa)*w/2,ht+.75*math.sin(aa),rz-roofd/2),(math.cos(a)*w/2,ht+.75*math.sin(a),rz-roofd/2)],'blue',1,(0,1,0))
 else:
  b(h,0,ht+.12,rz,w+.18,.15,roofd,'blue');b(h,0,ht+.27,rz,w*.45,.45,roofd*.75,'glass');b(h,0,ht+.72,rz,w*.5,.12,roofd*.85,'white')
 if style=='tower':
  b(h,-w*.32,ht,rz,w*.22,1.2,roofd*.8,'white');cyl(h,-w*.32,ht+1.2,rz,.25,.6,'blue')
 h.body_style=style
 portal(h,-w*.34,d/2+.04)
 for x in [-w*.23,0,w*.23]:h.window(x,ht*.55,-d/2-.07,.7,.6,math.pi)
 if '청정' in text or '무균' in text:
  for x in [-w*.22,0,w*.22]:b(h,x,ht+.31,-d*.12,.9,.45,.85,'white')
 if any(t in text for t in ['배기','집진','굴뚝','소성','도장','가마']):
  for x in [-w*.3,w*.22]:cyl(h,x,ht+.28,-d*.28,.18,1.35,'white')
 h.structural_boxes.append({'center':[0,ht/2,0],'size':[w,ht,d],'type':'single connected service hall'})
 return w,d,ht

def module_shell(h,r):
 text=r['name']+' '+r['visualProposal'];w=3.6;d=3
 if any(t in text for t in ['수술','회전','집중','나비형','분만','조영','중입자']):w=5;d=4
 elif any(t in text for t in ['부스','방음','기송관']):w=2.6;d=2.3
 b(h,0,0,0,w,.1,d,'base');b(h,0,.1,-d/2+.05,w,1.55,.1,'white')
 b(h,-w/2+.05,.1,0,.1,1.55,d,'white')
 # Roofless open-front module, not a pretend standalone clinic.
 b(h,w/2-.05,.1,-d*.25,.1,1.55,d*.5,'cream')
 if any(t in text for t in ['차폐','격리','전실','분리','멸균']):
  b(h,w*.2,.1,-d*.23,.09,1.45,d*.45,'glass');b(h,w*.36,0,d*.1,.55,.03,.65,'blue')
 h.entrance=None
 return w,d,1.6

def authored_detail(h,r,w,d):
 """Individually specified apparatus where a generic process kit loses the defining form."""
 n=int(r['id'].split('-')[1]);x=0;z=.25
 if n not in {43,72,80,95,147,168,193,207,216,221,223,226,227,233,235,238,239,242,244,250,256,257,259,286,287,300,321,327,343,345,347,348,360,362,365,369,373,377,383,389,394,396,397,398,399,400,462,469,476,477,478,480,481,482,485}:return []
 if n==43:
  conveyor(h,0,.4,3.5)
  for xx in [-1.2,0,1.2]:b(h,xx,.9,.4,.8,1.1,.07,'glass');b(h,xx,.8,.4,.9,.08,.2,'blue')
 elif n==72:
  for yy in [.35,.5,.65,.8]:b(h,0,yy,0,2.5,.07,1.3,'lightwood')
  frame(h,0,0,2.8,1.5,2);b(h,0,1.1,0,2.5,.2,1.3,'blue')
 elif n==80:
  table(h,-.8,0,2,kind='work');table(h,1.3,.2,1.3,kind='work');rack(h,1.2,-1.2,1.6,kind='panel')
 elif n==95:
  for xx in [-.8,.8]:
   for yy in [.15,.7,1.25]:b(h,xx,yy,0,1.2,.14,1.1,'lightwood')
   for dx in [-.55,.55]:b(h,xx+dx,.15,0,.13,1.35,1.1,'wood')
 elif n==147:
  pool(h,0,0,3,1.6)
  for xx in np.linspace(-1.2,1.2,7):pipe(h,[(float(xx),.7,-.7),(float(xx),.7,.7)],.045,'green')
 elif n==168:
  for xx in [-1,1]:
   for zz in [-.5,.5]:cyl(h,xx,0,zz,.14,1.2,'base',10)
  b(h,0,1.2,0,2.4,.2,1.4,'white');b(h,0,1.15,-1.1,.6,.15,1,'blue')
 elif n==193:
  for zz in [-.7,-.2]:ring(h,0,1,zz,.9,.24,depth=.24)
  bed(h,0,.6);table(h,1.3,-.7,.8,kind='console')
 elif n==207:bed(h,-1,.2);table(h,1,-.6,1.6,kind='console');chair(h,1,.8)
 elif n in (216,242):
  for xx in [-.6,.6]:pipe(h,[(xx,.1,-1),(xx,.9,-1),(xx,.9,1),(xx,.1,1)],.04)
  for xx in [-1.1,1.1]:antenna(h,xx,0,'panel')
  if n==216:
   for xx in [-.4,0,.4]:b(h,xx,.1,.4,.3,.2,.3,'ochre')
  else:
   for zz in np.linspace(-1,1,9):b(h,0,.1,float(zz),.8,.02,.025,'blue')
 elif n in (221,226):
  bed(h,0,.2)
  for xx in [-1.2,1.2]:b(h,xx,.1,0,.15,1.3,1.8,'cream')
  if n==221:table(h,1.6,-.6,.8,kind='console')
  else:
   for zz in [-.7,-.2,.3,.8]:b(h,-1.1,.5,zz,.18,.7,.35,'glass')
 elif n in (223,227,259):
  if n==223:
   for a in np.linspace(0,2*math.pi,6)[:-1]:chair(h,math.cos(a),math.sin(a))
  elif n==227:
   for xx in [-.75,.75]:table(h,xx,0,1.1,kind='work');chair(h,xx,.7)
   b(h,0,1,-1.1,2,.6,.06,'green')
  else:
   table(h,0,0,1.1,kind='console');chair(h,-1,.6);chair(h,1,.6);b(h,0,.1,-1,2,.25,.4,'green')
 elif n==233:
  b(h,0,.1,0,3,.05,2.4,'green')
  for xx in [-1.3,1.3]:b(h,xx,.15,0,.1,.7,2.2,'white')
  for zz in [-1,1]:b(h,0,.15,zz,2.6,.7,.1,'white')
  bed(h,2,.2);b(h,0,.16,0,.7,.2,.7,'ochre')
 elif n in (235,244):
  b(h,0,.65,-.7,2,.1,.65,'white');b(h,-.7,.1,-.7,.6,.55,.6,'blue');b(h,.7,.1,-.7,.6,.55,.6,'blue');b(h,0,.1,.8,1,.25,.7,'cream')
  if n==235:pipe(h,[(1,.1,0),(1,1,0),(1,1,.7)],.04)
  else:table(h,-1,0,.8,kind='work');chair(h,.8,.5)
 elif n==238:
  for zz in np.linspace(-1.1,1.1,11):
   for xx in [-.18,0,.18]:cyl(h,xx,.1,float(zz),.035,.03,'ochre',8)
  pipe(h,[(-.7,.1,-1),(-.7,.9,-1),(-.7,.9,1)],.04);b(h,1,.1,-.5,.7,1.2,.1,'blue')
 elif n==239:
  table(h,0,0,1.8,kind='console');chair(h,-.7,.8);chair(h,.7,.8);b(h,0,1.8,-.7,.7,.15,.12,'ochre');b(h,1.2,.1,-.5,.1,1.6,1.1,'glass')
 elif n==250:
  chair(h,0,.4);b(h,0,.6,-.35,1.1,.3,.35,'blue');ring(h,0,1,-.1,.25,.04,depth=.04,c='white');b(h,0,1.15,-.6,1.2,.6,.06,'glass')
 elif n==256:
  table(h,0,.6,2,kind='work')
  for xx in [-1,-.5,0,.5,1]:
   for yy in [.3,.7,1.1,1.5]:b(h,xx,yy,-.7,.42,.3,.35,'white');b(h,xx,yy+.08,-.5,.25,.03,.02,'blue')
 elif n==257:
  for xx in [-1,0,1]:b(h,xx,.1,0,.85,1,.8,'white');ring(h,xx,.65,.43,.27,.08,depth=.05,c='blue')
  conveyor(h,0,1,2)
 elif n in (286,481,482):
  table(h,0,0,2.5,kind='lab')
  if n==286:
   for xx in [-.7,0,.7]:cyl(h,xx,.82,0,.18,.5,'earth',12);b(h,xx,.8,.7,.4,.05,.4,'ochre')
  elif n==481:b(h,0,.82,0,.9,.7,.7,'cream');b(h,0,1,.38,.5,.3,.025,'ochre')
  else:
   for xx in [-.7,0,.7]:cyl(h,xx,.82,0,.12,.6,'glass');pipe(h,[(xx,1.4,0),(xx,1.4,.5)],.025)
 elif n in (287,321):
  for xx in [-.85,.85]:
   frame(h,xx,0,1.3,1.2,1.7)
   for off in np.linspace(-.55,.55,9):b(h,xx+float(off),.1,.6,.02,1.55,.02,'white')
   if n==287:
    for yy in [.5,1,1.5]:b(h,xx,yy,0,1.15,.06,1.1,'green')
   else:b(h,xx,.1,0,.9,.12,.8,'cream')
 elif n==300:
  for zz,yy in [(-1.3,1.2),(-.6,.9),(0,.6),(.6,.3)]:b(h,0,yy,zz,1.2,.15,.75,'base');b(h,-.65,yy,zz,.1,.4,.75,'white');b(h,.65,yy,zz,.1,.4,.75,'white')
  pool(h,0,1.4,1.8,1)
 elif n==327:
  for xx in [-.9,.9]:pool(h,xx,0,1.5,1.7);b(h,xx,.2,0,1.2,.25,1.4,'earth')
  pipe(h,[(-.9,.8,0),(.9,.8,0),(.9,.3,0)],.04)
 elif n==343:
  b(h,0,.1,0,2.5,2,1,'base');b(h,0,.4,.55,1.8,1.4,.07,'ochre');b(h,0,2.1,0,1.3,.2,1.2,'white');cyl(h,0,2.3,0,.22,1,'white')
 elif n==345:
  frame(h,0,0,2.8,2,2.4)
  for xx in [-1,0,1]:
   pipe(h,[(xx,2.35,-.8),(xx,2.35,.8)],.045)
   for zz in [-.6,0,.6]:cyl(h,xx,2.2,zz,.04,.12,'blue',8)
  pool(h,0,0,2.5,1.8)
 elif n==347:
  pool(h,0,0,3.4,2)
  for xx,zz in [(-1,-.3),(-.5,.4),(.4,-.4),(1,.2)]:b(h,xx,.22,zz,.45,.15,.5,'earth')
  b(h,0,.35,0,3,.08,.2,'white')
 elif n==348:
  pool(h,0,0,4,1.3)
  for xx in [-1.8,-1.6,-1.4]:b(h,xx,.25,0,.05,.6,1.1,'blue')
  for xx in [-.8,0,.8]:b(h,xx,.24,0,.04,.025,1.1,'white')
 elif n in (360,383):
  for xx in [-.8,0,.8]:cyl(h,xx,.1,0,.28,1.8 if n==360 else 2.2,'glass');cyl(h,xx,1.9 if n==360 else 2.3,0,.07,.12,'blue')
  b(h,1.5,.1,.4,.4,1.25,.4,'white');pipe(h,[(1.5,1.2,.4),(1.8,1.4,.4),(1.8,.4,.8)],.035)
 elif n in (362,377):
  b(h,0,.1,0,2.4,.15,2.1,'blue')
  for xx in [-.8,.8]:b(h,xx,.28,0,.1,.03,2,'white')
  if n==362:feature(h,'rail',0,0);table(h,1.6,0,.6,kind='console')
  else:b(h,1.7,.1,0,.8,1.3,.8,'white');b(h,1.7,.8,.43,.5,.3,.03,'glass')
 elif n==365:
  for xx in [-.7,.7]:
   for zz,yy in [(-.8,.8),(0,.5),(.8,.2)]:b(h,xx,yy,zz,.55,.18,.85,'white')
  frame(h,0,-1.3,2,1,2);b(h,0,1.3,-1.3,2,.15,1,'blue')
 elif n==369:
  feature(h,'rail',0,0);b(h,0,.25,0,1.6,.6,1.1,'blue');b(h,0,.85,-.2,1.1,.6,.6,'white');b(h,0,.28,.8,2,.7,.15,'ochre')
 elif n==373:
  b(h,0,.1,0,2.5,2.2,.3,'base');b(h,0,.1,.18,1,1.8,.1,'blue');b(h,0,1.25,.25,.25,.15,.03,'white');b(h,0,2.05,.2,1.1,.12,.1,'green')
 elif n==389:
  b(h,0,.1,0,3.5,.04,2.4,'blue');ring(h,0,.17,0,.9,.04,'y',.03,'white');antenna(h,1.5,-.7,'panel');table(h,-1.4,-.7,.9,kind='console')
 elif n==394:
  for yy in [.7,1.5,2.3]:b(h,0,yy,0,.8,.1,.15,'white')
  b(h,0,0,0,.15,2.7,.15,'blue');b(h,1.2,.1,0,.65,.6,.65,'cream')
 elif n==396:
  frame(h,0,0,1.3,1.3,3);b(h,0,3.1,0,1.4,.35,.3,'white');cyl(h,0,2.8,0,.25,.3,'blue')
 elif n==397:
  for zz in [-1,-.3,.4,1.1]:
   for xx in [-.5,0,.5]:cyl(h,xx,.1,zz,.055,.18,'ochre',8)
  feature(h,'power',1.2,-.7)
 elif n==398:
  for xx in [-1,0,1]:b(h,xx,.1,0,.65,1.4,.6,'blue');b(h,xx,1.2,.34,.35,.12,.02,'white')
 elif n==399:antenna(h,-.8,0,'mast');antenna(h,.8,0,'panel');pipe(h,[(-.8,2.6,0),(.8,2.6,0)],.025)
 elif n==400:
  for xx in [-1.1,1.1]:b(h,xx,.1,0,.1,1.5,.1,'white');b(h,xx,1.6,0,.3,.25,.45,'blue')
 elif n==462:
  for xx in [-1,0,1]:h.mesh.add_prism_z(0,xx,1.4,-.5,.3,.4,12,P['white'],cap_front=False);cyl(h,xx,.1,-.5,.12,1.3,'blue')
 elif n==469:
  for xx in [-1.4,1.4]:cyl(h,xx,.1,0,.2,1.4,'white');cyl(h,xx,1.5,0,.3,.15,'blue')
  pipe(h,[(-1.4,1.7,0),(1.4,1.7,0)],.06,'ochre');ring(h,0,.5,.8,.4,.08,depth=.25,c='blue');b(h,0,.1,.8,1,.12,.6,'base')
 elif n==476:
  pool(h,0,0,3.6,1.6)
  for xx,zz in [(-1,-.3),(-.3,.3),(.5,-.2),(1.2,.3)]:b(h,xx,.21,zz,.6,.07,.45,'white')
 elif n==477:
  for xx in [-1,1]:b(h,xx,.1,0,.6,2,1.2,'base')
  b(h,0,2.1,0,2.6,.5,1.3,'base');feature(h,'rail',0,.3);b(h,0,.1,-.8,1.2,1.8,.1,'dark')
 elif n==478:cyl(h,0,.1,0,.35,.9,'blue');cyl(h,0,1,0,.5,.15,'white');pipe(h,[(0,.8,0),(1,.8,0),(1,.2,0)],.09);table(h,1.4,-.5,.8,kind='console')
 elif n==480:frame(h,0,0,1.3,1.3,5.5);cyl(h,0,.2,0,.35,5.1,'white');cyl(h,0,5.3,0,.45,.22,'blue')
 elif n==485:
  for xx in [-1,0,1]:cyl(h,xx,.1,0,.25,1.7,'glass');cyl(h,xx,.1,0,.2,1.1,'earth')
  pipe(h,[(-1,2,0),(1,2,0),(1,1.8,0)],.05);tank(h,1.7,0,.35,1)
 return ['고유 기능 조형 '+r['name'],r['visualProposal']]

def special(h,r,w,d):
 explicit=authored_detail(h,r,w,d)
 if explicit:return explicit
 n=r['name'];x=.3;z=.15
 num=int(r['id'].split('-')[1])
 if num>520:
  if num==521:
   b(h,0,.08,0,1.6,.5,1,'base');pipe(h,[(0,.5,0),(0,1.4,0),(.8,1.4,.2)],.14,'white');b(h,1,1,.3,.6,.8,.16,'blue');b(h,1,1.1,.4,.45,.6,.05,'glass')
  elif num==522:
   for xx in [-1.4,1.4]:antenna(h,xx,0,'panel')
   b(h,0,0,0,.2,1.8,.2,'white');b(h,0,1.3,0,.9,.6,.14,'blue')
  elif num==523:
   cyl(h,0,.08,0,.35,.8,'blue');b(h,0,.75,0,1.1,.2,.35,'white');b(h,.9,.1,0,.4,.45,.4,'blue')
  elif num==524:
   ring(h,0,.9,0,.8,.32,depth=.9,c='blue');frame(h,0,0,2.4,1.5,1.8)
   for xx in [-.8,.8]:pipe(h,[(xx,.2,.4),(xx,1.7,.4)],.04,'ochre')
  elif num==525:
   b(h,-.7,.08,0,.8,1.5,.6,'white');ring(h,.5,.65,0,.55,.12,depth=.5,c='blue');b(h,.5,.1,0,1.2,.12,.8,'base');pipe(h,[(.5,.8,0),(1.3,.8,0),(1.3,.2,.5)],.035)
  elif num==526:
   for i in range(8):b(h,0,.2+i*.1,.9-i*.22,1.1,.15,.26,'white')
   for xx in [-.6,.6]:pipe(h,[(xx,1,.9),(xx,1.8,-.9)],.035)
   cyl(h,0,0,-.9,.5,.9,'blue')
  elif num==527:stair(h,-.55,.8,height=2.8);frame(h,0,-.7,2,1.3,2.8);b(h,.5,2.8,-.1,1.2,.15,1.3,'white')
  elif num==528:
   for xx in [-1.2,1.2]:pipe(h,[(xx,.1,-.5),(xx,2.3,-.5),(xx,2.5,.7),(xx,1.3,.7)],.12,'white')
   b(h,0,.2,.5,2.3,.55,.85,'ochre');b(h,0,.75,.5,1.3,.3,.6,'white')
  elif num==529:
   frame(h,-1,0,1.2,1.1,2.8);b(h,-1,2.8,0,1.5,.15,1.4,'white')
   for xx,yy in [(-.5,2.6),(0,1.9),(.5,1.2),(1,.5)]:b(h,xx,yy,0,.7,.16,1,'ochre')
   for zz in [-.55,.55]:pipe(h,[(-.7,3,zz),(1.4,.6,zz)],.06,'white')
  elif num==530:
   for xx in [-.9,.9]:b(h,xx,.1,0,1.4,.12,1.6,'base');b(h,xx,.22,-.75,1.4,1.5,.1,'blue')
   b(h,0,.22,0,.1,1.4,1.6,'white');pipe(h,[(-1.4,.8,-.6),(1.4,.8,-.6)],.07)
  elif num==531:
   b(h,0,.1,0,3,.2,1.8,'base');b(h,-.7,.3,0,1.2,1.2,1.4,'blue');b(h,.9,.3,0,.9,.8,1.3,'cream');cyl(h,-.7,1.5,0,.18,.7,'white')
  elif num==532:
   frame(h,0,0,1.2,1.2,3.4)
   for yy in np.linspace(.2,3.3,13):b(h,.6,float(yy),.6,.5,.035,.08,'white')
   b(h,0,3.4,0,1.5,.1,1.5,'blue')
  elif num==533:
   for xx in [-1.3,0,1.3]:
    b(h,xx,0,0,.07,2.2,.07,'white');pipe(h,[(xx-.6,1.2,0),(xx+.6,1.2,0)],.025);pipe(h,[(xx,1.2,-.6),(xx,1.2,.6)],.025)
   b(h,1.9,.1,0,.5,.7,.5,'blue')
  elif num==534:
   cyl(h,-.4,.08,0,.35,1.6,'white');b(h,.5,.08,0,.1,2.4,.15,'blue')
   for yy in np.linspace(.2,2.3,12):b(h,.6,float(yy),.12,.2,.03,.04,'ochre')
   b(h,-.4,1.7,0,.8,.3,.6,'blue')
  elif num==535:
   b(h,0,.08,0,.15,2.2,.15,'white');pipe(h,[(0,2.2,0),(1.4,2.2,0),(1.4,1.7,0)],.06);b(h,-.6,.1,0,.5,.8,.6,'blue')
  elif num==536:
   cyl(h,0,.8,0,1.6,.12,'blue',24)
   for a in np.linspace(0,2*math.pi,17)[:-1]:cyl(h,1.5*math.sin(a),.9,1.5*math.cos(a),.025,.6,'white',6)
   stair(h,1.5,1,height=.8);b(h,0,.95,0,.08,.025,1,'white');b(h,-.3,.95,0,.08,.025,1,'white');b(h,-.15,.95,0,.35,.025,.08,'white')
  elif num==537:
   h.mesh.add_prism_x(1,-1,1,.6,0,.45,16,P['blue']);frame(h,0,0,2.2,1.2,1.3);pipe(h,[(.8,.8,0),(1.4,.8,0),(1.4,.3,.7)],.08)
  elif num==538:
   cyl(h,0,.1,0,.65,.85,'blue',20);ring(h,0,.95,0,.7,.14,'y',.15,'white');pipe(h,[(0,.4,0),(1.2,.4,0),(1.2,1.3,0)],.09)
  elif num==539:
   frame(h,0,0,2.2,1.5,2.5);ring(h,0,.9,.4,.55,.12,depth=.35,c='blue')
   for a in np.linspace(0,2*math.pi,13)[:-1]:pipe(h,[(.35*math.sin(a),.9+.35*math.cos(a),.6),(.65*math.sin(a),.9+.65*math.cos(a),.6)],.04,'white')
  elif num==540:
   b(h,0,.1,0,3,.2,1.4,'base');h.mesh.add_prism_x(1,-1.2,.5,.7,0,.22,12,P['white']);pipe(h,[(.3,.7,0),(1.3,.7,0)],.1,'blue');tank(h,1,.2,.3,1.4,'reactor')
  elif num==541:
   cyl(h,0,.1,0,.4,2.7,'white');cyl(h,0,1.3,0,.55,.7,'blue');pipe(h,[(-.7,.1,0),(-.7,1.1,0),(0,1.1,0)],.05);table(h,1,-.3,.9,kind='console')
  elif num==542:
   table(h,0,0,2.4,kind='work')
   for xx,zz in [(-.8,-.2),(-.3,.2),(.3,-.2),(.8,.2)]:b(h,xx,.85,zz,.2,.25,.2,'blue')
   pipe(h,[(-.8,1,-.2),(-.3,1,.2),(.3,1,-.2),(.8,1,.2)],.018,'ochre');cyl(h,0,.82,0,.25,.4,'white')
  elif num==543:
   pool(h,0,0,4.5,3)
   for xx in [-1,1]:b(h,xx,.2,0,.1,.8,1.5,'white')
   frame(h,0,0,4.8,3.3,2.6)
  elif num==544:
   cyl(h,0,.1,0,.5,1.1,'blue');b(h,0,1.2,0,4.5,.22,.35,'white');b(h,2.2,.7,0,.8,.9,.8,'blue');b(h,2.2,1,.43,.55,.4,.03,'glass')
  elif num==545:
   cyl(h,0,.1,0,1.1,.75,'white',20);h.mesh.add_sphere(0,0,.9,0,1.1,8,16,P['white']);b(h,0,1.2,.8,.5,.6,.4,'blue');pipe(h,[(0,1,.6),(0,2,.8)],.16)
  elif num==546:
   b(h,0,.1,0,1.3,.8,1.1,'white');pipe(h,[(0,.9,0),(0,2,0)],.17,'blue');pipe(h,[(-.9,1.8,0),(0,1.2,0)],.15,'white');table(h,1.2,0,.7,kind='console')
  elif num==547:
   cyl(h,0,.1,0,.75,1.5,'white',20);cyl(h,0,1.6,0,.65,.3,'blue');pipe(h,[(0,1.9,0),(0,2.7,0)],.12);table(h,1.3,0,.8,kind='console')
  elif num==548:
   for xx in [-.5,.5]:b(h,xx,.1,0,.12,2.1,.12,'blue')
   cyl(h,0,.3,0,.18,1.6,'white');b(h,0,.1,0,1.8,.2,1.4,'base');b(h,0,2.2,0,1.4,.12,.8,'white')
  elif num==549:
   h.mesh.add_prism_x(0,-2.2,.5,.9,0,.16,16,P['white']);h.mesh.add_prism_x(0,.5,1.5,.9,0,.3,16,P['blue']);h.mesh.add_prism_x(0,1.5,2.1,.9,0,.5,16,P['white']);frame(h,0,0,3.5,1.1,.8)
  elif num==550:
   frame(h,0,0,2.8,1.8,2.4)
   for xx in [-.8,0,.8]:
    for zz in [-.5,.5]:cyl(h,xx,2,zz,.18,.3,'ochre',12)
   table(h,0,0,2,kind='work')
  else:
   chair(h,0,0,'treatment');pipe(h,[(1,.1,-.4),(1,1.7,-.4),(.4,1.7,-.3),(.2,1.3,-.2)],.07,'white');ring(h,.2,1.3,-.2,.22,.06,'y',.08,'blue');b(h,1,.1,.5,.6,1,.5,'blue')
  return ['개별 고정장치 '+r['name'],r['visualProposal']]
 if num==194:
  bed(h,0,.3);b(h,-1,.1,-.5,.45,1.8,.55,'white');b(h,-.3,1.6,-.5,1.2,.3,.4,'blue');b(h,.25,1.2,-.5,.4,.4,.4,'white');b(h,1.7,.1,0,.45,1.6,2,'base')
  return ['직교형 선형가속기 치료헤드','차폐 미로벽','치료침대']
 if num==435:
  bed(h,0,.2)
  for i in range(15):
   a=-math.pi*.7+i*math.pi*1.4/15;aa=-math.pi*.7+(i+1)*math.pi*1.4/15
   pipe(h,[(.9*math.cos(a),1.1+.9*math.sin(a),-.3),(.9*math.cos(aa),1.1+.9*math.sin(aa),-.3)],.09,'white')
  table(h,1.6,-.7,1.1,kind='console');b(h,-1.1,.1,-.3,.45,1,.6,'blue')
  return ['C암 영상시술 장치','수술대','모니터 콘솔']
 if num in (432,433,436,437,440,441,442,444,448,449,450,451,452,453,455,456,457,458,459,460):
  if num==432:
   ring(h,0,1.55,-.35,1.35,.35,depth=.7);bed(h,0,.55);b(h,-1.5,.1,-.3,.3,2.3,1.1,'base')
  elif num in (433,436,437,441,442):
   bed(h,0,.2)
   if num==433:
    b(h,1,.1,-.6,.55,.65,.55,'blue');pipe(h,[(1,.75,-.6),(.6,1,-.2),(0,.85,0)],.025,'white')
   elif num==436:
    h.mesh.add_sphere(0,.65,.9,.2,.38,6,12,P['blue']);pipe(h,[(1,0,.2),(1,.6,.2),(.65,.9,.2)],.08)
   elif num==437:
    pipe(h,[(-1,.1,-.7),(-1,1.6,-.7),(0,1.6,-.6),(0,1,-.6)],.09,'white');ring(h,0,1,-.6,.22,.05,'y',.08,'blue')
   elif num==441:
    b(h,1,.08,-.5,.4,1.4,.4,'blue')
    for dx in [-.2,0,.2]:pipe(h,[(1,1.4,-.5),(.5+dx,1.5,-.5),(dx,.9,-.4)],.012)
   else:
    table(h,1,-.5,.7,kind='console');pipe(h,[(1,1,-.5),(.7,1.3,0),(0,.9,.1)],.025,'blue')
  elif num==440:
   chair(h,0,0);h.mesh.add_sphere(0,0,1.5,-.1,.45,6,12,P['white']);b(h,0,1.3,-.1,.7,.25,.8,'blue')
  elif num==444:
   for zz in [-.4,.4]:ring(h,0,.4,zz,.3,.07,'z',.12,'blue')
   pipe(h,[(0,.3,0),(0,.9,0),(.3,1.2,-.4)],.06);b(h,0,1,0,.5,.1,.3,'white');b(h,.2,1.2,-.4,.5,.05,.08,'blue');table(h,1,-.5,.7,kind='console')
  elif num in (448,449):
   table(h,0,0,2.2,kind='work')
   if num==448:b(h,-.6,.82,0,.55,.55,.5,'cream');b(h,-.6,1,.28,.35,.25,.02,'ochre')
   else:
    for xx in [-.5,0,.5]:h.mesh.add_sphere(0,xx,.95,0,.16,6,12,P['white']);cyl(h,xx,.83,0,.08,.04,'blue')
  elif num in (450,451):
   chair(h,-.5,.2,'treatment');b(h,.7,.1,-.2,.55,1.3,.5,'white')
   if num==450:ring(h,.7,.9,.08,.23,.07,depth=.08,c='blue')
   else:
    for yy in [.45,.8,1.1]:ring(h,.7,yy,.08,.12,.04,depth=.08,c='blue')
   pipe(h,[(.7,1.4,-.2),(.7,1.7,-.2),(-.5,1.7,.2)],.025)
  elif num==452:
   table(h,-.5,0,1.5);b(h,-.5,1.6,0,1.5,.25,.8,'blue');b(h,.9,.08,-.3,.65,1.5,.7,'white');b(h,.9,.5,.07,.5,.8,.02,'glass')
  elif num==453:
   b(h,0,.1,0,2.3,1.7,1,'base');b(h,0,1,.52,1.8,.6,.03,'glass')
   for xx in [-.45,.45]:ring(h,xx,.75,.55,.16,.06,depth=.08,c='blue');pipe(h,[(xx,.75,.56),(xx,.7,.95)],.09,'white')
  elif num==455:
   for xx in [-.6,0,.6]:cyl(h,xx,.1,0,.2,1.5,'glass');cyl(h,xx,1.6,0,.06,.18,'blue')
   pipe(h,[(-.7,1.9,0),(.8,1.9,0),(.8,.4,0)],.05)
  elif num==456:
   for xx in [-.65,.65]:h.mesh.add_prism_x(1,xx-.4,xx+.4,.5,0,.3,12,P['blue']);b(h,xx,0,0,.8,.2,.7,'base')
   tank(h,0,-.7,.35,1.3);pipe(h,[(-.6,.8,0),(.6,.8,0)],.05)
  elif num==457:
   for xx in [-.8,0,.8]:b(h,xx,.1,0,.6,.9,.6,'cream');b(h,xx,1,0,.65,.08,.65,'blue');b(h,xx,.7,.32,.3,.12,.03,'ochre')
  elif num==458:
   for xx in [-.7,.7]:b(h,xx,.1,0,1.1,1.6,.9,'white');b(h,xx,.5,.47,.85,.85,.05,'glass');b(h,xx,1.5,.51,.45,.1,.05,'blue')
   table(h,0,1,1.8,kind='work')
  elif num==459:
   pool(h,0,0,1.5,2);pool(h,0,-.65,2.6,.7);pool(h,0,.65,2.6,.7);pipe(h,[(1.5,.1,0),(1.5,2,0),(.3,2,0)],.06)
  else:
   for xx in [-1,0,1]:b(h,xx,.1,.4,.14,.6,.14,'ochre')
   pipe(h,[(-1,.7,.4),(1,.7,.4)],.04);ring(h,0,.8,-.6,.5,.06,depth=.1,c='blue');chair(h,1,-.6)
  return ['전용 장치 '+r['name'],r['visualProposal']]
 if 491<=num<=520:
  if num in (491,493,495,496):
   feature(h,'rail',0,0)
   if num==491:
    for xx in [-.45,.45]:pipe(h,[(xx,.25,-1.1),(xx,.25,1.1)],.025,'ochre')
   elif num==493:
    for xx in [-.7,.7]:b(h,xx,.12,0,.25,.22,.3,'ochre')
   elif num==495:
    for xx in [-1,1]:antenna(h,xx,0)
    pipe(h,[(-1,2.5,0),(1,2.5,0)],.025)
   else:b(h,.8,.1,0,.65,.3,.45,'white');pipe(h,[(.6,.22,0),(0,.22,0)],.045)
  elif num in (492,497):
   for xx in [-1.7,1.7]:b(h,xx,0,0,.12,2.2,.12,'white');b(h,xx,1.5,0,.25,.4,.25,'blue')
   if num==492:
    for zz in np.linspace(-.9,.9,7):pipe(h,[(-1.6,.2,float(zz)),(-1.6,2,float(zz))],.015)
    for yy in [.4,.8,1.2,1.6,2]:pipe(h,[(-1.6,yy,-.9),(-1.6,yy,.9)],.015)
  elif num==494:
   antenna(h,0,0)
   pipe(h,[(.15,2.3,0),(.8,2.3,0),(.8,.8,0)],.035)
   for yy in [.4,.55,.7,.85]:cyl(h,.8,yy,0,.2,.1,'base',12)
  elif num==498:
   for xx in [-1.7,1.7]:b(h,xx,0,0,.12,2,.12,'white')
   for xx in np.linspace(-1.5,1.5,13):b(h,float(xx),.1,0,.035,1.7,.035,'blue')
   for yy in [.15,.9,1.8]:b(h,0,yy,0,3.2,.045,.05,'blue')
  elif num==499:
   b(h,0,.2,0,3.2,.15,1.1,'white');b(h,0,.22,.6,2.5,.06,.5,'ochre');b(h,0,.05,0,2.5,.1,.8,'blue')
  elif num==500:frame(h,0,0,2,1.4,2);b(h,0,.55,0,1.85,.15,1.2,'blue')
  elif num==501:
   for xx in np.linspace(-2,2,9):
    for zz in [-.8,-.4,0,.4,.8]:b(h,float(xx),.08,zz,.4,.2,.34,'cream')
  elif num==502:
   b(h,0,.1,0,1.5,1.25,1.2,'blue')
   for xx in [-1.1,1.1]:b(h,xx,0,0,.3,1.6,2,'base')
  elif num==503:
   for a in np.linspace(0,2*math.pi,7)[:-1]:cyl(h,math.sin(a)*1.2,.08,math.cos(a)*.8,.12,.08,'blue',12);ring(h,math.sin(a)*1.2,.23,math.cos(a)*.8,.12,.04,depth=.05,c='blue')
  elif num==504:
   b(h,0,1.4,0,3.8,1.1,1.1,'cream');b(h,0,1.8,.56,3.3,.4,.025,'glass');b(h,.7,0,0,.3,1.4,.35,'blue');ring(h,-1.8,1.9,0,.65,.15,'z',.25)
  elif num==505:
   stair(h,-.7,.7,height=1.5);stair(h,.7,.7,height=2.2)
  elif num==506:
   pool(h,0,0,3.8,2)
   for xx in np.linspace(-1.5,1.5,9):b(h,float(xx),.3,0,.06,.04,1.8,'blue')
  elif num==507:
   b(h,0,.08,0,1.4,.08,1,'white');b(h,0,.16,0,1,.05,.7,'blue');pipe(h,[(-.9,.3,0),(.6,.3,0),(.6,.8,0)],.08);cyl(h,.6,.8,0,.16,.08,'ochre')
  elif num==508:
   b(h,0,.08,0,2.2,.5,1.3,'base');b(h,-.4,.58,0,1.3,.75,.9,'white');h.mesh.add_prism_x(1,.2,1,1,0,.4,16,P['blue']);pipe(h,[(-.5,1.3,0),(-.5,1.8,0),(.3,1.8,0)],.08)
  elif num in (509,510):
   for zz in [-1,-.3,.4,1.1]:
    for xx in [-1.7,1.7]:b(h,xx,0,zz,.12,2,.12,'white')
    if num==509:b(h,0,2,zz,3.7,.35,.3,'base')
    else:
     for i in range(12):
      a=i*math.pi/12;aa=(i+1)*math.pi/12;pipe(h,[(1.8*math.cos(a),2+1.1*math.sin(a),zz),(1.8*math.cos(aa),2+1.1*math.sin(aa),zz)],.12,'white')
  elif num in (511,512):
   for xx in [-1.8,1.8]:b(h,xx,0,0,.15,2.6,.15,'white')
   b(h,0,2.6,0,3.9,.2,.2,'blue')
   if num==511:
    for xx in [-.8,.8]:b(h,xx,2.05,0,.7,.5,.15,'blue');pipe(h,[(xx-.2,2.15,.1),(xx,2.3,.1),(xx+.2,2.15,.1)],.035,'white')
   else:
    for xx in np.linspace(-1.6,1.6,13):b(h,float(xx),2.25,0,.07,.35,.07,'ochre')
  elif num==513:
   for zz in np.linspace(-1.2,1.2,12):b(h,0,.08,float(zz),3.4,.035,.06,'white')
   b(h,1.8,.08,0,.2,.5,.2,'blue')
  elif num==514:
   frame(h,0,0,3.6,1.5,2.7);b(h,0,2.6,0,.18,.12,2.2,'ochre');b(h,0,2.1,0,1.1,.13,.65,'blue')
  elif num==515:tank(h,-.5,0,.7,2.1,'silo');pipe(h,[(-.5,.6,0),(.8,.6,0),(.8,.2,.5)],.06)
  elif num==516:
   stair(h,-.6,.8,height=2.4);stair(h,.6,-.5,height=2.4);b(h,0,2.4,-.5,2,.15,.6,'blue')
  elif num==517:
   b(h,0,.08,0,3.6,1.25,.14,'blue')
   for xx in [-1.9,1.9]:b(h,xx,0,0,.24,1.5,.4,'white')
   for yy in [.3,.6,.9,1.2]:b(h,0,yy,.08,3.5,.035,.035,'white')
  elif num==518:
   b(h,0,.08,0,1.6,2.5,1.2,'white')
   for yy in np.linspace(.3,2.4,12):b(h,0,float(yy),.63,1.4,.075,.16,'blue')
  elif num==519:
   cyl(h,0,0,0,.25,3.4,'blue');b(h,0,2.4,0,2,.1,1.4,'white')
   for zz in [-.6,.6]:pipe(h,[(-.9,3.1,zz),(.9,3.1,zz)],.04)
   for yy in np.linspace(.2,2.4,10):b(h,.4,float(yy),.15,.5,.04,.05,'white')
  else:
   for xx in [-1.2,0,1.2]:b(h,xx,.08,0,1.05,1.8,.08,'glass');b(h,xx-.53,.08,.03,.07,2,.08,'white')
   b(h,0,2.08,0,3.5,.2,.16,'blue')
  return ['해당 전용 교통 고정시설 형상',r['visualProposal']]
 if any(t in n for t in ['MRI','CT','PET','중입자','방사선 치료','감마나이프','체외충격파','골밀도','유방촬영','파노라마']):
  if '감마' in n:
   bed(h,0,.35);h.mesh.add_sphere(0,0,1.25,-.65,.65,8,12,lambda *a:P['white'])
  elif '유방' in n:
   b(h,0,0,0,.45,1.7,.45,'white');b(h,0,.85,.35,.65,.1,.55,'blue');b(h,0,1.22,.35,.55,.08,.45,'glass')
  elif '파노라마' in n:
   b(h,0,0,-.3,.2,2,.2,'blue');ring(h,0,1.7,.2,.65,.1,'y',.12);b(h,.5,1,.2,.15,.65,.25,'white')
  elif '골밀도' in n:
   bed(h,0,.1);pipe(h,[(-.7,.4,0),(-.7,1.3,0),(.7,1.3,0),(.7,.6,0)],.09,'white')
  else:bed(h,0,.25,'scan');table(h,1.3,-.6,.8,kind='console')
  return ['전용 촬영/치료 갠트리','환자 이동대']
 if '로봇 수술' in n or '하이브리드 수술' in n:
  bed(h,0,0)
  for sx,sz in [(-1,-.7),(1,-.7),(.9,.7)]:
   cyl(h,sx,0,sz,.23,.45,'blue');pipe(h,[(sx,.4,sz),(sx*1.2,1.4,sz),(sx*.25,1.7,sz*.5),(sx*.2,1,sz*.2)],.09,'white')
  table(h,-1.6,1,.8,kind='console');return ['수술대','관절형 수술/영상팔','독립 콘솔']
 if '청각검사' in n:
  b(h,0,.1,-.25,1.6,1.7,.1,'blue');b(h,-.8,.1,.3,.1,1.7,1.2,'blue');b(h,0,1.8,.3,1.7,.1,1.2,'white');chair(h,0,.2);table(h,1,-.8,.7,kind='console');return ['방음 부스','분리 검사 좌석']
 if '회전검사' in n or '뇌자도' in n:
  chair(h,0,0);ring(h,0,1.2,0,.8,.16,'y',.2,'white');b(h,0,0,0,1.4,.12,1.4,'blue');return ['검사 좌석','원통형 계측/차광장치']
 if '폐기능' in n:
  for sx in [-1,1]:b(h,sx*.55,.1,0,.05,1.8,1.1,'white')
  b(h,0,.1,-.55,1.1,1.8,.05,'glass');b(h,0,1.9,0,1.2,.08,1.2,'white');chair(h,0,0);return ['체적측정 부스','호흡 검사 좌석']
 if any(t in n for t in ['수중','허바드','나비형']):
  pool(h,0,0,2.6,1.8);pipe(h,[(1.2,0,.7),(1.2,1.8,.7),(.3,1.8,.7)],.065);return ['치료 수조','환자 이동 리프트']
 if '의지' in n or '보조기' in n:
  table(h,-.7,0,1.6,kind='work');rack(h,1,-.4,1.1,kind='panel');pipe(h,[(-.6,.7,1.1),(.7,.7,1.1)],.04);return ['제작 작업대','보조기 피팅 랙','훈련 난간']
 if '휠체어' in n:
  chair(h,0,.2)
  for xx in [-.45,.45]:ring(h,xx,.45,.2,.4,.07,'z',.06,'blue')
  table(h,1.1,-.6,1.1,kind='work');return ['이동 보조기','수리 작업대']
 if '기송관' in n:
  for xx in [-.5,.1,.7]:pipe(h,[(xx,.2,0),(xx,1.65,0),(xx,1.65,-.8)],.08,'white');cyl(h,xx,.05,0,.14,.4,'blue')
  return ['공압 송수신관','캡슐 인계부']
 if '발판' in n or '스크린도어' in n:
  for xx in [-1.2,0,1.2]:b(h,xx,0,0,1.1,1.8,.12,'glass');b(h,xx-.5,0,.05,.07,2,.12,'white')
  b(h,0,0,.5,3.5,.12,.7,'base');return ['승강장 경계','가동부의 정적 외형']
 return []

def motifs(text):
 rules=[('silo','사일로|인발탑|분리탑|여과탑|배합탑|증해탑'),('reactor','반응|발효|소화|분리장치|기화|흡착|전해|열교환'),('tank','탱크|원통|저장조|실린더|보일러|가스'),('pool','수조|풀|침전|수로|물길|정화|수집조'),('pipe','배관|파이프|헤더|관로|호스|취수|토출|공기'),('frame','타워|프레임|프레스|인양|고로|구동축|가열로|차염|소성로'),('rack','랙|적치|보관|상자|화물함|시료 정리|베일'),('belt','라인|벨트|이송|운반|분류|롤러|컨베이어|압출'),('antenna','안테나|레이더|마스트|망원경|검출|감지|센서|흡입'),('chamber','챔버|압력|진공|회전|폐회로|원형|기화|다공질'),('bed','병실|침실|침상|병상|분만|보육기'),('chair','의자|좌석|채혈|수유|식사지원|접종'),('table','작업대|분석|검사|관찰|측정|시험대|세공|처치|실험대|준비대|조제|모니터|계측'),('stairs','계단|사다리|피난|발판'),('panel','패널|패널|판재|부싱|시편|배터리|스크린|전극|벽체|차폐|블레이드|반사경'),('machine','장비|시험|기계|세척|세정|열처리|가마|오븐|용융|조립|수리|세탁|포장|펌프'),('room','부스|전실|통로|구역|분리|차양|정원|학습|모임실|놀이|욕실|부엌|훈련')]
 import re
 rules += [('powder','분급|분말|드럼|용기|저장탑|슈트'),('kiln','소결|용해로|증자|배기|염색'),('cleanroom','청정|공조|설비층|위생'),('rail','선로|레일|분기|가선|보빈'),('textile','직조|방적|재단|원단|종이 롤'),('wash','샤워|세척기|투석|세정|방유|배수'),('ward','생활실|돌봄|휴식실|회유|순환 복도|수술실'),('gate','수문|게이트|격벽|방호|입구|세움판|경고|표지|덮개'),('platform','플랫폼|슬립|캐노피|접안|데크|말뚝|적재대|주차|거푸집|베이|램프|대기선'),('lift','승강|리프팅|리프트|로딩암'),('power','전원|전력|케이블|충전|절연|전류|가열관|전환기|제동'),('garden','재배|재활망|교육|상담|간호|생활지원|복지'),('accelerator','가속기|전자현미경|실험실|반력벽|낙하탑|수직 탑'),('loading','출하|반입|반출|하역|구급차|물품|저장실|캔|출력')]
 result=[a for a,b in rules if re.search(b,text)]
 return result

def feature(h,kind,x,z,variant=0):
 if kind=='silo':tank(h,x,z,.45,2.2,'silo')
 elif kind=='reactor':tank(h,x,z,.53,1.8,'reactor');tank(h,x+.9,z+.2,.3,1.3,'reactor');pipe(h,[(x,1.7,z),(x+.9,1.7,z+.2)])
 elif kind=='tank':tank(h,x,z,.66,1.5);tank(h,x+.85,z+.3,.3,1)
 elif kind=='pool':pool(h,x,z,1.7,1.3,'bridge')
 elif kind=='pipe':
  for y in [.45,.75,1.05]:pipe(h,[(x-.8,y,z-.3),(x+.5,y,z-.3),(x+.5,y,z+.6)],.045,'white')
  b(h,x,0,z,.12,1.2,.12,'blue')
 elif kind=='frame':frame(h,x,z,1.5,1.2,2.1);b(h,x,.6,z,.9,.4,.6,'blue')
 elif kind=='rack':rack(h,x,z,1.5,kind='coil' if variant%2 else 'crate')
 elif kind=='belt':conveyor(h,x,z,2.2,'roller' if variant%2 else 'belt')
 elif kind=='antenna':antenna(h,x,z,['mast','array','dish','panel'][variant%4])
 elif kind=='chamber':
  h.mesh.add_prism_z(0,x,1,z-.6,z+.6,.8,20,P['white'],cap_back=True,cap_front=False);ring(h,x,1,z+.6,.83,.09,depth=.1,c='blue');b(h,x,0,z,1.4,.25,1.3,'base')
 elif kind=='bed':bed(h,x,z,'critical' if variant%2 else 'bed')
 elif kind=='chair':chair(h,x,z,'treatment' if variant%2 else 'chair')
 elif kind=='table':table(h,x,z,1.5,kind=['lab','console','work'][variant%3])
 elif kind=='stairs':stair(h,x,z)
 elif kind=='panel':rack(h,x,z,1.5,kind='panel')
 elif kind=='machine':
  b(h,x,0,z,1.4,.4,1.1,'blue');b(h,x-.45,.4,z,.3,1.1,.8,'white');b(h,x+.3,.4,z,.7,.65,.65,'cream');ring(h,x+.3,.8,z+.35,.22,.05,depth=.06,c='blue')
 elif kind=='room':
  b(h,x,0,z,1.5,.08,1.2,'blue');b(h,x-.75,.08,z,.08,1.2,1.2,'glass');b(h,x,.08,z-.6,1.5,1.2,.08,'cream');table(h,x,z,.9,kind='console')
 elif kind=='powder':
  tank(h,x,z,.45,1.4,'silo');conveyor(h,x+.8,z,.9);b(h,x+.8,.1,z,.3,.35,.35,'ochre')
 elif kind=='kiln':
  b(h,x,0,z,1.7,1.4,1.2,'cream');b(h,x,.22,z+.61,1.2,.9,.04,'ochre');cyl(h,x+.5,1.4,z-.3,.13,.8,'white');conveyor(h,x,z+1,.9)
 elif kind=='cleanroom':
  b(h,x,0,z,1.8,.08,1.4,'white');b(h,x,1.8,z,1.8,.2,1.4,'blue')
  for xx in [-.85,.85]:b(h,x+xx,.08,z,.06,1.7,1.4,'glass')
  for xx in [-.4,.4]:b(h,x+xx,2,z,.6,.18,.65,'white')
  table(h,x,z,1)
 elif kind=='rail':
  for xx in [-.38,.38]:b(h,x+xx,.12,z,.06,.1,2.4,'blue')
  for zz in np.linspace(-1.1,1.1,7):b(h,x,.04,z+float(zz),1.1,.08,.1,'lightwood')
  b(h,x+.7,.1,z,.25,.35,.6,'white')
 elif kind=='textile':
  frame(h,x,z,1.5,1.1,1.5)
  for xx in np.linspace(-.65,.65,10):pipe(h,[(x+float(xx),1.4,z-.4),(x+float(xx),.7,z+.5)],.012,'cream')
  conveyor(h,x,z+.7,1.6)
 elif kind=='wash':
  b(h,x,0,z,1.5,.25,1.1,'blue');b(h,x,.25,z,1.4,.08,1,'water');pipe(h,[(x-.55,.3,z),(x-.55,1.8,z),(x+.2,1.8,z)],.06,'white');tank(h,x+.9,z,.25,1)
 elif kind=='ward':
  bed(h,x,z);b(h,x+.6,.1,z-.4,.09,1.3,.7,'cream');chair(h,x-.65,z+.2);table(h,x+.75,z+.4,.6,kind='console')
 elif kind=='gate':
  for xx in [-.95,.95]:b(h,x+xx,0,z,.18,2.2,.3,'white')
  b(h,x,2.2,z,2.1,.2,.35,'blue');b(h,x,.35,z,1.6,1.3,.1,'glass');b(h,x+1.1,0,z,.3,.5,.3,'blue')
 elif kind=='platform':
  b(h,x,.3,z,2.2,.22,1.2,'white')
  for xx in [-.9,.9]:b(h,x+xx,0,z,.15,.3,.9,'blue')
  for zz in [-.55,.55]:pipe(h,[(x-.9,1.1,z+zz),(x+.9,1.1,z+zz)],.035)
 elif kind=='lift':
  frame(h,x,z,1.3,1,2.4);b(h,x,.4,z,1.1,.18,.9,'white');pipe(h,[(x-.5,0,z-.4),(x-.5,2.3,z-.4)],.06)
 elif kind=='power':
  b(h,x,0,z,1.2,1.2,.8,'blue')
  for xx in [-.4,0,.4]:cyl(h,x+xx,1.2,z,.1,.4,'white',10)
  for yy in [.25,.5,.75,.95]:b(h,x,float(yy),z+.42,1.1,.04,.08,'white')
  pipe(h,[(x+.5,.7,z),(x+.9,.7,z),(x+.9,.15,z+.5)],.06)
 elif kind=='garden':
  b(h,x,0,z,1.8,.12,1.4,'green');table(h,x,z,.9,kind='work');b(h,x-.7,.12,z,.18,.6,1.1,'white');b(h,x+.7,.12,z,.18,.6,1.1,'white')
 elif kind=='accelerator':
  frame(h,x,z,1.4,1,2.4);ring(h,x,1.1,z,.6,.18,depth=.7);table(h,x+.95,z,.6,kind='console')
 elif kind=='loading':
  b(h,x,0,z,1.6,.25,1.3,'base');rack(h,x,z-.35,1.4,1.65);b(h,x,.25,z+.6,1.1,.15,.4,'blue')

def make(r):
 h=House();h.interior='clinic' if r['fieldSlug']=='healthcare' else 'workshop' if r['fieldSlug']=='industry' else 'learning' if r['fieldSlug']=='science' else 'transport'
 isb=r['catalogueCategory']=='building';ism=r['catalogueCategory']=='interior-module'
 if isb:w,d,ht=building_shell(h,r)
 elif ism:w,d,ht=module_shell(h,r)
 else:w,d,ht=5,3,2;b(h,0,0,0,w,.08,d,'base');h.entrance=None
 # Author the functional core separately so exterior equipment can be sized as
 # an actual defining silhouette. Indoor modules retain human-scale apparatus.
 core=House();drawn=special(core,r,w,d)
 text=r['visualProposal'];kinds=motifs(text)
 if not kinds:kinds=motifs(r['name'])
 if not kinds and not drawn:raise ValueError('No authored functional motif: '+r['id']+' '+r['name'])
 # Functional form terms choose real apparatus. No name-hash/random palette or scale variants.
 slots=[(-w*.24,-d*.15),(w*.22,-d*.1),(0,d*.23),(w*.22,d*.23)] if not ism else [(-w*.2,-d*.16),(w*.23,-d*.18),(0,d*.22)]
 if drawn:slots=[];kinds=[]
 else:kinds=kinds[:len(slots)]
 # The explicit text determines apparatus variation, rather than candidate ID.
 for i,(kind,(x,z)) in enumerate(zip(kinds,slots)):
  variation=2 if any(t in text for t in ['접시','반사경','망원경']) and kind=='antenna' else 1 if any(t in text for t in ['연속','다중','반복','동선','의료','모니터','곡선']) else 0
  feature(core,kind,x,z,variation);drawn.append(kind)
 factor=1.55 if isb else 1
 shift=np.array([0,0,d*.27 if isb else 0])
 for mat,tris in core.mesh.tris.items():
  h.mesh.tris.setdefault(mat,[]).extend([(tuple(np.asarray(a)*factor+shift),tuple(np.asarray(bb)*factor+shift),tuple(np.asarray(c)*factor+shift),normal,col)for a,bb,c,normal,col in tris])
 if isb:
  # Dedicated external service sign is geometry, not a name-only identity change.
  if '도크' in text or '출하' in text or '하역' in text:b(h,w*.28,0,d/2,1.8,.3,.7,'base')
  if '청정' in text or '멸균' in text:b(h,w*.36,.12,d*.2,.7,1.7,.15,'glass')
 if not drawn:raise ValueError(r['id'])
 noentry=h.entrance is None
 if noentry:h.entrance=(0,0,0)
 h.finalize()
 if noentry:h.entrance=None
 else:h.entrance=(h.entrance[0],0,h.entrance[2])
 h.features=drawn;return h

def main():
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=0);p.add_argument('--no-previews',action='store_true');p.add_argument('--ids',default='');args=p.parse_args()
 plan=json.loads((OUT/'production-plan.json').read_text(encoding='utf-8'));items=[r for r in plan['types'] if r['productionState'].startswith('독립')]
 if args.ids:items=[r for r in items if r['id'] in args.ids.split(',')]
 if args.limit:items=items[:args.limit]
 rows=[];seen={}
 for r in items:
  h=make(r);file=GAME/r['plannedPath'];file.parent.mkdir(parents=True,exist_ok=True)
  entry=None if h.entrance is None else dict(zip(('x','y','z'),[round(float(v),5) for v in h.entrance]))|{'side':'+Z'}
  interior={'industry':'workshop','marine':'transport','healthcare':'clinic','science':'learning','transport':'transport'}[r['fieldSlug']] if r['catalogueCategory']=='building' else None
  # Verify existing profile names in src/spaces.js before catalogue registration.
  meta={'assetId':r['proposedAssetId'],'koreanName':r['name'],'englishName':'Original facility '+r['id'],'category':r['catalogueCategory'],'colorTreatment':'opaque bright linear vertex colours; separate surfaces with physical depth offsets','housing':{'createdDate':'2026-10-27','source':'Original authored low-poly facility; no external mesh/texture','researchId':r['id'],'facilityUnit':r['assetUnit'],'entrance':entry,'interiorType':interior,'isPlacementSet':False,'walkSurface':None,'simulation':False}}
  ex,size=export_glb(h.mesh,str(file),meta,MATERIALS)
  geom=np.array([pt for mat in sorted(h.mesh.tris) for tr in h.mesh.tris[mat] for pt in tr[:3]],dtype='<f4').tobytes();digest=hashlib.sha256(geom).hexdigest()
  if digest in seen:raise ValueError('EXACT_DUPLICATE '+r['id']+' '+seen[digest])
  seen[digest]=r['id']
  relative=Path(__import__('os').path.relpath(file,OUT)).as_posix()
  row={'number':len(rows)+1,'researchId':r['id'],'assetId':r['proposedAssetId'],'name':r['name'],'field':r['field'],'family':r['fieldSlug'],'group':r['subcategory'],'features':r['visualProposal'],'drawnFunctionalFeatures':h.features,'assetUnit':r['assetUnit'],'catalogueCategory':r['catalogueCategory'],'glb':relative,'gamePath':r['plannedPath'],'dimensions':ex['nominalDimensionsGameUnits'],'entrance':entry,'interiorType':interior,'triangles':ex['triangleCount'],'bytes':size,'geometrySHA256':digest,'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),'preview':relative.replace('.glb','-oblique.png'),'frontPreview':relative.replace('.glb','-front.png'),'sidePreview':relative.replace('.glb','-side.png'),'sourceRefs':r['sourceRefs'],'status':r['status'],'supplement':r['supplement']}
  side={**row,'koreanName':r['name'],'dimensionsGameUnits':row['dimensions'],'recommendedDisplayScale':1,'metersPerGameUnit':None,'origin':'bottom-center','upAxis':'+Y','frontAxis':'+Z','rotationAxis':'+Y','group':('interior.facility.' if r['catalogueCategory']=='interior-module' else 'equipment.facility.' if r['catalogueCategory']=='outdoor-equipment' else 'building.facility.')+r['fieldSlug'],'isPlacementSet':False,'independentCompleteBuilding':r['catalogueCategory']=='building','walkSurface':None,'license':'internal project asset; not assigned for public redistribution','unsupported':['production/medical/cargo simulation','moving machinery','bridge traffic','multi-floor interiors'],'designScope':r['scope'],'comparison':r['nearestExisting'],'differences':r['difference']}
  if interior is None:side['collisionRecommendation']='nonblocking interior display module' if r['catalogueCategory']=='interior-module' else 'blocking conservative equipment footprint; no runtime operation'
  file.with_suffix('.asset.json').write_text(json.dumps(side,ensure_ascii=False,indent=2),encoding='utf-8')
  if not args.no_previews:
   for name,yaw,pitch in [('preview',-.62,.62),('frontPreview',0,.1),('sidePreview',math.pi/2,.12)]:render(h,OUT/row[name],440,yaw=yaw,pitch=pitch)
  rows.append(row);print(r['id']+' '+r['name']+' '+str(row['triangles']),flush=True)
 result={'title':'다섯 분야 시설 독립 모델','count':len(rows),'plannedTotal':551,'pendingSets':121,'sources':plan['sources'],'unitSystem':'EduWorld game units','metersPerGameUnit':None,'assets':rows}
 (OUT/('sample-manifest.json' if args.limit or args.ids else 'manifest.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print('COMPLETE '+str(len(rows)),flush=True)

if __name__=='__main__':main()
