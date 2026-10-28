"""Summarize measured outputs and record the completed, bounded work cell."""
import json,math,zipfile
from pathlib import Path
from PIL import Image,ImageDraw
import build_refinement as b
from world_common import font

def main():
    rows=json.loads((b.OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
    report=json.loads((b.OUT/'validation-report.json').read_text(encoding='utf-8'))
    game=json.loads((b.OUT/'game-validation.json').read_text(encoding='utf-8'))
    browser=json.loads((b.OUT/'browser-validation.json').read_text(encoding='utf-8'))
    assert report['allPassed'] and game['allPassed'] and browser['allPassed']
    samples=browser['renders'];canvas=Image.new('RGB',(1600,75+math.ceil(len(samples)/5)*350),'#f2efe7');d=ImageDraw.Draw(canvas)
    d.text((20,18),'실제 게임 3D 로더·렌더러 · 형태 보강 19개 표본',font=font(25),fill='#344b63')
    for i,r in enumerate(samples):
        x=i%5*320;y=75+i//5*350
        with Image.open(b.OUT/r['path']) as im:im.thumbnail((310,295));canvas.paste(im,(x+(320-im.width)//2,y))
        d.text((x+10,y+300),r['koreanName'][:20],font=font(18),fill='#344b63')
        d.text((x+10,y+326),f"{r['triangles']:,} tris · 불투명 깊이 검사",font=font(13),fill='#61757a')
    canvas.save(b.OUT/'game-render-overview.jpg',quality=94)
    gallery=b.OUT/'gallery.html';page=gallery.read_text(encoding='utf-8')
    if 'game-render-results' not in page:
        page=page.replace('</header>','<p id="game-render-results"><a href="game-render-overview.jpg">실제 게임 3D 렌더링 19개 표본</a> · <a href="game-validation.json">448개 게임 로더·배치 검사</a> · <a href="browser-validation.json">브라우저 표시 검사</a></p></header>',1)
        gallery.write_text(page,encoding='utf-8')
    with zipfile.ZipFile(b.RUN/'original-people-animals.zip') as z:
        old_bytes=sum(z.getinfo(r['libraryPath']).file_size for r in rows)
        old_tris=sum(json.loads(z.read(r['libraryPath'].replace('.glb','.asset.json')))['triangles'] for r in rows)
    result={'allPassed':True,'models':448,'charactersIncludingMascots':276,'humanModels':261,'fictionalMascots':15,'animals':172,
        'baselineTriangleCount':old_tris,'triangleCount':sum(r['triangles'] for r in rows),'maxTrianglesPerModel':max(r['triangles'] for r in rows),
        'baselineGLBBytes':old_bytes,'GLBBytes':sum(r['bytes'] for r in rows),'regressionTestsPassed':10,
        'gameParserAndPlacementModels':game['count'],'browserRenderedSamples':len(samples),'wholeLibraryGLBCount':sum(1 for _ in (b.ROOT/'assets').rglob('*.glb')),
        'wholeLibraryGLBBytes':sum(p.stat().st_size for p in (b.ROOT/'assets').rglob('*.glb')),'stableExistingIDs':True,'productionDeployment':False}
    text=json.dumps(result,ensure_ascii=False,indent=2)+'\n';(b.RUN/'summary.json').write_text(text,encoding='utf-8');(b.OUT/'production-report.json').write_text(text,encoding='utf-8')
    cell=b.ROOT.parents[1]/'.mece/cells/EW-PEOPLE-ANIMALS-20261027'
    markdown=f'''# 인물·동물 전체 형태 보강 완료

사용자 요청에 따라 기존 인물·마스코트 276개(사람 261, 가상 15), 동물 172개 = 448개를 모두 수정했습니다. 264/160 확장분뿐 아니라 최초 12/12도 포함합니다. 동일 경로·assetId·게임 선택 ID를 보존했으며 게임 카탈로그 전체 수량은 그대로입니다.

## 결과

인물은 연령별 머리 비율, 코·입 간격과 눈썹, 둥근 어깨·골반·관절·손발과 굵기가 변하는 팔다리를 개선했습니다. 얼굴·머리카락·모자·안경·높이 든 손 및 기준 노드에는 동일한 변형을 적용했습니다. 가상 마스코트는 고유 테마를 유지하고 팔 연결과 손발을 다듬었습니다. 최초 역할 NPC도 사서·정원사·정비사로 다시 대응했습니다.

동물은 작은 눈, 관절로 굽힌 앞뒤 다리, 실제 몸 안에서 시작되는 다리 뿌리, 허벅지·발가락·둥근 발굽, 낮은 설치류의 짧은 다리, 말류의 긴 기운 주둥이와 늘어진 꼬리 등을 적용했습니다. 조류의 목과 머리 무늬, 펭귄의 아래로 향한 지느러미형 날개와 큰부리새의 굽은 큰 부리, 고래류별 몸통·등지느러미·수평 꼬리, 상어 비대칭 꼬리, 나비/나방 곡선 날개, 조개 표면의 늑선, 열린 해파리 우산과 유기적인 해면 관을 보강했습니다.

GLB·사양·확장/기존 매니페스트·CSV·갤러리·비교 시트·축척 시트·게임 카탈로그를 갱신했습니다. 통합 갤러리에 448개 전후/측면과 읽을 수 있는 38개 정면·측면 시트, 대표 전후 시트, 실제 게임 렌더러의 19개 표본을 제공합니다. 원본 ZIP은 `.mece/runs/EW-PEOPLE-ANIMALS-20261027/original-people-animals.zip`에 보관했습니다. 이전 생성 당시의 제작/시각 검사 기록과 ZIP은 역사 기록으로 보존하고 최신 보고서 링크를 README에 명시했습니다.

## 확인

- 수정 전 448개 기초 파일 검사 모두 통과. 수정 후 448개 모두 이전과 형상이 달라졌고 고유 형상 448개.
- 전체 실제 GLB 버퍼·인덱스·정점·노멀·면 방향·퇴화 면·불투명 색·바닥 원점·치수·단위·해시 검사 통과. 모든 정면/측면 PNG 확인.
- 인물 전체 확장분 손/발 기준점·얼굴 가림 검사 및 동물 160개 구조/배치 기준점 계약 검사 통과. 동물 20군 비교 시트와 수정 후 대표 정면/측면을 검토했습니다. 시트 검토는 해부학적 표본 인증이 아닙니다.
- 실제 게임 GLB 파서 448/448, 기존 선택 ID·표시 배율·치수 일치 448/448, 합성 대형 빈 부지에서 배치 저장/복원 448/448 통과. 자동 마을 길의 좁은 블록에서는 대형 고래 등이 맞지 않으므로 기존 수업 장소 모두에 같은 위치로 배치 가능함을 뜻하지 않습니다. 통과를 위해 게임 검증 규칙을 완화하지 않았습니다.
- 임시 루프백 서버와 합성 헤드리스 Chrome에서 448/276/172 갤러리 필터·검색·페이지·전후/측면 이미지 로딩, 실제 THREE/GLB 로더로 19개 렌더링 확인. 옅은/짙은 색 모두 불투명 깊이 검사 유지. 검사 후 서버·브라우저 자동 종료.
- 기존 `roads_and_assets.test.cjs`와 `frontend.test.cjs` 총 10/10 통과. Python AST·JS 구문·차이 공백 검사 통과. 새 앱 의존성 설치 없음.

## 계측과 제약

삼각형 {old_tris:,} → {result['triangleCount']:,}, GLB {old_bytes/1048576:.2f} → {result['GLBBytes']/1048576:.2f} MiB. 모델당 최대 {result['maxTrianglesPerModel']:,} 삼각형. 형태 상세화로 용량과 로딩 비용은 증가했습니다. 전체 라이브러리는 {result['wholeLibraryGLBCount']:,} GLB / {result['wholeLibraryGLBBytes']:,} bytes입니다. 448개 동시 배치 성능이나 저사양 실물 기기 검증은 수행하지 않았습니다.

밝은 저폴리곤 정적 대표형으로서 자연스러운 큰 형태를 보강한 범위입니다. 품종·아종·성별·연령 전부의 정확한 표본이나 실사 결과가 아니며 리그·스키닝·걷기·비행·수영·AI·새 물리 동작은 포함하지 않습니다. 박물관·동물원·대학 공식 자료는 큰 구조 참고로만 사용했고 외부 사진/텍스처/메시 복제는 없습니다. 기존 자체 제작 도구를 재사용하여 낯선 새 구현/의존성을 도입하지 않았습니다.

중간 검사에서 보강되지 않은 해면 1개와 떠 있는 조개 늑선을 찾아 형상을 수정했고, 미리보기 쓰기 중 중단된 인물 4개는 임시 파일 저장 방식으로 재생성한 뒤 재검사했습니다. 합성 자동 도로와 충돌한 검사 배치는 이미 쓰이는 수동 도로 합성 fixture의 넓은 빈 부지로 옮겼으며 운영 게임 규칙은 변경하지 않았습니다. 기본 실행의 로컬 네트워크 접근 차단은 이전 사용자 합성 검증 승인에 따라 권한 있는 임시 실행으로 확인했습니다. 실제 사용자 자료·DB·배포·커밋·푸시는 변경하지 않았습니다. 다른 채팅의 무관한 변경도 보존했습니다.
'''
    (cell/'REPORT.md').write_text(markdown,encoding='utf-8')
    line='\n\n## 인물·동물 전체 형태 보강 · 2026-10-27\n\nEW-PEOPLE-ANIMALS-20261027: 인물276(사람261·마스코트15), 동물172 = 기존448 GLB 전량 형태 보강. 원본 ZIP 보존, 경로/선택ID 유지. 전체 구조·노드·해시·게임 로더·합성 배치448/448, 회귀10/10, 갤러리와 실제 게임 렌더링19표본 통과. 통합 전후/측면 갤러리·38시트·최신 보고서 갱신. 정적 저폴리곤 한계 및 용량 증가/미검증 동시배치 성능은 셀 REPORT.md. 운영 배포 없음.\n'
    for name in ('WAVE.md','SYNTHESIS.md'):
        p=b.ROOT.parents[1]/'.mece'/name;s=p.read_text(encoding='utf-8')
        if 'EW-PEOPLE-ANIMALS-20261027:' not in s:p.write_text(s+line,encoding='utf-8')
    for p in (b.ROOT/'README.md',b.ROOT/'integration/ASSET_LIBRARY_REPORT.md'):
        s=p.read_text(encoding='utf-8')
        if 'EW-PEOPLE-ANIMALS-20261027:' not in s:p.write_text(s+line+'\n[448개 보강 전후·측면 갤러리]('+('assets/library/characters/realism-refinement/gallery.html' if p.parent==b.ROOT else '../assets/library/characters/realism-refinement/gallery.html')+')\n',encoding='utf-8')
    print(text)
if __name__=='__main__':main()
