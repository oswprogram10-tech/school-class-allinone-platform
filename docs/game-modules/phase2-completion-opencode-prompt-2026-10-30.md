# OpenCode 전달용 프롬프트 — 전체 게임 실행 보완 2차

생각쑥쑥의 전체 게임 실행 보완 계획 중 **2차 묶음(번들 엔진 5종, EduWorld 성능·운영 한도, 승인 서버 게임 패키지 경로)**을 구현·검증하라. 사용자는 이 범위의 작업과 합성 자료 검증을 승인했다. OpenCode는 실제 변경과 실행 근거를 남기고, 완료 후 Codex가 독립 검수한다.

**이번 작업은 로컬·격리된 합성 검증까지다. 3차 온라인 운영 조회·계정 테스트·부하·배포 단계로 넘어가지 마라.**

## 작업 위치와 보존 규칙

작업 루트는 반드시 다음 절대 경로다.

`C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`

시작할 때 절대 경로, 현재 브랜치·HEAD, 수정·미추적 파일 목록과 대상 파일의 기존 diff를 기록한다. 다른 사본에서 작업하거나 기존 변경을 초기화하지 않는다. 이 작업 공간에는 게임 외에도 EduWorld, 자료 이관, 알림, B21/B22 등의 변경이 함께 있다. 이번 작업 범위 밖의 변경을 되돌리거나 일괄 정리·스테이징하지 않는다.

루트 `AGENTS.md`와 `.mece/WAVE.md`의 작업 방식을 지킨다. 먼저 셀 계획을 세우고, 파일 범위가 겹치지 않는 셀로 나눈다. 한 파일을 여러 셀이 동시에 수정하지 않게 한다. 각 셀에 고유 지시·입력·`REPORT.md`를 두고 합성 실행 증거를 `.mece/runs/game-execution-phase2-20261030/` 아래에 남긴다. `.mece/SYNTHESIS.md`는 Codex 소유이므로 수정하지 않는다. 증거에는 실제 개인정보·토큰·비밀값을 남기지 않는다.

이번 프롬프트는 아래 2차 범위의 코드·테스트·문서 수정 권한을 준다. 다음은 범위 밖이다.

- 실제 교사·학생 계정/자료/학급 사용, 운영 Firestore/Auth/Storage 조회·변경
- Cloud Build·Cloud Run·Firebase 운영 프로젝트 호출, 자원 생성·변경, 플래그 활성화, 트래픽 변경, 배포
- Git 커밋·푸시, 새 패키지 설치, 원격 이미지/모델/게임 에셋 다운로드
- EduWorld 에셋의 삭제·이름변경·ID 변경·카탈로그 제거
- 실제 업로드된 교사 게임 코드 실행

이미 실행 중인 로컬 서비스를 임의 종료하지 않는다. 에뮬레이터가 필요하면 현재 포트가 `demo-think-grow`의 예상 서비스인지 확인하고 실행별 `RunId`/`StateFile`을 사용한다. 정리할 때에는 **이번 작업이 직접 시작한** 실행만 정확한 `RunId`로 정리한다. `-StopAll`을 호출하지 않는다. Playwright 또는 다른 패키지를 설치하지 않는다. 기존 Chrome/CDP 하네스와 `tests/run_game_execution_live.js`의 브라우저 제어 코드를 우선 재사용한다. 새 의존성이 꼭 필요하면 설치하지 말고 차단 사유·대체 경로를 보고한다.

## 필수 근거 문서

먼저 아래 문서를 읽고 코드와의 차이를 적는다.

