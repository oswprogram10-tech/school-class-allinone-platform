# 게임 실행 완료 계획 — 1차 묶음 완료 보고서 (OpenCode 실행)

- 작성일: 2026-10-30
- 작성: OpenCode 작업 에이전트 (모델 `deepseek-ai/DeepSeek-V4.1-Flash-1017`, 공급자 `river`)
- 작업 루트: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
- 브랜치/HEAD: `codex/integrate-remote-main-20261019` / `688f2ef5`
- 범위: `docs/game-modules/online-game-execution-completion-plan-2026-10-30.md`의 **5장 1차 묶음(1-1, 1-2, 1-3)만**
- 제외: 2차 묶음(번들 엔진·승인 서버 게임), 3차 묶음(온라인 배포). 커밋·푸시·배포·패키지 설치·실데이터 사용 없음.

이 문서는 **2026-10-30 Codex 독립 재검수와 별개의 OpenCode 실행 결과**다. 기존 검수 기록을 삭제하거나 “최초부터 통과”로 바꾸지 않았고, 이전에 실패했던 항목은 원인과 수정 내용을 함께 적었다.

---

## 1. 결과 요약

| 영역 | 상태 | 결과 | 근거 |
|---|---|---|---|
| 1-1 브라우저 모의 CDP | 완료 | P2 보완 후 5회 연속 통과, 회당 14/14 | `browser-p2-run1.log` … `browser-p2-run5.log` |
| 1-1 에뮬레이터 기동·정리 | 완료 | 실행별 RunId/StateFile 종료, A/B 소유권·완전 재사용 분리 확인 | `emulator-scope-p2.log`, `emulator-reuse-p2.log`, `emulator-process-evidence.md` |
| 1-2 콘텐츠 게임 6유형 × 2모드 | 완료 | P2 보완 후 라이브 E2E 68/68 (2회 연속) | `live-e2e-p2-final.log` |
| 1-2 교사 종료·학생 복귀 | 완료 | 두 모드 실제 종료 버튼, 학생 화면 반응, 정적/미니/콘텐츠 실제 복귀 클릭 | 라이브 E2E, 브라우저 모의 CDP |
| 1-2 서술형 | 의도적 미지원 확인 | 교사 UI 비활성+이유, API 409, 학생 우회 403 | 라이브 E2E |
| 1-2 첨부·리치 텍스트 | 명시적 거부/텍스트 렌더 확인 | 첨부 문항 409 거부, HTML 미해석 | `python-game-content.log`, 라이브 E2E |
| 1-3 백업 상한 | 완료 | 원인 재현 후 160으로 조정, 구조 불변식 고정 | `python-backup-emulator.log` |
| 1-3 외부 링크 | 완료 | 동일 주입 시계, 경계/연장/권한 26/26 | `python-external-links.log` |
| 전체 회귀 | 완료 | 게임 134, Node 44/44, 파이프라인 43, Stage5 12, 백업 136, 스케줄 20 | 6장 |
| 2차/3차 묶음 | 미실행 | 계획대로 범위 밖 | — |
| 물리 태블릿·학교망·35대 부하 | 환경 차단 | 미검증으로 남김 | — |

---

## 2. 기준선과 변경 범위

### 2-1. 시작 시점

- 절대 경로: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
- 브랜치: `codex/integrate-remote-main-20261019`
- HEAD: `688f2ef5`
- 변경/미추적 항목: 119개(수정 42, 미추적 77). 이관·알림·EduWorld 등 기존 진행 작업이 섞여 있었고, 이번 작업은 해당 파일을 되돌리거나 일괄 정리하지 않았다.
- 종료 시점 변경/미추적 항목: 127개. 증가분은 이번 단계의 산출물(콘텐츠 교사 JS P2 수정, 보고서·테스트·스크립트)과 기존 미추적 문서이며, 실행 로그는 `.gitignore`의 `*.log` 규칙으로 추적되지 않는다.
- 시작 시점의 전체 `git status --porcelain` 목록은 세션 기록에 남아 있고, P2 보완 전 종료 시점은 `.mece/runs/game-completion-phase1-20261030/working-tree-state-end.txt`, P2 보완 후는 `working-tree-state-p2-end.txt`에 저장했다. 시작 시점 이후 기존 항목을 삭제하거나 되돌리지 않았다.

### 2-2. 이번 단계에서 수정한 파일

