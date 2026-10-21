# 생각쑥쑥 Firebase 전환 5단계 설계서 (Phase 5 Design Document)

> Historical design baseline. The original single-active-class game scope described below was superseded by the 2026-10-21 Phase 6 local implementation, which stores runtime, room, lease, and checkpoint state per game and class. See `docs/online-gap-implementation-plan-2026-10-20.md` for current status; live deployment and concurrent-class load validation remain pending.

- **작성 일시**: 2026-10-16
- **문서 위치**: `cloud/PHASE5_DESIGN.md`
- **목표**: 기존 교사용 로컬 프로그램의 익명 투표·확률 룰렛 및 실시간 게임 인프라와의 100% 호환성을 보장하면서, Firebase 클라우드 환경(Cloud Run, Firestore)에 적합한 영구 저장·복구 구조를 설계하고 구현 기준선을 확립한다.

---

## 1. 레거시 로컬 계약 대조표 (Contract Cross-Reference)

### 1.1 독립 익명 투표·룰렛 (Vote & Roulette)
> **핵심 원칙**: 투표·룰렛은 게임이 아니며, `GAMES` 레지스트리 및 게임 관제실과 엄격히 분리된 **최상위 독립 자치/행정 프로그램**이다 (`docs/game-modules/phase-0-inventory.md`).

| 구분 | 레거시 로컬 계약 (`교사용_프로그램/vote/server.js`, `서버/vote_gateway.py`) | Firebase Phase 5 엔드포인트 (`cloud/api_server.py`) | 인가 규칙 (Authorization) | 영구 저장 및 처리 방식 |
|---|---|---|---|---|
| **투표 생성** | Socket `admin:create_poll` | `POST /api/vote/polls` (및 `/vote/api/create`) | 교사 세션 필수, 본인 학급 (`owner` 또는 `assign` 권한) | `polls` 컬렉션에 원자적 생성, 6자리 참여 코드 발급 |
| **투표 단건/상태 조회** | `GET /vote/api/poll`, Socket `poll:state` | `GET /api/vote/poll` (및 `/vote/api/poll`) | 교사는 전체 결과 조회 / 학생은 `show_results` 비공개 시 득표수 마스킹 | `polls` 문서 조회 및 학생용 동적 마스킹 |
| **코드 재발급** | Socket `admin:refresh_code` | `POST /api/vote/poll/refresh-code` | 교사 본인 학급 투표만 허용 | 6자리 난수 중복 검사 후 `join_code` 업데이트 |
| **투표 마감** | Socket `admin:close_poll` | `POST /api/vote/poll/close` | 교사 본인 학급 투표만 허용 | `status: 'closed'` 업데이트 |
| **투표 재개** | Socket `admin:reopen_poll` | `POST /api/vote/poll/reopen` | 교사 본인 학급 투표만 허용 | `status: 'open'` 업데이트 |
| **투표 초기화** | Socket `admin:reset_votes` | `POST /api/vote/poll/reset` | 교사 본인 학급 투표만 허용 | 옵션별 득표수 0 초기화 및 해당 투표의 `pollVoterHashes` 삭제 |
| **득표 수동 조정** | Socket `admin:adjust_vote` | `POST /api/vote/poll/adjust` | 교사 본인 학급 투표만 허용 | 특정 옵션 및 전체 투표수 증감 (-100~+100) |
| **결과 공개 토글** | Socket `admin:toggle_show_results` | `POST /api/vote/poll/toggle-results` | 교사 본인 학급 투표만 허용 | `show_results: bool` 토글 |
| **참여 코드 검증** | `POST /vote/api/verify-code` | `POST /api/vote/verify-code` (및 `/vote/api/verify-code`) | 학생/누구나 (클라이언트 IP/세션 기반 레이트 리밋) | `timingSafeMatch`로 6자리 코드 검증, 마스킹된 투표 데이터 반환 |
| **익명 투표 제출** | Socket `voter:submit` | `POST /api/vote/submit` (및 `/vote/api/submit`) | 해당 학급 학생 또는 유효 토큰 보유자 | Firestore 트랜잭션: SHA-256 토큰 해시 중복 검사 + 득표수 증가 원자적 실행 |
| **확률 룰렛 스핀** | Socket `host:roulette_spin` | `POST /api/vote/roulette-spin` | 교사 본인 학급 투표만 허용 | 서버 타임스탬프 및 난수 시드 기반 공정 스핀 결과 산출 및 저장 |
| **보존 정책 조회** | `GET /vote/api/retention-policy` | `GET /api/vote/retention-policy` | 교사/학생 조회 가능 | 학급별 `pollRetentionPolicies` 문서 조회 |
| **보존 정책 저장** | `POST /vote/api/retention-policy` | `POST /api/vote/retention-policy` | 교사 권한 필수 | 기간(`manual_only`, `session_end`, `1_day`, `7_days`, `semester`), 사유, 자동삭제 여부 저장 |
| **토큰 해시 삭제** | `POST /vote/api/clear-voter-hashes` | `POST /api/vote/clear-voter-hashes` | 교사 권한 필수, 보존 정책이 `configured` 상태여야 함 | 집계 결과 보존, 중복 방지용 `pollVoterHashes`만 삭제 |
| **만료 해시 자동 정리** | `POST /vote/api/run-auto-purge` | `POST /api/vote/run-auto-purge` | 교사 권한 필수 또는 시스템 트리거 | 설정된 보존 기간 경과한 `pollVoterHashes` 일괄 삭제 |
| **서버/접속 정보** | `GET /vote/api/server-info` | `GET /api/vote/server-info` | 교사 권한 필수 | 현재 참여 코드 및 학생 접속 URL 반환 |

