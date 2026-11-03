"""Generate 96 vehicle subtypes x 3 original static variants in game assets."""
import argparse,json,sys,shutil,zipfile
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from asset_paths import collection,GAME_ASSETS
from vehicle96_parts import Vehicle
from vehicle96_road import HANDLERS as ROAD
from vehicle96_work import WORK_HANDLERS,logistics
from vehicle96_other import OTHER_HANDLERS
from world_common import Asset,render,export_glb,validate_glb,font
from collection_io import patch,digest,publish,review as generic_review,read_rows
from plant_geometry import read_mesh,geometry_hash

PARENT=collection('vehicles');OUT=PARENT/'expansion-96x3';TITLE='이동 수단 96유형 × 3변형 · 288 GLB'
HANDLERS=ROAD+WORK_HANDLERS+OTHER_HANDLERS+[logistics]
ENVELOPE=(12,16,8)
NAMES=['기본 차체·장비형','보강 프레임·확장형','다단 장비·운반형']
MATS=[{'name':name,'alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':rough}} for name,rough in [('PastelBody',.82),('FramesAndWheels',.72),('OpaqueWindowsAndDetails',.65)]]

def catalog():
    path=PARENT/'vehicle-expansion-plan-96.json'
    if not path.exists():path=Path(__file__).parent/'vehicle-expansion-plan-96.json'
    data=json.loads(path.read_text(encoding='utf-8'))
    return [{**r,'koreanName':r['name'],'scientificName':r['slug'].replace('-',' '),'form':r['slug'],
        'kind':'vehicle','variantCount':3,'placement':'water-surface' if r['groupNumber']==13 else 'flight-or-landing' if r['groupNumber']==14 else 'rail-reference' if r['groupNumber']==12 else 'ground'} for r in data['assets']]

def model_for(s,v):
    m=Vehicle(v);HANDLERS[s['groupNumber']-1](m,(s['number']-1)%6)
    pts=np.array([p for ts in m.tris.values() for t in ts for p in t[:3]])
    lo,hi=pts.min(0),pts.max(0)
    m.ref('front-direction',(0,float(lo[1]+.05),float(hi[2])),'orientation-reference',forward=[0,0,1])
    original=m.tris;m.tris={}
    # Half-turn about +Y preserves handedness and makes the nose point to -Z.
    for mat,ts in original.items():
        for t in ts:m.add_tri(mat,*(np.asarray(p)*[-1,1,-1] for p in t[:3]),t[4])
    for a in m.anchors.values():
        a['position']=(np.asarray(a['position'])*[-1,1,-1]).tolist()
        for field in('axis','forward','normal'):
            if field in a:a[field]=(np.asarray(a[field])*[-1,1,-1]).tolist()
    m.finish(ENVELOPE);assert m.fit_scale==1.,(s['number'],m.fit_scale)
    m.notes=['Original stylized static transport. +Y up, -Z front. Raw EduWorld game units, no meter conversion.',
        'Wheels, steering, doors, lights, rotors, booms, suspension, buoyancy and flight are static geometry; host supplies runtime behaviour.',
        'Grounded bounding-box centre pivot. Watercraft additionally provide waterline; rail/air types provide separate placement references.',
        'Opaque pale window colours; no external images, logos, CDN or downloaded mesh.']
    return m

