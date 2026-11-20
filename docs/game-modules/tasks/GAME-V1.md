# GAME-V1 — 서버형 게임 계약 v1을 관문에 넣는다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-2절(계약 v1), 3-4절 표 1~5번, 5장 GAME-V1, 7장 결정 1. 근거 숫자: `docs/game-modules/reports/GAME-V0-measure.md` 5절.

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0` (폴더 이름은 V0 때 것이지만 지금은 V1용이다)
- 브랜치: `task/GAME-V1-opus` (`task/GSPLIT-plan` 7a556256에서 가름)
- `experiments/eduworld-3d-prototype/assets/`는 이 폴더에 없다(일부러 받지 않음). 이 카드에는 필요 없다.

## 목표
서버형 게임이 5종을 받을 수 있게 관문과 접수 검사를 넓힌다. 실서버에서는 서버형 게임 스위치가 전부 꺼져 있으므로, 이 카드가 병합·배포되어도 동작이 바뀌지 않아야 한다.

## 고칠 파일
`cloud/server_game_package.py`, `cloud/server_game_service.py`, `cloud/server_game_gateway.js`, `cloud/run-server-game.template.yaml`, `cloud/game_service.py`(방의 `runtime_snapshot` 키 목록, 약 1989행), `tests/test_server_game_pipeline.py`, `tests/test_server_game_gateway.js`, `tests/test_server_game_lifecycle_phase2.py`. 같은 주제의 시험 파일이 더 있으면 거기에 더해도 된다. 이 밖의 제품 파일을 고쳐야 하면 이유를 보고에 적는다.

## 구현 결정

### 1. manifest에 받는 새 항목
- `permissions.identity`: `"alias"`(기본) 또는 `"display_name"`. 다른 값은 거부.
- `ui`: 객체. 키는 `modals`, `pointer_lock`, `fullscreen`, `downloads` 네 개뿐이고 값은 참·거짓뿐이다. 없으면 모두 거짓. 모르는 키나 참·거짓이 아닌 값은 거부.
- `normalize_server_manifest`가 정규화해서 돌려주고, 승인 기록(`approval.permissions`)에 `identity`와 `ui`를 남긴다. 검토자가 보는 제출물 상세에 이 두 항목이 드러나야 한다(이미 manifest 전체를 보여 주면 그것으로 충분하다. 확인만 한다).
- 옛 manifest(두 항목이 없는 것)는 지금과 똑같이 통과하고 똑같이 동작한다.

### 2. 실명은 운영자가 낸 게임에만 (사용자 결정 1)
- `identity: "display_name"`은 **제출자가 운영자일 때만 승인된다.** 운영자는 기본 게임 제품의 주인(`gamePlatform/builtinProducts.owner_id`, `cloud/game_service.py`의 기본 제품 코드가 읽는 값)이다.
- 운영자가 아닌 사람이 낸 제출물이 `display_name`을 신청하면 **승인 단계에서 거부**한다(제출·검사는 통과시키고, 승인 API가 409와 분명한 한국어 메시지로 답한다). `owner_id`가 설정되어 있지 않으면 아무도 승인받지 못한다.
- 실행 때는 승인 기록의 값만 믿는다. manifest를 다시 읽지 않는다.

### 3. 게임 서버에 넘기는 신원 (`x-thinkgrow-context`)
- context에 `display_name`을 **항상** 넣는다.
  - 승인된 권한이 `display_name`이면 실제 이름. 교사는 교사 표시 이름, 학생은 학급 명부의 이름. 이름을 찾는 방법은 `cloud/engine_bridge.py`의 `_actor`와 같게 한다(그 파일은 고치지 않는다).
  - 아니면 별명. 학생은 브라우저형 게임 SDK와 같은 `_sdk_alias(run_id, 학생 id)`, 교사는 `"선생님"`.
- 이름은 40자에서 자른다. 줄바꿈·제어 문자는 뺀다. 헤더는 지금처럼 base64url(JSON, UTF-8)이다.
- `actor_id`, `role` 등 기존 필드는 그대로 둔다. 필드 순서나 이름을 바꾸지 않는다.

### 4. 실행 화면 iframe의 권한
- 방을 열 때 고정하는 실행 정보(`runtime_snapshot`)에 승인된 `ui`와 `identity`를 넣는다.
- iframe 속성은 **고정된 표에서만** 만든다. 입력 문자열을 속성에 그대로 넣는 길이 없어야 한다.

| `ui` | 더해지는 것 |
|---|---|
| (기본) | `sandbox="allow-scripts allow-forms"` (지금과 같음) |
| `modals` | `allow-modals` |
| `pointer_lock` | `allow-pointer-lock` |
| `downloads` | `allow-downloads` |
| `fullscreen` | iframe의 `allow="fullscreen"`(필요하면 `allowfullscreen`도). 실행 화면 응답에 `Permissions-Policy`가 있으면 거기서도 막히지 않게 한다 |

- `allow-same-origin`, `allow-top-navigation`(과 그 변형), `allow-popups`(과 그 변형), `allow-popups-to-escape-sandbox`는 어떤 입력으로도 들어가지 않는다.
- `ui`가 없거나 모두 거짓이면 실행 화면 HTML이 지금과 **글자 하나 다르지 않아야** 한다.
- `fullscreen`·`pointer_lock`이 샌드박스(출처 없음) iframe에서 실제로 되는지는 브라우저로 확인한다(아래 시험).

### 5. 한도
- `resources.timeout_seconds` 상한: manifest의 `transports`에 `websocket`, `wss`, `sse` 중 하나가 있으면 3600, 없으면 지금처럼 300.
- `resources.max_concurrency` 상한: 100 → 250.
- `cloud/run-server-game.template.yaml`에 두 값이 실제로 반영되는지 확인하고, 안 되면 반영한다. 관문 쪽에 5분에 맞춘 다른 제한 시간이 있으면 같이 맞춘다(무엇을 찾았는지 보고에 적는다).
- `max_instances` 상한은 건드리지 않는다.

### 6. `/__thinkgrow/` 경로 차단
- 브라우저가 관문을 거쳐 게임에 보내는 요청 중 게임 쪽 경로가 `/__thinkgrow/`로 시작하면 관문이 404로 답하고 게임 서버로 보내지 않는다(HTTP, WebSocket 승격 둘 다).
- 우회를 막는다: 대소문자, `%5f`·`%2f` 같은 인코딩, `//`, `/./`, `/../`. 판단은 게임 서버로 실제 보낼 경로를 정규화한 값으로 한다.
- 관문이 주입하는 `/__thinkgrow_gateway.js`는 그대로 열려 있어야 한다.

