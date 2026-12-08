# B22 중학교 전환 지원 앱 (Transition Support App)

초등학교 6학년 2학기부터 중학교 1학년 1학기까지의 초·중 전환기 학생의 생활 적응과 자기주도 준비 습관을 돕는 독립 웹 애플리케이션입니다.

---

## 1. 개요 및 설계 원칙

- **이용 기간 한정**: 초등학교 6학년 2학기부터 중학교 1학년 1학기까지로 제한하며, 고교·대학 진로 지원은 범위에 포함하지 않습니다.
- **ThinkGrow 본체와의 격리**: 생각쑥쑥 본체 세션(`__session` 쿠키, Firestore, SQLite)에 직접 접근하지 않고, 독자적인 인증 및 영속 저장소 계약을 따릅니다.
- **안전한 기본값 (Fail-Closed Defaults)**:
  - 기본 실행 모드는 운영 모드(`B22_ENV=production`)입니다.
  - ThinkGrow OIDC·전용 Firestore adapter 코드는 준비되어 있지만 운영 자원·비밀값·Cloud Run 주소는 설정되지 않았습니다. 필요한 설정이 없으면 보호 API가 페일클로즈드(503)로 동작합니다.
- **모의 기능의 엄격한 개발 환경 제한**:
  - 모의 인증, 합성 사용자 목록, 모의 로그인은 `B22_ENV=development`와 `B22_ENABLE_MOCK_AUTH=true`가 **동시에 충족될 때만** 활성화됩니다.
  - 운영 모드에서는 개발 플래그가 함께 설정되어 있어도 모의 엔드포인트 접근 시 403 Forbidden을 반환합니다.
  - 화면 UI는 `/api/config`를 조회해 운영 모드에서 모의 계정과 합성 사용자를 숨깁니다. OIDC가 연결된 운영 설정에서는 ThinkGrow 로그인 버튼을 표시합니다.
- **토큰 보안 및 만료 정책**:
  - URL 매개변수 인증은 허용하지 않습니다. 개발용 모의 로그인은 Bearer 토큰을 사용하고, 운영 OIDC 로그인은 앱 도메인의 `HttpOnly; Secure; SameSite=Lax` 세션 쿠키를 사용합니다.
  - 정적·고정 모의 토큰은 존재하지 않으며, 개발 세션 토큰은 암호학적으로 추측 불가능한 256비트 난수(`crypto.randomBytes`)로 동적 생성되고 TTL 만료(기본 2시간)를 검증합니다.
- **엄격한 CORS 출처 통제**:
  - 와일드카드(`*`) 출처는 허용되지 않으며 설정 시 시작이 거부됩니다.
  - 사전에 명시된 허용 출처(`B22_ALLOWED_ORIGINS`)에만 응답하며, 비허용 출처의 사전 요청(OPTIONS preflight)은 403 Forbidden으로 차단됩니다.
- **학생 안전 및 비교 방지**:
  - 공개 순위, 점수 매기기, 학생 간 경쟁 요소를 제공하지 않습니다.
  - 성적화, 자동 진단, 심리 상태 판정, 자동 학생 분류를 일체 구현하지 않습니다.
  - 성찰과 질문(제목·내용) 작성 시 민감한 개인정보를 서버에서 탐지해 차단(400)합니다. 막는 것: 주민등록번호, 휴대폰·집 전화번호, 전자우편 주소, 계좌번호(하이픈으로 이은 10~16자리 숫자, 또는 `계좌`·`통장`·`은행` 바로 뒤의 10~16자리 숫자), 동·호수·번지·~번길이 들어간 집 주소. 날짜·점수처럼 일상적인 숫자와 번지수 없는 도로명은 일부러 막지 않습니다.
- **합성 데이터 명시적 표기**:
  - 개발 모드의 모든 학교명, 사용자명, 일정 및 지침은 `[모의/합성]`, `[가상 학교]`로 명확히 표시되어 실제 학교 공식 자료로 오인되지 않도록 보호합니다.

---

## 2. 디렉터리 구조 및 파일별 역할