def create(s,v):
    m=model_for(s,v);tri=sum(len(t) for t in m.tris.values());assert 40<=tri<20000,(s['number'],tri)
    folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-v96-{s['slug']}-{v+1:03d}-v1";glb=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    export_glb(m,str(glb),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],
        'category':'vehicle','colorTreatment':'bright opaque PBR with linear vertex colours; pale opaque glazing; no external textures'},MATS)
    meta=patch(glb,{'createdDate':'2026-10-26','catalogNumber':s['number'],'variant':v+1,'variantName':NAMES[v],
        'frontAxis':'-Z','anchors':m.anchors,'regions':m.regions,'designFeatures':m.design,
        'requestedEnvelopeGameUnitsXYZ':[12,8,16],'appliedScale':m.fit_scale,'placement':s['placement'],
        'placementNotes':m.notes,'source':'Original geometry in bundled source; no third-party mesh or texture',
        'animation':'none; static mesh','collisionRecommendation':'Host-supplied chassis/shape collision; keep wheels, cabins and lifting openings distinct.'},TITLE)
    check=validate_glb(glb);actual,doc=read_mesh(glb);render(actual,png,width=640,yaw=145,pitch=23)
    row={**s,'newGLBCreated':True,'status':'generated','variant':v+1,'variantName':NAMES[v],'visualSignature':' · '.join(m.design),'designFeatures':m.design,
        'assetId':aid,'glb':glb.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'triangles':tri,'bytes':glb.stat().st_size,
        'frontAxis':'-Z','anchors':m.anchors,'regions':m.regions,'notes':m.notes,'appliedScale':m.fit_scale,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':digest(glb),'validation':check}
    glb.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d}-{v+1} {s['slug']} {tri:,} tris",flush=True);return row

