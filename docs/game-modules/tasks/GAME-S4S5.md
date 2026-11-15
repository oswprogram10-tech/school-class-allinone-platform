# GAME-S4S5 — 업로드 게임 파일 인증·학급 확인(S4), 검토자 게시 중단 즉시 반영(S5)

계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 2장 S4·S5. 선행: GAME-S0(같은 브랜치에 이미 커밋됨).

## 목표
- S4: `/api/games/{id}/content/*`(교사가 올린 정적 게임 파일)를 **입장권(grant)** 없이는 내주지 않는다. 입장권은 로그인한 사람이, 그 게임을 쓸 권한이 있을 때만 받는다.
- S5: 검토자가 신고를 받고 게시를 중단한 공유 게임(`gameShares.status == "withdrawn"` 그리고 `withdrawn_reason == "moderated_report"`)은, 이미 설치된 복사본도 **새로 시작·입장·입장권 발급·파일 요청이 모두 막힌다**.
- 소유자 스스로 공유 철회(`withdrawn_reason` 없음)는 지금처럼 복사본이 계속 동작한다(기존 테스트 유지).

## 왜 쿠키가 아니라 주소 속 입장권인가
콘텐츠 응답은 `CSP: sandbox`(allow-same-origin 없음)라 게임 문서의 출처가 불투명(opaque)해진다. 그 문서가 부르는 `assets/game.js` 같은 하위 요청에는 SameSite(Lax/Strict) 세션 쿠키가 실리지 않는다. 그래서 입장권을 **경로 조각**으로 넣어 상대 경로 자원에도 자동으로 따라가게 한다.

## 구현 결정

### 1. 입장권 저장과 형식 (`cloud/game_service.py`)
- 토큰: `secrets.token_urlsafe(24)`. Firestore에는 원문을 저장하지 않고 `gameContentGrants/{sha256hex(token)}` 문서로 저장:
  `{module_id, actor_id, role ("teacher"|"student"), class_id (학생은 필수, 교사는 요청에 있으면), created_at, expires_at}` (ISO 문자열, 기존 코드의 시각 형식을 따름).
- 유효 시간: 2시간 (`GAME_CONTENT_GRANT_SECONDS = 2 * 60 * 60` 모듈 상수).
- 콘텐츠 주소: `/api/games/{module_id}/content/g/{token}/{파일 경로}`. 도우미 `_module_grant_url(module_id, token, path)`를 `_module_content_url` 옆에 둔다(같은 경로 정리 규칙 재사용).
- 만료 문서 정리는 이 카드 범위 밖(Firestore TTL 정책은 나중 단계). 문서에 `expires_at`만 정확히 넣는다.

### 2. 발급 API: `POST /api/games/{id}/content-grant` 본문 `{class_id?}`
- `cloud/game_routes.py`에 추가. 다른 POST 게임 라우트와 같은 Origin 검사·로그인 요구 방식을 따른다(없으면 401).
- `GameService.issue_content_grant(actor, game_id, payload)`:
  - 기본 내장 게임(`BUILTIN_GAMES`)·서버 게임(`runtime_type == "server"`)은 400 `CONTENT_GRANT_UNSUPPORTED`.
  - 모듈이 없거나 `status != "installed"` → 404 `MODULE_NOT_FOUND`.
  - S5 차단(아래 4) → 403 `GAME_REVOKED`.
  - **교사**: 모듈 `owner_id`가 본인이어야 함(기존 `_owned_module` 사용). 아니면 403/404(기존 도우미가 내는 그대로).
  - **학생**: `class_id` 필수이고 학생 본인의 학급이어야 함. 그리고 그 학급에 이 게임의 **열린 방**이 있어야 함 — `join`이 방을 확인하는 기존 코드(방 문서 id 형식 `{game_id}__{class_id}`, 상태 필드)를 그대로 재사용하거나 같은 도우미로 뽑아 쓴다. 학급 아님 → 403 `CLASS_FORBIDDEN`(기존 코드에 같은 뜻의 코드가 있으면 그것), 방 없음 → 409(기존 join이 내는 코드와 같게).
  - 응답: `{"path": "/api/games/{id}/content/g/{token}/{entry}", "expires_at": ...}`. entry는 학생이면 `endpoints.student` 또는 `entry_file`, 교사면 요청에 `"view": "teacher"`가 있고 `endpoints.teacher`가 있을 때 그것, 아니면 학생 entry.

### 3. 파일 요청 확인 (`serve_module_content`)
- 시그니처: `serve_module_content(game_id, subpath, *, record_download=True)` 유지. `subpath`가 `g/{token}/...`로 시작해야 한다. 아니면 401 `CONTENT_GRANT_REQUIRED`.
- 토큰 해시로 문서를 읽어: 없음/만료/`module_id` 불일치 → 401 `CONTENT_GRANT_INVALID`.
- 모듈 `installed` 확인(기존) + S5 차단 확인 → 403 `GAME_REVOKED`.
- 학생 입장권이면 매 요청마다 방까지 다시 확인하지는 않는다(비용). 만료 2시간으로 제한.
- 나머지(경로 검사, 다운로드 기록, Content-Type)는 그대로. 경로 검사는 토큰을 뺀 나머지 경로에 적용.
- 라우트(`game_routes.py`)는 지금처럼 `GAME_CONTENT_HEADERS`를 붙인다. 오류 응답 형식은 기존 IdentityError 처리 그대로.

