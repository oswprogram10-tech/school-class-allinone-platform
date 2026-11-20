# GAME-V5 — 자료 묶음을 실행 화면이 대신 받는다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 4-2절(저장 구조), 4-4절(내려받는 길), 4-6절, 5장 GAME-V5, 7장 결정 2. 근거: `docs/game-modules/reports/GAME-V0-measure.md` 2절(샌드박스 iframe이 직접 받으면 캐시가 안 되고, 부모가 받아 넘기면 된다). 자료 묶음의 모양: `docs/game-modules/tasks/GAME-V12.md`와 `scripts/eduworld_asset_pack.py`.

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV12`
- 브랜치: `task/GAME-V5-opus` (`task/GSPLIT-plan` f621015b에서 가름. V1~V3, V12가 들어 있다)
- 같은 시각에 다른 카드(V4a)가 `thinkgrow-school-apply-GV0`에서 `cloud/game_service.py`의 기본 게임 목록 부분과 `cloud/engine_bridge.py`를 고치고 있다. 이 카드는 그 부분을 건드리지 않는다.
- 이 폴더에는 `experiments/eduworld-3d-prototype/assets/`와 `graphify-out/cache/`가 없다(일부러 뺌).

## 목표
EduWorld 3D의 모델 파일(GLB 6천여 개)은 공개 버킷에 내용 해시 주소로 올라간다. 게임 화면은 샌드박스 iframe이라 다른 주소에 닿을 수 없고, 닿게 열어도 브라우저 캐시를 못 쓴다. 그래서 **실행 화면(iframe을 감싼 부모 문서)** 이 게임 대신 자료를 받아 iframe에 넘긴다. 이 카드는 그 길을 만든다. 버킷과 실제 자료는 아직 없다(사용자가 나중에 올린다). 자료 묶음을 쓰지 않는 게임의 동작은 글자 하나 달라지지 않아야 한다.

## 고칠 파일
- `cloud/server_game_gateway.js`(실행 화면, 주입 스크립트)
- `cloud/server_game_package.py`(manifest `asset_packs`), `cloud/server_game_service.py`(승인 기록, 설치 문서, `authorize`·입장권 교환 응답), `cloud/game_service.py`(방 `runtime_snapshot` 키에 `asset_packs` — 그 한 줄만)
- 새 파일 `cloud/asset_packs.json`. `scripts/firebase_deploy.py`의 `SOURCE_FILES`와 `.dockerignore`(허용 목록 방식이다)에 더한다.
- 시험: `tests/test_server_game_gateway.js`, `tests/test_server_game_pipeline.py`, 새 브라우저 시험 `tests/run_server_game_assets_browser.js`

## 구현 결정

### 1. 서버 설정 `cloud/asset_packs.json`
- 모양: `{"<묶음 id>": {"base": "https://storage.googleapis.com/<버킷>", "versions": ["<버전>", …]}}`. 처음에는 빈 객체 `{}`로 커밋한다.
- 읽을 때 검사: 묶음 id는 `[a-z0-9][a-z0-9-]{1,40}`, 버전은 `[A-Za-z0-9._-]{1,32}`, `base`는 `https://storage.googleapis.com/` + 버킷 이름(`[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]`)이고 끝에 `/`·쿼리·조각이 없어야 한다. 하나라도 어긋나면 그 묶음은 없는 것으로 친다(서버가 죽지 않는다).
- 파일은 프로세스가 뜰 때 한 번 읽는다. 시험이 설정을 주입할 수 있게 한다.

### 2. manifest `asset_packs`
- 배열. 항목은 `{"id": "<묶음 id>", "version": "<버전>"}`뿐이다. 최대 4개. 같은 id가 두 번 나오면 거부. 모르는 키, 형식이 틀린 값은 거부.
- 없거나 빈 배열이면 "쓰지 않음"이고, 정규화 결과에 이 키를 넣지 않는다(옛 manifest의 정규화 결과와 해시가 바뀌지 않게. V1의 `ui`와 같은 방식).
- 제출 검사에서는 형식만 본다. **승인할 때** 설정 파일에 그 id·버전이 있는지 확인하고, 없으면 승인을 거부한다(409, 분명한 한국어 메시지). 승인 기록(`approval.permissions`)에 `asset_packs`를 남긴다.
- 설치 문서와 방 `runtime_snapshot`에는 승인 기록의 값(`[{id, version}]`)을 넣는다. `base`는 넣지 않는다.
- 실행할 때(입장권 교환과 `authorize`) 방 snapshot의 `asset_packs`를 **지금의 설정 파일로** 풀어 `[{id, version, base}]`로 돌려준다. 설정에서 빠진 묶음은 응답에서 뺀다(게임은 그 묶음을 받지 못한다. 방은 열린다).

