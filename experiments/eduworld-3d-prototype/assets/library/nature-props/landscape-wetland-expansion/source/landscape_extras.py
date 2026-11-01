"""78 additional, original bamboo/palm/willow/shrub/hedge/rock/deadwood assets."""
import math
import numpy as np
from world_common import Asset,vec,norm,TAU
from plant_geometry import blob,lance,tint
from build_flowers import leaf,blossom,basis

GREEN='9EBB93';BARK='B39B80';PALE='DAC69F';STONE='B9BDB7'

def bamboo(m,i,rng):
    heights=[4.8,4.1,3.8,4.5,3.4,1.4];h=heights[i];n=[5,6,5,4,8,7][i]
    color=['A4BE8A','7F9386','D4C18C','9EB88C','AAC295','9EBB93'][i]
    for j in range(n):
        a=j*2.39996;r=.45*math.sqrt((j+.5)/n);base=vec((math.cos(a)*r,0,math.sin(a)*r));height=h*(.8+.22*rng.random());tilt=vec((math.cos(a)*h*(.05 if i!=4 else .13),height,math.sin(a)*h*.06))
        tip=base+tilt;m.cyl(base,tip,h*(.016 if i!=4 else .009),color,0,8,r1=h*.007)
        for k in range(1,9):
            t=k/9;p=base+tilt*t;m.cyl(p-vec((0,h*.003,0)),p+vec((0,h*.003,0)),h*.018,tint(color,1.1),0,8)
            if t<.35:continue
            for sign in(-1,1):
                b=a+sign*.9;q=p+vec((math.cos(b)*h*.20,h*.065,math.sin(b)*h*.20));m.cyl(p,q,h*.004,color,0,5,r1=h*.002)
                for f in(.3,.55,.8,1):
                    start=p+(q-p)*f
                    leaf(m,start,(math.cos(b+sign*.6),.2,math.sin(b+sign*.6)),h*(.13 if i!=5 else .28),'lance',GREEN)
    m.anchor('grove-center',(0,0,0),kind='planting-point')

def palm(m,i,rng):
    h=[5.5,4.7,6.2,3.8,5.9,2.3][i];fan=i in(2,3,5);stems=3 if i==5 else 1
    for k in range(stems):
        base=vec(((k-(stems-1)/2)*.4,0,0));lean=h*(.12 if i==0 else .025)
        points=[base+vec((lean*t*t,h*t,math.sin(t*2)*lean*.25)) for t in np.linspace(0,1,10)]
        for j in range(9):
            r=h*(.045 if i==1 else .025 if i!=5 else .04)*(1-.30*j/9);m.cyl(points[j],points[j+1],r,'BBA78A',0,10,r1=r*.97)
            m.cyl(points[j]-(points[j+1]-points[j])*.02,points[j]+(points[j+1]-points[j])*.08,r*1.06,'A79982',0,10)
        crown=points[-1]
        if i==4:m.cyl(points[-3],crown+vec((0,h*.03,0)),h*.032,'A6BE9B',0,10,r1=h*.024)
        for j in range(10 if not fan else 9):
            a=j*TAU/(10 if not fan else 9);rad=vec((math.cos(a),0,math.sin(a)));length=h*(.34 if not fan else .27)
            axis=[crown+rad*length*t+vec((0,length*(.45*t-.75*t*t),0)) for t in np.linspace(0,1,8)]
            m.line(axis,h*.005,GREEN,0,sides=5)
            if fan:
                hub=axis[3]
                for f in range(11):
                    b=a+(f-5)*.20;direction=vec((math.cos(b),.10-.08*abs(f-5),math.sin(b)));end=hub+direction*length*.8
                    lance(m,hub,end,length*.09,GREEN,length*.012)
            else:
                side=vec((-math.sin(a),0,math.cos(a)))
                for kk in range(1,8):
                    p=axis[kk];width=length*.25*math.sin(math.pi*kk/9)
                    for sign in(-1,1):lance(m,p,p+side*width*sign+rad*length*.12-vec((0,length*.09,0)),length*.035,tint(GREEN,1+.03*(kk%2)),length*.007)
        if i==0:
            for j in range(4):m.ell(crown+vec((math.cos(j*2.4)*.19,-.25,math.sin(j*2.4)*.19)),(.15,.19,.14),'B9B48F',1,rings=4,sides=7)
        if i==3:
            for j in range(12):
                a=j*2.4;q=points[5]+vec((math.cos(a)*h*.035,0,math.sin(a)*h*.035));lance(m,q,q+vec((0,-h*.13,0)),h*.012,'A9957D',h*.007)

