# 생각쑥쑥 게임 모듈화 0단계 조사 보고서: 현재 구조와 기준선 전수 조사

> Historical inventory: the one-class-per-engine rule documented below was the original baseline and is superseded by the per-class runtime implementation recorded in `docs/online-gap-implementation-plan-2026-10-20.md` (2026-10-21). Do not treat this snapshot as current online behavior.

- **보고서 작성 일시**: 2026-10-16
- **대상 저장소**: 이 문서를 포함하는 저장소 루트
- **조사 목적**: 기존 게임 관제실 연결 기능, 실행 런타임, API, 게이트웨이, 데이터 저장 및 보안 구조의 기준선을 전수 조사하여, 안전하고 하위 호환성을 갖춘 게임 모듈화(1~6단계) 설계를 위한 기술적 기반을 확립한다.
- **원칙 확인**: 0단계에서는 **기존 소스코드 수정을 일체 진행하지 않고 조사 및 분석 보고서만 작성**하였다.

---

## 1. 아키텍처 요약 및 핵심 근거 파일

생각쑥쑥 3.0의 게임 인프라는 크게 **(1) 단일 포트 메인 서버 및 게이트웨이**, **(2) 서버형 게임 수명주기 관리자(GameRuntime)**, **(3) 정적 미니게임 스캐너 및 순위표 관리자**, **(4) 교사 통합 게임 관제실 프런트엔드**의 4개 계층으로 구성되어 있다.

```
+---------------------------------------------------------------------------------------------------+
|                                 교사 통합 게임 관제실 (game-hub.html / game-hub.js)                |
+---------------------------------------------------------------------------------------------------+
       |                                           |                                     |
[미니게임 제어/조회]                       [학급 바인딩/서버 제어]               [교사용 화면 임베드/관제]
       v                                           v                                     v
+-----------------------------+         +-------------------------------+     +---------------------+
| 메인 서버 (start_server.py)  | <-----> | 게임 API 계층 (game_api.py)    |     | 통합 게이트웨이     |
| - /api/game/status          |         | - /api/games/status           |     | (game_gateway.py)   |
| - /api/game/control         |         | - /api/games/<id>/start/stop  |     | - /play/<id>/...    |
| - /api/game/score           |         | - /api/games/<id>/release     |     | - 티켓 HMAC 검증    |
| - scan_available_games()    |         +-------------------------------+     | - WS/SSE/HTTP 중계  |
+-----------------------------+                         |                     +---------------------+
       |                                                v                                |
+-----------------------------+         +-------------------------------+                |
| 정적 미니게임                |         | 게임 런타임 (game_runtime.py) |                |
| - 게임_서버/games/          |         | - GAMES 고정 레지스트리       |                |
|   ├── fraction_blitz        |         | - WindowsChildren (Job Object)|                |
|   └── word_match            |         | - GameScopeStore (학급 격리)  |                |
+-----------------------------+         +-------------------------------+                |
                                                        |                                |
                        +-------------------------------+----------------+               |
                        |                               |                |               |
                        v                               v                v               v
                [8번 골목 (alley8)]             [도넛 카운티 (donut)]    [피코 파크 (pico)]
                Node 내장 HTTP/WS               Node 내장 HTTP/SSE       Node + ws 패키지
                Port 8080                       Port 3000                Port 5000
```

### 핵심 근거 파일 목록
1. **[`서버/game_runtime.py`](../../서버/game_runtime.py)**:
   - `GAMES` 딕셔너리에 고정 정의된 게임 명세(`GameSpec`: id, title, port, teacher, student, transport)
   - Windows Job Object 기반 자식 프로세스 소유권 관리(`WindowsChildren`)
   - SQLite 기반 학급별 전용 바인딩 관리(`GameScopeStore` -> `game_runtime_scopes` 테이블)
   - 프로세스 헬스체크(`health`), 단방향 프로세스 메트릭스 수집(`process_metrics`), 시작/종료/해제 직렬화
2. **[`서버/game_api.py`](../../서버/game_api.py)**:
   - 교사용 통합 관리 API (`/api/games/status`, `/api/games/<id>/start`, `/api/games/<id>/stop`, `/api/games/<id>/release`, `/api/games/<id>/logs`)
   - 학생용 참여 가능 게임 조회 API (`/api/games/participation`)
   - 레거시 호환 래퍼 API (`/api/<id>/status`, `/api/<id>/start`, `/api/<id>/stop`, `/api/<id>/release`)