### 3. 실행 화면 (`/server-game-launch`)
- 자료 묶음이 **없으면** 응답 본문과 CSP 헤더가 지금과 바이트까지 같아야 한다.
- 있으면:
  - 응답마다 새로 만든 nonce(128비트 이상 무작위)가 붙은 `<script nonce="…">` 하나를 넣는다. 스크립트 본문은 코드에 고정된 문자열이고, 설정값(`[{id, version, base}]`)은 JSON으로 넣되 HTML·스크립트 문맥에서 깨지지 않게 이스케이프한다(`<`, `>`, `&`, U+2028, U+2029). 요청이나 manifest에서 온 문자열을 스크립트에 그대로 잇지 않는다.
  - CSP에 `script-src 'nonce-<값>'`와 `connect-src <base마다 "https://storage.googleapis.com/<버킷>/">`를 더한다. 그 밖의 지시어는 그대로 둔다. `'unsafe-inline'`·`'unsafe-eval'`을 스크립트에 주지 않는다.
- 부모 스크립트의 동작
  - `message` 이벤트 중 `event.source`가 그 iframe의 `contentWindow`인 것만 받는다. 그 밖의 창에서 온 메시지는 무시한다.
  - 받는 요청: `{type: "tg-asset", id: <요청 번호>, pack: "<묶음 id>", hash: "<sha256 hex 64자>", kind: "glb" | "json"}` 또는 `{type: "tg-asset", id, pack, manifest: true}`(그 묶음의 `packs/<묶음 id>/<버전>/pack.json`).
  - 주소는 부모가 만든다: `<base>/blobs/<해시 앞 2자>/<해시>.<kind>`. 게임이 주소나 경로를 줄 수 없다. `pack`은 이 방에 승인된 묶음이어야 하고, `hash`는 `^[a-f0-9]{64}$`, `kind`는 두 값뿐, `id`는 유한한 정수 또는 64자 이하 문자열이어야 한다. 어긋나면 받지 않고 오류로 답한다.
  - `fetch(주소, {mode: "cors", credentials: "omit", referrerPolicy: "no-referrer"})`. 동시에 6개까지, 나머지는 줄 세운다(대기 2,000개 초과는 오류). 실패하면 0.5초·1.5초 뒤 두 번 더 시도한다. 응답이 200이 아니거나 20MB를 넘으면 오류.
  - 조각(`hash`)은 받은 바이트의 sha256이 `hash`와 같은지 확인한다(`crypto.subtle`). 다르면 오류. `pack.json`은 해시 확인 없이 JSON으로 풀리는지만 본다.
  - 답: `{type: "tg-asset-result", id, ok: true, buffer}`를 `postMessage(…, "*", [buffer])`로 **전송**(복사하지 않음)하거나 `{type: "tg-asset-result", id, ok: false, error: "<짧은 코드>"}`. iframe은 출처가 없어서 대상 출처는 `"*"`일 수밖에 없다. 넘기는 것은 공개 자료뿐이다.
  - 같은 `(pack, hash)` 요청이 겹치면 한 번만 받는다. 다만 버퍼는 전송하면 비므로 요청마다 따로 넘길 수 있게 한다(복사본을 만들거나 기다리던 요청에는 다시 받아 준다. 방법은 정하고 보고).

### 4. 주입 스크립트 (`/__thinkgrow_gateway.js`)
- 자료 묶음이 없으면 지금과 바이트까지 같다.
- 있으면 `window.ThinkgrowGame.assets`를 더한다.
  - `assets.packs`: `[{id, version}]`(`base`는 주지 않는다).
  - `assets.load({pack, hash, kind})` → `Promise<ArrayBuffer>`. `pack`을 생략하면 묶음이 하나일 때 그것. `kind` 기본값은 `"glb"`.
  - `assets.manifest(pack)` → `Promise<object>`(`pack.json`).
  - 부모에게 `postMessage`로 요청하고, 답은 `event.source === window.parent`인 것만 받는다. 60초 안에 답이 없으면 실패.

### 5. 로컬 시험용 주소
- 시험에서 `http://127.0.0.1:<포트>`를 `base`로 쓸 수 있어야 한다. 관문에 이미 있는 `allowLocalUpstream` 같은 시험 전용 옵션으로만 허용하고, 기본값에서는 `https://storage.googleapis.com/`만 통한다. 이 옵션이 운영 코드 경로(`cloud/games_runtime.js`)에서 켜지지 않는지 확인한다.

