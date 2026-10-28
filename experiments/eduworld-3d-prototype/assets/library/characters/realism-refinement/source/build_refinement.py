"""Canonical 448-model refinement; preserves all published paths and asset IDs.

Run from the game root. Uses the existing local character and animal generators,
including their corrected shared geometry. No downloaded meshes or dependencies.
"""
import argparse,csv,hashlib,json,math,sys,time,zipfile
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[5];LIB=ROOT/'assets/library'
OUT=Path(__file__).resolve().parents[1]
RUN=ROOT.parents[1]/'.mece/runs/EW-PEOPLE-ANIMALS-20261027'
CS=LIB/'characters/expansion-132x2/source';AS=LIB/'animals/expansion-160/source'
sys.path[:0]=[str(CS),str(AS)]
import build_character132 as characters
import build_animal160 as animals
from world_common import Asset,export_glb,validate_glb,render,font
from collection_io import patch,digest
from plant_geometry import read_mesh,geometry_hash

REV='2026-10-27-anatomy-r2'
SOURCES=[
 ('곤충 가슴의 여섯 다리','https://australian.museum/learn/animals/insects/'),
 ('곤충 가슴·날개 구조','https://genent.cals.ncsu.edu/bug-bytes/thorax/'),
 ('조류 머리·깃·부리 식별 참고','https://www.allaboutbirds.org/guide/Great_Tit/id'),
 ('왜가리류 목과 다리 참고','https://mdc.mo.gov/discover-nature/field-guide/great-blue-heron'),
 ('말류 체형과 발 참고','https://www.nationalzoo.si.edu/animals/przewalskis-horse'),
 ('큰고양이 체형 참고','https://www.nationalzoo.si.edu/animals/lion'),
 ('치타 체형과 발 참고','https://nationalzoo.si.edu/animals/cheetah')]

def inventory():
    jobs=[]
    for group,sub in [('characters',''),('characters','expansion-132x2'),('animals',''),('animals','expansion-160')]:
        folder=LIB/group/sub;data=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
        for row in data['assets']:
            glb=(folder/row['glb']) if sub else (LIB/row['glb'])
            jobs.append({'group':group,'sub':sub,'row':row,'path':glb.relative_to(ROOT).as_posix(),'folder':folder.relative_to(ROOT).as_posix()})
    assert len(jobs)==448 and len({j['path'] for j in jobs})==448
    return jobs