---

### 1.2 실시간 게임 룸 (Realtime Game Rooms)
> **핵심 원칙**: Cloud Run은 무상태 컨테이너이므로 메모리 내 세션 대신 **Firestore 영구 저장소에 룸 상태 및 참가자 상태를 동기화**하여, 컨테이너 재시작이나 인스턴스 전환 시에도 상태를 즉시 복구한다.

| 구분 | 레거시 로컬 계약 (`서버/game_api.py`, `서버/game_runtime.py`) | Firebase Phase 5 엔드포인트 (`cloud/api_server.py`) | 인가 규칙 (Authorization) | 영구 저장 및 처리 방식 |
|---|---|---|---|---|
| **전체 게임 상태** | `GET /api/games/status` | `GET /api/games/status` | 교사 로그인 필수, 본인 학급 | 등록된 게임별 실행 상태(`running`), 소유권(`owned`), 학급 스코프(`scope`) 반환 |
| **참여 가능 게임** | `GET /api/games/participation` | `GET /api/games/participation` | 학생 또는 교사 로그인 | 본인 학급에 바인딩되어 실행 중인 게임 목록 반환 |
| **게임 시작/바인딩** | `POST /api/games/<id>/start` | `POST /api/games/<id>/start` | 교사 권한 필수 (`class_id` 소유/위임) | `gameScopes`에 단일 학급 바인딩 원자적 등록, `gameRooms` 생성 (4자리 룸코드 발급) |
| **게임 중지** | `POST /api/games/<id>/stop` | `POST /api/games/<id>/stop` | 담당 교사 필수 | `gameRooms` 상태 `stopped`로 변경, 학급 바인딩은 보존 |
| **학급 바인딩 해제** | `POST /api/games/<id>/release` | `POST /api/games/<id>/release` | 바인딩을 설정한 담당 교사 본인만 가능 | `gameScopes` 삭제 및 `gameRooms` 정리 |
| **학생 룸 참여** | 웹소켓/HTTP 개별 룸코드 | `POST /api/games/<id>/join` | 학생 로그인 (소속 학급 일치) | 4자리 룸코드 검증, `gameRooms.participants`에 학생 등록 |
| **상태 동기화/하트비트** | 웹소켓 메시지 또는 SSE | `POST /api/games/<id>/sync` | 교사 또는 참여 학생 | `gameRooms.state` 업데이트 및 하트비트 타임스탬프 갱신 |
| **재접속 상태 복구** | 인메모리 소켓 재연결 | `GET /api/games/<id>/state` | 참여 중인 학생 또는 교사 | 최신 룸 상태, 참가자 명단, 게임 진행 데이터 반환 (복구) |
| **학생 룸 퇴장** | 소켓 연결 끊김 | `POST /api/games/<id>/leave` | 참여 학생 본인 | `gameRooms.participants`에서 제거 또는 비활성 마킹 |

---

### 1.3 게임 모듈 카탈로그 및 설치·복구 (Game Modules & Packaging)
> **핵심 원칙**: Cloud Run 컨테이너 환경에서 임의의 외부 바이너리나 Node.js 패키지 실행은 거부하고, **정적 웹 모듈(`static`)** 및 **사전 승인된 카탈로그(`APPROVED_CATALOG`)**를 신뢰 기반으로 설치·관리하며 원자적 롤백 메커니즘을 제공한다.

