# GAME-S2R — 실행 셸의 SDK 다리(R, 앱 쪽)와 게임 출처로 띄우기(S2)

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 2장 S2, 5장 R.
앞 작업:
- P1·P2: 제품·버전, 포인터 설치
- S1/S3 (`task/GAME-S13`): 게임 전용 사이트, 강한 CSP, `scripts/game_origin.py`, `cloud/game-origin/*.js`
- 게임 저장소 `oswprogram10-tech/thinkgrow-games` main `1fa08d5`: SDK v1, 메시지 스키마, 가짜 실행 화면

로컬 경로는 `D:\ThinkGrow-Work\thinkgrow-games`이고, 이 카드에서는 **읽기만** 한다.

## 목표
1. 학생 실행 셸(`cloud/site/game-play.html` + `game-play.js`)이 SDK 메시지를 받는다. 메시지를 확인한 뒤 앱 API로 진행도와 결과를 저장한다.
2. 셸은 내장 정적 게임 4개를 **게임 전용 사이트**에서 `sandbox` iframe으로 띄운다. 게임 사이트 주소가 정해졌을 때만 그렇게 한다.
3. 교사가 게임 방에서 학생 결과를 본다.

## 지금 상태 (코드로 확인함)
**학생 실행 흐름**
- `cloud/site/game-entry.js`가 방에 입장한다.
- 그다음 `sessionStorage['thinkgrow.playTarget']`에 `{game_id, class_id, path, title}`를 넣고 `/game-play.html`로 간다.
- `game-play.js`(고전 스크립트, IIFE)가 하는 일:
  - iframe 하나로 `path`를 띄운다(`/play/<id>/…`, `/games/…`, `/api/games/<id>/content/g/<grant>/…`). iframe에 `sandbox` 속성은 없다. 같은 출처 응답의 CSP `sandbox` 헤더로 격리된다.
  - 10초마다 `room-status`를 확인하고, 방이 닫히면 iframe을 지운다.
  - iframe `load` 때 위치를 읽는다. 위치가 "학생 배움터" 경로이면 최상위 창을 그 경로로 보낸다.

**게임 결과 저장**
- 정적 게임 4개(drawer-sort, shape-clippers, edu-road, colorful-lab)는 결과를 클라우드에 저장하지 않는다(`persists_data:false`).
- fraction_blitz·word_match만 쿠키 SDK(`cloud/site/game-sdk-cloud.js`)와 `minigame_service.py`로 `gameRooms` 참가자의 `mini_progress`에 저장한다.
- 교사 화면(`cloud-games.js` 약 333행)은 이 두 게임에만 "미니게임 점수 새로 보기"를 보여 준다.

**방 문서와 manifest**
- 방 문서 `gameRooms/{game}__{class}`에는 `status`, `run_id`, `participants.{student_id}`(`name`, `run_id`, `state`, `mini_progress` …)가 있다. 학생 `run_id`가 방 `run_id`와 같아야 현재 실행 참가자다.
- 앱 manifest의 `permissions`는 지금 객체(`{scope_required, allowed_roles}`)다. 게임 저장소 SDK 게임의 manifest는 `"sdk": "1"`, `"permissions": ["result","progress","save"]`(목록)를 쓴다.
  - 게임 저장소 세션에 따르면 SDK 예제 zip이 앱 `inspect_package`를 통과했다. 이 카드에서도 테스트로 다시 확인한다.
- `_manifest_runtime_fields`(game_service.py)는 `permissions`가 객체가 아니면 `{}`로 둔다. 그래서 SDK 권한 목록은 지금 어디에도 남지 않는다.

**게임 출처 (S1/S3, 이 카드의 바탕)**
- `cloud/game_origin.json`: `production.game_site`는 아직 자리표시자 `games-<프로젝트>`다. `scripts/game_origin.py`의 `game_site_ready()`는 이때 False다.
- 게임 사이트에는 정적 게임 4개와 도우미 스크립트 2개만 있다. 응답에는 강한 CSP와 `Access-Control-Allow-Origin: *`이 붙는다.
- 게임 사이트의 "← 학생 배움터" 링크(`cloud/game-origin/thinkgrow-game-exit.js`)는 iframe을 앱 주소로 이동시킨다.

