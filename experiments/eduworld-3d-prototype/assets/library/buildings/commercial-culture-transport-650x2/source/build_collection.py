"""Generate two structural exterior variants for each of the 650 approved candidates.

Reuses the project's mesh/export/raster pipeline. No external meshes or textures.
Run from prototype root with Python, NumPy and Pillow already available.
"""
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import argparse,base64,csv,hashlib,html,json,math,sys
import numpy as np
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
GAME=ROOT.parents[3]
INPUT=ROOT.parent/'research/commercial-culture-transport-2026-10-26/catalog.json'
sys.path.insert(0,str(ROOT.parent/'regional-housing-62/source'))
from build_housing import House,P,MATERIALS,render,font,dome
from mesh_core import export_glb

def at_roof(h,x,z,w,d,y,rise=.65,kind='gable',color='roof',angle=0):
    old=h.transform;h.transform=(x,0,z,angle);h.roof(w,d,y,rise,kind,color);h.transform=old

def block(h,w,d,height=2.45,x=0,z=0,y=.18,wall='cream',kind='flat',rise=.7,windows=True,door=True):
    h.module(x,z,w,d,height,y=y,wall=wall,roof=kind,roofcolor='roof',rise=rise,windows=windows,doors=door)
    if door:h.entrance=(x,y,z+d/2+.14)

def glazing(h,x,y,z,w,hgt,side=0):
    h.window(x,y,z,w,hgt,side,style='glass')

def canopy(h,x,z,w,d,y=2.05,pillars=True,color='green'):
    h.box(x,y,z,w,.13,d,color,1)
    if pillars:
        for px in (x-w/2+.1,x+w/2-.1):h.box(px,0,z+d/2-.1,.1,y,.1,'lightwood',1)

def vent(h,x,z,y=2.7,large=False):
    w=.9 if large else .5
    h.box(x,y,z,w,.5,w*.65,'white')
    for yy in np.linspace(y+.08,y+.4,4):h.box(x,float(yy),z+w*.34,w*.8,.04,.03,'roof',1)

def chimney(h,x,z,y):
    h.box(x,y,z,.25,.75,.3,'brick');h.box(x,y+.75,z,.36,.08,.4,'white')

def rails(h,x,z,w,y=.2,opening=.95):
    for sign in (-1,1):
        h.box(x+sign*(w+opening)/4,y+.6,z,(w-opening)/2,.055,.06,'white')
        for xx in np.linspace(opening/2,w/2,max(2,int(w*1.4))):h.box(x+sign*float(xx),y,z,.04,.6,.04,'lightwood',1)

def steps(h,x,z,height=.6,width=1.1):
    n=max(2,math.ceil(height/.18));run=.18
    for i in range(n):h.box(x,i*height/n,z+(n-i)*run,width,height/n+.015,run+.025,'base')
    h.entrance=(x,0,z+n*run+.15)

def barrel(h,w,d,y,rise=1.25,color='roof',x=0,z=0,cap=False):
    for i in range(16):
        a,b=math.pi*i/16,math.pi*(i+1)/16
        aa=(x+w/2*math.cos(a),y+rise*math.sin(a));bb=(x+w/2*math.cos(b),y+rise*math.sin(b))
        h.face([(aa[0],aa[1],z-d/2),(bb[0],bb[1],z-d/2),(bb[0],bb[1],z+d/2),(aa[0],aa[1],z+d/2)],color,1,(math.cos((a+b)/2),math.sin((a+b)/2),0))
    if cap:
        for sign in (-1,1):
            for i in range(16):
                a,b=math.pi*i/16,math.pi*(i+1)/16
                h.face([(x,y,z+sign*d/2),(x+w/2*math.cos(a),y+rise*math.sin(a),z+sign*d/2),(x+w/2*math.cos(b),y+rise*math.sin(b),z+sign*d/2)],'white',0,(0,0,sign))

def pergola(h,x,z,w,d,y=2.15):
    for xx in (x-w/2,x+w/2):
        for zz in (z-d/2,z+d/2):h.box(xx,0,zz,.09,y,.09,'lightwood',1)
    for xx in np.linspace(x-w/2,x+w/2,7):h.box(float(xx),y,z,.065,.09,d+.15,'wood',1)

def disk_front(h,x,y,z,r,color='white'):
    h.mesh.add_prism_z(2,x,y,z,z+.035,r,16,P[color])

def pictogram(h,x,y,z,kind,size=.55):
    """Raised, unbranded geometry; fronts always sit outside the dark signboard."""
    def b(xx,yy,w,hh,c='white'):h.box(x+xx*size,y+yy*size,z,w*size,hh*size,.035,c,2)
    def poly(pts,c='white'):
        h.face([(x+xx*size,y+yy*size,z+.035)for xx,yy in pts],c,2,(0,0,1))
    if kind=='medical':b(0,-.45,.28,.9);b(0,-.15,.9,.28)
    elif kind in ('food','cafe'):
        poly([(-.38,-.35),(.3,-.35),(.38,.25),(-.43,.25)])
        for xx in (-.22,.05):b(xx,.35,.06,.25)
        b(.44,-.12,.11,.27)
    elif kind=='fish':
        poly([(-.45,0),(-.16,-.27),(.28,-.22),(.43,0),(.28,.22),(-.16,.27)])
        poly([(-.45,0),(-.7,-.25),(-.7,.25)])
        disk_front(h,x+.24*size,y+.07*size,z+.04,.035*size,'door')
    elif kind=='book':
        poly([(-.5,-.35),(-.5,.35),(-.03,.22),(-.03,-.46)])
        poly([(.03,-.46),(.03,.22),(.5,.35),(.5,-.35)])
    elif kind=='cloth':
        poly([(-.25,.4),(.25,.4),(.55,.15),(.35,-.05),(.25,.05),(.25,-.45),(-.25,-.45),(-.25,.05),(-.35,-.05),(-.55,.15)])
    elif kind=='flower':
        for i in range(5):disk_front(h,x+math.sin(i*math.tau/5)*size*.25,y+math.cos(i*math.tau/5)*size*.25,z,.17*size,'white')
        disk_front(h,x,y,z+.06,.13*size,'ochre');b(0,-.65,.055,.4,'grass')
    elif kind=='paw':
        for xx,yy in ((-.34,.24),(-.12,.42),(.14,.42),(.36,.24)):disk_front(h,x+xx*size,y+yy*size,z,.13*size)
        disk_front(h,x,y-.14*size,z+.03,.3*size)
    elif kind=='scissors':
        for xx in (-.23,.23):
            disk_front(h,x+xx*size,y-.28*size,z,.18*size)
            disk_front(h,x+xx*size,y-.28*size,z+.045,.1*size,'door')
        h.beam((x-.18*size,y-.15*size,z+.1),(x+.32*size,y+.55*size,z+.1),size*.04,'white')
        h.beam((x+.18*size,y-.15*size,z+.1),(x-.32*size,y+.55*size,z+.1),size*.04,'white')
    elif kind=='camera':
        b(0,-.3,1,.6);b(-.25,.3,.3,.13)
        disk_front(h,x+.05*size,y,z+.04,size*.23,'door')
        disk_front(h,x+.05*size,y,z+.08,size*.13,'glass')
    elif kind=='tool':
        poly([(-.33,-.5),(-.15,-.5),(.28,.22),(.45,.3),(.45,.52),(.25,.6),(.13,.39)])
        poly([(-.4,.3),(-.2,.5),(.4,-.35),(.24,-.5)])
    elif kind in ('train','bus'):
        b(0,-.35,.75,.9);b(0,.07,.55,.25,'glass')
        for xx in (-.23,.23):disk_front(h,x+xx*size,y-.4*size,z+.04,size*.1,'roof')
    elif kind=='plane':
        poly([(-.06,-.6),(.06,-.6),(.12,-.18),(.55,-.35),(.55,-.13),(.12,.12),(.08,.62),(-.08,.62),(-.12,.12),(-.55,-.13),(-.55,-.35),(-.12,-.18)])
    elif kind=='boat':
        poly([(-.6,-.1),(.6,-.1),(.35,-.45),(-.3,-.45)])
        b(0,-.05,.6,.38);b(-.05,.34,.08,.3)
    elif kind=='art':
        poly([(-.5,-.4),(.5,-.4),(0,.5)])
        disk_front(h,x+.27*size,y+.3*size,z+.05,.17*size,'ochre')
    elif kind=='music':
        b(-.2,-.15,.09,.7);b(.25,-.05,.09,.7);b(.02,.48,.53,.1)
        for xx,yy in ((-.3,-.2),(.15,-.1)):disk_front(h,x+xx*size,y+yy*size,z+.03,.18*size)
    elif kind=='sports':
        disk_front(h,x,y,z,.43*size);b(0,-.4,.06,.8,'door');b(0,-.03,.8,.06,'door')
    elif kind=='hotel':
        b(0,-.25,1,.3);b(-.46,-.45,.08,.7);b(.46,-.45,.08,.5);b(-.22,.04,.3,.18)
    elif kind=='bank':
        poly([(-.6,.25),(.6,.25),(0,.6)]);b(0,-.45,1.1,.1)
        for xx in (-.4,0,.4):b(xx,-.35,.1,.55)
    elif kind=='tech':
        b(0,-.2,.8,.55);b(0,-.4,.1,.2);b(0,-.45,.5,.06);b(0,-.12,.62,.35,'glass')
    elif kind=='parking':
        b(-.22,-.5,.13,1);b(.04,.34,.5,.12);b(.22,.03,.13,.33);b(.04,-.02,.5,.12)
    else:
        poly([(-.5,0),(0,.5),(.5,0),(0,-.5)])

