# 독립 학급 개발본 검증

실제 계정·학생 기록·DB·배포 설정을 열지 않고 합성 자료와 새 임시 폴더만 사용합니다.

```powershell
node --test --test-concurrency=1 tests/core.test.cjs tests/map.test.cjs tests/classroom.test.cjs tests/frontend.test.cjs tests/http.test.cjs tests/load.test.cjs tests/gateway.test.cjs tests/terrain.test.cjs tests/roads_and_assets.test.cjs tests/process_lessons.test.cjs tests/stage0_contract.test.cjs tests/stage4.test.cjs tests/stage5.test.cjs tests/stage6.test.cjs tests/stage7.test.cjs
python tests/local_gateway.test.py --node "Node 실행 파일의 전체 경로"
```

Node 검증은 기본 월드·이동·수업, 소유권·충돌·판본·비공개 목표, 두 역할·중복 제출, 정지·복구·실패 저장, 등록/편집/학생 입장 이벤트 함수, HTTP/SSE·합성 30명·온라인 게이트웨이 복사본, 지형 과정·해저 버전 계약, 기존 초안 비변경, 해저/동굴 시각화 호환성을 확인합니다.

Python 검증은 기존 로컬 게이트웨이를 메모리에서 복사·수정한 검증본으로 교사 1명·학생 2명의 개인 인증·학급 범위·학생의 교사 명령 거부·공개 판본·역할 진행을 확인합니다. 실제 인증 저장소는 사용하지 않습니다. 두 게이트웨이 검증은 원래 Thinkgrow 저장소 안에서 실행해야 해당 원본을 찾을 수 있습니다.

기본 부하 검증은 이동 360건입니다. `EDUWORLD_LOAD_TICKS=300`으로 설정하면 약 30초 동안 합성 30명과 이동자 15명이 4,500건을 전송합니다. `EDUWORLD_LOAD_REPORT`에 보고서 경로를 지정하면 JSON으로 저장합니다. 종료된 검증 프로세스가 만든 임시 폴더만 확인 후 정리합니다.

6단계는 최대 지형·합성 아바타·대표 GLB의 성능 계측 경로, 품질 설정, 모든 등록 GLB 파싱과 키보드 접근성 보조를 확인합니다. 이 자동 검증은 실물 기기 실행을 뜻하지 않습니다. 7단계는 네 추가 교과의 다른 서버 과제 구조, 교육과정 검수 메타데이터, 미검수 판본 공개 거부를 확인합니다. 세부 범위는 `integration/STAGE6_REPORT.md`, `integration/STAGE7_REPORT.md`에 기록합니다.

브라우저 검증 순서는 `integration/RELEASE_CHECKLIST.md`에 있습니다. 이번 브라우저 도구에서는 클릭 이벤트 전달이 되지 않았습니다. 합성 미리보기의 화면·비공개 역할·390px 반응형과 PC 기기 점검의 자동 측정을 확인했고, 전체 실제 조작은 미완료로 남겼습니다. DOM 이벤트 함수 단위 검증은 실제 포인터·키보드·터치 검증을 대체하지 않습니다.

```powershell
python tools/integration_patch.py
python tools/local_integration_patch.py
python tools/package.py --output "검토 산출물 폴더"
python tools/check_release.py --output "검토 산출물 폴더" --node "Node 실행 파일 전체 경로"
```

패치 생성은 기존 파일을 읽어 별도 수정안을 만들며 원본을 수정하지 않습니다. 패치 적용 가능성 확인은 저장소 루트에서 `git apply --check`로 수행합니다. 설치 준비 ZIP의 내용·매니페스트·변환된 서버 기동은 별도 검사하며, 미서명 설치 차단도 기대 결과로 확인합니다. 서명키나 실제 설치·배포 상태는 변경하지 않습니다.

## 0.4.0 지형 확장 검증

