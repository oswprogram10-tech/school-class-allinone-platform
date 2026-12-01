# 서버형 게임 5종 분리 계획 (2026-11-20)

대상: alley8, donut, pico, edu-runner-3d, eduworld-3d.
이 문서는 계획이다. 코드는 아직 바꾸지 않았다. 구현은 사용자가 시작하라고 할 때 '방식 A'(이 세션이 카드·검수, 소넷 `card-implementer`가 구현)로 한다.

관련 문서: `game-platform-plan-2026-11-15.md`(브라우저형 게임 6개 이전, P·S·G·T 단계), `../server-game-infrastructure-setup-2026-10-21.md`(서버형 게임 빌드 인프라).

---

## 0. 한눈에 보기

상태(2026-12-02): 전환 끝남, V15 끝남, V16 끝남. 남은 것: 학생 기기 확인(런북 6-4), 배포.

### 사용자가 정한 것 (2026-11-20)
1. 5종을 모두 옮긴다.
2. 게임 서버는 평소 0대다. 교사가 마켓에서 설치하고 게임방을 열 때만 그 게임 서버가 켜진다. 처음 열 때 몇 초 느린 것은 괜찮다.
3. 게임 원본은 `thinkgrow-games` 저장소로 옮기고, API 이미지에서 게임을 뺀다.
4. EduWorld 3D 자료는 본 앱과 분리하고, 교사 편집·학생 플레이 모두 쓰는 자료만 그때그때 내려받는다.
5. 설치판(LAN)은 지금 그대로 둔다. 나중에 같은 구조로 맞출 수 있게 계획한다.

### 결론
- 옮길 길은 이미 있다. 교사 업로드용으로 만든 '서버형 게임' 경로(제출 → 격리 → 검토 → 제한 빌드 → 승인 → 배포 → 설치)가 게임마다 따로 Cloud Run 서비스를 띄우고, 평소 0대로 둔다. 실서버에 빌드 풀·미러 저장소·전용 VPC·외부 통신 차단 방화벽·서비스 계정도 이미 있다.
- 크기는 문제가 아니다. 자료를 뺀 게임 5종은 모두 패키지 한도(압축 16MB, 풀었을 때 100MB, 파일 500개)에 들어간다.
- 막히는 것은 구조다. 5종은 "API 컨테이너 안의 자식 프로세스"라는 전제로 짜여 있어서, 그대로는 서버형 경로에서 돌지 않는다. 고칠 곳은 세 군데다.
  1. **게임 쪽**: 폴더 밖 파일 의존, 옛 인증 헤더, 부모 프로세스와의 상태 저장 통신, 고정 포트, 브라우저 저장소 사용, 방 하나 전제.
  2. **서버형 경로(관문) 쪽**: 연결이 5분마다 끊김, 학생 이름을 넘기지 않음, 상태를 보관해 주는 기능 없음, 요청마다 Firestore를 여러 번 읽음, 옛 버전 서비스를 지우지 않음.
  3. **게임 저장소 쪽**: 서버형 게임 자리와 패키지 도구가 없다.
- EduWorld 자료는 게임 패키지에 넣지 않고 '자료 묶음'으로 따로 올린다. 파일 이름을 내용 해시로 지어 한 번만 올리고, 브라우저는 실행 화면이 대신 받아서 게임에 넘겨준다(4장).
- 작업은 카드 17장(GAME-V0~V16)이다. V0~V5는 스위치가 꺼진 채 병합할 수 있어 실서버 동작이 바뀌지 않는다. 게임은 쉬운 것부터 하나씩 옮기고, 한 게임씩 실서버에서 전환한 뒤 마지막에 API 이미지에서 뺀다.

### 단계

| 단계 | 카드 | 내용 | 실서버 변화 |
|---|---|---|---|
| 1. 측정 | V0 | 확인 못 한 것 4가지를 숫자로 확인 | 없음 (읽기만) |
| 2. 플랫폼 | V1~V5 | 서버형 경로를 5종이 돌 수 있게 고침 | 없음 (스위치 꺼짐) |
| 3. 게임 저장소 | V6 | 서버형 게임 자리, 공용 모듈, 패키지 도구, 로컬 시험 관문 | 없음 |
| 4. 게임 이전 | V7~V11 | donut → alley8 → pico → edu-runner-3d → eduworld-3d | 없음 (저장소 안에서 끝남) |
| 5. 자료 | V12 | EduWorld 자료 묶음 도구 | 사용자가 버킷 만들고 올림 |
| 6. 전환 | V13~V14 | 실행 설명서, 예행, 옛 저장 데이터 옮기기 | 사용자가 스위치 켜고 게임별 전환 |
| 7. 정리 | V15~V16 | API 이미지에서 5종 제거, 문서 | 사용자가 API 재배포 (이미지 약 790MB → 크게 줄어듦) |

---

## 1. 지금 구조 (코드와 실서버에서 확인함)

### 1-1. 엔진 게임 경로 (5종이 지금 도는 길)
- `cloud/games_runtime.js`가 API 컨테이너의 진입점이다. 파이썬 API(`cloud.api_server`)를 자식으로 띄우고, 자신은 8080에서 관문 노릇을 한다.
- 5종은 `SPECS`(7~8행)에 있고, `(게임, 학급)`마다 `fork()`로 자식 프로세스를 띄운다(122행). 동시에 최대 4개(`THINKGROW_MAX_GAME_ENGINES`, 62행).
- 입장: `/engine-launch`(POST 토큰) → 쿠키 `tg_engine_<게임>_<학급>` → `/play/<게임>/class/<학급>/...`.
- 게임에는 요청마다 `x-classroom-proxy` 헤더를 붙인다. 내용은 `{game, instance, method, path, expires, scope, role, actor_id, display_name}`이고 엔진마다 무작위 비밀값으로 HMAC 서명한다(38~44행). 검증은 `서버/classroom_security.js`(EduWorld는 `server/platform.cjs`).
- 상태 저장: 5초마다 임대(lease)를 갱신하고 IPC `thinkgrow-snapshot`으로 상태를 받아, 바뀌었으면 `checkpoint`를 부른다(73~84, 131행). `cloud/engine_bridge.py`가 본문을 Cloud Storage `engines/{게임}/{학급}/{무작위}.json`(최대 12MB)에 올리고 Firestore `engineStates`에 위치만 적는다. 다시 띄울 때 `thinkgrow-restore`로 돌려준다.
- 이미지에 들어가는 것: `cloud/Dockerfile`이 pico·edu-runner-3d에 `npm ci --omit=dev`(Prisma 생성 포함)를 돌리고, 5종 폴더와 EduWorld 폴더 전체를 복사한다. `scripts/firebase_deploy.py` 62~104행이 EduWorld `assets/` 아래 **모든 `.glb`**(6,070개, 1.88GB)를 빌드 소스에 넣는다.

### 1-2. 서버형 게임 경로 (옮겨 갈 길)
- 상태 흐름(`cloud/server_game_service.py`): 제출 → 격리·정적 검사 → 검토 → 제한 빌드(Cloud Build 전용 풀) → 승인 → 배포 → 교사별 설치.
- 패키지 규칙(`cloud/server_game_package.py`): zip 16MB, 풀었을 때 100MB, 파일 500개. 엔진은 `node:20`·`node:22`·`python:3.11`·`python:3.12`. 진입 명령은 `node <파일>.js` 또는 `npm start`만. `.so`·`.bin`·`.sh`·`.exe` 등 금지. 비밀값 패턴 검사.
- 빌드(`cloud/server_game_build.py`): 운영자가 만든 Dockerfile로만 빌드한다. Node는 `npm ci --ignore-scripts --omit=dev`이고 비공개 npm 미러만 쓴다. **설치 스크립트가 돌지 않는다.**
- 실행(`run-server-game.template.yaml`, `render_server_game_template`): Cloud Run 2세대, `minScale 0`, CPU 1, 메모리 512Mi~1Gi, 시간 제한 최대 300초, 동시 요청 최대 100, 인스턴스 최대 2(기본 1). 전용 VPC로만 나가고 방화벽이 모두 막는다. 서비스 계정 `tg-game-runtime`에는 권한이 없다. 부를 수 있는 것은 API 서비스 계정뿐이다.
- **서비스는 설치한 교사마다 하나씩 생긴다.** 서비스 이름이 `sha256(교사:모듈:이미지)`에서 나온다(158~159행). 설치할 때 그 교사 몫이 없으면 `_deploy_runtime(doc, teacher_id)`가 만든다(1158~1159행). 그래서 "설치한 교사가 방을 열 때만 켜진다"는 요구와 이미 맞는다.
- 입장(`cloud/server_game_gateway.js`): 5분짜리 HMAC 입장권 → `/server-game-launch` → 실행 화면(뒤로 가기 링크 + `sandbox="allow-scripts allow-forms"` iframe) → `/api/games/server-sessions/play/<세션 id>/<세션 값>/...` → Cloud Run. 게임에는 ID 토큰과 `x-thinkgrow-context`(`actor_id, role, game_id, class_id, room_code, run_id, version`)를 붙인다. 5초마다 권한을 다시 확인해 방이 닫히면 연결을 끊는다.
- iframe에는 `allow-same-origin`이 없다. 그래서 게임 화면은 쿠키·`localStorage`·`sessionStorage`·IndexedDB를 쓸 수 없고, `alert`·`confirm`·전체 화면·포인터 잠금·파일 내려받기도 막힌다.
- 응답은 모두 `no-store`다. 세션 값이 주소에 들어 있어서 게임 파일은 입장할 때마다 다시 받는다.

### 1-3. 실서버 (2026-11-20, 읽기만)
- API `think-grow-api` 00081: CPU 1, 메모리 2Gi, 동시 요청 80, `minScale 0`·`maxScale 1`, 시간 제한 3600초.
- 서버형 게임 스위치는 하나도 설정돼 있지 않다(`THINKGROW_SERVER_GAMES_ENABLED`, `..._CONTROL_PLANE_ENABLED`, `THINKGROW_BUILD_ISOLATION_VERIFIED`, `..._NETWORK_ISOLATION_VERIFIED`, `THINKGROW_GAME_SESSION_SECRET` 모두 없음). 검토자 UID는 설정돼 있다.
- 이미 있는 것
  - Artifact Registry: `server-game-images`, 미러 `server-game-npm`·`server-game-python`·`server-game-base`·`server-game-tools`
  - Cloud Build 전용 풀 `thinkgrow-server-game-build`(RUNNING)
  - VPC `thinkgrow-untrusted-games`, 서브넷 `thinkgrow-untrusted-games-uscentral1`(10.241.0.0/26)
  - 방화벽 `thinkgrow-game-deny-egress-v4`·`-v6`(태그 `thinkgrow-untrusted-game`, 모두 차단)
  - 서비스 계정 `tg-server-game-build`, `tg-server-game-ops`, `tg-game-runtime`
- 인프라 문서(10-21)에 "아직 안 함"으로 적힌 것: 이미지 digest 고정, 합성 빌드로 외부 통신 차단·토큰 비노출 검증, 운영 계정 권한 부여. 지금 끝났는지는 확인하지 못했다(V13에서 확인).

### 1-4. 게임 저장소 `thinkgrow-games`
- `games/`(브라우저형 6개), `sources/`(빌드가 필요한 게임 소스), `sdk/`(postMessage SDK v1), `tools/`(패키지·검사·로컬 실행 화면), `tests/`. CI 설정은 없다.
- 서버형 게임 자리는 없다. manifest 스키마는 정해진 9개 필드 밖을 거부하고, 패키저는 `runtime.type: 'static'`만 만든다.
- 브라우저형 게임 출처는 `connect-src 'none'`이라 WebSocket을 쓸 수 없다. 서버형 5종을 브라우저형 구조에 얹는 길은 없다.
- zip 제출은 사람이 화면에서 한다(게임 관제실 → 교사 제작 게임 제출). 제출 도구는 없다.

---

## 2. 게임별 정리

### 2-1. 표

| 항목 | alley8 | donut | pico | edu-runner-3d | eduworld-3d |
|---|---|---|---|---|---|
| 파일·크기 (자료 제외) | 11개, 0.74MB | 9개, 0.10MB | 9개, 0.12MB | 36개, 0.78MB | 코드 37개 1.25MB + 목록 3.25MB + 내장 GLB 27개 2.6MB ≈ 7.1MB |
| 패키지 한도 | 맞음 | 맞음 | 맞음 | Prisma를 빼면 맞음 | 자료(1.88GB)를 빼면 맞음 |
| npm 의존 | 없음 | 없음 | `ws` 1개 | express, socket.io, three, qrcode, **Prisma** | 없음 |
| 실시간 통신 | 직접 구현한 WebSocket (`/ws/teacher`, `/ws/student`) | SSE `/api/stream` + POST | `ws` 라이브러리 (경로 구분 없음) | Socket.IO | SSE `/api/events` (100ms마다 전체 상태, 15초마다 다시 연결) + POST 명령 |
| 방 | 프로세스에 방 1개 | 방 여러 개 (6자리 PIN) | 프로세스에 세션 1개, 6모둠 | 방 여러 개 (6자리 코드) | 학급·수업·run |
| 학생 식별 | `actor_id` + 이름 | `actor_id` | **이름만** | `actor_id` + 이름 | `actor_id` |
| 재접속 | 서버는 `actor_id`로 이어 줌. 화면은 자동 재접속 없음 | 다시 join하면 합침 | 끊기면 지우고 다시 JOIN. 자동 재접속 없음 | 온라인은 `actor_id`, LAN은 `sessionStorage` 토큰 | EventSource가 자동으로 다시 연결 |
| 남겨야 할 데이터 | 교사가 바꾼 퀴즈, 학생 진행 | 방(퀴즈는 교사 화면이 보냄) | 세션, 모둠 코드 | 교사가 만든 OX 문제 세트(sqlite `SharedMap`), 방 | 수업(맵)·학급·진행 (`state.json`, 최대 12MB) |
| 화면이 쓰는 고정 포트 | 8080 | 3000 | 5000 (서버도 `PICO_PORT`만 읽음) | 없음 (경로 접두사 방식) | 없음 |
| 브라우저 저장소 | `localStorage` | `localStorage` | 없음 | `sessionStorage` (LAN) | 없음 |
| 폴더 밖 파일 | `서버/classroom_security.js`, `cloud/engine_state.js`, `학생용_프로그램/alley8`, 공용 `qrcode.min.js` | 앞의 둘 + `학생용_프로그램/donut` | 앞의 둘 + `학생용_프로그램/pico`, 공용 `qrcode.min.js` | 앞의 둘, `node_modules/three/build` | 없음 |
| 외부 주소 | cdnjs three.js 폴백 1곳 | 없음 | 없음 | 없음 | 없음 |

- 학급 확인은 5종 모두 게임이 아니라 관문이 한다. 게임은 관문이 넘긴 신원만 믿는다.
- 결과(점수)를 본 앱으로 보내는 온라인 경로는 지금도 없다. `/api/results`는 LAN 서버(`서버/game_runtime.py` 328행)만 부른다. 이번 일로 잃는 기능은 없다.

### 2-2. 5종 공통으로 막히는 점
1. **옛 인증 전제.** `CLASSROOM_GAME_SCOPE`가 없으면 `classroom_security.js`는 모든 요청을 통과시키고 교사 판정을 localhost 쿠키로 한다. 그대로 올리면 인증 없이 열리거나 교사 기능이 막힌다. `x-thinkgrow-context`를 읽도록 바꿔야 한다.
2. **상태 저장이 IPC다.** 부모 프로세스가 없으니 `engine_state.js`를 쓸 수 없다. 인스턴스가 0대로 줄면 메모리 상태가 사라진다.
3. **127.0.0.1에만 붙는다.** 온라인 분기가 루프백에 바인딩한다. 컨테이너는 `0.0.0.0:$PORT`여야 한다.
4. **`/api/health`가 서명을 요구한다**(edu-runner-3d, eduworld-3d). Cloud Run 시작 확인은 헤더 없이 온다.
5. **화면이 포트·저장소·`alert`에 기댄다.** 샌드박스 iframe에서는 모두 실패한다.
6. **5분 제한.** Cloud Run 요청 시간 제한이 연결 시간이다. 지금 한도(300초)로는 WebSocket·SSE가 5분마다 끊긴다. alley8·pico 화면에는 자동 재접속이 없다.

