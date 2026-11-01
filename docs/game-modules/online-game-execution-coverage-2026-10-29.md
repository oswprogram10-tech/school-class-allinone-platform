# 생각쑥쑥 3.0 온라인 게임 실행 범위·검증 보고서

- **작성일**: 2026-10-29 (2026-10-30 검토 반영 갱신)
- **대상 저장소**: `thinkgrow-platform-integration` (branch `codex/integrate-remote-main-20261019`)
- **목적**: 교사가 게임 관제실에서 학급 방을 열고, 학생이 로그인·QR/코드로 참여해 실제 게임을 실행하고, 교사가 종료한 뒤 관제실로 복귀하는 전 과정을 게임별로 검증하고 실행 가능 등급을 매긴다.
- **2026-10-30 갱신 요약**:
  - 정적 4종(`drawer-sort`, `shape-clippers`, `edu-road`, `colorful-lab`)에 **렌더링이 아닌 실제 조작 검증**을 추가하고, 콘텐츠 게임 2종(`question-quiz`, `class-goal`)의 실제 브라우저 플레이까지 포함해 라이브 E2E를 **36/36**으로 갱신했다.
  - `drawer-sort`는 태블릿 학생 뷰포트 **820×1180에서 실제 터치 이벤트**로 6/6 아이템을 배치했다. 1920×1080 고정 무대가 flex로 축소되어 좌표가 어긋나던 원인을 소스에서 `flexShrink: 0`으로 수정하고, 설치 번들에도 반영했다.
  - `question-quiz`/`class-goal`은 합성 `true_false` 문항 2개로 불변 문항 세트를 만들어 **교사 화면 시작 → 학생 화면 참여·답안 제출 → 종료**까지 실제 브라우저에서 확인해 `실행 확인`으로 승격했다.
  - 검토자가 라이브 E2E를 재현할 수 있도록 `scripts/start_demo_emulators.ps1`을 추가했다. Auth/Firestore/Storage 중 없는 것만 기동하고, 기존 에뮬레이터가 허브 포트를 점유 중이면 임시 설정으로 허브/로깅 포트를 옮긴다.
  - `cloud/backup_scope.py`에 직접 마이그레이션·알림 컬렉션을 분류해 백업 범위 누락을 해소했고, 서버 게임 파이프라인 테스트를 **43/43**으로 회복했다.
  - `quiz-cards`/`speed-math` 자리표시자는 카탈로그에서 사유를 표시하고 **설치 버튼을 숨기며 서버도 설치를 거부**하도록 차단했다. 이에 맞춰 Phase 5 설치 테스트 픽스처를 서명 패키지 기반으로 갱신했다.
  - 번들 엔진 5종과 승인 서버 모듈은 여전히 `환경 차단`이다. 이번에는 원인을 더 좁혀, 브라우저 하네스가 **`playwright` 미설치로 `Cannot find module 'playwright'`에서 중단**되며 패키지 설치가 금지되어 있음을 기록한다.
  - 검토자가 라이브 E2E를 독립 재현하지 못한 사실을 숨기지 않고, **작업 환경 실행 기록과 독립 재현 가능성**을 구분해 표기한다.
- **검증 원칙**:
  - 정적 서빙, 목록 노출, 미인증 차단만으로 "실행 가능"으로 판정하지 않는다.
  - 교사 시작 → 학생 로그인/참여 → 실제 게임 렌더·필수 통신 → 교사 종료 → 관제실 복귀를 모두 확인한 경우만 `실행 확인`으로 본다.
  - 브라우저에서 엔진 서버로 직접 접속하지 않고, 단기 입장 티켓·학급 범위·WS/SSE/HTTP 중계를 통해서만 접근한다.
  - 참여 기록, 기기 자체 보고 점수, 서버 검증 정답 결과를 구분하며, 클라이언트 점수를 공식 성적으로 승격하지 않는다.
- **금지 준수**: 이 작업에서는 배포, 커밋, 푸시, 실제 학급 실행, Firebase/Cloud Run 리소스 생성, 운영 데이터 변경을 하지 않았다. 모든 검증은 `demo-think-grow` 에뮬레이터와 합성 교사·학생·학급만 사용했다.

---

## 1. 등급 정의

| 등급 | 의미 |
| :--- | :--- |
| `실행 확인` | 교사 시작 → 학생 로그인/참여 → 실제 게임 화면/플레이 → 교사 종료 → 관제실 복귀가 실제 서버·브라우저에서 확인됨. 저장소·권한·복귀 경로까지 확인. |
| `부분 확인` | 서버·권한·상태 전이는 검증됐으나, 브라우저 E2E 또는 실제 플레이의 일부 단계가 환경/데이터 준비 문제로 남음. |
| `환경 차단` | 코드와 게이트웨이는 존재하지만, 엔진 실행 환경(Cloud Run 엔진 오리진·브리지 비밀·서버 모듈 플래그)이 구성되지 않아 온라인 실행을 확인할 수 없음. |
| `미구현` | 카탈로그에는 노출되지만 실제 게임 로직이 없는 자리표시자. |

---

## 2. 검증 환경

| 항목 | 값 |
| :--- | :--- |
| API 서버 | 실제 `cloud/api_server.py` 핸들러 (`ThreadingHTTPServer`, 루프백) |
| Firebase | Auth `127.0.0.1:9099`, Firestore `127.0.0.1:8085`, Storage `127.0.0.1:9199`, 프로젝트 `demo-think-grow` |
| Hosting 산출물 | `dist/game-execution-20261029/hosting` (350개 파일, 12,504,806 bytes, `production_ready: false`) |
| 브라우저 | 시스템 Chrome headless + Chrome DevTools Protocol (학생 터치는 `Input.dispatchTouchEvent`) |
| 교사 화면 | 1440×900 (PC) |
| 학생 화면 | 820×1180 (태블릿/노트북 세로) |
| 계정 | 합성 교사 1명, 합성 학급 1개, 합성 학생 1명 (에뮬레이터 전용) |
| 네트워크 | `127.0.0.1` 루프백만 사용. 외부 CDN/운영 API 호출 없음 |
| 라이브 E2E 로그 | `.mece/runs/game-execution-live-20261030/live-e2e-36of36.md` |