| 파일 | 변경 |
|---|---|
| `tests/run_game_execution_browser.js` | 복귀 링크를 요소 존재가 아니라 `readyState`·정확한 pathname·정확한 href로 대기하고, 미니게임/콘텐츠 학생 링크를 실제 클릭해 학생 허브 도착·세션 유지·교사 경로 미노출 확인. Chrome 트리 종료·프로필 재시도 삭제·watchdog/SIGINT 정리 추가 |
| `scripts/start_demo_emulators.ps1` | 프로세스 트리/프로젝트/서비스 프로브 신원 확인, 실행마다 RunId·상태 파일 생성(완전 재사용 포함), `-Stop -RunId`/`-StateFile` 한 실행만 종료, 별도 `-StopAll`, 충돌 시 종료 코드 2 |
| `tests/run_game_execution_live.js` | 6유형 × 2모드 브라우저 검증, 교사 실제 종료 버튼·학생 화면 반응·정적/미니/콘텐츠 실제 복귀 클릭, 오류/중복/새로고침/2학생/타학급/키 노출/오버플로/한글 입력, 실패·중단 정리 강화 |
| `cloud/site/cloud-game-content-teacher.js` | 공동 목표가 완료된 뒤에도 교사가 실제 종료 버튼으로 방을 닫을 수 있도록 `completed` 세션에 종료 제어 유지 |
| `cloud/backup_service.py` | `MAX_TASKS` 140 → 160, 구조적 근거 주석 |
| `tests/test_firebase_backup.py` | 구조 상한 불변식, 작업 수=범위(문서량 아님), ID 집합 경계 테스트 |
| `tests/test_external_links.py` | 생성·검증 동일 주입 시계, 만료 경계, 연장, 권한, 365일 경계 테스트 |
| `cloud/game_content.py` | 첨부 문항 라이브러리 비활성+한글 이유, `create_set` 409 `QUESTION_ATTACHMENT_UNSUPPORTED` |
| `tests/test_game_content.py` | 첨부 문항 거부/이유 회귀 |
| `docs/game-modules/phase1-completion-report-2026-10-30.md` | 이 보고서(신규) |
| `.mece/runs/game-completion-phase1-20261030/*` | 실행 로그·증거(신규, 비추적) |

`tests/run_game_execution_browser.js`, `tests/run_game_execution_live.js`, `scripts/start_demo_emulators.ps1`은 이전 단계부터 미추적 상태였으며, 이번에 내용을 수정했다. 기존 소스·데이터·백업·키·배포 상태는 건드리지 않았다.

---

## 3. 1-1. 브라우저 검증 안정화

### 3-1. 복귀 링크 첫 실행 경합

**증상**: 브라우저 모의 CDP 첫 실행에서 교사 복귀 링크 확인이 일시적으로 실패하고 재실행에서는 통과했다(계획 2장에 기록된 Codex 관찰).

**원인**: 학생용 페이지의 종료 앵커는 기본값이 학생 경로이고, `return=console`일 때 뒤따르는 동기 인라인 스크립트가 href를 교사 콘솔 경로로 바꾼다. CDP가 앵커 삽입 직후·인라인 재작성 직전에 평가하면 일시적인 학생 href를 관찰한다. 요소 존재만 기다린 것이 원인이다.

**수정**: 고정 지연이나 무조건 재시도로 숨기지 않고, 다음 조건을 모두 만족할 때까지 상태 기반으로 대기한다.

1. `document.readyState === 'complete'`
2. `location.pathname`이 기대 경로와 정확히 일치
3. 앵커의 `href`가 기대 URL과 정확히 일치

**결과**: P2 보완 후 최종 코드로 5회 연속 실행, 매회 **14/14** 통과(총 70검사). 미니게임(`fraction_blitz`)과 콘텐츠 학생 화면의 복귀 링크는 href 확인에 그치지 않고 실제 클릭한 뒤 학생 허브 경로·학생 역할 세션·교사 경로 미노출까지 확인한다. 로그: `.mece/runs/game-completion-phase1-20261030/browser-p2-run1.log` … `browser-p2-run5.log`

### 3-2. 에뮬레이터 기동·정리

**바꾼 동작**

