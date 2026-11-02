# 5단계: 서버형 게임 실행 경계 설계

- 작성일: 2026-11-01
- 기준 저장소: 온라인 저장소 `oswprogram10-tech/school-class-allinone-platform`
- 조사 기준: `main` 최신 기록 커밋 `32ad886e5493b6e070666cef3cc955f9f8dbbe69`
- 상태: **구현 및 합성 검증 진행, 실환경 수용 검수 미완료** (2026-11-02 갱신). 운영 활성화와 설치판 출하 검증은 미완료다. 기존 로컬 공통 관리자와 Windows 종료 처리는 저장소에 있으며, 이번에 개별 게임 실행 경로를 공통 워커로 통합했다.
- 사용자 결정 반영: 온라인판은 별도 클라우드 게임 서버, 설치판은 교사 컴퓨터의 로컬 서버를 사용한다. 교사·학생·학부모 설치 앱은 각각 별도 프로그램이며 관리자 앱은 설치판 범위에서 제외한다. 게임은 기본 탑재하지 않고 마켓플레이스에서 개별 설치한다.

## 1. 목표와 범위

서버형 게임은 승인된 게임 코드만 별도 실행 경계에서 구동한다. 신뢰하는 플랫폼 제어부가 로그인·역할·학급·게임 버전·실행 회차를 확인하고, 게임 서버에는 필요한 세션 권한만 전달한다.

온라인 서버와 교사 PC 서버는 같은 게임 패키지·버전·세션 의미를 공유하되, 실행과 저장은 서로 독립한다.

- **온라인판:** 플랫폼 제어부가 승인된 불변 이미지로 게임 실행기를 만들고, 인증 게이트웨이가 학생·교사 트래픽을 전달한다.
- **설치판:** 교사 앱이 미리 내려받아 검증한 게임 서버를 교사 PC에서 직접 감독한다. 학생 앱은 교사가 연 교실 LAN 세션에 접속한다.
- **공통:** 게임 코드는 플랫폼 로그인 토큰·플랫폼 키·원본 학생 명부·기록 저장소 권한을 직접 받지 않는다. Cloud Run 자체 런타임 신원은 metadata로 노출될 수 있으므로 유효한 데이터/호출 IAM 권한을 0으로 유지하고 상속·자원별 권한까지 검수한다. 학습 기록은 플랫폼이 검증하고 관리한다.

이 문서는 G4 서버형 게임 설계의 기준이다. 기존 배포 코드와 다른 부분은 서버형 게임 기능을 켜기 전에 구현·검증해야 한다.

## 2. 온라인 저장소에서 확인한 현재 흐름

현재 `main`에는 서버 패키지 제출·정적 검사·독립 검토·격리 빌드·불변 이미지 승인·Cloud Run 배포와 세션 게이트웨이 코드가 있다.

- `cloud/server_game_service.py`: 제출 상태 전이, 검토·승인, Cloud Run 배포, 입장권 및 게임 세션 검사
- `cloud/server_game_package.py`, `cloud/server_game_build.py`: 패키지와 런타임 명세 검사, 제한된 빌드 생성
- `cloud/server_game_cloud.py`, `cloud/run-server-game.template.yaml`: Cloud Run 제어·런타임 설정
- `cloud/server_game_gateway.js`: 학생·교사와 격리 런타임 사이 HTTP/WebSocket 프록시
- `cloud/server_game_routes.py`, `cloud/game_routes.py`, `cloud/site/game-entry.js`: 입장·제출 요청 경로

서버형 게임 실행 플래그는 기본적으로 꺼져 있다. 코드에 배포 경로가 있다는 사실을 실제 GCP 네트워크·서비스 계정·현재 배포 상태의 검증으로 해석하면 안 된다.

현재 온라인 입장권은 5분 만료의 단회용 HMAC 티켓이고, 교환된 게이트웨이 세션은 1시간 유지된다. 게이트웨이는 약 5초마다 세션을 다시 확인한다. 학급 게임 방이 종료되거나 승인된 배포가 철회되면 이후 게이트웨이 검사가 접근을 거부하는 구조다.

### 확인된 보완점

