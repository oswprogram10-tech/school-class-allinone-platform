"""Original low-poly grasses, marginal plants, floating and submerged plants."""
import math
import numpy as np
from world_common import Asset,vec,norm,TAU
from plant_geometry import lance,tint
from build_flowers import leaf,blossom,grass_blade,basis,tube

GREEN='9FBC96';PALE='DCCCAB';STEM='91AA88'

def ribbon(m,p,d,length,width,color,twist=0,wave=0):
    p=vec(p);d,u,n=basis(d);last=None
    for k in range(8):
        t=k/7;center=p+d*length*t+vec((length*.11*math.sin(t*2.4),0,length*.06*math.sin(t*3.8)))
        a=twist*t;side=(u*math.cos(a)+n*math.sin(a));nn=norm(np.cross(d,side));w=width*(.38+.65*math.sin(math.pi*t))*(1+wave*math.sin(k*2.3))
        ring=[center-side*w-nn*length*.003,center+side*w-nn*length*.003,center+side*w+nn*length*.003,center-side*w+nn*length*.003]
        if last:
            middle=(center+prev)/2
            for j in range(4):m.face([last[j],ring[j],ring[(j+1)%4],last[(j+1)%4]],color,0,center=middle)
        else:m.face(ring,color,0,center=center+d*.01)
        last=ring;prev=center
    m.face(last,color,0,center=center-d*.01)

def pad(m,p,r,color=GREEN,notch=False,rim=False,prickly=False):
    p=vec(p);n=16;top=[];bottom=[]
    for j in range(n):
        a=TAU*j/n;rr=r*(.98+.025*math.sin(j*2.1))
        if notch and j==0:rr*=.12
        q=p+vec((math.cos(a)*rr,(r*.11 if rim else r*.01)*(1 if j%2 else .9),math.sin(a)*rr))
        top.append(q);bottom.append(q-vec((0,r*.035,0)))
    below=p-vec((0,r*.05,0));above=p+vec((0,r*.05,0))
    for j in range(n):
        k=(j+1)%n
        m.face([p,top[j],top[k]],color,0,center=below)
        m.face([p-vec((0,r*.035,0)),bottom[k],bottom[j]],tint(color,.96),0,center=above)
        m.face([top[j],bottom[j],bottom[k],top[k]],color,0,center=p)
        if rim:m.cyl(top[j],top[k],r*.018,tint(color,.94),0,4)
        if j%3==1:
            m.cyl(p+vec((0,r*.003,0)),top[j]*.89+p*.11+vec((0,r*.005,0)),r*.008,tint(color,1.06),0,4)
        if prickly and j%2==0:m.cyl(top[j],top[j]+vec((0,r*.07,0)),r*.013,'BEC7A0',0,4,r1=0)