def map_model(job):
    r=job['row'];v=r['variant']-1
    if job['group']=='characters':
        if job['sub']:
            spec=next(s for s in characters.catalog() if s['number']==r['number']);m=characters.model_for(spec,v)
        else:
            slug=r['slug'];num={'student':3,'teacher':7,'occupationnpc':[15,66,80][v] if slug=='occupationnpc' else 3,'mascot':127+v}[slug]
            spec=next(s for s in characters.catalog() if s['number']==num)
            original=characters.profile
            if slug in('student','teacher'):
                cfg={'wear':'shirt' if slug=='student' else 'suit','headgear':'none','primary':'book' if slug=='student' and v==2 else 'map' if slug=='teacher' and v==1 else 'none','secondary':'schoolbag' if slug=='student' else 'badge','pose':'both' if v==2 or (slug=='teacher' and v==1) else 'single'}
                characters.profile=lambda *_:cfg
            try:m=characters.model_for(spec,v%2)
            finally:characters.profile=original
            # Keep the older models' identities and distinct proportions.
            transform(m,lambda p:p*np.array([1.025,.974+.009*v,1.025]))
        if r['slug']=='mascot' or r['number']>=127:
            m.feature('마스코트 고유 형태 유지·둥근 손발·분절 팔 연결 보강')
        else:m.feature('연령별 머리 비율·둥근 어깨·가늘어지는 팔다리·다섯 손가락과 둥근 신발')
    else:
        if job['sub']:num=r['number']
        else:num={'farmanimal':[1,2,3],'forestanimal':[11,33,25],'bird':[71,66,81],'aquaticlife':[113,97,129]}[r['slug']][v]
        spec=next(s for s in animals.catalog() if s['number']==num);m=animals.model_for(spec)
        if not job['sub']:transform(m,lambda p:p*np.array([1.018,1.0+.012*(v-1),.974]))
        m.feature('연속 곡면 목·꼬리·분절 연결과 작은 눈·분류별 몸 비율 보강')
        if m.anatomy.get('faceStyleRevision'):
            if m.anatomy.get('faceEyeCountRepresented',0):m.feature('종별 눈 위치·겹눈을 살린 작은 반사점과 부드러운 얼굴')
            else:m.feature('사람 얼굴 추가 없이 표면·윤곽을 부드럽게 정리')
        if getattr(m,'leg_posture',None):
            label={'columnar-standing':'곧은 기둥형 지지 다리','ungulate-standing':'발굽동물의 곧은 서 있는 지지축',
                   'digitigrade-standing':'완만한 앞다리·뒷다리 관절선','folded-hind-rest':'몸 아래에 접힌 뒷다리·앞으로 놓인 뒷발',
                   'compact-rest':'낮은 몸의 짧은 휴식 자세','low-standing':'길고 낮은 몸의 짧은 지지 다리',
                   'plantigrade-standing':'완만한 발바닥 지지 자세'}[m.leg_posture]
            m.feature(label)
    # Rebuild normals after every deformation; remove numerically tiny facets.
    transform(m,lambda p:p)
    m.finish((40,40,40) if job['group']=='animals' else (4,4,4))
    # Semantic contact nodes use the actual exported lowest surface.
    for a in m.anchors.values():
        if a.get('kind') in ('ground-contact','substrate-contact','bounds-pivot-reference'):a['position'][1]=0.
    pts=vertices(m);hi=pts.max(0)
    if 'front-direction' in m.anchors:m.anchors['front-direction']['position'][2]=float(hi[2])
    return m

def vertices(m):return np.asarray([p for ts in m.tris.values() for t in ts for p in t[:3]])

def transform(m,fn):
    old=m.tris;m.tris={}
    for mat,ts in old.items():
        for t in ts:
            p=[np.asarray(fn(np.asarray(p,dtype=float))) for p in t[:3]]
            if np.linalg.norm(np.cross(p[1]-p[0],p[2]-p[0]))>1.1e-10:m.add_tri(mat,*p,t[4])
    for a in m.anchors.values():a['position']=fn(np.asarray(a['position'],dtype=float)).tolist()
    for region in m.regions:
        for k in ('min','max'):
            if k in region:region[k]=fn(np.asarray(region[k],dtype=float)).tolist()

def preview(m,path,yaw=-35,pitch=18,width=640):
    factor=max(1.,1.5/float(np.ptp(vertices(m),axis=0).max()));part=Asset();part.merge(m,scale=(factor,)*3)
    temp=path.with_name('.refine-'+hashlib.sha256(path.name.encode()).hexdigest()[:12]+'.png')
    render(part,temp,width=width,yaw=yaw,pitch=pitch)
    for attempt in range(4):
        try:temp.replace(path);break
        except OSError:
            if attempt==3:raise
            time.sleep(.3)

