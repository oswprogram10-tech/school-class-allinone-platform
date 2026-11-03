"""Original 200-type / 600-variant EduWorld interior furniture collection."""
import argparse,json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
from PIL import Image
from furniture200_catalog import catalog
from furniture200_parts import Furniture
from furniture200_rooms import HANDLERS as ROOMS
from furniture200_spaces import HANDLERS as SPACES
from collection_io import ROOT,patch,digest,publish,scale_review,merge_and_zip
from world_common import export_glb,validate_glb,render
from plant_geometry import read_mesh,geometry_hash

OUT=ROOT/'outputs/interior-props/furniture-200x3'
TITLE='실내 가구 200유형 · 구조 변형 600개'
HANDLERS=ROOMS+SPACES
MATS=[{'name':name,'alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':rough}} for name,rough in [('WoodAndPanels',.83),('FrameAndDetails',.65),('Upholstery',.92)]]
GLASS={'name':'TransparentDisplayGlass','alphaMode':'BLEND','doubleSided':True,'pbrMetallicRoughness':{'baseColorFactor':[1,1,1,.16],'metallicFactor':0,'roughnessFactor':.10}}
ENVELOPE=(6,6,4)

def model_for(s,v):
    m=Furniture(v);HANDLERS[s['groupNumber']-1](m,s['localIndex'])
    m.feature(['기본 균형형','보강·분할형','다단·모듈형'][v])
    # Give otherwise fixed-size mechanisms genuinely different frame proportions.
    # Surface heights stay constant; only plan dimensions change slightly.
    sx=[1,.96,1.06][v];sz=[1,1.05,.97][v]
    original=m.tris;m.tris={}
    for mat,ts in original.items():
        for tri in ts:m.add_tri(mat,*(np.asarray(p)*[sx,1,sz] for p in tri[:3]),tri[4])
    for a in m.anchors.values():a['position'][0]*=sx;a['position'][2]*=sz
    m.notes=['Original stylized static furniture. Doors, drawers, adjustment, folding and wheels are shown in a fixed pose; host supplies interactions.',
        'Raw EduWorld game-unit coordinates; no conversion to meters. +Y up, +Z front, grounded bounding-box center pivot.',
        'Wall/ceiling fixtures use their embedded mounting nodes. Preview auto-fit is not a scale comparison.']
    m.finish(ENVELOPE)
    return m

def create(s,v):
    m=model_for(s,v);tri=sum(len(ts) for ts in m.tris.values());assert 40<=tri<20000,(s['number'],tri)
    folder=OUT/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-interior-200-{s['slug']}-{v+1:03d}-v1";glb=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    mats=MATS+([GLASS] if 3 in m.tris else [])
    export_glb(m,str(glb),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],'category':'interior-200','colorTreatment':'bright opaque linear vertex colors; display glass alone uses alpha blend'},mats)
    vn=['기본 균형형','보강·분할형','다단·모듈형'][v]
    meta=patch(glb,{'createdDate':'2026-10-26','catalogNumber':s['number'],'variant':v+1,'variantName':vn,
        'anchors':m.anchors,'regions':m.regions,'designFeatures':m.designFeatures,'appliedScale':m.fit_scale,
        'requestedEnvelopeGameUnitsXYZ':[6,4,6],'placement':s['placement'],'placementNotes':m.notes,
        'source':'Original procedural geometry; bundled reproducible source; no third-party meshes or textures',
        'animation':'none; static mesh','collisionRecommendation':'host supplied simple solid hulls; preserve open knee/shelf/basin spaces'},TITLE)
    validation=validate_glb(glb);actual,doc=read_mesh(glb);render(actual,png,width=640,yaw=-35,pitch=23)
    row={**s,'variant':v+1,'variantName':vn,'visualSignature':' · '.join(m.designFeatures),'designFeatures':m.designFeatures,
        'assetId':aid,'glb':glb.relative_to(OUT).as_posix(),'preview':png.relative_to(OUT).as_posix(),
        'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],'triangles':tri,'bytes':glb.stat().st_size,
        'anchors':m.anchors,'regions':m.regions,'notes':m.notes,'appliedScale':m.fit_scale,
        'geometrySHA256':geometry_hash(actual),'fileSHA256':digest(glb),'validation':validation}
    glb.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d}-{v+1} {s['slug']} {tri:,} tris",flush=True)
    return row

