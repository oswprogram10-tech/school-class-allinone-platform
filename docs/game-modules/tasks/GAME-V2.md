# GAME-V2 — 관문 권한 확인을 3초 캐시한다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-4절 표 6번, 5장 GAME-V2. 근거 숫자: `docs/game-modules/reports/GAME-V0-measure.md` 5절(EduWorld는 학급 하나가 초당 80~170건의 짧은 요청을 보낸다).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V2-sonnet` (`task/GSPLIT-plan` 5957c574에서 가름. V1이 들어 있다)

## 목표
서버형 게임 관문(`cloud/server_game_gateway.js`)은 요청마다 `authorize`를 부르고, 그때마다 API가 Firestore를 6~8번 읽는다. 요청이 잦은 게임에서 이 읽기를 세션당 3초에 한 번으로 줄인다. 방이 닫히거나 승인이 회수되면 늦어도 몇 초 안에 막히는 지금의 성질은 지킨다.

## 고칠 파일
`cloud/server_game_gateway.js`, `tests/test_server_game_gateway.js`. 3번 항목은 `cloud/backup_scope.py`와 그 시험.

## 구현 결정

### 1. 권한 확인 캐시 (관문의 `authorize`)
- 캐시 키는 **세션 id와 세션 값 둘 다**로 만든다(`target.id`와 `target.session`). 세션 id만으로 찾으면 세션 값이 틀린 요청이 남의 성공 결과를 받는다. 이 카드에서 가장 중요한 점이다.
- `Origin` 검사는 지금처럼 요청마다 캐시보다 먼저 한다.
- 성공한 결과만 3초 보관한다(응답을 받은 시각부터). 실패는 보관하지 않는다.
- 같은 키로 확인이 이미 진행 중이면 새로 부르지 않고 그 결과를 같이 기다린다(동시에 온 요청 30개가 호출 1번이 되게). 그 호출이 실패하면 기다리던 요청 모두 실패한다.
- 최대 2,000건. 넘으면 오래된 것부터 버린다. 만료된 항목이 쌓이지 않게 한다.
- 결과에는 ID 토큰이 들어 있다. 3초를 넘겨 쓰지 않는다. 캐시 내용을 로그에 찍지 않는다.
- 보관한 결과 객체를 요청끼리 공유하므로, 받은 쪽이 그 객체를 고치지 않는지 확인한다(고치는 곳이 있으면 복사해서 준다).

### 2. 열린 연결의 5초 재확인
- 이미 열린 연결(HTTP 스트림, WebSocket)을 5초마다 다시 확인하는 부분은 **캐시를 거치지 않고** 직접 부른다. 방 닫힘을 놓치지 않기 위해서다.
- 재확인이 실패하면 그 연결을 끊는 것(지금 동작)에 더해 **그 키의 캐시 항목을 지운다.** 그래야 같은 세션의 새 요청이 3초를 기다리지 않고 바로 거부된다.
- 재확인이 성공하면 그 결과로 캐시를 갱신해도 된다.
- 어떤 경로로든 `authorize`가 실패하면 그 키의 항목은 남아 있지 않아야 한다.

### 3. V1 검수에서 넘어온 두 가지
- **누적 64MB 한도**: 관문은 그대로 흘려보내는 응답(`r.pipe(res)`)을 누적 64MB에서 끊는다. `Content-Type`이 `text/event-stream`인 응답은 이 누적 한도에서 뺀다. SSE는 끝이 없는 응답이라 EduWorld가 10분쯤마다 끊긴다. 다른 응답의 한도는 그대로 둔다. 스트림은 5초 재확인과 요청 제한 시간으로 묶여 있다.
- **세션 문서의 이름**: V1부터 `serverGameSessions` 문서에 `display_name`(운영자 게임이면 학생·교사 실명)이 들어간다. `cloud/backup_scope.py`의 이 컬렉션 규칙이 지금 `privacy` 기본값(`"normal"`)이다. `privacy` 값이 무엇을 바꾸는지 코드를 읽고, 이름이 든 다른 컬렉션과 같은 분류로 맞춘다. 분류를 바꾸면 백업·복원 동작이 눈에 띄게 달라지는 경우(예: 내보내기에서 빠짐)에는 바꾸지 말고 무엇이 달라지는지 보고한다.

## 시험 (`tests/test_server_game_gateway.js`에 더한다)
1. 3초 안에 같은 세션으로 요청 100개 → `authorize` 호출 1번. 동시에 보낸 30개도 1번.
2. 3초가 지나면 다시 부른다(시험에서는 시간을 주입하거나 보관 시간을 짧게 바꿀 수 있게 만든다. 실제로 3초씩 기다리지 않는다).
3. 세션 id는 같고 세션 값이 다른 요청은 캐시를 타지 못하고 거부된다. 성공한 세션의 결과가 새지 않는다.
4. 실패는 보관되지 않는다: 실패 뒤 권한이 생기면 다음 요청이 바로 통과한다.
5. 방을 닫으면(가짜 `authorize`가 거부로 바뀌면) 열린 스트림과 WebSocket이 5초 재확인에서 끊기고, 그 직후의 새 요청은 캐시가 남아 있었더라도 거부된다.
6. 캐시가 2,000건을 넘지 않는다.
7. `text/event-stream` 응답은 64MB를 넘겨도 끊기지 않고(작은 한도를 주입해서 시험), 다른 응답은 지금처럼 한도에서 끊긴다.
8. 기존 관문 시험과 V1 시험이 그대로 통과한다.

실행 방법
- `node --test tests/test_server_game_gateway.js`. 이 시험은 `ws` 모듈이 필요하다: `NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\교사용_프로그램\pico\node_modules;D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`.
- 끝나기 전에 `python -B -m unittest discover -s tests -p "test_server_game_*.py"`, `node tests/run_server_game_ui_browser.js`(`TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`), 그리고 `backup_scope.py`를 고쳤으면 그 시험(`tests/test_backup_scope*.py` 등, 이름을 찾아서)을 돌린다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 말고 `git checkout -- .mece/runs`로 되돌린다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `run_server_game_lifecycle_browser.js`("teacher UI stop request" 시간 초과, V1 전에도 같음), `test_cloud_games_runtime.js`의 "actual bundled engines"(LAN 엔진 의존 모듈 없음).

## 건드리지 말 것
- API 쪽 `authorize_gateway`의 검사 내용(`cloud/server_game_service.py`). 이 카드는 관문 쪽만 바꾼다.
- V1이 넣은 것(iframe 권한 표, `/__thinkgrow/` 차단, context)의 동작.
- `cloud/games_runtime.js`의 엔진 부분, `cloud/engine_bridge.py`, LAN 사본, `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경. 푸시, 병합, 브랜치 전환.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V2-sonnet`에 한다. `tests/tmp_*`는 올리지 않는다.

## 사용자 할 일
- 없음.