- 포트가 열렸다는 이유만으로 재사용하지 않는다. 최대 5대 상위 프로세스까지 추적해 `firebase emulators:start --project demo-think-grow` 트리인지 확인하고, Auth/Firestore/Storage별 프로브까지 통과해야 재사용한다.
- 알 수 없는 리스너는 건드리지 않고 `refusing to reuse ...`와 함께 종료 코드 2로 멈춘다.
- 실행마다 **RunId와 상태 파일**을 만든다. 일부 서비스를 새로 시작하든, 세 서비스를 모두 재사용하든 상태 파일을 남기고 화면에 RunId·경로·종료 명령을 출력한다.
- `-Stop`은 **한 실행만** 선택한다. `-RunId` 또는 `-StateFile`이 없으면 종료 코드 2로 거부하고, 지정한 상태 파일에 기록된 프로세스만 PID·시작 시각(±3초)·명령줄이 모두 일치할 때 종료한다. 포트 소유 프로세스나 모든 Firebase CLI, 같은 디렉터리의 다른 상태 파일은 건드리지 않는다.
- 여러 실행을 정리해야 할 때는 별도 `-StopAll`을 명시해야 한다. `-Stop`/`-StopAll` 동시 지정과 `-StopAll`+`-RunId`/`-StateFile` 조합은 종료 코드 2로 거부한다.
- 프로세스를 시작하지 않은 재사용 실행의 상태 파일은 `-Stop` 시 “시작한 프로세스 없음”으로 처리하고 상태 파일만 지운다. 따라서 B 실행이 A의 에뮬레이터를 재사용한 뒤 B를 종료해도 A는 유지된다.
- 기동 후 신원 확인에 실패하면 이번 실행이 시작한 트리만 종료하고 상태 파일을 지운다.
- 다른 Firebase CLI가 허브/로깅 포트를 쓰고 있으면 저장소 밖 임시 config로 공존한다(저장소에 파일 생성 없음).

**관찰 결과**

- 기존 Auth 28400, Firestore 4580은 재사용만 했고 종료하지 않았다.
- 이번에 시작한 Storage 35280은 서비스 프로브로 확인했고, 상태 파일 `20261030-023445-49596.json`에 기록됐다.
- `-Stop`은 이전에 이 스크립트가 시작한 Storage만 종료했고 Auth/Firestore는 계속 살아 있었다(이후 최종 검증을 위해 Storage를 다시 기동한 것이 현재 35280이다).
- 더미 리스너 충돌에서는 종료 코드 2로 멈추고 더미를 건드리지 않았다.
- PID 재사용을 흉내 낸 상태 파일은 `pid-reused`로 보고하고 상태 파일을 남긴 채 대상 프로세스를 건드리지 않았다.
- 최종 라이브 E2E 직후 테스트가 만든 Chrome/API 프로세스와 최근 프로필은 0개였고, 에뮬레이터 3종은 유지됐다.
- 브라우저 모의 CDP도 같은 방식으로 `taskkill /T /F`, 프로필 삭제 6회 재시도, watchdog·SIGINT/SIGTERM 정리를 적용했다. 수정 후 5회 실행에서 Chrome 프로세스와 `thinkgrow-cdp-*` 프로필이 하나도 남지 않았다.

- **P2 보완 검증**: 격리된 상태 디렉터리와 더미 프로세스 A/B로 19개 검사를 통과했다. 대상 없는 `-Stop`과 없는 RunId는 exit 2, B 종료는 B만 종료하고 A와 A 상태 파일을 유지, A 종료는 A만 정리, 프로세스 없는 재사용 상태는 no-op으로 파일만 제거, v2 상태 파일은 `-StateFile`로 선택했을 때만 기록된 프로세스를 정리, `-StopAll`은 명시했을 때만 기록된 C/D를 종료, `-Stop`+`-StopAll`은 거부했다. 로그: `emulator-scope-p2.log`.
- **완전 재사용 실행**: 실제 Auth 28400/Firestore 4580/Storage 35280을 재사용한 실행이 RunId `20261030-032739-702660`과 시작 프로세스 0개 상태 파일을 만들었다. 그 RunId만 `-Stop`하자 상태 파일만 제거되고 세 포트와 PID는 그대로 유지됐다. 로그: `emulator-reuse-p2.log`. 기존 실제 상태 파일 `20261030-023445-49596.json`은 선택·삭제하지 않았다.

상세 증거: `.mece/runs/game-completion-phase1-20261030/emulator-process-evidence.md`

---

## 4. 1-2. 콘텐츠 게임 6유형 × 2모드

실제 Hosting 페이지 + 실제 API + `demo-think-grow` 에뮬레이터 + Chrome CDP로 검증했다. 합성 교사 1명, 합성 학급 2개, 합성 학생 2명, 합성 문항 6개만 사용했다.

### 4-1. 결과표