def willow(m,i,rng):
    h=[5.8,6.0,4.6,2.8,3.6,2.4][i];r=h*[.38,.37,.32,.30,.31,.38][i];bark='B6A084';fol='A9BE98'
    trunk=[vec((math.sin(t*4+i)*h*.045*t,h*t,math.cos(t*3)*h*.025*t)) for t in np.linspace(0,.66,7)]
    for j in range(6):m.cyl(trunk[j],trunk[j+1],h*(.038-j*.003),bark,0,8,r1=h*(.035-j*.003))
    for j in range(8 if i==4 else 10):
        a=j*2.39996;start=trunk[3+j%3];end=vec((math.cos(a)*r,h*(.63+.18*rng.random()),math.sin(a)*r));mid=(start+end)/2+vec((0,h*.12,0))
        m.line([start,mid,end],h*.012,bark,0,sides=6)
        for k in range(5):
            origin=mid+(end-mid)*(k+.4)/5
            long=h*(.30 if i==0 else .12 if i==1 else .19 if i==2 else .10)
            points=[origin+vec((math.sin(t*5+j)*h*(.06 if i==2 else .018),-long*t,math.cos(t*4)*h*.016*t)) for t in np.linspace(0,1,6)]
            if i in(1,5):points=[origin+vec((math.cos(a)*h*.15*t,h*.06*math.sin(t*3),math.sin(a)*h*.15*t)) for t in np.linspace(0,1,6)]
            m.line(points,h*.0028,tint(fol,.93),0,sides=4)
            for f in range(1,6):
                p=points[f];cc='D3D7C0' if i==3 and f%3==0 else fol
                for sign in(-1,1):leaf(m,p,(math.cos(a+.7*sign)*.6,-.65,math.sin(a+.7*sign)*.6),h*(.08 if i!=3 else .06),'lance',cc)
                if i==4 and f in(2,4):m.ell(p,(h*.014,h*.026,h*.014),'E2DBBB',1,rings=3,sides=6)

def shrub(m,i,rng):
    h=[.95,1.15,1.3,1.35,1.1,.75][i];r=h*.65
    for j in range(7):
        a=j*2.4;base=vec((math.cos(a)*r*.13,0,math.sin(a)*r*.13));tip=vec((math.cos(a)*r,h*(.55+.25*rng.random()),math.sin(a)*r));m.cyl(base,tip,h*.025,BARK,0,6,r1=h*.006)
        if i in(0,4):
            center=tip-vec((0,h*.13,0));rr=(h*.32,h*.32,h*.30) if i==0 else (h*.24,h*.42,h*.24)
            blob(m,center,rr,'A3BA91',j+11)
        for k in range(4):
            p=base+(tip-base)*(k+1)/5
            for sign in(-1,1):leaf(m,p,(math.cos(a+sign),.45,math.sin(a+sign)),h*.22,'pinnate' if i==3 else 'lance' if i==4 else 'oval',GREEN)
        if i in(1,2,5):
            if i in(1,5):blob(m,tip-vec((0,h*.13,0)),(h*.32,h*.22,h*.30),GREEN,21+j)
            for k in range(7 if i==1 else 3):
                b=k*2.4;p=tip+vec((math.cos(b)*h*.08,.04,math.sin(b)*h*.08));m.cyl(tip,p,h*.004,GREEN,0,4)
                blossom(m,p,h*(.052 if i==1 else .05),'flat' if i!=5 else 'funnel','C6BED8' if i==1 else 'E5D18A' if i==2 else 'DCBBD0',petals=4 if i==1 else 5)

def hedge(m,i,rng):
    h=[.6,1.35,.9,.9,.9,2.2][i];paths=[]
    if i<2:paths=[[(x,h/2,0) for x in np.linspace(-1.4,1.4,9)]]
    elif i==2:paths=[[(x,h/2,0) for x in np.linspace(-1.2,0,5)]+[(0,h/2,z) for z in np.linspace(.3,1.2,4)]]
    elif i==3:paths=[[(x,h/2,0) for x in np.linspace(-1.2,1.2,9)],[(0,h/2,z) for z in np.linspace(.3,1.2,4)]]
    elif i==4:paths=[[(math.sin(a)*1.7,h/2,(1-math.cos(a))*1.7) for a in np.linspace(-.9,.9,10)]]
    else:paths=[[(math.cos(a)*1.1,1.25+math.sin(a)*1.1,0) for a in np.linspace(0,math.pi,13)],[(sign*1.1,y,0) for y in np.linspace(.34,1.25,5) for sign in(-1,1)]]
    for path in paths:
        for j,p in enumerate(path):
            size=(.34,.34,.34) if i==5 else (.36,h*.52,.34)
            blob(m,p,size,'9FB791',j*3+i)
            if i!=5:m.cyl((p[0],0,p[2]),p,.035,BARK,0,5)
        for end,name in((path[0],'start'),(path[-1],'end')):
            if i!=5:m.anchor(f'snap-{len(m.anchors)}-{name}',(end[0],0,end[2]),kind='hedge-join')
    if i==5:
        for sign in(-1,1):m.cyl((sign*1.1,0,0),(sign*1.1,1.5,0),.08,BARK,0,7)
        m.anchor('walk-through',(0,0,0),kind='opening-center')