```
apps/b22-transition-support/
├── README.md                      # B22 앱 개요, 보안 정책, 계약, 실행 방법, 한계 명시
├── src/
│   ├── config.js                   # 환경 설정 해석기 (B22_ENV, 모의 인증 플래그, CORS, 저장소 검증)
│   ├── auth/
│   │   ├── auth-interface.js       # 개발·미설정 인증 인터페이스
│   │   └── thinkgrow-oidc.js       # ThinkGrow OIDC RP, PKCE, 앱 자체 세션 쿠키
│   │   └── roles.js                # 역할(student, staff, school_liaison) 검증 및 클라이언트 위조 인가 제거
│   ├── storage/
│   │   ├── storage-interface.js    # StorageAdapterInterface, UnconfiguredStorageAdapter
│   │   ├── firestore-storage.js   # B22 전용 named Firestore database 운영 어댑터
│   │   ├── in-memory-storage.js    # InMemoryStorageAdapter (합성 라벨이 적용된 인메모리 어댑터)
│   │   └── json-file-storage.js    # JsonFileStorageAdapter (개발 환경 전용 서버 측 파일 영속화 어댑터)
│   ├── domain/
│   │   ├── periods.js              # ELEM_6_TERM_2, MID_1_TERM_1, 배정 상태 상수 및 검증기
│   │   └── transition-service.js   # TransitionService (대시보드, 체크리스트, 안전 질문, 성찰, 학교 안내 검증)
│   └── server.js                   # Node.js 내장 모듈 기반 독립 REST API & 정적 웹 서버 (보안 헤더 탑재)
├── public/
│   ├── index.html                  # 학생·교직원·전환담당자 반응형 웹 화면 (운영 SSO 대기 배너 탑재)
│   ├── app.js                      # 화면 전환, 환경 설정(/api/config) 기반 UI 노출 제어, API 연동
│   └── styles.css                  # 순위 배제, 환경 배너, 체크리스트 및 도움 요청 전용 스타일시트
└── tests/
    ├── auth.test.js                # 인증 인터페이스, 페일클로즈드, 난수 토큰, TTL, 위조 차단 테스트
    ├── storage.test.js             # 저장소 CRUD, 프로덕션 JSON 차단, 페일클로즈드 저장소 테스트
    ├── domain-periods.test.js      # 시기 범위 한정 및 배정 전·후 길잡이 검증 단위 테스트
    ├── transition-service.test.js  # 도메인 서비스, PII 차단, 순위 배제, 교직원/담당자 격리 단위 테스트
    └── api-server.test.js          # REST API 안전 기본값, CORS 정책, 모의 인증 차단, E2E 통합 테스트
```

---

## 3. 환경 변수 및 설정 가이드

| 환경 변수 | 기본값 | 설명 |
|---|---|---|
| `B22_ENV` | `production` | 실행 환경 (`production` 또는 `development`). 기본값은 운영 모드로 동작합니다. |
| `B22_ENABLE_MOCK_AUTH` | `false` | 모의 인증 허용 여부 (`true` 또는 `false`). `B22_ENV=development`일 때만 활성화됩니다. |
| `B22_STORAGE_TYPE` | `none` (운영) / `in_memory` (개발) | `in_memory`, `json_file`, `firestore`. Firestore는 운영 전용이며 고정 named database ID를 검사합니다. |
| `B22_STORAGE_PATH` | `data/b22-local-store.json` | `json_file` 선택 시 파일 저장 경로 (개발 모드 전용). |
| `B22_AUTH_MODE` | 미설정 | 운영에서 `thinkgrow_oidc`로 설정할 때만 OIDC RP를 사용합니다. |
| `B22_PUBLIC_ORIGIN` | 없음 | 정확한 HTTPS Cloud Run origin. Callback URI 검사와 상태 변경 Origin 검사에 사용합니다. |
| `B22_FIRESTORE_DATABASE_ID` | 없음 | 반드시 `b22-transition-support`. |
| `GOOGLE_CLOUD_PROJECT` | 없음 | 명시적인 GCP 프로젝트 ID(또는 `GCLOUD_PROJECT`). |
| `B22_OIDC_ISSUER` | 없음 | ThinkGrow issuer `https://thinkgrow.kr/api/oidc` (2026-12-08 대표 주소 전환 뒤). |
| `B22_OIDC_CLIENT_ID` | 없음 | ThinkGrow에 등록할 B22 전용 client ID. |
| `B22_OIDC_CLIENT_SECRET` | 없음 | Secret Manager에서 주입할 B22 client secret. |
| `B22_OIDC_REDIRECT_URI` | 없음 | `B22_PUBLIC_ORIGIN` + `/api/auth/oidc/callback`과 정확히 일치해야 합니다. |
| `B22_ALLOWED_ORIGINS` | 없음 (빈 목록) | 쉼표로 구분된 허용 CORS 출처 목록. 와일드카드(`*`)는 금지됩니다. |
| `B22_HOST` | 로컬은 `127.0.0.1`, `PORT`가 있으면 `0.0.0.0` | 수신 호스트. Cloud Run에서는 `0.0.0.0`에 바인딩 |
| `PORT` | `3022` | HTTP 서버 수신 포트. |

