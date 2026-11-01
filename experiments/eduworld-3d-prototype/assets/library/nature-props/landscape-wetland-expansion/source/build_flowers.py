"""Original procedural flowers and groundcovers: two structural variants per entry.

python -u work/build_flowers.py --workers 3
python -u work/build_flowers.py --numbers 1 49 122 --workers 3
python -u work/build_flowers.py --publish-only
"""
from __future__ import annotations
import argparse,csv,hashlib,html,json,math,shutil,struct,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from world_common import Asset,vec,norm,TAU,export_glb,render,validate_glb,font
from plant_geometry import blob,lance,tint,read_mesh,geometry_hash
from flower_catalog import catalog,GROUPS
from flower_profiles import profile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'/'nature-props'/'flowers-groundcovers'
VARIANTS=['기본 개화·군락','넓게 퍼진 비대칭 군락']
MATS=[{'name':'PlantFoliage','alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.84}},
      {'name':'PetalsAndFruit','alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.7}}]

def basis(d):
    d=norm(d);u=norm(np.cross(d,(0,1,0) if abs(d[1])<.94 else(1,0,0)));return d,u,np.cross(d,u)

def leaf(m,p,d,length,shape,color,spotted=False):
    if shape=='none':return
    p=vec(p);d,u,n=basis(d);n=n if n[1]>=0 else -n
    if shape in('pinnate','thread','fern','fan-fern'):
        m.cyl(p,p+d*length,length*.018,color,0,4,r1=length*.007)
        for k,t in enumerate((.18,.36,.54,.72,.89)):
            q=p+d*length*t;size=length*(.26 if shape!='thread' else .22)*(1-.45*t)
            for sign in(-1,1):
                end=q+u*size*sign+d*size*.5
                if shape in('thread','fern'):
                    for f in(.25,.6,1.):
                        a=q+(end-q)*f
                        for ss in(-1,1):lance(m,a,a+d*size*.4+u*ss*size*.22,size*.035,color,length*.012)
                else:lance(m,q,end,size*.28,color,length*.014)
        return
    if shape in('palmate','trifoliate','clover','fourleaf'):
        nn=7 if shape=='palmate' else 4 if shape=='fourleaf' else 3
        for j in range(nn):
            a=(j-(nn-1)/2)*.47 if shape in('palmate','trifoliate') else TAU*j/nn
            dd=d*math.cos(a)+u*math.sin(a)
            leaf(m,p,dd,length*(.85 if nn==3 else .75),'heart' if shape=='clover' else 'round' if shape=='fourleaf' else 'lance',color)
        return
    if shape in('blade','sword','needle','scale','succulent'):
        widths={'blade':.045,'sword':.10,'needle':.018,'scale':.045,'succulent':.14}
        lance(m,p,p+d*length,widths[shape]*length,color,length*(.10 if shape=='succulent' else .016));return
    if shape=='heart':xy=[(0,0),(-.25,-.07),(-.48,.09),(-.48,.4),(-.25,.76),(0,1),(.25,.76),(.48,.4),(.48,.09),(.25,-.07)]
    elif shape=='arrow':xy=[(0,0),(-.4,-.16),(-.48,.22),(-.2,.5),(0,1),(.2,.5),(.48,.22),(.4,-.16)]
    elif shape in('lobed','trilobed','ivy','bilobed'):
        xy=[(0,0),(-.38,.04),(-.29,.34),(-.5,.52),(-.19,.55),(0,1),(.19,.55),(.5,.52),(.29,.34),(.38,.04)]
        if shape=='bilobed':xy=[(0,0),(-.4,.1),(-.5,.5),(-.32,.86),(-.05,.65),(0,.24),(.05,.65),(.32,.86),(.5,.5),(.4,.1)]
    elif shape in('round','kidney','peltate','notched-pad'):
        xy=[(.47*math.sin(TAU*j/12),.43-.46*math.cos(TAU*j/12)) for j in range(12)]
        if shape=='notched-pad':xy[0]=(0,.3)
        if shape=='kidney':xy=[(x*1.2,y*.75) for x,y in xy]
    else:
        w=.18 if shape=='lance' else .32 if shape=='tiny' else .48 if shape=='large-oval' else .34
        xy=[(0,0),(-w*.75,.2),(-w,.5),(-w*.65,.8),(0,1),(w*.65,.8),(w,.5),(w*.75,.2)]
        if shape=='asymmetric':xy=[(x*(1.4 if x<0 else .75),y) for x,y in xy]
    edge=[p+u*x*length+d*y*length for x,y in xy];mid=p+d*length*.45;thick=length*.025
    for j in range(len(edge)):
        m.face([mid+n*thick,edge[j],edge[(j+1)%len(edge)]],color,0,center=mid-n*thick)
        m.face([mid-n*thick,edge[(j+1)%len(edge)],edge[j]],tint(color,.96),0,center=mid+n*thick)
    # A physical raised vein; spots sit above the upper surface instead of z fighting.
    if length>.08:m.cyl(p+d*length*.12+n*thick,p+d*length*.85+n*thick,length*.008,tint(color,1.11),0,4)
    if spotted:
        for t,side in((.3,-1),(.58,1),(.7,-1)):
            q=p+d*length*t+u*length*.13*side+n*thick*1.4
            m.ell(q,(length*.04,length*.018,length*.04),'D0D4B8',0,rings=2,sides=5)

def petal(m,p,rad,d,length,width,color,curl=.12,mat=1,fringe=False):
    p=vec(p);rad=norm(rad);d=norm(d);side=norm(np.cross(d,rad));edge=[]
    # Rounded, thick, gently cupped petals, with a real upper/lower surface.
    outline=((0,0),(-.6,.22),(-1,.55),(-.88,.84),(-.48,.97),(0,1),(.48,.97),(.88,.84),(1,.55),(.6,.22))
    for x,t in outline:
        edge.append(p+rad*length*t+side*width*x+d*length*(curl*t*t))
    mid=p+rad*length*.5+d*length*.06;thick=length*.025
    for j in range(len(edge)):
        m.face([mid+d*thick,edge[j],edge[(j+1)%len(edge)]],color,mat,center=mid-d*thick)
        m.face([mid-d*thick,edge[(j+1)%len(edge)],edge[j]],tint(color,.97),mat,center=mid+d*thick)
    if fringe:
        for j in range(3):
            q=p+rad*length*.82+side*width*(j-1)*.55+d*length*curl*.8
            lance(m,q,q+rad*length*.25,width*.15,color,thick*.6,mat)

def tube(m,p,d,r,color,petals=5,length=None,flare=1.0,spots=False,barrel=False):
    p=vec(p);d,u,v=basis(d);length=length or r*1.8;n=10;outer=[];inner=[]
    sections=((0,.22),(.32,.75),(.75,1.0),(1.,flare)) if barrel else ((0,.22),(.4,.47),(1.,flare))
    for t,f in sections:
        row=[];rin=[]
        for j in range(n):
            a=TAU*j/n;f1=f*(1+.08*math.cos(a*petals));rr=u*math.cos(a)+v*math.sin(a)
            row.append(p+d*length*t+rr*r*f1)
            rin.append(p+d*length*(t+.025)+rr*r*max(.06,f1-.10))
        outer.append(row);inner.append(rin)
    for k in range(len(sections)-1):
        for j in range(n):
            q=(j+1)%n
            m.face([outer[k][j],outer[k+1][j],outer[k+1][q],outer[k][q]],color,1,center=p+d*length*.45)
            m.face([inner[k][j],inner[k+1][j],inner[k+1][q],inner[k][q]],tint(color,1.04),1)
    for j in range(n):
        q=(j+1)%n;m.face([outer[-1][j],outer[-1][q],inner[-1][q],inner[-1][j]],color,1,center=p)
    m.face(list(reversed(outer[0])),color,1,center=p+d*length*.5)
    if spots:
        for j in range(3):
            a=j*1.1;pt=p+d*length*.8+(u*math.cos(a)+v*math.sin(a))*r*.65
            m.ell(pt,(r*.05,)*3,'B69DA9',1,rings=2,sides=4)

def blossom(m,p,r,form,color,petals=5,axis=(.10,.8,.55),center='DEC77F',droop=False,spotted=False):
    p=vec(p);d,u,v=basis(axis)
    if form in('funnel','bell','snap','lobelia','gentian','hood','snowdrop','snowflake'):
        if form in('bell','snowdrop','snowflake'):d,u,v=basis((axis[0]*.65,-.85,axis[2]*.65))
        if form=='gentian':d,u,v=basis((.1,.96,.15))
        tube(m,p,d,r,color,petals,length=r*(1.75 if form in('bell','gentian') else 1.5),flare=.8 if form in('bell','snowdrop','snowflake') else 1,spots=spotted,barrel=form in('bell','snowdrop','snowflake','gentian'))
        if form in('snap','lobelia','hood'):
            petal(m,p+d*r*1.35,v,d,r*.9,r*.8,color,.22)
            petal(m,p+d*r*1.35,-v,d,r*.65,r*.7,tint(color,1.05),.1)
        if form=='snowdrop':
            for j in range(3):
                a=TAU*j/3;rad=u*math.cos(a)+v*math.sin(a)
                petal(m,p+rad*r*.10,rad,d,r*1.8,r*.40,color,curl=1.1)
        return
    if form in('spathe','canna'):
        petal(m,p-u*r*.35,v,d,r*2.4,r*.85,color,curl=.7)
        m.cyl(p,p+d*r*1.7,r*.12,center,1,7,r1=r*.09)
        if form=='canna':
            for a in(0,2.5,4.5):petal(m,p,u*math.cos(a)+v*math.sin(a),d,r*1.5,r*.35,color,.3)
        return
    if form=='heart':
        # Two joined heart shoulders taper to a pendent point and white drop.
        for sign in(-1,1):m.ell(p+vec((sign*r*.31,0,0)),(r*.43,r*.48,r*.27),color,1,rings=3,sides=6)
        for sign in(-1,1):lance(m,p+vec((sign*r*.42,-r*.1,0)),p+vec((0,-r*.95,0)),r*.32,color,r*.24,1)
        m.ell(p+vec((0,-r*.9,r*.1)),(r*.16,r*.32,r*.14),'EFEAE0',1,rings=3,sides=5);return
    if form in('pom','cotton','catkin','bud','grapelet'):
        core=r*(.68 if form=='pom' else 1.)
        m.ell(p,(core,core*(1.7 if form=='catkin' else 1),core),color,1,rings=3,sides=9)
        if form=='pom':
            for j in range(7):
                yy=1-2*(j+.5)/7;a=j*2.39996
                direction=d*yy+(u*math.cos(a)+v*math.sin(a))*math.sqrt(1-yy*yy)
                lance(m,p+direction*r*.45,p+direction*r*.82,r*.035,color,r*.035,1)
                blossom(m,p+direction*r*.82,r*.45,'flat',tint(color,1+.025*(j%2)),petals=3,axis=direction,center=tint(color,1.05))
            return
        for j in range(7):
            a=TAU*j/7;q=p+u*math.cos(a)*r*.65+v*math.sin(a)*r*.65+d*r*.5
            lance(m,q,q+d*r*.55,r*.17,tint(color,1.06),r*.04,1)
        return
    if form in('iris','tigridia','toad-lily'):
        for j in range(3):
            a=TAU*j/3;rad=u*math.cos(a)+v*math.sin(a)
            petal(m,p,rad,d,r*1.3,r*.47,color,curl=-.50 if form=='iris' else -.10)
            lance(m,p+rad*r*.25+d*r*.06,p+rad*r*.88-d*r*.12,r*.09,'E6D18F',r*.035,1)
            petal(m,p,rad,d,r*.82,r*.25,tint(color,1.07),curl=1.0)
        if form!='iris':
            for j in range(9):
                a=TAU*j/9;q=p+(u*math.cos(a)+v*math.sin(a))*r*.38+d*r*.08
                m.ell(q,(r*.035,)*3,'A899A4',1,rings=2,sides=4)
        return
    if form=='pea':
        petal(m,p,v,d,r*1.3,r*.65,color,curl=.3)
        for sign in(-1,1):petal(m,p,u*sign,d,r*.85,r*.32,tint(color,1.06),.05)
        petal(m,p,-v,d,r*.7,r*.25,color,.6);return
    if form=='columbine':
        for j in range(5):
            a=TAU*j/5;rad=u*math.cos(a)+v*math.sin(a)
            petal(m,p,rad,d,r,r*.35,color,.15)
            petal(m,p+rad*r*.35,rad,d,r*.5,r*.23,'EFE6D4',.1)
            m.line([p+rad*r*.35,p-d*r*.65+rad*r*.55,p-d*r+rad*r*.8],r*.055,color,1,sides=4)
        return
    if form in('daisy','bicolor-daisy','cone','pincushion','thistle','iceplant','edelweiss','eryngium','astrantia','monarda'):
        for j in range(petals):
            a=TAU*j/petals;rad=u*math.cos(a)+v*math.sin(a)
            width=r*(.12 if petals>=12 else .23)
            petal(m,p,rad,d,r,width,color,curl=-.55 if droop else -.12 if form=='cone' else .05,fringe=form=='thistle')
            if form=='bicolor-daisy':petal(m,p,rad,d,r*.58,width*.8,'E9C973',.08)
        cr=.37 if form=='cone' else .38 if form in('eryngium','pincushion') else .23
        m.ell(p+d*r*.12,(r*cr,r*(.40 if form=='cone' else .22),r*cr),center if form!='eryngium' else color,1,rings=3,sides=9)
        if form in('cone','pincushion','eryngium','monarda','edelweiss'):
            for j in range(8):
                a=TAU*j/8;q=p+(u*math.cos(a)+v*math.sin(a))*r*.22+d*r*.3
                m.cyl(q,q+d*r*.25,r*.017,tint(center,1.08),1,4)
        if form=='monarda':
            for j in range(10):
                a=TAU*j/10;rad=u*math.cos(a)+v*math.sin(a);lance(m,p,p+rad*r*.55+d*r*1.2,r*.07,color,r*.03,1)
        return
    if form in('double','rose'):
        for layer in range(3):
            nn=petals if layer<2 else max(5,petals-3);rr=r*(1-layer*.22)
            for j in range(nn):
                a=TAU*(j+.3*layer)/nn;rad=u*math.cos(a)+v*math.sin(a)
                petal(m,p+d*r*layer*.12,rad,d,rr,rr*.30,color,curl=.17+layer*.23)
        m.ell(p+d*r*.42,(r*.12,)*3,tint(color,1.09),1,rings=2,sides=6);return
    if form=='pansy':
        for j in range(5):
            a=TAU*j/5;rad=u*math.cos(a)+v*math.sin(a)
            cc=tint(color,.88) if j<2 else tint(color,1.10)
            petal(m,p,rad,d,r*(1.10 if j<2 else 1),r*.48,cc,.08)
            if j>=2:petal(m,p+d*r*.03,rad,d,r*.38,r*.12,'AA96BB',.05)
        m.ell(p+d*r*.13,(r*.12,)*3,'E6D592',1,rings=2,sides=5);return
    if form=='daffodil':
        for j in range(6):
            a=TAU*j/6;petal(m,p,u*math.cos(a)+v*math.sin(a),d,r,r*.30,'F2E9CE',.03)
        tube(m,p+d*r*.1,d,r*.42,'E6CA7C',6,length=r*.8);return
    if form in('tulip','crocus','lily','reflex-lily','cyclamen','poppy','cup','nod-cup'):
        if form in('reflex-lily','nod-cup') or droop:d,u,v=basis((.2,-.85,.4))
        curl={'tulip':1.35,'crocus':1.2,'lily':.26,'reflex-lily':-1.1,'cyclamen':-1.8,'cup':.5,'poppy':.23,'nod-cup':.65}[form]
        for j in range(petals):
            a=TAU*j/petals;rad=u*math.cos(a)+v*math.sin(a)
            petal(m,p,rad,d,r,r*(.47 if form in('poppy','cup') else .34),color,curl)
            if spotted and form in('lily','reflex-lily'):
                for t in(.35,.60):
                    q=p+rad*r*t+d*r*(curl*t*t+.07)
                    m.ell(q,(r*.028,)*3,'9F8D86',1,rings=2,sides=4)
        m.ell(p+d*r*.15,(r*.19,)*3,center,1,rings=2,sides=7)
        for j in range(6):
            a=TAU*j/6;q=p+(u*math.cos(a)+v*math.sin(a))*r*.23+d*r*.55
            m.cyl(p,q,r*.012,'D5C58A',1,4);m.ell(q,(r*.045,r*.08,r*.045),'D7B284',1,rings=2,sides=4)
        return
    # Open stars, five-petal flowers, primroses and unusual corollas.
    if form=='saxifrage':petals=5
    if form=='begonia':petals=4
    if form=='pinwheel':d,u,v=basis((.1,.9,.35))
    for j in range(petals):
        a=TAU*j/petals;rad=u*math.cos(a)+v*math.sin(a)
        if form=='pinwheel':rad=norm(rad+(u*-math.sin(a)+v*math.cos(a))*.28)
        length=r*(1.45 if form=='saxifrage' and j in(1,2) else .65 if form=='saxifrage' else 1.)
        width=r*(.15 if form=='spider' else .39 if form in('hibiscus','flat','primrose') else .27)
        if form=='begonia':width*=1.25 if j%2==0 else .72
        petal(m,p,rad,d,length,width,color,.10,fringe=form=='fringed')
        if form in('hibiscus','milkweed','nigella','spider','epimedium'):
            q=p+rad*r*.28+d*r*.6;m.cyl(p,q,r*.015,center,1,4)
            if form=='epimedium':m.line([p+rad*r*.25,p+rad*r*.6-d*r*.4,p+rad*r*.95-d*r*.3],r*.035,color,1,sides=4)
    m.ell(p+d*r*.13,(r*.17,)*3,center,1,rings=2,sides=6)
    if form=='hibiscus':m.cyl(p,p+d*r*.9,r*.035,center,1,6,r1=r*.065)

def inflorescence(m,p,pf,rng,axis=(.12,.82,.45)):
    p=vec(p);r=pf['size'];form=pf['form'];color=pf['color'];kw={k:pf[k] for k in('petals','center','droop','spotted') if k in pf}
    if form in('foliage','grass','rush','bamboo','fern','hartfern'):return
    if form in('berry','strawberry'):
        blossom(m,p,r,'flat',color,axis=axis,**kw)
        q=p+vec((r*1.4,-r*.7,0));m.cyl(p,q,r*.07,pf['foliage'],0,4)
        m.ell(q,(r*.70,r*.8,r*.7),'D5A19A' if form=='strawberry' else 'CAAAA0',1,rings=3,sides=6)
        return
    if form=='grass-flower':
        m.cyl(p,p+vec((0,r*10,0)),r*.12,pf['foliage'],0,4)
        for j in range(8):
            a=j*2.4;q=p+vec((math.cos(a)*r*.7,r*j*1.1,math.sin(a)*r*.7));m.ell(q,(r*.55,r*.7,r*.55),color,1,rings=2,sides=5)
        return
    if form=='plume':
        height=r*5.0;m.cyl(p,p+vec((0,height,0)),r*.09,pf['foliage'],0,4)
        for k in range(8):
            t=(k+.4)/8
            for j in range(3):
                a=k*1.6+j*TAU/3;span=r*1.45*(1-t)+r*.12
                base=p+vec((0,height*t,0));q=base+vec((math.cos(a)*span,r*.16,math.sin(a)*span))
                m.cyl(base,q,r*.045,pf['foliage'],0,4)
                for ss in(-1,1):lance(m,q,q+vec((math.cos(a)*r*.25+ss*r*.13,r*.72,math.sin(a)*r*.25)),r*.23,tint(color,1+.02*k),r*.10,1)
        return
    if form in('corymb','umbel','airy','hydrangea','hydrangea-panicle','panicle','plume','candytuft','thyme','sedum-flower','water-flower'):
        if form=='water-flower':blossom(m,p,r,'fringed',color,**kw);return
        nn=9 if form not in('hydrangea','hydrangea-panicle') else 18
        for j in range(nn):
            a=j*2.399963;f=math.sqrt((j+.35)/nn)
            reach=r*(3.0 if form not in('airy','plume','panicle','hydrangea-panicle') else 2.7)
            floral_axis=axis
            if form=='hydrangea':
                yy=.05+.94*(j+.5)/nn;direction=vec((math.cos(a)*math.sqrt(1-yy*yy),yy,math.sin(a)*math.sqrt(1-yy*yy)))
                q=p+direction*r*3;floral_axis=direction
            elif form in('plume','panicle','hydrangea-panicle'):
                y=r*j*.8;spread=reach*(1-j/nn*.8)
                q=p+vec((math.cos(a)*spread,y,math.sin(a)*spread))
            else:q=p+vec((math.cos(a)*reach*f,r*(1.0-f)*(.8 if form in('corymb','umbel') else 3),math.sin(a)*reach*f))
            m.cyl(p,q,r*.09,pf['foliage'],0,4)
            if form=='plume':
                for k in range(3):
                    tip=q+vec((math.cos(a+k)*r*.6,r*.6,math.sin(a+k)*r*.6));m.cyl(q,tip,r*.04,pf['foliage'],0,4);m.ell(tip,(r*.27,)*3,color,1,rings=2,sides=5)
            else:blossom(m,q,r*.65 if form=='airy' else r,'flat' if form in('hydrangea','hydrangea-panicle','candytuft') else 'star',color,axis=floral_axis,**kw)
        return
    if form in('spike','tube-spike','snap-spike','bell-spike','cup-spike','pea-spike','delphinium-spike','hood-spike','spur-spike','star-spike','iris-spike','lobelia-spike','lavender','hyacinth','grape','torch'):
        height=r*(11 if form in('spike','lavender','grape','torch') else 8)
        m.cyl(p,p+vec((0,height,0)),r*.13,pf['foliage'],0,5,r1=r*.07)
        ff={'snap-spike':'snap','tube-spike':'snap','bell-spike':'bell','cup-spike':'cup','pea-spike':'pea','delphinium-spike':'columbine','hood-spike':'hood','spur-spike':'snap','star-spike':'star','iris-spike':'iris','lobelia-spike':'lobelia','hyacinth':'bell','lavender':'bud','grape':'grapelet','torch':'bell','spike':'star'}[form]
        levels=5 if form not in('torch','grape') else 7
        for k in range(levels):
            for j in range(2):
                a=k*1.8+j*math.pi;rr=r*(.85 if form in('torch','grape','lavender') else 1.2);pos=p+vec((math.cos(a)*rr,height*(.12+k*.16),math.sin(a)*rr))
                stem=p+vec((0,height*(.12+k*.16),0));m.cyl(stem,pos,r*.07,pf['foliage'],0,4)
                cc=tint(color,1+.04*(k%2))
                if form=='torch':cc='E7D58C' if k<3 else 'DCAE83'
                blossom(m,pos,r*(.48 if form in('lavender','grape','torch') else .63),ff,cc,axis=(math.cos(a)*.8,.3,math.sin(a)*.8),**kw)
        return
    if form in('globe','tier-umbel'):
        if form=='globe':
            radius=r*3.0
            for j in range(26):
                y=1-2*(j+.5)/26;a=j*2.39996;d=vec((math.cos(a)*math.sqrt(1-y*y),y,math.sin(a)*math.sqrt(1-y*y)))
                q=p+d*radius;m.cyl(p,q,r*.055,pf['foliage'],0,4);blossom(m,q,r,'star',color,axis=d,**kw)
        else:
            for k in range(3):
                base=p+vec((0,k*r*2,0));m.cyl(p,base,r*.1,pf['foliage'],0,4)
                for j in range(5):
                    a=TAU*j/5;q=base+vec((math.cos(a)*r*2.2,0,math.sin(a)*r*2.2));m.cyl(base,q,r*.07,pf['foliage'],0,4);blossom(m,q,r,'primrose',color,**kw)
        return
    if form in('heart-raceme','lily-of-valley','solomon','freesia','tail'):
        length=r*(9 if form!='tail' else 6);points=[p+vec((length*t,math.sin(t*math.pi/1.5)*length*.4,0)) for t in np.linspace(0,1,6)]
        m.line(points,r*.1,pf['foliage'],0,sides=5)
        for j in range(1,6):
            q=points[j];end=q+vec((0,-r*(.7+j*.13),r*.25));m.cyl(q,end,r*.065,pf['foliage'],0,4)
            if form=='solomon':leaf(m,q,(.3,.4,1),r*3,'oval',pf['foliage'])
            blossom(m,end,r*.65,'heart' if form=='heart-raceme' else 'bell' if form in('lily-of-valley','solomon') else 'pom' if form=='tail' else 'funnel',color,**kw)
        return
    if form=='crest':
        for j in range(11):
            t=j/10;pos=p+vec(((t-.5)*r*2,r*(.2+.3*math.sin(t*7)),math.sin(t*math.pi*4)*r*.25))
            m.ell(pos,(r*.20,r*(.65+.14*math.sin(t*9)),r*.20),color,1,rings=3,sides=6)
        return
    if form=='crown':
        for j in range(5):
            a=TAU*j/5;q=p+vec((math.cos(a)*r*.8,0,math.sin(a)*r*.8));m.cyl(p,q,r*.08,pf['foliage'],0,4);blossom(m,q,r*.75,'bell',color,**kw)
            leaf(m,p,(math.cos(a),1.5,math.sin(a)),r*3,'lance',pf['foliage'])
        return
    if form=='hosta':
        for j in range(5):
            q=p+vec((r*j*.4,r*j*1.1,0));m.cyl(p,q,r*.08,pf['foliage'],0,4);blossom(m,q,r*.7,'bell',color,**kw)
        return
    if form=='cattail':
        m.cyl(p,p+vec((0,r*2,0)),r*.14,pf['foliage'],0,5)
        m.cyl(p+vec((0,r*.3,0)),p+vec((0,r*3.2,0)),r*.58,'B5A086',1,7,r1=r*.50)
        m.cyl(p+vec((0,r*3.2,0)),p+vec((0,r*4.7,0)),r*.15,'C1AD89',1,5);return
    remap={'balloon':'star','fringed':'fringed','strawberry':'flat','epimedium':'epimedium','dogwood':'flat','nigella':'nigella'}
    blossom(m,p,r,remap.get(form,form),color,axis=axis,**kw)

def grass_blade(m,p,d,length,width,color):
    p=vec(p);d=norm(d);u=norm(np.cross(d,(0,1,0))) if abs(d[1])<.99 else vec((1,0,0));prev=p
    for k in range(1,5):
        t=k/4;q=p+d*length*t+vec((0,length*(.60*t-.50*t*t),0))
        w=width*(1-.92*t);oldw=width*(1-.92*(k-1)/4)
        # Closed thin diamond ribbon, with real curvature and lower surface.
        mid=(prev+q)/2;n=vec((0,width*.15,0));ring=[prev-u*oldw,q-u*w,q+u*w,prev+u*oldw]
        for j in range(4):
            m.face([mid+n,ring[j],ring[(j+1)%4]],color,0,center=mid-n)
            m.face([mid-n,ring[(j+1)%4],ring[j]],tint(color,.96),0,center=mid+n)
        prev=q

def plant(m,root,pf,rng,v):
    root=vec(root);h=pf['h'];habit=pf['habit'];fol=pf['foliage'];shape=pf['leaf'];form=pf['form'];size=pf['size']
    count=pf['count']+v
    if habit in('grass','fern','bamboo','moss','conifer-mat'):
        if habit=='moss':
            for j in range(22+v*7):
                a=j*2.39996;rr=math.sqrt((j+.5)/30)*.11;q=root+vec((math.cos(a)*rr,h*.28,math.sin(a)*rr))
                for k in range(3):
                    b=a+k*2.094;lance(m,q,q+vec((math.cos(b)*h*.3,h*(.5+.2*rng.random()),math.sin(b)*h*.3)),h*.09,tint(fol,.95+.1*rng.random()),h*.035)
                m.cyl(root,q,h*.035,fol,0,4)
            if form!='foliage':inflorescence(m,root+vec((0,h*.85,0)),pf,rng)
        elif habit=='grass':
            n=15+v*5
            for j in range(n):
                a=j*2.39996;length=h*(.78+.4*rng.random());q=root+vec((math.cos(a)*h*.045,0,math.sin(a)*h*.045))
                d=(math.cos(a)*(.50 if pf['form']!='rush' else .15),.65,math.sin(a)*(.50 if pf['form']!='rush' else .15))
                if form=='rush':m.cyl(q,q+norm(d)*length,h*.012,fol,0,5,r1=h*.007)
                else:grass_blade(m,q,d,length,h*(.025 if shape!='sword' else .045),tint(fol,.96+.08*(j%3)/2))
            if form=='grass-flower':inflorescence(m,root+vec((h*.05,h*.7,0)),pf,rng)
            elif h>.18:
                for j in range(2+v):
                    q=root+vec(((j-.5)*h*.12,h*.93,0));m.cyl(root,q,h*.008,fol,0,4);m.ell(q,(h*.025,h*.07,h*.025),pf['color'],1,rings=2,sides=4)
        elif habit=='fern':
            for j in range(6+v*2):
                a=j*2.39996;dd=vec((math.cos(a)*.7,.85,math.sin(a)*.7));length=h*(.9+.15*rng.random())
                if form=='hartfern':grass_blade(m,root,dd,length,h*.14,fol);continue
                points=[root+vec((math.cos(a)*h*.50*t,h*(1.2*t-.40*t*t),math.sin(a)*h*.5*t)) for t in np.linspace(0,1,8)]
                m.line(points,h*.008,tint(fol,.9),0,sides=4)
                u=vec((-math.sin(a),0,math.cos(a)))
                for k in range(1,7):
                    q=points[k];span=h*.28*math.sin(math.pi*k/8)
                    for sign in(-1,1):
                        direction=u*sign*.9+dd*.23
                        leaf(m,q,direction,span,'round' if shape=='fan-fern' else 'lance',tint(fol,.97+.07*k/7))
        elif habit=='bamboo':
            for j in range(3+v):
                a=j*2.39996;base=root+vec((math.cos(a)*h*.1,0,math.sin(a)*h*.1));tip=base+vec((math.cos(a)*h*.12,h*(.8+.2*rng.random()),math.sin(a)*h*.12))
                m.cyl(base,tip,h*.018,fol,0,6,r1=h*.01)
                for k in range(1,5):
                    q=base+(tip-base)*k/5;m.cyl(q-vec((0,h*.007,0)),q+vec((0,h*.007,0)),h*.024,tint(fol,.9),0,6)
                    for sign in(-1,1):leaf(m,q,(math.cos(a)*sign,.3,math.sin(a)*sign),h*.34,'lance',fol,pf.get('spotted',False))
        else:
            for j in range(6+v*2):
                a=j*2.39996;tip=root+vec((math.cos(a)*h*1.1,h*(.4+.45*rng.random()),math.sin(a)*h*1.1));m.cyl(root,tip,h*.025,'B8A68B',0,5,r1=h*.008)
                for t in(.25,.5,.75,1.):
                    q=root+(tip-root)*t
                    for sign in(-1,1):
                        end=q+vec((-math.sin(a)*sign*h*.25,h*.10,math.cos(a)*sign*h*.25))
                        m.cyl(q,end,h*.01,fol,0,4)
                        for k in range(3):leaf(m,q+(end-q)*k/3,(math.cos(a),.35,math.sin(a)),h*.17,'scale',tint(fol,1+.025*k))
        return
    if habit in('succulent','water'):
        if habit=='succulent':
            for j in range(12+v*4):
                a=j*2.39996;t=(j%4)/3;length=h*(1.0+1.4*t);p=root+vec((0,h*.09,0))
                leaf(m,p,(math.cos(a),.25+.7*(1-t),math.sin(a)),length,'succulent',tint(fol,.95+.12*t))
            tip=root+vec((0,h*.9,0));m.cyl(root,tip,h*.04,fol,0,5)
            inflorescence(m,tip,pf,rng)
        else:
            for j in range(4+v*2):
                a=j*2.39996;end=root+vec((math.cos(a)*h*2,h*(.65+.3*rng.random()),math.sin(a)*h*2));m.cyl(root,end,h*.035,fol,0,4)
                leaf(m,end,(math.cos(a),.10,math.sin(a)),h*(1.4 if shape=='notched-pad' else .8),shape,fol)
            inflorescence(m,root+vec((0,h*1.05,0)),pf,rng)
        return
    if habit in('shrub','woody-mat'):
        trunk=root+vec((0,h*(.10 if habit=='shrub' else .08),0));m.cyl(root,trunk,h*.045,'BAA184',0,6,r1=h*.028)
        for j in range(count):
            a=j*2.39996+v*.35;reach=h*(.48 if habit=='shrub' else 1.15)*(1+.14*math.sin(j*2.4))
            tip=root+vec((math.cos(a)*reach,h*(.62+.22*rng.random()),math.sin(a)*reach))
            base=trunk if habit=='shrub' else root;mid=(base+tip)/2+vec((0,h*.12,0));m.line([base,mid,tip],h*.018,'B6A085',0,sides=5)
            for k,t in enumerate((.34,.64,.90)):
                q=mid+(tip-mid)*max(0,(t-.4)/.6) if t>.4 else base+(mid-base)*t/.4
                for sign in(-1,1):
                    direction=vec((math.cos(a+.9*sign),.22,math.sin(a+.9*sign)))
                    length=h*(.28 if habit=='shrub' else .36 if shape not in('tiny','needle','scale') else .23)
                    if shape=='large-oval':length=h*.34
                    leaf(m,q,direction,length,shape,fol,pf.get('spotted',False))
            inflorescence(m,tip,pf,rng)
        return
    # Upright herbs and spreading mats have a connected system of stems and leaves.
    for j in range(count):
        a=j*2.39996+v*.48;rad=max(h*(.22 if habit=='clump' else .8),size*1.25)*(math.sqrt((j+.5)/count))
        base=root+vec((math.cos(a)*rad*.30,0,math.sin(a)*rad*.30))
        tip=root+vec((math.cos(a)*rad,h*(.62+.18*rng.random()),math.sin(a)*rad))
        if habit=='mat':m.cyl(root,base,max(.001,h*.022),fol,0,4)
        mid=base*.4+tip*.6+vec((h*.035*math.sin(j),0,h*.03*math.cos(j)))
        m.line([base,mid,tip],max(.0012,h*.012),tint(fol,.94),0,sides=5)
        basal=shape in('blade','sword','large-oval','heart','round','trilobed','bilobed','palmate') or form in('iris','lily','tulip','crocus','daffodil','hosta')
        for k in range(2 if basal else 3):
            t=.12 if basal else .25+k*.18;q=base+(mid-base)*t
            angle=a+(k-1)*1.65
            length=h*(.85 if shape in('blade','sword') else .43 if shape=='large-oval' else .32)
            dd=(math.cos(angle),.35 if shape not in('blade','sword') else .8,math.sin(angle))
            if shape in('blade','sword'):grass_blade(m,q,dd,length,h*.035,fol)
            else:leaf(m,q,dd,length,shape,fol,pf.get('spotted',False))
        # Whorled species display multiple leaves at each node, not a single lance.
        if shape=='whorled':
            for t in(.3,.5):
                q=base+(tip-base)*t
                for k in range(6):
                    b=TAU*k/6;leaf(m,q,(math.cos(b),.2,math.sin(b)),h*.22,'lance',fol)
        if form=='foliage':
            leaf(m,mid,(math.cos(a),.2,math.sin(a)),h*.8,shape,fol,pf.get('spotted',False))
        else:inflorescence(m,tip,pf,rng,axis=(math.cos(a)*.35,.8,math.sin(a)*.35+.35))

def build(s,v):
    pf=profile(s);pf['h']*=1.0 if v==0 else 1.10
    pf['size']*=1.0 if v==0 else .94
    if pf['form'] in('cup','nod-cup','poppy') and pf['h']<.3:pf['size']=min(pf['size'],pf['h']*.30)
    m=Asset(v);rng=np.random.default_rng(pf['seed']+v*7919)
    habit=pf['habit'];ground=habit in('mat','woody-mat','grass','moss','water','succulent','conifer-mat','fern','bamboo')
    n=3 if ground else 1
    if v:n+=1 if ground else 0
    spread=(max(.12,pf['h']*.8) if ground else 0)*pf['speciesSpread']*(1.25 if v else 1.)
    roots=[]
    for i in range(n):
        a=i*2.39996+.3*v;rr=spread*math.sqrt((i+.2)/n)
        root=vec((math.cos(a)*rr,0,math.sin(a)*rr)) if n>1 else vec((0,0,0))
        # Small basal root junction sits on the terrain, without a visible soil tile.
        m.cyl(root,root+vec((0,max(.003,pf['h']*.07),0)),max(.0015,pf['h']*.035),pf['foliage'],0,5,r1=max(.001,pf['h']*.02))
        local=pf.copy();local['h']*=.85+.25*rng.random();local['count']=max(2,pf['count']-(1 if n>1 else 0))
        if n>1 and habit not in('grass','fern','bamboo','moss','conifer-mat'):
            if pf['form'] in('corymb','umbel','airy','panicle','plume','candytuft','thyme','sedum-flower','grass-flower') or 'spike' in pf['form']:
                local['count']=min(local['count'],2)
            if pf['leaf']=='thread' or pf['form'] in('tube-spike','bell-spike','delphinium-spike'):
                local['count']=min(local['count'],1)
            if pf['form']=='thyme' or (habit=='woody-mat' and (pf['leaf'] in('pinnate','trifoliate') or pf['form']=='rose')):
                local['count']=min(local['count'],2 if pf['form']=='thyme' else 3)
        plant(m,root,local,rng,v);roots.append(root)
    m.anchor('planting-origin',(0,0,0),kind='placement-reference')
    for i,p in enumerate(roots):m.anchor(f'root-{i+1:02d}',p,kind='planting-point')
    envelope=(max(1.1,pf['h']*5.2),max(1.1,pf['h']*5.2),max(.15,pf['h']*2.1))
    m.finish(envelope)
    return m,pf,envelope

def patch(path,extras):
    raw=path.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+jl])
    doc['asset']['generator']='EduWorld Flowers and Groundcovers / 351 types x 2 structural variants'
    for target in(doc['asset']['extras'],doc['meshes'][0]['extras']):target.update(extras)
    for name,a in extras['anchors'].items():
        doc['scenes'][0]['nodes'].append(len(doc['nodes']));doc['nodes'].append({'name':name,'translation':a['position'],'extras':{'kind':a['kind']}})
    data=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode();data+=b' '*(-len(data)%4);tail=raw[20+jl:]
    path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(data)+len(tail))+struct.pack('<I4s',len(data),b'JSON')+data+tail)
    return doc['asset']['extras']

