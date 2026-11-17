# GAME-T5 — 기본 게임 복사본과 옛 미니게임 SDK 정리, S0의 T 구멍 닫기

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 7장 T 4번.

## 앞 작업
- T4(#73): 기본 게임 6개는 플랫폼 제품이 있으면 제품으로 돌고, 없으면 Hosting 복사본으로 돈다.
- 2026-11-18 운영:
  - T4가 배포되었다(API 00081, 게임 사이트, Hosting a62833ae).
  - `tg-*` 6개가 승인되었다.
  - `gamePlatform/builtinProducts.owner_id`가 설정되었다.
  - 6개 모두 제품으로 도는 것을 사용자가 확인했다.

## 목표
1. **클라우드 Hosting에서** 기본 게임 복사본을 없앤다. 대상은 `/play/<4개>/**`(앱 사이트와 게임 사이트 둘 다), `/games/**`, 옛 쿠키 SDK `/game_sdk.js`다.
2. 클라우드 API에서 복사본으로 되돌아가는 길과 옛 미니게임 SDK 서버 경로를 없앤다. 기본 게임 6개는 **제품으로만** 돈다.
3. S0의 T 알려진 구멍 두 개를 닫는다. `tests/test_game_sandbox_policy.py`의 `known_gap("T", …)`를 실제 단언으로 바꾼다.
4. **LAN(설치판) 앱은 건드리지 않는다.** 원본 폴더는 지우지 않고, 클라우드 빌드에서 복사하는 단계만 지운다.

## 건드리지 말 것 (LAN 앱이 쓰거나 범위 밖)
- 원본 폴더와 파일
  - `서버/installed_modules/{drawer-sort,shape-clippers,edu-road,colorful-lab}`
  - `게임_서버/games/{fraction_blitz,word_match}`
  - `게임_서버/game_sdk.js`
  - `서버/**`, `게임_서버/game_server.py`, `학생용_프로그램/index.html`, `교사용_프로그램/**`의 LAN 경로
- `게임_서버/game_gateway.js`: Cloud Run도 쓴다.
- 엔진 게임
  - alley8, donut, pico, edu-runner-3d, eduworld-3d의 `BUILTIN_GAMES` 항목과 그 `/play/<id>/...` 경로는 Cloud Run 게임 런타임이 내보낸다(`cloud/games_runtime.js`, `cloud/engine_bridge.py`).
  - 이 항목들과 런타임 경로는 그대로 둔다. question-quiz, 서버 게임도 그대로 둔다.
- `gameActivityLogs` 컬렉션을 읽는 곳: `growth_timeline.py`, `backup_scope.py`, `learning_extensions.py`. 다른 이벤트도 들어 있는 컬렉션이다.
- 운영 배포(사용자가 한다), `cloud/deployment-state.json`, 배포 기록 문서.
- LAN 전용 테스트: `test_classroom_server.py`, `test_file_cleanup.py`, `test_review_game_regressions.py`, `test_game_hub.js`.

## 구현 결정

### 1. Hosting 빌드 (`scripts/firebase_prepare.py`, `scripts/game_origin.py`, firebase 설정)
- 지울 것
  - `games/**` 복사 단계(약 324–328행).
  - `play/<id>` 복사 단계(약 329–344행). 앱 사이트와 게임 사이트 둘 다다.
  - 복사본만을 위한 것: `STATIC_MODULES`, `STORAGE_SHIM`, `GAME_EXIT*`, `inject_game_exit`, `game_origin_page`, `play/` html 자산 검사.
  - 다른 곳에서 쓰지 않는지 `git grep`으로 확인한 뒤 지운다.
- `game_sdk.js` 추가(약 377행)와 `game-sdk-cloud.js` 건너뛰기(약 355행)를 지운다. `cloud/site/game-sdk-cloud.js` 파일도 지운다.
- 게임 사이트 helper(`HELPER_SCRIPTS`: `thinkgrow-storage-shim.js`, `thinkgrow-game-exit.js`와 원본 `cloud/game-origin/`)
  - 복사본 전용이므로 지운다.
  - 게임 사이트 산출물(`games-hosting`)에는 **스크립트 없는 `404.html` 한 개만** 둔다. 문구 예: "게임 주소가 올바르지 않습니다."
  - 게임 사이트 허용 목록 검사는 "`404.html`만 허용"으로 바꾼다.
  - `app_config_module`(`game-origin-config.mjs`)은 그대로 둔다.
- 앱 사이트 `/play/**` 헤더 블록을 지운다.
  - 대상은 `cloud/firebase.json` 약 17–23행과 `firebase.production.json` 약 31–37행이다.
  - `firebase.production.json`은 `scripts/game_origin.py --write`가 만든다. 생성기가 이 블록을 넣는다면 생성기를 고치고 `--write`로 다시 만든 뒤 `--check`가 통과해야 한다. 생성기가 넣지 않는다면 두 파일을 직접 고친다.
- `scripts/prepare_online_release.py`
  - `hosting_inputs`에서 `게임_서버/games`, `STATIC_MODULES`, helper, `game-sdk-cloud.js`를 뺀다.
  - SDK 구멍 검사(약 391–401행)는 대상이 없어지므로 지우거나 "복사본 없음" 확인으로 바꾼다.
- `cloud/api_server.py` 약 139–140행: 에뮬레이터에서 Hosting `/play/**`를 흉내 내는 정적 서버를 지운다. 엔진 게임은 이 경로를 쓰지 않는다. 지운 뒤 `handler_for`의 엔진·서버 게임 경로가 그대로 도는지 확인한다.

### 2. API (`cloud/game_service.py`)
- `BUILTIN_GAMES`의 6개 항목에서 복사본 `student_path`(`/play/<id>/index.html`, `/games/<id>/index.html`)를 없앤다.
  - 학생 경로는 항상 제품 콘텐츠 경로다.
  - 다른 코드가 `student_path` 키를 기대한다면 키를 남기지 말고 그 코드를 `_builtin_student_path`로 바꾼다.
- 복사본 되돌아감을 거부로 바꾼다. 새 오류 코드는 두 개다.
  - `BUILTIN_PRODUCT_UNAVAILABLE`(409, "기본 게임을 준비 중입니다. 잠시 뒤 다시 시도해 주세요."): 게시자 설정 없음, 제품 없음, 승인 버전 없음, 최신 버전 회수됨. **방을 새로 열 때**(`start_game`) 거부한다. 교사 미리보기와 입장권도 같은 코드로 거부한다.
  - `GAME_ROOM_REOPEN_REQUIRED`(409, "이 방은 이전 방식으로 열렸습니다. 선생님이 게임을 닫고 다시 열어 주세요."): `content_version`이 없는, T5 전에 복사본으로 연 방이다. 학생 입장, 입장권, 결과에서 거부한다. **교사의 방 닫기(stop)는 그대로 된다.**
  - 이미 있는 `GAME_REVOKED`(고정된 버전이 회수된 방)는 그대로 둔다.
- 손볼 함수(조사 기준 행 번호, 실제 코드로 확인할 것)
  - `_builtin_product_module`
  - `_issue_builtin_content_grant`
  - `_builtin_product_version`
  - `_builtin_student_path`
  - `status`(약 1416–1426, 1443–1444). 알 수 없는 키에 `/games/{key}/index.html`을 주는 일반 되돌아감도 지운다. 경로 없음으로 둔다.
  - participation(약 1565)
  - `start_game`(약 1966–2018). 회수된 제품이면 "복사본으로"가 아니라 `BUILTIN_PRODUCT_UNAVAILABLE`.
  - `_assert_room_not_revoked`, `_sdk_info`
  - `status`/목록 응답: 제품이 없는 기본 게임은 학생 목록에 경로 없이 "준비 중"으로 보이거나 빠지게 한다. 지금 응답 모양을 따르고 새 필드는 최소로 한다.
- `scripts/builtin_products.py`
  - `--status` 문구의 "복사본 사용"을 "준비 중(실행 불가)"로 바꾼다.
  - `--clear-owner`는 이제 기본 게임 6개를 **실행 불가로 만든다**는 경고를 출력한다. 동작은 그대로 둔다.

### 3. 옛 미니게임 SDK 정리
- 지울 것
  - 경로 `GET /api/games/<id>/mini-session`, `POST /api/games/<id>/mini-score`, `GET /api/games/<id>/mini-scores`(`cloud/game_routes.py`의 허용 목록 약 67행과 분기 약 98–109행).
  - `cloud/minigame_service.py` 파일.
  - `scripts/firebase_deploy.py`의 `SOURCE_FILES`와 `.dockerignore`의 해당 줄. 둘 다 지워야 이미지 빌드가 맞는다.
- 교사 화면 `cloud/site/cloud-games.js`의 "미니게임 점수 새로 보기"(약 333–341행)를 지운다. 제품으로 도는 두 게임의 점수는 "SDK 결과" 화면이 보여 준다.
- 남길 것
  - 학급 보고의 `server_checked_answers` 읽기(약 1685–1760행). 과거 기록을 읽는 것이라 그대로 둔다.
  - 재입장 때 `mini_progress`를 보존하는 줄(약 2127, 2143행). 더 이상 쓰는 곳이 없으면 지우고, 테스트가 기대하면 남긴다. 어느 쪽인지 보고에 적는다.

### 4. 학생·교사 화면
- `cloud/site/game-entry.js`
  - `shellable`에서 `/games/`, `/play/` 복사본 판정을 지운다(약 60행). 엔진 게임 `/play/<id>/class/...` 경로가 이 판정을 지나는지 먼저 확인하고, 지난다면 엔진 경로는 남긴다.
  - 옛 SDK `class_id` 쿼리(약 68행)를 지운다.
- `cloud/site/game-play.js`
  - `GAME_SITE_IDS`(약 18행)와 `gameSiteSource`(약 73–80행)의 `/play/<id>/` 대응을 지운다.
  - `class_id` 쿼리(약 223행)를 지운다.
  - `safePath`와 불러오기 감시는 제품 경로만 받도록 정리한다.
- `cloud/site/cloud-games.js` 약 324행 "게임 미리 열기"
  - 기본 게임도 업로드 게임과 같은 미리보기 길(교사 입장권 → 셸)을 쓴다.
  - `?return=console`은 복사본에 넣던 나가기 스크립트 전용이므로 뺀다.
  - 업로드 게임 미리보기 코드가 이미 있으면 그것을 쓴다.
- 오류 코드 두 개는 학생·교사 화면에 위 문구 그대로 보이게 한다. 기존 오류 표시 함수를 쓴다.

### 5. 테스트
**바꿀 것** (복사본이나 옛 SDK가 있다고 단언하는 테스트)
- `tests/test_game_sandbox_policy.py`
  - `known_gap("T")` 두 개(약 156, 160행)를 지우고 실제 단언으로 바꾼다. 앱 빌드와 firebase 설정에 `/play/**`·`/games/**`·`game_sdk.js`가 없고, `/play/**` 헤더 블록도 없다.
  - 게임 사이트 검사(약 266–283행)는 "`404.html`만 있음"으로 바꾼다.
  - `test_app_copy_is_unchanged`(약 355행)는 대상이 없어졌으므로 지우거나 "복사본 없음"으로 바꾼다.
- `tests/test_game_execution_status.py` 약 116–138행: 복사본 페이지 수, `game_sdk.js` 존재, `inject_game_exit` 시험을 "없음" 확인으로 바꾸거나 지운다.
- `tests/test_firebase_foundation.py` 약 123–129행: `/play/drawer-sort` CSP 에뮬레이션 시험을 지운다. 이 테스트는 CI에서 돈다.
- `tests/test_prepare_online_release.py` 약 129–137, 151행.
- `tests/test_game_builtin_products.py`: 복사본 되돌아감 시험(`COPY_PATHS`, `assert_runs_from_copy`, 약 92–138, 156, 231–254, 271–309, 348–394, 415–428, 570–575행)을 **새 거부 동작 시험**으로 바꾼다.
  - 설정 없음, 제품 없음, 승인 없음, 회수 → 방 열기가 `BUILTIN_PRODUCT_UNAVAILABLE`.
  - `content_version` 없는 방 → 학생 입장·입장권이 `GAME_ROOM_REOPEN_REQUIRED`, 교사 stop은 됨.
  - 이미 열린 방은 고정 버전 그대로, 회수되면 `GAME_REVOKED`.
- `tests/test_firebase_stage5.py` 약 379–545행: mini-session·mini-score 시험을 지우고, 세 경로가 404인 시험 하나를 둔다.
- `tests/test_firebase_minigame_sdk.js`를 지우고, `.github/workflows/firebase-foundation.yml` 약 45행의 해당 줄도 지운다.
- `tests/run_online_stage2_browser.js` 약 239–265행: mini-scores 부분을 지운다.
- `tests/run_game_sandbox_browser.js`
  - `KNOWN_GAPS` T(약 29–35행)와 복사본 헤더 검사(약 375–376행)를 지운다.
  - 게임 사이트 `/play/...` 복사본을 쓰던 장면(약 243, 280–334행)은 제품 콘텐츠 경로(`run_game_package_browser.js` 방식)로 바꾼다. 그 장면이 다른 시험과 겹치면 지운다.

**fixture로만 쓰는 것**: 복사본 경로가 사라지므로 제품 경로로 바꾸거나, 복사본 전용 장면이면 지운다.
- `run_game_play_shell_browser.js`, `run_firebase_preview.js`, `run_game_execution_browser.js`, `test_cloud_game_console_browser.js`
- `run_game_execution_live.js`: 운영 대상 시험이다. 경로만 고치고 실행하지 않는다.

**운영 읽기 점검** `tests/run_firebase_live.js` 약 7, 36–40행: `/play/<4개>/index.html`을 읽던 부분을 "404여야 한다"로 바꾼다. 실행하지 않는다.

### 6. 문서
- `docs/game-modules/runbooks/builtin-products.md`
  - "제품이 없으면 복사본으로 돈다"를 "제품이 없으면 실행 불가(준비 중)"로 고친다.
  - `--clear-owner`는 되돌림이 아니라 **기본 게임 중지**다. 문제가 있으면 이전 승인 버전으로 되돌리는 방법을 적는다(새 버전 회수 → 이전 승인 버전으로 열림).
  - T5 배포 전 확인 사항을 적는다. `--status`에서 6개 모두 "제품 사용"이어야 한다. 배포하면 복사본으로 열려 있던 방은 다시 열어야 한다.
- `docs/game-modules/runbooks/game-origin-site.md`
  - 게임 사이트에는 이제 `404.html`만 있다.
  - curl 확인 예시(약 112행)를 "앱 `/play/drawer-sort/index.html`은 404"로 바꾼다.
- `docs/game-modules/game-platform-plan-2026-11-15.md` 7장 4번: T5 완료를 한 줄로 적는다.
- `docs/game-modules/tasks/GAME-S0.md`: T 구멍이 닫혔다는 한 줄. 다른 카드(T4, TP, STOP)는 역사 기록이므로 고치지 않는다.
- `cloud/PHASE6_OPERATIONS.md` 약 47행: 복사본 설명이 있으면 고친다.

## 완료 조건 (빠른 확인, 전체 CI는 사용자가 따로 돌린다)
- `git grep -n "game-sdk-cloud\|minigame_service\|mini-score\|mini-session\|STATIC_MODULES" -- cloud scripts tests .github .dockerignore`
  - 남은 줄은 "없어야 한다"고 단언하는 테스트와 LAN 전용 코드뿐이어야 한다. 남은 줄과 이유를 보고한다.
- `python -B scripts/game_origin.py --check` 통과.
- `firebase_prepare` 빌드 성공. 산출물에 `play/`, `games/`, `game_sdk.js`가 없고, 게임 사이트에는 `404.html`만 있다.
- 에뮬레이터 테스트(포트 8085/9150/9099 등이 비어 있는지 먼저 확인)
  - `test_game_builtin_products`, `test_game_sandbox_policy`(skip 0이어야 함)
  - `test_game_tp`, `test_game_products`, `test_game_sdk_bridge`, `test_game_room_stop`
  - `test_game_execution_status`, `test_firebase_foundation`, `test_firebase_stage5`, `test_prepare_online_release`, `test_game_package_e2e`
- Node 테스트: `tests/test_game_gateway.js`, `tests/test_game_hub.js`, `tests/test_game_security.js`(`ws` 모듈 문제로 1개 실패는 환경 문제로 적는다).
- 브라우저: `run_game_package_browser.js`로 게임 저장소 zip 6개(`D:\ThinkGrow-Work\thinkgrow-games\dist\tg-*.zip`) `--click "게임 끝내기"` 통과, `run_game_sandbox_browser.js` 통과.
- LAN 테스트 중 빠르게 도는 것 하나: `tests/test_review_game_regressions.py`. 원본 폴더가 남아 있는지 확인한다.
