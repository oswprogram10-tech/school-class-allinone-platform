# GAME-T4 — 기본 게임 6개를 플랫폼 제품으로 돌리기 (복사본은 되돌아갈 곳으로 남김)

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 7장 T 4번.
앞 작업
- T1~T3: 게임 저장소에 패키지 6개가 있다. `tg-drawer-sort`, `tg-shape-clippers`, `tg-edu-road`, `tg-colorful-lab`, `tg-fraction-blitz`, `tg-word-match`.
- P1·P2: 제품·버전·포인터 설치. TP: 업로드 게임 강한 CSP, 게임 사이트.

## 목표
1. 기본 게임 6개(`drawer-sort`, `shape-clippers`, `edu-road`, `colorful-lab`, `fraction_blitz`, `word_match`)를 플랫폼 제품으로 돌린다.
   - 플랫폼 게시자 계정이 올리고 승인받은 **플랫폼 제품**의 최신 승인 버전이 있으면, 업로드 게임과 같은 길로 띄운다: 입장권 → 콘텐츠 → 게임 사이트 sandbox → SDK 결과.
2. 플랫폼 제품이 아직 없으면(설정 없음, 제품 없음, 승인 버전 없음) **지금 복사본(`/play/**`, `/games/**`)으로 그대로 돌린다.** 운영에서 제품을 올리기 전에 배포해도 아무것도 깨지지 않게 한다.
3. 운영자가 플랫폼 게시자를 정하고 상태를 확인하는 스크립트와 런북을 둔다.
4. 복사본 삭제와 S0의 T 알려진 구멍 닫기는 **이 카드에서 하지 않는다.** 사용자가 운영에 제품 6개를 올린 뒤 다음 카드(T5)에서 한다.

## 지금 상태 (코드로 확인함, `cloud/game_service.py`)
- `BUILTIN_GAMES`
  - 정적 게임 4개는 `student_path: /play/<id>/index.html`.
  - fraction_blitz·word_match는 `/games/<id>/index.html`.
  - 엔진 게임(alley8, donut, pico, edu-runner-3d, eduworld-3d)과 question-quiz는 범위 밖이다.
- 포인터 설치
  - 설치 문서 `gameModules/{id}`에 `storage_layout == PRODUCT_POINTER_LAYOUT`, `product_ref {product_id, follow}`가 있다.
  - `_resolve_pointer`가 최신 승인 버전을 찾는다.
  - 방을 열 때(`start`의 `_execute_start`) 버전을 `room.content_version`에 고정한다.
  - `issue_content_grant`·`serve_module_content`·`_assert_room_not_revoked`·`_sdk_info`가 이 문서를 읽는다.
- 기본 게임은 위 함수들에서 `game_id in BUILTIN_GAMES`로 일찍 빠진다.
  - `issue_content_grant`는 400 `CONTENT_GRANT_UNSUPPORTED`.
  - `_sdk_info`는 SDK 없음.
- 제품 id는 `_product_id(owner_id, source_module_id)`.
- 학생 입장(`cloud/site/game-entry.js`): 목록의 `path`가 `/api/games/`로 시작하면 content-grant를 받아 셸로 띄운다.
- fraction_blitz·word_match의 옛 쿠키 SDK(`game-sdk-cloud.js`, `minigame_service.py`, 교사 "미니게임 점수" 화면)는 복사본 경로에서 계속 쓴다.

## 범위 밖
- `/play/**`, `/games/**` 복사본 파일과 그 Hosting 헤더, `game-sdk-cloud.js`, `minigame_service.py`(T5에서 정리)
- 엔진 게임, question-quiz, 서버 게임
- 게임 저장소
- 교사 마켓의 `builtin-*` 항목 구성(제목·설명·라이브러리 추가/삭제는 그대로)

## 구현 결정

### 1. 플랫폼 제품 설정
- 코드 상수 `BUILTIN_PRODUCT_SOURCES = {"drawer-sort": "tg-drawer-sort", "shape-clippers": "tg-shape-clippers", "edu-road": "tg-edu-road", "colorful-lab": "tg-colorful-lab", "fraction_blitz": "tg-fraction-blitz", "word_match": "tg-word-match"}`.
- 게시자는 Firestore 문서 `gamePlatform/builtinProducts`의 `owner_id`(교사 uid 문자열)다. 함께 `updated_at`·`updated_by`를 둔다.
  - 이 문서는 앱 API로 쓰지 않는다. 아래 스크립트로만 쓴다.
  - Firestore 규칙 파일이 클라이언트 접근을 막는지 확인하고, 막지 않으면 막는 규칙을 더한다(기존 규칙 방식 따름).