def panicle(m,p,h,form,color,rng):
    p=vec(p);length=h*.22;axis=vec((.15,.97,0));end=p+axis*length
    if form in('lawn','wide-lawn','tuft','wide-tuft','cascade','hairgrass'):return
    if form=='pampas':
        m.cyl(p,p+vec((0,h*.36,0)),h*.005,STEM,0,4)
        for k in range(3):m.ell(p+vec((0,h*(.09+k*.085),0)),(h*(.05-k*.009),h*.095,h*(.045-k*.008)),color,1,rings=4,sides=9)
        for j in range(25):
            a=j*2.4;t=(j+.5)/25;base=p+vec((0,h*.31*t,0));d=vec((math.cos(a)*.04,.06,math.sin(a)*.04))*h
            lance(m,base,base+d,h*.009,tint(color,1+.025*(j%3)),h*.004,1)
        return
    if form=='pink-cloud':
        for j in range(24):
            a=j*2.39996;t=math.sqrt((j+.5)/24);q=p+vec((math.cos(a)*h*.25*t,h*(.1+.14*rng.random()),math.sin(a)*h*.25*t))
            m.cyl(p,q,h*.002,color,1,4)
            for sign in(-1,1):lance(m,q,q+vec((sign*h*.03,h*.045,h*.02*math.sin(a))),h*.006,color,h*.003,1)
            m.ell(q,(h*.009,)*3,tint(color,1.04),1,rings=2,sides=4)
        return
    if form in('cylinder-spike','compact-spike','grain-spike','wheat','barley','awned','bottlebrush','droop-bottlebrush','silky-spike','spikerush','sedge','droop-sedge'):
        droop=form in('droop-bottlebrush','droop-sedge');axis=norm((.65,.6,0)) if droop else axis
        end=p+axis*length;m.cyl(p,end,h*.006,STEM,0,4)
        for k in range(6):
            t=(k+.3)/6;base=p+(end-p)*t
            for j in range(3 if form in('wheat','barley','grain-spike') else 4):
                a=k*1.4+j*TAU/4;rad=vec((math.cos(a),.12,math.sin(a)));rr=h*(.025 if 'bottlebrush' not in form else .05)*math.sin(math.pi*(.12+.8*t))
                q=base+rad*rr;lance(m,base,q+axis*h*.025,h*.009,color,h*.009,1)
                if form in('bottlebrush','droop-bottlebrush','silky-spike','barley','awned'):
                    lance(m,q,q+rad*h*.045+axis*h*(.11 if form in('barley','awned') else .035),h*.0025,tint(color,1.04),h*.002,1)
        return
    if form in('fingers','fork-spike','side-oats','eyelash'):
        count=2 if form=='fork-spike' else 1 if form=='eyelash' else 5
        for j in range(count):
            a=j*TAU/count;d=vec((math.cos(a),.25,math.sin(a)));start=p+vec((0,j*h*.018 if form=='side-oats' else 0,0));tip=start+d*h*.18
            m.cyl(start,tip,h*.004,STEM,0,4)
            for k in range(6):
                q=start+(tip-start)*(k+.5)/6
                lance(m,q,q+vec((0,-h*.025 if form=='side-oats' else h*.03,h*.006)),h*.013,color,h*.008,1)
        return
    if form in('sorghum','cattail'):
        m.cyl(p,p+vec((0,length,0)),h*.025,color,1,8,r1=h*.02)
        for j in range(10):
            a=j*2.4;q=p+vec((math.cos(a)*h*.025,length*(j+.5)/10,math.sin(a)*h*.025))
            lance(m,q,q+vec((0,h*.025,0)),h*.012,tint(color,1+.03*(j%2)),h*.006,1)
        return
    if form in('star-sedge','bur-reed'):
        for k in range(2 if form=='bur-reed' else 1):
            q=p+vec((h*.04*k,h*.08*k,0));m.cyl(p,q,h*.006,STEM,0,4)
            m.ell(q,(h*.035,)*3,color,1,rings=3,sides=7)
            for j in range(12):
                a=j*2.4;d=norm((math.cos(a),((j%5)-2)*.6,math.sin(a)))
                lance(m,q,q+d*h*.075,h*.011,color,h*.008,1)
        return
    if form in('quaking','flat-oats'):
        m.cyl(p,end,h*.005,STEM,0,4)
        for k in range(6):
            q=p+(end-p)*k/6+vec((h*.08*math.sin(k*2),-h*.03,h*.05*math.cos(k)))
            m.cyl(p+(end-p)*k/6,q,h*.003,STEM,0,4)
            leaf(m,q,(.1,-1,.1),h*.075,'heart' if form=='quaking' else 'oval',color)
        return
    dense=form in('plume','pampas','reed','giant-reed','pink-cloud','soft-panicle','cluster-panicle','sorghum')
    n=18 if dense else 12
    for k in range(n):
        t=(k+.2)/n;a=k*2.39996;base=p+vec((0,length*t,0));spread=h*(.12 if form=='pink-cloud' else .075 if dense else .1)*(1-t*.65)
        q=base+vec((math.cos(a)*spread,h*.04*math.sin(k),math.sin(a)*spread));m.cyl(base,q,h*.0028,STEM,0,4)
        m.ell(q,(h*.009,h*(.026 if dense else .014),h*.008),color,1,rings=2,sides=5)
        if dense:
            for sign in(-1,1):lance(m,q,q+vec((math.cos(a)*h*.035,h*.065,math.sin(a)*h*.035*sign)),h*.006,tint(color,1.03),h*.003,1)
    m.cyl(p,end,h*.005,STEM,0,4)

