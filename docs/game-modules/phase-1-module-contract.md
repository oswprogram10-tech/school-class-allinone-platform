# 생각쑥쑥 게임 모듈화 1단계: 모듈 규격과 보안 설계서 (Module Contract & Security Architecture)

> Historical contract snapshot. The original `single-active-class-per-engine` rule below was superseded by the 2026-10-21 per-class engine/session implementation; see `docs/online-gap-implementation-plan-2026-10-20.md` for current state and remaining live validation gates.

- **문서 버전**: 1.0.0
- **작성 일시**: 2026-10-16
- **문서 위치**: `docs/game-modules/phase-1-module-contract.md`
- **목적**: 기존 게임(골목 8번, 도넛 카운티, 피코 파크, 미니게임)의 100% 하위 호환성을 보장하면서, 새로운 교육용 게임을 안전하고 표준화된 플러그인 형태로 추가·실행·관리할 수 있는 모듈 계약(Contract) 및 보안 아키텍처를 정의한다.
- **원칙 확인**: 본 문서는 **설계 규격서**이며, 1단계에서는 기존 소스코드에 대한 변경을 일절 수행하지 않는다.

---

## 1. 모듈 명세서 (`manifest.json`) 규격

모든 게임 모듈은 패키지 최상위 루트 디렉터리에 JSON 형식의 `manifest.json` 파일을 반드시 포함해야 한다.

```json
{
  "$schema": "https://antigravity.classroom/schemas/game-manifest-v1.json",
  "schema_version": "1.0",
  "id": "edu-math-runner",
  "name": "수학 런닝 어드벤처",
  "version": "1.0.0",
  "author": "한국교육개발연구회",
  "description": "달리면서 분수와 소수 사칙연산을 빠르게 해결하는 2D 횡스크롤 러닝 게임",
  "category": "수학",
  "runtime": {
    "type": "node_builtin",
    "entry_file": "server.js",
    "min_node_version": ">=22.5.0",
    "bundled_dependencies": true
  },
  "endpoints": {
    "teacher": "/teacher/",
    "student": "/student/",
    "studio": null,
    "health": "/api/health"
  },
  "transports": ["http", "websocket"],
  "permissions": {
    "scope_required": true,
    "allowed_roles": ["teacher", "student"]
  },
  "storage": {
    "persists_data": true,
    "data_dir": "data/",
    "backup_supported": true
  }
}
```

### 1.1 필드별 상세 명세

| 필드명 | 타입 | 필수 | 설명 및 유효성 검증 규칙 |
|---|---|---|---|
| `schema_version` | String | 필수 | manifest 규격 버전 (현재 `"1.0"`) |
| `id` | String | 필수 | 고유 모듈 식별자. 영문 소문자, 숫자, 하이픈만 허용 (`^[a-z0-9][a-z0-9-]{2,31}$`). 시스템 예약어(`admin`, `api`, `system`, `vote`, `static`, `games`, `play`, `null`) 사용 불가 |
| `name` | String | 필수 | 교사 관제실 및 학생 화면에 표시될 게임 명칭 (1~50자) |
| `version` | String | 필수 | Semantic Versioning (`MAJOR.MINOR.PATCH`, e.g. `"1.2.0"`) |
| `author` | String | 필수 | 모듈 제작자, 교사 또는 개발 기관명 (1~50자) |
| `description` | String | 필수 | 게임의 학습 목표 및 간단한 플레이 설명 (최대 500자) |
| `category` | String | 선택 | 교과 및 영역 분류 (`"수학"`, `"국어"`, `"과학"`, `"사회"`, `"협동"`, `"기타"`) |
| `runtime.type` | String | 필수 | 런타임 유형 (`"static"`, `"node_builtin"`, `"node_packaged"`). 상세는 2장 참조 |
| `runtime.entry_file`| String | 필수 | 진입 파일 상대경로 (`"index.html"` 또는 `"server.js"`). 경로 탈출(`..`) 불가 |
| `runtime.min_node_version` | String | 조건부 | Node 런타임 필요 시 최소 버전 명시 (생각쑥쑥 3.0 영속성 기준 `">=22.5.0"`) |
| `runtime.bundled_dependencies` | Boolean | 필수 | 외부 인터넷 없이 오프라인 실행 가능한 번들 패키지 여부 (반드시 `true`) |
| `endpoints.teacher` | String 또는 null | 선택 | 교사용 대시보드 진입 상대 경로 (예: `"/teacher/"`, `"/dashboard"`). 교사용 화면이 없는 정적 미니게임은 `null` 허용 |
| `endpoints.student` | String | 필수 | 학생 플레이 진입 상대 경로 (예: `"/student/"`, `"/index.html"`). 필수 항목 |
| `endpoints.studio` | String | 선택 | 교사용 맵/퀴즈 편집 스튜디오 경로 (없을 경우 `null`) |
| `endpoints.health` | String | 필수 | 준비 상태(Readiness) 및 생존(Liveness) 확인 경로 (기본값 `"/api/health"`, 정적은 생략 가능) |
| `transports` | Array | 필수 | 게이트웨이가 중계해야 할 통신 방식 화이트리스트 (`["http"]`, `["websocket"]`, `["sse"]` 조합) |
| `permissions.scope_required` | Boolean | 필수 | 학급 격리 모드 필수 여부 (true인 경우 담당 학급 지정 없이 실행 불가) |
| `permissions.allowed_roles` | Array | 필수 | 접근 가능한 역할 목록 (`["teacher"]` 또는 `["teacher", "student"]`) |
| `storage.persists_data` | Boolean | 필수 | 모듈 자체 영속 데이터(점수, 설정 등) 저장 여부 |
| `storage.data_dir` | String | 선택 | 데이터 저장 상대 경로 (기본값 `"data/"`) |
| `storage.backup_supported` | Boolean | 필수 | SQLite 또는 JSON 기반 데이터 백업 추출 지원 여부 |