1. 루트 `AGENTS.md`, `README.md`, `cloud/README.md`
2. `.mece/WAVE.md`, 현재 작업과 관련된 기존 셀 지시, `.mece/SYNTHESIS.md` (읽기 전용)
3. 전체 기준: `docs/game-modules/online-game-execution-completion-plan-2026-10-30.md` — 특히 4, 6, 7, 8절
4. 1차 구현 보고: `docs/game-modules/phase1-completion-report-2026-10-30.md`
5. Codex 독립 1차 재검수: `.mece/runs/game-completion-phase1-20261030/codex-p2-recheck-2026-10-30.md`
6. 게임별 기존 보고: `docs/game-modules/online-game-execution-work-report-2026-10-29.md`, `docs/game-modules/online-game-execution-coverage-2026-10-29.md`
7. 기존 엔진 계약: `docs/game-modules/phase-0-inventory.md`, `docs/game-modules/phase-1-module-contract.md`, `docs/game-modules/phase-6-verification.md`
8. 서버 게임 격리 계획: `docs/server-game-infrastructure-setup-2026-10-21.md`

주요 코드·테스트는 다음이다. 시작 전에 더 정확한 의존 관계를 탐색하고 필요 파일을 추가하되 불필요하게 전체 앱을 리팩터링하지 않는다.

- 엔진 런타임·브리지·세션: `cloud/games_runtime.js`, `cloud/engine_bridge.py`, `cloud/engine_state.js`, `cloud/game_service.py`, `cloud/api_server.py`
- 엔진 브라우저 기존 하네스: `tests/run_cloud_engines_browser.js`, `tests/run_game_execution_live.js`, `tests/browser_launch_options.js`
- 게임별 원본: `교사용_프로그램/alley8/`, `교사용_프로그램/donut/`, `교사용_프로그램/pico/`, `게임/source_games/edu-runner-3d/`, `experiments/eduworld-3d-prototype/`
- 승인 서버 게임: `cloud/server_game_service.py`, `cloud/server_game_build.py`, `cloud/server_game_package.py`, `cloud/server_game_gateway.js`, `tests/test_server_game_pipeline.py`, `tests/run_server_game_browser.js`
- 실행 상태·Hosting 연결·준비: `scripts/firebase_prepare.py`, `scripts/firebase_deploy.py`, `cloud/deployment-state.json`, 실제로 필요한 게임 시작/관제실 코드

## 현재 확인된 기준선 — 반드시 최신 상태로 다시 확인

- 엔진 대상은 `alley8`, `donut`, `pico`, `edu-runner-3d`, `eduworld-3d`다. 기존 `tests/run_cloud_engines_browser.js`는 Playwright 의존성으로 작성됐고, **alley8·pico·donut·edu-runner-3d 4종 교사 화면 일부**만 확인한다. EduWorld, 학생 화면/실제 입력, 게임 상태 변화, 교사 반영, 종료·복귀·재접속은 이 검사로 확인되지 않는다. `realWebSockets: true` 같은 출력 상수만으로 실제 WebSocket을 검증했다고 간주하지 않는다.
- `tests/run_game_execution_live.js`와 `tests/run_game_execution_browser.js`는 기존 CDP 방식의 참고 구현이다. 추가 브라우저 패키지를 설치하지 말고 동등한 실제 UI 검증을 작성한다.
- 현재 보고서에는 엔진 최대 동시 수 기본 4, 환경 설정 허용 범위 1~12가 기록돼 있다. 실제 `cloud/games_runtime.js` 동작을 다시 확인하고, 다섯 번째 입장·슬롯 회수·재사용 결과를 관측한다. 측정 전 최대 지원 학급 수를 임의 확정하지 않는다.
- EduWorld의 과거 보고서 자산 수치는 오래됐을 수 있다. 2026-10-30 읽기 전용 조사에서 `experiments/eduworld-3d-prototype/assets`는 약 24,679개 파일/3,393,700,349바이트, GLB 6,070개/1,975,664,804바이트, PNG 미리보기 11,030개/468,069,589바이트, `asset-catalog.json` 약 3.25MB였다. 이는 시작 가설일 뿐이므로 현재 작업 트리·실제 빌드 입력을 다시 측정해 정정한다. `integration/registry.js`와 `scripts/firebase_deploy.py`는 런타임에 GLB를 포함한다. 다른 자산의 포함 여부도 실제 경로로 확인한다.
- EduWorld의 `src/view.js`에는 첫 프레임, FPS/P95, draw calls, triangles, geometry/texture 수, 지원되는 경우 JS heap, GLB 로드 시간·오류 지표가 있다. `performance.html`은 합성 부하 장면이다. 이것만으로 브라우저 콜드 로드, 실제 전송량, 컨테이너 크기, 기기 GPU 성능을 검증했다고 간주하지 않는다.
- 서버 게임 파이프라인 테스트는 인메모리 저장소와 모의 Cloud Build/Run을 사용한다. `tests/run_server_game_browser.js`는 실제 브라우저+합성 HTTP/WebSocket 서버+게이트웨이의 격리를 검사하지만, 승인된 패키지의 제출부터 빌드·실행까지 연결하지 않는다.
- 서버 게임의 운영 실행은 여러 격리·권한 조건에 의해 기본 차단되어 있다. 인프라 문서는 private build pool·Artifact Registry 등의 준비 상태와 미완료 네트워크 격리를 구분한다. **운영 플래그를 켜거나 Cloud Build/Run API를 시험으로 호출하지 않는다.** 로컬 격리 실행을 실제로 증명할 수 없으면 해당 부분은 차단/미검증이라고 보고하고, 모의 흐름을 실제 실행으로 부풀리지 않는다.
- 1차는 Codex 독립 재검수에서 라이브 68/68, 브라우저 모의 14/14, 격리된 프로세스 범위 검사 12/12 통과로 승인됐다. 단, 실제 온라인 운영, 물리 태블릿, 학교망 검증이 아니다. 위 테스트를 다시 돌리는 일은 이번 2차의 핵심 결과에 필요할 때만 한다.

