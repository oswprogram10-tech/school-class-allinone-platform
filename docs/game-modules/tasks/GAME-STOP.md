# GAME-STOP — 관제실 '방 닫기'를 이미 게임 중인 학생에게도 반영

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 2장 S2(실행 셸)의 **첫 조각**. 이번 카드는 셸에 "방 상태 확인과 종료 화면"만 넣는다. 게임 출처 분리, iframe sandbox 속성, SDK 메시지, 실행 토큰은 S1·S2·R 단계에서 한다.

## 지금 상태 (확인함)
교사가 관제실에서 '방 닫기'(`POST /api/games/{id}/stop`)나 '학급 연결 해제'(`release`)를 누르면, `gameRooms/{game_id}__{class_id}.status`가 `"stopped"`가 된다. 이때 바로 막히는 것은 다음 세 가지다.
- 새 입장(`join`)
- 공통 문항 퀴즈 답 제출
- 미니게임 점수 제출

서버형 게임(`runtime_type == "server"`)은 게이트웨이가 5초마다 `authorize_gateway`를 다시 불러 방 상태와 `run_id`를 확인하므로 이미 끊긴다. **건드리지 않는다.**

아래 다섯 곳은 아직 막히지 않는다.
1. `GameService.sync_room`이 학생 요청에서 방 상태를 확인하지 않는다.
2. `EngineBridge.authorize`(`cloud/engine_bridge.py`)는 세션 만료(8시간)만 본다. `games_runtime.js`가 5초마다 다시 불러도, 방이 닫혔거나 다시 열린 경우(새 `run_id`)에도 계속 통과한다.
3. `serve_module_content`는 학생 입장권(2시간)으로 파일을 요청할 때 방 상태를 보지 않는다.
4. 학생 화면이 방 상태를 확인하지 않는다. `game-entry.js`가 정적 게임 주소로 페이지 전체를 이동시켜서, 그 뒤로는 앱 코드가 없다.
5. 퀴즈 학생 화면(`cloud-game-content-student.js`)도 다음 제출 때에야 오류를 본다.

## 범위 밖
- 학생 한 명 내보내기: 사용자가 이번에는 빼기로 함.
- 서버형 게임 경로.
- `학생용_프로그램/`(로컬 서버판), `서버/`.
- `cloud/firebase.json` 헤더.
- 관제실 교사 화면.

## 구현 결정

### 1. 방 상태 API: `GET /api/games/{id}/room-status?class_id=`
- `cloud/game_routes.py`의 GET 동작 목록(`state`·`data`·`status`가 있는 줄)에 `room-status`를 추가한다. 로그인이 없으면 401로, 기존 GET 라우트와 같다.
- `GameService.get_room_status(actor, game_id, class_id)`:
  - 학급 확인은 `_verify_class_access(actor, class_id, action="read")`로 한다.
  - 방 문서가 없으면 404 `ROOM_NOT_FOUND`.
  - 내장 게임이 아니고 공유 복사본이 검토자에 의해 게시 중단되었으면(`_moderation_block`) 403 `GAME_REVOKED`.
  - 학생: `participants[학생id]`가 없거나, 그 참여자의 `run_id`가 방의 `run_id`와 다르면 403 `ROOM_NOT_JOINED`. 다시 열기로 참여 코드가 새로 발급된 경우가 여기에 해당한다. 참여자 `run_id` 비교 방식은 `join_room`이 쓰는 그대로 따른다.
  - 응답은 `{"status": <방 status>}`만 준다. 다른 학생 이름이나 참여자 목록, 방 코드는 넣지 않는다. 기존 `state` 응답은 참여자 목록 전체를 주므로 셸에서는 쓰지 않는다.
- 읽기 비용: 방 문서 1회. 공유 복사본이면 모듈 1회와 공유 문서 1회가 더 든다.