1. **세션 비밀의 URL 노출은 코드에서 차단했다.** 티켓 교환은 내부 게이트웨이 경로로 제한하고, 세션 토큰은 세션 경로에 한정된 HttpOnly 쿠키로 보낸다. 토큰이 경로에 포함된 요청은 거부한다. 운영 도메인에서 Secure·SameSite 동작과 브라우저 로그 노출 여부는 실환경 검수가 남아 있다.
2. **Cloud Run 요청 제한이 300초다.** 현재 템플릿의 WebSocket 연결은 5분 요청 제한에 걸릴 수 있다. Cloud Run의 WebSocket도 서비스 요청 제한을 따르며, 문서상 최장 제한은 60분이고 클라이언트 재연결이 필요하다. [Cloud Run WebSocket 안내](https://docs.cloud.google.com/run/docs/triggering/websockets), [요청 시간 제한](https://docs.cloud.google.com/run/docs/configuring/request-timeout)
3. **환경 플래그는 실제 격리 증거가 아니다.** 이번 브랜치에는 deny-all egress·직접 프로젝트 IAM·배포 설정 사전 검사를 구현했다. 조직/폴더에서 상속된 권한·자원별 IAM 및 실제 통신 차단까지 확인한 것은 아니다. 아래 실검수 계획을 통과하기 전 기능을 켜지 않는다.
4. **릴리스와 실제 회차 실행을 분리했다.** 릴리스 공용 서비스는 승인 출처로만 사용하고, 실제 플레이는 회차당 최대 1개 인스턴스의 전용 서비스로 연결한다. 프로세스 교체 시 상태 복구는 lease/fence·체크포인트·상태 SDK로 관리하며 max_instances만으로 보장하지 않는다.
5. **기존 로컬 관리자가 존재한다.** 서버/game_runtime.py와 Windows Job/포트 예약을 재사용해 공통 워커로 통합했다. 초기의 '로컬 어댑터 없음' 설명을 정정한다. 별도 설치판 저장소/패키지 연결은 여전히 미검증이다.

## 3. 확정할 실행 경계

### 3.1 온라인판

1. 게임 릴리스는 패키지 해시와 서명으로 고정하고, 승인한 버전의 이미지 다이제스트만 사용한다. 업데이트는 새 버전 설치로 처리하고 실행 중인 회차의 이미지를 바꾸지 않는다.
2. 플랫폼 API·Firestore·스토리지·Secret Manager 권한은 신뢰 영역에만 둔다. 게임 런타임 전용 서비스 계정은 GCP 역할과 비밀 접근 권한이 없어야 한다. 배포 전 검사에서 이를 확인할 수 없으면 실행을 차단한다.
3. 게임 런타임의 VPC egress는 전부 전용 VPC로 보내고 기본 차단한다. 꼭 필요한 연결을 설계할 때만 목적지·포트 단위로 명시적 허용 규칙을 추가한다. [Cloud Run Direct VPC egress 안내](https://docs.cloud.google.com/run/docs/configuring/vpc-direct-vpc)
4. Cloud Run URL이 필요한 현재 게이트웨이 구성을 유지할 때는 외부 ingress를 사용할 수 있지만, `allUsers` 권한을 허용하지 않고 게이트웨이 전용 서비스 계정만 호출할 수 있도록 IAM을 확인한다. 향후 게이트웨이를 전용 VPC에 붙이면 내부 ingress로 전환을 검토한다.
5. **게임 릴리스와 실행 회차를 분리한다.** 불변 이미지 한 개를 설치·승인하더라도 학급의 한 실행 회차가 다른 학급과 프로세스 메모리를 공유하지 않게 한다. 권고 구조는 `(module_digest, class_id, run_id)`별 단일 활성 실행 lease와 실행 워커다. 제어부가 lease의 소유자와 증가하는 fence 값을 관리하고, 중복 워커는 거부한다. 현재의 모듈 공용 Cloud Run 서비스는 릴리스 출처로만 취급하고, 회차 상태를 보관하는 공유 게임 서버로 간주하지 않는다.
6. 게임 워커는 권한 없는 격리 실행기다. 로그인 쿠키나 HMAC 서명 키, Firebase 자격 증명을 전달하지 않는다. 외부 호출은 인증 게이트웨이와 제한된 호스트 API를 거친다. 호스트 API는 class·game·run·role을 서버 세션에서 결정하고, 클라이언트가 보내는 임의 식별자에 의존하지 않는다.
7. 게임 상태 변경·점수·완료 신호는 작은 크기의 허용 이벤트로 제한하고 호출 빈도·순서·중복을 서버가 검사한다. 게임에서 보고한 점수는 학습 활동 기록이며 공식 성적이 아니다. 민감한 학생 정보는 서버 게임 패키지에 포함하거나 런타임으로 보내지 않는다.
8. 상태 복구는 신뢰 제어부가 저장한 회차별 체크포인트로 한다. 워커는 플랫폼 API를 통해서만 상태를 저장·복원한다. `run_id`와 fence가 달라졌거나 lease가 만료된 워커는 기록을 쓸 수 없다.
9. 요청 입장권은 단회 사용·5분 만료를 유지한다. 교환한 런타임 세션은 현재 코드처럼 고정 1시간으로 끝내기보다, 사용자의 로그인·역할·학급·방 상태를 다시 검증하며 갱신한다. WebSocket은 55분 이전 재연결을 기본 동작으로 하고 체크포인트에서 복원한다. 교사가 정지하거나 회차가 종료되면 기존 소켓도 닫는다.
10. 교사 정지·승인 철회·lease 상실은 새 연결 차단에 그치지 않는다. 게이트웨이가 활성 소켓을 종료하고, 실행 lease를 무효화하며, 해당 회차 워커를 중지·삭제한다. 빈 방 자동 종료는 마지막 참가자가 나간 뒤 10분을 권고 기본값으로 둔다. 모든 시간값은 설정 가능하게 둔다.
11. 워커 자원·동시 실행 수는 서버 정책으로 제한한다. 패키지 manifest가 CPU·메모리·인스턴스 수·외부 주소·명령을 임의로 늘릴 수 없게 하고, 플랫폼 허용 값으로 정규화한다.

### 3.2 설치판: 교사 PC 로컬 서버

1. 교사 앱만 설치·검증된 서버 패키지를 시작하고 정지할 수 있다. 학생 앱은 실행 명령·파일 경로·포트·저장 위치를 지정할 수 없다. 학부모 앱과 관리자 앱은 로컬 서버 관리 API를 제공하지 않는다.
2. 설치 파일과 실행 파일은 읽기 전용 버전 저장소에 두고, 패키지 서명·해시·허용 런타임·entrypoint를 실행 전에 확인한다. manifest의 임의 셸 명령, 호스트 절대 경로, 임의 DLL/바이너리, 환경 변수 전달은 거부한다.
3. 각 `(게임 버전, 학급, run_id)`마다 새 데이터 디렉터리와 실행 lease를 만든다. 설치·업데이트·복구·게임 삭제는 학생 활동 기록을 삭제하지 않는다. 실행 파일 폴더와 기록 보관 폴더를 분리한다.
4. Windows에서는 게임과 모든 자식 프로세스를 Job Object에 넣고 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`을 적용한다. 교사 앱 종료·교사 정지·세션 만료 시 자식 서버까지 함께 종료한다. [Microsoft Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
5. 교사 제어 API는 loopback 또는 OS 보호 IPC에서만 연다. 학생 게임 트래픽은 교실 LAN의 사설 네트워크 인터페이스만 사용하고 Windows 방화벽 규칙은 해당 앱·실행 포트·Private 프로필에 한정한다. Public 프로필, 인터넷 포트포워딩, UPnP, 임의 외부 접속은 사용하지 않는다.
6. 포트는 실행기 내부에서 OS가 할당하거나 원자적으로 예약한다. 포트를 확인하고 닫은 뒤 나중에 다시 여는 방식은 경쟁 조건이 생길 수 있으므로 사용하지 않는다. 지정 포트가 사용 중이면 다른 포트를 예약하고 교사 앱이 만든 접속 QR을 갱신한다.
7. 학생 접속 QR은 짧은 만료·단회 사용으로 하고 학급·게임·회차에 묶는다. 서버는 교사 앱이 발급한 학급 roster/초대 정책을 확인한다. 클라이언트가 보낸 class_id만으로 기록 범위를 정하지 않는다.
8. 교사 앱은 LAN 서버의 상태와 학생 접속·활동 기록을 실시간 대시보드에 반영한다. 교사 앱과 서버가 같은 PC에 있으므로 인터넷 없이도 표시·저장을 완료한다. 서버 종료 뒤에도 기록은 교사 앱 데이터 저장소에 남는다.
9. 기본 lease 권고값은 30초 heartbeat, 90초 lease 만료, 마지막 참가자 이탈 후 10분 idle 종료다. 앱 재시작 시 lease가 유효한 기존 프로세스를 임의로 중복 실행하지 않고, 종료 여부를 확인한 뒤 체크포인트에서 복구한다.

## 4. 저장소 간 공통 규격

온라인·설치판은 같은 서버 게임 manifest와 이벤트 의미를 사용한다. 오프라인 저장소는 온라인 저장소에 런타임 네트워크 호출을 해서는 안 된다. G1 게임 모듈 계약 v2의 현재 작업본이 온라인 `main`에 아직 통합되지 않은 상태이므로, 구현자는 코드를 작성하기 전에 G1 작업본의 최종 스키마·Host API·record envelope를 확인하고 이 문서와 함께 고정해야 한다. 새 서버 전용 규격을 별도로 발명하지 않는다.

설치판 저장소에는 승인된 공통 스키마·검사기·fixture를 버전 고정으로 반영한다. 릴리스 시 온라인/오프라인 각 어댑터가 같은 fixture를 통과하는지 CI에서 확인한다. 게임 기본 탑재 수는 0개이며, 새 서버 게임은 마켓플레이스에 개별 등록·설치한 뒤 교사가 명시적으로 실행한다.

## 5. 구현 순서와 완료 조건

1. **온라인 세션 보호:** URL 내 bearer 제거, ticket 단회 사용, 세션 갱신·정지, 역할·학급·회차 교차 접근 차단.
2. **온라인 회차 실행기:** lease/fence, 회차별 워커, 상태 체크포인트·복구, WebSocket 재연결, 철회·정지 teardown. 운영 플래그는 계속 꺼 둔다.
3. **실제 격리 사전 점검:** 서비스 계정 IAM/비밀 접근, deny-all egress 규칙, Cloud Run IAM·리소스·digest를 배포 전후에 확인하고, 확인 실패 시 fail-closed.
4. **오프라인 교사 앱 어댑터:** 교사 PC process supervisor, Job Object, 포트 예약, loopback control/LAN game boundary, 로컬 기록 보존.
5. **공통 수용 검증:** 승인 버전 고정, 30명 학급 부하, 동시 학급 분리, 서버 재시작·네트워크 끊김 복구, 정지·철회 즉시 접근 차단, 삭제 후 기록 보존.

5단계 전체 완료에는 설계뿐 아니라 구현과 정해진 수용 검증이 필요하다. 온라인 기능이 운영에서 켜졌다는 뜻은 아니다. 클라우드 격리 설정을 실제 GCP에서 확인하기 전까지 운영 배포 플래그를 켜지 않는다.


## 6. G4 서버형 게임 런타임 격리 경계 미완료 현황 및 잔여 과제 보고 (2026-11-01)

현재 조사 및 검증 결과, **G4 서버형 게임 런타임 격리 경계는 미완료(Incomplete)** 상태입니다.
아래 초기 조사와 후속 구현을 구분한다. 최신 기준은 §6.5–6.8 및 실검수 계획이다. 합성 검증을 실제 Cloud Run 수용 검수로 해석하지 않는다. 기능 플래그는 `SERVER_GAMES_ENABLED = False` 안전 기본값으로 잠겨 있습니다.

### 6.1 초기 이벤트 조사 기록 (현재 실행 경로는 §6.4–6.8로 갱신)

| 게임명 | 소스 위치 | 진입점 | 통신 채널 | 기존 이벤트 | G1 SDK 규격 매핑 | manifest 권한 설정 | 비고 |
|---|---|---|---|---|---|---|---|
| **pico** | `교사용_프로그램/pico`, `학생용_프로그램/pico` | `server.js` (Node HTTP/WS) | WebSocket (`/ws`) + HTTP (`/dashboard`, `/student.html`) | `START_STAGE_COMMAND`, `JOIN_GROUP_REQUEST`, `STAGE_CLEARED_EVENT`, `PLAYER_INPUT_SYNC`, `PLAYER_POS_SYNC`, `END_GROUP_SESSION` | `started`, `stage_changed`, `question_answered`, `score_updated`, `completed` | `permissions.events: ["started", "question_answered", "score_updated", "stage_changed", "completed"]` | Node 내장 웹소켓 중계 서버. 학생 화면 어댑터가 시작·점수·단계 이벤트를 G1 SDK로 보내고, 서버가 승인한 단계 완료만 확인 이벤트로 전달함. 호스트 iframe 연결 및 실제 브라우저·운영 Cloud Run 연동은 미검증 |
| **edu-runner-3d** | `교사용_프로그램/edu-runner-3d` | `server.js` (Express + Socket.io) | Socket.io (`/socket.io/`) + REST (`/api/rooms`) | `game:start_signal`, `room:join`, `player:passed_gate`, `player:interaction`, `player:finished`, `game:end` | `started`, `question_answered`, `score_updated`, `stage_changed`, `completed` | `permissions.events: ["started", "question_answered", "score_updated", "stage_changed", "completed"]` | 브라우저 게임 어댑터가 시작·정답 확인·점수·단계·완료 이벤트를 G1 SDK로 전송하도록 연결함. 교사 화면까지 이어지는 운영 end-to-end 흐름은 미검증 |
| **alley8** | `학생용_프로그램/alley8` | `index.html` (`js/game.js`) | Three.js WebGL + 로컬 WS 클라이언트 (`:8080/ws/student`) | `quiz_answer`, `stage_clear`, `wsReport` | `question_answered`, `stage_changed`, `completed` | 클라이언트 정적 모듈 (G1 Manifest 부재) | 단독 서버 런타임 없음; 교사 PC 중계 의존 클라이언트 게임. G1 SDK postMessage 어댑터 브릿지 연동 대상 |
| **donut** | `학생용_프로그램/donut` | `index.html` (`student.html` 리다이렉트) | 브라우저 내 동일 오리진 `BroadcastChannel('tg_donut_room_*')` | `student_join`, `student_update` | `started`, `score_updated` | 클라이언트 정적 모듈 (G1 Manifest 부재) | 외부 네트워크 전송 없이 브라우저 탭 간 BroadcastChannel 통신. 정적 모듈로 분리 유지 |
| **eduworld-3d** | `experiments/eduworld-3d-prototype` | `server.cjs` (포트 8766, `%LOCALAPPDATA%`) | HTTP + Map Lab 커스텀 JSON 지속성 | 맵 배치, 3D 씬 동기화, 교실 세션 | **연결 불가 (규격 개정 필요)** | 없음 (실험 프로토타입) | **연결 불가 사유**: 1) 자산 용량 초과(5,400+ 파일, 수백 MB), 2) G1 manifest 및 컨테이너 규격 부재, 3) 격리 환경변수 미지원, 4) G1 이벤트 envelope 미구현. 차기 엔진 개정 및 자산 스트리밍 파이프라인 수립 필요 |

### 6.2 Cloud Run 회차 서버 준비·종료 및 유휴 정리 (게임 상태 복구 연동 잔여)

1. **단일 임대(Lease) 및 단조 증가 펜스(Fence) 보증**:
   - `acquire_run_lease`: 실행 회차 `(class_id, game_id, run_id, module_digest)` 범위와 15~300초 TTL 검증. 다른 워커가 활성 임대를 점유 중인 경우 `RUN_LEASE_CONFLICT`(409) 거절. 매 획득 시 monotonic fence 1 증가.
   - `renew_run_lease`: 만료된 임대(`LEASE_EXPIRED`) 및 구형 펜스(`STALE_FENCE_REJECTED`) 거절.
   - `save_run_checkpoint` / `load_run_checkpoint`: 단일 활성 임대 및 펜스 소유 워커만 128KB 이하 상태 체크포인트 저장/로드 가능. 구형 쓰기 및 비활성 회차 쓰기 즉시 차단.
2. **인증된 게이트웨이 소켓 종료 제어 (Best-Effort Active Teardown)**:
   - Node 게이트웨이(`cloud/server_game_gateway.js`)에 회차별 웹소켓 추적 테이블(`sessionRunMap`) 및 `terminateRunSockets(runId)` 구현.
   - POST /api/games/server-sessions/control/terminate-run과 terminate-session은 게이트웨이·API 프로세스 사이의 별도 임시 비밀키를 요구하며, 인증 없는 공개 요청은 거절한다.
   - 인증된 OIDC 기반 유휴 정리 경로와 Cloud Scheduler 설정 명령을 구현했다. 기능 플래그가 꺼져 있으면 정리기는 아무것도 변경하지 않는다. 각 활성 HTTP/WebSocket 연결은 5초마다 API에서 세션과 회차 상태를 재검증하므로, 다른 게이트웨이 인스턴스의 정지도 다음 재검증 때 반영된다. 이는 즉시 fan-out이 아니며 실제 다중 인스턴스·Scheduler 설정은 검증하지 않았다. 회차 서버 생성·확인·삭제는 아래 6.3처럼 연결했으며, 신뢰 번들 게임과 로컬 관리자의 복원은 §6.5에서 구현했다. 교사 업로드 비신뢰 컨테이너의 상태 어댑터는 §6.7에서 연결했다. 실환경 검수는 남아 있다.

### 6.3 회차 서버 관리 구현 (2026-11-01)

- POST /api/games/server-sessions/prepare는 학급 교사만 호출한다. 승인 이미지·학급·게임·run_id의 해시로 50자 미만의 서비스 ID를 만들고, 최대 인스턴스 1개인 전용 Cloud Run 서비스를 생성한다. 설치된 공용 릴리스 서비스 URL은 플레이 연결로 사용하지 않는다.
- Firestore serverGameRuns.worker에 준비 상태와 180초 제어 잠금을 저장한다. 요청 안에서 Cloud Run 장기 작업을 기다리지 않고 202를 반환하며 교사 화면이 3초 간격으로 최대 60번 확인한다. 생성 응답 유실 후에도 같은 이름을 조회하므로 중복 서버를 만들지 않는다.
- 이미지·실행 계정·VPC·자원·환경변수·회차 라벨과 실제 IAM 재조회를 통과한 서버만 ready로 기록한다. 준비 완료 전에는 교사·학생 티켓 발급과 게이트웨이 라우팅을 거절한다. HTML shim에 host_origin도 전달하여 SDK가 호스트 초기 메시지를 검증하도록 보정했다.
- 교사 정지·재시작·승인 철회는 먼저 회차를 중지하고 소켓을 닫은 뒤 그 회차의 서비스만 삭제 요청한다. 실패·API 재시작·생성 중 정지에 대비해 stopped 기록을 보존하고 인증된 정리 tick에서 재시도한다. 정리 배치는 updated_at 순으로 순환한다. 활성 회차도 방 교체·삭제·승인 철회를 대조하여 고아 서버를 종료한다. 추가 복합 인덱스가 필요하며 실제 배포하지 않았다.
- 합성 테스트: 준비 중 공용 서비스 대체 연결 차단, ready 후 전용 라우팅, 생성 응답 유실 후 중복 생성 방지, 학생 제어 거절, 다른 회차 라벨 거절, 준비 도중 정지와 서버 삭제를 확인했다. 실제 GCP 자원은 생성하지 않았다.
- 교사 업로드 비신뢰 컨테이너의 워커 heartbeat·lease/fence와 상태 복원은 §6.7에서 구현했다. 신뢰 번들 게임·로컬 관리자는 §6.5 구현과 구분한다. maxInstanceCount=1은 프로세스 수명의 불변성이나 게임 상태 복원을 보장하지 않는다. 실환경 IAM 상속·VPC 방화벽·다중 인스턴스 종료·브라우저 검수도 남아 있으므로 운영 플래그는 계속 끈다.

조사: 기존 ADC control-plane 클라이언트를 유지하고 [Cloud Run create](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.services/create)와 [reconciliation 규약](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.services)을 따랐다. [GoogleCloudPlatform/python-docs-samples](https://github.com/GoogleCloudPlatform/python-docs-samples)는 참고 자료로만 확인했으며 코드를 복사하거나 의존성을 추가하지 않았다.

검증 기록: Python 서버 경계 합성 테스트 32/32, Node 게이트웨이 HTTP·WebSocket 테스트 2/2 통과. 기존 DB·운영 서비스·실기기는 사용하지 않았다. 전체 제품 회귀 검증을 수행했다는 뜻은 아니다.


### 6.4 교사용 앱의 공통 게임 워커 (사용자 결정 반영)

서버/game_runtime.py → 서버/game_worker.js가 로컬 게임 실행을 관리한다. cloud/games_runtime.js도 같은 Node 워커를 호출한다. 게임별 server.js는 HTTP/WS/SSE 규칙을 제공하는 내부 모듈이며 스스로 listen하거나 브라우저를 열지 않는다. 에듀월드는 관리형 초기화 함수를 제공한다. 개별 게임 실행 배치와 8001 전용 서버는 삭제했다. 기존 GameRuntime·GameRegistry·PortPool·WindowsChildren 코드가 존재했음을 확인하여 이전 '오프라인 실행 코드 부재' 설명을 정정한다.

공통 워커의 실제 루프백 검증으로 5개 엔진의 준비 응답과 부모 IPC 단절 후 종료를 확인했다. 기존 에듀런 실행용 의존성은 잠금 파일로 설치했다. DB·개인 기록·운영 인프라는 변경하지 않았다. 설치판 저장소 분리, 앱 패키징·기기 검수와 새 G4 계약에 맞춘 자동 복구는 여전히 별도 작업이다.

최종 통합 검증: 로컬 Python 관련 65건(수명주기 15, 모듈 런타임 20, 등록부 9, 파일 정리 4, 공통 HTTP 13, 배포 소스 4), Node 관련 23건, 실제 자식 프로세스를 사용하는 루프백 용량·격리 검사 15건이 모두 통과했다. 별도의 온라인 회차 관리 경계 검사 32건도 통과했다. GCP 실환경 및 실제 학생 기기/LAN 검증은 포함하지 않는다.

### 6.5 진행 상태 복구 연결 및 실행 회차 분리 (2026-11-01)

로컬 공통 관리자:
- 서버/game_state.js에 신뢰 번들 게임의 메모리 상태 훅을 모았다. 기존 cloud/engine_state.js 경로는 호환 참조로 유지한다.
- 골목·도넛·피코·에듀런은 관리자 전용 루프백 제어 API로 상태를 저장·복원한다. 매 프로세스마다 새 임시 인증값을 쓰고, 공개 /play 중계에서는 원문·인코딩된 내부 관리 경로를 거절한다.
- GameCheckpointStore는 별도 SQLite에 게임 ID·담당 교사/학급·서버 버전 지문별 최신 상태를 트랜잭션으로 저장한다. 생성자와 단순 모듈 import는 DB를 열지 않는다. 기본 주기는 5초, 크기 상한은 1MiB다. 이 상한은 내부 번들 상태용이며 G1 SDK 및 비신뢰 컨테이너 체크포인트 상한과 별개다.
- 서버 버전 지문에는 매니페스트·서버 코드·공통 워커/상태 모듈·존재하는 게임 규칙/의존성 잠금/Prisma 스키마를 반영한다. 다른 범위/버전의 상태는 재사용하지 않고 원본을 보존한다. 새 관리자가 저장 세대를 인수하면 이전 세대는 쓰지 못하며 이전 게임 프로세스도 다음 점검에 종료한다.
- 프로세스가 강제로 종료된 뒤 교사가 같은 게임·학급을 다시 열면 저장 상태를 먼저 복원한 뒤 준비 완료로 공개한다. 손상·크기 초과·복원 실패는 빈 게임으로 덮어쓰지 않고 시작을 중단한다. 정상 종료 전에도 마지막 상태 저장을 시도한다.
- 에듀런의 기존 SQLite DB는 그대로 사용하며, 로컬 체크포인트로 DB를 과거 시점으로 되돌리지 않는다. 로컬에서는 메모리 방/접속자 상태만 복원한다.
- 로컬 기존 관리자는 게임당 학급 예약 방식이다. 이 구현이 신규 설치판의 완전한 회차 계약, 자동 재시작, 모든 사용자 제작 컨테이너의 메모리 복원을 의미하지 않는다. 마지막 성공 저장 이후의 변화는 유실될 수 있다. 체크포인트 DB의 원본 보존 백업/복구는 §6.8에서 구현했다. 설치판 앱 패키징과 사용자 데이터 경로 확정은 남아 있다.

온라인 신뢰 번들:
- EngineBridge의 authorize 응답에 실제 run_id를 포함한다. 같은 게임·학급이라도 새 run_id면 이전 프로세스를 재사용하지 않는다.
- 임대·갱신·저장 요청은 run_id와 engine_revision을 고정한다. 만료된 임대의 재획득, 새 회차, 서버 버전 변경은 fence를 증가시킨다. 체크포인트 저장 직전과 트랜잭션 확정 시에 방 상태/회차를 다시 검사한다.
- engineStates 문서와 Storage 객체를 회차·서버 버전별로 분리한다. 기존 학급 단위 저장본은 지우지 않으며 회차 정보가 없는 과거 저장본을 새 회차에 자동 복원하지 않는다.
- 복원 IPC도 request ID를 대조하며, 지연된 다른 요청의 응답이나 오류를 성공으로 취급하지 않는다.

검증:
- 신규 로컬 저장·복구 6건: 저장소 재생성, 학급/버전 분리, 손상/크기 초과, 오래된 세대 차단, 네 게임의 실제 프로세스 강제 종료 후 복원, 주기 저장·무인증 제어 거절·기존 관리자 종료를 확인했다.
- 신규 온라인 저장 범위 4건: 새 회차·버전 분리, 임대 만료 후 fence 증가, 저장 중 방 교체, 잘못된 버전/손상된 blob 거절을 확인했다.
- 기존 Python 수명주기 15, 모듈 런타임 20, 공통 HTTP 13, 배포 소스 4건이 통과했다. Node 게임/보안/워커 21건과 실제 온라인 번들 admission·snapshot·restart 2건, 용량/격리 15검사도 통과했다. Firebase Emulator 통합 전체를 실행했다는 뜻은 아니다.

조사: [PM2의 프로세스 목록 복원](https://github.com/Unitech/pm2)은 게임 메모리 복원과 범위/버전 검증을 대신하지 않으므로 새 의존성으로 채택하지 않았다. 기존 게임 상태 훅과 [Python SQLite 트랜잭션](https://docs.python.org/3/library/sqlite3.html)을 사용했다. 외부 코드를 복사하지 않았다.

### 6.6 실제 GCP 읽기 점검 (2026-11-01)

프로젝트 schoolclassscorecheck, 리전 us-central1을 gcloud로 읽기 조회했다. 현재 think-grow-api의 준비 리비전과 100% 트래픽은 think-grow-api-00058-976으로 확인됐다. 이는 현재 활성 상태 조회 결과이며 과거 리비전 번호 역전의 원인을 증명하지 않는다.

동일 리전에서 tg-game-/tg-run- 서비스, server-game 이름의 Scheduler 작업은 조회되지 않았다. 프로젝트 방화벽 규칙에서 thinkgrow-untrusted-game 태그를 대상으로 하는 규칙도 조회되지 않았다. 따라서 게임 컨테이너 격리와 정리 작업이 현재 실환경에서 검증됐다고 볼 수 없다. 이 조회로 배포·IAM·방화벽·Scheduler·기능 플래그는 변경하지 않았다.

남은 5단계:
1. 엔진별 불변 release image/Windows bundle, 설치 모듈 실행 어댑터·버전/학급별 데이터 경로 검수. 별도 설치판 저장소 연결과 교사/학생/학부모 앱 전체 패키징·출하는 후속 설치판 단계로 구분한다.
2. 격리 인프라 준비 후 실제 IAM 상속·자원별 권한·VPC egress·다중 제어 인스턴스·회차 복구 검수.
3. HTTPS 쿠키/CORS·55분 이상 재입장·WebSocket 재연결 및 학교 LAN·30명·Android/iPad 실기기 검수.

G4 전체는 아직 미완료이며 운영 플래그는 유지한다. 실행 가능한 합성 패키지와 승인 범위는 [실검수 계획](g4-live-validation-plan-2026-11-02.md)에 기록했다.

### 6.7 업로드 컨테이너 복구와 장시간 세션 (2026-11-02)

- manifest의 선택 state_protocol과 Node SDK `thinkgrow.server-state/1`을 추가했다. 게임별 snapshot/restore가 필요하며 none은 메모리 복원을 약속하지 않는다.
- 매분 인증된 정리 tick이 회차별 90초 제어 잠금·180초 임대를 관리한다. 각 관리 주기에 fence를 증가시키고, 프로세스 ID 변경 시 이전 회차 저장본을 복원한 뒤 ready로 전환한다.
- SDK는 복원 handshake 전과 제어 공백 180초 이후 게임 HTTP를 차단한다. WebSocket upgrade도 isReady를 확인하는 것이 계약이다. health 경로만 시작 검사에 열어 둔다. 복원 실패는 recovering으로 유지하고 이전 저장본을 보존한다.
- 내부 상태 API는 IAM으로 제한하고 공개 게이트웨이에서 원문·인코딩 경로 접근을 거절한다. 호출은 승인된 .run.app origin·고정 경로·4초/144KiB 제한이며 primary 쿠키를 전달하지 않는다.
- 55분에 primary Hosting에서 같은 run_id로 새 입장권을 발급받는 재입장 경로를 연결했다. URL에는 학급·게임·회차 범위만 담고 티켓/세션 비밀은 담지 않는다. 원래 계정 비활성·인증 철회·UID 매핑 변경을 세션 검사 때 다시 확인한다(최대 5초 캐시).
- 실제 55분 이상 브라우저·기기 동작은 아직 검수하지 않았다. Cloud Run 프로세스 교체는 승인 후 합성 컨테이너 실검수에서 복구 전 차단과 저장 진행 복원을 확인했다. 최신 실검수 결과 문서를 따른다. [상태 규격](server-state-protocol-v1.md)을 따른다.

### 6.8 체크포인트 백업/복구 및 최신 검증 (2026-11-02)

essay_ops backup은 평가 DB와 함께 검증된 게임 체크포인트 동반 파일을 새 경로에 저장한다. restore는 그 백업에 동반된 파일만 복원하며, 평가 전용 옛 백업에는 명시적인 빈 동반 파일을 만들어 다른 운영 저장본을 끌어오지 않는다. 기존 출력·운영 DB·기존 백업은 덮어쓰지 않는다. 두 DB 각각의 SQLite snapshot을 만들며 두 파일에 걸친 원자적 시점을 보장하지 않는다. 수업 종료 후 운영 절차에 따라 백업한다.

최신 검증 결과의 원문은 `.mece/runs/g4-recovery-20261101/python-tests.json`과 `node-tests.json`에 기록한다. 로컬 실제 자식 복구, 백업 원본 보존, 온라인 회차 분리, 업로드 복구/세션 경계 검사와 기존 런타임 회귀를 포함한다. Firebase Emulator 전체·설치 파일·실제 GCP·물리 기기 검수는 포함하지 않는다.

최종 관련 검사: Python 175/175, Node 32/32 통과(건너뜀 0). 실제 자식·loopback 시험과 합성 제어부 시험이 함께 포함되며 운영 인프라 검수는 아니다. 이전 용량/격리 15검사 결과는 별도로 보존했다.

동명 설치 모듈 보완: 서명 검사로 등록된 설치 모듈이 내장 게임 ID와 같아도 설치본의 entry·포트·화면 경로를 사용한다. 내장 워커/고정 포트/플랫폼 공유 비밀을 자동으로 상속하지 않는다. 내장 상태 저장 훅도 임의 설치본에 적용하지 않는다. 설치본이 같은 ID라는 이유만으로 내장 코드가 대신 실행되는 회귀를 추가했다. 이 보완이 모든 엔진의 개별 release image/Windows bundle 출하 완료를 의미하지 않는다.


## 2026-11-02 승인 후 실제 클라우드·설치 모듈 검수 갱신

앞선 자원 미존재·미실행 기록은 당시 시점이다. 승인 후 전용 빌드/네트워크에서 실제 합성 서버를 실행해 IAM 차단·외부 연결 차단·반 분리·새 리비전 복구를 검수하고 서버와 원본을 정리했다. 30개 합성 연결을 실제 30대 기기 검수로 표현하지 않는다. Windows 독립 후보 네 개의 실제 프로세스 복구와 버전/반/digest 데이터 분리도 검수했다. 러너는 클라우드 DB 복구 누락을 수정했으며 로컬 기존 DB는 보존한다. 개별 게임 실제 이미지·후보 서명 상태·에듀월드 자원팩·기기 등 잔여 조건은 [최신 결과](g4-cloud-validation-results-2026-11-02.md)를 기준으로 한다. G4 전체는 미완료, 6단계는 미착수다. 운영 배포/플래그 변경은 하지 않았다.

## 2026-11-02 Phase 5 최신 상태 정정

후속 검수에서 EduWorld 서명 G1 후보의 Windows 교사 호스트 설치·실행·복구 8/8, Edu Runner g4.7 호스트 8/8, 게임 후보 잠금 4/4, Cloud HTTPS 및 통합 후보 경계 검수가 통과했다. 운영 API·운영 자료·운영 release lock 변경은 없다. 학교 LAN과 실제 기기 검수는 사용자가 2026-11-02에 5단계 필수 조건에서 제외했다. Firebase Emulator는 재시도에서 정상 기동해 합성 identity/snapshot/revocation 및 engine admission/replay/scope/fencing 2개 통합 검사가 2/2 통과했다. 실제 Cloud HTTPS 세션·철회·55분 이후 재인증은 미검증이다. 5단계는 미완료, 6단계는 미착수다.


## 2026-11-02 Firebase HTTPS 실검수 후속

격리 프로젝트 tg-g4-auth-20261102의 합성 교사/학생으로 실제 로그인, Secure/HttpOnly/SameSite=Lax 쿠키, 역할·학급 범위, Origin 차단, Firebase 철회 후 기존 API 401을 확인했다. Hosting rewrite의 쿠키 전달도 HTTP 클라이언트에서 확인했다. 게임 티켓 교환·페이지 진입, 교사 WebSocket 연결·끊김 후 재접속을 통과했다. 실제 브라우저 UI 수용 검수는 아니며 CUA는 Work 설정에서 로컬 브라우저 사용 비활성화를 보고했다.

체크포인트 업로드 응답 유실에 대비해 SHA-256 경로의 멱등 저장 및 generation 고정 재검증을 추가했다. 집중 회귀 5건 통과, 빌드 37dc62fd-e8c0-490a-bb8b-0ee1fc146e96를 전용 시험 서비스에만 반영했다. Node/Python sidecar 준비 차이로 초기 503이 관찰되어 시험 CPU 지속 할당으로 초기화했다. 이를 운영 cold-start 해결로 간주하지 않는다.

55분 초과 재인증·게이트웨이 철회·수정본 실검수·합성 자원 정리는 진행 중이다. PHASE5-STATUS-20261102.json을 따른다. phase5_complete=false, phase6_started=false. 운영 배포나 실제 학생 자료 변경은 없다.


## 2026-11-02 Phase 5 이번 검수 종료 기록

수정본 시험 리비전 g4-auth-api-00004-9l6에서 SHA-256 객체 경로의 체크포인트 포인터 생성을 확인했다. 실제 Firebase 철회 전 게임 페이지 200, 철회 후 기존 API·신규 게임 티켓·기존 게이트웨이 모두 401을 확인했고 합성 학급 소유자를 복원했다. 기존 WebSocket 연결/재접속 검수와 함께 결과를 firebase-cloud-https-final-results.json에 기록했다.

56분 대기 검사는 프로세스 시작 후 62분 이상 결과가 없어 종료했으며 판정 불가다. 이를 55분 재인증 통과로 세지 않는다. CUA 브라우저는 Work 설정에서 비활성화되어 UI 수용 검수가 남았다. 시험 중 CPU 지속 할당으로 cold-start를 우회했으므로 CPU 제한 상태의 Node/Python readiness 문제도 해결/재검증이 필요하다. Graphify update .는 출력 없이 멈춰 취소한 이력이 있어 갱신 완료로 표시하지 않는다.

합성 Firebase Auth/Firestore/Cloud Run/GCS/이미지를 포함한 전용 프로젝트 tg-g4-auth-20261102 삭제를 요청했다. 이는 프로젝트 삭제 대기 상태의 논리적 정리이며 최종 물리 삭제 완료를 뜻하지 않는다. 운영 프로젝트와 실제 학생 자료는 변경하지 않았다. phase5_complete=false, phase6_started=false를 유지한다.


## 2026-11-02 Phase 5 완료 판정 — 사용자 검수 범위 변경 반영

사용자가 실제 브라우저 수용 검수와 55분 이후 재인증 검수를 Phase 5 필수 항목에서 제외했다. 두 항목은 미검증 상태를 보존하며 통과로 바꾸지 않는다. 기존 학교 LAN·물리 기기 검수 제외 결정도 유지한다. 이 변경은 검수 범위의 조정이며 인증·철회·재인증 기능을 제거하거나 완화하지 않는다.

Cloud Run 초기 503 원인은 Node 게이트웨이가 Python API보다 먼저 외부 포트를 열어 TCP startup probe를 통과하던 순서였다. games_runtime.js는 이제 Python /health 200을 확인한 뒤 외부 포트를 연다. 최대 180초의 준비 대기와 자식 프로세스 종료·기동 실패 처리를 적용했다. API 미준비 중 포트 차단·시간 초과와 기존 실제 게임 프로세스 통합 회귀를 포함한 Node 4건이 통과했다.

전용 격리 프로젝트 tg-g4-cold-20261102에서 실제 수정 게이트웨이와 8초 지연 합성 API로 검수했다. CPU throttling=true·min instances=0 상태에서 리비전 g4-cold-start-00002-hxx의 인스턴스 시작 04:32:17.851919Z 이후 TCP startup probe가 04:32:27.188651Z에 성공했고 HTTPS 요청 3건 모두 200이었다. 이는 실제 Python/Firebase 전체 cold-start 재실행이 아닌 게이트웨이 준비 순서의 실환경 검증이다. 최초 합성 실행 파일의 CRLF shebang 실패와 LF 수정 이력도 보존한다. 결과는 cold-start-readiness-results.json에 기록했다.

시험 프로젝트 삭제 상태 DELETE_REQUESTED 확인. 운영 API 배포는 하지 않았다. Graphify update .는 실행했으나 출력 없이 멈춰 취소했으므로 그래프 갱신 완료는 주장하지 않는다. 사용자 지정 검수 범위의 남은 조건이 해소되어 phase5_complete=true, phase6_started=false로 갱신했다. Phase 6는 안티그래비티 인계 대상으로 유지한다.