**샌드박스 iframe 규칙** (게임 저장소 세션이 Chrome에서 확인함)
- 게임 쪽 `event.origin`은 항상 `"null"`이다. 그래서 `event.source === frame.contentWindow`로만 게임을 가린다.
- 셸이 게임에 답할 때 targetOrigin은 `'*'`다. 그러므로 답에 비밀(세션·토큰)을 넣지 않는다.

## 범위 밖 (건드리지 말 것)
- **업로드 게임**(`/api/games/<id>/content/…`)을 게임 사이트로 옮기는 일. 그 콘텐츠의 CSP를 강하게 바꾸는 일. 이 둘은 이미 올라간 업로드 게임이 깨질 수 있어 T단계 직전 카드에서 한다. 업로드 게임은 지금처럼 앱 출처에서 뜬다. SDK 다리는 업로드 게임에도 똑같이 동작한다.
- SDK `save`/`load` 저장. 셸은 `NOT_AVAILABLE`로 답한다. 실제 저장은 백업 범위까지 다루는 나중 카드에서 한다.
- 교사의 멈춤·재개(`pause`/`resume` 보내기). 메시지 종류는 받아 두되, 이번에는 보내지 않는다.
- 게임 6개의 코드 변경(T단계). `fraction_blitz`·`word_match`의 쿠키 SDK. `minigame_service.py`.
- `firebase.production.json`·`cloud/firebase.json`의 손 편집. 게임 사이트 항목은 `game_origin.py --write`로만 만든다.
- 엔진 게임, 서버형 게임, `서버/`, `학생용_프로그램/`
- 게임 저장소 파일을 고치는 일(읽기·복사만 한다)

## 구현 결정

### 1. SDK 스키마 가져오기 (`scripts/sync_game_sdk.py`, 새 파일)
- `python scripts/sync_game_sdk.py --from <게임 저장소 경로>` 실행 시:
  - `sdk/schema/v1/*.json` → `cloud/game_sdk_schema/v1/` (웹에 나가지 않는 원본 사본, 파일 그대로)
  - `sdk/schema/validate.js` → `cloud/site/game-sdk/validate.mjs` (내용 그대로, 확장자만 `.mjs`)
  - `cloud/site/game-sdk/schema-v1.mjs`를 만든다. 내용은 `export default {index:{…}, files:{"x.schema.json":{…}}}`이고, 위 JSON에서 생성한다. 맨 위 주석에 "생성 파일, 손으로 고치지 말 것"을 적는다.
  - `cloud/game_sdk_schema/SOURCE.json`을 쓴다. 내용은 `{repo:"oswprogram10-tech/thinkgrow-games", commit:<게임 저장소 HEAD>, sdk_version:<index.json sdkVersion>, files:{경로: sha256}}`이다.
- `--check`(저장소 경로 없이)는 두 가지를 확인하고 어긋나면 종료 코드 1을 낸다.
  - `schema-v1.mjs`가 `cloud/game_sdk_schema/v1/*.json`으로 다시 만든 것과 같다.
  - SOURCE.json의 해시가 파일과 같다.
- 줄바꿈은 LF로 쓴다(`newline=""`/bytes). `.gitattributes`에 위 경로를 `eol=lf`로 더한다(없으면 만든다. 있으면 줄만 더함).
- 실행해서 지금 게임 저장소 `1fa08d5`의 파일을 넣고 커밋한다.

### 2. 셸 규칙 모듈 (`cloud/site/game-shell-core.mjs`, 새 파일)
- 게임 저장소 `tools/dev-shell/shell-core.js`의 규칙을 옮긴다. DOM·네트워크는 없다.
- `import {validate} from './game-sdk/validate.mjs'`, `import schemas from './game-sdk/schema-v1.mjs'`
- `createShellCore({permissions, startInfo, now})`
  - `receive(data)`를 내보낸다. 결과는 `{ignored, reply, accepted, code, type, payload}`이다.
  - 셸이 할 일은 `type`으로 알려 준다(`ready`, `progress`, `result`, `error`, `exit`).