> Hosting과 API를 같은 오리진처럼 맞추기 위해, 루프백 정적 서버가 `/api/**`를 실제 API 서버로 프록시한다. 이는 운영의 Firebase Hosting `rewrites`와 동일한 경로 형태를 재현하기 위한 것이다. 실제 Hosting 배포나 Cloud Run 배포는 하지 않았다.

> **라이브 E2E 재현 범위**: 아래 36/36 결과는 이 저장소 작업 환경에서 실제 `cloud/api_server.py`와 `demo-think-grow` 에뮬레이터, 준비된 Hosting 산출물, 시스템 Chrome으로 실행한 **기록**이다. 검토 환경에서도 같은 절차를 한 번에 재현할 수 있도록 `scripts/start_demo_emulators.ps1`을 추가했고, 이 스크립트로 Storage(9199)를 포함한 세 에뮬레이터가 실제로 기동되는 것을 확인했다. 다만 검토자가 별도 환경에서 36/36을 다시 실행한 기록은 아직 없다. 스크립트는 이미 떠 있는 에뮬레이터를 재사용하고, 허브 포트가 점유된 경우 임시 설정으로 허브/로깅 포트를 옮기며, 연결 실패 시 어떤 에뮬레이터가 없는지 명시하고 중단한다.

---

## 3. 전체 분류 요약

| # | 게임 ID | 표시 이름 | 런타임 | 분류 | 핵심 근거 |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | `drawer-sort` | 서랍 정리 | static | **실행 확인** | 실제 API+Hosting+Chrome E2E, 820×1180 태블릿 터치로 6/6 아이템 배치·스테이지 클리어 |
| 2 | `shape-clippers` | 도형 클리퍼 | static | **실행 확인** | 동일 E2E, 네모니 이동·Space 자르기로 캔버스 변화 확인 |
| 3 | `edu-road` | 배움의 길 교통 안전 | static | **실행 확인** | 동일 E2E, 도로 도구 선택·캔버스 클릭으로 타일 35→34 확인 |
| 4 | `colorful-lab` | 컬러풀 랩 | static | **실행 확인** | 동일 E2E, 물감 선택·포인터 획으로 페인트 캔버스 변화 확인 |
| 5 | `fraction_blitz` | 분수 연산 스피드 챌린지 | static | **실행 확인** | 동일 E2E + 실제 서버 검증 정답 제출 |
| 6 | `word_match` | 교과 핵심 어휘 매칭 | static | **실행 확인** | 동일 E2E + 실제 서버 검증 정답 제출 |
| 7 | `question-quiz` | 공통 문항 퀴즈 | content-game | **실행 확인** | 합성 문항 세트로 교사 시작→학생 브라우저 2문항 답안→종료까지 실제 E2E |
| 8 | `class-goal` | 학급 공동 목표 | content-game | **실행 확인** | 동일 E2E + 두 정답으로 공동 목표 2/2·세션 `completed` 서버 확인 |
| 9 | `alley8` | 8번 골목 | bundled-engine | **환경 차단** | 게이트웨이·프로세스·스냅샷 테스트 통과, 엔진 오리진/비밀 미구성 |
| 10 | `donut` | 도넛 카운티 | bundled-engine | **환경 차단** | 동일 |
| 11 | `pico` | 피코 파크 | bundled-engine | **환경 차단** | 동일 + 실제 WS 쿠키 인증 테스트 통과 |
| 12 | `edu-runner-3d` | 에듀 러너 3D | bundled-engine | **환경 차단** | 동일 |
| 13 | `eduworld-3d` | EduWorld 3D | bundled-engine | **환경 차단** | 동일 + 등록/역할/상대 경로/클레임 테스트 통과 |
| 14 | 설치된 서버 모듈 | 교사 승인 모듈 | server | **환경 차단** | 격리 빌드·검토·티켓 파이프라인 테스트 통과, `THINKGROW_SERVER_GAMES_ENABLED` 미설정 |
| 15 | `quiz-cards` | 플래시 퀴즈 카드 | static (카탈로그) | **미구현** | 게임 로직 없는 자리표시자. 카탈로그 사유 표시·설치 버튼 없음·API 403 거부 |
| 16 | `speed-math` | 스피드 연산 마스터 | static (카탈로그) | **미구현** | 동일 |

**집계**: 실행 확인 8 / 부분 확인 0 / 환경 차단 6(엔진 5 + 서버 모듈 1) / 미구현 2.

---

## 4. 정적 게임 6종 — 실행 확인

### 4.1 공통 실행 흐름 (실제 서버·브라우저)

각 게임마다 아래 순서를 실제로 수행했고, 6종 모두 통과했다.

1. 합성 교사가 `/cloud-games.html?class_id=...`에서 해당 게임 카드의 **방 열기**를 누른다.
2. 서버가 학급 범위 방을 만들고 **4자리 학급 방 코드**를 발급한다.
3. 교사 세션을 합성 학생 세션으로 바꾸고, `/game-entry.html?game=<id>&class_id=...&room_code=...`로 이동한다.
4. 학생이 로그인 상태로 방 코드를 확인하고 **참여**를 누른다.
5. 실제 게임 페이지(`/play/...` 또는 `/games/...`)가 로드되고 게임 루트가 렌더링된다.
6. `drawer-sort`, `shape-clippers`, `edu-road`, `colorful-lab`은 **실제 포인터/키보드 조작**으로 상태 변화를 만든다(4.3절).
7. 고정 **게임 종료/돌아가기** 링크(`#thinkgrow-game-exit`)가 존재하고, 태블릿 폭에서 가로 오버플로가 2px 이하이다.
8. 학생 세션으로 교사 관제실(`/cloud-games.html`)에 접근하면 로그인 안내가 표시되고 관제실은 열리지 않는다.
9. 교사로 돌아가 **닫기**로 방을 종료하면 카드 상태가 `실행 준비`로 돌아간다.
10. 관제실 보고서 새로고침 시 합성 학생의 **참여 기록**이 표시된다.
11. `/api/games/report`에서 해당 게임의 `record_kind`가 `participation`이며, 학생 ID가 참여 목록에 포함된다. 게임 간 순위/교차 비교는 생성되지 않는다.

