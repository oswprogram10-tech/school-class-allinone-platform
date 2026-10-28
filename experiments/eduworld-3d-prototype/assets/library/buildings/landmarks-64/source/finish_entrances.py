"""Finish the entrance correction with its own evidence and historical baseline."""
import json,zipfile,io,ast,re,subprocess
from PIL import Image,ImageDraw
from build_pilot import OUT,GAME,PROJECT,font
RUN=PROJECT/'.mece/runs/EW-LANDMARK-ENTRANCES-20261027'

def main():
    browser=json.loads((RUN/'browser-validation.json').read_text(encoding='utf-8'))
    validation=json.loads((RUN/'validation.json').read_text(encoding='utf-8'))
    assert browser['allPassed'] and browser['stairCheck']['roofRestored'] and validation['allPassed']
    for name,count in [('walk-test.txt',5),('regression.txt',32),('classroom-regression.txt',18)]:
        log=(RUN/name).read_text(encoding='utf-8-sig');assert re.search(r'pass '+str(count)+r'\b',log) and re.search(r'fail 0\b',log)
    rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets'];selected=[r for r in rows if r['candidateId']in('CUL-03','HER-09')]
    sheet=Image.new('RGB',(1400,1080),'#f0ede4');draw=ImageDraw.Draw(sheet)
    draw.text((25,16),'입구 보강 · 수정 전 → 수정 후',font=font(28),fill='#344b54')
    with zipfile.ZipFile(RUN/'before.zip')as archive:
        for i,r in enumerate(selected):
            before=Image.open(io.BytesIO(archive.read((GAME.relative_to(PROJECT)/'assets/library/buildings/landmarks-64'/r['preview']).as_posix())))
            after=Image.open(OUT/r['preview'])
            y=66+i*500
            for k,im in enumerate((before,after)):
                im.thumbnail((640,430));sheet.paste(im,(k*700+(700-im.width)//2,y));im.close()
                draw.text((k*700+25,y+433),'수정 전'if k==0 else '수정 후',font=font(18),fill='#617579')
            draw.text((25,y+462),r['koreanName'],font=font(21),fill='#344b54')
    sheet.save(OUT/'entrance-before-after.jpg',quality=94)
    # Update the current review sheet without changing the completed pilot report.
    sheet=Image.new('RGB',(1800,1060),'#f0ede4');draw=ImageDraw.Draw(sheet);draw.text((22,18),'현재 게임 3D 표시 · 루브르 입구·경회루 계단 보강',font=font(29),fill='#344b54')
    for i,r in enumerate(rows):
        x=i%4*450;y=70+i//4*480
        with Image.open(OUT/r['candidateId']/'game-render.png')as im:
            im.thumbnail((440,390));sheet.paste(im,(x+(450-im.width)//2,y))
        draw.text((x+14,y+395),r['koreanName'],font=font(21),fill='#344b54');draw.text((x+14,y+430),f"{r['triangles']:,}면",font=font(16),fill='#617579')
    sheet.save(OUT/'game-render-overview.jpg',quality=94)
    page=OUT/'gallery.html';text=page.read_text(encoding='utf-8')
    text=text.replace('전망대·높은 마루 보행은 별도 기능입니다.','경회루는 계단과 마루 보행을 지원합니다. 다른 건물의 전망대·층간 이동은 별도 기능입니다.')
    if 'href="entry-preview.html"'not in text:text=text.replace('<a href="scale-lineup.png">','<a href="entry-preview.html">게임 체험 지도</a> · <a href="scale-lineup.png">',1)
    if 'entrance-before-after.jpg'not in text:text=text.replace('<a href="overview.jpg">','<a href="entrance-before-after.jpg">입구 수정 전후</a> · <a href="overview.jpg">',1)
    page.write_text(text,encoding='utf-8')
    readme=OUT/'README.md';text=readme.read_text(encoding='utf-8')
    text=text.replace('| 약8 | 열린 전시형·별도 실내 없음 |','| 약8 | 계단→마루·별도 실내 없음 |')
    text=text.replace('전망대·엘리베이터·층간 이동·높은 데크 보행은 추가하지 않았습니다.','경회루의 계단과 마루 보행을 추가했습니다. 다른 건물의 전망대·엘리베이터·층간 이동은 별도입니다.')
    text=text.replace('개별 기둥의 정밀 충돌은 포함하지 않습니다. 경회루 높은 마루나 에펠탑 전망층 위를 걸을 수 있다는 뜻은 아닙니다.','경회루에는 단순화한 기둥·가림막·난간 보행 경계를 적용합니다. 경회루 마루는 실제로 걸을 수 있으며, 에펠탑 전망층 보행은 포함하지 않습니다.')
    text=text.replace('## 시범 실측 결과','## 최초 시범 당시 실측 결과')
    note='''

## 입구·계단 보강 · 2026-10-27

루브르는 기울어진 피라미드 면의 입구를 넓히고 유리 전실·양개문·프레임·손잡이·차양·낮은 진입 단으로 이어지는 게임용 입구를 만들었습니다. 실제 루브르 출입구의 정밀 복원이 아닌 교육용 조형 보강입니다. 기존 공통 전시실 연결은 유지합니다.

경회루는 정면 중앙 계단1개(20단)와 손잡이, 마루 진입부를 추가했습니다. 게임에서 계단을 따라 오르고 마루를 걷고 다시 내려올 수 있습니다. 건물 출입에서 경회루를 고른 뒤 ‘선택 입구에서 체험’을 누르세요. 계단은 방향키·WASD 또는 화살표 버튼으로 이동하며 E를 눌러 별도 방으로 바꾸지 않습니다. 마루에 올라가면 해당 경회루 지붕만 잠시 걷히고 내려오면 복원됩니다. 마루 가장자리·기둥·가림막 경계를 적용하며 지붕이나 다른 층으로 올라가지는 않습니다.

현재 보행 높이는 GLB의 실제 계단과 별도 마루 영역 메타데이터를 사용합니다. 서버와 편집기 체험이 같은 규칙을 쓰고 캐릭터의 기존 y좌표로 지상/계단/마루를 구분합니다. 계단 중간으로 옆에서 올라붙거나 마루 아래에서 위로 자동 이동하지 않습니다. 보행용 통로는 정면 계단 아래에서 같은 방향으로10게임 단위 이어집니다. 평탄한 육상에서 도로와 통로가 닿도록 배치하세요. 임의 지형·수면·자동 낙하·점프·자유로운 다층 물리엔진을 구현한 것은 아닙니다.

[전후 비교](entrance-before-after.jpg) · [게임 체험](entry-preview.html). 같은 GLB 경로·선택 ID를 유지합니다. 다른5448개 모델과 게임 전체 선택5424개 수량은 보존했습니다. 5가지 계단/권위 이동 검사(회전5×배율3 포함), 기존 회귀32·학급18개, 실제 키보드 상승/마루/경계/하강 및 루브르 진입·퇴장 확인을 통과했습니다. 전체8개 게임 파서·64가지 배치도 통과했습니다. 현재8개 합계69,248삼각형·8,780,620바이트이며 이전 시범 측정은 아래 기록과 구분합니다.

기존 Three.js r128/UMD·Node 서버를 유지했습니다. 공식 [Three.js FPS 예시](https://github.com/mrdoob/three.js/blob/dev/examples/games_fps.html), [Octree 문서](https://threejs.org/docs/pages/Octree.html), [MIT](https://github.com/mrdoob/three.js/blob/dev/LICENSE), [최근 r186 릴리스](https://github.com/mrdoob/three.js/releases/tag/r186)와 [캡슐 충돌 이슈](https://github.com/mrdoob/three.js/issues/28660)를 비교했습니다. 유지되는 프로젝트지만 최신 ESM 물리 예시를 현재 런타임·서버에 그대로 넣기보다, 제한된 계단/마루를 직접 정의하는 방식을 택했습니다. 외부 코드 복제·새 의존성 설치는 없습니다. 검증 기록과 변경 전 복구 ZIP은 프로젝트 `.mece/runs/EW-LANDMARK-ENTRANCES-20261027/`에 있습니다.
'''
    if '## 입구·계단 보강'not in text:text+=note
    readme.write_text(text,encoding='utf-8')
    summary={'allPassed':True,'updatedModels':2,'unchangedModels':5448,'registeredModelCount':5424,'regressionPassed':50,'walkTestsPassed':5,'rotationScaleCases':15,'loaderModels':8,'placementCases':64,'stairs':browser['stairCheck'],'existingEntrances':len(browser['entryChecks']),'productionDeployed':False}
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    report='''# 루브르 입구·경회루 계단 보강 완료

요청한2개 모델만 같은 경로/선택ID에서 수정했다. 기존 두 GLB·사양·미리보기와 관련 소스/카탈로그의 before.zip 보존. 루브르 피라미드의 기울어진 전면을 넓게 열고 유리 전실·양개문·프레임·손잡이·진입 단을 결합했다. 기존 culture 실내 연결 유지. 경회루에는 정면 중앙 계단1개20단·손잡이·상부 난간 개구부·보행 영역을 추가했다. 별도 실내 순간 전환으로 계단 기능을 대신하지 않았다.

## 구현 판단

기존 좌표계는 지면만 지원했으므로, 선택적 walkSurface 사양과 검증·카탈로그 전달을 추가했다. 한 경회루의 계단·마루 높이/접근구간·기둥/가림막을 정의하고 같은 이동 함수를 서버 탐험/일반 수업과 편집기 체험에 적용했다. 상태에는 기존 actor.y만 사용한다. 임의 클라이언트 높이 무시. 캐릭터 표시도 서버 높이를 보존한다. 지상/마루를 서로 다른 높이로 판정해 하층에서 상층으로 올라붙지 않으며 계단 측면 진입/마루 가장자리 이탈을 막는다. 배율0.6에서 계단과 마루의 여유가 끊긴 사례를 찾아 연결부를 넓혔다. 경회루만 있는 지도도 탐험 가능하게 했다. 경회루 지붕은 별도 GLB 노드로 분리하고 체험 중인 인스턴스만 임시 숨긴다. 다른 경회루 지붕은 유지하고 내려오면 복원한다.

Three.js 공식 FPS/Octree 예시, MIT 라이선스, 최근 r186 릴리스·관련 충돌 이슈를 확인했다. 현재 포함 버전r128·UMD·권위 Node 이동과 최신 ESM 예시를 비교하고 제한된 메타데이터 계단/마루를 택했다. 최신 Three/물리엔진 설치·외부 코드 복제 없음. 전체3D 물리·점프·낙하·수면·자유 다층 연결로 확장한 것은 아니다. 참고 링크는 에셋 README에 있다.

## 검증과 보존

- 실제 GLB8개의 구조/노멀/면/불투명/치수/원점/해시/개방 공간, 기존 생성ID·선택목록,64가지 배치·5개 공통실내 연결 검사 통과. 원래5442 GLB와 나머지 시범6개 SHA256 보존=다른5448개 보존. 생성5411+수동13=전체선택5424개 유지.
- 새 합성5검사 통과. 회전0/45/90/180/270×배율0.6/1/1.25=15가지 실제 상승/하강 및 발밑 실제 GLB 광선 확인. 지상/상층 구분·중간 옆진입 거부·상층 가장자리/기둥·JSON 복원·서버 탐험/일반 수업 이동과 클라이언트 높이 조작 무시 확인.
- 기존 도로/에셋·frontend·실내출입·일괄출입32, 추가 학급18=기존50검사 통과. 최초 학급 테스트는 제한 환경의 임시 파일 저장 오류였으며 승인된 합성 범위에서 재실행해 통과했다. 검증 fixture는 목적지/도로와 최소 학생수·round 프로토콜에 맞게 수정했으며 제품의 유효성 검사를 낮추지 않았다.
- 실제 합성 Chrome 키보드로 계단 상승→마루 이동→난간 경계→중앙 복귀→하강 확인. 발 높이4.26·지상0.8로 높이차3.46(마루3.44+기초.02). 화면 캐릭터 보간 높이도4.26에 일치.2개 경회루가 있는 임시 렌더에서 한 인스턴스 지붕만 숨김 확인. 루브르 포함 닫힌5개 화면 진입/퇴장,8개3D모달/검색/게임렌더도 통과. 모든 브라우저/로컬 서버 종료.
- Python AST·새/변경 JS·갤러리 스크립트 구문·변경 공백 확인. 스냅샷/기록은 같은 RUN. 원래 사용자 데이터·DB·배포·커밋·푸시·설치 없음. 다른 채팅 변경 보존.

남은 제한: 평탄한 육상과 단순화한 보행 장애물 기준이며 모든 지형과 수면 높이/하부 지형 접지·완전한 인체 높이 충돌·동적 낙하를 처리하지 않는다. 낮은 배율은 게임용 단순 보행이며 실물 인체 치수 검증이 아니다. 현재 경회루 마루 한 층 외에 다른 건물의 높은 데크·층 이동을 일괄 활성화하지 않았다. 56개 후보 제작은 이번 요청에 포함하지 않았다.

산출물: 기존 갤러리·체험본·두 모델과3방향·전후비교·최신 게임표시 시트. 증거: validation.json, walk-test.txt, regression.txt, classroom-regression.txt, browser-validation.json, summary.json, pavilion-on-deck/back-on-ground.png, before.zip.
'''
    (PROJECT/'.mece/cells/EW-LANDMARK-ENTRANCES-20261027/REPORT.md').write_text(report,encoding='utf-8')
    line='\n\n## 루브르 입구·경회루 계단 보강 · 2026-10-27\n\nEW-LANDMARK-ENTRANCES-20261027: 루브르 전실/양개문/진입부, 경회루 계단1개20단·마루 보행·인스턴스별 지붕 걷기 구현. 기존ID/다른5448GLB 보존.15회전/배율 보행·새5검사/기존50검사,8GLB/64배치와 실제 키보드 상승·난간·하강/5실내 출입 통과. 제한은 셀 REPORT.md·에셋 README 참고. 운영 배포 없음.\n'
    for p in [PROJECT/'.mece/WAVE.md',PROJECT/'.mece/SYNTHESIS.md',GAME/'integration/ASSET_LIBRARY_REPORT.md']:
        text=p.read_text(encoding='utf-8')
        if 'EW-LANDMARK-ENTRANCES-20261027:'not in text:p.write_text(text+line,encoding='utf-8')
    for p in (OUT/'source').glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
    for script in re.findall(r'<script>([\s\S]*?)</script>',page.read_text(encoding='utf-8')):
        result=subprocess.run(['node','--check'],input=script,text=True,capture_output=True);assert result.returncode==0,result.stderr
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
