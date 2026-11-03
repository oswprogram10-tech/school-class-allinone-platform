# 온라인 게임 실행 검증 작업 보고서 (2026-10-29, 2026-10-30 갱신)

- **작업 범위**: 생각쑥쑥 3.0 게임 관제실의 온라인 실행 경로 전수 검증, 실패 사유/재시도/복귀 경로 보강, 자리표시자 설치 차단, 실제 게임 조작 검증, 회귀 테스트 추가, 결과 문서화
- **대상 저장소**: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
- **브랜치**: `codex/integrate-remote-main-20261019`
- **배포/커밋/푸시**: **없음**
- **실제 학급/운영 계정/운영 데이터 사용**: **없음** (`demo-think-grow` 에뮬레이터 + 합성 교사·학생·학급만 사용)
- **Cloud Run/Firebase 리소스 생성**: **없음**
- **2026-10-30 검토 반영**: 정적 4종 실제 조작 + 콘텐츠 2종 브라우저 플레이로 라이브 E2E 36/36, `drawer-sort` 태블릿 터치 드래그 수정, 자리표시자(`quiz-cards`/`speed-math`) UI·API 설치 차단, 에뮬레이터 원클릭 기동 스크립트, 백업 범위 분류 누락 해소(파이프라인 43/43), 검토자 독립 재현 한계 명시

---

## 1. 결과 요약

| 항목 | 결과 |
| :--- | :--- |
| 정적 6 + 콘텐츠 2 라이브 E2E | **36/36 통과** (실제 API + Hosting 산출물 + Chrome, 태블릿 터치·콘텐츠 브라우저 플레이 포함) |
| 게이트웨이·런타임·보안 Node 테스트 | **44/44 통과** |
| 브라우저 모의 CDP 테스트 | **12/12 통과** |
| 실행 상태/산출물/자리표시자 Python 테스트 | **8/8 통과** |
| 게임 Python 전체 | **133/133 통과** |
| 콘텐츠 게임 서버 테스트 | **12/12 통과** |
| Firebase Phase 5 | **12/12 통과** (Auth+Firestore+Storage 에뮬레이터) |
| Firebase 빌드 소스 | **4/4 통과** |
| 서버 게임 파이프라인 | **43/43 통과** (백업 범위 분류 누락 해소) |
| 백업 범위 분류 | **187/187, `validate_coverage() == True`** |

### 게임별 분류

- `실행 확인` (8): `drawer-sort`, `shape-clippers`, `edu-road`, `colorful-lab`, `fraction_blitz`, `word_match`, `question-quiz`, `class-goal`
- `부분 확인` (0)
- `환경 차단` (6): `alley8`, `donut`, `pico`, `edu-runner-3d`, `eduworld-3d`, 승인 서버 모듈
- `미구현` (2): `quiz-cards`, `speed-math`

상세 근거는 `docs/game-modules/online-game-execution-coverage-2026-10-29.md`에 기록했다.

---

## 2. 주요 변경 내용

### 2.1 게임 상태·관제실

- `cloud/game_service.py`
  - `get_status` 응답에 `capabilities`를 추가해 엔진/서버 모듈 실행 환경 구성 여부를 명시적으로 노출.
  - 환경 미구성 시 목록 노출과 실행 가능 상태를 분리해 **거짓 ready/success**를 방지.
  - `quiz-cards`/`speed-math` 자리표시자에 `can_install: false`와 `unavailable_reason`을 부여하고, `install_module`이 `403 CATALOG_GAME_UNAVAILABLE`로 거부하도록 보강.
- `cloud/site/cloud-games.js`
  - 게임 카드에 구체적인 `환경 차단` 사유, **실행 환경 다시 확인(재시도)**, 안전한 미리보기 경로 추가.
  - 방 종료 후 보고서 새로고침과 참여/활동/서버 검증 정답 출처 구분 유지.
  - 자리표시자 카탈로그 항목에 미구현 사유를 표시하고 설치 버튼을 렌더링하지 않음.