검증 스크립트: `tests/run_game_execution_live.js` — **36/36 checks pass** (공통 2개 + 정적 게임별 4~5개 총 28개 + 콘텐츠 게임 6개). 원시 로그는 `.mece/runs/game-execution-live-20261030/live-e2e-36of36.md`에 보존했다.

### 4.2 게임별 세부

| 게임 | 학생 진입 경로 | 산출물 크기 | 서버 검증 정답 | 실제 조작 검증 | 저장/보고 | 분류 |
| :--- | :--- | ---: | :--- | :--- | :--- | :--- |
| `drawer-sort` | `/play/drawer-sort/index.html` | 343,016 B (3 files) | 없음 | 6/6 아이템 배치 + 스테이지 클리어 | 참여 기록만 | 실행 확인 |
| `shape-clippers` | `/play/shape-clippers/index.html` | 384,152 B (3 files) | 없음 | 네모니 이동 + Space 자르기 | 참여 기록만 | 실행 확인 |
| `edu-road` | `/play/edu-road/index.html` | 367,842 B (5 files) | 없음 | 도로 도구 + 캔버스 클릭(35→34) | 참여 기록만 | 실행 확인 |
| `colorful-lab` | `/play/colorful-lab/index.html` | 373,694 B (5 files) | 없음 | 물감 선택 + 포인터 획 | 참여 기록만 | 실행 확인 |
| `fraction_blitz` | `/games/fraction_blitz/index.html` | 12,851 B (1 file) | 있음 (`mini-answer-v1`) | 실제 정답 제출 | 서버 검증 정답 + 기기 점수 활동 로그 분리 | 실행 확인 |
| `word_match` | `/games/word_match/index.html` | 8,910 B (1 file) | 있음 (`mini-answer-v1`) | 실제 정답 제출 | 동일 | 실행 확인 |

### 4.3 정적 4종 실제 조작 검증 (2026-10-30 추가)

라이브 E2E는 각 게임이 단순히 렌더링되는지만 보지 않고, CDP로 실제 포인터/키보드 입력을 보내 **게임 상태가 바뀌는지** 확인한다.

| 게임 | 조작 | 확인한 결과 |
| :--- | :--- | :--- |
| `drawer-sort` | 교사 대시보드에서 `스테이지 시작` → 820×1180 태블릿 뷰포트에서 6개 아이템을 태그에 맞는 서랍으로 **터치 드래그** | 아이템 6/6 배치, 모든 아이템 스냅 후 **다음 스테이지로** 카드 표시 |
| `shape-clippers` | `네모니 조작` 선택 → `D` 키로 이동 → `Space`로 자르기 | 이동 전후 캔버스 해시 변화, 자르기 후 추가 변화 |
| `edu-road` | `도로` 도구 선택 → 캔버스의 빈 타일 클릭 | 도로 타일 수 35→34, 실제 타일 배치 반영 |
| `colorful-lab` | `물감` 팔레트 버튼 선택 → 입력용 캔버스에 포인터 드래그 | 페인트 캔버스 해시 변화(획이 실제로 그려짐) |

- `drawer-sort`는 1920×1080 가상 무대의 `getBoundingClientRect()`로 터치 좌표를 변환한다. 태블릿 폭(820×1180)에서 무대가 flex로 축소되면 rect와 가상 좌표가 어긋나 드래그가 빗나갔다. 소스 `CanvasViewport.tsx`와 설치 번들에 `flexShrink: 0`을 적용해 무대가 820×683으로 비율 유지 축소되도록 고쳤고, E2E는 **820×1180에서 `Input.dispatchTouchEvent`(touchStart/touchMove/touchEnd)** 로 6/6 아이템을 실제 배치해 이를 검증한다. 마우스 이벤트가 아닌 터치 경로를 사용하므로 태블릿 학생 입력과 같은 코드 경로를 탄다.
- E2E는 무대 rect가 820×683(허용 오차 3px)이고 `flex-shrink: 0`인지 먼저 확인한 뒤 드래그를 시작한다. 즉 좌표가 정확한 해상도로 도피하지 않고, 학생 뷰포트에서 실패하면 테스트가 실패한다.
- `colorful-lab`은 첫 번째 캔버스가 시각 페인트 레이어, 두 번째 캔버스가 포인터 입력 레이어다. 첫 `.lab-btn`은 `관찰 카드` 모달이므로, 검증은 `물감` 텍스트를 포함한 팔레트 버튼을 선택한다.
- `shape-clippers`는 캔버스 중앙 클릭만으로는 활성 캐릭터가 보장되지 않아 `네모니 조작` 버튼을 명시적으로 누른 뒤 이동/자르기를 수행한다.
- `edu-road`는 마지막 `span`의 도로 타일 수를 읽어 클릭 전후를 비교한다.

### 4.4 `fraction_blitz` / `word_match` 추가 검증

- 온라인 동작은 레거시 `게임_서버/game_sdk.js`가 아니라 Hosting 산출물의 **온라인 전용 어댑터** `game_sdk.js`가 담당한다.
- 학생이 실제로 한 문제를 풀거나 한 쌍을 맞추면 `/api/games/<id>/mini-answer`로 제출되고, 화면에 **"서버가 확인해 저장했습니다"** 상태가 표시된다.
- `/api/games/report` 결과:
  - `record_kind: server_checked_answers`
  - `server_checked: true`, `answer_count >= 1`
  - 기기 자체 점수는 `activity_log`로 별도 표시
  - `official_grade`는 `false` — 공식 성적이 아님
- 서버는 정답 키를 클라이언트로 내려보내지 않고, 제출 답안만 검증한다.
- 세션·제출은 학급 범위이며, 재전송/중복 제출은 서버에서 거부한다.

### 4.5 정적 게임 공통 보안·복귀 확인