| 문항 유형 | question-quiz | class-goal | 정답 처리 | 오답/빈 입력 재제출 | 오답 피드백 키 노출 |
|---|---|---|---|---|---|
| `true_false` | 통과 | 통과 | 서버 채점, +2 | 빈 값은 형식 오류로 시도 미소모, 오답 1회 | 없음 |
| `multiple_choice` | 통과 | 통과 | +3 (누적 5) | 빈 값/오답 모두 오답 처리 | 없음 |
| `matching` | 통과 | 통과 | +2 (누적 7) | 빈 연결은 형식 오류, 오답 1회 | 없음 |
| `ordering` | 통과 | 통과 | +4 (누적 11) | 잘못된 순서 2회 | 없음 |
| `short_answer` | 통과 | 통과 | +5 (누적 16) | 빈 값/오답, 한글+특수문자 `물(H₂O)` 실제 입력 | 없음 |
| `fill_in_blank` | 통과 | 통과 | +4 (누적 20) | 빈 칸/오답, `구름☁` 실제 입력 | 없음 |

- 두 모드 모두 **학생 A가 6유형을 순서대로 모두 UI로 풀이**했고, 각 유형마다 오답/빈 입력 재제출 후 정답으로 진행했다.
- 두 모드 모두 **학생 B가 6유형을 완료**했고, 학생 B는 오류/중복/권한 검증도 수행했다.
- `question-quiz`: 세션 상태 `running`, 팀 진행도 0 유지(개인 진행만).
- `class-goal`: 목표 12(6문항 × 2명), 두 학생이 각 6문항을 기여해 서버 기록 **12/12**, 상태 `completed`.
- 학생 화면 뷰포트 820×1180에서 각 유형 렌더 후 `scrollWidth - innerWidth ≤ 2px` 확인.

### 4-2. 함께 확인한 항목

| 항목 | 결과 |
|---|---|
| 정답 키 비노출 | API 투영과 DOM에서 `correct_answer`, `canonical_answer`, `correct_option_id`, `acceptable_answers`, `explanation`, `ordered_ids`, `pairs` 미포함. matching 정규 ID(`left-*`)도 투영/DOM에 없음 |
| 새로고침 복구 | 2유형 완료 후 새로고침 → 점수 유지, 3번째 문항에서 재개, 키 미노출. 학생 B는 1문항 후 새로고침 → 2번째 문항에서 재개 |
| 중복 제출 | 같은 `request_id` 재전송은 저장 결과 재생(`idempotent_replay`), 다른 답으로 재전송은 409 `IDEMPOTENCY_CONFLICT` |
| 잘못된 입력 | 6유형 모두 형식 오류 400 `INVALID_ANSWER`, 세트 밖 문항 403 `QUESTION_NOT_IN_SESSION`, 클라이언트 `score` 필드 400. 거부된 요청은 시도 수를 소모하지 않음 |
| 타 학급 차단 | 다른 학급 ID로 세션 조회/답안 제출 시 403 `CLASS_ACCESS_DENIED` |
| 학생 권한 | 학생이 `/api/games/content-start` 직접 호출 시 403 `CLASS_ACCESS_DENIED` |
| 교사 종료 | 두 모드 모두 교사 페이지의 실제 `게임 종료` 버튼 클릭 → 한글 확인 문구·버튼 숨김 → 서버 세션 `stopped` 확인. 종료 후 학생 화면은 종료 카드 표시, 답안 제출은 403 `GAME_ACCESS_REVOKED` |
| 학생 복귀 | 정적 `drawer-sort`, 미니 `fraction_blitz`, 콘텐츠 두 모드에서 실제 복귀 링크 클릭 → `/학생용_프로그램/essay.html` 도착, 학생 역할 세션 유지, 교사 경로(`교사용_프로그램`, `cloud-games`) 미노출 |
| 한글·특수문자 | `물(H₂O)`, `구름☁`를 `Input.insertText`로 입력해 정답 처리. NFKC 정규화 계약과 일치 |
| HTML 본문 | `<b>직접 입력</b>`이 굵게 해석되지 않고 텍스트로 표시됨(리치 텍스트 미지원 확인) |

### 4-3. 서술형·첨부

