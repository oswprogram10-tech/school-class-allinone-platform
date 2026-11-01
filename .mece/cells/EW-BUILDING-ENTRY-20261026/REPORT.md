# EW-BUILDING-ENTRY-20261026 · 완료

2026-10-26 사용자가 추천 설정의 1차 구현을 승인했다. Codex가 직접 수행했으며 별도 에이전트나 OpenCode 실행은 하지 않았다.

## 지시와 결과 대조

- 같은 페이지의 실외/실내 전환, 같은 건물 인스턴스의 학생 공유, 위쪽 시점, 단층 시범 3종, 교실 실행본과 편집기 우선: 구현 완료.
- 도서관·정원 주택·도시형 한옥의 전용 체험 GLB, 공용 가구/벽 충돌 정의, 실제 문 개구부: 완료. 완성 인테리어 제작과는 구분한다.
- 교사 관찰 공간 선택, 정지/재개/개별 이동/광장 소집/종료, 학생 재접속: 완료.
- 선택적 버전 데이터, 검증된 접근 통로, 실제 Three Y 회전, 서버 위치 세대, 준비/확정/취소/만료, 중복 응답, 실패 저장 복원: 완료.
- 기존 교과 모드 보존, 독립 탐험 모드, 편집기 로컬 체험, 실내 캐시 제한과 해제, 리소스/패키징 목록: 완료.
- 요청 범위 밖의 운영 데이터·본 앱 소스·배포 상태·기존 단독 영어 연습본은 변경하지 않았다. 다층·실내 편집·실내 상호작용·연속 출입은 후속 범위다.

소스 변경은 `experiments/eduworld-3d-prototype/` 아래에 한정했다. 기존 다른 작업의 변경을 보존했다. 신규 파일은 `src/spaces.js`, `server/spaces.cjs`, `src/interior-view.js`, `src/entry-controls.js`, `src/entry-editor.js`, 시범 실내 에셋 3종 및 검사/생성 도구다. 기존 수업·교실·뷰·편집기·정적 제공·패키징 목록을 연결했다.

## 확인 근거

| 검사 | 결과 | 근거 |
|---|---|---|
| 출입 기능 검사 | 14/14 통과 | `entry-tests.log` |
| 실내외 합성 30명 이동 추가 검사 | 통과, 실내 20명/실외 10명, 이동 명령 360건, CPU 처리 약 62ms | `entry-30-movement.log` · 네트워크/기기 실측 아님 |
| 브라우저 실제 조작 | 11개 흐름 통과, 처리되지 않은 페이지 오류 0 | `browser.log`, `browser/report.json` |
| 기존 핵심 회귀 | 48/48 통과 | `regression-core.log` |
| 나머지 기존 회귀 | 46/47 통과, 기존 게이트웨이 문자열 검사 1건 불일치 | `regression-remaining.log` |
| 기존 Python 로컬 게이트웨이 | 합성 교사 1명·학생 2명 인증/범위/편집/발행/판정 통과 | `local-gateway.log` |
| 패키지 사본 | 런타임 43파일·GLB 6개, 교실 ZIP 85파일, 해시/정적 참조/변환 JS/서버 기동/미서명 차단 통과 | `package.log`, `.mece/runs/EW-BUILDING-ENTRY-20261026/package/` |
| 변경 파일 공백 검사 | 통과 | `git diff --check -- experiments/eduworld-3d-prototype` |

출입 검사는 구버전/지문, 실제 행렬 좌표, 접근 통로의 물·경사·충돌 거부, 역할과 무관한 탐험, 원격/오래된/중복/취소/만료 요청, 30명과 학급 범위, 같은 모델을 복제한 두 집의 공간 분리, 가구/벽, 저장 실패 원복과 재시작 후 중복 응답, 교사 제어, 실제 GLB 파서와 문 레이캐스트, 캐시/취소/반복 자원 해제, 회전과 화면 비율별 카메라 구도, HTTP 정적 파일과 오류 코드를 포함한다. 30명 이동을 추가한 항목은 수정 후 해당 항목만 다시 실행해 통과했다.

브라우저는 외부 통신을 차단한 별도 Chrome 문맥에서 실행했다. 오프라인 편집기에서 세 건물 입장/걷기/복귀/퇴장, 390px 화면, 로딩 중 취소/실패/재시도를 확인했다. 메모리 학급 서버에서 학생 2명의 같은 실내 공유, 교사 실내 관찰, 실내 새로고침 재접속과 광장 소집을 확인했다. 여러 Chrome 문맥의 소프트웨어 렌더링 부하로 초기 대기가 초과되어 학급 화면만 테스트에서 10fps·픽셀 비율 0.5로 제한했다. 제품의 렌더링은 바꾸지 않았다. 이 검사는 성능 측정이나 실제 학교 기기 검증이 아니다.

실내 캐시 최대 2종, 12회 전환에서 퇴역 모델 자원 해제, 로딩 중복 합치기/취소, 4개 방위와 두 화면 비율에서 방 경계가 화면 안에 드는 것을 별도 검사했다. 모바일 화면과 교사 관찰 화면은 `browser/editor-home-390.png`, `browser/teacher-shared-interior.png`에 보관했다.

## 남은 기존 검사 불일치

`tests/gateway.test.cjs`의 `runtime registration fixture accepts both baseline and integrated gateway source`는 `if(engine.id==='eduworld-3d')return raw;`라는 정확한 문자열을 요구한다. 현재 본 앱은 이미 `return exitLink ? ... : raw;` 형태로 바뀌어 있어 해당 문자열이 0회다. 이번 작업은 `cloud/games_runtime.js`와 `addRuntime` 함수 본문을 수정하지 않았다. 게이트웨이의 실제 HTTP/신원/학급/체크포인트 흐름과 별도 Python 중계 검사는 통과했다. 본 앱 변경과 이에 대한 기존 검사식 조정은 범위 밖으로 보존했다.

초기 제한된 환경에서 loopback 연결 `EACCES`, OS 임시 폴더의 원자적 파일 교체 `EPERM`을 만났다. 승인된 합성 로컬 서버 검사는 확장 권한으로, 파일 저장 검사는 작업 공간의 새 임시 폴더로 실행해 통과했다. 저장소 코드를 환경 문제에 맞춰 변경하지 않았다. 초기 실패 기록은 별도로 보존했다.

## 전달물과 사용 안내

- 검토용 독립 HTML: `C:/Users/oswtv/Documents/Codex/2026-10-26/eduworld-building-entry/EduWorld_Building_Entry_Pilot.html`
- 안내/범위: `experiments/eduworld-3d-prototype/integration/BUILDING_ENTRY_REPORT.md`
- 재생성: `tools/create_pilot_interiors.py`, `tools/package_entry_preview.py`
- 격리된 패키지 확인: `tools/check_entry_package.py`
- 사전 조사: `integration/proposals/building-entry-2026-10-26/plan.md`, `research-sources.json`

추가 의존성·외부 코드 복사·설치·운영 접근·커밋·푸시·배포는 없었다. 정식 전체 라이브러리의 ZIP 재배포는 하지 않았고 새 런타임과 시범 모델의 패키지 사본만 검증했다.