## 셀 분할 권고와 경계

서로 독립인 셀 3개로 구현하되, 사전 검토에서 충돌이 발견되면 파일 소유권을 조정한다.

### 셀 A — 번들 엔진 5종 실제 브라우저 플레이

주요 범위: 엔진 전용 E2E 하네스/픽스처, 필요 최소한의 `cloud/games_runtime.js`·진입/관제 코드 수정. 다른 두 셀의 파일은 수정하지 않는다.

### 셀 B — EduWorld 자산·로딩·성능·동시성 계측

주요 범위: EduWorld 성능 계측·브라우저 측정 스크립트·필요한 EduWorld 전용 자산/로딩 수정·성능 보고. 엔진 공유 게이트웨이·서버 게임 파일은 수정하지 않는다. 셀 A와 겹칠 가능성이 있는 `games_runtime.js` 변경은 셀 A에 요청하고 결과를 병합 검토한다.

### 셀 C — 승인 서버 게임 합성 패키지 전체 흐름

주요 범위: 서버 게임 전용 파이프라인/보안/브라우저 검증 하네스와 문서. 현재 `server_game_*` 파일을 바꿔야 한다면 변경 전 기존 diff와 안전 경계를 기록한다. 번들 게임·EduWorld 소스는 수정하지 않는다.

셀 보고서는 각각 `BUNDLE-ENGINE-BROWSER-20261030`, `EDUWORLD-PERF-20261030`, `SERVER-GAME-LIFECYCLE-20261030`에 둔다. 한 파일을 둘 이상의 셀이 수정하지 않는다. 통합 조정은 OpenCode가 맡되 Codex 전용 `.mece/SYNTHESIS.md`는 건드리지 않는다.

## A. 번들 엔진 다섯 종 — 실제 교사·학생 브라우저 흐름

대상: `alley8`, `donut`, `pico`, `edu-runner-3d`, `eduworld-3d`.

