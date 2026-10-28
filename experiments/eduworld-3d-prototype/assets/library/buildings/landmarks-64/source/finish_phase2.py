"""Record phase 2 independently from the completed pilot and entrance work."""
import json,math,re,ast,subprocess
from PIL import Image,ImageDraw
import build_phase2 as p
from publish_collection import scale_sheet
OUT=p.OUT;RUN=p.RUN;GAME=p.GAME;PROJECT=p.PROJECT;b=p.b

def main():
    validation=json.loads((RUN/'validation.json').read_text(encoding='utf-8'));browser=json.loads((RUN/'browser-validation.json').read_text(encoding='utf-8'))
    assert validation['allPassed']and browser['allPassed']and len(browser['renders'])==31 and len(browser['entryChecks'])==24
    log=(RUN/'regression.txt').read_text(encoding='utf-8-sig');assert re.search(r'pass 50\b',log)and re.search(r'fail 0\b',log)
    rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets'];new=[r for r in rows if r['phase']==2]
    for i in range(3):
        subset=new[i*8:(i+1)*8];scale_sheet(subset,f'phase2-scale-{i+1:02d}.png')
        sheet=Image.new('RGB',(1800,70+math.ceil(len(subset)/4)*470),'#f0ede4');draw=ImageDraw.Draw(sheet);draw.text((22,16),f'실제 게임 표시 · 랜드마크2차 · {i+1}/3',font=b.font(28),fill='#344b54')
        for j,r in enumerate(subset):
            x=j%4*450;y=70+j//4*470
            with Image.open(OUT/r['candidateId']/'game-render.png')as im:im.thumbnail((440,385));sheet.paste(im,(x+(450-im.width)//2,y))
            draw.text((x+12,y+390),r['koreanName'],font=b.font(21),fill='#344b54');draw.text((x+12,y+425),r['candidateId']+f" · {r['triangles']:,}면",font=b.font(16),fill='#617579')
        sheet.save(OUT/f'phase2-game-overview-{i+1:02d}.jpg',quality=94)
    readme=OUT/'README.md';text=readme.read_text(encoding='utf-8')
    text=text.replace('# 랜드마크 시범8개','# 랜드마크31개 · 1차8+2차23',1)
    text=text.replace('64개 구현 계획 중 첫 검토 대상으로 SKY-01/04/13/15, TWR-01, CUL-03, HER-09/10을 제작했습니다. 각 후보의 대표 외형1개씩이며 나머지56개는 첫8개 검토 후 진행합니다.','64개 구현 계획 중 첫8개(SKY-01/04/13/15, TWR-01, CUL-03, HER-09/10)에 이어2차23개를 제작했습니다. 후보마다 대표 외형1개씩 총31개이며, 나머지33개는3차·4차 대상입니다.')
    intro='\n\n현재 2차까지 총31개를 제작·게임 등록했습니다. 아래8개 설명은 첫 시범의 기록이며, 최신23개와31개 체험은 다음 링크를 사용하세요. [전체31개 갤러리](gallery.html) · [새23개 모아보기·축척](review-phase2.html) · [31개 게임 체험](phase2-entry-preview.html).\n'
    if '현재 2차까지 총31개'not in text:text=text.split('\n',1)[0]+intro+text.split('\n',1)[1]
    note='''

## 2차 랜드마크23개 · 2026-10-27

승인한 제작 계획의2차23개를 각각 대표형1개씩 추가했습니다. 마천루12·전망탑4·문화건축2·역사건축5개이며 총31개입니다. 3차23개·4차10개, 총33개는 아직 제작 전입니다. 기존8개 GLB와 루브르 입구/경회루 계단은 파일 해시까지 보존했습니다.

새23개는 이름만 달리한 상자 복제가 아니라 후퇴/상향 벌어짐·결정형 삼각 면·아치 크라운·쐐기·다이아몬드/대각 프레임·픽셀 홈·회전 접합 고리·기둥과 구체·다각 패널·물결 지붕·돔·열주·타원 아치·층단 등으로 구분합니다. 큰 프레임은 유리 표면 바깥으로 띄우고, CCTV 중앙 빈 공간·콜로세움 경기장·판테온 천창은 실제 열린 형상으로 남겼습니다. 면 수는 단순 형상이면 적게 두며 예산을 채우기 위해 장식을 늘리지 않았습니다.

타지마할은 앞선 계획에 명시된 중앙 묘당과 네 첨탑만 포함합니다. 정원·모스크·게스트하우스·주변 단지는 포함하지 않습니다. 고층 건물은 지상 공통 실내로 연결하며 실제 전망대나 내부 복원이 아닙니다. 스페이스 니들·콜로세움·대피라미드·엘 카스티요4개는 외관 전시형으로 별도 실내를 만들지 않습니다. 엘 카스티요 계단은 외관용이며 경회루의 보행 기능을 새23개에 일괄 적용하지 않았습니다.

새 모델은 기존과 같은 `SKY-03/ew3d-landmark-sky-03-v1.glb` 형식으로 본 에셋 폴더에 보관합니다. 원점·단위·밝은 불투명 정점색·3방향 미리보기·개별 DESIGN.md·기존 게임 등록 체계를 사용합니다. 일반 도로 블록보다 큰 시설은 넓은 수동 도로 블록 또는 균일 축소 배율을 사용합니다. 새 체험 지도는 넓은36단위 도로 간격에서31개 모두 배율1로 배치했습니다. 기본 자동 도로 합성 검사에서도 닫힌 건물들이0.4~0.6 배율로 출입 연결됨을 확인했습니다. 썸네일은 화면 맞춤이며 축척판은 실제 내보낸 GLB를 다시 읽어 같은 바닥선·배율로 비교합니다.

전체 선택 모델5447개(생성5434+수동13), 전체GLB5473개입니다. 기존5450개 GLB와5411개 생성 선택ID를 보존했습니다. 새23개의 실제GLB/카탈로그/게임로딩·31개 고유형상·회전/배율248가지 배치·24개 공통 실내·기존 회귀50개가 통과했습니다. 실제 브라우저에서31개3D회전/게임렌더·24개 건물 진입/퇴장과 기존 경회루 계단 상승/하강도 확인했습니다.

재생성은 `source/build_phase2.py`, 통합 게시물 갱신은 `source/publish_collection.py`, 카탈로그는 기존 `tools/build_asset_catalog.py`, 실제 파서/전시 지도 검증은 `source/validate_phase2.cjs`, 독립31개 체험본은 `source/build_phase2_preview.py`를 사용합니다. 첫8개용 과거 검증/보고 도구는 그 당시 증거로 유지합니다. 모든 작업 기록과 변경 전 스냅샷은 프로젝트 `.mece/runs/EW-LANDMARK-PHASE2-20261027/`에 있습니다.

## 2차 후보별 제작 결과

| ID | 건물 | 크기 W×D×H | 삼각형 | 출입 |
|---|---|---|---:|---|
'''
    for r in new:
        d=r['dimensionsGameUnits'];note+=f"| {r['candidateId']} | {r['koreanName']} | {d['width']:.2f}×{d['depth']:.2f}×{d['height']:.2f} | {r['triangles']:,} | {'공통 '+r['interiorType'] if r['interiorType']!='none' else '외관 전시'} |\n"
    if '## 2차 랜드마크23개'not in text:text+=note
    readme.write_text(text,encoding='utf-8')
    research=OUT.parent/'research/landmarks-skyscrapers-64-2026-10-26'
    status={'date':'2026-10-27','completedCount':31,'phase1':8,'phase2':23,'nextPhase3':23,'phase4':10,'remainingCount':33,'completedIds':[r['candidateId']for r in rows],'gallery':'../../landmarks-64/gallery.html','preview':'../../landmarks-64/phase2-entry-preview.html','productionDeployment':False}
    (research/'implementation-progress.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    f=research/'README.md';text=f.read_text(encoding='utf-8')
    if 'implementation-progress.json'not in text:f.write_text(text+'\n\n2차까지31개 제작/게임 등록 완료. [전체 갤러리](../../landmarks-64/gallery.html) · [31개 체험](../../landmarks-64/phase2-entry-preview.html) · [전체 진행 현황](implementation-progress.json). 나머지33개는 제작 전입니다.\n',encoding='utf-8')
    summary={**validation,'regressionsPassed':50,'browserModels':31,'browserEntrances':24,'priorPavilionStairs':browser['priorPavilionStairs'],'newTriangleCount':sum(r['triangles']for r in new),'newGLBBytes':sum(r['bytes']for r in new),'newMaxTriangles':max(r['triangles']for r in new),'remainingCandidates':33,'productionDeployment':False}
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    report='''# 랜드마크2차23개 제작 완료

다음 단계 진행 요청에 따라 계획2차의23개를 제작·게임 등록하고 기존8개와 통합31개 갤러리를 제공했다. 원래 계획 ID23개 전부1:1 대응, 후보별 대표 외형1개씩이다. 마천루12·전망탑4·문화2·역사5. 타지마할은 이미 계획에 적힌 중앙 묘당+네 첨탑만 제작했으며 정원/모스크/게스트하우스/부지 세트는 추가하지 않았다.3차23개와4차10개는 미제작으로 남긴다.

## 제작과 검토

기존 자체 mesh/GLB/미리보기/공통 실내/오프라인 포장 도구를 사용했다. 반복 층군, 아치 크라운, 회전체, 단면 보간, 삼각 절삭, 실제 제거한 픽셀 셀, 타원 아치, 돔과 열주 등 후보별 독립 조형이다. 일반 박스/색 변경만으로23종을 만든 것이 아니다. 2차 이미지23개를 검토해 CCTV는 중앙 빈 공간이 보이는 미리보기 각도로 조정하고 리든홀·중국은행의 대각 프레임을 유리 바깥에 강화했다. 콜로세움의 상부 소실 구간 위에 떠 있던 띠를 제거하고 대피라미드는 큰 색 대비를 줄였다. 판테온 천창/CCTV 중앙 빈 공간/콜로세움 경기장 관통은 실제 메시에 남겼다.

기존64개 조사 자료를 사용하고 C.Y.Lee, SOM, ESB운영기관, Shard, RSHP, OMA, KPF, Herzog & de Meuron, Arup, Elbphilharmonie, UNESCO Taj Mahal, Space Needle 공식 페이지12개를 추가 확인했다. 각 모델 DESIGN.md와 sourceReferences는 원래 후보의 직접 출처를 유지한다. 모든23개 공식 자료를 새로 전수 확인했다고 주장하지 않는다. 실측 복원/층수·높이 순위/구조 성능을 주장하지 않으며 게임 수치와 자체 단순화 판단을 구분했다. 외부 메시/이미지 텍스처 복제·새 의존성·새 물리 기능 도입 없음.

23개 기존 보유 대조는 카탈로그 이름/명세 기준이며 새로 이름이 일치하는 기존 모델이 없음을 확인했다. 모든 기존 모델의 모든 시점을 육안 대조한 것이 아니며 그 한계는 audit JSON에 명시했다. 기존8개와 다른 에셋 GLB 전부 파일 해시 보존. 기존 루브르 입구·경회루 계단 기능을 재작성하지 않았다.

## 납품과 검증

- 신규23개의 GLB·사양·3방향69 PNG·설계 카드. 통합31개 manifest·검색/단계/종류 필터·4개 로컬 자체내장3D갤러리, 새23개 모아보기3장·실제 GLB 동일축척3장·실제 게임 렌더링31개 제공.
- 새31개 전시 지도는36단위 수동 도로망/31개 배율1·닫힌24개 공통 실내 연결·열린7개 별도 실내 제외. 기존8개 독립 체험 파일/입구 보강 자료는 유지하고 phase2-entry-preview.html을 별도 제작했다. 새19개는 office/culture 공통 실내, 새4개는 외관 전시다. 전망대·엘리베이터·기자의 내부·엘 카스티요 계단 보행을 추가하지 않았다.
- 전체31개 실제 게임 파서/면/노멀/인덱스/불투명 색/원점/치수/파일·형상 해시/고유형상 및 기존·신규 핵심 개구부 광선 통과. 회전4×배율2×31=248배치·24실내 연결/JSON 복원 통과. 입력 계획23개와 출력23개 대조.
- 기존5450 GLB의 SHA256과5411 생성 카탈로그ID 유지. 전체5473 GLB, 생성5434+수동13=5447선택. 기존 관련 도로/에셋·화면·건물출입·일괄출입·학급 회귀50/50 통과. 테스트는 승인된 합성/임시 저장소/localhost 범위였다.
- 실제 headless Chrome에서 필터31/23/12/1/7, 전체→CCTV deep link,31모달·31게임렌더,24건물 UI진입/퇴장, 경회루 키보드 상승/하강·지붕 복원 확인. 완료 후 브라우저와 서버 종료. 실제 교실 장치·학교망/대량 동시성 성능 보장은 별도다.
- Python AST·새HTML/JS 구문·로컬 파일/링크·변경 공백 확인. 실제 사용자/학생/교사 기록·DB·설치·배포·커밋·푸시 없음. 다른 채팅 변경 보존.

근거: 해당RUN baseline.json, before-eight.zip, catalog-before.json, existing-assets-audit.json, validation.json, regression.txt, browser-validation.json, summary.json 및 modal/png·경회루 체험 이미지. 통합README의 최신23개 표에 실제 치수와 면 수/출입 범위를 기록했다.
'''
    (PROJECT/'.mece/cells/EW-LANDMARK-PHASE2-20261027/REPORT.md').write_text(report,encoding='utf-8')
    line='\n\n## 랜드마크2차23개 · 2026-10-27\n\nEW-LANDMARK-PHASE2-20261027: 계획2차23개 독립 GLB·3방향·설계 카드와 통합31개 갤러리/3D·실제GLB축척·31개 체험 지도 제작·등록. 기존5450 GLB/5411ID 보존,31파서·248배치·24출입·기존50검사·실제31렌더/24진입퇴장/경회루 계단 통과. 전체선택5447. 다음3차23+4차10=33개 미제작. 셀 REPORT.md 참고. 운영 배포 없음.\n'
    for f in [PROJECT/'.mece/WAVE.md',PROJECT/'.mece/SYNTHESIS.md',GAME/'integration/ASSET_LIBRARY_REPORT.md']:
        text=f.read_text(encoding='utf-8')
        if 'EW-LANDMARK-PHASE2-20261027:'not in text:f.write_text(text+line,encoding='utf-8')
    for f in (OUT/'source').glob('*.py'):ast.parse(f.read_text(encoding='utf-8-sig'))
    for name in ['gallery.html','sky-gallery.html','twr-gallery.html','cul-gallery.html','her-gallery.html']:
        for script in re.findall(r'<script>([\s\S]*?)</script>',(OUT/name).read_text(encoding='utf-8')):
            checked=subprocess.run(['node','--check'],input=script,text=True,capture_output=True);assert checked.returncode==0,checked.stderr
    print(json.dumps({k:summary[k]for k in ['models','newModels','placementCases','priorModelsPreserved','newTriangleCount','newGLBBytes','newMaxTriangles','regressionsPassed','remainingCandidates']},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