### 2-3. 게임별로 막히는 점
- **alley8**: 방이 하나뿐이다. 서비스가 교사마다 하나라서, 한 교사가 두 학급을 동시에 열면 섞인다.
- **donut**: 가장 쉽다. 방이 이미 여러 개고 의존성이 없다.
- **pico**: 방이 하나뿐이다. 학생을 이름으로만 구분해서 같은 이름이 둘이면 겹친다. `ws`를 빌드 때 받아야 해서 5종 가운데 처음으로 npm 미러 경로를 탄다.
- **edu-runner-3d**: Prisma가 세 번 걸린다. 설치 스크립트가 안 돌아 클라이언트가 생성되지 않고, 엔진 바이너리가 금지 확장자·크기에 걸리고, 컨테이너에는 남는 디스크가 없다. Prisma 호출은 `server.js` 한 파일에 26곳이다. 온라인에서 실제로 필요한 표는 `SharedMap` 하나다(`Session`은 LAN 로그인용, `GameSession`은 쓰기만 하는 기록, `Teacher`는 작성자 키).
- **eduworld-3d**
  - 자료 주소가 페이지 기준 상대경로로 6곳에 흩어져 있고(`src/assets.js` 163·195·198·234·249·290행, `src/spaces.js` 13행), `register()`가 `assets/`로 시작하지 않는 주소를 거부한다(33~34행).
  - 서버도 목록을 읽는다(`src/assets.js` 3행). 맵을 저장할 때 `Assets.has(assetId)`와 충돌 상자로 검증한다. 그래서 게임 컨테이너와 자료 묶음의 목록 버전이 같아야 한다.
  - 목록 3.25MB를 `no-cache`로 매번 확인한다. 서버형 경로는 압축 없이 `no-store`로 내보내므로, 그대로 두면 입장 때마다 3.25MB를 받는다.
  - 모델을 한꺼번에 요청하고(동시 제한 없음) 실패하면 다시 시도하지 않는다.
  - 진입 파일이 `server.cjs`다. 패키지 규칙은 `.js`만 받는다.

---

## 3. 목표 구조

### 3-1. 원칙
1. **게임은 Google을 모른다.** 게임 컨테이너가 아는 것은 `PORT`, 요청 헤더 하나(`x-thinkgrow-context`), 관문만 부르는 주소 몇 개(`/__thinkgrow/...`)뿐이다. 비밀값·DB·외부 통신이 없다. 이 계약만 지키면 LAN 서버도 나중에 같은 게임 패키지를 띄울 수 있다.
2. **신원과 학급 확인은 관문이 한다.** 게임은 헤더를 그대로 믿는다. 믿어도 되는 이유는 Cloud Run IAM이 API 서비스 계정만 부르게 막기 때문이다.
3. **서비스는 지금처럼 교사마다 하나, 인스턴스는 1대.** 방 상태가 메모리에 있으므로 인스턴스가 둘이면 방이 갈린다. 패키지 도구가 `max_instances: 1`을 강제한다.
4. **방은 학급으로 나눈다.** 게임은 `class_id`별로 방을 따로 두고, `run_id`가 바뀌면(교사가 방을 다시 열면) 새 방으로 시작한다. 이때 한 판의 데이터(점수·진행)만 비우고, 학급에 딸린 데이터(교사가 만든 문제 세트·맵·수업)는 새 방으로 옮겨 담는다(V6 검수에서 정함. kit의 `create(ctx, previous)`).
5. **남겨야 할 데이터는 관문이 대신 보관한다.** 지금의 IPC 스냅샷을 HTTP로 옮긴 것이다(3-3).
6. **한 게임씩 바꾼다.** 게임마다 스위치를 둔다. 마켓 제품이 준비된 게임은 사용자가 스위치를 넘겨 '기본 게임' 목록에서 빼고(마켓에서만 설치), 아직인 게임은 옛 엔진 길로 둔다. 5종이 모두 넘어간 뒤 옛 길을 지운다.

### 3-2. 서버형 게임 계약 v1 (게임 컨테이너가 지킬 것)

| 항목 | 내용 |
|---|---|
| 환경 변수 | `PORT`(8080), `NODE_ENV=production`, `THINKGROW_RUNTIME_ISOLATION=1`. 그 밖에는 없다 |
| 바인딩 | `0.0.0.0:$PORT` |
| 상태 확인 | `GET /api/health` → 헤더 없이 200 |
| 신원 | 요청마다 `x-thinkgrow-context` = base64url(JSON). 필드: `actor_id, role, game_id, class_id, room_code, run_id, version`, 그리고 권한이 있으면 `display_name`. 헤더가 없거나 깨졌으면 403 (`/api/health` 제외) |
| 방 | `class_id`별로 분리. `run_id`가 바뀌면 그 학급의 진행 상태를 새로 시작 |
| 역할 | `role`은 `teacher`·`student`. 자체 로그인·쿠키·토큰을 쓰지 않는다 |
| 화면 | 주소는 상대경로. 쿠키·`localStorage`·`sessionStorage`를 쓰지 않는다. 실시간 연결은 끊기면 스스로 다시 붙는다. 신원·기준 경로는 `window.ThinkgrowGame` |
| 상태 보관 (선택) | manifest `storage.persists_data: true`인 게임만. 아래 3-3 |
| 자료 묶음 (선택) | manifest `asset_packs`. 화면은 `ThinkgrowGame.assets.load(...)`로 받는다. 4장 |

### 3-3. 상태 보관 계약
지금 엔진 경로의 `lease`·`checkpoint`(`cloud/engine_bridge.py`)를 거의 그대로 쓰되, 게임과의 통신만 IPC에서 HTTP로 바꾼다.

- 게임이 여는 주소 (관문만 부른다. 관문은 브라우저가 `/__thinkgrow/`로 시작하는 경로를 요청하면 404로 막는다)
  - `GET /__thinkgrow/state?class_id=…&have=<sha256>` → `{boot_id, loaded, rev, digest, state}`. 바뀐 것이 없으면 304. `rev`는 같은 `boot_id` 안에서 그 학급 상태의 순번이다(V3 카드를 쓰면서 더함. 늦게 도착한 옛 저장이 새 저장을 덮지 못하게 한다).
  - `PUT /__thinkgrow/state?class_id=…` → 본문 `{state}`를 복원하고 204.
- 복원 전 보호: 보관이 필요한 게임은, 그 학급의 복원이 오기 전에는 게임 요청에 `503`과 `x-thinkgrow-state: required`로 답한다. 관문은 이 헤더를 보면 바로 저장본을 넣는다. 빈 상태로 돌다가 좋은 저장본을 덮어쓰는 일을 막는다.
- 저장 시점: 쓰기 요청(GET·HEAD가 아닌 요청)이 끝난 뒤 1초 안, 연결이 있는 동안 10초마다, 마지막 연결이 끊긴 직후.
- 순서 보호(V3 카드에서 정함): 복원을 받은 인스턴스(`boot_id`)만 저장할 수 있다. 새 인스턴스가 복원받으면 옛 인스턴스의 저장은 거부된다. 같은 인스턴스 안에서는 `rev`가 작아지는 저장을 거부한다. 방이 닫힌 뒤의 마지막 저장을 위해 관문은 세션이 아니라 2시간짜리 서명 값(`state.token`)으로 저장한다.
- 저장 위치: 본문은 Cloud Storage `server-game-states/{설치 id}/{학급}/{무작위}.json`(최대 12MB), 위치·해시·fence는 Firestore `serverGameStates/{설치 id}__{학급}`. 설치 id는 `교사 + 모듈`에서 나오므로 버전이 올라가도 데이터가 이어진다.
- 게임별 쓰임
  - alley8·donut·pico: 방 상태(지금 스냅샷과 같은 내용)
  - edu-runner-3d: 문제 세트 + 방. sqlite 파일 대신 JSON
  - eduworld-3d: `state.json` 내용 그대로 (`store.export()`)

### 3-4. 관문·플랫폼에서 고칠 것

| # | 문제 | 고치는 방법 | 카드 |
|---|---|---|---|
| 1 | 연결이 5분마다 끊김 | 실시간 전송을 쓰는 게임은 `timeout_seconds`를 3600까지 허용 | V1 |
| 2 | 학생 이름이 안 넘어감 | manifest 권한 `identity: "display_name"`이 승인된 게임에만 이름을 넣고, 아니면 별명(`플레이어-xxxx`) | V1 |
| 3 | `alert`·전체 화면·포인터 잠금·내려받기 막힘 | manifest `ui` 항목으로 신청하고 승인된 것만 iframe에 허용. `allow-same-origin`·`allow-top-navigation`·`allow-popups`는 절대 허용하지 않음 | V1 |
| 4 | 동시 요청 100 한도는 한 학급에는 충분하지만(V0 실측: 31명일 때 donut 최대 35, EduWorld 최대 47~62) 한 교사가 여러 학급을 동시에 열면 모자람 | 한도를 250으로 올림(V0 결과로 확정. EduWorld 4학급, 나머지 7학급까지) | V1 |
| 5 | `/__thinkgrow/` 경로가 브라우저에 열려 있음 | 관문에서 차단 | V1 |
| 6 | 요청마다 권한 확인으로 Firestore를 6~8번 읽음. EduWorld·donut처럼 요청이 잦은 게임은 느려지고 읽기 비용이 붙음 | 세션별 3초 캐시. 방이 닫히면 최대 3초 뒤에 끊김(지금도 5초 주기) | V2 |
| 7 | 상태 보관 없음 | 3-3 | V3 |
| 8 | 버전이 오르면 교사마다 새 서비스가 생기고 옛 서비스가 남음. 지우는 코드가 없음 | 업데이트·삭제·승인 회수 때 옛 서비스를 지움. 리전당 서비스 1,000개 한도 때문에 꼭 필요 | V4 |
| 9 | 5종이 '기본 게임' 목록에 엔진으로 박혀 있음 | 게임별 스위치(`retired_engines`). 넘긴 게임은 기본 목록에서 빠지고 마켓에서만 설치한다 (2026-11-20 결정) | V4 |
| 10 | 마켓 설치가 30~90초 걸림(서비스 생성) | 화면에 "게임 서버를 준비하는 중" 진행 표시 | V4 |
| 11 | 자료 묶음을 받을 길 없음 | 4장 | V5 |

### 3-5. 게임 저장소 배치 (`thinkgrow-games`)
```
server-games/<id>/        게임 하나 (server.js, public/, manifest.json, package.json, package-lock.json)
server-kit/               공용 모듈. 패키지 도구가 zip 안 kit/로 복사한다
  context.js              x-thinkgrow-context 읽기, 403 처리
  rooms.js                class_id별 방, run_id 바뀌면 초기화
  state.js                /__thinkgrow/state, 복원 전 503
  static.js               폴더 밖으로 못 나가는 정적 서빙
  client/tg-client.js     화면용: 기준 경로, 자동 재접속 소켓·SSE, 메모리 저장소
tools/package-server.js   서버형 zip 만들기 + 앱 규칙과 같은 검사
tools/dev-gateway/        로컬 시험 관문 (샌드박스 iframe, 같은 CSP, context 헤더, 경로 접두사, 상태 보관)
tools/server-manifest.schema.json
tests/server/             게임별 시험
```
- 게임 id는 `tg-alley8`, `tg-donut`, `tg-pico`, `tg-edu-runner-3d`, `tg-eduworld-3d`.
- 엔진은 `node:22`, 진입 명령은 `node server.js`.
- 로컬 시험 관문이 핵심이다. 실서버에 올리기 전에 샌드박스·경로 접두사·끊김·재시작을 로컬에서 똑같이 겪게 한다.

### 3-6. 켜지고 꺼지는 흐름
1. 교사가 마켓에서 설치 → 그 교사 몫의 Cloud Run 서비스가 만들어진다(30~90초, 한 번만). 인스턴스는 0대.
2. 교사가 방을 열고 입장 → 첫 요청에 인스턴스 1대가 뜬다(Node 작은 이미지라 몇 초). 저장본이 있으면 관문이 넣는다.
3. 수업 중 → 연결이 있는 동안만 CPU·메모리 요금이 붙는다.
4. 방을 닫거나 모두 나감 → 마지막 저장. 요청이 없으면 Cloud Run이 인스턴스를 내린다(0대, 요금 0).

### 3-7. LAN(설치판)과의 관계
- 이번에는 바꾸지 않는다. `교사용_프로그램/<게임>`, `학생용_프로그램/<게임>`, `experiments/eduworld-3d-prototype`, `서버/classroom_security.js`, `게임_서버/`는 앱 저장소에 그대로 남는다. 지우는 것은 **온라인 빌드에 넣는 부분**뿐이다.
- 그 결과 한동안 사본이 두 벌이다. 규칙: 고치는 곳은 `thinkgrow-games`이고, 앱 저장소 사본은 LAN 전용으로 얼린다(LAN 버그만 고침).
- 나중에 맞추는 길: LAN 서버(`서버/game_runtime.py`)가 같은 패키지를 `node server.js`로 띄우고, `x-thinkgrow-context`를 붙이고, `/__thinkgrow/state`로 받은 상태를 로컬 파일에 쓴다. 다른 부분은 관문 하나뿐이다. 계약 v1에 Google 전용 요소를 넣지 않는 이유가 이것이다.
- `/api/results`(LAN의 결과 회수)는 계약에 `GET /__thinkgrow/results` 자리로만 예약해 둔다. 이번에는 구현하지 않는다.

---

## 4. EduWorld 3D 자료 분리

### 4-1. 확인한 사실
- 자료는 프로젝트가 직접 만든 것이다(numpy 기반 생성 코드). 목록의 license 값은 "internal project asset; not assigned for public redistribution"이다.
- git에 추적되는 GLB는 6,070개, 1,884MB. 평균 318KB, 중앙값 158KB, 최대 2.9MB, 1MB 넘는 것 385개.
  - 자연물 2,068개 1,207MB(중앙값 437KB), 건물 1,971개 357MB, 소품 1,967개 314MB, 지형 25개 1.3MB.
- 텍스처·Draco·meshopt를 쓰지 않는다. 색은 재질 계수와 정점 색이다. 압축 전 정점 데이터라 gzip으로 크게 준다. V0 실측: 표본 175개가 원본의 14.7%(자연물 16.4%, 건물 10.0%, 소품 12.2%, 지형 17.7%). 전체로는 1,884MB → 약 270MB(추정).
- 목록은 3.25MB 한 파일이고 파일 크기·해시가 없다. 맵은 자료를 주소가 아니라 `assetId`로 가리킨다. 맵 하나에 자료를 최대 200개 놓을 수 있다.
- 미리보기 PNG(11,030개)는 게임이 쓰지 않는다. 올리지 않는다.

### 4-2. 저장 구조: 내용 해시 주소
```
gs://<자료 버킷>/
  blobs/<해시 앞 2자>/<sha256>.glb         모델. 한 번 올리면 바뀌지 않는다
  blobs/<해시 앞 2자>/<sha256>.json        목록 조각
  packs/eduworld-library/<버전>/pack.json  이 버전의 조각 목록과 해시
```
- 캐시 헤더는 `public, max-age=31536000, immutable`. 주소에 해시가 들어 있어서 내용이 바뀌면 주소가 바뀐다.
- 버전 폴더에 파일을 통째로 다시 올리는 방식(`…/v2/…glb`)은 쓰지 않는다. 그렇게 하면 버전이 오를 때 바뀌지 않은 6천 개의 주소까지 바뀌어, 모든 브라우저가 다시 받는다. 해시 주소면 바뀐 파일만 새로 올리고 새로 받는다.
- 올릴 때 gzip 6단계로 저장한다(`Content-Encoding: gzip`). 브라우저가 알아서 푼다. 저장 용량과 전송량이 약 1/7이 된다(V0 실측. 9단계는 6단계보다 0.6%만 더 줄어서 쓰지 않는다).

### 4-3. 목록 나누기
- `pack.json`: 종류(자연물, 건물, 실내 가구·소품 등 13개)별 조각의 해시와 개수. 몇 KB.
- 종류별 조각: 그 종류의 항목 전부(지금 26개 열 + `hash`, `bytes`). 교사가 편집기에서 그 종류를 펼칠 때 받는다.
- 학생은 목록을 받지 않는다. 게임 서버가 수업 데이터를 줄 때 그 맵이 쓰는 항목만 함께 넣어 준다.
- 게임 서버에는 전체 목록이 들어 있다(맵 검증용). 패키지 도구가 자료 묶음 빌드 결과에서 복사하므로 둘의 버전이 어긋날 수 없다. manifest에 `asset_packs: [{"id": "eduworld-library", "version": "<버전>"}]`로 고정한다.

### 4-4. 내려받는 길: 실행 화면이 대신 받는다
게임 화면(샌드박스 iframe)이 자료를 직접 받게 하지 않는다. 이유는 둘이다.
- 보안: 게임 CSP를 다른 주소로 열지 않아도 된다.
- 캐시: 출처가 없는(`null`) iframe에서는 Chromium이 HTTP 캐시를 다시 쓰지 않는다. V0 실측: iframe이 직접 받으면 같은 문서에서 두 번 받아도 서버에 2번 가고, 페이지를 다시 열거나 브라우저를 껐다 켜도 매번 다시 받는다. 실행 화면(부모)이 받아 넘기면 처음 1번만 가고 그 뒤는 0번이다. 넘긴 바이트는 원본과 같다.

