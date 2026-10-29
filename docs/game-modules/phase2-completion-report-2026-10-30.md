# 전체 게임 실행 보완 — 2차 묶음 검증 보고서

- 작성일: 2026-10-30
- 작업 위치: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
- 브랜치/기준 HEAD: `codex/integrate-remote-main-20261019` / `688f2ef5`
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
| EduWorld 성능·자산 | 제한 조건과 함께 측정 | 전체 자산 디렉터리 3.39 GB, 현재 Firebase 소스 선택 1.98 GB, 이전 완전 측정 3 cold/3 warm. 성공 측정 원시 JSON은 이후 진단 재실행에서 덮어써져 요약을 보존했고 raw trace 분실을 명시했다. |

## 다섯 게임 브라우저 결과

| 게임 | 결과 | 주요 입력·동작 | 재접속·종료·복귀 |
|---|---:|---|---|
| Alley8 | 17/17 | WASD/Shift 실제 이동, 튜토리얼 통과, 교사 진행 표시 | 실행 중 재접속 시 Stage 1 복원, 교사 종료 후 옛 방 코드 거부, 교사·학생 복귀 클릭 |
| Donut | 14/14 | 포인터 이동, 정답 소품 먹기, 교사 정답 수 표시 | 다시 입장해 중복 명단 없이 SSE 방 재합류, 교사 종료 결과 화면, 양쪽 복귀 클릭 |
| Pico | 20/20 | 이동·점프·스위치 협동, 교사 일시정지/계속/종료, Stage 1 클리어 기록 | 새로고침 후 같은 대기 그룹에 한 번만 표시, 종료 후 옛 코드 거부, 양쪽 복귀 클릭 |
| Edu-Runner 3D | 14/14 | 차선 이동, 실제 O/X 관문 응답, 교사 진행 반영 | loopback 연결 단절·복구 뒤 Socket.IO 같은 방 재연결, 교사 종료, 양쪽 복귀 클릭 |
| EduWorld 3D | 18/18 | 합성 수업 저장·검수 판본 공개·짝 지정, 이동 입력과 교사 실시간 상태, 일시정지·종료 | 학생 화면 새로고침 후 학급 SSE 연결 복구, 다른 학급 차단, 양쪽 복귀 클릭 |

재접속은 각 게임의 구현 방식에 맞춰 확인했다. Alley8은 활성 진행 단계 복원을 검사했다. Donut과 Pico는 재입장과 명단 중복 방지를 검사했고, Edu-Runner는 Socket.IO 연결 복구와 서버가 가진 재접속 자격을 검사했다. EduWorld는 새로고침 뒤 실시간 학급 연결 복원을 확인했다. 네트워크 연결 복구 후 모든 게임의 점수/물리 상태가 기기·프로세스 재시작을 넘어 복원된다고 일반화하지 않는다.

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

기존 EduWorld·데이터 이관·알림·B21/B22 등 다른 진행 중인 변경은 초기화하거나 되돌리지 않았다. 작업 내용을 stage/commit/push하지 않았다.

## EduWorld 성능·용량 측정

- 읽기 전용 자산 인벤토리: 24,679개 / 3,393,700,349 bytes; GLB 6,070개 / 1,975,664,804 bytes; catalog 6,031 entries.
- Firebase deploy source selection: 6,108개 / 1,980,166,809 bytes; GLB 6,070개 / 1,975,664,804 bytes; catalog 3,252,661 bytes.
- 이전 완전 측정 3 cold / 3 warm: 첫 사용 화면 median 2,623.4 / 3,663.0 ms; 첫 3D 프레임 median 2,583.8 / 2,920.9 ms. 샘플 수가 각 3개라 p95는 참고치다.
- 해당 수업 샘플은 GLB를 요청하지 않았다. GLB cache policy는 별도 직접 검사 3/3으로 확인했다.
- 성능 JSON은 완전 측정 후 이루어진 실패 진단 실행에서 덮어써졌다. 표·요약 JSON은 성공 실행의 완전한 terminal output에서 다시 구성했고, 원시 Chrome request trace 분실을 별도 명시했다. 두 실패 진단 중 최신 결과도 별도 보존했다. 성공 경로에서 수정된 종료 정리 코드는 새 완전 측정으로 재확인되지 않았다.
- Cloud container image/cold start, 실제 태블릿 GPU, 학교 Wi-Fi/CDN/TLS, Cloud Run 자원·동시 부하는 미측정이다. 기본 4개 슬롯은 현재 코드 정책의 검증 결과이지 운영 적정 동시 학급 수 추정치가 아니다.

성능 요약: `.mece/runs/game-execution-phase2-20261030/eduworld-perf-prior-success-summary.json` 및 `.md`. 실패 진단: `eduworld-perf-rerun-diagnostic-20261030.json` 및 `.md`.

## 승인 서버 게임 범위와 남은 차단

합성 ZIP 제출 → 정적 검증/격리 → 작성자와 다른 검토자 승인 → 메모리 mock build/digest 결속 → 메모리 mock deploy → scoped ticket/session → 로컬 HTTP/WS 브라우저 플레이 → teacher stop/revocation까지 검증했다. mock build/deploy는 실제 Cloud Build/Run이 아니다.

실제 업로드 코드는 실행하지 않았다. 현재 로컬에서 non-root, read-only filesystem, host mount 없음, 격리 network namespace, CPU·memory·PID 제한, 자동 정리를 모두 보장하는 런타임을 입증할 수 없다. 서버 게임 운영 실행을 활성화하지 말고, 이 격리 경계가 구현·검증될 때까지 실제 패키지 실행은 미완료로 유지한다.

## 재현 명령과 증거

```powershell
node tests/run_bundled_engines_phase2.js
node --test tests/test_pico_phase2.js
node tests/run_engine_capacity_phase2.js
node tests/run_eduworld_cache_phase2.js
python -B tests/test_server_game_lifecycle_phase2.py
node tests/run_server_game_lifecycle_browser.js
```

브라우저 검사는 기본 restricted 실행에서 CDP/loopback 접근이 거부되면 이미 승인된 로컬 loopback 검증 실행 권한이 필요하다. 모든 데이터는 실행별 합성 학급·교사·학생·패키지다.

세부 셀 보고서: `.mece/cells/BUNDLE-ENGINE-BROWSER-20261030/REPORT.md`, `.mece/cells/EDUWORLD-PERF-20261030/REPORT.md`, `.mece/cells/SERVER-GAME-LIFECYCLE-20261030/REPORT.md`.
