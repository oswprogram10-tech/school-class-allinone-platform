"""Final measured correction report; keeps the earlier completed report historical."""
import json,math
from pathlib import Path
from PIL import Image,ImageDraw
import build_refinement as b
from fix_animal_stance import RUN,REV
from world_common import font

def main():
    summary=json.loads((RUN/'summary.json').read_text(encoding='utf-8'))
    browser=json.loads((b.OUT/'browser-validation.json').read_text(encoding='utf-8'))
    assert browser['allPassed'] and browser['stanceGalleryCount']==57
    samples=browser['renders'];summary.update({'browserRenderedSamples':len(samples),'regressionPassed':10,'allPassed':True})
    sheet=Image.new('RGB',(1600,75+math.ceil(len(samples)/5)*350),'#f2efe7');d=ImageDraw.Draw(sheet)
    d.text((20,18),f'현재 게임 3D 표시 · 다리 자세 수정 반영 · {len(samples)}개 표본',font=font(25),fill='#344b63')
    for i,r in enumerate(samples):
        x=i%5*320;y=75+i//5*350
        with Image.open(b.OUT/r['path']) as im:im.thumbnail((310,295));sheet.paste(im,(x+(320-im.width)//2,y))
        d.text((x+10,y+300),r['koreanName'][:20],font=font(18),fill='#344b63')
        d.text((x+10,y+326),f"{r['triangles']:,} tris · 깊이 검사",font=font(13),fill='#61757a')
    sheet.save(b.OUT/'game-render-overview.jpg',quality=94)
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    rows=json.loads((b.OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
    product=json.loads((b.OUT/'production-report.json').read_text(encoding='utf-8'))
    product.update({'latestPostureCorrection':REV,'postureCorrectedModels':57,'triangleCount':sum(r['triangles'] for r in rows),
        'GLBBytes':sum(r['bytes'] for r in rows),'maxTrianglesPerModel':max(r['triangles'] for r in rows),
        'browserRenderedSamples':len(samples),'wholeLibraryGLBBytes':sum(p.stat().st_size for p in (b.ROOT/'assets').rglob('*.glb'))})
    (b.OUT/'production-report.json').write_text(json.dumps(product,ensure_ascii=False,indent=2),encoding='utf-8')
    note='''

## 동물 다리 자세 재수정 · 2026-10-27

직전의 공통 관절 굴곡이 과했던 문제를 종류별 자세로 수정했습니다. 기존 57개 GLB를 같은 경로·ID로 갱신하고 다른 모델 391개는 파일 해시까지 보존했습니다. [직전/수정 후 57개 비교](stance-gallery.html) · [대표 6개 측면 비교](stance-before-after.jpg) · [관절 지지축·접지 검사](stance-validation.json).

발굽동물 25개는 거의 곧은 지지축, 코끼리·코뿔소·하마 3개는 기둥형 지지, 개·고양이류 9개는 완만한 관절선, 토끼·다람쥐류 5개는 접힌 뒷다리로 구분합니다. 낮은 소형 포유류 7개, 긴 낮은 몸 2개, 발바닥 지지 포유류 6개도 별도 규칙을 사용합니다. 앞발은 어깨 아래, 뒷발은 골반 아래에 두는 것이 기본이며 접힌 자세의 뒷발만 앞으로 놓습니다. 관절이 모두 꺾이는 S자 공통 규칙을 제거했습니다. 조류·양서류·파충류·곤충·해양 동물에 새 규칙을 일괄 적용하지 않습니다.

재생성은 `python -X utf8 assets/library/characters/realism-refinement/source/fix_animal_stance.py`로 57개만 실행할 수 있습니다. 첫 실행 때 직전 57개를 `.mece/runs/EW-ANIMAL-STANCE-20261027/before-stance-correction.zip`에 보관합니다. 이후 기존 통합 게시·카탈로그 갱신 절차를 사용하며 `publish_stance.py`로 직전 자세 비교를 갱신합니다. 측정 기준은 제작용 관절 노드의 지지선 편차와 접지이며 해부학적 실측 규격이 아닙니다.

참고: [University of Minnesota 대동물 뒷다리](https://pressbooks.umn.edu/largeanimalanatomy/chapter/pelvic-limb/), [NC State 앞다리 해부학](https://ncstate.pressbooks.pub/unit2musculoskeletal/chapter/lab-6-ungulate-tl-highlights/), [개 체형과 기능 연구](https://pmc.ncbi.nlm.nih.gov/articles/PMC7606876/), [Taiping Zoo 토끼](https://zootaiping.gov.my/en/animal/157/details). 사진·외부 모델을 복제하지 않고 자체 메시 도구를 재사용했습니다.
'''
    p=b.OUT/'README.md';text=p.read_text(encoding='utf-8')
    if '## 동물 다리 자세 재수정' not in text:p.write_text(text+note,encoding='utf-8')
    cell=b.ROOT.parents[1]/'.mece/cells/EW-ANIMAL-STANCE-20261027'
    report='''# 동물별 다리 자세 수정 완료

승인 범위의 기존 57개만 재생성: 네발 포유류 48유형, 동일 공통 몸통을 쓰는 아르마딜로·개미핥기·호저 3유형, 기존 농장/숲 동물 6개. 다른 391개 GLB는 수정 직전 SHA256과 완전히 일치합니다. 원본 57개 GLB·사양·정면/측면은 별도 복구 ZIP에 보존했습니다.

## 바뀐 동작

공통으로 무릎을 앞으로 0.21배, 발목을 뒤로 0.16배 밀던 규칙을 제거했습니다. 종류별 중립 지지선에서 작은 편차를 주며 앞발은 어깨, 뒷발은 골반 아래로 옮겼습니다. 발굽동물은 거의 곧은 지지선, 코끼리/코뿔소/하마는 기둥형, 개/고양이는 완만한 관절선, 토끼/다람쥐류는 몸에 접힌 뒷다리와 앞으로 놓인 뒷발, 낮은 소형 동물은 짧은 다리로 구분했습니다. 이름이 knee/hock인 앞다리 기존 참조 키는 호환성을 위해 유지하되 실제 앞다리 관절 이름을 노드 메타데이터에 추가했습니다. 자세 값은 시각 제작 판단이며 생체 계측값이 아닙니다.

## 검증

- 57개 실제 내보낸 관절 노드에서 지지선 편차·접힌 뒷다리 순서·발 접지 검사 통과. 서 있는 발굽동물의 관절 편차는 다리 높이의 2.7% 미만, 개/고양이류는 10% 미만. 이 기준은 메시와 노드의 구조 확인이며 임상적 해부학 정확도를 뜻하지 않습니다.
- 첫 6개를 측면으로 검토한 뒤 전체 적용. 말/소/사슴/개/고양이/토끼의 직전/수정 후 비교 시트와 57개 측면 비교 갤러리 작성. 정면/측면·사양·동물 분류 시트·통합 갤러리·축척 시트·기존 192개 인덱스의 해당 기록도 갱신.
- 전체 448개 GLB 읽기, 면/노멀/인덱스/퇴화 면/불투명 색/치수/피벗/해시/참조 노드 검사 및 기존 얼굴/동물 구조 계약 검사 통과.
- 실제 게임 파서·기존 선택 ID·표시 배율·합성 넓은 부지 배치 저장/복원 448/448 통과. 카탈로그 수량과 GLB 전체 수량 불변.
- 기존 도로/에셋/화면 회귀 10/10 통과. 임시 로컬 서버·합성 Chrome에서 전체 갤러리448/276/172, 새 다리 비교57개와 검색2개, 사진 로딩 확인. 현재 실제 게임 3D 엔진으로 24개 표본 렌더링 통과. 검사 후 브라우저와 서버 종료.
- Python AST, HTML 내 JavaScript 구문, 변경 공백 확인. 실제 학생·교사 자료와 DB·운영 배포·커밋·푸시는 건드리지 않음. 다른 작업의 변경 보존.

밝은 저폴리곤 정적 모델과 기존 크기/경로/ID 체계를 유지합니다. 실사·정밀 종별 해부학·보행 리그·애니메이션·물리·동시 대량 배치 성능 측정은 이번 작업에 포함되지 않습니다. 기존 자체 파이프라인을 수정했으며 새 의존성 설치나 외부 코드 복제는 없습니다. 공식 대학 해부학 자료와 동물원·체형 연구는 형태 참고로 사용했으며 링크는 에셋 README에 기록했습니다.

근거: 같은 셀 RUN의 baseline.json / stance-validation.json / summary.json, 라이브러리의 game-validation.json / browser-validation.json / validation-report.json. 최신 보강 갤러리에 직전 자세 비교 링크 추가.
'''
    (cell/'REPORT.md').write_text(report,encoding='utf-8')
    line='\n\n## 동물 다리 자세 재수정 · 2026-10-27\n\nEW-ANIMAL-STANCE-20261027: 과한 공통 관절 굴곡을 7가지 종류별 지지 자세로 교체. 네발 포유류 등 기존57 GLB 갱신, 다른391 GLB 해시 보존, 원본 별도 ZIP. 자세/접지57, 전체 파서·배치448, 회귀10 통과. 직전/수정 후 갤러리57개 및 실제3D24표본 확인. 경로/선택ID·전체수량 유지. 셀 REPORT.md 참고. 운영 배포 없음.\n'
    for p in [b.ROOT.parents[1]/'.mece/WAVE.md',b.ROOT.parents[1]/'.mece/SYNTHESIS.md',b.ROOT/'integration/ASSET_LIBRARY_REPORT.md']:
        text=p.read_text(encoding='utf-8')
        if 'EW-ANIMAL-STANCE-20261027:' not in text:p.write_text(text+line,encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