def sign(h,x,z,y,kind,w=1.8):
    h.box(x,y,z,w,.75,.09,'door',1)
    pictogram(h,x,y+.37,z+.075,kind,.53)

def storefront(h,w,d,height,variant,kind,stock=False):
    z=d/2+.045
    for xx in (-w*.31,w*.3):glazing(h,xx,.55,z,w*.24,1.08)
    # Sign sits above the canopy and in front of the eave, with no dark roof lip
    # crossing its light pictogram.
    sign(h,0,z+.35,2.17 if variant==0 else 2.33,kind,1.65)
    if variant==0:
        canopy(h,0,d/2+.43,w+.2,.9,y=1.95,pillars=False,color='green')
    else:
        canopy(h,0,d/2+.65,w+.45,1.35,y=2.15,pillars=True,color='tile')
        canopy(h,w/2+.2,0,.65,d+.25,y=2.15,pillars=False,color='tile')
    if stock:
        x=-w*.33;z=d/2+.54
        h.box(x,.1,z,w*.28,.5,.42,'lightwood',1)
        for i in range(3):
            for j in range(2):h.cylinder(x-w*.08+i*.08*w,.62,z-.1+j*.18,.065,.12,'ochre' if i%2 else 'green',8)
    # Visible secondary service door is never placed over the main pale glazing.
    old=h.transform;h.transform=(0,0,0,math.pi);h.door(w*.29,.18,d/2+.04,.65,1.45);h.transform=old

def goods(h,row,w,d):
    g=row['groupId'];name=row['name'];x=-w*.32;z=d/2+.58
    if g in ('C01','C02','C22'):
        h.box(x,.1,z,1.05,.55,.45,'lightwood',1)
        if any(t in name for t in ('생선','해산','어구','낚시','어업')):pictogram(h,x,.9,z+.25,'fish',.6)
        elif '정육' in name:
            for xx in (-.3,0,.3):h.box(x+xx,.65,z,.2,.25,.18,'flower')
        else:
            for i in range(4):h.cylinder(x-.38+i*.25,.65,z,.08,.12,'green' if i%2 else 'ochre',8)
    elif g in ('C03','C04','C05','C06'):
        chimney(h,-w*.3,-d*.2,2.7)
        if any(t in name for t in ('드라이브','포장','테이크','배달')):
            glazing(h,w/2+.04,.8,0,1.1,.55,math.pi/2)
            h.box(w/2+.18,.72,0,.38,.07,1.3,'white')
        else:
            h.cylinder(x,.12,z,.32,.58,'lightwood',12)
            for xx in (-.53,.53):h.box(x+xx,.1,z,.25,.32,.28,'white')
    elif g=='C07':
        h.beam((x-.5,1.45,z),(x+.5,1.45,z),.035,'wood')
        for xx in (-.3,0,.3):h.box(x+xx,.62,z,.2,.7,.1,'white')
    elif g=='C09':
        h.box(x,.1,z,.95,.34,.42,'lightwood',1);h.box(x,.44,z-.16,.95,.38,.1,'cream')
        h.box(x-.42,.3,z,.1,.4,.5,'lightwood',1);h.box(x+.42,.3,z,.1,.4,.5,'lightwood',1)
    elif g=='C11':
        if any(t in name for t in ('책','서점','문구','화방')):
            h.box(x,.1,z,1.1,.8,.3,'lightwood',1)
            for i in range(6):h.box(x-.44+i*.17,.18,z+.18,.1,.55+(i%3)*.07,.08,'glass' if i%2 else 'white')
        else:pictogram(h,x,.85,z,'music' if '악기' in name or '음반' in name else 'art',.75)
    elif g=='C12':
        for xx in (-.4,0,.4):h.plant(x+xx,z,.25)
    elif g in ('C13','C21','C23'):
        h.box(x,.1,z,1,.66,.45,'wood',1)
        if '세탁' in name or '빨래' in name:
            for xx in (-.24,.24):disk_front(h,x+xx,.49,z+.25,.17,'white');disk_front(h,x+xx,.49,z+.3,.12,'glass')
        else:pictogram(h,x,.95,z+.28,'camera' if '사진' in name or '촬영' in name else 'tool',.5)

def kiosk(h,w,d,v,kind='bus',height=2.25):
    # Truly open sides, with clear central front passage and no full hidden wall.
    h.box(0,0,0,w,.12,d,'base')
    h.box(0,.12,-d/2,w,height,.08,'glass',2)
    for x in (-w/2+.08,w/2-.08):
        h.box(x,.12,-d/2+.08,.09,height,.09,'white')
        h.box(x,.12,d/2-.08,.09,height,.09,'white')
    if v:at_roof(h,0,0,w+.4,d+.4,height+.16,.5,'gable')
    else:h.box(0,height+.15,0,w+.4,.15,d+.4,'green',1)
    for x in (-w*.32,w*.32):h.box(x,.5,-d*.18,w*.22,.09,.38,'lightwood',1)
    sign(h,0,-d/2+.09,height-.65,kind,min(1.5,w*.6))
    h.entrance=(0,0,d/2+.14)

def garage(h,w,d,v,bays=3,kind='tool'):
    height=3.15+v*.5;span=w/bays
    h.box(0,0,0,w,.18,d,'base');h.box(0,.18,-d/2+.06,w,height,.15,'cream')
    for x in (-w/2+.08,w/2-.08):h.box(x,.18,0,.16,height,d,'cream')
    for i in range(bays+1):h.box(-w/2+i*span,.18,d/2-.07,.14,height,.14,'white')
    h.box(0,height-.15,d/2-.05,w,.45,.15,'cream')
    for i in range(bays):
        x=-w/2+(i+.5)*span
        # Shutter raised near ceiling, not a dark panel hiding the open bay.
        for yy in (.06,.18,.3):h.box(x,height+.05-yy,d/2+.03,span-.25,.07,.07,'roof',1)
        h.box(x,.19,0,.06,.02,d-.35,'ochre')
    if v:
        barrel(h,w+.3,d+.3,height+.18,.9,cap=True)
        # Connected reception wing, with an explicit pedestrian portal.
        x=w/2+.6;h.module(x,0,1.4,d*.75,2.2,roof='flat',roofcolor='roof');h.entrance=(x,.18,d*.375+.15)
    else:
        at_roof(h,0,0,w+.3,d+.3,height+.18,.8,'gable')
        x=-w/2+.5;h.box(x,.18,d/2-.04,1.06,2.7,.18,'cream');h.door(x,.18,d/2+.1,.65,1.6);h.entrance=(x,.18,d/2+.24)
    sign(h,0,d/2+.13,height-.17,kind,1.7)

def public_hall(h,w,d,v,kind='art',roof='barrel'):
    height=3.35+v*.45
    block(h,w,d,height,kind='none',windows=False)
    if roof=='barrel':barrel(h,w+.3,d+.3,height+.18,1.15+v*.35,cap=True)
    elif roof=='saw':
        for i in range(3):at_roof(h,-w/3+i*w/3,0,w/3+.1,d+.3,height+.18,.7+v*.15,'gable')
    elif roof=='dome':
        h.box(0,height+.18,0,w+.2,.14,d+.2,'roof',1);dome(h,0,height+.3,0,min(w,d)*.36,1.5,'white')
    else:at_roof(h,0,0,w+.3,d+.3,height+.18,.5,'hip' if v else 'flat')
    lobbyw=w*(.6 if v else .45);lobbyd=1.5 if v else .95
    block(h,lobbyw,lobbyd,2.1,x=(-w*.16 if v else 0),z=d/2+.3,kind='flat',wall='white',windows=False)
    x=-w*.16 if v else 0;front=d/2+.3+lobbyd/2
    for xx in (x-lobbyw*.3,x+lobbyw*.3):glazing(h,xx,.55,front+.04,lobbyw*.23,1.1)
    canopy(h,x,front+.3,lobbyw+.25,.7,2.05,pillars=False)
    h.entrance=(x,.18,front+.2)
    sign(h,x,front+.08,2.32,kind,1.8)
    # High side glazing above equipment/bleacher height.
    for z in np.linspace(-d*.3,d*.3,3):glazing(h,w/2+.04,2,float(z),d*.17,.65,math.pi/2)
    if v:vent(h,-w*.32,-d*.22,height+.2,True)