- `cloud/site/cloud-games.css`
  - `.room-state.is-blocked` 스타일 추가.

### 2.2 엔진 게이트웨이·복귀 경로

- `cloud/games_runtime.js`
  - 서명된 역할(교사/학생)에 따른 엔진 HTML 종료 링크 주입.
  - 역할이 없으면 종료 링크를 만들지 않음.
- `cloud/server_game_gateway.js`, `cloud/server_game_service.py`
  - 서버 게임 래퍼의 역할별 복귀 링크와 세션 티켓 전달 경계 보강.
- `cloud/site/game-content-student.html`, `cloud/site/game-entry.js`
  - 콘텐츠 게임 학생 화면의 안전한 종료/복귀 경로 유지.
- `cloud/site/game-server-entry.html`, `cloud/site/game-server-entry.js`
  - 서버 게임 입장 페이지에서 티켓을 **sessionStorage로만** 전달하고 URL/로그에 남기지 않음.
- `scripts/firebase_prepare.py`
  - 정적 게임 산출물에 `inject_game_exit`로 역할별 인라인 종료 링크 주입(멱등, `<body>` 없으면 생성하지 않음).
  - `/play/**` 샌드박스 CSP 환경에서도 복귀가 가능하도록 처리.
  - Hosting 허용 목록에 게임 진입 화면 포함.

### 2.3 테스트

신규:

- `tests/test_game_execution_status.py` — 실행 상태, capabilities 실패 폐쇄, 정적 산출물 종료 링크, Hosting 포함 여부, 자리표시자 설치 거부 (8).
- `tests/test_game_execution_handoff.js` — 티켓 sessionStorage 전달, 역할별 종료 링크, 관제실 차단 사유/재시도/미리보기, 학생 복귀 경로 (3).
- `tests/run_game_execution_browser.js` — 모의 API + CDP 브라우저 검사, 자리표시자 UI 차단 포함 (12).
- `tests/run_game_execution_live.js` — 실제 API/에뮬레이터/Hosting/Chrome 라이브 E2E. 정적 4종 실제 조작, `drawer-sort` 태블릿 터치 드래그, 콘텐츠 2종 교사/학생 브라우저 플레이 포함 (36).
- `tests/local_demo_api_server.py` — 라이브 E2E용 루프백 API 서버(데모 프로젝트만 허용).
- `scripts/start_demo_emulators.ps1` — Auth/Firestore/Storage 중 없는 것만 기동, 기존 허브 포트 점유 시 임시 설정 사용, `-Stop` 지원.

수정:

- `tests/test_cloud_games_runtime.js` — 번들 엔진 5종(EduWorld 포함) 실제 기동/중계 검증.
- `tests/test_server_game_gateway.js` — 역할·경로·티켓 경계 보강.
- `tests/test_cloud_eduworld_registration.js` — EduWorld 등록/역할/상대 경로/클레임.
- `tests/test_game_report.py` — 오래된 provenance 단언 수정.
- `tests/test_server_game_pipeline.py` — 역할 검사 보강.
- `tests/test_firebase_stage5.py` — 자리표시자 카탈로그 설치 차단을 단언하고, 설치·업그레이드·롤백 경로는 동일 패키지의 서명 설치로 계속 검증하도록 픽스처 갱신.

### 2.4 태블릿 좌표·재현성·백업 범위

- `게임_서버/source_games/drawer-sort/src/components/game/CanvasViewport.tsx`
  - 1920×1080 고정 무대가 flex로 축소되면 `getBoundingClientRect()`와 가상 좌표가 어긋나는 문제를 `flexShrink: 0`으로 수정.
  - 설치 번들 `서버/installed_modules/drawer-sort/assets/index-wU9_0S8S.js`에도 동일 수정을 반영하고, `scripts/firebase_prepare.py`로 Hosting 산출물을 재생성.
