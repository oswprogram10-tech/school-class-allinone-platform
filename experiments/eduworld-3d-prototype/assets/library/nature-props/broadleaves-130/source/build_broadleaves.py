"""Build the requested 130 broadleaf entries x 3 genuinely different meshes.

python -u work/build_broadleaves.py --workers 3
python -u work/build_broadleaves.py --numbers 1 21 52 68 73 76 92 126 130 --workers 3
python -u work/build_broadleaves.py --publish-only
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, shutil, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from world_common import Asset, vec, norm, TAU, export_glb, render, validate_glb, font
from plant_geometry import blob, lance, tint, patch, read_mesh, geometry_hash
from broadleaf_catalog import catalog, GROUPS

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'/'nature-props'/'broadleaves-130'
VARIANTS=['기본 수형','넓어진 성장 수형','갈라진 줄기·비대칭 수형']
MATS=[{'name':'BroadleafBarkAndFoliage','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.84}},
      {'name':'BroadleafBlossomsAndFruit','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.68}}]

def simple_leaf(m,p,d,size,shape,color):
    p=vec(p);d=norm(d);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.94 else(1,0,0)))
    n=norm(np.cross(u,d));n=n if n[1]>=0 else -n
    if shape in('palmate','deep-palmate','star','fig-lobed'):
        xy=[(0,0),(-.14,.20),(-.57,.27),(-.28,.46),(-.48,.73),(-.16,.63),(0,1),(.16,.63),(.48,.73),(.28,.46),(.57,.27),(.14,.20)]
        if shape=='deep-palmate':xy=[(x,y if abs(x)>.35 or x==0 else y*.82) for x,y in xy]
        if shape=='fig-lobed':xy=[(x*.9,y) for x,y in xy]
    elif shape=='trident':xy=[(0,0),(-.27,.28),(-.5,.69),(-.17,.54),(0,1),(.17,.54),(.5,.69),(.27,.28)]
    elif shape=='tulip':xy=[(0,0),(-.44,.20),(-.47,.57),(-.30,.52),(-.46,.93),(0,.79),(.46,.93),(.30,.52),(.47,.57),(.44,.20)]
    elif shape in('oak-rounded','oak-pointed','oak-lobed'):
        xy=[(0,0),(-.19,.13),(-.36,.24),(-.19,.33),(-.43,.46),(-.23,.55),(-.36,.72),(-.16,.78),(0,1),(.16,.78),(.36,.72),(.23,.55),(.43,.46),(.19,.33),(.36,.24),(.19,.13)]
        if shape=='oak-pointed':xy=[(x*1.08,y) for x,y in xy]
    elif shape=='heart':xy=[(0,0),(-.25,-.05),(-.48,.13),(-.49,.44),(-.28,.74),(0,1),(.28,.74),(.49,.44),(.48,.13),(.25,-.05)]
    elif shape=='triangle':xy=[(0,0),(-.48,.22),(-.29,.54),(0,1),(.29,.54),(.48,.22)]
    elif shape=='round':xy=[(.43*math.sin(TAU*j/10),.48-.48*math.cos(TAU*j/10)) for j in range(10)]
    elif shape=='toothed':xy=[(0,0),(-.22,.13),(-.17,.23),(-.37,.35),(-.26,.45),(-.40,.58),(-.26,.69),(-.27,.80),(0,1),(.27,.80),(.26,.69),(.40,.58),(.26,.45),(.37,.35),(.17,.23),(.22,.13)]
    else:
        width=.16 if shape=='lance' else .33 if shape=='oval' else .43
        xy=[(0,0),(-width*.75,.22),(-width,.51),(-width*.6,.78),(0,1),(width*.6,.78),(width,.51),(width*.75,.22)]
    outline=[p+u*x*size+d*y*size for x,y in xy];mid=p+d*size*.48;thick=size*.025
    for j in range(len(outline)):
        m.face([mid+n*thick,outline[j],outline[(j+1)%len(outline)]],color,0,center=mid-n*thick)
        m.face([mid-n*thick,outline[(j+1)%len(outline)],outline[j]],tint(color,.95),0,center=mid+n*thick)

def leaf(m,p,d,size,shape,color):
    if shape not in('compound','trifoliate','palmate-compound','bipinnate'):
        simple_leaf(m,p,d,size,shape,color);return
    p=vec(p);d=norm(d);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.94 else(1,0,0)))
    if shape=='palmate-compound':
        for j in range(7):
            a=(j-3)*.36;v=d*math.cos(a)+u*math.sin(a)
            lance(m,p,p+v*size*(1-.1*abs(j-3)),size*.075,color,size*.018)
    elif shape=='trifoliate':
        for a in(-.68,0,.68):lance(m,p,p+(d*math.cos(a)+u*math.sin(a))*size,size*.11,color,size*.017)
    else:
        m.cyl(p,p+d*size,size*.012,tint(color,.91),0,4,r1=size*.006)
        for t in(.25,.48,.71):
            q=p+d*size*t
            for sign in(-1,1):
                end=q+d*size*.18+u*size*.28*sign
                if shape=='bipinnate':
                    for f in(.25,.60,.95):
                        pp=q+(end-q)*f
                        for ss in(-1,1):lance(m,pp,pp+d*size*.12+u*ss*size*.075,size*.022,color,size*.008)
                else:lance(m,q,end,size*.075,color,size*.013)
        lance(m,p+d*size*.75,p+d*size*1.12,size*.095,color,size*.013)

def flower(m,p,size,color,petals=5,axis=(.25,.7,.6),cup=False):
    p=vec(p);d=norm(axis);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.94 else(1,0,0)));v=np.cross(d,u)
    for j in range(petals):
        a=TAU*j/petals;rad=u*math.cos(a)+v*math.sin(a)
        lance(m,p-rad*size*.12,p+rad*size+d*size*(.65 if cup else .10),size*.34,color,size*.08,1)
    m.ell(p+d*size*.14,(size*.21,)*3,'E8CB80',1,rings=3,sides=6)

def fruit(m,p,size,kind,color='D8A288'):
    p=vec(p);r=size
    m.cyl(p+vec((0,r*.65,0)),p+vec((.02,r*1.22,.01)),r*.065,'A58E70',1,4,r1=r*.04)
    if kind in('pear','avocado','mango','fig','quince'):
        dims=(r*.85,r*1.10,r*.75) if kind!='mango' else(r*.75,r*1.25,r*.65)
        m.ell(p,dims,color,1,rings=4,sides=7)
        m.ell(p+vec((0,r*.78,0)),(r*.45,r*.40,r*.43),color,1,rings=3,sides=6)
    elif kind in('berry','holly'):
        for j in range(4):
            a=TAU*j/4;m.ell(p+vec((math.cos(a)*r*.65,(j%2)*r*.25,math.sin(a)*r*.65)),(r*.48,)*3,color,1,rings=3,sides=6)
    elif kind in('acorn','nut','aldercone'):
        m.ell(p,(r*.7,r,r*.7),color,1,rings=3,sides=7)
        m.ell(p+vec((0,r*.63,0)),(r*.77,r*.35,r*.77),'BFA988',1,rings=3,sides=7)
    elif kind=='pod':
        m.line([p+vec((0,r*1.3,0)),p+vec((r*.1,0,0)),p+vec((-.1*r,-r*1.7,0))],r*.22,color,1,sides=5)
    else:
        m.ell(p,(r,r*(.80 if kind=='persimmon' else 1),r),color,1,rings=4,sides=7)
        if kind in('persimmon','pomegranate'):
            for j in range(4):
                a=TAU*j/4;lance(m,p+vec((0,r*.8,0)),p+vec((math.cos(a)*r*.6,r*1.12,math.sin(a)*r*.6)),r*.18,'92AB7B',r*.04,1)
        if kind in('chestnut','sweetgum'):
            for j in range(10):
                a=TAU*j/10;q=p+vec((math.cos(a)*r*.85,(j%3-1)*r*.35,math.sin(a)*r*.85))
                m.cyl(q,q+norm(q-p)*r*.45,r*.055,tint(color,1.08),1,4,r1=.001)

def decoration(s):
    n=s['number'];g=s['groupNumber']
    if 1<=n<=10 or 106<=n<=110:return ('acorn','C2AA7A')
    if 31<=n<=35:return ('aldercone','B29A79')
    if 76<=n<=80:return [('apple','DDA18D'),('apple','D4BD86'),('peach','E6B094'),('plum','C29AA6'),('apricot','E6B77F')][n-76]
    if 81<=n<=85:return [('persimmon','E4B080'),('fig','BEA3AF'),('berry','B99281'),('pomegranate','D6A091'),('berry','E2BF80')][n-81]
    if 86<=n<=90:return [('chestnut','B8BF87'),('nut','B5BC89'),('nut','B5B58A'),('aldercone','B29B7C'),('pod','C2B791')][n-86]
    if 96<=n<=100:return [('berry','D5A18B'),('berry','D7A28C'),('berry','D69D8B'),('quince','DDCB8D'),('berry','D9AE85')][n-96]
    if n in(101,104,105):return ('pod','B5A082')
    if n in(119,120):return ('holly','D3A08E')
    if n==124:return ('nut','BCAB8D')
    if n==125:return ('sweetgum','C3B08C')
    if n==127:return ('mango','DDC58E')
    if n==128:return ('avocado','A4B585')
    return None

def flowering(s):
    n=s['number']
    if n in(66,67,68):return ('magnolia','E9DECF' if n!=68 else 'C99AB8')
    if n in(69,70):return ('magnolia-leaf','F0E7CF')
    if 71<=n<=75:return ('cloud','E9C6CD' if n not in(72,75) else 'EEDBDA')
    if n==91:return ('fringe','E8E6D0')
    if n==92:return ('dogwood','F0E9D7')
    if n in(93,94):return ('bell','EFE9D8')
    if n==95:return ('camellia','EEE6D4')
    if n==102:return ('raceme','EBE6D1')
    if n==103:return ('silk','E4B3C4')
    if n==116:return ('camellia','DFA2A4')
    if n==117:return ('camellia','E5B4C4')
    if n==123:return ('spire','EEE7D2')
    if n==130:return ('purple-cloud','BCA7CE')
    return None

def build(s,v):
    m=Asset(v);n=s['number'];style=s['architecture'];rng=np.random.default_rng(n*811+v*1931)
    h=s['height']*(1,1.12,.98)[v];r=s['radius']*(1,1.15,1.06)[v];bark=s['barkColor'];green=s['leafColor'];phase=float(rng.uniform(0,TAU))
    shrub=style=='shrub';column=style=='columnar';weeping=style=='weeping';bloom=flowering(s);decor=decoration(s)
    clear=.20 if shrub else .25 if style in('vase','shade','oak','veteran-willow') else .32
    if style=='baobab':clear=.47
    if column:clear=.17
    if weeping:clear=.34
    tr=h*(.030 if style=='birch' else .036 if not shrub else .031)
    if style in('shade','veteran-willow'):tr*=1.3
    if style=='baobab':tr=h*.125
    stems=3 if shrub else 2 if v==2 else 1
    fork=.17 if shrub else .23
    lean=h*(.025,.045,.072)[v]
    def center(t,k=0):
        angle=phase+TAU*k/stems;spread=(r*(.20 if not column else .12))*max(0,(t-fork)/(.74-fork)) if stems>1 else 0
        return vec((lean*math.sin(t*2.9+phase)*t+spread*math.cos(angle),h*t,lean*.65*math.sin(t*3.8)*t+spread*math.sin(angle)))
    # A connected shared base supports single, twin or multiple leaders.
    stemtop=.64 if style in('umbrella','jacaranda','tiered') else .68 if style=='baobab' else .78
    for k in range(stems):
        levels=[0,.09,.25,.45,.57,stemtop] if stems==1 else [fork,.36,.54,stemtop]
        for j,(a,b) in enumerate(zip(levels,levels[1:])):
            p,q=center(a,k),center(b,k);ra=tr*(1-a*.78);rb=tr*(1-b*.78)
            if stems>1:ra*=.74;rb*=.74
            if style=='baobab':ra*=1.23 if .09<=a<=.45 else 1;rb*=1.23 if .09<=b<=.45 else 1
            m.cyl(p,q,ra,bark,0,8,r1=rb)
            # Species bark marks occupy only small patches of the visible trunk.
            for z in range(2):
                t=.25+.38*z;pt=p+(q-p)*t;ang=phase+z*2.4+j*.31;rad=ra*(1-t)+rb*t
                if style=='birch':
                    pp=pt+vec((math.cos(ang),0,math.sin(ang)))*rad*.98
                    m.ell(pp,(rad*.20,h*.006,rad*.43),tint(bark,.68),rings=3,sides=6)
                elif n in(2,10,26,27,28,29,30):
                    off=vec((math.cos(ang),0,math.sin(ang)))*rad*.85
                    m.cyl(p+(q-p)*.08+off,q-(q-p)*.08+off,rad*.19,tint(bark,.91),0,5,r1=rad*.15)
                elif n in(37,95,99,115,124):
                    pp=pt+vec((math.cos(ang),0,math.sin(ang)))*rad*.96
                    m.ell(pp,(rad*.28,h*.025,rad*.35),tint(bark,1.17 if z else .88),rings=3,sides=6)
    if stems>1:m.cyl((0,0,0),center(fork),tr*1.12,bark,0,8,r1=tr*.83)
    for j in range(5):
        a=phase+TAU*j/5;end=vec((math.cos(a)*tr*2.25,tr*.25,math.sin(a)*tr*2.25))
        m.cyl(end,center(.055),tr*.20,bark,0,6,r1=tr*.55)
    nodes=[];tips=[];main_count=(5,7,6)[v]
    if shrub:main_count+=1
    if column:
        for k,t in enumerate((.30,.47,.64,.81)):
            for j in range(3+v%2):
                a=phase+TAU*j/(3+v%2)+k*.67;d=vec((math.cos(a),0,math.sin(a)))
                base=center(t-.08,j%stems);tip=center(t,j%stems)+d*r*(.65+.14*math.sin(k));m.cyl(base,tip,tr*.26,bark,0,6,r1=.015)
                nodes.append((tip,(r*.64,h*.13,r*.58),k*13+j));tips.append(tip)
    else:
        for j in range(main_count):
            a=phase+TAU*j/main_count+float(rng.uniform(-.14,.14));d=vec((math.cos(a),0,math.sin(a)));side=vec((-d[2],0,d[0]));k=j%stems
            length=r*float(rng.uniform(.77,1.02));base=center(clear,k)
            shoulder=center(.48 if not shrub else .35,k)+d*length*.38
            high=h*(.69+float(rng.uniform(-.055,.07)))
            if style in('umbrella','jacaranda'):high=h*(.70+float(rng.uniform(-.025,.025)))
            if style=='tiered':high=h*(.43+.12*(j%3))
            if style=='baobab':high=h*(.77+float(rng.uniform(-.035,.045)))
            tip=vec((shoulder[0]+d[0]*length*.55,high,shoulder[2]+d[2]*length*.55))
            br=tr*(.42 if style not in('baobab','veteran-willow') else .62)
            m.cyl(base,shoulder,br,bark,0,6,r1=br*.68);m.cyl(shoulder,tip,br*.68,bark,0,5,r1=br*.19)
            tips.append(tip)
            for sub in range(3 if v!=1 else 4):
                f=.57+.17*sub;q=shoulder+(tip-shoulder)*min(1,f)
                sign=-1 if sub%2==0 else 1
                end=q+side*sign*r*(.22 if sub<2 else .13)+d*r*.09+vec((0,h*(.07 if sub==2 else .025),0))
                if style in('umbrella','jacaranda','tiered'):end[1]-=h*.04
                m.cyl(q,end,br*.20,bark,0,5,r1=.008)
                rr=r*(.30+.025*(sub%2));ry=h*(.15 if style not in('umbrella','jacaranda','tiered','weeping') else .095)
                if style=='birch':rr*=.84;ry*=.88
                if style=='baobab':ry=h*.115
                nodes.append((end,(rr,ry,rr*.91),j*17+sub))
    # A crown leader closes the middle, while retaining visible branches beneath.
    if not column and style not in('baobab','umbrella','jacaranda','tiered'):
        nodes.append((center(.80),(r*.35,h*.17,r*.34),99))
    for idx,(p,radii,seed) in enumerate(nodes):
        rr=vec(radii);color=tint(green,1+float(rng.uniform(-.055,.055)))
        flower_only=bloom is not None and bloom[0]=='magnolia'
        cloud=bloom is not None and bloom[0] in('cloud','purple-cloud','fringe')
        if not flower_only:blob(m,p,rr,bloom[1] if cloud else color,seed+n*.37+v)
        if not flower_only:
            # Large leaf silhouettes remain exposed on the upper/outer crown.
            for z in range(1 if s['leafType'] in('compound','bipinnate','palmate-compound') else 2):
                a=phase+idx*2.399+z*2.1;normal=norm((math.cos(a)*.8,.65,math.sin(a)*.8))
                pos=p+normal*rr*1.12;direction=norm((math.cos(a),.35,math.sin(a)))
                size=h*(.075 if s['leafType'] in('large-oval','palmate-compound') else .063)
                leaf(m,pos,direction,size,s['leafType'],tint(green,1.10 if z==0 else 1.01))
        if bloom:
            kind,petalcolor=bloom
            count=4 if flower_only else 2 if kind in('cloud','fringe') else 1
            for z in range(count):
                a=phase+idx*1.91+z*TAU/count;normal=norm((math.cos(a)*.85,.65,math.sin(a)*.85))
                pos=p+(normal*rr*(.42 if flower_only else 1.12))
                m.cyl(p,pos,max(.008,h*.002),bark,0,4,r1=.004)
                sz=h*(.040 if kind.startswith('magnolia') else .027 if kind not in('fringe','silk') else .022)
                if kind in('bell','raceme'):
                    for t in(0,.10,.20):flower(m,pos-vec((0,t*h*.35,0)),sz*.74,petalcolor,5,axis=(.15,-1,.3),cup=True)
                elif kind=='spire':
                    for t in range(3):flower(m,pos+vec((0,t*sz,0)),sz*(1-t*.16),petalcolor,5,axis=(.3,.9,.6))
                elif kind=='silk':
                    for t in range(6):
                        aa=TAU*t/6;lance(m,pos,pos+vec((math.cos(aa)*sz,sz*.7,math.sin(aa)*sz)),sz*.07,petalcolor,sz*.03,1)
                else:flower(m,pos,sz,petalcolor,4 if kind=='dogwood' else 6 if kind.startswith('magnolia') else 5,axis=normal,cup=kind.startswith('magnolia'))
        if decor and idx%2==0:
            kind,col=decor;a=phase+idx*2.1;normal=norm((math.cos(a),.20,math.sin(a)))
            pos=p+normal*rr*1.12;sz=h*(.027 if kind not in('berry','holly','aldercone') else .018)
            m.cyl(pos+vec((0,sz,0)),pos+vec((0,sz*2,0)),.008,bark,1,4,r1=.004)
            fruit(m,pos,sz,kind,col)
    if weeping:
        # Long leaf-bearing curtains attach to real crown branches, not thin poles.
        for j,tip in enumerate(tips):
            d=norm((tip[0],0,tip[2]));side=vec((-d[2],0,d[0]))
            for k in range(3+v%2):
                start=tip+side*r*(k-1)*.20;end=start+d*r*.14-vec((0,h*(.43+.04*(k%2)),0));mid=(start+end)/2+d*r*.10
                m.cyl(tip,start,.016,bark,0,4,r1=.010);m.line([start,mid,end],.012,bark,0,sides=5)
                for t in(.18,.37,.56,.75,.94):
                    q=start*(1-t)+end*t+d*r*.10*math.sin(t*math.pi)
                    for sign in(-1,1):lance(m,q,q+side*sign*h*.035+vec((0,-h*.07,0)),h*.009,tint(green,1.05),h*.002)
                blob(m,(start+end)/2,(h*.035,h*.20,h*.035),tint(green,1.04),j*7+k)
    if n==55:
        for j,tip in enumerate(tips):
            m.ell(tip+vec((0,h*.045,0)),(h*.025,h*.07,h*.025),'DCD6C3',1,rings=3,sides=6)
    if n in(104,105):
        for t in(.18,.31,.44):
            p=center(t);d=norm((math.cos(t*21),.5,math.sin(t*21)))
            m.cyl(p,p+d*h*.065,h*.010,bark,0,5,r1=.001)
    if n==129 and v==2:
        for j in(0,2):
            p=tips[j];ground=vec((p[0]*.87,0,p[2]*.87))
            m.line([p,(p+ground)/2+vec((.06,0,0)),ground],h*.010,tint(bark,.94),0,sides=6)
    m.anchor('root',(0,0,0),kind='planting-point');m.anchor('canopy-base',center(clear),kind='canopy-reference');m.anchor('leader',center(.78),kind='stem-reference')
    m.regions=[{'name':'trunk','kind':'suggested-collision-cylinder','radius':tr*1.4,'height':h*clear,'center':[0,h*clear/2,0]}]
    if stems>1:m.notes.append('Forked/multiple stems share a connected base; use a host collision hull for the lower stem group if required.')
    m.notes+=['Stylized game proportions; no meter conversion or real mature-height claim.',
        'Static mesh; host engine supplies wind, growth, seasonal changes, interactions and collision.',
        'Leaf silhouettes and selected flowers/fruit are simplified identification cues, not a botanical specimen.',
        'Flowering entries depict a selected blossom stage; other entries show leafy or fruiting presentation.']
    envelope=(max(3,r*3.65),max(3,r*3.65),h*1.45);m.finish(envelope)
    for region in m.regions:
        region['radius']*=m.fit_scale;region['height']*=m.fit_scale;region['center']=list(vec(m.anchors['root']['position'])+vec((0,region['height']/2,0)))
    return m,envelope,'flowering' if bloom else 'fruiting' if decor else 'leafy'

def create(s,v):
    m,envelope,phase=build(s,v);folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-nature-broadleaf-{s['slug']}-{v+1:03d}-v1";path=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    export_glb(m,str(path),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],'category':'nature-props.broadleaves',
        'colorTreatment':'bright opaque linear vertex colors; pale leaves and blossoms placed outside crown surfaces'},MATS)
    meta=patch(path,{'speciesNumber':s['number'],'scientificName':s['scientificName'],'taxonRank':s['taxonRank'],
        'variant':v+1,'variantName':VARIANTS[v],'architecture':s['architecture'],'leafType':s['leafType'],'botanicalSignature':s['signature'],'deciduous':s['deciduous'],
        'requestedEnvelopeGameUnitsXYZ':[envelope[0],envelope[2],envelope[1]],'anchors':m.anchors,'regions':m.regions,'placementNotes':m.notes,
        'source':'original geometry; build_broadleaves.py, broadleaf_catalog.py, plant_geometry.py','animation':'none; static mesh',
        'botanicalFidelity':'species-inspired stylized game model; not a botanical specimen','presentationPhase':phase,
        'collisionRecommendation':'suggested trunk cylinder in regions; actual physics supplied by host','appliedScale':m.fit_scale})
    validation=validate_glb(path);actual,doc=read_mesh(path);assert len(doc['nodes'])==4
    render(actual,png,width=640,yaw=-35,pitch=19)
    row={**{k:s[k] for k in('number','koreanName','scientificName','slug','groupNumber','group','architecture','leafType','signature','deciduous','taxonRank')},
        'variant':v+1,'variantName':VARIANTS[v],'assetId':aid,'glb':path.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'triangles':meta['triangleCount'],'bytes':path.stat().st_size,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'presentationPhase':phase,'anchors':m.anchors,'regions':m.regions,'notes':m.notes,'validation':validation}
    path.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d}-{v+1:03d} {s['scientificName']:36s} {row['triangles']:5,d} tris",flush=True)
    return row

def review(rows):
    checks=[]
    for r in rows:
        path=OUT/r['glb'];validate_glb(path);m,doc=read_mesh(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==r['fileSHA256']
        assert geometry_hash(m)==r['geometrySHA256']
        nodes={n['name']:n.get('translation') for n in doc['nodes'] if 'mesh' not in n}
        for name,a in r['anchors'].items():assert np.allclose(nodes[name],a['position'])
        with Image.open(OUT/r['preview']) as im:assert im.size==(640,640) and np.asarray(im).std()>12
        assert 300<=r['triangles']<15000
        checks.append({'number':r['number'],'variant':r['variant'],'binary':'pass','preview':'pass','hashes':'pass','anchors':'pass'})
    assert len(rows)==390 and len({r['geometrySHA256'] for r in rows})==390
    for s in catalog():
        variants=[r for r in rows if r['number']==s['number']]
        assert len(variants)==3 and {r['variant'] for r in variants}=={1,2,3}
    result={'taxonCount':130,'assetCount':390,'allPassed':True,'uniqueGeometryCount':390,'checks':checks,
        'scope':'GLB structure, indices, finite geometry, normals/winding, opaque colors, grounded centered bounds, units, anchors, file/geometry hashes, 3 variants per entry, preview presence',
        'limitations':'stylized botanical cues; no host game performance/physics or scientific specimen accuracy claim'}
    (OUT/'broadleaf-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

def publish():
    rows=[]
    for s in catalog():
        paths=sorted((OUT/f"{s['number']:03d}-{s['slug']}").glob('*.asset.json'));assert len(paths)==3,(s['number'],len(paths))
        rows.extend(json.loads(p.read_text(encoding='utf-8')) for p in paths)
    review(rows);sheets=[]
    for start in range(1,131,5):
        selected=[r for r in rows if start<=r['number']<=start+4];sheet=Image.new('RGB',(1200,5*330+75),'#f2efe7');d=ImageDraw.Draw(sheet)
        d.text((22,18),f"{(start-1)//5+1:02d} · {GROUPS[(start-1)//5]} · 5종류 × 3변형",font=font(25),fill='#344b63')
        for i,r in enumerate(selected):
            x=i%3*400;y=75+i//3*330;im=Image.open(OUT/r['preview']);im.thumbnail((365,258));sheet.paste(im,(x+(400-im.width)//2,y))
            d.text((x+15,y+256),f"{r['number']:03d}·{r['variant']:03d} {r['koreanName']}",font=font(19),fill='#344b63')
            d.text((x+15,y+283),r['scientificName'],font=font(13),fill='#657983')
            d.text((x+15,y+305),f"높이 {r['dimensionsGameUnits']['height']:.1f} · {r['triangles']:,} tris",font=font(13),fill='#657983')
        name=f'broadleaf-overview-{start:03d}-{start+4:03d}.jpg';sheet.save(OUT/name,quality=94);sheets.append(name)
    master=Image.new('RGB',(1600,7*575),'#f2efe7')
    for i,name in enumerate(sheets):
        im=Image.open(OUT/name);im.thumbnail((400,575));master.paste(im,(i%4*400,i//4*575))
    master.save(OUT/'broadleaf-overview-all.jpg',quality=93)
    manifest={'collection':'EduWorld Broadleaves 130 x 3','taxonCount':130,'assetCount':390,'units':'EduWorld game units','metersPerGameUnit':None,
        'upAxis':'+Y','frontAxis':'+Z','pivot':'bottom-center; root anchor locates actual stem','style':'bright opaque low-poly; linear vertex colors; no external image textures',
        'staticOnly':True,'totalTriangles':sum(r['triangles'] for r in rows),'totalGLBBytes':sum(r['bytes'] for r in rows),'overviews':sheets,'assets':rows}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'broadleaf-catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['number','koreanName','scientificName','group','variant','variantName','architecture','leafType','signature','presentationPhase','deciduous','width','depth','height','triangles','glb','preview']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({**{k:r[k] for k in fields if k in r},**r['dimensionsGameUnits']})
    gallery='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EduWorld 활엽수 130종류 · 390 GLB</title><style>body{margin:0;background:#f2efe7;color:#344b63;font-family:Malgun Gothic,system-ui}header{padding:24px 4vw;background:#fffaf1}h1{font-size:26px}input,select{padding:11px;border:1px solid #bccbc6;border-radius:8px;background:white;margin:4px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;padding:24px 4vw}article{background:white;border-radius:12px;overflow:hidden}img{width:100%;display:block}section{padding:4px 17px 16px}h2{font-size:18px}p{line-height:1.55}small{color:#627981}a{color:#277782}.note{max-width:1000px;font-size:14px}</style><header><h1>활엽수 130종류 × 3변형 · 390 GLB</h1><p>기본 수형 / 넓어진 성장 수형 / 갈라진 줄기·비대칭 수형</p><p class="note">종별 수관·잎·수피·일부 꽃과 열매를 단순화한 정적 게임 모델입니다. 변종·교잡종 포함. 개별 미리보기는 화면 맞춤 확대이므로 실제 키 차이는 높이 수치와 동일 축척 비교를 참고하세요.</p><input id="q" placeholder="번호·이름·학명·특징 검색"><select id="g"><option value="all">전체 분류</option>__OPTIONS__</select><select id="v"><option value="all">세 변형</option><option value="1">001 기본</option><option value="2">002 성장</option><option value="3">003 갈라진 줄기·비대칭</option></select><span id="count"></span><p><a href="README.md">제작 사양</a> · <a href="broadleaf-catalog.csv">CSV 목록</a> · <a href="broadleaf-overview-all.jpg">전체 비교</a> · <a href="broadleaf-scale-review.png">동일 축척 비교</a> · <a href="../conifers-85/conifer-gallery.html">침엽수 170개</a> · <a href="../../world-expansion-gallery.html">기존 64유형</a></p></header><main id="grid"></main><script>const rows=__DATA__;function show(){let q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#g').value,v=document.querySelector('#v').value;let a=rows.filter(r=>(g==='all'||r.groupNumber===+g)&&(v==='all'||r.variant===+v)&&(r.number+' '+r.koreanName+' '+r.scientificName+' '+r.signature).toLowerCase().includes(q));document.querySelector('#count').textContent=a.length+'개';document.querySelector('#grid').innerHTML=a.map(r=>`<article><img loading="lazy" src="${r.preview}" alt="${r.koreanName} ${r.variantName}"><section><small>${String(r.number).padStart(3,'0')} · ${String(r.variant).padStart(3,'0')} · ${r.group}</small><h2>${r.koreanName}</h2><small>${r.scientificName}</small><p>${r.signature}</p><small>${r.variantName}<br>${r.dimensionsGameUnits.width.toFixed(2)} × ${r.dimensionsGameUnits.depth.toFixed(2)} × ${r.dimensionsGameUnits.height.toFixed(2)} 단위 · ${r.triangles.toLocaleString()} tris</small><p><a href="${r.glb}" download>GLB</a> · <a href="${r.preview}" target="_blank">미리보기</a> · <a href="${r.glb.replace('.glb','.asset.json')}">사양</a></p></section></article>`).join('')}document.querySelector('#q').oninput=show;document.querySelector('#g').onchange=show;document.querySelector('#v').onchange=show;show();</script></html>'''
    (OUT/'broadleaf-gallery.html').write_text(gallery.replace('__OPTIONS__',''.join(f'<option value="{i+1}">{g}</option>' for i,g in enumerate(GROUPS))).replace('__DATA__',json.dumps(rows,ensure_ascii=False)),encoding='utf-8')
    lines=['# EduWorld 활엽수 130종류 × 3변형','',
        '앞서 제안한 130개 이름을 각각 3개씩, 총 390개 독립 GLB로 제작했습니다. 원래 순서와 종·변종·교잡종 이름을 보존했습니다.','',
        '- 001 기본 수형, 002 넓어진 성장 수형, 003 갈라진 줄기·비대칭 수형. 실제 가지망·수관·줄기가 달라지며 색상 교체만 한 변형이 아닙니다.',
        '- 종별 실루엣과 잎·수피·일부 꽃/열매를 강조한 게임용 단순화 모델입니다. 표본 수준의 동정 정확도를 검증한 모델은 아닙니다.',
        '- 높이와 폭은 게임용으로 압축했습니다. 실물 성목 높이나 특정 미터 환산을 뜻하지 않습니다.',
        '- +Y 위, +Z 앞. 원점은 바닥 경계 상자 중앙이며 실제 줄기 심기 위치는 root 빈 노드입니다.',
        '- 밝은 불투명 PBR·선형 정점 색상. 밝은 잎·꽃은 수관 바깥에 배치했습니다. 외부 이미지 텍스처나 타사 메시 없음.',
        '- 꽃나무는 개화 연출, 과수는 결실 연출을 선택했습니다. 모든 수종이 같은 날짜의 생태 상태를 뜻하지 않습니다. presentationPhase를 참고하세요.',
        '- 서어나무의 굴곡, 자작나무의 밝은 수피, 버들의 늘어진 가지, 양버들의 좁은 수관, 바오바브의 부푼 줄기를 구조로 표현했습니다.',
        '- 권장 줄기 충돌 실린더는 regions에 기록했습니다. 게임 물리 컴포넌트·바람·성장·계절·상호작용은 호스트에서 연결해야 합니다.',
        '- 실제 GLB를 다시 읽어 미리보기를 그렸습니다. 미리보기는 각자 화면에 맞춘 확대이며 동일 축척 이미지를 별도로 제공합니다.','',
        f"삼각형 합계 {manifest['totalTriangles']:,}; GLB 합계 {manifest['totalGLBBytes']/1024/1024:.2f} MiB.",'',
        '## 파일','', '종별 폴더마다 GLB 3개, PNG 3개, JSON 3개. 갤러리·CSV·통합 manifest·검사 기록·26개 분류 비교 시트·제작 소스 포함.','',
        '## 재생성','', '`source` 파일들을 Python 프로젝트의 work 폴더에 놓고 `python -u work/build_broadleaves.py --workers 3` 실행. Python 3, NumPy, Pillow 필요.','',
        '## 형태 참고','', '- https://landscapeplants.oregonstate.edu/', '- https://extension.usu.edu/treebrowser/catalog/index-type-broadleaf',
        '- https://landscapeplants.oregonstate.edu/plants/magnolia-grandiflora', '- https://pza.sanbi.org/adansonia-digitata','',
        '참고 사이트의 이미지나 모델을 재배포하지 않습니다. 형상과 정점 색상은 작업 공간에서 생성했습니다.','',
        '## 유형 목록','', '|번호|이름|학명|특징|','|---:|---|---|---|']
    lines += [f"|{s['number']}|{s['koreanName']}|{s['scientificName']}|{s['signature']}|" for s in catalog()]
    (OUT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    source=OUT/'source';source.mkdir(exist_ok=True)
    for name in('build_broadleaves.py','broadleaf_catalog.py','plant_geometry.py','package_broadleaves.py','world_common.py','build_educational_expansion.py','build_educational_props.py'):
        if (Path(__file__).parent/name).exists():shutil.copy2(Path(__file__).parent/name,source/name)
    print(f"PUBLISHED 130 taxa / 390 models; {manifest['totalTriangles']:,} triangles; {manifest['totalGLBBytes']/1024/1024:.2f} MiB",flush=True)
    return rows

def scale_review(rows):
    m=Asset(0);selected=[1,21,29,41,52,55,59,68,73,76,116,126,130];offset=0;labels=[]
    for number in selected:
        r=next(r for r in rows if r['number']==number and r['variant']==1);actual,_=read_mesh(OUT/r['glb']);w=r['dimensionsGameUnits']['width'];offset+=w/2+.65
        m.merge(actual,(offset,0,0));labels.append(r['koreanName']);offset+=w/2+.65
    m.box((-.8,.9,0),(.13,1.8,.13),'D5B588');render(m,OUT/'broadleaf-scale-review.png',width=2400,yaw=0,pitch=10)
    with Image.open(OUT/'broadleaf-scale-review.png') as im:
        arr=np.asarray(im);yy,xx=np.where(np.any(np.abs(arr.astype(float)-[242,239,231])>18,axis=2))
        crop=im.crop((0,max(0,yy.min()-45),2400,min(im.height,yy.max()+45)));canvas=Image.new('RGB',(2400,crop.height+105),'#f2efe7');canvas.paste(crop,(0,65));d=ImageDraw.Draw(canvas)
        d.text((25,15),'활엽수 동일 축척 · 왼쪽 기준 막대 높이 1.8 게임 단위',font=font(27),fill='#344b63')
        d.text((25,canvas.height-33),' · '.join(labels),font=font(19),fill='#657983');canvas.save(OUT/'broadleaf-scale-review.png')

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--publish-only',action='store_true');p.add_argument('--workers',type=int,default=1)
    a=p.parse_args();OUT.mkdir(parents=True,exist_ok=True)
    if not a.publish_only:
        jobs=[(s,v) for s in catalog() if not a.numbers or s['number'] in a.numbers for v in range(3)]
        if a.workers==1:
            for s,v in jobs:create(s,v)
        else:
            with ProcessPoolExecutor(max_workers=min(3,a.workers)) as pool:
                tasks=[pool.submit(create,s,v) for s,v in jobs]
                for t in as_completed(tasks):t.result()
    if a.publish_only or not a.numbers:
        rows=publish();scale_review(rows)

if __name__=='__main__':main()
