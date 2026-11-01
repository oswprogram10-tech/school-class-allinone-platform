# 에뮬레이터 프로세스 보존·정리 증거 (2026-10-30, OpenCode 실행)

작업 루트: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
대상 스크립트: `scripts/start_demo_emulators.ps1`
프로젝트: `demo-think-grow` (Auth 9099, Firestore 8085, Storage 9199)

## 1. 실행 전 존재하던 프로세스 (이 스크립트가 시작하지 않음)

| 서비스 | PID | 시작 시각 | 명령줄 요약 | 처리 |
|---|---|---|---|---|
| Auth | 28400 | 2026-10-27 02:09:26 | `firebase.js emulators:start --only "auth firestore" --project demo-think-grow` | 재사용, 종료하지 않음 |
| Firestore | 4580 | (Auth 트리 자식) | 위 CLI의 워커 | 재사용, 종료하지 않음 |

검증 근거: `Test-FirebaseEmulatorTree`가 최대 5대 상위 프로세스까지 추적해
`firebase(.js)? emulators:start ... --project demo-think-grow`를 확인했고,
서비스별 프로브(Auth `/emulator/v1/projects/demo-think-grow/config`,
Firestore `/`)가 응답했다.

## 2. 이번 실행이 직접 시작한 프로세스

| 서비스 | PID | 시작 시각 | 상태 파일 | 비고 |
|---|---|---|---|---|
| Storage | 35280 | 2026-10-30 02:34:46 | `%TEMP%\thinkgrow-emulators\state\20261030-023445-49596.json` (기록 PID 49596 = `cmd.exe` 래퍼) | `--only storage`, 별도 임시 config 사용 |

기동 후 서비스 프로브로 신원을 재확인했고(`verified started storage`),
포트가 열렸다는 사실만으로 통과시키지 않았다.

## 3. `-Stop` 범위 검증 (P2 보완 후)

- 각 실행은 일부를 새로 시작하든 세 서비스를 모두 재사용하든 **RunId와 상태 파일**을 남긴다. 종료 시에는 `-RunId` 또는 `-StateFile`로 그 실행 하나를 선택해야 하며, 대상 없는 `-Stop`은 종료 코드 2로 거부한다.
- 선택한 상태 파일에 기록된 프로세스만 **시작 시각(±3초)**과 **명령줄 전체**가 모두 일치할 때 `taskkill /T /F`를 실행한다. 같은 상태 디렉터리의 다른 실행 파일은 읽지 않는다.
- 여러 실행을 정리하는 `-StopAll`은 별도 명령이며, `-Stop`과 동시에 지정하거나 `-RunId`/`-StateFile`과 함께 지정하면 종료 코드 2로 거부한다.
- 격리된 상태 디렉터리의 더미 A/B 검사 19개가 통과했다. B 종료는 B만 정리하고 A와 A 상태 파일을 유지했고, A 종료는 A만 정리했다. 프로세스 없는 재사용 상태 파일은 no-op으로 파일만 제거했고, v2 형식은 `-StateFile`로 명시했을 때만 기록된 프로세스를 정리했으며, `-StopAll`은 명시했을 때만 C/D를 정리했다. 로그: `emulator-scope-p2.log`.
- 기존 PID 재사용 시나리오: 존재하는 다른 프로세스의 PID/시작 시각을 흉내 낸 상태 파일을 선택했을 때 `pid-reused`로 보고하고 상태 파일을 남긴 채 대상 프로세스를 건드리지 않는다.
- 충돌 시나리오: 9199에 Firebase가 아닌 더미 리스너를 두고 실행했을 때 `refusing to reuse storage port 9199`와 함께 종료 코드 2로 멈췄고, 더미 리스너는 살아 있었다.

## 4. 현재(재확인) 결과

`scripts/start_demo_emulators.ps1`를 격리된 상태 디렉터리로 다시 실행했을 때:

```
reusing verified auth emulator at 127.0.0.1:9099 (pid 28400, cli pid 28400, project demo-think-grow)
reusing verified firestore emulator at 127.0.0.1:8085 (pid 4580, cli pid 28400, project demo-think-grow)
reusing verified storage emulator at 127.0.0.1:9199 (pid 35280, cli pid 35280, project demo-think-grow)
All demo emulators are already running and verified ...
This run reused them and started no process.
run id: 20261030-032739-702660
state file: ...\thinkgrow-reuse-scope-54e9c542\state\20261030-032739-702660.json
...
20261030-032739-702660: did not start an emulator process; state file removed
port 9099 still listening pid 28400
port 8085 still listening pid 4580
port 9199 still listening pid 35280
```

즉 완전 재사용 실행도 RunId/상태 파일을 가지며, 그 RunId만 `-Stop`해도 실제 서비스는 종료되지 않는다. 기존 실제 상태 파일 `20261030-023445-49596.json`은 선택·삭제하지 않았다. 로그: `.mece/runs/game-completion-phase1-20261030/emulator-reuse-p2.log`

## 5. 테스트가 만든 프로세스 정리

- 라이브 E2E(`tests/run_game_execution_live.js`)는 자기가 시작한 Hosting 서버,
  API 서버, Chrome만 정리한다. Windows에서는 `taskkill /PID <pid> /T /F`로
  자식 렌더러까지 정리하고, Chrome 프로필 삭제를 최대 6회 재시도한다.
- 최종 실행 직후 확인: `thinkgrow-live-cdp-*` Chrome 프로세스 0개,
  `local_demo_api_server` Python 프로세스 0개, 최근 10분 내 생성된 프로필 0개.
- 브라우저 모의 CDP(`tests/run_game_execution_browser.js`)도 같은 정리 방식을
  적용했고, P2 보완 후 5회 연속 실행(회당 14/14)에서 `thinkgrow-cdp-*` Chrome
  프로세스와 최근 프로필이 0개임을 확인했다.
- 에뮬레이터 3종은 그대로 유지되었다(위 표와 동일 PID).
- 실패·시간 초과·SIGINT/SIGTERM 경로도 같은 `cleanup()`을 호출한다.

## 6. 남은 제한

- 물리 태블릿/학교 네트워크 검증은 하지 않았다.
- 장시간 반복 기동에서 Firebase CLI의 허브/로깅 포트 충돌은 임시 config로
  회피하지만, 동시에 여러 스위트를 돌리는 부하 검증은 하지 않았다.