def museum(h,w,d,v,kind='art',rotunda=False):
    block(h,w,d,3.2+v*.3,kind='flat' if v else 'hip',windows=False)
    if rotunda:
        r=w*.23;z=d/2+.2
        h.cylinder(0,.16,z,r,2.65,'white',24);dome(h,0,2.81,z,r+.12,.75,'roof')
        h.door(0,.18,z+r+.035,.9,1.6);h.entrance=(0,.18,z+r+.16)
        sign(h,0,z+r+.08,1.95,kind,1.3)
    else:
        for xx in (-w*.3,-w*.1,w*.1,w*.3):h.box(xx,.15,d/2+.55,.15,2.8,.16,'white')
        h.box(0,2.95,d/2+.35,w*.78,.2,1.05,'cream')
        if v:at_roof(h,0,d/2+.3,w*.8,1.1,3.15,.55,'gable',angle=math.pi/2)
        h.entrance=(0,.18,d/2+1.05)
        sign(h,0,d/2+.1,2.2,kind,1.7)
    for xx in (-w*.34,w*.34):glazing(h,xx,.7,-d/2-.04,.8,1.15,math.pi)
    if v:block(h,w*.42,d*.62,1.0,x=-w*.23,z=-d*.12,y=3.65,kind='hip',windows=False,door=False)

def tower(h,w,d,v,kind='bank'):
    floors=3+v*2;height=floors*1.45
    block(h,w,d,2.3,kind='flat',wall='white',windows=False)
    tw=w*(.75 if v else .83);td=d*(.8 if v else .86);tx=-w*.09 if v else 0
    block(h,tw,td,height,x=tx,z=-.15,y=2.62,wall='glass',kind='flat',windows=False,door=False)
    for level in range(1,floors+1):
        yy=2.62+level*1.45
        h.box(tx,yy,-.15,tw+.06,.08,td+.06,'white')
    for x in np.linspace(tx-tw/2+.15,tx+tw/2-.15,5):h.box(float(x),2.62,td/2-.08,.055,height,.045,'white')
    canopy(h,0,d/2+.35,w*.6,.85,2.05,pillars=False);h.door(0,.18,d/2+.045,.95,1.7)
    h.entrance=(0,.18,d/2+.22);sign(h,-w*.28,d/2+.1,1.1,kind,1.1)
    if v:
        block(h,tw*.58,td*.65,1.2,x=tx-.3,z=-.2,y=height+2.85,kind='hip',door=False,windows=False)

def terminal(h,w,d,v,kind='bus',raised=False):
    yy=1.25 if raised else .18
    block(h,w,d,2.6+v*.35,y=yy,kind='none',windows=False)
    front=d/2+.03
    for x in np.linspace(-w*.37,w*.37,5):glazing(h,float(x),yy+.55,front,w*.115,1.35)
    h.door(0,yy,front+.05,.95,1.65)
    at_roof(h,0,0,w+.5,d+.5,yy+2.6+v*.35,.9 if v else .45,'gable' if v else 'hip')
    canopy(h,0,d/2+1.05,w+1,2,yy+2.2,pillars=True,color='green')
    if v:canopy(h,-w/2-.1,0,1.1,d+1,yy+2.2,pillars=True,color='green')
    sign(h,0,front+.09,yy+1.87,kind,1.8)
    if raised:
        # Integrated ground access; no claim of walkable elevated platform.
        for x in (-w*.4,w*.4):
            for z in (-d*.35,d*.35):h.box(x,0,z,.23,yy,.23,'base')
        steps(h,0,d/2+2.1,yy)
    else:h.entrance=(0,.18,d/2+2.2)

def control_tower(h,w,d,v):
    height=5+v*2
    block(h,w*.48,d*.5,height,kind='none',windows=False,door=True)
    h.box(0,height+.18,0,w*.9,.2,d*.95,'white')
    h.box(0,height+.38,0,w*.86,1.25,d*.9,'glass',2)
    for xx in (-w*.42,0,w*.42):h.box(xx,height+.38,d*.46,.06,1.25,.06,'white')
    at_roof(h,0,0,w+(.3 if v else 0),d+.1,height+1.63,.55,'hip')
    h.beam((0,height+1.8,0),(0,height+3,0),.035,'roof')
    sign(h,0,d*.25+.09,1.8,'tech',1.0)
    if v:block(h,w*.6,d*.7,1.9,x=w*.34,z=-d*.15,kind='flat',windows=False,door=False)

def parking(h,w,d,v,mechanical=False,bikes=False):
    if bikes:
        kiosk(h,w,d,v,'parking',2.45)
        for x in np.linspace(-w*.35,w*.35,5):
            for z in (-d*.17,d*.17):h.beam((float(x),.15,float(z)),(float(x),.6,float(z)),.028,'roof')
        return
    if mechanical:
        block(h,w*.55,d*.7,7+v*2,kind='flat',wall='white',windows=False)
        for yy in np.arange(.8,6+v*2,.8):h.box(0,float(yy),d*.35+.03,w*.48,.07,.055,'roof')
        sign(h,0,d*.35+.12,2,'parking',1.5)
        return
    floors=2+v;h.box(0,0,0,w,.2,d,'base')
    for floor in range(floors):
        y=.2+floor*1.55
        if floor:h.box(0,y,0,w,.16,d,'base')
        for x in np.linspace(-w*.45,w*.45,4):
            for z in (-d*.45,d*.45):h.box(float(x),y,z,.16,1.55,.16,'white')
        for z in (-d/2,d/2):h.box(0,y+.85,z,w,.16,.08,'roof')
    h.box(0,.2+floors*1.55,0,w+.15,.16,d+.15,'white')
    # A visible short ramp along the side, not a working exterior navmesh.
    x=w*.3
    h.face([(x-.5,.18,d/2+.2),(x+.5,.18,d/2+.2),(x+.5,1.78,-d/2+.3),(x-.5,1.78,-d/2+.3)],'stone',0,(0,1,0))
    sign(h,-w*.3,d/2+.1,1.1,'parking',1.2);h.entrance=(-w*.3,.18,d/2+.25)