def rock(m,p,size,color,seed,faceted=True):
    rng=np.random.default_rng(seed);p=vec(p);rx,ry,rz=size;n=9 if faceted else 12;rings=[]
    for k,(y,scale) in enumerate(((0,.7),(.2,1),(.65,.9),(1,.35))):
        rings.append([p+vec((rx*scale*math.cos(TAU*j/n)*(1+rng.uniform(-.13,.13)),ry*y,rz*scale*math.sin(TAU*j/n)*(1+rng.uniform(-.13,.13)))) for j in range(n)])
    center=p+vec((0,ry*.5,0));m.face(rings[0],color,0,center=center);m.face(rings[-1],tint(color,1.05),0,center=center)
    for k in range(3):
        for j in range(n):
            cc=tint(color,.95+.08*((j+k)%3)/2);m.face([rings[k][j],rings[k][(j+1)%n],rings[k+1][(j+1)%n],rings[k+1][j]],cc,0,center=center)

def rocks(m,i,cluster,rng):
    colors=['B9BDB7','A6ACA9','D3C1A0','D2D1BD','ABB5B8','ADB3AF','BCC6C0','C8C4B5','ABB8A1','BBB6AD','C7BEAA','C9BDA8'];color=colors[i]
    count=[3,7,6,6,7,10,8,5,4,7,6,5][i] if cluster else (6 if i==5 else 3 if i in(2,4,10) else 2 if i==9 else 1)
    for j in range(count):
        a=j*2.4
        if cluster:
            p=(math.cos(a)*(.9 if i!=1 else .35)+j*.18*(i==1),0,math.sin(a)*(.65 if i!=1 else .25))
            size=(.45+.3*rng.random(),.35+.5*rng.random(),.4+.2*rng.random())
            if i==4:size=(.32,1.0+.7*rng.random(),.30)
            if i in(10,11):size=(.55,.2,.43)
        else:
            p=(j*.26 if i==5 else j*.08, j*.16 if i in(2,4,10) else 0,0)
            size=(.75,.85,.62)
            if i in(2,4,10):size=(.9-j*.09,.23,.65)
            if i==5:size=(.22,.85+.5*rng.random(),.23);p=(math.cos(a)*.38,0,math.sin(a)*.38)
            if i==9:size=(.45,.85,.58);p=((-1 if j==0 else 1)*.36,0,0)
            if i==6:size=(.75,.45,.6)
        rock(m,p,size,color,i*311+j,faceted=i not in(0,6))
        if i==8:
            q=vec(p)+vec((0,size[1]*.84,0));blob(m,q,(size[0]*.45,size[1]*.10,size[2]*.45),'ADBF98',j+8)
        if i==7:
            q=vec(p)+vec((0,size[1]*.65,size[2]*.78));m.line([q+vec((-.35,-.2,0)),q,q+vec((.28,.15,-.1))],.025,'E0D9C6',1,sides=5)

