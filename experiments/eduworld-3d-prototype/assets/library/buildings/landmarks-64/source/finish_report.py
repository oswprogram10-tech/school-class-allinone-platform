"""Finalize measured pilot results without overwriting the 64-candidate proposal."""
import json,math,re,ast,subprocess
from pathlib import Path
from PIL import Image,ImageDraw
from build_pilot import OUT,GAME,PROJECT,RUN,IDS,font

def main():
    report=json.loads((RUN/'validation.json').read_text(encoding='utf-8'))
    browser=json.loads((RUN/'browser-validation.json').read_text(encoding='utf-8'))
    assert report['allPassed'] and browser['allPassed'] and len(browser['actualGameRenders'])==8 and len(browser['entryChecks'])==5
    regression=(RUN/'regression.txt').read_text(encoding='utf-8-sig')
    assert re.search(r'pass 32',regression) and re.search(r'fail 0',regression)
    rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
    page=OUT/'gallery.html';s=page.read_text(encoding='utf-8')
    if 'entry-preview.html'not in s:s=s.replace('<a href="scale-lineup.png">','<a href="entry-preview.html">게임 체험 지도</a> · <a href="scale-lineup.png">',1)
    page.write_text(s,encoding='utf-8')
    for file in (OUT/'source').glob('*.py'):ast.parse(file.read_text(encoding='utf-8-sig'))
    scripts=re.findall(r'<script>([\s\S]*?)</script>',s)
    for script in scripts:
        result=subprocess.run(['node','--check'],input=script,text=True,capture_output=True)
        assert result.returncode==0,result.stderr
    sheet=Image.new('RGB',(1800,1060),'#f0ede4');draw=ImageDraw.Draw(sheet)
    draw.text((22,18),'실제 게임 3D 로더 · 랜드마크 시범8개',font=font(29),fill='#344b54')
    for i,r in enumerate(rows):
        x=i%4*450;y=70+i//4*480
        with Image.open(OUT/r['candidateId']/'game-render.png')as im:
            im.thumbnail((440,390));sheet.paste(im,(x+(450-im.width)//2,y))
        draw.text((x+14,y+395),r['koreanName'],font=font(21),fill='#344b54')
        draw.text((x+14,y+430),f"{r['triangles']:,}면 · H {r['dimensionsGameUnits']['height']:.2f}",font=font(16),fill='#617579')
    sheet.save(OUT/'game-render-overview.jpg',quality=94)
    data={**report,'regressionsPassed':32,'actualBrowserModels':8,'performance':browser['performance'],
        'reviewStage':'first-eight-awaiting-user-review','remainingCandidates':56,'productionDeployment':False}
    (RUN/'summary.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    research=OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26'
    status={'date':'2026-10-27','status':'pilot-eight-built-awaiting-visual-review','deliveredIds':IDS,'remaining':56,
        'gallery':'../../landmarks-64/gallery.html','gamePreview':'../../landmarks-64/entry-preview.html','modelsRegistered':8,'scope':'phase 1 only; no deployment'}
    # Research folder is two levels beside landmarks-64: from research/topic use ../../.
    (research/'pilot-status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    p=research/'README.md';text=p.read_text(encoding='utf-8')
    if 'pilot-status.json'not in text:p.write_text(text+'\n\n2026-10-27: 첫8개 제작·등록 완료, 나머지56개는 시범 검토 후 진행. [시범 갤러리](../../landmarks-64/gallery.html) · [게임 체험](../../landmarks-64/entry-preview.html) · [상태](pilot-status.json).\n',encoding='utf-8')
    table='\n| 후보 | 삼각형 | 크기 W×D×H |\n|---|---:|---|\n'
    for r in rows:
        d=r['dimensionsGameUnits'];table+=f"| {r['koreanName']} | {r['triangles']:,} | {d['width']:.3f}×{d['depth']:.3f}×{d['height']:.3f} |\n"
    note='\n\n## 시범 실측 결과\n\n8개 합계67,932삼각형·8,609,688바이트(약8.21MiB), 모델당1,568~16,496삼각형. 실제 게임 렌더러로8개를 개별 표시했습니다. 전체5450 GLB, 게임 선택5424개(생성5411+수동13)입니다. 기존5442 GLB와 생성 카탈로그5403개 ID가 보존됐습니다. 회전4×배율2×8개=64가지 합성 배치, 닫힌5개 실내 연결, 열린3개 제외와 실제 관통 공간을 확인했습니다. 기존 관련 회귀32개 통과.\n'+table
    perf=browser['performance'];note+='\n합성 표시 부하(완료 렌더 시간, FPS 아님):\n\n| 모델 수 | 중앙값 ms | 95백분위 ms | 그린 삼각형 | 호출 수 |\n|---:|---:|---:|---:|---:|\n'
    for r in perf['scenarios']:note+=f"| {r['models']} | {r['completedRenderMedianMs']:.2f} | {r['completedRenderP95Ms']:.2f} | {r['triangles']:,} | {r['drawCalls']} |\n"
    note+='\n이 수치는 합성 headless Chrome/SwiftShader에서24회씩 측정했습니다. 실제 교실 PC 성능·200개 동시 배치·메모리 바이트를 보장하지 않습니다. 사용자 검토 전이므로 크기/표현 수준의 최종 확정이나 나머지56개 제작 완료로 표시하지 않습니다. [실제 게임 표시 모아보기](game-render-overview.jpg).\n'
    p=OUT/'README.md';text=p.read_text(encoding='utf-8')
    text=text.split('\n\n## 시범 실측 결과')[0]
    p.write_text(text+note,encoding='utf-8')
    body='''# 랜드마크 시범8개 제작 완료

사용자의 구현 계획 실행 요청에 따라 첫 검토 지점인8개만 제작했다. 원래 계획과 TASK에 명시한 나머지56개는 사용자 시범 검토 이후 대상이다. 각1개 독립 GLB·사양·정면/측면/뒤사선·자료 카드, 통합 검색/실제3D 회전 갤러리·동일 축척판·합성 출입 지도·독립 HTML 체험본 제공. 기존 카탈로그 이름/명세에서 같은8개가 없음을 대조했고 일반 오피스타워/한옥을 인접 후보로 기록했다. 모든 기존 모델의 모든 방향 육안 대조는 수행하지 않았다.

## 제작과 수정

각각 세날개/후퇴/첨탑, 테이퍼/갈라진 정상, 실제 상단 개구부,9개 회전 층군/외부지지,4개 벌어진 다리/격자,피라미드/대각 격자,48개 돌기둥/열린 하층,관통 홍예/2층 지붕을 표현했다. 지붕 첫 시안에서 삼각형 틈을 발견해 연속된4면 곡면으로 재조립했다. 롯데월드타워 창띠를 줄여29,168→16,496삼각형으로 조정했다. 본체·단순 지상 기초만 제작하고 몰·궁전·연못·성곽·복합단지는 추가하지 않았다.

기존 자체 메시/GLB/소프트웨어 미리보기/3D 모달/미리보기 포장 도구를 재사용했다. 새로운 미지의 런타임 기능·라이브러리 도입 없이 기존 도구 범위에서 조형했다. 소프트웨어 렌더링과 실제 게임 THREE/GLB 렌더링 양쪽을 검토했다. 사진·외부 메시·텍스처 복제나 패키지 설치 없음. 공식 KPF/Calatrava/건물 운영기관 자료를 새로 확인했으며 국가유산포털은403으로 재확인하지 못해 기존 조사와 공식 경회루 설명을 사용했다. 출처와 사실/조형 판단 구분은 README 및 개별 DESIGN.md에 기록했다.

## 게임 반영과 검증

8개 기존 배포 소스 폴더 내 라이브러리에서 제작하고 기존 생성 카탈로그를 갱신했다. 닫힌5개는 지상에서 기존 office/culture 공통 단층 실내로 진입한다. 에펠탑·경회루·숭례문은 none·비차단 열린 전시형이다. 높은 마루/전망층/기둥 정밀 충돌·실제 내부/엘리베이터/상층 보행은 미구현이며 완료로 표시하지 않았다.

- 실제 GLB8개 구조·유한 정점/색·인덱스·정규화된 면/노멀·불투명 깊이·원점·치수·파일/형상 해시·형상 고유성 통과. 정상 틈/정상 구멍/탑 아래/기둥 사이/성문 통로5개 위치에서 양방향 실제 메시 광선 검사 통과.
- 회전0/90/180/270×배율0.6/1×8=64가지 합성 배치와 닫힌5개 진입 연결·저장복원·실내 스폰, 열린3개 자동실내 제외 통과. 수동 도로 전시 지도는 기본 목적지를 도로에 연결하고 모든 건물을 배율1로 배치했다. 첫 임시 검증 지도는 목적지 미연결·허용거리 밖 배치로 거부되어 검증 지도만 고쳤다. 게임의 거부 조건을 완화하지 않았다.
- 기존 GLB5442개 SHA256 및 기존 생성 카탈로그5403개 ID 보존. 전체GLB5450, 생성카탈로그5411·수동13=선택5424개. 기존 다른 작업 변경 보존.
- 기존 roads/assets, frontend, building entry, bulk entry 회귀32/32 통과. 첫 제한 환경에서 임시 저장/localhost 오류2개가 발생했으나 승인된 합성 범위에서 실행 가능한 환경으로 재실행해 모두 통과. 이후 일반 실행 환경 자체 생성 오류가 반복되어 같은 승인 범위의 로컬 검증을 정상 실행 환경에서 수행했다. 자동 승인 거부는 없었다.
- 임시 localhost·headless Chrome에서 검색8→1,8개3D모달과 개별 실제 엔진 표시, 오프라인 체험본8개/5바인딩/목록로드 확인. 부하0/1/8/16개, 1280×720, 캐시한 geometry 공유, warmup5·측정24회·GPU완료 대기. 아래는 실제 사용자 장치의 FPS나 메모리 바이트를 뜻하지 않는다. 서버/브라우저 종료.
- Python AST·새 HTML 내 JS 구문·문서/링크/파일·변경 공백 점검. 실제 DB·학생/교사 기록·운영 배포·커밋·푸시 없음.

근거: 같은 RUN의 baseline.json, catalog-before.json, existing-assets-audit.json, validation.json, regression.txt, browser-validation.json, summary.json 및 갤러리/게임 이미지. 로그는 RUN에 보관한다.
'''
    body+='\n추가 확인: 검토용 체험본의 닫힌5개 각각을 실제 화면 버튼으로 진입·공통 실내 GLB 로드·안전 퇴장까지 확인했다. 브라우저 entryChecks5개 및 inside-office/culture.png에 기록했다.\n'
    report_note=note.replace('](game-render-overview.jpg)','](../../../experiments/eduworld-3d-prototype/assets/library/buildings/landmarks-64/game-render-overview.jpg)')
    (PROJECT/'.mece/cells/EW-LANDMARK-PILOT-20261027/REPORT.md').write_text(body+report_note,encoding='utf-8')
    line='\n\n## 랜드마크 시범8개 · 2026-10-27\n\nEW-LANDMARK-PILOT-20261027: 승인 계획의 첫8개 GLB·자료카드·3방향·3D갤러리·동일축척판·게임체험본 제작/등록. 닫힌5공통실내, 열린3제외. 실제 파서/개방광선·64배치·기존5442해시/5403ID 보존, 회귀32 및 브라우저8·부하0/1/8/16 통과. 첫8개는 사용자 시각 검토 전이며 나머지56개 미제작. 셀 REPORT.md 참고. 운영 배포 없음.\n'
    for p in [PROJECT/'.mece/WAVE.md',PROJECT/'.mece/SYNTHESIS.md',GAME/'integration/ASSET_LIBRARY_REPORT.md']:
        text=p.read_text(encoding='utf-8')
        if 'EW-LANDMARK-PILOT-20261027:'not in text:p.write_text(text+line,encoding='utf-8')
    print(json.dumps({k:data[k]for k in ('models','placementScenarios','priorModelsPreserved','triangles','bytes','regressionsPassed','actualBrowserModels','remainingCandidates')},ensure_ascii=False))

if __name__=='__main__':main()
