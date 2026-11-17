# GAME-S0 — 샌드박스 점검 테스트

계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 2장 S0.

## 목표
게임 파일이 나가는 모든 경로의 샌드박스·네트워크 제한·인증·회수 상태를 **자동 테스트로 고정**한다.
지금 있는 구멍은 "알려진 구멍(known gap)"으로 표시해 CI를 깨지 않으면서 드러나게 하고, 구멍이 막히면 테스트가 "표시를 지우라"며 실패하게 한다.

## 할 일
1. `tests/known_gap.py` — 데코레이터 `known_gap(step, reason)` 추가.
2. `tests/game_emulator_fixture.py` — `tests/test_firebase_game_sharing.py`의 에뮬레이터 준비·도우미를 믹스인으로 옮긴다.
3. `tests/test_game_sandbox_policy.py` — 정적 검사 + 에뮬레이터 검사.
4. `tests/run_game_sandbox_browser.js` — 헤드리스 Chrome으로 실제 브라우저에서 샌드박스 효과 확인.
5. `cloud/game_routes.py` — 콘텐츠 응답 헤더를 상수로 뽑기(동작 변화 없음).

## 구현 결정

### 1. `known_gap(step, reason)` (`tests/known_gap.py`)
- 감싼 테스트를 실행해서:
  - `AssertionError`가 나면 → `unittest.SkipTest(f"known gap {step}: {reason}")`로 바꾼다(결과에 skip으로 보임, 이유 문자열에 단계 표시).
  - 다른 예외가 나면 → 그대로 다시 던진다(준비 단계 버그를 가리지 않게).
  - 통과하면 → `AssertionError(f"gap {step} is closed: remove @known_gap")`로 실패시킨다.
- `unittest.expectedFailure`는 쓰지 않는다(모든 예외를 삼키기 때문).
- 이 데코레이터 자체의 단위 테스트 3개(실패→skip, 다른 예외→error, 통과→fail)를 `test_game_sandbox_policy.py`의 `KnownGapDecoratorTests`에 둔다.

### 2. 에뮬레이터 도우미 믹스인 (`tests/game_emulator_fixture.py`)
- `test_firebase_game_sharing.py`에서 `_emulator_settings`, `EMULATOR_SETTINGS`, `EMULATOR_REASON`, `EMULATOR_VARIABLES`, `TEST_KEY_ID`, `TEST_SEED`, `TEST_PUBLIC_KEY`, `TEST_TRUSTED_KEYS`, `OTHER_SEED`, `_package`, 그리고 `GameSharingEmulatorTests`의 **테스트가 아닌 메서드**(`setUpClass`, `tearDownClass`, `setUp`, `call`, `_cookie`, `register_teacher`, `create_class`, `create_student`, `install`, `publish`, `_bucket`, `_cleanup`, `_share_doc`, `_approved_catalog_package_b64`, `_install_catalog_fixture`, `_seed_module_storage`, `_strip_signature`)를 `class GameEmulatorFixture:`(TestCase 아님, `test_` 메서드 없음)로 옮긴다.
- `test_firebase_game_sharing.py`는 `from tests.game_emulator_fixture import ...`(또는 같은 폴더 import — 기존 테스트들의 import 방식을 따른다)로 가져오고 `class GameSharingEmulatorTests(GameEmulatorFixture, unittest.TestCase)`로 바꾼다. **테스트 메서드 내용은 한 글자도 바꾸지 않는다.** 기존 이름으로 import하는 다른 파일이 있으면(`grep -rn "test_firebase_game_sharing" tests`) 그대로 동작하게 다시 내보낸다.
- `@unittest.skipUnless(EMULATOR_SETTINGS, EMULATOR_REASON)` 같은 데코레이터는 각 TestCase 클래스에 그대로 둔다.

### 3. `tests/test_game_sandbox_policy.py`

**3-1. `HostingHeaderPolicyTests` (에뮬레이터 불필요)** — `cloud/firebase.json`을 읽어 source별 CSP를 확인.
- `/play/**`: CSP에 `sandbox` 지시어가 있고 그 토큰에 `allow-same-origin`·`allow-top-navigation`·`allow-popups-to-escape-sandbox`가 없다. `connect-src`가 있고 값에 `*`·`http:`·`https:`가 없다. `frame-ancestors 'self'`. → 통과해야 함.
- `/play/**`: `default-src`에 `'unsafe-inline'`이 없다 → `@known_gap("S3", "play default-src allows unsafe-inline")`.
- `/games/**` 규칙이 있고 CSP에 `sandbox`가 있다 → `@known_gap("S1", "/games/** served same-origin without sandbox")`.
- (GAME-T5: T 알려진 구멍 두 개는 복사본과 그 헤더 규칙을 지워서 닫혔다. 이 테스트들은 이제 앱 설정에 `/play/**`·`/games/**` 규칙이 없다는 단언이다.)
- CSP 파서는 작은 함수 `parse_csp(value) -> dict[str, list[str]]`로 이 파일 안에 둔다(지시어 소문자, `;` 분리). 단위 테스트 2개 포함.

