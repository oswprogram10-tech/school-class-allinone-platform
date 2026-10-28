"""Individually authored, facade-attached portals for the 51 generic-door models."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import json,math,copy,hashlib,struct,zipfile,argparse
import numpy as np
import build_phase4 as p4
import build_phase3 as p3
import build_phase2 as p2
b=p2.b;H=b.House;OUT=b.OUT;GAME=b.GAME;PROJECT=b.PROJECT
RUN=PROJECT/'.mece/runs/EW-LANDMARK-DOORS-20261028'
b.P.update({key:p2.hex_to_lin_rgba(value)for key,value in{'bronze':'#806448','walnut':'#71523D'}.items()})

# Every row is an authored design decision, rather than a style inferred from a name.
# kind, width, leaf height, surround, leaf material, canopy, preferred facade x, description.
DESIGNS={
'SKY-01':('trefoil',1.35,1.95,'silver','glassdeep','trefoil',0,'세 갈래 날개에 연결되는 금색 세로살 유리 로비'),
'SKY-02':('twist',1.30,1.90,'silver','blueframe','sloped',0,'회전 외피에 맞춘 비대칭 은색 유리 전실'),
'SKY-03':('tiered',1.45,1.90,'jade','glassdeep','stepped',0,'옥색 수평 처마와 층단 문틀'),
'SKY-04':('chevron',1.20,2.10,'silver','glassdeep','chevron',0,'테이퍼와 세로선을 잇는 긴 V형 유리문'),
'SKY-05':('faceted',1.60,1.95,'silver','glassdeep','faceted',0,'석조 기단에 붙는 다면 스테인리스 로비'),
'SKY-06':('deco',1.50,2.00,'cream','door','stepped',0,'석재 층단과 청동 세로살의 아르데코 입구'),
'SKY-07':('fan',1.35,2.05,'silver','glassdeep','fan',0,'은색 방사형 상인방과 금속 양개문'),
'SKY-08':('star',1.45,1.95,'silver','blueframe','faceted',3.5,'오른쪽 별형 탑의 기하학 유리 전실'),
'SKY-09':('pointed',1.25,2.05,'silver','glassdeep','chevron',0,'뾰족한 유리 단면과 삼각 상부 프레임'),
'SKY-10':('hex',1.35,1.90,'silver','glassdeep','round',0,'둥근 외피에 끼워지는 육각 유리 현관'),
'SKY-11':('sloped',1.40,1.90,'silver','blueframe','sloped',0,'쐐기형 본체와 같은 경사 캐노피'),
'SKY-12':('diagonal',1.35,1.95,'white','glassdeep','faceted',0,'중국은행 대각 프레임을 잇는 X형 문살'),
'SKY-13':('rect',1.50,1.85,'silver','blueframe','flat',0,'판형 저층부에 밀착한 넓은 금속 양개문'),
'SKY-14':('tiered',1.40,1.90,'silver','glassdeep','stepped',0,'후퇴층을 축약한 삼단 금속 처마'),
'SKY-15':('asym',1.25,1.90,'white','blueframe','sloped',0,'회전 모서리와 이어지는 비대칭 흰 현관'),
'SKY-16':('twist',1.30,1.85,'white','glassdeep','wave',0,'비틀린 층판을 따르는 휜 흰 캐노피'),
'SKY-17':('wave',1.40,1.85,'white','glassdeep','wave',0,'물결 발코니와 이어지는 얇은 곡선 문두'),
'SKY-18':('pixel',1.35,1.85,'silver','glassdeep','pixel',0,'픽셀 홈과 같은 사각 층단 입구'),
'SKY-19':('blade',1.30,2.00,'cream','blueframe','sloped',0,'큰 석재 절삭면을 잇는 두꺼운 곡선 문틀'),
'SKY-20':('flare',1.40,1.95,'silver','glassdeep','flare',0,'아래로 벌어진 기둥과 유리 양개문'),
'SKY-21':('offset',1.40,1.85,'white','blueframe','offset',0,'엇갈린 두 장의 층판 캐노피'),
'SKY-22':('boat',1.65,1.90,'cream','glassdeep','boat',0,'중앙 호텔 탑에 붙는 밝은 곡선 로비'),
'SKY-23':('diagonal',1.45,1.90,'silver','glassdeep','faceted',3.25,'오른쪽 경사 탑에 붙인 대각 격자 입구'),
'SKY-24':('bow',1.50,1.95,'silver','blueframe','bow',0,'활형 평면을 잇는 삼각 격자 곡면 현관'),
'TWR-02':('round',1.30,1.85,'white','blueframe','round',0,'기존 원형 탑 기단에 붙는 흰 로비'),
'TWR-03':('lattice',1.45,1.95,'white','blueframe','faceted',0,'삼각 격자 다리에 연결하는 유리 전실'),
'TWR-05':('taper',1.35,1.90,'white','glassdeep','flare',0,'콘크리트 축의 테이퍼를 잇는 로비 문틀'),
'TWR-06':('radial',1.50,1.85,'pearl','glassdeep','round',0,'구체의 색과 방사선으로 꾸민 기단 현관'),
'TWR-07':('lattice',1.45,1.90,'white','blueframe','wave',0,'비틀린 격자와 이어지는 곡선 유리 전실'),
'CUL-01':('shell',1.75,1.85,'white','blueframe','shell',-3.2,'공연장 기단에 붙는 작은 돛형 캐노피'),
'CUL-02':('ribbon',1.65,1.90,'silver','glassdeep','wave',0,'금속 곡면 매스를 잇는 리본형 유리 입구'),
'CUL-04':('flow',1.75,1.90,'white','blueframe','wave',0,'흰 지붕의 흐름을 이어받은 부드러운 문두'),
'CUL-05':('petal',1.50,1.95,'white','door','petal',0,'꽃잎과 닮은 뾰족한 흰 석재 입구'),
'CUL-06':('ellipse',1.50,1.80,'silver','glassdeep','ellipse',0,'토러스 아래쪽 외피에 맞춘 타원 문틀'),
'CUL-07':('weave',1.85,1.90,'silver','glassdeep','weave',0,'경기장 외벽 격자와 겹쳐 연결한 넓은 게이트'),
'CUL-08':('bubble',1.65,1.85,'white','blueframe','bubble',0,'다각형 거품 패널로 둘러싼 유리 양개문'),
'CUL-09':('brickarch',1.65,1.90,'brick','door','arch',0,'벽돌 기단의 둥근 아치와 청동색 문'),
'CUL-10':('timber',1.75,1.90,'lightwood','glassdeep','flat',0,'목재 세로살과 얇은 처마를 잇는 입구'),
'CUL-11':('flow',1.75,1.85,'silver','blueframe','wave',0,'은빛 곡면에 매립하는 둥근 테두리 현관'),
'CUL-12':('discs',1.70,1.90,'sand','door','discs',0,'사막장미 원반 세 장이 교차하는 입구'),
'HER-01':('persian',1.65,2.15,'marble','door','pointed',0,'대칭 대리석 첨두 아치와 짙은 목재 양개문'),
'HER-03':('classical',1.50,2.00,'cream','door','pediment',0,'주랑 안쪽 본당 외벽의 청동문과 고전식 문틀'),
'HER-05':('byzantine',1.65,2.10,'brick','wood','arch',0,'벽돌과 밝은 석재 띠의 깊은 둥근 아치'),
'HER-06':('onion',1.45,2.05,'brick','wood','pointed',0,'붉은 벽돌과 흰 아치 띠의 성당 문'),
'HER-07':('gothic',1.55,2.15,'cream','wood','pointed',3.8,'오른쪽 성채 본관 석벽에 붙는 첨두 아치 목재문'),
'HER-08':('gothic',1.50,2.10,'stone','wood','pointed',0,'수도원 석재 부벽과 이어지는 고딕 문틀'),
'HER-13':('organic',1.65,2.10,'sand','door','branch',0,'가지처럼 갈라지는 돌기둥과 유기적 문두'),
'HER-14':('khmer',1.55,1.95,'stone','wood','stepped',0,'층단 기단에 맞춘 돌 상인방과 격자 목재문'),
'INF-04':('dome',1.65,1.90,'silver','blueframe','round',0,'돔의 격자와 이어지는 곡선 유리 전실'),
'INF-05':('wing',1.75,1.85,'white','blueframe','shell',0,'나비형 지붕을 축약한 날개 캐노피'),
'INF-06':('ribs',1.85,2.05,'white','glassdeep','ribs',0,'역사 지붕과 이어지는 반복 흰 리브 현관'),
}

def points(h):return np.asarray([pp for ts in h.mesh.tris.values()for t in ts for pp in t[:3]])
def offset(h):
    pp=points(h);lo=pp.min(0);hi=pp.max(0);return np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2])

def raw(cid,phase,suppress=True):
    fn={1:b.BUILDERS,2:p2.BUILDERS,3:p3.BUILDERS,4:p4.BUILDERS}[phase][cid];saved=b.door
    if suppress:b.door=lambda *args,**kwargs:None
    try:
        result=fn()
        if suppress and cid=='HER-07':
            legacy=H();legacy.arch(0,1.5,5.0,1.5,.7,'stone',.25,.4);keys={tri_key(t)for ts in legacy.mesh.tris.values()for t in ts}
            for mat,ts in result[0].mesh.tris.items():result[0].mesh.tris[mat]=[t for t in ts if tri_key(t)not in keys]
        return result
    finally:b.door=saved

def previous_offset(row):
    cid=row['candidateId'];phase=row['phase'];h,_,_=raw(cid,phase,False)
    if phase>1:
        hi=points(h).max(0);entry_z={'HER-01':3.61,'HER-03':3.25}.get(cid,float(hi[2])+.025)
        if phase==2 and(cid.startswith('TWR')or cid=='SKY-23'):h.box(0,.16,entry_z*.52,1.7,1.95,max(.5,entry_z),'white')
        if phase>=3 and cid=='TWR-03':h.box(0,.16,hi[2]*.52,1.7,1.95,max(.5,float(hi[2])),'white')
        b.door(h,entry_z)
    return offset(h)

def tri_key(tri):return tuple(sorted(np.asarray(v,dtype='<f4').tobytes()for v in tri[:3]))
def original_triangles(row):
    with zipfile.ZipFile(RUN/'before-landmarks64.zip')as z:raw=z.read(row['glb'])
    size=struct.unpack_from('<I',raw,12)[0];d=json.loads(raw[20:20+size]);binary=raw[28+size:]
    def acc(i):
        a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];n={'VEC3':3,'VEC4':4,'SCALAR':1}[a['type']];dt={5126:'<f4',5123:'<u2',5125:'<u4'}[a['componentType']]
        return np.frombuffer(binary,dtype=dt,count=a['count']*n,offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(a['count'],n)
    result=Counter()
    for m in d['meshes']:
        for prim in m['primitives']:
            pos=acc(prim['attributes']['POSITION'])
            for ii in acc(prim['indices']).reshape(-1,3):result[tri_key([pos[i]for i in ii])]+=1
    return result

def old_door_centre(row):
    cid=row['candidateId'];phase=row['phase'];h,_,_=raw(cid,phase)
    if phase==1:z={'SKY-01':3.64,'SKY-04':2.10,'SKY-13':1.43,'SKY-15':1.72}[cid]
    else:z={'HER-01':3.61,'HER-03':3.25}.get(cid,float(points(h).max(0)[2])+.025)
    return(np.asarray([0,.86,z+.10])-previous_offset(row)).tolist()

def body_proof(h,row):
    off=previous_offset(row);old=original_triangles(row);new=Counter();n=0
    for ts in h.mesh.tris.values():
        for t in ts:
            if np.linalg.norm(np.cross(np.subtract(t[1],t[0]),np.subtract(t[2],t[0])))<=1e-9:continue
            key=tri_key([np.asarray(v)-off for v in t[:3]]);new[key]+=1;n+=1
    matched=sum((new&old).values());assert matched==n,(row['candidateId'],'raw body differs from original GLB',n-matched,n)
    return {'unchangedSourceBodyTriangles':n,'matchedOriginalBodyTriangles':matched,'sourceToPreviousOffset':off.tolist()}

def hit_z(triangles,x,y):
    # Intersect a line parallel to Z using barycentric coordinates in the XY projection.
    a=triangles[:,0];u=triangles[:,1]-a;v=triangles[:,2]-a;det=u[:,0]*v[:,1]-u[:,1]*v[:,0]
    good=np.abs(det)>1e-10;aa=a[good];uu=u[good];vv=v[good];dd=det[good]
    qx=x-aa[:,0];qy=y-aa[:,1];s=(qx*vv[:,1]-qy*vv[:,0])/dd;t=(uu[:,0]*qy-uu[:,1]*qx)/dd;inside=(s>=-1e-7)&(t>=-1e-7)&(s+t<=1+1e-7)
    zz=aa[:,2]+s*uu[:,2]+t*vv[:,2];return float(zz[inside].max())if inside.any()else None

def clipped(h,lo,hi):
    result=H()
    for mat,ts in h.mesh.tris.items():
        for a,bb,c,n,col in ts:
            poly=[np.asarray(v,dtype=float)for v in(a,bb,c)]
            for axis in range(3):
                for limit,sign in((lo[axis],1),(hi[axis],-1)):
                    if not poly:break
                    output=[]
                    for aa,bbb in zip(poly,poly[1:]+poly[:1]):
                        da=(aa[axis]-limit)*sign;db=(bbb[axis]-limit)*sign
                        if da>=-1e-8:output.append(aa)
                        if(da>=0)!=(db>=0):output.append(aa+(bbb-aa)*da/(da-db))
                    poly=output
            for i in range(1,len(poly)-1):
                if np.linalg.norm(np.cross(poly[i]-poly[0],poly[i+1]-poly[0]))>1e-9:result.mesh.add_tri(mat,tuple(poly[0]),tuple(poly[i]),tuple(poly[i+1]),col)
    return result

def portal(h,cid):
    kind,w,hh,frame,leaf,canopy,cx,label=DESIGNS[cid];tri=np.asarray([t[:3]for ts in h.mesh.tris.values()for t in ts]);witness=[]
    if leaf=='wood':leaf='walnut'
    if leaf=='door':leaf='bronze'if kind in('deco','fan','classical','persian','petal','brickarch')else'walnut'
    ys=[.34,.65,1.05,1.5,1.85]
    if cid=='SKY-11':ys +=[2.45,2.60]
    if cid=='HER-08':ys +=[2.22]
    if cid=='INF-06':ys +=[5.35,5.40]
    for xx in(cx-w*.38,cx,cx+w*.38):
        for yy in ys:
            z=hit_z(tri,xx,yy)
            if z is not None:witness.append([float(xx),yy,z])
    assert witness,(cid,'no above-foundation attachment surface')
    # Use the front-side cluster; a deep courtyard/recess need not stretch the whole portal.
    clusters=[[v for v in witness if z-.70<=v[2]<=z+.04]for z in sorted({v[2]for v in witness},reverse=True)]
    contacts=max(clusters,key=lambda group:(len(group),max(v[2]for v in group)))
    front=max(v[2]for v in contacts);rear=min(v[2]for v in contacts)-.14
    if max(v[1]for v in contacts)-min(v[1]for v in contacts)<hh*.55:
        rear=min(rear,min(v[2]for v in witness)-.14)
    if cid in('CUL-12','TWR-07'):
        projected=clipped(h,[cx-w*.90,.18,-100],[cx+w*.90,hh+.48,100])
        front=max(front,float(points(projected)[:,2].max())+.09)
    front+=.12
    depth=front-rear;cy=.18;wall=hh+.22
    if cid=='SKY-11':wall=2.50
    if cid=='INF-06':wall=5.30
    h.box(cx,cy,(front+rear)/2,w+.36,wall,depth,'blueframe'if cid in('INF-06','TWR-07')else frame,2)
    if cid=='INF-06':
        for yy in(2.65,3.55,4.45):h.box(cx,yy,front+.022,w+.10,.035,.040,'white',2)
        for xx in(-w*.27,w*.27):h.box(cx+xx,cy+hh,front+.022,.035,wall-hh,.04,'white',2)
    # The dark glass/wood panel stands a few centimetres proud of its structural surround.
    leafz=front+.035
    h.box(cx,cy+.07,leafz,w,hh,.055,leaf,2 if leaf in('glassdeep','blueframe')else 1)
    for s in(-1,1):
        h.box(cx+s*(w/2+.105),cy,front+.04,.15,wall+.04,.15,frame,2)
        h.box(cx+s*.16,cy+hh*.40,front+.105,.025,.40,.035,'ochre'if kind in('deco','fan','classical','persian')else'silver',1)
    h.box(cx,cy+.07,front+.073,.045,hh,.045,frame,2)
    h.box(cx,cy-.015,front+.01,w+.47,.055,.34,frame,2)
    # Door leaf rhythms are chosen for the architecture, independent of the canopy type.
    if kind in('deco','fan','tiered','classical','timber','khmer','persian','gothic','onion','byzantine'):
        n=7 if kind in('timber','khmer')else 5
        for xx in np.linspace(-w*.43,w*.43,n):h.box(cx+float(xx),cy+.12,front+.074,.025,hh-.12,.035,'lightwood'if leaf in('walnut','bronze')else frame,1)
    elif kind in('diagonal','lattice','weave','bow','faceted','star'):
        for s in(-1,1):h.beam((cx+s*w*.45,cy+.12,front+.09),(cx-s*w*.45,cy+hh-.05,front+.09),.026,frame,4)
    elif kind in('bubble','hex'):
        for xx in(-w*.25,w*.25):
            ring=[(cx+xx+.23*math.cos(a),cy+hh*.55+.31*math.sin(a),front+.09)for a in np.linspace(0,math.tau,6,endpoint=False)];b.band_ring(h,ring,.022,frame)
    else:
        h.box(cx,cy+hh*.72,front+.073,w,.035,.04,frame,2)
    # Distinct silhouettes at the lintel / canopy. All remain joined to the surround.
    top=cy+wall+.04;left=cx-(w+.48)/2;right=cx+(w+.48)/2;back=rear;forward=front+.30
    if canopy in('pointed','petal','branch'):
        tip=top+.25;spring=cy+hh*.73;outline=[]
        for s in(-1,1):
            chain=[]
            for t in np.linspace(0,1,15):
                xx=cx+s*(w/2+.09)*(1-t*t);yy=spring+(tip-spring)*t;chain.append((xx,yy,front+.11))
            for a,bb in zip(chain,chain[1:]):h.beam(a,bb,.06,frame,5)
            outline.append(chain)
        panel=outline[0]+list(reversed(outline[1]))
        centre=(cx,(spring+tip)*.5,front+.072)
        for a,bb in zip(panel,panel[1:]+panel[:1]):b.face(h,[centre,(a[0],a[1],front+.072),(bb[0],bb[1],front+.072)],leaf,(0,0,1),1)
        if canopy=='petal':
            for z in(rear,front+.25):
                b.face(h,[(left,top,z),(cx,top+.63,z),(right,top,z)],'white',(0,0,1 if z>front else-1),2)
        if canopy=='branch':
            for s in(-1,1):h.beam((cx+s*w*.63,cy,front+.08),(cx+s*w*.34,top+.30,front+.08),.075,frame,5)
    elif canopy in('arch','round','ellipse','bubble'):
        rise=.24 if canopy=='ellipse'else.42
        h.arch(cx,top-.15,front+.08,w+.36,rise,frame,.09,max(.20,depth))
        if canopy=='round':
            ring=[(cx+(w+.65)*.5*math.cos(a),top-.02,(front+rear)/2+(depth+.58)*.5*math.sin(a))for a in np.linspace(0,math.tau,24,endpoint=False)];b.band_ring(h,ring,.07,frame)
    elif canopy=='fan':
        for a in np.linspace(0,math.pi,9):h.beam((cx,top-.08,front+.12),(cx+(w/2+.18)*math.cos(a),top-.08+.50*math.sin(a),front+.12),.035,frame,4)
        h.arch(cx,top-.08,front+.12,w+.35,.50,frame,.08,depth+.20)
    elif canopy in('stepped','pixel','offset'):
        for i in range(3):
            shift=(i-1)*.13 if canopy in('offset','pixel')else 0
            h.box(cx+shift,top+i*.10,(front+rear)/2,w+.66-i*.20,.075,depth+.38-i*.06,frame,2)
    elif canopy in('wave','bow','boat','trefoil'):
        for i in range(20):
            x0=left+(right-left)*i/20;x1=left+(right-left)*(i+1)/20
            def yy(x):return top+.17*math.cos((x-cx)/(right-left)*math.tau)+(.08*math.sin((x-cx)*6)if canopy=='trefoil'else 0)
            b.face(h,[(x0,yy(x0),back),(x1,yy(x1),back),(x1,yy(x1),forward),(x0,yy(x0),forward)],frame,(0,1,0),2)
            h.beam((x0,yy(x0),forward),(x1,yy(x1),forward),.035,frame,4)
    elif canopy=='discs':
        for dx,tilt in[(-.40,.40),(0,-.15),(.42,-.42)]:p4.disc(h,(cx+dx,top+.16,(front+rear)/2),.65,tilt,.8,thickness=.08,c='sand')
    elif canopy in('shell','ribs'):
        if canopy=='shell':p3.shell_patch(h,cx,(front+rear)/2,(w+.48)/2,max(.7,depth+.7),.48,top-.20,'white',0)
        else:
            for z in np.linspace(rear,front+.38,5):
                chain=[(cx+(w/2+.20)*math.cos(a),top-.24+.56*math.sin(a),float(z))for a in np.linspace(0,math.pi,13)]
                for a,bb in zip(chain,chain[1:]):h.beam(a,bb,.04,'white',5)
    elif canopy=='weave':
        h.box(cx,top,(front+rear)/2,w+.70,.10,depth+.50,frame,2)
        for s in(-1,1):h.beam((left,cy+.3,front+.13),(right,top+.20+s*.18,front+.13),.046,frame,5)
    elif canopy=='pediment':
        b.poly_extrude(h,[(left,top),(right,top),(cx,top+.40)],rear,front+.25,frame)
    elif canopy in('sloped','chevron','faceted','flare'):
        mid=top+.30 if canopy in('chevron','faceted')else top+.13
        b.face(h,[(left,top,back),(right,top+.20,back),(right,top+.20,forward),(cx,mid,forward),(left,top,forward)],frame,(0,1,0),2)
        for s in(-1,1):h.beam((cx+s*(w/2+.14),cy,front+.08),(cx+s*(w/2+(.25 if canopy=='flare'else.14)),top,front+.08),.04,frame,4)
    else:h.box(cx,top,(rear+front)/2,w+.60,.10,depth+.48,frame,2)
    return {'styleId':cid.lower()+'-'+kind,'description':label,'kind':kind,'canopy':canopy,'surround':frame,'leafMaterial':leaf,'leafWidth':w,'leafHeight':hh,'rawDoorCentre':[cx,cy+hh/2,leafz+.04],'rawPortalBounds':{'min':[cx-(w+.36)/2,cy,rear],'max':[cx+(w+.36)/2,cy+wall,front]},'rawBodyContacts':contacts,'separationBefore':None,'attachmentMethod':'above-foundation body triangle intersection inside overlapping structural portal volume; no bounding-slab door placement'}

def create(cid):
    baseline=json.loads((RUN/'baseline.json').read_text(encoding='utf-8'));old=next(x for x in baseline['landmarkRows']if x['candidateId']==cid);h,structure,probes=raw(cid,old['phase']);proof=body_proof(h,old)
    entry=portal(h,cid);off=offset(h);entry['doorCentre']=(np.asarray(entry.pop('rawDoorCentre'))-off).tolist();bounds=entry.pop('rawPortalBounds');entry['portalBounds']={k:(np.asarray(v)-off).tolist()for k,v in bounds.items()};entry['bodyContacts']=[(np.asarray(v)-off).tolist()for v in entry.pop('rawBodyContacts')];entry['bodyProof']={**proof,'sourceToCurrentOffset':off.tolist()};entry['previousDoorCentre']=old_door_centre(old)
    entrance={'x':round(entry['doorCentre'][0],5),'y':0,'z':round(entry['doorCentre'][2]+.12,5),'side':'+Z','source':'individual facade-attached portal'}
    for probe in probes:probe['origin']=(np.asarray(probe['origin'])-off).tolist()
    h.entrance=(entrance['x']+off[0],0,entrance['z']+off[2]);h.finalize()
    row=copy.deepcopy(old);row.update(entrance=entrance,entryDesign=entry,openingProbes=probes,reviewStatus='individual attached doorway ready for user review')
    meta={'assetId':old['assetId'],'koreanName':old['koreanName'],'englishName':old['englishName'],'category':'building','housing':{'sourceCandidateId':cid,'phase':old['phase'],'group':'랜드마크 · '+old['group'],'createdDate':'2026-10-28','entrance':entrance,'interiorType':old['interiorType'],'recommendedDisplayScale':old.get('recommendedDisplayScale',1),'collisionRecommendation':old['collisionRecommendation'],'source':'original authored mesh; no third-party model or texture','sourceReferences':old['sourceReferences'],'sourceScope':old['sourceScope'],'landmarkStructure':structure,'entryDesign':entry,'generatorRevision':'landmark-individual-doors-r1','designStatus':'stylized game adaptation, not a measured historic entrance reconstruction','functionStatus':'common single-floor interior from ground approach; exterior stairs/upper floors unchanged'}}
    meta['colorTreatment']='opaque pastel PBR and linear vertex colours; raised individual doorway framing'
    file=OUT/old['glb'];extras,nbytes=p2.export_glb(h.mesh,str(file),meta,copy.deepcopy(b.MATERIALS));geometry=np.asarray([v for mat in sorted(h.mesh.tris)for t in h.mesh.tris[mat]for v in t[:3]],dtype='<f4').tobytes()
    row.update(dimensionsGameUnits=extras['nominalDimensionsGameUnits'],triangles=extras['triangleCount'],bytes=nbytes,fileSHA256=hashlib.sha256(file.read_bytes()).hexdigest(),geometrySHA256=hashlib.sha256(geometry).hexdigest())
    assert row['triangles']<=20000,(cid,row['triangles'])
    file.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    for key,yaw,pitch in[('preview',.6 if cid=='SKY-23'else-.6,.34 if cid.startswith(('SKY','TWR'))else.55),('sidePreview',-math.pi/2,.1),('rearPreview',2.5,.65)]:b.render(h,OUT/row[key],640,yaw=yaw,pitch=pitch)
    # Close-up includes adjacent source body, exposing any actual doorway gap.
    centre=np.asarray(entry['doorCentre']);bound=entry['portalBounds'];radius=max(2.3,(bound['max'][0]-bound['min'][0])*1.25)
    close=clipped(h,[centre[0]-radius,0,centre[2]-max(2.0,radius)],[centre[0]+radius,4.0,centre[2]+.7])
    b.render(close,file.parent/'entry-closeup.png',720,yaw=-.45,pitch=.28)
    design=file.parent/'DESIGN.md';text=design.read_text(encoding='utf-8').split('\n\n## 개별 출입구 보강')[0];text+='\n\n## 개별 출입구 보강 · 2026-10-28\n\n'+entry['description']+' · '+entry['canopy']+' 캐노피. 문은 바닥판 경계가 아닌 실제 본체 외벽에 붙였다. 본체와 맞물리는 전실/문틀 접촉점을 기록했다. 실측 원형 입구의 복원이 아닌 게임용 해석이며 공통 단층 실내 연결을 유지한다.\n';design.write_text(text,encoding='utf-8')
    print(cid+' attached '+str(len(entry['bodyContacts']))+' contacts / '+str(row['triangles'])+' tris',flush=True);return row

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--only',nargs='*');ap.add_argument('--workers',type=int,default=4);args=ap.parse_args();assert(RUN/'baseline.json').is_file();baseline=json.loads((RUN/'baseline.json').read_text(encoding='utf-8'))
    assert len(DESIGNS)==51
    with ProcessPoolExecutor(max_workers=args.workers)as pool:list(pool.map(create,args.only or DESIGNS))
    rows=[]
    for old in baseline['landmarkRows']:
        row=json.loads((OUT/old['glb']).with_suffix('.asset.json').read_text(encoding='utf-8'));row['phase']=old['phase'];rows.append(row)
    for phase in(2,3,4):
        subset=[x for x in rows if x['phase']==phase];(OUT/f'phase{phase}-manifest.json').write_text(json.dumps({'count':len(subset),'phase':phase,'assets':subset},ensure_ascii=False,indent=2),encoding='utf-8')
    (RUN/'entry-designs.json').write_text(json.dumps({'redesigned':51,'retainedAttachedVestibule':['CUL-03'],'openStructuresPreserved':12,'assets':[{'candidateId':x['candidateId'],'name':x['koreanName'],'entryDesign':x.get('entryDesign')}for x in rows if x['interiorType']!='none']},ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
