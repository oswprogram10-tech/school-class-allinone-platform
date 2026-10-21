# 서버형 게임 후속 수정·검증 — 2026-10-21

제품: 생각쑥쑥 3.1 · Stable 1.0. 운영 데이터·클라우드 자원은 이번 작업에서 변경하지 않았다. 기존 로컬 미반영 변경은 보존했다.

## 변경 내용

- 패키지의 `sk-proj-` / `sk-svcacct-` 형식 키 탐지와 기존 정적 게임의 검증 출처 안내를 복구했다. 서버 ZIP은 16MiB 이하로 제한해 Base64 JSON이 Cloud Run HTTP/1 요청 한도 안에 들게 했다. 정적 게임의 기존 한도는 바꾸지 않았다.
- 격리 원본의 세대 번호·바이트 해시·매니페스트를 다시 검증하고, 사용자 Dockerfile/.dockerignore를 제외한 별도 빌드 컨텍스트를 만든다. 운영자가 고정한 베이스 이미지 다이제스트와 생성한 Dockerfile만 사용한다. Node 설치 스크립트는 차단하며 Python은 정확한 버전·해시가 있는 requirements.txt의 바이너리 휠만 설치한다. Poetry/Pipfile 프로젝트도 먼저 해시 고정 requirements.txt를 내보내야 한다.
- 전용 빌더 계정, 격리된 private pool, 전용 이미지 저장소, 베이스 이미지 설정이 없으면 빌드하지 않는다. Cloud Build의 SUCCESS 및 정확한 이미지 이름·실제 sha256 다이제스트를 확인한 경우에만 built로 기록한다. 가짜 해시 생성은 제거했다.
- 기존 ADC를 사용하는 별도 운영 계정 위임 클라이언트를 서비스 공급자에 연결했다. Firebase CLI 토큰이나 개인 키 파일을 앱에 복사하지 않는다. 운영 기능 플래그와 운영 계정 설정이 없으면 비활성이다.
- Cloud Run v2 형식으로 생성하고 장기 작업 완료를 기다린 뒤 실제 서비스의 URI·준비 리비전·이미지·실행 계정·네트워크·자원 한도를 검사한다. 확인되지 않으면 deployed로 기록하지 않는다. 기존 invoker 외 역할과 IAM etag는 보존하고 API 실행 계정만 호출 가능하게 한다.
- 네트워크 구성은 VPC 커넥터 대신 Cloud Run Direct VPC egress를 사용하도록 맞췄다. 게임 런타임은 전용 네트워크·리전 서브넷에 `thinkgrow-untrusted-game` 태그로 연결하고 all-traffic을 VPC로 보내도록 생성한다. 이 방식만으로 송신이 차단되는 것은 아니므로 운영자는 해당 태그에 대한 deny-all egress 방화벽 규칙을 별도로 구성·확인해야 한다. 배포 코드는 전용 네트워크·서브넷 값과 운영자 검증 표시가 없으면 실패한다.
- 게임 서비스 ingress는 `all`이지만 공개 무인증 서비스는 아니다. 기존 API 게이트웨이가 게임 VPC에 연결되지 않은 상태에서 Cloud Run `internal` ingress를 쓰면 내부 호출 경로가 성립하지 않으므로, Cloud Run IAM의 invoker를 API 전용 서비스 계정 하나로 제한하고 무인증 직접 호출을 거부한다. 따라서 네트워크 차원의 private ingress와 같다고 표현하지 않는다. 실제 IAM 정책 검증은 운영 배포 전 별도 확인 대상이다.
- 교사 소유자·원본 게임·이미지 다이제스트별로 서로 다른 불변 서비스를 사용한다. 같은 서비스에 새 버전을 덮어쓰지 않는다. 다른 교사가 설치하면 별도 서비스가 생성된다. 새 버전 설치 및 복원은 설치 포인터만 바꾸며 이전 서비스는 보존한다.
- 게임 시작 트랜잭션이 실행 버전을 gameRooms.runtime_snapshot에 고정한다. 진행 중 업데이트·복원을 해도 해당 방의 이미지와 주소는 바뀌지 않는다. 기존 정책상 같은 설치 게임은 학급 하나에서 운영한다. 여러 학급 동시 게임(표의 6번)은 이번 변경의 완료 범위가 아니다.
- 이전 connect 안내 페이지를 폐기했다. 학생·교사 입장 티켓을 POST로 교환한 뒤 Node 게이트웨이가 실제 컨테이너의 HTML·자산·JSON·SSE·WebSocket을 전달한다. 게임 코드를 API 프로세스에서 실행하지 않는다. 임의 상위 주소로의 프록시 요청은 거부한다.
- 5분짜리 일회용 서명 티켓을 최대 1시간의 게임 전용 무작위 연결 권한으로 교환한다. 연결 권한의 해시만 serverGameSessions에 저장하며 각 요청과 스트림/소켓의 주기 점검에서 학급·학생·실행 방·고정 버전·승인 철회를 확인한다. 이 기록은 런타임 자료로 분류되어 백업 복원으로 재활성화되지 않는다.
- opaque-origin iframe 및 응답 CSP sandbox로 상위 앱 접근을 차단하고, 앱 쿠키·Authorization·위조된 프록시 헤더·게임 응답 Set-Cookie는 전달하지 않는다. 서버 게임은 window.ThinkgrowGame 및 X-Thinkgrow-Context의 학급/역할/가명 ID를 사용한다. 로컬 저장소나 앱 로그인 쿠키에 의존하는 게임은 별도 어댑터가 필요하다.
- 게임 전용 연결 권한은 iframe 경로에만 사용하고 상위 입장 URL에는 남기지 않는다. no-store/no-referrer를 적용하고 외부 리디렉션을 차단한다. 브라우저의 제3자 쿠키 허용 여부에 의존하지 않는다. 운영 요청 로그에서 해당 경로를 제외하는 설정은 아래 운영 전제에 포함된다.

