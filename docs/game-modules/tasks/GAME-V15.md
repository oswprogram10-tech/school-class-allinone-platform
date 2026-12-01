# GAME-V15 — API 이미지에서 엔진 게임 5종을 뺀다

- 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 5장 GAME-V15
- 앞 조건: 5종(alley8, donut, pico, edu-runner-3d, eduworld-3d)이 2026-12-01에 마켓 서버형 제품으로 전환되고 엔진 길이 모두 은퇴함(런북 6-5 기록). 사용자가 2026-12-02 "V15 시작해"라고 지시.
- 브랜치 `task/GAME-V15-sonnet`, 작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-LOADFEEL-sonnet`.
- 담당: Sonnet(card-implementer). 검수: Opus.

## 목표

온라인 API 이미지(Cloud Run)에서 엔진 게임 5종의 코드·의존 모듈·EduWorld GLB(약 3GB)를 빼고, 엔진 경로(자식 프로세스 띄우기, `/internal/engines/`, 엔진 입장권)를 없앤다. 서버형 게임 관문, 브라우저형 게임, 문항 게임은 그대로 동작해야 한다.

이 카드는 코드만 바꾼다. 배포는 사용자가 한다. 배포한 뒤에는 `--restore-engine`으로 되돌릴 수 없다(엔진 코드가 이미지에 없음).

## 구현 결정

### 1. `cloud/games_runtime.js` — 이름과 진입점은 그대로, 엔진 부분만 삭제
- 파일 이름은 바꾸지 않는다(Dockerfile `CMD`, `scripts/prepare_online_release.py:375`가 이 이름을 쓴다).
- 남길 것: 파이썬 API 띄우기(`spawn ... cloud.api_server`, 포트 18081, `THINKGROW_ENGINE_BRIDGE_SECRET` 주입), `backend()`(이제 `family`는 `server-games`만 씀), `json()`, `createServerGameGateway` 연결(`remoteGames.handle`/`matches`/`upgrade`), `/internal/` 경로 404, 그 밖의 요청을 파이썬으로 넘기는 프록시, SIGTERM 처리.
- 지울 것: `SPECS`, `route`, `cookie`, `entryQuery`, `childHeaders`, `teacherExitLink`, `studentExitLink`, `rewriteHtml`, `snapshot`·`stop`·`releaseEngine`·`availablePort`·`engineFor`, `/engine-launch`, `/game-gateway.js`, `/game-qrcode.js`, `/play/...` 엔진 프록시, 업그레이드 요청의 엔진 분기, `THINKGROW_MAX_GAME_ENGINES`, 임시 폴더(`thinkgrow-engines-`) 만들기.
- `/internal/`로 시작하는 요청은 지금처럼 바깥에서 404(`/internal/engines/`와 `/internal/server-games/` 둘 다 — 간단히 `req.url.startsWith('/internal/')`).
- 서버형 게임이 아닌 WebSocket 업그레이드는 `403`으로 닫는다(지금의 실패 응답과 같게).
- `/play/...` 요청은 따로 다루지 않고 파이썬으로 넘긴다(파이썬이 404).
- `module.exports`는 `{createGateway}`만. 첫 줄 주석은 "Python API + proxy to isolated remote games. Uploaded code is never executed here."처럼 고친다.
- `close()`는 `remoteGames.close()`와 서버 닫기만.

### 2. 내부 호출 인증을 엔진 브리지 밖으로 옮긴다
- 새 파일 `cloud/internal_auth.py`: `require_internal_bearer(authorization)` — 지금 `EngineBridge.require_internal`과 같은 동작(환경 변수 `THINKGROW_ENGINE_BRIDGE_SECRET`, 32자 미만이면 503 `ENGINE_NOT_CONFIGURED`, 다르면 401 `ENGINE_BRIDGE_AUTH_REQUIRED`, `hmac.compare_digest`).
- **환경 변수 이름 `THINKGROW_ENGINE_BRIDGE_SECRET`, `THINKGROW_ENGINE_ORIGIN`은 바꾸지 않는다.** 실서버 설정과 `server_game_service.launch_url`이 이 이름을 쓴다. 에러 코드 문자열도 그대로.
- `cloud/api_server.py`: `/internal/engines/` 분기 전체를 지운다. `/internal/server-games/` 분기는 `internal_auth.require_internal_bearer`를 쓴다. `engines = services.engines`와 `engine_provider=engines` 전달을 지운다.
- `cloud/service_container.py`: `_engines`와 `engines()`를 지운다.
- `cloud/engine_bridge.py`를 지운다.
- `cloud/engine_state.js`는 **지우지 않는다.** LAN 사본(`교사용_프로그램/{alley8,donut,pico,edu-runner-3d}/server.js`)이 `THINKGROW_CLOUD_RUNTIME==='1'`일 때만 `require('../../cloud/engine_state')`를 한다. LAN 사본은 건드리지 않으므로 파일은 저장소에 남기고 온라인 빌드 목록에서만 뺀다.

### 3. `cloud/game_routes.py` — 엔진 입장 경로
- `engine_provider` 인자를 지운다(`dispatch_game_route` 시그니처, 부르는 곳).
- 347행 근처 `engine_provider().issue(...)`를 부르던 경로는 남겨 두되, 5종 id면 409 `ENGINE_GAME_RETIRED`(아래 메시지), 그 밖의 id면 404를 돌려준다. 옛 학생·교사 화면이 이 경로를 불러도 친절한 안내가 나오게 하기 위해서다.

### 4. `cloud/game_service.py` — 은퇴 스위치를 상수로 굳힌다
- `BUILTIN_GAMES`에서 5종 항목을 지운다.
- `BUILTIN_MARKET_INFO`에서 5종 항목을 지운다(마켓의 "생각쑥쑥 기본 제공" 엔진 카드가 없어진다. 마켓 서버형 제품 카드 "선생님 공유"는 그대로).
- `ENGINE_GAME_IDS`는 이름을 `REMOVED_ENGINE_GAME_IDS`로 바꿔 남긴다. 이 5종은 **항상 은퇴한 것으로 본다.** Firestore `gamePlatform/builtinProducts.retired_engines` 필드는 더 읽지 않는다(데이터는 지우지 않는다).
- `retired_engine_ids(config)`와 `GameService.retired_engines()`를 지운다. 부르던 곳은 상수 집합을 쓴다:
  - `start_game`: 5종 id면 409 `ENGINE_GAME_RETIRED`(지금 메시지 그대로). `BUILTIN_GAMES`에 없다고 `_owned_module`로 넘어가지 않게, 이 검사를 먼저 한다.
  - `set_builtin_in_library`: 5종 id는 지금처럼 `BUILTIN_GAME_NOT_FOUND` 404가 된다(항목이 없으므로). 빼기(`present=False`)도 404인데, 관제실 목록에서 이미 안 보이므로 괜찮다.
  - `builtin_library_ids`: 저장된 `builtin_ids`에 5종이 있어도 `BUILTIN_GAMES` 순서로 거르므로 자연히 빠진다. 바꿀 것 없음.
  - `get_status`의 "열려 있던 옛 엔진 방" 처리(1482행 `if retired and class_id:` 블록): 상수 집합으로 바꿔 그대로 유지한다. 다른 학급에 열린 채 남은 엔진 방 2개(alley8, eduworld-3d)가 교사 화면에 "방 닫기만 되는 카드"로 계속 보여야 한다. 그 카드의 `title`은 `BUILTIN_GAMES`에서 못 찾으므로 5종 제목을 담은 작은 상수(`REMOVED_ENGINE_GAME_TITLES`, 지금 `BUILTIN_GAMES`의 제목 그대로)에서 가져온다. `runtime_type`은 `"bundled-engine"`, `engine_retired: True`.
  - 학생 쪽 열린 방 목록(1664행): 5종 방은 지금처럼 건너뛴다.
  - `builtin_catalog`의 `retired` 인자: 지운다(5종은 이미 `BUILTIN_GAMES`에 없음).
  - `engine_configured`, `capabilities.bundled_engine`: 항상 `False`로 둔다(키는 남김 — 화면이 읽는다).
- **방 닫기**는 5종의 옛 방에도 지금처럼 동작해야 한다. `stop`/`close` 경로가 `BUILTIN_GAMES[game_id]`를 바로 읽는 곳이 있으면 `.get()`이나 상수 제목으로 바꿔 KeyError가 나지 않게 한다. 옛 방 닫기 시험을 하나 둔다.
- `cloud/marketplace.py` 1079·1173·1431행의 `self.games.retired_engines()`: 5종은 이제 `BUILTIN_GAMES`에 없으므로 그 분기들이 필요 없으면 지우고, 필요하면 상수 집합을 쓴다. 마켓에서 `builtin-alley8` 같은 id로 오는 요청은 `builtin_game_from_market_id`가 `None`을 돌려 "없는 제품"으로 처리되면 된다.
- 모듈 첫 docstring의 "bundled-engine runtime lease" 문구를 고친다.

### 5. `scripts/builtin_products.py`
- `--retire-engine`, `--restore-engine`, `set_engine_retired()`와 `--status`의 엔진 5종 줄을 지운다. `--status`에는 대신 한 줄 "엔진 게임 5종: 온라인 이미지에서 제거됨(V15), 마켓 서버형 제품으로 운영"을 출력한다(읽기만).
- `docs/game-modules/runbooks/builtin-products.md`에서 두 명령 설명을 지우고 같은 한 줄을 적는다.

### 6. 이미지와 빌드 소스
- `cloud/Dockerfile`
  - `games` 단계(`FROM node:24-bookworm-slim AS games`, pico·edu-runner `npm ci`)를 지운다.
  - node 실행 파일은 관문(`games_runtime.js`)과 retire.js 검사에 필요하다. `COPY --from=scanners /usr/local/bin/node /usr/local/bin/node`로 바꾼다(같은 기반 이미지).
  - EduWorld(`experiments/eduworld-3d-prototype/`), `교사용_프로그램/{alley8,donut}`, `학생용_프로그램/{alley8,donut,pico}`, `서버/classroom_security.js`, `게임_서버/game_gateway.js`, `교사용_프로그램/qrcode.min.js` 복사 줄을 지운다. **먼저 `cloud/` 코드가 이 파일들을 쓰는지 확인한다**(`grep -rn "classroom_security\|game_gateway.js\|qrcode.min" cloud/`). 엔진 관문 말고 쓰는 곳이 있으면 지우지 말고 보고한다.
  - 레이어 순서 주석에서 "3 GB eduworld assets, engine builds"를 지운다.
  - 마지막 `node --check /app/cloud/games_runtime.js`는 남긴다.
- `.dockerignore`: 129~219행 근처의 게임 항목(5종 폴더·EduWorld·LAN 관문 허용 줄)을 지운다. 지운 뒤 Dockerfile이 `COPY`하는 경로가 모두 `.dockerignore`에서 허용되는지 확인한다.
- `scripts/firebase_deploy.py`
  - `SOURCE_FILES`에서 `cloud/engine_bridge.py`, `cloud/engine_state.js`, `서버/classroom_security.js`, `게임_서버/game_gateway.js`, `교사용_프로그램/qrcode.min.js`(6번 첫 확인에서 안 쓰는 것으로 나온 것만)를 빼고 `cloud/internal_auth.py`를 넣는다.
  - `build_source_files()`의 EduWorld 파일 목록·GLB 수집(64~82행)과 게임 폴더 수집(83~104행)을 지운다.
- `.github/workflows/firebase-foundation.yml` 48~53행: "Install trusted bundled engine dependencies" 단계와 `tests/test_cloud_games_runtime.js`가 지워지거나 바뀐 데 맞춰 고친다. `tests/test_game_gateway.js`(LAN 관문 시험)는 LAN 사본을 시험하므로 남긴다 — 단, 그 시험이 pico·edu-runner `node_modules`를 요구하면 그 단계도 남긴다. 판단 근거를 보고한다.
- `cloud/DEPLOYMENT_REPORT.md`에 엔진 이야기가 있으면 한 줄로 "V15에서 제거"를 적는다.

### 7. 시험 파일 — 하나씩 판단하고 표로 보고
원칙: **온라인 엔진 경로(`games_runtime.js`의 엔진 부분, `engine_bridge.py`, `/internal/engines/`)만 시험하는 파일은 지운다.** LAN 사본을 직접 띄워 시험하는 파일(LAN 서버 파일을 `node`로 바로 실행, `THINKGROW_CLOUD_RUNTIME` 없이)은 남긴다. 둘이 섞인 파일은 엔진 경로 부분만 지운다.

대상(계획에 적힌 것과 grep으로 찾은 것):
`tests/test_cloud_games_runtime.js`, `tests/run_bundled_engines_phase2.js`, `tests/run_cloud_engines_browser.js`, `tests/run_engine_capacity_phase2.js`, `tests/run_eduworld_cache_phase2.js`, `tests/run_eduworld_perf_phase2.js`, `tests/test_cloud_eduworld_*`, `tests/test_edu_runner_build_copy.py`, `tests/test_game_engine_retire.py`, `tests/test_game_room_stop.py`, `tests/test_game_execution_handoff.js`, `tests/game_execution_phase2_harness.js`, `tests/test_firebase_completion.py`, `tests/test_review_game_regressions.py`, `tests/test_game_sandbox_policy.py`, `tests/test_server_game_gateway.js`, `tests/test_server_game_pipeline.py`, `tests/test_game_content.py`, 그리고 `grep -rln "engine_bridge\|EngineBridge\|games_runtime\|/internal/engines\|retired_engines\|retire-engine\|bundled-engine" tests/ scripts/`로 나오는 나머지.
- `test_game_engine_retire.py`는 "스위치"가 없어지므로, 남길 가치가 있는 확인(5종 `start_game` 409, 옛 방이 교사 화면에 닫기 전용으로 보임, 학생 목록에서 빠짐, 옛 방 닫기 성공)을 새 파일 `tests/test_engine_games_removed.py`로 옮기고 원래 파일은 지운다.
- `package.json`·시험 목록 파일(`tests/*.txt`, CI 워크플로, `scripts/*` 실행 목록)에서 지운 파일을 부르는 곳도 고친다.

### 8. 건드리지 말 것
- LAN 사본: `교사용_프로그램/{alley8,donut,pico,edu-runner-3d}/**`, `학생용_프로그램/{alley8,donut,pico}/**`, `experiments/eduworld-3d-prototype/**`, `서버/**`, `게임_서버/**`. 읽기만.
- 데이터 코드: `engineStates`·`engineLeases`·`engineSessions`·`engineEntryTokens`를 다루는 백업·보존 기간 삭제 코드(`cloud/backup_*.py`, `cloud/evaluation_materials.py`)와 그 시험. 실서버에 옛 데이터가 남아 있어 보존 기간 삭제가 계속 지워야 한다.
- 서버형 게임 관문(`cloud/server_game_*.js`, `cloud/server_game_*.py`)의 동작, 브라우저형 6종 `BUILTIN_PRODUCT_SOURCES`, 문항 게임.
- 화면 파일(`cloud/site/**`, `학생용_프로그램/*.js`): 고치지 않는다. 화면은 `runtime_type==='bundled-engine'`·`engine_retired`를 이미 견딘다(옛 방 닫기 카드). 시험이 화면 변경을 요구하면 멈추고 보고한다.
- `cloud/deployment-state.json`, `graphify-out/`, `.mece/runs/**`(작업 폴더에 이미 수정된 채 있는 두 파일 포함 — 커밋하지 않는다).

### 9. 시험(완료 조건)
1. `python -c "from scripts.firebase_deploy import build_source_files; ..."`로 결과에 `교사용_프로그램/`·`학생용_프로그램/{alley8,donut,pico}`·`experiments/eduworld-3d-prototype/`·`.glb`·`cloud/engine_bridge.py`가 하나도 없고 `cloud/internal_auth.py`가 있는지. 파일 수와 합계 바이트를 바꾸기 전·후로 보고(앞은 `main`에서 같은 명령).
2. `node --check cloud/games_runtime.js`, `python -m py_compile`로 바꾼 파이썬 파일.
3. 서버형 게임 시험 전체: `node --test tests/test_server_game_gateway.js` 와 서버형 게임 관련 node 시험 전부, `python -m pytest tests/test_server_game_*.py -q`.
4. 게임 서비스·마켓 시험: `python -m pytest tests/test_game_*.py tests/test_marketplace*.py tests/test_engine_games_removed.py -q` (있는 것만).
5. 새 `cloud/internal_auth.py` 시험: 비밀값 없음 503, 짧음 503, 틀림 401, 맞음 통과. `/internal/server-games/` 경로가 새 함수를 쓰는지.
6. `games_runtime.js` 시험(새로 짧게, 기존 파일을 고쳐도 됨): 가짜 파이썬 백엔드로 일반 요청이 넘어가는지, `/internal/engines/x`·`/internal/server-games/x`가 404인지, `/engine-launch`가 파이썬으로 넘어가는지(엔진 처리 안 함), 서버형 게임 경로는 `remoteGames`가 받는지.
7. Docker는 이 PC에서 돌리지 않는다. Dockerfile의 `COPY` 경로가 모두 저장소에 있고 `.dockerignore`에서 허용되는지 스크립트나 눈으로 확인해 보고한다.
8. 전체 로컬 CI는 이 카드에서 돌리지 않는다(검수 뒤 따로).
- 건너뛴 시험은 수와 이유를 보고한다.

### 10. 사용자 할 일(카드 밖)
- 병합 승인, 푸시, API 배포. 배포 뒤 이미지 크기와 5종 한 판씩 확인. API 메모리(2Gi)·인스턴스 수 조정은 따로 본다(런북 `server-games-separation.md` 315행 근처).
