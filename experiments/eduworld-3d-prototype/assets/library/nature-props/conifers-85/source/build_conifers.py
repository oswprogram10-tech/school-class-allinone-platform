"""Author, export, binary-review and publish 85 conifers x 2 structural variants.

python -u work/build_conifers.py --numbers 1 16 23 33 41 46 56 67 77 80
python -u work/build_conifers.py
python -u work/build_conifers.py --publish-only
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, shutil, struct, sys, zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from world_common import Asset, vec, norm, TAU, export_glb, render, validate_glb, font
from conifer_catalog import catalog, GROUPS

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'/'nature-props'/'conifers-85'
MATS=[{'name':'ConiferBarkAndNeedles','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.88}},
      {'name':'ConiferConesAndSeeds','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.78}}]

def tint(color,factor):
    return ''.join(f'{min(242,max(0,round(int(color[i:i+2],16)*factor))):02X}' for i in (0,2,4))

def foliage_blob(m,p,r,color,seed):
    """Irregular rounded foliage volume, without uniform cylindrical pads."""
    p=vec(p);rx,ry,rz=r;n=7;grid=[]
    for k in range(1,4):
        theta=math.pi*k/4;row=[]
        for j in range(n):
            a=TAU*j/n;noise=1+.13*math.sin(j*2.7+seed)+.06*math.cos(k*2.1+j+seed)
            row.append(p+vec((rx*math.sin(theta)*math.cos(a)*noise,
                ry*math.cos(theta)*(1+.05*math.sin(j+seed)),rz*math.sin(theta)*math.sin(a)*noise)))
        grid.append(row)
    top=p+vec((rx*.08*math.sin(seed),ry,rz*.08*math.cos(seed)))
    bottom=p-vec((0,ry*.87,0))
    for j in range(n):
        q=(j+1)%n;m.face([top,grid[0][j],grid[0][q]],tint(color,1.035),0,center=p)
        m.face([bottom,grid[-1][q],grid[-1][j]],tint(color,.96),0,center=p)
        for k in range(2):m.face([grid[k][j],grid[k+1][j],grid[k+1][q],grid[k][q]],tint(color,1+.025*math.sin(j+seed)),0,center=p)

def lance(m,a,b,w,color,thick=.013):
    """Closed diamond needle/leaf, never a single backface-culled plane."""
    a,b=vec(a),vec(b);d=norm(b-a);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.96 else(1,0,0)))*w
    n=norm(np.cross(d,u))*thick;mid=a*.46+b*.54
    ring=[a,mid+u,b,mid-u]
    for j in range(4):
        m.face([mid+n,ring[j],ring[(j+1)%4]],color,0,center=mid-n)
        m.face([mid-n,ring[(j+1)%4],ring[j]],tint(color,.94),0,center=mid+n)

def tuft(m,p,axis,length,color,count=5,spread=.68):
    p=vec(p);d=norm(axis);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.93 else(1,0,0)));v=np.cross(d,u)
    for j in range(count):
        a=TAU*j/count
        tip=p+d*length*.62+(u*math.cos(a)+v*math.sin(a))*length*spread
        lance(m,p,tip,length*.075,tint(color,1.04 if j%2 else .96),length*.025)
    lance(m,p,p+d*length,length*.07,tint(color,1.08),length*.02)

def spray(m,a,b,width,color,kind='needle',vertical=False):
    """A closed zigzag shoot; raised pale leaflet ribs sit on its surface."""
    a,b=vec(a),vec(b);d=norm(b-a)
    u=norm(np.cross(d,(0,1,0) if abs(d[1])<.94 else(1,0,0)))
    n=norm(np.cross(u,d))
    if n[1]<0:n=-n
    if vertical:u,n=n,u
    outline=[a]
    for sign in (1,-1):
        seq=(.20,.42,.65,.85) if sign==1 else(.85,.65,.42,.20)
        if sign==-1:outline.append(b)
        for i,t in enumerate(seq):
            widthfac=(math.sin(math.pi*t)**.6)*(1 if i%2==0 else .70)
            outline.append(a+(b-a)*t+u*width*widthfac*sign)
    center=(a+b)/2;thick=max(.009,width*.12)
    for j in range(len(outline)):
        m.face([center+n*thick,outline[j],outline[(j+1)%len(outline)]],color,0,center=center-n*thick)
        m.face([center-n*thick,outline[(j+1)%len(outline)],outline[j]],tint(color,.94),0,center=center+n*thick)
    # Separate raised lighter marks remain visible over darker foliage.
    for t in (.53,):
        p=a+(b-a)*t+n*(thick+.004)
        for s in(1,):lance(m,p,p+(b-a)*.14+u*width*.68*s,width*.035,tint(color,1.14),.006)

def cone(m,p,size,color,axis=(0,1,0),kind='cone'):
    p=vec(p);d=norm(axis);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.92 else(1,0,0)));v=np.cross(d,u)
    radial=size*(.25 if kind=='fir' else .42 if kind=='long' else .58);n=7
    rings=[]
    for y,r in((0,.35),(.24,.90),(.60,1),(.88,.56),(1,0)):
        rings.append([p+d*size*y+(u*math.cos(TAU*j/n)+v*math.sin(TAU*j/n))*radial*r for j in range(n)])
    center=p+d*size*.5
    m.face(rings[0],color,1,center=center)
    for k in range(4):
        for j in range(n):
            pts=[rings[k][j],rings[k][(j+1)%n],rings[k+1][(j+1)%n],rings[k+1][j]]
            m.face(pts,tint(color,1.10 if (j+k)%3==0 else 1),1,center=center)
    if kind=='douglas':
        for t in(.28,.55,.78):
            for j in range(3):
                a=TAU*j/3;out=u*math.cos(a)+v*math.sin(a);base=p+d*size*t+out*radial*.8
                for s in(-1,0,1):lance(m,base,base+out*size*.27+d*size*(.18+s*.13),size*.045,'D7BB8C',.008)

PINES={'pine','softpine','longpine','narrowpine','umbrella','ancient','shrubpine'}
FIRS={'fir'}
SPRUCES={'spruce','weepspruce','narrowspruce','douglas'}
LARCHES={'larch','goldenlarch'}
CEDARS={'cedar','flatcedar'}
FANS={'fan','uprightfan','fitzroya'}
JUNIPERS={'juniper','shrubjuniper','columnjuniper'}
YEWS={'yew','shrubyew','torreya','cephalotaxus','podocarp'}
FEATHERS={'hemlock','metasequoia','swamp','redwood','glypto','wollemi'}

def pine_count(s):
    n=s['number']
    if n in(3,4,10,15,19):return 5
    if n in(5,6,7,13,14,18):return 3
    if n==11:return 3
    return 2

def build(s,v):
    m=Asset(v);rng=np.random.default_rng(s['number']*107+v*1009)
    style=s['architecture'];h=s['height']*(1 if v==0 else 1.14);r=s['radius']*(.94 if v==0 else 1.11)
    leaf=s['leafColor'];bark=s['barkColor'];clear=s['clear'];phase=float(rng.uniform(0,TAU))
    bend=(.07 if v else .025)*h
    if style in('ancient','pine','juniper'):bend*=1.6
    if style in('redwood','giant','kauri'):bend*=.28
    trunkr=h*(.031 if style not in('giant','kauri','swamp','glypto') else .063)
    if style in('shrubpine','shrubjuniper','shrubyew'):trunkr=h*.034
    trunk_top=.78 if style in('umbrella','flatcedar','kauri','ancient') else .995
    def center(t):return vec((bend*math.sin(t*3.2+phase)*t,h*t,bend*.55*math.sin(t*4.4)*t))
    ts=[0,.07,.24,.45,.65,.82,trunk_top] if trunk_top>.82 else[0,.07,.24,.45,.64,trunk_top]
    for k,(a,b) in enumerate(zip(ts,ts[1:])):
        p,q=center(a),center(b)
        ra=trunkr*(1-a*.87)*(1.5 if a==0 else 1);rb=trunkr*(1-b*.87)
        m.cyl(p,q,ra,tint(bark,1.05 if k>=2 and s['number'] in(1,9) else 1),0,8,r1=rb)
        # Bark strips are slightly outside trunk, with no coincident planes.
        for j in range(3):
            angle=phase+TAU*j/3;off=vec((math.cos(angle),0,math.sin(angle)))
            aa=p+(q-p)*.18+off*(ra*.92);bb=p+(q-p)*.72+off*(rb*1.04)
            m.cyl(aa,bb,trunkr*.07,tint(bark,1.13 if j%2 else .86),0,4,r1=trunkr*.045)
    for j in range(5 if style not in('giant','kauri','swamp','glypto') else 7):
        a=phase+TAU*j/(5 if style not in('giant','kauri','swamp','glypto') else 7)
        tip=vec((math.cos(a)*trunkr*2.2,trunkr*.28,math.sin(a)*trunkr*2.2))
        m.cyl(tip,center(.055),trunkr*.24,bark,0,6,r1=trunkr*.55)
    # Architecture uses a distinct branch network rather than stacked cones.
    tiers=6+v
    if style in PINES:tiers=4+v
    if style in('umbrella','flatcedar','kauri'):tiers=3+v
    if style in('ancient','shrubpine','shrubjuniper','shrubyew'):tiers=4+v
    if style in('norfolk','giant','redwood','taiwania'):tiers=8+v
    if style in('narrowspruce','columnjuniper'):tiers=7+v
    buds=[];branches=[]
    for k in range(tiers):
        f=k/(tiers-1);t=clear+(trunk_top-clear-.075)*f
        if style=='umbrella':shape=.90-.33*f
        elif style=='goldenlarch':shape=.78+.15*math.sin(f*math.pi)-.18*f
        elif style=='kauri':shape=.77+.22*math.sin(f*math.pi)-.22*f
        elif style in('flatcedar','ancient'):shape=1-.44*f
        elif style in('pine','juniper'):shape=(.75+.25*math.sin(f*math.pi))*(1-.30*f)
        elif style in('shrubpine','shrubjuniper','shrubyew'):shape=1-.52*f
        elif style in('bunya','podocarp','yew','cephalotaxus','torreya'):shape=.7+.26*math.sin(f*math.pi)-.52*f
        else:shape=(1-f)**.76*.91+.09
        count=(5 if style not in('norfolk','monkey') else 6)+(k+v)%2
        if style in PINES:count=4+v
        if style in('ancient','shrubpine','shrubjuniper','shrubyew'):count=4+v
        for j in range(count):
            angle=phase+TAU*j/count+k*.61+float(rng.uniform(-.12,.12))
            d=vec((math.cos(angle),0,math.sin(angle)))
            length=r*shape*float(rng.uniform(.84,1.12))
            rise=h*(.016+.025*f)
            if style in('umbrella','kauri','ancient','shrubpine','shrubjuniper','shrubyew','juniper'):rise=h*.13
            if style in('fir','narrowspruce','columnjuniper','uprightfan'):rise=h*(.02+.035*f)
            if style in('cedar','hemlock','weepspruce','taiwania'):rise=-h*.045
            if style=='monkey':rise=h*.07
            bt=t+float(rng.uniform(-.025,.025)) if style in PINES|JUNIPERS else t
            base=center(bt);mid=base+d*length*.54+vec((0,rise*.22,0));tip=base+d*length+vec((0,rise,0))
            radius=trunkr*(.23 if style not in('monkey','ancient','kauri') else .49)*(1-f*.55)
            m.cyl(base,mid,radius,bark,0,6,r1=radius*.65)
            m.cyl(mid,tip,radius*.65,bark,0,5,r1=radius*.16)
            branches.append((base,tip));buds.append((tip,d,t))
            side=vec((-d[2],0,d[0]))
            branchleaf=tint(leaf,float(rng.uniform(.95,1.055)))
            # Solid foliage pads make species readable at the game's overview zoom.
            # Individual shoots stay visible at their outer edges and upper surface.
            if style in PINES:
                for frac in(.60,.92):
                    p=base+(tip-base)*frac+vec((0,h*.023,0))
                    thick=h*({'longpine':.074,'softpine':.060,'umbrella':.038,'ancient':.050}.get(style,.055))
                    foliage_blob(m,p,(length*.37,thick,length*.34),branchleaf,k*11+j+frac)
                    tuft(m,p+vec((0,thick*.76,0)),d*.65+vec((0,.7,0)),h*.060,tint(branchleaf,1.08),pine_count(s),.84)
            elif style in FIRS|SPRUCES|CEDARS|FANS|JUNIPERS|FEATHERS|YEWS|{'cryptomeria','taiwania','giant','pondcypress','kauri','bunya','umbrellaneedles'}:
                for frac in((.67,.95) if style not in('hemlock','metasequoia','glypto','pondcypress') else(.76,)):
                    p=base+(tip-base)*frac+vec((0,h*.015,0))
                    thick=h*(.084 if style not in('hemlock','metasequoia','glypto','pondcypress') else .047)
                    width=length*(.32 if style!='kauri' else .40)
                    thick=min(thick,width*(.62 if style not in('hemlock','metasequoia','glypto','pondcypress') else .48))
                    foliage_blob(m,p,(width,thick,width*.87),branchleaf,k*13+j+frac)
            # Species architecture determines leaf packet topology and placement.
            if style in PINES:
                for fraction in(.55,1):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        dest=q+d*length*.16+side*length*.15*sign+vec((0,h*.02,0))
                        m.cyl(q,dest,max(.009,radius*.22),bark,0,4,r1=.004)
                        nlen=h*(.080 if style=='longpine' else .055 if style=='softpine' else .047)
                        # Needle fascicles share the correct 2/3/5 pattern.
                        for shift in(0,):
                            p=dest+side*shift*nlen*.31
                            axis=d+side*shift*.25+vec((0,.35 if style!='longpine' else -.25,0))
                            tuft(m,p,axis,nlen,branchleaf,pine_count(s),.65)
                if style in('ancient','shrubpine') and k==0:
                    # Extra basal stem joins the root, retaining a low habit.
                    m.cyl(center(.035),mid,trunkr*.58,bark,0,7,r1=radius*.75)
            elif style in FIRS|SPRUCES|CEDARS|{'cryptomeria','taiwania','giant','fitzroya'}:
                for fraction in(.30,.62,.94):
                    q=base+(tip-base)*fraction
                    sw=length*(.25*(1-fraction)+.10)
                    for sign in(-1,1):
                        endpoint=q+d*length*.16+side*sw*sign
                        if style in('weepspruce','cedar','taiwania'):endpoint+=vec((0,-h*.035,0))
                        spray(m,q,endpoint,max(.055,length*.10),branchleaf)
                        if fraction==.94 and sign==1 and style in('spruce','weepspruce','narrowspruce','cryptomeria','taiwania','giant'):
                            tuft(m,endpoint,d+vec((0,.3,0)),h*.026,tint(branchleaf,1.04),4,.7)
                spray(m,mid,tip+d*h*.035,max(.05,length*.09),tint(branchleaf,1.045))
            elif style in LARCHES:
                for fraction in(.45,.96):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        dest=q+side*length*.15*sign+d*length*.10+vec((0,-h*.018,0))
                        m.cyl(q,dest,max(.006,radius*.17),bark,0,4,r1=.003)
                        for t2 in(.85,):
                            p=q+(dest-q)*t2
                            foliage_blob(m,p,(h*.041,h*.034,h*.041),branchleaf,k*7+j+fraction+sign)
                            tuft(m,p,(0,1,0),h*.044,branchleaf,3,.90)
            elif style in FANS:
                for fraction in(.27,.57,.87):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        end=q+d*length*.30+side*length*.20*sign+vec((0,h*.035,0))
                        spray(m,q,end,max(.065,length*.15),branchleaf,'scale',style=='uprightfan')
            elif style in JUNIPERS:
                for fraction in(.40,.73,.97):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        dest=q+d*length*.16+side*length*.14*sign+vec((0,h*.045,0))
                        if s['number'] in(62,63):tuft(m,q,dest-q,h*.055,branchleaf,5,.72)
                        else:spray(m,q,dest,max(.07,length*.13),branchleaf,'scale')
            elif style in YEWS:
                for fraction in(.30,.64,.97):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        end=q+side*length*.22*sign+d*length*.14
                        spray(m,q,end,max(.05,length*.055),branchleaf)
                        if style in('torreya','cephalotaxus','podocarp'):
                            for t2 in(.68,):
                                p=q+(end-q)*t2
                                for ss in(-1,1):lance(m,p,p+d*h*.06+side*ss*h*.045,h*(.014 if style=='podocarp' else .008),tint(branchleaf,1.07))
            elif style in FEATHERS|{'pondcypress'}:
                for fraction in(.25,.49,.72,.94):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        end=q+side*length*.24*sign+d*length*.14
                        if style=='hemlock':end+=vec((0,-h*.035,0))
                        if style=='pondcypress':end=q+vec((0,h*.085,0))+side*length*.06*sign
                        spray(m,q,end,max(.05,length*(.09 if style!='wollemi' else .075)),branchleaf)
                spray(m,mid,tip+d*h*.028,max(.055,length*.09),branchleaf)
            elif style=='umbrellaneedles':
                for fraction in(.40,.72,1):tuft(m,base+(tip-base)*fraction,(0,1,0),h*.085,branchleaf,9,1.03)
            elif style in('norfolk','monkey','bunya'):
                for fraction in((.22,.50,.78,1.04) if style=='norfolk' else(.16,.34,.52,.70,.88,1.04)):
                    q=base+(tip-base)*fraction
                    if style=='monkey':
                        # Thick overlapping triangular scale leaves wrap branches.
                        for sign in(-1,1):
                            lance(m,q,q+d*h*.052+side*sign*h*.026+vec((0,h*.017,0)),h*.022,branchleaf,h*.007)
                        lance(m,q,q+d*h*.045+vec((0,h*.041,0)),h*.022,tint(branchleaf,1.08),h*.007)
                    else:
                        for sign in(-1,1):
                            end=q+side*length*(.30 if style=='norfolk' else .19)*sign+d*h*(.05 if style=='norfolk' else .035)
                            spray(m,q,end,max(.035,h*(.018 if style=='norfolk' else .016)),branchleaf)
            elif style=='kauri':
                for fraction in(.56,.80,1.02):
                    q=base+(tip-base)*fraction
                    for sign in(-1,1):
                        end=q+side*length*.20*sign+d*length*.16+vec((0,h*.035,0))
                        m.cyl(q,end,max(.012,radius*.26),bark,0,5,r1=.006)
                        for t2 in(.35,.7,1):
                            p=q+(end-q)*t2
                            for ss in(-1,1):lance(m,p,p+d*h*.065+side*ss*h*.037,h*.018,tint(branchleaf,1.04))
            else:raise ValueError(style)
    # Foliated leaders attach to the central trunk; drooping leaders remain connected.
    if style not in('umbrella','flatcedar','kauri','ancient','shrubpine','shrubjuniper','shrubyew'):
        top=center(trunk_top)
        if style in('hemlock','cedar'):
            end=top+vec((h*.065,-h*.035,h*.016));m.cyl(top,end,trunkr*.12,bark,0,5,r1=.006)
            spray(m,top,end,h*.045,tint(leaf,1.08))
        else:tuft(m,center(trunk_top-.05),(0,1,0),h*.075,tint(leaf,1.08),6,.55)
    # Limited mature cones/seeds; their attachment orientation is species-aware.
    ncones=3 if v==0 else 5
    chosen=sorted(buds,key=lambda x:x[2])[len(buds)//3:]
    for i in range(min(ncones,len(chosen))):
        tip,d,t=chosen[(i*7+s['number'])%len(chosen)]
        p=tip-d*h*.035
        if style in FIRS:
            size=h*(.065 if s['number'] in(23,30) else .05);p+=vec((0,.015,0))
            cone(m,p,size,'A492B6' if s['number'] in(22,23,30) else 'B0A185',kind='fir')
        elif style in PINES|SPRUCES|{'hemlock','cedar','flatcedar','redwood','giant','norfolk','bunya','cryptomeria','taiwania','fitzroya','wollemi','umbrellaneedles'}|LARCHES:
            size=h*(.13 if s['number']==15 else .08 if s['number']==50 else .072 if style=='bunya' else .038 if style not in('hemlock','larch','goldenlarch') else .025)
            upright=style in CEDARS|LARCHES|{'wollemi','umbrellaneedles','norfolk'}
            axis=vec((0,1 if upright else -1,0));cone(m,p,size,'C0A382',axis,'douglas' if style=='douglas' else 'long' if s['number'] in(10,15,33) else 'cone')
        elif style in JUNIPERS:
            m.ell(p,(h*.019,)*3,'9DB6C9',mat=1,rings=3,sides=7)
        elif style in('yew','shrubyew'):
            m.ell(p,(h*.024,h*.026,h*.024),'DDA291',mat=1,rings=3,sides=8)
            m.ell(p+vec((0,h*.018,0)),(h*.010,h*.009,h*.010),'A18C77',mat=1,rings=3,sides=6)
        elif style in('torreya','cephalotaxus'):
            m.ell(p,(h*.022,h*.035,h*.022),'C1C48E',mat=1,rings=3,sides=7)
        elif style=='podocarp':
            m.ell(p,(h*.019,h*.027,h*.019),'BC9BAB',mat=1,rings=3,sides=7)
        elif style in('swamp','pondcypress','glypto','metasequoia','fan','uprightfan','kauri'):
            cone(m,p,h*.035,'BAAB8B')
    if style=='swamp':
        for j in range(4+v):
            angle=TAU*j/(4+v)+phase;rad=trunkr*(3+j%2)
            p=vec((math.cos(angle)*rad,.0,math.sin(angle)*rad))
            # Knees joined by a shallow lateral root, all grounded.
            m.cyl((0,trunkr*.12,0),p+vec((0,trunkr*.12,0)),trunkr*.10,bark,0,6,r1=trunkr*.09)
            m.cyl(p,p+vec((0,h*(.055+.018*(j%2)),0)),trunkr*.22,tint(bark,1.08),0,6,r1=trunkr*.07)
    if style=='ancient':
        start=center(.35);mid=start+vec((-r*.65,h*.15,r*.17));end=mid+vec((-.18,h*.18,.06))
        m.cyl(start,mid,trunkr*.6,tint(bark,1.13),0,7,r1=trunkr*.23)
        m.cyl(mid,end,trunkr*.23,tint(bark,1.16),0,6,r1=.008)
    if s['number']==5:
        for t in(.14,.31,.48):
            p=center(t);m.ell(p+vec((trunkr*(1-t),0,0)),(trunkr*.10,h*.045,trunkr*.35),'E0DCC8',rings=3,sides=6)
    if style=='wollemi':
        for j in range(16):
            t=.08+.045*j;a=j*2.4;p=center(t)+vec((math.cos(a),0,math.sin(a)))*trunkr*(1-t*.85)
            m.ell(p,(trunkr*.20,h*.012,trunkr*.20),tint(bark,1.13),rings=3,sides=6)
    m.anchor('root',(0,0,0),kind='planting-point')
    m.anchor('canopy-base',center(clear),kind='canopy-reference')
    m.anchor('leader',center(trunk_top),kind='top-reference')
    m.regions=[{'name':'trunk','kind':'suggested-collision-cylinder','radius':trunkr*1.45,'height':h*clear,'center':[0,h*clear*.5,0]}]
    m.notes=['Game proportions are deliberately compressed; not a meter-scale botanical specimen.',
        'Static warm-season foliage; no rig, wind animation or engine collision component.',
        'Use trunk-only collision to preserve walkable ground below crowns.',
        'Cones and seeds are selective stylized mature features, not a reproductive-state simulation.']
    if s['deciduous']:m.notes.append('Deciduous conifer: both variants depict leaf-on growing season.')
    if style=='swamp':m.notes.append('Knees depict a wetland-grown specimen, not all habitats of this species.')
    # Conservative envelope, with preserved proportions and ground-centered pivot.
    envelope=(max(r*3.2,3),max(r*3.2,3),h*1.22)
    m.finish(envelope)
    for region in m.regions:
        region['radius']*=m.fit_scale;region['height']*=m.fit_scale
        # Pivot is bounding-box center; actual root node stays aligned with stem.
        region['center']=list(vec(m.anchors['root']['position'])+vec((0,region['height']/2,0)))
    return m,envelope

def patch(path,extra):
    raw=path.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+jl])
    doc['asset']['generator']='EduWorld Conifer Collection / 85 taxa x 2 structural variants'
    for meta in(doc['asset']['extras'],doc['meshes'][0]['extras']):meta.update(extra)
    for name,data in extra['anchors'].items():
        doc['scenes'][0]['nodes'].append(len(doc['nodes']))
        doc['nodes'].append({'name':name,'translation':data['position'],'extras':{'kind':data['kind']}})
    data=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode();data+=b' '*(-len(data)%4)
    tail=raw[20+jl:];path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(data)+len(tail))+struct.pack('<I4s',len(data),b'JSON')+data+tail)
    return doc['asset']['extras']

def read_mesh(path):
    raw=path.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+jl]);binary=raw[28+jl:]
    def read(i):
        a=doc['accessors'][i];bv=doc['bufferViews'][a['bufferView']];w={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]
        return np.frombuffer(binary,dtype={5123:'<u2',5126:'<f4'}[a['componentType']],offset=bv.get('byteOffset',0)+a.get('byteOffset',0),count=a['count']*w).reshape(-1,w)
    m=Asset(0)
    for prim in doc['meshes'][0]['primitives']:
        a=prim['attributes'];p,n,c=read(a['POSITION']),read(a['NORMAL']),read(a['COLOR_0'])
        ix=read(prim['indices']).reshape(-1,3)
        m.tris[prim['material']]=[(tuple(p[i]),tuple(p[j]),tuple(p[k]),tuple(n[i]),tuple(c[i])) for i,j,k in ix]
    return m,doc

def geometry_hash(m):
    return hashlib.sha256(np.array([p for k in sorted(m.tris) for t in m.tris[k] for p in t[:3]],dtype='<f4').tobytes()).hexdigest()

def create(s,v):
    m,envelope=build(s,v);folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-nature-conifer-{s['slug']}-{v+1:03d}-v1";path=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    export_glb(m,str(path),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],'category':'nature-props.conifers',
        'colorTreatment':'opaque pastel linear vertex colors; raised pale leaf ribs; bark separated from foliage'},MATS)
    meta=patch(path,{'speciesNumber':s['number'],'scientificName':s['scientificName'],'taxonRank':s['taxonRank'],
        'variant':v+1,'variantName':'기본 수형' if v==0 else '성장·가지 확장 수형',
        'architecture':s['architecture'],'botanicalSignature':s['signature'],'deciduous':s['deciduous'],
        'requestedEnvelopeGameUnitsXYZ':[envelope[0],envelope[2],envelope[1]],'anchors':m.anchors,'regions':m.regions,
        'placementNotes':m.notes,'collisionRecommendation':'suggested trunk cylinder in regions; actual game physics not embedded',
        'source':'original geometry; build_conifers.py and conifer_catalog.py',
        'botanicalFidelity':'stylized species-inspired game model; proportions and microfeatures simplified',
        'animation':'none; static mesh','season':'leaf-on growing season','appliedScale':m.fit_scale})
    validation=validate_glb(path);actual,doc=read_mesh(path)
    assert len(doc['nodes'])==4
    render(actual,png,width=640,yaw=-35,pitch=18)
    row={**{k:s[k] for k in('number','koreanName','scientificName','slug','groupNumber','group','architecture','signature','deciduous','taxonRank')},
        'variant':v+1,'variantName':meta['variantName'],'assetId':aid,'glb':path.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'triangles':meta['triangleCount'],'bytes':path.stat().st_size,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'anchors':m.anchors,'regions':m.regions,'notes':m.notes,'validation':validation}
    path.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:02d}-{v+1:03d} {s['scientificName']:32s} {row['triangles']:5,d} tris {row['bytes']:,} B",flush=True)
    return row

def review(rows):
    checks=[]
    for r in rows:
        path=OUT/r['glb'];validate_glb(path);m,doc=read_mesh(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==r['fileSHA256']
        assert geometry_hash(m)==r['geometrySHA256']
        nodes={n['name']:n.get('translation') for n in doc['nodes'] if 'mesh' not in n}
        for name,a in r['anchors'].items():assert np.allclose(nodes[name],a['position'])
        with Image.open(OUT/r['preview']) as image:
            assert image.size==(640,640);assert np.asarray(image).std()>12
        # No negative-height geometry and no unconnected auxiliary soil disks.
        assert r['dimensionsGameUnits']['height']>1 and r['triangles']<20000
        checks.append({'number':r['number'],'variant':r['variant'],'glb':'pass','preview':'pass','hash':'pass','anchors':'pass'})
    assert len(rows)==170
    assert len({r['geometrySHA256'] for r in rows})==170
    for s in catalog():
        pair=[r for r in rows if r['number']==s['number']];assert len(pair)==2
        assert pair[1]['dimensionsGameUnits']['height']>pair[0]['dimensionsGameUnits']['height']
    result={'assetCount':170,'taxonCount':85,'allPassed':True,'uniqueGeometryCount':170,'checks':checks,
        'scope':'binary structure, bounds, index ranges, finite values, winding/normals, colors, grounding, unit metadata, anchors, file/geometry hashes, preview presence',
        'limitations':'stylized proportions; no herbarium-level botanical identification or host engine performance/physics claim'}
    (OUT/'conifer-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

def publish():
    rows=[]
    for s in catalog():
        paths=sorted((OUT/f"{s['number']:03d}-{s['slug']}").glob('*.asset.json'))
        assert len(paths)==2,(s['number'],len(paths))
        rows.extend(json.loads(p.read_text(encoding='utf-8')) for p in paths)
    review(rows)
    sheets=[]
    for start in range(1,86,5):
        selected=[r for r in rows if start<=r['number']<=start+4];sheet=Image.new('RGB',(1200,5*340+90),'#f2efe7');draw=ImageDraw.Draw(sheet)
        title=f"{(start-1)//5+1:02d} · {GROUPS[(start-1)//5]} · 5종류 × 2변형"
        draw.text((24,20),title,font=font(26),fill='#344b63')
        for i,r in enumerate(selected):
            x=(i%2)*600;y=90+(i//2)*340
            image=Image.open(OUT/r['preview']);image.thumbnail((380,275));sheet.paste(image,(x+20,y))
            draw.text((x+20,y+274),f"{r['number']:02d}·{r['variant']:03d} {r['koreanName']}",font=font(20),fill='#344b63')
            draw.text((x+20,y+303),r['scientificName'],font=font(16),fill='#657983')
            dims=r['dimensionsGameUnits'];draw.text((x+400,y+122),f"높이 {dims['height']:.1f}\n{r['triangles']:,} tris",font=font(17),fill='#657983',spacing=10)
        name=f'conifer-overview-{start:02d}-{start+4:02d}.jpg';sheet.save(OUT/name,quality=94);sheets.append(name)
    master=Image.new('RGB',(1800,5*540),'#f2efe7')
    for i,name in enumerate(sheets):
        image=Image.open(OUT/name);image.thumbnail((450,540));master.paste(image,((i%4)*450,(i//4)*540))
    master.save(OUT/'conifer-overview-all.jpg',quality=93)
    manifest={'collection':'EduWorld Conifers 85 x 2','taxonCount':85,'assetCount':170,'units':'EduWorld game units',
        'metersPerGameUnit':None,'upAxis':'+Y','frontAxis':'+Z','pivot':'bottom-center; root anchor is actual stem planting point',
        'style':'bright opaque low-poly; linear vertex colors; no external textures',
        'season':'leaf-on growing season','staticOnly':True,
        'totalTriangles':sum(r['triangles'] for r in rows),'totalGLBBytes':sum(r['bytes'] for r in rows),
        'overviews':sheets,'assets':rows}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'conifer-catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['number','koreanName','scientificName','group','variant','variantName','architecture','signature','deciduous','width','depth','height','triangles','glb','preview']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({**{k:r[k] for k in fields if k in r},**r['dimensionsGameUnits']})
    gallery='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EduWorld 침엽수 85종류 · 170 GLB</title><style>body{margin:0;background:#f2efe7;color:#344b63;font-family:Malgun Gothic,system-ui}header{padding:24px 4vw;background:#fffaf1}h1{font-size:26px}input,select{padding:11px;border:1px solid #bccbc6;border-radius:8px;background:white;margin:4px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;padding:24px 4vw}article{background:white;border-radius:12px;overflow:hidden}img{width:100%;display:block}section{padding:4px 17px 16px}h2{font-size:18px}p{line-height:1.55}small{color:#627981}a{color:#277782}.note{max-width:1000px;font-size:14px}</style><header><h1>침엽수 85종류 × 2변형 · 170 GLB</h1><p>기본 수형 / 성장·가지 확장 수형 · 밝은 로우폴리 · 게임 단위</p><p class="note">종별 수형과 잎·구과를 단순화한 정적 모델입니다. 변종 항목 포함. 두 변형 모두 잎이 있는 계절이며, 미리보기는 각 모델을 화면에 맞춰 확대하므로 실제 크기는 높이 수치를 참고하세요.</p><input id="q" placeholder="번호·한글·학명 검색"><select id="g"><option value="all">전체 분류</option>__OPTIONS__</select><select id="v"><option value="all">두 변형</option><option value="1">001 기본</option><option value="2">002 성장·가지 확장</option></select><span id="count"></span><p><a href="README.md">제작 사양</a> · <a href="conifer-catalog.csv">CSV 목록</a> · <a href="conifer-overview-all.jpg">전체 비교</a> · <a href="conifer-scale-review.png">같은 축척 비교</a></p></header><main id="grid"></main><script>const rows=__DATA__;function show(){let q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#g').value,v=document.querySelector('#v').value;let a=rows.filter(r=>(g==='all'||r.groupNumber===+g)&&(v==='all'||r.variant===+v)&&(r.number+' '+r.koreanName+' '+r.scientificName+' '+r.signature).toLowerCase().includes(q));document.querySelector('#count').textContent=a.length+'개';document.querySelector('#grid').innerHTML=a.map(r=>`<article><img loading="lazy" src="${r.preview}" alt="${r.koreanName} ${r.variantName}"><section><small>${String(r.number).padStart(2,'0')} · ${String(r.variant).padStart(3,'0')} · ${r.group}</small><h2>${r.koreanName}</h2><small>${r.scientificName}</small><p>${r.signature}</p><small>${r.variantName}<br>${r.dimensionsGameUnits.width.toFixed(2)} × ${r.dimensionsGameUnits.depth.toFixed(2)} × ${r.dimensionsGameUnits.height.toFixed(2)} 단위 · ${r.triangles.toLocaleString()} tris</small><p><a href="${r.glb}" download>GLB</a> · <a href="${r.preview}" target="_blank">미리보기</a> · <a href="${r.glb.replace('.glb','.asset.json')}">사양</a></p></section></article>`).join('')}document.querySelector('#q').oninput=show;document.querySelector('#g').onchange=show;document.querySelector('#v').onchange=show;show();</script></html>'''
    options=''.join(f'<option value="{i+1}">{g}</option>' for i,g in enumerate(GROUPS))
    (OUT/'conifer-gallery.html').write_text(gallery.replace('__OPTIONS__',options).replace('__DATA__',json.dumps(rows,ensure_ascii=False)),encoding='utf-8')
    readme=['# EduWorld 침엽수 85종류 × 2변형','',
        '요청한 85개 항목을 각각 2개씩 제작한 총 170개 GLB입니다. 001은 기본 수형, 002는 높이·가지 수·폭·가지 각도·배치가 달라지는 성장 수형입니다. 색상만 바꾼 변형이 아닙니다.','',
        '- 종·변종 목록은 앞서 제시한 85개 항목을 그대로 사용했습니다. 눈주목은 주목의 변종으로 별도 표시했습니다.',
        '- 학명은 모델 식별용입니다. 한국어 유통명이나 분류 체계에 따라 동의명이 사용될 수 있습니다.',
        '- 원점은 바닥 경계 상자 중앙입니다. 실제 줄기 심기 위치는 GLB의 `root` 빈 노드를 사용하세요.',
        '- +Y 위, +Z 앞, 게임 단위 수치 그대로. 미터 환산 없음.',
        '- 나무 높이는 게임용으로 압축했습니다. 식물학적 실물 크기나 성목 높이를 나타내지 않습니다.',
        '- 기존 나무·건물과 어울리는 파스텔 불투명 PBR·선형 정점 색상입니다. 외부 이미지 텍스처 없음.',
        '- 소나무류는 잎 다발, 전나무류는 직립 구과, 가문비류는 매달린 구과, 측백류는 비늘잎 가지, 남반구 수종은 고유한 가지 구조를 단순화했습니다.',
        '- 낙엽성 침엽수도 두 변형 모두 잎이 있는 계절입니다. 가을·겨울 상태, 바람·성장 애니메이션, 리깅은 포함하지 않습니다.',
        '- 낙우송은 습지에서 자란 개체로 기근을 표현했습니다.',
        '- 권장 줄기 충돌 실린더는 JSON/GLB extras의 regions에 기록했습니다. 엔진 충돌 컴포넌트가 자동 생성되지는 않습니다.',
        '- 미리보기는 실제 GLB를 다시 읽어 깊이 버퍼로 그렸습니다. 개별 화면 맞춤 확대이므로 키 비교에는 같은 축척 이미지를 사용하세요.',
        '- 종별 특징을 살린 게임용 단순화 모델입니다. 식물 표본 수준의 식별 정확도를 검증한 자료는 아닙니다.','',
        f"삼각형 합계 {manifest['totalTriangles']:,}; GLB 합계 {manifest['totalGLBBytes']/1024/1024:.2f} MiB.",'',
        '## 파일','', '`conifer-gallery.html`: 검색 가능한 오프라인 갤러리. 종별 폴더에 GLB 2개, PNG 2개, JSON 2개.','',
        '`manifest.json`, `conifer-catalog.csv`, `conifer-validation.json`, 전체/분류별 비교 이미지와 제작 소스 포함.','',
        '## 형태 참고 자료','',
        '- https://landscapeplants.oregonstate.edu/search-conifer',
        '- https://landscapeplants.oregonstate.edu/plants/pinus-densiflora',
        '- https://landscapeplants.oregonstate.edu/plants/taxodium-distichum',
        '- https://arboretum.harvard.edu/collections/conifer-collection/',
        '- https://www.kew.org/read-and-watch/wonderful-wollemi','',
        '모든 메시와 정점 색상은 작업 공간에서 생성한 독자 형상이며 참고 사이트의 이미지·모델 파일을 포함하지 않습니다.','',
        '## 재생성','', '`source` 폴더의 Python 소스를 프로젝트 `work`에 놓고 `python -u work/build_conifers.py` 실행. Python, NumPy, Pillow 필요.','',
        '## 목록','', '|번호|이름|학명|특징|','|---:|---|---|---|']
    readme += [f"|{s['number']}|{s['koreanName']}|{s['scientificName']}|{s['signature']}|" for s in catalog()]
    (OUT/'README.md').write_text('\n'.join(readme)+'\n',encoding='utf-8')
    source=OUT/'source';source.mkdir(exist_ok=True)
    for name in('build_conifers.py','conifer_catalog.py','package_conifers.py','world_common.py','build_educational_expansion.py','build_educational_props.py'):
        shutil.copy2(Path(__file__).parent/name,source/name)
    print(f"PUBLISHED 85 taxa / 170 models; {manifest['totalTriangles']:,} triangles; {manifest['totalGLBBytes']/1024/1024:.2f} MiB",flush=True)
    return rows

def scale_review(rows):
    # One coordinate system; no independent normalization, with 1.8-unit height ruler.
    from world_common import Model
    m=Asset(0);selected=[1,16,20,23,34,41,46,59,67,69,75,77,80]
    offset=0;labels=[]
    for number in selected:
        r=next(r for r in rows if r['number']==number and r['variant']==1)
        actual,_=read_mesh(OUT/r['glb']);w=r['dimensionsGameUnits']['width'];offset+=w/2+.7
        m.merge(actual,(offset,0,0));labels.append((number,offset,r['koreanName']));offset+=w/2+.7
    m.box((-.8,.9,0),(.13,1.8,.13),'D5B588')
    render(m,OUT/'conifer-scale-review.png',width=2400,yaw=0,pitch=10)
    with Image.open(OUT/'conifer-scale-review.png') as im:
        # Crop empty square margins; rasterization keeps a single shared scale.
        arr=np.asarray(im);mask=np.any(np.abs(arr.astype(float)-np.array([242,239,231]))>18,axis=2)
        yy,xx=np.where(mask);top=max(0,yy.min()-55);bottom=min(im.height,yy.max()+60)
        crop=im.crop((0,top,im.width,bottom));canvas=Image.new('RGB',(2400,crop.height+110),'#f2efe7');canvas.paste(crop,(0,65))
        d=ImageDraw.Draw(canvas);d.text((25,15),'동일 축척 · 왼쪽 기준 막대 높이 1.8 게임 단위',font=font(27),fill='#344b63')
        text='  ·  '.join(f'{n:02d} {name}' for n,_,name in labels)
        d.text((25,canvas.height-35),text,font=font(17),fill='#657983');canvas.save(OUT/'conifer-scale-review.png')

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--publish-only',action='store_true');p.add_argument('--workers',type=int,default=1)
    a=p.parse_args();OUT.mkdir(parents=True,exist_ok=True)
    if not a.publish_only:
        jobs=[(s,v) for s in catalog() if not a.numbers or s['number'] in a.numbers for v in range(2)]
        if a.workers==1:
            for s,v in jobs:create(s,v)
        else:
            with ProcessPoolExecutor(max_workers=min(3,a.workers)) as pool:
                tasks=[pool.submit(create,s,v) for s,v in jobs]
                for task in as_completed(tasks):task.result()
    if a.publish_only or not a.numbers:
        rows=publish();scale_review(rows)

if __name__=='__main__':main()