- `/play/**` Hosting CSP: `sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'`.
- 샌드박스로 `localStorage`/쿠키 접근이 제한되므로, 정적 게임에는 **빌드 시점에 인라인 종료 링크**를 주입한다(`scripts/firebase_prepare.py`의 `inject_game_exit`).
- 주입은 멱등이며 `<body>`가 없는 문서에 임의로 본문을 만들지 않는다.
- 교사 화면 종료 링크는 `/cloud-games.html?class_id=...`, 학생 화면 종료 링크는 `/학생용_프로그램/essay.html`로 역할에 따라 다르게 주입된다.
- 정적 게임 산출물에서 원격 CDN 참조는 발견되지 않았다(React 문서 URL 1건 제외, 실행 의존성 아님).

---

## 5. 콘텐츠 게임 2종 — 실행 확인

| 게임 | 런타임 | 학생/교사 경로 | 전송 | 저장 | 분류 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `question-quiz` | content-game | `/game-content-student.html` / `/game-content-teacher.html` | HTTP | `gameContentSets`, `gameContentSessions`, `gameContentProgress` | 실행 확인 |
| `class-goal` | content-game | 동일 | HTTP | 동일 | 실행 확인 |

### 확인된 것 — 서버 계약

`tests/test_game_content.py` (7) + `tests/test_game_content_local.py` (5) = **12/12 통과**:

- 6개 문항 유형이 두 모드(개인 퀴즈/학급 공동 목표)에서 **서버 채점**되고 정답 키가 노출되지 않음.
- 문항 세트는 생성 후 **불변**이며, 서술형은 자동 채점 대상에서 제외됨.
- 학생 답안 형태 검증, 시도 횟수 제한, 참여 범위, 중복/재전송 충돌, 해결 상한 확인.
- 학생 멤버십 철회 및 타 학급 접근 거부.
- 교사는 지원되는 콘텐츠 모드만 종료할 수 있음.
- 종료 후 만료 세션의 자식 문서만 정리하고 문항 세트는 보존.
- 학급 릴리스 후 다른 학급이 콘텐츠 범위를 재사용할 수 있음.

### 확인된 것 — 실제 브라우저 플레이 (2026-10-30 추가)

라이브 E2E는 API를 직접 호출해 게임을 시작하지 않고, **실제 교사·학생 페이지의 버튼과 폼**을 사용한다.

1. 합성 교사가 `/api/essay/problem`으로 `true_false` 문항 2개(정답 `true`, `false`)를 만든다. 기존·운영 문항은 읽지 않는다.
2. `/api/games/content-sets`로 제목 `합성 문항 세트`, 문항 2개인 **불변 세트 v1**을 만든다.
3. 교사가 `/game-content-teacher.html?class_id=...`에서 모드(`question-quiz`/`class-goal`)와 세트를 선택하고 **시작**을 눌러 4자리 방 코드를 받는다.
4. 학생이 820×1180 뷰포트에서 `/game-entry.html?game=...&class_id=...&room_code=...`로 로그인·참여하면 실제 `/game-content-student.html`로 이동한다.
5. 학생이 화면의 `<select>`와 **제출** 버튼으로 2문항을 답한다.
   - `question-quiz`: 1번 답안 후 `문항 2/2 · 내 점수`로 진행, 2번 답안 후 **완료 카드** 표시.
   - `class-goal`: 첫 정답 후 `학급 공동 목표: 1/2`, 두 번째 정답 후 `2/2`와 완료 카드 표시.
6. 교사 세션 요약 API에서 `class-goal`의 `team_progress=2`, 세션 `status=completed`를 확인하고, 교사 페이지에서 세션을 종료한다.

E2E는 위 흐름을 세트 생성 1개 + `content question-quiz` 2개 + `content class-goal` 3개, 총 6개 체크로 기록했고, 전체 36/36에 포함됐다.

### 남은 제약

- 브라우저 픽스처는 `true_false` 2문항만 사용한다. 나머지 5개 문항 유형은 서버 계약 테스트로만 검증됐고, 유형별 브라우저 렌더·입력은 추가 확인이 필요하다.
- 서술형·첨부·리치 텍스트가 포함된 세트의 브라우저 표시는 이번 범위에 포함하지 않았다.
- 위 제약은 흐름 자체의 `실행 확인` 판정을 막지 않는다. 교사 시작→학생 참여→서버 채점→완료→종료가 실제 페이지에서 확인됐다.

---

## 6. 번들 엔진 5종 — 환경 차단

| 게임 | 런타임 | 학생 경로 | 교사 경로 | 전송 | 분류 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `alley8` | bundled-engine | `/play/alley8/student/` | `/play/alley8/teacher/` | HTTP/WS | 환경 차단 |
| `donut` | bundled-engine | `/play/donut/student.html` | `/play/donut/teacher.html` | HTTP/SSE | 환경 차단 |
| `pico` | bundled-engine | `/play/pico/student.html` | `/play/pico/dashboard` | HTTP/WS | 환경 차단 |
| `edu-runner-3d` | bundled-engine | `/play/edu-runner-3d/` | `/play/edu-runner-3d/teacher.html` | HTTP/WS(Socket.IO) | 환경 차단 |
| `eduworld-3d` | bundled-engine | `/play/eduworld-3d/student.html` | `/play/eduworld-3d/teacher.html` | HTTP/WS | 환경 차단 |

### 검증된 게이트웨이 동작 (엔진 실행 자체는 제외)

`tests/test_cloud_games_runtime.js`, `tests/test_cloud_eduworld_registration.js`, `tests/test_server_game_gateway.js` 등에서 확인:

- Cloud Run 게이트웨이가 실제 번들 엔진 5종을 **프로세스로 기동**하고, 학급 범위 입장을 허용하며, 교사/학생 역할 경계를 적용한다.
- 엔진 HTML의 종료 링크는 **서명된 역할**을 따르며, 서명이 없으면 생성되지 않는다.
- 실제 자산·JSON·WebSocket을 게이트웨이가 프록시하고, 범위가 제한된 헤더만 전달한다.
- `alley8` 교사 WebSocket은 유효한 세션을 요구한다.
- `pico`는 HTTP 쿠키가 후속 WebSocket 연결을 인증하며, 학생이 교사로 등록하거나 교사 명령을 실행할 수 없다.
- `donut`은 포트 간 학생 참여를 허용하지만 방 생성/제어는 보호한다.
- EduWorld는 학급 범위 학생/교사 경로에 등록되고, 상대 경로 HTML을 유지하며, 학급·행위자·역할·메서드·경로에 묶인 클레임을 받는다.
- 스냅샷/복구: 엔진 상태 스냅샷(4초 타임아웃), 체크포인트, 재시작 경로가 테스트에서 동작한다.
- 만료 티켓, 타 학급/타 인스턴스 티켓, 위조 티켓은 실패 폐쇄된다.
- 경로 순회, bearer/cookie/위조 프록시 헤더는 제거되거나 거부된다.

### 왜 `환경 차단`인가

- `THINKGROW_ENGINE_ORIGIN`, `THINKGROW_ENGINE_BRIDGE_SECRET`이 구성되지 않아 실제 Cloud Run 엔진 게이트웨이로의 온라인 실행을 확인할 수 없다.
- 브라우저 하네스(`tests/run_cloud_engines_browser.js`, `tests/run_server_game_browser.js`)는 실제 번들 엔진/서버 게임을 띄우도록 작성되어 있으나, 실행 환경에 **`playwright`가 설치되어 있지 않아** 둘 다 `Error: Cannot find module 'playwright'`에서 중단된다. 이번 작업에서는 패키지 설치가 금지되어 있어 의존성을 추가하지 않았다.
- `alley8`/`donut`은 정적 파일과 코어 모듈만 사용하고, `pico`/`edu-runner-3d`는 저장소 내 `node_modules`가 있다. `eduworld-3d`는 자체 `node_modules`가 없어 별도 준비가 필요하다. 그러나 공통 선행 조건인 Playwright가 없으므로 어느 하네스도 브라우저 단계에 도달하지 못한다.
- 로컬 번들 엔진 프로세스 테스트는 통과했지만, 이는 **게이트웨이·격리·전송 계약** 검증이지 실제 학급 온라인 플레이 검증이 아니다.
- 운영 Cloud Run, 실제 계정, 학교 네트워크/방화벽, 프로젝터 환경은 이번 작업에서 사용할 수 없고 금지되어 있다.
- 따라서 "교사 시작 → 학생 로그인/참여 → 실제 엔진 플레이 → 교사 종료 → 관제실 복귀"의 온라인 E2E는 **미실행**이며, `환경 차단`으로 정직하게 표기한다.

### 자원·배포 제약

- 게이트웨이 Cloud Run: CPU 1, 메모리 1Gi, 최대 인스턴스 1, 요청 타임아웃 3600s, 동시성 80.
- 동시 엔진 수: `THINKGROW_MAX_GAME_ENGINES` 1~12, 기본 4.
- 엔진 응답 캡: 18MB, 백엔드 타임아웃 25s, 스냅샷 타임아웃 4s, 클레임 만료 20s.
- EduWorld 자산은 약 **1.9GB / 6,117 files**(GLB 6,070개, 약 1.88GB)로, 게이트웨이 이미지/기동 비용이 매우 크다. 운영 배포 전 이미지 크기·기동 시간·콜드 스타트 검토가 필요하다.

---

## 7. 승인 서버 모듈 — 환경 차단

- 승인된 서버 모듈은 기존의 **격리 빌드 → 검토 → 배포 → 세션 티켓** 흐름을 사용한다.
- 업로드된 코드는 번들 엔진 프로세스에서 실행되지 않는다.
- 서버 게임 티켓은 **일회성 sessionStorage**로 전달되며 URL·로그에 남지 않는다.
- 교사/학생 역할, 학급 범위, 메서드·경로 바인딩이 티켓 클레임에 포함된다.
- 서버 모듈 컨테이너 템플릿: CPU 1, 메모리 512Mi, 타임아웃 300s, 최대 인스턴스 2.
- 티켓 TTL: 300초(5분).

`THINKGROW_SERVER_GAMES_ENABLED`가 설정되지 않아 온라인 실행은 **환경 차단**이다. 파이프라인 자체는 `tests/test_server_game_pipeline.py` **43/43**에서 검증됐다(백업 범위 분류 누락은 11.2절에서 해소).

---

## 8. 카탈로그 자리표시자 2종 — 미구현·설치 차단

| 게임 | 패키지 내용 | 카탈로그/API 처리 | 판정 |
| :--- | :--- | :--- | :--- |
| `quiz-cards` | `index.html`/`teacher.html`에 제목 한 줄만 존재 | `can_install: false`, `unavailable_reason` 표시, 설치 버튼 없음 | 미구현 |
| `speed-math` | 동일 | 동일 | 미구현 |

- 카탈로그에는 게임이 보이지만 실제 게임 로직·상태·점수·복귀 흐름이 없다.
- 관제실은 해당 항목에 **미구현 사유**를 표시하고 **설치 버튼을 렌더링하지 않는다**. "설치 가능"과 "플레이 가능"을 혼동하지 않도록 하기 위함이다.
- 서버의 `install_module`도 `can_install is not True`인 카탈로그 항목을 `403 CATALOG_GAME_UNAVAILABLE`로 거부한다. UI만 숨기는 우회를 막는다.
- 회귀 테스트: `tests/test_game_execution_status.py::test_placeholder_catalog_is_visible_but_cannot_be_installed`, `tests/run_game_execution_browser.js`의 `placeholder catalog entries show 미구현 reason and offer no install button`.

---

## 9. 보안·격리 검증