- 거부 규칙(참고 구현과 같은 코드 문자열)
  - `NOT_THINKGROW`: 무시하고 답하지 않는다.
  - `VERSION_UNSUPPORTED`: 현재 주 버전 1과 그 앞 주 버전만 받는다. 지금은 1만 있다.
  - `INVALID_MESSAGE`, `INVALID_PAYLOAD`: 스키마 위반. `score > maxScore`, `correct > total`도 여기에 든다.
  - `UNKNOWN_TYPE`
  - `NOT_READY`: `ready` 전 요청
  - `PERMISSION_DENIED`: 선언하지 않은 권한
  - `RATE_LIMITED`: 진행 보고 간격 900ms 미만, 또는 오류 보고 20개 초과
  - `ALREADY_SUBMITTED`: 결과 2회
  - `RUN_ENDED`, `EXITED`
- `save`·`load`: 권한 확인 뒤 `NOT_AVAILABLE`("이 버전에서는 저장을 지원하지 않습니다")로 답한다. 권한이 없으면 먼저 `PERMISSION_DENIED`.
- 메시지 크기: `JSON.stringify(data)`가 65536바이트(UTF-8)를 넘으면 무시한다(답하지 않음).
- `exit`는 답하지 않는다(참고 구현과 같음).

### 3. 실행 셸 (`cloud/site/game-play.html`, `game-play.js`)
- 모듈 전환
  - `game-play.html`은 `<script type="module" src="/game-play.js">`로 바꾼다.
  - `game-play.js`는 2번 모듈과 `/game-origin-config.mjs`(4번)를 import한다.
  - 지금 하는 일(입장 정보 읽기, 방 확인, 닫힘 처리, 학생 배움터 링크 처리)은 그대로 둔다.
  - `game-play.js`를 문자열이나 vm으로 읽는 기존 테스트가 있으면 함께 고친다(`grep -rn "game-play.js" tests`).
- 실행 정보
  - 셸이 iframe을 띄운 뒤 `GET /api/games/{id}/play-session?class_id=`를 부른다(5번).
  - 응답의 `sdk_major`가 null이면 SDK 다리를 켜지 않는다. 메시지는 무시한다. 단, 아래 "종료 메시지"는 받는다.
  - 실패해도 게임은 계속 돈다. 다리만 꺼지고, 게임이 `ready`를 보내면 `SHELL_ERROR`로 답한다.
- 메시지 받기
  - `window.addEventListener('message', …)`
  - `event.source !== frame.contentWindow`이면 무시한다. `event.origin`은 보지 않는다.
  - `core.receive(event.data)` 결과의 `reply`가 있으면 `frame.contentWindow.postMessage(reply,'*')`로 보낸다.
  - `ready`: 응답에 시작 정보를 담는다. `{runId, alias, lang:'ko', mode:'play', config:{}, permissions, gameVersion, shellMajor:1}`이고, `gameId`는 스키마 패턴에 맞을 때만 넣는다. 서버 값을 쓴다.
  - `progress`: `POST /api/games/{id}/sdk-progress` `{class_id, run_id, value, stage}`. 서버가 성공하면 `{ok:true}`, 실패하면 `{ok:false,error:{code:'SAVE_FAILED',…}}`로 답한다. 네트워크 오류로 게임을 끝내지 않는다.
  - `result`: `POST /api/games/{id}/sdk-result` `{class_id, run_id, score, max_score, correct, total, duration_ms}`. 성공 시 `{ok:true,data:{saved:true}}`로 답한다. 실패 시 서버 오류 코드를 그대로 쓴다(예: `ALREADY_SUBMITTED`). 네트워크 오류는 `SAVE_FAILED`이고, 다리는 같은 결과를 1회 다시 보낼 수 있게 core의 결과 상태를 되돌린다.
  - `error`: 서버로 보내지 않는다. 답만 한다(개인정보 방지).
  - `exit`: `finish('exit')`. 끝 화면 문구는 "게임을 마쳤습니다."
- 종료 메시지(SDK가 아닌 게임 포함): 게임 사이트의 "← 학생 배움터" 링크가 보내는 `{sdk:'thinkgrow',v:1,id:…,type:'exit',payload:{reason:'quit'}}`. `event.source`가 맞고 envelope 스키마가 맞으면, `ready` 여부와 상관없이 `clearTarget()` 후 `location.replace('/학생용_프로그램/essay.html')`.
- 방이 닫히거나 회수되면(`finish('stopped'|'revoked')`) 할 일:
  - iframe을 지우기 전에 `{sdk:'thinkgrow',v:1,id:'shell-end-<n>',type:'end',payload:{reason:'teacher'|'revoked'}}`를 보낸다.
  - 그 뒤 기존처럼 지운다(기다리지 않음).