def assign(row):
    g=row['groupId'];n=row['name']
    if g[0]=='C':
        if g in ('C03','C04','C05','C06'):return 'restaurant','cafe','food'
        if g=='C14':return 'office','office','bank'
        if g=='C15':return 'clinic','clinic','medical'
        if g=='C16':return 'care','clinic' if '동물병원' in n or '보호' in n else 'learning','medical' if '병원' in n else 'art'
        if g=='C17':return 'hotel','hall','hotel'
        if g=='C18':return 'mall','shop','cloth'
        if g=='C19':return 'market','shop','food'
        if g=='C20':return 'office-tower','office','bank'
        if g=='C24':return 'civic','office','medical' if '복지' in n else 'bank'
        kind={'C01':'fish' if '생선' in n or '해산물' in n else 'food','C02':'food','C07':'cloth','C08':'scissors' if '미용' in n or '이발' in n else 'flower','C09':'art','C10':'tech','C11':'music' if '악기' in n or '음반' in n else 'book','C12':'paw' if '동물' in n else 'flower','C13':'tool','C21':'camera','C22':'tool','C23':'tool'}.get(g,'art')
        return 'shop','workshop' if g in ('C13','C21') else 'shop',kind
    if g[0]=='L':
        if g=='L01':return 'library','library','book'
        if g in ('L02','L03','L04'):return 'museum','culture','art'
        if g=='L05':return 'gallery','culture','art'
        if g=='L06':return 'theatre','culture','music'
        if g=='L07':return 'cinema','culture','camera'
        if g=='L08':return 'studio','culture','camera'
        if g=='L09':return 'community','learning','art'
        if g=='L10':return 'workshop','workshop','tool'
        if g=='L11':return 'fitness','hall','sports'
        if g in ('L12','L13'):return 'sports','hall','sports'
        if g=='L14':return 'aquatic','hall','sports'
        if g=='L15':
            if '클럽하우스' in n:return 'lodge','hall','sports'
            if '보트하우스' in n:return 'garage','workshop','boat'
            if '실내마장' in n or '테니스' in n:return 'sports','hall','sports'
            if '관리동' in n or '운영동' in n:return 'office','hall','sports'
            return 'grandstand','hall','sports'
        if g=='L16':return 'leisure','hall','sports'
        if g=='L17':return 'visitor','learning','flower'
        if g=='L18':return 'greenhouse' if '온실' in n else 'nature-museum','learning','fish' if '수족관' in n else 'paw' if '동물' in n else 'flower'
        if g=='L19':return 'lodge','hall','flower'
        return 'convention' if '회의' in n or '컨벤션' in n or '전시장' in n else 'museum','culture','art'
    if any(t in n for t in ('관제','운영센터','통합운영')):return 'control','transport','tech'
    if g=='T01':return ('shelter','none','bus') if any(t in n for t in ('정류장','대기소')) else ('terminal','transport','bus')
    if g=='T02':return ('office','transport','bus') if any(t in n for t in ('휴게동','관리동','사무소','교육동')) else ('garage','workshop','bus')
    if g in ('T03','T04'):
        if '구조물' in n:return 'shelter','none','train'
        if '출입' in n or '입구동' in n:return 'entrance','transport','train'
        return 'station','transport','train'
    if g=='T05':return ('utility','transport','tech') if any(t in n for t in ('신호','변전','보관동','승무')) else ('rail-garage','workshop','train')
    if g=='T06':
        if '관리동' in n:return 'office','transport','parking'
        if '출입동' in n:return 'parking-entrance','none','parking'
        if '캠핑카' in n:return 'garage','workshop','parking'
        return 'parking','none','parking'
    if g=='T07':
        if '요금소' in n:return 'toll','none','bus'
        if '환기' in n:return 'vent-building','none','tech'
        if '차고' in n or '장비' in n:return 'garage','workshop','tool'
        return 'rest-stop' if '휴게' in n or '편의' in n else 'office','transport','food' if '휴게' in n else 'tech'
    if g=='T08':
        if any(t in n for t in ('주유','충전','교환')):return 'fuel','shop','tech'
        if '판매' in n or '렌터카' in n:return 'showroom','shop','bus'
        return 'garage','workshop','tool'
    if g=='T09':return 'mobility','shop' if '판매' in n or '대여' in n else 'workshop','tool'
    if g=='T10':return 'warehouse' if '수하물' in n else 'airport','transport','plane'
    if g=='T11':
        if '소방' in n:return 'garage','workshop','plane'
        if any(t in n for t in ('격납','중정비','엔진','장비','차고','소방')):return 'hangar','workshop','plane'
        if '기상' in n:return 'weather','transport','tech'
        return 'utility','transport','plane'
    if g=='T12':return 'ferry','transport','boat'
    if g=='T13':return ('warehouse','workshop','boat') if any(t in n for t in ('수리','정비','검사','검역')) else ('office','transport','boat')
    if g=='T14':return 'warehouse','workshop','bus'
    if g=='T15':return 'station' if any(t in n for t in ('레일바이크','모노레일','궤도열차')) else 'cable-station','transport','train'
    if '승강기' in n:return 'lift-entrance','none','tech'
    if any(t in n for t in ('환승','터미널')):return 'interchange','transport','train'
    return 'office','transport','bus'