### 2. 서버 확인 추가
- **방 상태 짧은 캐시**: `game_service.py`에 모듈 수준 도우미 `_room_live(db, game_id, class_id, run_id=None)`를 둔다. 반환값은 `(running: bool, room_run_id)`.
  - 프로세스 안 캐시를 쓴다. 키는 방 문서 id, TTL은 5초, `threading.Lock`으로 보호, 최대 512개.
  - 테스트용 `_clear_room_cache()`를 둔다.
  - 근거: 실서비스는 인스턴스 1개이고, 학생 30명이 5초마다 확인해도 방당 읽기가 5초에 1회로 줄어든다. 종료가 반영되기까지 최대 약 10초 늦을 수 있다.
  - `stop_game`·`release_game`·`start_game`은 쓰기 직후 해당 방의 캐시를 지운다. 같은 인스턴스에서는 바로 반영된다.
- `sync_room`: 학생이고 방 `status != "running"`이면 400 `ROOM_STOPPED`, 메시지는 "게임이 종료되었습니다."(`_open_room`과 같음). 이 확인은 캐시 없이 이미 읽은 문서로 한다. 교사 sync는 그대로 둔다.
- `EngineBridge.authorize`: 세션 행의 `role == "student"`이면 `_room_live`로 확인한다. 방이 running이 아니거나 행의 `run_id`가 방의 `run_id`와 다르면 403 `ROOM_STOPPED`, 메시지는 "선생님이 게임을 종료했습니다.". 교사 세션은 그대로 둔다. `lease`와 renew는 `authorize`를 거치므로 같은 규칙이 따라간다. 이 영향을 확인해서 보고한다. 엔진 런타임이 학생 세션으로 lease를 잡는 경우, 방이 닫히면 런타임도 멈추는 것이 의도된 동작이다.
- `serve_module_content`: 입장권 `role == "student"`이면 `_room_live`로 확인한다. running이 아니면 403 `ROOM_STOPPED`.
  - `issue_content_grant`는 학생 입장권 문서에 방의 `run_id`를 함께 저장한다.
  - 파일을 요청할 때 입장권에 `run_id`가 있으면 방의 `run_id`와 같아야 한다.
  - 교사 입장권은 그대로 둔다.
- 오류 형식은 기존 `IdentityError` 처리 그대로 쓴다.

### 3. 학생 실행 셸 페이지(새로 만듦): `cloud/site/game-play.html` + `cloud/site/game-play.js`
- **들어오는 길**: `game-entry.js`의 `launch()`에서 아래 두 경우만 바꾼다.
  - 업로드 정적 게임(입장권 경로)
  - 그 밖의 정적 게임(`/games/…`, `/play/…`의 마지막 `location.replace`)

  두 경우 모두 직접 이동하지 않고 `sessionStorage['thinkgrow.playTarget'] = JSON.stringify({game_id, class_id, path, title})`를 저장한 뒤 `location.replace('/game-play.html')`로 이동한다. 서버형 게임 티켓 방식과 같다. 이렇게 하면 입장권 토큰이 주소창에 남지 않는다.
  - `sessionStorage`를 쓸 수 없으면 지금처럼 직접 이동한다. 게임은 할 수 있고, 서버 쪽 확인(2절)은 여전히 적용된다.
  - 퀴즈(`content_mode`), 엔진, 서버형 게임 경로는 바꾸지 않는다.
- **셸 시작**:
  - `playTarget`을 읽고 바로 지우지 **않는다**. 새로고침해도 다시 열려야 하므로, 종료될 때 지운다.
  - `history.replaceState`로 주소를 `/game-play.html`로 유지한다.
  - `path` 검사: 같은 출처의 pathname이고, `?`·`#`·`..`이 없어야 한다. 시작은 `/games/`, `/play/`, `/api/games/{game_id}/content/g/` 중 하나여야 한다. `game_id`·`class_id`는 `game-entry.js`와 같은 정규식으로 검사한다. 틀리면 iframe을 만들지 않고 "안전한 게임 주소가 아닙니다"를 보여 준다.
  - `fraction_blitz`·`word_match`는 지금처럼 `?class_id=`를 셸이 붙여 iframe 주소를 만든다.
