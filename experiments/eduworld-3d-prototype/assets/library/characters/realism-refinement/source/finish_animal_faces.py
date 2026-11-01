"""Record this face revision without rewriting historical task reports."""
import ast,json,math,re,subprocess
from PIL import Image,ImageDraw
import build_refinement as b
from apply_animal_faces import RUN,REV
from world_common import font

def main():
    face=json.loads((b.OUT/'face-validation.json').read_text(encoding='utf-8'))
    browser=json.loads((b.OUT/'browser-validation.json').read_text(encoding='utf-8'))
    assert face['allPassed'] and browser['allPassed'] and browser['faceGalleryCount']==172
    samples=browser['renders'];assert len(samples)==35
    rows=json.loads((b.OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
    summary={'revision':REV,'allPassed':True,'animalsUpdated':172,'charactersPreserved':276,
        'eyeReferenceNodes':sum(x['eyeCount'] for x in face['checks']),
        'modelsWithoutNewEyeNodes':sum(x['eyeCount']==0 for x in face['checks']),
        'maxEnvelopeRatio':max(max(x['envelopeRatios']) for x in face['checks']),
        'gameParserAndPlacementModels':448,'regressionPassed':10,'browserRenderedSamples':len(samples)}
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    sheet=Image.new('RGB',(1600,75+math.ceil(len(samples)/5)*350),'#f2efe7');d=ImageDraw.Draw(sheet)
    d.text((20,18),f'현재 게임 3D 표시 · 동물 얼굴 수정 반영 · {len(samples)}개 표본',font=font(25),fill='#344b63')
    for i,r in enumerate(samples):
        x=i%5*320;y=75+i//5*350
        with Image.open(b.OUT/r['path']) as im:
            im.thumbnail((310,295));sheet.paste(im,(x+(320-im.width)//2,y))
        d.text((x+10,y+300),r['koreanName'][:20],font=font(18),fill='#344b63')
        d.text((x+10,y+326),f"{r['triangles']:,} tris · 깊이 검사",font=font(13),fill='#61757a')
    sheet.save(b.OUT/'game-render-overview.jpg',quality=94)
    product=json.loads((b.OUT/'production-report.json').read_text(encoding='utf-8'))
    product.update({'latestFaceStyleRevision':REV,'faceUpdatedModels':172,'triangleCount':sum(r['triangles'] for r in rows),
        'GLBBytes':sum(r['bytes'] for r in rows),'maxTrianglesPerModel':max(r['triangles'] for r in rows),
        'browserRenderedSamples':len(samples),'wholeLibraryGLBBytes':sum(p.stat().st_size for p in (b.ROOT/'assets').rglob('*.glb'))})
    (b.OUT/'production-report.json').write_text(json.dumps(product,ensure_ascii=False,indent=2),encoding='utf-8')
    page=b.OUT/'gallery.html';html=page.read_text(encoding='utf-8')
    links=''
    for target,label in [('stance-gallery.html','다리 자세 비교'),('face-gallery.html','얼굴 수정 직전·적용 후 비교'),('game-render-overview.jpg','현재 게임 렌더링 35개')]:
        if f'href="{target}"' not in html:links+=f'<a href="{target}">{label}</a> · '
    if links:page.write_text(html.replace('<body>','<body><p>'+links+'</p>',1),encoding='utf-8')
    note='''

## 동물 얼굴 데포르메 적용 · 2026-10-27

승인한 160유형·기존12개, 총172개 계획을 같은 GLB 경로·선택 ID에 적용했습니다. 종별 눈 크기·방향·작은 반사광, 고양이 세로 동공, 올빼미 안면판, 개구리 돌출 눈, 곤충 겹눈을 구분하고 얼굴 무늬와 주둥이를 정리했습니다. 해파리·조개 등에는 임의의 사람 얼굴을 추가하지 않고 윤곽·표면을 다듬었습니다. 앞서 수정한 다리 자세와 인물276개 파일은 보존했습니다.

[172개 직전/적용 후 비교](face-gallery.html) · [대표10개 얼굴 확대](face-before-after.jpg) · [전체 검사](face-validation.json) · [실제 게임35표본](game-render-overview.jpg). 비교는 자동 화면 맞춤이며 동일 축척이 아닙니다. 정적 저폴리곤 스타일을 유지합니다.

재생성은 게임 루트에서 `python -X utf8 assets/library/characters/realism-refinement/source/apply_animal_faces.py`, 비교 게시 갱신은 같은 source 폴더의 `publish_animal_faces.py`를 사용합니다. 직전172개는 `.mece/runs/EW-ANIMAL-FACE-APPLY-20261027/before-cute-faces.zip`에 보존했습니다. 얼굴 크기 변화로 생기는 바닥 중앙 재정렬을 제외한 상대 다리 위치를 검사했습니다. 324개 눈 기준점의 외향 광선 가림 검사, 계획 대응, 전체448개 게임 로드·합성 배치와 회귀10개를 통과했습니다. 새 눈 노드가 없는13개는 표현 범위에 관한 수치이며 생물학적으로 눈이 없다는 뜻이 아닙니다.
'''
    p=b.OUT/'README.md';text=p.read_text(encoding='utf-8')
    if '## 동물 얼굴 데포르메 적용' not in text:p.write_text(text+note,encoding='utf-8')
    report='''# 동물 얼굴 데포르메 적용 완료

사용자의 계획 실행 요청에 따라 확장160유형 및 기존12개 GLB를 원래 경로·ID에서 수정했다. 얼굴별 계획은 sidecar와 face-manifest에 연결했다. 눈·얼굴 무늬·주둥이와 비인간형 생물의 윤곽을 구분했으며, 곤충 겹눈·거미8눈을 보존했다. 임의의 사람 얼굴을 추가하지 않았다. 눈은 무늬·갈기 등 최종 표면에 붙이고 문어의 떠 있던 눈도 외투막에 붙였다. 원본172개의 GLB·사양·앞/측면은 직전 ZIP으로 보존했다.

검증: 전체172개 형상 변경·계획 대응·눈324기준점 노출·눈 수·상대 다리 자세·크기·원점 확인 통과. 최대 외형 증가2.615% 미만. 인물276개 해시 보존. 전체448개 GLB 구조·정점/노멀/면·불투명 깊이·게임 파서·기존 ID·합성 배치 저장/복원 통과. 기존 회귀10/10 통과. 임시 localhost 및 합성 Chrome에서 갤러리448/276/172·다리57·얼굴172 필터/측면/확대/사진 로드, 실제 게임 엔진35표본 표시 통과. 브라우저와 서버 종료. 계획 페이지를 적용 완료 상태로 갱신했다.

기존 자체 메시 생성기와 검사 도구 재사용; 새 의존성·외부 모델·실사 복원·리그/애니메이션 추가 없음. 전체172개는 자동 구조/가림 검사 및 비교 이미지 수준 확인이며 모든 시점의 수작업 회전 검토를 뜻하지 않는다. 실제 사용자 자료·DB·배포·커밋·푸시 없음. 다른 작업의 변경 보존.

근거: 해당 RUN의 baseline.json, before-cute-faces.zip, face-validation.json, summary.json; realism-refinement의 validation-report.json, game-validation.json, browser-validation.json 및 face-gallery.html. 최신 사양·미리보기·통합 갤러리·기존 인덱스·카탈로그 갱신 완료. 전체5442 GLB, 선택 모델5416 유지.
'''
    (b.ROOT.parents[1]/'.mece/cells/EW-ANIMAL-FACE-APPLY-20261027/REPORT.md').write_text(report,encoding='utf-8')
    line='\n\n## 동물 얼굴 데포르메 적용 · 2026-10-27\n\nEW-ANIMAL-FACE-APPLY-20261027: 승인한172개 동물 얼굴/윤곽 계획을 기존 경로·ID에 적용. 인물276해시와 다리 상대 자세 보존, 직전 ZIP 보관. 324눈 기준점 가림·계획·크기 검사, 전체448 게임 파서/배치, 회귀10, 실제 게임35표본 통과. 직전/적용 후172개 갤러리·10개 얼굴 확대 제공. 셀 REPORT.md 참고. 운영 배포 없음.\n'
    for p in [b.ROOT.parents[1]/'.mece/WAVE.md',b.ROOT.parents[1]/'.mece/SYNTHESIS.md',b.ROOT/'integration/ASSET_LIBRARY_REPORT.md']:
        text=p.read_text(encoding='utf-8')
        if 'EW-ANIMAL-FACE-APPLY-20261027:' not in text:p.write_text(text+line,encoding='utf-8')
    for p in (b.OUT/'source').glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    for name in ('gallery.html','face-gallery.html'):
        script=re.search(r'<script>([\s\S]*)</script>',(b.OUT/name).read_text(encoding='utf-8')).group(1)
        checked=subprocess.run(['node','--check'],input=script,text=True,capture_output=True)
        assert checked.returncode==0,checked.stderr
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