---

## 2. 정적 게임과 서버형 게임의 구분 및 관리 모델

모듈의 성격에 따라 리소스 사용량, 프로세스 수명주기, 포트 요구사항이 근본적으로 다르므로, 런타임 모델을 이원화하여 관리한다.

```
+---------------------------------------------------------------------------------------+
|                                모듈 런타임 관리 인터페이스 (IGameModule)               |
+---------------------------------------------------------------------------------------+
                     |                                                 |
                     v                                                 v
+-------------------------------------------+     +-------------------------------------------+
|          정적 웹 모듈 (StaticModule)       |     |         서버형 모듈 (ProcessModule)       |
+-------------------------------------------+     +-------------------------------------------+
| - 별도 백엔드 프로세스 없음 (Node/Py 미사용) |     | - 독립 자식 프로세스 실행 (Node.js/Python)|
| - 메인 서버가 정적 파일 직접 서빙         |     | - OS Job Object로 자식 수명주기 소유      |
| - 포트 바인딩 불필요 (메인 포트 공유)      |     | - 로컬 루프백(127.0.0.1) 격리 포트 바인딩 |
| - 클라이언트 SDK(game_sdk.js) 통신        |     | - 게이트웨이가 WS/SSE/HTTP 역방향 프록시   |
| - 예: 분수 블리츠, 어휘 매칭              |     | - 예: 8번 골목, 도넛 카운티, 피코 파크    |
+-------------------------------------------+     +-------------------------------------------+
```

### 2.1 정적 웹 모듈 (`runtime.type == "static"`)
1. **실행 특성**:
   - 백엔드 프로세스를 생성하지 않음.
   - 메인 웹 서버가 해당 모듈 디렉터리의 정적 에셋(`.html`, `.js`, `.css`, 미디어)을 게이트웨이 경로(`/play/<id>/...`)로 안전하게 직접 서빙.
2. **포트 관리**:
   - 추가 포트 점유가 전혀 없음. 포트 충돌 위험 0.
3. **학생 식별 및 통신**:
   - 표준 클라이언트 SDK([`game_sdk.js`](../../게임_서버/game_sdk.js))를 사용.
   - 학생 이름/식별자는 URL 쿼리 파라미터(`?student_id=...&student_name=...`) 또는 `window.parent.postMessage`로 전달.
   - 점수 제출은 메인 서버의 `/api/game/score` REST API로 전송되어 메인 순위표에 기록.
4. **준비 상태 확인**:
   - `index.html` 파일 존재 여부 및 문법 무결성 확인 즉시 'healthy' 판정.