3. **[`서버/game_gateway.py`](../../서버/game_gateway.py)**:
   - 메인 포트 단일 진입점 프록시 (`/play/<id>/...`)
   - `X-Classroom-Proxy` 티켓 검증 (HMAC-SHA256, 만료 30초, 역할/권한 바인딩)
   - HTTP, WebSocket (101 Switching Protocols), SSE (`text/event-stream`) 프로토콜 중계
   - HTML 내 `<script src="/game-gateway.js"></script>` 자동 주입을 통한 클라이언트 경로 보정
4. **[`서버/start_server.py`](../../서버/start_server.py)**:
   - 메인 웹 서버 라우팅 (`ClassroomHTTPHandler`), 정적 파일 마운트, 세션 토큰 발급
   - 미니게임 정적 폴더 스캔 함수 (`scan_available_games()`, `게임_서버/games/`)
   - 미니게임 실시간 제어(`/api/game/control`), 점수 제출(`/api/game/score`), 순위표 조회(`/api/game/status`)
5. **[`교사용_프로그램/game-hub.html`](../../교사용_프로그램/game-hub.html)** & **[`game-hub.js`](../../교사용_프로그램/game-hub.js)**:
   - 4개 탭(`minigame`, `alley8`, `donut`, `pico`) 기반 통합 UI
   - 교사용 화면 iframe 임베딩 및 원격 프로세스 시작/종료/학급연결 토글
   - 실시간 메트릭(RSS 메모리, CPU 누적 시간), 룸 코드/접속 주소 복사, 맵 스튜디오 열기
6. **[`게임_서버/game_sdk.js`](../../게임_서버/game_sdk.js)**:
   - 정적 웹 미니게임용 표준 클라이언트 SDK (`ClassroomGame.init`, `submitScore`, `finishGame`)

---

## 2. 관제실 연결 기능 전수 조사표

현재 시스템에 연결된 게임 및 관제 기능은 총 5종(독립 서버형 3종 + 정적 미니게임 2종)입니다.

| 게임 ID | 게임 명칭 | 실행 형태 | 포트 | 전송 방식 | 교사 진입 경로 | 학생 접속 경로 | 인증 및 권한 | 데이터 위치 및 상태 보관 |
|---|---|---|---|---|---|---|---|---|
| **alley8** | 8번 골목 (3D 루프 퍼즐) | Node.js 백엔드 (`server.js`) | `8080` (고정) | HTTP + WebSocket (자체 구현) | `/play/alley8/teacher/` | `/play/alley8/student/` (QR/4자리 룸코드) | 교사 세션 필수, 학생 세션 또는 학급 제한 검증 | 인메모리 (`students`, `roomCode`, `teacherSocket`), 정적 퀴즈 (`data/default_quizzes.json`) |
| **donut** | 스마트 도넛 카운티 (2.5D 물리 배틀) | Node.js 백엔드 (`server.js`) | `3000` (고정) | HTTP + SSE (`/api/stream`) | `/play/donut/teacher.html` | `/play/donut/student.html` (4자리 PIN) | 교사 세션 필수, 학생 세션 검증 | 인메모리 (`rooms = {}`, `clients = {}`), 종료 시 메모리 초기화 |
| **pico** | 에듀 파크 (2D 협동 액션) | Node.js 백엔드 (`server.js`, `ws` 의존) | `5000` (환경변수 `PICO_PORT` 가능) | HTTP + WebSocket (`ws` 패키지) | `/play/pico/dashboard` (관제실), `/play/pico/studio` (스튜디오) | `/play/pico/student.html` (모둠별 QR/4자리 코드) | 교사 세션 필수, 학생 모둠 인증 | 인메모리 세션/모둠 진행상태(`sessionState`), CSV 리포트 생성 (`/api/report/csv`) |
| **fraction_blitz** | 분수 연산 스피드 챌린지 | 정적 웹 모듈 (메인 서버 서빙) | 메인 포트 (`8000`) | 정적 서빙 + 메인 HTTP API | 관제실 1번 탭 (제어 드롭다운) | 메인 서버 `/games/fraction_blitz/index.html` | 생각쑥쑥 로그인 학생만 점수 제출 가능 | 메인 서버 인메모리 순위표 (`game_state["leaderboard"]`) |
| **word_match** | 교과 핵심 어휘 매칭 | 정적 웹 모듈 (메인 서버 서빙) | 메인 포트 (`8000`) | 정적 서빙 + 메인 HTTP API | 관제실 1번 탭 (제어 드롭다운) | 메인 서버 `/games/word_match/index.html` | 생각쑥쑥 로그인 학생만 점수 제출 가능 | 메인 서버 인메모리 순위표 (`game_state["leaderboard"]`) |