def review(out,rows,types):
    checks=[]
    for r in rows:
        path=out/r['glb'];validate_glb(path);m,d=read_mesh(path)
        assert r['fileSHA256']==digest(path) and r['geometrySHA256']==geometry_hash(m)
        assert 40<=r['triangles']<20000 and sum(len(ts) for ts in m.tris.values())==r['triangles']
        nodes={n['name']:n['translation'] for n in d['nodes'] if 'mesh' not in n};assert set(nodes)==set(r['anchors'])
        for n,a in r['anchors'].items():assert np.allclose(a['position'],nodes[n])
        for j,mat in enumerate(d['materials']):
            assert mat['alphaMode']==('BLEND' if j==3 else 'OPAQUE')
        with Image.open(out/r['preview']) as im:assert im.size==(640,640) and np.asarray(im).std()>7
        checks.append({'number':r['number'],'variant':r['variant'],'binary':'pass','hashes':'pass','anchors':'pass','materials':'pass','preview':'pass'})
    assert len(rows)==600 and len({r['geometrySHA256'] for r in rows})==600
    for s in types:assert {r['variant'] for r in rows if r['number']==s['number']}=={1,2,3}
    result={'allPassed':True,'typeCount':200,'assetCount':600,'uniqueGeometryCount':600,'checks':checks,
        'scope':'GLB buffers, geometry, normals, grounding/bounds, raw units, node coordinates, material alpha, PNG and hashes; 200 types with 3 distinct meshes each',
        'limitations':'Static original stylized furniture; no runtime interaction, animation, physics or device functionality. Representative visual inspection.'}
    (out/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--numbers',type=int,nargs='*');p.add_argument('--workers',type=int,default=3);p.add_argument('--geometry-check',action='store_true');p.add_argument('--publish-only',action='store_true');p.add_argument('--merge-outputs');p.add_argument('--zip',action='store_true');a=p.parse_args();types=catalog()
    if a.geometry_check:
        for s in types:
            for v in range(3):
                m=model_for(s,v);print(s['number'],v+1,sum(len(ts) for ts in m.tris.values()))
        return
    if not a.publish_only and not a.merge_outputs and not a.zip:
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            fs=[pool.submit(create,s,v) for s in types if not a.numbers or s['number'] in a.numbers for v in range(3)]
            for f in as_completed(fs):f.result()
    if a.publish_only or (not a.numbers and not a.merge_outputs and not a.zip):
        text='''# 실내 가구 200유형 × 3변형 = 600 GLB

앞서 제안한 번호 001–200을 그대로 유지한 20분류, 200유형입니다. 기존 48개 가구와 별도의 추가 컬렉션이며 기존 파일을 덮어쓰지 않습니다.

- 기존 EduWorld 원시 게임 단위를 유지합니다. GLB의 좌표를 미터로 변환하지 않았습니다. +Y 위, +Z 앞, 바닥 경계 중심 원점입니다.
- 기본 책상 높이 약 .74, 성인 의자 좌면 약 .43, 침대 매트리스 약 .57 단위. 유아용·바 스툴·상업용 카운터는 용도에 맞는 비율을 사용합니다.
- 3변형은 다리·보강대·등받이·선반 단수·칸 구성·곡선·모듈·하부 구조를 바꾸고 바닥 평면 비율도 달리했습니다. 색만 바꾼 복제가 아닙니다.
- 밝은 목재·크림색 패널·파스텔 포인트·차분한 프레임의 저폴리곤 정점 색상입니다. 불투명 색상은 실제 깊이 기준으로 가려집니다. 유리 진열장 부품만 alpha BLEND(.16)를 사용합니다.
- 책상 무릎 공간, 개방 선반, ㄱ/ㄷ자 상판, 싱크, 침대 난간은 실제 빈 공간으로 모델링했습니다.
- 앉기·눕기·작업·선반·벽/천장 장착 등의 위치를 GLB 빈 노드로 제공합니다. 벽/천장 부착물은 장착 노드를 기준으로 배치하세요.
- 접이·높이 조절·미닫이·서랍·문·바퀴 등은 고정된 한 상태의 정적 메시입니다. 리그·애니메이션·물리·게임 상호작용·전자기기 작동은 포함하지 않습니다.
- 외부 모델·이미지 텍스처를 사용하지 않은 독자 제작이며 재생성 원본을 source에 동봉했습니다. Python 3, NumPy, Pillow로 build_furniture200.py를 실행합니다.
- 개별 미리보기는 화면 맞춤 확대입니다. 실제 비율은 치수 및 높이 1.8 단위 막대가 있는 동일 축척 비교를 확인하세요.
'''
        files=['build_furniture200.py','furniture200_catalog.py','furniture200_parts.py','furniture200_rooms.py','furniture200_spaces.py','build_furniture_plus.py','review_furniture_anchors.py','review_furniture200.py','collection_io.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py']
        rows=publish(OUT,types,TITLE,text,files,review_fn=review)
        scale_review(OUT,rows,[1,8,21,41,71,91,111,151,171,192])
        from review_furniture200 import review as surface_review
        surface_review()
        page=(OUT/'gallery.html').read_text(encoding='utf-8').replace('밝은 불투명 저폴리곤','밝은 저폴리곤 · 진열장 유리만 반투명').replace('수생식물의 water-surface 노드를 게임의 물 높이에 맞추면 매달린 뿌리가 물속에 들어갑니다. 식생·가구의 실제 상호작용 및 물리·바람은 게임에서 연결합니다.','벽·천장 부착물은 장착 노드를 사용하세요. 앉기·보관·문 개폐·바퀴 회전은 게임에서 연결합니다.')
        page=page.replace('<a href="README.md">제작 사양</a>','<a href="types-200.md">200유형 목록</a> · <a href="README.md">제작 사양</a>')
        (OUT/'gallery.html').write_text(page,encoding='utf-8')
        (OUT/'types-200.md').write_text('# 실내 가구 200유형\n\n|번호|분류|유형|변형 수|\n|---|---|---|---|\n'+'\n'.join(f"|{s['number']:03d}|{s['group']}|{s['koreanName']}|3|" for s in types),encoding='utf-8')
    if a.merge_outputs or a.zip:
        merge_and_zip(OUT,'interior-props','furniture-200x3','eduworld-interior-200types-600models-v1.zip',a.merge_outputs,a.zip)
        if a.merge_outputs:
            old=Path(a.merge_outputs)/'interior-props/furniture-expansion-48/gallery.html';page=old.read_text(encoding='utf-8')
            if 'id="furniture-200x3-link"' not in page:
                old.write_text(page.replace('</header>','<p id="furniture-200x3-link"><a href="../furniture-200x3/gallery.html">실내 가구 200유형 · 새 변형 600개 보기 →</a></p></header>',1),encoding='utf-8')

if __name__=='__main__':main()