20×20칸·400칸 한도, 실제 외곽·도로 연결의 시드 변화, 높이 삼각형 보간, 땅/높이 편집의 저장·복원, 경사·광장·도달 가능성 거부, 회전·크기가 있는 임시 프롭, 이전 평면 수업 호환과 서버 높이 판정을 확인합니다. 지형 실험실에서 설정·붓·취소·JSON 저장/가져오기를 확인하고, 기존 두 게이트웨이·30명 검증도 재실행합니다. 실제 학교망·실물 기기 검증과 구분합니다.

최대 지형 부하 검증은 `EDUWORLD_LOAD_TERRAIN=max`로 지정합니다. 20×20 직사각형·산등성이·고저차 강도 24를 사용하며, `EDUWORLD_LOAD_TICKS=300`과 함께 약 30초간 4,500건을 측정합니다.

## 지형 카탈로그·프리셋·편집 도구·레이어·과정 검증 (`tests/terrain.test.cjs`)

사진 항목 전체의 카탈로그 추적(라벨·별칭 일치), 10개 분과 분류·상태·사용 가능 항목 일치(프리셋 12종·도구 104종), 기존 0.4.0 수업의 지문·해시 완전 보존(기본 프리셋에서 땅·높이·길·건물이 바이트 단위로 같음), 12종 프리셋의 결정성과 차이·고유한 지형 효과, 모든 외곽·기복·크기·시드 조합에서 수업 목적지 도달, 하천의 땅 위·간격·경사·중복 규칙과 보행 차단, 목적지 단절·광장 침수 거부, 폭포의 하천 붙임, 호수·우각호·사구·갯벌의 배치 규칙과 해안 전용 제한, 선(와디·조석 하천)·면(범람원 등 하천 인접 규칙)·점(오아시스 보행 차단) 종류별 검증, 수중(물 위 배치)·지하(동굴 통로 앵커) 레이어 규칙과 교사·학생 수업 상태의 기본 표시, 지형 스탬프의 높이 성형·취소·JSON 왕복, 지층 단면·과정 보기의 미저장성과 결정성, 서버가 하천 물에서 이동을 멈추고 실행 중 수업이 이후 초안 편집과 무관함, 편집기의 하천 그리기·완료·취소·되돌리기·다시 실행·점 이동·점 삭제·스탬프 동작을 확인합니다.

## 1·2단계: 교사 자유 도로 편집 및 에셋 등록 구조 검증 (`tests/roads_and_assets.test.cjs`)

- **자유 도로 편집 (1단계):**
  - 버전 표기된 수동 도로망(`roadGraph: { version: 1, nodes, segments }`)의 정규화, 직렬화, JSON 왕복.
  - 베지에 곡선 제어점(`controlPoints`)을 통한 곡선 구간 샘플링, 2D 캔버스 및 3D 뷰 렌더링 리본 연속성, 경로 보행 가능 판정(`walkable`, `canStep`), 곡선 경로점 생성(`path`).
  - 서버 측 물리·안전 제약 검사: 맵 경계 밖 노드, 바다/물 위 노드·구간, 최대 경사(MAX_GRADE = 0.55) 초과, 광장(0, 0) 단절, 목적지(POI) 단절 거부 및 명확한 한국어 오류 반환.
  - 자동 생성 도로와 수동 도로 모드 분리 및 명시적 되돌리기(되돌리기 시 기존 시드 기반 자동 생성 결과 및 해시와 바이트 단위 일치).
- **에셋 등록 구조 및 모델 블록아웃 (2단계):**
  - `EduAssets` 레지스트리: 식별자, 버전, 게임 단위 크기, 바닥 기준점, 회전축, 충돌 경계, 입구 연결점, 재질/출처/라이선스 메타데이터.
  - 레거시 임시 에셋(`builtin:tree`, `builtin:building`, `builtin:sign`) 100% 하위 호환.
  - 새 블록아웃 모델 2종(`blockout:community_center` 마을 회관, `blockout:clock_tower` 마을 시계탑) 등록, 편집기 선택, 0~360° 회전 및 0.4~2.5 크기 조절, 2D 심볼 및 3D 합성 모델 렌더링.
  - 미등록 에셋 ID 및 외부 CDN 주소 안전 거부, 오프라인 패키지 구성 확인.


