"""132 character/mascot types, two original static GLBs each."""
import argparse,csv,json,shutil,sys,zipfile
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from asset_paths import collection,ASSET_LIBRARY
from character132_parts import Person,body,headgear
from character132_props import prop,wearable
from character132_profiles import profile
from character132_mascots import mascot
from world_common import Asset,export_glb,validate_glb,render,font
from plant_geometry import read_mesh,geometry_hash
from collection_io import patch,digest,publish,review as generic_review,read_rows
from review_furniture_anchors import hits

PARENT=collection('characters');OUT=PARENT/'expansion-132x2'
TITLE='인물·마스코트 132유형 × 2변형 · 264 GLB'
VARIANTS=['기본 역할·휴대형','활동·안내형']
MATS=[{'name':n,'alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':r}} for n,r in [('SkinClothesAndHair',.88),('EquipmentAndFrames',.73),('FaceAndPaleDetails',.79)]]

def catalog():
    p=PARENT/'character-expansion-plan-132.json'
    if not p.exists():p=Path(__file__).parent/'character-expansion-plan-132.json'
    data=json.loads(p.read_text(encoding='utf-8'))
    return [{**r,'characterKind':r['kind'],'koreanName':r['name'],'scientificName':r['slug'].replace('-',' '),'form':r['slug'],
        'kind':'character','variantCount':2,'placement':'ground'} for r in data['types']]

def model_for(s,v):
    m=Person(s['number'],v);config={};body_height=None
    if s['number']<=126:
        config=profile(s['number'],v)
        hands=body(m,config['wear'],config['pose'],(s['number']+v*2)%4)
        headgear(m,config['headgear']);wearable(m,config['secondary']);prop(m,config['primary'],hands,config['pose'])
        if s['groupNumber']==1:body_height=[1.04,1.21,1.43,1.56,1.68,1.74][s['number']-1]+(-.015 if not v else .025)
        elif s['number']==23:body_height=1.56+v*.04
        else:body_height=1.69+(s['number']%5)*.018+(-.012 if not v else .022)
        leg_factor={1:.68,2:.83,3:.95}.get(s['number'],1.0)
        head_xy={1:(.92,.88),2:(.85,.81),3:(.80,.75)}.get(s['number'],(.74,.70))
        scale=body_height/(1.52+(1.733-1.52)*head_xy[1]-.90*(1-leg_factor))
        if leg_factor<1:m.feature('어린이의 짧은 다리·큰 상대 머리 비율')
    else:
        mascot(m,s['number']-127);scale=1.0;leg_factor=1.0
        config={'wear':'fictional-mascot','headgear':'integrated','primary':'integrated','secondary':'integrated','pose':'role-pose'}
    def transform(p):
        q=np.asarray(p,dtype=float).copy()
        if s['number']<=126:
            # Smooth shared deformation keeps hair, hats, eyes, eyewear, high hands
            # and their reference nodes aligned while reducing chibi proportions.
            weight=float(np.clip((q[1]-1.34)/.09,0,1));hx,hy=head_xy
            q[0]*=1-weight*(1-hx);q[2]*=1-weight*(1-hx)
            q[1]+=weight*(1-hy)*(1.52-q[1])
        q[1]=q[1]*leg_factor if q[1]<=.90 else q[1]-.90*(1-leg_factor)
        return q*scale
    original=m.tris;m.tris={}
    for mat,ts in original.items():
        for t in ts:m.add_tri(mat,*(transform(p) for p in t[:3]),t[4])
    for a in m.anchors.values():
        a['position']=transform(a['position']).tolist()
        for key in('axis','forward','normal'):
            if key in a:a[key]=np.asarray(a[key]).tolist()
    pts=np.asarray([p for ts in m.tris.values() for t in ts for p in t[:3]])
    m.anchor('front-direction',(0,.05,float(pts[:,2].max())),kind='orientation-reference',forward=[0,0,1])
    m.finish((3,3,3));assert m.fit_scale==1,(s['number'],m.fit_scale)
    m.notes=['Original static low-poly character. +Y up, +Z front. Raw EduWorld game units; no meter conversion.',
        'No skeleton, skinning, animation, speech, NPC AI, player controls or runtime equipment switching.',
        'Grounded bounding-box centre pivot. Use feet and individual foot nodes for actual ground contact, not the centre of an overhanging prop.',
        'Headwear, hair, equipment and a posed limb can extend beyond the nominal body height. Preview images auto-fit each model.']
    m.config=config;m.body_height=body_height
    return m