- 모듈 함수 `_builtin_product_module(db, game_id)`
  - `game_id`가 `BUILTIN_PRODUCT_SOURCES`에 있을 때만 동작한다.
  - 설정의 owner_id → `_product_id(owner, source)` → 제품 문서에 최신 승인 버전이 있으면 **가상 포인터 설치 문서**를 돌려준다.
    - `{"id": game_id, "status": "installed", "storage_layout": PRODUCT_POINTER_LAYOUT, "product_ref": {"product_id": ..., "follow": "latest"}, "runtime_type": "static", "name": spec 제목, "builtin_product": True}`
    - 그 밖에 기존 함수가 읽는 필드가 있으면 채운다.
  - 아니면 `None`.
  - 읽기 실패(Firestore 오류)는 `None`이 아니라 예외로 올린다. 조용히 복사본으로 바꾸지 않는다.
  - 단, 설정 문서나 제품 문서가 **없는** 것은 `None`이다.
- 같은 요청 안에서 여러 번 부르면 결과를 재사용해도 된다. 프로세스 전역 캐시는 두지 않는다.

### 2. 기본 게임이 제품을 쓸 때 (가상 문서가 있을 때만)
아래 지점에서 `game_id in BUILTIN_GAMES`로 빠지기 전에 `_builtin_product_module`을 먼저 본다. 있으면 포인터 설치처럼 처리한다. 없으면 지금 동작 그대로 둔다.
- **목록과 경로**: 교사 콘솔, 학생 목록(`get_status`·학급 라이브러리 등 약 1291행, 1431행). 경로는 포인터 설치가 내는 것과 같은 `/api/games/<game_id>/…` 형식이다(학생 입장 화면이 content-grant를 받게). `runtime_type`은 `static`.
- **방 열기**(`_execute_start`): 가상 문서의 최신 승인 버전을 `room.content_version`에 고정한다. 트랜잭션 안에서 버전 상태를 읽는 방식은 포인터 설치와 같다.
  - 방이 이미 열려 있는 동안 제품이 생기거나 사라지면, 그 방은 연 때의 방식을 유지한다.
  - 방에 `content_version`이 없으면 복사본 경로로 돈다.
  - 학생 목록 경로도 방의 `content_version` 유무로 정한다. 방이 없을 때(교사 미리보기 등)는 가상 문서 유무로 정한다.
- **입장권**(`issue_content_grant`): 기본 게임이라도 방에 `content_version`이 있으면 발급한다. 입장권에 그 버전을 담는다.
- **콘텐츠**(`serve_module_content`): `gameModules/{game_id}` 대신 가상 문서를 쓴다. 버전 상태는 요청마다 다시 확인한다(S5와 같다).
- **회수**(`_assert_room_not_revoked`): 방의 `content_version`이 승인 상태가 아니면 403 `GAME_REVOKED`. 복사본으로 몰래 되돌아가지 않는다.
- **SDK**(`_sdk_info`): 방의 `content_version` 버전 문서에서 `sdk_major`·`sdk_permissions`를 읽는다. 방이 없거나 고정 버전이 없으면 SDK 없음(지금과 같음).
- 교사 라이브러리 확인(`_require_builtin_in_library`)과 마켓 항목은 그대로 둔다.
- 학생 입장 화면(`game-entry.js`)은 경로가 `/api/games/`면 이미 content-grant를 받는다. fraction_blitz·word_match의 `class_id` 쿼리 붙이기는 `/games/` 경로일 때만 하게 한다(content 경로에 붙지 않게). 셸 `game-play.js`도 같은 조건으로 바꾼다.

### 3. 운영 스크립트 `scripts/builtin_products.py`
- 형태는 `scripts/migrate_game_products.py`를 따른다: 에뮬레이터 기본, 운영은 `GCLOUD_PROJECT`와 `--project-confirm`이 같아야 쓰기 허용, 종료 코드 2.
- `--status`(읽기만): 설정된 owner_id와 게임 6개 각각의 다음을 표로 출력한다.
  - 제품 id, 최신 승인 버전
  - sdk 필드
  - "제품 사용"·"복사본 사용" 판정
- `--set-owner <uid> --project-confirm <project>`
  - uid가 `users`(또는 프로젝트의 교사 계정 컬렉션)에 있는 교사인지 확인한 뒤 설정 문서를 쓴다.
  - 쓰기 전에 지금 값과 바뀔 값을 출력한다.
- `--clear-owner --project-confirm <project>`: 설정을 지운다. 모든 기본 게임이 복사본으로 돌아간다.
- 새 스크립트는 런타임 모듈이 아니므로 `SOURCE_FILES`에 넣지 않는다. 다른 모듈을 import하면 기존 스크립트 방식을 따른다.