- `scripts/start_demo_emulators.ps1`
  - Auth(9099)/Firestore(8085)/Storage(9199) 중 이미 떠 있는 것은 재사용하고 없는 것만 기동.
  - 기존 에뮬레이터 묶음이 허브(4401)/로깅(4501)을 점유하면 `%TEMP%`의 임시 설정으로 4402/4502를 사용해 공존.
  - `-Stop`으로 세 포트의 프로세스를 정리.
- `cloud/backup_scope.py`
  - `migrationV3Jobs`를 교사 소유 런타임 원장으로 포함.
  - 마이그레이션 스테이징(`items`, `chunks`, `mappings`)과 단기 상태(`migrationV3Pairs`, `migrationV3Rates`, `migrationV3Sources`, `migrationV3Tokens`)를 명시적으로 제외.
  - 알림 동의·기기·OTP·발송 큐(`notificationSettings`, `pushSubscriptions`, `notificationEmailChallenges`, `notificationRateLimits`, `notificationJobs`, `notificationEmailDigests`)를 제외.
  - `KNOWN_COLLECTIONS` 187개, `validate_coverage() == True`.

### 2.5 문서

- `docs/game-modules/online-game-execution-coverage-2026-10-29.md` (신규, 2026-10-30 갱신)
  - 게임별 소스/산출물/런타임/진입/전송/저장/보안/테스트/분류.
  - 자산·허용 목록·헤더·라이선스·실행 한도.
  - 정적 4종 태블릿/키보드 실제 조작, 콘텐츠 2종 브라우저 플레이, 자리표시자 설치 차단, 백업 범위 분류, 검토자 독립 재현 한계, 미실행 항목과 재현 방법.

---

## 3. 실행한 검증과 결과

```powershell
# 에뮬레이터: 이미 떠 있는 것은 재사용, 없는 것만 기동
powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1

# 라이브 E2E: 정적 6종 + 콘텐츠 2종
node tests/run_game_execution_live.js
# => 36/36 PASS, teacher 1440x900, student 820x1180, demo-think-grow only
# => 원시 로그: .mece/runs/game-execution-live-20261030/live-e2e-36of36.md

# 게이트웨이/런타임/보안
node --test tests/test_server_game_gateway.js tests/test_cloud_games_runtime.js `
  tests/test_cloud_eduworld_registration.js tests/test_game_execution_handoff.js `
  tests/test_game_gateway.js tests/test_game_hub.js tests/test_game_security.js
# => 44 pass / 0 fail

# 브라우저 모의
node tests/run_game_execution_browser.js
# => 12/12 PASS

# Python 게임/상태/콘텐츠
python -B -m unittest discover -s tests -p 'test_game_*.py'        # 133/133 OK
python -B -m unittest discover -s tests -p 'test_game_content*.py' # 12/12 OK
python -B -m unittest discover -s tests -p 'test_game_execution_status.py' # 8/8 OK

# Firebase (Auth+Firestore+Storage 에뮬레이터)
python -B -m unittest discover -s tests -p 'test_firebase_stage5.py'        # 12/12 OK
python -B -m unittest discover -s tests -p 'test_firebase_build_source.py'  # 4/4 OK

# 서버 게임 파이프라인 / 백업 범위
python -B -m unittest discover -s tests -p 'test_server_game_pipeline.py'   # 43/43 OK
python -B -c "from cloud import backup_scope as s; print(s.validate_coverage(), len(s.KNOWN_COLLECTIONS))"
# => True 187
```

라이브 E2E가 실제로 확인한 것:

1. 교사 관제실이 합성 학급을 로드.
2. 게임별 방 열기 → 4자리 학급 방 코드 발급.
3. 학생 로그인 → 방 코드 참여 → 실제 게임 페이지 렌더.
4. 실제 조작:
   - `drawer-sort`: **820×1180 태블릿 뷰포트에서 실제 터치 이벤트**로 6/6 아이템을 서랍에 배치하고 **다음 스테이지로** 카드 표시. 무대 rect가 820×683이고 `flex-shrink: 0`인지 먼저 확인한다.
   - `shape-clippers`: `네모니 조작` 후 `D` 이동, `Space` 자르기로 캔버스 변화.
   - `edu-road`: `도로` 도구 선택 후 캔버스 클릭으로 도로 타일 35→34.
   - `colorful-lab`: `물감` 팔레트 선택 후 포인터 드래그로 페인트 캔버스 변화.
5. 태블릿 폭에서 가로 오버플로 2px 이하 + 고정 종료 링크 존재.
6. 학생 세션으로 교사 관제실 접근 차단.
7. 교사 방 종료 → 카드 상태 `실행 준비` 복귀.
8. 관제실 보고서에 합성 학생 참여 기록 표시.
9. `/api/games/report`의 `record_kind`/참여 목록 확인, 게임 간 순위 없음.
10. `fraction_blitz`/`word_match`는 실제 정답 제출 후 `server_checked_answers`, `answer_count >= 1`, 기기 점수 `activity_log` 분리 확인.
11. 합성 `true_false` 문항 2개로 제목 `합성 문항 세트`인 불변 세트 v1 생성(문항 2개).
12. `question-quiz`: 교사 페이지에서 세트 선택·시작 → 학생이 방 코드로 참여 → 화면에서 2문항 답안 → 완료 카드 표시.
13. `class-goal`: 같은 흐름으로 두 정답 후 `학급 공동 목표: 2/2`, 서버 세션 `team_progress=2`·`status=completed` 확인 후 교사가 종료.

### 검토자 재현 관련

- `scripts/start_demo_emulators.ps1`로 Auth/Firestore/Storage를 한 번에 기동할 수 있다. 이미 떠 있는 포트는 재사용하고, 기존 에뮬레이터가 허브 포트를 점유하면 임시 설정으로 허브/로깅 포트를 옮긴다. 이 스크립트로 Storage(9199)가 실제로 기동되는 것을 확인했다.
- 라이브 E2E는 시작 시 세 에뮬레이터에 실제로 접속되는지 확인한다. 기본값은 `127.0.0.1:9099`, `127.0.0.1:8085`, `127.0.0.1:9199`이며, `THINKGROW_AUTH_EMULATOR`, `THINKGROW_FIRESTORE_EMULATOR`, `THINKGROW_STORAGE_EMULATOR`로 바꿀 수 있다.
- 검토 환경에서 36/36을 별도로 재실행한 기록은 아직 없다. 이 보고서의 36/36은 **작업 환경 실행 기록**이며, 동일 환경을 준비하지 않은 상태에서 같은 결과를 주장하지 않는다.
- `drawer-sort`는 1920×1080 가상 무대 좌표계를 사용한다. 소스와 설치 번들에 `flexShrink: 0`을 적용해 태블릿 폭에서도 rect가 비율 유지 축소되도록 고쳤고, E2E는 820×1180에서 터치 이벤트로 6/6 배치를 확인한다.

---

## 4. 제약과 미실행 항목

| 항목 | 상태 | 사유 |
| :--- | :--- | :--- |
| 실제 Cloud Run 엔진 온라인 실행 | 미실행 | `THINKGROW_ENGINE_ORIGIN`/`THINKGROW_ENGINE_BRIDGE_SECRET` 미구성, 배포 금지 |
| 승인 서버 모듈 온라인 실행 | 미실행 | `THINKGROW_SERVER_GAMES_ENABLED` 미설정 |
| 번들 엔진 브라우저 하네스 | 미실행 | `playwright` 미설치(`Cannot find module 'playwright'`), 패키지 설치 금지 |
| 실제 운영 Firebase/Hosting | 미실행 | 리소스 생성·변경 금지 |
| 실제 교사/학생/학급 | 미실행 | 개인정보·운영 데이터 보호 |
| 학교 Wi-Fi, 35대 동시 부하, 프로젝터, 방화벽 | 미실행 | 환경 없음 |
| 물리 태블릿 터치/회전 | 미실행 | CDP `Input.dispatchTouchEvent` + 뷰포트 에뮬레이션만 사용 |
| 검토자 환경 라이브 E2E 독립 재현 | 미확인 | 원클릭 에뮬레이터 스크립트·원시 로그 제공, 별도 검토 환경 재실행 기록은 아직 없음 |