### 4. S5 차단 도우미
- `GameService._moderation_block(module_doc)` → bool: `module_doc["shared_from"]["share_id"]`가 있으면 그 `gameShares` 문서를 읽어 `status == "withdrawn"` 그리고 `withdrawn_reason == "moderated_report"`이면 True. 공유 복사본이 아니면 False.
- 적용 지점: `start_game`(정적 게임 경로 포함 — 지금은 서버 게임만 확인함; 트랜잭션 안에서 읽는 기존 패턴을 따름), 학생 `join`, `issue_content_grant`, `serve_module_content`. 모두 403 `GAME_REVOKED`, 메시지 "검토 결과 이 게임의 사용이 중단되었습니다."
- 교사 게임 목록(`/api/games/status`)에서 차단된 복사본은 `module_status: "revoked"`로 표시(목록에서 빼지 않음 — 교사가 이유를 알 수 있게). 학생 방 목록(현재 940~970줄 부근)은 차단된 게임을 건너뛴다.

### 5. 화면 코드
- `cloud/site/game-entry.js`: 업로드 정적 게임(`entry.path`가 `/api/games/`로 시작하고 `content_mode`·엔진이 아닌 경우)은 `join` 성공 뒤 `content-grant`를 `{class_id}`로 불러 받은 `path`로 이동한다. `localModulePath` 검사(같은 출처, `?`·`#` 없음)를 받은 주소에도 적용.
- 교사가 업로드 게임을 여는 곳(콘솔·미리보기 — `cloud/site/`에서 `/content/`·`student_path`·`teacher_path`·`.path`를 경로 좁혀 검색해 찾을 것)도 열기 직전에 `content-grant`를 불러 받은 주소로 연다. 찾은 곳 목록을 보고서에 적는다.
- `학생용_프로그램/`(로컬 서버판)은 건드리지 않는다.

### 6. 테스트
- `tests/test_game_sandbox_policy.py`:
  - S4·S5 `@known_gap` 4개를 떼고, 테스트를 새 동작에 맞게 다시 쓴다:
    - 입장권 없는 `content/index.html` → 401 (로그인 학생 쿠키가 있어도).
    - 다른 학급 학생의 `content-grant` 요청 → 403.
    - 같은 학급 학생: 방이 열린 상태에서 입장권 발급 → 그 주소로 `index.html`·`assets/game.js` 200.
    - 다른 모듈 id로 같은 토큰 → 401. 만료된 입장권(문서의 `expires_at`을 과거로 직접 고쳐서) → 401.
    - 검토자 게시 중단된 복사본: `start` 403 `GAME_REVOKED`, `content-grant` 403, 중단 **전에** 받아 둔 입장권으로 파일 요청 → 403.
    - 소유자 스스로 철회한 복사본: 입장권 발급·파일 200 (회귀 방지).
  - S1·S3 `known_gap`은 그대로 둔다.
  - `setUpClass` 준비에서 지금 쓰는 `content/index.html` 직접 요청은 입장권 방식으로 바꾼다.
- `tests/test_firebase_game_sharing.py`: 콘텐츠를 직접 요청하는 테스트(현재 558·696·810·923·1160~1175줄 부근)는 입장권을 받아 요청하도록 바꾼다. **확인하는 내용(상태 코드·본문·쿼터 동작)은 바꾸지 않는다.** 교사·학생 중 원래 요청자와 같은 사람으로 입장권을 받는다. 학생 요청 전 방이 필요하면 기존 테스트의 `start` 흐름을 앞당겨 쓴다. 도우미 `content_via_grant(...)`를 `tests/game_emulator_fixture.py`에 둔다.
- 화면 코드 테스트: `cloud/site/game-entry.js`를 다루는 기존 Node 테스트가 있으면(경로 좁혀 검색) 업로드 게임 입장 시 `content-grant` 호출을 확인하는 경우를 추가. 없으면 보고서에 "화면 테스트 없음"이라고 적고, 로컬 브라우저 확인은 검수자가 한다.
- 단위 테스트: 경로 파싱(`g/{token}/...` 아님, 토큰 빈 값, `..` 포함)과 `_moderation_block`.

## 건드리지 말 것
- `cloud/firebase.json`, `/play/**`·`/games/**` 게임 파일, 서버 게임 경로, `학생용_프로그램/`, `서버/`.
- 소유자 철회 동작, 공유·설치·쿼터 규칙.
- S1·S3 관련 헤더(이 카드는 헤더를 바꾸지 않는다).

## 검사 (모두 돌리고 보고)
에뮬레이터 환경변수는 GAME-S0 카드와 같다. 이 PC에서는 `python -m unittest tests.xxx`가 다른 `tests` 패키지 때문에 실패하므로 `python -B -m unittest discover -s tests -p <파일>.py -v`로 돌린다.
- `test_game_sandbox_policy.py` (에뮬레이터 켬·끔 둘 다)
- `test_firebase_game_sharing.py`, `test_game_content.py`, `test_game_execution_status.py`, `test_marketplace.py`, `test_game_visibility_integration.py`, `test_admin_game_review.py`, `test_firebase_game_submissions.py`, `test_game_results.py`
- `node tests/run_game_sandbox_browser.js` → `SANDBOX BROWSER OK`
- 바꾼 `cloud/site` 파일을 다루는 Node 테스트(있으면)

## 완료 조건
- 위 검사 결과, 찾아서 바꾼 교사 화면 위치 목록, 남은 known gap 목록(S1·S3만 남아야 함)을 보고한다.
- 커밋은 이 브랜치에 새 커밋으로(이전 커밋 수정 금지). 작성자는 저장소 설정 그대로 두면 검수자가 정리한다. 메시지 끝에 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