### 4. 런북 `docs/game-modules/runbooks/builtin-products.md`
순서는 다음과 같다.
1. 게임 저장소에서 `npm run package -- --all`.
2. 플랫폼 게시자로 쓸 교사 계정으로 zip 6개를 제출한다(공개 여부는 비공개로 충분).
3. 관리자가 검토·승인한다.
4. `--status`로 6개 모두 승인 버전이 보이는지 확인한다.
5. `--set-owner`를 실행한다.
6. 학급에서 게임 하나를 열어 게임 사이트에서 뜨는지 본다.
7. 문제가 있으면 `--clear-owner`로 즉시 복사본으로 돌아간다.

그 밖에 적을 것:
- 게임 사이트 주소가 아직 자리표시자면 콘텐츠가 앱 출처(강한 CSP)에서 뜬다는 것.
- 버전 갱신은 같은 계정으로 새 버전을 제출하고 승인하면 된다는 것.
- 회수하면 그 게임은 열려 있는 방이 막히고, 새 방은 다음 승인 버전 또는 복사본으로 열린다는 것.
- 계획 문서 7장에 T4·T5 구분을 한 줄로 더한다.

## 테스트 `tests/test_game_builtin_products.py`(에뮬레이터 통합 + 가짜 Firestore 단위)
- 설정 없음 → 기본 게임 6개 경로·방·입장권 동작이 지금과 같다(복사본 경로, `CONTENT_GRANT_UNSUPPORTED`).
- 설정 + 승인 버전이 있으면 다음이 차례로 된다.
  - 목록 경로가 `/api/games/drawer-sort/…`이고, 방을 열면 `content_version`이 고정된다.
  - 학생 입장권 → 콘텐츠 200(강한 CSP)
  - play-session의 sdk_major 1 → sdk-result 저장 → 교사 sdk-results
- 승인 버전을 회수하면
  - 열린 방의 콘텐츠·play-session이 403 `GAME_REVOKED`다.
  - 다시 연 방은 복사본 경로다.
- 설정의 owner가 다른 교사의 같은 source id 제품을 가리키지 않는다(다른 교사가 `tg-drawer-sort`를 올려도 쓰이지 않음).
- 방이 열린 뒤 설정을 지워도 그 방은 고정 버전으로 계속 돈다. 새 방은 복사본이다.
- fraction_blitz 제품 경로에는 `class_id` 쿼리가 붙지 않는다(셸·입장 화면 정적 확인 또는 브라우저 확인).
- 스크립트 `--status`, `--set-owner`의 프로젝트 확인 거부(종료 코드 2), 교사 아닌 uid 거부.
- 제품 zip은 테스트 안에서 만든다(게임 저장소에 기대지 않음). `THINKGROW_GAME_PACKAGE`가 있으면 그 zip으로 한 번 더 도는 테스트를 하나 둔다(없으면 skip).

## 완료 조건
- 새 테스트가 통과한다.
- 다음 기존 검사가 그대로 통과한다.
  - 에뮬레이터 포함: `test_game_sandbox_policy`(T 알려진 구멍 2개는 그대로 skip), `test_game_products`, `test_game_sdk_bridge`, `test_game_tp`, `test_game_room_stop`, `test_game_package_e2e`
  - `test_firebase_minigame_sdk.js` 등 미니게임 테스트, R07, F05
  - `run_firebase_preview.js`, `run_game_sandbox_browser.js`, `run_game_play_shell_browser.js`
- 새 `cloud/*.py` 모듈은 만들지 않는다.

## 작업 규칙
- 커밋 두 개로 나눈다.
  1. 1·2번과 그 테스트
  2. 3·4번(스크립트·런북·계획 문서)과 그 테스트. 이 카드는 첫 커밋에 넣는다.
- 테스트 실행: `PYTHONUTF8=1 python -B -m unittest discover -s tests -p <파일>.py`
- 에뮬레이터: `npx --no-install firebase emulators:exec --config cloud/firebase.json --project demo-think-grow --only auth,firestore,storage --non-interactive "<명령>"`
  - 포트가 쓰이고 있으면 기다렸다 다시 시도한다. 그래도 막히면 포트만 바꾼 임시 설정 파일을 `cloud/`에 두고, 끝나면 지운다.
- 커밋 작성자·커미터: `oswprogram10-tech` / `252700324+oswprogram10-tech@users.noreply.github.com`
  - 환경변수 `GIT_AUTHOR_*`·`GIT_COMMITTER_*`로 준다.
  - 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`를 넣는다.
- 푸시·병합·브랜치 전환·`git stash` 금지.