## 로컬 검증

- `python -B -m unittest discover -s tests -p test_server_game_pipeline.py -v`: 38개 통과. 비밀키 탐지, 소스 변경 거부, 실제 결과 없는 빌드 실패, 준비 전 배포 거부, v2 요청 형식, Direct VPC egress·fail-closed 네트워크 설정·API 전용 IAM invoker, 교사·버전별 서비스, 진행 중 버전 고정, 복원, 철회, 재사용 티켓 차단을 검증한다. 클라우드 응답은 실제 API 형식을 따르는 대역이며 운영 호출 증거가 아니다.
- `node --test tests/test_server_game_gateway.js`: 실제 loopback 서버로 HTML·자산·JSON·WebSocket 왕복, 원래 앱 쿠키 미전달, 리디렉션·임의 주소 차단, 철회된 소켓 종료를 검증한다.
- `node tests/run_server_game_browser.js`: Chrome에서 임시 합성 TLS 게이트웨이와 합성 게임 서버를 연결해 게임 스크립트 실행·자산 로드·JSON 활동 요청·WebSocket 왕복·상위 문서 격리·쿠키 격리를 확인했다. 시험 인증서는 메모리에서만 생성한다.
- `node --test tests/test_firebase_game_sharing_ui.js`: 기존 정적 게임 UI 회귀.
- `node --test tests/test_cloud_games_runtime.js`: 기존 내장 4개 게임 프로세스 입장·권한·상태 보존 회귀.
- `test_firebase_build_source.py`, `test_game_content.py`, `test_game_package.py`: 새 런타임 소스 포함 및 기존 기능 회귀.
- Firebase demo Auth/Firestore/Storage 에뮬레이터: `test_firebase_game_*.py` 22개 통과. 실제 합성 로그인·학급·학생·게임 시작 트랜잭션·방 참여·진행 중 버전 고정·철회를 검증했다. 기존 정적 게임 공유·검토·설치·권한·용량 제한 회귀도 포함한다. 운영 계정·실제 학생 자료는 사용하지 않았다.
- `test_firebase_backup_modules.py` 24개 통과: 서버 게임 설치 이후 백업 성공, 5MiB를 넘는 격리 원본 ZIP 바이트·세대·해시 보존, 소유권 경계, 복원 후 미실행 상태를 검증했다. 원본 ZIP에는 일반 첨부 한도가 아닌 패키지 한도를 적용한다. 기존 정적 ZIP 요구는 유지하며, 외부 컨테이너 설치 메타데이터의 예외 목록을 매니페스트에 명시하고 실제 문서와 대조한다.
- `test_firebase_backup*.py` 전체 오프라인 실행: 총 125개 중 117개 통과, 에뮬레이터 전용 8개는 별도 실행 대상으로 건너뛰었다. 시험 실행에 따른 운영 백업·자료 변경은 없다.
- 위 8개는 demo Auth/Firestore/Storage를 기동해 별도 실행했으며 모두 통과했다. 실제 SDK의 백업 생성·첨부 저장·격리 복원·수업 종료 백업 등록·소유권 경계·스냅샷 고정을 확인했다. 따라서 해당 백업 시험 전체는 오프라인 117개와 에뮬레이터 8개에서 모두 통과했다.
- 컬렉션 추가로 기존 백업 매니페스트의 96개 상한에 닿는 회귀가 발견되어 128개로 조정했다. 소유권·해시·용량·복원 경계 검사는 유지한다.

## 운영 활성화 전 설정

기본값은 `THINKGROW_SERVER_GAMES_ENABLED=0`, `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED=0`, `THINKGROW_BUILD_ISOLATION_VERIFIED=0`이다. 실제 자원 설정과 합성 운영 시험을 마치기 전에는 활성화하지 않는다.

