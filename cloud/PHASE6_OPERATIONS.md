# 생각쑥쑥 Firebase 전환 6단계: 운영 출시 준비 및 사전 점검 보고서

> 이 문서는 배포 전 점검 이력이다. 2026-10-17 사용자 승인 후 실제 배포 작업은 `PHASE7_DEPLOYMENT_GATE.md`의 최신 변경 사항과 `DEPLOYMENT_REPORT.md`를 우선한다. 학교 확인은 계정 최초 설정으로 옮겼으며, 이 문서의 전역 미결/미배포 상태는 현재 상태 판정에 사용하지 않는다.

점검일: 2026-10-17  
대상 프로젝트: `thinkgrowing` (Firebase 프로젝트 ID: `schoolclassscorecheck`)  
작업 기준: `cloud/BASELINE.md`, `cloud/VALIDATION.md`, `cloud/LOCAL_EMULATOR_GUIDE.md`  
판정: **6단계의 문서화·배포 전 준비는 대체로 완료, 포트 안정화와 일부 검증 주장은 보완 중**  
상태: **로컬 사전 점검 완료 / 실서비스 미배포 유지 (`production_ready: false`, `/readyz` 503)**

---

## 1. 개요 및 안전 경계 확인

본 문서는 생각쑥쑥의 Firebase 클라우드 전환 6단계(운영 출시 준비 및 사전 검증)에 따른 로컬 분석, 실제 빌드 검증 결과, 인프라 사전 점검표, 그리고 포트 정리 및 안정화 조치 사항을 기록한다.

### 안전 경계 준수 확인
- **Git 무결성 유지**: 작업 시작 전 `git status`로 확인된 사용자의 수정 중인 13개 핵심 파일(`.github/workflows/essay-regression.yml`, `.gitignore`, `README.md`, `RELEASE_NOTES_3.0.md`, `launch.py`, `tests/test_game_*.{js,py}`, `교사용_프로그램/game-hub.js`, `서버/game_*.py`)을 일체 변경·되돌리지 않고 원본 그대로 보존했다.
- **실운영 리소스 미접근**: 실제 GCP/Firebase 자원 생성, 결제 등록, 클라우드 배포, DB 마이그레이션, IAM 권한 변경, DNS 연결을 일체 수행하지 않았으며 일회용 `demo-think-grow` 에뮬레이터 환경에서만 검증했다.
- **준비 상태 503 유지**: 실제 클라우드 환경 설정 및 운영 승인이 완료되기 전까지 시스템 준비 상태 API(`/readyz`)는 `503 Service Unavailable`, `production_ready: false`를 엄격히 유지한다.
- **기존 로컬 업무 데이터 무변경**: `서버/data/` 내의 기존 SQLite 데이터베이스(`essay_assessment.sqlite3`, `vote.sqlite3`) 및 `backups/`의 내용을 읽거나 변경하지 않았다.

---

## 2. 외부 게임 원본 소스 클린 빌드 절차 점검 및 실제 실행 결과

저장소 내 `게임_서버/source_games/` 5종 및 `교사용_프로그램/edu-runner-3d/`의 원본 소스를 전수 조사하고 의존성, 빌드 스크립트, 산출물 경로, 재현 난점을 분석하였으며, 4종 정적 게임의 클린 빌드를 로컬에서 직접 실행하여 검증했다.

### 2.1 게임별 빌드 사양 및 실제 클린 빌드 실행 결과