| 구분 | 레거시 로컬 계약 (`서버/game_installer.py`) | Firebase Phase 5 엔드포인트 (`cloud/api_server.py`) | 인가 규칙 (Authorization) | 처리 및 무결성 검증 |
|---|---|---|---|---|
| **카탈로그 조회** | `GET /api/games/catalog` | `GET /api/games/catalog` | 교사 로그인 필수 | 사전 승인된 교육용 정적 모듈 목록 반환 |
| **패키지 검사** | `POST /api/games/inspect` | `POST /api/games/inspect` | 교사 로그인 필수 (최대 50MB) | manifest.json 스키마 검증, ZipSlip 경로 탈출 방지, 파일 확장자 화이트리스트 검사, SHA-256 해시 계산 |
| **모듈 설치** | `POST /api/games/install` | `POST /api/games/install` | 교사 로그인 필수 (서버형은 운영자 필요) | 패키지 무결성 검증 후 `gameModules`에 메타데이터 저장. 실패 시 이전 버전 자동 롤백 |
| **모듈 제거** | `POST /api/games/<id>/uninstall` | `POST /api/games/<id>/uninstall` | 교사 로그인 필수 | 실행 중인 룸 중지 및 스코프 해제 후 모듈 상태 변경 (`keep_data` 옵션 지원) |
| **모듈 데이터 조회** | `GET /api/games/<id>/data` | `GET /api/games/<id>/data` | 교사 로그인 필수 | 모듈의 저장 데이터 존재 여부 및 백업 지원 여부 확인 |

---

## 2. Firestore 데이터 모델 및 스키마 설계

### 2.1 `polls` (독립 투표)
- **문서 ID**: `poll_<uuid>` 또는 `poll_<timestamp>`
- **필드 구성**:
  - `id` (string): 고유 투표 식별자
  - `class_id` (string): 소속 학급 ID (학급 격리 경계)
  - `created_by` (string): 투표를 생성한 교사 ID
  - `title` (string): 투표 제목 (최대 100자)
  - `description` (string): 상세 설명 (최대 500자)
  - `options` (array of objects):
    - `id` (string): 옵션 ID (`opt_1`, `opt_2`, ...)
    - `text` (string): 항목 텍스트 (최대 100자)
    - `color` (string): 표시 색상 HEX 코드
    - `votes` (int): 누적 득표 수
  - `allow_multiple` (bool): 복수 선택 허용 여부
  - `status` (string): 상태 (`open`, `closed`)
  - `total_voters` (int): 투표 참여 인원 수
  - `show_results` (bool): 학생에게 실시간 집계 결과 공개 여부
  - `join_code` (string): 6자리 숫자 참여 코드 (`100000` ~ `999999`)
  - `created_at` (string): 생성 일시 (ISO 8601)
  - `updated_at` (string): 갱신 일시 (ISO 8601)

### 2.2 `pollVoterHashes` (투표 익명 중복 방지 해시)
- **문서 ID**: `<poll_id>__<token_hash>`
- **필드 구성**:
  - `poll_id` (string): 대상 투표 ID
  - `token_hash` (string): 클라이언트 토큰의 단방향 SHA-256 해시값 (학생 식별 정보 일체 미포함)
  - `class_id` (string): 학급 ID (보존 정책 정리용)
  - `created_at` (string): 제출 일시 (ISO 8601)

### 2.3 `pollRetentionPolicies` (투표 데이터 보존 정책)
- **문서 ID**: `<class_id>`
- **필드 구성**:
  - `class_id` (string): 학급 ID
  - `teacher_id` (string): 설정한 교사 ID
  - `status` (string): `unconfigured` 또는 `configured`
  - `period` (string): 보존 기간 (`manual_only`, `session_end`, `1_day`, `7_days`, `semester`)
  - `reason` (string): 보존 및 수집 목적 설명 (최대 500자)
  - `auto_delete_enabled` (bool): 만료 해시 자동 정리 활성화 여부
  - `updated_at` (string): 최종 정책 설정 일시
  - `last_auto_purge_at` (string or null): 최근 자동 정리 실행 일시
  - `last_auto_purge_count` (int): 최근 자동 정리 삭제 건수

### 2.4 `gameScopes` (게임 엔진 학급 바인딩)
- **문서 ID**: `<game_id>`
- **필드 구성**:
  - `game_id` (string): 게임 식별자 (예: `alley8`, `donut`, `pico`, `fraction_blitz`, `quiz-cards`)
  - `class_id` (string): 현재 바인딩된 학급 ID
  - `teacher_id` (string): 바인딩을 선점한 교사 ID
  - `updated_at` (string): 바인딩 일시

### 2.5 `gameRooms` (실시간 게임 룸 상태)
- **문서 ID**: `<game_id>__<class_id>`
- **필드 구성**:
  - `game_id` (string): 게임 ID
  - `class_id` (string): 학급 ID
  - `teacher_id` (string): 개설 교사 ID
  - `room_code` (string): 4자리 숫자 입장 코드
  - `status` (string): `running` 또는 `stopped`
  - `state` (map): 게임 공유 상태 (점수, 진행 라운드, 설정 등)
  - `participants` (map of maps): 학생별 참여 정보
    - `<student_id>`: `{ name, joined_at, last_seen_at, state }`
  - `created_at` (string): 룸 개설 일시
  - `updated_at` (string): 최근 동기화 일시