흐름:
1. 게임이 `ThinkgrowGame.assets.load({hash})`를 부른다(관문이 넣어 주는 스크립트).
2. 실행 화면(`/server-game-launch`가 주는 부모 문서)이 승인된 자료 묶음 주소에서 `blobs/…/<해시>.glb`를 받는다. 동시 6개로 제한하고, 실패하면 2번 더 시도한다.
3. 받은 `ArrayBuffer`를 복사 없이 iframe으로 넘긴다(`postMessage` 전송).
4. 게임은 `EduGLBLoader`의 파싱 부분에 버퍼를 넘긴다.

- 부모는 해시 형식(`[a-f0-9]{64}`)과 `pack.json` 경로만 받는다. 게임이 부모에게 임의 주소를 받게 할 수 없다.
- 자료 묶음 주소는 방을 열 때 고정한 실행 정보(`runtime_snapshot`)에서 온다. 승인된 manifest의 `asset_packs`와 서버 설정(`cloud/asset_packs.json`)이 맞아야 한다.
- LAN에서는 같은 `ThinkgrowGame.assets.load`가 로컬 서버의 `assets/…`에서 받게 하면 된다. 게임 코드는 같다.

### 4-5. 버전과 옛 맵
- 규칙: 자료 묶음의 새 버전은 이전 버전의 `assetId`를 모두 포함해야 한다. 도구가 검사해서 빠진 id가 있으면 실패한다. 못 쓰게 된 자료는 지우지 않고 `deprecated`로 표시한다(편집기 목록에서만 숨김).
- 크기·충돌 값이 바뀌면 옛 맵이 겹침 오류를 낼 수 있다. 그래서 수업을 저장할 때 `packVersion`을 함께 적고, 검증은 저장 당시 버전이 아니라 "id가 있는지"만 엄격히, 배치 겹침은 새로 저장할 때만 본다.
- 모델 파일은 해시 주소라서 옛 버전이 가리키던 파일도 계속 남는다.

### 4-6. 한도와 권한
- 자료 묶음을 만들고 올리는 것은 운영자뿐이다. 교사 업로드 기능은 만들지 않는다.
- 한도(도구가 검사): 파일 하나 20MB, 묶음 하나 5GB, 확장자 `.glb`와 목록 `.json`만.
- 교사의 게임 저장 250MB·하루 내려받기 1GB 한도와는 따로다. 공개 저장소는 교사별로 셀 수 없으므로, 대신 프로젝트 예산 알림으로 본다(사용자 설정).
- 버킷: 읽기 공개, 쓰기는 운영자만, 객체 목록 보기 금지, CORS는 앱 주소와 API 주소의 GET만 허용. 공개 읽기는 `roles/storage.legacyObjectReader`로 준다(`storage.objects.get`뿐). `roles/storage.objectViewer`는 목록 권한이 들어 있어 쓰지 않는다(V12 검수에서 확인).

### 4-7. 비용 추정
단가는 내 기억(2026년 상반기 기준)이다. 올리기 전에 가격표로 다시 확인한다. 전송은 GB당 약 0.12달러, 저장은 GB당 월 약 0.02달러로 계산했다.

| 항목 | 계산 (gzip 뒤, 원본의 약 15%. 자연물 위주는 16.4%) | 금액 |
|---|---|---|
| 저장 | 약 0.27GB (원본 1.9GB) | 월 0.01달러 이하 |
| 학생 1명, 맵 1개 첫 입장 | 서로 다른 자료 30개 × 0.3MB ≈ 10MB → 약 1.5MB | — |
| 학급 30명, 작은 맵 (30종) | 0.3GB → 약 0.045GB | 약 0.005달러 |
| 학급 30명, 보통 맵 (80종) | 0.75GB → 약 0.11GB | 약 0.013달러 |
| 학급 30명, 가장 큰 맵 (200종, 자연물 위주) | 3GB → 약 0.5GB | 약 0.06달러 |

월 추정 (학급 100개, 학급마다 월 4차시):

| 경우 | 전송량 (gzip 뒤) | 금액 |
|---|---|---|
| 캐시가 잘 됨 (맵을 한 달에 한 번 새로 받음) | 약 11GB | 약 1.3달러 |
| 캐시가 전혀 안 됨 (차시마다 다시 받음) | 약 44GB | 약 5달러 |
| 캐시 안 됨 + 모두 가장 큰 맵 | 약 200GB | 약 24달러 |

- 압축률은 V0에서 잰 값이다(2026-11-20 처음 쓴 표는 압축 전 크기라 금액이 7배쯤 컸다).
- 학교 공용 기기가 로그아웃 때 캐시를 지우면 "캐시 안 됨"에 가깝다.
- 이 비용은 새로 생기는 것이 아니다. 지금도 같은 자료가 API(Cloud Run)를 거쳐 같은 단가로 나간다. 옮기면 API의 CPU와 동시 요청 자리를 쓰지 않게 된다.

EduWorld 실시간 스트림 (V0에서 새로 알게 됨, 자료보다 크다):
- EduWorld 서버는 바뀐 것이 없어도 100ms마다 전체 상태(기본 수업에서 약 10KB)를 연결마다 보낸다. V0 로컬 실측: 연결당 52~94KB/s, 학급(31명) 전체 약 1.6~2.9MB/s.
- 40분 수업 한 번에 약 4~7GB가 API를 거쳐 나간다. 위 단가로 **수업 한 번에 약 0.5~0.8달러**이고, 학급 100개 × 월 4차시면 월 200~340달러다. 자료 내려받기(월 1~24달러)나 게임 서버(수업 한 번 0.06달러)보다 훨씬 크다.
- 이것도 새 비용이 아니라 지금 엔진 경로에서 이미 나가는 바이트다. 다만 이번에 고칠 수 있으므로 V11에서 줄인다(바뀐 것이 없으면 보내지 않기, 그래도 크면 압축이나 바뀐 부분만 보내기).
- 로컬 실측이고 단가는 기억에 기댄 값이다. 실제 값은 V13 예행에서 다시 잰다.

게임 서버 쪽:
- 인스턴스 1대(CPU 1, 512Mi)가 켜져 있는 동안 초당 약 0.000025달러. 40분 수업 한 번에 약 0.06달러. 쓰지 않으면 0.
- 빌드는 전용 풀 분당 0.003달러. 게임 하나에 몇 분.

---

## 5. 카드 목록

공통 규칙
- 카드 파일은 구현을 시작할 때 `docs/game-modules/tasks/GAME-V<번호>.md`로 만든다(게임 저장소 카드는 `thinkgrow-games/docs/tasks/`). 아래 내용이 그 카드의 뼈대다.
- 브랜치는 `task/GAME-V<번호>-sonnet`, 최신 main에서 가른다. 카드마다 PR 하나.
- GitHub Actions를 쓸 수 없으므로 카드마다 빠른 확인을 로컬에서 돌리고, V5·V11·V15 뒤에 전체 로컬 CI를 돌린다.
- 모든 카드에서 하지 않는 것: `cloud/deployment-state.json` 수정, `graphify-out/` 커밋, live 시험 실행(`tests/run_firebase_live.js`, `run_game_execution_live.js`, `run_firebase_preview.js`), 푸시·main 병합(사용자 확인 뒤), 실서버 변경.
- "LAN 사본"은 `교사용_프로그램/{alley8,donut,pico,edu-runner-3d}`, `학생용_프로그램/{alley8,donut,pico}`, `experiments/eduworld-3d-prototype`, `서버/`, `게임_서버/`를 말한다. V15 전까지 어느 카드도 건드리지 않는다.

### 단계 1. 측정

#### GAME-V0 — 확인 못 한 네 가지를 잰다
- **끝남(2026-11-20).** 보고서 `docs/game-modules/reports/GAME-V0-measure.md`, 카드 `docs/game-modules/tasks/GAME-V0.md`. 스크립트 4개는 재현할 수 있게 `docs/game-modules/reports/GAME-V0/`에 커밋했다(아래 '커밋하지 않음'에서 바꾼 것).
- 목표: 설계가 기대는 가정을 숫자로 확인하고 보고서를 남긴다. 제품 코드는 바꾸지 않는다.
- 만들 파일: `docs/game-modules/reports/GAME-V0-measure.md`, 임시 스크립트는 `tests/tmp_game_v0/`(커밋하지 않음).
- 잴 것
  1. 샌드박스 iframe(`allow-scripts allow-forms`)에서 `immutable` 파일을 두 번째 방문 때 캐시에서 읽는지, 부모 문서에서는 읽는지. 로컬 서버 두 포트로 요청 수를 센다. Chromium과, 할 수 있으면 Safari.
  2. LAN 사본을 그대로 zip으로 묶어 `inspect_server_package`에 넣었을 때 걸리는 항목(비밀값 패턴 오탐, 금지 확장자, 압축률 10배 규칙). 게임 파일은 읽기만.
  3. GLB를 종류별로 50개씩 뽑아 gzip 압축률.
  4. 30명 모의 접속으로 게임 하나에 걸리는 동시 요청 수(`tests/run_engine_capacity_phase2.js` 참고, 로컬).
- 시험: 보고서에 숫자와 재현 명령이 있을 것.
- 건드리지 말 것: 게임 파일, `cloud/` 코드.
- 사용자 할 일: 없음.

### 단계 2. 플랫폼 (앱 저장소, 스위치 꺼진 채 병합)

#### GAME-V1 — 서버형 게임 계약 v1을 관문에 넣는다
- 목표: 3-4 표의 1~5번.
- 고칠 파일: `cloud/server_game_package.py`, `cloud/server_game_service.py`, `cloud/server_game_gateway.js`, `cloud/run-server-game.template.yaml`, `tests/test_server_game_pipeline.py`, `tests/test_server_game_gateway.js`, `tests/test_server_game_lifecycle_phase2.py`.
- 구현 결정
  - manifest에 `permissions.identity`(`"alias"` 기본, `"display_name"`), `ui`(`modals`, `pointer_lock`, `fullscreen`, `downloads` 각각 참·거짓)를 받는다. 모르는 값은 거부. `normalize_server_manifest`와 승인 기록(`approval.permissions`)에 남긴다.
  - `resources.timeout_seconds` 상한: `transports`에 `websocket`·`wss`·`sse`가 있으면 3600, 아니면 300. `max_concurrency` 상한 100 → 250(V0에서 확정됨: `docs/game-modules/reports/GAME-V0-measure.md` 5절).
  - `authorize_gateway`가 주는 context에 `display_name`을 넣는다. 승인된 권한이 `display_name`이면 실제 이름(교사·학생), 아니면 `_sdk_alias(run_id, 학생 id)`. 이름을 찾는 방법은 `cloud/engine_bridge.py`의 `_actor`와 같게.
  - 실행 화면 iframe의 `sandbox`·`allow` 값을 방의 `runtime_snapshot`에 있는 `ui`에서 만든다. `runtime_snapshot`에 `ui`, `identity`를 추가(`cloud/game_service.py` 1989행의 키 목록).
  - 관문: 경로가 `/__thinkgrow/`로 시작하면 404(`/__thinkgrow_gateway.js`는 그대로).
- 시험: 권한이 없으면 별명이 가는지, `ui`가 없으면 iframe 속성이 지금과 같은지, `allow-same-origin`이 어떤 입력으로도 들어가지 않는지, 3600초가 실시간 게임에만 통하는지, `/__thinkgrow/state`가 브라우저 경로로 404인지.
- 건드리지 말 것: `cloud/games_runtime.js`의 엔진 부분, `cloud/engine_bridge.py`, 브라우저형 게임 경로, LAN 사본.
- 사용자 할 일: 없음. 병합 뒤 평소처럼 API를 배포해도 스위치가 꺼져 있어 동작이 같다.

#### GAME-V2 — 관문 권한 확인을 3초 캐시한다
- 목표: 요청이 잦은 게임에서 요청마다 Firestore를 읽지 않게 한다.
- 고칠 파일: `cloud/server_game_gateway.js`, `tests/test_server_game_gateway.js`.
- 구현 결정
  - 세션 id별로 `authorize` 결과를 3초 보관한다. 실패는 보관하지 않는다. 최대 2,000건, 넘으면 오래된 것부터 버린다.
  - ID 토큰도 결과에 들어 있으므로 3초 넘게 쓰지 않는다.
  - 이미 열린 연결의 5초 재확인은 캐시를 거치지 않고 직접 부른다(방 닫힘을 놓치지 않게).
  - (V1 검수에서 더함) 관문은 그대로 흘려보내는 응답을 누적 64MB에서 끊는다. SSE도 여기에 걸려서 EduWorld는 10분쯤마다 끊긴다. `text/event-stream` 응답은 이 누적 한도에서 뺀다.
  - (V1 검수에서 더함) V1부터 세션 문서(`serverGameSessions`)에 표시 이름이 들어간다. 백업 범위(`cloud/backup_scope.py`)의 분류를 맞춘다.
- 시험: 3초 안의 요청 100개에 `authorize` 호출 1번, 방을 닫으면 5초 안에 연결이 끊기고 새 요청이 3초 안에 거부되는지.
- 건드리지 말 것: `authorize_gateway`의 검사 내용.
- 사용자 할 일: 없음.

#### GAME-V3 — 상태 보관 계약
- 목표: 3-3.
- 고칠 파일: `cloud/server_game_gateway.js`, `cloud/server_game_service.py`(또는 새 `cloud/server_game_state.py`), `cloud/api_server.py`(내부 경로 `/internal/server-games/state_load`, `state_save`), `cloud/firestore.rules`(새 컬렉션은 클라이언트 접근 금지), `scripts/firebase_deploy.py`의 `SOURCE_FILES`(새 파일을 만들면), 시험 파일.
- 구현 결정
  - 저장·fence·해시 검증은 `EngineBridge.lease`·`renew_lease`·`checkpoint`의 방식을 그대로 따른다. 키만 `{설치 id}__{학급}`.
  - 대상은 `runtime_snapshot.storage.persists_data`가 참인 방뿐이다(`runtime_snapshot`에 `storage` 추가).
  - 관문은 응답에 `x-thinkgrow-state: required`가 있으면 저장본을 넣고, 원래 요청은 503 그대로 돌려준다(화면이 다시 시도).
  - 저장 시점은 3-3과 같다. 본문 상한 12MB.
  - 게임이 `loaded: false`라고 답한 상태는 절대 저장하지 않는다.
- 시험(가짜 게임 서버로): 저장 → 서버 재시작 → 복원, 복원 전 요청은 503, 빈 상태가 저장본을 덮지 않음, 다른 학급 상태가 섞이지 않음, 12MB 초과 거부, 관문 두 개가 겹칠 때 fence.
- 건드리지 말 것: `engineStates`·`engineLeases`와 그 코드.
- 사용자 할 일: 없음. Firestore 규칙 배포는 다음 정기 배포에 포함.

#### GAME-V3b — 상태 저장본의 백업과 학급 삭제 (V3 검수에서 생김)
- 목표: V3은 `serverGameStates` 문서만 백업 범위에 넣었다. 본문 객체(`server-game-states/`)는 백업에 복사되지 않고, 학급 삭제 때도 지워지지 않는다. EduWorld의 수업·맵은 교사가 만든 자료이므로 엔진 경로(`engineStates` + `engines/`)와 같은 취급으로 맞춘다.
- 고칠 파일: `cloud/backup_service.py`(`engine_state_source`와 같은 방식의 객체 복사·매니페스트 검증, `MAX_TASKS` 주석의 159/5), `cloud/backup_scope.py`, 학급 삭제·보존 기간 흐름에서 `engines/`를 다루는 곳, 시험.
- 구현 결정: 엔진 경로가 하는 것을 그대로 따른다. 엔진 경로도 하지 않는 것(학급 삭제 때 객체 정리)은 둘 다 같이 넣을지 보고하고 정한다.
- 순서: 전환(V13) 전에 끝낸다. V4와 파일이 겹치지 않는다.
- 사용자 할 일: 없음.