- **화면**:
  - 페이지를 꽉 채우는 `<iframe>` 하나를 둔다. `100dvh`로 하고, 지원하지 않는 브라우저는 `100vh`로 대체한다. 여백과 테두리는 없다.
  - 속성은 `title`=게임 제목, `allow="fullscreen; autoplay"`이다. **`sandbox` 속성은 아직 넣지 않는다.** `/games/**` 미니게임이 같은 출처 쿠키로 점수 API를 쓰기 때문이다. sandbox는 S1에서 한다.
  - 종료 안내는 숨겨 둔 `<section role="alert">`이다.
- **방 상태 확인**:
  - `setTimeout`을 이어 걸어 10초마다 `GET /api/games/{id}/room-status?class_id=`를 부른다(`cache:'no-store'`).
  - 화면이 숨겨지면(`visibilitychange` hidden) 확인을 멈춘다. 다시 보이면 즉시 1회 확인한 뒤 다시 10초 주기로 돌린다.
  - **종료 신호**(아래만): 응답이 200이고 `status !== "running"`인 경우, 그리고 404 `ROOM_NOT_FOUND`, 403 `ROOM_NOT_JOINED`, 403 `GAME_REVOKED`, 400·403 `ROOM_STOPPED`.
  - 그 밖의 결과는 게임을 계속 두고 다음 주기에 다시 확인한다. 네트워크 오류, 5xx, 401, 429가 여기에 해당한다. 와이파이가 잠깐 끊겼다고 수업 중인 게임을 끄지 않기 위해서다.
- **종료 처리**:
  - `iframe.remove()`로 게임 실행을 끝내고 `playTarget`을 지운다.
  - 안내 문구는 "선생님이 게임을 종료했습니다."이다. `GAME_REVOKED`일 때는 "검토 결과 이 게임의 사용이 중단되었습니다."를 보여 준다.
  - 버튼은 '학생 배움터로 돌아가기'(`/학생용_프로그램/essay.html`) 하나다.
  - 확인 타이머를 멈추고 다시 시작하지 않는다.
- **스타일**: 학생 화면 기존 CSS(`/학생용_프로그램/essay.css`)를 불러오고, 셸 전용 스타일은 작게 인라인 `<style>`이나 같은 js에 둔다. 모바일 세로·가로와 태블릿에서 iframe이 화면을 넘치지 않아야 한다.
- 새 html이 Hosting 배포 대상에 들어가는지 확인한다. 페이지 목록이나 계약 테스트가 있으면 함께 추가한다(`firebase prepare` 단계와 `cloud UI contracts` 테스트를 경로를 좁혀 찾을 것).
- 내장 정적 게임(`게임_서버/games/*`, `서버/installed_modules/*` 빌드물)이 iframe 안에서 동작을 막는 코드가 있는지 확인한다. `top.location`, `window.top`, `parent` 이동, `frame-ancestors`/X-Frame-Options 같은 것들이다. 찾은 것과 처리한 것을 보고한다. 게임 파일 자체는 고치지 않는다. 막히는 게임이 있으면 그 게임은 셸 대상에서 빼고(직접 이동 유지) 보고한다.

### 4. 퀴즈 학생 화면
- `cloud-game-content-student.js`에 같은 10초 확인을 넣는다. 숨김 처리도 같다.
- 종료 신호는 3절과 같다. 단, 200에서는 `status === "stopped"`일 때만 종료로 본다. `"completed"`는 공동 목표 달성이고 완료 화면이 이미 있으므로 종료로 보지 않는다.
- 종료 처리:
  - `#game`을 숨기고 제출 버튼을 비활성화한다.
  - `#notice`에 "선생님이 게임을 종료했습니다. 이미 제출한 답은 저장되어 있습니다."를 보여 준다.
  - 학생 배움터로 돌아가는 링크는 이미 있으니 그대로 둔다.

