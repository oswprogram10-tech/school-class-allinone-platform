"""Original static animal collection; output directly to deployable asset library."""
import argparse,csv,json,shutil,sys,zipfile,runpy
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from animal160_parts import Animal
from animal160_mammals import mammal
from animal160_birds import bird
from animal160_water import reptile,amphibian,fish,invertebrate
from animal160_small import arthropod
from asset_paths import collection,ASSET_LIBRARY
from world_common import Asset,export_glb,validate_glb,render,font
from plant_geometry import read_mesh,geometry_hash
from collection_io import patch,digest,publish,review as generic_review

PARENT=collection('animals');OUT=PARENT/'expansion-160';TITLE='동물 160유형 × 1개 · 160 GLB'
MATS=[{'name':n,'alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.86}} for n in('BodyAndCoat','ShellAndWings','EyesAndDetails')]

def catalog():
    data=json.loads((PARENT/'animal-expansion-plan-160.json').read_text(encoding='utf-8'))
    return [{**r,'scientificName':r['slug'].replace('-',' '),'form':r['slug'],'kind':'animal','variantCount':1} for r in data['modelTypes']]

def model_for(s):
    n=s['number'];m=(mammal(n) if n<=64 else bird(n) if n<=96 else reptile(n) if n<=104 else amphibian(n) if n<=112 else fish(n) if n<=128 else invertebrate(n) if n<=144 else arthropod(n))
    pts=np.asarray([p for ts in m.tris.values() for t in ts for p in t[:3]]);lo,hi=pts.min(0),pts.max(0);centre=(lo+hi)/2
    # Actual surfaces can be below the nominal construction plane because fins/toes have thickness.
    # Every ground reference follows the real lowest point, preserving x/z contact locations.
    for a in m.anchors.values():
        if a.get('kind')=='ground-contact':a['position'][1]=float(lo[1])
    m.ref('bounds-bottom',(centre[0],lo[1],centre[2]),'bounds-pivot-reference')
    if m.placement_mode=='underwater' and 'swim-centre' not in m.anchors:m.ref('swim-centre',centre,'swim-centre')
    if m.placement_mode=='substrate':m.ref('substrate-contact',(centre[0],lo[1],centre[2]),'substrate-contact')
    if m.placement_mode=='ground' and not any(a.get('kind')=='ground-contact' for a in m.anchors.values()):m.ref('ground-contact',(centre[0],lo[1],centre[2]),'ground-contact')
    m.ref('front-direction',(centre[0],centre[1],hi[2]),'orientation-reference',forward=[0,0,1])
    m.finish((40,40,12));assert m.fit_scale==1,(n,m.fit_scale)
    dims=hi-lo;m.display_scale=float(max(1,min(30,.30/float(max(dims)))))
    m.notes=['Original stylized low-poly animal; +Y up, +Z front (conventional for radial/attached forms). Raw EduWorld game units, not converted to meters.',
        'One static adult representative or one attached colony form. Common-name production types; not specimen-certified distinct species.',
        'No skeleton, skin weights, animation, gait, animal AI, swimming, flying or runtime collision. Reference nodes are not a rig.',
        'Bounding-box bottom pivot; use ground, waterline, swim, flight or hanging references for placement. Gallery previews auto-fit each model.',
        'Natural relative scale referenced to approximately 1.8-unit adult characters; stylized approximate proportions. Tiny animals remain tiny; recommendedDisplayScale is optional for observation.']
    return m

def create(s):
    m=model_for(s);tri=sum(len(ts) for ts in m.tris.values());assert 40<=tri<20000,(s['number'],tri)
    folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-a160-{s['slug']}-001-v1";glb=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    export_glb(m,str(glb),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],'category':'animal','colorTreatment':'bright opaque low-poly vertex colours; no external image textures'},MATS)
    meta=patch(glb,{'createdDate':'2026-10-26','catalogNumber':s['number'],'variant':1,'variantName':'단일 대표형','frontAxis':'+Z',
        'anchors':m.anchors,'regions':m.regions,'designFeatures':m.design,'anatomy':m.anatomy,'placement':m.placement_mode,
        'requestedEnvelopeGameUnitsXYZ':[40,12,40],'appliedScale':m.fit_scale,'recommendedDisplayScale':m.display_scale,
        'source':'Original procedural geometry in bundled source; no third-party meshes/textures',
        'placementNotes':m.notes,'animation':'none; static posed mesh','rigging':'none; reference nodes only',
        'biologicalFidelity':'Common-name representative morphology, stylized proportions and simplified appendages; not specimen-certified taxonomy',
        'collisionRecommendation':'Host supplied body hull; avoid blocking on tiny insects, feathers, whiskers or tentacles'},TITLE)
    check=validate_glb(glb);actual,_=read_mesh(glb);preview_render(actual,png,s['number'])
    row={**s,'status':'generated','newGLBCreated':True,'variant':1,'variantName':'단일 대표형','assetId':aid,'placement':m.placement_mode,
        'glb':glb.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],
        'triangles':tri,'bytes':glb.stat().st_size,'frontAxis':'+Z','anchors':m.anchors,'regions':m.regions,'notes':m.notes,
        'designFeatures':m.design,'anatomy':m.anatomy,'recommendedDisplayScale':m.display_scale,'appliedScale':m.fit_scale,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':digest(glb),'validation':check}
    glb.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d} {s['slug']} {tri:,} tris",flush=True);return row

def preview_render(actual,png,number):
    pts=np.asarray([p for ts in actual.tris.values() for t in ts for p in t[:3]]);factor=max(1,1.5/float(np.ptp(pts,axis=0).max()))
    # Scale a temporary render copy only, so the renderer's absolute minimum shadow stays proportional.
    preview=Asset();preview.merge(actual,scale=(factor,)*3)
    render(preview,png,width=640,yaw=-35,pitch=27 if number>=129 else 18)

def review(out,rows,types):
    generic_review(out,rows,types);assert len(rows)==160 and len(types)==160
    checks=[]
    for r in rows:
        n=r['number'];a=r['anatomy'];anchors=r['anchors'];m,doc=read_mesh(out/r['glb'])
        assert r['appliedScale']==1 and doc['asset']['extras']['frontAxis']=='+Z'
        for k,node in anchors.items():
            assert np.isfinite(node['position']).all()
            if node.get('kind') in('ground-contact','substrate-contact','bounds-pivot-reference'):assert abs(node['position'][1])<1e-6,(n,k,node)
        if 145<=n<=156:
            assert a['legCount']==6 and a['antennaCount']==2
            assert len([k for k in anchors if k.startswith('leg.')])==6
        if n in(157,158):assert a['walkingLegCount']==8 and len([k for k in anchors if k.startswith('walking-leg.')])==8
        if n==133:assert a['armCount']==8 and a['longTentacleCount']==0
        if n==134:assert a['armCount']==8 and a['longTentacleCount']==2
        if 57<=n<=61:assert a['tailFlukePlane']=='horizontal-XZ' and a['pectoralFinCount']==2
        if n==59:assert a['dorsalFinCount']==0
        if n==89:assert a['frontToesPerFoot']==2 and not a['rearToeRepresented']
        if 105<=n<=112:assert (a['frontDigitsPerFoot'],a['hindDigitsPerFoot'])==(4,5)
        if r['placement']=='underwater':assert 'swim-centre' in anchors
        if r['placement']=='water-surface':assert 'water-surface' in anchors
        if r['placement']=='flight':assert 'flight-centre' in anchors
        if r['placement']=='hanging':assert any(x.get('kind')=='hanging-grip' for x in anchors.values())
        checks.append({'number':n,'placement':r['placement'],'anatomy':a,'nodeCount':len(anchors),'status':'pass'})
    (out/'anatomy-placement-review.json').write_text(json.dumps({'allPassed':True,'checks':checks,'method':'Actual exported limb-reference node counts for adult insects/arachnids; generated appendage contract checks and placement nodes; visual sheets complement these structural checks. Semantic fields do not independently certify biology.'},ensure_ascii=False,indent=2),encoding='utf-8')
    data=json.loads((out/'validation.json').read_text(encoding='utf-8'));data.update({'groupCount':20,'variantsPerType':1,'frontAxis':'+Z','limitations':'Static stylized common-name animal representatives. Structural geometry and node checks plus visual sheets; no rig, animation, AI, runtime performance or specimen-level certification.'})
    (out/'validation.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def scale_sheets(rows):
    for label,numbers in[('land',[16,11,9,1,3,5,38,41,42]),('marine',[64,62,57,58,60,61]),('small',[149,153,145,147,151,105,135])]:
        m=Asset();m.box((0,.90,0),(.09,1.8,.09),'C9AF8C');offset=.35;labels=[]
        for n in numbers:
            r=next(a for a in rows if a['number']==n);part,_=read_mesh(OUT/r['glb']);w=r['dimensionsGameUnits']['width'];factor=10 if label=='small' else 1
            offset+=w*factor/2+.14;m.merge(part,(offset,0,0),scale=(factor,)*3);labels.append(r['koreanName']);offset+=w*factor/2+.14
        path=OUT/f'scale-{label}.png';render(m,path,width=2800,yaw=0,pitch=10)
        with Image.open(path) as im:
            arr=np.asarray(im);ys,_=np.where(np.any(abs(arr.astype(float)-[242,239,231])>18,axis=2));crop=im.crop((0,max(0,int(ys.min())-10),im.width,min(im.height,int(ys.max())+10)))
            canvas=Image.new('RGB',(2800,crop.height+85),'#f2efe7');canvas.paste(crop,(0,80));d=ImageDraw.Draw(canvas)
            d.text((15,10),'왼쪽 막대 1.8 게임 단위 · '+('작은 동물만 10배 확대' if label=='small' else '동물 동일 축척'),font=font(27),fill='#344b63')
            d.text((15,48),' → '.join(labels),font=font(22),fill='#61757a');canvas.save(path)

def finalise(types):
    readme='''# 동물 160유형 × 1개 = 160 GLB

기존 20분류 160유형 목록의 모든 항목을 한 개씩 추가 제작했습니다. 기존 동물 12개는 보존하며 총 동물 파일은 172개입니다. 160은 통용명·형태를 기준으로 한 제작 유형 수이며 엄밀한 생물학적 종 수가 아닙니다.

- 밝은 저폴리곤·불투명 정점색·외부 텍스처 없음. 색만 바꾼 복제가 아니라 몸 비율·귀·주둥이·뿔·꼬리·깃·날개·지느러미·팔·다리 구조를 구분합니다.
- +Y 위, +Z 앞. 불가사리·성게·해파리·산호 등 방사/부착 형태의 +Z는 편집기용 관례입니다. 원시 EduWorld 게임 단위이며 자동 미터 환산을 하지 않습니다.
- 사람 약 1.8 단위를 참조한 상대 크기입니다. 모든 동물을 같은 높이로 맞추지 않았습니다. 개별 미리보기는 자동 화면 맞춤이며 실제 크기는 사양과 scale-land/marine.png를 확인합니다.
- 작은 곤충도 작은 원래 수치를 보존합니다. recommendedDisplayScale은 확대 관찰용 제안이며 GLB에 적용되지 않았습니다. scale-small.png만 동물 10배 확대, 기준 막대 1.8은 그대로입니다.
- 육상은 접지, 수중은 swim-centre, 해달은 water-surface, 박쥐는 flight-centre, 나무늘보는 hanging-grip, 부착 동물은 substrate-contact 기준 노드를 제공합니다. 바닥 중심 피벗과 생태적 배치 기준은 별개입니다.
- 한 성체의 대표형이 기본이며 사자·공작·칠면조·장수풍뎅이 등은 수컷 대표형입니다. 산호는 단일 분지형 군체입니다. 광범위한 통용명은 하나의 대표 형태이며 모든 아종/성별/성장단계가 아닙니다.
- 여섯 곤충 다리, 여덟 거미 다리, 문어 여덟 팔, 오징어 여덟 팔과 긴 촉수 두 개, 고래의 수평 꼬리 등 큰 구조를 구분했습니다. 미세한 해부학·종 동정 정확도는 보증하지 않습니다.
- 정적 메시입니다. 뼈대·스키닝·걷기·날기·수영·AI·충돌 동작은 포함하지 않습니다. 기준 노드는 리그가 아닙니다.
- GLB·미리보기 PNG·개별 사양 JSON, 전체 목록 CSV/JSON, 14개 비교 시트, 세 축척 비교와 제작 원본을 제공합니다. GLB를 게임 라이브러리에 저장한 상태이며 편집기 목록 등록이나 라이브 배포를 실행하지 않습니다.

형태 참고: Smithsonian Ocean의 [두족류](https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives), AMNH의 [곤충 구조](https://www.amnh.org/explore/ology/entomology/what-is-entomology), Australian Museum의 [다지류 구분](https://australian.museum/learn/animals/centipedes/). 참고 문헌은 기본 구조 확인에 사용했으며 모델·이미지·텍스처를 복제하지 않았습니다.
'''
    files=['build_animal160.py','animal_face_style.py','animal160_parts.py','animal160_mammals.py','animal160_birds.py','animal160_water.py','animal160_small.py','review_animal160_visual.py','asset_paths.py','collection_io.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py']
    rows=publish(OUT,types,TITLE,readme,files,review_fn=review);scale_sheets(rows)
    runpy.run_path(str(Path(__file__).parent/'review_animal160_visual.py'),run_name='animal_visual_review')
    page=(OUT/'gallery.html').read_text(encoding='utf-8').replace('수생식물의 water-surface 노드를 게임의 물 높이에 맞추면 매달린 뿌리가 물속에 들어갑니다. 식생·가구의 실제 상호작용 및 물리·바람은 게임에서 연결합니다.','동물은 정적 대표형입니다. 개별 미리보기는 확대 맞춤이므로 크기는 치수와 축척 비교를 확인하세요. 수중·부유·비행·매달림 기준점은 사양에 있습니다.').replace('번호·이름·학명·형태 검색','번호·이름·영문 통용명·형태 검색')
    links='<p><a href="scale-land.png">육상 크기 비교</a> · <a href="scale-marine.png">해양 크기 비교</a> · <a href="scale-small.png">작은 동물 확대 비교</a> · <a href="README.md">제작 규칙</a></p>'
    page=page.replace('</header>',links+'</header>');(OUT/'gallery.html').write_text(page,encoding='utf-8')
    p=PARENT/'animal-expansion-plan-160.json';plan=json.loads(p.read_text(encoding='utf-8'));plan.update({'newGLBCreated':True,'scope':'160 original static GLBs created; no rig, animation, AI, registry entry or deployment.',
        'production':{'status':'created','assetCount':160,'variantsPerType':1,'gallery':'expansion-160/gallery.html','manifest':'expansion-160/manifest.json'}})
    for r in plan['modelTypes']:
        a=next(a for a in rows if a['number']==r['number']);r.update({'newGLBCreated':True,'status':'generated-single-representative','createdGLB':'expansion-160/'+a['glb'],'actualPlacement':a['placement']})
    p.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8');shutil.copy2(p,OUT/'source/animal-expansion-plan-160.json')
    with (PARENT/'animal-expansion-plan-160.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(plan['modelTypes'][0]));w.writeheader();w.writerows(plan['modelTypes'])
    md=PARENT/'animal-expansion-plan-160.md';body=md.read_text(encoding='utf-8');notice='> 제작 완료: 160유형을 각각 1개씩 정적 GLB로 추가했습니다. [160개 갤러리](expansion-160/gallery.html) · [제작 규칙](expansion-160/README.md). 아래 최초 제안의 미제작 표기는 제작 전 기록입니다.\n\n'
    if not body.startswith('> 제작 완료:'):md.write_text(notice+body,encoding='utf-8')
    (PARENT/'animals-library-index.json').write_text(json.dumps({'assetCount':172,'collections':[{'name':'기존 동물','assetCount':12,'manifest':'manifest.json'},{'name':TITLE,'typeCount':160,'assetCount':160,'manifest':'expansion-160/manifest.json','gallery':'expansion-160/gallery.html'}]},ensure_ascii=False,indent=2),encoding='utf-8')
    main=ASSET_LIBRARY/'world-expansion-gallery.html';text=main.read_text(encoding='utf-8')
    if 'animal160-expansion-link' not in text:main.write_text(text.replace('</header>','<p id="animal160-expansion-link"><a href="animals/expansion-160/gallery.html">동물 160유형 × 1개 · 새 GLB 160개 보기 →</a></p></header>'),encoding='utf-8')
    baseline=Path(__file__).parent/'animal160-original-hashes.json';saved=json.loads(baseline.read_text());assert len(saved)==12
    assert all(digest(PARENT/k)==v for k,v in saved.items());shutil.copy2(baseline,OUT/'source/animal160-original-hashes.json')
    report={'date':'2026-10-26','requestedTypes':160,'createdGLBs':160,'previews':len(list(OUT.glob('*/*-preview.png'))),
        'specifications':len(list(OUT.glob('*/*.asset.json'))),'uniqueGeometryCount':len({r['geometrySHA256'] for r in rows}),
        'triangleCount':sum(r['triangles'] for r in rows),'glbBytes':sum(r['bytes'] for r in rows),'existing12HashesPreserved':True,
        'placementCounts':{p:sum(r['placement']==p for r in rows) for p in sorted({r['placement'] for r in rows})},
        'visualReview':'All 160 reviewed through 20 readable group sheets. Corrections: flatter integrated coat markings, shorter legs/haunches on small and low mammals, tapered tail tufts, fish head/dorsal/round puffer profiles, four-toed arrangements on zygodactyl representatives, removed coincident mallard head, proportional preview-only shadows.',
        'notImplemented':['rigging','animation','animal AI','runtime collision','editor registry','live deployment']}
    (OUT/'production-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    archive=Path(__file__).resolve().parents[2]/'eduworld-animals-160types-160models-v1.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(OUT.rglob('*')):
            if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('draft-'):z.write(f,'animals-expansion-160/'+f.relative_to(OUT).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None and sum(n.endswith('.glb') for n in z.namelist())==160
    archive.with_suffix('.zip.sha256').write_text(digest(archive)+'  '+archive.name+'\n',encoding='ascii')
    print(json.dumps({'assetCount':160,'totalAnimalGLBs':172,'gallery':str(OUT/'gallery.html'),'zip':str(archive),'triangles':sum(r['triangles'] for r in rows),'glbBytes':sum(r['bytes'] for r in rows)},ensure_ascii=False),flush=True)

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--workers',type=int,default=3);p.add_argument('--geometry-check',action='store_true');p.add_argument('--publish-only',action='store_true');p.add_argument('--skip-existing',action='store_true');a=p.parse_args();types=catalog()
    baseline=Path(__file__).parent/'animal160-original-hashes.json'
    if not baseline.exists():baseline.write_text(json.dumps({p.name:digest(p) for p in sorted(PARENT.glob('*.glb'))},indent=2),encoding='utf-8')
    if a.geometry_check:
        for s in types:
            m=model_for(s);print(s['number'],s['slug'],sum(len(ts) for ts in m.tris.values()),flush=True)
        return
    if not a.publish_only:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            jobs=[s for s in types if not a.numbers or s['number'] in a.numbers]
            if a.skip_existing:jobs=[s for s in jobs if not list((OUT/f"{s['number']:03d}-{s['slug']}").glob('*.asset.json'))]
            for f in as_completed([pool.submit(create,s) for s in jobs]):f.result()
    if a.publish_only or not a.numbers:finalise(types)

if __name__=='__main__':main()