- 시작 정보·답에 세션 쿠키 값, 콘텐츠 입장권, 학생 실명·id를 넣지 않는다.

### 4. 게임 사이트로 띄우기 (S2)
- `scripts/firebase_prepare.py`가 앱 사이트에 `game-origin-config.mjs`를 생성해 넣는다.
  - 내용: `export const GAME_ORIGIN = "https://<game_site>.web.app";`
  - `game_origin.game_site_ready(config)`가 False이면 `null`을 넣는다.
  - 원본 파일은 두지 않는다(빌드가 만듦). `cloud/site/`에 같은 이름 파일이 있으면 빌드가 거부한다.
- `game-play.js`의 iframe 주소 정하기
  - 아래 세 조건이 모두 맞으면 `src = GAME_ORIGIN + path`, `frame.setAttribute('sandbox','allow-scripts allow-forms')`
    - `GAME_ORIGIN`이 null이 아님
    - `path`가 `/play/<id>/`로 시작
    - `<id>`가 drawer-sort·shape-clippers·edu-road·colorful-lab 중 하나
  - 그 밖(업로드 게임, `/games/…`, `GAME_ORIGIN` null)은 지금과 같다(앱 출처, sandbox 속성 없음).
  - `GAME_ORIGIN`은 `new URL`로 다시 확인한다. `https:`(로컬 `http://127.0.0.1`·`localhost`만 예외)이고 경로·쿼리가 없어야 한다. 틀리면 앱 출처를 쓴다.
- 게임 사이트 도우미 `cloud/game-origin/thinkgrow-game-exit.js`
  - 학생 배움터 링크를 누를 때 `window.parent !== window`이면 `preventDefault()` 하고 `parent.postMessage({sdk:'thinkgrow',v:1,id:'exit-link',type:'exit',payload:{reason:'quit'}},'*')`를 보낸다.
  - 최상위 창으로 직접 열렸으면 지금처럼 링크로 이동한다.
  - 관제실 링크(`return=console`)는 지금과 같다.
- 게임 사이트 iframe은 다른 출처라 셸이 `load` 때 위치를 못 읽는다(지금 코드는 try/catch로 넘어감). 이것으로 충분하다.

### 5. 서버 (`cloud/game_service.py`, `cloud/game_routes.py`)
- **manifest SDK 필드**: `_manifest_runtime_fields`에 두 필드를 더한다.
  - `sdk_major`: manifest `sdk`가 `"1"`~`"999"` 정수 문자열 또는 정수이면 int, 아니면 None
  - `sdk_permissions`: `permissions`가 목록이면 `result`, `progress`, `save`만 중복 없이, 아니면 `[]`
  - 버전 문서(`_new_version_doc`)와 직접 설치 문서(`install_module` 정적 경로)에 같은 두 필드를 남긴다. 기존 문서에 필드가 없으면 None/[]로 본다.
  - `_share_permissions`는 목록이 와도 지금처럼 동작해야 한다(테스트로 확인).
- **SDK 정보 읽기** `_sdk_info(game_id)`
  - 포인터 설치이면 `_resolve_pointer`로 정한 버전 문서의 필드를 쓴다(캐시 경유). 아니면 설치 문서의 필드를 쓴다.
  - 내장 게임은 `{sdk_major:None, sdk_permissions:[]}`
- **`GET /api/games/{id}/play-session?class_id=`** (학생만, 교사는 403 `STUDENT_ONLY`)
  - 확인: 학급 접근, 방 `status=='running'`(아니면 400 `ROOM_STOPPED`), 참가자 `run_id == 방 run_id`(아니면 403 `ROOM_NOT_JOINED`), 회수 확인(`get_room_status`와 같은 규칙, 403 `GAME_REVOKED`)
  - 응답: `{run_id, alias, game_version, sdk_major, permissions}`
  - `alias`: `"플레이어-" + sha256(run_id + ":" + student_id)` 앞 4자리(16진수). 이름은 넣지 않는다.
- **`POST /api/games/{id}/sdk-progress`** `{class_id, run_id, value, stage?}`
  - 위 확인과 함께 `run_id`가 방 run_id와 같아야 한다(아니면 409 `RUN_CHANGED`).
  - `progress` 권한이 없으면 403 `PERMISSION_DENIED`.
  - `value`: 0~1 숫자(bool 제외). `stage`: 64자 이하 문자열. 그 밖은 400 `INVALID_PAYLOAD`.
  - `participants.{sid}.sdk_progress = {value, stage, run_id, at}`. 마지막 `at`에서 0.9초 안이면 쓰지 않고 `{saved:false, throttled:true}`를 낸다.