- **서술형**: 교사 문항 목록에서 체크박스 비활성 + 한글 이유 표시. 세트 생성 API는 409 `QUESTION_TYPE_UNSUPPORTED`. 자동 채점·보상은 추가하지 않았다.
- **첨부**: 콘텐츠 게임 스냅샷은 텍스트 전용이라 첨부 뷰어가 없다. 이전에는 첨부가 조용히 빠진 채 학생에게 불완전한 문항이 나갈 수 있었다. 이제
  - 라이브러리에서 `eligible=false`, `attachment_count`, 한글 이유를 표시하고
  - `create_set`이 409 `QUESTION_ATTACHMENT_UNSUPPORTED`로 **세트 전체를 거부**하며 부분 저장을 하지 않는다.
  - 첨부 시스템을 새로 만들지는 않았다. 실제 첨부 표시가 필요하면 별도 기획·권한·렌더 계약이 필요하다.

### 4-4. 교사 종료·학생 복귀 실제 UI 검증 (P2 보완)

이전 62개 라이브 검사는 콘텐츠 종료를 `/api/games/content-stop` 직접 호출로 대체했고, 학생 복귀는 링크 존재/href만 확인했다. 이번 보완은 행위 자체를 UI로 수행한다.

1. 교사 세션으로 `game-content-teacher.html`을 열고 `#mode`를 해당 모드로 선택한다.
2. 실제 `#stop` 버튼을 클릭하고 `게임 방을 종료했습니다. 검증된 학습 기록은 보존됩니다.` 문구와 버튼 숨김을 기다린다.
3. `content-session` API로 서버 세션 `stopped`를 확인한다(증거 보강, 종료 행위 대체 아님).
4. 학생 세션으로 콘텐츠 학생 페이지를 새로 열어 `#game` 숨김·종료 카드·`게임이 종료되었습니다. 결과는 공식 성적이 아닙니다.` 문구를 확인하고, 종료 후 답안 제출이 403 `GAME_ACCESS_REVOKED`인지 확인한다.
5. 학생이 콘텐츠 상단 복귀 링크를 실제 클릭해 학생 허브에 도착하고, `/api/essay/session` 역할이 `student`이며 교사 경로가 없음을 확인한다.
6. 정적 `drawer-sort`와 미니 `fraction_blitz`에서는 주입된 `#thinkgrow-game-exit`의 최종 href를 기다린 뒤 실제 클릭해 같은 학생 허브 조건을 확인한다.

검증 중 **공동 목표 세션이 목표 12/12에 도달하면 상태가 `completed`가 되어 교사 페이지의 종료 버튼이 숨겨지는 문제**를 발견했다. 교사가 완료된 방을 닫을 수 없어 두 모드 모두 실제 버튼으로 종료한다는 조건을 만족할 수 없었다. `cloud-game-content-teacher.js`가 `running`뿐 아니라 `completed` 세션에도 종료 제어를 유지하도록 최소 수정했고, 서버의 기존 `stop_game` 동작(room/session을 `stopped`로 변경)을 그대로 사용했다.

첫 보완 실행은 위 수정 전 `class-goal` 종료 제어 대기에서 실패했고, 수정 후 라이브 E2E를 두 번 연속 **68/68**로 통과했다. 로그: `live-e2e-p2-final.log`. 브라우저 모의 CDP도 5회 × **14/14**로 통과했다.

---

## 5. 1-3. 백업·외부 링크 회귀 복구

### 5-1. 백업 작업 수 상한

**재현·측정**

| 측정 | 값 | 의미 |
|---|---|---|
| 포함 규칙 수 | 152개 | 백업 범위 컬렉션 |
| 구조적 (규칙, 링크) 쌍 | **153개** | 계획이 만들 수 있는 최대 작업 수 |
| 학급 없는 교사 1명 | **44개** | 고정 최소 작업 |
| 합성 학급 1개 + 학생·문항·미디어가 있는 교사 | **141개** | 기존 상한 140을 이미 초과 |

즉 실패 원인은 “문서가 너무 많아서”가 아니라 **상한이 구조적 최대치보다 낮았기 때문**이다. 합성 학급 하나만 있어도 141 > 140으로 `BACKUP_TOO_LARGE`가 날 수 있음을 재현했다.

**수정 방향**

- 무제한 상향이 아니라, 구조적 최대치 153 + 여유 7로 `MAX_TASKS=160`을 정하고 주석에 근거를 남겼다.
- 작업 수는 문서 수가 아니라 범위(링크 패밀리)에 비례한다. 문서가 늘면 각 작업의 `ids` 목록이 커질 뿐이다.
- 읽기는 이미 `MAX_QUERY_CHUNK=30`, `MAX_GET_CHUNK=300`으로 청크 처리되고, 실행은 `cursor`/`deadline`을 `backupRuns`에 저장해 중단 후 재개한다. 이 구조는 그대로 유지했다(새 배치 시스템을 만들지 않음).
- 새 테스트가 153 ≤ 160 불변식을 고정하므로, 향후 범위가 늘어 160을 넘으면 테스트가 먼저 실패해 검토를 강제한다.