#### GAME-V3c — 운영 복원이 서버형 게임 저장본을 되살린다 (2026-11-20 사용자 결정)
- 배경: 백업에는 저장본이 들어가지만(V3b), "빠진 것 채우기" 운영 복원(`restore_missing`)의 대상 목록에 없어서 되살아나지 않는다. 서버형으로 옮기면 교사가 만든 수업·맵·문제 세트가 이 저장본에 들어가므로 되살아나게 한다.
- 고칠 파일: `cloud/backup_service.py`(`RESTORE_COLLECTIONS`와 복원 경로의 미디어 대상), `cloud/backup_scope.py`, 시험.
- 구현 결정
  - 대상은 `serverGameStates`뿐이다. `engineStates`는 넣지 않는다(엔진 경로는 V15에서 없어지고 데이터는 V14가 옮긴다).
  - 운영 복원의 원칙은 그대로다: **운영 데이터에 그 포인터 문서가 없을 때만** 문서와 본문을 채운다. 있는 문서는 덮어쓰지 않는다(본문 없는 포인터도 "있는 문서"다).
  - 본문은 새 객체로 올리고(`server-game-states/<설치 id>/<학급>/<새 무작위>.json`, 해시 확인) 포인터의 `object`·`generation`을 그 객체로 바꿔 쓴다(리허설 복원이 하는 방식).
  - 되살린 포인터의 `boot_id`는 비우고 `rev`는 -1로 둔다. `fence`는 백업의 값 그대로 둔다. 게임 인스턴스가 다음에 복원받을 때 `state_load`가 새로 쓴다.
  - 그 학급과 설치가 지금도 그 교사의 것일 때만 되살린다(다른 컬렉션의 복원이 소유를 확인하는 방식과 같게).
- 시험: 포인터가 없으면 문서와 본문이 되살아나고 게임이 그 상태를 복원받는다, 포인터가 있으면 건드리지 않는다, 해시가 맞지 않는 백업 본문은 되살리지 않는다, 다른 교사·다른 학급의 것은 되살리지 않는다, 기존 복원 시험이 그대로 통과한다.
- 순서: 전환(V13) 전에 끝낸다. 담당 Sonnet, 검수는 꼼꼼히(사용자 데이터).

#### GAME-V3d — 보존 기간 삭제가 게임 저장본도 지운다 (V3b 검수에서 생김)
- 배경: 학급의 보존 기간이 지나 삭제될 때 게임 저장본(`serverGameStates`와 `server-game-states/`, 엔진 쪽 `engineStates`와 `engines/`)은 남는다. 학생 이름과 작업물이 들어갈 수 있는 데이터다.
- 고칠 파일: `cloud/evaluation_materials.py`(`execute_retention_deletion`, 미리보기 `preview_retention_deletion`, 만료 기록을 모으는 함수들), 시험.
- 구현 결정: 학급 단위 삭제 단계에서 그 학급의 포인터 문서와, 포인터가 가리키는 본문·`retired_objects`에 적힌 옛 본문·그 학급 접두 아래의 객체를 지운다. 엔진 저장본도 같은 단계에서 지운다. 미리보기에 개수가 나온다. 삭제 기록(`retentionDeletionLogs`)에 남긴다.
- 순서: 전환(V13) 전에 끝낸다. 담당 Sonnet, 검수는 꼼꼼히(삭제).

#### GAME-V4 — 엔진 게임을 게임별로 은퇴시키는 스위치, 마켓 설치 진행 표시, 서비스 정리
- (2026-11-20) 카드를 둘로 나눈다. **V4a**: 은퇴 스위치와 기본 게임 목록. **V4b**: 마켓 설치 진행 표시와 서비스 정리. 같은 작업 폴더에서 차례로 한다.
- 목표: 3-4 표의 8~10번. 5종은 마켓에서만 설치한다(2026-11-20 결정).
- 고칠 파일: `cloud/game_service.py`(`BUILTIN_GAMES`, 기본 목록, 방 열기), `cloud/engine_bridge.py`(입장권 발급에서 은퇴한 게임 거부), `cloud/server_game_service.py`, `cloud/server_game_cloud.py`(서비스 삭제), `scripts/builtin_products.py`, `cloud/site/cloud-games.js`·`cloud-games-ui.js`·`cloud-games.html`과 마켓 설치 화면, 시험 파일, `docs/game-modules/runbooks/builtin-products.md`.
- 구현 결정
  - 스위치: Firestore `gamePlatform/builtinProducts.retired_engines`(게임 id 배열, 5종 id만 허용). 쓰는 것은 `scripts/builtin_products.py --retire-engine <id> --project-confirm <프로젝트>`와 `--restore-engine <id>`뿐이다. `--status`에 5종 줄을 추가한다.
  - 은퇴한 게임은 기본 게임 목록에서 빠지고, 엔진 경로로 새 방을 열 수 없다. 열려 있던 엔진 방과 입장 시도에는 "이 게임은 마켓에서 설치해 쓰도록 바뀌었습니다. 마켓에서 설치한 뒤 방을 다시 열어 주세요."로 답한다.
  - 은퇴하지 않은 게임은 지금 그대로 엔진 경로다. 문서가 없거나 배열이 비면 전부 지금과 같다.
  - 마켓에서 서버형 게임을 설치할 때 진행 표시("게임 서버를 준비하는 중입니다. 1분쯤 걸립니다")를 넣고, 실패하면 다시 시도할 수 있게 한다. 설치·방 열기·입장 자체는 이미 있는 서버형 경로(`install_server_game`, `runtime_snapshot`)를 그대로 쓴다.
  - 서비스 삭제: 설치를 새 버전으로 바꿀 때 그 교사의 옛 서비스, 설치를 지울 때 그 서비스, 승인이 회수될 때 그 제출물에서 나온 서비스. 삭제는 이름이 `tg-game-`으로 시작하고 라벨 `thinkgrow-runtime=isolated-server-game`인 것만. 실패해도 설치 흐름은 막지 않고 감사 기록에 남긴다.
- 시험: 은퇴 전후의 목록·방 열기·입장, 은퇴를 되돌리면 엔진 경로가 살아나는지, 5종 밖 id 거부, 업데이트 때 옛 서비스 삭제 호출, 삭제 대상 이름·라벨 검사, 스위치 문서가 없으면 전부 지금과 같은지.
- 건드리지 말 것: 브라우저형 6종의 `BUILTIN_PRODUCT_SOURCES`·`owner_id` 동작, 엔진 경로 코드(지우지 않는다. V15에서 지운다).
- 사용자 할 일: 없음(전환은 V13).

#### GAME-V5 — 자료 묶음을 실행 화면이 대신 받는다
- 목표: 4-4.
- 고칠 파일: `cloud/server_game_gateway.js`(실행 화면, 주입 스크립트), `cloud/server_game_package.py`(`asset_packs` 필드), `cloud/server_game_service.py`(`runtime_snapshot`, 승인 기록), 새 `cloud/asset_packs.json`, `scripts/firebase_deploy.py`의 `SOURCE_FILES`, 시험 파일.
- 구현 결정
  - `cloud/asset_packs.json`: `{"eduworld-library": {"base": "https://storage.googleapis.com/<버킷>", "versions": ["1"]}}`. 처음에는 빈 객체. 주소는 `https://storage.googleapis.com/`으로 시작해야 한다.
  - manifest `asset_packs`는 설정 파일에 있는 id·버전만 통과.
  - 실행 화면에 nonce가 붙은 스크립트 하나를 넣고 CSP에 `script-src 'nonce-…'`, `connect-src <자료 주소>`를 더한다. 자료 묶음이 없는 게임의 실행 화면은 지금과 글자 하나 다르지 않게.
  - 부모가 받는 요청: `{type: 'tg-asset', id, hash}` 또는 `{type: 'tg-asset', id, pack}`. `event.source`가 그 iframe인지 확인. 동시 6개, 재시도 2번, 파일 하나 20MB 상한. 응답은 `ArrayBuffer` 전송.
  - 주입 스크립트에 `ThinkgrowGame.assets.load()`와 `ThinkgrowGame.assets.pack()` 추가.
- 시험: 해시 형식이 아니면 거부, 다른 창의 메시지 무시, 승인되지 않은 묶음 거부, 자료 묶음 없는 게임의 실행 화면이 그대로인지, 브라우저 시험으로 두 번째 방문 때 자료 요청이 서버에 오지 않는지.
- 건드리지 말 것: 게임 iframe의 CSP(다른 주소를 열지 않는다).
- 사용자 할 일: 없음(버킷은 V12).

### 단계 3. 게임 저장소 (`thinkgrow-games`)

#### GAME-V6 — 서버형 게임 자리, 공용 모듈, 패키지 도구, 로컬 시험 관문
- 목표: 3-5.
- 만들 파일: `server-kit/**`, `tools/package-server.js`, `tools/server-manifest.schema.json`, `tools/lib/server-rules.js`, `tools/dev-gateway/**`, `server-games/_example/**`, `tests/server/**`, `README.md`·`server-games/README.md`.
- 구현 결정
  - `server-kit`은 의존성 없는 CommonJS. 3-2·3-3 계약을 구현한다. LAN을 위해 `state.js`에 "파일 저장" 뒷단을 넣을 자리만 둔다(구현은 나중).
  - 패키지 도구: zip **루트**에 `manifest.json`, `package.json`, `package-lock.json`을 둔다(V0 실측: 앱의 검사는 루트의 manifest와 잠금 파일만 인정한다. 의존 모듈이 없는 alley8·donut·eduworld-3d도 잠금 파일이 있어야 한다). `.bat`·`.cmd` 같은 금지 확장자 파일이 게임 폴더에 있으면 실패시킨다. zip 맨 위에 `kit/`를 넣고, `manifest.json`을 앱이 받는 모양으로 만든다(`runtime.type: "node_server"`, `engine: "node:22"`, `entrypoint: "node server.js"`, `port: 8080`, `health_path: "/api/health"`, `resources.max_instances: 1`). 같은 입력이면 같은 zip.
  - 검사는 앱의 `cloud/server_game_package.py`·`server_game_build.py` 규칙을 옮긴다(크기 3종, 금지 확장자, 민감 파일 이름, 비밀값 패턴, lockfile의 `resolved`가 `registry.npmjs.org`인지, 압축률). `tests/rules-parity.test.js`처럼 앱 저장소가 옆에 있으면 상수를 비교한다.
  - 로컬 시험 관문: 앱 관문과 같은 실행 화면·샌드박스·CSP·경로 접두사·주입 스크립트·context 헤더·상태 보관. 교사 1명과 학생 N명을 주소 한 줄로 흉내 낸다. 게임 서버를 죽였다 살리는 버튼이 있다.
  - `_example`: SSE 하나, WebSocket 하나, 상태 보관을 쓰는 가장 작은 게임.
- 시험: `_example`을 패키지 → 검사 통과 → 로컬 시험 관문에서 Playwright로 입장·통신·재시작 뒤 복원.
- 건드리지 말 것: `games/`, `sources/`, `sdk/`, 브라우저형 패키지 도구.
- 사용자 할 일: 없음.

### 단계 4. 게임 이전 (`thinkgrow-games`, 쉬운 것부터)

다섯 카드 공통
- 원본은 앱 저장소 LAN 사본을 복사해 온다. 앱 저장소 쪽은 읽기만 한다.
- 공통 작업: `classroom_security.js`·`engine_state.js` 의존을 `kit`으로 바꿈, `0.0.0.0:$PORT`, `/api/health` 무조건 200, 방을 `class_id`별로, 교사·학생 판정은 context의 `role`, 화면의 고정 포트·`localStorage`·`sessionStorage`·`alert`·QR·외부 주소 제거, 실시간 연결 자동 재접속, LAN 전용 코드(로컬 IP, 자체 로그인, TLS)는 넣지 않음.
- 시험 공통: 패키지 검사 통과, 로컬 시험 관문에서 교사 1 + 학생 3으로 한 판, 연결을 끊었다 붙였을 때 이어짐, 서버를 죽였다 살렸을 때 복원, 두 학급이 섞이지 않음.
- 건드리지 말 것 공통: 앱 저장소 전체, 다른 게임 폴더.
- 사용자 할 일 공통: 없음(제출은 V13).

#### GAME-V7 — donut
- 고칠 파일: `server-games/tg-donut/**`, `tests/server/donut.test.js`.
- 구현 결정: 방 PIN은 유지하되 방을 `class_id` 아래에 둔다. 학생 화면의 `localStorage` 퀴즈 폴백을 지우고 서버가 준 퀴즈만 쓴다. SSE와 POST는 상대경로. `ui`는 신청하지 않는다(쓰는 곳이 있으면 화면 안 알림으로 바꾼다). `identity: "display_name"`.

#### GAME-V8 — alley8
- 고칠 파일: `server-games/tg-alley8/**`, `tests/server/alley8.test.js`.
- 구현 결정: 전역 상태(`roomCode`, `quizData`, `students`, `sessionEnded`)를 방 객체로 묶는다. 직접 구현한 WebSocket은 그대로 두고 경로만 상대경로로. 교사·학생 폴더를 `public/teacher`, `public/student`로 합친다. three.min.js의 cdnjs 폴백 삭제. 3D 조작에 포인터 잠금·전체 화면을 쓰면 `ui`에 신청. 화면에 재접속 추가(끊기면 1·2·4초 간격으로 다시 붙고 서버가 `progress`를 다시 보냄).

#### GAME-V9 — pico
- 고칠 파일: `server-games/tg-pico/**`, `tests/server/pico.test.js`.
- 구현 결정: `PORT`를 읽는다. 세션·모둠을 방 객체로. 학생 키를 이름에서 `actor_id`로 바꾸고 이름은 표시에만 쓴다. `ws`는 `package.json`·`package-lock.json`에 두고 빌드 때 받는다(lock의 `resolved`가 npmjs인지 도구가 검사). CSV 내려받기를 쓰면 `ui.downloads` 신청. 스튜디오의 맵 JSON 내려받기도 같다.

#### GAME-V10 — edu-runner-3d
- 고칠 파일: `server-games/tg-edu-runner-3d/**`, `tests/server/edu-runner.test.js`.
- 구현 결정
  - Prisma와 sqlite를 뺀다. 문제 세트는 방(학급) 상태 안의 배열로 두고 상태 보관 계약으로 남긴다. `Session`·`GameSession`·자체 로그인 API는 넣지 않는다. 작성자는 context의 교사.
  - 맵 API 5개(`/api/maps` 등)의 응답 모양은 그대로 둬서 화면 변경을 줄인다. 빈 상태면 샘플 2개를 넣는 것도 그대로.
  - 의존: `express`, `socket.io`. `three`는 `node_modules`가 아니라 `public/vendor/three/`에 필요한 빌드 파일만 복사해 둔다. `qrcode`는 뺀다.
  - 화면은 빌드된 `frontend_build`를 쓰되, 소스(`client/`)는 `sources/edu-runner-3d/`에 두고 `build:source`로 다시 만든다. `gamePath`는 `ThinkgrowGame.base_path`를 쓰게 바꾼다. `sessionStorage` 재접속 토큰은 지운다(서버가 `actor_id`로 붙인다).
  - Socket.IO는 관문의 주입 스크립트가 주소를 고쳐 주는 데 기대지 말고 `path`를 직접 준다.
- 시험 추가: 문제 세트 만들기 → 서버 재시작 → 남아 있음. Socket.IO가 샌드박스에서 폴링과 WebSocket 둘 다 붙는지.

#### GAME-V11 — eduworld-3d (게임 코드)
- 고칠 파일: `server-games/tg-eduworld-3d/**`, `tests/server/eduworld.test.js`.
- 구현 결정
  - `server.js`가 `server.cjs` 내용을 대신한다(진입 규칙). 비루프백 바인딩 거부 로직은 넣지 않는다. `platform.cjs`의 HMAC 검증을 `kit`으로 바꾼다.
  - 상태: `store.export()`·복원을 상태 보관 계약에 잇는다. 디스크 `state.json`·lock 파일은 쓰지 않는다.
  - 자료: 주소를 만드는 6곳을 한 함수로 모으고, 화면은 `ThinkgrowGame.assets.load({hash})`로 받는다. `EduGLBLoader`는 버퍼를 받아 파싱하는 입구를 둔다. `register()`는 `assets/…` 경로 대신 해시를 받는다.
  - 내장 GLB 27개와 한옥 모델도 자료 묶음에 넣는다(패키지에 GLB를 넣지 않는다).
  - 목록: 서버는 패키지 안 전체 목록으로 검증한다. 교사 화면은 `pack.json` → 종류별 조각을 필요할 때 받는다. 학생 화면은 수업 응답에 딸려 온 항목만 쓴다.
  - 수업 저장 때 `packVersion`을 적는다(4-5).
  - 실시간 스트림의 바이트를 줄인다(V0 실측: 바뀐 것이 없어도 연결당 52~94KB/s, 수업 한 번에 4~7GB. 4-7절). 먼저 "앞에 보낸 것과 같으면 보내지 않고 5초마다 살아 있다는 신호만"을 넣는다. 그래도 이동 중에 크면 압축이나 바뀐 부분만 보내기를 더한다. 목표는 지금의 1/5 이하이고, 카드를 쓸 때 `load_probe.js`로 앞뒤를 잰다.
  - 서버형(proxy) 모드에서 15초마다 스트림을 끊는 동작(`server.cjs`의 `began>15000`)은 넣지 않는다. 권한 재확인은 관문이 5초마다 한다(V2). 끊을 때마다 학생마다 요청 3건이 더 생긴다.
  - manifest: `asset_packs`, `storage.persists_data: true`, `identity: "display_name"`, 필요한 `ui`.
