# B21·B22 OIDC / Firestore 운영 구성 절차

갱신: 2026-10-29
상태(2026-10-29): 서울 전용 DB·전용 IAM·Secret Manager와 두 비공개 Cloud Run 서비스를 준비했다. 실제 실행 계정으로 자기 DB 허용·타 DB 거부 검증을 통과했고 합성 문서·검증 작업을 정리했다. 운영자 신원으로 두 비공개 앱의 `/api/health`, `/api/config` 200과 운영 OIDC·Firestore 설정을 확인했다. 본체 트래픽 전환·앱 공개·실제 계정 SSO 검증·카탈로그 개통은 아직 완료되지 않았다. [`b21-b22-release-2026-10-29.md`](b21-b22-release-2026-10-29.md)를 함께 확인한다.

## 결정된 구성

| 항목 | B21 학교 운영 | B22 중학교 전환 |
|---|---|---|
| Cloud Run 서비스 | `b21-school-operations` | `b22-transition-support` |
| Cloud Run 리전 | `us-central1` | `us-central1` |
| 전용 서비스 계정 | `b21-app-runtime` | `b22-app-runtime` |
| Firestore named DB | `b21-school-operations` | `b22-transition-support` |
| Firestore 리전 | `asia-northeast3` (서울) | `asia-northeast3` (서울) |
| 로그인 issuer | `https://schoolclassscorecheck.web.app/api/oidc` | 동일 |
| 앱 세션 쿠키 | `b21_session` | `b22_session` |

프로젝트 ID는 `schoolclassscorecheck`를 기준으로 작성했다. 실제 자원을 만들기 직전에 프로젝트·결제·권한을 다시 확인한다. 별도 도메인은 필요하지 않으며 서비스별 HTTPS `run.app` origin을 사용한다.

## 비용 및 IAM 유의사항

