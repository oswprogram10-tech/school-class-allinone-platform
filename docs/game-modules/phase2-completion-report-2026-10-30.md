# 전체 게임 실행 보완 — 2차 묶음 검증 보고서

- 작성일: 2026-10-30
- 작업 위치: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
- 브랜치/기준 HEAD: `codex/integrate-remote-main-20261019` / 작업 시작 `688f2ef5`, 검토 시 `6e006703` (별도 문서 커밋)
- 결과: 로컬 합성 범위의 다섯 번들 게임, 엔진 용량, 캐시 정책, 서버 게임 승인·게이트웨이 흐름을 검증했다. **다만 교사 업로드 패키지를 실제 격리 런타임에서 실행하는 검증은 차단/미검증으로 남는다.**
- 금지 경계 준수: 운영 계정·자료·학급, Firebase/Cloud Build/Cloud Run, Docker, 운영 플래그, 배포, Git commit/push, 신규 패키지 설치를 사용하지 않았다.

## 결과 요약

| 영역 | 결과 | 확인된 범위 |
|---|---|---|
| 번들 게임 5종 | PASS 83/83 | 실제 교사·학생 브라우저, 게임 입력·상태 변화·교사 반영, 재접속, 종료, 학급 경계, 양쪽 복귀 화면 |
| 엔진 동시 실행 한도 | PASS 15/15 | 기본 4개, 다섯 번째 429 거부, 같은 방 재사용, 충돌 종료 후 슬롯 회수·다른 학급 재사용 |
| EduWorld GLB 캐시 | PASS 3/3 | 공개 immutable GLB 응답 헤더 보존, 교사 HTML `no-store` 유지 |
| 서버 게임 서비스·정적 검증 | PASS 3/3 Python tests | 격리 저장, 독립 검토, digest 결속, 티켓·권한·종료·철회와 금지 ZIP 경계. 빌드/배포 단계는 메모리 mock |
| 서버 게임 브라우저 게이트웨이 | PASS 17/17 | 합성 ticket exchange, sandbox iframe, HTTP/WS 역할·학급 범위, 쿠키 격리, stop/revocation, 복귀 링크 |
| 실제 업로드 패키지 격리 실행 | BLOCKED / 미검증 | non-root, read-only rootfs, host mount 없음, 전용 network namespace, CPU/memory/PID 제한, 자동 teardown을 함께 입증할 로컬 런타임이 준비되지 않았다. 임의 패키지는 실행하지 않았다. |
| EduWorld 성능·자산 | 로컬 3 cold/3 warm PASS | 전체 자산 디렉터리 3.39 GB, Firebase 소스 선택 1.98 GB, GLB 4개를 포함한 합성 수업으로 측정. 모든 샘플 GLB 4/4 완료·실패 0, warm은 GLB 4/4 캐시 적중·전송 0 B. 원시 trace 보존. |

## 다섯 게임 브라우저 결과

| 게임 | 결과 | 주요 입력·동작 | 재접속·종료·복귀 |
|---|---:|---|---|
| Alley8 | 17/17 | WASD/Shift 실제 이동, 튜토리얼 통과, 교사 진행 표시 | 실행 중 재접속 시 Stage 1 복원, 교사 종료 후 옛 방 코드 거부, 교사·학생 복귀 클릭 |
| Donut | 14/14 | 포인터 이동, 정답 소품 먹기, 교사 정답 수 표시 | 다시 입장해 중복 명단 없이 SSE 방 재합류, 교사 종료 결과 화면, 양쪽 복귀 클릭 |
| Pico | 20/20 | 이동·점프·스위치 협동, 교사 일시정지/계속/종료, Stage 1 클리어 기록 | 새로고침 후 같은 대기 그룹에 한 번만 표시, 종료 후 옛 코드 거부, 양쪽 복귀 클릭 |
| Edu-Runner 3D | 14/14 | 차선 이동, 실제 O/X 관문 응답, 교사 진행 반영 | loopback 연결 단절·복구 뒤 Socket.IO 같은 방 재연결, 교사 종료, 양쪽 복귀 클릭 |
| EduWorld 3D | 18/18 | 합성 수업 저장·검수 판본 공개·짝 지정, 이동 입력과 교사 실시간 상태, 일시정지·종료 | 학생 화면 새로고침 후 학급 SSE 연결 복구, 다른 학급 차단, 양쪽 복귀 클릭 |

