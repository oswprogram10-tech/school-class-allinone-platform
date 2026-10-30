# Codex P2 보완 증거 (2026-10-30, OpenCode 실행)

작업 루트: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`

범위는 Codex 독립 검수의 P2 두 항목뿐이다. 2차 번들 엔진, 3차 온라인 배포, 커밋·푸시·패키지 설치는 하지 않았다.

## 1. 에뮬레이터 종료 대상 분리

변경: `scripts/start_demo_emulators.ps1`

- 모든 시작 실행이 `RunId`와 상태 파일을 만든다. 세 서비스를 모두 재사용한 실행도 마찬가지다.
- `-Stop`은 `-RunId` 또는 `-StateFile` 중 하나를 요구한다. 없거나 둘 다이면 exit 2.
- `-Stop`은 선택한 상태 파일의 기록만 읽고, PID·시작 시각(±3초)·명령줄이 일치하는 프로세스만 종료한다.
- 모든 기록 정리는 별도 `-StopAll`로 분리했다. `-Stop`과 동시 사용하거나 `-RunId`/`-StateFile`과 함께 쓰면 exit 2.

### 격리 더미 A/B 결과 (`emulator-scope-p2.log`, 19/19)

| 검사 | 결과 |
|---|---|
| 대상 없는 `-Stop` | exit 2, A/B 모두 생존 |
| 없는 RunId | exit 2 |
| B RunId 종료 | B만 종료, A 생존, A 상태 파일 유지 |
| A RunId 종료 | A만 종료, A 상태 파일 제거 |
| 시작 프로세스 없는 재사용 상태 | no-op, 상태 파일만 제거 |
| v2 상태 파일 | `-StateFile`로 선택했을 때만 기록된 프로세스 종료·파일 제거 |
| `-StopAll` | 명시했을 때만 C/D 종료·상태 파일 제거 |
| `-Stop` + `-StopAll` | exit 2 |

### 실제 완전 재사용 결과 (`emulator-reuse-p2.log`)

- 실행: `-StateDir <격리 임시 디렉터리>`로 실제 Auth/Firestore/Storage 재사용.
- 출력 RunId: `20261030-032739-702660`
- 상태 파일의 시작 프로세스 수: 0
- 해당 RunId로 `-Stop`: 상태 파일만 제거.
- 종료 후 포트와 PID: Auth 9099/28400, Firestore 8085/4580, Storage 9199/35280 그대로.
- 기존 실제 상태 파일 `%TEMP%\thinkgrow-emulators\state\20261030-023445-49596.json`은 선택·삭제하지 않았다.

## 2. 교사 종료·학생 복귀 실제 UI 검증

변경: `tests/run_game_execution_live.js`, `tests/run_game_execution_browser.js`, `cloud/site/cloud-game-content-teacher.js`

### 라이브 E2E (`live-e2e-p2-final.log`, 68/68, 2회 연속)

두 콘텐츠 모드(`question-quiz`, `class-goal`)마다:

1. 교사 페이지에서 실제 `#stop` 클릭.
2. `게임 방을 종료했습니다. 검증된 학습 기록은 보존됩니다.` 문구와 `#stop` 숨김 확인.
3. `content-session` API로 서버 세션 `stopped` 확인(증거 보강).
4. 학생 페이지를 새로 열어 `#game` 숨김, 종료 카드, `게임이 종료되었습니다. 결과는 공식 성적이 아닙니다.` 확인.
5. 종료 후 답안 제출이 403 `GAME_ACCESS_REVOKED`인지 확인.
6. 콘텐츠 상단 복귀 링크를 실제 클릭해 학생 허브 도착, 학생 역할 세션, 교사 경로 미노출 확인.

정적 `drawer-sort`와 미니 `fraction_blitz`는 `#thinkgrow-game-exit`의 최종 href를 기다린 뒤 실제 클릭해 같은 학생 허브 조건을 확인했다. 브라우저 모의 CDP는 미니게임과 콘텐츠 화면의 복귀 링크를 실제 클릭하는 검사를 추가해 5회 × 14/14로 통과했다.

### 검증 중 발견한 수정

첫 P2 실행은 `class-goal`이 목표 12/12에 도달해 세션 상태가 `completed`가 되면 교사 페이지가 `#stop`을 숨기는 문제로 실패했다. 교사가 완료된 방을 실제 버튼으로 닫을 수 없어 “두 모드 모두 실제 종료 버튼” 조건을 만족할 수 없었다.

`cloud/site/cloud-game-content-teacher.js`의 `refreshSession()`이 `running`뿐 아니라 `completed` 세션에도 종료 제어를 유지하도록 최소 수정했다. 서버 `stop_game` 계약은 변경하지 않았고, 실제 버튼 클릭 후 세션이 `stopped`로 바뀌는 것을 확인했다.

## 3. 재실행 결과

| 검사 | 결과 | 로그 |
|---|---|---|
| 브라우저 모의 CDP 5회 | 5/5, 회당 14/14 | `browser-p2-run1.log` … `browser-p2-run5.log` |
| 라이브 E2E | 68/68, 2회 연속 | `live-e2e-p2-final.log` |
| 에뮬레이터 격리 A/B | 19/19 | `emulator-scope-p2.log` |
| 실제 완전 재사용 종료 | 통과, 서비스 3종 유지 | `emulator-reuse-p2.log` |

Python·Node 게이트웨이·Stage5 검사는 이번 P2에서 소스가 바뀌지 않아 다시 실행하지 않았다. 이전 Codex 독립 검수와 OpenCode 기록의 수치를 그대로 인용한다.

## 4. 보존·정리 상태

- 라이브/브라우저 실행 후 격리 Chrome 프로세스 0개.
- 에뮬레이터 Auth 28400, Firestore 4580, Storage 35280 유지.
- 기존 OpenCode 실행 기록과 기존 실제 에뮬레이터 상태 파일 보존.
- 작업 트리는 커밋하지 않았다.
