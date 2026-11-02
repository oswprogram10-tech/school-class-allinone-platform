# 서버형 게임 상태 규격 v1

작성일: 2026-11-02. 규격 ID: `thinkgrow.server-state/1`.
구현: `packages/sdk/server-state.cjs`, `cloud/server_game_service.py`.
이 규격은 승인된 업로드 컨테이너용이다. 신뢰 번들 게임의 IPC 훅이나 로컬 1MiB 체크포인트와 구분한다.

## 선언과 연결

manifest의 runtime에 `"state_protocol": "thinkgrow.server-state/1"`을 선언한다. 생략 시 `none`이며 임대는 관리하지만 메모리 상태 복원을 약속하지 않는다. 진행 상태가 있는 게임은 v1을 구현하고 재시작 검수를 통과해야 한다.

게임 패키지에 SDK 파일을 포함하고 모든 HTTP 라우팅보다 먼저 호출한다. 상태 객체에는 JSON으로 직렬화할 수 있는 게임 진행만 담는다. 원래 로그인 쿠키·학생 명부·플랫폼 키를 담지 않는다.

```javascript
const http = require('node:http');
const {createServerStateHandler} = require('./server-state.cjs');
let state = {stage: 1, scores: {}};
const control = createServerStateHandler({
  snapshot: () => structuredClone(state),
  restore: value => { validateGameState(value); state = structuredClone(value); },
  // healthPath 기본값 /api/health; manifest.health_path와 일치시킨다.
});
const server = http.createServer(async (req, res) => {
  if (await control(req, res)) return;
  if (req.url === '/api/health') { res.end('ok'); return; }
  // 게임 요청 처리
});
server.on('upgrade', (req, socket, head) => {
  if (!control.isReady()) { socket.destroy(); return; }
  // 여기서 게임 WebSocket 연결 처리
});
server.listen(Number(process.env.PORT || 8080), '0.0.0.0');
```

validateGameState는 예시 함수다. 게임별 스키마·버전·값 범위를 검증하고, 검증이 끝난 새 객체를 한 번에 교체해야 한다. SDK가 게임별 상태 의미를 대신 검증하지 않는다. 타이머·소켓 자체는 저장하지 않고 재연결 시 게임 식별자와 진행 상태를 대조한다.

새 프로세스는 컨트롤러의 restore가 성공하기 전까지 게임 HTTP에 503을 반환한다. health 경로와 내부 상태 경로만 허용한다. 정상 제어 요청이 180초 넘게 끊겨도 게임 접근을 차단한다. WebSocket upgrade도 isReady로 검사해야 한다. 이 기능은 협조하는 패키지의 복구 동작이며 악성 코드의 격리는 Cloud Run IAM/실행 경계에서 강제한다.

## 전송

- 고정 POST `/__thinkgrow_runtime/state`; 공개 게이트웨이는 이 경로와 인코딩 우회를 차단한다.
- 제어부만 승인된 HTTPS `.run.app` origin에 IAM ID 토큰으로 호출한다. 리다이렉트, 임의 외부 목적지, primary 쿠키 전달을 허용하지 않는다.
- 요청/응답은 JSON. 제어부 제한 시간 4초, 전체 크기 144KiB, checkpoint는 객체·128KiB 이하.
- 요청: `{protocol, operation: "snapshot" | "restore", run_id, fence, checkpoint?}`.
- 응답: `{protocol, run_id, fence, instance_id, checkpoint?}` 또는 restore 성공 시 `restored: true`.
- run_id는 플랫폼이 실행 환경에 주입한다. 릴리스 준비 시험에는 `release-probe`, 실제 회차에는 실제 run_id를 중복 없이 주입한다.
- instance_id는 프로세스마다 새 UUID다. fence는 양의 정수이며 이전 제어 세대의 요청은 거절한다. SDK는 상태 훅을 직렬 실행한다.

## 제어부 동작

인증된 매분 정리 tick이 ready/recovering 회차를 순환 처리한다. API 인스턴스 간 90초 제어 잠금과 180초 실행 임대를 사용하고 각 관리 주기에 fence를 증가시킨다. 한 tick은 약 20초로 제한되어 규모가 커지면 임대 만료로 접속이 차단될 수 있으므로 실제 부하에서 지연을 검수한다.

snapshot으로 프로세스 ID를 확인한다. 새 프로세스면 recovering으로 바꾸고 같은 회차·버전의 저장본을 restore한다. 저장본이 없는 첫 실행도 초기 snapshot을 명시적으로 restore하여 시작을 허용한다. 같은 프로세스의 응답과 snapshot을 다시 확인하고 저장한 뒤 ready로 공개한다. 상태 확인 실패·잘못된 run/fence·복원 도중 재시작은 이전 저장본을 유지하고 recovering으로 남긴다.

체크포인트는 트랜잭션에서 현재 방·회차·임대 소유자·fence를 다시 확인한다. 저장 주기 이후의 진행은 유실될 수 있다. 마지막 상태 저장 성공은 학생에게 평가/보상 결과가 확정되었다는 의미가 아니다. 최종 학습 기록은 호스트 이벤트의 별도 검증 정책을 따른다.

## 검수 범위

SDK의 실제 loopback HTTP 검사 4건, 제어부의 합성 회차 복구·경계 검사 40건으로 계약을 확인했다. 실제 Cloud Run IAM/VPC, 1분 Scheduler 지연, 프로세스 교체, 학교망·기기 검수는 별도 승인 계획을 따른다. 운영 플래그는 아직 꺼져 있다.

## 2026-11-02 실제 실행 연결

공통 first-party cloud-entry.cjs도 이 규격을 사용한다. IAM 안쪽에서 원본 게임 ID·반·회차와 교사/학생 역할을 검증해 엔진 전용 위임으로 바꾸며, 외부 gateway context는 엔진에 그대로 전달하지 않는다. 엔진에는 실행별 임의 비밀만 사용한다. 상태 API 자체는 외부 IAM 경계가 필수다.

러너의 database 필드는 {format: "sqlite-gzip/1", data: "base64 gzip"}이다. 일관된 VACUUM snapshot을 gzip으로 압축하며 해제 8MiB, 전체 checkpoint JSON 128KiB 한도를 적용한다. 복구는 gzip/SQLite header/quick_check/필수 스키마를 확인한 뒤 Prisma를 끊고 현재 회차의 임시 DB를 교체한다. rooms도 함께 복구한다. 이전 개발 raw-base64 형식과 호환된다고 선언하지 않으며 배포 릴리스 변경 시 기존 보존·마이그레이션 검토가 필요하다. 교사 PC의 영속 DB는 이 경로로 덮어쓰지 않는다.

합성 컨테이너의 실제 Cloud Run 리비전 교체 복구를 통과했다. 게임별 클라우드 컨테이너 결과와 브라우저/실기기 검수는 [결과 문서](g4-cloud-validation-results-2026-11-02.md)에서 별도로 추적한다.