**3-2. `ContentRouteHeaderTests` (에뮬레이터 불필요)** — `cloud.game_routes.GAME_CONTENT_HEADERS`(5번에서 만듦)를 확인.
- `sandbox` 있고 `allow-same-origin` 없음, `Cache-Control: no-store` → 통과.
- `connect-src` 지정(값이 `'none'` 또는 `'self'`만) → `@known_gap("S3", "content route has no connect-src")`.
- `default-src` 지정 → `@known_gap("S3", ...)`.
- `frame-ancestors` 지정 → `@known_gap("S3", ...)`.

**3-3. `GameContentAccessEmulatorTests(GameEmulatorFixture, unittest.TestCase)`** — `@unittest.skipUnless(EMULATOR_SETTINGS, EMULATOR_REASON)`.
준비는 기존 `test_withdrawal_blocks_new_installs_but_preserves_existing_copies`와 같은 흐름(교사 설치 → 게시 → 다른 교사 설치)을 쓴다. 준비 단계는 `known_gap` 밖에서 일반 assert로 확인한 뒤, 구멍 확인만 `known_gap` 메서드로 분리한다(공통 준비는 `setUp`이 아니라 클래스 수준 1회 준비 또는 도우미로; 에뮬레이터 비용을 줄이기 위해 한 테스트 클래스에서 한 번만 준비하는 방식 권장).
- 실제 HTTP 응답의 CSP가 `GAME_CONTENT_HEADERS`와 같다 → 통과.
- 로그인 쿠키 없이 `GET /api/games/{id}/content/index.html` → 401 → `@known_gap("S4", "content served without auth")`.
- **다른 교사의 학급 학생**(설치하지 않은 교사의 학생) 쿠키로 같은 요청 → 403 또는 404 → `@known_gap("S4", "content not class-scoped")`.
- 같은 학급 학생 쿠키 → 200 → 통과(나중 수정이 정상 경로를 깨지 않게).
- **검토자 게시 중단**(신고 → `/api/games/reports/{id}/review` `decision: "withdrawn"`, `GAME_PACKAGE_REVIEWER_ENV` 패치는 기존 신고 테스트와 같은 방식) 후, 받은 교사의 복사본으로 `POST /api/games/{local_id}/start` → 상태 코드가 403/404/409/410 중 하나 → `@known_gap("S5", "reviewer takedown does not stop installed copies")`. 같은 상황에서 콘텐츠 요청도 막혀야 함 → 같은 `known_gap("S5", ...)` 별도 테스트.
- **주의:** 소유자 스스로 공유를 철회(`/api/games/shares/withdraw`)했을 때 기존 복사본이 계속 동작하는 것은 **의도된 동작**이다(기존 테스트가 고정함). 이것을 구멍으로 표시하지 않는다.

### 4. `tests/run_game_sandbox_browser.js` (헤드리스 Chrome, CDP)
- 브라우저 실행·CDP 연결·종료는 `tests/run_game_execution_browser.js`와 같은 방식(`THINKGROW_CHROME` 환경변수, 기본 `C:/Program Files/Google/Chrome/Application/chrome.exe`, `killProcessTree`)을 따른다. 코드를 복사하지 말고 공통 함수가 이미 다른 파일에 있으면 가져다 쓰고, 없으면 이 파일 안에 최소한으로 쓴다. 새 npm 패키지 설치 금지.
- `127.0.0.1`의 임의 포트 두 개로 Node http 서버 2개:
  - **부모 서버**(앱 역할): 쿠키 `probe=parent; Path=/` 를 설정하는 `/` 페이지. 그 안에 iframe으로 자식 서버 프로브를 띄우고, `message` 이벤트로 결과를 받아 `window.__probe`에 저장.
  - **자식 서버**(게임 역할): `/probe/<case>.html` 을 각 경우의 응답 헤더로 내보낸다.