def grass(m,s,v,rng):
    h=s['height']*(1+.09*v);form=s['form'];genus=s['scientificName'].split()[0]
    fol='9EBB96';head='D7C6A3'
    if genus in('Festuca','Helictotrichon','Elymus','Leymus','Sesleria'):fol='A8C0C1'
    if form=='pink-cloud':head='DBB7CA'
    if 'jubata' in s['scientificName']:head='D9BCC5'
    if 'setaceus' in s['scientificName']:fol='B19EA6';head='CDB7C7'
    if genus=='Carex' and any(x in s['scientificName'] for x in('comans','testacea','buchananii','flagellifera')):fol='C4B397'
    lawn=form in('lawn','lawn-panicle','wide-lawn','hairgrass');count=4 if lawn else 2
    for cl in range(count+v):
        a=cl*2.39996;reach=max(.12,h*.22)*(1+.2*v);root=vec((math.cos(a)*reach,0,math.sin(a)*reach))
        m.anchor(f'root-{cl:02d}',root,kind='planting-point')
        for j in range((4 if form in('papyrus','umbrella') else 18)+v*3):
            a=j*2.39996+cl;tilt=.95 if form in('cascade','hair-sedge') else .5;length=h*(.55+.3*rng.random())
            if form in('rush','spikerush'):m.cyl(root,root+vec((math.cos(a)*h*.13,length,math.sin(a)*h*.13)),h*.004,fol,0,5,r1=h*.0025)
            else:grass_blade(m,root,(math.cos(a)*tilt,.9,math.sin(a)*tilt),length,h*(.008 if lawn or form in('hair','hair-sedge') else .035 if form in('wide-tuft','wide-sedge','wide-lawn') else .018),tint(fol,.96+.08*(j%3)/2))
        if lawn and form!='lawn-panicle' and v==0:continue
        for j in range(3+v):
            a=j*2.4;tip=root+vec((math.cos(a)*h*.12,h*(.78+.08*rng.random()),math.sin(a)*h*.12))
            m.cyl(root,tip,h*.006,fol,0,3 if s['groupNumber']==3 else 5)
            if form in('papyrus','umbrella','palm-sedge'):
                rays=15 if form=='papyrus' else 9
                for k in range(rays):
                    b=k*TAU/rays;end=tip+vec((math.cos(b)*h*.23,-h*.025,math.sin(b)*h*.23))
                    lance(m,tip,end,h*(.004 if form=='papyrus' else .018),fol,h*.003)
                    if form=='papyrus':m.ell(end,(h*.013,h*.025,h*.013),head,1,rings=2,sides=5)
            elif form=='cotton':
                m.ell(tip,(h*.043,h*.06,h*.043),'EAE7DB',1,rings=4,sides=8)
                for k in range(9):
                    b=k*2.4;lance(m,tip,tip+vec((math.cos(b)*h*.06,h*.065,math.sin(b)*h*.06)),h*.006,'EEEADB',h*.003,1)
            elif form in('rush','flat-rush','woodrush','white-woodrush','bulrush'):
                for k in range(5):
                    q=tip+vec((h*.035*math.cos(k*2.4),h*.02,h*.035*math.sin(k*2.4)));m.cyl(tip,q,h*.003,fol,0,4)
                    m.ell(q,(h*.015,h*.025,h*.015),'E9E2CE' if form=='white-woodrush' else 'BBA98C',1,rings=2,sides=5)
            else:panicle(m,tip,h,form,head,rng)