## 테스트
- **새 에뮬레이터 테스트** `tests/test_game_room_stop.py`(`@skipUnless` 에뮬레이터). 기존 `tests/game_emulator_fixture.py` 도우미를 다시 쓰고, 각 테스트 전에 `_clear_room_cache()`를 부른다. 확인할 것:
  - `room-status`
    - 방이 열려 있을 때 참여한 학생은 200 running을 받고, 응답에 다른 학생 이름이나 방 코드가 없다.
    - 참여하지 않은 같은 학급 학생은 403 `ROOM_NOT_JOINED`.
    - 다른 학급 학생은 403.
    - 닫은 뒤 학생은 200 stopped.
    - 다시 열면(새 `run_id`) 이전 참여 학생은 403 `ROOM_NOT_JOINED`.
  - `sync`: 닫은 뒤 학생은 400 `ROOM_STOPPED`, 교사 sync는 200.
  - 엔진 `authorize`: 닫은 뒤 학생 세션은 403 `ROOM_STOPPED`, 교사 세션은 통과. 방을 다시 열었을 때 이전 학생 세션은 거절된다. 세션을 만드는 방법은 `tests/test_firebase_completion.py`나 `tests/test_review_game_regressions.py`의 `EngineBridge` 사용 방식을 따른다. 에뮬레이터에서 어렵다면 Mock 기반 단위 테스트로 하고 그 이유를 보고한다.
  - 업로드 게임 입장권: 닫은 뒤 학생 입장권으로 파일을 요청하면 403 `ROOM_STOPPED`, 교사 입장권은 200. 다시 열었을 때 이전 학생 입장권은 403.
  - 캐시: 같은 방을 연속으로 확인하면 Firestore 읽기가 1회다(가짜 db나 호출 횟수로 확인). `stop_game` 직후 캐시가 지워진다.
- **Node 계약 테스트** `tests/test_game_execution_handoff.js`에 추가:
  - `game-entry.js`가 정적·업로드 게임에서 `thinkgrow.playTarget`을 저장하고 `/game-play.html`로 간다. 입장권 경로가 URL 쿼리나 해시에 들어가지 않는다.
  - `game-play.js`가 경로 접두어 검사를 하고, `room-status`를 확인하고, 종료 신호에서 `iframe.remove()`를 한다.
- **셸 동작 테스트(헤드리스 Chrome)**. 가능하면 `tests/run_game_sandbox_browser.js`의 CDP 방식을 본떠서 `tests/run_game_play_shell_browser.js`를 만든다. 합성 로컬 서버로 다음 순서를 확인한다.
  1. running이면 iframe이 유지된다.
  2. 네트워크 오류(500)면 iframe이 유지된다.
  3. stopped면 iframe이 제거되고 안내가 보인다.

  출력은 `PLAY SHELL BROWSER OK`.
- **기존 테스트 통과**(에뮬레이터 켬): `test_game_sandbox_policy.py`, `test_firebase_game_sharing.py`, `test_game_content.py`, `test_firebase_minigame_sdk.js`, `test_game_execution_handoff.js`, `test_firebase_completion.py`, `test_review_game_regressions.py`, `test_game_visibility_integration.py`, 그리고 `node tests/run_game_sandbox_browser.js`. **기존 테스트의 기대값은 바꾸지 않는다.** 바꿔야 한다면 이유를 보고한다.

## 환경 주의
- 이 PC에서는 `python -m unittest tests.xxx`가 다른 `tests` 패키지 때문에 실패한다. `python -B -m unittest discover -s tests -p <파일>.py -v`로 돌린다.
- 에뮬레이터 환경변수: `THINKGROW_ENV=emulator GCLOUD_PROJECT=demo-think-grow FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 FIREBASE_STORAGE_EMULATOR_HOST=127.0.0.1:9199 STORAGE_EMULATOR_HOST=http://127.0.0.1:9199 PYTHONUTF8=1`

## 완료 조건
아래를 보고한다.
- 위 검사 결과
- iframe 동작 확인 결과(게임별)
- `lease` 영향
- 캐시 근거
- 남은 제한

커밋은 이 브랜치에 새 커밋으로 한다. 작성자는 저장소 설정 그대로 두면 검수자가 정리한다. 메시지 끝에 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`를 붙인다.