## 시험
1. 자료 묶음이 없는 게임: 실행 화면 본문·CSP, 주입 스크립트가 V3 때와 바이트까지 같다. manifest 정규화 결과와 해시도 같다.
2. manifest: 형식이 틀린 `asset_packs`(문자열, 모르는 키, 5개, 중복 id, 이상한 버전) 거부. 설정에 없는 묶음은 승인이 거부된다. 설정에 있으면 승인되고 승인 기록·설치 문서·방 snapshot에 `[{id, version}]`이 남는다.
3. 설정에서 묶음을 뺀 뒤에는 실행 응답에 그 묶음이 없다(방은 열린다).
4. 설정 파일 검사: `base`가 다른 호스트, `http:`, 끝에 `/`, 쿼리가 있는 경우 그 묶음이 무시된다.
5. 실행 화면: nonce가 응답마다 다르고, CSP의 `script-src`가 그 nonce뿐이며 `connect-src`가 승인된 버킷 경로뿐이다. 묶음 id·버전에 따옴표·`</script>`·U+2028을 넣어도(설정 검사를 우회했다고 가정한 단위 시험) 스크립트가 깨지지 않는다.
6. 브라우저 시험(`tests/run_server_game_assets_browser.js`, Chromium, 로컬 가짜 버킷과 가짜 게임 서버):
   - 게임이 `ThinkgrowGame.assets.load({hash})`로 받은 바이트가 원본과 같다. `assets.manifest()`가 `pack.json`을 준다.
   - 해시 형식이 아니거나, 승인되지 않은 묶음이거나, 내용이 해시와 다르면(가짜 버킷이 다른 내용을 줌) 실패로 끝난다.
   - 다른 창(같은 페이지에 넣은 두 번째 iframe이나 `window.open` 없이 만들 수 있는 방법)이 보낸 `tg-asset` 메시지는 무시된다.
   - 실행 화면을 다시 연 두 번째 방문에서 같은 자료 요청이 가짜 버킷에 **오지 않는다**(가짜 버킷이 `Cache-Control: public, max-age=31536000, immutable`과 CORS 헤더를 준다. 요청 수를 센다).
   - 게임 iframe이 버킷에 직접 `fetch`하면 CSP에 막힌다(게임 CSP를 열지 않았다는 확인).
   - 동시에 30개를 요청해도 가짜 버킷에 동시에 걸린 요청이 6개를 넘지 않는다.
7. 기존 서버형 게임 시험과 V1~V3 시험이 그대로 통과한다.

실행 방법
- `node --test tests/test_server_game_gateway.js`(`NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\교사용_프로그램\pico\node_modules;D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`), `python -B -m unittest discover -s tests -p "test_server_game_*.py"`, `node tests/run_server_game_ui_browser.js`, 새 브라우저 시험(`TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`), `tests/test_game_sandbox_policy.py`, 배포 파일 목록을 보는 시험(V3이 더한 `test_new_files_ship_with_the_api_image`와 같은 종류).
- 관문 시험 중 타이밍에 기대는 것은 부하가 걸리면 흔들릴 수 있다. 실패하면 그 시험만 다시 돌려 보고, 되풀이되는 실패와 한 번뿐인 실패를 갈라 보고한다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 말고 `git checkout -- .mece/runs`로 되돌린다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `run_server_game_lifecycle_browser.js`, `test_cloud_games_runtime.js`, pdf.mjs 크기(CRLF), TLS 5초 제한, 전체 백업 25초 제한, Linux 전용 게임 허브·게임 스택 시험, Docker 컨테이너 smoke.

## 건드리지 말 것
- 게임 iframe의 CSP(다른 주소를 열지 않는다)와 `sandbox` 표(V1), 권한 캐시(V2), 상태 보관(V3)의 동작.
- `cloud/game_service.py`의 기본 게임 목록·엔진 부분, `cloud/engine_bridge.py`, `cloud/games_runtime.js`의 엔진 부분, LAN 사본, `scripts/eduworld_asset_pack.py`, `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- 버킷 만들기, 올리기, `gcloud` 실행, 실서버·외부 네트워크 호출(127.0.0.1만).
- `npm ci`, `npm install`, `pip install`. live 시험. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V5-opus`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음. 버킷을 만들고 자료를 올린 뒤(`docs/game-modules/runbooks/eduworld-asset-pack.md`) `cloud/asset_packs.json`에 주소와 버전을 적는 변경은 검수 세션이 따로 만든다.