def reed(m,s,v,rng):
    h=s['height']*(1+.1*v);form=s['form'];fol='A8BD91'
    if form in('water-iris','flowering-rush','sweetflag'):
        for j in range(11+v*4):
            a=j*2.39996;grass_blade(m,(0,0,0),(math.cos(a)*.4,1,math.sin(a)*.4),h*(.65+.2*rng.random()),h*.035,fol)
        if form!='sweetflag':
            for j in range(3+v):
                p=vec((math.sin(j*2.4)*h*.18,h*.83,math.cos(j*2.4)*h*.18));m.cyl((0,0,0),p,h*.008,fol,0,5)
                if form=='water-iris':blossom(m,p,h*.12,'iris','DACE8B' if 'pseudacorus' in s['scientificName'] else 'B7B6D9',petals=6)
                else:
                    for k in range(7):
                        a=k*TAU/7;q=p+vec((math.cos(a)*h*.16,h*.03,math.sin(a)*h*.16));m.cyl(p,q,h*.004,fol,0,4);blossom(m,q,h*.035,'flat','E1C0CD',petals=3)
        return
    for j in range(5+v*2):
        a=j*2.39996;root=vec((math.cos(a)*h*.16,0,math.sin(a)*h*.16));top=root+vec((h*.06*math.sin(j),h*(.8+.12*rng.random()),0));m.anchor(f'root-{j:02d}',root,kind='planting-point')
        m.cyl(root,top,h*(.018 if form in('giant-reed','maize','cane') else .0075),fol,0,6)
        for k in range(1,6):
            q=root+(top-root)*k/6
            m.cyl(q-vec((0,h*.004,0)),q+vec((0,h*.004,0)),h*.011,tint(fol,.93),0,6)
            if form=='cattail':continue
            if form in('horsetail','mare-tail'):
                for f in range(7):
                    b=f*TAU/7;end=q+vec((math.cos(b)*h*.13,h*.08,math.sin(b)*h*.13));lance(m,q,end,h*.004,fol,h*.002)
            else:
                b=a+k*2.1;grass_blade(m,q,(math.cos(b),.28,math.sin(b)),h*.36,h*(.05 if form=='maize' else .035 if form in('giant-reed','rice-reed','cane') else .022),fol)
        if form=='maize':
            q=root+(top-root)*.55+vec((h*.035,h*.04,0));m.cyl(root+(top-root)*.5,q,h*.009,fol,0,5)
            m.ell(q,(h*.035,h*.095,h*.035),'DECE9B',1,rings=4,sides=8)
            lance(m,q-vec((0,h*.09,0)),q+vec((h*.035,h*.10,0)),h*.04,fol,h*.015)
        if form=='cattail':
            for kk in range(3):
                b=a+kk*2.1;grass_blade(m,root,(math.cos(b)*.3,1,math.sin(b)*.3),h*(.80+.12*rng.random()),h*.026,fol)
        if form not in('horsetail','mare-tail'):panicle(m,top,h,'rice' if form=='rice-reed' else form,'BCA686' if form=='cattail' else PALE,rng)