**복구 안전성**

- 복구 시 계정 권한·만료 토큰·알림 동의·발송 큐·이관 토큰이 되살아나지 않는 기존 제외 원칙을 유지했다. 제외 규칙 35개에 `engineSessions`, `engineEntryTokens`, `oidcAccessTokens`, `migrationV3Tokens`, `notificationSettings`, `notificationJobs`, `notificationEmailChallenges`, `notificationRateLimits`, `classExternalLinks` 등이 포함된다.
- 활성 복구는 기존 문서를 덮어쓰지 않고 충돌 시 차단하며, 실패 시 생성 문서/미디어를 롤백한다.
- 외부 링크 컬렉션은 백업·복구에서 제외되어, 오래된 백업으로 만료·철회된 링크가 되살아나지 않는다.

**경계·재개·복구 검증**

- 경계: 구조적 153/상한 160 불변식, ID 집합 상한(`MAX_IDS_PER_SET`) 경계에서 정확히 허용되고 1개 초과 시 `BACKUP_TOO_LARGE`로 거부되는 테스트가 통과했다.
- 재개: `test_resumable_cursor`가 첫 실행을 `running`/`resumable`로 중단시킨 뒤 같은 `run_id`로 이어 실행해 `complete`가 되는 것을 확인했다. 완료된 멱등 키 재실행은 같은 run을 그대로 반환한다.
- 복구: 충돌 시 덮어쓰지 않고 차단, 실패 시 생성 문서/미디어 롤백, 변조된 조각은 preview/rehearse에서 실패, 복구 대상 이름 검증(예약/운영 컬렉션 거부)이 모두 136개에 포함되어 통과했다.

**결과**: `test_firebase_backup*.py` **136개 통과, skip 0개**(에뮬레이터 환경변수 설정 상태). 스케줄 `test_firebase_backup_schedule.py` 20개 통과. 기존 `test_backup_schedule.py`는 7개 중 6개 통과·1개 skip이며 skip 사유는 코드가 명시한 “이 런타임에 IANA 시간대 DB 없음”이다(이번 변경과 무관).

### 5-2. 외부 링크

**원인**: 테스트가 링크를 실제 시계로 만든 뒤 검증만 과거 고정 시각으로 패치해, 생성 시각과 만료 판정 시각이 달랐다.

**수정**: 생성·검증·연장이 모두 같은 주입 시계(`cloud.external_links._now`)를 쓰도록 테스트를 맞췄다. 운영 만료 제한은 완화하지 않았다(1~365일 유지).

**추가 검증**

- 만료 **정확한 시각**에 목록에서 사라지고 열기가 `LINK_UNAVAILABLE`, 삭제 후 tombstone에 URL/제목이 남지 않음. 1마이크로초 전에는 열림.
- 연장은 같은 시계를 사용해 새 경계를 계산하고, 기존 경계가 지나도 연장된 링크는 열린다. 366일 연장은 거부된다.
- 다른 교사는 수정·철회 불가, 학생은 생성 불가, 다른 학급 학생은 조회·열기 불가.
- 365일 경계 생성 허용, 0일/366일 거부.

**결과**: `tests/test_external_links.py` **26개 통과**.

---

## 6. 필수 회귀 결과

| 검증 | 결과 | 로그 |
|---|---|---|
| 브라우저 모의 CDP (P2 보완 후 5회) | 5/5 실행, 회당 **14/14** | `browser-p2-run1.log` … `browser-p2-run5.log` |
| 라이브 E2E (정적 6 + 콘텐츠 6×2, P2 보완 후) | **68/68**, 2회 연속 | `live-e2e-p2-final.log` |
| 에뮬레이터 실행별 종료 (격리 더미 A/B·v2·재사용) | 19/19 + 완전 재사용 종료 확인 | `emulator-scope-p2.log`, `emulator-reuse-p2.log` |
| Node 게이트웨이·런타임·보안 7파일 | **44/44**, skip 0 | `node-gateway-security.log` |
| `test_game_*.py` | **134개 OK** | `python-test-game.log` |
| `test_server_game_pipeline.py` | **43개 OK** | `python-server-game-pipeline.log` |
| `test_firebase_stage5.py` (에뮬레이터 env) | **12개 OK**, skip 0 | `python-stage5-emulator.log` |
| `test_game_content*.py` | **13개 OK** | `python-game-content.log` |
| `test_firebase_backup*.py` (에뮬레이터 env) | **136개 OK**, skip 0 | `python-backup-emulator.log` |
| `test_firebase_backup_schedule.py` | **20개 OK** | `python-backup-schedule.log` |
| `test_backup_schedule.py` | 7개 중 6개 OK, 1 skip(IANA 시간대 DB 없음) | `python-backup-schedule-legacy.log` |
| `test_external_links.py` | **26개 OK** | `python-external-links.log` |

