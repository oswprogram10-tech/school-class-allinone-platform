# GAME-TP — T단계 준비: SDK manifest 받기, 업로드 게임을 게임 사이트에서 강한 CSP로

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 2장 S1·S3, 7장 T, 8장 5번 완료 기준("S0 테스트 전부 통과").
앞 작업(모두 main에 병합됨): P1·P2(제품·버전), S1/S3(PR #68, 게임 사이트), S2+R(PR #69, 실행 셸 SDK 다리).
게임 저장소 `D:\ThinkGrow-Work\thinkgrow-games`(main `1fa08d5`)는 **읽기만** 한다.

## 목표
1. 게임 저장소 형식의 manifest(`entry`, `runtime` 없음)를 교사 제출·설치 경로가 받는다.
2. 업로드 게임 콘텐츠(`/api/games/<id>/content/g/<grant>/…`)가 강한 CSP로 나간다. 게임 사이트 주소가 정해지면 실행 셸이 이 콘텐츠를 **게임 사이트**에서 sandbox iframe으로 띄운다.
3. 강한 CSP에서 돌지 않는 패키지(인라인 스크립트)는 제출 때 분명한 이유와 함께 거부한다.
4. S0 정책 테스트의 S3 알려진 구멍 3개(콘텐츠 경로 connect-src·default-src·frame-ancestors)가 닫힌다.

## 지금 상태 (코드로 확인함)
- `cloud/game_service.py` `_inspect_submission_bytes`(약 3436행):
  - `runtime.type != "static"`이면 400 `UNSUPPORTED_RUNTIME_TYPE`. `runtime`이 없으면 여기서 막힌다.
  - 시작 파일은 `runtime.entry_file`만 본다.
  - 설치 경로(약 4604행)는 `runtime`이 없으면 static으로 본다. 두 경로가 서로 다르다.
- 게임 저장소 예제 manifest: `{"id","name","version","entry":"index.html","sdk":"1","permissions":["result","progress","save"],…}`. `permissions`는 목록이고, 앱의 옛 `permissions`는 객체(`_share_permissions`)다. S2R에서 목록은 `sdk_permissions`로 이미 따로 읽는다.
- `cloud/game_routes.py` `GAME_CONTENT_HEADERS`는 `sandbox allow-scripts allow-forms`와 `no-store`뿐이다. 콘텐츠는 앱 출처(`/api/**` → Cloud Run)에서만 나간다.
- 콘텐츠 요청은 쿠키가 아니라 **경로 안의 입장권**(grant)으로 확인한다(`serve_module_content`). 그래서 다른 출처에서 불러도 된다. API에 Host 검사는 없다.
- 게임 사이트(`firebase.production.json`의 두 번째 hosting 항목, `scripts/game_origin.py --write`가 만든다)는 정적 파일만 있고 rewrite가 없다. 로컬 `cloud/firebase.json`에는 Cloud Run rewrite가 아예 없다(로컬 API는 따로 뜬다).
- 실행 셸 `cloud/site/game-play.js`:
  - `GAME_SITE_IDS`(정적 게임 4개)만 게임 사이트로 띄운다.
  - 업로드 게임 경로 `/api/games/<id>/content/g/…`는 앱 출처에서 sandbox 속성 없이 띄운다(응답 CSP sandbox로만 격리).

## 범위 밖 (건드리지 말 것)
- 게임 저장소 파일(읽기만). 게임 저장소 패키저의 인라인 스크립트 검사는 나중에 그쪽에서 한다.
- 기본 게임 id(drawer-sort 등)로 제출하는 것을 막는 `BUILTIN_CANNOT_BE_REPLACED`는 **그대로 둔다**. T단계에서 게임 저장소 패키지는 기본 게임과 겹치지 않는 id를 쓰고, 마지막에 `BUILTIN_GAMES` 항목을 제품 참조로 바꾼다(계획 7장 4번).
- SDK `saveState`/`loadState` 실제 저장(지금처럼 `NOT_AVAILABLE`).
- `/play/**`, `/games/**` 앱 복사본과 그 CSP(S0의 T 알려진 구멍 2개는 T단계에서 닫는다).
- 서버 게임(`server_game_*`, `api_server.py` 141행의 `/play/**` 로컬 헤더).
- 배포, 실제 게임 사이트 만들기.

## 구현 결정

### 1. manifest 맞추기 (`cloud/game_service.py`)
- 모듈 함수 `_manifest_runtime(manifest)`를 새로 둔다. 돌려주는 값은 `{"type": str, "entry_file": str}`.
  - `runtime`이 없거나 `None`이면 type은 `"static"`. `runtime`이 있는데 객체가 아니면 400 `INVALID_MANIFEST`("manifest의 runtime 형식이 올바르지 않습니다.").
  - 시작 파일 후보: `runtime.entry_file`, 최상위 `entry`. 둘 다 있고 정규화(`\` → `/`, 앞 `/` 제거) 뒤 서로 다르면 400 `INVALID_ENTRY_FILE`. 하나만 있으면 그것, 둘 다 없으면 `"index.html"`. 문자열이 아니면 400 `INVALID_ENTRY_FILE`.
- `_inspect_submission_bytes`와 설치 경로(약 4604행) 둘 다 이 함수를 쓴다. 그 밖에 manifest에서 `runtime.entry_file`이나 `runtime.type`을 직접 읽는 곳(grep `runtime"` / `entry_file") or`)도 같은 함수로 바꾼다. 이미 저장된 모듈·버전 문서의 `entry_file` 필드를 읽는 곳은 그대로 둔다.
- 기존 `_safe`/`_share_path` 경로 검사는 지금처럼 거친다.

### 2. 인라인 스크립트 거부 (`cloud/game_package.py` + 제출·설치 경로)
- `game_package.py`에 순수 함수 `inline_script_findings(path, data)`를 둔다. 표준 라이브러리 `html.parser.HTMLParser`로 `.html`/`.htm` 파일만 본다. 돌려주는 값은 문제 목록(짧은 한국어 문장)이다.
  - `<script>`에 `src`가 없고 내용이 공백이 아니면 문제. 단, `type`이 `application/json` 또는 `application/ld+json`이면 허용(실행되지 않는 데이터).
  - 속성 이름이 `on`으로 시작하면(`onclick` 등) 문제.
  - `href`/`src`/`action`/`formaction` 값이 공백을 지우고 소문자로 `javascript:`로 시작하면 문제.
  - 디코딩은 `utf-8-sig`, 실패하면 `errors="replace"`. 파서 예외는 문제 하나로 친다(조용히 통과시키지 않는다).
- zip 안의 모든 HTML을 본다. 첫 문제로 400 `INLINE_SCRIPT_NOT_ALLOWED`를 낸다. 메시지 예: "인라인 스크립트는 쓸 수 없습니다(파일: index.html). 스크립트는 .js 파일로 빼 주세요."
- 호출 위치: `_inspect_submission_bytes`(제출·제출 미리보기)와 설치 경로(약 4604행). 이미 승인된 버전·설치를 다시 검사하지는 않는다.
- 기존 테스트의 zip 고정 자료에 인라인 스크립트가 있으면 `.js` 파일로 빼서 고친다. 고친 파일 목록을 보고에 적는다.

### 3. 콘텐츠 응답 헤더 (`cloud/game_routes.py`)
- 상수 대신 함수 `game_content_headers(app_origin)`를 둔다. 돌려주는 값은 (이름, 값) 튜플들.
  - `Content-Security-Policy`: `sandbox allow-scripts allow-forms; default-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'none'; frame-ancestors <app_origin>; object-src 'none'; base-uri 'none'`
  - `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Access-Control-Allow-Origin: *`(샌드박스 페이지의 모듈 스크립트용, 게임 사이트와 같은 이유).
  - `app_origin`은 `settings.public_origin`. 값이 http(s) 출처 형식이 아니면 `frame-ancestors 'none'`으로 둔다(안전한 쪽).
- `GAME_CONTENT_HEADERS` 이름을 다른 곳에서 가져다 쓰면(테스트 포함) 함수로 바꾼다.

### 4. 게임 사이트 rewrite (`scripts/game_origin.py`, `firebase.production.json`)
- **운영 설정에만** 게임 사이트 항목에 rewrite 하나를 더한다:
  `{"source": "/api/games/*/content/**", "run": <앱 사이트의 "/api/**" rewrite의 run 값 그대로>}`
  - run 값은 `firebase.production.json` 앱 사이트 항목에서 찾아 복사한다(설정 파일에 서비스 이름을 두 번 적지 않는다). 못 찾으면 `--write`/`--check`가 오류로 끝난다.
- 로컬 `cloud/firebase.json`에는 rewrite를 넣지 않는다(로컬엔 Cloud Run이 없다).
- `--write` 뒤 `--check`가 통과해야 한다. 게임 사이트 `**` 헤더는 그대로 둔다.
- 런북 `docs/game-modules/runbooks/game-origin-site.md`에 적는다:
  - 게임 사이트가 업로드 게임 콘텐츠 경로만 Cloud Run으로 넘긴다는 것
  - 강한 CSP 때문에 인라인 스크립트가 있는 **이미 승인된** 업로드 게임은 이 배포 뒤 돌지 않는다는 것, 다시 올려야 한다는 것

### 5. 실행 셸 (`cloud/site/game-play.js`)
- `gameSiteSource(path)`를 넓힌다. 게임 출처가 있고, 경로가 `'/api/games/'+target.game_id+'/content/g/'`로 시작하면 `origin+path`를 쓴다(내장 정적 게임 4개 규칙은 그대로).
- 이때도 iframe에 `sandbox="allow-scripts allow-forms"`를 붙인다.
- `GAME_ORIGIN`이 null이면 지금과 똑같이 앱 출처에서 띄운다.
- 교사 미리보기 등 다른 화면은 바꾸지 않는다(헤더가 강해지는 것만 같이 적용된다).

## 테스트
- `tests/test_game_sandbox_policy.py`
  - `ContentRouteHeaderTests`의 `@known_gap("S3", …)` 3개를 떼고 `game_content_headers("https://app.example")`로 검사한다. frame-ancestors가 그 출처인지, script-src에 `'unsafe-inline'`이 없는지, connect-src가 `'none'`인지도 본다.
  - 잘못된 app_origin이면 `frame-ancestors 'none'`.
  - 셸 정적 확인: 업로드 콘텐츠 경로도 게임 출처가 있을 때 게임 사이트로 가는지(`game-play.js`에 content 경로 분기가 있는지).
  - 남는 알려진 구멍은 T 2개뿐이어야 한다.
- 새 `tests/test_game_tp.py`
  - 순수 단위: `_manifest_runtime`
    - runtime 없음 + entry 있음 → static, entry
    - 둘 다 같음 → 통과
    - 둘이 다름 → `INVALID_ENTRY_FILE`
    - runtime이 문자열 → `INVALID_MANIFEST`
    - runtime.type `"server"` → type이 server로 나와 제출에서 `UNSUPPORTED_RUNTIME_TYPE`
  - 순수 단위: `inline_script_findings`
    - 문제: 인라인 `<script>`, `onclick=`, `href="javascript:…"`, 대문자·공백 섞인 `JavaScript:`
    - 통과: `<script src>`, 빈 `<script src="a.js"></script>`, `application/json` 데이터 블록
  - 에뮬레이터 통합(없으면 skip):
    - 게임 저장소 형식 manifest zip(테스트 안에서 만든다)이 제출 → 승인 → 설치 → 입장권 → 콘텐츠까지 간다. 버전 문서에 `sdk_major==1`, `sdk_permissions`가 남는다.
    - 인라인 스크립트 zip은 제출 때 400 `INLINE_SCRIPT_NOT_ALLOWED`.
    - 콘텐츠 응답 헤더에 강한 CSP가 붙는다(라우트를 거쳐 확인).
- `tests/test_game_origin.py`가 있으면 거기, 없으면 `test_firebase_foundation.py`:
  - 운영 렌더 결과의 게임 사이트 rewrite가 앱 `/api/**`와 같은 run 값이다.
  - 로컬 렌더에는 rewrite가 없다.
- 브라우저 `tests/run_game_sandbox_browser.js`에 더한다.
  - 가짜 게임 출처 서버가 `/api/games/<id>/content/g/<token>/index.html`과 그 `.js`를 새 강한 CSP 헤더로 내보낸다. 내용은 `tests/fixtures/sdk-game/`.
  - playTarget 경로를 그 content 경로로 두고 셸을 연다. 확인할 것:
    - iframe src가 게임 출처다.
    - iframe에 sandbox 속성이 있다.
    - ready→result가 가짜 `sdk-result`에 닿는다.
  - `GAME_ORIGIN`이 null인 경우의 기존 확인은 그대로 통과한다.

## 완료 조건
- 위 새·바뀐 테스트가 통과한다.
- 기존 검사도 통과한다.
  - `test_game_sandbox_policy.py`(에뮬레이터 포함; 건너뜀은 T 2개뿐), `test_game_products.py`, `test_game_room_stop.py`, `test_game_sdk_bridge.py`, `test_game_package.py`, `test_game_manifest.py`, `test_game_registry.py`(에뮬레이터 필요한 것은 에뮬레이터로)
  - R07(`node --test tests/test_game_security.js …`), F05, `tests/run_firebase_preview.js`, `tests/run_game_sandbox_browser.js`
  - `python scripts/game_origin.py --check`, `python scripts/sync_game_sdk.py --check`
- 새 `cloud/*.py` 모듈은 만들지 않는다(만들면 `scripts/firebase_deploy.py` `SOURCE_FILES`와 `.dockerignore`에 더해야 한다).

## 작업 규칙
- 작업 폴더, 브랜치: Opus가 만들어 알려 준다. main(S2R 병합 뒤 `b1e3341a`)에서 갈라진다.
- 커밋 두 개로 나눈다.
  1. 1·2번(manifest·인라인 스크립트)과 그 테스트
  2. 3·4·5번(헤더·rewrite·셸)과 그 테스트, 런북
- 테스트 실행
  - `PYTHONUTF8=1 python -B -m unittest discover -s tests -p <파일>.py`
  - 에뮬레이터: `npx --no-install firebase emulators:exec --config cloud/firebase.json --project demo-think-grow --only auth,firestore,storage --non-interactive "<명령>"`
    - 포트 8085·9099·9199·9150이 이미 쓰이고 있으면 기다렸다가 다시 시도한다. 다른 작업과 동시에 돌리지 않는다.
- 커밋 작성자·커미터: `oswprogram10-tech` / `252700324+oswprogram10-tech@users.noreply.github.com`
  - 전역 git 설정이 gmail이므로 `GIT_AUTHOR_*`·`GIT_COMMITTER_*` 환경변수를 함께 준다.
- 푸시·병합·브랜치 전환은 하지 않는다.