def create(s,v):
    m,pf,envelope=build(s,v);folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-nature-flower-groundcover-{s['slug']}-{v+1:03d}-v1";path=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    tri=sum(len(ts) for ts in m.tris.values());assert 80<=tri<20000,(s['number'],tri)
    export_glb(m,str(path),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['modeledTaxon'],
        'category':'nature-props.flowers-groundcovers','colorTreatment':'bright opaque PBR + linear vertex colors; exposed pale flowers, depth-tested render'},MATS)
    meta=patch(path,{'typeNumber':s['number'],'scientificName':s['scientificName'],'modeledTaxon':s['modeledTaxon'],
        'taxonRank':s['taxonRank'],'scopeNote':s['scopeNote'],'sourceLabels':s['sourceLabels'],
        'variant':v+1,'variantName':VARIANTS[v],'habit':pf['habit'],'floralArchitecture':pf['form'],
        'leafType':pf['leaf'],'botanicalSignature':pf['signature'],'presentationPhase':'foliage' if pf['form'] in('foliage','fern','hartfern','bamboo','grass','rush') else 'flowering-or-seedhead',
        'requestedEnvelopeGameUnitsXYZ':[envelope[0],envelope[2],envelope[1]],'anchors':m.anchors,
        'source':'original geometry; flower_catalog.py, flower_profiles.py, build_flowers.py',
        'animation':'none; static mesh','botanicalFidelity':'simplified taxon-inspired game asset; not a botanical specimen',
        'collisionRecommendation':'decorative plant; collision disabled by default, host may add interaction trigger',
        'waterPlacement':'for aquatic types align planting-origin to the host water surface; no water slab included',
        'appliedScale':m.fit_scale})
    validation=validate_glb(path);actual,doc=read_mesh(path)
    render(actual,png,width=640,yaw=-35,pitch=25 if pf['habit'] not in('water','mat','moss') else 34)
    row={**s,'variant':v+1,'variantName':VARIANTS[v],'assetId':aid,
        'glb':path.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'triangles':tri,'bytes':path.stat().st_size,
        'habit':pf['habit'],'floralArchitecture':pf['form'],'leafType':pf['leaf'],'signature':pf['signature'],
        'petalColor':pf['color'],'foliageColor':pf['foliage'],'anchors':m.anchors,'appliedScale':m.fit_scale,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':hashlib.sha256(path.read_bytes()).hexdigest(),'validation':validation}
    path.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d}-{v+1:03d} {s['scientificName']:40} {tri:6,d} tris",flush=True)
    return row