### 2.6 `gameModules` (설치된 게임 모듈 레지스트리)
- **문서 ID**: `<module_id>`
- **필드 구성**:
  - `id` (string): 고유 모듈 식별자
  - `name` (string): 게임 표시 명칭
  - `version` (string): 시맨틱 버전 (예: `1.0.0`)
  - `author` (string): 제작자 정보
  - `category` (string): 분류
  - `description` (string): 게임 설명
  - `runtime_type` (string): `static` (클라우드 환경 표준)
  - `entry_file` (string): 진입점 파일 (`index.html`)
  - `endpoints` (map): `{ student, teacher, studio, health }`
  - `transports` (array): `["http"]`
  - `permissions` (map): `{ scope_required, allowed_roles }`
  - `is_builtin` (bool): 기본 내장 모듈 여부
  - `status` (string): `installed`, `installing`, `failed`
  - `package_hash` (string): 패키지 SHA-256 해시
  - `previous_version` (string or null): 이전 버전 (롤백용)
  - `installed_at` (string): 설치 일시

---

## 3. 권한 및 학급 격리 경계 (Security & Scoping)

1. **교사 권한 경계**:
   - 투표 및 게임 룸 생성, 상태 변경, 코드 재발급, 결과 공개 여부 설정은 **본인이 담당하는 학급(`owner` 또는 유효한 `classTeacherGrant`)**에 한하여 허용된다.
   - 타 교사가 개설한 투표나 바인딩된 게임 룸은 접근 및 조작이 거부된다 (`403 FORBIDDEN`).
2. **학생 권한 및 뷰 마스킹**:
   - 학생은 **본인이 소속된 학급(`classMemberships`)**의 활성 투표 및 실행 중인 게임 룸에만 접근할 수 있다.
   - 투표가 `show_results: false` 상태인 경우, 학생 대상 API 응답에서는 옵션별 득표수(`votes`) 및 총 투표자 수(`total_voters`)가 `null`로 마스킹된다.
3. **익명 투표의 1인 1표 보장**:
   - 학생 이름이나 학번을 투표 내용과 결합하여 저장하지 않는다.
   - 클라이언트에서 생성된 임의의 투표 토큰(UUID 등)의 SHA-256 단방향 해시만을 `pollVoterHashes`에 기록한다.
   - 투표 제출 시 Firestore 트랜잭션을 통해 해시 중복 여부를 원자적으로 검사하여 중복 투표를 완벽히 차단한다 (`409 ALREADY_VOTED`).
4. **단일 활성 학급 바인딩 (`single-active-class-per-engine`)**:
   - 하나의 게임 엔진은 동시에 한 학급만 점유할 수 있다.
   - 이미 타 학급에 의해 바인딩된 게임에 대해 다른 교사가 `start`를 시도하면 거부된다 (`409 SCOPE_CONFLICT`).
   - 오직 바인딩을 설정한 담당 교사만이 명시적으로 `release`할 수 있다.

---

## 4. 클라우드 환경 제약 및 아키텍처 결정 근거

1. **무상태 컨테이너(Cloud Run) 및 저장소 선택**:
   - Cloud Run의 로컬 파일시스템은 인스턴스 종료 시 사라지는 메모리 기반 임시 영역이므로, 모든 투표, 룸 상태, 참가자 명부, 모듈 메타데이터는 **Firestore에 영구 보존**한다.
2. **실시간 통신 방식의 단순화 및 비용 최적화**:
   - Cloud Run 무료 티어 환경에서 다중 인스턴스 간 웹소켓 연결 유지는 인스턴스 유휴 시간 부족, 연결 끊김 및 인스턴스 간 상태 불일치(Split-brain) 위험이 크다.
   - 따라서 **REST 기반 주기적 동기화/폴링(Polling) 및 상태 복구(State Recovery)** 구조를 채택한다. 클라이언트는 주기적으로 `sync`를 호출하여 최신 상태를 Firestore와 동기화하며, 네트워크 단절 후 재접속 시에도 `state` 엔드포인트를 통해 즉시 이전 진행 상황을 100% 복원한다.
3. **코드 실행 안전성 (임의 바이너리 차단)**:
   - Cloud Run 내부에서 검증되지 않은 Node.js 패키지나 바이너리 프로세스 실행은 심각한 보안 및 컨테이너 불안정을 야기한다.
   - 클라우드 경로에서는 정적 웹 모듈(`static`) 및 사전 승인된 카탈로그 모듈만 허용하며, 임의의 실행 파일이나 프로세스 실행형 모듈은 엄격히 차단한다.