- Cloud Firestore는 프로젝트당 기본 무료 할당 데이터베이스가 하나뿐이다. 이 B21·B22 named database 두 개는 무료 할당에 포함되지 않고, 사용한 읽기·쓰기·삭제·저장량에 따라 비용이 발생한다. named database 생성·삭제 자체에는 추가 비용이 없지만, billing 활성화가 필요하다. TTL 삭제도 무료 할당이 아니다. 생성 전에 Google Cloud 결제 설정과 예상 사용량을 확인한다. [Firestore 가격](https://cloud.google.com/firestore/pricing)
- 두 데이터베이스 모두 Firestore Native mode, 서울 리전으로 만든다. named DB는 서버 SDK에 database ID를 명시해야 한다. [데이터베이스 생성·관리](https://docs.cloud.google.com/firestore/native/docs/manage-databases)
- 서버 SDK는 Firestore Security Rules를 우회하고 ADC/IAM으로 접근하므로 규칙만으로 Cloud Run을 격리할 수 없다. B21과 B22에 별도 서비스 계정을 쓰고 각각 자기 DB에 한정한 IAM 조건을 설정한다. [서버 클라이언트 보안](https://docs.cloud.google.com/firestore/native/docs/security/iam)
- IAM 조건은 `roles/datastore.user`에 다음과 같은 DB 단위 표현식을 사용한다. 프로젝트 내 다른 IAM 바인딩이나 상속 권한에 더 넓은 접근이 남아 있지 않은지도 확인한다.

```text
resource.name == "projects/schoolclassscorecheck/databases/b21-school-operations"
resource.name == "projects/schoolclassscorecheck/databases/b22-transition-support"
```

Cloud Console은 위 IAM 조건을 적용해 데이터베이스 접근을 허용/거부하지 않는 제한이 있으므로, 서비스 접근 권한 확인은 Google Cloud API/서버 SDK 기준으로 수행한다. [Firestore DB별 조건부 접근](https://docs.cloud.google.com/firestore/native/docs/manage-databases#configure_per-database_access_permissions)

## 1단계: 사전 확인

1. 프로젝트 `schoolclassscorecheck`, billing, Firestore API, Cloud Run API, Secret Manager API 사용 가능 여부를 확인한다.
2. Cloud Run과 각 Firestore DB의 비용 예산·알림을 설정한다. 무료 제공량이 적용되지 않는 named DB이므로 운영 개시 전 비용 담당자가 확인한다.
3. 두 Cloud Run 서비스가 독립적으로 배포되고, ThinkGrow 앱 카탈로그는 배포 검증 전까지 `planned` 상태를 유지하는지 확인한다.
4. Node 런타임은 B21 Dockerfile의 Node 22 기준, B22 Dockerfile의 지원 런타임 기준을 확인한다. 이미지에 `.env`, 계정 키, private key, 사용자 자료가 들어가지 않는지 확인한다.

## 2단계: Firestore 데이터베이스와 접근권한

1. `b21-school-operations`와 `b22-transition-support`를 각각 `asia-northeast3`의 named Firestore Native DB로 생성한다. 삭제 보호를 켠다.
2. `b21-app-runtime`, `b22-app-runtime` 서비스 계정을 각각 만든다.
3. 첫 계정에만 B21 DB로 제한한 `roles/datastore.user` 조건을, 두 번째 계정에만 B22 DB로 제한한 조건을 부여한다.
4. 각 계정으로 자기 DB 접근이 되는지, 다른 앱 DB와 ThinkGrow 기본 DB 접근은 거부되는지 별도 canary 확인을 한다. 이 검증에는 합성 데이터만 쓴다.
5. 기존 ThinkGrow 서비스 계정은 issuer의 OIDC 임시 문서를 기존 `(default)` DB에서 읽고 쓸 수 있어야 한다. 이번 구현은 새 ThinkGrow DB를 만들지 않는다.

### TTL 정책

만료 시각은 애플리케이션에서도 검사한다. TTL은 오래된 임시 문서를 나중에 정리하는 보조 수단이며 인증 만료 검사를 대신하지 않는다.

| 데이터베이스 | 컬렉션 | TTL 필드 |
|---|---|---|
| ThinkGrow `(default)` | `oidcAuthorizationCodes` | `expires_at` |
| ThinkGrow `(default)` | `oidcAccessTokens` | `expires_at` |
| B21 named DB | `authFlows` | `expiresAt` |
| B21 named DB | `sessions` | `expiresAt` |
| B22 named DB | `authFlows` | `expiresAt` |
| B22 named DB | `authSessions` | `expires_at` |

TTL 활성화 전에 보존 기간·감사 요구를 검토한다. Firestore TTL 삭제는 사용량에 따라 과금될 수 있다.

## 3단계: Cloud Run 서비스 주소 발급

1. 앱별 Dockerfile로 독립 서비스를 만들고, 서비스 계정을 각 앱 전용 계정으로 지정한다.
2. Cloud Run의 기본 HTTPS 주소를 받은 뒤 `B21_PUBLIC_ORIGIN`, `B22_PUBLIC_ORIGIN` 값으로 확정한다. 끝에 경로·슬래시·쿼리 문자열을 붙이지 않는다.
3. 브라우저가 화면과 같은 출처의 API에 접근할 수 있도록 서비스 진입은 HTTPS로 공개한다. 공개되는 것은 로그인 전 정적 화면·설정·헬스뿐이며, 자료 API는 앱 서버 세션을 요구해야 한다.
4. OIDC가 아직 켜지지 않은 첫 revision은 fail-closed 상태를 유지한다. 화면·헬스 확인만 하고 카탈로그 상태는 `planned`로 둔다.

## 4단계: Secret Manager와 OIDC 설정

Client ID와 callback은 일반 설정으로 두고, client secret과 RSA private key는 Secret Manager에서 제공한다. Secret Manager 값을 환경변수로 읽을 때는 버전을 고정하고, 해당 서비스 계정에 필요한 secret만 `roles/secretmanager.secretAccessor`를 부여한다. [Cloud Run 비밀 설정](https://docs.cloud.google.com/run/docs/configuring/services/secrets)

### ThinkGrow Cloud Run 환경

기존 ThinkGrow 서비스 설정인 `THINKGROW_ENV=cloud`, `GOOGLE_CLOUD_PROJECT=schoolclassscorecheck`, `THINKGROW_PUBLIC_ORIGIN=https://schoolclassscorecheck.web.app`을 유지한다. issuer는 Firebase Hosting의 이 공개 출처 아래에 있으며, API 서비스의 별도 `run.app` origin을 issuer로 등록하지 않는다.

일반 환경변수:

```text
THINKGROW_OIDC_ENABLED=1
THINKGROW_OIDC_KEY_ID=<현재 서명 키의 공개 식별자>
THINKGROW_OIDC_B21_CLIENT_ID=<B21 전용 client ID>
THINKGROW_OIDC_B21_REDIRECT_URI=<B21_PUBLIC_ORIGIN>/api/auth/oidc/callback
THINKGROW_OIDC_B22_CLIENT_ID=<B22 전용 client ID>
THINKGROW_OIDC_B22_REDIRECT_URI=<B22_PUBLIC_ORIGIN>/api/auth/oidc/callback
```

Secret Manager 참조:

```text
THINKGROW_OIDC_SIGNING_KEY=<RS256 RSA private key PEM secret>
THINKGROW_OIDC_B21_CLIENT_SECRET=<B21 client secret>
THINKGROW_OIDC_B22_CLIENT_SECRET=<B22 client secret>
```

ThinkGrow OIDC provider는 두 client의 ID·secret·redirect를 모두 검증하므로, 두 앱 설정이 모두 준비된 뒤 `THINKGROW_OIDC_ENABLED=1`로 활성화한다. 서명 키 원문을 Git, `.env`, 이미지, 로그, 대화에 넣지 않는다.

### B21 Cloud Run 환경

```text
B21_ENV=production
B21_PUBLIC_ORIGIN=<B21 Cloud Run HTTPS origin>
B21_STORAGE_TYPE=firestore
B21_FIRESTORE_DATABASE_ID=b21-school-operations
GOOGLE_CLOUD_PROJECT=schoolclassscorecheck
B21_AUTH_MODE=thinkgrow_oidc
B21_OIDC_ISSUER=https://schoolclassscorecheck.web.app/api/oidc
B21_OIDC_CLIENT_ID=<ThinkGrow의 B21 전용 client ID와 동일>
B21_OIDC_REDIRECT_URI=<B21_PUBLIC_ORIGIN>/api/auth/oidc/callback
```

`B21_OIDC_CLIENT_SECRET`는 B21 서비스 계정이 읽을 수 있는 Secret Manager 비밀을 환경변수로 연결한다. `B21_DEV_AUTH`, `B21_DEV_STORAGE`, `B21_DEV_DATA_FILE`, `B21_DEV_DELEGATED_STAFF`는 설정하지 않는다.

### B22 Cloud Run 환경

```text
B22_ENV=production
B22_PUBLIC_ORIGIN=<B22 Cloud Run HTTPS origin>
B22_STORAGE_TYPE=firestore
B22_FIRESTORE_DATABASE_ID=b22-transition-support
GOOGLE_CLOUD_PROJECT=schoolclassscorecheck
B22_AUTH_MODE=thinkgrow_oidc
B22_OIDC_ISSUER=https://schoolclassscorecheck.web.app/api/oidc
B22_OIDC_CLIENT_ID=<ThinkGrow의 B22 전용 client ID와 동일>
B22_OIDC_REDIRECT_URI=<B22_PUBLIC_ORIGIN>/api/auth/oidc/callback
```

`B22_OIDC_CLIENT_SECRET`는 B22 서비스 계정이 읽을 수 있는 Secret Manager 비밀을 환경변수로 연결한다. `B22_ENABLE_MOCK_AUTH`, `B22_STORAGE_PATH`, 모의 계정 설정은 운영 서비스에 두지 않는다.

Secret Manager에 환경변수로 지정한 비밀은 컨테이너 인스턴스 시작 시 읽힌다. 새 버전으로 교체하면 새 Cloud Run revision을 만들고, 이전 버전은 검증이 끝날 때까지 유지한다.

## 5단계: 배포 순서 및 공개 전 검증

1. 두 DB, 서비스 계정, IAM 조건, Secret Manager 권한을 검토한다.
2. 두 앱의 OIDC client ID/secret을 생성하고 각각의 callback URI를 정확히 등록한다.
3. ThinkGrow에서 issuer의 기존 HTTPS Hosting rewrite가 `/api/oidc/**`를 API 서비스에 연결하는지 확인한다. `__session`은 Cloud에서만 `SameSite=Lax`; emulator/local은 `Strict`여야 한다.
4. B21/B22 앱을 각각 배포하고 `/api/health`, `/api/config`가 기대한 모드인지 확인한다. 설정 응답이나 로그에 비밀값이 나타나면 중단한다.
5. 먼저 issuer discovery/JWKS, 그 다음 ThinkGrow 로그인→인가 코드→server-to-server 교환→앱 세션 발급·로그아웃을 합성/승인된 계정으로 검증한다.
6. 역할 경계를 확인한다: B21은 `school_admin`만, B22는 `teacher`/`student`; B21 `teacher`와 B22 `school_admin`은 거부. 요청 위조·잘못된 state/nonce/PKCE·재사용 코드·만료 세션·다른 DB 접근도 거부되어야 한다.
7. B21 일정·급식과 B22 그룹·진행 정보의 생성/조회/수정/삭제, 백업·복구, 모바일/태블릿 화면까지 검증한다. 이때 운영 학생 기록을 테스트 자료로 사용하지 않는다.
8. 운영 담당자의 승인 후에만 `apps-catalog.js`에서 두 앱의 실제 HTTPS 주소와 `available` 상태를 등록한다.

## 현재 제한

- 이 셀에서는 코드를 준비하고 로컬 합성 검증만 한다. 위 자원 생성과 운영 로그인 검증, 배포, 카탈로그 공개는 수행하지 않았다.
- B21 Firestore 어댑터는 식단 날짜 슬롯 유일성과 삭제·감사 스냅샷을 트랜잭션으로 처리한다. 실제 Firestore에서의 트랜잭션·권한 동작은 운영 전 합성 canary로 확인해야 한다.
- B21 교직원 권한 위임을 운영자가 관리할 UI와 B22 학생 학년·전환 대상 선정 근거는 별도 제품·운영 결정이 남아 있다.
- Cloud Run과 named Firestore는 비용이 발생할 수 있으므로 예산 승인과 관측 후 개통한다.