def review(rows):
    species,sources=catalog();checks=[]
    for r in rows:
        path=OUT/r['glb'];validate_glb(path);m,doc=read_mesh(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==r['fileSHA256']
        assert geometry_hash(m)==r['geometrySHA256']
        assert 80<=r['triangles']<20000 and sum(len(ts) for ts in m.tris.values())==r['triangles']
        anchors={n['name']:n['translation'] for n in doc['nodes'] if 'mesh' not in n}
        assert len(anchors)==len(r['anchors'])
        for name,a in r['anchors'].items():assert np.allclose(a['position'],anchors[name])
        assert all(x.get('alphaMode','OPAQUE')=='OPAQUE' for x in doc['materials'])
        with Image.open(OUT/r['preview']) as im:assert im.size==(640,640) and np.asarray(im).std()>9
        checks.append({'number':r['number'],'variant':r['variant'],'binary':'pass','hashes':'pass','anchors':'pass','preview':'pass'})
    assert len(rows)==len(species)*2==702
    assert len({r['geometrySHA256'] for r in rows})==len(rows)
    for s in species:
        variants=[r for r in rows if r['number']==s['number']]
        assert len(variants)==2 and {r['variant'] for r in variants}=={1,2}
    assert {r['catalogNumber'] for r in sources}=={s['number'] for s in species}
    report={'allPassed':True,'sourceEntryCount':len(sources),'typeCount':len(species),'assetCount':len(rows),
        'uniqueGeometryCount':len(rows),'sourceCoverage':'all 361 source list entries mapped to 351 types; 10 repeated taxa merged',
        'scope':'GLB headers/buffers/indices, finite geometry, normals/winding, opaque colors, bounds, units, anchor nodes, SHA256, 2 distinct variants per entry, PNG dimensions/content',
        'limitations':'static simplified botanically inspired models; no game runtime integration or specimen-level botanical certification',
        'checks':checks}
    (OUT/'flower-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')

def sheets(rows):
    names=[]
    for start in range(1,352,6):
        selected=[r for r in rows if start<=r['number']<start+6];nrow=math.ceil(len(selected)/4)
        sheet=Image.new('RGB',(1280,70+nrow*285),'#f2efe7');d=ImageDraw.Draw(sheet)
        d.text((20,16),f"꽃·지피 {start:03d}–{min(start+5,351):03d} · 종류마다 2변형",font=font(25),fill='#344b63')
        for i,r in enumerate(selected):
            x=i%4*320;y=70+i//4*285
            with Image.open(OUT/r['preview']) as im:
                im.thumbnail((310,225));sheet.paste(im,(x+(320-im.width)//2,y))
            d.text((x+8,y+220),f"{r['number']:03d}·{r['variant']:03d} {r['koreanName'][:19]}",font=font(16),fill='#344b63')
            d.text((x+8,y+243),r['modeledTaxon'][:42],font=font(11),fill='#61757A')
            d.text((x+8,y+262),f"{r['triangles']:,} tris · 높이 {r['dimensionsGameUnits']['height']:.2f}",font=font(12),fill='#61757A')
        name=f"flower-overview-{start:03d}-{min(start+5,351):03d}.jpg";sheet.save(OUT/name,quality=93);names.append(name)
    master=Image.new('RGB',(1920,math.ceil(len(names)/5)*278),'#f2efe7')
    for i,name in enumerate(names):
        with Image.open(OUT/name) as im:im.thumbnail((384,278));master.paste(im,(i%5*384,i//5*278))
    master.save(OUT/'flower-overview-all.jpg',quality=92)
    return names

def scale_review(rows):
    selected=['Helianthus annuus','Lavandula angustifolia','Tulipa gesneriana','Narcissus spp.','Iris ensata','Hydrangea macrophylla','Phlox subulata','Sedum oryzifolium','Juniperus horizontalis','Festuca glauca','Matteuccia struthiopteris','Nymphoides peltata']
    m=Asset(0);offset=.8
    for sci in selected:
        r=next(r for r in rows if r['scientificName']==sci and r['variant']==1);part,_=read_mesh(OUT/r['glb']);w=r['dimensionsGameUnits']['width'];offset+=w/2+.1
        m.merge(part,(offset,0,0));offset+=w/2+.15
    m.box((0,.9,0),(.12,1.8,.12),'D5B78D');render(m,OUT/'flower-scale-review.png',width=2400,yaw=0,pitch=15)
    with Image.open(OUT/'flower-scale-review.png') as im:
        arr=np.asarray(im);yy,xx=np.where(np.any(np.abs(arr.astype(float)-[242,239,231])>18,axis=2))
        crop=im.crop((0,max(0,int(yy.min())-25),2400,min(im.height,int(yy.max())+25)));canvas=Image.new('RGB',(2400,crop.height+90),'#f2efe7');canvas.paste(crop,(0,55));d=ImageDraw.Draw(canvas)
        d.text((25,12),'꽃·지피 동일 축척 · 왼쪽 기준 막대 높이 1.8 게임 단위',font=font(27),fill='#344b63');canvas.save(OUT/'flower-scale-review.png')

def publish():
    species,source=catalog();rows=[]
    for s in species:
        paths=sorted((OUT/f"{s['number']:03d}-{s['slug']}").glob('*.asset.json'));assert len(paths)==2,(s['number'],len(paths))
        rows.extend(json.loads(p.read_text(encoding='utf-8')) for p in paths)
    review(rows);overviews=sheets(rows)
    manifest={'collection':'EduWorld Flowers and Groundcovers / 351 types x 2','sourceEntryCount':len(source),
        'typeCount':len(species),'assetCount':len(rows),'units':'EduWorld game units','metersPerGameUnit':None,
        'upAxis':'+Y','frontAxis':'+Z','pivot':'bottom-center; explicit planting/root anchors',
        'style':'pastel opaque low-poly geometry; no external images','staticOnly':True,
        'totalTriangles':sum(r['triangles'] for r in rows),'totalGLBBytes':sum(r['bytes'] for r in rows),
        'overviews':overviews,'assets':rows}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'source-list-map.json').write_text(json.dumps(source,ensure_ascii=False,indent=2),encoding='utf-8')
    fields=['number','koreanName','scientificName','modeledTaxon','group','variant','variantName','taxonRank','habit','floralArchitecture','leafType','signature','width','depth','height','triangles','glb','preview']
    with (OUT/'flower-catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({**{k:r[k] for k in fields if k in r},**r['dimensionsGameUnits']})
    with (OUT/'source-list-map.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(source[0]));w.writeheader();w.writerows(source)
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>EduWorld 꽃·지피 351종류 · 702 GLB</title><style>body{margin:0;background:#f2efe7;color:#344b63;font-family:Malgun Gothic,system-ui}header{padding:24px 4vw;background:#fffaf1}h1{font-size:27px}p{line-height:1.6}input,select{padding:11px;border:1px solid #bacbc3;border-radius:8px;background:white;margin:4px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;padding:24px 4vw}article{background:white;border-radius:12px;overflow:hidden}img{width:100%;display:block}section{padding:2px 16px 14px}h2{font-size:19px}small{color:#627981}a{color:#277782}.note{max-width:1080px;font-size:14px}</style><header><h1>꽃·지피식물 351종류 × 2변형 · 702 GLB</h1><p>기본 개화·군락 / 넓게 퍼진 비대칭 군락</p><p class="note">원 목록 361항목을 모두 포함합니다. 같은 식물 10항목은 하나로 합쳤고 잘못 연결된 국명은 학명 기준으로 고쳤습니다. 포괄적인 원예군·속 항목은 대표 형태를 선택했습니다. 개별 미리보기는 화면 맞춤 확대이며, 키 차이는 수치와 동일 축척 비교에서 확인하세요. 정적인 게임용 단순화 모델입니다.</p><input id="q" placeholder="번호·이름·원래 이름·학명 검색"><select id="g"><option value="all">전체 용도</option>__OPTIONS__</select><select id="v"><option value="all">두 변형</option><option value="1">001 기본</option><option value="2">002 확장</option></select><span id="count"></span><p><a href="README.md">제작 사양</a> · <a href="flower-catalog.csv">전체 CSV</a> · <a href="source-list-map.csv">원 목록 대조표</a> · <a href="flower-overview-all.jpg">전체 비교</a> · <a href="flower-scale-review.png">동일 축척</a> · <a href="../broadleaves-130/broadleaf-gallery.html">활엽수</a> · <a href="../conifers-85/conifer-gallery.html">침엽수</a> · <a href="../../world-expansion-gallery.html">에셋 모음</a></p></header><main id="grid"></main><script>const rows=__DATA__;const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function show(){let q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#g').value,v=document.querySelector('#v').value,a=rows.filter(r=>(g==='all'||r.groups.includes(g))&&(v==='all'||r.variant===+v)&&(r.number+' '+r.koreanName+' '+r.scientificName+' '+r.sourceLabels.join(' ')+' '+r.signature).toLowerCase().includes(q));document.querySelector('#count').textContent=a.length+'개';document.querySelector('#grid').innerHTML=a.map(r=>`<article><img loading="lazy" src="${r.preview}" alt="${esc(r.koreanName)} ${r.variant}"><section><small>${String(r.number).padStart(3,'0')} · ${String(r.variant).padStart(3,'0')} · ${esc(r.group)}</small><h2>${esc(r.koreanName)}</h2><small>${esc(r.modeledTaxon)}</small><p>${esc(r.signature)}${r.scopeNote?'<br>'+esc(r.scopeNote):''}</p><small>${esc(r.variantName)}<br>${r.dimensionsGameUnits.width.toFixed(2)} × ${r.dimensionsGameUnits.depth.toFixed(2)} × ${r.dimensionsGameUnits.height.toFixed(2)} 단위 · ${r.triangles.toLocaleString()} tris</small><p><a href="${r.glb}" download>GLB</a> · <a href="${r.preview}" target="_blank">미리보기</a> · <a href="${r.glb.replace('.glb','.asset.json')}">사양</a></p></section></article>`).join('')}document.querySelector('#q').oninput=show;document.querySelector('#g').onchange=show;document.querySelector('#v').onchange=show;show();</script></html>'''
    (OUT/'flower-gallery.html').write_text(page.replace('__OPTIONS__',''.join(f'<option>{g}</option>' for g in GROUPS)).replace('__DATA__',json.dumps(rows,ensure_ascii=False)),encoding='utf-8')
    lines=['# EduWorld 꽃·지피식물 351종류 × 2변형','',
        '- 원 목록 361항목 전체를 원 목록 대조표에 보존했습니다. 정확히 같은 학명 10항목은 합쳐 351종류, GLB 702개입니다.',
        '- 종·변종·교잡종·원예형·포괄적인 그룹이 섞여 있어 351개의 독립적인 생물학적 종이라는 뜻은 아닙니다.',
        '- 원 목록의 잘못된 국명은 학명을 기준으로 수정했습니다. 기존 이름으로도 갤러리 검색이 됩니다.',
        '- 세덤류·수선화류·장미류·습지사초 등 포괄 항목은 modeledTaxon의 대표 형태를 선택했습니다.',
        '- 001 기본 개화·군락, 002 넓게 퍼진 비대칭 군락: 뿌리/줄기/가지/잎·꽃의 개수와 위치, 실제 크기가 달라집니다.',
        '- 밝고 불투명한 저폴리곤 PBR·정점 색상. 외부 이미지 텍스처나 타사 메시가 없습니다.',
        '- 원점은 바닥 경계 중앙, +Y 위, +Z 앞입니다. planting-origin과 각 root 노드가 GLB에 포함됩니다.',
        '- 높이·폭은 기존 EduWorld 게임 단위 수치입니다. 미터 환산은 하지 않았습니다. 1.8 단위 기준 막대와 동일 축척 이미지를 제공합니다.',
        '- 꽃은 잎보다 위쪽·바깥쪽에 배치하고 미리보기는 깊이 버퍼로 렌더링합니다. 잎에 가려지는 안쪽 면은 자연스러운 기하 가림을 따릅니다.',
        '- 종별 형태를 단순화한 정적인 게임 장식입니다. 표본 동정 정확도·게임 실행 성능·계절/바람 애니메이션은 별도입니다.',
        '- 물가형도 물 표면 메시를 포함하지 않습니다. 수생형은 planting-origin을 호스트 물 높이에 맞추세요.',
        '- 권장 충돌은 기본 꺼짐이며 게임에서 필요한 상호작용 트리거를 연결합니다.','',
        f"삼각형 합계 {manifest['totalTriangles']:,}; GLB 합계 {manifest['totalGLBBytes']/1024/1024:.2f} MiB.",'',
        '## 파일','', '종류별 폴더마다 GLB 2개, PNG 2개, 사양 JSON 2개. CSV·통합 manifest·원 목록 대조표·59개 비교 시트·동일 축척·검사 기록·제작 소스 포함.','',
        '## 재생성','', '`python -u work/build_flowers.py --workers 3`; Python 3 / NumPy / Pillow 필요. 소스 폴더 안 파일을 프로젝트 work에 배치합니다.','',
        '## 참고','',
        '- https://www.nature.go.kr/kpni/index.do',
        '- https://www.rhs.org.uk/plants/search-results',
        '- https://www.rhs.org.uk/plants/types/perennials/for-borders',
        '- https://www.rhs.org.uk/plants/types/bulbs/planting',
        '- https://extension.colostate.edu/resource/ground-cover-plants/',
        '- https://extension.umd.edu/resource/groundcovers',
        '- https://plants.ces.ncsu.edu/plants/galium-odoratum/',
        '- 참고 자료의 사진·메시를 재배포하지 않습니다.','',
        '## 유형','', '|번호|이름|원 학명/원예군|제작 대상|','|---:|---|---|---|']
    lines += [f"|{s['number']}|{s['koreanName']}|{s['scientificName']}|{s['modeledTaxon']}|" for s in species]
    (OUT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    source_dir=OUT/'source';source_dir.mkdir(exist_ok=True)
    for name in('build_flowers.py','flower_catalog.py','flower_profiles.py','package_flowers.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py'):
        if (Path(__file__).parent/name).exists():shutil.copy2(Path(__file__).parent/name,source_dir/name)
    print(f"PUBLISHED {len(species)} types / {len(rows)} models / {manifest['totalTriangles']:,} tris / {manifest['totalGLBBytes']/1024/1024:.2f} MiB",flush=True)
    return rows

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--workers',type=int,default=1);p.add_argument('--publish-only',action='store_true');p.add_argument('--skip-existing',action='store_true');a=p.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if not a.publish_only:
        jobs=[(s,v) for s in catalog()[0] if not a.numbers or s['number'] in a.numbers for v in range(2)]
        if a.skip_existing:jobs=[(s,v) for s,v in jobs if not list((OUT/f"{s['number']:03d}-{s['slug']}").glob(f'*-{v+1:03d}-v1.asset.json'))]
        if a.workers==1:
            for s,v in jobs:create(s,v)
        else:
            with ProcessPoolExecutor(max_workers=min(3,a.workers)) as pool:
                futures=[pool.submit(create,s,v) for s,v in jobs]
                for future in as_completed(futures):future.result()
    if a.publish_only or not a.numbers:
        rows=publish();scale_review(rows)

if __name__=='__main__':main()