def create(job):
    r=job['row'].copy();p=ROOT/job['path'];m=map_model(job)
    old_doc=json.loads(p.read_bytes()[20:20+int.from_bytes(p.read_bytes()[12:16],'little')]);oldmeta=old_doc['asset']['extras']
    mats=characters.MATS if job['group']=='characters' else animals.MATS
    export_glb(m,str(p),{'assetId':r['assetId'],'koreanName':r['koreanName'],'englishName':r.get('scientificName',r.get('englishName',r['slug'])),'category':'character' if job['group']=='characters' else 'animal','colorTreatment':'opaque linear vertex colours, pale details depth tested; no image textures'},mats)
    extra={k:v for k,v in oldmeta.items() if k not in ('triangleCount','boundingBoxGameUnits','nominalDimensionsGameUnits','anchors','regions','nominalBodyHeightGameUnits','designFeatures')}
    extra.update({'assetId':r['assetId'],'anchors':m.anchors,'regions':m.regions,'frontAxis':'+Z','designFeatures':m.design,'refinementRevision':REV,
        'requestedEnvelopeGameUnitsXYZ':[40,40,40] if job['group']=='animals' else [4,4,4],
        'source':'Original procedural mesh; bundled character/animal source and realism-refinement/source/build_refinement.py',
        'animation':'none; static mesh','rigging':'none; reference nodes only','placementNotes':m.notes})
    if hasattr(m,'anatomy'):extra.update({'anatomy':m.anatomy,'placement':m.placement_mode,'recommendedDisplayScale':m.display_scale})
    if hasattr(m,'body_height'):extra['nominalBodyHeightGameUnits']=m.body_height
    meta=patch(p,extra,'EduWorld people and animals anatomical refinement r2')
    # Bounds and dimensions must be the new mesh's values, never inherited values.
    actual,doc=read_mesh(p);check=validate_glb(p)
    png=p.with_name(p.stem+'-preview.png');side=p.with_name(p.stem+'-side.png')
    pitch=27 if job['group']=='animals' and r.get('number',0)>=129 else 18
    preview(actual,png,pitch=pitch);preview(actual,side,yaw=-90,pitch=8)
    relative_base=ROOT/job['folder'] if job['sub'] else LIB
    r.update({'glb':p.relative_to(relative_base).as_posix(),'preview':png.relative_to(relative_base).as_posix(),'sidePreview':side.relative_to(relative_base).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'triangles':meta['triangleCount'],'bytes':p.stat().st_size,
        'anchors':m.anchors,'regions':m.regions,'designFeatures':m.design,'visualSignature':' · '.join(m.design),'notes':m.notes,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':digest(p),'validation':check,'refinementRevision':REV,'frontAxis':'+Z'})
    if hasattr(m,'anatomy'):r.update({'anatomy':m.anatomy,'placement':m.placement_mode,'recommendedDisplayScale':m.display_scale})
    if hasattr(m,'body_height'):r['nominalBodyHeightGameUnits']=m.body_height
    if hasattr(m,'config'):r['roleConfiguration']=m.config
    p.with_suffix('.asset.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    return {**job,'row':r}

def audit_only():
    result=[]
    for j in inventory():
        m=map_model(j);v=vertices(m);result.append({'path':j['path'],'triangles':len(v)//3,'min':v.min(0).tolist(),'max':v.max(0).tolist()})
    (OUT/'geometry-plan.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'count':len(result),'maxTriangles':max(x['triangles'] for x in result)},ensure_ascii=False))

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--geometry-only',action='store_true');p.add_argument('--limit',type=int);p.add_argument('--group',choices=['characters','animals']);p.add_argument('--publish-only',action='store_true');p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    assert (RUN/'baseline.json').exists(),'Run prepare.py before refinement'
    if a.geometry_only:audit_only();return
    jobs=inventory()
    if not a.publish_only:
        if a.group:jobs=[j for j in jobs if j['group']==a.group]
        if a.limit:jobs=jobs[:a.limit]
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            for i,f in enumerate(as_completed([pool.submit(create,j) for j in jobs]),1):
                j=f.result()
                if i%16==0 or i==len(jobs):print(f'{i}/{len(jobs)} exported and read back',flush=True)
        if a.limit:return
    publish()

def publish():
    # Defined below with reports and review galleries.
    from publish_refinement import publish_all
    publish_all(inventory(),ROOT,LIB,OUT,RUN,SOURCES,REV)

if __name__=='__main__':main()