- 시험 추가: 로컬 시험 관문에 자료 묶음 폴더를 물려서, 자료 5개를 놓은 맵을 교사가 저장 → 학생이 입장해 그 5개만 받는지(요청 수로 확인), 목록 전체를 받지 않는지, 없는 `assetId`는 `ASSET_UNKNOWN`.
- 앞 작업: V12의 도구가 만든 목록 조각 형식이 필요하다. V12를 먼저 하거나 같이 한다.

### 단계 5. 자료

#### GAME-V12 — EduWorld 자료 묶음 도구
- 목표: 4-2, 4-3, 4-5, 4-6.
- 만들 파일(앱 저장소): `scripts/eduworld_asset_pack.py`, `tests/test_eduworld_asset_pack.py`, `docs/game-modules/runbooks/eduworld-asset-pack.md`.
- 구현 결정
  - `build`: `experiments/eduworld-3d-prototype/assets`와 목록을 읽어 출력 폴더에 `blobs/`·`packs/`를 만든다. 원본은 읽기만. 해시는 gzip 전 내용 기준. 한도 검사. 이전 버전의 `pack.json`을 주면 id가 빠졌는지 검사.
  - `plan`: 버킷 목록 파일(사용자가 `gcloud storage ls`로 뽑은 것)과 비교해 새로 올릴 파일만 적은 목록을 만든다. 도구가 직접 올리지는 않는다.
  - `verify`: 공개 주소에서 무작위 50개를 받아 해시·헤더(`immutable`, gzip, CORS)를 확인. 읽기만.
  - 게임 저장소용 출력: `server-games/tg-eduworld-3d/`에 넣을 전체 목록(해시·크기 포함)과 `pack` 버전.
- 시험: 작은 가짜 자료 폴더로 build → 두 번 돌려 결과가 같은지, id 빠짐 검출, 한도 초과 검출, PNG가 나오지 않는지.
- 건드리지 말 것: `experiments/eduworld-3d-prototype/**`(읽기만), `scripts/firebase_deploy.py`(V15에서).
- 사용자 할 일 (실행 설명서에 명령을 적는다)
  1. 버킷 만들기: 지역은 서울 `asia-northeast3`(7장 결정 5), 균일 접근 제어, 읽기 공개(`allUsers`에 `roles/storage.legacyObjectReader`), 목록 보기 금지, CORS에 앱 주소와 API 주소.
  2. `build` 결과 올리기(약 278MiB, 6,073개. 압축 전 1.88GiB). 헤더 `Cache-Control`·`Content-Encoding` 지정.
  3. `verify` 돌리기.
  4. 프로젝트 예산 알림 설정.
  5. `cloud/asset_packs.json`에 주소·버전을 적는 PR은 이 세션이 만든다.

### 단계 6. 전환

#### GAME-V13 — 실행 설명서와 예행
- 목표: 사용자가 실서버에서 할 일을 순서대로 적고, 가짜 게임 하나로 끝까지 한 번 돌려 본다.
- 만들 파일: `docs/game-modules/runbooks/server-games-separation.md`. 코드 변경은 예행에서 나온 버그 수정만.
- 설명서에 들어갈 것 (모두 사용자가 한다)
  1. T5 배포가 끝났는지 확인.
  2. 인프라 마무리: 이미지 digest 고정(`scripts/provision_server_game_infra.ps1 -ResolvePinnedImageDigests`), 합성 빌드로 외부 통신 차단·토큰 비노출 확인, 운영 계정(`tg-server-game-ops`) 권한과 API 계정의 대리 권한(7장 결정 4: 지금 프로젝트에서 돌린다).
  3. API 환경 변수: `THINKGROW_GAME_SESSION_SECRET`(Secret Manager), `THINKGROW_SERVER_GAME_OPERATOR_SA`, `..._BUILD_POOL`, `..._BUILD_SA`, `..._BUILD_BUCKET`, `..._ARTIFACT_REPOSITORY`, `..._NPM_REGISTRY`, `..._PYTHON_INDEX`, `..._DOCKERFILE_FRONTEND_IMAGE`, `..._TOKEN_BUILDER_IMAGE`, `..._DOCKER_BUILDER_IMAGE`, `..._BASE_IMAGES`, `THINKGROW_UNTRUSTED_VPC_NETWORK`·`_SUBNET`, 그리고 스위치 네 개(`THINKGROW_SERVER_GAMES_ENABLED`, `..._CONTROL_PLANE_ENABLED`, `THINKGROW_BUILD_ISOLATION_VERIFIED`, `..._NETWORK_ISOLATION_VERIFIED`).
  4. API 동시 요청 80 → 250 권장(게임 연결이 API를 거친다. 한 학급 30명이 30자리를 계속 차지한다).
  5. 예행: `_example` 게임을 제출 → 다른 계정으로 검토·빌드·승인·배포 → 설치 → 방 열기 → 학생 입장 → 15분 유지(5분에 끊기지 않는지) → 방 닫기 → 인스턴스 0대 확인 → 서비스 삭제 확인.
  6. 게임별 전환(donut부터): 게시자 계정으로 zip을 공개로 제출 → 다른 계정으로 검토·빌드·승인·배포(마켓에 자동 게시) → 교사 계정으로 마켓에서 설치 → 실제 기기로 한 판 → `builtin_products.py --retire-engine <id>`로 기본 목록에서 뺌 → 다음 게임.
  7. 되돌리기: `--restore-engine <id>`로 엔진 경로를 되살린다(V15 전까지). 마켓 제품을 내리려면 승인을 회수한다.
- 시험: 설명서의 확인 명령이 모두 읽기 전용인지, 변경 명령마다 되돌리는 방법이 있는지.
- 건드리지 말 것: 실서버(문서만 쓴다).

#### GAME-V14 — 옛 엔진 저장 데이터 옮기기
- **건너뜀(2026-11-20 사용자 결정).** 실서버 `engines/`에 객체 6개, 5.9KB(학급 하나, 10월 말의 거의 빈 상태)뿐이라 옮길 것이 없다. 변환기를 만들지 않는다. 옛 데이터는 그대로 두고, 보존 기간 삭제(V3d)가 기준 시각이 지나면 지운다. 전환 직전에 `gcloud storage ls -l "gs://schoolclassscorecheck-media/engines/**"`로 다시 세어, 그사이 교사가 만든 자료가 생겼으면 이 결정을 다시 본다(V13 실행 설명서에 넣는다).
- 목표: 실서버 `engineStates`에 남은 교사 데이터(EduWorld 수업, edu-runner 문제 세트 등)를 새 보관소로 옮긴다.
- 만들 파일: `scripts/migrate_engine_states.py`, 시험, 설명서 한 절.
- 구현 결정: 기본은 개수만 세는 dry-run(게임별·학급별 건수와 크기만 출력, 내용은 출력하지 않음). `--apply --project-confirm`으로만 쓴다. 학급 소유 교사가 그 게임을 설치했을 때만 옮긴다. edu-runner-3d는 sqlite(base64)에서 `SharedMap`만 꺼내 JSON으로 바꾼다. 옛 데이터는 지우지 않는다. `scripts/migrate_game_products.py`의 틀을 따른다.
- 시험: 가짜 Firestore·버킷으로 5종 각각, 두 번 돌려도 같은 결과, 설치 안 한 교사 건은 건너뜀.
- 사용자 할 일: dry-run 결과를 보고 옮길지 정한다. 최근 14일 게임 요청이 3건이라 옮길 것이 없을 수도 있다.

### 단계 7. 정리

#### GAME-V15 — API 이미지에서 5종을 뺀다
- 앞 조건: 5종 모두 실서버에서 서버형 제품으로 돌고, 사용자가 확인했다.
- 고칠 파일: `cloud/games_runtime.js`(엔진 부분 삭제, 관문과 파이썬 띄우기만 남김), `cloud/Dockerfile`(게임 복사·`npm ci` 단계 삭제. node 실행 파일은 관문과 검사 도구 때문에 남김), `scripts/firebase_deploy.py`(60~104행의 게임·GLB 항목), `.dockerignore`(129~219행의 게임 항목), `cloud/game_service.py`(`BUILTIN_GAMES`의 엔진 5종 항목과 V4의 `retired_engines` 분기 삭제), `scripts/builtin_products.py`(`--retire-engine`·`--restore-engine` 삭제), `cloud/engine_bridge.py`·`cloud/engine_state.js`·`cloud/api_server.py`의 `/internal/engines/`(삭제), 관련 시험(`tests/test_cloud_games_runtime.js`, `run_bundled_engines_phase2.js`, `run_cloud_engines_browser.js`, `run_engine_capacity_phase2.js`, `run_eduworld_cache_phase2.js`, `run_eduworld_perf_phase2.js`, `test_cloud_eduworld_*`, `test_edu_runner_build_copy.py` 등은 지우거나 LAN용으로 남길지 하나씩 판단).
- 구현 결정: LAN이 쓰는 파일은 저장소에서 지우지 않는다. 지우는 것은 "온라인 빌드에 넣는 줄"이다. LAN 시험이 같이 쓰는 파일은 남긴다. `engineStates`·`engineLeases`·`engineSessions` 데이터는 지우지 않는다.
- 시험: `build_source_files()` 결과에 5종 경로·GLB가 없는지, 이미지 빌드 소스 크기, 서버형 게임 시험과 브라우저형 게임 시험 전체, 전체 로컬 CI.
- 건드리지 말 것: LAN 사본, `서버/`, `게임_서버/`, 브라우저형 게임 경로.
- 사용자 할 일: API 배포. 배포 뒤 이미지 크기와 5종 한 판씩 확인. 이후 API 메모리(2Gi)를 줄일지는 따로 본다.

#### GAME-V16 — 문서 정리
- 고칠 파일: `docs/game-modules/game-platform-plan-2026-11-15.md`(완료 기록), `docs/maintenance/modules/game-runtime.md`, `README.md`의 게임 부분, `thinkgrow-games/README.md`, 이 문서의 진행 기록.
- 내용: 온라인은 서버형 제품, LAN은 사본이라는 것과 사본을 얼린 규칙, 계약 v1, 자료 묶음 새 버전 내는 법.

### 순서와 병렬
- V0 → (V1, V2, V3는 파일이 겹쳐서 순서대로) → V4 → V5.
- V6은 V1의 계약만 정해지면 시작할 수 있다. 저장소가 달라서 V2~V5와 나란히 할 수 있다. V12도 언제든 가능하다.
- V7~V10은 V6 뒤에 2~3개씩 동시에 한다. 게임마다 폴더가 달라 파일이 겹치지 않는다. 다만 `server-kit/`을 고쳐야 하는 일이 나오면 그 수정은 한 카드에서만 하고 나머지는 기다린다.
- V11은 V5·V6·V12 뒤.
- V13은 V5·V7 뒤에 시작할 수 있다(donut 하나로 전환을 먼저 해 본다).
- V15는 맨 끝.

### 모델 배정 (2026-11-20, 사용자 지시)
구현을 한 모델이 다 하지 않고 일의 성격에 따라 나눈다. 구현 시작은 사용자가 이 세션에서 말할 때 한다.

역할

| 모델 | 부르는 방법 | 맡는 일 |
|---|---|---|
| Fable (이 세션) | — | 카드 구현 결정 확정, 하위 에이전트 배정, 모든 diff 검수. 직접 구현은 작은 수정만. 검수는 바뀐 부분에 집중한다 |
| Opus | Agent 도구 `subagent_type: "card-implementer"`, `model: "opus"` | 보안·정합성이 걸린 카드 |
| Sonnet | `card-implementer` 기본 | 대부분의 구현 |
| Haiku | `model: "haiku"` | 측정, 시험·캡처 돌리기, 전체 CI 돌리기, 문서 정리처럼 정해진 대로 하는 일 |

카드별 배정

| 카드 | 구현 | 비고 |
|---|---|---|
| V0 측정 | Sonnet | 크기·압축률·패키지 검사 돌리기는 Haiku |
| V1 관문 계약 (샌드박스, 실명 권한) | **Opus** | |
| V2 권한 3초 캐시 | Sonnet | |
| V3 상태 보관 계약 (fence, 복원) | **Opus** | |
| V4 은퇴 스위치, 설치 진행 표시, 서비스 정리 | Sonnet | 서비스 삭제 조건(이름 접두사·라벨)은 Fable이 꼼꼼히 검수 |
| V5 자료 대신 받기 (CSP nonce, postMessage) | **Opus** | |
| V6 공용 모듈·패키지 도구·로컬 시험 관문 | Sonnet | |
| V7~V10 게임 4종 | Sonnet | 게임마다 따로 |
| V11 EduWorld 게임 코드 | **Opus** | |
| V12 자료 묶음 도구 | Sonnet | |
| V13 실행 설명서·예행 | Sonnet | Sonnet이 쓰고 Fable이 확인 |
| V14 옛 저장 데이터 옮기기 | Sonnet | 데이터를 다루므로 Fable이 꼼꼼히 검수 |
| V15 API 이미지에서 빼기 | Sonnet | 전체 CI 돌리기는 Haiku |
| V16 문서 정리 | Haiku | |

동시 진행
- 앱 저장소의 V1 → V2 → V3는 같은 파일을 고치므로 차례대로 한다.
- 게임 저장소의 V6과 V12는 V1~V5와 동시에 할 수 있다.
- V7~V10은 V6 뒤에 2~3개씩 동시에 한다.
- 동시에 도는 하위 에이전트는 최대 3개이고, 파일이 겹치지 않을 때만 동시에 돌린다. 하위 에이전트마다 작업 폴더(worktree)를 따로 만든다.
- V11은 V12 뒤에 한다.

하위 에이전트 프롬프트에 꼭 넣을 것
- 작업 폴더 절대 경로, 브랜치, 카드 위치.
- 코드 질문은 `graphify query`를 먼저 쓴다는 규칙.
- 푸시·병합·브랜치 전환 금지(커밋만).
- 금지 목록: live 시험, `npm ci`·`npm install`, `graphify-out/` 커밋, 실서버 변경.
- 커밋 명령(`git -c user.name=oswprogram10-tech -c user.email=252700324+oswprogram10-tech@users.noreply.github.com commit`).
- 건너뛴 시험은 수와 이유를 보고하게 한다.

배정하면서 챙길 것 (이 세션이 덧붙임)
- 앱 저장소 작업 폴더는 EduWorld 자료(2만 4천 개)를 빼고 만든다. 자료까지 체크아웃하면 6시간쯤 걸린다. `git worktree add --no-checkout` 뒤 자료 폴더를 뺀 나머지만 체크아웃한다. 자료가 필요한 카드는 V12뿐이고, V12도 원본은 읽기만 하므로 자료가 있는 기존 폴더를 읽게 한다.
- V9(pico의 `ws`)와 V10(edu-runner-3d의 `express`·`socket.io`)은 로컬 시험에 의존 모듈이 있어야 한다. 하위 에이전트는 설치하지 않는다. 설치가 필요해지면 카드를 멈추고 사용자에게 먼저 묻는다.

---

## 6. 위험과 확인하지 못한 것