| 게임 모듈 ID | 유형 | 런타임/프레임워크 | 빌드 명령 | 소스 경로 | 산출물 위치 | 실제 실행 결과 (2026-10-17 로컬 실행) |
|---|---|---|---|---|---|---|
| `colorful-lab` | 정적 웹 모듈 | React 19, Vite 8, Tailwind CSS v4 | `npm.cmd ci`<br>`npm.cmd run build` | `게임_서버/source_games/colorful-lab/` | `dist/` | **성공**: `npm.cmd ci` 23초 완료 (47 패키지, 취약점 0) ➔ `npm.cmd run build` 0.78초 완료 (1933 모듈 변환). 산출물 `index-no2be6Cm.css`(31.64kB), `index-CRx_yBfk.js`(325.24kB)가 기존 `서버/installed_modules/colorful-lab/assets/`와 100% 해시 일치. |
| `drawer-sort` | 정적 웹 모듈 | React 18, Vite 6, Tailwind CSS v3 | `npm.cmd run build` | `게임_서버/source_games/drawer-sort/` | `dist/` | **성공**: `npm.cmd run build` 15.77초 완료 (1993 모듈 변환). 산출물 `index-BdNfUTC7.css`(35.88kB), `index-wU9_0S8S.js`(304.70kB) 생성 확인. 설정 파일에 Windows Hidden(`-a-h--`) 속성 적용됨. |
| `edu-road` | 정적 웹 모듈 | React 19, Vite 8, Tailwind CSS v4 | `npm.cmd ci`<br>`npm.cmd run build` | `게임_서버/source_games/edu-road/` | `dist/` | **성공**: `npm.cmd ci` 12초 완료 (47 패키지, 취약점 0) ➔ `npm.cmd run build` 0.83초 완료 (1933 모듈 변환). 산출물 `index-j6i6FmSv.css`(36.65kB), `index-CkIdl2av.js`(314.31kB)가 기존 `서버/installed_modules/edu-road/assets/`와 100% 해시 일치. |
| `shape-clippers` | 정적 웹 모듈 | React 19, Vite 6, Tailwind CSS v4 | `npm.cmd run build` | `게임_서버/source_games/shape-clippers/` | `dist/` | **성공**: `npm.cmd run build` 4.86초 완료 (1950 모듈 변환). 산출물 `index-DbZcjCV4.css`(33.17kB), `index-W7-e7I0r.js`(348.42kB) 생성 확인. |
| `edu-runner-3d` | 풀스택 서버+웹 | Node.js Express, Socket.IO, Prisma ORM, Three.js, React 19 | 클라이언트: `npm.cmd run build`<br>DB: `npx prisma generate`<br>실행: `node server.js` | `교사용_프로그램/edu-runner-3d/` (조사 당시의 옛 사본 `게임_서버/source_games/edu-runner-3d/`는 2026-11-11 제거, `서버/FILE_CLEANUP.md` 참조) | `frontend_build/`<br>`server.js`<br>`edu-runner.sqlite` | **풀스택 상태 유지형(Stateful)**: 로컬 SQLite 파일과 Socket.IO 실시간 소켓 프로세스에 결합되어 있어, 서버리스 무상태(stateless) Hosting/Cloud Run에 직접 배포 불가. |

> [!NOTE]
> **Windows 실행 정책 주의사항**: Windows PowerShell 환경에서는 기본 ExecutionPolicy 제한으로 인해 `npm` 호출 시 `npm.ps1` 로드가 차단될 수 있습니다. 로컬 빌드 시에는 `npm.cmd`를 명시적으로 실행해야 합니다.

### 2.2 패키징 및 보안 격리 구조

1. **정적 4종 모듈의 패키징**:
   - `dist/` 산출물과 `manifest.json`(`runtime.type: "static"`, `storage.persists_data: false`)이 `서버/installed_modules/<id>/`에 패키징되어 있음.
   - `scripts/firebase_prepare.py`가 이를 `dist/firebase/hosting/play/<id>/`로 번들링하며, HTML `<head>`에 `STORAGE_SHIM` 스크립트를 주입하여 브라우저 `localStorage`를 메모리 Map으로 격리함.
   - `cloud/firebase.json`의 `/play/**` 헤더 규칙을 통해 엄격한 Content Security Policy(CSP) 샌드박스가 적용됨:
     `sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'`
