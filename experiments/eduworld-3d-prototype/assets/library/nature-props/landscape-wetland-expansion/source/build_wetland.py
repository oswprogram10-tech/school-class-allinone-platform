"""Research 352 taxa; build 704 plant variants plus 78 landscape extras."""
import argparse,json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from wetland_catalog import catalog
from wetland_research import OUT,research,FORM_NOTES
from wetland_plants import build_plant
from landscape_extras import build_extra
from collection_io import write_asset,publish,scale_review,merge_and_zip

TITLE='자연 확장 · 풀·갈대·수생 352종류와 조경 소품'
SOURCES=['build_wetland.py','wetland_catalog.py','wetland_research.py','wetland_plants.py','landscape_extras.py','collection_io.py','build_flowers.py','flower_catalog.py','flower_profiles.py','plant_geometry.py','world_common.py','build_educational_expansion.py','build_educational_props.py']

def create(s,v):
    m,envelope=(build_plant if s['kind']=='plant' else build_extra)(s,v)
    s={**s,'visualSignature':FORM_NOTES[s['form']] if s['kind']=='plant' else s['koreanName']}
    m.notes += ['Original stylized static geometry; same raw game units and opaque pastel style as the established assets.',
        'Two plant variants alter clump count, stem/leaf layout and dimensions; botanical species details are simplified.',
        'For floating plants, align the water-surface anchor with the game water plane. The bottom-center pivot includes hanging roots.']
    return write_asset(s,v,m,envelope,OUT,'nature-landscape-plus',TITLE,'기본 군락' if v==0 and s['kind']=='plant' else '넓게 퍼진 군락' if s['kind']=='plant' else s['koreanName'])

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3);p.add_argument('--numbers',nargs='*',type=int);p.add_argument('--publish-only',action='store_true');p.add_argument('--skip-existing',action='store_true');p.add_argument('--zip',action='store_true');p.add_argument('--merge-outputs');a=p.parse_args();types=catalog();research()
    if not a.publish_only and not a.zip and not a.merge_outputs:
        jobs=[(s,v) for s in types if not a.numbers or s['number'] in a.numbers for v in range(s['variantCount'])]
        if a.skip_existing:jobs=[(s,v) for s,v in jobs if not list((OUT/f"{s['number']:03d}-{s['slug']}").glob(f'*-{v+1:03d}-v1.asset.json'))]
        with ProcessPoolExecutor(max_workers=min(3,a.workers)) as pool:
            fs=[pool.submit(create,s,v) for s,v in jobs];errors=[]
            for f in as_completed(fs):
                try:f.result()
                except Exception as e:errors.append(str(e));print('BUILD ERROR '+str(e),flush=True)
            if errors:raise RuntimeError(errors)
    if a.publish_only or (not a.numbers and not a.zip and not a.merge_outputs):
        text='''# 자연 확장: 풀·갈대·수생식물 및 조경 소품

- 조사 표의 풀·갈대·수생식물 352종류 × 2개 = 704 GLB.
- 대나무·야자수·버드나무·관목·생울타리 각 6개 = 30 GLB.
- 바위·암석 군집·그루터기·쓰러진 고목 각 12개 = 48 GLB. 합계 782개.
- 실물 표본이 아닌 생육형과 특징을 단순화한 정적 게임 에셋입니다. 실물 식재·규제 적합성을 검증한 목록은 아닙니다.
- 기존 종류와 겹쳐도 새 줄기·잎 배열의 새 모델을 추가하며 기존 모델을 덮어쓰지 않습니다.
- 기존 EduWorld 게임 단위, +Y 위, +Z 앞, 바닥 경계 중앙 원점. 미터 변환 없음. 밝은 불투명 정점 색상, 외부 텍스처 없음.
- 수생식물은 water-surface 빈 노드를 게임 물 높이에 맞추세요. 침수형은 뿌리 기준으로 물속에 배치합니다. 물 표면 자체는 포함하지 않습니다.
- 생울타리에는 연결 노드, 아치에는 통로 노드가 있습니다. 아치는 실제 빈 통로이며 속 빈 그루터기·고목은 양 끝과 내부가 열려 있습니다.
- 그물잎 수초는 구멍을 실제 기하로 만들었습니다. 각 뿌리·기준점은 GLB 노드에 포함됩니다.
- 바람·성장·상호작용·물리·게임 배치는 호스트에서 연결합니다. 개별 미리보기는 화면 맞춤 확대, 동일 축척 이미지는 1.8 게임 단위 기준 막대를 사용합니다.
- 원본 조형·색은 작업 공간에서 생성했습니다. 참고 사진이나 외부 모델은 재배포하지 않습니다.

`plant-research-table.md` / `.csv`에 조사 표와 형태 참고 출처가 있습니다.
재생성: source 파일들을 프로젝트 work 폴더에 배치하고 `python -u work/build_wetland.py --workers 3` 실행. Python 3 / NumPy / Pillow 필요.
'''
        rows=publish(OUT,types,TITLE,text,SOURCES)
        selected=[1,31,43,115,174,186,198,215,257,269,352,353,359,365,377,383,407,419]
        scale_review(OUT,rows,selected)
    if a.zip or a.merge_outputs:merge_and_zip(OUT,'nature-props','landscape-wetland-expansion','eduworld-landscape-wetland-782models-v1.zip',a.merge_outputs,a.zip)

if __name__=='__main__':main()