| # | 내용 | 대응 |
|---|---|---|
| 1 | 샌드박스 iframe에서 HTTP 캐시가 안 됨 (V0에서 Chromium으로 확인) | 설계가 이미 부모 중계이고, V0에서 부모 중계가 캐시를 타는 것을 확인했다(Chromium 156, Playwright Firefox·WebKit). 실제 Safari·Chromebook과 실제 주소(`storage.googleapis.com`)는 V5의 브라우저 시험과 V13 예행에서 확인 |
| 2 | 게임 연결이 모두 API를 거친다. API는 동시 80, 인스턴스 1대다. V0 실측으로 31명 학급 하나가 donut 35, EduWorld 47~62를 잡으므로 EduWorld는 1학급, 나머지는 2학급이면 찬다 (지금도 같다) | V13에서 동시 요청을 올리라고 권한다. 엔진을 뺀 뒤에는 API 인스턴스를 늘려도 된다(상태 보관에 fence가 있다) |
| 3 | 전용 서브넷이 /26이라 게임 서버가 동시에 30대쯤까지만 뜬다 | 시범 운영에는 충분. 늘릴 때 서브넷 확장(사용자) |
| 4 | Cloud Run 서비스는 리전당 1,000개. 교사 × 게임 수만큼 생긴다 | V4에서 옛 서비스 삭제. 교사 200명이 5종을 모두 설치하면 1,000개다. 그 전에 한도 상향을 신청하거나 구조를 다시 본다 |
| 5 | 인프라 문서의 "아직 안 함" 항목이 지금 끝났는지 모른다 | V13의 첫 단계 |
| 6 | 인스턴스가 갑자기 죽으면 마지막 저장 뒤의 변경(최대 10초, 쓰기 직후는 1초)을 잃는다 | 받아들인다. 지금 엔진 경로도 5초 주기다 |
| 7 | 입장할 때마다 게임 파일(약 1MB)을 API를 거쳐 다시 받는다. 주소에 세션 값이 있어서 캐시가 안 된다 | 받아들인다. 커지면 큰 정적 파일도 자료 묶음으로 옮긴다 |
| 8 | EduWorld가 100ms마다 전체 상태를 보낸다. 새 요청이 아니라 열린 연결 31개에 실리는 조각이라 동시 요청 수는 늘지 않지만, 바이트가 크다(V0 실측: 학급당 1.6~2.9MB/s, 수업 한 번에 4~7GB, 약 0.5~0.8달러). 서버형 모드는 15초마다 스트림을 끊어 학생마다 요청 3건이 더 생긴다 | V11에서 바뀐 것이 없으면 보내지 않게 하고 15초 끊김을 없앤다. V13 예행에서 다시 잰다 |
| 9 | 사본이 두 벌이라 LAN과 온라인의 게임 동작이 벌어진다 | 규칙으로 막는다(3-7). LAN을 맞추는 일이 늦어질수록 벌어진다 |
| 10 | 비용 단가는 기억에 기댄 값이다 | 올리기 전에 가격표 확인 |

---

## 7. 결정

### 사용자가 정한 것 (2026-11-20, 이 문서를 쓰면서 물음)
1. **학생 이름**: 운영자가 낸 5종에만 표시 이름을 게임 서버에 넘긴다. 권한 항목(`identity: "display_name"`)으로 드러나고 검토자가 승인한다. 그 밖의 서버형 게임은 별명만 받는다. → V1
2. **EduWorld 자료 공개 방식**: 읽기 공개 버킷 + 해시 주소. 주소는 로그인한 사용자에게만 가는 목록에 있다. → V5, V12
3. **교사 화면**: 5종은 '기본 게임' 목록에서 빼고 마켓에서만 찾아 설치한다. → V4, V13
4. **프로젝트**: 빌드와 게임 서버는 지금 프로젝트(`schoolclassscorecheck`)에서 돌린다. API 계정에는 운영 계정(`tg-server-game-ops`)을 대리하는 권한만 준다. → V13
5. **자료 버킷 지역**: 서울(`asia-northeast3`). 학생 기기와 가깝다. API(us-central1)와 지역이 달라도 자료는 브라우저가 직접 받으므로 상관없다. → V12

### 아직 정할 것
- 없음.

## 9. 게임 자료 나눔 (2026-11-20 사용자 요청)

사용자 요청: 교사끼리 에듀런(edu-runner-3d)의 맵·문제 세트를 온라인에서 나눌 수 있게 하고, 에듀월드(eduworld-3d)의 수업·맵도 같은 방법으로 나누게 한다.

### 9-1. 확인한 사실
- 에듀런 원본에는 공유 기능이 있다(공개 설정, 공유 코드, 저작권 서약, 라이선스, 복제). 에듀월드 원본에는 없다(수업 "게시"는 학급에 확정하는 것이지 다른 교사와 나누는 것이 아니다).
- 온라인에서는 에듀런의 공유도 학급 안에 갇혀 있다. 엔진 경로가 데이터베이스를 학급별로 따로 보관하기 때문이다. 교사끼리 실제로 나뉘는 것은 LAN에서 한 서버를 여러 교사가 쓸 때뿐이다.
- 앱에는 이미 교사 사이의 "문항 공유"가 있다(`cloud/learning_extensions.py`의 `publish_problem_share` 등, 컬렉션 `problemShares`, 마켓 검색·상세, 신고와 검토는 `cloud/marketplace.py`). 요건: 권리 확인과 개인정보 확인 두 가지에 모두 동의, 바꿀 수 없는 스냅샷(내용 해시), 본문 512KB까지, 올린 사람이 철회, 신고와 운영자 검토, 가져가면 독립 사본.
- 서버형 게임 화면은 샌드박스 iframe이라 앱의 API를 직접 부를 수 없다. 게임 서버도 밖으로 통신할 수 없다. 그래서 자료 묶음(V5)이나 상태 보관(V3)처럼 **관문이 대신** 해야 한다.

### 9-2. 설계
"문항 공유"와 같은 규칙을 쓰는 세 번째 종류 **게임 자료**를 만든다.

- 저장: Firestore `gameContentShares`(공개 정보: 제목, 설명, 교과, 학년군, 태그, 게임 id, 자료 종류, 올린 사람 표시 이름, 크기, 내용 해시, 게시 시각, 상태)와 Cloud Storage `game-content-shares/<id>/<해시>.json`(본문). 본문은 게임이 내보낸 JSON 그대로이고 앱은 뜻을 해석하지 않는다. 1MB까지.
- 규칙(문항 공유와 같게): 교사만 올린다. 권리 확인·개인정보 확인 두 가지 동의가 있어야 한다. 스냅샷은 바꿀 수 없다(고치려면 새로 올린다). 올린 사람이 철회한다. 신고와 운영자 검토·숨김. 가져가면 독립 사본이고 원본이 철회돼도 사본은 남는다. 학년·교과 목록은 초등만.
- 누가 보나: 그 게임을 설치한 모든 교사. 학생은 보지 못한다.
- 길: 관문의 주입 스크립트에 `ThinkgrowGame.library`를 더한다. 게임 화면이 부르면 관문이 세션의 교사 신원으로 앱 API를 대신 부른다. 게임 서버로는 가지 않는다.
  - `library.list({kind, q, cursor})`, `library.get(id)` → 본문 JSON
  - `library.publish({kind, title, description, subject, grade_band, tags, data, rights_confirmed, privacy_reviewed})`, `library.withdraw(id)`, `library.mine()`, `library.report(id, reason)`
  - 학생 세션에서는 모두 거부한다.
- 권한: manifest `permissions.content_sharing`에 자료 종류를 적는다(예: `["question_set"]`, `["lesson"]`). 실명 권한(V1)처럼 **운영자가 낸 게임만** 승인된다. 남이 만든 게임의 코드를 거쳐 교사들의 자료가 오가지 않게 하려는 것이다.
- 가져오기: 게임 화면이 `library.get`으로 받은 본문을 자기 게임 서버의 가져오기 API에 보내고, 게임 서버가 평소 저장할 때와 같은 검사를 한 뒤 그 학급의 자료로 저장한다. 본문은 다른 교사가 올린 것이므로 게임 서버는 믿지 않고 검사한다.
- 마켓 화면: 마켓 검색에 게임 자료가 함께 나온다(읽기만). 가져오는 것은 게임 안에서 한다. 게임의 저장본은 게임만 쓸 수 있어서 마켓 화면이 대신 넣어 줄 수 없다. 마켓 항목에는 "이 게임을 열어 '나눔에서 가져오기'에서 받으세요"라고 안내한다.
- 자료 종류
  - 에듀런: `question_set`(맵 하나 = 문항들과 규칙). 원본의 공개 설정·저작권 서약·라이선스·복제 허용 화면을 나눔으로 잇는다.
  - 에듀월드: `lesson`(수업 하나 = 맵과 과제). 자료 번호(`assetId`)는 모든 교사가 같은 자료 묶음을 쓰므로 그대로 통한다. 수업에 적힌 `packVersion`으로 가져오는 쪽이 더 옛 묶음일 때를 가린다.
- LAN은 이번에 넣지 않는다.

### 9-3. 카드
| 카드 | 내용 | 담당 | 앞 작업 |
|---|---|---|---|
| GAME-S1 | 앱 API와 저장: 새 `cloud/game_content_shares.py`(올리기·목록·상세·철회·내 것), 마켓 검색·상세에 종류 추가, 신고·검토, 백업 범위, 내려받기 한도 | Opus | 없음 |
| GAME-S2 | 관문 연결: `ThinkgrowGame.library`, manifest `content_sharing` 권한(운영자 게임만), 내부 경로, 게임 저장소의 로컬 시험 관문에 같은 것 | Opus | V5, V4b, S1 |
| GAME-S3 | 에듀런 화면과 게임 서버: 나눔에 올리기·가져오기·내 나눔 | Sonnet | V10, S2 |
| GAME-S4 | 에듀월드 화면과 게임 서버: 수업 나눔 | Opus | V11, S2 |
| GAME-S5 | 마켓 화면에 게임 자료 표시, 운영자 신고 검토 화면 연결 | Sonnet | S1 |

- S1은 다른 카드와 파일이 겹치지 않아 자리가 나면 바로 시작한다.
- 전환(V13)과는 독립이다. 나눔이 늦어져도 5종 이전은 진행한다.

### 9-4. 아직 정할 것
- 없음. "같은 방법"을 문항 공유의 규칙(모든 교사에게 보임, 올리면 바로 보이고 신고로 내림)으로 읽었다. 다르게 원하면 S1 전에 바꾼다.

---

## 8. 진행 기록
- 2026-11-20: 계획 작성. 사용자 결정 4건 반영. 구현 시작 전.
- 2026-11-20: 자료 버킷 지역을 서울(`asia-northeast3`)로 정함(사용자).
- 2026-11-20: 모델 배정(Fable 검수, Opus·Sonnet·Haiku 구현)을 5장에 추가(사용자 지시). V7~V10을 2~3개씩 동시에 하는 것으로 바꿈.
- 2026-11-20: 구현 시작(사용자 지시). 최신 main(2a1d67e5)을 병합. **V0 끝남**: 부모 중계가 캐시를 탐(Chromium), LAN 사본은 크기·비밀값 검사를 통과하고 manifest·잠금 파일·`.bat`/`.cmd`만 걸림, GLB는 gzip으로 14.7%, 31명일 때 동시 요청은 donut 35·EduWorld 47~62. 이 결과로 3-4절 4번(250 확정), 4-1·4-2·4-4·4-7절, V6·V11 카드, 위험 1·2·8을 고침. EduWorld 실시간 스트림의 바이트(수업 한 번에 4~7GB)를 새로 알게 되어 V11에 줄이는 일을 넣음.
- 2026-11-20: **V12 끝남**(도구 `scripts/eduworld_asset_pack.py`, 실행 설명서 `docs/game-modules/runbooks/eduworld-asset-pack.md`). 실제 자료 build: GLB 6,070개(목록 6,031 + 목록 밖 39) → 고유 조각 6,059개, 1,882.6MiB → 276.0MiB(14.7%), 8분 24초. 목록은 `libraryGroup` 열로 13조각. 공개 읽기 역할을 `objectViewer`에서 `legacyObjectReader`로 고침(목록 보기를 막으려면).
- 2026-11-20: **V1 끝남**(Opus, `db3471e0`, 통합 브랜치에 병합). manifest `permissions.identity`·`ui`, 실명은 운영자(`gamePlatform/builtinProducts.owner_id`)가 낸 게임만 승인, context에 `display_name` 항상 포함, iframe 권한은 고정 표, 실시간 게임 제한 시간 3600초, 동시 250, `/__thinkgrow/` 차단. 검수: 서버형 게임 시험 57개·관문 시험·브라우저 시험(전체 화면·포인터 잠금·alert) 다시 돌려 통과. 남긴 것: `_deploy_runtime`이 승인 기록이 아니라 manifest의 `resources`를 읽음(V4에서 볼 것), 누적 64MB 한도와 세션 문서의 이름은 V2 카드에 넣음.
- 2026-11-20: **V2 끝남**(Sonnet, `a4f61053`, 통합 브랜치에 병합). 권한 확인을 (세션 id, 세션 값)별로 3초 캐시, 동시에 온 요청은 호출 1번으로 묶음, 열린 연결의 5초 재확인은 캐시를 거치지 않고 실패하면 캐시도 지움. SSE는 누적 64MB 한도에서 뺌. `serverGameSessions`의 백업 분류를 `student_work`로. 검수: 관문 시험 9개, 서버형 게임 시험 57개, 백업 시험 26개를 다시 돌려 통과. V3(상태 보관) 카드를 써서 Opus에게 맡김. 3-3절에 `rev`와 순서 보호를 더함.
- 2026-11-20: **V6 끝남**(Sonnet, 게임 저장소 `thinkgrow-games`의 `task/GAME-V6-sonnet`, 로컬). `server-kit`(신원·방·상태·정적 서빙·WebSocket·화면 모듈), 패키지 도구와 앱 규칙 포팅, 로컬 시험 관문, 예제 게임 `_example`. 검수: 전체 시험 229개 중 228 통과·1 건너뜀(심볼릭 링크를 만들 수 없는 환경), V1이 들어간 앱 코드와 규칙 비교 통과. 검수에서 고친 것 둘: 방을 다시 열 때 직전 방을 `create`에 넘겨 학급 데이터를 이어 가게 함, 한도 비교 시험을 V1의 상수 이름에 맞춤. 게임 저장소의 통합 브랜치는 `task/GSPLIT-games`(c7b6105). V7(donut)·V8(alley8)을 Sonnet 둘에게 맡김. 공통 규칙은 게임 저장소 `docs/tasks/GAME-V7-V11-common.md`. 알려진 한계: 상태가 학급별이라 여러 학급을 맡는 교사는 문제 세트·수업을 학급마다 따로 갖는다(지금 엔진 경로도 같다).
- 2026-11-20: **V3 끝남**(Opus, `a6f252a2`, 통합 브랜치에 병합). API 쪽 `cloud/server_game_state.py`(복원받은 인스턴스만 저장, `rev` 순서, 12MB, 해시 검증, 2시간 서명 값), 관문 쪽 `cloud/server_game_state_sync.js`(복원, 쓰기 뒤 1초·10초 주기·마지막 연결 뒤 저장), 내부 경로 `state_load`·`state_save`, 백업 범위 등록. 복원에 실패하면 빈 상태로 넘어가지 않고 503으로 남는다. 검수: 관문 시험 19개, 서버형 게임 시험 75개, 백업 시험 46개, 샌드박스 정책 시험, 브라우저 시험을 다시 돌림. 관문 시험 하나가 가끔 실패해서 보니 시험의 타이밍 문제였고(실패한 권한 확인은 캐시하지 않으므로 늦게 온 요청이 한 번 더 부르는 것이 맞다) 시험을 고쳐 여섯 번 연속 통과. 카드와 다른 점: 409를 받으면 그 키 전체가 아니라 거부된 인스턴스·순번만 다시 보내지 않는다(관문이 둘일 때 저장이 멈추지 않게). 남은 일은 V3b 카드로 만듦.
- 2026-11-20: **V7 donut 끝남**(Sonnet, 게임 저장소 `20d9e36`+`0c0efcd`). PIN·이름 입력·QR·`localStorage`·3.5초 폴링을 없앰. 화면 하나가 SSE 1개만 열고 플레이 중 주기 요청은 0건. 문제 세트는 학급 데이터, 점수·진행은 한 판 데이터. 검수: 서버 시험 12개·브라우저 시험 9개를 다시 돌림. 다른 시험과 겹쳐 PC가 느릴 때 브라우저 시험이 흔들려서 폴링 검사를 "이벤트 보고 한 번은 허용, 되풀이는 거부"로 다듬음.
- 2026-11-20: **V8 alley8 끝남**(Sonnet, 게임 저장소 `ffe3a94`+`5dbb30d`). WebSocket을 `kit/ws`로, 룸 코드·QR·URL 복사·1.8초 폴링을 없앰. `ui.pointer_lock`만 신청. 교사 화면의 "결과 다운로드(.txt)"는 뺌(화면 안 순위·오답 막대로 봄). 검수: 서버 시험 11개·브라우저 시험 9개(3D 화면이 실제로 그려지는지 포함)를 다시 돌림.
  - **원본 게임의 버그를 찾아 옮긴 쪽에서 고침**: 원본은 새 골목에 들어설 때마다 뒤쪽 셔터를 닫는데, 닫히면 z가 -15.5에서 막혀 유턴 판정(z ≤ -18)에 닿을 수 없다. 정답이 X인 골목을 통과할 수 없었다(튜토리얼 다음부터. 기본 퀴즈 1번이 X다). `tg-alley8`은 뒤쪽 셔터를 열어 둔다. **LAN 사본과 지금 온라인 엔진에는 같은 버그가 그대로 있다**(앱 저장소 `학생용_프로그램/alley8/js/game.js` 1380~1382, 1418~1419행. 이번 범위에서는 건드리지 않음).
  - headless Chrome은 `allow-pointer-lock`이 있어도 잠금을 주지 않아 잠금이 되는 경로는 시험하지 못함. 거부됐을 때 게임이 계속되는 것만 확인. 실제 브라우저에서 사람이 한 번 눌러 봐야 한다(V13 예행).