5. **웹 출처(Origin) 및 iframe 샌드박스 격리**:
   - 동일 출처(`localhost:8000`)에서 서빙되는 정적 게임 코드가 메인 앱의 세션 토큰, 쿠키, LocalStorage, 학생 답안 평가 DB에 무단 접근하거나 상위 창(`window.parent`)의 DOM을 조작하는 것을 방지하기 위해 다음 3중 웹 샌드박스를 강제한다:
     - **(1) iframe Sandbox 속성 강제**: 정적 게임을 임베드하는 모든 `<iframe>` 요소에 `sandbox="allow-scripts allow-forms"`를 적용하며, **`allow-same-origin` 속성을 의도적으로 배제(Omit)**한다. 이로써 브라우저는 해당 프레임을 불투명 고유 출처(Opaque Origin: `null`)로 취급하여 상위 프레임 DOM 접근 및 메인 출처 스토리지 접근을 브라우저 보안 경계 차원에서 완전히 차단한다.
     - **(2) CSP HTTP 헤더 강제**: 정적 게임 서빙 응답에 `Content-Security-Policy: sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'` 헤더를 강제하여, 새 창/새 탭에서 직접 열리더라도 동일 샌드박스가 강제되도록 보장한다.
     - **(3) 불투명 출처(Opaque Origin: null) 환경에서의 안전한 postMessage 양방향 검증 규칙**:
       `allow-same-origin`이 배제된 샌드박스 iframe은 브라우저에서 출처가 불투명 문자열(`"null"`)로 보고되므로, 단순 `event.origin` 비교만으로는 발신 프레임을 식별하거나 다른 프레임의 위조를 방어할 수 없다. 따라서 부모 창과 게임 iframe 간의 통신은 다음 4대 검증 규칙을 강제한다:
       1. **정확한 창 참조 검증 (`event.source`)**: 부모 창은 메시지 수신 시 `event.source === gameIframeElement.contentWindow`를 필수로 검증하여, 오직 현재 임베드된 대상 게임 창에서 송신된 메시지만 수락한다.
       2. **세션별 암호학적 Nonce 검증**: 부모 창이 게임을 로드할 때 세션 고유의 1회용 난수(`session_nonce`, 32바이트 crypto hex)를 생성하여 iframe URL 파라미터(`?nonce=...`)로 주입하고, 게임 클라이언트가 전송하는 모든 메시지에 해당 `nonce`를 첨부하도록 강제한다. 부모 창은 수신된 `nonce`가 현재 활성 세션의 난수와 일치하지 않으면 즉시 폐기한다.
       3. **엄격한 메시지 타입 및 구조화 스키마 검증**:
          수신 메시지는 반드시 정형화된 JSON 객체여야 하며 스키마를 만족해야 한다:
          `{ "type": "CLASSROOM_GAME_EVENT", "game_id": "<module-id>", "action": "SUBMIT_SCORE" | "READY", "nonce": "<session_nonce>", "payload": { ... } }`
          임의의 문자열, 스키마에 정의되지 않은 `action`, 유효 점수 범위를 벗어난 페이로드는 즉시 거부된다.
       4. **최소 권한 데이터 하향 전달**: 부모 창에서 게임 iframe으로 학생 정보(`student_id`, `student_name`)를 전달할 때는 타겟 오리진을 `*`(불투명 출처 대상)로 전송하되, 전달 데이터는 식별용 읽기 전용 정보로 최소화하고 메인 앱의 세션 토큰이나 비밀값은 일절 포함하지 않는다.

### 2.2 서버형 모듈 (`runtime.type in ["node_builtin", "node_packaged"]`)
1. **실행 특성**:
   - 모듈 전용 디렉터리에서 `node server.js` 프로세스를 `subprocess.Popen`으로 격리 기동.
   - `node_builtin`: Node.js 순수 내장 모듈(`http`, `fs`, `crypto`, `os` 등)만 사용하는 무설치 경량 서버.
   - `node_packaged`: `package.json` 및 사전 번들링된 `node_modules`를 포함하는 확장 서버.
2. **프로세스 소유권 및 안전 종료**:
   - Windows Job Object(`WindowsChildren`)에 등록하여 부모 프로세스 종료 시 자식 프로세스가 고아(orphan)로 남지 않고 100% 함께 종료됨.
   - 시스템 내 다른 프로세스를 임의로 `kill`하지 않으며, 오직 자신이 생성한 `Popen` 객체만 관리.
3. **포트 할당 전략 (하이브리드 바인딩)**:
   - 외부 인터페이스(`0.0.0.0`) 바인딩 금지, 오직 **로컬 루프백(`127.0.0.1`) 바인딩**만 허용 (Windows 방화벽 경고 방지).
   - 레거시 게임은 하위 호환성을 위해 고정 포트(8080, 3000, 5000)를 기본 유지.
   - 신규 모듈은 런타임이 미사용 루프백 포트를 동적으로 탐색하여 환경변수(`PORT`, `CLASSROOM_GAME_PORT`)로 주입.
4. **준비 상태 확인 (Readiness Check)**:
   - 프로세스 기동 후 최대 5초간 `http://127.0.0.1:<port><health_path>`로 헬스체크 폴링(0.08초 간격).
   - 헬스 응답에 올바른 `gameId`와 `instance` 토큰이 반환되어야만 최종 'healthy' 상태로 전환하고 트래픽 개방.

---

## 3. 패키지 검증 및 보안 검사 정책

교사가 외부에서 모듈을 들여올 때 악성 스크립트 실행, 파일 시스템 파괴, DoS 공격을 방지하기 위한 엄격한 6단계 검증 파이프라인을 구축한다.

```
[외부 패키지 파일 (.zip)]
           |
           v
  [1단계: 파일 컨테이너 검사]  --> 크기 50MB 초과, 비정상 MIME, 손상된 헤더 거부
           |
           v
  [2단계: 압축 해제 안전성 검사] --> Zip Slip (.. 경로), 심볼릭 링크, 압축 폭탄 거부
           |
           v
  [3단계: 파일 형식 화이트리스트] --> .exe, .dll, .bat, .cmd, .ps1, .vbs 등 실행 바이너리 거부
           |
           v
  [4단계: Manifest 무결성 검증]  --> 스키마 적합성, 필수 필드 누락, ID 규칙 위반 거부
           |
           v
  [5단계: 오프라인 완전성 검증]  --> 외부 CDN 링크 스캔, 미번들 npm 의존성 존재 거부
           |
           v
  [6단계: 서명 및 출처 검증]    --> 신뢰 등급(공식 인증 vs 교사 직접 등록) 평가
           |
           v
[격리 설치 완료: 서버/installed_modules/<id>/]
```