---

## 4. 인증 및 저장소 인터페이스 계약

### 4.1 인증 계약 ([`AuthProviderInterface`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/apps/b22-transition-support/src/auth/auth-interface.js))
- `authenticateUser(req)`: 운영은 서버 세션 쿠키에서 사용자·역할을 읽고, 개발 모의 모드는 Bearer 토큰을 읽습니다. URL 쿼리 토큰은 허용하지 않습니다.
- [`UnconfiguredAuthProvider`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/apps/b22-transition-support/src/auth/auth-interface.js): 운영 환경에서 OIDC가 준비되지 않았을 때 활성화되는 기본 제공자이며, 모든 인증 요청에 503 `AUTH_UNCONFIGURED` 예외를 던져 안전하게 차단합니다.
- [`MockDevelopmentAuthProvider`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/apps/b22-transition-support/src/auth/auth-interface.js): 로컬 개발 모드 전용 제공자. 고정 토큰 없이 로그인 시 `b22dev_<64자리 hex>` 난수 토큰을 생성하며 TTL을 검증합니다.
- [`thinkgrow-oidc.js`](src/auth/thinkgrow-oidc.js): ThinkGrow OIDC discovery·Authorization Code/PKCE S256·state/nonce 검증을 수행합니다. ThinkGrow 교사는 `staff`, 학생은 `student`로만 매핑하고 학교 liaison 권한을 추론하지 않습니다.

### 4.2 저장소 계약 ([`StorageAdapterInterface`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/apps/b22-transition-support/src/storage/storage-interface.js))
- ThinkGrow Firestore나 SQLite에 접근하지 않는 독립 추상 인터페이스.
- [`UnconfiguredStorageAdapter`](src/storage/storage-interface.js): 운영 Firestore 설정이 없을 때 보호 저장 호출을 503으로 닫는 기본 어댑터입니다.
- [`InMemoryStorageAdapter`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/apps/b22-transition-support/src/storage/in-memory-storage.js): 개발 모드 기본 어댑터. 가상 학교와 모의 데이터가 명시적으로 라벨링되어 있습니다.
- [`JsonFileStorageAdapter`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/apps/b22-transition-support/src/storage/json-file-storage.js): 개발 모드에서 파일 저장을 명시했을 때만 작동하는 영속 어댑터 (브라우저 `localStorage`를 데이터베이스 대신 쓰지 않음).
- [`FirestoreStorageAdapter`](src/storage/firestore-storage.js): `b22-transition-support` named database만 사용하며, production에서 프로젝트 ID와 정확한 database ID를 요구합니다.

---

## 5. 실행 및 검증 방법

### 로컬 개발 모드 실행 (모의 인증 활성화)
```powershell
$env:B22_ENV="development"
$env:B22_ENABLE_MOCK_AUTH="true"
node apps/b22-transition-support/src/server.js
```
`http://localhost:3022` 접속 시 상단에 `[개발용 합성 모드]` 배너와 함께 모의 계정 전환 드롭다운이 노출됩니다.