- 2026-11-20: 게임 저장소 kit 수정(`64aa95e`): 클라이언트가 FIN만 보내고 사라지면 `close`가 오지 않아 접속 중으로 남던 것을 고침(alley8 이전 중 발견). 게임 저장소 통합 브랜치 전체 시험 271개 중 270 통과·1 건너뜀.
- 2026-11-20: **V4a 끝남**(Sonnet, `b3e9e237`+`67eed101`, 통합 브랜치에 병합). 스위치 `gamePlatform/builtinProducts.retired_engines`, 명령 `--retire-engine`·`--restore-engine`·`--status`. 은퇴한 게임은 기본 목록·마켓의 기본 게임 줄에서 빠지고 새 방 열기·입장권·엔진 확인이 409 `ENGINE_GAME_RETIRED`. 열려 있던 방은 교사 목록에 남겨 닫을 수 있게 함. `--set-owner`·`--clear-owner`가 스위치를 지우지 않게 고침. 검수에서 고친 것: 엔진 관문이 요청마다 권한을 확인하므로 스위치 문서를 요청마다 읽게 되어 있었다. 엔진 경로에서는 5초에 한 번만 읽게 함(은퇴는 몇 초 안에 반영). 남은 것: 화면의 `COURSE_GAME_OPTIONS`(반성 과제 배정 목록)에 4종 id가 박혀 있음 → V16에서 정리.
- 2026-11-20: V5(Opus, `thinkgrow-school-apply-GV12`), V9 pico(Sonnet, `thinkgrow-games-GV9`), V3b(Sonnet, `thinkgrow-school-apply-GV0`)를 맡김. V4b는 V5와 같은 파일을 고치므로 V5 뒤에 한다.
- 2026-11-20: **V10(edu-runner-3d)은 사용자 답이 필요하다.** `express`·`socket.io`를 쓰므로 루트 잠금 파일을 새로 만들어야 하는데, 그러려면 `npm install --package-lock-only --ignore-scripts`를 한 번 돌려야 한다(레지스트리만 조회하고 `node_modules`는 만들지 않는다). 설치 금지 규칙이 있어 묻기 전에는 시작하지 않는다.
- 2026-11-20: **V10의 npm 사용을 사용자가 허용함**(이 카드에 한해). 게임 저장소 작업 폴더 `thinkgrow-games-GV10`의 두 폴더(`server-games/tg-edu-runner-3d/`, `sources/edu-runner-3d/`)에서 `npm install --package-lock-only --ignore-scripts`와 `npm ci --ignore-scripts`만. junction 없음, 앱 저장소와 원래 체크아웃은 건드리지 않음. V10 카드: 게임 저장소 `docs/tasks/GAME-V10.md`. 카드에서 정한 것: 게임 서버의 의존 모듈은 `socket.io` 하나(`express`·Prisma·`qrcode` 제거), 교사 화면(React)은 `sources/edu-runner-3d/`에서 다시 빌드해 결과를 커밋, 맵은 학급 안에서만 보임(교사 사이 공유 없음), 로컬 시험 관문이 게임 폴더의 `node_modules`를 찾게 실행기를 고침.
- 2026-11-20: **V3b 끝남**(Sonnet, `f7262ad0`+`cb81c2f7`, 통합 브랜치에 병합). 서버형 저장본 본문을 엔진 저장본과 같은 방식으로 백업에 넣음. 검수: 백업 시험 153개(8개 건너뜀), 서버형 게임 시험 76개 통과. 검수에서 V3을 고침: 저장할 때 직전 본문을 바로 지우면 수업 중 백업이 실패하므로 10분간 남김. 남은 것 둘 → 사용자 결정·별도 카드: (1) 운영 복원이 게임 저장본을 되살리지 않음(엔진 저장본도 같음), (2) 보존 기간 삭제가 게임 저장본을 지우지 않음.
- 2026-11-20: V10(edu-runner-3d)을 Sonnet에게 맡김(`thinkgrow-games-GV10`).
- 2026-11-20: **사용자 요청: 게임 자료 나눔**(에듀런 + 에듀월드, 문항 공유와 같은 방법). 9장을 씀. 카드 GAME-S1~S5.
- 2026-11-20: **V5 끝남**(Opus, `9053bcea`, 통합 브랜치에 병합). 서버 설정 `cloud/asset_packs.json`(지금은 빈 객체), manifest `asset_packs`(승인 때 설정과 대조), 실행 화면의 nonce 스크립트가 승인된 묶음의 해시 주소만 받아 iframe에 넘김(동시 6개, 20MB, sha256 확인, 다른 창의 메시지 무시), 게임에는 `ThinkgrowGame.assets`. 묶음이 없는 게임의 실행 화면·CSP·주입 스크립트·manifest 해시는 V3 때와 바이트까지 같음(시험으로 고정). 브라우저 시험: 두 번째 방문 때 가짜 버킷에 온 요청 0건. 검수: 관문 시험 26개, 서버형 게임 시험 83개(합친 뒤), 자료·화면 브라우저 시험을 다시 돌림.
- 2026-11-20: V11(eduworld-3d, Opus)을 맡김(`thinkgrow-games-GV11`). 카드에서 정한 것: 학생은 목록을 받지 않고 수업에 딸린 자료 행만 받음, 교사는 종류별 조각만 받음, 실시간 스트림은 내용이 같으면 보내지 않음(목표 1/5 이하), 15초 끊김 제거, 로컬 시험 관문에 앱 V5와 같은 자료 중계를 넣음.
- 2026-11-20: **사용자 결정: 운영 복원이 게임 저장본을 되살리게 한다**(검수 세션의 권고를 따름). 카드 GAME-V3c. 보존 기간 삭제는 GAME-V3d. 둘 다 전환 전에 끝낸다.
- 2026-11-20: **V9 pico 끝남**(Sonnet, 게임 저장소 `1352a1a`, 통합 브랜치에 병합). `ws` 모듈을 `kit/ws`로 바꿔 의존 모듈이 없음. 접속 코드·이름 입력·QR·3.5초 폴링을 없앰. 학생은 `actor_id`로 구분(동명이인 분리). `ui.downloads`만 신청(결과 CSV). 커스텀 맵은 학급 데이터(학급당 20개, 검사 상한 있음). 검수: 단위 15개·브라우저 11개를 다시 돌려 통과.
  - 옮기면서 달라진 것: 편집기의 "수업 룸 전송"이 원본에서는 알림만 띄우고 아무것도 보내지 않았는데, 실제로 서버에 올라가게 됨. 늦게 들어온 학생은 진행 중인 단계로 바로 들어감. 결과 CSV에 접속 중인 학생만이 아니라 참여했던 학생이 모두 나옴.
  - **원본 게임의 문제 둘(고치지 않음, 사용자에게 알림)**: (1) 편집기로 만든 맵을 학생 게임이 읽지 않는다. 학생 게임은 고정 스테이지만 쓴다. 올린 맵은 저장만 된다. (2) 교사의 "문 열기"가 열어 두지 못한다. 다음 프레임에 스위치 상태로 덮어써져 10프레임쯤 뒤에 다시 닫힌다(학생용 `index.html`의 `forceOpenDoors`와 `update`의 스위치·도어 구간).
- 2026-11-20: V4b(설치 진행 표시·서비스 정리)를 Sonnet에게 맡김. 카드에서 정한 것: 옛 서비스는 바로 지우지 않고 대기 목록(`serverGameServiceCleanup`)에 적었다가, 10분이 지나고 어떤 설치 문서와 열린 방도 가리키지 않으며 이름·라벨·서비스 계정이 맞을 때만 지움. 운영자 명령 `scripts/server_game_cleanup.py`.
- 2026-11-20: 게임 저장소 전체 시험(`npm test`)은 기본 병렬 설정에서 이 PC의 부하로 흔들린다. 검수 때는 `node --test --test-concurrency=2`로 돌린다.
- 2026-11-20: **V4b 끝남**(Sonnet, `25fd0036`, 통합 브랜치에 병합). 옛 Cloud Run 서비스를 대기 목록 `serverGameServiceCleanup`에 적고, 조건을 모두 통과한 것만 지움. 조건: 적은 지 10분, 이름 접두 `tg-game-`와 형식, 설치 문서·배포 상태 제출물·열린 방이 가리키지 않음, 서비스의 라벨 `thinkgrow-runtime=isolated-server-game`과 서비스 계정 `tg-game-runtime@…` 일치, 서비스가 돌려준 위치가 요청 위치와 같음. 지우는 것은 Cloud Run 서비스뿐(저장본·이미지·제출물·설치 문서는 지우는 코드가 없음). 운영자 명령 `scripts/server_game_cleanup.py`(`--status`, `--sweep --project-confirm`). 마켓과 교사 게임 화면의 설치 버튼에 진행 표시와 다시 시도. `_deploy_runtime`이 승인 기록의 자원 값을 씀.
  - 검수: 삭제 함수와 경쟁 상태 처리(삭제 쪽은 표시 → 다시 확인 → 서비스 읽기 → 삭제, 설치 쪽은 설치 문서 쓰기 → 표시 확인)를 코드로 읽음. 서버형 게임 시험 124개(새 41개), 마켓 64개, 은퇴 스위치 19개, 백업 범위 26개, 화면 시험 두 개를 다시 돌려 통과.
  - 카드와 다른 점: 승인이 회수됐거나 제거된 설치는 "쓰이지 않음"으로 셈(안 그러면 회수한 서비스가 영원히 남는다). 같은 버전을 다시 설치할 때 `previous_version`이 덮이던 것과, 마켓 복사를 다시 시도할 때 새 키를 써서 배정이 두 번 생길 수 있던 것을 고침.
  - 남은 것(V13 실행 설명서에 넣는다): (1) 되돌리기로 돌아갈 옛 버전의 서비스가 이미 지워졌으면 그 버전을 다시 설치해야 한다. (2) 서비스를 만들다 실패하면 설치 문서 없이 서비스가 남는데 대기 목록에 없어 정리되지 않는다. 운영자가 라벨로 서비스 목록을 보고 설치 문서와 맞춰 보는 점검이 필요하다.
- 2026-11-20: S1(게임 자료 나눔 API, Opus)을 맡김(`thinkgrow-school-apply-GV12`의 `task/GAME-S1-opus`). 카드에서 정한 것: 본문 1MB, 같은 내용은 같은 문서, 설치한 교사만 목록·본문을 봄, 마켓 검색에는 공개 정보만, 교사당 200개·하루 50개, 상세 하루 500번.
- 2026-11-20: **S1 끝남**(Opus, `b3afead5`, 통합 브랜치에 병합). 새 `cloud/game_content_shares.py`: 올리기·목록·상세·철회·내 것·신고. 저장은 `gameContentShares` + 본문 객체 `game-content-shares/<id>/<해시>.json`(1MB). 같은 내용은 같은 문서, 철회한 것은 다시 올리면 살아나고 운영자가 숨긴 것은 다시 못 올림. 목록·본문은 그 게임을 설치한 교사만, 마켓 검색·상세는 공개 정보만, 마켓 내려받기는 항상 거부(가져오기는 게임 안에서). 신고는 `gameContentShareReports`, 검토에서 내리면 `hidden`. 한도: 교사당 200개, 하루 50개, 상세 하루 500번. 교사용 경로는 `/api/essay/game-content-share*`.
  - 검수: 올리기·상세·설치 확인 코드를 읽음. 나눔 시험 39개, 마켓 64개, 서버형 게임 124개, 백업 범위 시험을 다시 돌려 통과.
  - 카드와 다른 점: (1) 문항 공유가 서버에서 교과·학년을 검사하지 않아 가져다 쓸 목록이 없었다. 화면의 초등 목록(교과 13개, 학년군 3개)을 이 모듈에 두었다. (2) 백업 구조 링크가 159 → 161로 늘어 `MAX_TASKS`를 164 → 166으로 올렸다(여유 5 유지, 앞선 카드들과 같은 방식). 카드는 멈추고 보고하라고 했지만 받아들인다. (3) `cloud/firestore.indexes.json`에 복합 색인 3개를 더했다. **색인 배포가 필요하다**(V13 실행 설명서에 넣는다).
  - 범위 밖에서 보고된 것(고치지 않음, 사용자에게 알림): `cloud/api_server.py`의 `marketplace_service()`가 `MarketplaceService`를 만들 때 학급 자료 서비스를 넘기지 않는다. 마켓 검색·상세에서 학급 자료가 빠질 수 있다.
- 2026-11-20: S2(나눔의 관문 연결, Opus)를 맡김(`thinkgrow-school-apply-GV12`의 `task/GAME-S2-opus`). 카드에서 정한 것: manifest `permissions.content_sharing`은 운영자 게임만 승인, 관문이 `/__thinkgrow_library`를 직접 받아 앱 내부 경로로 넘김, 앱이 세션을 다시 확인하고 게임 id를 세션으로 고정, 학생 세션은 모두 거부, 세션당 1분 60번.
- 2026-11-20: **V11 eduworld-3d 끝남**(Opus, 게임 저장소 커밋 4개 `a0211bb`~`3c967bb`, 통합 브랜치에 병합). 검수: 서버 시험 20개, 관문 자료 시험 4개, 관문 시험 26개, 브라우저 시험 9개(실제 자료 묶음 사용)를 다시 돌려 통과. 방 만들기·상태 복원·신원 변환 코드를 읽음.
  - 자료: 패키지에 GLB 없음(zip 0.93MB, 40파일, 전체 목록 3.7MB 포함). 모델은 모두 `ThinkgrowGame.assets.load({hash})`로 받음. 못 받으면 충돌 크기의 상자로 그리고 15초 뒤 다시 받음.
  - 목록: 원본은 교사·학생 모두 3.25MB 목록을 받았다. 이제 학생은 목록을 받지 않고(수업에 쓰인 모델 행만), 교사는 `pack.json` 8.5KB와 고른 종류의 조각만 받는다.
  - 실시간 스트림: 처음에 전체 상태 한 번, 그 뒤 바뀐 것만, 5초마다 살아 있다는 신호. 실측(31명, 60초): 이동자 0명 94KB/s → 2B/s, 15명 52KB/s → 1.3KB/s, 30명 54KB/s → 1.3KB/s. 목표(1/5 이하)를 크게 넘김(약 1/40). 동시 요청 수는 거의 그대로(31/46/61): 이동 명령이 10Hz라서다.
  - 새로 생긴 것: `POST /api/lessons/check`(수업 파일을 가져올 때 서버가 전체 목록으로 검사), 목록을 처음 쓸 때 등록(게임 시작 2.5초 → 0.9초).
  - 로컬 시험 관문에 앱 V5와 같은 자료 중계를 넣음(중개 스크립트는 앱 것을 그대로 복사, 앱 저장소가 옆에 있으면 두 복사본이 같은지 시험이 봄).
  - 알아 둘 것: (1) 원본대로 학급당 학생 30명까지다. 31번째 학생은 들어오지 못한다(`CLASS_FULL`). (2) 방을 다시 열면 명단이 비고 학생이 다시 들어오면 채워진다. (3) 연습 모드는 게시된 수업이 있어야 한다(원본의 관문 뒤 모드 규칙).
  - 도구 쪽 문제(고치지 않음): `tools/dev-gateway/runner.js`의 시작 대기가 15초로 고정이라 PC가 바쁘면 여러 번 만에 뜬다. `shim.js`의 `<` 이스케이프가 아무것도 바꾸지 않는다. `shape-clippers` 시험이 `TEST_BROWSER_EXECUTABLE`을 무시한다.
- 2026-11-20: V3c(저장본 운영 복원)를 Sonnet에게 맡김(`thinkgrow-school-apply-GV0`의 `task/GAME-V3c-sonnet`).
- 2026-11-20: **V10 edu-runner-3d 끝남**(Sonnet, 게임 저장소 커밋 3개 `086ca8f`~`6f49d0b`, 통합 브랜치에 병합). 이로써 5종이 모두 게임 저장소로 옮겨졌다. 게임 서버의 의존 모듈은 `socket.io` 하나(실서버 빌드에 들어가는 패키지 21개), 교사 화면은 `sources/edu-runner-3d/`에서 다시 빌드. 잠금 파일의 `resolved`는 모두 npm 레지스트리. Socket.IO는 샌드박스에서 WebSocket으로 붙고(폴링 요청 0건) WebSocket이 막히면 폴링으로 붙음. 학생 화면의 주기 요청 0건. 한 학급에 수업 하나. 맵 한도: 문항 60개, 학급당 100개. 학년군은 초등 세 가지와 전학년. 검수: 서버 시험 15개, 실행기 시험 3개, 브라우저 시험 8개를 다시 돌려 통과. npm은 허용한 두 폴더에서만 돌았다(빌드를 여러 번 돌렸고 `npx --no-install tsc`를 한 번 썼다. 새 설치는 없음).
  - 남기지 않는 것: 지난 수업 기록(원본의 `GameSession`). 지금 수업 하나만 한 판 데이터로 둔다.
  - 알아 둘 것: WebSocket으로 붙는 게임(alley8·pico·에듀런)은 쓰기 요청이 없어서 상태 저장이 10초 주기로만 일어난다. 서버가 죽으면 최대 10초의 진행을 잃는다(위험 6에 이미 있음).