def wet_forb(m,s,v,rng):
    h=s['height']*(1+.1*v);form=s['form'];fol=GREEN
    genus=s['scientificName'].split()[0]
    if form=='ribbon':return submerged(m,s,v,rng)
    for j in range(3+v):
        a=j*2.39996+((s['seed']%997)/997*TAU if genus=='Alisma' else 0);root=vec((math.cos(a)*h*.12,0,math.sin(a)*h*.12));tip=root+vec((math.cos(a)*h*.10,h*.8,math.sin(a)*h*.10))
        m.cyl(root,tip,h*.009,fol,0,5)
        shape='arrow' if form in('arrowhead','bog-arum') else 'trifoliate' if form=='bogbean' else 'pinnate' if form in('cream-panicle','water-fern','white-umbel') else 'heart' if form in('lizard-tail','yellow-cup','thalia','golden-club','pickerel') else 'oval'
        if genus=='Ranunculus':shape='lance'
        if genus=='Nasturtium':shape='pinnate'
        if s['scientificName'] in('Alisma canaliculatum','Alisma lanceolatum'):shape='lance'
        for k in range(3):
            base=root+(tip-root)*(k*.18+.12);d=(math.cos(a+k*2),.55,math.sin(a+k*2));end=base+norm(d)*h*.22
            size_factor=.45 if form in('bog-arum','thalia','pickerel') else .38 if s['scientificName']=='Sagittaria latifolia' else .30
            m.cyl(base,end,h*.004,fol,0,4);leaf(m,end,d,h*size_factor,shape,fol)
        if form=='water-fern':continue
        if form in('bog-arum','golden-club'):
            blossom(m,tip,h*.12,'spathe','E8DBA2' if 'americanus' in s['scientificName'] else 'EEEADA',petals=1)
        elif form in('pickerel','loosestrife','pink-spike','lizard-tail','thalia'):
            for k in range(6):
                p=tip+vec((math.sin(k*2.4)*h*.025,h*k*.024,math.cos(k*2.4)*h*.025));m.cyl(tip,p,h*.003,fol,0,4)
                blossom(m,p,h*.026,'flat','E8E5D4' if form=='lizard-tail' else 'C4B0D0',petals=5)
        elif form in('water-plantain','cream-panicle','white-umbel','pink-umbel'):
            for k in range(10):
                b=k*2.4;q=tip+vec((math.cos(b)*h*.15,h*(k%3)*.045,math.sin(b)*h*.15));m.cyl(tip,q,h*.003,fol,0,4)
                blossom(m,q,h*.025,'flat','E4C4D4' if form=='pink-umbel' else 'EEE8DB',petals=3 if form=='water-plantain' else 5)
        elif form in('mint','gold-buttons'):blossom(m,tip,h*.055,'pom','D0B5CF' if form=='mint' else 'E1CD80',petals=5)
        else:blossom(m,tip,h*.11 if form=='yellow-cup' else h*.065,'cup' if form=='yellow-cup' else 'flat','E9D486' if form in('yellow-cup','water-poppy') else 'B6CBDE' if form=='blue-stars' else 'E3B8C9' if form=='pink-stars' else 'EEE9DF',petals=3 if form in('arrowhead','water-poppy') else 4 if genus in('Veronica','Nasturtium') else 5)