def log_segment(m,a,b,r,color=BARK,hollow=False,cut=True,seed=0,jagged=False):
    a,b=vec(a),vec(b);d,u,v=basis(b-a);n=12;outer=[];inner=[]
    for k,p in enumerate((a,b)):
        row=[];inside=[]
        for j in range(n):
            theta=TAU*j/n;factor=1+.09*math.sin(j*2.1+seed);axis=d*(r*.18*math.sin(j*2.7) if jagged and k==1 else 0);rr=u*math.cos(theta)+v*math.sin(theta)
            row.append(p+axis+rr*r*factor*(1-.12*k));inside.append(p+axis+rr*r*.60*(1-.12*k))
        outer.append(row);inner.append(inside)
    center=(a+b)/2
    for j in range(n):
        k=(j+1)%n;m.face([outer[0][j],outer[1][j],outer[1][k],outer[0][k]],tint(color,.94+.10*(j%3)/2),0,center=center)
        if hollow:m.face([inner[0][j],inner[1][j],inner[1][k],inner[0][k]],'A7967C',0)
        for e in(0,1):
            if hollow:m.face([outer[e][j],outer[e][k],inner[e][k],inner[e][j]],PALE,1,center=center)
            else:m.face([(a,b)[e],outer[e][j],outer[e][k]],PALE if cut else color,1 if cut else 0,center=center)
    if not hollow and cut:
        for e,p in enumerate((a,b)):
            normal=d*(1 if e else -1)
            for radius in(.28,.52,.75):
                points=[p+normal*r*.012+(u*math.cos(t)+v*math.sin(t))*r*radius*(1-.12*e) for t in np.linspace(0,TAU,19)]
                m.line(points,r*.013,'BAA67F',1,sides=4)
    for j in range(7):
        theta=TAU*j/7;offset=(u*math.cos(theta)+v*math.sin(theta))*r*1.015
        m.line([a+offset*.97,(a+b)/2+offset,b+offset*.86],r*.025,tint(color,.90),0,sides=4)

def deadwood(m,i,fallen,rng):
    if not fallen:
        h=[.45,.85,.65,.7,.6,.55,.8,.65,.45,.55,.85,.25][i];r=.4 if i not in(1,6,10) else .27
        base=vec((0,0,0));top=vec((.12 if i in(5,10) else 0,h,.06 if i==5 else 0))
        log_segment(m,base,top,r,hollow=i==3,cut=i not in(6,10),seed=i,jagged=i in(6,10))
        for j in range(7 if i==4 else 4):
            a=j*TAU/(7 if i==4 else 4);q=vec((math.cos(a)*r*1.75,.015,math.sin(a)*r*1.75));m.cyl((0,h*.25,0),q,r*.20,BARK,0,6,r1=r*.045)
        if i==2:log_segment(m,(.12,.18,.05),(.5,.66,.08),.22,seed=i+11)
        if i==7:log_segment(m,(0,.3,0),(.6,.55,.18),.12,seed=i+11)
        if i==8:
            for j in range(3):
                p=vec((-.1,.4,0));q=p+vec((math.cos(j*2.4)*.24,.38,math.sin(j*2.4)*.24));m.cyl(p,q,.012,GREEN,0,5);leaf(m,q,(.2,.7,.4),.2,'oval',GREEN)
        if i==9:blob(m,(.1,.52,.1),(.22,.08,.2),'AFC298',17)
    else:
        r=.22 if i!=10 else .13;length=[2.2,2.6,2.5,2.4,1.3,3.,2.8,2.6,2.2,2.5,2.9,2.3][i]
        a=vec((-length/2,r,0));b=vec((length/2,r,.12 if i in(1,10) else 0))
        if i==1:
            mid=vec((0,r,.3));log_segment(m,a,mid,r,seed=i);log_segment(m,mid,b,r*.9,seed=i+12)
        else:log_segment(m,a,b,r,'C6B493' if i==7 else BARK,hollow=i==3,seed=i,jagged=i in(4,5,9))
        if i in(2,5,9):log_segment(m,(.2,r,0),(.5,r+.8,.5),r*.45,seed=i+12)
        if i in(2,9):log_segment(m,(.4,r,0),(.85,r+.45,-.45),r*.35,seed=i+20)
        if i==6:
            for j in range(7):
                theta=j*TAU/7;root=a+vec((-.3,.2*math.cos(theta),.4*math.sin(theta)));m.cyl(a,root,.07,BARK,0,6,r1=.015)
        if i==8:
            for j in range(5):blob(m,(-.8+j*.35,r*1.88,.03),(.19,.055,.11),'AFC098',j+10)
        if i==11:log_segment(m,(-.2,.2,.1),(.8,.18,.5),.17,seed=i+12)
    m.anchor('interaction',(0,.3,.5),kind='optional-inspect-trigger')

def build_extra(s,v):
    m=Asset(0);i=s['designIndex'];rng=np.random.default_rng(s['seed']);kind=s['form']
    if kind=='bamboo':bamboo(m,i,rng)
    elif kind=='palm':palm(m,i,rng)
    elif kind=='willow':willow(m,i,rng)
    elif kind=='shrub':shrub(m,i,rng)
    elif kind=='hedge':hedge(m,i,rng)
    elif kind in('rock','rock-cluster'):rocks(m,i,kind=='rock-cluster',rng)
    else:deadwood(m,i,kind=='fallen-log',rng)
    m.anchor('placement',(0,0,0),kind='placement-reference')
    return m,(12,12,9)