- **`POST /api/games/{id}/sdk-result`** `{class_id, run_id, score, max_score, correct?, total?, duration_ms}`
  - 확인은 progress와 같다. `result` 권한이 필요하다.
  - 값 검사: 스키마 범위와 같다(score 0~1e6, max_score >0~1e6, duration_ms 정수 0~86400000, correct·total 정수 0~10000). 그리고 `score <= max_score`, `correct <= total`(둘 다 있을 때). bool 거부.
  - 트랜잭션으로 저장한다.
    - `participants.{sid}.sdk_result.run_id`가 현재 run이면 409 `ALREADY_SUBMITTED`
    - 아니면 `sdk_result = {score, max_score, correct, total, duration_ms, run_id, game_version, at}`를 쓴다.
- **`GET /api/games/{id}/sdk-results?class_id=`** (그 학급 교사만)
  - 현재 run 참가자마다 `{name, progress, stage, score, max_score, correct, total, status:'finished'|'playing'}`를 낸다.
  - 함께 `score_source:'student_device_report'`, `official_grade:false`를 낸다.
- `get_status`의 게임 항목에 `sdk_major`를 더한다(내장은 None).
- 라우트를 더한다(`game_routes.py` 49·62행의 허용 집합과 분기).
  - GET: `play-session`, `sdk-results`
  - POST: `sdk-progress`, `sdk-result`
- 새 Firestore 컬렉션은 없다(방 문서만 쓴다). `firestore.rules`는 그대로 둔다.

### 6. 교사 화면 (`cloud/site/cloud-games.js`)
- `game.sdk_major`가 있는 게임의 방 메뉴에 "게임 결과 새로 보기"를 더한다. 미니게임 점수 패널과 같은 모양이다.
  - `sdk-results`를 불러 학생마다 한 줄씩 보여 준다: "이름 · 점수/만점 · 맞힌 수/문항 수 · 완료|진행 중(진행도 %)"
  - 맨 위 안내: "학생 기기에서 보고한 게임 결과입니다. 공식 평가 성적이 아닙니다."
- `textContent`만 쓴다. `innerHTML`을 새로 쓰지 않는다.

## 테스트
- `tests/test_game_sdk_schema_sync.py`
  - `--check` 통과.
  - SOURCE.json 해시가 맞는지.
  - `../thinkgrow-games`가 있으면 파일 내용이 같은지(없으면 그 테스트만 skip).
  - `schema-v1.mjs`가 JSON과 같은지.
- `tests/test_game_shell_core.mjs` (`node --test`). 아래 각각이 정확한 코드로 거부되는지 본다.
  - 정상 흐름: ready → progress → result
  - 형식이 틀린 envelope, 모르는 type, 지원하지 않는 v
  - ready 전 요청, 선언하지 않은 권한
  - 진행 보고 간격 900ms 미만, 결과 2회, score>maxScore, correct>total
  - save/load → `NOT_AVAILABLE`
  - 64KB 초과는 무시
  - exit는 답 없음
- Python
  - 가짜 Firestore 단위 테스트, 그리고 에뮬레이터가 있을 때 통합 테스트. `tests/test_game_sdk_bridge.py` 새 파일.
  - play-session
    - 교사 거부
    - 닫힌 방, 참가하지 않은 학생, 이전 run 학생 거부
    - alias에 이름이 없고 run마다 고정
    - 포인터 설치이면 고정된 버전의 sdk 필드가 나온다
  - sdk-result
    - 정상 저장, 2회 거부, score>max 거부, bool 거부
    - 권한 없음 거부, run_id 불일치 거부, 회수된 버전 거부
  - sdk-progress: 범위 밖 값 거부, 0.9초 안 반복은 throttled
  - sdk-results: 교사만, 현재 run만
  - manifest: SDK 예제 manifest가 `inspect_package`를 통과하고, `sdk_major==1`, `sdk_permissions==["result","progress","save"]`가 버전 문서에 남는다. 테스트 zip은 테스트 안에서 만들고, 게임 저장소 파일에 기대지 않는다.