1. 먼저 각 게임의 실행 원본, 패키지/Hosting 경로, 교사·학생 진입점, 전송 방식(HTTP/WS/SSE/Socket.IO), 저장·복구 경로와 현재 완료/종료 동작을 대응표로 만든다. 계획이나 이름만으로 동작을 추정하지 않는다.
2. 각 게임마다 교사 브라우저 세션과 학생 브라우저 세션을 분리한다(별도 CDP browser context/page 및 쿠키 저장소). 실제 제품 진입점·런타임 게이트웨이 경로를 지나도록 한다. 별도 로컬 엔진 프로세스가 필요하면 loopback 임시 포트에서 합성 데이터로만 기동하고, 포트 충돌 때 다른 프로세스를 종료하지 않는다.
3. 게임별로 **실제 UI 조작 한 가지 이상**과 그 결과 상태를 사전에 정의한다. 단순히 HTML이 열리거나 QR이 렌더링되거나 포트가 응답한 것은 플레이 통과가 아니다. 버튼/키보드/터치 입력을 수행하고, 학생 화면의 게임 변화 및 그에 대응하는 교사 화면 상태를 확인한다. 가능한 경우 실제 WebSocket/SSE/Socket.IO의 메시지·재연결도 검증한다.
4. 교사 방 시작 → 학생 입장 → 실제 플레이 → 교사 실시간 상태 확인 → 교사 UI에서 종료 → 학생 종료 안내/추가 제어 차단 → 교사/학생 각각 올바른 화면으로 복귀를 검증한다. API를 직접 호출한 결과는 UI 버튼 동작 확인을 대체하지 않는다.
5. 브라우저 새로고침/짧은 네트워크 단절 후 재입장 시 같은 학급·방의 상태 복구를 확인한다. 엔진 프로세스 재시작도 안전하게 재현 가능한 경우 확인한다. 복구할 수 없을 때에는 미완료 상태를 명시하고 이전 상태가 새 수업의 정답/점수로 오인되지 않게 한다.
6. 타 학급 학생·교사, 학생의 교사 제어, 다른 게임·세션의 토큰 재사용, 만료·철회된 권한이 차단되는지 각 적절한 경계에서 확인한다. 쿠키·브리지 비밀·세션 토큰이 URL, 콘솔, 로그, 학생이 읽는 응답에 노출되지 않게 한다.
7. 각 엔진별 결과를 별도 표로 기록한다: 시작, 교사 진입, 학생 진입, 실제 조작, 상태 변화, 교사 반영, HTTP/WS/SSE 사용, 재접속, 종료, 복귀, 권한 경계. 일부 엔진의 성공을 다섯 종 전체 성공으로 합치지 않는다.
8. 사용 가능한 실제 게임 흐름이 없거나 안전하게 로컬 실행할 환경이 없다면, UI 목업·합성 응답으로 대체해 통과 처리하지 말고 정확히 미검증/환경 차단으로 표시한다.

## B. EduWorld 성능·자산과 엔진 운영 용량

### 자산·패키지·첫 진입 측정

1. 현재 EduWorld 원본 자산 디렉터리의 파일 수·바이트를 확장자·카탈로그 유형별로 계산한다. `asset-catalog.json`과 런타임 `registry.js`, Firebase 준비/배포 스크립트가 각각 어떤 파일을 포함하는지 추적한다.
2. 원본 저장소 크기, 실제 Hosting/엔진 배포 입력 크기(정적/모델 파일 구분), 가능한 경우 현재 로컬에 이미 존재하는 컨테이너 이미지 크기를 분리한다. Docker가 없거나 기준 이미지를 새로 받아야 하는 경우 이미지를 내려받거나 빌드하지 말고 측정 불가로 기록한다. 빌드 컨텍스트 크기와 실제 이미지 크기를 혼동하지 않는다.
3. 신규 의존성이나 네트워크 다운로드 없이 기존 Chrome/CDP로 학생에게 보이는 실제 진입 화면을 측정한다. 캐시 비움 hard reload와 warm reload를 각각 측정한다. 최소 3회씩 반복해 median과 p95(표본 수가 작으면 해석 제한을 표시)를 기록한다.
4. 다음 지표를 구분해 기록한다: 문서 시작→DOM 준비, 학생이 사용할 수 있는 첫 화면, 첫 GLB/3D 프레임, 카탈로그 요청, 실패한 요청, 브라우저가 보고하는 transfer/encoded/decoded 크기, 최초 화면까지 받은 총 바이트, 선택한 GLB 로드 시간. 캐시와 네트워크 측정 환경을 명시하고, `performance.memory`가 없으면 메모리를 0으로 대체하지 않는다.
5. 가능한 경우 loopback 엔진 프로세스와 게이트웨이의 시작 시간, CPU/RSS 피크를 합성 플레이 동안 측정한다. 특정 기기·클라우드 값으로 가장하지 않는다. 로컬에서 컨테이너 빌드가 불가능하거나 브라우저 메모리/CPU API가 없는 항목은 미실행으로 남긴다.