def review(out,rows,types):
    generic_review(out,rows,types)
    assert len(rows)==288 and len(types)==96
    for r in rows:
        _,doc=read_mesh(out/r['glb']);meta=doc['asset']['extras']
        assert meta['frontAxis']=='-Z' and r['frontAxis']=='-Z'
        a=r['anchors']['front-direction'];assert a['forward']==[0,0,-1]
        assert abs(a['position'][2]-meta['boundingBoxGameUnits']['min'][2])<5.1e-5
        assert r['appliedScale']==1
        if r['groupNumber']==13:assert r['anchors']['waterline']['kind']=='water-surface'
    result=json.loads((out/'validation.json').read_text(encoding='utf-8'))
    result.update({'frontAxis':'-Z','groupCount':16,'perType':3,'semanticChecks':'All 96 requested IDs, 16 groups, exactly 3 distinct meshes per type, 288 distinct geometry hashes, -Z nose reference, raw units/no fit scaling, waterline anchors on 18 boats',
        'limitations':'Representative visual inspection. No runtime game, physics, steering, rig, animation, real vehicle engineering or flight/buoyancy validation.'})
    (out/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

def scale_sheet(rows):
    m=Asset();m.box((0,.9,0),(.14,1.8,.14),'CCB392');offset=3.1
    # Existing building reference is a dimension block, not an additional asset.
    m.box((offset,2.92,0),(5.2,5.84,4.8),'DED7C8');offset+=3.4
    for number in[1,13,19,31,43,55,67,73,80,86,96]:
        r=next(r for r in rows if r['number']==number and r['variant']==1);part,_=read_mesh(OUT/r['glb']);d=r['dimensionsGameUnits']['depth']
        offset+=d/2+.18;m.merge(part,(offset,0,0),yaw=90);offset+=d/2+.30
    render(m,OUT/'scale-review.png',width=3600,yaw=0,pitch=14)
    with Image.open(OUT/'scale-review.png') as im:
        arr=np.asarray(im);ys,_=np.where(np.any(abs(arr.astype(float)-[242,239,231])>18,axis=2));crop=im.crop((0,max(0,int(ys.min())-22),im.width,min(im.height,int(ys.max())+22)))
        canvas=Image.new('RGB',(3600,crop.height+75),'#f2efe7');canvas.paste(crop,(0,70));d=ImageDraw.Draw(canvas)
        d.text((20,15),'동일 축척 측면 비교 · 왼쪽 인물 막대 1.8 · 건물 기준 블록 5.2 × 4.8 × 5.84 게임 단위',font=font(31),fill='#344b63');canvas.save(OUT/'scale-review.png')

def finalise(types):
    for path in OUT.glob('*/*.asset.json'):
        r=json.loads(path.read_text(encoding='utf-8'));r.update({'newGLBCreated':True,'status':'generated'})
        path.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    text='''# 이동 수단 96유형 × 3변형 = 288 GLB

기존 세부 유형 목록 001–096 전체를 각각 3개씩 제작한 새 컬렉션입니다. 기존 이동 수단 24개 파일을 대체하지 않습니다.

- +Y 위, **-Z 정면**, 바닥 경계 중심 원점. 기존 24개는 사양상 +Z 정면이므로 로더에서 두 컬렉션의 축을 구분하세요.
- 게임 단위 수치를 그대로 저장하고 미터 환산을 하지 않았습니다. 전체 모델에 일괄 맞춤 배율을 적용하지 않습니다.
- 승용차·인물·건물 비율을 기준으로 버스·열차·선박·항공기는 더 큰 배치 공간을 차지합니다. 동일 축척 비교의 인물 막대 높이는 1.8, 건물 기준 블록은 5.2 × 4.8 × 5.84 단위입니다.
- 밝은 파스텔 차체, 아이보리, 금속 포인트와 큰 불투명 창문 색면입니다. 바퀴·램프·창문이 실제 깊이로 가려지며 외부 이미지 텍스처를 사용하지 않습니다.
- 변형은 차체·프레임·창문·좌석·적재대·보강대·작업 장비·날개·회전익 등의 구성을 바꿉니다. 색상만 바꾼 복제가 아닙니다.
- 바퀴, 조종 위치, 선박 수면, 선로/가이드웨이와 비행 배치 기준점을 가능한 모델에 제공합니다. 운행 가능한 바퀴 리그나 캐릭터 승하차 시스템은 아닙니다.
- 정적 메시이며 조향·바퀴 회전·문 개폐·작업 장치·라이트·부력·비행·물리·게임 편집기 등록은 호스트에서 연결해야 합니다.
- 24개 비교 시트는 288개 전체를 포함합니다. 개별 미리보기는 화면 맞춤 확대이며 서로 다른 모델의 크기를 직접 비교하는 용도가 아닙니다.
- original procedural geometry / no downloaded model, texture, logo or runtime network dependency. Source folder contains authoring code. Python 3 + NumPy + Pillow.
'''
    source=['build_vehicle96.py','vehicle96_parts.py','vehicle96_road.py','vehicle96_work.py','vehicle96_other.py','vehicle_legacy.py','asset_paths.py','collection_io.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py']
    rows=publish(OUT,types,TITLE,text,source,review_fn=review);scale_sheet(rows)
    m=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'));m.update({'frontAxis':'-Z','groupCount':16,'variantsPerType':3,'existingVehiclesPreserved':24})
    (OUT/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')
    page=(OUT/'gallery.html').read_text(encoding='utf-8').replace('수생식물의 water-surface 노드를 게임의 물 높이에 맞추면 매달린 뿌리가 물속에 들어갑니다. 식생·가구의 실제 상호작용 및 물리·바람은 게임에서 연결합니다.','새 모델은 -Z 정면입니다. 기존 차량 24개는 +Z 정면입니다. 선박은 waterline 노드로 물 높이를 맞추세요. 운행·조향·회전·부력·비행은 게임에서 연결합니다.').replace('../../world-expansion-gallery.html','../vehicles-spec-v1.md').replace('기존 에셋</a>','기존 차량 24개</a>').replace('번호·이름·학명·형태 검색','번호·이름·유형·구조 검색')
    (OUT/'gallery.html').write_text(page,encoding='utf-8')
    plan=json.loads((PARENT/'vehicle-expansion-plan-96.json').read_text(encoding='utf-8'));plan['frontAxis']='New 288-model expansion: -Z. Original 24 models: +Z.';plan['production']={'status':'created','modelCount':288,'variantsPerType':3,'frontAxis':'-Z','gallery':'expansion-96x3/gallery.html','manifest':'expansion-96x3/manifest.json'}
    for r in plan['assets']:
        r['newGLBCreated']=True;r['createdGLBs']=['expansion-96x3/'+x['glb'] for x in rows if x['number']==r['number']]
    (PARENT/'vehicle-expansion-plan-96.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    shutil.copy2(PARENT/'vehicle-expansion-plan-96.json',OUT/'source/vehicle-expansion-plan-96.json')
    import csv
    with (PARENT/'vehicle-expansion-plan-96.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(plan['assets'][0]));writer.writeheader()
        for r in plan['assets']:writer.writerow({**r,'createdGLBs':' | '.join(r['createdGLBs'])})
    old=(PARENT/'vehicle-expansion-plan-96.md').read_text(encoding='utf-8').replace('이 문서는 제작 목록이며 새 GLB를 제작한 결과가 아닙니다.','이 목록의 96유형 전체를 3변형씩 추가 제작했습니다. [새 모델 288개 갤러리](expansion-96x3/gallery.html)를 확인하세요.')
    old=old.replace('|신규 제안|','|추가 제작 완료|').replace('|기존 모델 참고|','|기존 참고·새 3변형 제작|').replace('기존 차량 사양은 정면 +Z이며 초기 요청에는 -Z 기록이 있습니다. 추가 모델 제작 때 정면 기준을 확인하고 사양에 명시합니다.','이번 새 모델 288개는 초기 요청의 -Z 정면으로 제작했습니다. 기존 차량 24개는 +Z 정면이므로 두 컬렉션의 사양을 구분합니다.')
    (PARENT/'vehicle-expansion-plan-96.md').write_text(old,encoding='utf-8')
    index={'assetCount':312,'collections':[{'name':'기존 이동 수단 24개','assetCount':24,'frontAxis':'+Z','manifest':'vehicles-manifest.json'}, {'name':TITLE,'assetCount':288,'typeCount':96,'frontAxis':'-Z','manifest':'expansion-96x3/manifest.json','gallery':'expansion-96x3/gallery.html'}]}
    (PARENT/'vehicles-library-index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
    spec=PARENT/'vehicles-spec-v1.md';page=spec.read_text(encoding='utf-8')
    if 'expansion-96x3/gallery.html' not in page:spec.write_text(page+'\n\n## 추가 이동 수단\n\n[96유형 × 3변형 · 새 모델 288개 갤러리](expansion-96x3/gallery.html). 새 컬렉션은 -Z 정면이며 기존 24개 모델은 +Z 정면입니다.\n',encoding='utf-8')
    with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'eduworld-vehicles-96types-288models-v1.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(OUT.rglob('*')):
            if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('draft-'):z.write(f,'vehicles-96x3/'+f.relative_to(OUT).as_posix())
    archive=Path(__file__).resolve().parents[2]/'eduworld-vehicles-96types-288models-v1.zip'
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None and sum(n.endswith('.glb') for n in z.namelist())==288
    archive.with_suffix('.zip.sha256').write_text(digest(archive)+'  '+archive.name+'\n',encoding='ascii')
    print(json.dumps({'gallery':str(OUT/'gallery.html'),'zip':str(archive),'assets':len(rows),'triangles':m['totalTriangles'],'glbBytes':m['totalGLBBytes']},ensure_ascii=False),flush=True)

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--workers',type=int,default=3);p.add_argument('--geometry-check',action='store_true');p.add_argument('--publish-only',action='store_true');p.add_argument('--skip-existing',action='store_true');a=p.parse_args();types=catalog()
    if a.geometry_check:
        for s in types:
            for v in range(3):
                m=model_for(s,v);print(s['number'],v+1,sum(len(ts) for ts in m.tris.values()),flush=True)
        return
    if not a.publish_only:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            jobs=[(s,v) for s in types if not a.numbers or s['number'] in a.numbers for v in range(3)]
            if a.skip_existing:jobs=[(s,v) for s,v in jobs if not list((OUT/f"{s['number']:03d}-{s['slug']}").glob(f'*-{v+1:03d}-v1.asset.json'))]
            fs=[pool.submit(create,s,v) for s,v in jobs]
            for f in as_completed(fs):f.result()
    if a.publish_only or not a.numbers:finalise(types)

if __name__=='__main__':main()