def floating(m,s,v,rng):
    form=s['form'];h=s['height']*(1+.1*v);fol=GREEN;surface=.14 if h<.3 else .22
    m.anchor('water-surface',(0,surface,0),kind='waterline-reference')
    if form=='floating-grass':
        for j in range(3+v):
            p=vec((-.3,surface,(j-1)*.12));points=[p+vec((k*.14,math.sin(k*1.3)*.015,math.sin(k*1.7)*.03)) for k in range(6)]
            m.line(points,.006,GREEN,0,sides=5)
            for k,q in enumerate(points):grass_blade(m,q,((k%2)*2-1,.3,.3),max(.12,h*.6),.012,GREEN)
        return
    tiny=form in('duckweed','watermeal','azolla','salvinia');n=(26 if tiny else 4)+v*(12 if tiny else 2)
    radius=.23 if tiny else .40 if form not in('victoria','prickly-pad') else .95
    for j in range(n):
        a=j*2.39996;rr=radius*math.sqrt((j+.3)/n);p=vec((math.cos(a)*rr,surface,math.sin(a)*rr))
        r=.023 if form=='watermeal' else .045 if tiny else .22 if form not in('victoria','prickly-pad') else .48
        if form in('water-lettuce','water-soldier','water-chestnut','water-hyacinth','azolla'):
            for k in range(7 if form!='azolla' else 5):
                b=k*TAU/7;d=vec((math.cos(b),.18 if form!='water-soldier' else .8,math.sin(b)))
                end=p+norm(d)*r*.35;m.cyl(p,end,r*.06,fol,0,4)
                if form in('water-chestnut','water-hyacinth'):m.ell((p+end)/2,(r*.17,r*.23,r*.17),tint(fol,1.05),0,rings=3,sides=6)
                leaf(m,end,d,r*1.6,'sword' if form=='water-soldier' else 'heart' if form in('water-chestnut','water-hyacinth') else 'oval',fol)
        elif form=='water-clover':leaf(m,p,(math.cos(a),.08,math.sin(a)),r,'fourleaf',fol)
        elif form=='salvinia':
            for sign in(-1,1):pad(m,p+vec((sign*r*.55,0,0)),r*.6,fol)
        else:pad(m,p,r,fol,notch=form in('waterlily','spatterdock','frogbit'),rim=form=='victoria',prickly=form=='prickly-pad')
        root=p-vec((0,surface*(.7+.22*rng.random()),0))
        if form!='watermeal':m.cyl(root,p,max(.001,r*.035),'C4B797',0,4)
        if (tiny and form!='watermeal') or form in('frogbit','water-hyacinth','water-lettuce','salvinia'):
            for k in range(2):lance(m,root,p-vec((r*.18*(k*2-1),surface*.95,r*.1)),r*.013,'B7AD91',r*.007)
        if form=='lotus':
            raised=p+vec((0,h*.65,0));m.cyl(root,raised,r*.04,fol,0,5);pad(m,raised,r*1.15,fol)
        if form=='banana-plant':
            for k in range(4):m.ell(root+vec(((k-1.5)*r*.2,r*.2,0)),(r*.09,r*.35,r*.09),'C4CAA1',0,rings=3,sides=6)
    if form in('lotus','waterlily','spatterdock','victoria','prickly-pad','fringed-water','frogbit','water-hyacinth','water-poppy','water-hawthorn'):
        for j in range(2+v):
            p=vec(((-.2+j*.18),surface+h*(.75 if form=='lotus' else .2),.02));m.cyl((p[0],surface*.15,0),p,.007,fol,0,4)
            color='AEC0DE' if any(x in s['scientificName'] for x in('caerulea','nouchali','crassipes')) else 'E7D180' if form in('spatterdock','fringed-water','water-poppy') or 'lutea' in s['scientificName'] or 'mexicana' in s['scientificName'] else 'EDE8DD' if form=='water-hawthorn' else 'E9CFD6'
            blossom(m,p,.11 if form in('lotus','victoria') else .075 if form=='waterlily' else .045,'double' if form in('waterlily','lotus','victoria') else 'cup' if form=='spatterdock' else 'fringed' if form=='fringed-water' else 'flat',color,petals=10 if form in('waterlily','lotus','victoria') else 3 if form=='water-poppy' else 5)

def lattice_leaf(m,p,d,length,width,color):
    p=vec(p);d,u,n=basis(d)
    def q(t,f):return p+d*length*t+u*width*math.sin(math.pi*(.02+.96*t))*f+n*length*.08*math.sin(t*math.pi)
    for f in(-1,-.5,0,.5,1):m.line([q(t,f) for t in np.linspace(0,1,9)],length*.004,color,0,sides=4)
    for t in np.linspace(.08,.92,8):m.cyl(q(t,-1),q(t,1),length*.004,color,0,4)

