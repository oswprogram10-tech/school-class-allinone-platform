# 교실 PC판 삭제와 설치판 재개 계획 (2026-12-09)

- 기준: `main` `b7764a04`(PR #208, D3B-1~5 병합·배포 뒤). 설치판 저장소 `thinkgrow-offline-app` `main` `78eeff8`(2026-11-07, 그 뒤 커밋 없음).
- 이 문서는 **계획뿐**이다. 코드·GitHub 릴리스·배포는 아직 아무것도 바꾸지 않았다.
- 브랜치 `task/LAN-REMOVE-plan`(작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-LANRM`, 문서 폴더만 받은 가벼운 폴더).

## 0. 한눈에

| 묶음 | 카드 | 하는 일 | 크기 |
|---|---|---|---|
| 교실 PC판 삭제 | LANRM-1 | 온라인 빌드가 `서버/`·LAN 원본 없이 돌게 떼기(결과 그대로) | S |
| | LANRM-2a | 게임 서명 도우미·`ws`를 시험 쪽으로 옮기기 | S |
| | LANRM-2b | 온라인 화면 브라우저 실행기를 LAN 서버 대신 온라인 구성으로 | L |
| | LANRM-3 | 교실 PC판 코드·시험·도구·CI 단계 지우기 | M |
| | LANRM-4 | Hosting의 옛 LAN 화면·`게임_서버/` 지우기(온라인 결과가 바뀌는 유일한 카드) | M |
| | LANRM-3b | 온라인 게임 서비스의 옛 설치형 호환 검사·승인 인증서 지우기(사용자 답 Q14, API·Hosting 바뀜) | M |
| | LANRM-R | GitHub 릴리스 v2.0·v3.1, 태그 v4.1(원격·로컬) 지우기(LANRM-3 병합 뒤, 직전에 한 번 더 확인) | — |
| | LANRM-5 | 원본 폴더 영문화(D3B-8), 삭제 묶음에 포함(사용자 답 Q4) | L |
| | LANRM-6 | 안내 문서 정리 | S |
| 설치판 재개 | OFF-0~6 | 아래 5절 | — |

카드마다 PR 하나. 차례는 7-2(OpenCode로 동시에 3개 이상).

## 1. 정한 것

- 2026-12-09 사용자 결정: 교실 PC판(LAN판)은 코드와 GitHub 공개 릴리스(v2.0·v3.1)·태그 v4.1까지 모두 지운다. 새 판은 이미 있는 설치판(교사 Windows, 학생 Windows/Android 앱, 서버 `thinkgrow-offline-api`)을 이어서 만든다.
- 그래서 "교실에서 교사 PC가 학생을 받는 기능"은 `서버/`(파이썬 LAN 서버)가 아니라 **설치판 교사 앱의 '교실 수신'**(설치판 문서 `submission-delivery-design-2026-11-04.md` 2차 "교실 relay")으로 다시 만드는 것을 추천한다(질문 Q7). `서버/` 코드는 옮기지 않는다.
- 온라인판은 지금처럼 `cloud/`(Cloud Run) + Hosting이다. 온라인 서버(`cloud/`)는 `서버/`를 **불러오지 않는다**(Docker 이미지가 `cloud/`와 `version.json`만 복사, `cloud/local_compat.py` 첫머리 "The cloud image cannot import 서버/"). 주석과 대조 시험에만 이름이 나온다.

## 2. 조사 결과 — 무엇이 교실 PC판이고 무엇이 온라인과 같이 쓰는가

### 2-1. 교실 PC판 전용(지움)

| 위치 | 내용 |
|---|---|
| `서버/` (추적 파일 77개, `installed_modules/` 21개 포함) | 파이썬 LAN 서버 `start_server.py`, 에세이·탐구·게임·투표 서비스, 교실 TLS, 문서 6개(`ESSAY_*.md`, `GAME_HUB_OPERATIONS.md`, `FILE_CLEANUP.md`, `CURRICULUM_3_0.md`, `FOUNDATION_3_0.md`) |
| 맨 위 `launch.py`, `START.bat` | 교실 PC판 실행기 |
| `scripts/build_release.py`, `scripts/publish_release.py` | 학교 배포 ZIP 만들기, GitHub 릴리스 올리기 |
| `.gitattributes` 1줄 | `START.bat text eol=crlf` |
| `.github/workflows/essay-regression.yml` | `publish_release` 작업 전체(v2.0·3.0·3.1일 때 릴리스 올림), "Build committed runtime…"·"Keep tested deployment package" 단계, pico·vote·edu-runner npm 설치와 "Runner HTTP and Socket.IO regression", 교실 TLS 통합 단계, 출시 정보(`release_version`) 읽기 |
| `교사용_프로그램/` LAN 화면 | `index.html`(옛 "실시간 학급 운영 대시보드"), `교사용_프로그램.html`(이동 쪽지), `vote/`(Express), `edu-runner-3d/`, `pico/`, `alley8/`, `donut/`, `local-marketplace.*`, `game-content.*`, `game-hub.*`, `Code.gs` — 정확한 목록은 2-4 |
| `학생용_프로그램/` LAN 화면 | `index.html`("예전 학급·게임 화면"), `학생용_프로그램.html`, `pico/`, `alley8/`, `donut/`, `game-content.*` — 정확한 목록은 2-4 |
| 온라인의 "교실 PC판 → 온라인 옮기기" | `cloud/direct_migration*.py`, `학생용_프로그램/direct-migration-ui.js`, `서버/direct_migration.py`. LAN판이 없어지면 옮겨 올 곳이 없다 → 질문 Q5 |

### 2-2. 온라인과 같이 쓰는 것(남기고 옮김)

| 위치 | 왜 남기나 | 할 일 |
|---|---|---|
| `서버/essay_bundle_manifest.py` | `scripts/firebase_prepare.py` 13줄이 `from 서버.essay_bundle_manifest import essay_script_paths`로 불러 온라인 `essay-app.js` 순서를 만든다 | LANRM-1에서 `scripts/essay_bundle_manifest.py`로 옮김 |
| `게임_서버/game_gateway.js` | `firebase_prepare.py` 429줄이 온라인 `/game-gateway.js`로 올림(단, 온라인에서 불러오는 곳 없음) | LANRM-4에서 내보내기와 함께 지움(2-5) |
| `교사용_프로그램/` 공용 | `essay.html`, `inquiry.*`, `paper-card-scan*`, `qrcode.min.js`(온라인 `cloud-games.html`·`vote.html`·`game-content-teacher.html`도 씀), `vendor/barcode-detector/`, `README.md` | 남김 |
| `학생용_프로그램/` 공용 | 에세이 화면 스크립트 전부(교사 화면도 이 폴더 스크립트를 씀), `student-page.js`(온라인 `apps.html`·`notifications.html`도 씀), `anonymous-display.html`(온라인 익명 표시 링크), `sw.js`, `vendor/` 등 | 남김 |
| `version.json` | Cloud Run 이미지가 복사(`cloud/Dockerfile` 47줄, `firebase_deploy.py` `SOURCE_FILES`) | 남김. 값(`"정식 버전 2.1"`)은 LAN 출시 이름이라 질문 Q6 |
| 루트 `requirements.txt`(`cryptography`) | 변환기 이미지(`cloud/Dockerfile.converter-controller`)가 복사, CI가 설치 | 남김 |
| `cloud/site/offline-register.*`, `downloads.*`, `/api/offline/**` | **설치판** 기기 등록·다운로드 화면이다(교실 PC판 아님) | 남김 |

### 2-3. `서버/`를 쓰는 시험·도구

조사: 추적 시험 파일 약 415개 중 84개가 `서버`·`launch.py`·`start_server`를 직접 부르고, 게임 서명 도우미 때문에 **간접으로 깨지는 시험이 약 14개** 더 있다.

**2-3a. 지움 — 교실 PC판만 시험함**
- 도우미: `tests/device_server.py`, `game_test_isolation.js`, `browser_fixture_server.js`+`test_browser_fixture_server.js`(LANRM-2에서 옮긴 실행기가 쓰지 않으면), `golden_*_local.py` 6개 + `golden_game_gateway_relay.py`, `golden_start_server_post.py`, 그 고정 자료 `tests/fixtures/*_local_golden_4_5.json` 등 7개.
- 대조 기록 시험: `test_essay_api_local_golden`, `test_game_api_local_golden`, `test_game_gateway_relay_golden`, `test_inquiry_api_local_golden`, `test_learning_analysis_local_golden`, `test_retention_deletion_local_golden`, `test_start_server_post_golden`.
- LAN 서버·꾸러미: `test_classroom_server`, `test_http_listener`, `test_http_response_disconnect`, `test_tls_integration`, `test_vote_service`, `test_unified_hub`, `test_file_cleanup`, `test_edu_runner_build_copy`, `test_release`.
- LAN 에세이(SQLite): `test_ai_accounts`, `test_essay_curriculum`, `test_essay_extensions`, `test_essay_foundation`, `test_essay_operations`, `test_essay_polish`, `test_essay_setup`, `test_essay_stage2`·`3`·`4`, `test_essay_store`, `test_essay_workflow`, `test_schedule_entries`, `test_teacher_readiness`, `test_retention_preview_matches_deletion_local`, `test_inquiry_subject_local`, `test_inquiry_workflow`, `test_learning_analysis_local`, `test_game_content_local`.
- LAN 게임: `test_class_signals`, `test_game_results`, `test_game_supervisor`, `test_game_manifest`, `test_game_registry`, `test_game_installer_phase4`, `test_game_migration_phase5`, `test_game_verification_phase6`, `test_game_runtime`.
- JS: `test_game_security.js`, `test_pico_phase2.js`, `test_vote_socket.js`, `test_game_hub.js`, `test_game_gateway.js`, `run_game_hub_browser.js`, `run_game_stack.js`.
- 화면 사진 도구(CI 밖) 17개: `device_server.py`를 띄우는 `capture_backlog_y1~3`, `capture_cross_screen_*`, `capture_prod_bugfix_a`, `capture_ui_screens*`, `capture_z1~z7`. (`capture_public_screens*`는 LAN 아님, 남김)

**2-3b. 옮김 — 온라인에 필요한 것을 `서버/`를 거쳐 시험함**
- 게임 꾸러미 서명: `tests/game_emulator_fixture.py` 26줄, `test_firebase_game_sharing.py`, `test_firebase_stage5.py`, `test_game_sdk_bridge.py`, `test_game_tp.py`가 `서버.game_crypto`의 `create_package_signature`·`ed25519_publickey`를 씀. 이 도우미를 거쳐 `test_firebase_game_submissions`, `test_game_builtin_products`, `test_game_products`, `test_game_package_e2e`, `test_game_sandbox_policy`, `test_game_room_stop`, `test_game_room_join_code`, `test_game_scanning`, `test_engine_games_removed`, `test_game_sdk_content`, `test_game_share_publish_golden`도 깨짐. → 시험 전용 `tests/game_signing.py`로 두 함수를 옮김(`cloud/`에는 서명기가 없음).
- 에세이 묶음 순서: `test_essay_assets.py`, `test_essay_dashboard_split.js`, `test_essay_screen_split.js`, `test_app_dialog.js` → LANRM-1.
- 브라우저 실행기: `run_browser_35.js`, `run_foundation_browser.js`, `run_curriculum_browser.js`, `run_paper_card_qr_fallback.js`가 `device_server.py`로 **온라인에도 나가는** `essay.html` 등을 띄움 → `run_firebase_preview.js`처럼 `cloud.api_server --static-root <Hosting 빌드>` + 에뮬레이터로. `run_foundation_browser.js`의 LAN 복구·토큰 확인 부분은 지움.
- `ws` 빌려 쓰기: `run_server_game_browser.js`, `run_server_game_lifecycle_browser.js`, `test_server_game_gateway.js`가 `교사용_프로그램/pico/node_modules/ws`를 씀 → `cloud/node_modules/ws`(이미 있음)로.
- 설치판 호환 대조: `test_local_compat_parity.py`, `test_market_certificate.py`. 온라인 쪽 `cloud/local_compat.py`·`market_certificate.py`는 `game_service*.py`가 씀 → 질문 Q14.
- `test_direct_migration.py`, `scripts/test_direct_migration_local.py` → 질문 Q5.

**2-3c. 고침 — 대부분 온라인이고 LAN 부분만 자름**
- LAN 시험 묶음(class)만 지움: `test_ai_authoring`, `test_class_update`, `test_classroom_toolkit`, `test_growth_timeline`, `test_help_request_queue`, `test_inquiry_shared_notes_concurrency`, `test_tasks_announcements`, `test_jigsaw_inquiry`, `test_student_number_unique`, `test_observation_input`.
- LAN 대조 절반만 지움: `test_authoring_items`, `test_inquiry_subject_lists`, `test_curriculum_example`, `test_essay_question_types`(`cloud.question_types`로), `test_question_package_sharing`, `test_review_regressions`, `test_review_game_regressions`, `test_unused_cleanup_2_3a`.
- 한두 줄: `test_game_execution_status`(91~96, 134), `test_game_scanning` 370, `test_build_patch_anchors` 10, `test_vendor_barcode_detector` 36~39, `test_loading_feel.js` 46~51, `test_app_dialog.js` 315·326, `test_prepare_online_release` 19·25, `test_firebase_build_source` 33·55(해가 없는 "없어야 함" 검사, 정리만).

**2-3d. 도구(`scripts/`)**
- 지움: `build_release.py`, `publish_release.py`.
- 고침: `firebase_prepare.py`(13줄 묶음 순서, 346~364줄 LAN 제외 규칙, 383~385줄 투표·게임 관제실 대체, 429줄 `game-gateway.js`), `prepare_online_release.py`(57·80~81·114·389줄), `firebase_baseline.py`(14·26·33·66줄), `online_stage2_regression.py` 48줄(`RUN_CLASSROOM_TLS_INTEGRATION`), `firebase_emulator_smoke.py` 407줄(지워도 되는 사생활 검사).
- 관계없음: `firebase_deploy.py` 등의 "release"는 Firebase Hosting 출시이지 GitHub 릴리스가 아니다. 이 PC에 따로 "로컬 CI" 스크립트는 없다(`scripts/ci/`에는 `apt_install.sh`뿐).
- 설치판 저장소: `release/bridge.json` 11·27줄의 `게임_서버/`·`서버/` 분류 규칙만 쓸모없어짐(OFF-0에서 정리).

### 2-4. Hosting에 올라가는 LAN 전용 화면

- 빌드 규칙(`firebase_prepare.py` `web_files`): 두 역할 폴더의 웹 파일은 다 올라가고, `vote/`·`edu-runner-3d/`·`game-content.*`·`local-marketplace.*`·`<폴더이름>.html`만 뺀다. `server.js`·`package*.json`·`manifest.json`·`Code.gs`는 원래 안 올라간다.
- **올라가지만 LAN 화면에서만 닿는 것(지울 후보)**
  - 교사: `index.html`, `game-hub.js`, `game-hub.css`, `alley8/`(index·js·css), `donut/`(teacher·student.html, `qrcode.min.js`), `pico/`(dashboard·studio.html, `studio/index.html`).
  - 학생: `index.html`, `student-legacy.css`(`index.html`만 씀), `alley8/`, `donut/`, `pico/`.
- **조심할 것**
  - 온라인 `/teacher/vote.html`·`/teacher/game-hub.html`은 LAN 원본 `교사용_프로그램/vote.html`·`game-hub.html`이 **있어야만** 만들어진다(383~385줄이 그 자리에 `cloud/site/vote.html`·`cloud-games.html`을 넣음). 온라인 화면이 이 두 주소를 쓴다(`학생용_프로그램/essay.js` 241줄 `vote.html`, `paper-card-scan.html` 71줄 `game-hub.html`). → LANRM-1에서 원본 파일 없이도 만들어지게 바꾼다.
  - `class-game-signal.js`(학생 묶음, "계획 3.3")는 `/api/games/signal`을 묻는데 온라인 API에는 이 경로가 없다. 온라인에서 실제로 요청을 보내는지 LANRM-4에서 확인하고 묶음에서 뺀다.
  - `direct-migration-ui.js`(`essay.js` 3375줄이 불러옴) → 질문 Q5.
- **온라인에서 쓰므로 남김**: `anonymous-display.html`, `교사용_프로그램/qrcode.min.js`(교사 묶음·`cloud-games.html`·`vote.html`·`paper-card-scan.html`), `student-page.js`·`student-tile.css`(`inquiry.html`·`video-activity.html`·`game-entry.html`, `cloud/site/apps.html`·`notifications.html`), `sw.js`, `meadow-*`, `korean-holidays.json`, `vendor/`.
- 온라인 어디서도 `/teacher/index.html`·`/student/index.html`로 가는 링크는 없다. `/teacher`·`/student`는 이미 `essay.html`로 넘어간다.

### 2-5. `게임_서버/`

- `game_gateway.js`는 온라인 `/game-gateway.js`로 올라가지만(`firebase_prepare.py` 429줄, `prepare_online_release.py` 114줄) **온라인에서 불러오는 곳이 없다**(`cloud/`·`cloud/site/` 검색 0건). LAN 서버만 넣어 줬다(`서버/start_server.py` 413줄). 서버형 게임 분리(V15) 뒤로 쓰이지 않는 것으로 보인다.
- `games/`·`source_games/`는 `test_game_scanning.py` 370줄이 "오탐 없는지" 검사 자료로, `test_build_patch_anchors.py` 10줄이 복사 대상으로 쓴다. 게임 원본은 이미 `thinkgrow-games` 저장소에 있다.
- 결론: LANRM-4에서 폴더째 지우고(질문 Q13), `/game-gateway.js`도 Hosting에서 뺀다. 두 시험은 그 줄만 고친다.

### 2-6. GitHub 릴리스·태그

- 원격 태그: `v2.0` → `f52add63`, `v3.1` → `3fb2ebfa`, `v4.1`(주석 태그 `4d09669d`, 커밋 `0da75a91`). 로컬에도 같은 세 태그가 있다.
- 릴리스 v2.0·v3.1은 `publish_release` 작업이 올린 학교 배포 ZIP이다. v4.1은 태그만 있다(사용자 말 기준; 지우기 직전에 GitHub 화면에서 다시 확인).
- 온라인 화면·위키·`cloud/site`에는 이 릴리스로 가는 링크가 **없다**(`releases/download`·`releases/tag` 검색 0건, 실험 폴더의 남의 저장소 링크만 있음).
- 주의: `publish_release` 작업이 남아 있으면 `version.json`이 2.0·3.0·3.1일 때 다시 릴리스를 만든다. 그래서 **LANRM-3(작업 삭제)이 병합된 뒤** 지운다.

## 3. 삭제 카드

공통 규칙(모든 LANRM 카드, 7절 사용자 답 반영):
- **구현은 OpenCode 세션 여러 개, 조율·검수는 Opus**(사용자 답 Q1). Opus가 카드마다 작업 폴더·브랜치·프롬프트를 만들고 터미널에서 `opencode run`으로 띄운 뒤, 끝나면 `/review-task`로 검수한다. **동시에 3개 이상**(사용자 답). 파일이 겹치는 카드는 같은 차례에 띄우지 않는다(7-2 차례표).
- **카드마다 브랜치·PR 하나**(사용자 답 Q2): 브랜치 `task/LANRM-<번호>`, 앞 카드가 `main`에 병합된 뒤 그 `main`에서 갈라짐. 작업 폴더는 카드마다 `D:\ThinkGrow-Work\thinkgrow-school-apply-LANRM<번호>`(지금의 `-LANRM` 폴더는 이 계획 문서용).
- 커밋 이메일 `252700324+oswprogram10-tech@users.noreply.github.com`(이 저장소는 로컬 설정에 이미 있음), 끝에 Co-Authored-By 줄. OpenCode 프롬프트에도 적는다.
- 카드마다 확인: `python -B scripts/firebase_prepare.py`가 성공하고, 고친·지운 것과 관계된 시험만 돌린다(전체 CI는 이 PC에서 돌리지 않음). PR의 GitHub CI 두 개(`Classroom and essay regression`, `Firebase foundation`)가 통과해야 병합. 푸시는 사용자가 말할 때.
- **Hosting 결과 비교**: LANRM-1~3(2a·2b 포함)은 `dist/firebase/hosting`의 파일 목록과 내용 해시가 카드 전과 **같아야** 한다(온라인에 아무 변화 없음). LANRM-4만 정해진 파일이 빠진다.
- 건드리지 말 것: `cloud/` 서버 동작(LANRM-3b 제외), 배포, 푸시(사용자가 말할 때만), `.env`·키·DB·학생/교사 기록 파일, `D:\ThinkGrow-Work\thinkgrow-platform-integration`.

### LANRM-1 온라인 빌드를 `서버/`·LAN 원본에서 떼기 (S) — 첫 카드

- **목표**: `서버/`와 LAN 화면 원본을 지워도 온라인 빌드가 그대로 돌게 한다. 이 카드에서 온라인 결과는 **한 바이트도 바뀌지 않는다**.
- **고칠 것**
  1. `서버/essay_bundle_manifest.py` → `scripts/essay_bundle_manifest.py`로 `git mv`. 첫머리 설명에서 LAN 서버 문장을 빼고 "온라인 Hosting 빌드의 `essay-app.js` 순서"로 고친다. 목록 내용은 그대로.
  2. 그 자리 `서버/essay_bundle_manifest.py`에는 `from scripts.essay_bundle_manifest import *  # LANRM-3에서 지움` 한 줄짜리 호환 파일을 둔다(LANRM-3 전까지 `서버/start_server.py`와 LAN 시험이 계속 돌게).
  3. `scripts/firebase_prepare.py` 13줄 → `from scripts.essay_bundle_manifest import essay_script_paths`.
  4. `firebase_prepare.py` 383~385줄: `teacher/vote.html`(← `cloud/site/vote.html`)과 `teacher/game-hub.html`(← `cloud/site/cloud-games.html`)을 **원본 루프 밖에서 직접** 넣는다(원본 `교사용_프로그램/vote.html`·`game-hub.html`이 있든 없든). 루프 안에서는 그 두 원본을 건너뛴다. `canonical_cloud_page`·`ascii_role_paths`를 지금과 같은 순서로 거치게 해 결과가 같게.
  5. 묶음 목록을 읽는 시험: `tests/test_app_dialog.js` 315줄, `tests/test_essay_dashboard_split.js` 17·36줄, `tests/test_essay_screen_split.js` 131줄 → 새 경로. `tests/test_essay_assets.py`의 LAN·온라인 순서 비교(`test_online_bundle_starts_with_the_same_script_order_as_the_lan_bundle`)는 LAN 쪽이 사라지므로 지우고, 온라인 묶음 순서 시험만 새 경로로 남긴다(LAN 요청 `request('/교사용_프로그램/essay-app.js')`를 쓰는 다른 시험이 있으면 `scripts.firebase_prepare.essay_bundle`로).
  6. `README.md` 105·111줄 표의 경로.
  7. 원본 js 7개(`학생용_프로그램/essay-dashboard.js` 등)의 **주석** 속 `서버/essay_bundle_manifest.py`는 고치지 않는다(고치면 Hosting 결과가 바뀜). LANRM-5에서 함께 고친다.
- **완료 조건**: 카드 전·후로 `python -B scripts/firebase_prepare.py`를 돌려 `dist/firebase/hosting`·`dist/firebase/games-hosting`의 파일 목록과 모든 파일 SHA-256이 같다(비교 결과를 보고서에). `git grep -n "서버\.essay_bundle_manifest"`가 `docs/`·호환 파일 밖에서 0건. `node --test tests/test_app_dialog.js tests/test_essay_dashboard_split.js tests/test_essay_screen_split.js`, `python -B -m unittest tests.test_essay_assets tests.test_firebase_build_source tests.test_prepare_online_release` 통과.
- **건드리지 말 것**: `서버/`의 다른 파일, 원본 화면 파일, `cloud/`, 시험 삭제(LANRM-3).

### LANRM-2a 게임 서명 도우미·`ws` 옮기기 (S)

- **목표**: 온라인 게임 시험이 `서버/`·pico 폴더 없이 돈다.
- **고칠 것**: `서버/game_crypto.py`의 `ed25519_publickey`(37줄~)·`create_package_signature`(114줄~)와 그 둘이 쓰는 내부 함수만 시험 전용 `tests/game_signing.py`로 복사(출처 주석). `tests/game_emulator_fixture.py` 26줄, `test_firebase_game_sharing.py` 21·40줄, `test_firebase_stage5.py` 47줄, `test_game_sdk_bridge.py` 43줄, `test_game_tp.py` 29줄의 import를 바꾼다. `run_server_game_browser.js` 6줄, `run_server_game_lifecycle_browser.js` 8줄, `test_server_game_gateway.js` 5줄의 `ws`를 `cloud/node_modules/ws`로(CI가 이 시험을 돌리는 곳에 `npm ci --prefix cloud`가 있는지 확인, 없으면 단계 추가).
- **완료 조건**: 2-3b의 게임 시험 약 20개가 통과하고, 그 파일들에서 `서버`·`pico/node_modules` 검색 0건. Hosting 결과 그대로.

### LANRM-2b 브라우저 실행기를 온라인 구성으로 (L)

- **목표**: 온라인에 나가는 화면(`essay.html` 두 역할, 교육과정, 종이 카드 QR)을 시험하는 실행기가 `device_server.py`(LAN 서버) 대신 온라인 구성으로 돈다.
- **고칠 것**: `run_browser_35.js`(97줄), `run_curriculum_browser.js`(15줄), `run_paper_card_qr_fallback.js`(64줄), `run_foundation_browser.js`(60줄)를 `run_firebase_preview.js`·`tests/local_demo_api_server.py`가 쓰는 방식(`cloud.api_server --static-root dist/firebase/hosting` + 에뮬레이터)으로. 화면 주소는 `/teacher/…`·`/student/…`. `run_foundation_browser.js` 중 LAN 복구·LAN 토큰 확인은 지운다(온라인 기능만 남김). 합성 자료만 쓴다.
- **완료 조건**: 네 실행기가 이 PC에서 한 번씩 통과(무거우니 하나씩), `device_server`·`서버` 검색 0건. 35개 브라우저 실행기는 GitHub CI에서 최종 확인.
- **주의**: 이 카드가 가장 크다. 실행기마다 커밋을 나누고, 막히면 그 실행기만 질문으로 남긴다.

### LANRM-3 교실 PC판 코드·시험·도구·CI 지우기 (M)

- **지울 것**: `서버/` 전부(호환 파일 포함), `launch.py`, `START.bat`, `scripts/build_release.py`, `scripts/publish_release.py`, 2-3a의 시험·도우미·고정 자료·화면 사진 도구, Q5가 "지움"이면 `cloud/direct_migration.py`·`direct_migration_routes.py`와 그 시험·`scripts/test_direct_migration_local.py`(학생 화면 `direct-migration-ui.js`는 LANRM-4).
- **고칠 것**: 2-3c의 시험, 2-3d의 도구, `.gitattributes`의 `START.bat` 줄, `version.json`(Q6), `.github/workflows/essay-regression.yml`(출시 정보 읽기, pico·vote·edu-runner `npm ci`와 "Runner HTTP and Socket.IO regression", `node --test` 목록의 `test_game_security.js`·`test_game_hub.js`·`test_game_gateway.js`, TLS 통합 단계, `run_game_hub_browser`·`run_game_stack` 단계, `build_release` 두 단계, `publish_release` 작업 전체), `firebase-foundation.yml` 49줄의 `test_game_gateway.js`. `.gitignore`의 `서버/` 항목. `cloud/*.py` 주석의 `서버/` 언급(동작은 그대로).
- **완료 조건**: `git grep -n -E "(from|import) 서버|서버/start_server|launch\.py|START\.bat|build_release|publish_release"`가 `docs/`·`wiki/`·`experiments/` 밖에서 0건. `python -B -m unittest discover -s tests -p "test_*.py"`를 이 PC에서 돌리지 않고, 고친·남은 시험 중 관계된 것만 돌린 뒤 PR에서 GitHub CI로 확인. Hosting 결과 그대로.

### LANRM-4 Hosting의 교실 PC판 옛 화면·`게임_서버/` 지우기 (M)

- **지울 것**: 2-4 "지울 후보"와 `교사용_프로그램/`의 `index.html`·`교사용_프로그램.html`·`vote.html`·`vote/`·`edu-runner-3d/`·`pico/`·`alley8/`·`donut/`·`local-marketplace.*`·`game-content.*`·`game-hub.*`·`Code.gs`, `학생용_프로그램/`의 `index.html`·`학생용_프로그램.html`·`student-legacy.css`·`pico/`·`alley8/`·`donut/`·`game-content.*`, `게임_서버/`(Q13), `/game-gateway.js` 내보내기, `firebase_prepare.py`·`prepare_online_release.py`의 쓸모없어진 제외 규칙. `class-game-signal.js`는 온라인에서 쓰이지 않음을 확인하고 묶음 목록·파일에서 뺀다. Q5가 "지움"이면 `direct-migration-ui.js`와 `essay.js`의 그 부분.
- **넘기기**(Q3): `firebase.production.json`·`cloud/firebase.json`에 `/teacher/index.html`→`/teacher/essay.html`, `/student/index.html`→`/student/essay.html` 302.
- **고칠 것**: `test_game_scanning.py` 370줄·`test_build_patch_anchors.py` 10줄(게임 폴더 대신 시험 자료), 남은 시험 중 지운 화면을 읽던 줄. `README.md`의 교사·학생 폴더 설명.
- **완료 조건**: Hosting 결과에서 빠진 파일 목록이 이 카드의 목록과 **정확히** 같다(그 밖의 차이 0). 나머지는 LANRM-1과 같은 비교. `run_firebase_preview.js` 한 번 통과.
- **배포 때 주의**: 이 카드가 배포되면 위 주소가 실제 사이트에서 사라진다. 배포 전 "실제 사이트 파일 목록 비교"에서 이 파일들이 "실제에만 있음"으로 나오는 것은 정상이다.

### LANRM-3b 온라인 게임 서비스의 옛 설치형 호환 검사·승인 인증서 지우기 (M, 사용자 답 Q14)

- **목표**: 옛 설치형(LAN) 게임 설치기와 맞추려고 온라인이 하던 일을 없앤다. 새 설치판은 정적 게임을 `cloud/offline_roles.py`가 따로 서명해 주므로 이것이 필요 없다.
- **지울 것**: `cloud/local_compat.py`, `cloud/market_certificate.py`, 시험 `test_local_compat_parity.py`·`test_market_certificate.py`, `scripts/firebase_deploy.py` `SOURCE_FILES`와 `.dockerignore` 46·47줄의 두 파일.
- **고칠 것**: `cloud/game_service.py` 44·45줄, `game_service_shares.py`(20·53·390줄), `game_service_submissions.py`(20·21·159·179·231·355·544·596·643줄 — 승인 인증서 발급 `approval_certificate` 포함), `marketplace_search.py` 64줄, 화면 `cloud/site/marketplace.js`·`cloud-games.js`의 호환 표시, 시험 `test_firebase_game_submissions.py`·`test_game_service_split.py`·`test_marketplace.py`의 해당 기대값. **이미 저장된 문서의 `local_compat`·`approval_certificate` 필드는 지우지 않고 읽을 때 무시**한다(데이터 변경 없음).
- **사용자에게 따로 물을 것(카드 끝에)**: 운영 환경변수 `THINKGROW_MARKET_CERT_SEED`·`THINKGROW_MARKET_CERT_KEY_ID`와 그 비밀값을 Cloud Run·Secret Manager에서 빼는 일은 운영 변경이라 이 카드에서 하지 않는다.
- **완료 조건**: `git grep -n -E "local_compat|market_certificate|approval_certificate"`가 `docs/`·옛 기록 밖에서 0건(필드 무시 코드의 주석 제외). 게임 제출·나눔·마켓 검색 시험 통과, `python -B -m unittest tests.test_prepare_online_release`(이미지 파일 목록 검사) 통과. Hosting 결과는 `marketplace.js`·`cloud-games.js`만 바뀜.
- **배포 때 주의**: API와 Hosting이 함께 바뀐다(API 먼저, 그다음 Hosting).

### LANRM-R GitHub 릴리스·태그 지우기 (PR 병합 뒤)

- 순서: (1) PR 병합으로 `publish_release` 작업이 없어진 것을 확인 → (2) GitHub 화면에서 릴리스 v2.0·v3.1의 이름·첨부 파일 이름·크기, 태그 v4.1을 읽어 **사용자에게 한 번 더 말하고 "되돌릴 수 없음"을 확인받음** → (3) 릴리스 2개 삭제(내장 브라우저, GitHub 로그인 상태; 이 PC에는 `gh`가 없음) → (4) 원격 태그 3개 삭제 `git push origin :refs/tags/v2.0 :refs/tags/v3.1 :refs/tags/v4.1` → (5) 로컬 태그 삭제(Q12).
- 릴리스를 지워도 태그는 남으므로 (4)를 따로 한다. 태그를 지워도 커밋은 `main` 기록에 남는다.

### LANRM-5 원본 폴더 영문화 (D3B-8, L) — 삭제 묶음에 포함, LANRM-4 병합 뒤

- `git mv 교사용_프로그램 teacher`, `git mv 학생용_프로그램 student`, 참조 고치기, `firebase_prepare.py`의 `ROLE_EXPORT`·`ascii_role_paths` 바꿔 쓰기와 `check_no_old_role_names` 정리, 원본 js 주석의 옛 경로. D3B-4의 옛 서비스 워커 정리 코드와 Hosting의 옛 한글 경로 넘기기는 **남긴다**(D3B-6 301 전환 때 함께 정리).
- LAN판이 없어진 뒤라 D3B 계획의 "971곳" 중 LAN 몫이 빠져 줄어든다. 시작 전에 다시 센다.
- 완료 조건: Hosting 결과가 LANRM-4 뒤와 같다(파일 이름·내용 모두). GitHub CI 통과.

### LANRM-6 안내 문서 정리 (S)

- `README.md`를 온라인판 기준으로 다시 씀(교실 PC판 실행법 삭제), `AGENTS.md` 확인, `docs/offline-app/README.md`·`feature-matrix.md`의 LAN 재사용 근거 표시("`서버/` 삭제됨, 기록은 git에"), `wiki/notes/W3.md`·`W5.md`의 설치판 언급 확인, `docs/design/d3b-ascii-role-paths-plan-2026-12-08.md` D3B-8 상태. 기억 파일 갱신.

## 4. 설치판 현황 (2026-12-09)

### 4-1. 지금 있는 것

- 저장소 `thinkgrow-offline-app`(원격 `oswprogram10-tech/thinkgrow-offline-app`), 마지막 커밋 `78eeff8`(11-07 "수업 준비가 거절된 이유를 학생 앱에 표시"). 병합 안 된 브랜치·작업 폴더 없음.
- 구성: Tauri 앱 3개(`apps/teacher`·`student`·`parent`, 앱 ID `com.thinkgrow.offline.*`), 공용 화면 `apps/shared-ui`, Rust `crates/offline-core`(계정별 암호화 SQLite, 고정 제출본, 보낼 목록, 받은 확인), `crates/native-vault`(Windows DPAPI, Android·iOS 보호 저장소), 전송 계약 `contracts/*.schema.json`.
- 된 일(문서 기준): 기기 등록(온라인 `offline-register.html`에서 코드 → 앱), PIN 잠금·보호 백업·복원, 학생 서명 텍스트 수업 7유형 준비·작성·자동 저장·복원, 학생 제출 온라인 직접 전송(OFF-SUB-01, protocol 2), 자료 조각 봉인(FIX-OFF-01), 교사 채점 초안·온라인 반영, 학부모 공개 보고서·공지·메시지, 승인된 **정적** 게임 설치·배정·격리 실행, 디자인 토큰·밝게/어둡게(UI-OFF-01).
- 빌드 기록: Windows 교사·학생 개발용 설치 파일 r3(11-03), Android 학생·학부모 arm64 Debug. 서명 없음, 공개 안 함(다운로드 목록 `publication_approved=false`).
- 온라인 쪽: `cloud/offline_*.py` 6개 + `Dockerfile.offline`로 만든 `thinkgrow-offline-api`(12-08 `00008-m6k`, `THINKGROW_PUBLIC_ORIGIN=https://thinkgrow.kr`). Hosting이 `/api/offline/**`를 이 서비스로 보낸다.
- 이 PC에 `cargo 1.99.1`·Node·Python이 있다. 앱 확인 도구 `tools/verify_*.mjs`·`verify_offline_core.py`가 있다.

### 4-2. 지금 온라인판과 어긋난 점

| # | 어긋남 | 근거 | 영향 |
|---|---|---|---|
| A1 | 앱이 **옛 주소** `https://schoolclassscorecheck.web.app`를 박아 둠 | `release/native-policy.json` `service_origin`, `crates/offline-core/src/registration.rs` 26줄(이 값이 아니면 `ServiceNotConfigured`), Android `VaultPlugin.kt` 74줄·iOS `VaultPlugin.swift` 83줄 API 주소, 세 앱 `src-tauri/src/lib.rs`의 등록 화면 주소 | 지금은 동작(옛 주소의 `/api/offline/**`도 같은 Hosting이 받고, 앱은 `Origin`을 안 보내 주소 검사 통과; 등록 화면은 옛 주소에서 `thinkgrow.kr`로 넘어감). 옛 주소를 끊는 날 앱이 멈춘다 |
| A2 | 오프라인 API가 11-07 뒤 바뀜 | `4124812c`(D-7: 게임 세션 허용 주소 기본값에서 옛 주소 뺌 → `https://thinkgrow.kr`), `5373f465`·`aa549e95`(12-03 `core_store` 접근 함수로 교체), `d7533b3d`(D3B-7 등록 화면 보호자 주소 `/parent/`) | 앱 계약은 그대로일 가능성이 크지만 **함께 돌려 본 적이 없다**. 앱 시험 `crates/offline-core/tests/core.rs` 442~461줄은 게임 주소 `game.thinkgrow.kr`을 쓰는데 실제 게임 주소는 `play.thinkgrow.kr` |
| A3 | 게임 구조가 바뀜 | 11-20~12-01 서버형 게임 5종이 마켓 서버형 제품(Cloud Run, `thinkgrow-games` 저장소)으로 옮겨감. 설치판 결정(11-01 10번·문서 "교사 PC는 받은 로컬 서버 모듈을 실행")은 교사 PC에서 서버형 게임을 돌리는 전제 | 설치판은 지금 정적 게임(`offline.solo`, `host_api=1`)만 받는다. 서버형 게임을 설치판에서 어떻게 할지 다시 정해야 함 → 질문 Q8 |
| A4 | 교실 안 연결(교사 PC가 학생 받기)이 없음 | `native-policy.json` `classroom_receipt_keys` 비어 있음, "2차 교실 relay"는 설계만 | 교실 PC판을 지우면 교실 안 연결은 이것뿐이다 → 질문 Q7 |
| A5 | 온라인 기능이 11-07 뒤 크게 늘었음 | 출석·보호자 포털·코스·탐구·학급 도구·마켓 묶음·학교 관리자·B21/B22 등. 설치판 기능표 `docs/offline-app/feature-matrix.md`는 11-01 기준 | 설치판이 무엇까지 할지 기능표를 다시 맞춰야 함(OFF-0) |
| A6 | 디자인이 다름 | 설치판은 11-05 공통 토큰(UI-OFF-01). 온라인은 그 뒤 역할별 디자인(교사 풀밭·유리 버튼, 학생 타일·잎 로그인, 학부모 가로 넘김) | 역할별 디자인을 설치판에도 맞출지 → 질문 Q9 |
| A7 | 설치판 문서의 옛 정보 | `docs/offline-app/README.md`의 저장소 위치(`C:\Users\oswtv\Documents\Codex\…`), "교실망·교사 주 서버 1대", `feature-matrix.md`의 "기존 로컬·재사용 근거" 열이 곧 지울 `서버/essay_*` 모듈을 가리킴, 설치판 `release/bridge.json` 11·27줄의 `게임_서버/`·`서버/` 분류 규칙 | OFF-0·LANRM-6에서 고침 |
| A8 | 초등 전용·나이스 없음 | 앱 코드에서 `중학`·`고등`·`나이스`·`NEIS` 검색 0건 | 어긋남 없음 |

### 4-3. 남은 일(설치판 문서 "남은 순서" + 이번 결정)

1. 실제 기기에서 백업·PIN 복구·다른 기기 다시 묶기 확인, 발급키 교체 확인.
2. 첨부·미디어가 필요한 수업, 수업 게임 준비(지금은 텍스트 7유형만, 첨부 필요한 수업은 막아 둠).
3. 교실 수신(2차 relay): 교사 앱이 교실에서 학생 제출을 받아 두었다가 온라인으로 보냄.
4. 서버형 게임·게임 진행 기록을 교사에게 보내기.
5. 정식 서명·업데이트·배포(Authenticode, Android 서명, 업데이트 피드). 계정·인증서 아직 없음.
6. Apple(iPad·iPhone) 빌드: Mac 환경 없음.

## 5. 설치판 다음 카드 후보

| 카드 | 하는 일 | 크기 | 먼저 필요한 것 |
|---|---|---|---|
| OFF-0 | 현황 다시 재기: 앱 시험(`cargo test -p offline-core`, `tools/verify_*`)을 지금 `cloud/offline_*.py` 로컬 실행본에 붙여 돌리고, 기능표(`feature-matrix.md`)를 12-09 온라인 기준으로 다시 쓰기. 운영 서버는 건드리지 않음 | M | 없음 |
| OFF-1 | 주소를 `https://thinkgrow.kr`로: `native-policy.json`, `registration.rs` 검사값, Android·iOS 저장소 API 주소, 세 앱 등록 화면 주소, 시험의 게임 주소(`play.thinkgrow.kr`). 옛 주소는 받지 않음 | S | 없음(앱 다시 빌드 필요, 공개 앱이 없어 옮길 사용자 없음) |
| OFF-2 | 첨부·미디어 수업 준비(남은 일 2) | L | OFF-0 |
| OFF-3 | 교실 수신 2차 relay — 교실 PC판의 자리를 이어받는 카드(남은 일 3). 서버 쪽 `POST /api/offline/v1/submissions/relay`, 교사 앱 교실 키, 학생 앱 교실 연결 | L(3~4장으로 나눔) | Q7 답 |
| OFF-4 | 설치판 화면을 역할별 온라인 디자인에 맞추기 | M~L | Q9 답 |
| OFF-5 | 서버형 게임을 **교사 PC의 격리 컨테이너**에서 직접 돌리기(사용자 답 Q8). 먼저 조사 카드: Windows 교사 PC에서 쓸 격리 방식(Docker Desktop·WSL2·Podman 등) 비교, 설치 부담·관리자 권한·라이선스, 게임 서버 꾸러미(`thinkgrow-games`의 서버형 제품 형식)를 그대로 쓸 수 있는지, 학생 앱이 교실망으로 붙는 방법(OFF-3 교실 수신과 같은 인증서 고정). 그다음 구현 카드 여러 장 | L(조사 M + 구현 L) | OFF-3 |
| OFF-6 | 정식 서명·업데이트·배포 | L | 서명 계정·인증서(사용자) |

추천 순서: **OFF-1 → OFF-0 → OFF-3 → OFF-2 → OFF-4 → OFF-5 → OFF-6.** OFF-1은 작고, 옛 주소를 언젠가 끊을 때 앱이 멈추는 위험을 먼저 없앤다.

## 6. 사용자 확인 질문

| # | 질문 | 추천 |
|---|---|---|
| Q1 | 이 계획(카드 순서·범위)대로 LANRM-1부터 시작할까? | 예 |
| Q2 | 삭제 카드(LANRM-1~4)를 한 브랜치·한 PR로 묶을까, 카드마다 PR을 낼까? | 한 브랜치(`task/LANRM`)에서 카드마다 검수, 다 끝나면 PR 하나. GitHub CI 두 개 통과 뒤 병합 |
| Q3 | Hosting에서 옛 LAN 화면(`/teacher/index.html`, `/student/index.html`, `pico/` 등)을 빼면 그 주소는 404가 된다. 첫 화면으로 넘길까? | `/teacher/index.html`·`/student/index.html`만 각 `essay.html`로 302, 나머지(게임 옛 화면)는 404 |
| Q4 | 원본 폴더 영문화(D3B-8, LANRM-5)를 삭제 PR과 따로 할까? | 따로. 삭제 PR 병합 뒤 별도 PR(바뀌는 곳이 많아 검수를 나눔) |
| Q5 | 온라인의 "교실 PC판 자료 옮겨 오기"(`cloud/direct_migration*.py`, 학생 화면 `direct-migration-ui.js`)도 지울까? | 지움. 교실 PC판을 실제 학교에서 쓴 적이 없다면 옮겨 올 자료가 없다. 쓴 학교가 있으면 남김 |
| Q6 | `version.json`의 출시 이름(`"정식 버전 2.1"`, 태그 `v4.1`)은 교실 PC판 것이다. Cloud Run 이미지가 이 파일을 복사하므로 파일은 남기되 값을 온라인용으로 바꿀까? | 파일은 남기고 `tag`·`releaseName`만 지움(LANRM-3) |
| Q7 | 설치판에서 "교실 안 연결(교사 앱이 학생 제출을 교실에서 받기, 2차 relay)"을 계속 목표로 둘까? | 예. 교실 PC판의 자리를 이것이 이어받음(OFF-3) |
| Q8 | 설치판에서 서버형 게임(5종 등)은 어떻게 할까? (가) 온라인 서버형 게임만 — 인터넷 필요 (나) 교사 PC에서 직접 돌림 | (가). 온라인이 11-20에 서버형 게임을 마켓 제품으로 옮긴 구조와 같고, 교사 PC 실행은 보안·설치 부담이 큼 |
| Q9 | 설치판 화면을 온라인의 역할별 디자인(교사 풀밭·학생 타일·학부모 넘김)에 맞출까? | 예, 단 OFF-3 뒤에(기능 먼저) |
| Q10 | 설치판 첫 카드는 OFF-1(주소를 `thinkgrow.kr`로)로 할까? | 예 |
| Q11 | GitHub 릴리스를 지우기 전에 첨부 ZIP을 내 PC에 받아 둘까? | 받지 않음(학교 배포 ZIP이고 코드는 git 기록에 남음). 받기를 원하면 파일 이름·크기를 알려 주고 받음 |
| Q12 | 로컬 태그(`v2.0`·`v3.1`·`v4.1`)도 지울까? | 예, 원격과 함께 |
| Q13 | `게임_서버/`(옛 게임 원본·`game_gateway.js`)도 통째로 지울까? 게임 원본은 `thinkgrow-games` 저장소에 있고, 온라인은 `/game-gateway.js`를 올리지만 부르는 곳이 없다 | 지움(LANRM-4) |
| Q14 | `cloud/local_compat.py`·`market_certificate.py`(옛 설치형 LAN 게임 설치기와 맞추던 검사, 지금도 온라인 게임 서비스가 씀)는? | 이번엔 그대로 두고 대조 시험의 LAN 절반만 지움. 새 설치판의 게임 규칙을 정할 때(OFF-5) 다시 봄 |

## 7. 사용자 답 (2026-12-09)

### 7-1. 답

| # | 답 | 계획에 반영한 곳 |
|---|---|---|
| Q1 | 이 계획으로 진행하되 **OpenCode 세션 여러 개를 띄우고 Opus가 조율**. 동시에 **3개 이상**, Opus가 터미널에서 직접 띄움 | 3절 공통 규칙, 7-2 |
| Q2 | **카드마다 PR** | 3절 공통 규칙 |
| Q3 | 첫 화면 둘만 넘기기(`/teacher/index.html`·`/student/index.html` → 각 `essay.html`), 나머지 404 | LANRM-4 |
| Q4 | 폴더 영문화(D3B-8)를 **삭제 묶음에 같이** | LANRM-5(LANRM-4 뒤 바로) |
| Q5 | 교실 PC판 자료 옮겨 오기 기능 지움 | LANRM-3(서버 쪽), LANRM-4(학생 화면) |
| Q6 | `version.json` 파일은 남기고 값만 정리 | LANRM-3 |
| Q7 | 설치판 교실 안 연결(교실 수신) 계속 목표 | OFF-3 |
| Q8 | 서버형 게임은 **교사 PC에서 격리된 컨테이너를 만들어 그 안에서 서버를 직접 돌림** | OFF-5 |
| Q9 | 설치판을 온라인 역할별 디자인에 맞춤, 기능 먼저 | OFF-4(OFF-3 뒤) |
| Q10 | 설치판 첫 카드 OFF-1(주소 `thinkgrow.kr`로) | 5절 |
| Q11 | 릴리스 ZIP 받아 두지 않음 | LANRM-R |
| Q12 | 로컬 태그도 함께 지움 | LANRM-R |
| Q13 | `게임_서버/` 통째로 지움 | LANRM-4 |
| Q14 | `cloud/local_compat.py`·`market_certificate.py`도 **지금 같이 지움** | LANRM-3b(새 카드) |

### 7-2. OpenCode 동시 실행 차례표

파일이 겹치지 않는 카드끼리만 같은 차례에 띄운다. 앞 차례 카드가 `main`에 병합돼야 다음 차례 카드의 브랜치를 만든다.

| 차례 | 동시에 띄울 카드 | 먼저 필요한 것 | 겹침 확인 |
|---|---|---|---|
| 1 | LANRM-1, LANRM-2a, LANRM-2b, OFF-1(설치판 저장소) | 없음 | 1은 `firebase_prepare.py`·묶음 목록·에세이 시험, 2a는 게임 서명 도우미·게임 시험·`ws`, 2b는 `run_*_browser.js` 4개, OFF-1은 다른 저장소 |
| 2 | LANRM-3, LANRM-3b, OFF-0 | 차례 1 병합 | 3은 `서버/`·LAN 시험·CI·도구, 3b는 `cloud/game_service*`·마켓 화면·호환 시험 2개(3에서 지우지 않음), OFF-0은 설치판 저장소 |
| 3 | LANRM-4, (LANRM-R은 LANRM-3 병합 뒤 Opus가 직접, 사용자 확인 후) | 차례 2 병합 | — |
| 4 | LANRM-5 | LANRM-4 병합 | 폴더 이름 전체를 바꾸므로 혼자 |
| 5 | LANRM-6, OFF-3(조사·설계부터) | LANRM-5 병합 | — |

- 무거운 일(브라우저 실행기, `cargo` 빌드, `firebase_prepare.py`)이 여러 세션에서 겹치면 PC가 멈출 수 있다. Opus는 세션마다 무거운 시험을 언제 돌리는지 보고 받고, 멈춤이 보이면 동시 개수를 줄이자고 사용자에게 말한다.
- 이 PC에 `opencode v2.2.5`가 있다(`C:\Users\oswtv\AppData\Roaming\npm\opencode`). 공급자·모델은 사용자가 로그인한 계정을 따른다.
- 각 세션 프롬프트에 넣을 것: 카드 전문, 작업 폴더·브랜치, 커밋 이메일, 건드리지 말 것, 돌릴 시험, "푸시·배포 금지", 끝나면 작업 폴더에 `REPORT.md`.

### 7-3. 클라우드 세션으로 바꿈 (2026-12-09 사용자 지시)

- PC 부하를 피하려고 구현을 **클라우드 세션**에서 한다. 각 클라우드 세션이 OpenCode를 설치해, 클라우드 환경에 들어 있는 xingchi API 키로 실행해 구현하고, 클라우드의 Claude가 검사한 뒤 카드 브랜치(`task/LANRM-<번호>`, 설치판은 `task/OFF-1`)를 푸시한다. PR을 열지 않는다. 브랜치 받기·검수·PR·병합은 로컬 Opus가 한다.
- 이를 위해 이 계획 브랜치를 푸시했다(`origin/task/LAN-REMOVE-plan`). 클라우드 세션은 끝나도 로컬 세션에 알리지 않으므로, Opus가 원격 브랜치를 보고 검수한다.
- 차례 1 요청: LANRM-2a, LANRM-2b, OFF-1은 요청됨. LANRM-1은 앱이 거절(이 대화가 Code 탭에 열려 있지 않아 지정 저장소로 시작 불가) → 사용자가 New session → Cloud에서 직접 시작하거나, 창을 다시 연 뒤 다시 요청.