### 지연 로딩 및 자산 보존

1. 현재 `src/assets.js`, GLB 요청 지점, 캐시 동작과 카탈로그 진입 시점부터 확인한다. 측정 결과가 병목을 입증할 때에만 초기 화면에 필요한 범위의 지연 로딩 등 최소 수정안을 적용한다.
2. 기존 에셋을 지우거나 이름/ID를 바꾸거나 카탈로그 항목을 숨기지 않는다. 권리·참조를 추정해 정리하지 않는다. 모든 에셋은 갤러리·게임 배치·교사/학생 역할에서 기존처럼 참조 가능해야 한다.
3. 부하 도구의 30 아바타·10초 벤치마크는 synthetic frame perf이지 실제 기기 통신·수업이라고 부르지 않는다. 기존 `performance.html`, `src/performance.js`, `tests/load.test.cjs` 결과는 보완 자료로 사용하되 사용자 실제 네트워크/물리 GPU와 분리 표기한다.

### 다섯 번째 엔진과 동시 실행 한도

1. `cloud/games_runtime.js`에서 최대 동시 엔진 설정의 실제 입장·슬롯 회수·상태 저장/복구를 추적한다.
2. 현재 코드 기본치 4를 합성 상태로 사용해 엔진 인스턴스/게임 유형을 분산한 5개 입장 요청을 수행한다. 다섯 번째 요청이 문서화된 정책으로 거부 또는 대기되는지 확인한다. 하나를 정상 종료한 뒤 같은 유형과 다른 유형에서 슬롯이 재사용되는지, 첫 세션의 스냅샷/교사·학급 범위가 섞이지 않는지 확인한다.
3. 수명 만료, 교사 종료, 브라우저 단절, 엔진 재시작 후 lease/checkpoint 청소 동작을 확인한다. 실패한 요청의 부분 등록이나 stale slot이 남으면 수정한다.
4. 기본치만으로 안전 용량을 추정하지 않는다. 실제 측정된 지연/CPU/RSS/오류를 기준으로 관측 가능한 제한과 권장 값·근거·운영 비용 변수를 제안한다. 운영 환경변수·Cloud Run 자원은 변경하지 않는다.

## C. 승인 서버 게임 — 합성 패키지 lifecycle과 실제 격리 여부