## 시험
기존 시험 파일에 더한다. 최소한:
1. 권한이 없으면 context의 `display_name`이 별명이고, 승인된 `display_name` 권한이 있으면 실제 이름이다. 교사·학생 둘 다.
2. 운영자가 아닌 제출자의 `display_name` 신청은 승인이 거부된다. `owner_id`가 없을 때도 거부된다. 운영자의 신청은 승인된다.
3. `ui`가 없으면 실행 화면이 지금과 같다(바이트 비교). `ui` 값마다 표대로 속성이 붙는다.
4. `allow-same-origin`·`allow-top-navigation`·`allow-popups`가 어떤 manifest 입력(모르는 키, 문자열 값, 배열, 공백 섞인 값)으로도 실행 화면에 나오지 않는다.
5. `timeout_seconds` 3600은 실시간 전송을 쓰는 manifest에만 통하고, 아니면 300 초과가 거부된다. `max_concurrency` 250 통과, 251 거부.
6. `/__thinkgrow/state`와 우회 변형들이 브라우저 경로로 404이고 게임 서버에 닿지 않는다. `/__thinkgrow_gateway.js`는 200.
7. 옛 manifest로 제출 → 승인 → 방 열기 → 입장이 지금과 같다(기존 시험이 그대로 통과하는 것으로 본다).
8. 브라우저 시험 하나(Chromium, 로컬 가짜 게임 서버): `ui.fullscreen`·`ui.pointer_lock`을 준 실행 화면에서 `requestFullscreen()`과 `requestPointerLock()`이 되고, 주지 않은 실행 화면에서는 거부된다. `alert`도 같다(`modals`). headless에서 확인할 수 없는 항목은 이유를 적고 속성 검사로 대신한다.

실행 방법
- 기존 시험이 어떻게 도는지 먼저 확인한다(`README.md`의 시험 절이나 `.github/workflows`).
- 브라우저: `NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`, `TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`. 작업 폴더에 `node_modules` 연결을 만들지 않는다.
- 끝나기 전에 서버형 게임·게임 샌드박스 관련 시험 파일 전부(`tests/test_server_game_*.py`, `tests/test_server_game_*.js`, `tests/test_game_sandbox_policy.py`)를 돌린다.
- 이 Windows PC에서 환경 때문에 실패하는 것으로 알려진 시험: pdf.mjs 크기(CRLF), TLS 5초 제한, 전체 백업 25초 제한, Linux 전용 게임 허브·게임 스택 시험, Docker 컨테이너 smoke. 이 밖의 실패는 이 카드가 만든 것인지 가려서 보고한다.

## 건드리지 말 것
- `cloud/games_runtime.js`의 엔진 부분, `cloud/engine_bridge.py`, 브라우저형 게임 경로와 그 SDK, LAN 사본(`교사용_프로그램/**`, `학생용_프로그램/**`, `experiments/**`, `서버/**`, `게임_서버/**`).
- `cloud/deployment-state.json`, `graphify-out/`(커밋하지 않는다).
- 상태 보관(V3), 권한 캐시(V2), 서비스 삭제(V4), 자료 묶음(V5)은 이 카드의 범위가 아니다. 눈에 띄는 문제는 고치지 말고 보고에 적는다.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험(`tests/run_firebase_live.js`, `tests/run_game_execution_live.js`, `tests/run_firebase_preview.js`). 실서버 호출과 변경.
- 푸시, 병합, 브랜치 전환. 다른 세션의 프로세스 종료.

## 끝났다고 볼 조건
- 위 시험이 통과하고, 기존 서버형 게임 시험이 그대로 통과한다.
- 스위치가 꺼진 상태(지금 실서버)에서 달라지는 응답이 없다.
- 커밋은 `task/GAME-V1-opus`에 한다. `tests/tmp_*`는 올리지 않는다.

## 사용자 할 일
- 없음. 병합 뒤 평소처럼 API를 배포해도 스위치가 꺼져 있어 동작이 같다.