재접속은 각 게임의 구현 방식에 맞춰 확인했다. Alley8은 활성 진행 단계 복원을 검사했다. Donut과 Pico는 재입장과 명단 중복 방지를 검사했고, Edu-Runner는 Socket.IO 연결 복구와 서버가 가진 재접속 자격을 검사했다. EduWorld는 새로고침 뒤 실시간 학급 연결 복원을 확인했다. 네트워크 연결 복구 후 모든 게임의 점수/물리 상태가 기기·프로세스 재시작을 넘어 복원된다고 일반화하지 않는다.

83/83은 `2026-10-29T22:30:14.970Z`–`22:32:23.076Z`에 완료된 실행의 결과다. 이후 메타데이터 라벨 수정과 focus 보강을 위한 재실행 2회는 EduWorld 이동 단계에서 실패해 통과 증거로 사용하지 않았고, 실패 산출물을 `bundle-engines-rerun-failure-20261030.*`, `bundle-engines-rerun-failure2-20261030.*`로 보존했다. 원인은 확정하지 못했으며 반복 실행 안정성은 미확인이다.

## 코드 변경

- `cloud/games_runtime.js`
  - 엔진 자식 프로세스가 예상치 못하게 종료되면 동일 방을 다시 요청하지 않아도 슬롯을 회수한다.
  - 기본 프록시 응답은 `no-store`로 유지한다. EduWorld 공개 `.glb` GET만 하위 서버의 정확한 `public, max-age=…, immutable` 정책을 전달한다.
- `교사용_프로그램/alley8/server.js`, `학생용_프로그램/alley8/js/game.js`
  - 학생 재접속에서 실행 진행 단계를 복구하고 교사 종료 후 기존 코드 재입장을 차단한다.
- `교사용_프로그램/pico/server.js`, `교사용_프로그램/pico/dashboard.html`, `학생용_프로그램/pico/index.html`
  - 교사 일시정지·계속·종료, 서버 권위의 단계 시간 계산, 종료 모둠 옛 코드 거부를 구현했다.
  - Pico 협동 점프 경로의 중심 장애물을 두 칸 높이로 조정해 실제 입력으로 지나갈 수 있게 했다.
- 테스트·증거: `tests/run_bundled_engines_phase2.js`, `tests/run_engine_capacity_phase2.js`, `tests/run_eduworld_cache_phase2.js`, `tests/run_server_game_lifecycle_browser.js`, `tests/test_pico_phase2.js`, `tests/test_server_game_lifecycle_phase2.py` 및 `.mece/runs/game-execution-phase2-20261030/`.

기존 EduWorld·데이터 이관·알림·B21/B22 등 다른 진행 중인 변경은 초기화하거나 되돌리지 않았다. 코드 변경은 브랜치의 기존 커밋 `9d21b364`에 포함되어 있으며, 이번 검토 세션의 추가 변경은 stage/commit/push하지 않았다. 현재 HEAD `6e006703`은 별도 문서 커밋이다.

## EduWorld 성능·용량 측정