### 3.1 컨테이너 및 압축 폭탄(Zip Bomb) 방지
- **최대 패키지 용량**: 압축 파일 50MB 이하.
- **최대 압축 해제 용량**: 200MB 이하 (압축 해제 비율 10:1 이상 시 즉시 중단).
- **최대 파일 수**: 패키지 당 1,000개 파일 이하.

### 3.2 경로 탈출 (Zip Slip) 및 링크 변조 차단
- 압축 해제 대상 경로에 `..`, 드라이브 문자(`C:`), 절대경로(`/`, `\`)가 포함된 엔트리는 즉시 거부하고 설치 중단.
- Windows 예약 디바이스 파일명(`CON`, `PRN`, `AUX`, `NUL`, `COM1~9`, `LPT1~9`) 거부.
- 심볼릭 링크(symlink) 및 하드 링크(hard link) 엔트리 일체 거부 (시스템 파일 참조 우회 방지).

### 3.3 실행 파일 화이트리스트 검사 및 한계
패키지 내부에는 웹 및 Node.js 런타임에 필요한 파일만 허용되며, 네이티브 실행 파일이나 셸 스크립트는 포함될 수 없다.
- **허용 확장자**: `.html`, `.css`, `.js`, `.mjs`, `.json`, `.png`, `.jpg`, `.jpeg`, `.gif`, `.svg`, `.webp`, `.ico`, `.mp3`, `.wav`, `.ogg`, `.woff`, `.woff2`, `.ttf`, `.glb`, `.gltf`, `.md`, `.txt`
- **절대 거부 확장자**: `.exe`, `.dll`, `.so`, `.dylib`, `.bat`, `.cmd`, `.ps1`, `.vbs`, `.sh`, `.bin`, `.msi`, `.pif`, `.scr`, `.jar`
- **보안 한계 인식**: 파일 확장자 검사(`.js` 허용)는 네이티브 바이너리(`.exe`)의 직접 유입만 차단할 뿐, Node.js 코드 내부의 `fs`, `child_process`, `net` API 호출을 통한 시스템 접근을 차단할 수 없다. 따라서 확장자 검사만으로는 안전한 격리를 보장할 수 없으며, 반드시 아래의 **3.5절 권한 분리** 및 **3.6절 실행 샌드박스**가 강제되어야 한다.

### 3.4 오프라인 학교망(폐쇄망) 지원 검증
- **런타임 인터넷 다운로드 금지**: `package.json`이 있는 경우, 런타임 시점에 `npm install`을 수행하지 않는다. 모든 필수 패키지는 `node_modules/` 폴더 내에 이미 포함(vendored)되어 있어야 한다.
- **외부 CDN 참조 경고/차단**: HTML/JS 파일 내에 `http://` 또는 `https://`로 시작하는 외부 CDN 스크립트(`<script src="https://cdn...">`)가 포함된 경우 오프라인 교실에서 동작하지 않으므로 검증 경고를 출력한다.

### 3.5 미서명 서버형 코드의 원천 차단 및 인가 정책
Node.js 공식 문서([Permissions API](https://nodejs.org/docs/latest-v22.x/api/permissions.html))에 명시된 바와 같이, Node.js 권한 모델은 악성 코드에 대한 보안 보장(Security Boundary)을 제공하지 않는다. 또한 Windows Job Object([Microsoft Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects))는 CPU, 메모리, 프로세스 수명주기 등 자원 관리 기능만 제공할 뿐, 파일 접근 권한(DACL/Token) 격리 자체를 대신하지 못한다.

교사 데스크톱 PC(단일 Windows 계정) 환경에서는 별도의 격리된 저권한 OS 계정이나 가상화 샌드박스를 동적으로 안전하게 생성하기 어렵다. 따라서 **별도의 OS 저권한 계정·컨테이너 격리를 제공하지 못하는 표준 환경에서는 미서명 서버형 코드의 실행을 웹 UI와 CLI를 불문하고 시스템 전체에서 원천 차단(불허)**한다:

1. **실행 가능한 모듈 범위 (엄격한 화이트리스트)**:
   - **(1) 정적 웹 모듈 (`runtime.type == "static"`)**:
     - 파일 화이트리스트 및 압축 검증 통과 시 교사 웹 UI에서 자유롭게 설치·실행 허용.
     - 정적 모듈은 OS 시스템 호출이 불가능하며, 2.1절에 정의된 **불투명 출처(Opaque Origin) `iframe sandbox`**를 통해 메인 앱과 완전히 격리됨.
   - **(2) 사전 검증된 내장 레거시 서버형 게임 (`built-in`)**:
     - 생각쑥쑥 저장소에 기본 탑재되어 코드 감사를 완료한 3대 게임(`alley8`, `donut`, `pico`)만 서버 프로세스 실행 허용.
   - **(3) 공인 디지털 서명 패키지 (`verified signature`)**:
     - 교육청 또는 공인 검증 기관의 개인키로 생성되고 신뢰할 수 있는 Ed25519 공개키로 서명 검증을 통과한 서버형 패키지만 설치·실행 허용.
2. **미서명 / 비인가 서버형 모듈 (`node_builtin`, `node_packaged`)의 처리**:
   - **실행 원천 차단**: 서명이 없거나 자체 서명된 외부 서버형 코드는 단순 경고 확인이나 로컬 등록으로도 **실행을 절대 허용하지 않음**.
   - **사유**: 실행 권한을 부여하는 순간 교사 PC 전체 파일 시스템, 학생 성적 DB, 네트워크 자원에 제한 없는 침해가 발생할 수 있기 때문임.

### 3.6 공인 서버형 모듈의 심층 방어 (Defense-in-Depth Execution Safeguards)
공인 디지털 서명 검증을 통과한 신뢰 서버형 모듈이라 하더라도, 예기치 않은 버그나 종속성 취약점으로부터 시스템을 보호하기 위해 다음 **심층 방어 장치**를 상시 강제한다:

1. **환경변수 전면 스트리핑 (Environment Stripping)**:
   - 부모(메인 서버)의 환경변수를 무차별 상속하지 않고 전면 초기화.
   - 오직 사전에 승인된 화이트리스트 변수만 선별 주입:
     - `PORT`, `CLASSROOM_GAME_PORT`: 할당된 단일 로컬 루프백(`127.0.0.1`) 포트 번호
     - `CLASSROOM_GAME_ID`: 모듈 고유 식별자 (`manifest.id`)
     - `CLASSROOM_GAME_INSTANCE`: 런타임 수명주기 인스턴스 고유 ID
     - `CLASSROOM_GAME_SCOPE`: 바인딩된 학급 격리 식별자 정보
     - `CLASSROOM_GAME_DATA_DIR`: 모듈 전용 데이터 영속 저장 디렉터리 경로 (`서버/data/modules/<module-id>/`, 5.1절 명세와 100% 일치)
     - `CLASSROOM_INSTANCE_TOKEN`: 게이트웨이-모듈 간 내부 경유 검증용 일회용 보안 난수 토큰 (4.2절 참조)
     - 최소 필수 OS 변수: `PATH`, `SYSTEMROOT`, `TEMP` (Windows 서브프로세스 실행에 필수적인 시스템 환경변수만 허용)
   - `CLASSROOM_AUTH_SECRET`, DB 접근 암호/파일 경로, 메인 서버 세션 서명 키 등 메인 시스템의 모든 기밀 환경변수는 원천 배제하여 하위 프로세스로의 유출을 100% 차단.
2. **네트워크 바인딩 격리**:
   - `0.0.0.0`(모든 네트워크 인터페이스) 리슨을 금지하고, 오직 **로컬 루프백(`127.0.0.1`)의 할당된 단일 포트**만 바인딩 허용.
   - 게이트웨이의 내부 검증 토큰(`X-Classroom-Internal-Token`) 및 로컬 루프백 격리를 통해 외부 학생/교사 트래픽의 엔진 직통 접근을 원천 차단.
3. **작업 디렉터리(`cwd`) 고정**:
   - 자식 프로세스의 작업 디렉터리는 오직 해당 모듈 디렉터리(`서버/installed_modules/<module-id>/`)로 엄격히 고정.
4. **Windows Job Object 기반 자원 관리 및 고아 프로세스 차단**:
   - `JOB_OBJECT_LIMIT_PROCESS_MEMORY`: 프로세스당 최대 커밋 메모리 상한(예: 256MB)을 강제하여 메모리 고갈 DoS 방지.
   - `JOB_OBJECT_LIMIT_ACTIVE_PROCESS`: 생성 가능한 최대 자식 프로세스 수(예: 2개) 제한으로 프로세스 포크 폭탄(Fork Bomb) 차단.
   - `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`: 부모 서버 종료 시 모든 자식 프로세스를 OS 차원에서 100% 강제 회수하여 프로세스 누수 방지. (단, 이 메커니즘은 자원 및 프로세스 트리 제어 도구이며 파일 권한 격리를 대신하지 않음을 명시)

---

## 4. 권한·학급 분리·게이트웨이 경로 정책

### 4.1 라우팅 주소 체계
모든 모듈은 메인 서버의 단일 포트(8000)를 통해 역방향 프록시된다.
- **기본 프록시 경로**: `/play/<module-id>/<relative-path>`
- 예시:
  - 교사 화면: `/play/edu-math-runner/teacher/`
  - 학생 화면: `/play/edu-math-runner/student/`
  - 에디터 화면: `/play/edu-math-runner/studio`

### 4.2 권한 및 세션 검증 (게이트웨이 파이프라인)
1. **클라이언트 제공 헤더 불신**: 클라이언트가 전송한 `X-Classroom-Vote-Role` 등 임의의 헤더는 권한 판정에 일절 사용하지 않는다. 오직 서버가 암호화 서명한 `classroom_teacher` 및 `classroom_student` HTTP-Only 세션 쿠키만 신뢰한다.
2. **교사 전용 경로 차단**:
   - `endpoints.teacher` 및 `endpoints.studio`에 대한 요청은 `has_session('teacher')` 또는 루프백 로컬 교사(`local_teacher()`)만 허용한다.
   - 학생 세션 또는 비인가 클라이언트가 해당 경로에 접근 시 `403 Forbidden`을 즉시 반환하며 엔진에 전달하지 않는다.
3. **학급 격리 모드 (`single-active-class-per-engine`)**:
   - `game_runtime_scopes`에 학급이 바인딩된 경우, 해당 학급의 활성 소속 학생(`class_id == scope.class_id`) 및 담당 교사(`teacher_id == scope.teacher_id`)만 접속 허용.
   - 타 학급 학생 접근 시 `403 Forbidden ("담당 학급 학생만 참여할 수 있습니다.")` 반환.
4. **게이트웨이 전담 종단 검증 및 인스턴스 전용 토큰 (`CLASSROOM_INSTANCE_TOKEN`) 체계**:
   - **인증 및 인가 책임의 전담 종단 (Gateway-Terminated Authorization)**:
     세션 쿠키 검증, 교사 전용 경로 인가, 학급 격리(`game_runtime_scopes`), 역할 일치 여부 등 모든 보안 정책은 **메인 게이트웨이 파이프라인에서 100% 종단 검증(Enforce & Terminate)**한다. 게이트웨이를 통과하지 못한 비인가 요청은 루프백 엔진으로 아예 전달되지 않는다.
   - **서버 마스터 키 비공개 원칙**:
     메인 서버의 마스터 비밀키(`CLASSROOM_AUTH_SECRET`)는 자식 프로세스로 절대 전달되지 않는다 (3.6절 환경변수 차단 원칙 준수).
   - **내부 경유 검증 (Internal Loopback Authentication)**:
     - 런타임은 모듈 기동 시 자식 프로세스별로 32바이트 일회용 보안 난수(`CLASSROOM_INSTANCE_TOKEN`)를 생성하여 환경변수로 단독 주입한다.
     - 게이트웨이는 인가 검증이 완료된 요청을 루프백 업스트림 엔진으로 프록시할 때 다음 신뢰 헤더를 주입한다:
       - `X-Classroom-Internal-Token: <CLASSROOM_INSTANCE_TOKEN>`
       - `X-Classroom-Role: teacher | student`
       - `X-Classroom-Scope-Class: <class_id>`
       - `X-Classroom-User-Id: <user_id>`
     - 엔진이 직통 포트 접근을 차단하고자 할 경우, 복잡한 HMAC 라이브러리나 마스터 키 공유 없이 `req.headers['x-classroom-internal-token'] === process.env.CLASSROOM_INSTANCE_TOKEN` 단순 상등 비교만으로 게이트웨이 정당 경유 여부를 안전하게 검증할 수 있다.

### 4.3 전송 프로토콜 중계 격리
- **HTTP/REST**: `GET`, `POST`, `HEAD`만 허용. `Transfer-Encoding: chunked` 요청 크기 제한(최대 1MB).
- **WebSocket (101)**: 모듈의 `manifest.json`에 `"websocket"`이 선언된 경우에만 허용. 장기 연결 중에도 주기적(2초) 권한 재검증 수행.
- **SSE (`text/event-stream`)**: 모듈의 `manifest.json`에 `"sse"`가 선언된 경우에만 버퍼링 없이 즉시 플러시(`read1`) 스트리밍.

---

## 5. 데이터 저장·백업·수명주기 책임 분리

실행 코드(Code)와 학생 성취 데이터(Data)의 수명주기를 물리적으로 분리하여, 모듈 삭제나 업데이트 시에도 소중한 교육 데이터가 영구 유실되지 않도록 보장한다.

```
[프로젝트 루트]
  ├── 서버/
  │    ├── installed_modules/          <-- [실행 코드 영역: 모듈 삭제 시 안전하게 제거 가능]
  │    │     └── <module-id>/
  │    │           ├── manifest.json
  │    │           └── server.js
  │    │
  │    └── data/
  │         ├── modules/                <-- [영속 데이터 영역: 모듈이 지워져도 영구 보존]
  │         │     └── <module-id>/
  │         │           ├── storage.sqlite3
  │         │           └── scores.json
  │         │
  │         └── modules_archived/       <-- [제거 시 자동 이동 백업 보관소]
  │               └── <module-id>_20261016_153000/
```

### 5.1 디렉터리 분리 원칙
- **코드 영역**: `서버/installed_modules/<module-id>/` (정적 파일 및 서버 스크립트만 위치)
- **데이터 영역**: `서버/data/modules/<module-id>/` (게임 세션 기록, 점수, 학생 활동 데이터)
- 모듈 프로세스 실행 시 데이터 저장 경로를 환경변수 `CLASSROOM_GAME_DATA_DIR`로 주입하여, 모듈 내부 코드 폴더에 직접 쓰지 않도록 유도.

### 5.2 모듈 업데이트 수명주기
- 이전 버전의 코드 디렉터리를 백업하고 새 버전 코드로 교체.
- 데이터 디렉터리(`서버/data/modules/<module-id>/`)는 그대로 유지되어 기존 플레이 기록과 점수가 보존됨.

### 5.3 모듈 제거(언인스톨) 수명주기
1. **실행 중지**: 프로세스가 실행 중이면 즉시 정상 종료(`SIGTERM` -> `SIGKILL`).
2. **학급 연결 해제**: `game_runtime_scopes`에서 바인딩 해제.
3. **코드 삭제**: `서버/installed_modules/<module-id>/` 디렉터리 안전 삭제.
4. **데이터 아카이빙 (삭제 금지 원칙)**:
   - 교사의 명시적인 "데이터 완전 영구 삭제" 확인이 없는 한, 데이터 폴더는 절대 자동 삭제하지 않음.
   - 데이터 폴더는 `서버/data/modules_archived/<module-id>_<YYYYMMDD_HHMMSS>/`로 안전하게 이동(rename).
   - 교사 화면에서 언제든지 zip 아카이브로 다운로드할 수 있는 내보내기 기능 제공.

---

## 6. 기존 레거시 게임 수용 및 호환성 원칙

기존 3대 서버형 게임과 2대 미니게임은 새 규격에서도 **단 하나의 URL이나 화면 변경 없이 100% 정상 작동**해야 한다.

### 6.1 기본 내장 모듈 (Built-in Legacy Modules) 정의
기존 게임들을 새 모듈 구조에 맞추어 `built-in` 모듈로 선언한다:

1. **8번 골목 (`alley8`)**:
   - `runtime`: `{ "type": "node_builtin", "entry_file": "server.js" }`
   - `port`: `8080` (레거시 고정)
   - `endpoints`: `{ "teacher": "/teacher/", "student": "/student/", "health": "/api/health" }`
   - `transports`: `["http", "websocket"]`
2. **스마트 도넛 카운티 (`donut`)**:
   - `runtime`: `{ "type": "node_builtin", "entry_file": "server.js" }`
   - `port`: `3000` (레거시 고정)
   - `endpoints`: `{ "teacher": "/teacher.html", "student": "/student.html", "health": "/api/health" }`
   - `transports`: `["http", "sse"]`
3. **피코 파크 (`pico`)**:
   - `runtime`: `{ "type": "node_packaged", "entry_file": "server.js" }`
   - `port`: `5000` (레거시 고정)
   - `endpoints`: `{ "teacher": "/dashboard", "student": "/student.html", "studio": "/studio", "health": "/api/health" }`
   - `transports`: `["http", "websocket"]`
4. **미니게임 (`fraction_blitz`, `word_match`)**:
   - `runtime`: `{ "type": "static", "entry_file": "index.html" }`
   - `endpoints`: `{ "teacher": null, "student": "/index.html", "studio": null, "health": null }`
   - `transports`: `["http"]`

### 6.2 불변 호환성 보장 원칙
- **골목 8번**: 교사 관제 화면의 4자리 룸 코드 및 QR 접속 기능 그대로 유지.
- **피코 파크**: 1~6모둠 카드의 개별 QR 및 4자리 고유 참여 코드(`0000`~`9999`) 체계 그대로 유지.
- **도넛 카운티**: 4자리 PIN 및 SSE 실시간 스트림(`/api/stream`) 그대로 유지.
- **레거시 API**:
  - `/api/alley8/*`, `/api/donut/*`, `/api/pico/*`
  - `/api/game/status`, `/api/game/control`, `/api/game/score`
  - 상기 API들은 새 레지스트리를 호출하는 어댑터 래퍼를 통해 완전히 동일한 응답 스펙을 유지.

---

## 7. 익명 투표·룰렛의 독립 프로그램 지위 영구 보존

- **게임 모듈화 대상 제외**:
  `교사용_프로그램/vote/`에 위치한 익명 투표·확률 룰렛은 학급 자치 및 의사결정을 위한 **독립 행정 프로그램**이다.
- **분리 원칙**:
  1. 게임 관제실의 탭 목록이나 게임 선택 상자에 절대 노출하지 않는다.
  2. 게임 레지스트리 스캐너 및 모듈 목록 조회 API(`/api/games/*`)의 스캔 대상에 포함하지 않는다.
  3. 전용 SQLite DB(`서버/data/vote.sqlite3`)와 백업 도구([`서버/vote_ops.py`](../../서버/vote_ops.py)), 런타임([`서버/vote_runtime.py`](../../서버/vote_runtime.py)), 게이트웨이([`서버/vote_gateway.py`](../../서버/vote_gateway.py))의 독립 라우팅(`/vote/*`)을 100% 격리 유지한다.

---

## 8. 미정 사항 및 설계 선택지 (장단점 및 권장안)

임의로 서명 키나 데이터 보유 기간을 하드코딩하지 않고, 향후 운영 환경에 따라 선택할 수 있는 3대 설계 선택지를 제시한다.

### 8.1 선택지 1: 패키지 무결성 및 인가·격리 모델
- **대안 A (무서명 전면 허용 방식 - 보안 취약)**:
  - 장점: 교사가 로컬에서 zip 파일을 자유롭게 만들어 쉽게 추가 가능.
  - 단점: 출처가 불분명한 악성 서버 코드의 침투 및 시스템 침해를 기술적으로 막을 수 없어 학교망 보안상 채택 불가.
- **대안 B (중앙 서명 전면 강제 방식 - 과도한 제약)**:
  - 장점: 교육청 또는 공인 기관의 비대칭 개인키(Ed25519)로 서명된 패키지만 설치 가능하여 보안 완벽.
  - 단점: 학교 교사가 자체 제작한 무해한 정적 웹 퀴즈나 미니게임까지도 중앙 서명을 받아야 하므로 현장 자율성 급감.
- **대안 C (권장 - 유형별 인가 분리 및 안전 격리 모델)**:
  - **정적 웹 모듈 (`static`)**: 일반 교사 웹 UI에서 파일 검증 후 자유롭게 설치 허용 (2.1절 불투명 출처 `iframe sandbox` 내부에서만 실행되므로 메인 앱 데이터 접근 및 OS 시스템 호출 불가).
  - **공식 인증 서버 모듈 (`verified signature`)**: 교육청/검증 기관의 Ed25519 공개키로 서명된 패키지에 한해 교사 웹 UI에서 원클릭 설치 및 실행 허용 (3.6절 심층 방어 적용).
  - **비인가 / 미서명 서버 모듈 (`node_builtin`, `node_packaged`)**: **실행 원천 차단 (UI 및 CLI 불문 불허)**. 별도의 격리된 저권한 OS 계정이나 컨테이너 격리를 보장할 수 없는 표준 데스크톱 환경에서는 악성 코드의 시스템 장악(RCE) 및 파일 시스템 훼손을 기술적으로 방어할 수 없으므로, 단순 경고 확인이나 CLI 수동 등록으로도 실행을 일절 허용하지 않음. 서버형 코드는 오직 코드 감사를 통과한 내장 3종과 공인 서명 패키지만 실행 허용.

### 8.2 선택지 2: 모듈 포트 바인딩 및 할당 전략
- **대안 A (고정 포트 강제 방식)**:
  - 장점: 레거시 구조와 동일하여 구현이 단순.
  - 단점: 여러 모듈이 같은 포트를 요구할 경우 동시 실행 불가, 포트 충돌 빈발.
- **대안 B (완전 동적 임의 포트 할당 방식)**:
  - 장점: 어떤 모듈이든 가용 포트를 받아 다중 실행 가능.
  - 단점: 기존 3대 레거시 게임(골목 8번 8080, 도넛 3000, 피코 5000)의 내부 포트 하드코딩 코드 대규모 수정 필요.
- **대안 C (권장 - 하이브리드 포트 전략)**:
  - **기존 레거시 3종**: 기존 고정 포트(8080, 3000, 5000)를 그대로 유지하여 기존 코드 무수정 호환 보장.
  - **신규 추가 모듈**: 런타임이 `127.0.0.1`의 미사용 동적 포트(예: 8100~8900 대역)를 탐색하여 환경변수 `PORT`로 주입.

### 8.3 선택지 3: 모듈 데이터 보존 및 아카이빙 정책
- **대안 A (영구 보존 원칙)**:
  - 교사가 명시적으로 삭제 버튼을 누르기 전까지 모든 모듈 데이터를 무기한 보존.
- **대안 B (학년도 단위 자동 만료 원칙)**:
  - 매 학년도 말(2월 말일)에 1년 이상 경과된 모듈 세션 데이터를 자동 백업 후 정리.
- **대안 C (권장 - 이중 안전장치 모델)**:
  - 모듈 언인스톨 시 코드는 즉시 삭제하되 데이터는 `data/modules_archived/`로 영구 보존.
  - 교사 화면에서 "보존 데이터 내보내기(ZIP)" 및 "데이터 영구 파기" 버튼을 별도로 제공하여 교사가 최종 결정.

---

## 9. 2단계 구현 진입을 위한 승인 필요 항목

1. **설치 디렉터리 경로 확정**:
   - 신규 모듈 설치 위치를 `서버/installed_modules/`로 확정할 것인가?
2. **선택지 C (유형별 인가 분리 및 미서명 서버 코드 원천 차단 + 하이브리드 포트 + 이중 안전장치 데이터 모델) 채택 여부**:
   - 정적 모듈(불투명 출처 `iframe sandbox` 격리) 및 공식 서명 모듈만 설치 허용, 미서명 서버 모듈은 표준 데스크톱 환경에서 실행 원천 차단(UI/CLI 불문 불허) 승인 여부.
   - 레거시 3종 고정 포트 유지 + 신규 모듈 동적 포트 방식 승인 여부.
3. **코드 수정 없음 확인**:
   - 1단계에서는 기존 소스코드에 대한 변경이 일절 없었으며, 설계 문서만 작성 및 보완되었음을 확인.
