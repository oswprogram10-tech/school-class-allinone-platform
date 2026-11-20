# GAME-V0 — 확인 못 한 네 가지를 잰다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 5장 단계 1, 6장 위험 1·2·8.

## 목표
서버 게임 분리 설계가 기대는 가정 네 가지를 숫자로 확인하고 보고서를 남긴다. 제품 코드는 바꾸지 않는다.

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V0-sonnet` (`task/GSPLIT-plan` 805c2c3f에서 가름)
- 이 폴더에는 `experiments/eduworld-3d-prototype/assets/`가 없다(일부러 받지 않음, skip-worktree). 자료가 필요하면 `D:\ThinkGrow-Work\thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets`를 **읽기만** 한다.

## 만들 파일
| 파일 | 내용 | 커밋 |
|---|---|---|
| `docs/game-modules/reports/GAME-V0-measure.md` | 보고서 | 한다 |
| `docs/game-modules/reports/GAME-V0/cache_probe.js` | 측정 1 스크립트 | 한다 |
| `docs/game-modules/reports/GAME-V0/load_probe.js` | 측정 4 스크립트 | 한다 |
| `docs/game-modules/reports/GAME-V0/pkg_check.py` | 측정 2 스크립트 | 한다 |
| `docs/game-modules/reports/GAME-V0/glb_gzip.py` | 측정 3 스크립트 | 한다 |
| `tests/tmp_game_v0/**` | 실행 결과(JSON, 브라우저 프로필, 임시 zip) | **하지 않는다** |

계획 문서는 스크립트를 커밋하지 않는다고 했지만, 보고서의 재현 명령이 실제로 돌아야 하므로 스크립트 네 개는 보고서 옆에 커밋한다(카드에서 바꾼 결정).

## 담당
- 측정 1·4와 보고서 틀, 커밋: Sonnet (`card-implementer`).
- 측정 2·3: Haiku. 스크립트 두 개와 결과 JSON만 만든다. git 명령은 쓰지 않는다.
- 측정 2·3의 보고서 절은 검수 세션(Fable)이 결과를 확인한 뒤 채운다.

## 측정 1 — 샌드박스 iframe의 HTTP 캐시 (`cache_probe.js`)
알고 싶은 것: EduWorld 자료(GLB)를 `Cache-Control: public, max-age=31536000, immutable`로 올렸을 때, 두 번째 수업에서 다시 내려받지 않는 길이 어느 쪽인가.

구성
- Node `http` 서버 둘을 127.0.0.1의 서로 다른 포트에 띄운다.
  - A(앱·관문 역할): 부모 페이지 `/parent.html`과 게임 페이지 `/frame.html`을 준다. 부모는 `<iframe sandbox="allow-scripts allow-forms" src="/frame.html">`를 둔다. 응답은 `Cache-Control: no-store`.
  - B(자료 버킷 역할): `/blob/<이름>.bin`(300KB쯤, 내용 고정)을 준다. 헤더는 `Cache-Control: public, max-age=31536000, immutable`, `Access-Control-Allow-Origin: *`, `ETag`. B는 경로별 요청 수를 센다(조건부 요청 `If-None-Match`도 따로 센다).
- Playwright는 `page.route`를 쓰지 않는다(쓰면 캐시가 꺼진다). 브라우저는 `require('../../../tests/browser_launch_options')`로 띄운다.
- `playwright` 모듈은 `NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`로 찾는다. 작업 폴더에 `node_modules` 연결(junction)을 만들지 않는다.

잴 경우 (각각 B의 요청 수를 적는다)
| # | 누가 받나 | 방법 |
|---|---|---|
| a | 샌드박스 iframe | iframe 안에서 `fetch(B)` |
| b | 부모 문서 | 부모에서 `fetch(B)` |
| c | 부모가 받아 넘김 (설계안) | 부모가 `fetch(B)` → `arrayBuffer()` → `postMessage(buf, '*', [buf])`로 iframe에 전달, iframe이 바이트 수와 해시를 돌려보냄 |

경우마다 세 시점
1. 같은 문서에서 두 번 받기.
2. 같은 브라우저 컨텍스트에서 페이지를 다시 연 뒤 받기.
3. 브라우저를 껐다 켠 뒤 받기 — `chromium.launchPersistentContext(tests/tmp_game_v0/profile-<브라우저>)`로 프로필을 유지한다.

브라우저
- Chromium: 필수. `TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`.
- Playwright WebKit·Firefox: 설치되어 있다(`ms-playwright/webkit-2370`, `firefox-1555`). 돌릴 수 있으면 돌리고, 보고서에 "Playwright WebKit이지 실제 Safari가 아님"이라고 적는다. 안 뜨면 이유를 적고 넘어간다. 이때 `TEST_BROWSER_EXECUTABLE`은 Chromium 전용이므로 다른 브라우저에는 넘기지 않는다.

보고서에 적을 것: 경우 × 시점 × 브라우저 표(요청 수), c에서 iframe이 받은 바이트가 원본과 같은지, 결론 한 줄("부모 중계 설계가 캐시를 탄다/안 탄다").

## 측정 2 — LAN 사본을 패키지 검사에 넣기 (`pkg_check.py`)
게임 파일은 읽기만 한다. zip은 메모리에서 만든다(파일로 남기려면 `tests/tmp_game_v0/`에만).

게임별 묶을 폴더 (지금 API 이미지에 들어가는 것, `cloud/Dockerfile` 기준)
| 게임 | 폴더 |
|---|---|
| alley8 | `교사용_프로그램/alley8/`, `학생용_프로그램/alley8/` |
| donut | `교사용_프로그램/donut/`, `학생용_프로그램/donut/` |
| pico | `교사용_프로그램/pico/`, `학생용_프로그램/pico/` |
| edu-runner-3d | `교사용_프로그램/edu-runner-3d/` |
| eduworld-3d | `experiments/eduworld-3d-prototype/` (자료 폴더 `assets/`는 이 작업 폴더에 없으므로 빠진다. 보고서에 그렇게 적는다) |

- `node_modules/`, `.git/`은 뺀다. 그 밖의 파일은 있는 그대로 넣는다.
- zip 안 경로는 `teacher/...`, `student/...`처럼 영문으로 바꾼다(한글 폴더 이름 때문에 생기는 문제와 게임 파일 문제를 섞지 않으려고). 바꾼 규칙을 보고서에 적는다.

게임마다 두 번
1. 있는 그대로: `inspect_server_package(zip 바이트)`의 결과 또는 예외(코드와 메시지).
2. 최소 manifest를 zip에만 넣어서(게임 폴더에는 쓰지 않는다): 같은 호출. 올바른 manifest 예는 `tests/test_server_game_pipeline.py`의 픽스처와 `cloud/server_game_package.py`의 `normalize_server_manifest`를 본다.

`inspect_server_package`는 첫 번째 문제에서 멈추므로, 규칙별 전체 목록도 따로 낸다. `cloud/server_game_package.py`의 상수를 **가져다 써서**(복사하지 않는다) 센다.
- `PROHIBITED_EXTENSIONS`에 걸리는 파일 목록.
- `SENSITIVE_FILENAMES`에 걸리는 파일 목록.
- `SECRET_SCAN_PATTERNS`에 걸리는 파일과 **패턴 이름, 줄 번호만**. 걸린 문자열 값은 출력하지 않는다.
- 파일 수(한도 500), 푼 크기(한도 100MB), zip 크기(한도 16MB), 압축률(한도 10배), 가장 큰 파일 5개.

결과: `tests/tmp_game_v0/pkg_check.json`과 표준 출력 요약.

## 측정 3 — GLB gzip 압축률 (`glb_gzip.py`)
- 원본: `D:\ThinkGrow-Work\thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets` (읽기만). 이 폴더 밖을 훑지 않는다.
- `asset-catalog.json`에서 종류(family: nature, building, prop, terrain)별 GLB 목록을 얻는다. 종류마다 50개를 `random.Random(20261120)`로 뽑는다. terrain은 25개뿐이므로 전부.
- 파일마다 원본 크기, gzip 6단계 크기, gzip 9단계 크기.
- 종류별·전체: 원본 합계, 압축 합계, 압축률(압축/원본), 파일별 압축률의 최소·중앙·최대, 6단계와 9단계의 걸린 시간.
- `asset-catalog.json` 자체의 gzip 6·9단계 크기도 잰다.
- 결과: `tests/tmp_game_v0/glb_gzip.json`과 표준 출력 요약.

## 측정 4 — 30명일 때 게임 하나가 잡는 동시 요청 (`load_probe.js`)
알고 싶은 것: 학생 30명 + 교사 1명이 한 게임을 할 때 관문(API)을 동시에 지나는 요청이 몇 개인가. API는 지금 동시 80, 서버형 게임 서비스는 최대 100이고, 계획은 실시간 게임의 상한을 250으로 올리려 한다.

방법
- 게임 5종 모두 클라이언트 코드를 읽어 표를 만든다: 클라이언트 하나가 여는 오래 가는 연결(WebSocket·SSE) 수, 플레이 중 짧은 요청의 주기와 초당 건수, 재연결 주기.
- 로컬 실행으로 확인하는 게임: **donut**(SSE + POST)과 **eduworld-3d**(SSE 100ms 전체 상태 + 입력 POST). 가짜 사용자 31명(교사 1, 학생 30)을 스크립트가 직접 흉내 낸다. 브라우저는 쓰지 않는다.
  - 잴 것: 동시에 열려 있는 요청 수의 최대·평균, 초당 요청 수, EduWorld는 학생 한 명이 초당 받는 바이트.
  - 엔진을 띄우는 방법은 `tests/run_engine_capacity_phase2.js`와 `tests/game_execution_phase2_harness.js`를 참고한다(읽기만). 이 하네스가 Windows에서 안 돌면 엔진 프로세스를 직접 띄우고 `서버/classroom_security.js`로 서명 헤더를 만든다. 비밀값은 시험용으로 그 자리에서 만든 값을 쓴다.
  - 127.0.0.1만 쓴다. 실서버를 부르지 않는다.
- alley8·pico·edu-runner-3d는 코드 읽기로 채운다. 의존 모듈은 `D:\ThinkGrow-Work\thinkgrow-school-apply\교사용_프로그램\{pico,edu-runner-3d}\node_modules`에 이미 있다. 시간이 남으면 `NODE_PATH`로 그 폴더를 가리켜 돌려 봐도 된다. **설치는 하지 않는다.**
- 로컬 실행이 막히면 막힌 이유와 함께 "코드 읽기로 추정"이라고 적는다. 추정값과 잰 값을 표에서 구분한다.

보고서에 적을 것: 게임별 표, 31명일 때 동시 요청 최대값, "API 동시 80으로 몇 학급까지 되는가"의 계산, 계획의 상한 250이 맞는지에 대한 의견.

## 보고서 틀 (`GAME-V0-measure.md`)
1. 요약 (측정 네 개의 결론을 한 줄씩, 계획에서 바꿔야 할 것이 있으면 그것)
2. 측정 1 … 5. 측정 4 — 각각 방법, 결과 표, 재현 명령, 못 잰 것
6. 환경 (OS, Node, Python, 브라우저 버전, 날짜)

측정 2·3 절은 제목과 "검수 세션이 채움" 한 줄만 둔다.

## 건드리지 말 것
- 게임 파일(LAN 사본): `교사용_프로그램/**`, `학생용_프로그램/**`, `experiments/eduworld-3d-prototype/**`, `서버/**`, `게임_서버/**`.
- `cloud/**`, `tests/` 아래 기존 파일, `cloud/deployment-state.json`.
- 다른 작업 폴더(`thinkgrow-school-apply`, `-X-sonnet`, `-GSPLIT` 등)는 읽기만 한다.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`.
- live 시험(`tests/run_firebase_live.js`, `tests/run_game_execution_live.js`, `tests/run_firebase_preview.js`), 실서버 호출.
- 푸시, 병합, 브랜치 전환. `graphify-out/` 커밋.
- 다른 세션의 프로세스 종료. 자기가 띄운 서버·브라우저만 끈다.

## 끝났다고 볼 조건
- 보고서에 측정 1·4의 숫자와 재현 명령이 있고, 명령을 그대로 돌리면 같은 종류의 결과가 나온다.
- 스크립트가 끝날 때 자기가 띄운 프로세스를 모두 정리한다.
- `git status`에 커밋할 파일 외에 추적 대상 변경이 없다.

## 사용자 할 일
- 없음.