## 건물 출입 1차 구현 (2026-10-26 사용자 승인)

후속 일괄 적용 검증은 사용자가 합성 검증 추가·실행을 명시적으로 승인했다. `node --test tests/bulk_building_entry.test.cjs tests/building_entry.test.cjs tests/roads_and_assets.test.cjs tests/frontend.test.cjs`로 전체 건물 유형 배정·62종 입구 좌표·12종 실내의 30명 시작 위치와 출구 경로·175종 실제 연결·실패 보고·재실행·입구 수정·서버 공간 분리를 확인한다. `node tests/bulk_building_entry_browser.cjs`는 메모리 서버의 실제 브라우저에서 자동·일괄 연결·되돌리기·입구 조정·진입·이동·복귀와 생성된 12종 오프라인 미리보기를 확인한다. 로그는 `.mece/runs/EW-BULK-ENTRY-20261026/`에 저장한다. 미리보기는 먼저 `python tools/package_entry_preview.py --templates --output C:/Users/oswtv/Documents/Codex/2026-10-26/eduworld-building-entry`로 생성한다.

`node --test tests/building_entry.test.cjs`는 합성 교사·최대 30명 학생과 메모리 저장소만 사용합니다. 실제 위치 변환, 접근 통로, 단층 충돌, 출입 준비·확정·취소·만료, 세대 번호·중복 요청, 같은·다른 건물·학급, 교사 제어와 재접속, GLB 문 구멍, 기존 데이터 보존을 확인합니다. 기존 위의 회귀 검증 명령도 함께 실행합니다.

`node tests/building_entry_browser.cjs`는 번들 Playwright가 있는 경우 메모리상의 별도 개발 서버와 합성 브라우저 문맥으로 편집기 체험, 이동·출입·복귀, 취소·실패, 교사/학생 화면, 좁은 화면과 자원 반복을 확인합니다. 새 패키지를 설치하지 않으며 실제 운영 서버·학생 기록을 사용하지 않습니다. 로그와 화면은 `.mece/cells/EW-BUILDING-ENTRY-20261026/` 또는 `.mece/runs/`에 기록합니다.

`python tools/package_entry_preview.py --output <검토 폴더>`는 3개 시범 건물에 필요한 에셋만 내장한 독립 출입 체험 미리보기를 만듭니다. 전체 정식 배포 ZIP 생성·서명·설치·온라인 배포와 구분합니다. 새 런타임의 기본 패키징 목록과 편집기 단일 HTML 포함은 합성 패키지 검사로 확인합니다.

## 650개 세부 후보 × 2 모델 (2026-10-27)

`node assets/library/buildings/commercial-culture-transport-650x2/source/validate_collection.cjs`는 650개 후보에 A/B가 대응하는지와 실제 GLB 1,300개의 로드·형상 고유성·치수·유한 정점/색·법선·재질·카탈로그·입구·합성 배치를 검사합니다. 닫힌 건물 1,278개는 공통 실내 바인딩/JSON 복원, 열린·설비 구조물 22개는 실내 자동 연결 제외를 확인합니다. 기본 도로 간격을 고려해 배치 축척 0.4~0.6을 사용합니다.

`node --test tests/bulk_building_entry.test.cjs tests/building_entry.test.cjs tests/roads_and_assets.test.cjs tests/frontend.test.cjs`는 전체 출입 대상 1,513종, 실내 제외, 서버 출입/복원, 기존 편집기·등록·패키지 범위를 확인합니다. 임시 저장소와 로컬 서버에 대한 접근이 필요한 일부 검사에서는 실행 환경 권한이 필요합니다. 실제 계정·기록을 사용하지 않습니다.