- 읽기 전용 자산 인벤토리: 24,679개 / 3,393,700,349 bytes; GLB 6,070개 / 1,975,664,804 bytes; catalog 6,031 entries.
- Firebase deploy source selection: 6,108개 / 1,980,166,809 bytes; GLB 6,070개 / 1,975,664,804 bytes; catalog 3,252,661 bytes.
- 기본 수업은 GLB를 포함하지 않으므로, 실제 교사 API로 검수·공개·시작한 합성 수업에 catalog GLB 4개를 배치했다. 파일 합계 1,154,696 bytes이며 `Lessons.validateDraft`를 통과했다.
- 최종 3 cold / 3 warm 측정(원시 JSON·trace 보존): 첫 사용 화면 median 744.8 / 1,123.1 ms, 첫 3D 프레임 median 661.9 / 1,110.8 ms, 화면 전 transfer median 5,375,764 / 4,218,932 bytes. 모든 샘플에서 GLB 4/4 완료, 실패 요청 0.
- 룸 문서 responseEnd median은 cold 12.9 ms, warm 6.0 ms였지만 DOMContentLoaded median은 cold 103.8 ms, warm 721.3 ms였다. 프록시 응답이 chunked라 `content-length`가 없어 decoded byte 수는 확인할 수 없었고, encoded/transfer byte만 보고한다(0으로 측정된 값이 아님).
- 첫 화면 시점에는 6개 샘플 중 5개가 아직 GLB 4개를 decode 중이었다. 1.2초 뒤 두 번째 스냅샷에서는 전 샘플 4/4 로드·실패 0이었고, 정착 `glbLoadP95Ms` median은 cold 864.4 ms, warm 763.2 ms였다. 따라서 첫 화면·첫 3D 프레임 수치는 모든 GLB가 자리 잡은 시점이 아니다.
- Cold는 GLB 1,156,855 bytes를 전송했고, warm은 같은 profile의 HTTP cache에서 GLB 4/4를 재사용해 GLB 전송이 0 bytes였다. 다만 catalog 약 3.25 MB와 HTML/module/API 응답은 `no-store`라 warm에서도 약 4.22 MB를 다시 받았고, 이번 측정에서는 warm 화면이 더 빠르지 않았다.
- 3개씩 표본이므로 p95는 최대 관측값이다. cold-2의 사용 화면 2,185.8 ms는 같은 샘플의 첫 3D 프레임 661.9 ms와 크게 벌어져, 화면 값이 준비 감지 polling/CDP 지연을 포함함을 보여준다.
- 측정 중에는 계측 대상 브라우저 하나만 남기고 교사 studio와 seed 학생 화면을 닫아 로컬 SwiftShader 장면 간 CPU 경합을 줄였다. 교사 준비 화면은 별도 11,621 ms로 기록했으며 cold/warm 통계에 넣지 않았다.
- 초기 4-GLB 시도는 3개 장면이 동시에 떠 있는 상태에서 room ready 대기 시간 초과와 GLB `ERR_INCOMPLETE_CHUNKED_ENCODING`를 보였다. 샘플은 생성되지 않았고 해당 raw JSON은 이후 성공 실행으로 대체되어, 콘솔 관측값을 별도 한계 명시 노트로 남겼다. 같은 gateway 경로의 직접 HTTP 검사에서는 네 GLB가 모두 200과 정확한 byte 수로 응답했다.
- 이전 요약 전용 측정(`eduworld-perf-prior-success-summary.*`)은 GLB를 요청하지 않았고 raw trace가 없어 superseded로 표시했다.
- Cloud container image/cold start, 실제 태블릿 GPU, 학교 Wi-Fi/CDN/TLS, Cloud Run 자원·동시 부하는 미측정이다. 기본 4개 슬롯은 현재 코드 정책의 검증 결과이지 운영 적정 동시 학급 수 추정치가 아니다.

성능 원시 결과: `.mece/runs/game-execution-phase2-20261030/eduworld-perf-result.json` 및 `.md`. 하네스 반복·실패 기록: `eduworld-perf-harness-iterations-20261030.md`. 초기 실패 진단: `eduworld-perf-rerun-diagnostic-20261030.json` 및 `.md`.

## 승인 서버 게임 범위와 남은 차단

합성 ZIP 제출 → 정적 검증/격리 → 작성자와 다른 검토자 승인 → 메모리 mock build/digest 결속 → 메모리 mock deploy → scoped ticket/session → 로컬 HTTP/WS 브라우저 플레이 → teacher stop/revocation까지 검증했다. mock build/deploy는 실제 Cloud Build/Run이 아니다.

실제 업로드 코드는 실행하지 않았다. 현재 로컬에서 non-root, read-only filesystem, host mount 없음, 격리 network namespace, CPU·memory·PID 제한, 자동 정리를 모두 보장하는 런타임을 입증할 수 없다. 서버 게임 운영 실행을 활성화하지 말고, 이 격리 경계가 구현·검증될 때까지 실제 패키지 실행은 미완료로 유지한다.

## 재현 명령과 증거

```powershell
node tests/run_bundled_engines_phase2.js
node --test tests/test_pico_phase2.js
node tests/run_engine_capacity_phase2.js
node tests/run_eduworld_cache_phase2.js
$env:THINKGROW_PERF_COLD='3'; $env:THINKGROW_PERF_WARM='3'; node tests/run_eduworld_perf_phase2.js
python -B tests/test_server_game_lifecycle_phase2.py
node tests/run_server_game_lifecycle_browser.js
```

브라우저 검사는 기본 restricted 실행에서 CDP/loopback 접근이 거부되면 이미 승인된 로컬 loopback 검증 실행 권한이 필요하다. 모든 데이터는 실행별 합성 학급·교사·학생·패키지다.

세부 셀 보고서: `.mece/cells/BUNDLE-ENGINE-BROWSER-20261030/REPORT.md`, `.mece/cells/EDUWORLD-PERF-20261030/REPORT.md`, `.mece/cells/SERVER-GAME-LIFECYCLE-20261030/REPORT.md`.