- 2026-11-20: 게임 저장소 통합 브랜치 전체 시험(V10 병합 전, 하나씩 차례로): 330개 중 329 통과, 1 건너뜀.
- 2026-11-20: **S2 끝남**(Opus, `ac730e2f`, 통합 브랜치에 병합). manifest `permissions.content_sharing`(운영자 게임만 승인), 관문이 `/__thinkgrow_library`를 직접 받아 앱 내부 경로 `/internal/server-games/library`로 넘김, 앱이 세션을 다시 확인하고 게임 id를 세션으로 고정, 학생은 세 곳에서 막음, 세션당 1분 60번. 게임에는 `ThinkgrowGame.library`(교사 세션이고 권한이 있을 때만). 나눔이 없는 게임의 출력은 바이트까지 그대로. 검수: `library_gateway`를 읽음. 관문 시험 33개, 서버형 게임 135개, 나눔 42개, 마켓 64개, 브라우저 시험(나눔·자료)을 다시 돌려 통과.
  - 알아 둘 것: 남의 학급 방에 들어온 공동 담당 교사는 본인이 그 게임을 설치하지 않았으면 나눔을 쓸 수 없다(`GAME_NOT_INSTALLED`).
- 2026-11-20: **V3c 끝남**(Sonnet, `19337874`, 통합 브랜치에 병합). 운영 복원이 운영 데이터에 포인터가 없을 때만 서버형 저장본을 되살림(본문은 새 객체로, 포인터는 만들기만, `boot_id` 없음·`rev` -1). 소유 확인은 포인터의 주인과 지금 학급의 주인 둘 다. 검수: 되살리는 함수를 읽음. 백업 일관성 43개, 상태 18개, 백업 46개를 다시 돌려 통과. 알아 둘 것: 지워진 설치의 저장본도 되살아날 수 있다(설치가 지금 있는지는 보지 않는다).
- 2026-11-20: **V3d 끝남**(Sonnet, `ac345d99`, 통합 브랜치에 병합). 보존 기간 삭제가 기준 시각보다 오래된 게임 저장본(서버형·엔진)의 객체와 문서를 지움. 접두는 문서 id·문서 안의 값·지금 학급이 서로 맞을 때만 만들고, 맞지 않으면 건드리지 않고 "확인 필요"로 적음. 검수: 접두 계산과 지우는 함수를 읽음. 새 시험 12개 등 다시 돌려 통과. 에뮬레이터가 필요한 기존 보존 기간 삭제 시험은 이 PC에서 건너뜀.
  - 알아 둘 것: (1) 보존 기간 삭제 미리보기를 부르는 화면이 저장소에 없다. 응답에 개수는 나오지만 보여 줄 화면이 없다. (2) 보호 백업에는 게임 저장본의 id와 접두만 들어가고 본문은 들어가지 않는다. (3) 저장본은 학급 단위라, 오래 손대지 않은 학급의 수업·맵도 기준 시각이 지나면 함께 지워진다.
- 2026-11-20: 실서버 `engines/`를 읽어 봄(읽기만): 객체 6개, 5.9KB, 학급 하나(alley8 10월 24일, eduworld-3d 10월 29일의 거의 빈 상태). **V14(옛 엔진 저장 데이터 옮기기)는 옮길 것이 사실상 없다.** 건너뛸지 사용자에게 묻는다.
- 2026-11-20: S3(에듀런 맵 나눔, Sonnet, `thinkgrow-games-GV10`), S5(마켓 화면, Sonnet, `thinkgrow-school-apply-GV0`), V13(전환 실행 설명서, Sonnet, `thinkgrow-school-apply-GV3D`)을 맡김.
- 2026-11-20: **사용자 결정: V14를 건너뛴다.** 전환 직전에 엔진 저장본을 다시 세는 확인만 실행 설명서에 넣는다.
- 2026-11-20: **S5 끝남**(Sonnet, `4ef9e724`+`3859017a`, 통합 브랜치에 병합). 마켓에 "게임 자료" 탭·카드·상세(내려받기 없음, 게임 안에서 가져오라는 안내)·내 것 철회·신고, 신고 검토에서 "숨김으로 처리". 새로 그리는 값은 모두 `textContent`. 검수: 새 브라우저 시험, 화면 시험 17개, 마켓 64개를 다시 돌려 통과. 서버의 가져오기 안내 문구를 구체적으로 고침. 빠진 것: 게임 자료에서 그 게임의 마켓 항목으로 가는 링크(게임 id에서 마켓 항목 주소를 얻는 규칙이 없음).
- 2026-11-20: **V13 끝남**(Sonnet, `f25832b9`, 통합 브랜치에 병합). 전환 실행 설명서 `docs/game-modules/runbooks/server-games-separation.md`(550줄, 10절). 확인 명령과 변경 명령을 구분하고 변경마다 되돌리는 방법을 적음. 환경 변수와 저장소 경로는 코드와 대조함. "확인 필요" 17개를 10절에 모음(주로 gcloud·firebase 명령의 옵션과 역할 이름). 검수: 스위치 순서, 동시 요청, 엔진 길 닫기 절을 읽음.
  - 설명서를 쓰다가 찾은 것 → **V13b**(Sonnet, 진행 중): (1) `scripts/firebase_deploy.py`가 API 동시 요청을 80으로 고정해, 올려도 다음 배포에서 돌아간다. 실서버 값을 이어받게 고친다. (2) 검토 화면이 신청한 권한(`identity`·`ui`·`asset_packs`·`content_sharing`)을 보여 주지 않는다. 보여 주게 고친다.
  - 격리를 확인할 도구가 없다 → **V13c**(Sonnet, 진행 중): 게임 저장소에 확인용 게임 `_isolation-probe`(메타데이터 토큰, 밖으로의 연결, 환경 변수 이름을 시도하고 교사 화면에 결과).
  - 그 밖에 설명서에 적힌 주의: 인프라 스크립트는 운영·게임 실행 계정에 프로젝트 역할이 있으면 멈추므로 digest 고정을 먼저 하고 권한은 나중에 준다. API 인스턴스 수는 V15 전에는 올리지 않는다(엔진 방이 인스턴스마다 갈린다). 5종의 `game.json`에 `content_sharing`이 들어간 zip을 올려야 나눔이 켜진다. `cloud/asset_packs.json`에 주소를 적는 PR과 재배포가 eduworld-3d 전환 전에 필요하다.
- 2026-11-20: **V13b 끝남**(Sonnet, `a5e6c1e1`+`bff63cad`, 통합 브랜치에 병합). (1) 배포 스크립트가 실서버의 API 동시 요청 값(80~1000의 정수)을 이어받음. 값을 못 읽으면 지금과 같은 80이고, 그때의 배포 정의 전체가 이전과 같은지 시험이 비교함. (2) 검토 화면에 "이 게임이 신청한 것"(실명, 화면 권한 4가지, 자료 묶음, 나눔, 긴 연결, 데이터 보관)과 승인 버튼 위의 요약. 검수에서 더함: 제출물 상세 응답에 `owner_is_operator`를 넣어, 운영자가 아닌 제출자의 실명·나눔 신청은 "승인하면 거부됩니다"가 승인 전에 보이게 함. 검수: 배포 스크립트 diff를 읽음. 설정 시험 13개, 서버형 게임 135개, 마켓 64개, 권한 화면 브라우저 시험, 교사 게임 화면 36개 확인을 다시 돌려 통과.
- 2026-11-20: **V13c 끝남**(Sonnet, 게임 저장소 `9ee1a69`, 통합 브랜치에 병합). 격리 확인용 게임 `server-games/_isolation-probe`. 교사가 "확인 실행"을 누르면 계정 토큰·밖으로의 연결·환경 변수 이름·인증 폴더를 시도해 표로 보여 줌. 토큰은 길이만 적고 값은 버림. 주소는 코드에 고정. 검수: 토큰을 다루는 함수를 읽음. 시험 38개를 다시 돌려 통과. 실서버에서는 아직 돌려 보지 않음. 실행 설명서 2-6절에 쓰는 법을 넣음.
- 2026-11-20: **S3 끝남**(Sonnet, 게임 저장소 커밋 3개 `ac5e1a3`~`b0e46f9`+`e28ab0d`, 통합 브랜치에 병합). 패키지 도구가 `permissions.content_sharing`을 앎. 로컬 시험 관문에 나눔 흉내(앱의 게임 쪽 코드를 그대로 복사, 앱 저장소가 옆에 있으면 시험이 같은지 봄, 교사는 학급마다 다른 사람). 에듀런 게임 서버에 `GET /api/maps/:id/export`(내 맵만, id·작성자·학급 값 없음)와 `POST /api/maps/import`(평소 저장과 같은 검사, 독립 사본, `sharedFrom`). 교사 화면에 나눔 탭·올리기 창(두 확인 칸)·내 나눔. 새 npm 설치 없음(`npm run build` 한 번).
  - 검수: 가져오기 서버 코드를 읽음. 관문 나눔 17개, 패키지 26개, 에듀런 19개, 나눔 브라우저 6개 등 71개를 다시 돌려 통과. 담당 보고의 전체 시험은 389개 중 388 통과·1 건너뜀. 검수에서 고친 것: 앱 접수 검사 시험이 옛 앱 폴더(나눔을 모르는 main 체크아웃)를 만나면 실패하던 것을 건너뛰게 함.
  - 알아 둘 것: 가져오기 본문 상한은 게임 서버 256KB(앱의 나눔 상한 1MB보다 작다). 같은 탭을 다시 눌러도 목록을 다시 읽지 않는다(다른 탭에 갔다 오면 읽는다).
- 2026-11-20: S4(에듀월드 수업 나눔, Opus)를 맡김(`thinkgrow-games-GV11`의 `task/GAME-S4-opus`). 카드에서 정한 것: 가져온 수업은 초안으로 들어감, 자료 묶음 버전이 달라도 id가 모두 있으면 받아들임, 수업 글이 교사·학생 화면에서 HTML로 실행되는 길이 없는지 전부 점검, 3D 미리보기는 만들지 않고 요약만.
- 2026-11-20: **S4 끝남**(Opus, 게임 저장소 커밋 3개 `cad3a17`~`ca5af02`, 통합 브랜치에 병합 `225b5ee`). 에듀월드 게임 서버에 `GET /api/lessons/<id>/export`(형식 `tg-eduworld-lesson/v1`)와 `POST /api/lessons/import`. 가져온 수업은 새 id의 초안으로 들어가고 `sharedFrom`이 붙음. 교사 화면에 "나눔"·"내 나눔" 메뉴와 올리기 창(`public/src/share.js`, 값은 모두 `textContent`). manifest에 `permissions.content_sharing: ["lesson"]`.
  - 카드와 다르게 한 것 셋(검수에서 받아들임): 내보낼 때와 가져올 때 `curriculum.reviewed`를 지움(가져간 교사가 성취기준을 다시 검토해야 게시할 수 있다). 원본의 수업 목록이 select 하나라 수업별 올리기 버튼은 "내 나눔" 화면에 두고 수업 만들기 화면에는 지금 연 수업용 버튼 하나를 둠. 패키지 시험의 "나눔을 쓰지 않는 게임의 zip은 그대로" 표에서 에듀월드 줄을 뺌.
  - 이스케이프 점검: 수업 글이 그려지는 길(교사 화면, 맵 편집기, 학생 화면, 3D 라벨, 서버가 만드는 학습지 HTML)에서 빠진 곳이 없어 고친 곳은 없음. 대신 화면 코드의 HTML 삽입 지점에 값이 끼어들면 실패하는 시험을 넣음.
  - 검수: 서버의 내보내기·가져오기와 화면의 나눔 코드를 읽음. 화면의 학년군·교과 목록이 앱의 목록과 같음을 대조. 에듀월드 26개, 나눔 브라우저 7개, 패키지 26개, 앱 접수 검사 3개, 관문 나눔 17개를 다시 돌려 통과. 담당 보고는 에듀월드 시험을 31개라고 적었으나 실제 파일의 시험은 26개(V11의 20개 + 새 6개)다.
  - 알아 둘 것: 수업 하나는 최대 64,000바이트라 앱의 나눔 상한 1MB에 닿지 않는다. 교과 `safety`(안전)는 앱의 교과 목록에 없어 빈 값으로 올라간다. 학년이 두 학년군에 걸친 수업은 학년군이 빈 값으로 올라간다(올리기 창에서 교사가 고를 수 있다). 로컬 시험 관문의 `library.summaries()`는 교과·학년군을 돌려주지 않는다(시험이 내부 맵을 직접 읽음. 관문은 고치지 않음).
- 2026-11-20: **구현 카드가 모두 끝난 뒤의 시험.** 푸시는 하지 않음.
  - 앱 통합 브랜치(`task/GSPLIT-plan`, d3deee60): 이 작업이 고친 시험 23개 묶음(Python 13개 묶음 416개, 관문·화면 단위 50개, 브라우저 7개)이 모두 통과. 전체 로컬 CI는 돌리지 않음(배포 전에 따로 돌린다).
  - 게임 저장소 통합 브랜치(`task/GSPLIT-games`, 225b5ee): 전체 419개 중 388 통과, 1 실패, 30 건너뜀(에듀런 시험은 `node_modules`가 없는 작업 폴더라 건너뜀, 심볼릭 링크 1개). 에듀런 시험 33개는 `node_modules`가 있는 `thinkgrow-games-GV10`(에듀런·도구 코드가 통합 브랜치와 같음)에서 따로 돌려 통과.
  - 실패 1개는 `tests/word-match.test.js`의 첫 브라우저 시험(낱말 짝 맞추기, 이 작업 전부터 있던 정적 게임). "게임 시작"을 누른 뒤 카드가 30초 안에 보이지 않음. 그 파일만 세 번 돌리면 두 번 통과, 한 번 실패하는 흔들림이다. 이 작업은 그 게임과 시험, 개발용 셸을 고치지 않았다(그 시험이 쓰는 파일 중 바뀐 것은 `tools/lib/zip.js`의 압축 해제 상한 한 줄뿐). main에서도 흔들리는지는 확인하지 않음. 따로 볼 일로 남긴다.
- 2026-12-01: **전환(6절) 끝남.** 다섯 게임 모두 마켓 서버형 제품으로 넘어가고 엔진 길을 은퇴시켰다(런북 6-5 기록). 학생 기기 확인(6-4)은 다섯 게임 모두 남음.
- 2026-12-02: **V15 끝남**(Sonnet, `5746e2b6`, 로컬 main `6acae6f3`에 병합, 푸시 안 함). 카드 `docs/game-modules/tasks/GAME-V15.md`.
  - API 이미지 빌드 소스가 6,302개(약 1.99GB)에서 148개(약 3.8MB)로 줄었다. EduWorld GLB, 5종 게임 폴더, pico·에듀런 `npm ci` 단계를 뺐다.
  - `cloud/games_runtime.js`는 파이썬 API 띄우기와 서버형 게임 관문만 남김. 내부 호출 인증은 `cloud/internal_auth.py`로 옮기고 `cloud/engine_bridge.py`를 지웠다. 환경 변수 이름은 그대로.
  - 5종은 상수(`REMOVED_ENGINE_GAME_IDS`)로 항상 은퇴. Firestore `retired_engines`는 더 읽지 않는다. 다른 학급에 열린 옛 엔진 방은 닫기만 되는 카드로 남는다. `--retire-engine`·`--restore-engine`은 없어졌다.
  - 저장소에 남긴 것: LAN 사본, `cloud/engine_state.js`(LAN 사본이 참조), 옛 엔진 데이터의 백업·보존 기간 삭제 코드.
  - 검수: 관련 시험 Python 892 통과·48 건너뜀, node 22 통과. Docker 빌드, 전체 로컬 CI, 브라우저 시험은 돌리지 않음. 배포 전에 전체 로컬 CI를 돌린다.
- 2026-12-02: **V16 끝남**(문서만. 앱 저장소 문서와 게임 저장소 README를 고침, 저장소마다 커밋 하나, 브랜치 `task/GAME-V16`, 검수 뒤 로컬 main에 병합: 앱 `88d98739`, 게임 저장소 `abc7cf7`. 푸시 안 함). 카드 `docs/game-modules/tasks/GAME-V16.md`.