- 경우(case)와 헤더 출처:
  - `content`: `python -c` 로 `cloud.game_routes.GAME_CONTENT_HEADERS`를 JSON 출력해서 사용.
  - `play`: `cloud/firebase.json`의 `**` + `/play/**` 헤더(같은 key는 `/play/**`가 덮어씀).
  - `games`: `cloud/firebase.json`의 `**` + `/games/**` 헤더(없으면 `**`만).
  - `games` 경우는 실제 배포처럼 **부모와 같은 출처**에서 띄운다(부모 서버가 같은 프로브를 `/games/probe.html`로도 내보냄). `content`·`play`도 지금 배포는 같은 출처이므로 같은 출처로 띄운다. (S1 이후 다른 출처로 바뀌면 이 스크립트를 함께 고친다.)
- 프로브 페이지가 시도하고 결과를 `parent.postMessage(result, '*')`로 보내는 항목:
  1. `document.cookie`에 `probe=parent`가 보이는가
  2. `parent.document.title` 읽기 성공 여부
  3. `localStorage.setItem` 성공 여부
  4. 외부 출처(자식 서버의 다른 포트 = 부모 포트가 아닌 쪽, 즉 교차 출처)로 `fetch` 성공 여부 — 서버가 `Access-Control-Allow-Origin: *`로 응답하게 해서 CSP만이 막을 수 있게 한다
- 기대: 4개 모두 실패(차단). 결과 표를 출력하고,
  - `content`·`play`: 1~3 차단은 필수(어기면 종료 코드 1). 4번 `content`는 지금 열려 있으므로 `KNOWN GAP S3`로 출력하고 실패로 치지 않는다. `play`는 4번 차단 필수.
  - `games`: 1~4 중 열린 것은 `KNOWN GAP S1`로 출력, 실패로 치지 않는다.
  - 알려진 구멍이 막혔는데 표시가 남아 있으면 "remove known gap" 메시지와 함께 종료 코드 1(파이썬 데코레이터와 같은 규칙). 알려진 구멍 목록은 파일 맨 위 상수 `KNOWN_GAPS = { 'content:fetch': 'S3', 'games:cookie': 'S1', ... }`로 둔다 — 첫 실행 결과를 보고 실제로 열린 항목만 넣는다.
- 출력 마지막 줄: `SANDBOX BROWSER OK` 또는 `SANDBOX BROWSER FAIL`.

### 5. `cloud/game_routes.py`
- 콘텐츠 라우트(현재 143~157줄 부근)의 고정 헤더 두 개를 모듈 상수로 뺀다:
  ```python
  GAME_CONTENT_HEADERS = (
      ("Content-Security-Policy", "sandbox allow-scripts allow-forms"),
      ("Cache-Control", "no-store"),
  )
  ```
  라우트는 이 튜플을 돌며 `send_header`. 값·순서·다른 헤더는 그대로. 이 외의 소스 변경 금지.

## 건드리지 말 것
- `cloud/game_service.py`, `cloud/firebase.json`, `cloud/site/**`, 다른 라우트의 동작. 이 카드는 **구멍을 고치지 않는다**.
- 기존 테스트 메서드의 내용.
- 실제 Firebase 프로젝트·배포·푸시. 에뮬레이터는 `demo-think-grow`만.

## 검사 (모두 돌리고 보고)
- `python -m unittest tests.test_game_sandbox_policy -v` — 에뮬레이터 없이: 정적 테스트 통과, 알려진 구멍은 skip(이유에 단계 표시), 에뮬레이터 테스트는 skip.
- 에뮬레이터를 띄운 상태에서(이미 `127.0.0.1:9099/8085/9199`에 떠 있을 수 있음 — 확인 후 없으면 `cloud`에서 `npx firebase emulators:start --project demo-think-grow --only auth,firestore,storage`를 백그라운드로) 환경변수 `THINKGROW_ENV=emulator GCLOUD_PROJECT=demo-think-grow FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 FIREBASE_STORAGE_EMULATOR_HOST=127.0.0.1:9199 STORAGE_EMULATOR_HOST=http://127.0.0.1:9199`로:
  - `python -m unittest tests.test_game_sandbox_policy -v`
  - `python -m unittest tests.test_firebase_game_sharing -v` — 옮기기 전과 같은 수의 테스트가 같은 결과(먼저 기본 브랜치 상태에서 한 번 돌려 기준을 기록).
- `node tests/run_game_sandbox_browser.js` → `SANDBOX BROWSER OK`.
- 기존 게임 테스트 회귀: `python -m unittest tests.test_game_content tests.test_game_execution_status tests.test_marketplace`, `node --test tests/test_game_security.js`.

## 완료 조건
- 위 검사 결과와, 알려진 구멍 목록(파이썬·브라우저 각각: 단계, 테스트 이름, 지금 실제 관찰값)을 보고서에 표로 적는다.
- 커밋 작성자: `oswprogram10-tech <252700324+oswprogram10-tech@users.noreply.github.com>`, 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` 대신 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