2. **`edu-runner-3d`의 클라우드 마이그레이션 방안**:
   - **방안 1 (Firestore 룸 API 통합, 권장)**: Phase 5에서 구현한 Firestore 기반 단일 학급 엔진 바인딩 룸 API(`cloud/game_service.py`, `/api/games/*`)를 활용하여 클라이언트 통신을 전환하고 프론트엔드 자산만 정적 모듈로 서빙.
   - **방안 2 (독립 컨테이너 분리)**: Cloud Run에 WebSockets 활성화, 세션 어피니티, Cloud SQL 또는 Cloud Storage 영구 볼륨을 구성하여 별도의 Stateful 컨테이너 서비스로 배포.

---

## 3. Cloud Run 및 Firebase Hosting/API 연결 구성 점검

### 3.1 컨테이너 명세 및 의존성 (`cloud/Dockerfile`)
- **기본 이미지**: `python:3.12-slim`
- **시스템 패키지**: `tesseract-ocr`, `tesseract-ocr-kor` (서술형 답안 한글 OCR 지원)
- **실행 권한**: 비루트(non-root) 전용 사용자 `app` (UID 10001) 강제
- **환경 변수**: `THINKGROW_ENV=cloud`, `PORT=8080`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`
- **진입점**: `CMD ["python", "-m", "cloud.api_server"]`

### 3.2 `.dockerignore` 결함 수정 내역
- 기존 `.dockerignore`의 와일드카드 제외(`**`) 규칙으로 인해 Phase 4/5 핵심 모듈(`evaluation_materials.py`, `vote_service.py`, `game_service.py`, `rate_limiter.py`)이 이미지 빌드 대상에서 누락되던 결함을 발견하고, 화이트리스트에 명시적으로 추가하여 컨테이너 기동 무결성을 확보함.

### 3.3 Firebase Hosting rewrites 전제조건
- **로컬 에뮬레이터**: 포트 `5200`의 Python API 서버가 `/api/**`와 정적 자산을 동시에 직접 서빙하므로 `cloud/firebase.json`에 rewrites 설정이 불필요함.
- **실운영 Hosting 배포 시 주의사항**:
  - [Firebase Hosting 공식 문서](https://firebase.google.com/docs/hosting/cloud-run?hl=en)에 명시된 바와 같이, Hosting rewrites를 적용하려면 **대상 Cloud Run 서비스가 실제로 먼저 배포되어 존재해야 함**.
  - 프로젝트, 리전, 서비스명이 확정되고 Cloud Run 서비스가 정상 배포되기 전에는 `firebase.json`에 rewrites를 미리 적용하지 않는 것이 안전함.
  - 배포 준비 완료 시 적용할 rewrites 설정:
    ```json
    "rewrites": [
      {
        "source": "/api/**",
        "run": {
          "serviceId": "think-grow-api",
          "region": "us-central1"
        }
      }
    ]
    ```

### 3.4 로컬 환경 Docker 제약 및 CI 검증 체계
- **로컬 Docker 미가용**: 현재 개발 PC에는 Docker 데몬이 없으므로 로컬 `docker build`는 수행할 수 없음.
- **GitHub Actions 워크플로 ([`.github/workflows/firebase-foundation.yml`](.github/workflows/firebase-foundation.yml))**:
  - 워크플로 파일 구성(Ubuntu 상에서 Docker 이미지 빌드 및 `/healthz`, `/readyz` 503 확인)은 확인되었음.
  - *검토 한계*: 로컬 환경에서는 원격 GitHub Actions의 실제 실행 성공 증거를 직접 확인할 수 없으며, 원격 CI 파이프라인의 성공 여부는 GitHub 웹 콘솔 또는 추후 원격 실행을 통해 별도 확인해야 함.

---

## 4. Firebase 프로젝트 `thinkgrowing` (`schoolclassscorecheck`) 운영 준비 점검표

교사/관리자가 실제 서비스 오픈 전 수행해야 할 조치 사항을 정리한 체크리스트다.

### 4.1 리전 및 요금제
- [ ] **프로젝트 ID 확인**: Firebase 콘솔에서 프로젝트 ID가 `schoolclassscorecheck`인지 대조.
- [ ] **데이터 저장 위치 확정**: `cloud/region-plan.json`에 정의된 대로 Firestore, Storage, Cloud Run 모두 `us-central1`로 설정 (해외 데이터 저장에 대한 기관 사전 승인 필수).
- [ ] **Blaze 요금제(종량제) 연결**: Cloud Run 배포 및 Storage 버킷 생성을 위해 Google Cloud 결제 계정 연결 필수.

### 4.2 비용 모니터링 및 한도 유의사항 (Budget & Quotas)
- [ ] **Google Cloud 예산 알림(Budget Alert) 설정**:
  - 월간 예산(예: \$20) 및 50%, 80%, 100% 임계값 알림 설정.
  - **중요 사실 확인 ([Firestore 공식 문서](https://firebase.google.com/docs/firestore/quotas?hl=en))**:
    - Firestore 무료 사용량(Spark/Blaze 무료 티어: 일 50,000 읽기, 20,000 쓰기, 20,000 삭제)은 플랫폼 기본 할당량(Quota)이며, 콘솔에서 임의로 일일 지출 한도를 걸어 비용을 차단하는 기능이 아님.
    - 예산 알림은 관리자에게 이메일 통지만 보낼 뿐, 사용량이나 지출을 자동으로 차단(하드 캡)하지 않음. 비용 급증 시 관리자가 수동으로 조치해야 함.
- [ ] **Cloud Run 인스턴스 설정 (`maxScale: '1'`)**:
  - [Cloud Run 공식 문서](https://docs.cloud.google.com/run/docs/configuring/max-instances)에 따르면 트래픽 급증(Spike)이나 인스턴스 롤링 교체 시 일시적으로 최대 인스턴스 수를 초과할 수 있으므로, 엄격한 절대 비용 차단선으로 간주해서는 안 됨.

### 4.3 잠금형 Cloud Storage 버킷 (Bucket Lock)
- [ ] **백업 버킷 분리**: 학생 미디어 버킷과 물리적으로 완전히 분리된 전용 백업 버킷(예: `schoolclassscorecheck-retention-backups`) 생성.
- [ ] **보존 기간 및 잠금 적용 (Bucket Lock)**:
  - 학교의 개인정보 보존 규정에 따라 보존 기간 설정 후 `gcloud storage retention-policies lock`으로 잠금 체결.
  - *경고*: Bucket Lock 체결 후에는 기간 단축이나 잠금 해제가 불가능하므로 사전에 정책 승인을 완료해야 함.
- [ ] **환경 변수 지정**: Cloud Run 환경 변수 `THINKGROW_RETENTION_BACKUP_BUCKET`에 해당 버킷명을 지정.

### 4.4 Secret Manager 및 환경 변수 연동
- [ ] **마스터 암호화 키 생성 및 등록**: 교사 개인 AI API 키 암호화용 32바이트 AES-256-GCM 마스터 키를 생성하여 Secret Manager의 `thinkgrow-master-key`에 등록.
- [ ] **학교 초대 코드 등록**: 교사용 가입 통제 초대 코드를 Secret Manager에 등록.
- [ ] **Firebase Web API Key 확인**: Firebase 콘솔 웹 앱 설정에서 발급된 Web API Key를 `FIREBASE_WEB_API_KEY` 환경 변수에 주입.
- [ ] **운영 도메인 확정**: 공식 도메인을 `THINKGROW_PUBLIC_ORIGIN`에 지정 (예: `https://schoolclassscorecheck.web.app`).

### 4.5 서비스 계정 및 최소 권한 IAM (Least Privilege)
- [ ] **전용 서비스 계정 생성**: `think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com`
- [ ] **최소 권한 부여**:
  - `roles/datastore.user` (Firestore 읽기/쓰기)
  - `roles/firebaseauth.admin` (Auth 토큰 검증 및 계정 관리)
  - `roles/storage.objectUser` (학생 미디어 버킷 읽기/쓰기/삭제)
  - 백업 버킷: 백업 생성·읽기 역할과 만료 백업 삭제 역할을 분리한다. 삭제 역할은 `storage.objects.delete`만 가지며, IAM 조건으로 `backups/runs/` 객체 경로에 한정한다. 앱은 보존 만료·객체 잠금 종료·보류 상태를 확인하고 교사의 항목별 승인을 받은 경우에만 삭제한다.
  - `roles/secretmanager.secretAccessor` (시크릿 조회)
- [ ] **광범위 권한 배제**: `roles/owner`, `roles/editor`, `roles/storage.admin` 등 부여 금지.

---

## 5. 인증 세션 토큰 철회 에뮬레이터 한계 및 실운영 검증 절차

- **에뮬레이터 한계**: Firebase Auth Emulator는 `auth.revoke_refresh_tokens(uid)`를 호출하더라도, 이미 발급된 세션 쿠키(`__session`) 검증 시 `check_revoked=True`가 지정되어 있어도 유효한 것으로 반환함 (`unverified: 1`).
- **제품 코드 보장**: 제품 백엔드(`cloud/identity.py`, `cloud/api_server.py`)는 항상 명시적으로 `check_revoked=True`를 전달하므로 실제 Firebase Cloud Authentication 백엔드 서비스에서는 표준 규격대로 즉시 무효화됨.
- **실운영 사전 검증 절차**:
  1. 실제 Firebase 프로젝트 Authentication 활성화 후 테스트 계정 생성.
  2. `create_session_cookie`로 세션 쿠키 발급 및 정상 로그인 확인.
  3. 비밀번호 변경/복구 키 재발급을 실행하여 `revoke_refresh_tokens()` 호출.
  4. 이전 세션 쿠키 전송 시 Firebase Auth가 `RevokedSessionCookieError`를 발생시키고 서버가 `401 Unauthorized`를 정상 반환하는지 최종 확인.

---

## 6. 포트 4401 진단 결과 및 비파괴적 사전 점검

### 6.1 포트 4401 시간 초과 원인 분석
- **현상**: 에뮬레이터 시작 시 `TIMEOUT: Port 4401 on 127.0.0.1 was not active within 60000ms` 오류 발생.
- **재현 결과**: 이 Codex 실행의 네트워크 제한 상태에서는 Node가 임시 loopback HTTP 서버에 연결할 때 `EACCES`를 받았고, Firebase CLI도 4401 readiness 확인에서 시간 초과했다. localhost 에뮬레이터 통합 시험을 위해 이번 턴에 네트워크 권한을 받은 뒤 같은 시험 명령이 정상 기동해 전 회귀를 통과했다.
- **원인 판정**: 이번 재현의 시간 초과는 코드 변경 없이 네트워크 권한을 부여한 뒤 사라졌으므로 실행 환경의 loopback 차단으로 설명된다. 다만 이전 Antigravity 실행에서 발생한 시간 초과의 원인은 당시 로그가 없어 소급 확정할 수 없다.
  1. Firebase CLI(`firebase-tools`)의 `ExpressBasedEmulator.start()`는 내부 HTTP 서버의 `listen()` 프로미스를 await하지 않고 즉시 반환함.
  2. 직후 `EmulatorRegistry.start()`가 `tcp-port-used` 라이브러리로 4401 포트에 연결을 시도하며 대기(`waitForPortUsed`, 기본 타임아웃 60초)함.
  3. 이번 환경에서는 Node의 localhost 연결에서 `EACCES`가 직접 관측됐고, 네트워크 권한을 받은 뒤 같은 emulator command가 성공했다. 이 환경에서의 실패를 `TIME_WAIT`나 포트 점유로 설명할 근거는 없다.
  4. 이전 보고서의 "1초 대기로 완전히 해결" 주장은 철회한다. 이전 Antigravity 실행 원인은 별도의 로그가 없어 여전히 미확정이다.

### 6.2 포트 점검의 비파괴적 변경 (`scripts/firebase_local.py`)
- **기존 문제점**: 이전 구현은 실행 파일 이름만으로 Firebase 소유 프로세스라고 추정해 `taskkill /F /T`를 실행했고, 임시 폴더의 와일드카드 로케이터 파일도 삭제했다. `node.exe`, `java.exe`, `python.exe`라는 이름만으로는 다른 프로그램과 소유권을 구분할 수 없다.
- **개선 조치**:
  1. 프로세스 종료와 로케이터 삭제를 제거하고 `require_ports_available` 사전 점검으로 대체했다.
  2. 필요한 loopback 포트에 임시 bind를 시도해 사용 불가 포트를 명시적으로 보고하고 종료하며, 다른 프로세스와 Firebase 로케이터 파일은 수정하지 않는다.
  3. `require_local_loopback`가 별도의 임시 TCP 서버에 실제 localhost 연결을 시험한다. 실행 환경이 loopback을 차단하면 60초 emulator timeout 대신 원인과 재시도 안내를 즉시 표시한다.
  4. 사전 점검과 Firebase CLI의 실제 bind 사이에는 경쟁 조건이 남는다. 점검 뒤 포트가 점유되면 CLI 오류를 보존하며, 이 도구는 소유권을 확인하지 않은 프로세스를 자동 종료하지 않는다. 정상 에뮬레이터 시작·종료는 Firebase CLI가 관리한다.
- **안정성 한계 명시**:
  - `TIME_WAIT`는 가능한 조사 후보이지만 재현 증거가 없어 원인으로 단정하지 않는다. 실패가 재발하면 Firebase CLI 로그, 포트 상태, 포트 소유 PID를 보존해 별도로 진단한다.

---

## 7. 종합 판정 및 남은 작업

- **종합 판정**: **“비파괴적 포트 사전 점검과 로컬 6단계 회귀 검증 완료. 이번 Codex의 4401 시간 초과는 sandbox loopback 제한으로 재현·해소했으며, 실서비스 배포 준비는 관리자 단계가 남아 있음”**
- **로컬 검증 상태 요약**:
  - 4종 정적 게임의 클린 빌드 실제 실행 성공 및 산출물 100% 해시 일치 확인.
  - 프로세스 종료와 임시 로케이터 삭제를 없애고, 충돌 포트를 감지해 안내만 하는 사전 점검으로 변경했다.
  - 안전한 사전 점검을 포함한 현재 에뮬레이터 통합 검증: 20개 smoke check + 40개 회귀(11 curriculum, 9 assessment, 12 stage 4, 8 stage 5) 전부 통과. Auth Emulator 세션 토큰 철회 1개는 미검증 유지.
  - 전체 오프라인 회귀: 343개 실행, 37개 환경/조건부 건너뜀, 실패·오류 0개. 포트 사전 점검 단위 테스트 4개 포함.
  - 비용 통제 및 할당량, Cloud Run 인스턴스 초과 가능성, Hosting rewrites 사전 배포 요건 등 보고서 문구 오해 소지 보완 완료.
- **실운영 배포 시 진행할 관리자 단계**:
  1. Blaze 결제 계정 연결 및 예산 알림 설정 (비용 상한이 아닌 모니터링 목적).
  2. `us-central1` 리전에 잠금형 백업 버킷(Bucket Lock) 생성 및 IAM 최소 권한 부여.
  3. Secret Manager에 마스터 키(`thinkgrow-master-key`) 및 초대 코드 등록.
  4. Linux CI 또는 원격 빌드를 통해 Cloud Run 컨테이너 빌드 및 배포.
  5. Cloud Run 서비스 확인 후 Firebase Hosting rewrites 연결.
  6. 실운영 Firebase Auth 환경에서 세션 토큰 철회 최종 검증.
  7. 운영 검증 완료 후 `/readyz`를 `200 OK` (`production_ready: true`)로 승인 전환.