참고:

- 에뮬레이터 필수 검증은 skip을 통과로 계산하지 않았다. `test_firebase_stage5.py`와 백업 에뮬레이터 테스트는 Auth 9099 / Firestore 8085 / Storage 9199와 `demo-think-grow`를 명시적으로 설정한 상태에서 실행했고, 최종 기록에는 skip이 0이다.
- 이번 세션 중 환경변수 없이 실행했던 `python-stage5.log`(12 skip)는 **폐기된 중간 기록**이며, 최종 판정은 위 표의 에뮬레이터 설정 로그를 사용한다. 이 파일은 삭제하지 않고 남겨 재현 과정을 추적할 수 있게 했다. 백업은 환경변수 설정 후 최종 실행 기록만 보관했다.
- P2 보완은 PowerShell·브라우저 테스트·콘텐츠 교사 JS만 바꿨다. 따라서 Python·Node 게이트웨이·Stage5 수치는 이전 Codex 독립 검수(203/203, 136/136 등)와 OpenCode 기록을 그대로 인용하며, P2 보완 후 다시 실행했다고 주장하지 않는다.

---

## 7. 2026-10-30 Codex 재검수와의 차이

| 항목 | Codex 재검수(계획 2장) | 이번 OpenCode 실행 | 차이 |
|---|---|---|---|
| 라이브 E2E | 36/36 | **68/68** | 콘텐츠 6유형 × 2모드, 2학생, 오류/중복/새로고침/권한, 교사 실제 종료·학생 화면 반응·실제 복귀 클릭 추가 |
| 브라우저 모의 CDP | 12/12, 첫 실행 복귀 링크 불안정 | **5회 × 14/14** | 요소 존재 → 준비 상태+정확한 URL 대기, 미니/콘텐츠 복귀 실제 클릭 추가 |
| 게임 Python | 133 | 134 | 첨부 거부 회귀 1개 추가 |
| Node 게이트웨이·보안 | 44/44 | 44/44 | 동일 |
| 서버 게임 파이프라인 | 43/43 | 43/43 | 동일 |
| Firebase Phase 5 | 12/12 | 12/12(에뮬레이터 env 명시) | skip 없이 재확인 |
| 백업 전체 | `MAX_TASKS=140` 대비 153으로 실패 | 136/136 | 원인 재현 후 160 조정, 불변식 고정 |
| 외부 링크 | 고정 날짜 불일치로 실패 | 26/26 | 생성·검증 동일 주입 시계 |
| 첨부 문항 | 조용히 누락 가능 | 409 명시 거부 | 데이터 손실성 동작 제거 |

새로 발견해 수정한 것은 위 4가지(복귀 링크 경합, 백업 상한, 외부 링크 시계, 첨부 문항)다. 나머지는 기존 통과를 재확인한 것이다. “이번에 처음 통과했다”고 주장하지 않는다.

### 7-1. 2026-10-30 Codex P2 지적 보완

| 지적 | 이전 상태 | 보완 후 확인 |
|---|---|---|
| 에뮬레이터 `-Stop`이 공유 상태 디렉터리의 모든 파일을 순회 | 다른 실행의 정상 에뮬레이터까지 종료 대상이 될 수 있음 | 실행별 RunId/StateFile 필수 선택, plain `-Stop`은 exit 2, `-StopAll` 분리, A/B 소유권·완전 재사용 종료 확인 |
| 콘텐츠 종료가 API 직접 호출, 학생 복귀가 href/존재 확인 | 교사 버튼 이벤트·학생 화면 반응·실제 복귀를 놓칠 수 있음 | 두 모드 실제 `#stop` 클릭+확인 문구+세션 `stopped`, 학생 종료 카드+제출 거부, 정적/미니/콘텐츠 실제 복귀 클릭+학생 허브/세션/교사 경로 확인 |
| 공동 목표 완료 후 종료 제어 | `completed` 세션에서 `#stop` 숨김 | `completed`에도 종료 제어 유지, 실제 종료 버튼으로 `stopped` 전환 확인 |