| 검증 항목 | 결과 | 근거 |
| :--- | :--- | :--- |
| 익명 접근 거부 | 통과 | 게임 API/콘텐츠/서버 모듈은 인증 세션 요구 |
| 학생 → 교사 경로 접근 거부 | 통과 | 라이브 E2E에서 관제실 차단 확인 |
| 학급 간 티켓 재사용 거부 | 통과 | `expired, foreign scope/instance and forged tickets fail closed` |
| 게임 간 티켓 재사용 거부 | 통과 | 동일 + 역할/경로 바인딩 |
| 만료·철회 권한 거부 | 통과 | 만료 티켓, 철회 워크플로 테스트 |
| 위조 Origin 거부 | 통과 | `ORIGIN_REJECTED` (라이브 E2E에서도 확인) |
| 경로 순회 차단 | 통과 | `gateway rejects traversals...`, `static file validation blocks traversal...` |
| 실행 용량 초과 거부 | 통과 | `THINKGROW_MAX_GAME_ENGINES` 상한, 초과 시 실패 폐쇄 |
| 정답 비노출 | 통과 | 콘텐츠 서버 채점, 미니게임 정답 키 미전송 |
| 클라이언트 점수 ≠ 공식 성적 | 통과 | `official_grade: false`, `record_kind` 분리 |
| 서버 모듈 코드 격리 | 통과 | 번들 엔진 프로세스에서 미실행, 별도 컨테이너 |
| 종료/복귀 경로 | 통과 | 교사·학생 역할별 종료 링크, 샌드박스 환경 인라인 주입 |
| 거짓 성공 상태 방지 | 통과 | 환경 미구성 시 `환경 차단` 사유·재시도·미리보기만 노출 |
| 자리표시자 설치 우회 차단 | 통과 | `can_install: false` + UI 설치 버튼 없음 + API `403 CATALOG_GAME_UNAVAILABLE` |

추가로 `tests/test_game_gateway.js`, `tests/test_game_hub.js`, `tests/test_game_security.js`에서 레거시/공유 모드의 공개·학생 동작, QR 중앙 로그인, 그룹 코드, iframe 단일 로드, 리더보드 텍스트 이스케이프, 설치 모듈 안전 렌더, 서명 배지, TLS 경계, WebSocket 프레임 크기 제한 등을 확인했다.

---

## 10. 자산·허용 목록·헤더·라이선스

### 10.1 Hosting 산출물

| 항목 | 값 |
| :--- | :--- |
| 파일 수 | 350 |
| 총 크기 | 12,504,806 bytes (약 11.9 MiB) |
| 최대 파일 | `vendor/pdfjs/pdf.worker.mjs` 2,294,620 B |
| 정적 게임 | 6종, 8.9KB~384KB |
| 원격 CDN 의존 | 없음(React 문서 URL 1건은 실행 의존성 아님) |
| `production_ready` | `false` (의도적) |

### 10.2 허용 목록 / 라우팅

- Hosting rewrites: `/api/**`, `/vote/api/**`, `/health`, `/ready` → `think-grow-api` (us-central1).
- `/play/**`는 정적 Hosting 자산으로 서빙되며 샌드박스 CSP가 적용된다.
- Cloud Run `.dockerignore`/이미지 허용 목록에 게임 게이트웨이·서버 게임 파일·EduWorld 자산이 포함된다.
- 엔진/서버 모듈은 브라우저에서 직접 호출되지 않고 게이트웨이를 통해서만 접근한다.

### 10.3 보안 헤더