### 안전 기본 모드 (운영 기본값) 실행
```powershell
Remove-Item Env:\B22_ENV -ErrorAction SilentlyContinue
Remove-Item Env:\B22_ENABLE_MOCK_AUTH -ErrorAction SilentlyContinue
node apps/b22-transition-support/src/server.js
```
`http://localhost:3022` 접속 시 모의 계정 전환기가 완전히 숨겨지고, `운영 모드 (인증 연동 대기 중)` 안내 배너가 표시되며 모의 로그인 및 보호 API가 안전하게 차단됩니다.

### 자동화 테스트 실행
```powershell
node --test apps/b22-transition-support/tests/*.test.js
```

## 6. Cloud Run 배포 준비

- 호스팅 결정: B22 전용 Cloud Run 서비스에서 화면과 API를 같은 출처로 제공합니다. 서비스 생성 후 부여되는 HTTPS `run.app` 주소를 앱 카탈로그의 유일한 진입 주소로 사용합니다. 별도 도메인을 구매하지 않습니다.
- 권장 작업 기준은 기존 ThinkGrow Google Cloud 프로젝트 `schoolclassscorecheck`와 기존 서비스 리전 `us-central1`입니다. 실제 서비스 생성 전에 프로젝트·결제·권한을 다시 확인합니다.
- 컨테이너는 Cloud Run이 지정하는 `PORT`를 사용하고 `0.0.0.0`에 바인딩합니다. 로컬 실행은 `127.0.0.1`을 유지합니다. `Dockerfile`과 기본 환경은 운영 모드·미설정 저장소·꺼진 모의 인증을 사용합니다.
- 운영 설정은 `B22_ENV=production`, `B22_ENABLE_MOCK_AUTH=false`, `B22_STORAGE_TYPE=firestore`, `B22_AUTH_MODE=thinkgrow_oidc`입니다. 같은 출처에서 화면과 API를 제공하므로 `B22_ALLOWED_ORIGINS`는 비워 둡니다.
- Cloud Run 파일 시스템은 영구 저장소가 아닙니다. `b22-transition-support` Seoul Firestore DB와 전용 서비스 계정 권한을 연결해야 저장 기능이 동작합니다.
- Client secret은 Secret Manager에서 Cloud Run 환경변수로 전달합니다. 정확한 변수·DB TTL·IAM·단계별 배포 절차는 [`docs/app-sso-firestore-deployment.md`](../../docs/app-sso-firestore-deployment.md)를 참조하세요.
- 최소 인스턴스는 0으로 두어 유휴 인스턴스를 유지하지 않습니다. 사용량에 따라 무료 제공량을 넘는 요금이 발생할 수 있으므로, 실제 생성 전 결제 계정과 비용 알림을 확인합니다.

### 운영 현황 (2026-12-09 확인)

- `schoolclassscorecheck` 프로젝트 `us-central1`에 Cloud Run 서비스 `b22-transition-support`로 배포되어 있습니다.
- `/api/config` 기준: 운영 모드, 모의 인증 꺼짐, OIDC·Firestore 설정 완료. issuer는 `https://thinkgrow.kr/api/oidc`입니다.
- 로그인 서버는 교사(활성 학교 소속)를 `staff`, 학생을 `student`로 연결합니다. 교사 반 명단은 `/api/oidc/b22-roster`에서 받습니다.
- `school_liaison`(연계 담당) 역할은 로그인 서버가 아직 발급하지 않아 운영에서는 연계 담당 화면을 열 수 없습니다.

---

## 6. 아직 남아 있는 한계와 후속 승인 필요 사항

1. **운영 OIDC·Firestore 설정**: 구성과 배포는 끝났습니다(위 「운영 현황」).
2. **통합 검증**: 실제 계정 로그인 흐름, 모바일 브라우저 화면은 아직 사람이 직접 확인하지 않았습니다.
3. **학생 학년 및 배정 정보 소스 확정**:
   - 생각쑥쑥 세션에는 학년 정보가 없으므로 향후 교육행정 명부 또는 배정 결과를 공식 검증하여 B22에 연계하는 승인 절차가 필요합니다.
4. **보호자 접근 권한 정책**:
   - 보호자 역할(`guardian`)은 정책상 미결정 상태이므로 이번 구현에서 제외되었습니다.