1. 기존 서비스·빌드 계약·`docs/server-game-infrastructure-setup-2026-10-21.md`의 차단 조건을 확인한다. 특히 코드의 기본 비활성 플래그, 별도 빌드 계정/설정, 격리 네트워크, 런타임 인증을 조사한다.
2. 하나의 **직접 만든 합성 테스트 패키지**만 이용해 제출 → 정적 검증 → 제출자와 다른 승인자 검토 → 빌드 결과·digest 바인딩 → 실행 티켓 교환 → 교사/학생 브라우저 플레이 → 종료·철회까지 연결한다. 테스트 대상 패키지와 코드 내용을 보고서에 요약한다.
3. 파이프라인 테스트의 mock Cloud Build/Run 단계는 계속 `mock`으로 표기한다. 모의 빌드에서 나온 digest·상태를 실제 격리 빌드 성공으로 부르지 않는다.
4. 실제 패키지 실행을 로컬에서 시험할 경우, 이 환경에 이미 준비된 격리 런타임을 먼저 식별한다. **임의 코드가 API나 번들 엔진 프로세스에서 실행되지 않아야 한다.** 별도 일회성 컨테이너/런타임을 쓸 때는 non-root, read-only filesystem, host mount 없음, loopback/전용 network namespace, CPU·메모리·PID 제한, 자동 종료·정리 가능 여부를 실제 확인한다. Docker/런타임이 없거나 이 경계를 입증할 수 없으면 실행하지 말고 미검증으로 보고한다. 보안 플래그를 우회하거나 테스트 전용이라고 운영 게이트를 완화하지 않는다.
5. 금지 항목: `THINKGROW_SERVER_GAMES_ENABLED=1` 등 운영 활성화 플래그 설정, 실제 Cloud Build·Run 호출, 운영 리뷰어 계정/실제 교사 계정 사용, 사용자 제출 ZIP 실행. 이미 운영 인프라가 있다는 이유로 이번 로컬 검증에서 활용하지 않는다.
6. 부정 경계: 미승인/비활성 패키지 거부, 자기 승인 거부, 허용되지 않은 파일·경로·심볼릭 링크·과도한 압축 파일 거부, 승인 digest와 다른 산출물 거부, 만료·재사용·역할/학급/게임 범위가 다른 티켓 거부, 교사 종료/권한 철회 후 기존 세션·HTTP·WebSocket 재사용 거부를 확인한다. 기존 정책이 다른 경우 변경 전에 차이를 보고하고 더 약한 검사를 허용하지 않는다.
7. 실제 브라우저 iframe에서 게임 화면을 조작하고 HTTP와 WS를 통한 합성 상태 변화를 확인한다. 본체 쿠키·Authorization·부모 DOM 접근·다른 기원 요청이 게임에 전달되지 않는지 확인한다. 티켓 비밀은 URL·console·로그에 남기지 않는다.
8. 실제 런타임까지 입증되지 않는 경우 파이프라인 mock과 gateway browser test의 합격 범위를 분리해 기록한다. 2차 완료 기준에서 실제 승인 패키지 격리 실행은 **차단/미완료**로 남기되, 안전한 다른 작업은 마친다.

## 검증·완료 보고

격리된 loopback·`demo-think-grow` 에뮬레이터·합성 학급/교사/학생/패키지만 사용한다. 브라우저 테스트는 임시 프로필·별도 쿠키 문맥을 사용한다. 실행 실패를 숨기는 재시도·sleep·assert 삭제·조건 skip을 추가하지 않는다.

필수 검증 결과:

- 엔진별 교사/학생 UI 실제 플레이 결과 5행과 종합 보안/재접속 결과
- EduWorld 자산 입력과 실제 패키지 포함 범위, 첫 진입 cold/warm 측정 원자료, 반복 수·median/p95·환경 제한
- 엔진 동시 슬롯 4+1, 종료 회수, 재사용·학급 분리 결과
- 승인 서버 패키지의 상태별 결과표: mock 단계, 실제 로컬 격리 실행 여부, 브라우저 HTTP/WS, 종료·철회, 미검증 사항
- 1차의 관련 회귀를 수정된 파일에 한해 필요한 만큼 다시 실행하고, 나머지 1차의 수치는 보고서에서 참고치로 구분한다.
- 새 테스트 의존성이 없는 상태에서 실행할 수 있도록 재현 명령과 필요한 로컬 전제조건을 적는다.

산출물:

1. 셀 3개의 `REPORT.md`, 실제 로그·합성 스크린샷 등 필요한 비밀 없는 증거를 `.mece/runs/game-execution-phase2-20261030/`에 보존한다.
2. `docs/game-modules/phase2-completion-report-2026-10-30.md`에 변경 파일, 실제 구현 여부, 통과/실패/skip/환경차단/미실행을 각각 적는다. 예상값·모의값·실측값을 구분하고, 미완료 게임을 전체 완료로 표현하지 않는다.
3. 기존 기준 문서를 보완할 때 이전 기록을 지우지 말고 날짜별 결과와 Codex 독립 검수 전 상태임을 유지한다.
4. 변경 중 사용자 기존 diff를 덮어썼는지 확인하고, 해당 없는 파일 변경이 없는지 최종 diff를 검토한다. 검토용 변경만 남기고 종료한다.

**이 2차 작업을 완료한 뒤 중단하라. Codex의 검수 결과와 별도 승인이 있기 전에는 운영 상태 조회, 합성 운영 계정 생성, 온라인 부하, Cloud Build/Run, Firebase 설정·트래픽·배포, GitHub commit/push를 시작하지 않는다.**
