# GAME-S2 — 게임 자료 나눔: 관문 연결

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 9장. 앞 카드: `docs/game-modules/tasks/GAME-S1.md`(앱 API와 저장, `cloud/game_content_shares.py`), `GAME-V1.md`(실명 권한을 운영자 게임에만 준 방식), `GAME-V5.md`(자료 묶음이 없는 게임의 출력을 바이트까지 지킨 방식).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV12`
- 브랜치: `task/GAME-S2-opus` (`task/GSPLIT-plan` e7e20299에서 가름. V1~V5, V4a·V4b, S1이 들어 있다)

## 목표
서버형 게임 화면(샌드박스 iframe)이 게임 자료 나눔을 쓸 수 있게 한다. 게임 화면은 앱 API를 직접 부를 수 없으므로, **관문이 그 세션의 교사 신원으로 앱의 나눔 서비스를 대신 부른다.** 요청은 게임 서버로 가지 않는다.

나눔을 쓰지 않는 게임과, 서버형 게임 스위치가 꺼진 지금 실서버의 동작은 달라지지 않아야 한다.

## 고칠 파일
- `cloud/server_game_package.py`(manifest `permissions.content_sharing`), `cloud/server_game_service.py`(승인 기록, 설치 문서, `authorize`·입장권 교환 응답, 새 내부 동작), `cloud/game_service.py`(방 `runtime_snapshot` 키에 `content_sharing` — 그 한 줄만)
- `cloud/server_game_gateway.js`(관문이 직접 답하는 경로, 주입 스크립트), 필요하면 새 파일 `cloud/server_game_library.js`(`.dockerignore` 허용 목록과 `scripts/firebase_deploy.py`의 `SOURCE_FILES`에 더한다)
- `cloud/api_server.py`(내부 경로 `/internal/server-games/library`)
- 시험: `tests/test_server_game_gateway.js`, `tests/test_server_game_pipeline.py`, `tests/test_game_content_shares.py`(필요하면), 새 브라우저 시험 `tests/run_server_game_library_browser.js`

## 구현 결정

### 1. manifest 권한 `permissions.content_sharing`
- 배열. 항목은 자료 종류 문자열(`[a-z][a-z0-9_]{1,30}`)이고 4개까지, 중복 없음. 없거나 빈 배열이면 "쓰지 않음"이고 정규화 결과에 이 키를 넣지 않는다(옛 manifest의 정규화 결과와 해시가 바뀌지 않게. V1의 `identity`와 같은 방식).
- **운영자가 낸 게임만 승인된다.** `permissions.identity: "display_name"`과 같은 판정(`_is_platform_operator`)을 쓴다. 운영자가 아닌 제출자가 신청하면 승인 단계에서 409와 분명한 한국어 메시지로 거부한다.
- 승인 기록(`approval.permissions`)에 `content_sharing`을 남긴다. 설치 문서와 방 `runtime_snapshot`에는 승인 기록의 값을 넣는다. S1의 `_sharing_kinds`가 읽는 것이 이 설치 문서의 `content_sharing`이다.
- 실행할 때(입장권 교환과 `authorize`)는 방 snapshot의 값과 **지금의 승인 기록**이 둘 다 그 종류를 허용할 때만 응답에 `content_sharing: [종류…]`를 넣는다(V1의 실명과 같은 이중 확인). 교사 세션일 때만 넣고, 학생 세션에는 항상 빈 배열이다.

### 2. 관문이 직접 답하는 경로
- 게임 쪽 경로 `/__thinkgrow_library`(정확히 이 경로, POST만)는 게임 서버로 보내지 않고 관문이 답한다. V1이 막은 `/__thinkgrow/`(슬래시가 붙은 접두)와는 다른 경로다. 둘이 섞이지 않게 한다: `/__thinkgrow/…`는 지금처럼 404, `/__thinkgrow_library`는 관문이 처리, `/__thinkgrow_gateway.js`는 주입 스크립트.
- 순서: 지금의 모든 요청과 같이 `authorize`(권한 캐시 포함)를 먼저 거친다. 그 결과의 `content_sharing`이 비어 있으면 404(게임이 이 기능이 있는지 알아낼 수 없게 다른 없는 경로와 같은 응답). 비어 있지 않으면 본문(JSON, 1.5MB까지)을 읽어 앱의 내부 경로로 넘긴다.
- 요청 본문: `{"op": "list"|"get"|"publish"|"withdraw"|"mine"|"report", "args": {…}}`. `op`가 이 여섯 가지가 아니면 400.
- 관문은 `Origin`이 `null`(샌드박스 iframe)이거나 관문 자신의 출처일 때만 받는다(기존 `checkOrigin`). 응답 헤더는 게임 응답과 같은 CORS·`no-store`를 붙인다.
- WebSocket 승격으로는 이 경로를 받지 않는다(404).

### 3. 앱 내부 경로 `/internal/server-games/library`
- 기존 내부 경로와 같은 인증(`EngineBridge.require_internal`)과 점검 중 처리. 본문 한도는 2MB.
- 관문이 넘기는 것: `{session_id, session, op, args}`. 앱은 **세션을 다시 확인**해서(지금의 `authorize_gateway`가 하는 검사: 세션, 방이 열려 있음, 승인 유효) 교사 신원과 게임 id를 얻는다. 관문이 준 신원이나 게임 id를 믿지 않는다.
- 학생 세션이면 403. 스위치가 꺼져 있으면 `authorize`와 같은 방식으로 거부.
- 게임 id는 세션의 게임(설치의 `source_module_id`)으로 **고정**한다. `args`에 든 `game_id`는 무시하고 덮어쓴다. 한 게임이 다른 게임의 자료를 읽거나 올릴 수 없다.
- `kind`: `publish`는 `args.kind`가 실행 응답의 `content_sharing`(위 1의 이중 확인을 거친 값)에 있어야 한다. `list`의 `kind`도 그 안의 값만(없으면 그 게임이 허용받은 종류 전체에서 찾는다. 허용받지 않은 종류의 자료는 목록·상세에 나오지 않는다).
- 그다음 S1의 서비스(`services.game_content_shares()`)를 부른다: `list(actor, {...})`, `get(actor, id, purpose)`, `publish(actor, {...})`, `withdraw(actor, {id})`, `mine(actor, {game_id})`, `report(actor, id, {reason})`. `actor`는 그 교사의 세션에서 만든 것이고, 나눔에 보일 올린 사람 이름(`author_name`)은 교사의 표시 이름이다(S1이 `actor["name"]`을 읽는다. 세션에서 이름을 얻는 방법은 V1의 `_real_name`과 같게).
- `get`으로 받은 자료가 이 게임의 것이 아니면(다른 `game_id`) 404로 답한다(S1의 `get`은 id만 받으므로 여기서 한 번 더 확인한다).
- S1의 오류는 상태 코드와 `code`·한국어 메시지를 그대로 게임 화면에 전한다. 내부 값(객체 경로, uid)은 S1이 이미 응답에서 뺀다. 여기서 더하지 않는다.
- 요청 수 한도: 세션 하나가 1분에 60번까지(넘으면 429). S1의 하루 한도와는 따로다.

### 4. 주입 스크립트 `ThinkgrowGame.library`
- 실행 응답의 `content_sharing`이 비어 있으면 주입 스크립트는 지금과 **바이트까지 같다**(V5가 자료 묶음에 한 것과 같은 방식으로 시험에 고정한다).
- 비어 있지 않으면 `window.ThinkgrowGame.library`(얼린 객체)를 더한다.
  - `kinds`: 허용된 종류 배열.
  - `list({kind?, q?, subject?, grade_band?, cursor?})`, `get(id, {purpose?})`, `publish({kind, title, description?, subject?, grade_band?, tags?, data, rights_confirmed, privacy_reviewed})`, `withdraw(id)`, `mine()`, `report(id, reason)` — 모두 `Promise`. 성공하면 S1의 응답 객체, 실패하면 `Error`이고 `error.code`(S1의 오류 코드 또는 `network`·`timeout`)와 `error.status`, `error.message`(한국어 메시지)를 준다.
  - 구현은 `fetch(<관문 접두사>/__thinkgrow_library, {method: 'POST', …})`다. 30초 제한 시간.
- 학생 세션의 주입 스크립트에는 `library`가 없다.

### 5. 실행 화면
- 실행 화면(부모 문서)은 바꾸지 않는다. 이 기능은 iframe 안의 `fetch`만 쓴다(게임 CSP의 `connect-src`가 이미 관문 출처를 허용한다).

## 시험
1. manifest: 형식이 틀린 `content_sharing`(문자열, 대문자, 5개, 중복) 거부. 없으면 정규화 결과·해시가 전과 같다. 운영자가 아닌 제출자의 신청은 승인 거부, `owner_id`가 없을 때도 거부, 운영자는 승인되고 승인 기록·설치 문서·방 snapshot에 남는다.
2. 실행 응답: 교사 세션에만 `content_sharing`이 있고 학생 세션은 빈 배열. 승인 기록에서 그 종류를 빼면 응답에서도 빠진다.
3. 관문: `content_sharing`이 없는 게임에서 `/__thinkgrow_library`는 404이고 앱 내부 경로가 불리지 않는다. 있는 게임에서 여섯 동작이 앱 내부 경로로 간다. `/__thinkgrow/state` 등 V1의 차단은 그대로 404. 모르는 `op` 400, 1.5MB 초과 413, GET 405 또는 404, WebSocket 승격 404, 틀린 `Origin` 403.
4. 내부 경로: 관문이 `args.game_id`를 다른 게임으로 넣어 보내도 세션의 게임으로 고정된다. 학생 세션 403. 허용받지 않은 종류로 `publish` 403. 다른 게임의 자료 id로 `get` 404. 세션이 만료·방이 닫힘이면 `authorize`와 같은 거부. 1분 60번 초과 429.
5. 끝에서 끝까지(가짜 저장소로): 교사 A가 게임 안에서 올린다 → 같은 게임을 설치한 교사 B가 목록에서 보고 `get(…, {purpose: 'import'})`로 본문을 받는다 → A가 철회하면 B의 목록에서 사라진다 → B가 신고할 수 있다. 설치하지 않은 교사 C의 세션은 그 게임 세션 자체가 없으므로 닿을 길이 없다(마켓 검색으로 공개 정보만 본다. S1 시험).
6. 주입 스크립트: 나눔이 없는 게임은 바이트까지 전과 같다. 학생 세션에는 `library`가 없다.
7. 브라우저 시험(`tests/run_server_game_library_browser.js`, Chromium, 로컬 가짜 게임 서버): 샌드박스 iframe 안에서 `ThinkgrowGame.library.publish`·`list`·`get`이 실제로 동작하고(CORS·`Origin: null` 포함), 실패가 `error.code`로 온다. 학생 실행 화면에서는 `ThinkgrowGame.library`가 `undefined`다.
8. 기존 서버형 게임 시험, V1~V5·V4b·S1 시험이 그대로 통과한다.

실행 방법
- `node --test tests/test_server_game_gateway.js`(`NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\교사용_프로그램\pico\node_modules;D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`), `python -B -m unittest discover -s tests -p "test_server_game_*.py"`, `-p "test_game_content_shares.py"`, `-p "test_marketplace.py"`, `node tests/run_server_game_ui_browser.js`, `node tests/run_server_game_assets_browser.js`, 새 브라우저 시험(`TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`), `tests/test_game_sandbox_policy.py`.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다(되돌릴 수 있으면 `git checkout -- .mece/runs`).
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `run_server_game_lifecycle_browser.js`, `run_server_game_browser.js`·`test_cloud_games_runtime.js`(`ws`를 고정 경로로 읽음), `test_firebase_build_source`·`test_prepare_online_release`(EduWorld 자료 폴더 없음), `test_game_execution_status`(`dist/` 없음), pdf.mjs 크기(CRLF), TLS 5초 제한, Linux 전용 시험, Docker smoke, 에뮬레이터가 필요한 시험(건너뜀).

## 건드리지 말 것
- S1의 서비스 동작(`cloud/game_content_shares.py`. 꼭 필요한 작은 보완은 하고 보고한다), 마켓(`cloud/marketplace.py`), 화면(`cloud/site/**`).
- V1의 iframe 권한 표와 `/__thinkgrow/` 차단, V2의 권한 캐시, V3의 상태 보관, V5의 자료 묶음.
- 엔진 경로, LAN 사본, `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경(127.0.0.1만). 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-S2-opus`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음.