> **[중요] 익명 투표·확률 룰렛([`교사용_프로그램/vote/`](../../교사용_프로그램/vote/))의 위상**:
> 익명 투표·확률 룰렛은 게임이 아니며, 게임 관제실의 목록이나 `GAMES` 레지스트리에 일절 포함되지 않는 **독립 최상위 행정/자치 프로그램**이다. 독자적인 SQLite DB(`서버/data/vote.sqlite3`), 독자 포트(3100), 독자 런타임(`서버/vote_runtime.py`), 독자 게이트웨이(`서버/vote_gateway.py`), 독자 CLI 도구(`서버/vote_ops.py`)를 가지며, 이번 게임 모듈화의 대상에서 엄격히 분리·보존된다.

---

## 3. "새 폴더에 두면 자동 감지" 안내의 실제 동작 여부 정밀 검증

### 3.1 안내 문구 위치
[`교사용_프로그램/game-hub.html` 101행](../../교사용_프로그램/game-hub.html#L101):
```html
<span>💡 게임 모듈 추가: <code>게임_서버/games/새폴더/index.html</code>에 배치 시 자동 감지</span>
```

### 3.2 실제 구현 연결 체인
1. **스캔 구현**: [`서버/start_server.py`의 `scan_available_games()`](../../서버/start_server.py#L115-L132)
   ```python
   def scan_available_games():
       games_dir = os.path.join(PROJECT_ROOT, '게임_서버', 'games')
       games_list = []
       if os.path.exists(games_dir):
           for entry in os.listdir(games_dir):
               full_path = os.path.join(games_dir, entry)
               if os.path.isdir(full_path) and os.path.exists(os.path.join(full_path, 'index.html')):
                   title_map = { ... }
                   title = title_map.get(entry, f"🎮 {entry} (커스텀 학습 게임)")
                   games_list.append({"id": entry, "title": title, "path": f"/games/{entry}/index.html"})
   ```
2. **상태 API 제공**: [`서버/start_server.py`의 `GET /api/game/status`](../../서버/start_server.py#L362-L388)
   `avail_games = scan_available_games()` 결과를 `"available_games"` 필드에 담아 반환.
3. **프런트엔드 렌더링**: [`교사용_프로그램/game-hub.js`의 `updateGameHubUI()`](../../교사용_프로그램/game-hub.js#L67-L69)
   `data.available_games`를 순회하여 `gameSelector` 드롭다운의 `<option>` 엘리먼트를 동적으로 생성.
4. **정적 파일 마운트**: [`서버/start_server.py`의 `do_GET` 라우터](../../서버/start_server.py#L408-L411)
   `'/games/': os.path.join(PROJECT_ROOT, '게임_서버', 'games')`로 연결되어 `/games/새폴더/index.html` 접근이 가능.

### 3.3 검증 결론: "반쪽짜리 제한적 동작 (중대한 괴리 존재)"
- **동작하는 부분**: `게임_서버/games/<새폴더>/index.html`에 HTML5/JS 정적 웹 게임을 추가할 경우, 관제실 1번 탭의 미니게임 드롭다운에 `🎮 <새폴더> (커스텀 학습 게임)`으로 자동 감지되어 선택할 수 있으며, 학생 화면에서 정적 URL로 실행된다.
- **동작하지 않는 부분 (치명적 한계)**:
  1. **서버형 게임 프로세스 실행 불가**: `server.js`나 파이썬 백엔드가 필요한 게임은 폴더에 넣어도 Node/Python 프로세스가 실행되지 않는다.
  2. **고정 런타임 레지스트리 미등록**: `game_runtime.py`의 `GAMES` 딕셔너리에 수동 코딩되지 않는 한 게이트웨이 티켓 발급, 프로세스 시작/종료, 포트 바인딩, 메트릭스 수집이 일절 불가능하다.
  3. **게이트웨이 차단**: `game_gateway.py`는 `parts[2] not in GAMES`인 요청을 404/차단하므로, `/play/<새폴더>/...` 형태의 안전한 단일 포트 프록시가 작동하지 않는다.
  4. **관제실 탭 고정**: `game-hub.html`과 `game-hub.js`의 탭 목록(`minigame`, `alley8`, `donut`, `pico`)이 하드코딩되어 있어 독자적인 관제 탭이 생성되지 않는다.
  5. **보안 검증 부재**: 파일 구조, 유해 스크립트, 크기, 심볼릭 링크 탈출에 대한 검증 메커니즘이 전혀 없다.

---

## 4. 보존 대상 목록화 (절대 불변 기준선)

게임 모듈화 리팩터링 및 신규 규격 적용 시 아래 요소들은 **100% 하위 호환성을 유지해야 하며 절대 변경되거나 파괴되어서는 안 된다.**

### 4.1 기존 진입 URL 및 게이트웨이 경로
- 메인 관제실: `https://localhost:8000/교사용_프로그램/game-hub.html`
- 골목 8번 교사용: `/play/alley8/teacher/` (직접 포트 호환: `http://localhost:8080/teacher/`)
- 골목 8번 학생용: `/play/alley8/student/`
- 도넛 카운티 교사용: `/play/donut/teacher.html` (직접 포트 호환: `http://localhost:3000/teacher.html`)
- 도넛 카운티 학생용: `/play/donut/student.html`
- 피코 파크 교사용: `/play/pico/dashboard` (관제실), `/play/pico/studio` (맵 스튜디오)
- 피코 파크 학생용: `/play/pico/student.html`
- 미니게임 정적 경로: `/games/fraction_blitz/index.html`, `/games/word_match/index.html`

### 4.2 학생 참여 코드 및 QR 접속 체계
- **골목 8번**: 교사 관제 화면에 표시되는 **4자리 숫자 룸 코드** 및 룸 코드가 내장된 학생 접속 안내 QR 코드
- **피코 파크**: 1~6모둠 카드의 **개별 접속 QR 코드** 및 **모둠별 4자리 고유 참여 코드** (`0000`~`9999`)
- **도넛 카운티**: 교사 화면의 실시간 룸 PIN 생성 및 학생 PIN 입력 접속

### 4.3 학급별 권한 및 격리 구조 (`game_runtime_scopes`)
- `game_runtime_scopes` SQLite 테이블 (`game_id TEXT PRIMARY KEY, scope_json TEXT NOT NULL`)
- **규칙 1**: 게임 엔진당 **동시에 오직 1개 학급만 연결** 가능 (`single-active-class-per-engine`)
- **규칙 2**: 실행 중 학급 변경 불가 (`RuntimeErrorResponse("실행 중인 게임의 학급을 변경할 수 없습니다.")`)
- **규칙 3**: 서버가 중지되어도 담당 교사가 명시적으로 `release`하기 전까지 학급 예약 상태 보존
- **규칙 4**: 담당 교사(`teacher_id`) 본인만 학급 연결 해제 가능

### 4.4 프로세스 수명주기 및 포트 안전 원칙
- **소유한 프로세스만 관리**: 메인 런처가 `subprocess.Popen`으로 직접 실행한 자식 프로세스만 관리하며, 기존에 포트를 점유하고 있는 외부 프로세스를 임의로 종료(`kill`)하지 않음 (`port_conflict` 상태 처리).
- **Windows Job Object 연동**: 부모 파이썬 프로세스 종료 시 자식 프로세스가 고아(orphan)로 남지 않고 반드시 OS 레벨에서 일괄 종료됨.

### 4.5 레거시 API 인터페이스
- `GET/POST /api/alley8/status`, `/start`, `/stop`, `/release`
- `GET/POST /api/donut/status`, `/start`, `/stop`, `/release`
- `GET/POST /api/pico/status`, `/start`, `/stop`, `/release`
- `POST /api/game/control` (action: `start`, `stop`, `reset`, `change_game`, `toggle_ranks`)
- `POST /api/game/score` (학생 점수 제출 및 검증)

### 4.6 데이터 보존
- 기존 학생 평가 DB (`서버/data/` 내부 SQLite DB 파일들) 및 학생 답안/점수 데이터에 대한 불변성 유지
- 익명 투표 DB (`서버/data/vote.sqlite3`) 및 관련 코드의 완전 격리

---

## 5. 공통 모듈 계약(Contract) 필요 사항 및 게임별 차이 분석

새로운 외부 게임 모듈을 일관되고 안전하게 플러그인 형태로 수용하기 위해서는 표준화된 계약 명세서(`manifest.json`)가 필요하다.

### 5.1 공통 계약 요구사항
1. **식별자 및 메타데이터**: `id` (영문/숫자/하이픈, 충돌 방지), `name`, `version`, `author`, `description`
2. **실행 유형 (Runtime Type)**:
   - `static`: Node/Python 프로세스 없이 정적 HTML/CSS/JS 에셋만 제공되는 미니게임
   - `node_builtin`: 외부 npm 패키지 없이 Node.js 내장 모듈만 사용하는 경량 서버
   - `node_packaged`: `package.json` 및 `node_modules`가 포함된 서버형 게임
   - `python_wsgi` / `python_script`: 파이썬 기반 서버형 게임 (확장 시)
3. **엔드포인트 라우팅 명세**:
   - `teacher_entry`: 교사용 대시보드 진입 경로 (예: `/dashboard`, `/teacher/`)
   - `student_entry`: 학생용 플레이 진입 경로 (예: `/student/`, `/student.html`)
   - `studio_entry`: 선택적 교사용 에디터/스튜디오 경로 (예: `/studio`)
   - `health_path`: 준비 상태 및 생존 확인 엔드포인트 (기본값: `/api/health`)
4. **전송 프로토콜 요구사항 (Transports)**:
   - `http`, `websocket`, `sse` 중 해당 모듈이 게이트웨이에 요구하는 통신 방식 명시
5. **포트 요구사항**:
   - 고정 포트 하드코딩 대신, 런타임이 환경변수(예: `PORT` 또는 `CLASSROOM_GAME_PORT`)로 동적 주입하는 루프백 포트를 청취하도록 강제.
6. **권한 및 보안 스코프**:
   - `requires_auth`: 교사/학생 인증 필수 여부
   - `scope_supported`: 학급 격리 모드 지원 여부 및 `CLASSROOM_GAME_SCOPE` 수신 여부
7. **데이터 보존 정책**:
   - 저장 데이터 디렉터리 경로 (`data_dir`)
   - 모듈 언인스톨/삭제 시 학생 플레이 기록 및 점수 보존 여부

### 5.2 기존 게임별 차이점 및 어댑터 필요 사항

| 항목 | 기초 미니게임 (fraction/word) | 8번 골목 (alley8) | 도넛 카운티 (donut) | 피코 파크 (pico) |
|---|---|---|---|---|
| **프로세스 유무** | 없음 (정적) | Node 자식 프로세스 | Node 자식 프로세스 | Node 자식 프로세스 |
| **npm 종속성** | 없음 | **순수 내장 모듈** | **순수 내장 모듈** | **`ws` 패키지 필요** |
| **통신 방식** | HTTP REST (상위 서버) | WebSocket (직접 구현) | SSE (`/api/stream`) | WebSocket (`ws` 모듈) |
| **룸 관리 개념** | 관제실 전역 1개 룸 | 4자리 룸코드 (`roomCode`) | 4자리 PIN (`pin`) | 6개 모둠별 4자리 코드 (`joinCodes`) |
| **교사 제어 UI** | 관제실 1번 탭 네이티브 폼 | 자체 교사 대시보드 iframe | 자체 교사 대시보드 iframe | 관제 대시보드 + 맵 스튜디오 iframe |
| **점수 제출 방식** | `game_sdk.js` -> 메인 API | 교사 서버 내부 집계 | 교사 서버 내부 집계 | CSV 리포트 생성 및 실시간 관제 |

---

## 6. 보안·개인정보·백업·학교망·오프라인 환경 위험 분석

### 6.1 파일 시스템 및 패키지 보안 위험
- **경로 탈출 (Path Traversal / Zip Slip)**:
  외부 압축 패키지(.zip)를 교사가 업로드하여 압축 해제할 때 `../../` 또는 절대경로가 포함되어 상위 폴더의 시스템 파일을 덮어쓰거나 임의 코드를 주입할 위험.
- **압축 폭탄 (Decompression Bomb)**:
  수십 KB 크기의 압축 파일이 수십 GB로 풀려 교사 PC의 디스크 공간을 고갈시키는 서비스 거부(DoS) 위험.
- **임의 코드 실행**:
  검증되지 않은 `server.js`나 바이너리가 실행될 경우, 학생/교사 PC에서 파일 탈취, 악성코드 실행, 랜섬웨어 감염 위험 발생.

### 6.2 네트워크 및 게이트웨이 보안 위험
- **SSRF (Server-Side Request Forgery)**:
  게이트웨이가 클라이언트 요청 경로를 기반으로 로컬호스트 외의 임의 IP/포트로 프록시를 중계할 경우, 교내 인트라넷 관리망이나 내부 서비스가 공격에 노출될 위험.
- **권한 상승 (Privilege Escalation)**:
  학생이 브라우저 주소창에 교사용 엔드포인트(예: `/play/<id>/teacher` 또는 `/dashboard`)를 직접 입력하여 교사 권한을 획득하거나 정답/룸 코드를 탈취할 위험.
- **모듈 간 간섭 및 데이터 탈취**:
  동일 오리진(`localhost:8000`) 환경에서 A 모듈의 클라이언트 스크립트가 B 모듈의 LocalStorage나 Cookie를 읽어갈 수 있는 크로스 오리진 격리 취약점.

### 6.3 개인정보 및 데이터 수명주기 위험
- **학생 개인정보 무단 수집**:
  외부 개발자가 제작한 게임이 학생의 실명, 학번, 디바이스 정보를 외부 서버로 전송할 위험.
- **데이터 유실 (Life-cycle Coupling)**:
  교사가 게임 모듈을 업데이트하거나 삭제할 때, 학생들의 소중한 협동 학습 기록이나 누적 점수 데이터까지 함께 영구 삭제되는 위험.

### 6.4 학교망(폐쇄망) 및 오프라인 환경 위험
- **외부 인터넷 연결 부재 (Offline / Air-gapped)**:
  학교 교실망은 보안상 외부 인터넷 접근이 차단되거나 유해사이트 차단 방화벽이 엄격함. 실행 시점에 `npm install`이나 CDN 스크립트 로드(`https://...`)를 시도하면 게임이 즉시 멈추거나 실패함.
- **Windows 방화벽 경고**:
  모듈이 `0.0.0.0`(모든 네트워크 인터페이스)으로 포트를 열면 Windows 보안 경고 팝업이 발생하여 교사를 혼란스럽게 함. 모듈은 반드시 `127.0.0.1`(loopback)만 바인딩해야 함.

---

## 7. 1단계 모듈 규격 설계를 위한 주요 의사결정 과제

다음 단계(1단계: 모듈 규격과 보안 설계서)를 진행하기 위해 결정해야 할 핵심 설계 과제는 다음과 같습니다.

1. **패키지 패키징 및 서명 방식**:
   - 모듈을 `.zip` 압축 아카이브로 배포할 것인가, 디렉터리 번들 형태로 배포할 것인가?
   - 교육청/학교 차원의 신뢰할 수 있는 모듈 인증을 위해 SHA-256 해시 검증 및 Ed25519 디지털 서명을 도입할 것인가?
2. **포트 할당 전략**:
   - 기존의 고정 포트(8080, 3000, 5000)를 완전히 폐지하고 임의의 가용 루프백 포트를 동적으로 배정할 것인가, 아니면 레거시 게임은 고정 포트를 유지하고 신규 모듈에만 동적 포트를 적용할 것인가?
3. **런타임 의존성 격리 정책**:
   - 오프라인 환경을 위해 신규 Node.js 모듈은 `vendor` 또는 `node_modules`를 패키지 내에 완전 포함(Self-contained)하도록 강제할 것인가?
4. **모듈 격리 저장소 디렉터리 분리**:
   - 신규 모듈 설치 위치를 기존 프로젝트 코드(`교사용_프로그램/`)와 분리된 전용 디렉터리(예: `서버/installed_modules/` 또는 `게임_서버/modules/`)로 둘 것인가?

---

## 8. 0단계 완료 확인

- **코드 수정 여부**: 확인 완료. 기존 코드(`server.js`, `game_runtime.py`, `game-hub.js`, `start_server.py` 등)에 대한 수정은 **단 한 줄도 발생하지 않았음**.
- **운영 데이터 무결성**: `서버/data/vote.sqlite3` 및 기존 학생/교사 DB 상태 불변 유지.
- **산출물**: 본 보고서 [`docs/game-modules/phase-0-inventory.md`](phase-0-inventory.md) 단독 생성 완료.