- 브라우저 `tests/run_game_sandbox_browser.js`(S0/S1 실행기, 앱 출처와 게임 출처를 서로 다른 로컬 포트로 띄움)에 더한다.
  - 앱 출처에 빌드된 셸 파일을 둔다(`game-play.html`·`game-play.js`·`game-shell-core.mjs`·`game-sdk/*`). `game-origin-config.mjs`는 게임 포트를 가리키게 둔다.
  - API는 가짜로 둔다(`play-session`, `room-status` running, `sdk-progress`, `sdk-result` 기록).
  - 게임 출처에는 SDK 시험 게임을 둔다. `tests/fixtures/sdk-game/`에 새로 만들고, SDK 파일은 게임 저장소 `sdk/thinkgrow-game-sdk.js`를 복사해 넣는다. 인라인 스크립트는 쓰지 않는다.
  - 확인할 것:
    - ready→progress→result 뒤 `sdk-result` 요청 본문이 맞다.
    - 결과를 2번째로 보내면 거부 답이 온다.
    - 다른 창(같은 페이지에 따로 만든 iframe)이 보낸 메시지는 무시된다.
    - 게임 출처 drawer-sort가 sandbox iframe에서 뜬다.
    - 그 "← 학생 배움터" 링크를 누르면 셸 최상위 창이 `/학생용_프로그램/essay.html`로 간다.
    - `room-status`가 닫힘을 내면 게임이 `end` 메시지를 받은 뒤 iframe이 사라진다.
- `tests/run_firebase_preview.js`
  - `GAME_ORIGIN`이 null(자리표시자)일 때 학생 실행이 지금과 같은지 확인한다(기존 확인이 그대로 통과).
  - 교사 방 메뉴에 SDK 게임의 "게임 결과 새로 보기"가 뜨는지 하나 더한다(가짜 백엔드).
- S0 정책 테스트(`tests/test_game_sandbox_policy.py`): 에뮬레이터 없이 실행하면 18개가 건너뛰어진다(에뮬레이터 전용 묶음). 이 묶음까지 에뮬레이터로 돌려 통과시킨다.
  - 실행 셸(`game-play.html`)이 게임 사이트를 sandbox로 띄운다는 정적 확인이 S0에 없으면 하나 더한다. 대상은 `GAME_ORIGIN`이 있을 때의 sandbox 속성과 `event.source` 확인이다.

## 완료 조건
- 위 새 테스트가 통과한다.
- 다음 기존 검사도 통과한다.
  - `test_game_sandbox_policy.py`, `test_game_products.py`, `test_game_room_stop.py`(에뮬레이터 포함)
  - R07(`node --test tests/test_game_security.js …`), F05, `tests/run_firebase_preview.js`, `tests/run_game_sandbox_browser.js`
  - `python scripts/game_origin.py --check`, `python scripts/sync_game_sdk.py --check`
- 새 `cloud/*.py` 모듈을 만들었다면 `scripts/firebase_deploy.py`의 `SOURCE_FILES`와 `.dockerignore`(`!cloud/<파일>`)에 더한다. 가능하면 새 모듈 없이 `game_service.py`에 넣는다.

## 작업 규칙
- 작업 폴더, 브랜치: Opus가 만들어 알려 준다. main(S13 병합 뒤)에서 갈라진다.
- 커밋 두 개로 나눈다.
  1. R: 1·2·3(4번 제외)·5·6번과 그 테스트
  2. S2: 4번과 브라우저 테스트
- 테스트 실행
  - `PYTHONUTF8=1 python -B -m unittest discover -s tests -p <파일>.py`
  - 에뮬레이터: `npx --no-install firebase emulators:exec --config cloud/firebase.json --project demo-think-grow --only auth,firestore,storage --non-interactive "<명령>"`
    - 포트 8085·9099·9199·9150이 이미 쓰이고 있으면 기다렸다가 다시 시도한다. 다른 작업과 동시에 돌리지 않는다.
- 커밋 작성자·커미터: `oswprogram10-tech` / `252700324+oswprogram10-tech@users.noreply.github.com`
  - 전역 git 설정이 gmail이므로 `GIT_AUTHOR_*`·`GIT_COMMITTER_*` 환경변수를 함께 준다.
- 푸시·병합·브랜치 전환은 하지 않는다.