운영자가 설정할 값:

| 설정 | 의미 |
| --- | --- |
| THINKGROW_GAME_PACKAGE_REVIEWER_UIDS | 실제 Firebase Auth 검토자 UID. 앱 내부 교사 ID나 이메일이 아님 |
| THINKGROW_GAME_SESSION_SECRET | Secret Manager에서 주입할 무작위 서명 키. 저장소·화면·로그에 표시하지 않음 |
| THINKGROW_SERVER_GAME_OPERATOR_SA | 별도 제어 계정. API 계정이 이 계정의 단기 자격만 위임하도록 허용 |
| THINKGROW_SERVER_GAME_BUILD_SA | 기존 API/앱 빌더와 다른 계정. 격리 원본 읽기, 전용 이미지 저장소 쓰기, 필요한 로그 권한만 부여. Firestore·학교 자료·Secret Manager 권한 금지 |
| THINKGROW_SERVER_GAME_BUILD_POOL | projects/프로젝트/locations/리전/workerPools/격리풀. 허용 패키지 저장소 외 통신과 내부 자료 접근을 막는 네트워크 정책이 필요 |
| THINKGROW_SERVER_GAME_ARTIFACT_REPOSITORY | 리전-docker.pkg.dev/프로젝트/전용저장소 |
| THINKGROW_SERVER_GAME_BASE_IMAGES | 런타임 엔진 이름을 실제 `이미지@sha256:...`로 매핑한 JSON. 예시용 해시를 넣지 않음 |
| THINKGROW_UNTRUSTED_VPC_NETWORK | 게임 런타임 전용 VPC 네트워크 이름. 예시·기본값을 두지 않음 |
| THINKGROW_UNTRUSTED_VPC_SUBNET | 같은 리전(us-central1)의 게임 런타임 전용 서브넷 이름. 예시·기본값을 두지 않음 |
| THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED | 전용 네트워크·서브넷 및 `thinkgrow-untrusted-game` 태그의 deny-all egress 방화벽을 운영자가 실제 확인한 후에만 `1`. 코드가 방화벽을 자동 검증하는 값은 아님 |
| THINKGROW_ENGINE_ORIGIN | 배포된 API 게이트웨이의 실제 HTTPS Cloud Run origin |

런타임 계정 `tg-game-runtime`에는 자료 접근 IAM 역할을 주지 않는다. ingress는 Cloud Run IAM invoker를 API 실행 계정으로 제한한다. 이는 네트워크 수준의 내부 ingress와 다르다. Direct VPC egress 방화벽은 별도 운영 설정이며, 검증 표시 환경변수는 운영자의 확인을 대체하지 않는다. Cloud Run gen2를 gVisor 동작 보증이나 메타데이터 서버 차단으로 표현하지 않는다.

Logging의 요청 로그 제외 필터(운영자가 검토 후 적용):

```text
resource.type="cloud_run_revision"
AND httpRequest.requestUrl:"/api/games/server-sessions/play/"
```

게임 연결 경로·일회용 티켓·프록시 헤더를 별도 앱/프록시 로그에 기록하지 않는다. 로그 제외만으로 기존 로그가 삭제되는 것은 아니다. 브라우저에 노출되는 것은 해당 방에서만 통하는 만료·철회 가능한 게임 연결 권한이며 교사 로그인/클라우드 자격 증명은 아니다.

이미지 저장소, Cloud Run 서비스, IAM, 네트워크 자원은 Firestore 백업에 포함되지 않는다. 해당 외부 자원은 운영자가 별도로 보존해야 하고, 복원 기능에서 자동 생성·실행하지 않는다. 실제 운영 프로젝트의 격리·비용·빌드·실행 검증은 이번 로컬 시험과 구분한다.

현재 gen2 프로필은 CPU 1.0 및 메모리 512Mi~1Gi를 허용한다. API가 수용하지 않는 조합을 '검사 통과'로 표시하지 않도록 했다. Direct VPC egress를 실제 사용하려면 Compute Engine API, 네트워크·서브넷, Cloud Run 서비스 에이전트 권한과 방화벽 검토가 필요하다. 이는 코드 변경 및 `THINKGROW_SERVER_GAMES_ENABLED=1`과 별개의 운영 작업이며 아직 실행하지 않았다. 근거: [Cloud Run CPU](https://docs.cloud.google.com/run/docs/configuring/services/cpu), [실행 환경](https://docs.cloud.google.com/run/docs/configuring/execution-environments), [Cloud Run v2 Service](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.services), [Direct VPC egress](https://docs.cloud.google.com/run/docs/configuring/vpc-direct-vpc), [Cloud Run 내부 네트워킹](https://docs.cloud.google.com/run/docs/securing/private-networking), [Cloud Build 결과](https://docs.cloud.google.com/build/docs/api/reference/rest/v1/projects.builds).