def create(s,v):
    m=model_for(s,v);tri=sum(len(ts) for ts in m.tris.values());assert 40<=tri<20000,(s['number'],tri)
    folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-c132-{s['slug']}-{v+1:03d}-v1";glb=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    export_glb(m,str(glb),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],
        'category':'character','colorTreatment':'bright opaque low-poly linear vertex colours; no external textures'},MATS)
    meta=patch(glb,{'createdDate':'2026-10-26','catalogNumber':s['number'],'variant':v+1,'variantName':VARIANTS[v],
        'frontAxis':'+Z','anchors':m.anchors,'regions':m.regions,'designFeatures':m.design,'roleConfiguration':m.config,
        'nominalBodyHeightGameUnits':m.body_height,'requestedEnvelopeGameUnitsXYZ':[3,3,3],'appliedScale':m.fit_scale,
        'source':'Original procedural character geometry; bundled source; no third-party model, texture or real institutional logo',
        'placementNotes':m.notes,'animation':'none; static posed mesh','rigging':'none; anchor nodes are references, not a skeleton',
        'collisionRecommendation':'Host-supplied simple body hull; props and extended arms can be separate bounds'},TITLE)
    check=validate_glb(glb);actual,_=read_mesh(glb);render(actual,png,width=640,yaw=-35,pitch=18)
    row={**s,'status':'generated','newGLBCreated':True,'variant':v+1,'variantName':VARIANTS[v],
        'assetId':aid,'glb':glb.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'nominalBodyHeightGameUnits':m.body_height,
        'triangles':tri,'bytes':glb.stat().st_size,'frontAxis':'+Z','anchors':m.anchors,'regions':m.regions,
        'designFeatures':m.design,'roleConfiguration':m.config,'visualSignature':' · '.join(m.design),'notes':m.notes,
        'appliedScale':m.fit_scale,'geometrySHA256':geometry_hash(actual),'fileSHA256':digest(glb),'validation':check}
    glb.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d}-{v+1} {s['slug']} {tri:,} tris",flush=True);return row