- 전역: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-cache`, `Content-Security-Policy: frame-ancestors 'self'; object-src 'none'; base-uri 'self'`.
- `/play/**`: 샌드박스 + `default-src 'self' 'unsafe-inline' data: blob:`, `connect-src 'self'`, `frame-ancestors 'self'`, `Access-Control-Allow-Origin: *`.

### 10.4 라이선스 검토

| 구성 요소 | 라이선스 |
| :--- | :--- |
| `pico` `ws` 8.22.0 | MIT |
| `edu-runner-3d` Prisma 6.19.3 | Apache-2.0 |
| Express 5.3.0 | MIT |
| React 19.3.0 / React DOM | MIT |
| Socket.IO 4.8.4 | MIT |
| Three.js 0.186.1 | MIT |
| qrcode 1.5.4 | MIT |
| lucide-react 1.56.0 | ISC |
| EduWorld `vendor/THREE_LICENSE.txt` | MIT |

- 모든 의존성은 저장소 내 번들/`node_modules`로 고정되어 있으며, 런타임 CDN 로드가 없다.
- 라이선스 고지 파일은 각 패키지에 포함되어 있다. 배포 시 NOTICE/저작자 고지 번들링을 확인해야 한다.

---

## 11. 테스트 실행 결과

| 구분 | 명령 | 결과 |
| :--- | :--- | :--- |
| 라이브 E2E (정적 6 + 콘텐츠 2) | `node tests/run_game_execution_live.js` | **36/36 pass** (태블릿 터치 드래그·콘텐츠 브라우저 플레이 포함) |
| 게이트웨이/런타임/보안 (Node) | `node --test tests/test_server_game_gateway.js tests/test_cloud_games_runtime.js tests/test_cloud_eduworld_registration.js tests/test_game_execution_handoff.js tests/test_game_gateway.js tests/test_game_hub.js tests/test_game_security.js` | **44/44 pass** |
| 브라우저 모의 (CDP) | `node tests/run_game_execution_browser.js` | **12/12 pass** |
| 실행 상태/산출물/자리표시자 (Python) | `python -B -m unittest discover -s tests -p 'test_game_execution_status.py'` | **8/8 pass** |
| 게임 Python 전체 | `python -B -m unittest discover -s tests -p 'test_game_*.py'` | **133/133 pass** |
| 콘텐츠 게임 | `python -B -m unittest discover -s tests -p 'test_game_content*.py'` | **12/12 pass** (에뮬레이터) |
| Firebase Phase 5 | `python -B -m unittest discover -s tests -p 'test_firebase_stage5.py'` | **12/12 pass** (Auth+Firestore+Storage 에뮬레이터) |
| Firebase 빌드 소스 | `python -B -m unittest discover -s tests -p 'test_firebase_build_source.py'` | **4/4 pass** |
| 서버 게임 파이프라인 | `python -B -m unittest discover -s tests -p 'test_server_game_pipeline.py'` | **43/43 pass** |
| 백업 범위 분류 | `python -B -c "from cloud import backup_scope as s; print(s.validate_coverage(), len(s.KNOWN_COLLECTIONS))"` | **True, 187/187** |

### 11.1 백업 계열 알려진 실패 (이번 게임 작업과 별개)

`python -B -m unittest discover -s tests -p 'test_firebase_backup*.py'`는 여전히 red다. 최종 실행 결과는 **133개 중 27 failures / 45 errors / 8 skipped**이며, 실패·오류의 원인은 백업 계획이 만들 수 있는 작업 수(`MAX_TASKS = 140`)보다 현재 포함 규칙의 링크 작업 수(**153**)가 많은 것이다. 로그에 `BACKUP_TOO_LARGE`가 87회 나타나고, 엔진·미디어·모듈 테스트가 기대한 세부 오류 코드 대신 `BACKUP_TOO_LARGE`를 받는다.

- 이 문제는 이번 작업 이전 `HEAD`에서도 링크 작업 152개로 이미 `MAX_TASKS=140`을 초과해 발생했다.
- 이번 백업 범위 분류 추가로 링크가 1개 늘어 153개가 됐지만, `MAX_TASKS`는 의도적으로 올리지 않았다. 범위 증가를 자동으로 통과시키기보다 별도 검토 대상으로 남기기 위함이다.
- 따라서 `test_firebase_backup*.py`의 `BACKUP_TOO_LARGE` 실패/연쇄 오류는 **이번 게임 실행 작업의 회귀가 아니며, 숨기지 않고 별도 이슈로 기록**한다.
- 백업 범위의 완전성 자체(`validate_coverage()`와 187개 컬렉션 분류)는 통과한다.

`tests/test_external_links.py`도 **24개 중 2 failures / 1 error**로 red다. 테스트가 `NOW = 2026-10-28 09:00 UTC`를 고정한 채 링크 만료를 실제 현재 시각 기준으로 만들기 때문에, 2026-10-30 실행에서는 만료 시각이 이미 과거가 되어 만료 경계·연장 테스트 3건이 어긋난다. 이는 백업 범위 분류 변경과 무관하며, 해당 모듈의 `validate_coverage()` 단언은 통과한다. 날짜 주입 가능한 테스트 수정이 별도로 필요하다.

### 11.2 백업 범위 누락 해소 (서버 게임 파이프라인 42/43 → 43/43)

이전 실행에서 `test_backup_scope_contains_server_game_submissions`가 다음 누락으로 실패했다.

```text
ScopeError: unclassified source collections: chunks, items, mappings, migrationV3Jobs,
notificationEmailChallenges, notificationEmailDigests, notificationJobs,
notificationRateLimits, notificationSettings, pushSubscriptions
```

`cloud/backup_scope.py`에서 다음을 명시적으로 분류했다.

- `migrationV3Jobs`: 교사 소유(`owner_id`) 런타임 원장으로 포함. 완료된 이관 결과를 복원했을 때 과제 검토 상태가 유지되도록 하되, 진행 중 업로드는 재개하지 않는다.
- `items`, `chunks`, `mappings`: `migrationV3Jobs` 하위의 업로드 스테이징. 원본 결과가 권위 컬렉션에 있으므로 백업에서 제외한다.
- `migrationV3Pairs`, `migrationV3Rates`, `migrationV3Sources`, `migrationV3Tokens`: 단기 페어링·레이트리밋·완료 잠금·15분 접근 토큰. 복원으로 재생되지 않도록 제외한다.
- `notificationSettings`, `pushSubscriptions`, `notificationEmailChallenges`, `notificationRateLimits`, `notificationJobs`, `notificationEmailDigests`: 알림 동의·기기 엔드포인트·OTP·발송 큐. 복원이 동의를 되살리거나 메일/푸시를 재발송하지 않도록 제외한다.
- `KNOWN_COLLECTIONS`를 **187개**로 갱신하고 `validate_coverage()`가 `True`임을 확인했다.

이 변경으로 `tests/test_server_game_pipeline.py`가 **43/43**으로 회복됐다. 테스트 자체를 완화하거나 실패를 skip하지 않았다.

### 11.3 Phase 5 설치 테스트 픽스처 갱신

`quiz-cards`/`speed-math`를 의도적으로 설치 불가로 바꾼 뒤, Phase 5 테스트가 여전히 `quiz-cards` 카탈로그 설치를 기대해 1건 실패했다. 제품 동작을 되돌리는 대신 테스트를 의도에 맞게 고쳤다.

- 카탈로그 항목이 `can_install: false`와 사유를 가지는지 확인한다.
- 카탈로그 설치가 `403 CATALOG_GAME_UNAVAILABLE`로 거부되는지 확인한다.
- 동일 패키지를 **서명 패키지**로 설치해 불변 설치·중복 설치·업그레이드·롤백·실패 안전 경로를 계속 검증한다.

---

## 12. 미실행 / 사용 불가 항목

| 항목 | 상태 | 이유 |
| :--- | :--- | :--- |
| 실제 Cloud Run 엔진 온라인 실행 | 미실행 | 엔진 오리진/브리지 비밀 미구성, 배포 금지 |
| 실제 Firebase Hosting/운영 프로젝트 | 미실행 | 운영 리소스 생성·변경 금지 |
| 실제 교사/학생 계정, 실제 학급 | 미실행 | 개인정보·운영 데이터 보호 |
| 학교 Wi-Fi, 35대 태블릿 동시 부하 | 미실행 | 환경 없음 |
| 프로젝터/대형 화면 | 미실행 | 환경 없음 |
| 방화벽/프록시 우회 검증 | 미실행 | 학교 네트워크 접근 불가 |
| 서버 모듈 온라인 세션 | 미실행 | `THINKGROW_SERVER_GAMES_ENABLED` 미설정 |
| 실제 물리 태블릿 터치/회전 | 미실행 | CDP `Input.dispatchTouchEvent` + 뷰포트 에뮬레이션만 사용 |
| 검토자 환경에서 라이브 E2E 독립 재현 | 미확인 | 재현용 `scripts/start_demo_emulators.ps1`과 36/36 원시 로그를 제공하지만, 별도 검토 환경에서 재실행한 기록은 아직 없음 |

---

## 13. 결론 및 권고

1. **정적 게임 6종과 콘텐츠 게임 2종, 총 8종이 실제 API·Hosting 산출물·Chrome에서 `실행 확인`됐다.** 특히 `drawer-sort`는 820×1180 태블릿 터치로 6/6 아이템을 배치해 스테이지 클리어까지 확인했고, `question-quiz`/`class-goal`은 합성 문항 세트로 교사 시작→학생 답안→완료/종료까지 실제 페이지에서 확인했다.
2. **콘텐츠 게임의 흐름은 승격됐지만 문항 유형 커버리지는 넓혀야 한다.** 이번 브라우저 픽스처는 `true_false` 2문항이다. 나머지 5개 유형과 서술형·첨부 세트의 브라우저 렌더·입력은 추가 확인이 필요하다.
3. **번들 엔진 5종과 승인 서버 모듈은 게이트웨이·격리·전송·복구 계약이 검증됐으나, 실행 환경 미구성으로 `환경 차단`이다.** 브라우저 하네스는 `playwright` 미설치로 중단되며, 엔진 오리진/브리지 비밀과 `THINKGROW_SERVER_GAMES_ENABLED`도 설정되지 않았다.
4. **카탈로그의 `quiz-cards`/`speed-math`는 게임 로직이 없는 자리표시자이므로 `미구현`으로 노출하고 설치를 차단했다.** 관제실은 사유를 표시하고 설치 버튼을 숨기며, 서버도 `403 CATALOG_GAME_UNAVAILABLE`로 거부한다. Phase 5 설치 테스트는 서명 패키지로 설치 경로를 계속 검증한다.
5. **라이브 E2E 36/36은 작업 환경의 실제 실행 기록이다.** 재현을 위해 `scripts/start_demo_emulators.ps1`을 추가해 세 에뮬레이터를 한 번에 기동할 수 있게 했고, Storage(9199) 기동을 실제로 확인했다. 다만 검토자 환경에서의 독립 재실행 기록은 아직 없으므로 동일 결과를 과장하지 않고 절차와 원시 로그를 함께 남긴다.
6. **운영 배포 전 필수 확인**:
   - 실제 Cloud Run에서 엔진 5종 기동·콜드 스타트·메모리/CPU 한도 측정
   - 35대 동시 접속 및 학교 네트워크에서 WS/SSE 재연결·복구 확인
   - 브라우저 하네스용 Playwright 설치(또는 대체 드라이버)와 엔진/서버 모듈 환경 변수 구성
   - 콘텐츠 게임의 나머지 문항 유형·서술형/첨부 세트 브라우저 확인
   - 서버 모듈 승인·배포·티켓 흐름 실환경 확인
   - 백업 계획의 `MAX_TASKS`(140) 대 링크 작업(153) 정책을 별도 검토해 범위 증가를 안전하게 수용할지 결정

---

## 14. 재현 방법

```powershell
# 1) demo 에뮬레이터 기동 (Auth 9099, Firestore 8085, Storage 9199)
#    이미 떠 있는 에뮬레이터는 재사용하고, 없는 것만 기동한다.
#    다른 에뮬레이터 묶음이 허브 포트를 쓰면 임시 설정으로 허브/로깅 포트를 옮긴다.
powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1

# 포트가 다르면 아래 환경 변수로 라이브 E2E에 알려준다.
$env:THINKGROW_AUTH_EMULATOR='127.0.0.1:9099'
$env:THINKGROW_FIRESTORE_EMULATOR='127.0.0.1:8085'
$env:THINKGROW_STORAGE_EMULATOR='127.0.0.1:9199'

# 2) Hosting 산출물 준비
python -B scripts/firebase_prepare.py --output dist/game-execution-20261029

# 3) 라이브 E2E (실제 API + Hosting + Chrome, 정적 6종 + 콘텐츠 2종)
#    세 에뮬레이터 중 하나라도 닿지 않으면 어떤 포트가 문제인지 출력하고 중단한다.
node tests/run_game_execution_live.js

# 4) 게이트웨이/보안/복귀 계약
node --test tests/test_server_game_gateway.js tests/test_cloud_games_runtime.js `
  tests/test_cloud_eduworld_registration.js tests/test_game_execution_handoff.js `
  tests/test_game_gateway.js tests/test_game_hub.js tests/test_game_security.js

# 5) 브라우저 모의 검사
node tests/run_game_execution_browser.js

# 6) Python 게임/콘텐츠/상태 검사
$env:THINKGROW_ENV='emulator'; $env:GCLOUD_PROJECT='demo-think-grow'
$env:FIREBASE_AUTH_EMULATOR_HOST='127.0.0.1:9099'
$env:FIRESTORE_EMULATOR_HOST='127.0.0.1:8085'
$env:FIREBASE_STORAGE_EMULATOR_HOST='127.0.0.1:9199'
$env:STORAGE_EMULATOR_HOST='http://127.0.0.1:9199'
python -B -m unittest discover -s tests -p 'test_game_*.py'
python -B -m unittest discover -s tests -p 'test_game_content*.py'
python -B -m unittest discover -s tests -p 'test_firebase_stage5.py'

# 7) 검증 후 에뮬레이터 정지
powershell -ExecutionPolicy Bypass -File scripts/start_demo_emulators.ps1 -Stop
```

> `tests` 디렉터리에는 `__init__.py`가 없으므로 `python -m unittest tests.test_...` 형태가 아니라 `discover -s tests -p '...'` 형태를 사용한다.

> 라이브 E2E는 시작 시 `THINKGROW_ENGINE_ORIGIN`, `THINKGROW_ENGINE_BRIDGE_SECRET`, `THINKGROW_SERVER_GAMES_ENABLED`를 제거해 엔진/서버 모듈이 **환경 차단**으로 표시되는지도 함께 확인한다.