def make(row,v):
    seed=int(hashlib.sha256(row['id'].encode()).hexdigest()[:10],16);k=int(row['id'].split('-')[1]);g=row['groupId'];name=row['name']
    w=4.3+(seed%17)*.08;d=3.2+((seed//17)%13)*.07
    archetype,interior,icon=assign(row);h=House()
    w*=1.12 if v else 1;d*=.93 if v else 1
    if archetype in ('shop','restaurant','clinic','care','mobility'):
        if archetype=='restaurant' and '드라이브' in name:w+=1
        height=2.45 if not v else 3.95
        block(h,w,d,height,kind='hip' if not v else 'flat',windows=False)
        storefront(h,w,d,2.45,v,icon)
        if v:
            for xx in (-w*.31,0,w*.3):glazing(h,xx,3.18,d/2+.045,w*.2,.62)
            block(h,w*.36,d*.55,.65,x=-w*.25,z=-d*.2,y=4.3,kind='gable',windows=False,door=False)
        for zz in (-d*.27,d*.22):glazing(h,w/2+.04,.65,float(zz),.65,.85,math.pi/2)
        if archetype in ('shop','restaurant','mobility'):goods(h,row,w,d)
        if archetype in ('clinic','care'):
            pictogram(h,w*.3,2.05,d/2+.18,'medical' if archetype=='clinic' else 'art',.55)
            canopy(h,0,d/2+.8,1.35,1.4,1.9,False)
            h.entrance=(0,.18,d/2+1.6)
        else:h.entrance=(0,.18,d/2+(.9 if v else .65))
        if archetype=='mobility':
            h.box(-w*.32,.15,d/2+.6,.9,.6,.4,'lightwood',1);pictogram(h,-w*.32,1.15,d/2+.83,'tool',.6)
    elif archetype=='office':
        block(h,w,d,2.8+v*1.5,kind='hip' if not v else 'flat',wall='white')
        canopy(h,0,d/2+.5,w*.6,1,2.1,False);sign(h,0,d/2+.1,1.85,icon)
        if v:vent(h,w*.3,-d*.2,4.7,True)
    elif archetype=='office-tower':
        w+=1.5;d+=1;tower(h,w,d,v,icon)
    elif archetype=='hotel':
        w+=1.2;d+=.8;tower(h,w,d,v,'hotel')
        canopy(h,0,d/2+.75,w*.7,1.5,2.15,True,'tile')
        h.entrance=(0,.18,d/2+1.65)
        if any(t in name for t in ('전통','산장','펜션','여관')):
            # Lower lodging types use broad roof and fewer floor bands.
            h=House();block(h,w,d,3+v*1.25,kind='korean' if '전통' in name else 'gable',rise=1.25)
            canopy(h,0,d/2+.5,w*.65,1,2,True);sign(h,0,d/2+.08,1.7,'hotel');h.entrance=(0,.18,d/2+1.2)
    elif archetype in ('mall','market'):
        w+=4.6;d+=3.2
        if archetype=='mall':
            block(h,w,d,3.8+v*1.4,kind='flat',windows=False,wall='white')
            h.box(0,.18,d/2+.07,w*.65,3.1,.08,'glass',2)
            for x in np.linspace(-w*.3,w*.3,5):h.box(float(x),.18,d/2+.13,.07,3.1,.07,'white')
            if v:block(h,w*.55,d*.7,1.1,x=-w*.18,z=-.2,y=5.6,kind='hip',door=False,windows=False)
            else:dome(h,0,4.1,0,1.3,.75,'glass')
        else:
            public_hall(h,w,d,v,'food','saw' if v else 'barrel')
            # Connected market frontage bays, not a set of detached shops.
            for x in np.linspace(-w*.37,w*.37,4):
                h.box(float(x),.15,d/2+.2,1.2,.65,.45,'lightwood',1)
            h.entrance=(0,.18,d/2+2)
        canopy(h,0,d/2+.55,w*.75,1.1,2.3,True);sign(h,0,d/2+.12,2.6,icon,2)
        if archetype=='mall':h.entrance=(0,.18,d/2+1.3)
    elif archetype in ('library','gallery','community','civic'):
        w+=2.0;d+=1.4
        if v:
            block(h,w,d,2.9,kind='flat',windows=False,wall='white')
            block(h,w*.55,d*.6,1.25,x=-w*.2,z=-d*.15,y=3.22,kind='hip',windows=False,door=False)
        else:block(h,w,d,3.1,kind='hip',windows=False,wall='white',rise=1)
        for x in (-w*.3,w*.3):glazing(h,x,.55,d/2+.05,w*.25,1.65)
        h.door(0,.18,d/2+.1,.9,1.65);canopy(h,0,d/2+.45,w*.55,1,2.15,False)
        sign(h,0,d/2+.13,2.42,icon);h.entrance=(0,.18,d/2+1.15)
        if archetype=='library':
            # Exterior return hatch and book-shaped identity sign.
            h.box(w*.33,.5,d/2+.18,.65,.75,.25,'door',1);h.box(w*.33,1.05,d/2+.32,.45,.065,.04,'white')
        elif archetype=='gallery':
            h.box(-w*.35,.18,d/2+.65,.6,.25,.6,'base');h.cylinder(-w*.35,.43,d/2+.65,.2,.65,'ochre',5,top=.05)
        elif archetype=='civic' and ('화장실' in name or '세탁' in name):
            h=House();block(h,w*.65,d*.72,2.25,kind='hip' if v else 'flat',windows=False)
            for x in (-w*.15,w*.15):h.door(x,.18,d*.36+.04,.68,1.5)
            h.entrance=(-w*.15,.18,d*.36+.2);vent(h,0,0,2.6)
    elif archetype in ('museum','nature-museum'):
        w+=3;d+=2;museum(h,w,d,v,icon,rotunda=bool(v and k%2))
        if g=='L03' and ('天' in name or '천문' in name or '천체' in name or '우주' in name):dome(h,0,3.6,0,min(w,d)*.32,1.45,'white')
        elif '항공' in name:pictogram(h,-w*.33,1.4,d/2+.14,'plane',.9)
        elif '철도' in name:pictogram(h,-w*.33,1.4,d/2+.14,'train',.9)
        elif '해양' in name or '어촌' in name:pictogram(h,-w*.33,1.4,d/2+.14,'boat',.9)
    elif archetype in ('theatre','cinema','studio','convention'):
        w+=3.5;d+=3.4
        public_hall(h,w,d,v,icon,'barrel' if v else 'saw')
        if archetype=='theatre':
            block(h,w*.65,d*.38,2.6,x=0,z=-d*.25,y=3.6+v*.45,kind='flat',door=False,windows=False,wall='brick')
        elif archetype=='cinema':
            h.box(-w*.34,1.2,d/2+.15,1.2,1.6,.08,'blue',2);pictogram(h,-w*.34,2,d/2+.23,'camera',.6)
        elif archetype=='studio':
            h.beam((-w*.32,4,-d*.2),(-w*.32,6.3,-d*.2),.035,'roof')
            for i in range(3):h.beam((-w*.32-.3,5+i*.3,-d*.2),(-w*.32+.3,5+i*.3,-d*.2),.025,'roof')
        else:
            h.box(0,4.2+v*.5,0,w*.55,.5,d*.6,'glass',2)
    elif archetype in ('workshop','fitness','leisure'):
        w+=1.8;d+=1.2
        if archetype=='workshop':garage(h,w,d,v,2,icon)
        else:
            public_hall(h,w,d,v,icon,'hip' if not v else 'saw')
            if archetype=='leisure':
                for x in (-w*.35,w*.35):h.cylinder(x,.15,d/2+.3,.22,1.1,'turquoise',12)
        if '도예' in name or '유리' in name:chimney(h,-w*.3,-d*.2,4)
    elif archetype in ('sports','aquatic'):
        w+=5.5;d+=5.0;public_hall(h,w,d,v,'sports','barrel' if not v else 'saw')
        if archetype=='aquatic':
            # Closed hall with a side band depicting the pool, not an outdoor blue floor.
            h.box(w/2+.05,.75,0,.08,1,d*.65,'turquoise',2)
            for z in np.linspace(-d*.3,d*.3,5):h.box(w/2+.1,.75,float(z),.04,1,.05,'white')
        if '암벽' in name or '볼더' in name:
            h.box(-w*.2,3.4,-.5,1.8,2.4,1.4,'earth')
            for i in range(5):h.box(-w*.5+.16*i,.7+i*.25,d/2+.1,.2,.1,.07,'ochre')
        if '스키' in name or '스노보드' in name:
            # Attached high training volume creates a visible sloping profile.
            at_roof(h,-w*.28,0,w*.4,d+.3,4.8,2,'gable',color='white',angle=math.pi/2)
    elif archetype=='grandstand':
        w+=5;d+=2
        block(h,w,d*.35,2.8,z=-d*.3,kind='flat',windows=False)
        for i in range(5):h.box(0,.2+i*.38,-d*.2+i*.42,w,.25,.46,'base')
        for i in range(5):
            for x in np.linspace(-w*.43,w*.43,10):h.box(float(x),.47+i*.38,-d*.2+i*.42,.35,.12,.3,'green',1)
        canopy(h,0,-d*.05,w+.5,d*.8,3.65+v*.7,True)
        if v:at_roof(h,0,0,w+.6,d,4.5,.7,'gable')
        h.module(-w*.4,0,1.3,d*.7,2.3,wall='white',roof='flat',roofcolor='roof')
        h.entrance=(-w*.4,.18,d*.35+.2)
        sign(h,0,d*.2+.07,2.3,'sports',1.6)
    elif archetype in ('visitor','lodge'):
        w+=1.3;d+=1.1;block(h,w,d,2.35+v*.6,wall='lightwood',kind='gable' if not v else 'hip',rise=1.3)
        h.porch(0,d/2+.45,w+.25,.9,.18,1.9,True)
        if v:pergola(h,-w*.3,d/2+.7,w*.4,1.3)
        sign(h,0,d/2+.1,1.7,'flower');h.entrance=(0,.18,d/2+1.2)
    elif archetype=='greenhouse':
        w+=3;d+=3
        block(h,w,d,2.6,wall='glass',kind='none',windows=False)
        barrel(h,w+.2,d+.2,2.78,2 if v else 1.3,color='glass',cap=True)
        for x in np.linspace(-w/2,w/2,7):h.box(float(x),.18,d/2+.05,.05,2.6,.05,'white')
        for z in np.linspace(-d/2,d/2,8):
            for i in range(12):
                a,b=math.pi*i/12,math.pi*(i+1)/12
                h.beam((w/2*math.cos(a),2.78+(2 if v else 1.3)*math.sin(a),float(z)),(w/2*math.cos(b),2.78+(2 if v else 1.3)*math.sin(b),float(z)),.025,'white')
        h.door(0,.18,d/2+.1,.9,1.6);h.entrance=(0,.18,d/2+.25)
        sign(h,0,d/2+.12,1.95,'flower',1.5)
    elif archetype=='shelter':
        kiosk(h,w*.8,d*.6,v,icon)
    elif archetype in ('garage','rail-garage','hangar'):
        w+=2.5 if archetype!='hangar' else 5.5;d+=3.2 if archetype!='hangar' else 5
        garage(h,w,d,v,2 if archetype=='hangar' else 3,icon)
        if archetype=='rail-garage':
            for x in (-w*.3,0,w*.3):
                for dx in (-.22,.22):h.box(x+dx,.2,0,.04,.035,d-.1,'roof')
    elif archetype in ('terminal','station','airport','interchange','ferry'):
        w+=4 if archetype!='airport' else 6;d+=1.6 if archetype!='airport' else 3
        elevated=archetype=='station' and any(t in name for t in ('고가','교상','선상'))
        terminal(h,w,d,v,icon,raised=elevated)
        if archetype=='station':
            # Clock or roof monitor is integrated with the main station.
            if v:
                block(h,1.15,1.15,1.35,x=-w*.3,z=.2,y=3.9,kind='hip',door=False,windows=False)
                disk_front(h,-w*.3,4.6,.83,.35);h.box(-w*.3,4.6,.88,.025,.24,.025,'roof')
            else:vent(h,0,-.4,3.5,True)
        elif archetype=='airport':
            h.box(w*.33,1.1,-d*.2,.3,2.5,d*.55,'glass',2)
            pictogram(h,w*.31,2.1,d/2+.17,'plane',1)
        elif archetype=='ferry':
            h.box(0,0,d/2+1.4,w*.75,.14,1.3,'lightwood',1);rails(h,0,d/2+2.05,w*.75,.15)
            for x in (-w*.37,w*.37):h.box(x,0,d/2+1.7,.16,1,.16,'wood',1)
        elif archetype=='interchange':
            canopy(h,w*.22,0,w*.32,d+2,3.5,True,'roof')
    elif archetype=='entrance':
        w*=.65;d*=.75
        block(h,w,d,2.8+v*.8,kind='flat' if v else 'hip',wall='glass',windows=False)
        h.door(0,.18,d/2+.05,.95,1.7);sign(h,0,d/2+.1,2,'train',1.3)
        if v:h.box(-w/2+.15,.2,0,.2,4.2,d,'white')
        h.entrance=(0,.18,d/2+.2)
    elif archetype=='control':
        control_tower(h,w,d,v)
    elif archetype=='parking':
        w+=2.2;d+=2;parking(h,w,d,v,mechanical='機械' in name or '기계' in name,bikes='자전거' in name or '오토바이' in name)
    elif archetype=='parking-entrance':
        w+=1;d+=.6;kiosk(h,w,d,v,'parking',2.65)
        # Ramp pavilion only; actual underground terrain cut/navigation is deferred.
        h.face([(-.85,.14,d/2),(.85,.14,d/2),(.85,.95,-d*.3),(-.85,.95,-d*.3)],'stone',0,(0,1,0))
    elif archetype=='toll':
        w+=2;d*=.65;kiosk(h,w,d,v,'bus',2.8)
        # One staffed booth under a connected canopy; clear vehicle lane beside it.
        h.box(-w*.3,.12,0,1.1,1.65,1,'white');glazing(h,-w*.3,.7,.55,.7,.7)
    elif archetype=='vent-building':
        block(h,w*.65,d*.7,4.8+v*1.8,kind='flat',windows=False)
        for yy in np.arange(.7,4.5+v*1.8,.3):h.box(0,float(yy),d*.35+.06,w*.5,.12,.12,'roof')
        h.entrance=(0,0,d*.35+.2)
        if v:h.box(w*.32,0,-d*.12,w*.3,2.3,d*.7,'base');vent(h,w*.32,-d*.12,2.3,True)
    elif archetype in ('utility','weather'):
        block(h,w,d,2.65+v*.5,kind='flat',windows=False)
        for x in (-w*.3,w*.3):vent(h,x,-d*.2,2.9+v*.5,True)
        sign(h,0,d/2+.1,1.75,icon,1.4)
        if archetype=='weather':dome(h,0,3.25+v*.5,0,.75,1,'white')
        if v:block(h,w*.4,d*.5,1.5,x=w*.4,z=-d*.2,kind='hip',door=False,windows=False)
    elif archetype=='rest-stop':
        w+=3;d+=1.5;block(h,w,d,2.5,kind='hip' if not v else 'gable',rise=.8)
        canopy(h,0,d/2+.7,w+1,1.4,2.1,True);sign(h,0,d/2+.1,1.7,'food');h.entrance=(0,.18,d/2+1.6)
    elif archetype=='fuel':
        block(h,w*.75,d,2.3,z=-.25,kind='flat',windows=False)
        for x in (-w*.22,w*.22):glazing(h,x,.6,d/2-.2,.75,1.0)
        # Forecourt roof connected to the shop wall, not disconnected buildings.
        canopy(h,0,d/2+.9,w+1.5,2.7,2.8+v*.5,True,color='green')
        for x in (-w*.32,w*.32):
            h.box(x,.1,d/2+.8,.35,.95,.3,'white');h.box(x,.66,d/2+.97,.25,.22,.03,'glass',2)
        sign(h,0,d/2-.13,1.6,'tech');h.entrance=(0,.18,d/2+2.4)
    elif archetype=='showroom':
        w+=2.5;d+=1.8;block(h,w,d,3+v*.9,wall='glass',kind='hip' if not v else 'flat',windows=False)
        for x in np.linspace(-w*.45,w*.45,6):h.box(float(x),.18,d/2+.06,.07,3+v*.9,.07,'white')
        canopy(h,0,d/2+.45,w*.7,1,2.4,False);sign(h,0,d/2+.1,2.3,'bus');h.entrance=(0,.18,d/2+1.2)
    elif archetype=='warehouse':
        w+=4;d+=3.8;block(h,w,d,3.45+v*.6,kind='none',windows=False,wall='white')
        if v:barrel(h,w+.3,d+.3,4.23,1.1,cap=True)
        else:
            for i in range(3):at_roof(h,-w/3+i*w/3,0,w/3+.15,d+.3,3.63,.5,'gable')
        for i,x in enumerate(np.linspace(-w*.32,w*.32,3)):
            h.box(float(x),.55,d/2+.08,1.4,1.8,.08,'roof',1);h.box(float(x),.45,d/2+.5,1.65,.18,.9,'base')
            for yy in np.linspace(.7,2.15,5):h.box(float(x),float(yy),d/2+.14,1.3,.035,.025,'white')
        for x in (-w*.38,w*.38):vent(h,x,-d*.15,3.8+v*.6,True)
        h.door(-w*.43,.18,d/2+.08,.65,1.6);h.entrance=(-w*.43,.18,d/2+.28)
    elif archetype=='cable-station':
        w+=1.7;d+=2.2;terminal(h,w,d,v,'train')
        h.box(0,3.5,0,w*.5,.9,d*.8,'white')
        barrel(h,w*.6,d*.85,4.4,.75,'roof',cap=True)
        for x in (-.35,.35):h.beam((x,3.6,-d/2-.25),(x,3.6,d/2+1.5),.035,'roof')
    elif archetype=='lift-entrance':
        w*=.5;d*=.55
        block(h,w,d,4.6+v*1.6,wall='glass',kind='flat',windows=False)
        for x in (-w/2,w/2):h.box(x,.15,d/2+.07,.08,4.6+v*1.6,.08,'white')
        h.door(0,.18,d/2+.1,.8,1.7);h.entrance=(0,.18,d/2+.25)
    else:raise ValueError('Unhandled archetype '+archetype)
    # Usage-specific attached equipment distinguishes otherwise reusable shells.
    if row['id']=='C22-09':
        # Rice milling retail: attached grain hopper and bag loading chute.
        h.cylinder(w/2+.2,.45,-d*.2,.5,1.8,'white',16,top=.4)
        h.cylinder(w/2+.2,2.25,-d*.2,.4,.45,'roof',16,top=.05)
        h.box(w/2+.1,.15,d*.1,.45,.65,.65,'lightwood',1)
        h.beam((w/2+.2,1.4,-d*.2),(w/2+.1,.8,d*.1),.09,'base')
    if row['id']=='L19-08':
        # Water sports clubhouse: attached equipment rack with stored paddles.
        x=w/2+.12
        for zz in (-d*.28,d*.28):h.box(x,.1,zz,.1,2.2,.1,'wood',1)
        for yy in (.65,1.25,1.85):h.box(x,yy,0,.38,.08,d*.65,'lightwood',1)
        for zz in (-d*.2,0,d*.2):
            h.beam((x+.2,.25,zz),(x+.2,1.95,zz),.025,'white')
            h.box(x+.2,1.6,zz,.05,.45,.16,'turquoise',1)
    if row['id']=='T06-10':
        # Motorcycle storage has broader wheel bays and lock cabinets.
        for xx in np.linspace(-w*.32,w*.32,4):
            h.box(float(xx),.13,0,.32,.05,d*.5,'stone')
            h.box(float(xx),.2,-d*.28,.45,.6,.25,'door',1)
    if row['id']=='T14-10':
        # Cold-storage plant, insulated ribs and condenser fans.
        h.box(w/2+.3,0,-d*.2,.7,1.5,d*.45,'white')
        for zz in np.linspace(-d*.35,-d*.05,3):
            h.mesh.add_prism_x(2,w/2+.67,w/2+.73,.85,float(zz),.23,12,P['roof'])
            h.mesh.add_prism_x(2,w/2+.74,w/2+.78,.85,float(zz),.16,12,P['base'])
        for xx in np.linspace(-w*.4,w*.4,9):h.box(float(xx),.2,-d/2-.04,.04,3.15,.045,'base')
    # Small attached roof/service detail also differentiates semantically close types.
    if interior!='none' and archetype not in ('control','greenhouse'):
        for i in range(k%3):
            h.box(-w*.34+i*.24,0,-d/2+.12,.16,.32+i*.035,.2,'base')
    h.finalize()
    return h,archetype,interior

def build_one(args):
    row,v,size,force=args
    folder=ROOT/row['groupId'];folder.mkdir(parents=True,exist_ok=True)
    tag='a' if v==0 else 'b';stem=f'ew3d-bld-cct-{row["id"].lower()}-{tag}-v1';file=folder/(stem+'.glb');sidecar=file.with_suffix('.asset.json')
    if not force and sidecar.exists() and file.exists():
        saved=json.loads(sidecar.read_text(encoding='utf-8'))
        if all((ROOT/saved[k]).exists() for k in ('preview','rearPreview')):return saved
    h,archetype,interior=make(row,v)
    entrance={key:round(float(value),5)for key,value in zip(('x','y','z'),h.entrance)};entrance['side']='+Z'
    variant='A · 기본형' if v==0 else 'B · 확장·구조변형'
    recommendation='non-blocking decorative open structure; no indoor portal' if interior=='none' else 'blocking box footprint; interior portal at authored ground entrance'
    meta={'assetId':stem,'koreanName':row['name'],'englishName':f'{row["id"]} {archetype} variant {tag}', 'category':'building',
      'colorTreatment':'opaque PBR and linear vertex colours; raised pale glazing and trim',
      'housing':{'sourceCandidateId':row['id'],'sourceGroupId':row['groupId'],'variantName':variant,'group':row['domain']+' · '+row['family'],
       'archetype':archetype,'entrance':entrance,'interiorType':interior,'collisionRecommendation':recommendation,
       'designStatus':'original procedural stylized exterior using shared building archetypes; not measured real-building reconstruction',
       'interiorEntry':'disabled for open/service structure' if interior=='none' else 'common single-floor template; not an exterior-matched multi-floor interior',
       'functionStatus':'visual exterior and metadata; retail/medical/performance/vehicle boarding operations are not implemented',
       'unitSystem':'EduWorld game units; raw numeric coordinates are preserved'}}
    extras,nbytes=export_glb(h.mesh,str(file),meta,MATERIALS)
    geometry=np.array([p for mat in sorted(h.mesh.tris) for t in h.mesh.tris[mat] for p in t[:3]],dtype='<f4').tobytes()
    result={'number':(int(row['ordinal'])-1)*2+v+1,'assetId':stem,'candidateId':row['id'],'groupId':row['groupId'],'domain':row['domain'],'family':row['family'],
      'name':row['name'],'koreanName':row['name'],'variant':tag.upper(),'variantName':variant,'archetype':archetype,'interiorType':interior,
      'assetUnit':row['assetUnit'],'visualFocus':row['visualFocus'],'sourceRefs':row['sourceRefs'],
      'glb':file.relative_to(ROOT).as_posix(),'preview':file.relative_to(ROOT).as_posix().replace('.glb','-preview.png'),
      'rearPreview':file.relative_to(ROOT).as_posix().replace('.glb','-rear.png'), 'dimensionsGameUnits':extras['nominalDimensionsGameUnits'],
      'dimensions':extras['nominalDimensionsGameUnits'],'entrance':entrance,'triangles':extras['triangleCount'],'bytes':nbytes,
      'geometrySHA256':hashlib.sha256(geometry).hexdigest(),'fileSHA256':hashlib.sha256(file.read_bytes()).hexdigest(),
      'collisionRecommendation':recommendation,'recommendedDisplayScale':1,'metersPerGameUnit':None,'upAxis':'+Y','frontAxis':'+Z','origin':'bottom-center',
      'license':'internal project asset; not assigned for public redistribution',
      'scope':'single completed building/component interpretation; not a multi-building district or airport set',
      'placementStatus':'ground display supported; rail/water/upper-level navigation and service gameplay require separate implementation'}
    sidecar.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    render(h,ROOT/result['preview'],size)
    render(h,ROOT/result['rearPreview'],size,yaw=2.5,pitch=.63)
    return result

VIEWER='''<script src="../../../../../vendor/three.min.js"></script><script src="../../../../../src/glb-loader.js"></script><script>
const models=MODELS;const dialog=document.querySelector('#viewer'),canvas=document.querySelector('#canvas');let renderer,scene,camera,model,frame=0,token=0,yaw=-.6,pitch=.45,radius=12;const target=new THREE.Vector3();
function dispose(){if(model){for(const m of model.meshes){m.geometry.dispose();m.material.dispose()}scene.remove(model.scene);model=null}}
function draw(){if(!dialog.open)return;renderer.setSize(canvas.clientWidth,canvas.clientHeight,false);camera.aspect=canvas.clientWidth/canvas.clientHeight;camera.updateProjectionMatrix();const r=radius*Math.max(1,1/camera.aspect);camera.position.set(target.x+r*Math.cos(pitch)*Math.sin(yaw),target.y+r*Math.sin(pitch),target.z+r*Math.cos(pitch)*Math.cos(yaw));camera.lookAt(target);renderer.render(scene,camera);frame=requestAnimationFrame(draw)}
async function show(id){const row=models.find(r=>r.assetId===id);if(!row)return;const t=++token;dialog.showModal();document.querySelector('#title').textContent=row.name+' · '+row.variant;document.querySelector('#hint').textContent='불러오는 중…';if(!renderer){renderer=new THREE.WebGLRenderer({canvas,antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.outputEncoding=THREE.sRGBEncoding;scene=new THREE.Scene();scene.background=new THREE.Color(0xf0ede4);scene.add(new THREE.HemisphereLight(0xffffff,0xb7b09b,1));const light=new THREE.DirectionalLight(0xffffff,.65);light.position.set(-5,9,7);scene.add(light);camera=new THREE.PerspectiveCamera(40,1,.05,300)}dispose();try{const result=EduGLBLoader.parse(Uint8Array.from(atob(row.embedded),c=>c.charCodeAt(0)).buffer);if(t!==token){for(const m of result.meshes){m.geometry.dispose();m.material.dispose()}return}model=result;scene.add(model.scene);const box=new THREE.Box3().setFromObject(model.scene);box.getCenter(target);radius=box.getSize(new THREE.Vector3()).length()*1.5;pitch=.45;yaw=-.6;document.querySelector('#hint').textContent='드래그로 회전 · 휠로 확대';cancelAnimationFrame(frame);draw()}catch(e){document.querySelector('#hint').textContent='표시 오류: '+e.message}}
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>show(b.dataset.view));document.querySelector('#close').onclick=()=>dialog.close();dialog.onclose=()=>{token++;cancelAnimationFrame(frame);dispose()};let pointer=null;canvas.onpointerdown=e=>{pointer=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};canvas.onpointermove=e=>{if(pointer){yaw-=(e.clientX-pointer[0])*.008;pitch=Math.max(.05,Math.min(1.3,pitch+(e.clientY-pointer[1])*.008));pointer=[e.clientX,e.clientY]}};canvas.onpointerup=canvas.onpointercancel=()=>pointer=null;canvas.onwheel=e=>{e.preventDefault();radius=Math.max(2,Math.min(100,radius*Math.exp(e.deltaY*.001)))};const requested=new URLSearchParams(location.search).get('model');if(requested)show(requested);
</script>'''

STYLE='''*{box-sizing:border-box}body{margin:0;background:#f0ede4;color:#344b54;font-family:Malgun Gothic,system-ui}header{padding:28px 5vw;background:#fffaf1}h1{font-size:27px}p{line-height:1.7}input,select,button{font:inherit;padding:10px;border:1px solid #b7c6bd;border-radius:7px;background:white}nav{display:flex;gap:9px;flex-wrap:wrap;align-items:center}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(285px,1fr));gap:18px;padding:24px 5vw}article{background:white;border-radius:12px;overflow:hidden}article img{display:block;width:100%}article section{padding:0 16px 15px}h2{font-size:18px}small{color:#658079}a{color:#287d83}.status{font-size:13px}.pages{text-align:center;padding:22px}dialog{border:0;border-radius:14px;width:min(950px,95vw);background:#f0ede4}dialog canvas{display:block;width:100%;height:65vh;touch-action:none}dialog::backdrop{background:#20343d99}.viewerbar{display:flex;justify-content:space-between;align-items:center}'''

def card(r,group_page=False):
    prefix='' if not group_page else '../'
    image=r['preview'] if not group_page else Path(r['preview']).name
    glb=r['glb'] if not group_page else Path(r['glb']).name
    back=r['rearPreview'] if not group_page else Path(r['rearPreview']).name
    view=f'<button data-view="{r["assetId"]}">3D 보기</button>' if group_page else f'<a href="{r["groupId"]}/gallery.html?model={r["assetId"]}">3D 보기</a>'
    d=r['dimensions'];status='공통 실내 연결 대상' if r['interiorType']!='none' else '열린·설비 구조물 · 실내 연결 제외'
    return f'<article><img loading="lazy" src="{image}" alt="{html.escape(r["name"])} {r["variant"]}"><section><small>{r["candidateId"]} · {r["family"]}</small><h2>{html.escape(r["name"])} · {r["variant"]}</h2><p>{r["variantName"]}</p><p class="status">{status}</p><small>{d["width"]:.2f} × {d["depth"]:.2f} × {d["height"]:.2f} 게임 단위 · {r["triangles"]:,} 삼각형</small><p>{view} · <a href="{glb}" download>GLB</a> · <a href="{back}">뒤·위</a> · <a href="{glb.replace(".glb",".asset.json")}">사양</a></p></section></article>'

def finish(rows,catalog):
    rows.sort(key=lambda r:r['number'])
    assert len(rows)==1300
    by_candidate=Counter(r['candidateId'] for r in rows)
    assert set(by_candidate)=={r['id']for r in catalog['types']}and set(by_candidate.values())=={2}
    assert len({r['geometrySHA256']for r in rows})==1300,'Geometry duplicates'
    counts=Counter(r['domain']for r in rows)
    manifest={'title':'상업·생활 / 문화·여가 / 교통 650유형 × 2','version':'1.0.0','count':1300,'candidateCount':650,
      'createdDate':'2026-10-26','completedDate':'2026-10-27','counts':dict(counts),'sourceCatalog':'../research/commercial-culture-transport-2026-10-26/catalog.json',
      'designMethod':'shared archetypes with per-candidate frontage, proportions and usage details; two structural variants per candidate; no palette-only pairs',
      'unitSystem':'EduWorld game units','metersPerGameUnit':None,'sources':catalog['sources'],'assets':rows}
    (ROOT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with (ROOT/'catalog.csv').open('w',encoding='utf-8-sig',newline='')as file:
        writer=csv.writer(file);writer.writerow(['후보 ID','대분류','중분류','유형','변형','원형','실내','가로','깊이','높이','삼각형','GLB','미리보기'])
        for r in rows:writer.writerow([r['candidateId'],r['domain'],r['family'],r['name'],r['variant'],r['archetype'],r['interiorType'],*[r['dimensions'][k]for k in ('width','depth','height')],r['triangles'],r['glb'],r['preview']])
    contact=[]
    for group in catalog['groups']:
        subset=[r for r in rows if r['groupId']==group['id']]
        for start in range(0,len(subset),12):
            part=subset[start:start+12];sheet=Image.new('RGB',(1440,math.ceil(len(part)/4)*295),'#f0ede4');draw=ImageDraw.Draw(sheet)
            for i,r in enumerate(part):
                x=i%4*360;y=i//4*295;sheet.paste(Image.open(ROOT/r['preview']).resize((300,250)),(x+30,y))
                draw.text((x+9,y+251),r['candidateId']+' '+r['variant']+' '+r['name'],font=font(14),fill='#344b54')
            path=f'{group["id"]}/overview-{start//12+1:02d}.jpg';sheet.save(ROOT/path,quality=92);contact.append({'groupId':group['id'],'path':path})
        embedded=[{'assetId':r['assetId'],'name':r['name'],'variant':r['variant'],'embedded':base64.b64encode((ROOT/r['glb']).read_bytes()).decode()}for r in subset]
        page=f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{group["family"]} · A/B</title><style>{STYLE}</style><header><h1>{group["id"]} {group["family"]}</h1><p>{len(subset)//2}유형 · {len(subset)}개 GLB · 두 구조 바리에이션</p><p><a href="../gallery.html">전체 1300개로 돌아가기</a> · <a href="overview-01.jpg">모아보기</a></p><p>실내는 기존 공통 방을 사용하며 서비스 업무·높이별 보행·차량 탑승은 별도 기능입니다.</p></header><main>'+''.join(card(r,True)for r in subset)+'</main><dialog id="viewer"><div class="viewerbar"><strong id="title"></strong><button id="close">닫기</button></div><p id="hint"></p><canvas id="canvas"></canvas></dialog>'+VIEWER.replace('MODELS',json.dumps(embedded,ensure_ascii=False))+'</html>'
        (ROOT/group['id']/'gallery.html').write_text(page,encoding='utf-8')
    (ROOT/'contact-sheets.json').write_text(json.dumps(contact,ensure_ascii=False,indent=2),encoding='utf-8')
    picks=['C01-01','C05-01','L02-01','L12-01','T11-04','T11-01']
    sheet=Image.new('RGB',(1440,900),'#f0ede4');draw=ImageDraw.Draw(sheet)
    for i,r in enumerate([r for candidate in picks for r in rows if r['candidateId']==candidate]):
        x=i%4*360;y=i//4*300
        sheet.paste(Image.open(ROOT/r['preview']).resize((300,250)),(x+30,y))
        draw.text((x+12,y+254),r['name']+' · '+r['variant'],font=font(16),fill='#344b54')
    sheet.save(ROOT/'overview.jpg',quality=94)
    # Paginated main gallery keeps the DOM and decoded image memory bounded.
    cards={r['assetId']:card(r)for r in rows}
    data=[{k:r[k]for k in ('assetId','candidateId','groupId','domain','family','name','variant','archetype','interiorType')}for r in rows]
    opts=''.join(f'<option value="{g["id"]}">{g["id"]} {g["family"]}</option>'for g in catalog['groups'])
    page=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>650유형 × 2 · 건물 1300개</title><style>{STYLE}</style><header><h1>상업·생활 · 문화·여가 · 교통 건물</h1><p>650개 세부 후보 × A/B 구조 변형 · 총 1300개 독립 GLB</p><p>상업·생활 536 · 문화·여가 432 · 교통 332. 공통 건물 원형에 유형별 비례·전면·용도 디테일을 조합했습니다. 색 변경만으로 만든 A/B 쌍은 없습니다.</p><p><a href="catalog.csv">전체 표 CSV</a> · <a href="manifest.json">전체 명세</a> · <a href="README.md">제작·기능 범위</a> · <a href="review-index.html">분류별 모아보기</a></p><p>3D 보기는 해당 분류의 모델만 내장한 페이지에서 열립니다. 큰 부지 전체 세트가 아닌 표에 지정된 건물·부속동·구조물 단위입니다. 열린 구조물에는 실내 출입이 연결되지 않습니다.</p><nav><input id="q" type="search" placeholder="이름·후보 ID·형태 검색" aria-label="검색"><select id="domain" aria-label="대분류"><option value="">모든 대분류</option><option>상업·생활</option><option>문화·여가</option><option>교통</option></select><select id="group" aria-label="중분류"><option value="">모든 중분류</option>{opts}</select><select id="variant" aria-label="변형"><option value="">A/B 모두</option><option>A</option><option>B</option></select><span id="count"></span></nav></header><main id="cards"></main><div class="pages"><button id="prev">이전</button> <span id="page"></span> <button id="next">다음</button></div><script>const rows=ROWS,cards=CARDS;let current=0;const size=60,$=s=>document.querySelector(s);function selection(){{const q=$('#q').value.toLowerCase();return rows.filter(r=>(!$('#domain').value||r.domain===$('#domain').value)&&(!$('#group').value||r.groupId===$('#group').value)&&(!$('#variant').value||r.variant===$('#variant').value)&&(!q||[r.name,r.candidateId,r.family,r.archetype].join(' ').toLowerCase().includes(q)))}}function draw(){{const filtered=selection(),pages=Math.max(1,Math.ceil(filtered.length/size));current=Math.min(current,pages-1);$('#cards').innerHTML=filtered.slice(current*size,(current+1)*size).map(r=>cards[r.assetId]).join('');$('#count').textContent=filtered.length+' / 1300개';$('#page').textContent=(current+1)+' / '+pages;$('#prev').disabled=current===0;$('#next').disabled=current+1===pages}}for(const id of ['q','domain','group','variant'])$('#'+id).addEventListener(id==='q'?'input':'change',()=>{{current=0;draw()}});$('#prev').onclick=()=>{{current--;draw()}};$('#next').onclick=()=>{{current++;draw()}};draw();</script></html>'''
    (ROOT/'gallery.html').write_text(page.replace('ROWS',json.dumps(data,ensure_ascii=False)).replace('CARDS',json.dumps(cards,ensure_ascii=False)),encoding='utf-8')
    overview=f'<!doctype html><html lang="ko"><meta charset="utf-8"><title>60개 분류 모아보기</title><style>{STYLE}main{{display:block}}img{{max-width:100%}}</style><header><h1>60개 분류 · A/B 모아보기</h1><a href="gallery.html">전체 검색 갤러리</a></header><main>'
    for group in catalog['groups']:
        overview+=f'<h2>{group["id"]} {group["family"]}</h2><p><a href="{group["id"]}/gallery.html">이 분류 3D 보기</a></p>'
        for item in contact:
            if item['groupId']==group['id']:overview+=f'<img loading="lazy" src="{item["path"]}" alt="{group["family"]} 모아보기">'
    (ROOT/'review-index.html').write_text(overview+'</main></html>',encoding='utf-8')
    print(json.dumps({'complete':1300,'counts':dict(counts),'totalBytes':sum(r['bytes']for r in rows),'openStructures':sum(r['interiorType']=='none'for r in rows)},ensure_ascii=False),flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workers',type=int,default=4);parser.add_argument('--size',type=int,default=360);parser.add_argument('--only',default='');parser.add_argument('--force',action='store_true');args=parser.parse_args()
    catalog=json.loads(INPUT.read_text(encoding='utf-8'));assert len(catalog['types'])==650
    selected=[{**row,'ordinal':i+1}for i,row in enumerate(catalog['types'])if not args.only or row['groupId']in args.only.split(',')]
    jobs=[(row,v,args.size,args.force)for row in selected for v in range(2)];rows=[]
    with ProcessPoolExecutor(max_workers=args.workers)as pool:
        for r in pool.map(build_one,jobs,chunksize=1):
            rows.append(r)
            if len(rows)%20==0 or len(rows)==len(jobs):print(f'{len(rows)}/{len(jobs)} {r["candidateId"]} {r["name"]} {r["variant"]}',flush=True)
    if not args.only:finish(rows,catalog)

if __name__=='__main__':main()