추가로, 번들 엔진은 게이트웨이·프로세스·전송·스냅샷 계약은 테스트로 확인했지만, 실제 온라인 학급 플레이가 아니므로 `실행 확인`으로 승격하지 않았다.

---

## 5. 백업 범위 분류와 남은 백업 계열 이슈

### 5.1 서버 게임 파이프라인 42/43 → 43/43 (해소)

`tests/test_server_game_pipeline.py::test_backup_scope_contains_server_game_submissions`가 다음 누락으로 실패하고 있었다.

```text
ScopeError: unclassified source collections: chunks, items, mappings, migrationV3Jobs,
notificationEmailChallenges, notificationEmailDigests, notificationJobs,
notificationRateLimits, notificationSettings, pushSubscriptions
```

`cloud/backup_scope.py`에 다음 분류를 추가했다.

- `migrationV3Jobs`: 교사 소유(`owner_id`) 런타임 원장으로 포함. 복원된 과제의 이관 검토 상태를 유지하되 진행 중 업로드는 재개하지 않는다.
- `items`, `chunks`, `mappings`: `migrationV3Jobs` 하위 업로드 스테이징. 권위 데이터가 별도 컬렉션에 있으므로 제외.
- `migrationV3Pairs`, `migrationV3Rates`, `migrationV3Sources`, `migrationV3Tokens`: 단기 페어링·레이트리밋·완료 잠금·15분 토큰. 복원 재생 방지를 위해 제외.
- `notificationSettings`, `pushSubscriptions`, `notificationEmailChallenges`, `notificationRateLimits`, `notificationJobs`, `notificationEmailDigests`: 동의·기기·OTP·발송 큐. 복원이 동의를 되살리거나 메일/푸시를 재발송하지 않도록 제외.
- `KNOWN_COLLECTIONS` 187개, `validate_coverage() == True`.

결과: `test_server_game_pipeline.py` **43/43 OK**. 테스트를 skip하거나 완화하지 않았다.

### 5.2 백업 계열 전체 스위트의 기존 실패 (미해소, 별도 이슈)

`python -B -m unittest discover -s tests -p 'test_firebase_backup*.py'`는 여전히 red다. 최종 실행 결과는 **133개 중 27 failures / 45 errors / 8 skipped**이며, 실패·오류의 원인은 모두 백업 계획 작업 수 상한 `MAX_TASKS = 140`보다 현재 링크 작업 수가 **153**개로 많아 `_build_plan`이 `BACKUP_TOO_LARGE`를 발생시키는 것이다. 로그에 `BACKUP_TOO_LARGE`가 87회 나타나고, 엔진·미디어·모듈 테스트가 기대한 세부 오류 코드 대신 `BACKUP_TOO_LARGE`를 받는다.

- 이 문제는 이번 작업 이전 `HEAD`에서도 링크 작업 152개로 이미 발생했다.
- 이번 분류 추가로 링크가 1개 늘었지만, `MAX_TASKS`는 올리지 않았다. 범위 증가를 자동 통과시키지 않고 별도 정책 검토 대상으로 남긴다.
- 백업 범위의 완전성(`validate_coverage()`·187개 분류)은 통과한다.
- 이 실패를 이번 게임 실행 작업의 성과로 숨기지 않고 별도 항목으로 기록한다.

### 5.3 외부 링크 테스트의 날짜 고정 실패 (별개)

