# GAME-V3 — 상태 보관 계약

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-3절, 3-6절, 5장 GAME-V3. 본보기: `cloud/engine_bridge.py`의 `lease`·`checkpoint`(지금 엔진 경로의 저장 방식).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V3-opus` (`task/GSPLIT-plan` a4f61053에서 가름. V1·V2가 들어 있다)

## 목표
서버형 게임의 인스턴스는 쓰지 않으면 내려가고, 올라올 때는 메모리가 비어 있다. 남겨야 할 데이터(방 상태, 문제 세트, EduWorld의 수업·맵)를 관문이 게임 대신 보관하고, 인스턴스가 새로 뜨면 넣어 준다. 게임은 Google을 모른다. 게임이 여는 것은 주소 둘(`GET`·`PUT /__thinkgrow/state`)뿐이다.

스위치가 꺼진 지금 실서버에서는 동작이 달라지지 않아야 한다.

## 게임 쪽 계약 (게임 저장소의 `server-kit/state.js`가 구현한다. 이 카드는 관문·API 쪽이다)
- `GET /__thinkgrow/state?class_id=<학급>&have=<sha256>` → 200 `{boot_id, loaded, rev, digest, state}`. `digest`가 `have`와 같으면 304(본문 없음).
  - `boot_id`: 게임 프로세스가 뜰 때 한 번 만든 무작위 값.
  - `loaded`: 그 학급의 복원이 끝났는가. 복원 전에는 거짓.
  - `rev`: 같은 `boot_id` 안에서 그 학급 상태의 순번(정수, 0부터, 내용이 바뀌면 커진다).
  - `digest`: `state`를 키 순서를 고정해 JSON으로 만든 것의 sha256.
- `PUT /__thinkgrow/state?class_id=<학급>` 본문 `{"state": <객체 또는 null>}` → 204. `null`은 "저장본 없음, 빈 채로 시작"이다.
- 보관을 쓰는 게임은 그 학급의 `PUT`이 오기 전에는 게임 요청에 `503` + `x-thinkgrow-state: required`로 답한다.
- 이 경로는 브라우저에서 닿지 않는다(V1이 관문에서 404로 막았다).

## 고칠 파일
- `cloud/server_game_gateway.js`
- 새 파일 `cloud/server_game_state.py`(API 쪽 저장·불러오기). `scripts/firebase_deploy.py`의 `SOURCE_FILES`에 더한다.
- `cloud/server_game_service.py`(`authorize_gateway`의 응답, 설치 문서의 `storage`), `cloud/game_service.py`(방 `runtime_snapshot` 키에 `storage`)
- `cloud/api_server.py`(내부 경로 `/internal/server-games/state_load`, `state_save`), 서비스 조립 코드(`services.server_game()`가 만들어지는 곳)
- `cloud/games_runtime.js`(관문을 만드는 곳에서 새 호출을 이어 주는 부분만. 엔진 부분은 건드리지 않는다)
- `cloud/backup_scope.py`(새 컬렉션 등록)
- 시험: `tests/test_server_game_gateway.js`, 새 `tests/test_server_game_state.py`, 필요하면 `tests/test_server_game_pipeline.py`·백업 범위 시험

`cloud/firestore.rules`는 맨 위에서 모든 경로를 막고 있으므로 새 컬렉션에 규칙을 더할 필요가 없다. 정말 그런지 확인만 한다(클라이언트가 `serverGameStates`를 읽을 수 없어야 한다).

## 구현 결정

### 1. 어떤 방이 대상인가
- 승인된 manifest의 `storage.persists_data`가 참인 게임만. 설치 문서에 `storage`를 넣고, 방의 `runtime_snapshot` 키에 `storage`를 더한다. 값이 없거나 거짓이면 이 카드의 모든 동작이 꺼진다(관문은 그 게임에 `/__thinkgrow/state`를 부르지 않는다).
- `authorize_gateway`의 응답에 `state`를 더한다. 대상이 아니면 `null`, 대상이면 `{"key": "<설치 id>__<학급>", "token": "<서명>"}`.
  - 설치 id는 방 snapshot의 설치 문서 id(교사 + 모듈에서 나오는 값)다. 버전이 올라가도 같아야 한다. 코드에서 실제로 그런지 확인하고, 아니면 버전에 따라 바뀌지 않는 값을 골라 보고한다.
  - `token`은 `key`와 만료 시각(발급 뒤 2시간)을 `THINKGROW_GAME_SESSION_SECRET`로 HMAC 서명한 값이다. 입장권 서명과 섞이지 않게 용도 문자열을 넣는다(예: `"server-game-state"`). 방이 닫혀 세션이 더는 통하지 않아도 관문이 마지막 저장을 할 수 있게 하려는 것이다.

### 2. API 쪽 (`cloud/server_game_state.py`)
저장 위치
- 본문: Cloud Storage `server-game-states/<설치 id>/<학급>/<무작위 32자>.json`. 최대 12MB(직렬화한 바이트 기준). 올린 뒤 다시 읽어 sha256을 확인한다(`EngineBridge.checkpoint`와 같은 방식, 같은 버킷 객체).
- 포인터: Firestore `serverGameStates/<설치 id>__<학급>` = `{install_id, class_id, owner_id, game_id, object, generation, sha256, bytes, boot_id, rev, fence, updated_at}`.
- 새 본문이 포인터에 자리 잡은 뒤 옛 본문 객체를 지운다(실패해도 저장은 성공으로 둔다). 엔진 경로가 옛 객체를 어떻게 하는지 보고 같은 방식으로 맞춘다.

`state_load({key, token, boot_id})`
- `token`을 검증한다(서명, 만료, `key` 일치).
- 트랜잭션으로 포인터 문서의 `boot_id`를 요청의 `boot_id`로 바꾸고 `fence`를 1 올리고 `rev`를 -1로 둔다(문서가 없으면 본문 없는 문서를 만든다). 이 시점부터 옛 `boot_id`의 저장은 거부된다.
- 본문이 있으면 `generation`을 맞춰 내려받고 sha256을 확인해 `{"state": <객체>, "fence": n}`으로 돌려준다. 없으면 `{"state": null, "fence": n}`.
- 해시가 맞지 않거나 본문을 읽지 못하면 오류(503, `SERVER_GAME_STATE_INVALID`)다. **이때 `null`을 돌려주면 안 된다.** 게임이 빈 채로 시작해 좋은 저장본을 덮게 된다.

`state_save({key, token, boot_id, rev, digest, state})`
- `token` 검증. `state`는 객체여야 한다. 직렬화는 엔진 경로와 같게(`ensure_ascii=False`, `separators=(",", ":")`, `allow_nan=False`). 12MB를 넘으면 413 `SERVER_GAME_STATE_TOO_LARGE`.
- 포인터 문서가 없거나 그 `boot_id`가 요청과 다르면 409 `SERVER_GAME_STATE_STALE`(다른 인스턴스가 이미 복원받았다).
- `rev`가 저장된 `rev`보다 작으면 409 `SERVER_GAME_STATE_STALE`. 같고 sha256도 같으면 아무것도 쓰지 않고 성공.
- 본문을 올리고 확인한 뒤, 트랜잭션 안에서 `boot_id`와 `rev` 조건을 **다시** 확인하고 포인터를 바꾼다. 조건이 깨졌으면 방금 올린 객체를 지우고 409.
- `digest`(게임이 계산한 값)는 기록만 한다. 믿는 값은 API가 직접 계산한 sha256이다.

내부 경로
- `/internal/server-games/state_load`, `state_save`. 기존 `exchange`·`authorize`와 같은 인증(`EngineBridge.require_internal`)과 같은 점검 중 처리. `state_save`의 본문 한도는 12MB 상태가 들어갈 만큼(엔진 `checkpoint` 내부 경로가 쓰는 한도를 보고 맞춘다).
- 서버형 게임 스위치(`_is_server_games_enabled`)가 꺼져 있으면 두 경로 모두 지금의 `authorize`와 같은 방식으로 거부한다.

### 3. 관문 쪽 (`cloud/server_game_gateway.js`)
`authorize` 결과의 `state`가 있는 요청에만 아래가 켜진다. 상태 키(`state.key`)마다 관리 객체 하나를 둔다: 마지막으로 받은 `origin`·ID 토큰·`state.token`·`class_id`, 열린 연결 수, 마지막으로 저장한 `digest`, 예약된 타이머, 진행 중인 복원·저장.

복원
- 게임 응답이 `x-thinkgrow-state: required`이면: `GET /__thinkgrow/state?class_id=…`로 `boot_id`를 얻고 → `state_load` → `PUT /__thinkgrow/state`(`{state}`)를 한다. 같은 키의 복원이 진행 중이면 새로 시작하지 않는다.
- 원래 요청은 503 그대로 돌려주되 `Retry-After: 1`을 붙이고 게임이 준 `x-thinkgrow-state` 헤더는 브라우저에 넘기지 않는다. 화면이 다시 시도한다(게임 저장소의 화면 모듈이 한다).
- `state_load`가 실패하면 `PUT`하지 않는다. 브라우저는 계속 503을 받는다. 이 실패는 감사 기록이나 서버 로그에 남긴다(상태 내용과 토큰은 찍지 않는다).
- WebSocket 승격 요청에 게임이 503 + `required`로 답하는 경우도 같은 복원을 시작한다.

저장
- 시점: (a) 쓰기 요청(GET·HEAD·OPTIONS가 아닌 요청)의 응답이 끝난 뒤 1초 안에 한 번(그 사이의 쓰기는 한 번으로 묶는다), (b) 그 키에 열린 연결(스트림·WebSocket)이 있는 동안 10초마다, (c) 마지막 연결이 끊긴 직후 한 번.
- 방법: `GET /__thinkgrow/state?class_id=…&have=<마지막으로 저장에 성공한 digest>` → 304면 끝. 200이면 `loaded`가 참일 때만 `state_save`. **`loaded`가 거짓인 상태는 절대 저장하지 않는다.**
- 한 키에 저장은 한 번에 하나만 돈다. 도는 중에 또 요청이 오면 끝난 뒤 한 번 더 돈다.
- `state_save`가 409(`STALE`)면 그 키의 저장을 멈추고 다음 `required`를 기다린다. 413이면 로그를 남기고 다음 주기에 다시 시도한다(게임은 계속 돈다).
- 관문이 게임에 보내는 `/__thinkgrow/state` 요청에는 ID 토큰(`x-serverless-authorization`)을 붙이고 `x-thinkgrow-context`는 붙이지 않는다.
- 방이 닫혀 `authorize`가 실패하게 된 뒤에도 (c)의 마지막 저장은 관리 객체에 남아 있는 값으로 한다. 저장이 끝나고 연결이 없으면 관리 객체를 지운다(ID 토큰을 오래 들고 있지 않는다. 길어야 `state.token`의 수명).
- 관문이 닫힐 때(`close()`) 타이머를 모두 지운다.
- V2의 권한 캐시 동작은 그대로다. 캐시된 `authorize` 결과에도 `state`가 들어 있다.

### 4. 백업 범위
- `cloud/backup_scope.py`에 `serverGameStates`를 `engineStates`와 같은 방식(`runtime=True`, `storage=True`)으로 등록한다. 학생 이름·작품이 들어갈 수 있으므로 `privacy`는 `"student_work"`. 저장 객체 경로(`server-game-states/`)가 백업·학급 삭제 흐름에서 `engines/`와 같은 취급을 받는지 확인하고, 다르게 취급되는 곳이 있으면 보고한다(고치는 범위가 크면 고치지 말고 보고).

## 시험
가짜 게임 서버(로컬 127.0.0.1, 위 계약을 구현한 작은 Node 서버)와 가짜 저장소로:
1. 저장 → 게임 서버 재시작(새 `boot_id`, 빈 메모리) → 첫 요청 503 → 복원 → 다음 요청은 저장했던 상태를 본다.
2. 복원 전 요청은 503 + `Retry-After`이고, 브라우저 응답에 `x-thinkgrow-state`가 없다.
3. 빈 상태(`loaded: false`)가 저장본을 덮지 않는다. `state_load` 실패 때 `PUT`이 가지 않는다.
4. 저장본이 없으면 `state: null`이 `PUT`되고 게임이 빈 채로 시작한다.
5. 다른 학급의 상태가 섞이지 않는다(키가 다르다. 한 학급의 토큰으로 다른 키를 읽거나 쓸 수 없다).
6. 12MB 초과 거부. 해시가 깨진 본문은 복원을 거부한다(503, `null`을 주지 않는다).
7. 옛 `boot_id`의 저장이 새 `boot_id`가 복원받은 뒤에는 거부된다. 같은 `boot_id`에서 `rev`가 작은 저장이 거부된다. 관문 두 개가 겹쳐 저장해도 최신이 남는다.
8. 저장 시점: 쓰기 요청 여러 개가 1초 안에 한 번으로 묶인다, 연결이 있는 동안 주기 저장, 마지막 연결이 끊긴 직후 저장(시간은 주입해서 시험한다). 바뀐 것이 없으면(304) `state_save`를 부르지 않는다.
9. 방이 닫힌 뒤(가짜 `authorize`가 거부)에도 마지막 저장이 된다.
10. 토큰: 만료, 다른 키, 서명 위조, 입장권을 상태 토큰으로 쓰기 — 모두 거부.
11. `persists_data`가 거짓인 게임에는 관문이 `/__thinkgrow/state`를 한 번도 부르지 않고, 실행 화면과 응답이 V2 때와 같다.
12. 스위치가 꺼져 있으면 `state_load`·`state_save`가 거부된다.
13. 기존 서버형 게임 시험과 V1·V2 시험이 그대로 통과한다.

실행 방법
- `node --test tests/test_server_game_gateway.js`(`NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\교사용_프로그램\pico\node_modules;D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`), `python -B -m unittest discover -s tests -p "test_server_game_*.py"`, `node tests/run_server_game_ui_browser.js`(`TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`), 백업 범위 시험(`tests/test_firebase_backup_modules.py` 등), `tests/test_game_sandbox_policy.py`.
- `SOURCE_FILES`를 고치므로 배포 파일 목록을 검사하는 시험이 있으면 찾아서 돌린다(`tests/test_firebase_stage*.py`).
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 말고 `git checkout -- .mece/runs`로 되돌린다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `run_server_game_lifecycle_browser.js`, `test_cloud_games_runtime.js`(파일 맨 앞에서 `교사용_프로그램/pico/node_modules/ws`를 고정 경로로 읽는다), pdf.mjs 크기(CRLF), TLS 5초 제한, 전체 백업 25초 제한, Linux 전용 게임 허브·게임 스택 시험, Docker 컨테이너 smoke.

## 건드리지 말 것
- `engineStates`·`engineLeases`와 그 코드(`cloud/engine_bridge.py`는 읽기만), `cloud/games_runtime.js`의 엔진 부분, LAN 사본.
- V1의 iframe 권한 표·`/__thinkgrow/` 차단·context, V2의 권한 캐시 동작.
- `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경(127.0.0.1만). 푸시, 병합, 브랜치 전환. `graphify update .`(이 PC에서 2분을 넘긴다).

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V3-opus`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음. 새 컬렉션은 서버만 쓴다. Firestore 규칙은 바뀌지 않는다(바뀌면 보고).