---

## 8. 남은 공백과 결정 필요 사항

1. **2차 묶음 미실행**: 번들 엔진 5종의 실제 학생 플레이, EduWorld 자산·메모리·동시성, 승인 서버 게임 패키지 전체 경로는 이번 범위가 아니다. 여전히 Playwright 부재, 엔진 오리진/브리지 비밀/`THINKGROW_SERVER_GAMES_ENABLED` 미설정, 배포 금지 상태다.
2. **물리 환경 미검증**: 실제 태블릿, 학교 네트워크, 프로젝터, 35대 동시 접속은 확인하지 않았다. 820×1180 CDP 에뮬레이션은 물리 기기 검증이 아니다.
3. **첨부·리치 텍스트**: 현재 계약은 텍스트 전용이며 첨부는 명시적으로 거부한다. 제품이 첨부 표시를 원하면 별도 설계·권한·렌더·백업 범위 결정이 필요하다.
4. **백업 상한**: 160은 구조적 최대 153을 기준으로 한 값이다. 백업 범위가 늘어 링크 쌍이 160을 넘으면 테스트가 실패하도록 했으므로, 그때는 상한을 다시 올리기 전에 범위·배치 설계를 검토해야 한다.
5. **스케줄 테스트 1 skip**: Windows Python 런타임의 IANA 시간대 DB 부재에 따른 기존 skip이다. 제품 코드 문제가 아니며, CI에서 `tzdata` 제공 여부를 결정해야 한다.

---

## 9. 산출물 경로

- 보고서: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration\docs\game-modules\phase1-completion-report-2026-10-30.md`
- 증거 디렉터리: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration\.mece\runs\game-completion-phase1-20261030\`
  - `live-e2e-p2-final.log` — P2 보완 후 68/68, 6유형 × 2모드, 실제 교사 종료·학생 복귀
  - `browser-p2-run1.log` … `browser-p2-run5.log` — P2 보완 후 5회 × 14/14
  - `emulator-scope-p2.log` — 격리 더미 A/B·v2 선택, 무대상 종료 거부, `-StopAll` 분리 19검사
  - `emulator-reuse-p2.log` — 완전 재사용 RunId 종료가 실제 서비스 3종을 유지
  - `live-e2e-final.log`, `browser-mock-final.log` — P2 보완 전 62/62, 12/12 기록(보존)
  - `node-gateway-security.log` — 44/44
  - `python-test-game.log` — 134
  - `python-server-game-pipeline.log` — 43
  - `python-stage5-emulator.log` — 12
  - `python-game-content.log` — 13
  - `python-backup-emulator.log` — 136
  - `python-backup-schedule.log` — 20
  - `python-backup-schedule-legacy.log` — 7 + 1 skip
  - `python-external-links.log` — 26
  - `p2-remediation-2026-10-30.md` — P2 두 항목의 수정·실행·보존 상태 요약
  - `working-tree-state-p2-end.txt` — P2 보완 후 작업 트리 상태·diff 통계
  - `emulator-reuse-check.log` — 재사용 신원 확인(보완 전 기록, 보존)
  - `emulator-process-evidence.md` — 프로세스 보존/정리 상세

로그는 `.gitignore`의 `*.log` 규칙으로 커밋 대상이 아니며, 현재 작업 트리에 그대로 보존되어 있다.

---

## 10. 검수 요청

1. `scripts/start_demo_emulators.ps1`의 `-Stop -RunId`/`-StateFile` 선택과 `-StopAll` 분리가 실행별 소유권을 지키는지, A/B·완전 재사용 로그를 확인해 주세요.
2. 4-4장과 `live-e2e-p2-final.log`의 68개 검사가 두 모드 모두 실제 교사 종료 버튼·학생 화면 반응·정적/미니/콘텐츠 실제 복귀 클릭을 포함하는지 확인해 주세요.
3. 공동 목표 완료(`completed`) 후에도 교사 종료 제어를 유지한 최소 UI 수정이 제품 의도와 맞는지 검토해 주세요. 서버의 `stop_game` 계약은 변경하지 않았다.
4. 백업 상한 160, 첨부 문항 명시적 거부, 외부 링크 동일 시계 결정은 이전 검수 수용 내용과 동일하게 유지했다.
5. 2차 묶음 착수 여부와 물리 기기/부하 검증 일정을 결정해 주세요.

이번 실행은 여기서 멈춘다. 커밋·푸시·배포·데이터 변경은 하지 않았다.