def submerged(m,s,v,rng):
    h=s['height']*(1+.1*v);form=s['form'];fol='A4BC9D'
    if form in('red-stem','crinkled-rosette') and any(x in s['scientificName'] for x in('Ludwigia','Rotala','wendtii')):fol='B5A797'
    rosette=form in('ribbon','java-fern','anubias','sword-rosette','crinkled-rosette','wavy-rosette','lattice-rosette')
    if rosette:
        for cl in range(2+v):
            root=vec(((cl-.5)*h*.35,0,math.sin(cl*2.4)*h*.1));m.cyl(root,root+vec((.1*h,.03*h,0)),h*.025,'B7A88D',0,6)
            for j in range(7+v):
                a=j*2.39996;d=(math.cos(a)*.4,.9,math.sin(a)*.4);length=h*(.65+.3*rng.random())
                if form=='lattice-rosette':lattice_leaf(m,root,d,length,h*.13,fol)
                elif form=='anubias':
                    p=root+norm(d)*h*.35;m.cyl(root,p,h*.015,fol,0,5);leaf(m,p,d,h*.5,'large-oval',fol)
                else:ribbon(m,root,d,length,h*(.028 if form=='ribbon' else .10 if form in('crinkled-rosette','wavy-rosette') else .07),fol,twist=1.8 if 'spiralis' in s['scientificName'] else .5,wave=.24 if form in('crinkled-rosette','wavy-rosette') else .06)
        return
    for j in range(4+v*2):
        a=j*2.39996;root=vec((math.cos(a)*h*.18,0,math.sin(a)*h*.18));top=root+vec((math.cos(a)*h*.1,h*(.75+.2*rng.random()),math.sin(a)*h*.12));m.cyl(root,top,h*.007,fol,0,4)
        levels=6 if form!='aquatic-moss' else 5
        for k in range(1,levels+1):
            p=root+(top-root)*k/(levels+1);n=5 if form in('whorled','hornwort','feather-whorl','needle-whorl','mare-tail') else 2
            for f in range(n):
                b=f*TAU/n+k*.9;d=vec((math.cos(b),.2,math.sin(b)));length=h*(.23 if form not in('pondweed','wavy-pondweed','clasp-pondweed') else .33)
                if form=='fanwort':
                    for ff in range(7):
                        dd=norm(d+vec((math.sin(b),0,-math.cos(b)))*(ff-3)*.25);lance(m,p,p+dd*length,h*.007,fol,h*.003)
                elif form in('feather-whorl','water-violet','divided-stem','water-crowfoot','aquatic-moss'):
                    leaf(m,p,d,length,'pinnate',fol)
                elif form in('hornwort','bladderwort','float-bladderwort'):
                    end=p+d*length;m.cyl(p,end,h*.002,fol,0,4)
                    for sign in(-1,1):lance(m,end,end+d*h*.08+vec((0,sign*h*.07,0)),h*.004,fol,h*.002)
                    if 'bladderwort' in form:m.ell(end,(h*.017,)*3,'C1C9A4',0,rings=2,sides=5)
                elif form=='wavy-pondweed':ribbon(m,p,d,length,h*.055,fol,wave=.33)
                else:leaf(m,p,d,length,'oval' if form in('pondweed','clasp-pondweed','opposite-stem','red-stem','starwort') else 'needle' if form in('fine-pondweed','naiad','needle-whorl') else 'lance',fol)
        if form in('water-violet','water-crowfoot'):
            blossom(m,top,h*.05,'flat','EAE6DD',petals=5)
        if form=='float-bladderwort':
            for f in range(6):
                b=f*TAU/6;end=top+vec((math.cos(b)*h*.25,0,math.sin(b)*h*.25));m.cyl(top,end,h*.025,'C6CCAD',0,6,r1=h*.012)

def build_plant(s,v):
    m=Asset(v);rng=np.random.default_rng(s['seed']+v*1877);g=s['groupNumber'];h=s['height']
    if s['form'] in('floating-grass','water-poppy','water-hawthorn'):
        floating(m,s,v,rng)
    elif s['form'] in('maize','cane'):reed(m,s,v,rng)
    elif g<=3:grass(m,s,v,rng)
    elif g==4 and s['form']=='pickerel':wet_forb(m,s,v,rng)
    elif g==4:reed(m,s,v,rng)
    elif g==5:wet_forb(m,s,v,rng)
    elif g==6:floating(m,s,v,rng)
    else:submerged(m,s,v,rng)
    m.anchor('planting-origin',(0,0,0),kind='placement-reference')
    if s['placement']=='underwater-root':m.anchor('submersion-reference',(0,h*1.25,0),kind='suggested-waterline-above-plant')
    return m,(max(3,h*5),max(3,h*5),max(.7,h*2.8))