`tests/test_external_links.py`는 **24개 중 2 failures / 1 error**다. 테스트가 `NOW = 2026-10-28 09:00 UTC`를 고정해 두고 링크 만료를 실제 현재 시각 기준으로 만들기 때문에, 오늘(2026-10-30) 실행하면 만료 시각이 이미 과거가 되어 만료/연장 시나리오가 어긋난다.

- 실패 3건은 모두 만료 경계·연장 테스트이며, 백업 범위 분류 변경과 무관하다.
- 이 모듈의 `backup_scope.validate_coverage()` 단언은 통과한다.
- 날짜를 주입 가능하게 만드는 별도 테스트 수정이 필요하다.

---

## 6. 작업 전후 상태 보존

- 작업 시작 전 존재하던 88개 dirty/untracked 항목을 보존했다. 최종 확인 시 dirty/untracked 항목은 **117개(수정 42, 미추적 75)**이며, 증가분은 이번 게임 작업의 변경/신규 파일, 검증 산출물, 라이브 E2E 증거 파일이다.
- `dist/firebase`는 건드리지 않았고, Hosting은 `dist/game-execution-20261029`에 별도로 준비했다.
- `dist/game-execution-20261029`는 커밋 대상이 아닌 검증용 산출물이다(350 files, 12,504,806 bytes, `production_ready: false`).
- 임시 에뮬레이터 설정은 저장소 밖 `%TEMP%\thinkgrow-emulators`에만 만들었다. 라이브 E2E 원시 로그는 `.mece/runs/game-execution-live-20261030/live-e2e-36of36.md`에 보존했고, 이전 30/30 기록도 비교용으로 남겼다.
- 에뮬레이터(`demo-think-grow`)는 로컬에서만 사용했으며 운영 데이터에는 접근하지 않았다. 작업 전부터 떠 있던 Auth(9099)·Firestore(8085)는 그대로 두고, 검증용으로 기동한 Storage(9199)는 검증 후 종료한다.
- 이 작업으로 커밋·푸시·배포·Cloud Run/Firebase 리소스 생성은 수행하지 않았다.

---

## 7. 남은 권고 사항

1. 브라우저 하네스에 Playwright(또는 승인된 대체 드라이버)를 준비한 뒤, Cloud Run 엔진 오리진/브리지 비밀을 구성해 번들 엔진 5종의 실제 온라인 E2E를 수행한다.
2. EduWorld 자산(약 1.9GB/6,117 files)의 이미지 크기·기동 시간·콜드 스타트를 측정하고, 필요 시 자산 분할/지연 로드를 검토한다.
3. 콘텐츠 게임 브라우저 픽스처를 `multiple_choice`, `matching`, `ordering`, `short_answer`, `fill_in_blank`와 서술형·첨부 세트로 확장한다.
4. `THINKGROW_SERVER_GAMES_ENABLED` 환경에서 승인 서버 모듈의 빌드→검토→배포→티켓→세션 흐름을 실환경 검증한다.
5. 35대 동시 접속, 학교 네트워크 WS/SSE 재연결, 프로젝터 환경을 별도 부하/현장 테스트로 확인한다.
6. 백업 계획의 `MAX_TASKS`(140) 대 링크 작업(153) 정책을 검토한다. 상한을 올릴지, 규칙을 묶을지, 범위를 줄일지 결정해야 하며, 그 전까지 `test_firebase_backup*.py`의 `BACKUP_TOO_LARGE`는 별도 이슈로 남는다.
7. `scripts/start_demo_emulators.ps1`을 CI에 연결해 라이브 E2E를 자동 재현하고, 검토 환경에서 36/36을 독립 확인한다.
8. 실제 물리 태블릿에서 `drawer-sort` 터치 드래그와 화면 회전을 확인한다. CDP 터치 에뮬레이션은 통과했지만 물리 기기 검증은 아니다.