def review(out,rows,types):
    generic_review(out,rows,types);assert len(rows)==264 and len(types)==132
    anchor_checks=[];unexpected=[];expected=[]
    for r in rows:
        mesh,doc=read_mesh(out/r['glb']);meta=doc['asset']['extras'];assert meta['frontAxis']=='+Z'
        triangles=np.asarray([t[:3] for ts in mesh.tris.values() for t in ts]);vertices=triangles.reshape(-1,3)
        for key in('grip.left','grip.right','feet','eye.left','eye.right'):assert key in r['anchors'],(r['number'],key)
        for key,a in r['anchors'].items():
            point=np.asarray(a['position']);assert np.isfinite(point).all()
            if a.get('kind')=='hand-grip-reference':
                distance=float(np.linalg.norm(vertices-point,axis=1).min());assert distance<.085,(r['number'],key,distance)
                anchor_checks.append({'number':r['number'],'variant':r['variant'],'anchor':key,'nearestMeshVertex':distance})
            if a.get('kind')=='ground-contact':assert abs(point[1])<1e-6,(r['number'],key,point.tolist())
        config=r['roleConfiguration'];occlusionAllowed=(config['headgear'] in('diver','swim') or (config['primary'] in('camera','videocamera') and r['variant']==2))
        for key in('eye.left','eye.right'):
            p=np.asarray(r['anchors'][key]['position'])+[0,0,.0005]
            hit=hits(triangles,p,[0,0,1])
            if hit:
                (expected if occlusionAllowed else unexpected).append({'number':r['number'],'variant':r['variant'],'eye':key,'nearestOccluder':float(hit[0])})
        a=r['anchors']['front-direction'];assert a['forward']==[0,0,1]
        assert abs(a['position'][2]-meta['boundingBoxGameUnits']['max'][2])<5.1e-5
    (out/'character-anchor-review.json').write_text(json.dumps({'allPassed':not unexpected,'handReferencesChecked':len(anchor_checks),
        'handChecks':anchor_checks,'unexpectedFaceOcclusions':unexpected,'intendedEyewearOrCameraOcclusions':expected,
        'method':'Exported GLB node positions: hands near actual mesh, feet on ground, +Z front marker; forward ray from pupil references detects hair/hat/prop occlusion. Opaque diving/swim goggles and raised cameras may intentionally cover eyes.'},ensure_ascii=False,indent=2),encoding='utf-8')
    assert not unexpected,unexpected
    data=json.loads((out/'validation.json').read_text(encoding='utf-8'));data.update({'frontAxis':'+Z','groupCount':22,'perType':2,
        'semanticChecks':'132 requested type numbers, 2 distinct variants each, 264 unique meshes, 528 hand references, actual foot references, +Z facing; eye/occlusion checks in character-anchor-review.json',
        'limitations':'Representative visual inspection; static posed geometry only. No skeleton, skin weights, gait, NPC AI or runtime gameplay validation.'})
    (out/'validation.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def scale_sheet(rows):
    m=Asset();m.box((0,.9,0),(.10,1.8,.10),'CCAE87');offset=.5
    for number in[1,2,3,4,6,8,15,24,49,103,113,127,128,130,131,132]:
        r=next(r for r in rows if r['number']==number and r['variant']==1);part,_=read_mesh(OUT/r['glb']);w=r['dimensionsGameUnits']['width']
        offset+=w/2+.09;m.merge(part,(offset,0,0));offset+=w/2+.11
    render(m,OUT/'scale-review.png',width=3200,yaw=0,pitch=8)
    with Image.open(OUT/'scale-review.png') as im:
        arr=np.asarray(im);ys,_=np.where(np.any(abs(arr.astype(float)-[242,239,231])>18,axis=2));crop=im.crop((0,max(0,int(ys.min())-20),im.width,min(im.height,int(ys.max())+20)))
        canvas=Image.new('RGB',(3200,crop.height+70),'#f2efe7');canvas.paste(crop,(0,65));ImageDraw.Draw(canvas).text((20,14),'동일 축척 · 왼쪽 기준 막대 1.8 게임 단위 · 모자·도구 높이는 몸 높이와 별도',font=font(30),fill='#344b63');canvas.save(OUT/'scale-review.png')

def finalise(types):
    text='''# 인물·마스코트 132유형 × 2변형 = 264 GLB

앞서 정리한 22분류 132유형 전체를 기본 역할·휴대형과 활동·안내형으로 제작했습니다. 사람 역할 126유형 × 2 = 252개, 독자 창작 마스코트 6유형 × 2 = 12개입니다. 기존 12개 인물 모델은 보존합니다.

- +Y 위, +Z 정면, 원시 게임 단위. 새 이동 수단의 -Z 기준과 다릅니다. 임의 미터 환산이나 전체 일괄 크기 맞춤을 하지 않습니다.
- 몸 높이는 유아 약 1.0부터 성인 약 1.7–1.8 단위입니다. 머리 장비·손에 든 도구·올린 팔은 실제 메시 높이에 별도로 포함됩니다. 모든 역할을 같은 키·같은 포즈로 만들지 않습니다.
- 밝은 저폴리곤, 큰 의상 색면, 작게 단순화한 얼굴·손·머리카락·장비이며 외부 이미지 텍스처나 기관 로고를 사용하지 않습니다.
- 역할마다 의상·모자·명찰·손 도구·가방을 구분하고 두 변형은 자세, 장비 또는 형태를 바꿉니다. 머리·피부·체형을 특정 직업의 고정 성별이나 민족 속성으로 분류하지 않습니다.
- grip.left/right, feet, 개별 발 접지점(사람), head(사람), eye.left/right, interaction 등의 실제 GLB 기준 노드를 제공합니다. 기준 노드는 움직이는 뼈대가 아닙니다.
- 손 소품은 손·의상·끈에 연결합니다. 눈 앞의 머리카락·모자·소품은 별도로 확인하고, 잠수/수영 고글과 올린 카메라처럼 의도한 가림을 구분합니다.
- 모두 정적 메시입니다. 뼈대·스키닝·걷기·말하기·NPC AI·상호작용·플레이어 조작은 포함하지 않습니다. 정적 관절 모습이 애니메이션 리그를 의미하지 않습니다.
- 개별 PNG는 화면 맞춤 확대입니다. 실제 크기는 치수 및 동일 축척 비교를 확인하세요. 비교 시트 22개에 264개 전체가 들어 있습니다.
- source에 절차적 제작 원본 및 유형 JSON을 포함합니다. Python 3 + NumPy + Pillow로 재생성합니다. asset_paths.py에서 출력할 게임 폴더를 지정합니다.
'''
    files=['build_character132.py','character132_parts.py','character132_props.py','character132_profiles.py','character132_mascots.py','asset_paths.py','collection_io.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py','review_furniture_anchors.py']
    rows=publish(OUT,types,TITLE,text,files,review_fn=review);scale_sheet(rows)
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'));manifest.update({'groupCount':22,'variantsPerType':2,'humanModelCount':252,'mascotModelCount':12,'frontAxis':'+Z','existingModelsPreserved':12})
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    page=(OUT/'gallery.html').read_text(encoding='utf-8').replace('수생식물의 water-surface 노드를 게임의 물 높이에 맞추면 매달린 뿌리가 물속에 들어갑니다. 식생·가구의 실제 상호작용 및 물리·바람은 게임에서 연결합니다.','+Z 정면의 정적 인물입니다. 모자·장비 높이와 실제 몸 높이를 구분하세요. 뼈대·애니메이션·NPC 행동은 게임에서 연결합니다.').replace('번호·이름·학명·형태 검색','번호·이름·역할·소품 검색').replace('../../world-expansion-gallery.html','../../world-expansion-gallery.html')
    (OUT/'gallery.html').write_text(page,encoding='utf-8')
    p=PARENT/'character-expansion-plan-132.json';plan=json.loads(p.read_text(encoding='utf-8'));plan['newGLBCreated']=True
    plan['rules']=[r.replace('현재 목록은 제작 제안이며 새 GLB를 만들지 않습니다.','이 목록의 모든 유형을 2변형씩 정적 GLB로 제작했습니다.') for r in plan['rules']]
    plan['production']={'status':'created','modelCount':264,'variantsPerType':2,'frontAxis':'+Z','gallery':'expansion-132x2/gallery.html','manifest':'expansion-132x2/manifest.json'}
    for r in plan['types']:
        r['newGLBCreated']=True;r['status']='generated-2-variants';r['createdGLBs']=['expansion-132x2/'+a['glb'] for a in rows if a['number']==r['number']]
    p.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8');shutil.copy2(p,OUT/'source/character-expansion-plan-132.json')
    with (PARENT/'character-expansion-plan-132.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(plan['types'][0]));w.writeheader()
        for r in plan['types']:w.writerow({**r,'existingReferences':' | '.join(r['existingReferences']),'createdGLBs':' | '.join(r['createdGLBs'])})
    md=PARENT/'character-expansion-plan-132.md';s=md.read_text(encoding='utf-8').replace('새로운 GLB나 애니메이션은 제작하지 않은 목록입니다.','이 목록의 모든 유형을 2변형씩 추가 제작했습니다. [새 GLB 264개 갤러리](expansion-132x2/gallery.html)를 확인하세요. 애니메이션은 포함하지 않습니다.')
    s=s.replace('현재 목록은 제작 제안이며 새 GLB를 만들지 않습니다.','이 목록의 모든 유형을 2변형씩 정적 GLB로 제작했습니다.')
    md.write_text(s,encoding='utf-8')
    index={'assetCount':276,'collections':[{'name':'기존 인물 12개','assetCount':12,'manifest':'manifest.json'},{'name':TITLE,'assetCount':264,'typeCount':132,'frontAxis':'+Z','manifest':'expansion-132x2/manifest.json','gallery':'expansion-132x2/gallery.html'}]}
    (PARENT/'characters-library-index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
    archive=Path(__file__).resolve().parents[2]/'eduworld-characters-132types-264models-v1.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(OUT.rglob('*')):
            if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('draft-'):z.write(f,'characters-132x2/'+f.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None and sum(n.endswith('.glb') for n in z.namelist())==264
    archive.with_suffix('.zip.sha256').write_text(digest(archive)+'  '+archive.name+'\n',encoding='ascii')
    print(json.dumps({'gallery':str(OUT/'gallery.html'),'zip':str(archive),'assetCount':264,'triangles':manifest['totalTriangles'],'glbBytes':manifest['totalGLBBytes']},ensure_ascii=False),flush=True)

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--workers',type=int,default=3);p.add_argument('--geometry-check',action='store_true');p.add_argument('--publish-only',action='store_true');p.add_argument('--skip-existing',action='store_true');a=p.parse_args();types=catalog()
    if a.geometry_check:
        for s in types:
            for v in range(2):
                m=model_for(s,v);print(s['number'],v+1,sum(len(ts) for ts in m.tris.values()),flush=True)
        return
    if not a.publish_only:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            jobs=[(s,v) for s in types if not a.numbers or s['number'] in a.numbers for v in range(2)]
            if a.skip_existing:jobs=[(s,v) for s,v in jobs if not list((OUT/f"{s['number']:03d}-{s['slug']}").glob(f'*-{v+1:03d}-v1.asset.json'))]
            fs=[pool.submit(create,s,v) for s,v in jobs]
            for f in as_completed(fs):f.result()
    if a.publish_only or not a.numbers:finalise(types)

if __name__=='__main__':main()
